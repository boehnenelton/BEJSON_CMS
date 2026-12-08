/**
 * BEJSON 105 -> Standard JSON Translation Engine, Token/Cloud Cost Analyzer & HTML Presentation Exporter
 * Relies directly on BEJSON_Core (lib/lib_bejson.js, Release_Version: 310).
 * Supports BEJSON Format_Version: 105, 105a, and 105db.
 * Works in both Browser (window.BEJSON105Translator) and Node.js (CommonJS).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("../../Lib/lib_bejson.js"));
  } else {
    root.BEJSON105Translator = factory(root.BEJSONCore);
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (BEJSONCore) {
  "use strict";

  const SUPPORTED_105_VERSIONS = new Set(["105", "105a", "105db"]);
  const MANDATORY_BEJSON_KEYS = new Set([
    "Format",
    "Format_Version",
    "Format_Creator",
    "Records_Type",
    "Fields",
    "Values"
  ]);

  // Transparent industry-standard cost estimation baselines
  const COST_BASELINES = {
    charsPerToken: 4,
    usdPerMillionInputTokens: 2.50,
    usdPerGbCloudEgress: 0.09,
    usdPerMillionKvWriteUnits1KB: 1.25,
    usdPerMillionKvReadUnits4KB: 0.25,
    usdPerGbMonthKvStorage: 0.25,
    scaleRequests: 1000000
  };

  function _getCore(coreOverride) {
    const core = coreOverride || BEJSONCore;
    if (!core) {
      throw new Error("BEJSONCore library (lib/lib_bejson.js) is not loaded.");
    }
    return core;
  }

  function _utf8ByteLength(str) {
    const s = String(str || "");
    if (typeof TextEncoder !== "undefined") {
      return new TextEncoder().encode(s).length;
    }
    if (typeof Buffer !== "undefined") {
      return Buffer.byteLength(s, "utf8");
    }
    return s.length;
  }

  function _isEmbedded105Doc(val) {
    return (
      val !== null &&
      typeof val === "object" &&
      !Array.isArray(val) &&
      val.Format === "BEJSON" &&
      SUPPORTED_105_VERSIONS.has(String(val.Format_Version || "")) &&
      Array.isArray(val.Fields) &&
      Array.isArray(val.Values)
    );
  }

  function _expandValue(value, options, core, depth) {
    if (!options.expandNestedBejson || depth > 16) {
      return value;
    }

    if (typeof value === "string") {
      const trimmed = value.trim();
      if (trimmed.startsWith("{") && trimmed.endsWith("}")) {
        try {
          const parsed = JSON.parse(trimmed);
          if (_isEmbedded105Doc(parsed)) {
            const nestedCheck = core.validate_bejson(parsed);
            if (nestedCheck && nestedCheck.valid) {
              return _translateRows(parsed, options, core, depth + 1);
            }
          }
        } catch (_err) {
          // Regular string, not JSON
        }
      }
      return value;
    }

    if (_isEmbedded105Doc(value)) {
      const nestedCheck = core.validate_bejson(value);
      if (nestedCheck && nestedCheck.valid) {
        return _translateRows(value, options, core, depth + 1);
      }
      return value;
    }

    if (Array.isArray(value)) {
      return value.map(function (item) {
        return _expandValue(item, options, core, depth + 1);
      });
    }

    if (value !== null && typeof value === "object") {
      const out = {};
      for (const k of Object.keys(value)) {
        if (k.startsWith("_")) continue;
        out[k] = _expandValue(value[k], options, core, depth + 1);
      }
      return out;
    }

    return value;
  }

  function _translateRows(doc, options, core, depth) {
    const version = String(doc.Format_Version);
    const isMulti = version === "105db";
    const fields = doc.Fields || [];
    const values = doc.Values || [];

    const fieldMap = core.bejson_core_get_field_map(doc);
    const uuidCol = isMulti ? 1 : 0;

    return values.map(function (row) {
      const obj = {};
      const rowType = isMulti ? row[0] : null;

      if (isMulti) {
        obj.Record_Type_Parent = rowType;
      }

      if (options.includeRecordUuid) {
        obj.record_uuid = row[uuidCol];
      }

      for (let i = 0; i < fields.length; i++) {
        const fieldDef = fields[i];
        const fieldName = fieldDef.name;

        if (isMulti && fieldName === "Record_Type_Parent") {
          continue;
        }

        if (
          isMulti &&
          options.omitNullForeignFields &&
          fieldDef.Record_Type_Parent &&
          fieldDef.Record_Type_Parent !== rowType
        ) {
          continue;
        }

        const absCol = fieldMap[fieldName];
        const rawVal = absCol !== undefined && absCol < row.length ? row[absCol] : null;
        obj[fieldName] = _expandValue(rawVal, options, core, depth);
      }

      return obj;
    });
  }

  function _groupByParent(records) {
    const grouped = {};
    for (let i = 0; i < records.length; i++) {
      const rec = records[i];
      const key = rec.Record_Type_Parent || "Unknown";
      if (!grouped[key]) grouped[key] = [];
      grouped[key].push(rec);
    }
    return grouped;
  }

  function _extractCustomHeaders(doc) {
    const meta = {};
    for (const key of Object.keys(doc)) {
      if (MANDATORY_BEJSON_KEYS.has(key) || key.startsWith("_")) continue;
      meta[key] = doc[key];
    }
    return meta;
  }

  function _stripInternalKeys(obj) {
    if (!obj || typeof obj !== "object") return obj;
    if (Array.isArray(obj)) return obj.map(_stripInternalKeys);
    const clean = {};
    for (const k of Object.keys(obj)) {
      if (k.startsWith("_")) continue;
      clean[k] = _stripInternalKeys(obj[k]);
    }
    return clean;
  }

  function _countLines(text) {
    if (!text) return 0;
    return String(text).split(/\r\n|\r|\n/).length;
  }

  function _analyzeJsonTree(node) {
    const stats = {
      keyCount: 0,
      uniqueKeyCount: 0,
      keyChars: 0,
      valueCount: 0,
      valueChars: 0,
      redundantKeyOccurrences: 0,
      repetitiveKeyWasteChars: 0
    };
    const keyFreq = Object.create(null);

    function walk(val) {
      if (Array.isArray(val)) {
        for (let i = 0; i < val.length; i++) {
          walk(val[i]);
        }
        return;
      }
      if (val !== null && typeof val === "object") {
        const keys = Object.keys(val);
        for (let i = 0; i < keys.length; i++) {
          const k = keys[i];
          if (k.startsWith("_")) continue;
          const keyTokenLen = JSON.stringify(k).length;
          stats.keyCount += 1;
          stats.keyChars += keyTokenLen;
          keyFreq[k] = (keyFreq[k] || 0) + 1;
          walk(val[k]);
        }
        return;
      }
      stats.valueCount += 1;
      stats.valueChars += JSON.stringify(val === undefined ? null : val).length;
    }

    walk(node);

    const uniqueKeys = Object.keys(keyFreq);
    stats.uniqueKeyCount = uniqueKeys.length;
    for (let i = 0; i < uniqueKeys.length; i++) {
      const k = uniqueKeys[i];
      const count = keyFreq[k];
      if (count > 1) {
        const extra = count - 1;
        stats.redundantKeyOccurrences += extra;
        stats.repetitiveKeyWasteChars += extra * JSON.stringify(k).length;
      }
    }

    stats.charsPerKey = stats.keyCount > 0 ? stats.keyChars / stats.keyCount : 0;
    stats.charsPerValue = stats.valueCount > 0 ? stats.valueChars / stats.valueCount : 0;
    const totalPayload = stats.keyChars + stats.valueChars;
    stats.keySpendPct = totalPayload > 0 ? (stats.keyChars / totalPayload) * 100 : 0;
    stats.valueSpendPct = totalPayload > 0 ? (stats.valueChars / totalPayload) * 100 : 0;
    stats.keyToValueRatio = stats.valueChars > 0 ? stats.keyChars / stats.valueChars : 0;

    return stats;
  }

  /**
   * Computes comprehensive efficiency, LLM token loss, and cloud KV/egress infrastructure
   * cost metrics comparing BEJSON 105 vs Standard JSON.
   */
  function computeEfficiencyMetrics(bejsonText, bejsonDoc, jsonText, jsonData, indent) {
    const cleanBejsonDoc = _stripInternalKeys(bejsonDoc);
    const bejsonMinText = JSON.stringify(cleanBejsonDoc);
    const jsonMinText = JSON.stringify(jsonData);

    const bejsonStr =
      typeof bejsonText === "string" && bejsonText.length
        ? bejsonText
        : indent > 0
          ? JSON.stringify(cleanBejsonDoc, null, indent)
          : bejsonMinText;
    const jsonStr =
      typeof jsonText === "string" && jsonText.length
        ? jsonText
        : indent > 0
          ? JSON.stringify(jsonData, null, indent)
          : jsonMinText;

    const bTree = _analyzeJsonTree(cleanBejsonDoc);
    const jTree = _analyzeJsonTree(jsonData);

    const bejsonChars = bejsonStr.length;
    const jsonChars = jsonStr.length;
    const bejsonLines = _countLines(bejsonStr);
    const jsonLines = _countLines(jsonStr);

    const bejsonMinBytes = _utf8ByteLength(bejsonMinText);
    const jsonMinBytes = _utf8ByteLength(jsonMinText);

    const charsSaved = jsonChars - bejsonChars;
    const charsSavedPct = jsonChars > 0 ? (charsSaved / jsonChars) * 100 : 0;
    const minCharsSaved = jsonMinText.length - bejsonMinText.length;
    const minCharsSavedPct = jsonMinText.length > 0 ? (minCharsSaved / jsonMinText.length) * 100 : 0;
    const linesSaved = jsonLines - bejsonLines;
    const linesSavedPct = jsonLines > 0 ? (linesSaved / jsonLines) * 100 : 0;

    // LLM Token Estimation (~4 chars/token on minified payload)
    const cpt = COST_BASELINES.charsPerToken;
    const bejsonEstTokens = Math.ceil(bejsonMinText.length / cpt);
    const jsonEstTokens = Math.ceil(jsonMinText.length / cpt);
    const estTokenLoss = jsonEstTokens - bejsonEstTokens;
    const estTokenLossPct = jsonEstTokens > 0 ? (estTokenLoss / jsonEstTokens) * 100 : 0;
    const estTokensBurnedByRepetitiveKeys = Math.ceil(jTree.repetitiveKeyWasteChars / cpt);

    const scale = COST_BASELINES.scaleRequests;
    const bejsonLlmCostPer1M = (bejsonEstTokens * scale / 1000000) * COST_BASELINES.usdPerMillionInputTokens;
    const jsonLlmCostPer1M = (jsonEstTokens * scale / 1000000) * COST_BASELINES.usdPerMillionInputTokens;
    const llmCostSavedPer1M = jsonLlmCostPer1M - bejsonLlmCostPer1M;

    // Cloud Infrastructure & Key-Value Lookup / Egress Costs (at 1M operations)
    const gbDiv = 1024 * 1024 * 1024;
    const bejsonEgressGbPer1M = (bejsonMinBytes * scale) / gbDiv;
    const jsonEgressGbPer1M = (jsonMinBytes * scale) / gbDiv;
    const bejsonEgressCostPer1M = bejsonEgressGbPer1M * COST_BASELINES.usdPerGbCloudEgress;
    const jsonEgressCostPer1M = jsonEgressGbPer1M * COST_BASELINES.usdPerGbCloudEgress;
    const egressCostSavedPer1M = jsonEgressCostPer1M - bejsonEgressCostPer1M;

    // Cloud KV Billing Units (1KB Write Units, 4KB Read Units)
    const bejsonWcuPerDoc = Math.max(1, Math.ceil(bejsonMinBytes / 1024));
    const jsonWcuPerDoc = Math.max(1, Math.ceil(jsonMinBytes / 1024));
    const bejsonRcuPerDoc = Math.max(1, Math.ceil(bejsonMinBytes / 4096));
    const jsonRcuPerDoc = Math.max(1, Math.ceil(jsonMinBytes / 4096));

    const bejsonKvWriteCostPer1M = bejsonWcuPerDoc * COST_BASELINES.usdPerMillionKvWriteUnits1KB;
    const jsonKvWriteCostPer1M = jsonWcuPerDoc * COST_BASELINES.usdPerMillionKvWriteUnits1KB;
    const kvWriteCostSavedPer1M = jsonKvWriteCostPer1M - bejsonKvWriteCostPer1M;

    const bejsonKvReadCostPer1M = bejsonRcuPerDoc * COST_BASELINES.usdPerMillionKvReadUnits4KB;
    const jsonKvReadCostPer1M = jsonRcuPerDoc * COST_BASELINES.usdPerMillionKvReadUnits4KB;
    const kvReadCostSavedPer1M = jsonKvReadCostPer1M - bejsonKvReadCostPer1M;

    const bejsonStorageCostPer1M = bejsonEgressGbPer1M * COST_BASELINES.usdPerGbMonthKvStorage;
    const jsonStorageCostPer1M = jsonEgressGbPer1M * COST_BASELINES.usdPerGbMonthKvStorage;
    const storageCostSavedPer1M = jsonStorageCostPer1M - bejsonStorageCostPer1M;

    const totalCloudInfraBejson = bejsonEgressCostPer1M + bejsonKvWriteCostPer1M + bejsonKvReadCostPer1M + bejsonStorageCostPer1M;
    const totalCloudInfraJson = jsonEgressCostPer1M + jsonKvWriteCostPer1M + jsonKvReadCostPer1M + jsonStorageCostPer1M;
    const totalCloudInfraSaved = totalCloudInfraJson - totalCloudInfraBejson;

    // Runtime Key Hash/Lookup Ops: BEJSON compiles Fields[] once (O(1) map), JSON binds every repeated key
    const bejsonKeyLookups = (cleanBejsonDoc.Fields || []).length;
    const jsonKeyLookups = jTree.keyCount;
    const redundantKeyLookupsAvoided = jsonKeyLookups - bejsonKeyLookups;

    return {
      assumptions: Object.assign({}, COST_BASELINES),
      bejson: Object.assign(
        {
          charsUsed: bejsonChars,
          minifiedChars: bejsonMinText.length,
          minifiedBytes: bejsonMinBytes,
          linesUsed: bejsonLines
        },
        bTree
      ),
      json: Object.assign(
        {
          charsUsed: jsonChars,
          minifiedChars: jsonMinText.length,
          minifiedBytes: jsonMinBytes,
          linesUsed: jsonLines
        },
        jTree
      ),
      savings: {
        charsSaved: charsSaved,
        charsSavedPct: charsSavedPct,
        minifiedCharsSaved: minCharsSaved,
        minifiedCharsSavedPct: minCharsSavedPct,
        bytesSaved: jsonMinBytes - bejsonMinBytes,
        linesSaved: linesSaved,
        linesSavedPct: linesSavedPct,
        repetitiveKeyWasteInJson: jTree.repetitiveKeyWasteChars,
        repetitiveKeyWasteInBejson: bTree.repetitiveKeyWasteChars,
        repetitiveKeyWasteAvoided: jTree.repetitiveKeyWasteChars - bTree.repetitiveKeyWasteChars,
        redundantKeyCountInJson: jTree.redundantKeyOccurrences
      },
      tokens: {
        bejsonEstTokens: bejsonEstTokens,
        jsonEstTokens: jsonEstTokens,
        estTokenLoss: estTokenLoss,
        estTokenLossPct: estTokenLossPct,
        estTokensBurnedByRepetitiveKeys: estTokensBurnedByRepetitiveKeys,
        bejsonLlmCostPer1M: bejsonLlmCostPer1M,
        jsonLlmCostPer1M: jsonLlmCostPer1M,
        llmCostSavedPer1M: llmCostSavedPer1M
      },
      cloud: {
        bejsonKeyLookups: bejsonKeyLookups,
        jsonKeyLookups: jsonKeyLookups,
        redundantKeyLookupsAvoided: redundantKeyLookupsAvoided,
        bejsonEgressGbPer1M: bejsonEgressGbPer1M,
        jsonEgressGbPer1M: jsonEgressGbPer1M,
        bejsonEgressCostPer1M: bejsonEgressCostPer1M,
        jsonEgressCostPer1M: jsonEgressCostPer1M,
        egressCostSavedPer1M: egressCostSavedPer1M,
        bejsonWcuPerDoc: bejsonWcuPerDoc,
        jsonWcuPerDoc: jsonWcuPerDoc,
        bejsonRcuPerDoc: bejsonRcuPerDoc,
        jsonRcuPerDoc: jsonRcuPerDoc,
        bejsonKvWriteCostPer1M: bejsonKvWriteCostPer1M,
        jsonKvWriteCostPer1M: jsonKvWriteCostPer1M,
        kvWriteCostSavedPer1M: kvWriteCostSavedPer1M,
        bejsonKvReadCostPer1M: bejsonKvReadCostPer1M,
        jsonKvReadCostPer1M: jsonKvReadCostPer1M,
        kvReadCostSavedPer1M: kvReadCostSavedPer1M,
        bejsonStorageCostPer1M: bejsonStorageCostPer1M,
        jsonStorageCostPer1M: jsonStorageCostPer1M,
        storageCostSavedPer1M: storageCostSavedPer1M,
        totalCloudInfraBejson: totalCloudInfraBejson,
        totalCloudInfraJson: totalCloudInfraJson,
        totalCloudInfraSaved: totalCloudInfraSaved
      }
    };
  }

  function _escHtml(s) {
    return String(s === undefined || s === null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function _fmtInt(n) {
    return Math.round(n || 0).toLocaleString("en-US");
  }

  function _fmtDec(n, d) {
    return Number(n || 0).toFixed(d === undefined ? 2 : d);
  }

  function _fmtUsd(n) {
    const abs = Math.abs(n || 0);
    const sign = n < 0 ? "-" : "";
    return sign + "$" + abs.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  /**
   * Generates a standalone, zero-dependency, print-ready HTML presentation report
   * focusing on BEJSON 105 savings, Standard JSON waste, token loss, and cloud KV costs.
   */
  function generateHtmlPresentation(result, docTitle) {
    if (!result || !result.ok || !result.metrics) {
      throw new Error("Cannot export HTML presentation without a valid translated result.");
    }
    const m = result.metrics;
    const b = m.bejson;
    const j = m.json;
    const s = m.savings;
    const t = m.tokens;
    const c = m.cloud;
    const a = m.assumptions;
    const meta = result.meta || {};
    const title = docTitle || "BEJSON 105 Efficiency Report";
    const generatedAt = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";

    const maxBytes = Math.max(b.minifiedBytes, j.minifiedBytes, 1);
    const bBytesBar = Math.max(4, Math.round((b.minifiedBytes / maxBytes) * 100));
    const jBytesBar = Math.max(4, Math.round((j.minifiedBytes / maxBytes) * 100));

    const maxTok = Math.max(t.bejsonEstTokens, t.jsonEstTokens, 1);
    const bTokBar = Math.max(4, Math.round((t.bejsonEstTokens / maxTok) * 100));
    const jTokBar = Math.max(4, Math.round((t.jsonEstTokens / maxTok) * 100));

    return [
      "<!DOCTYPE html>",
      '<html lang="en">',
      "<head>",
      '  <meta charset="UTF-8">',
      '  <meta name="viewport" content="width=device-width, initial-scale=1.0">',
      "  <title>" + _escHtml(title) + "</title>",
      "  <style>",
      "    :root { --bg:#000000; --surface:#0B0B0B; --ctrl:#121212; --fg:#FFFFFF; --muted:#B8B8B8; --accent:#DE2626; --line:#1E1E1E; }",
      "    *, *::before, *::after { box-sizing:border-box; border-radius:0 !important; }",
      '    body { margin:0; padding:0; background:var(--bg); color:var(--fg); font-family:"Inter",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; font-size:14px; line-height:1.5; }',
      "    .deck { max-width:980px; margin:0 auto; padding:28px 20px 48px; display:flex; flex-direction:column; gap:24px; }",
      "    .slide { background:var(--surface); padding:24px; border-left:2px solid var(--accent); }",
      "    .slide-neutral { background:var(--surface); padding:24px; }",
      "    h1 { margin:0 0 6px; font-size:22px; font-weight:700; }",
      "    h2 { margin:0 0 14px; font-size:16px; font-weight:700; padding-bottom:6px; border-bottom:1px solid var(--line); }",
      "    .meta { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:12px; color:var(--muted); }",
      "    .grid-4 { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }",
      "    .stat { background:var(--ctrl); padding:14px; }",
      "    .stat-label { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:11px; color:var(--muted); text-transform:uppercase; }",
      "    .stat-val { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:20px; font-weight:700; margin-top:4px; }",
      "    .stat-sub { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:11px; color:var(--muted); margin-top:4px; }",
      "    .bar-group { display:flex; flex-direction:column; gap:12px; }",
      "    .bar-row { display:flex; flex-direction:column; gap:4px; }",
      "    .bar-head { display:flex; justify-content:space-between; font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:12px; }",
      "    .track { width:100%; height:14px; background:var(--ctrl); display:flex; }",
      "    .fill-fg { height:100%; background:var(--fg); }",
      "    .fill-accent { height:100%; background:var(--accent); }",
      "    .table-wrap { width:100%; overflow-x:auto; }",
      "    table { width:100%; min-width:560px; border-collapse:collapse; font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:12px; }",
      "    th, td { text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); }",
      "    th { background:var(--ctrl); font-weight:700; }",
      "    th.num, td.num { text-align:right; white-space:nowrap; }",
      "    tr.group td { background:var(--bg); font-weight:700; color:var(--muted); text-transform:uppercase; font-size:11px; }",
      "    tr.total td { background:var(--ctrl); font-weight:700; border-top:1px solid var(--accent); }",
      "    .notes { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:12px; color:var(--muted); }",
      "    @media (max-width:768px) { .grid-4 { grid-template-columns:repeat(2,1fr); } }",
      "    @media print { body { background:#FFFFFF; color:#000000; } .slide, .slide-neutral, .stat, th, tr.total td { background:#FFFFFF; color:#000000; border-color:#CCCCCC; } .fill-fg { background:#111111; } }",
      "  </style>",
      "</head>",
      "<body>",
      '  <div class="deck">',
      '    <section class="slide">',
      "      <h1>" + _escHtml(title) + "</h1>",
      '      <div class="meta">Format: BEJSON ' + _escHtml(meta.formatVersion || "105") +
             " | Entity: " + _escHtml((meta.recordsType || []).join(", ")) +
             " | Fields: " + _fmtInt(meta.fieldCount) +
             " | Records: " + _fmtInt(meta.recordCount) +
             " | Generated: " + _escHtml(generatedAt) + "</div>",
      "    </section>",
      '    <section class="slide-neutral">',
      "      <h2>BEJSON Savings vs Standard JSON Waste</h2>",
      '      <div class="grid-4">',
      '        <div class="stat"><div class="stat-label">Payload Saved (Minified)</div><div class="stat-val">' + _fmtDec(s.minifiedCharsSavedPct, 1) + '%</div><div class="stat-sub">' + _fmtInt(s.minifiedCharsSaved) + " chars saved</div></div>",
      '        <div class="stat"><div class="stat-label">JSON Key Waste</div><div class="stat-val">' + _fmtInt(s.repetitiveKeyWasteInJson) + ' ch</div><div class="stat-sub">' + _fmtInt(s.redundantKeyCountInJson) + " repeated keys</div></div>",
      '        <div class="stat"><div class="stat-label">Est. Token Loss (JSON)</div><div class="stat-val">' + _fmtInt(t.estTokenLoss) + ' tok</div><div class="stat-sub">' + _fmtUsd(t.llmCostSavedPer1M) + " / 1M calls</div></div>",
      '        <div class="stat"><div class="stat-label">Cloud Infra Saved / 1M</div><div class="stat-val">' + _fmtUsd(c.totalCloudInfraSaved) + '</div><div class="stat-sub">' + _fmtInt(c.redundantKeyLookupsAvoided) + " lookups avoided/doc</div></div>",
      "      </div>",
      "    </section>",
      '    <section class="slide-neutral">',
      "      <h2>Payload, Token &amp; Key-Spend Comparison</h2>",
      '      <div class="bar-group">',
      '        <div class="bar-row"><div class="bar-head"><span>Minified Payload (Bytes)</span><span>BEJSON ' + _fmtInt(b.minifiedBytes) + " B vs JSON " + _fmtInt(j.minifiedBytes) + ' B</span></div><div class="track"><div class="fill-fg" style="width:' + bBytesBar + '%"></div></div><div class="track"><div class="fill-accent" style="width:' + jBytesBar + '%"></div></div></div>',
      '        <div class="bar-row"><div class="bar-head"><span>Estimated LLM Tokens (~4 chars/tok)</span><span>BEJSON ' + _fmtInt(t.bejsonEstTokens) + " tok vs JSON " + _fmtInt(t.jsonEstTokens) + ' tok</span></div><div class="track"><div class="fill-fg" style="width:' + bTokBar + '%"></div></div><div class="track"><div class="fill-accent" style="width:' + jTokBar + '%"></div></div></div>',
      '        <div class="bar-row"><div class="bar-head"><span>BEJSON Key vs Value Spend</span><span>' + _fmtDec(b.keySpendPct, 1) + "% Keys / " + _fmtDec(b.valueSpendPct, 1) + '% Values</span></div><div class="track"><div class="fill-accent" style="width:' + _fmtDec(b.keySpendPct, 1) + '%"></div><div class="fill-fg" style="width:' + _fmtDec(b.valueSpendPct, 1) + '%"></div></div></div>',
      '        <div class="bar-row"><div class="bar-head"><span>Standard JSON Key vs Value Spend</span><span>' + _fmtDec(j.keySpendPct, 1) + "% Keys / " + _fmtDec(j.valueSpendPct, 1) + '% Values</span></div><div class="track"><div class="fill-accent" style="width:' + _fmtDec(j.keySpendPct, 1) + '%"></div><div class="fill-fg" style="width:' + _fmtDec(j.valueSpendPct, 1) + '%"></div></div></div>',
      "      </div>",
      "    </section>",
      '    <section class="slide-neutral">',
      "      <h2>Complete Metrics Breakdown</h2>",
      '      <div class="table-wrap"><table><thead><tr><th>Metric</th><th class="num">BEJSON 105</th><th class="num">Standard JSON</th><th class="num">JSON Waste / BEJSON Savings</th></tr></thead><tbody>',
      '        <tr class="group"><td colspan="4">Structural &amp; Key/Value Efficiency</td></tr>',
      "        <tr><td>Characters Used (Displayed)</td><td class=\"num\">" + _fmtInt(b.charsUsed) + "</td><td class=\"num\">" + _fmtInt(j.charsUsed) + "</td><td class=\"num\">" + _fmtInt(s.charsSaved) + " chars (" + _fmtDec(s.charsSavedPct, 1) + "%)</td></tr>",
      "        <tr><td>Characters Used (Minified)</td><td class=\"num\">" + _fmtInt(b.minifiedChars) + "</td><td class=\"num\">" + _fmtInt(j.minifiedChars) + "</td><td class=\"num\">" + _fmtInt(s.minifiedCharsSaved) + " chars (" + _fmtDec(s.minifiedCharsSavedPct, 1) + "%)</td></tr>",
      "        <tr><td>UTF-8 Payload Size (Minified)</td><td class=\"num\">" + _fmtInt(b.minifiedBytes) + " B</td><td class=\"num\">" + _fmtInt(j.minifiedBytes) + " B</td><td class=\"num\">" + _fmtInt(s.bytesSaved) + " B saved</td></tr>",
      "        <tr><td>Lines Used</td><td class=\"num\">" + _fmtInt(b.linesUsed) + "</td><td class=\"num\">" + _fmtInt(j.linesUsed) + "</td><td class=\"num\">" + _fmtInt(s.linesSaved) + " lines (" + _fmtDec(s.linesSavedPct, 1) + "%)</td></tr>",
      "        <tr><td>Characters Used per Key</td><td class=\"num\">" + _fmtDec(b.charsPerKey, 2) + "</td><td class=\"num\">" + _fmtDec(j.charsPerKey, 2) + "</td><td class=\"num\">" + _fmtInt(j.keyChars - b.keyChars) + " key chars saved</td></tr>",
      "        <tr><td>Characters Used per Value</td><td class=\"num\">" + _fmtDec(b.charsPerValue, 2) + "</td><td class=\"num\">" + _fmtDec(j.charsPerValue, 2) + "</td><td class=\"num\">" + _fmtInt(j.valueChars - b.valueChars) + " value chars delta</td></tr>",
      "        <tr><td>Key-to-Value Spend Ratio</td><td class=\"num\">" + _fmtDec(b.keyToValueRatio, 2) + " : 1</td><td class=\"num\">" + _fmtDec(j.keyToValueRatio, 2) + " : 1</td><td class=\"num\">" + _fmtDec(j.keySpendPct - b.keySpendPct, 1) + "% less key spend</td></tr>",
      "        <tr><td>Repetitive Key Waste</td><td class=\"num\">" + _fmtInt(b.repetitiveKeyWasteChars) + " chars</td><td class=\"num\">" + _fmtInt(j.repetitiveKeyWasteChars) + " chars</td><td class=\"num\">" + _fmtInt(s.repetitiveKeyWasteAvoided) + " chars avoided</td></tr>",
      '        <tr class="group"><td colspan="4">Estimated LLM Token Loss (~' + a.charsPerToken + " chars/token, $" + _fmtDec(a.usdPerMillionInputTokens, 2) + "/1M tokens)</td></tr>",
      "        <tr><td>Estimated Tokens per Document</td><td class=\"num\">" + _fmtInt(t.bejsonEstTokens) + "</td><td class=\"num\">" + _fmtInt(t.jsonEstTokens) + "</td><td class=\"num\">" + _fmtInt(t.estTokenLoss) + " tokens lost (" + _fmtDec(t.estTokenLossPct, 1) + "%)</td></tr>",
      "        <tr><td>Tokens Burned by Repetitive Keys</td><td class=\"num\">0 (schema once)</td><td class=\"num\">" + _fmtInt(t.estTokensBurnedByRepetitiveKeys) + "</td><td class=\"num\">" + _fmtInt(t.estTokensBurnedByRepetitiveKeys) + " tokens wasted/doc</td></tr>",
      "        <tr><td>LLM Input Token Cost (per 1M Calls)</td><td class=\"num\">" + _fmtUsd(t.bejsonLlmCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(t.jsonLlmCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(t.llmCostSavedPer1M) + " saved</td></tr>",
      '        <tr class="group"><td colspan="4">Cloud Infrastructure &amp; Key-Value Lookup Costs (per 1M Operations)</td></tr>',
      "        <tr><td>Key Bindings / Lookups per Doc</td><td class=\"num\">" + _fmtInt(c.bejsonKeyLookups) + " (O(1) map)</td><td class=\"num\">" + _fmtInt(c.jsonKeyLookups) + "</td><td class=\"num\">" + _fmtInt(c.redundantKeyLookupsAvoided) + " lookups avoided</td></tr>",
      "        <tr><td>Cloud Egress Volume (per 1M Req)</td><td class=\"num\">" + _fmtDec(c.bejsonEgressGbPer1M, 3) + " GB</td><td class=\"num\">" + _fmtDec(c.jsonEgressGbPer1M, 3) + " GB</td><td class=\"num\">" + _fmtDec(c.jsonEgressGbPer1M - c.bejsonEgressGbPer1M, 3) + " GB saved</td></tr>",
      "        <tr><td>Cloud Egress Cost ($" + _fmtDec(a.usdPerGbCloudEgress, 2) + "/GB)</td><td class=\"num\">" + _fmtUsd(c.bejsonEgressCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(c.jsonEgressCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(c.egressCostSavedPer1M) + " saved</td></tr>",
      "        <tr><td>KV Write Units (1 KB WCU / Doc)</td><td class=\"num\">" + _fmtInt(c.bejsonWcuPerDoc) + " WCU</td><td class=\"num\">" + _fmtInt(c.jsonWcuPerDoc) + " WCU</td><td class=\"num\">" + _fmtUsd(c.kvWriteCostSavedPer1M) + " saved / 1M writes</td></tr>",
      "        <tr><td>KV Read Units (4 KB RCU / Doc)</td><td class=\"num\">" + _fmtInt(c.bejsonRcuPerDoc) + " RCU</td><td class=\"num\">" + _fmtInt(c.jsonRcuPerDoc) + " RCU</td><td class=\"num\">" + _fmtUsd(c.kvReadCostSavedPer1M) + " saved / 1M reads</td></tr>",
      "        <tr><td>KV Storage Cost (1M Docs / Month)</td><td class=\"num\">" + _fmtUsd(c.bejsonStorageCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(c.jsonStorageCostPer1M) + "</td><td class=\"num\">" + _fmtUsd(c.storageCostSavedPer1M) + " saved / mo</td></tr>",
      '        <tr class="total"><td>Total Cloud Infra + LLM Savings (per 1M Ops)</td><td class="num">' + _fmtUsd(c.totalCloudInfraBejson + t.bejsonLlmCostPer1M) + '</td><td class="num">' + _fmtUsd(c.totalCloudInfraJson + t.jsonLlmCostPer1M) + '</td><td class="num">' + _fmtUsd(c.totalCloudInfraSaved + t.llmCostSavedPer1M) + " saved</td></tr>",
      "      </tbody></table></div>",
      "    </section>",
      '    <footer class="notes">Estimation Baselines: ' +
             a.charsPerToken + " chars/token (minified payload), $" + _fmtDec(a.usdPerMillionInputTokens, 2) + "/1M input tokens, $" +
             _fmtDec(a.usdPerGbCloudEgress, 2) + "/GB cloud egress, $" + _fmtDec(a.usdPerMillionKvWriteUnits1KB, 2) + "/1M 1KB KV writes, $" +
             _fmtDec(a.usdPerMillionKvReadUnits4KB, 2) + "/1M 4KB KV reads, $" + _fmtDec(a.usdPerGbMonthKvStorage, 2) + "/GB-month KV storage. Generated by BEJSON 105 Converter (BEJSONCore R" + _escHtml(meta.coreReleaseVersion || 310) + ").</footer>",
      "  </div>",
      "</body>",
      "</html>"
    ].join("\n");
  }


  /**
   * Generates a clean, standalone Markdown (.md) efficiency report covering
   * structural savings, repetitive key waste, LLM token loss, and cloud KV costs.
   */
  function generateMarkdownReport(result, docTitle) {
    if (!result || !result.ok || !result.metrics) {
      throw new Error("Cannot export Markdown report without a valid translated result.");
    }
    const m = result.metrics;
    const b = m.bejson;
    const j = m.json;
    const s = m.savings;
    const t = m.tokens;
    const c = m.cloud;
    const a = m.assumptions;
    const meta = result.meta || {};
    const title = docTitle || "BEJSON 105 Efficiency Report";
    const generatedAt = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";

    return [
      "# " + title,
      "",
      "- **Source Format:** BEJSON " + (meta.formatVersion || "105"),
      "- **Records Type:** " + (meta.recordsType || []).join(", "),
      "- **Fields:** " + _fmtInt(meta.fieldCount) + " | **Records:** " + _fmtInt(meta.recordCount),
      "- **Generated:** " + generatedAt,
      "",
      "## Summary",
      "",
      "- **Minified Payload Saved:** " + _fmtInt(s.minifiedCharsSaved) + " chars (" + _fmtDec(s.minifiedCharsSavedPct, 1) + "%)",
      "- **Standard JSON Repetitive Key Waste:** " + _fmtInt(s.repetitiveKeyWasteInJson) + " chars (" + _fmtInt(s.redundantKeyCountInJson) + " repeated keys)",
      "- **Estimated LLM Token Loss (JSON):** " + _fmtInt(t.estTokenLoss) + " tokens/doc (" + _fmtUsd(t.llmCostSavedPer1M) + " saved per 1M calls)",
      "- **Cloud Infra + LLM Savings (per 1M Ops):** " + _fmtUsd(c.totalCloudInfraSaved + t.llmCostSavedPer1M),
      "",
      "## Complete Metrics Comparison",
      "",
      "| Metric | BEJSON 105 | Standard JSON | JSON Waste / BEJSON Savings |",
      "| :--- | ---: | ---: | ---: |",
      "| **Characters Used (Displayed)** | " + _fmtInt(b.charsUsed) + " | " + _fmtInt(j.charsUsed) + " | " + _fmtInt(s.charsSaved) + " chars (" + _fmtDec(s.charsSavedPct, 1) + "%) |",
      "| **Characters Used (Minified)** | " + _fmtInt(b.minifiedChars) + " | " + _fmtInt(j.minifiedChars) + " | " + _fmtInt(s.minifiedCharsSaved) + " chars (" + _fmtDec(s.minifiedCharsSavedPct, 1) + "%) |",
      "| **UTF-8 Payload Size (Minified)** | " + _fmtInt(b.minifiedBytes) + " B | " + _fmtInt(j.minifiedBytes) + " B | " + _fmtInt(s.bytesSaved) + " B saved |",
      "| **Lines Used** | " + _fmtInt(b.linesUsed) + " | " + _fmtInt(j.linesUsed) + " | " + _fmtInt(s.linesSaved) + " lines (" + _fmtDec(s.linesSavedPct, 1) + "%) |",
      "| **Characters Used per Key (Avg)** | " + _fmtDec(b.charsPerKey, 2) + " | " + _fmtDec(j.charsPerKey, 2) + " | " + _fmtInt(j.keyChars - b.keyChars) + " key chars saved |",
      "| **Characters Used per Value (Avg)** | " + _fmtDec(b.charsPerValue, 2) + " | " + _fmtDec(j.charsPerValue, 2) + " | " + _fmtInt(j.valueChars - b.valueChars) + " val chars delta |",
      "| **Key-to-Value Spend Ratio** | " + _fmtDec(b.keyToValueRatio, 2) + " : 1 (" + _fmtDec(b.keySpendPct, 1) + "% / " + _fmtDec(b.valueSpendPct, 1) + "%) | " + _fmtDec(j.keyToValueRatio, 2) + " : 1 (" + _fmtDec(j.keySpendPct, 1) + "% / " + _fmtDec(j.valueSpendPct, 1) + "%) | " + _fmtDec(j.keySpendPct - b.keySpendPct, 1) + "% less key spend |",
      "| **Repetitive Key Waste** | " + _fmtInt(b.repetitiveKeyWasteChars) + " chars | " + _fmtInt(j.repetitiveKeyWasteChars) + " chars | " + _fmtInt(s.repetitiveKeyWasteAvoided) + " chars avoided |",
      "| **Estimated Tokens per Document** | " + _fmtInt(t.bejsonEstTokens) + " tok | " + _fmtInt(t.jsonEstTokens) + " tok | " + _fmtInt(t.estTokenLoss) + " tok lost (" + _fmtDec(t.estTokenLossPct, 1) + "%) |",
      "| **Tokens Burned on Repetitive Keys** | 0 tok | " + _fmtInt(t.estTokensBurnedByRepetitiveKeys) + " tok | " + _fmtInt(t.estTokensBurnedByRepetitiveKeys) + " tok wasted/doc |",
      "| **LLM Token Cost (per 1M Calls)** | " + _fmtUsd(t.bejsonLlmCostPer1M) + " | " + _fmtUsd(t.jsonLlmCostPer1M) + " | " + _fmtUsd(t.llmCostSavedPer1M) + " saved |",
      "| **Key Lookups / Bindings per Doc** | " + _fmtInt(c.bejsonKeyLookups) + " (O(1) map) | " + _fmtInt(c.jsonKeyLookups) + " | " + _fmtInt(c.redundantKeyLookupsAvoided) + " lookups avoided |",
      "| **Cloud Egress Volume (per 1M Req)** | " + _fmtDec(c.bejsonEgressGbPer1M, 3) + " GB | " + _fmtDec(c.jsonEgressGbPer1M, 3) + " GB | " + _fmtDec(c.jsonEgressGbPer1M - c.bejsonEgressGbPer1M, 3) + " GB saved |",
      "| **Cloud Egress Cost ($" + _fmtDec(a.usdPerGbCloudEgress, 2) + "/GB)** | " + _fmtUsd(c.bejsonEgressCostPer1M) + " | " + _fmtUsd(c.jsonEgressCostPer1M) + " | " + _fmtUsd(c.egressCostSavedPer1M) + " saved |",
      "| **KV Write Units (1 KB WCU / Doc)** | " + _fmtInt(c.bejsonWcuPerDoc) + " WCU (" + _fmtUsd(c.bejsonKvWriteCostPer1M) + ") | " + _fmtInt(c.jsonWcuPerDoc) + " WCU (" + _fmtUsd(c.jsonKvWriteCostPer1M) + ") | " + _fmtUsd(c.kvWriteCostSavedPer1M) + " saved |",
      "| **KV Read Units (4 KB RCU / Doc)** | " + _fmtInt(c.bejsonRcuPerDoc) + " RCU (" + _fmtUsd(c.bejsonKvReadCostPer1M) + ") | " + _fmtInt(c.jsonRcuPerDoc) + " RCU (" + _fmtUsd(c.jsonKvReadCostPer1M) + ") | " + _fmtUsd(c.kvReadCostSavedPer1M) + " saved |",
      "| **KV Storage Cost (1M Docs / Month)** | " + _fmtUsd(c.bejsonStorageCostPer1M) + " | " + _fmtUsd(c.jsonStorageCostPer1M) + " | " + _fmtUsd(c.storageCostSavedPer1M) + " saved/mo |",
      "| **Total Cloud Infra + LLM Savings (per 1M Ops)** | " + _fmtUsd(c.totalCloudInfraBejson + t.bejsonLlmCostPer1M) + " | " + _fmtUsd(c.totalCloudInfraJson + t.jsonLlmCostPer1M) + " | **" + _fmtUsd(c.totalCloudInfraSaved + t.llmCostSavedPer1M) + " saved** |",
      "",
      "## Estimation Baselines",
      "",
      "~" + a.charsPerToken + " chars/token (minified payload), $" + _fmtDec(a.usdPerMillionInputTokens, 2) + "/1M input tokens, $" + _fmtDec(a.usdPerGbCloudEgress, 2) + "/GB cloud egress, $" + _fmtDec(a.usdPerMillionKvWriteUnits1KB, 2) + "/1M 1KB KV writes, $" + _fmtDec(a.usdPerMillionKvReadUnits4KB, 2) + "/1M 4KB KV reads, $" + _fmtDec(a.usdPerGbMonthKvStorage, 2) + "/GB-month KV storage."
    ].join("\n") + "\n";
  }

  function translateBejson105ToJson(input, opts) {
    const options = Object.assign(
      {
        includeRecordUuid: true,
        omitNullForeignFields: true,
        expandNestedBejson: true,
        outputMode: "array",
        indent: 2
      },
      opts || {}
    );

    const core = _getCore(options.core);

    let doc;
    try {
      doc = typeof input === "string" ? core.parse_json(input) : input;
    } catch (err) {
      return {
        ok: false,
        data: null,
        jsonText: "",
        metrics: null,
        meta: null,
        errors: ["Parse failure: " + (err && err.message ? err.message : String(err))],
        warnings: []
      };
    }

    if (!doc || typeof doc !== "object" || Array.isArray(doc)) {
      return {
        ok: false,
        data: null,
        jsonText: "",
        metrics: null,
        meta: null,
        errors: ["Input must be a valid BEJSON 105 JSON object."],
        warnings: []
      };
    }

    const formatVersion = String(doc.Format_Version || "");
    if (!SUPPORTED_105_VERSIONS.has(formatVersion)) {
      return {
        ok: false,
        data: null,
        jsonText: "",
        metrics: null,
        meta: { formatVersion: formatVersion || "unknown" },
        errors: [
          "Unsupported Format_Version '" +
            (formatVersion || "missing") +
            "'. This translator requires a valid BEJSON 105-series file (105, 105a, or 105db)."
        ],
        warnings: []
      };
    }

    const validation = core.validate_bejson(doc);
    const integrity = core.bejson_core_verify_105_integrity(doc);
    const allErrors = [];
    if (validation && Array.isArray(validation.errors)) {
      allErrors.push.apply(allErrors, validation.errors);
    }
    if (integrity && !integrity.ok && Array.isArray(integrity.errors)) {
      for (const e of integrity.errors) {
        if (!allErrors.includes(e)) allErrors.push(e);
      }
    }

    const warnings = validation && Array.isArray(validation.warnings) ? validation.warnings : [];

    if (!validation || !validation.valid || !integrity || !integrity.ok) {
      return {
        ok: false,
        data: null,
        jsonText: "",
        metrics: null,
        meta: {
          formatVersion: formatVersion,
          recordsType: doc.Records_Type || [],
          fieldCount: Array.isArray(doc.Fields) ? doc.Fields.length : 0,
          recordCount: Array.isArray(doc.Values) ? doc.Values.length : 0
        },
        errors: allErrors.length ? allErrors : ["BEJSON 105 validation failed."],
        warnings: warnings
      };
    }

    const records = _translateRows(doc, options, core, 0);
    const customHeaders = _extractCustomHeaders(doc);

    let outputData;
    if (options.outputMode === "envelope") {
      outputData = {
        source_format: "BEJSON " + formatVersion,
        records_type: doc.Records_Type,
        record_count: records.length,
        metadata: customHeaders,
        schema: (doc.Fields || []).map(function (f) {
          const entry = {
            name: f.name,
            type: f.type,
            field_uuid: f.field_uuid
          };
          if (f.Record_Type_Parent) entry.Record_Type_Parent = f.Record_Type_Parent;
          if (f.fk_target_entity) entry.fk_target_entity = f.fk_target_entity;
          return entry;
        }),
        records: records
      };
    } else if (options.outputMode === "grouped" && formatVersion === "105db") {
      outputData = _groupByParent(records);
    } else {
      outputData = records;
    }

    const indentVal = Number(options.indent);
    const jsonText =
      indentVal > 0 ? JSON.stringify(outputData, null, indentVal) : JSON.stringify(outputData);
    const rawBejsonText =
      typeof input === "string"
        ? input
        : indentVal > 0
          ? JSON.stringify(_stripInternalKeys(doc), null, indentVal)
          : JSON.stringify(_stripInternalKeys(doc));

    const metrics = computeEfficiencyMetrics(rawBejsonText, doc, jsonText, outputData, indentVal);

    return {
      ok: true,
      data: outputData,
      records: records,
      jsonText: jsonText,
      metrics: metrics,
      meta: {
        formatVersion: formatVersion,
        recordsType: doc.Records_Type || [],
        fieldCount: (doc.Fields || []).length,
        recordCount: records.length,
        customHeaderCount: Object.keys(customHeaders).length,
        coreReleaseVersion: core.RELEASE_VERSION
      },
      errors: [],
      warnings: warnings
    };
  }

  return {
    SUPPORTED_105_VERSIONS: Array.from(SUPPORTED_105_VERSIONS),
    COST_BASELINES: COST_BASELINES,
    translateBejson105ToJson: translateBejson105ToJson,
    computeEfficiencyMetrics: computeEfficiencyMetrics,
    generateHtmlPresentation: generateHtmlPresentation,
    generateMarkdownReport: generateMarkdownReport
  };
});
