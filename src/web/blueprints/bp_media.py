# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Media
Family:          BEJSON_CMS
Description:     Media Cube: gallery, uploads, background thumbnail worker, external media links. In-process serial worker thread by design (no multiprocessing) — see comment block below.
Version:         18.29
Library_Version: 59
Date:            2026-10-25
RELATIONAL_ID:   4b9a6e21-5d8c-4f37-8a1e-9c2d7b4f6e83
CHANGE (2026-10-25): Centralized /assets and /assets/thumb route handlers in BEJSON_CMS_Shared.
CHANGE (2026-08-06): PKG74 - added "PDF" as a selectable Type on the
External Media Link form (was Image/Video/Other only), so an external
PDF URL can be tagged and picked up by the new Insert-PDF picker in
BEJSON_CMS_PageEditor.py / BEJSON_CMS_PageEditorV2.py. Also fixed the
gallery row thumbnail for non-image assets (PDF, mp4, mp3, etc.) - it
was pointing an <img> tag at /assets/thumb/<file>, which for a
non-thumbable file falls back to serving the raw original bytes as an
"image" (broken icon in the browser). Now renders a file-type badge
(📄/🎬/🎵/📦) instead for any extension outside _THUMBABLE_EXT.
"""

VERSION = 1829

import re
import gc
import time
import uuid
import hashlib
import threading as _threading
import queue as _queue
import html as _html_escape
import logging
from pathlib import Path
from datetime import datetime, timezone
from flask import Blueprint, request, redirect, flash, jsonify
from werkzeug.utils import secure_filename

from BEJSON_CMS_Shared import db, R, R_raw, get_breadcrumbs, ASSETS_DIR, THUMBS_DIR, serve_shared_asset, serve_shared_thumb
from lib_bejson_CMS_diagrams import (
    cms_diagrams_validate_and_remediate,
    cms_diagrams_validate_file,
    cms_diagrams_render_inline_from_file,
)

try:
    from PIL import Image
    _PIL_OK = True
except ImportError:
    _PIL_OK = False

ALLOWED_ASSET_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg',
                              '.pdf', '.mp4', '.mp3', '.ogg', '.webm', '.ico',
                              '.json', '.bejson', '.html'}
DIAGRAM_RAW_EXTENSIONS = {'.json', '.bejson', '.html'}
DIAGRAM_MIME_TYPE = 'application/vnd.bejson.diagram+json'
# NOTE: SVG is allowed but sanitize SVG content before serving to prevent XSS.
# NOTE: .json, .bejson, and .html are strictly gated by cms_diagrams_validate_and_remediate()
# before saving and converted to normalized .diag.json diagram assets.

from services.svc_media_pipeline import (
    _THUMBABLE_EXT as SVC_THUMBABLE_EXT,
    _get_file_hash as svc_get_file_hash,
    _make_thumbnail as svc_make_thumbnail,
    _yt_id_from_url as svc_yt_id_from_url,
)

media_cube = Blueprint('media', __name__)

# ─── Background thumbnail engine ────────────────────────────────────────────
# =============================================================================
# MEDIA LIBRARY — memory-conscious thumbnail engine
# Rebuilt from scratch (v18.9). Root cause of the original freezes turned out
# to be Pydroid3-specific memory/battery-management crashes on the user's
# device (confirmed resolved by switching to Termux + wakelock) — not purely
# a code bug. Rebuilding anyway with deliberately low peak-memory design so
# it stays safe on constrained devices generally:
# - No multiprocessing. Forking duplicates this whole process's memory
# footprint at fork time — the worst possible thing to do when memory is
# already tight. A single serial background THREAD is used instead
# (shares memory, no copy, still keeps the request thread non-blocking).
# - PIL draft() mode: for JPEG, this tells the decoder to decode at a
# reduced DCT scale (1/2, 1/4, 1/8) DURING decode, so a large photo is
# never fully decoded at full resolution in memory at all.
# - Hard pixel-count cap checked from the header (Image.open() only reads
# header bytes, no pixel decode) before any decode is attempted.
# - Uploads are streamed straight to disk via Werkzeug's f.save(); this
# code never calls f.read() on a whole upload.
# - Hashing reads in fixed-size chunks; never loads a whole file into RAM.
# =============================================================================
THUMB_SIZE = 320
_THUMB_MAX_SOURCE_PIXELS = 40_000_000  # ~40MP header-check cap; skip thumbnailing anything larger rather than risk a big decode
_THUMBABLE_EXT = {'.png', '.jpg', '.jpeg', '.gif', '.webp'}

def _yt_id_from_url(raw: str) -> str | None:
    """Same extraction rule as ytIdFromUrlV2() in BEJSON_CMS_PageEditorV2.py's
    JS -- kept identical on purpose so a link that embeds correctly there
    also gets a correct thumbnail here, and vice versa. Accepts either a
    bare 11-char video ID or a full watch/share/embed URL."""
    raw = (raw or "").strip()
    if re.match(r'^[A-Za-z0-9_-]{11}$', raw):
        return raw
    m = re.search(r'(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})', raw)
    return m.group(1) if m else None

def _get_file_hash(filepath) -> str:
    """Chunked SHA-256 — never loads the whole file into memory."""
    File_Hash_Accumulator = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            File_Hash_Accumulator.update(chunk)
    return File_Hash_Accumulator.hexdigest()

def _make_thumbnail(filename: str) -> bool:
    if not _PIL_OK:
        return False
    src = ASSETS_DIR / filename
    Thumbnail_Destination_Path = THUMBS_DIR / (Path(filename).stem + ".jpg")
    if not src.exists() or src.suffix.lower() not in _THUMBABLE_EXT:
        return False
    try:
        Source_Image = Image.open(src)
        width, height = Source_Image.size  # header-only peek, no pixel decode yet
        if width * height > _THUMB_MAX_SOURCE_PIXELS:
            logging.warning(f"[THUMB] Skipping {filename}: {width}x{height} exceeds pixel cap")
            Source_Image.close()
            return False
        Source_Image.draft('RGB', (THUMB_SIZE, THUMB_SIZE))  # JPEG fast path; harmless no-op for other formats
        Source_Image = Source_Image.convert('RGB')
        Source_Image.thumbnail((THUMB_SIZE, THUMB_SIZE))
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        Source_Image.save(Thumbnail_Destination_Path, 'JPEG', quality=72)
        Source_Image.close()
        return True
    except Exception as e:
        logging.error(f"[THUMB] Failed for {filename}: {e}")
        return False

_asset_process_queue = _queue.Queue()
_ASSET_PROCESS_DELAY_SECONDS = 0.4  # brief pause between items — lets the OS/GC reclaim
                                     # memory from the just-finished item before the next
                                     # one starts, instead of bursting through a whole
                                     # batch back-to-back.

def _process_uploaded_asset(job: dict) -> None:
    """Runs on the single serial _asset_worker thread. One file at a time:
    hash (chunked, memory-safe), dedup check, DB registration, thumbnail.
    Never more than one file's worth of this work is in memory at once."""
    stored_name = job["stored_name"]
    dest_path = ASSETS_DIR / stored_name
    if not dest_path.exists():
        return
    try:
        file_hash = _get_file_hash(dest_path)  # chunked read, memory-safe
        existing = db.get_records("MediaAsset")
        if any(a.get('asset_file_hash') == file_hash for a in existing):
            dest_path.unlink(missing_ok=True)
            logging.info(f"[ASSETS] Discarded duplicate upload: {job.get('original_name')}")
            return

        fsize = dest_path.stat().st_size
        db.add_record("MediaAsset", {
            "asset_filename": stored_name,
            "asset_original_name": job["asset_original_name"],
            "asset_file_hash": file_hash,
            "asset_file_size": fsize,
            "asset_mime_type": job.get("asset_mime_type") or "application/octet-stream",
            "asset_uploaded_at": datetime.now(timezone.utc).isoformat(),
        }, sync_count=False)

        if Path(stored_name).suffix.lower() in _THUMBABLE_EXT:
            _make_thumbnail(stored_name)

        # Sync the manifest fsync once per drained batch, not once per file —
        # the moment the queue is empty, this was the last item in the
        # current batch, so it's the right point to persist the count.
        if _asset_process_queue.empty():
            db.sync_manifest_count("MediaAsset")
    except Exception as e:
        logging.error(f"[ASSETS] Failed processing {job.get('original_name')}: {e}")

def _asset_worker():
    while True:
        try:
            Queued_Asset_Job = _asset_process_queue.get()
            if Queued_Asset_Job is None:
                break
            _process_uploaded_asset(Queued_Asset_Job)
            _asset_process_queue.task_done()
        except Exception as e:
            logging.error(f"[ASSETS] worker loop error: {e}")
        finally:
            # Explicit reclaim before picking up the next queued item, rather
            # than waiting for Python's automatic GC cycle to get around to it.
            gc.collect()
            time.sleep(_ASSET_PROCESS_DELAY_SECONDS)

_threading.Thread(target=_asset_worker, daemon=True).start()

# ─── Routes ──────────────────────────────────────────────────────────────────
ASSETS_PER_PAGE = 24

media_cube.add_url_rule('/assets/<path:filename>', 'serve_asset', serve_shared_asset)
media_cube.add_url_rule('/assets/thumb/<path:filename>', 'serve_thumb', serve_shared_thumb)


@media_cube.route('/assets/list.json', methods=['GET'])
def assets_list_json():
    # Used by the "upload new image" control on the page-edit screen: after
    # POSTing to /assets/upload (which queues the file for async background
    # processing), the edit page polls this to detect when the new filename
    # actually appears, then adds/selects it in the Featured Image dropdown
    # without a full page reload (which would lose unsaved HTML edits).
    # ASSETS_DIR -- which is a different source of truth than the MediaAsset
    # database the rest of the media library (and the Insert Image picker)
    # actually uses. Switched to db.get_records("MediaAsset") so this stays
    # in sync with everything else instead of being able to see files the
    # DB doesn't know about (or vice versa).
    db.mount()
    assets = db.get_records("MediaAsset")
    return jsonify({"files": [
        {
            "asset_filename": a.get("asset_filename"),
            "asset_original_name": a.get("asset_original_name") or a.get("asset_filename"),
            "asset_mime_type": a.get("asset_mime_type") or "",
        }
        for a in assets
    ]})


@media_cube.route('/assets', methods=['GET'])
def assets_gallery():
    db.mount()
    all_assets = db.get_records("MediaAsset")
    all_assets.sort(key=lambda a: a.get('asset_uploaded_at') or '', reverse=True)

    page = max(1, int(request.args.get('page', 1) or 1))
    total = len(all_assets)
    total_pages = max(1, (total + ASSETS_PER_PAGE - 1) // ASSETS_PER_PAGE)
    page = min(page, total_pages)
    start = (page - 1) * ASSETS_PER_PAGE
    page_assets = all_assets[start:start + ASSETS_PER_PAGE]

    externals = db.get_records("ExternalMedia")
    # Split out YouTube links into their own tab -- this codebase's
    # ExternalMedia 'video' type has only ever meant YouTube (see
    # api_media_list_video() in BEJSON_CMS_PageEditorV2.py: "YouTube videos
    # are never uploaded files, only saved external links"), but they were
    # else, making them hard to find and manage separately.
    youtube_links = [e for e in externals if (e.get('extmedia_type') or '').lower() == 'video']
    other_externals = [e for e in externals if (e.get('extmedia_type') or '').lower() != 'video']
    pending_count = _asset_process_queue.qsize()

    rows = ''
    for a in page_assets:
        fname = a.get('asset_filename', '')
        display_name = _html_escape.escape(a.get('asset_original_name') or fname)
        size_kb = f"{(a.get('asset_file_size') or 0) / 1024:.1f} KB"
        ext = Path(fname).suffix.lower()
        asset_mime = (a.get('asset_mime_type') or '').lower()
        is_diagram_asset = (
            asset_mime == DIAGRAM_MIME_TYPE
            or fname.lower().endswith('.diag.json')
            or ext in DIAGRAM_RAW_EXTENSIONS
        )
        if ext in _THUMBABLE_EXT and not is_diagram_asset:
            thumb_html = f'<img src="/assets/thumb/{fname}" loading="lazy" class="media-row-thumb lightbox-trigger" data-src="/assets/{fname}" data-caption="{display_name}">'
        elif is_diagram_asset:
            thumb_html = f'<div class="media-row-thumb media-row-thumb-badge" onclick="event.stopPropagation(); window.open(\'/assets/diagram/preview/{fname}\', \'_blank\');" title="BEJSON Diagram (Click to Preview)">📊</div>'
        else:
            # Non-thumbable asset (PDF, video, audio, etc.) - the thumb route
            # would otherwise fall back to serving the raw original as an
            # <img> src, which just renders as a broken image icon. Show a
            # type badge instead and open the raw file directly on click.
            badge = {'.pdf': '📄', '.mp4': '🎬', '.webm': '🎬', '.mp3': '🎵', '.ogg': '🎵'}.get(ext, '📦')
            thumb_html = f'<div class="media-row-thumb media-row-thumb-badge" onclick="event.stopPropagation(); window.open(\'/assets/{fname}\', \'_blank\');" title="{ext} file">{badge}</div>'
        diagram_preview_btn = (
            f'<a href="/assets/diagram/preview/{fname}" target="_blank" class="btn btn-secondary btn-sm">📊 Preview &amp; Validate</a>'
            if is_diagram_asset else ''
        )
        rows += f'''
        <div class="media-row" data-filename="{fname}">
          <div class="media-row-header" onclick="toggleMediaRow(this)">
            <input type="checkbox" class="media-select" value="{fname}" onclick="event.stopPropagation(); updateBulkToolbar();">
            {thumb_html}
            <span class="media-row-name">{display_name}{' <span style="font-size:0.7rem; padding:2px 6px; border-radius:4px; background:rgba(222,38,38,0.12); color:#DE2626; font-weight:700; margin-left:6px;">DIAGRAM</span>' if is_diagram_asset else ''}</span>
            <span class="media-row-size">{size_kb}</span>
            <span class="media-row-chevron">&#9656;</span>
          </div>
          <div class="media-row-details">
            {diagram_preview_btn}
            <button type="button" class="btn btn-secondary btn-sm" onclick="copyAssetPath('/assets/{fname}')">Copy Path</button>
            <button type="button" class="btn btn-secondary btn-sm rename-asset-btn" data-fname="{fname}" data-name="{display_name}">Rename</button>
            <form method="post" action="/assets/replace/{fname}" enctype="multipart/form-data" class="media-replace-form">
              <input type="file" name="file" required>
              <button type="submit" class="btn btn-secondary btn-sm">Replace</button>
            </form>
            <form method="post" action="/assets/delete/{fname}" onsubmit="return confirm('Remove this file?')">
              <button type="submit" class="btn btn-danger btn-sm">Remove</button>
            </form>
          </div>
        </div>'''

    ext_rows = ''
    badge_map = {
        'github': '💻 GitHub',
        'video': '🎬 Video',
        'demo': '🚀 Demo',
        'doc': '📄 Doc',
        'website': '🌐 Web',
        'pdf': '📑 PDF',
        'image': '🖼️ Image',
        'other': '🔗 Link'
    }
    for e in other_externals:
        e_name = _html_escape.escape(e.get('extmedia_name') or '')
        raw_type = (e.get('extmedia_type') or 'other').lower()
        badge_txt = badge_map.get(raw_type, raw_type.title())
        ext_rows += f'''
        <tr>
          <td><strong>{e_name}</strong></td>
          <td><a href="{_html_escape.escape(e.get('extmedia_url','') or '')}" target="_blank" style="color:var(--accent);">{_html_escape.escape((e.get('extmedia_url') or '')[:60])}</a></td>
          <td><span style="display:inline-block; padding:2px 8px; border-radius:4px; font-size:0.75rem; background:rgba(222,38,38,0.1); color:#DE2626; font-weight:600;">{badge_txt}</span></td>
          <td>
            <button type="button" class="btn btn-secondary btn-sm" onclick="copyAssetPath('{_html_escape.escape(e.get('extmedia_url','') or '')}')">Copy URL</button>
            <button type="button" class="btn btn-secondary btn-sm rename-ext-btn" data-uuid="{e.get('extmedia_uuid','')}" data-name="{e_name}">Rename</button>
            <form method="post" action="/assets/external/delete/{e.get('extmedia_uuid','')}" style="display:inline;" onsubmit="return confirm('Delete this link?')">
              <button type="submit" class="btn btn-danger btn-sm">Delete</button>
            </form>
          </td>
        </tr>'''

    yt_cards = ''
    for e in youtube_links:
        e_name = _html_escape.escape(e.get('extmedia_name') or '')
        vid = _yt_id_from_url(e.get('extmedia_url', ''))
        thumb = f'https://img.youtube.com/vi/{vid}/hqdefault.jpg' if vid else ''
        thumb_html = (
            f'<img src="{thumb}" loading="lazy" class="yt-card-thumb yt-thumb-link" data-url="{_html_escape.escape(e.get("extmedia_url","") or "")}">'
            if vid else
            '<div class="yt-card-thumb yt-card-thumb-badge" title="Could not extract a video ID from this URL">&#9654;</div>'
        )
        yt_cards += f'''
        <div class="yt-card">
          {thumb_html}
          <div class="yt-card-body">
            <span class="yt-card-name">{e_name}</span>
            <div class="yt-card-actions">
              <button type="button" class="btn btn-secondary btn-sm" onclick="copyAssetPath('{_html_escape.escape(e.get('extmedia_url','') or '')}')">Copy URL</button>
              <button type="button" class="btn btn-secondary btn-sm rename-ext-btn" data-uuid="{e.get('extmedia_uuid','')}" data-name="{e_name}">Rename</button>
              <form method="post" action="/assets/external/delete/{e.get('extmedia_uuid','')}" style="display:inline;" onsubmit="return confirm('Delete this video link?')">
                <button type="submit" class="btn btn-danger btn-sm">Delete</button>
              </form>
            </div>
          </div>
        </div>'''

    pagination = ''
    if total_pages > 1:
        for p in range(1, total_pages + 1):
            active = 'btn-primary' if p == page else 'btn-secondary'
            pagination += f'<a href="/assets?page={p}" class="btn {active} btn-sm" style="margin-right:4px;">{p}</a>'

    processing_banner = ''
    if pending_count > 0:
        processing_banner = (
            '<div class="alert" style="background:rgba(222,38,38,0.08); border:1px solid var(--accent); '
            'color:var(--text-main); display:flex; align-items:center; gap:10px;">'
            '<span class="spinner" style="width:16px;height:16px;border:2px solid var(--border);'
            'border-top-color:var(--accent);border-radius:50%;display:inline-block;'
            'animation:spin 0.8s linear infinite;"></span> '
            'Processing ' + str(pending_count) + ' uploaded file(s) — this page will refresh automatically.</div>'
            '<style>@keyframes spin { to { transform: rotate(360deg); } }</style>'
            '<script>setTimeout(function(){ location.reload(); }, 2000);</script>'
        )

    html = f'''
    <div class="page-header"><h1>Media Library</h1><p>{total} file(s) &mdash; page {page} of {total_pages}</p></div>

    <div class="media-tabs">
      <button type="button" class="media-tab active" id="tab-btn-files" onclick="switchMediaTab('files')">Files</button>
      <button type="button" class="media-tab" id="tab-btn-youtube" onclick="switchMediaTab('youtube')">YouTube{(' (' + str(len(youtube_links)) + ')') if youtube_links else ''}</button>
      <button type="button" class="media-tab" id="tab-btn-links" onclick="switchMediaTab('links')">Links{(' (' + str(len(other_externals)) + ')') if other_externals else ''}</button>
    </div>

    <div id="tab-panel-files" class="media-tab-panel">
      <div class="card">
        <div class="card-header"><span class="card-title">Upload Files &amp; BEJSON Diagrams</span></div>
        <form method="post" action="/assets/upload" enctype="multipart/form-data">
          <input type="file" name="files" multiple accept="image/*,.pdf,.mp4,.mp3,.ogg,.webm,.json,.bejson,.html" class="form-control" style="margin-bottom:8px;">
          <small style="display:block; color:var(--text-secondary); margin-bottom:12px;">Supports images, PDFs, audio/video, and BEJSON 104 Diagrams (<code>.json</code> plan, <code>.mfdb132.bejson</code> package, or <code>.html</code> component — verified by the 104 Diagram Validator on upload).</small>
          <button type="submit" class="btn btn-primary">Upload &amp; Validate</button>
        </form>
      </div>

      {processing_banner}

      <div class="media-toolbar">
        <label class="media-select-all-label">
          <input type="checkbox" id="select-all-media" onclick="toggleSelectAllMedia(this)"> Select All
        </label>
        <span id="bulk-selected-count">0 selected</span>
        <form method="post" action="/assets/bulk_delete" id="bulk-delete-form" onsubmit="return confirm('Delete the selected files?')">
          <input type="hidden" name="filenames" id="bulk-delete-filenames">
          <button type="submit" class="btn btn-danger btn-sm" id="bulk-delete-btn" disabled>Delete Selected</button>
        </form>
      </div>

      <div class="media-list">
        {rows if rows else '<div class="card empty-state"><p>No files uploaded yet.</p></div>'}
      </div>
      <div style="margin-bottom:30px;">{pagination}</div>
    </div>

    <div id="tab-panel-youtube" class="media-tab-panel" style="display:none;">
      <div class="card">
        <div class="card-header"><span class="card-title">Add YouTube Video</span></div>
        <form method="post" action="/assets/external/add" onsubmit="return prepYtSubmit(this)">
          <div class="form-group"><label class="form-label">Name / Title</label><input type="text" name="extmedia_name" class="form-control" required></div>
          <div class="form-group"><label class="form-label">YouTube URL or Video ID</label><input type="text" name="extmedia_url" id="yt-add-url" class="form-control" placeholder="https://www.youtube.com/watch?v=... or the 11-character ID" required></div>
          <input type="hidden" name="extmedia_type" value="video">
          <button type="submit" class="btn btn-primary">Add Video</button>
        </form>
      </div>
      <div class="yt-card-grid">
        {yt_cards if yt_cards else '<div class="card empty-state"><p>No YouTube videos added yet.</p></div>'}
      </div>
    </div>

    <div id="tab-panel-links" class="media-tab-panel" style="display:none;">
      <div class="card">
        <div class="card-header"><span class="card-title">Add External Media Link</span></div>
        <form method="post" action="/assets/external/add">
          <div class="form-group"><label class="form-label">Name</label><input type="text" name="extmedia_name" class="form-control" required></div>
          <div class="form-group"><label class="form-label">URL</label><input type="url" name="extmedia_url" class="form-control" required></div>
          <div class="form-group"><label class="form-label">Type</label>
            <select name="extmedia_type" class="form-control">
              <option value="github">GitHub Repo (💻)</option>
              <option value="video">YouTube / Video (🎬)</option>
              <option value="demo">Live Project Demo (🚀)</option>
              <option value="doc">Documentation (📄)</option>
              <option value="website">Website / Article (🌐)</option>
              <option value="pdf">PDF Document (📑)</option>
              <option value="image">Image Embed (🖼️)</option>
              <option value="other">Other Link (🔗)</option>
            </select>
          </div>
          <button type="submit" class="btn btn-primary">Add Link</button>
        </form>
      </div>
      <div class="card">
        <div class="table-container"><table><thead><tr><th>Name</th><th>URL</th><th>Type</th><th>Actions</th></tr></thead>
        <tbody>{ext_rows if ext_rows else "<tr><td colspan='4'>No external links yet.</td></tr>"}</tbody></table></div>
      </div>
    </div>

    <div id="media-lightbox" class="media-lightbox" onclick="closeLightbox()">
      <span class="media-lightbox-close" onclick="closeLightbox()">&times;</span>
      <img id="media-lightbox-img" src="" alt="">
      <div id="media-lightbox-caption" class="media-lightbox-caption"></div>
    </div>

    <style>
    .media-tabs {{ display:flex; gap:4px; margin:20px 0 16px; border-bottom:1px solid var(--border); }}
    .media-tab {{ background:none; border:none; padding:10px 18px; font-size:.9rem; font-weight:600; color:var(--text-secondary); cursor:pointer; border-bottom:2px solid transparent; }}
    .media-tab.active {{ color:var(--accent); border-bottom-color:var(--accent); }}
    .yt-card-grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:16px; margin-top:20px; }}
    .yt-card {{ background:var(--bg-secondary); border:1px solid var(--border); border-radius:8px; overflow:hidden; }}
    .yt-card-thumb {{ width:100%; aspect-ratio:16/9; object-fit:cover; display:block; cursor:pointer; background:#000; }}
    .yt-card-thumb-badge {{ display:flex; align-items:center; justify-content:center; font-size:2rem; color:var(--muted); cursor:default; }}
    .yt-card-body {{ padding:10px 12px; }}
    .yt-card-name {{ display:block; font-size:.85rem; font-weight:600; margin-bottom:8px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .yt-card-actions {{ display:flex; gap:6px; flex-wrap:wrap; }}
    .media-toolbar {{ display:flex; align-items:center; gap:16px; margin:20px 0 12px; padding:10px 14px; background:var(--bg-secondary); border-radius:8px; border:1px solid var(--border); }}
    .media-select-all-label {{ display:flex; align-items:center; gap:6px; font-size:.85rem; cursor:pointer; }}
    #bulk-selected-count {{ font-size:.8rem; color:var(--text-secondary); }}
    .media-list {{ display:flex; flex-direction:column; gap:10px; margin-bottom:20px; }}
    .media-row {{ border:1px solid var(--border); border-radius:8px; background:var(--bg-secondary); overflow:hidden; }}
    .media-row-header {{ display:flex; align-items:center; gap:12px; padding:10px 14px; cursor:pointer; }}
    .media-row-thumb {{ width:44px; height:44px; object-fit:cover; border-radius:6px; background:var(--bg-body); flex-shrink:0; cursor:zoom-in; }}
    .media-row-thumb-badge {{ display:flex; align-items:center; justify-content:center; font-size:1.3rem; cursor:pointer; }}
    .media-row-name {{ flex:1; font-size:.85rem; word-break:break-all; }}
    .media-row-size {{ font-size:.75rem; color:var(--text-secondary); white-space:nowrap; }}
    .media-row-chevron {{ transition:transform 0.15s; color:var(--text-secondary); }}
    .media-row.expanded .media-row-chevron {{ transform:rotate(90deg); }}
    .media-row-details {{ display:none; padding:0 14px 14px 70px; gap:10px; flex-wrap:wrap; align-items:center; }}
    .media-row.expanded .media-row-details {{ display:flex; }}
    .media-replace-form {{ display:flex; align-items:center; gap:6px; }}
    .media-replace-form input[type=file] {{ max-width:180px; font-size:.78rem; }}
    .media-lightbox {{ display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.9); z-index:9999; text-align:center; cursor:zoom-out; }}
    .media-lightbox.open {{ display:flex; flex-direction:column; align-items:center; justify-content:center; }}
    .media-lightbox img {{ max-width:92vw; max-height:82vh; object-fit:contain; box-shadow:0 0 40px rgba(0,0,0,0.6); }}
    .media-lightbox-caption {{ color:#fff; margin-top:14px; font-size:.9rem; word-break:break-all; padding:0 20px; }}
    .media-lightbox-close {{ position:absolute; top:16px; right:24px; color:#fff; font-size:2.2rem; line-height:1; cursor:pointer; }}
    </style>

    <script>
    function switchMediaTab(name) {{
        document.getElementById('tab-panel-files').style.display = (name === 'files') ? '' : 'none';
        document.getElementById('tab-panel-youtube').style.display = (name === 'youtube') ? '' : 'none';
        document.getElementById('tab-panel-links').style.display = (name === 'links') ? '' : 'none';
        document.getElementById('tab-btn-files').classList.toggle('active', name === 'files');
        document.getElementById('tab-btn-youtube').classList.toggle('active', name === 'youtube');
        document.getElementById('tab-btn-links').classList.toggle('active', name === 'links');
    }}
    function ytIdFromUrl(raw) {{
        // Same rule as BEJSON_CMS_PageEditorV2.py's ytIdFromUrlV2() and
        // this file's own _yt_id_from_url() -- kept identical on purpose.
        raw = raw.trim();
        if (/^[A-Za-z0-9_-]{{11}}$/.test(raw)) return raw;
        const m = raw.match(/(?:v=|youtu\\.be\\/|embed\\/)([A-Za-z0-9_-]{{11}})/);
        return m ? m[1] : null;
    }}
    function prepYtSubmit(form) {{
        const raw = document.getElementById('yt-add-url').value;
        if (!ytIdFromUrl(raw)) {{
            alert('Could not find a YouTube video ID in that URL. Paste the full watch URL or just the 11-character ID.');
            return false;
        }}
        return true;
    }}
    function toggleMediaRow(headerEl) {{
        headerEl.parentElement.classList.toggle('expanded');
    }}
    function toggleSelectAllMedia(checkbox) {{
        document.querySelectorAll('.media-select').forEach(cb => cb.checked = checkbox.checked);
        updateBulkToolbar();
    }}
    function updateBulkToolbar() {{
        var checked = Array.from(document.querySelectorAll('.media-select:checked'));
        document.getElementById('bulk-selected-count').textContent = checked.length + ' selected';
        document.getElementById('bulk-delete-btn').disabled = checked.length === 0;
        document.getElementById('bulk-delete-filenames').value = checked.map(cb => cb.value).join(',');
    }}
    function copyAssetPath(path) {{
        var ta = document.createElement('textarea');
        ta.value = path;
        document.body.appendChild(ta);
        ta.select();
        try {{ document.execCommand('copy'); }} catch (e) {{}}
        document.body.removeChild(ta);
    }}
    function renameAsset(filename, currentName) {{
        var name = prompt('Display name:', currentName);
        if (name === null || name.trim() === '') return;
        var form = document.createElement('form');
        form.method = 'POST';
        form.action = '/assets/rename/' + encodeURIComponent(filename);
        var input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'original_name';
        input.value = name;
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
    }}
    function renameExternalLink(mediaUuid, currentName) {{
        var name = prompt('Link name:', currentName);
        if (name === null || name.trim() === '') return;
        var form = document.createElement('form');
        form.method = 'POST';
        form.action = '/assets/external/rename/' + encodeURIComponent(mediaUuid);
        var input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'media_name';
        input.value = name;
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
    }}
    function openLightbox(fullSrc, caption) {{
        document.getElementById('media-lightbox-img').src = fullSrc;
        document.getElementById('media-lightbox-caption').textContent = caption || '';
        document.getElementById('media-lightbox').classList.add('open');
    }}
    // Event delegation via data-* attributes, not inline onclick string
    // interpolation -- same fix as pkg123's manage_authors() author-name
    // bug: HTML-escaping a name is not enough to make it safe inside inline
    // event-handler JS source, since the browser decodes entities in
    // attribute values before running the onclick as JS. Delegated once
    // here rather than per-row, so it also covers rows added later without
    // re-binding.
    document.body.addEventListener('click', function(ev) {{
        var t = ev.target.closest('.lightbox-trigger, .rename-asset-btn, .rename-ext-btn, .yt-thumb-link');
        if (!t) return;
        if (t.classList.contains('lightbox-trigger')) {{
            ev.stopPropagation();
            openLightbox(t.dataset.src, t.dataset.caption);
        }} else if (t.classList.contains('rename-asset-btn')) {{
            renameAsset(t.dataset.fname, t.dataset.name);
        }} else if (t.classList.contains('rename-ext-btn')) {{
            renameExternalLink(t.dataset.uuid, t.dataset.name);
        }} else if (t.classList.contains('yt-thumb-link')) {{
            window.open(t.dataset.url, '_blank');
        }}
    }}, true);
    function closeLightbox() {{
        document.getElementById('media-lightbox').classList.remove('open');
        document.getElementById('media-lightbox-img').src = '';
    }}
    </script>'''
    return R_raw(html, breadcrumbs=get_breadcrumbs(request.path), active_section='assets')


@media_cube.route('/assets/upload', methods=['POST'])
def assets_upload():
    db.mount()
    files = request.files.getlist('files')
    if not files or not files[0].filename:
        flash('Please select at least one file.', 'error')
        return redirect('/assets')

    queued_count = 0
    skipped_count = 0

    for f in files:
        if not f.filename:
            continue
        Uploaded_File_Extension = Path(f.filename).suffix.lower()
        if Uploaded_File_Extension not in ALLOWED_ASSET_EXTENSIONS:
            flash(f'"{f.filename}" skipped — file type not allowed.', 'error')
            skipped_count += 1
            continue

        if Uploaded_File_Extension in DIAGRAM_RAW_EXTENSIONS:
            try:
                raw_diagram_bytes = f.read()
                raw_diagram_text = raw_diagram_bytes.decode('utf-8', errors='replace')
                validation_report = cms_diagrams_validate_and_remediate(
                    raw_diagram_text, source_filename_str=f.filename
                )
                if not validation_report.get('valid') or not validation_report.get('diagram'):
                    error_summary = "; ".join(validation_report.get('errors') or ['Invalid diagram schema'])
                    flash(f'"{f.filename}" failed 104 Diagram Validation: {error_summary}', 'error')
                    skipped_count += 1
                    continue
                import json as _json_mod
                remediated_diagram_payload = validation_report['diagram']
                stored_name = f"{uuid.uuid4().hex}.diag.json"
                dest_path = ASSETS_DIR / stored_name
                dest_path.write_text(_json_mod.dumps(remediated_diagram_payload, indent=2), encoding='utf-8')
                diagram_display_name = remediated_diagram_payload.get('name') or Path(f.filename).stem
                if not diagram_display_name.lower().endswith('.diag.json'):
                    diagram_display_name = f"{diagram_display_name} ({f.filename})"
                _asset_process_queue.put({
                    "stored_name": stored_name,
                    "asset_original_name": diagram_display_name,
                    "asset_mime_type": DIAGRAM_MIME_TYPE,
                })
                queued_count += 1
                flash(
                    f'Diagram "{f.filename}" passed 104 Validation '
                    f'({validation_report["shape_count"]} shapes, '
                    f'{validation_report["connector_count"]} connectors, '
                    f'{validation_report["territory_count"]} territories).',
                    'success'
                )
            except Exception as diagram_upload_exc:
                flash(f'Error validating diagram "{f.filename}": {diagram_upload_exc}', 'error')
                skipped_count += 1
            continue

        stored_name = f"{uuid.uuid4().hex}{Uploaded_File_Extension}"
        dest_path = ASSETS_DIR / stored_name
        try:
            f.save(str(dest_path))  # streams straight to disk — never reads whole file into memory
            _asset_process_queue.put({
                "stored_name": stored_name,
                "asset_original_name": f.filename,
                "asset_mime_type": f.content_type,
            })
            queued_count += 1
        except Exception as e:
            flash(f'Error saving "{f.filename}": {e}', 'error')
            skipped_count += 1

    if queued_count:
        flash(f'{queued_count} file(s) queued for processing.' + (f' Skipped {skipped_count}.' if skipped_count else ''), 'success')
    elif skipped_count:
        flash(f'No files queued — {skipped_count} skipped.', 'error')

    return redirect('/assets')


@media_cube.route('/assets/delete/<path:filename>', methods=['POST'])
def assets_delete(filename):
    db.mount()
    filename = secure_filename(filename)
    matches = [a for a in db.get_records("MediaAsset") if a.get('asset_filename') == filename]
    if not matches:
        flash('File not found in Media Library.', 'error')
        return redirect('/assets')

    try:
        (ASSETS_DIR / filename).unlink(missing_ok=True)
        (THUMBS_DIR / (Path(filename).stem + ".jpg")).unlink(missing_ok=True)
    except Exception as e:
        logging.error(f"[ASSETS] Failed to delete file {filename}: {e}")

    Media_Record_Delete_Succeeded = db.delete_record("MediaAsset", "asset_filename", filename)
    if not Media_Record_Delete_Succeeded:
        flash('File deleted from disk, but the database record could not be removed — see log.', 'error')
    else:
        flash('File deleted.', 'success')
    return redirect('/assets')


@media_cube.route('/assets/bulk_delete', methods=['POST'])
def assets_bulk_delete():
    filenames = [f for f in (request.form.get('filenames', '') or '').split(',') if f]
    if not filenames:
        flash('No files selected.', 'error')
        return redirect('/assets')

    db.mount()
    deleted_count = 0
    for raw_name in filenames:
        filename = secure_filename(raw_name)
        try:
            (ASSETS_DIR / filename).unlink(missing_ok=True)
            (THUMBS_DIR / (Path(filename).stem + ".jpg")).unlink(missing_ok=True)
        except Exception as e:
            logging.error(f"[ASSETS] Bulk delete failed to remove file {filename}: {e}")
        if db.delete_record("MediaAsset", "asset_filename", filename):
            deleted_count += 1

    flash(f'Deleted {deleted_count} of {len(filenames)} selected file(s).',
          'success' if deleted_count == len(filenames) else 'error')
    return redirect('/assets')


@media_cube.route('/assets/replace/<path:filename>', methods=['POST'])
def assets_replace(filename):
    """Replaces the file's actual content while keeping the same stored
    filename and MediaAsset record - any page content already referencing
    /assets/<filename> keeps pointing at the same place, now showing the
    new file. Re-hashes, re-sizes, and regenerates the thumbnail."""
    db.mount()
    filename = secure_filename(filename)
    existing = next((a for a in db.get_records("MediaAsset") if a.get('asset_filename') == filename), None)
    if not existing:
        flash('File not found in Media Library.', 'error')
        return redirect('/assets')

    f = request.files.get('file')
    if not f or not f.filename:
        flash('Please choose a replacement file.', 'error')
        return redirect('/assets')

    ext = Path(filename).suffix.lower()
    dest_path = ASSETS_DIR / filename
    try:
        f.save(str(dest_path))  # overwrites in place, same stored filename
        file_hash = _get_file_hash(dest_path)
        db.update_record("MediaAsset", "asset_filename", filename, {
            "asset_file_hash": file_hash,
            "asset_file_size": dest_path.stat().st_size,
            "asset_mime_type": f.content_type or existing.get("asset_mime_type", ""),
            "asset_uploaded_at": datetime.now(timezone.utc).isoformat(),
        })
        if ext in _THUMBABLE_EXT:
            _make_thumbnail(filename)
        flash('File replaced.', 'success')
    except Exception as e:
        logging.error(f"[ASSETS] Replace failed for {filename}: {e}")
        flash(f'Replace failed: {e}', 'error')
    return redirect('/assets')


@media_cube.route('/assets/rename/<path:filename>', methods=['POST'])
def assets_rename(filename):
    """Renames the display name only — the physical stored filename never
    changes, so any page content already referencing /assets/<filename>
    keeps working."""
    db.mount()
    filename = secure_filename(filename)
    new_name = request.form.get('original_name', '').strip()
    if not new_name:
        flash('Name cannot be empty.', 'error')
        return redirect('/assets')

    ok = db.update_record("MediaAsset", "asset_filename", filename, {"asset_original_name": new_name})
    flash('Renamed.' if ok else 'Rename failed — file not found.', 'success' if ok else 'error')
    return redirect('/assets')


@media_cube.route('/assets/external/add', methods=['POST'])
def assets_external_add():
    db.mount()
    media_name = request.form.get('extmedia_name', '').strip()
    media_url = request.form.get('extmedia_url', '').strip()
    media_type = request.form.get('extmedia_type', 'other')
    if not media_name or not media_url:
        flash('Name and URL are required.', 'error')
        return redirect('/assets')

    db.add_record("ExternalMedia", {
        "extmedia_uuid": str(uuid.uuid4()),
        "extmedia_name": media_name,
        "extmedia_type": media_type,
        "extmedia_url": media_url,
        "extmedia_created_at": datetime.now(timezone.utc).isoformat(),
    })
    flash('External link added.', 'success')
    return redirect('/assets')


@media_cube.route('/assets/external/delete/<media_uuid>', methods=['POST'])
def assets_external_delete(media_uuid):
    db.mount()
    ok = db.delete_record("ExternalMedia", "extmedia_uuid", media_uuid)
    flash('Link deleted.' if ok else 'Delete failed — link not found.', 'success' if ok else 'error')
    return redirect('/assets')


@media_cube.route('/assets/external/rename/<media_uuid>', methods=['POST'])
def assets_external_rename(media_uuid):
    # Gives external links the same rename capability regular media files
    # already had via /assets/rename/<filename>.
    db.mount()
    new_name = request.form.get('media_name', '').strip()
    if not new_name:
        flash('Name cannot be empty.', 'error')
        return redirect('/assets')
    ok = db.update_record("ExternalMedia", "extmedia_uuid", media_uuid, {"extmedia_name": new_name})
    flash('Link renamed.' if ok else 'Rename failed — link not found.', 'success' if ok else 'error')
    return redirect('/assets')


@media_cube.route('/api/media/external_links', methods=['GET'])
def api_media_external_links():
    db.mount()
    records = db.get_records("ExternalMedia")
    records.sort(key=lambda r: r.get('extmedia_created_at') or '', reverse=True)
    return jsonify({"links": records})


@media_cube.route('/api/media/external/add', methods=['POST'])
def api_media_external_add():
    db.mount()
    data = request.get_json(silent=True) or request.form
    media_name = (data.get('extmedia_name') or '').strip()
    media_url = (data.get('extmedia_url') or '').strip()
    media_type = (data.get('extmedia_type') or 'other').strip().lower()
    if not media_name or not media_url:
        return jsonify({"success": False, "error": "Name and URL are required."}), 400

    new_uuid = str(uuid.uuid4())
    db.add_record("ExternalMedia", {
        "extmedia_uuid": new_uuid,
        "extmedia_name": media_name,
        "extmedia_type": media_type,
        "extmedia_url": media_url,
        "extmedia_created_at": datetime.now(timezone.utc).isoformat(),
    })
    return jsonify({
        "success": True,
        "link": {
            "extmedia_uuid": new_uuid,
            "extmedia_name": media_name,
            "extmedia_type": media_type,
            "extmedia_url": media_url
        }
    })


@media_cube.route('/assets/diagram/preview/<path:filename>', methods=['GET'])
def assets_diagram_preview(filename):
    db.mount()
    safe_diagram_filename = secure_filename(filename)
    diagram_asset_path = ASSETS_DIR / safe_diagram_filename
    if not diagram_asset_path.is_file():
        flash('Diagram file not found in Media Library.', 'error')
        return redirect('/assets')

    validation_report = cms_diagrams_validate_file(str(diagram_asset_path))
    inline_component_html = cms_diagrams_render_inline_from_file(str(diagram_asset_path))

    status_badge_html = (
        '<span style="padding:4px 10px; border-radius:4px; background:rgba(34,197,94,0.15); color:#22c55e; font-weight:700;">PASSED 104 VALIDATION</span>'
        if validation_report.get('valid')
        else '<span style="padding:4px 10px; border-radius:4px; background:rgba(222,38,38,0.15); color:#DE2626; font-weight:700;">ISSUES DETECTED</span>'
    )
    errors_list_html = "".join(
        f'<li style="color:#DE2626;">{_html_escape.escape(err_msg)}</li>'
        for err_msg in (validation_report.get('errors') or [])
    )
    warnings_list_html = "".join(
        f'<li style="color:#eab308;">{_html_escape.escape(warn_msg)}</li>'
        for warn_msg in (validation_report.get('warnings') or [])
    )

    preview_page_html = f'''
    <div class="page-header" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
      <div>
        <h1>Diagram Validator &amp; Preview</h1>
        <p>File: <code>{_html_escape.escape(safe_diagram_filename)}</code> &bull; Format: <code>{_html_escape.escape(validation_report.get("detected_format") or "unknown")}</code></p>
      </div>
      <div style="display:flex; gap:8px; align-items:center;">
        {status_badge_html}
        <a href="/assets" class="btn btn-secondary btn-sm">&larr; Back to Media</a>
      </div>
    </div>

    <div class="card" style="margin-bottom:20px;">
      <div class="card-header"><span class="card-title">104 Structural &amp; Relational Validation Report</span></div>
      <div style="display:flex; gap:24px; flex-wrap:wrap; font-size:0.9rem; margin-bottom:10px;">
        <div><strong>Shapes:</strong> {validation_report.get("shape_count", 0)}</div>
        <div><strong>Connectors:</strong> {validation_report.get("connector_count", 0)}</div>
        <div><strong>Territories:</strong> {validation_report.get("territory_count", 0)}</div>
      </div>
      {f'<ul style="margin:8px 0 0 18px;">{errors_list_html}{warnings_list_html}</ul>' if (errors_list_html or warnings_list_html) else '<p style="color:var(--text-secondary); margin:0;">Zero structural errors or warnings.</p>'}
    </div>

    <div class="card">
      <div class="card-header"><span class="card-title">Interactive 3-Tab Header Component Preview</span></div>
      {inline_component_html if inline_component_html else '<p style="color:#DE2626;">Could not render inline diagram component.</p>'}
    </div>
    '''
    return R(preview_page_html, breadcrumbs=get_breadcrumbs(request.path), active_section='assets')


@media_cube.route('/api/media/diagrams', methods=['GET'])
def api_media_diagrams_list():
    db.mount()
    all_media_records = db.get_records("MediaAsset")
    diagram_records_list = []
    for asset_row in all_media_records:
        asset_fname = asset_row.get("asset_filename") or ""
        asset_mime = (asset_row.get("asset_mime_type") or "").lower()
        asset_ext = Path(asset_fname).suffix.lower()
        if (
            asset_mime == DIAGRAM_MIME_TYPE
            or asset_fname.lower().endswith(".diag.json")
            or asset_ext in DIAGRAM_RAW_EXTENSIONS
        ):
            diagram_records_list.append({
                "asset_filename": asset_fname,
                "asset_original_name": asset_row.get("asset_original_name") or asset_fname,
                "asset_file_size": asset_row.get("asset_file_size") or 0,
                "asset_uploaded_at": asset_row.get("asset_uploaded_at") or "",
            })
    diagram_records_list.sort(key=lambda item: item.get("asset_uploaded_at") or "", reverse=True)
    return jsonify({"diagrams": diagram_records_list})


@media_cube.route('/api/media/diagram/render_inline/<path:filename>', methods=['GET'])
def api_media_diagram_render_inline(filename):
    safe_diagram_filename = secure_filename(filename)
    diagram_asset_path = ASSETS_DIR / safe_diagram_filename
    if not diagram_asset_path.is_file():
        return jsonify({"success": False, "error": "Diagram file not found."}), 404
    validation_report = cms_diagrams_validate_file(str(diagram_asset_path))
    if not validation_report.get("diagram"):
        return jsonify({
            "success": False,
            "error": "; ".join(validation_report.get("errors") or ["Invalid diagram."]),
            "validation": validation_report,
        }), 400
    inline_html = cms_diagrams_render_inline_from_file(str(diagram_asset_path))
    return jsonify({
        "success": True,
        "filename": safe_diagram_filename,
        "inline_html": inline_html,
        "validation": {
            "valid": validation_report["valid"],
            "detected_format": validation_report["detected_format"],
            "shape_count": validation_report["shape_count"],
            "connector_count": validation_report["connector_count"],
            "territory_count": validation_report["territory_count"],
            "errors": validation_report["errors"],
            "warnings": validation_report["warnings"],
        },
    })


# =============================================================================
# ROUTES — APPLICATIONS
# =============================================================================

