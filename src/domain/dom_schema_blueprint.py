# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: BEJSON 104a Schema Blueprint Cache & Anti-Regression Guard.

Houses monotonic append-only union merging of entity schemas, live MFDB
introspection, blueprint file persistence (`resources/schema_blueprint.104a.bejson`),
and post-reset schema parity verification.

Pure Python — zero Flask dependency, zero import-time side effects.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
from lib_bejson_Core_bejson_core import bejson_core_atomic_write, bejson_core_get_field_map  # noqa: E402


def merge_entity_specs(base_specs: list[dict], extra_specs: list[dict]) -> list[dict]:
    """Monotonic, append-only union merge of entity schemas preserving positional field order."""
    merged: list[dict] = []
    by_name: dict[str, dict] = {}
    for spec in (base_specs or []):
        name = spec.get("name")
        if not name:
            continue
        cloned = {
            "name": name,
            "primary_key": spec.get("primary_key"),
            "fields": [dict(f) for f in (spec.get("fields") or [])],
        }
        by_name[name] = cloned
        merged.append(cloned)

    for spec in (extra_specs or []):
        name = spec.get("name")
        if not name:
            continue
        if name not in by_name:
            cloned = {
                "name": name,
                "primary_key": spec.get("primary_key"),
                "fields": [dict(f) for f in (spec.get("fields") or [])],
            }
            by_name[name] = cloned
            merged.append(cloned)
        else:
            target = by_name[name]
            if not target.get("primary_key") and spec.get("primary_key"):
                target["primary_key"] = spec["primary_key"]
            existing_names = {f.get("name") for f in target["fields"]}
            for f in (spec.get("fields") or []):
                fname = f.get("name")
                if fname and fname not in existing_names:
                    target["fields"].append(dict(f))
                    existing_names.add(fname)
    return merged


def read_live_db_schemas(
    manifest_path: Optional[Path | str] = None,
    paths: Optional[CMSPaths] = None,
) -> list[dict]:
    """Introspect the live site_master manifest and every entity file on disk."""
    mpath = Path(manifest_path) if manifest_path else (paths or get_default_paths()).manifest_path
    if not mpath.exists():
        return []
    specs: list[dict] = []
    try:
        with open(mpath, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        fmap = bejson_core_get_field_map(manifest) if manifest.get("Fields") else {}
        idx_name = fmap.get("entity_name", 0)
        idx_path = fmap.get("file_path", 1)
        idx_pk = fmap.get("primary_key", 5)
        site_dir = mpath.parent
        for row in manifest.get("Values", []):
            if not isinstance(row, list) or len(row) <= max(idx_name, idx_path):
                continue
            ename = row[idx_name]
            rel_fp = row[idx_path]
            pk = row[idx_pk] if len(row) > idx_pk else None
            abs_fp = site_dir / rel_fp
            if not abs_fp.exists():
                continue
            with open(abs_fp, "r", encoding="utf-8") as efh:
                edoc = json.load(efh)
            fields = edoc.get("Fields") or []
            if ename and fields:
                specs.append({"name": ename, "primary_key": pk, "fields": fields})
    except Exception as exc:
        logging.warning("[CMS] Schema introspection warning: %s", exc)
    return specs


def load_schema_blueprint_file(
    blueprint_path: Optional[Path | str] = None,
    paths: Optional[CMSPaths] = None,
) -> list[dict]:
    """Load cached entity schemas from `resources/schema_blueprint.104a.bejson`."""
    bpath = Path(blueprint_path) if blueprint_path else (paths or get_default_paths()).schema_blueprint_path
    if not bpath.exists():
        return []
    specs: list[dict] = []
    try:
        with open(bpath, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        fmap = bejson_core_get_field_map(doc) if doc.get("Fields") else {}
        idx_name = fmap.get("entity_name", 0)
        idx_pk = fmap.get("primary_key", 1)
        idx_flds = fmap.get("fields_json", 2)
        for row in doc.get("Values", []):
            if not isinstance(row, list) or len(row) <= idx_flds:
                continue
            ename = row[idx_name]
            pk = row[idx_pk] or None
            fields = json.loads(row[idx_flds]) if row[idx_flds] else []
            if ename and fields:
                specs.append({"name": ename, "primary_key": pk, "fields": fields})
    except Exception as exc:
        logging.warning("[CMS] Blueprint load warning: %s", exc)
    return specs


def snapshot_live_schema_to_blueprint(
    manifest_path: Optional[Path | str] = None,
    blueprint_path: Optional[Path | str] = None,
    paths: Optional[CMSPaths] = None,
) -> list[dict]:
    """
    Read all live DB entities + fields, union-merge with any existing blueprint,
    and atomically persist to `resources/schema_blueprint.104a.bejson` (POL-002).
    """
    resolved = paths or get_default_paths()
    mpath = Path(manifest_path) if manifest_path else resolved.manifest_path
    bpath = Path(blueprint_path) if blueprint_path else resolved.schema_blueprint_path

    cached = load_schema_blueprint_file(blueprint_path=bpath)
    live = read_live_db_schemas(manifest_path=mpath)
    merged = merge_entity_specs(cached, live)
    if not merged:
        return merged

    bpath.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "Format": "BEJSON",
        "Format_Version": "104a",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["CMS_Schema_Blueprint"],
        "Fields": [
            {"name": "entity_name", "type": "string"},
            {"name": "primary_key", "type": "string"},
            {"name": "fields_json", "type": "string"},
            {"name": "updated_at", "type": "string"},
        ],
        "Values": [
            [
                s["name"],
                s.get("primary_key") or "",
                json.dumps(s["fields"], separators=(",", ":")),
                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            ]
            for s in merged
        ],
    }
    try:
        bejson_core_atomic_write(str(bpath), doc)
    except Exception as exc:
        logging.warning("[CMS] Failed to persist schema blueprint: %s", exc)
    return merged


def verify_reset_schema_parity(
    expected_specs: list[dict],
    manifest_path: Optional[Path | str] = None,
    paths: Optional[CMSPaths] = None,
) -> list[str]:
    """
    Post-reset anti-regression guard: verify every entity and field from
    `expected_specs` exists in the freshly reset site_master DB.
    Returns a list of discrepancies (empty list == 100% parity).
    """
    if not expected_specs:
        return []
    actual = {
        s["name"]: {f["name"] for f in s["fields"]}
        for s in read_live_db_schemas(manifest_path=manifest_path, paths=paths)
    }
    issues: list[str] = []
    for spec in expected_specs:
        ename = spec["name"]
        if ename not in actual:
            issues.append(f"Missing entity after reset: {ename}")
            continue
        for f in spec["fields"]:
            if f["name"] not in actual[ename]:
                issues.append(f"Missing field after reset: {ename}.{f['name']}")
    if issues:
        logging.error("[CMS] Factory reset schema parity check failed: %s", issues)
    return issues


# Backward-compatible aliases matching historical underscore names
_merge_entity_specs = merge_entity_specs
_read_live_db_schemas = read_live_db_schemas
_load_schema_blueprint_file = load_schema_blueprint_file
