# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Content
Family:          BEJSON_CMS
Description:     Content Cube: Page/Link CRUD, Category management, Author profiles, Standalone Apps, HTML import pipeline. Uses CMSCore (lib_bejson_CMS_cms_core), the same data layer as the rest of the Flask app — NOT lib_bejson_CMS_cms_mfdb (that manager is CLI-only, used by cms-manage.py, and is a different schema/data layer).
Version:         18.30
Library_Version: 61
Date:            2026-11-03
RELATIONAL_ID:  1175f8c1-1b4e-4d70-a1f4-0b616f56cda4
"""

VERSION = 1830

import os
import gc
import uuid
import re
import time
import shutil
import logging
import zipfile
import html as _html_escape
from flask import Blueprint, request, redirect, flash, send_file, jsonify
from werkzeug.utils import secure_filename

from BEJSON_CMS_Shared import db, R, R_raw, get_breadcrumbs, get_image_assets, require_auth, APPS_STORAGE
from lib_bejson_Core_bejson_path_guard import safe_extract_zip

try:
    from bs4 import BeautifulSoup
    _BS4_OK = True
except ImportError:
    _BS4_OK = False

from services.svc_app_manager import (
    delete_standalone_app as svc_delete_standalone_app,
    is_valid_app_uuid as svc_is_valid_app_uuid,
    scan_zip_html_entries as svc_scan_zip_html_entries,
)

apps_cube = Blueprint('apps', __name__)

def _apps_storage_dir():
    import sys as _sys
    mod = _sys.modules.get("BEJSON_CMS_Content")
    if mod is not None and hasattr(mod, "APPS_STORAGE"):
        return mod.APPS_STORAGE
    return APPS_STORAGE


def _apps_db():
    import sys as _sys
    mod = _sys.modules.get("BEJSON_CMS_Content")
    if mod is not None and hasattr(mod, "db"):
        return mod.db
    return db



ASSETS_PER_PAGE = 24


@apps_cube.route('/apps')
def apps_list():
    _apps_db().mount()
    Standalone_App_Records = _apps_db().get_records("StandaloneApp")
    
    html = '''
    <div class="page-header"><h1>Applications</h1><p>Manage standalone HTML/JS applications</p></div>
    <div class="toolbar"><a href="/apps/new" class="btn btn-primary">+ Import App</a></div>
    <div class="grid">{% for a in apps %}<div class="card"><div style="display:flex;justify-content:space-between;align-items:start;"><div><h3 style="margin-bottom:10px;">{{ a.app_name }}</h3><p style="color:var(--text-secondary);font-size:0.9rem;">{{ a.app_description or \'No description\' }}</p><p style="color:var(--text-secondary);font-size:0.8rem;margin-top:10px;">Slug: <code>{{ a.app_slug }}</code></p></div>{% if a.app_featured_img %}<img src="/assets/{{ a.app_featured_img }}" style="width:80px;height:80px;object-fit:cover;border-radius:6px;">{% endif %}</div><div style="margin-top:20px;display:flex;gap:10px;"><a href="/apps/edit/{{ a.app_uuid }}" class="btn btn-primary btn-sm">Edit</a><a href="/apps/view/{{ a.app_uuid }}" class="btn btn-secondary btn-sm">View</a><form method="post" action="/apps/delete/{{ a.app_uuid }}" style="display:inline;" onsubmit="return confirm(\'Delete app?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form></div></div>{% endfor %}</div>
    {% if not apps %}<div class="card empty-state"><h3>No applications yet</h3><p>Import HTML files or ZIP archives</p><br><a href="/apps/new" class="btn btn-primary">Import App</a></div>{% endif %}'''
    return R(html, apps=Standalone_App_Records, breadcrumbs=get_breadcrumbs(request.path), active_section='apps')


@apps_cube.route('/apps/new', methods=['GET', 'POST'])
def app_new():
    assets = get_image_assets()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        Submitted_App_Description = request.form.get('desc', '')
        entry_file = request.form.get('app_entry_file', 'index.html')
        app_image = request.form.get('app_featured_img', '')
        if not name:
            return "App name required", 400
        uploaded_file = request.files.get('app_file')
        new_uuid = str(uuid.uuid4())
        slug = re.sub(r'[^a-z0-9]', '-', name.lower()).strip('-')
        app_dir = os.path.join(_apps_storage_dir(), new_uuid)
        os.makedirs(app_dir, exist_ok=True)
        _t0 = time.perf_counter()
        if uploaded_file and uploaded_file.filename:
            filename = secure_filename(uploaded_file.filename)
            if filename.endswith('.zip'):
                zip_path = os.path.join(app_dir, 'temp.zip')
                _t_save0 = time.perf_counter()
                uploaded_file.save(zip_path)
                _t_save1 = time.perf_counter()
                with zipfile.ZipFile(zip_path, 'r') as z:
                    _MAX_EXTRACTED_BYTES = 300 * 1024 * 1024  # 300MB — generous for a small app bundle, guards against a decompression bomb
                    _total_uncompressed = sum(i.file_size for i in z.infolist())
                    if _total_uncompressed > _MAX_EXTRACTED_BYTES:
                        os.remove(zip_path)
                        flash(f'App ZIP rejected — {_total_uncompressed // (1024*1024)}MB uncompressed exceeds the {_MAX_EXTRACTED_BYTES // (1024*1024)}MB safety cap.', 'error')
                        return redirect('/apps/new')
                    try:
                        safe_extract_zip(z, app_dir)
                    except ValueError as _e:
                        os.remove(zip_path)
                        shutil.rmtree(app_dir, ignore_errors=True)
                        flash(f'App ZIP rejected — contains a member that would extract outside the app folder ({_e}).', 'error')
                        return redirect('/apps/new')
                _t_extract1 = time.perf_counter()
                os.remove(zip_path)
                gc.collect()
                logging.debug(f"[IMPORT] app_new zip_save_ms={(_t_save1-_t_save0)*1000:.1f} "
                              f"zip_extract_ms={(_t_extract1-_t_save1)*1000:.1f}")
            else:
                uploaded_file.save(os.path.join(app_dir, filename))
                entry_file = filename
        _apps_db().mount()
        _t_add0 = time.perf_counter()
        _apps_db().add_record("StandaloneApp", {"app_uuid": new_uuid, "app_name": name, "app_slug": slug,
            "app_description": Submitted_App_Description, "app_entry_file": entry_file, "app_featured_img": app_image})
        logging.debug(f"[IMPORT] app_new add_record_ms={(time.perf_counter()-_t_add0)*1000:.1f} "
                      f"total_ms={(time.perf_counter()-_t0)*1000:.1f}")
        
        flash(f'App "{name}" imported.', 'success')
        return redirect('/apps')
    html = '''
    <div class="page-header"><h1>Import Application</h1><p>Add a standalone application</p></div>
    <form method="POST" enctype="multipart/form-data" class="card" id="appForm">
        <div class="form-group"><label class="form-label">App Name *</label><input type="text" name="name" class="form-control" required></div>
        <div class="form-group"><label class="form-label">Description</label><textarea name="desc" class="form-control"></textarea></div>
        <div class="form-group">
            <label class="form-label">Entry File (e.g., index.html)</label>
            <div style="display:flex;gap:10px;">
                <select name="app_entry_file" id="entryFileSelect" class="form-control" style="flex:1;">
                    <option value="index.html">index.html</option>
                </select>
                <input type="text" id="entryFileText" class="form-control" style="flex:1;display:none;" placeholder="Or type manually...">
                <button type="button" class="btn btn-secondary" onclick="toggleEntryMode()">Edit Manually</button>
            </div>
        </div>
        <div class="form-group"><label class="form-label">Featured Image</label><select name="app_featured_img" class="form-control"><option value="">-- No image --</option>{% for a in assets %}<option value="{{ a }}">{{ a }}</option>{% endfor %}</select></div>
        <div class="form-group">
            <label class="form-label">App File (HTML or ZIP) *</label>
            <div style="display:flex;gap:10px;">
                <input type="file" name="app_file" id="appFileInput" class="form-control" accept=".html,.htm,.zip" required onchange="handleFileChange()">
                <button type="button" class="btn btn-secondary" id="scanBtn" onclick="scanZip()" style="display:none;">Scan ZIP</button>
            </div>
        </div>
        <div style="display:flex;gap:10px;margin-top:30px;"><button type="submit" class="btn btn-primary">Import App</button><a href="/apps" class="btn btn-secondary">Cancel</a></div>
    </form>
    <script>
    function toggleEntryMode() {
        const sel = document.getElementById('entryFileSelect');
        const txt = document.getElementById('entryFileText');
        if (sel.style.display === 'none') {
            sel.style.display = 'block';
            txt.style.display = 'none';
            sel.name = 'app_entry_file';
            txt.name = '';
        } else {
            sel.style.display = 'none';
            txt.style.display = 'block';
            sel.name = '';
            txt.name = 'app_entry_file';
        }
    }

    function handleFileChange() {
        const fileIn = document.getElementById('appFileInput');
        const scanBtn = document.getElementById('scanBtn');
        const sel = document.getElementById('entryFileSelect');
        
        if (fileIn.files.length > 0) {
            const file = fileIn.files[0];
            if (file.name.toLowerCase().endsWith('.zip')) {
                scanBtn.style.display = 'block';
            } else {
                scanBtn.style.display = 'none';
                // Auto-populate for single HTML
                if (file.name.toLowerCase().match(/\\.html?$/)) {
                    sel.innerHTML = `<option value="${file.name}">${file.name}</option>`;
                }
            }
        }
    }

    async function scanZip() {
        const fileIn = document.getElementById('appFileInput');
        if (fileIn.files.length === 0) return;
        
        const formData = new FormData();
        formData.append('app_file', fileIn.files[0]);
        
        const scanBtn = document.getElementById('scanBtn');
        scanBtn.disabled = true;
        scanBtn.textContent = 'Scanning...';
        
        try {
            const res = await fetch('/api/apps/scan_zip', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();
            if (data.success) {
                const sel = document.getElementById('entryFileSelect');
                sel.innerHTML = '';
                if (data.files.length === 0) {
                    sel.innerHTML = '<option value="index.html">No HTML files found (default: index.html)</option>';
                } else {
                    data.files.forEach(f => {
                        const opt = document.createElement('option');
                        opt.value = f;
                        opt.textContent = f;
                        if (f.toLowerCase() === 'index.html') opt.selected = true;
                        sel.appendChild(opt);
                    });
                }
            } else {
                alert('Scan failed: ' + data.error);
            }
        } catch (e) {
            alert('Error scanning ZIP: ' + e);
        } finally {
            scanBtn.disabled = false;
            scanBtn.textContent = 'Scan ZIP';
        }
    }
    </script>'''
    return R(html, assets=assets, breadcrumbs=get_breadcrumbs(request.path), active_section='apps')


@apps_cube.route('/apps/edit/<app_uuid>', methods=['GET', 'POST'])
def app_edit(app_uuid):
    _apps_db().mount()
    apps = _apps_db().get_records("StandaloneApp")
    app_data = next((a for a in apps if a['app_uuid'] == app_uuid), None)
    if not app_data:
        flash('App not found.', 'error')
        return redirect('/apps')

    assets = get_image_assets()
    app_dir = os.path.join(_apps_storage_dir(), app_uuid)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        Submitted_App_Description = request.form.get('desc', '')
        entry_file = request.form.get('app_entry_file', app_data.get('app_entry_file', 'index.html')).strip()
        app_image = request.form.get('app_featured_img', '')
        if not name:
            return "App name required", 400

        uploaded_file = request.files.get('app_file')
        if uploaded_file and uploaded_file.filename:
            # Replacing the app payload: wipe the old files and re-extract, same
            # logic as app_new(), so a wrong upload can be fully corrected.
            if os.path.exists(app_dir):
                shutil.rmtree(app_dir)
            os.makedirs(app_dir, exist_ok=True)
            filename = secure_filename(uploaded_file.filename)
            if filename.endswith('.zip'):
                zip_path = os.path.join(app_dir, 'temp.zip')
                uploaded_file.save(zip_path)
                with zipfile.ZipFile(zip_path, 'r') as z:
                    _MAX_EXTRACTED_BYTES = 300 * 1024 * 1024
                    _total_uncompressed = sum(i.file_size for i in z.infolist())
                    if _total_uncompressed > _MAX_EXTRACTED_BYTES:
                        os.remove(zip_path)
                        flash(f'App ZIP rejected — {_total_uncompressed // (1024*1024)}MB uncompressed exceeds the {_MAX_EXTRACTED_BYTES // (1024*1024)}MB safety cap.', 'error')
                        return redirect(f'/apps/edit/{app_uuid}')
                    try:
                        safe_extract_zip(z, app_dir)
                    except ValueError as _e:
                        os.remove(zip_path)
                        flash(f'App ZIP rejected — contains a member that would extract outside the app folder ({_e}).', 'error')
                        return redirect(f'/apps/edit/{app_uuid}')
                os.remove(zip_path)
                gc.collect()
            else:
                uploaded_file.save(os.path.join(app_dir, filename))
                entry_file = filename

        _apps_db().update_record("StandaloneApp", "app_uuid", app_uuid, {
            "app_name": name, "app_description": Submitted_App_Description, "app_entry_file": entry_file, "app_featured_img": app_image,
        })
        flash(f'App "{name}" updated.', 'success')
        return redirect('/apps')

    image_options = '<option value="">-- No image --</option>' + "".join(
        f'<option value="{a}" {"selected" if a == app_data.get("app_featured_img") else ""}>{a}</option>' for a in assets
    )
    html = f'''
    <div class="page-header"><h1>Edit Application</h1><p>Update this application\\'s details, image, or replace its file</p></div>
    <form method="POST" enctype="multipart/form-data" class="card">
        <div class="form-group"><label class="form-label">App Name *</label><input type="text" name="name" class="form-control" value="{_html_escape.escape(app_data.get("app_name",""))}" required></div>
        <div class="form-group"><label class="form-label">Description</label><textarea name="desc" class="form-control">{_html_escape.escape(app_data.get("app_description") or "")}</textarea></div>
        <div class="form-group">
            <label class="form-label">Entry File (e.g., index.html)</label>
            <input type="text" name="app_entry_file" class="form-control" value="{_html_escape.escape(app_data.get("app_entry_file","index.html"))}">
        </div>
        <div class="form-group"><label class="form-label">Featured Image</label><select name="app_featured_img" class="form-control">{image_options}</select></div>
        <div class="form-group">
            <label class="form-label">Replace App File (optional — HTML or ZIP)</label>
            <input type="file" name="app_file" class="form-control" accept=".html,.htm,.zip">
            <p style="color:var(--text-secondary);font-size:.8rem;margin-top:6px;">Leave blank to keep the currently imported file(s). Uploading a new file replaces everything currently stored for this app.</p>
        </div>
        <div style="display:flex;gap:10px;margin-top:30px;"><button type="submit" class="btn btn-primary">Save Changes</button><a href="/apps" class="btn btn-secondary">Cancel</a></div>
    </form>'''
    return R_raw(html, breadcrumbs=get_breadcrumbs(request.path), active_section='apps')


@apps_cube.route('/api/apps/scan_zip', methods=['POST'])
@require_auth
def api_apps_scan_zip():
    file = request.files.get('app_file')
    if not file or not file.filename.endswith('.zip'):
        return jsonify({"success": False, "error": "No ZIP file uploaded"})
    
    html_files = []
    try:
        with zipfile.ZipFile(file, 'r') as z:
            # Same 300MB uncompressed-size guard as app_new()/app_edit() —
            # this endpoint was missing it, letting a crafted ZIP enumerate
            # an unbounded number of entries before any size check ran.
            _MAX_EXTRACTED_BYTES = 300 * 1024 * 1024
            _total_uncompressed = sum(i.file_size for i in z.infolist())
            if _total_uncompressed > _MAX_EXTRACTED_BYTES:
                return jsonify({"success": False, "error": f"ZIP rejected — {_total_uncompressed // (1024*1024)}MB uncompressed exceeds the {_MAX_EXTRACTED_BYTES // (1024*1024)}MB safety cap."})
            for info in z.infolist():
                if info.filename.lower().endswith(('.html', '.htm')):
                    html_files.append(info.filename)
        return jsonify({"success": True, "files": sorted(html_files)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@apps_cube.route('/apps/delete/<app_uuid>', methods=['POST'])
def app_delete(app_uuid):
    # Confirmed live (2026-08-25): app_uuid was used unvalidated in
    # os.path.join() then shutil.rmtree() -- a request with app_uuid=".."
    # resolves app_dir to _apps_storage_dir()'s own parent and recursively
    # deletes everything inside it (the entire mfdb/ tree: site_master,
    # pages_db, assets, standalone_apps), not just one app's folder.
    # Reproduced and confirmed destructive in an isolated test copy before
    # this fix -- validate before any path use, same as serve_app_static().
    try:
        uuid.UUID(app_uuid)
    except ValueError:
        flash('Invalid app ID.', 'error')
        return redirect('/apps')

    _apps_db().mount()
    _apps_db().delete_record("StandaloneApp", "app_uuid", app_uuid)
    
    app_dir = os.path.join(_apps_storage_dir(), app_uuid)
    if os.path.exists(app_dir):
        shutil.rmtree(app_dir)
    flash('App deleted.', 'success')
    return redirect('/apps')


@apps_cube.route('/apps/view/<app_uuid>')
def serve_app(app_uuid):
    # Same class of issue as app_delete() above: app_uuid reached
    # os.path.join()/os.path.exists() with no validation. Lower severity
    # here (no delete), but a crafted app_uuid could still probe file
    # existence outside _apps_storage_dir(). Validate for consistency with
    # serve_app_static(), which already does this correctly.
    try:
        uuid.UUID(app_uuid)
    except ValueError:
        return "Invalid app ID", 400

    app_dir = os.path.join(_apps_storage_dir(), app_uuid)
    if not os.path.exists(app_dir):
        return "App not found", 404
    _apps_db().mount()
    apps = _apps_db().get_records("StandaloneApp")
    
    app_data = next((a for a in apps if a['app_uuid'] == app_uuid), None)
    if not app_data:
        return "App not found in database", 404
    entry_file = app_data.get('app_entry_file', 'index.html')
    entry_path = os.path.join(app_dir, entry_file)
    if not os.path.exists(entry_path):
        return "Entry file not found", 404
    return send_file(entry_path)


@apps_cube.route('/apps/view/<app_uuid>/<path:filename>')
def serve_app_static(app_uuid, filename):
    # Validate app_uuid is a proper UUID to prevent path traversal
    try:
        uuid.UUID(app_uuid)
    except ValueError:
        return 'Invalid app ID', 400
    safe_root = os.path.realpath(_apps_storage_dir())
    file_path = os.path.realpath(os.path.join(_apps_storage_dir(), app_uuid, filename))
    if not file_path.startswith(safe_root + os.sep):
        return 'Access denied', 403
    if os.path.exists(file_path):
        return send_file(file_path)
    return 'File not found', 404


# =============================================================================
# ROUTES — SITE CONFIG
