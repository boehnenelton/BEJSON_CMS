/**
 * Minimal Vanilla JS Controller for BEJSON 105 to JSON Converter.
 */
(function () {
  "use strict";

  function _mkUuid(prefixHex, idx) {
    return prefixHex + "-4000-8000-" + String(idx).padStart(12, "0");
  }

  function buildTelemetrySample(rowCount) {
    const values = [];
    for (let i = 1; i <= rowCount; i++) {
      values.push([
        _mkUuid("d4000001-4444", i),
        "n" + i,
        Number((20.5 + (i % 7) * 0.4).toFixed(1)),
        40 + (i % 25),
        i % 6 !== 0,
        i % 4
      ]);
    }
    return {
      Format: "BEJSON",
      Format_Version: "105",
      Format_Creator: "Elton Boehnen",
      Records_Type: ["TelemetryReading"],
      Fields: [
        { name: "device_cluster_node_identifier", type: "string", field_uuid: "44444444-4444-4444-8444-444444444401" },
        { name: "ambient_temperature_celsius", type: "number", field_uuid: "44444444-4444-4444-8444-444444444402" },
        { name: "relative_humidity_percentage", type: "integer", field_uuid: "44444444-4444-4444-8444-444444444403" },
        { name: "sensor_heartbeat_online_flag", type: "boolean", field_uuid: "44444444-4444-4444-8444-444444444404" },
        { name: "diagnostic_alert_severity_code", type: "integer", field_uuid: "44444444-4444-4444-8444-444444444405" }
      ],
      Values: values
    };
  }

  function buildWideSensorGrid(rowCount) {
    const fields = [
      { name: "telemetry_gateway_cluster_identifier", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666601" },
      { name: "primary_cpu_utilization_percentage", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666602" },
      { name: "secondary_memory_allocation_percent", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666603" },
      { name: "network_ingress_packets_per_second", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666604" },
      { name: "network_egress_packets_per_second", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666605" },
      { name: "thermal_core_temperature_celsius", type: "number", field_uuid: "66666666-6666-4666-8666-666666666606" },
      { name: "power_supply_rail_voltage_reading", type: "number", field_uuid: "66666666-6666-4666-8666-666666666607" },
      { name: "power_supply_current_milliamperes", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666608" },
      { name: "storage_nvme_queue_depth_counter", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666609" },
      { name: "storage_write_amplification_index", type: "number", field_uuid: "66666666-6666-4666-8666-666666666610" },
      { name: "cooling_fan_rotations_per_minute", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666611" },
      { name: "hardware_watchdog_heartbeat_active", type: "boolean", field_uuid: "66666666-6666-4666-8666-666666666612" },
      { name: "redundant_failover_channel_ready", type: "boolean", field_uuid: "66666666-6666-4666-8666-666666666613" },
      { name: "encryption_session_key_verified", type: "boolean", field_uuid: "66666666-6666-4666-8666-666666666614" },
      { name: "telemetry_packet_error_retry_count", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666615" },
      { name: "operational_health_status_level", type: "integer", field_uuid: "66666666-6666-4666-8666-666666666616" }
    ];
    const values = [];
    for (let i = 1; i <= rowCount; i++) {
      values.push([
        _mkUuid("f6000001-6666", i),
        i % 32,
        15 + (i % 80),
        20 + (i % 70),
        100 + (i % 900),
        80 + (i % 850),
        Number((38.0 + (i % 30) * 0.5).toFixed(1)),
        12.1,
        420 + (i % 180),
        i % 16,
        1.2,
        1800 + (i % 600),
        true,
        i % 10 !== 0,
        true,
        i % 3,
        1
      ]);
    }
    return {
      Format: "BEJSON",
      Format_Version: "105",
      Format_Creator: "Elton Boehnen",
      Records_Type: ["SensorGridFrame"],
      Fields: fields,
      Values: values
    };
  }

  function buildEnterpriseLedger(rowCount) {
    const fields = [
      { name: "accounting_ledger_transaction_code", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777701" },
      { name: "cost_center_department_identifier", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777702" },
      { name: "general_ledger_account_number", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777703" },
      { name: "gross_invoice_amount_usd_cents", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777704" },
      { name: "applicable_tax_withholding_cents", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777705" },
      { name: "net_settlement_transfer_cents", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777706" },
      { name: "fiscal_reporting_quarter_index", type: "integer", field_uuid: "77777777-7777-4777-8777-777777777707" },
      { name: "reconciliation_audit_cleared_flag", type: "boolean", field_uuid: "77777777-7777-4777-8777-777777777708" },
      { name: "automated_clearing_batch_verified", type: "boolean", field_uuid: "77777777-7777-4777-8777-777777777709" },
      { name: "currency_iso_settlement_code", type: "string", field_uuid: "77777777-7777-4777-8777-777777777710" }
    ];
    const values = [];
    for (let i = 1; i <= rowCount; i++) {
      const gross = 1000 + (i % 500) * 25;
      const tax = Math.round(gross * 0.08);
      values.push([
        _mkUuid("e7000001-7777", i),
        10000 + i,
        100 + (i % 20),
        4000 + (i % 50),
        gross,
        tax,
        gross - tax,
        (i % 4) + 1,
        i % 9 !== 0,
        true,
        "USD"
      ]);
    }
    return {
      Format: "BEJSON",
      Format_Version: "105",
      Format_Creator: "Elton Boehnen",
      Records_Type: ["LedgerEntry"],
      Fields: fields,
      Values: values
    };
  }

  const SAMPLE_FACTORIES = {
    inventory105: function () {
      return {
        stem: "sample_105_inventory_8",
        doc: {
          Format: "BEJSON",
          Format_Version: "105",
          Format_Creator: "Elton Boehnen",
          Records_Type: ["InventoryItem"],
          Fields: [
            { name: "sku", type: "string", field_uuid: "11111111-1111-4111-8111-111111111101" },
            { name: "title", type: "string", field_uuid: "11111111-1111-4111-8111-111111111102" },
            { name: "category", type: "string", field_uuid: "11111111-1111-4111-8111-111111111103" },
            { name: "quantity", type: "integer", field_uuid: "11111111-1111-4111-8111-111111111104" },
            { name: "unit_price", type: "number", field_uuid: "11111111-1111-4111-8111-111111111105" },
            { name: "in_stock", type: "boolean", field_uuid: "11111111-1111-4111-8111-111111111106" },
            { name: "tags", type: "array", field_uuid: "11111111-1111-4111-8111-111111111107" },
            { name: "specs", type: "object", field_uuid: "11111111-1111-4111-8111-111111111108" }
          ],
          Values: [
            ["a1000001-1111-4111-8111-000000000001", "SKU-105-A", "Modular Field Sensor", "Telemetry", 24, 149.95, true, ["hardware", "v2"], { weight_g: 310, voltage: 5 }],
            ["a1000001-1111-4111-8111-000000000002", "SKU-105-B", "DIN Rail Enclosure", "Hardware", 12, 34.5, true, ["enclosure", "aluminum"], { weight_g: 480, voltage: 0 }],
            ["a1000001-1111-4111-8111-000000000003", "SKU-105-C", "Thermal Probe Array", "Telemetry", 40, 89.0, true, ["sensor", "thermal"], { weight_g: 120, voltage: 3.3 }],
            ["a1000001-1111-4111-8111-000000000004", "SKU-105-D", "RS485 Bus Bridge", "Networking", 18, 62.25, true, ["serial", "industrial"], { weight_g: 195, voltage: 12 }],
            ["a1000001-1111-4111-8111-000000000005", "SKU-105-E", "Battery Backup Pack", "Power", 0, 115.0, false, ["power", "lipo"], { weight_g: 620, voltage: 12 }],
            ["a1000001-1111-4111-8111-000000000006", "SKU-105-F", "LoRa Gateway Hat", "Networking", 9, 179.5, true, ["rf", "gateway"], { weight_g: 145, voltage: 5 }],
            ["a1000001-1111-4111-8111-000000000007", "SKU-105-G", "Optical Flow Module", "Telemetry", 31, 74.0, true, ["optics", "i2c"], { weight_g: 68, voltage: 3.3 }],
            ["a1000001-1111-4111-8111-000000000008", "SKU-105-H", "Weatherproof Seal Kit", "Hardware", 65, 19.99, true, ["ip67", "gasket"], { weight_g: 90, voltage: 0 }]
          ]
        }
      };
    },
    telemetry105: function () {
      return { stem: "sample_105_telemetry_100", doc: buildTelemetrySample(100) };
    },
    metrics1000: function () {
      return { stem: "sample_105_matrix_1000", doc: buildWideSensorGrid(1000) };
    },
    ledger5000: function () {
      return { stem: "sample_105_ledger_5000", doc: buildEnterpriseLedger(5000) };
    },
    sensor10000: function () {
      return { stem: "sample_105_sensor_grid_10000", doc: buildWideSensorGrid(10000) };
    },
    config105a: function () {
      return {
        stem: "sample_105a_config",
        doc: {
          Format: "BEJSON",
          Format_Version: "105a",
          Format_Creator: "Elton Boehnen",
          Schema_Name: "ServiceConfig",
          Environment: "Production",
          Records_Type: ["ConfigEntry"],
          Fields: [
            { name: "key", type: "string", field_uuid: "22222222-2222-4222-8222-222222222201" },
            { name: "value", type: "string", field_uuid: "22222222-2222-4222-8222-222222222202" },
            { name: "priority", type: "integer", field_uuid: "22222222-2222-4222-8222-222222222203" },
            { name: "enabled", type: "boolean", field_uuid: "22222222-2222-4222-8222-222222222204" }
          ],
          Values: [
            ["b2000001-2222-4222-8222-000000000001", "api.timeout_ms", "5000", 1, true],
            ["b2000001-2222-4222-8222-000000000002", "cache.ttl_sec", "300", 2, true],
            ["b2000001-2222-4222-8222-000000000003", "debug.verbose", "false", 3, false]
          ]
        }
      };
    },
    multi105db: function () {
      return {
        stem: "sample_105db_multi",
        doc: {
          Format: "BEJSON",
          Format_Version: "105db",
          Format_Creator: "Elton Boehnen",
          Records_Type: ["Author", "Book"],
          Fields: [
            { name: "Record_Type_Parent", type: "string", field_uuid: "33333333-3333-4333-8333-333333333300" },
            { name: "full_name", type: "string", Record_Type_Parent: "Author", field_uuid: "33333333-3333-4333-8333-333333333301" },
            { name: "country", type: "string", Record_Type_Parent: "Author", field_uuid: "33333333-3333-4333-8333-333333333302" },
            { name: "book_title", type: "string", Record_Type_Parent: "Book", field_uuid: "33333333-3333-4333-8333-333333333303" },
            { name: "pages", type: "integer", Record_Type_Parent: "Book", field_uuid: "33333333-3333-4333-8333-333333333304" },
            { name: "meta", type: "object", Record_Type_Parent: "Book", field_uuid: "33333333-3333-4333-8333-333333333305" }
          ],
          Values: [
            ["Author", "c3000001-3333-4333-8333-000000000001", "Elton Boehnen", "US", null, null, null],
            ["Book", "c3000001-3333-4333-8333-000000000002", null, null, "BEJSON 105 Specification", 184, { edition: 1, format: "digital" }],
            ["Book", "c3000001-3333-4333-8333-000000000003", null, null, "MFDB Architecture Guide", 240, { edition: 2, format: "print" }]
          ]
        }
      };
    }
  };

  const el = {
    viewFile: document.getElementById("view-file"),
    viewSample: document.getElementById("view-sample"),
    btnImport: document.getElementById("btn-import"),
    fileInput: document.getElementById("file-input"),
    fileLabel: document.getElementById("file-label"),
    sampleSelect: document.getElementById("sample-select"),
    btnLoadSample: document.getElementById("btn-load-sample"),
    status: document.getElementById("status"),
    bejsonBox: document.getElementById("bejson-box"),
    jsonBox: document.getElementById("json-box"),
    metricsTbody: document.getElementById("metrics-tbody"),
    btnConvert: document.getElementById("btn-convert"),
    btnCopyBejson: document.getElementById("btn-copy-bejson"),
    btnSelectBejson: document.getElementById("btn-select-bejson"),
    btnDownload: document.getElementById("btn-download"),
    btnCopyJson: document.getElementById("btn-copy-json"),
    btnSelectJson: document.getElementById("btn-select-json"),
    btnExportHtml: document.getElementById("btn-export-html"),
    btnExportMd: document.getElementById("btn-export-md"),
    btnCopyMetrics: document.getElementById("btn-copy-metrics")
  };

  let fileStem = "bejson105_report";
  let lastResult = null;
  // For ultra-large datasets (5k-10k rows), keep full text in memory for instant export/copy
  // while capping DOM preview render if > 500,000 chars so the browser stays snappy.
  const MAX_DOM_PREVIEW_CHARS = 500000;
  let fullBejsonText = "";

  function esc(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function fmtInt(n) {
    return Math.round(n || 0).toLocaleString("en-US");
  }

  function fmtDec(n, d) {
    return Number(n || 0).toFixed(d === undefined ? 2 : d);
  }

  function fmtUsd(n) {
    const abs = Math.abs(n || 0);
    const sign = n < 0 ? "-" : "";
    return sign + "$" + abs.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtSigned(n, unit, pct) {
    const s = n > 0 ? "+" : "";
    const p = pct !== undefined ? " (" + (pct > 0 ? "+" : "") + fmtDec(pct, 1) + "%)" : "";
    return s + fmtInt(n) + " " + unit + p;
  }

  function setStatus(text, isError) {
    el.status.textContent = text;
    el.status.classList.toggle("error", !!isError);
  }

  function switchInputMode(mode) {
    const isFile = mode === "file";
    el.viewFile.classList.toggle("hidden", !isFile);
    el.viewSample.classList.toggle("hidden", isFile);
  }

  function switchTab(tab) {
    document.querySelectorAll("[data-tab]").forEach(function (btn) {
      const on = btn.getAttribute("data-tab") === tab;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
    document.querySelectorAll(".panel").forEach(function (p) {
      p.classList.toggle("active", p.id === "panel-" + tab);
    });
  }

  function renderMetrics(metrics) {
    if (!metrics) {
      el.metricsTbody.innerHTML =
        '<tr><td class="empty-cell" colspan="4">Load a BEJSON 105 file and click Convert to view metrics.</td></tr>';
      return;
    }

    const b = metrics.bejson;
    const j = metrics.json;
    const s = metrics.savings;
    const t = metrics.tokens;
    const c = metrics.cloud;
    const a = metrics.assumptions;

    const rows = [
      { group: "Structural & Key/Value Efficiency" },
      ["Characters Used (Displayed)", fmtInt(b.charsUsed), fmtInt(j.charsUsed), fmtSigned(s.charsSaved, "chars", s.charsSavedPct)],
      ["Characters Used (Minified)", fmtInt(b.minifiedChars), fmtInt(j.minifiedChars), fmtSigned(s.minifiedCharsSaved, "chars", s.minifiedCharsSavedPct)],
      ["UTF-8 Payload Size (Minified)", fmtInt(b.minifiedBytes) + " B", fmtInt(j.minifiedBytes) + " B", fmtSigned(s.bytesSaved, "B")],
      ["Lines Used", fmtInt(b.linesUsed), fmtInt(j.linesUsed), fmtSigned(s.linesSaved, "lines", s.linesSavedPct)],
      ["Characters Used per Key", fmtDec(b.charsPerKey, 2) + " (" + fmtInt(b.keyChars) + " / " + fmtInt(b.keyCount) + ")", fmtDec(j.charsPerKey, 2) + " (" + fmtInt(j.keyChars) + " / " + fmtInt(j.keyCount) + ")", fmtSigned(j.keyChars - b.keyChars, "key chars")],
      ["Characters Used per Value", fmtDec(b.charsPerValue, 2) + " (" + fmtInt(b.valueChars) + " / " + fmtInt(b.valueCount) + ")", fmtDec(j.charsPerValue, 2) + " (" + fmtInt(j.valueChars) + " / " + fmtInt(j.valueCount) + ")", fmtSigned(j.valueChars - b.valueChars, "val chars")],
      ["Key-to-Value Spend Ratio", fmtDec(b.keyToValueRatio, 2) + " : 1 (" + fmtDec(b.keySpendPct, 1) + "% / " + fmtDec(b.valueSpendPct, 1) + "%)", fmtDec(j.keyToValueRatio, 2) + " : 1 (" + fmtDec(j.keySpendPct, 1) + "% / " + fmtDec(j.valueSpendPct, 1) + "%)", fmtDec(j.keySpendPct - b.keySpendPct, 1) + "% less key spend"],
      ["Repetitive Key Waste", fmtInt(b.repetitiveKeyWasteChars) + " chars (" + fmtInt(b.redundantKeyOccurrences) + ")", fmtInt(j.repetitiveKeyWasteChars) + " chars (" + fmtInt(j.redundantKeyOccurrences) + ")", fmtSigned(s.repetitiveKeyWasteAvoided, "chars avoided")],

      { group: "Estimated LLM Token Loss (~" + a.charsPerToken + " chars/token, $" + fmtDec(a.usdPerMillionInputTokens, 2) + "/1M tokens)" },
      ["Estimated Tokens per Document", fmtInt(t.bejsonEstTokens) + " tok", fmtInt(t.jsonEstTokens) + " tok", fmtSigned(t.estTokenLoss, "tok lost", t.estTokenLossPct)],
      ["Tokens Burned on Repetitive Keys", "0 tok (schema once)", fmtInt(t.estTokensBurnedByRepetitiveKeys) + " tok", fmtInt(t.estTokensBurnedByRepetitiveKeys) + " tok wasted/doc"],
      ["LLM Token Cost (per 1M Calls)", fmtUsd(t.bejsonLlmCostPer1M), fmtUsd(t.jsonLlmCostPer1M), fmtUsd(t.llmCostSavedPer1M) + " saved"],

      { group: "Cloud Infrastructure & Key-Value Lookup Costs (per 1M Operations)" },
      ["Key Lookups / Bindings per Doc", fmtInt(c.bejsonKeyLookups) + " (O(1) map)", fmtInt(c.jsonKeyLookups), fmtInt(c.redundantKeyLookupsAvoided) + " lookups avoided"],
      ["Cloud Egress Volume (per 1M Req)", fmtDec(c.bejsonEgressGbPer1M, 3) + " GB", fmtDec(c.jsonEgressGbPer1M, 3) + " GB", fmtDec(c.jsonEgressGbPer1M - c.bejsonEgressGbPer1M, 3) + " GB saved"],
      ["Cloud Egress Cost ($" + fmtDec(a.usdPerGbCloudEgress, 2) + "/GB)", fmtUsd(c.bejsonEgressCostPer1M), fmtUsd(c.jsonEgressCostPer1M), fmtUsd(c.egressCostSavedPer1M) + " saved"],
      ["KV Write Units (1 KB WCU / Doc)", fmtInt(c.bejsonWcuPerDoc) + " WCU (" + fmtUsd(c.bejsonKvWriteCostPer1M) + ")", fmtInt(c.jsonWcuPerDoc) + " WCU (" + fmtUsd(c.jsonKvWriteCostPer1M) + ")", fmtUsd(c.kvWriteCostSavedPer1M) + " saved"],
      ["KV Read Units (4 KB RCU / Doc)", fmtInt(c.bejsonRcuPerDoc) + " RCU (" + fmtUsd(c.bejsonKvReadCostPer1M) + ")", fmtInt(c.jsonRcuPerDoc) + " RCU (" + fmtUsd(c.jsonKvReadCostPer1M) + ")", fmtUsd(c.kvReadCostSavedPer1M) + " saved"],
      ["KV Storage Cost (1M Docs / Month)", fmtUsd(c.bejsonStorageCostPer1M), fmtUsd(c.jsonStorageCostPer1M), fmtUsd(c.storageCostSavedPer1M) + " saved/mo"],

      {
        total: true,
        cells: [
          "Total Cloud Infra + LLM Savings (per 1M Ops)",
          fmtUsd(c.totalCloudInfraBejson + t.bejsonLlmCostPer1M),
          fmtUsd(c.totalCloudInfraJson + t.jsonLlmCostPer1M),
          fmtUsd(c.totalCloudInfraSaved + t.llmCostSavedPer1M) + " saved"
        ]
      }
    ];

    el.metricsTbody.innerHTML = rows
      .map(function (r) {
        if (r.group) {
          return '<tr class="group-row"><td colspan="4">' + esc(r.group) + "</td></tr>";
        }
        if (r.total) {
          return (
            '<tr class="total-row">' +
              "<td>" + esc(r.cells[0]) + "</td>" +
              '<td class="num">' + esc(r.cells[1]) + "</td>" +
              '<td class="num">' + esc(r.cells[2]) + "</td>" +
              '<td class="num accent">' + esc(r.cells[3]) + "</td>" +
            "</tr>"
          );
        }
        return (
          "<tr>" +
            "<td>" + esc(r[0]) + "</td>" +
            '<td class="num">' + esc(r[1]) + "</td>" +
            '<td class="num">' + esc(r[2]) + "</td>" +
            '<td class="num">' + esc(r[3]) + "</td>" +
          "</tr>"
        );
      })
      .join("");
  }

  function setBejsonSource(text) {
    fullBejsonText = text;
    if (text.length > MAX_DOM_PREVIEW_CHARS) {
      el.bejsonBox.value =
        text.slice(0, MAX_DOM_PREVIEW_CHARS) +
        "\n\n/* Preview truncated in editor (" +
        fmtInt(text.length) +
        " total chars loaded in memory for full conversion and metrics) */";
    } else {
      el.bejsonBox.value = text;
    }
  }

  function convert(autoSwitchToJson) {
    const raw = (fullBejsonText || el.bejsonBox.value).trim();
    if (!raw) {
      lastResult = null;
      el.jsonBox.textContent = "";
      renderMetrics(null);
      setStatus("Ready", false);
      return;
    }

    const res = window.BEJSON105Translator.translateBejson105ToJson(raw, {
      includeRecordUuid: true,
      omitNullForeignFields: true,
      expandNestedBejson: true,
      outputMode: "array",
      indent: 2
    });
    lastResult = res;

    if (!res.ok) {
      el.jsonBox.textContent = res.errors.join("\n");
      renderMetrics(null);
      setStatus("Invalid BEJSON 105: " + res.errors[0], true);
      return;
    }

    if (res.jsonText.length > MAX_DOM_PREVIEW_CHARS) {
      el.jsonBox.textContent =
        res.jsonText.slice(0, MAX_DOM_PREVIEW_CHARS) +
        "\n\n/* Preview truncated (" +
        fmtInt(res.jsonText.length) +
        " total chars). Use Download JSON or Copy for full output. */";
    } else {
      el.jsonBox.textContent = res.jsonText;
    }

    renderMetrics(res.metrics);
    setStatus(
      "BEJSON " +
        res.meta.formatVersion +
        " | " +
        fmtInt(res.meta.recordCount) +
        " rows | " +
        fmtDec(res.metrics.savings.minifiedCharsSavedPct, 1) +
        "% saved",
      false
    );
    if (autoSwitchToJson) {
      switchTab("json");
    }
  }

  function loadFile(file) {
    if (!file) return;
    fileStem = file.name.replace(/(\.105a?|\.105db)?(\.bejson|\.json)$/i, "") || "bejson105_report";
    el.fileLabel.textContent = file.name;
    const reader = new FileReader();
    reader.onload = function (evt) {
      setBejsonSource(String(evt.target.result || ""));
      switchTab("bejson");
      convert(false);
    };
    reader.onerror = function () {
      setStatus("Failed to read " + file.name, true);
    };
    reader.readAsText(file, "utf-8");
  }

  function loadSelectedSample() {
    const factory = SAMPLE_FACTORIES[el.sampleSelect.value];
    if (!factory) return;
    setStatus("Generating sample...", false);
    const sample = factory();
    fileStem = sample.stem;
    // Compact row formatting for BEJSON 105 (standard readable BEJSON layout: one row per line)
    const compactRows =
      sample.doc.Values.length > 50
        ? JSON.stringify(sample.doc)
        : JSON.stringify(sample.doc, null, 2);
    setBejsonSource(compactRows);
    switchTab("bejson");
    convert(false);
  }

  function selectElementText(node) {
    if (node.tagName === "TEXTAREA" || node.tagName === "INPUT") {
      node.focus();
      node.select();
      node.setSelectionRange(0, node.value.length);
    } else {
      const range = document.createRange();
      range.selectNodeContents(node);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    }
  }

  async function copyString(text, btn) {
    if (!text) return;
    const prev = btn.textContent;
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied";
      setTimeout(function () {
        btn.textContent = prev;
      }, 1200);
    } catch (_err) {
      // Clipboard API unavailable
    }
  }

  function triggerDownload(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function downloadJson() {
    if (!lastResult || !lastResult.ok) return;
    triggerDownload(lastResult.jsonText, fileStem + ".json", "application/json;charset=utf-8");
  }

  function exportHtmlPresentation() {
    if (!lastResult || !lastResult.ok) return;
    const title = "BEJSON 105 Savings & JSON Waste Report - " + fileStem;
    const html = window.BEJSON105Translator.generateHtmlPresentation(lastResult, title);
    triggerDownload(html, fileStem + "_presentation.html", "text/html;charset=utf-8");
  }

  function exportMarkdownReport() {
    if (!lastResult || !lastResult.ok) return;
    const title = "BEJSON 105 Savings & JSON Waste Report - " + fileStem;
    const md = window.BEJSON105Translator.generateMarkdownReport(lastResult, title);
    triggerDownload(md, fileStem + "_report.md", "text/markdown;charset=utf-8");
  }

  // Event Wiring
  document.querySelectorAll('input[name="input-mode"]').forEach(function (radio) {
    radio.addEventListener("change", function () {
      if (radio.checked) switchInputMode(radio.value);
    });
  });

  el.btnImport.addEventListener("click", function () { el.fileInput.click(); });
  el.fileInput.addEventListener("change", function (e) {
    if (e.target.files && e.target.files[0]) {
      loadFile(e.target.files[0]);
      el.fileInput.value = "";
    }
  });
  el.btnLoadSample.addEventListener("click", loadSelectedSample);

  el.bejsonBox.addEventListener("input", function () {
    fullBejsonText = el.bejsonBox.value;
  });

  document.querySelectorAll("[data-tab]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      switchTab(btn.getAttribute("data-tab"));
    });
  });

  el.btnConvert.addEventListener("click", function () { convert(true); });
  el.btnCopyBejson.addEventListener("click", function () { copyString(fullBejsonText || el.bejsonBox.value, el.btnCopyBejson); });
  el.btnSelectBejson.addEventListener("click", function () { selectElementText(el.bejsonBox); });

  el.btnDownload.addEventListener("click", downloadJson);
  el.btnCopyJson.addEventListener("click", function () { copyString(lastResult ? lastResult.jsonText : el.jsonBox.textContent, el.btnCopyJson); });
  el.btnSelectJson.addEventListener("click", function () { selectElementText(el.jsonBox); });

  el.btnExportHtml.addEventListener("click", exportHtmlPresentation);
  el.btnExportMd.addEventListener("click", exportMarkdownReport);
  el.btnCopyMetrics.addEventListener("click", function () {
    if (!lastResult || !lastResult.metrics) return;
    copyString(JSON.stringify(lastResult.metrics, null, 2), el.btnCopyMetrics);
  });

  el.bejsonBox.addEventListener("dragover", function (e) {
    e.preventDefault();
    el.bejsonBox.classList.add("dragover");
  });
  el.bejsonBox.addEventListener("dragleave", function () {
    el.bejsonBox.classList.remove("dragover");
  });
  el.bejsonBox.addEventListener("drop", function (e) {
    e.preventDefault();
    el.bejsonBox.classList.remove("dragover");
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
      loadFile(e.dataTransfer.files[0]);
    }
  });
})();
