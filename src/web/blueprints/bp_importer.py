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
import json
import uuid
import re
import time
import logging
import html as _html_escape
from datetime import datetime
from flask import Blueprint, request, redirect, flash, jsonify
from werkzeug.utils import secure_filename

from BEJSON_CMS_Shared import db, R_raw, get_breadcrumbs, require_auth, PAGES_DB_DIR, DEFAULT_FEATURED_IMAGE, UPLOAD_TMP
from lib_bejson_CMS_md2html import convert_markdown_to_cms_article

try:
    from bs4 import BeautifulSoup
    _BS4_OK = True
except ImportError:
    _BS4_OK = False

from services.svc_import_pipeline import (
    extract_from_html as svc_extract_from_html,
    extract_from_import_file as svc_extract_from_import_file,
    strip_word_html as svc_strip_word_html,
)

importer_cube = Blueprint('importer', __name__)


# ROUTES — AD MANAGER (integrated from BEJSON_Ad_Manager.py)
# =============================================================================


def _strip_word_html(soup):
    """
    Remove Microsoft Word HTML artefacts from a BeautifulSoup tree.
    Targets: o:p tags, MsoXxx classes, mso- inline styles, Word section divs,
    empty paragraphs left by Word, and Word-generated footer boilerplate.
    """
    # Remove <o:p> tags (Word XML namespace leftovers)
    for tag in soup.find_all('o:p'):
        tag.decompose()

    # Remove any tag whose class list contains a "Mso" class
    for tag in soup.find_all(True):
        classes = tag.get('class', [])
        if any('Mso' in c for c in classes):
            tag.unwrap()  # keep inner text, drop the wrapper

    # Remove inline mso- styles but keep the element
    for tag in soup.find_all(True, style=True):
        style = tag.get('style', '')
        if 'mso-' in style:
            # Strip only the mso-* declarations, leave other styles
            cleaned = '; '.join(
                p for p in style.split(';') if 'mso-' not in p.lower()
            ).strip().strip(';')
            if cleaned:
                tag['style'] = cleaned
            else:
                del tag['style']

    # Remove Word section divs
    for tag in soup.find_all('div', id=re.compile(r'WordSection|Section\d', re.I)):
        tag.unwrap()
    for tag in soup.find_all('div', class_=re.compile(r'WordSection|Section\d', re.I)):
        tag.unwrap()

    # Remove footer / boilerplate elements that contain only Word/AI watermark text
    _WATERMARK_PATTERNS = re.compile(
        r'(microsoft\s+word|generated\s+by|created\s+with|renderer:|'
        r'claude\s+ai|gemini\s+ai|openai|chatgpt|copilot)',
        re.I
    )
    for tag in soup.find_all(['footer', 'div', 'p', 'span']):
        Tag_Preview_Text = tag.get_text(strip=True)
        # Only remove short boilerplate nodes (< 200 chars) matching watermark patterns
        if Tag_Preview_Text and len(Tag_Preview_Text) < 200 and _WATERMARK_PATTERNS.search(Tag_Preview_Text):
            # Make sure it doesn't contain meaningful body content
            if not tag.find(['h1', 'h2', 'h3', 'ul', 'ol', 'table']):
                tag.decompose()

    # Remove div.meta watermark containers
    for tag in soup.find_all('div', class_='meta'):
        tag.decompose()

    return soup


def extract_from_html(html_bytes):
    """
    Parse an HTML document and return (title, body_html, preview_text).
    Strips scripts, styles, Word artefacts, and AI watermarks.
    Requires beautifulsoup4; falls back to raw text extraction if unavailable.
    """
    if not _BS4_OK:
        Imported_Html_Raw_Bytes = html_bytes.decode('utf-8', errors='replace')
        title = re.search(r'<title[^>]*>(.*?)</title>', Imported_Html_Raw_Bytes, re.I | re.S)
        title = title.group(1).strip() if title else 'Imported Page'
        body  = re.sub(r'<[^>]+>', ' ', Imported_Html_Raw_Bytes)
        body  = re.sub(r'\s+', ' ', body).strip()
        return title, f'<p>{body[:50000]}</p>', body[:200]

    soup = BeautifulSoup(html_bytes, 'html.parser')

    # --- Title ---
    title_tag = soup.find('title')
    title = title_tag.get_text(strip=True) if title_tag else ''
    if not title:
        h1 = soup.find('h1')
        title = h1.get_text(strip=True) if h1 else 'Imported Page'

    # --- Body ---
    Parsed_Body_Tag = soup.find('body') or soup

    # Remove noise elements
    for tag in Parsed_Body_Tag.find_all(['script', 'style', 'noscript', 'link', 'meta']):
        tag.decompose()

    # Strip Word HTML artefacts + AI watermarks
    Cleaned_Body_Html = _strip_word_html(Parsed_Body_Tag)

    # Ensure all tables are enclosed in horizontal scroll containers (zero page widening)
    for table_tag in Cleaned_Body_Html.find_all("table"):
        parent_tag = table_tag.parent
        if not (parent_tag and parent_tag.name == "div" and any(cls in parent_tag.get("class", []) for cls in ("table-container", "table-responsive", "table-scroll-container"))):
            wrapper_div = soup.new_tag("div", **{"class": "table-container"})
            table_tag.wrap(wrapper_div)

    body_html = Cleaned_Body_Html.decode_contents().strip()

    # Preview text
    preview = re.sub(r'\s+', ' ', Cleaned_Body_Html.get_text(separator=' ', strip=True))[:200]

    return title, body_html, preview


def extract_from_import_file(filename, raw_bytes):
    """
    Extract (title, body_html, preview_text, markdown_body, file_kind) from either
    a Markdown (.md/.markdown) or HTML (.html/.htm) file.
    """
    lower_name = (filename or '').lower()
    if lower_name.endswith(('.md', '.markdown')):
        md_text = raw_bytes.decode('utf-8', errors='replace')
        stem = os.path.splitext(os.path.basename(filename))[0]
        fallback_title = stem.replace('_', ' ').replace('-', ' ').title() or 'Imported Article'
        parsed = convert_markdown_to_cms_article(md_text, fallback_title)
        wrapped_html = f'<article class="bejson-cms-article">\n{parsed["html_body"]}\n</article>'
        preview_text = parsed.get('excerpt') or parsed.get('title') or ''
        return parsed['title'], wrapped_html, preview_text[:200], md_text, 'markdown'
    else:
        title, body_html, preview_text = extract_from_html(raw_bytes)
        return title, body_html, preview_text, '', 'html'


def _create_import_page(title, category, body_html, author='', sync_count=True, markdown_body='', page_type='page'):
    """Register a new PageRecord in the master DB and write the page content file.

    sync_count: pass False when calling this in a loop over multiple files;
    callers must then call db.sync_manifest_count("PageRecord") once after
    the loop finishes to avoid one manifest fsync per imported page.
    """
    _t0 = time.perf_counter()
    new_uuid = str(uuid.uuid4())
    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
    normalized_type = page_type if page_type in ('page', 'blog', 'article') else 'page'

    db.mount()
    _t_add0 = time.perf_counter()
    db.add_record("PageRecord", {
        "page_uuid":    new_uuid,
        "page_title":   title,
        "page_slug":    slug,
        "page_cat_name": category,
        "page_type":    normalized_type,
        "page_created_at":   datetime.now().strftime("%Y-%m-%d"),
        "page_external_url": None,
        "page_author_name":   author,
        "page_featured_img": DEFAULT_FEATURED_IMAGE,
        "page_is_standalone_flag": (normalized_type == "page"),
    }, sync_count=sync_count)
    _t_add1 = time.perf_counter()
    

    # Write per-page content file
    pfile = os.path.join(PAGES_DB_DIR, f"{new_uuid}.json")
    # Create content file using standardized BEJSON 104db structure
    content_doc = {
        "Format": "BEJSON", "Format_Version": "104db", "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_title", "type": "string", "Record_Type_Parent": "PageMeta"},
            {"name": "html_body", "type": "string", "Record_Type_Parent": "Content"},
            {"name": "markdown_body", "type": "string", "Record_Type_Parent": "Content"},
            {"name": "source_code", "type": "string", "Record_Type_Parent": "Content"}
        ],
        "Values": [
            ["PageMeta", title, None, None, None],
            ["Content", None, body_html, markdown_body or "", ""]
        ]
    }
    _t_file0 = time.perf_counter()
    tmp = pfile + ".tmp"
    with open(tmp, "w") as f:
        json.dump(content_doc, f, indent=2)
    os.replace(tmp, pfile)  # atomic write, matching cms-manage.py's pattern
    _t_file1 = time.perf_counter()
    logging.debug(
        f"[IMPORT] _create_import_page title={title!r} type={normalized_type} sync_count={sync_count} "
        f"add_record_ms={(_t_add1-_t_add0)*1000:.1f} content_file_write_ms={(_t_file1-_t_file0)*1000:.1f} "
        f"total_ms={(time.perf_counter()-_t0)*1000:.1f}"
    )
    return new_uuid


@importer_cube.route('/import', methods=['GET'])
def import_index():
    db.mount()
    cats = db.get_records("Category")
    authors = db.get_records("AuthorProfile")

    if not cats:
        cats = [{'cat_name': 'Uncategorized', 'cat_slug': 'uncategorized'}]

    bs4_warn = '' if _BS4_OK else '''
    <div class="alert alert-error" style="margin-bottom:20px;">
      ⚠ <strong>beautifulsoup4</strong> is not installed.
      Install it with <code>pip install beautifulsoup4</code> for full HTML parsing.
      Markdown (.md) and basic HTML extraction will still work without it.
    </div>'''

    html = f'''
    {bs4_warn}
    <div class="page-header"><h1>HTML &amp; Markdown Import</h1>
    <p>Upload Markdown (<code>.md</code>) or HTML (<code>.html</code>) drops and import them as native CMS articles or pages. Markdown files are converted to style-agnostic <code>&lt;article class="bejson-cms-article"&gt;</code> HTML with responsive tables, callouts, and code blocks.</p></div>
    <form action="/import/preview" method="POST" enctype="multipart/form-data">
      <div class="card">
        <div class="card-header"><span class="card-title">📂 Select HTML or Markdown Files</span></div>
        <div id="dropZone" onclick="document.getElementById('fileInput').click()"
             style="border:2px dashed var(--border);border-radius:8px;padding:48px 24px;text-align:center;cursor:pointer;transition:.2s;"
             ondragover="event.preventDefault();this.style.borderColor='var(--accent)'"
             ondragleave="this.style.borderColor='var(--border)'"
             ondrop="event.preventDefault();this.style.borderColor='var(--border)';document.getElementById('fileInput').files=event.dataTransfer.files;showFiles(document.getElementById('fileInput'))">
          <div style="font-size:2.5rem;margin-bottom:12px;">📄</div>
          <p style="color:var(--text-secondary);margin-bottom:14px;">Click to browse or drag &amp; drop <code>.md</code>, <code>.markdown</code>, <code>.html</code>, or <code>.htm</code> files</p>
          <input type="file" id="fileInput" name="html_files" multiple accept=".html,.htm,.md,.markdown"
                 style="display:none" onchange="showFiles(this)">
          <span class="btn btn-secondary">Browse Files</span>
        </div>
        <div id="fileList" style="margin-top:16px;"></div>
      </div>
      <div class="card">
        <div class="card-header"><span class="card-title">⚙️ Import Settings</span></div>
        <div class="grid-2" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;">
          <div class="form-group">
            <label class="form-label">Target Category *</label>
            <select name="category" class="form-control" required>
              <option value="" disabled selected>-- Select Target Category --</option>
              {"".join(f'<option value="{c["cat_name"]}">{c["cat_name"]}</option>' for c in cats)}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Author (optional)</label>
            <select name="author" class="form-control"><option value="">-- Select author --</option>
              {"".join(f'<option value="{_html_escape.escape(a["author_display_name"])}">{_html_escape.escape(a["author_display_name"])}</option>' for a in authors)}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Page Type</label>
            <select name="page_type" class="form-control">
              <option value="blog" selected>blog (Article / Post)</option>
              <option value="article">article</option>
              <option value="page">page (Standalone Page)</option>
            </select>
          </div>
        </div>
        <div class="form-group" style="display:flex;align-items:center;gap:12px;margin-top:16px;">
          <input type="checkbox" name="skip_preview" id="skip_preview" style="width:20px;height:20px;accent-color:var(--accent);">
          <label for="skip_preview" style="margin:0;font-size:.95rem;font-weight:700;">Direct Import (Skip Preview)</label>
        </div>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <button type="submit" class="btn btn-primary">🔍 Preview &amp; Review →</button>
      </div>
    </form>
    <script>
    function showFiles(inp) {{
      const list = document.getElementById('fileList');
      list.innerHTML = '';
      if (!inp.files.length) return;
      const hdr = document.createElement('p');
      hdr.style = 'font-size:.85rem;color:var(--text-secondary);margin-bottom:8px;font-weight:600;';
      hdr.textContent = inp.files.length + ' file(s) selected:';
      list.appendChild(hdr);
      for (const f of inp.files) {{
        const isMd = f.name.toLowerCase().endsWith('.md') || f.name.toLowerCase().endsWith('.markdown');
        const badge = isMd ? '<span class="badge" style="background:var(--accent);color:#fff;padding:2px 6px;border-radius:4px;font-size:0.7rem;margin-left:8px;">MD</span>' : '<span class="badge" style="background:var(--border);color:var(--text-primary);padding:2px 6px;border-radius:4px;font-size:0.7rem;margin-left:8px;">HTML</span>';
        const item = document.createElement('div');
        item.style = 'background:var(--bg-secondary);border:1px solid var(--border);border-radius:8px;padding:14px 18px;margin-bottom:10px;display:flex;align-items:center;gap:14px;';
        item.innerHTML = '<span style="font-size:1.4rem;">' + (isMd ? '📝' : '📄') + '</span><div><div style="font-weight:600;font-size:.9rem;">' + f.name + badge + '</div><div style="font-size:.78rem;color:var(--text-secondary);">' + (f.size/1024).toFixed(1) + ' KB</div></div>';
        list.appendChild(item);
      }}
    }}
    </script>'''
    return R_raw(html, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@importer_cube.route('/import/preview', methods=['POST'])
def import_preview():
    files    = request.files.getlist('html_files')
    category = request.form.get('category', '').strip()
    author   = request.form.get('author', '').strip()
    page_type = request.form.get('page_type', 'blog').strip() or 'blog'
    skip_preview = request.form.get('skip_preview') == 'on'

    if not category:
        flash('Target category is required for import.', 'error')
        return redirect('/import')

    if not files or not files[0].filename:
        flash('Please select at least one HTML or Markdown file.', 'error')
        return redirect('/import')

    if skip_preview:
        success_count = 0
        _batch_t0 = time.perf_counter()
        logging.debug(f"[IMPORT] file_import skip_preview START file_count={len(files)}")
        for f in files:
            if not f.filename: continue
            _file_t0 = time.perf_counter()
            try:
                _t_read0 = time.perf_counter()
                raw = f.read()
                _t_read1 = time.perf_counter()
                title, body_html, _, md_body, _ = extract_from_import_file(f.filename, raw)
                _t_extract1 = time.perf_counter()
                _create_import_page(title, category, body_html, author, sync_count=False, markdown_body=md_body, page_type=page_type)
                success_count += 1
                logging.debug(
                    f"[IMPORT] file_import FILE filename={f.filename} "
                    f"read_ms={(_t_read1-_t_read0)*1000:.1f} extract_ms={(_t_extract1-_t_read1)*1000:.1f} "
                    f"file_total_ms={(time.perf_counter()-_file_t0)*1000:.1f}"
                )
            except Exception as e:
                flash(f'Error importing {f.filename}: {e}', 'error')
                logging.debug(f"[IMPORT] file_import FILE ERROR filename={f.filename} "
                              f"file_total_ms={(time.perf_counter()-_file_t0)*1000:.1f} error={e}")
        if success_count > 0:
            _t_sync0 = time.perf_counter()
            db.sync_manifest_count("PageRecord")
            logging.debug(f"[IMPORT] file_import final sync_manifest_count_ms={(time.perf_counter()-_t_sync0)*1000:.1f}")
        logging.debug(f"[IMPORT] file_import skip_preview END success={success_count} "
                      f"batch_total_ms={(time.perf_counter()-_batch_t0)*1000:.1f}")
        flash(f'Successfully imported {success_count} page(s).', 'success')
        return redirect('/pages')

    previews = []
    for f in files:
        if not f.filename:
            continue
        fname = secure_filename(f.filename)
        if not fname.lower().endswith(('.html', '.htm', '.md', '.markdown')):
            flash(f'{fname} skipped — not an HTML or Markdown file.', 'error')
            continue
        try:
            raw = f.read()
            # Cap BS4 parsing at 2 MB — larger files freeze Flask's single
            # thread on Android; the full bytes are still saved to disk.
            _MAX_PARSE = 2 * 1024 * 1024
            parse_bytes = raw[:_MAX_PARSE]
            title, _, preview_text, _, file_kind = extract_from_import_file(fname, parse_bytes)
            tmp_path = os.path.join(UPLOAD_TMP, fname)
            with open(tmp_path, 'wb') as fh:
                fh.write(raw)
            previews.append({
                'fname':   fname,
                'title':   title,
                'preview': preview_text,
                'size':    f'{len(raw)/1024:.1f} KB',
                'kind':    file_kind,
            })
        except Exception as e:
            flash(f'Could not parse {f.filename}: {e}', 'error')

    if not previews:
        flash('No valid HTML or Markdown files found.', 'error')
        return redirect('/import')

    rows = ''
    for p in previews:
        icon = '📝' if p.get('kind') == 'markdown' else '📄'
        rows += f'''
        <div class="card">
          <div class="card-header"><span class="card-title">{icon} {p["fname"]} <span style="font-weight:400;font-size:.8rem;color:var(--text-secondary);">({p["size"]} &middot; {p.get("kind", "html").upper()})</span></span></div>
          <input type="hidden" name="fnames" value="{p["fname"]}">
          <div class="grid-2" style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            <div class="form-group">
              <label class="form-label">Page Title</label>
              <input type="text" name="title_{p["fname"]}" value="{_html_escape.escape(p['title'])}" class="form-control">
            </div>
            <div class="form-group" style="display:flex;align-items:center;gap:12px;padding-top:28px;">
              <input type="checkbox" name="include_{p["fname"]}" id="inc_{p["fname"]}"
                     style="width:20px;height:20px;accent-color:var(--accent);" checked>
              <label for="inc_{p["fname"]}" style="margin:0;font-size:.95rem;">Include this file</label>
            </div>
          </div>
          <div class="form-group">
            <label class="form-label">Content Preview</label>
            <div style="background:var(--bg-secondary);border:1px solid var(--border);border-radius:8px;padding:12px 16px;font-size:.82rem;color:var(--text-secondary);line-height:1.6;font-style:italic;">{_html_escape.escape(p["preview"])}{"…" if len(p["preview"])==200 else ""}</div>
          </div>
        </div>'''

    html = f'''
    <div class="page-header"><h1>Review Import</h1>
    <p>Confirm titles and check which files to import, then click Import All.</p></div>
    <form action="/import/confirm" method="POST">
      <input type="hidden" name="category"  value="{_html_escape.escape(category)}">
      <input type="hidden" name="author"    value="{_html_escape.escape(author)}">
      <input type="hidden" name="page_type" value="{_html_escape.escape(page_type)}">
      {rows}
      <div class="card" style="padding:16px 22px;">
        <span style="color:var(--text-secondary);font-size:.85rem;">Category:</span>
        <strong style="margin-left:8px;">{_html_escape.escape(category)}</strong>
        &nbsp;&nbsp;
        <span style="color:var(--text-secondary);font-size:.85rem;">Author:</span>
        <strong style="margin-left:8px;">{_html_escape.escape(author) if author else "—"}</strong>
        &nbsp;&nbsp;
        <span style="color:var(--text-secondary);font-size:.85rem;">Type:</span>
        <strong style="margin-left:8px;">{_html_escape.escape(page_type)}</strong>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:4px;">
        <button type="submit" class="btn btn-primary">🚀 Import to CMS</button>
        <a href="/import" class="btn btn-secondary">← Start Over</a>
      </div>
    </form>'''
    return R_raw(html, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@importer_cube.route('/import/confirm', methods=['POST'])
def import_confirm():
    category  = request.form.get('category', 'Uncategorized')
    author    = request.form.get('author', '').strip()
    page_type = request.form.get('page_type', 'blog').strip() or 'blog'
    fnames    = request.form.getlist('fnames')

    import_queue = []
    for fname in fnames:
        if not request.form.get(f'include_{fname}'):
            continue
        title = request.form.get(f'title_{fname}', '').strip() or fname
        import_queue.append({'fname': fname, 'title': title})

    if not import_queue:
        flash('No files selected for import.', 'error')
        return redirect('/import')

    queue_json = json.dumps(import_queue).replace('</', '<\\/')
    html = f'''
    <div class="page-header"><h1>Processing Import Queue</h1>
    <p>Please wait while your files are being imported into the CMS.</p></div>
    
    <div class="card" style="padding:30px;">
        <div id="import-progress-container">
            <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
                <span id="progress-status" style="font-weight:700;color:var(--accent);">Initializing...</span>
                <span id="progress-percent">0%</span>
            </div>
            <div style="height:10px;background:var(--bg-secondary);border-radius:5px;overflow:hidden;margin-bottom:25px;border:1px solid var(--border);">
                <div id="progress-bar" style="height:100%;width:0%;background:var(--accent);transition:width 0.3s ease;"></div>
            </div>
        </div>
        
        <div id="import-log" style="background:var(--bg-secondary);border:1px solid var(--border);border-radius:8px;padding:15px;max-height:300px;overflow-y:auto;font-family:monospace;font-size:.85rem;line-height:1.6;">
            <!-- Process logs will appear here -->
        </div>
        
        <div id="completion-actions" style="display:none;margin-top:30px;gap:10px;">
            <a href="/pages" class="btn btn-primary">View All Pages ↗</a>
            <a href="/import" class="btn btn-secondary">Import More</a>
        </div>
    </div>

    <script>
    const queue = {queue_json};
    const category = "{_html_escape.escape(category)}";
    const author = "{_html_escape.escape(author)}";
    const page_type = "{_html_escape.escape(page_type)}";
    const log = document.getElementById('import-log');
    const bar = document.getElementById('progress-bar');
    const pct = document.getElementById('progress-percent');
    const status = document.getElementById('progress-status');
    const actions = document.getElementById('completion-actions');

    async function processQueue() {{
        let successCount = 0;
        let failCount = 0;
        
        for(let i=0; i < queue.length; i++) {{
            const item = queue[i];
            const p = Math.round(((i) / queue.length) * 100);
            bar.style.width = p + "%";
            pct.textContent = p + "%";
            status.textContent = "Importing: " + item.title + "...";
            
            const entry = document.createElement('div');
            entry.style.marginBottom = "5px";
            entry.innerHTML = `<span style="color:var(--accent)">[PROCESS]</span> Attempting to import "${{item.title}}"...`;
            log.appendChild(entry);
            log.scrollTop = log.scrollHeight;

            try {{
                const res = await fetch('/api/import/process_item', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{
                        fname: item.fname,
                        title: item.title,
                        category: category,
                        author: author,
                        page_type: page_type
                    }})
                }});
                const data = await res.json();
                
                if(data.success) {{
                    successCount++;
                    entry.innerHTML = `<span style="color:#10b981">[SUCCESS]</span> Imported "${{item.title}}" successfully.`;
                }} else {{
                    failCount++;
                    entry.innerHTML = `<span style="color:#ef4444">[ERROR]</span> Failed to import "${{item.title}}": ${{data.error}}`;
                }}
            }} catch(e) {{
                failCount++;
                entry.innerHTML = `<span style="color:#ef4444">[CRITICAL]</span> Connection error importing "${{item.title}}": ${{e}}`;
            }}
        }}
        
        bar.style.width = "100%";
        pct.textContent = "100%";
        status.textContent = "Import Complete!";
        status.style.color = "#10b981";
        
        const finalEntry = document.createElement('div');
        finalEntry.style.marginTop = "15px";
        finalEntry.style.fontWeight = "bold";
        finalEntry.style.borderTop = "1px solid var(--border)";
        finalEntry.style.paddingTop = "10px";
        finalEntry.innerHTML = `FINISHED: ${{successCount}} successful, ${{failCount}} failed.`;
        log.appendChild(finalEntry);
        log.scrollTop = log.scrollHeight;
        
        actions.style.display = "flex";
    }}

    document.addEventListener('DOMContentLoaded', processQueue);
    </script>
    '''
    return R_raw(html, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@importer_cube.route('/api/import/process_item', methods=['POST'])
@require_auth
def api_import_process_item():
    Parsed_Request_Body = request.json or {}
    fname = Parsed_Request_Body.get('fname')
    title = Parsed_Request_Body.get('title')
    category = Parsed_Request_Body.get('category')
    author = Parsed_Request_Body.get('author')
    page_type = Parsed_Request_Body.get('page_type', 'blog')

    tmp_path = os.path.join(UPLOAD_TMP, fname)
    if not category:
        return jsonify({"success": False, "error": "Category is missing"})
    if not os.path.exists(tmp_path):
        return jsonify({"success": False, "error": "Temporary file missing"})

    try:
        with open(tmp_path, 'rb') as fh:
            raw = fh.read()
        extracted_title, body_html, _, md_body, _ = extract_from_import_file(fname, raw)
        final_title = title or extracted_title
        del raw  # release the full file bytes promptly
        new_uuid = _create_import_page(final_title, category, body_html, author, markdown_body=md_body, page_type=page_type)
        os.remove(tmp_path)
        gc.collect()
        return jsonify({"success": True, "uuid": new_uuid})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# =============================================================================
