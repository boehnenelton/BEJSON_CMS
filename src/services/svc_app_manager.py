# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Standalone Apps Manager (ZIP Scan, Slip-Safe
Extraction, Entry File Detection, and StandaloneApp CRUD).

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Optional

from infra.inf_db_context import DB_WRITE_LOCK, get_db
from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
from lib_bejson_Core_bejson_path_guard import bejson_safe_join  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_valid_app_uuid(app_uuid: str) -> bool:
    return bool(UUID_RE.match(str(app_uuid or "").strip()))


def scan_zip_html_entries(zip_stream_or_path) -> list[str]:
    """Inspect a ZIP archive and return sorted HTML entry candidates."""
    entries: list[str] = []
    with zipfile.ZipFile(zip_stream_or_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("__MACOSX/") or "/." in name:
                continue
            if name.lower().endswith((".html", ".htm")):
                entries.append(name)
    entries.sort(key=lambda x: (0 if os.path.basename(x).lower() == "index.html" else 1, x.count("/"), x))
    return entries


def extract_zip_safely(zip_stream_or_path, dest_dir: str | Path) -> list[str]:
    """Extract a ZIP archive into `dest_dir` with Zip-Slip path traversal protection."""
    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    with zipfile.ZipFile(zip_stream_or_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir() or info.filename.startswith("__MACOSX/"):
                continue
            target_str = bejson_safe_join(str(dest), info.filename)
            target = Path(target_str)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src_fh, open(target, "wb") as dst_fh:
                shutil.copyfileobj(src_fh, dst_fh)
            extracted.append(info.filename)
    return extracted


def delete_standalone_app(app_uuid: str, paths: Optional[CMSPaths] = None) -> bool:
    if not is_valid_app_uuid(app_uuid):
        raise ValueError("Invalid app UUID")
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        db.delete_record("StandaloneApp", "app_uuid", app_uuid)
        app_dir = Path(bejson_safe_join(str(resolved.apps_storage_dir), app_uuid))
        if app_dir.exists():
            shutil.rmtree(str(app_dir), ignore_errors=True)
    return True
