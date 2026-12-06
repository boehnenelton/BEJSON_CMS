"""
Tier 2 Infrastructure: Configuration & Port Resolution Adapter.

Wraps `lib_bejson_CMS_cms_ports` (config.json) and provides typed SiteConfig /
ExternalConfig accessors without importing Flask.
"""

from __future__ import annotations

import logging

import os
from typing import Any, Dict, Optional

from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
import lib_bejson_CMS_cms_ports as CMSPorts  # noqa: E402

DEFAULT_PREVIEW_PORT: int = 8000


def get_service_ports(paths: Optional[CMSPaths] = None) -> Dict[str, int]:
    """Return all configured ports from config.json layered over defaults."""
    p = paths or get_default_paths()
    ports = CMSPorts.get_all_ports(str(p.config_path))
    if "preview_port" not in ports:
        ports["preview_port"] = DEFAULT_PREVIEW_PORT
    return ports


def get_admin_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve primary unified Admin/Publisher port (CMS_ADMIN_PORT > config.json > 5001)."""
    p = paths or get_default_paths()
    return CMSPorts.get_port(str(p.config_path), "admin_port", "CMS_ADMIN_PORT")


def get_publisher_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve publisher port (aliased to unified admin_port unless explicitly overridden)."""
    p = paths or get_default_paths()
    if os.environ.get("CMS_PUBLISHER_PORT"):
        return CMSPorts.get_port(str(p.config_path), "publisher_port", "CMS_PUBLISHER_PORT")
    return get_admin_port(p)


def get_preview_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve local static preview server port (CMS_PREVIEW_PORT > config.json > 8000)."""
    env_val = os.environ.get("CMS_PREVIEW_PORT")
    if env_val:
        try:
            return int(env_val)
        except ValueError:
            pass
    p = paths or get_default_paths()
    try:
        doc = CMSPorts.ensure_config(str(p.config_path))
        from lib_bejson_Core_bejson_core import bejson_core_get_field_map

        fmap = bejson_core_get_field_map(doc) if doc.get("Fields") else {}
        k_idx = fmap.get("setting_name", 0)
        v_idx = fmap.get("setting_value", 1)
        for row in doc.get("Values", []):
            if row and len(row) > max(k_idx, v_idx) and str(row[k_idx]).strip() == "preview_port":
                return int(row[v_idx])
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return DEFAULT_PREVIEW_PORT


def get_site_config_map(db: Any) -> Dict[str, str]:
    """Return all SiteConfig records as a flat {sys_key: sys_value} dictionary."""
    result: Dict[str, str] = {}
    try:
        for row in db.get_records("SiteConfig"):
            key = row.get("sys_key")
            if key:
                result[str(key)] = "" if row.get("sys_value") is None else str(row.get("sys_value"))
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return result


def set_site_config_value(db: Any, key: str, value: str) -> None:
    """Upsert a single key/value pair into SiteConfig."""
    existing = db.get_records("SiteConfig")
    match = next((r for r in existing if r.get("sys_key") == key), None)
    if match is not None:
        db.update_record("SiteConfig", "sys_key", key, {"sys_value": str(value)})
    else:
        db.add_record("SiteConfig", {"sys_key": key, "sys_value": str(value)})


def get_external_config_records(db: Any, service_name: Optional[str] = None) -> list[dict]:
    """Return ExternalConfig records, optionally filtered by service_name."""
    try:
        records = db.get_records("ExternalConfig")
    except Exception:
        return []
    if service_name is None:
        return records
    return [r for r in records if r.get("service_name") == service_name]
