# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Media Pipeline (Upload Queue Worker, Chunked SHA-256
Deduplication, PIL Thumbnailing, Asset CRUD, ExternalMedia CRUD).

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import logging
import mimetypes
import queue
import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from infra.inf_db_context import DB_WRITE_LOCK, get_db
from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths
from services.svc_system_lifecycle import THUMBABLE_EXT, compute_file_sha256, make_thumbnail

ensure_lib_on_syspath()
from lib_bejson_Core_bejson_path_guard import bejson_safe_join  # noqa: E402

_THUMBABLE_EXT = THUMBABLE_EXT


from domain.dom_skeleton_engine import extract_youtube_id as _extract_yt_id


def yt_id_from_url(raw: str) -> Optional[str]:
    return _extract_yt_id(raw) or None


def get_file_hash(filepath: str | Path) -> str:
    return compute_file_sha256(filepath)


def register_uploaded_asset(
    temp_path: str | Path,
    original_name: str,
    paths: Optional[CMSPaths] = None,
) -> dict:
    """
    Move an uploaded file into `paths.assets_dir`, deduplicate by SHA-256,
    generate its thumbnail if image-thumbable, and register in `MediaAsset`.
    """
    resolved = paths or get_default_paths()
    resolved.assets_dir.mkdir(parents=True, exist_ok=True)
    resolved.thumbs_dir.mkdir(parents=True, exist_ok=True)

    src = Path(temp_path)
    file_hash = compute_file_sha256(src)
    db = get_db(resolved)

    with DB_WRITE_LOCK:
        db.mount()
        existing = db.get_records("MediaAsset")
        dup = next((a for a in existing if a.get("asset_file_hash") == file_hash), None)
        if dup:
            try:
                src.unlink(missing_ok=True)
            except OSError:
                pass
            return {"deduplicated": True, "asset": dup}

        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(original_name).name).strip("._") or f"asset_{uuid.uuid4().hex[:8]}"
        dest = resolved.assets_dir / safe_name
        if dest.exists():
            stem = dest.stem
            suffix = dest.suffix
            safe_name = f"{stem}_{uuid.uuid4().hex[:6]}{suffix}"
            dest = resolved.assets_dir / safe_name

        shutil.move(str(src), str(dest))
        record = {
            "asset_filename": safe_name,
            "asset_original_name": original_name,
            "asset_file_hash": file_hash,
            "asset_file_size": dest.stat().st_size,
            "asset_mime_type": mimetypes.guess_type(safe_name)[0] or "application/octet-stream",
            "asset_uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
        db.add_record("MediaAsset", record)
        if dest.suffix.lower() in THUMBABLE_EXT:
            make_thumbnail(safe_name, paths=resolved)
        return {"deduplicated": False, "asset": record}


def delete_asset_with_thumb(filename: str, paths: Optional[CMSPaths] = None) -> bool:
    resolved = paths or get_default_paths()
    target = Path(bejson_safe_join(str(resolved.assets_dir), filename))
    thumb = Path(bejson_safe_join(str(resolved.thumbs_dir), Path(filename).stem + ".jpg"))
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        db.delete_record("MediaAsset", "asset_filename", filename)
        for p in (target, thumb):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
    return True


def add_external_media(
    name: str,
    media_type: str,
    url: str,
    paths: Optional[CMSPaths] = None,
) -> dict:
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    record = {
        "extmedia_uuid": str(uuid.uuid4()),
        "extmedia_name": name.strip(),
        "extmedia_type": (media_type or "other").strip().lower(),
        "extmedia_url": url.strip(),
        "extmedia_created_at": datetime.now(timezone.utc).isoformat(),
    }
    with DB_WRITE_LOCK:
        db.mount()
        db.add_record("ExternalMedia", record)
    return record


def delete_external_media(media_uuid: str, paths: Optional[CMSPaths] = None) -> bool:
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        db.delete_record("ExternalMedia", "extmedia_uuid", media_uuid)
    return True


class MediaUploadWorker:
    """Optional background queue worker for asynchronous asset ingestion."""

    def __init__(self, paths: Optional[CMSPaths] = None):
        self._paths = paths or get_default_paths()
        self._queue: queue.Queue = queue.Queue()
        self._started = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
            t = threading.Thread(target=self._run, name="cms-media-worker", daemon=True)
            t.start()

    def enqueue(self, temp_path: str | Path, original_name: str) -> None:
        self.start()
        self._queue.put((str(temp_path), original_name))

    def _run(self) -> None:
        while True:
            temp_path, orig_name = self._queue.get()
            try:
                register_uploaded_asset(temp_path, orig_name, paths=self._paths)
            except Exception as exc:
                logging.warning("[MediaWorker] Failed processing %s: %s", orig_name, exc)
            finally:
                self._queue.task_done()


# Backward-compatible aliases
_yt_id_from_url = yt_id_from_url
_get_file_hash = get_file_hash
_make_thumbnail = make_thumbnail
