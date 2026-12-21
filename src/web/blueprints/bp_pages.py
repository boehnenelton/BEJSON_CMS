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
import json
import uuid
import re
import logging
from datetime import datetime
from flask import Blueprint, request, redirect, flash, jsonify

from BEJSON_CMS_Shared import db, R, get_breadcrumbs, get_image_assets, require_auth, PAGES_DB_DIR, DEFAULT_FEATURED_IMAGE
from lib_bejson_Core_bejson_core import bejson_core_get_field_map, bejson_core_atomic_write
from lib_bejson_CMS_md2html import convert_markdown_to_cms_article

try:
    from bs4 import BeautifulSoup
    _BS4_OK = True
except ImportError:
    _BS4_OK = False

from services.svc_content_manager import (
    delete_page as svc_delete_page,
    duplicate_page as svc_duplicate_page,
    read_page_body_doc as svc_read_page_body_doc,
)

pages_cube = Blueprint('pages', __name__)


@pages_cube.route('/content')
def content_hub():
    html = '''
    <div class="page-header"><h1>Content Management</h1><p>Manage all your website content</p></div>
    <div class="grid grid-3">
        <a href="/pages" class="card" style="text-decoration:none;color:inherit;"><div style="text-align:center;padding:20px;"><div style="font-size:3rem;margin-bottom:15px;">&#128196;</div><h3>Pages</h3><p style="color:var(--text-secondary);">Create and edit pages</p></div></a>
        <a href="/jobs" class="card" style="text-decoration:none;color:inherit;"><div style="text-align:center;padding:20px;"><div style="font-size:3rem;margin-bottom:15px;">&#9997;&#65039;</div><h3>AI Writer</h3><p style="color:var(--text-secondary);">4-part structured writing plans, Context Bubble engine, merge &amp; overwrite</p></div></a>
        <a href="/links" class="card" style="text-decoration:none;color:inherit;"><div style="text-align:center;padding:20px;"><div style="font-size:3rem;margin-bottom:15px;">&#128279;</div><h3>External Links</h3><p style="color:var(--text-secondary);">Manage external link references</p></div></a>
        <a href="/categories" class="card" style="text-decoration:none;color:inherit;"><div style="text-align:center;padding:20px;"><div style="font-size:3rem;margin-bottom:15px;">&#128193;</div><h3>Categories</h3><p style="color:var(--text-secondary);">Organize content by category</p></div></a>
        <a href="/import" class="card" style="text-decoration:none;color:inherit;"><div style="text-align:center;padding:20px;"><div style="font-size:3rem;margin-bottom:15px;">&#128229;</div><h3>HTML / MD Import</h3><p style="color:var(--text-secondary);">Import HTML or Markdown articles</p></div></a>
    </div>'''
    return R(html, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/pages')
def pages_list():
    db.mount()
    items = db.get_records("PageRecord")
    categories = db.get_records("Category")
    
    pages = [p for p in items if p.get('page_type') != 'external_link']
    links = [p for p in items if p.get('page_type') == 'external_link']

    html = '''
    <div class="page-header"><h1>Pages</h1><p>Manage your website pages and articles</p></div>
    <div class="tabs">
        <button class="tab active" data-tab="tab-pages">Pages ({{ pages|length }})</button>
        <button class="tab" data-tab="tab-links">External Links ({{ links|length }})</button>
        <button class="tab" data-tab="tab-categories">Categories ({{ categories|length }})</button>
    </div>
    <div id="tab-pages" class="tab-content active">
        <div class="toolbar"><a href="/pages/new" class="btn btn-primary">+ New Page</a>
        <div class="search-box"><input type="text" class="form-control" placeholder="Search pages..." onkeyup="filterTable(this, \'pages-table\')"></div></div>
        <div class="card">{% if pages %}<div class="table-container"><table id="pages-table"><thead><tr><th>Edit</th><th>Title</th><th>Category</th><th>Author</th><th>Type</th><th>Date</th><th>Actions</th></tr></thead><tbody>
        {% for p in pages %}<tr><td><a href="/edit/{{ p.page_uuid }}" class="btn btn-primary btn-sm">Edit</a></td><td>{{ p.page_title }}</td><td>{{ p.page_cat_name or \'Uncategorized\' }}</td><td>{{ p.page_author_name or \'—\' }}</td><td><span class="badge badge-page">{{ p.page_type or \'page\' }}</span></td><td>{{ p.page_created_at or \'N/A\' }}</td>
        <td><form method="post" action="/pages/duplicate/{{ p.page_uuid }}" style="display:inline;"><button type="submit" class="btn btn-secondary btn-sm">Duplicate</button></form> <form method="post" action="/pages/delete/{{ p.page_uuid }}" style="display:inline;" onsubmit="return confirm(\'Delete this page?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form></td></tr>{% endfor %}
        </tbody></table></div>{% else %}<div class="empty-state"><h3>No pages yet</h3><a href="/pages/new" class="btn btn-primary">Create your first page</a></div>{% endif %}</div>
    </div>
    <div id="tab-links" class="tab-content">
        <div class="toolbar"><a href="/links/new" class="btn btn-primary">+ Add External Link</a></div>
        <div class="card">{% if links %}<div class="table-container"><table><thead><tr><th>Label</th><th>URL</th><th>Category</th><th>Actions</th></tr></thead><tbody>
        {% for l in links %}<tr><td>&#128279; {{ l.page_title }}</td><td><a href="{{ l.page_external_url }}" target="_blank" style="color:var(--accent);">{{ l.page_external_url[:60] if l.page_external_url else \'\' }}</a></td><td>{{ l.page_cat_name or \'Uncategorized\' }}</td>
        <td><form method="post" action="/pages/delete/{{ l.page_uuid }}" style="display:inline;" onsubmit="return confirm(\'Delete this page?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form></td></tr>{% endfor %}
        </tbody></table></div>{% else %}<div class="empty-state"><h3>No external links</h3></div>{% endif %}</div>
    </div>
    <div id="tab-categories" class="tab-content">
        <div class="toolbar">
            <form action="/categories/add" method="POST" style="display:flex;gap:10px;flex:1;">
                <input type="text" name="cat_name" class="form-control" placeholder="New category name..." required>
                <button type="submit" class="btn btn-primary">Add Category</button>
            </form>
        </div>
        <div class="card"><div class="table-container"><table><thead><tr><th>Category Name</th><th>Slug</th><th>Actions</th></tr></thead><tbody>
        {% for c in categories %}<tr><td>{{ c.cat_name }}</td><td><code style="background:var(--bg-secondary);padding:2px 8px;border-radius:4px;">{{ c.cat_slug }}</code></td>
        <td>{% if c.cat_name != \'Uncategorized\' %}<form method="post" action="/categories/delete/{{ c.cat_name }}" style="display:inline;" onsubmit="return confirm(\'Delete category?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form>{% endif %}</td></tr>{% endfor %}
        </tbody></table></div></div>
    </div>'''
    return R(html, pages=pages, links=links, categories=categories,
             breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/pages/new', methods=['GET', 'POST'])
def page_new():
    db.mount()
    categories = db.get_records("Category")
    authors = db.get_records("AuthorProfile")

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        category = request.form.get('category', '').strip()
        author = request.form.get('author', '')
        if not title:
            return "Title required", 400
        if not category:
            return "Category required", 400
        new_uuid = str(uuid.uuid4())
        slug = re.sub(r'[^a-z0-9]', '-', title.lower()).strip('-')
        featured_diagram = request.form.get('page_featured_diagram', '').strip()
        db.mount()
        db.add_record("PageRecord", {"page_uuid": new_uuid, "page_title": title, "page_slug": slug,
            "page_cat_name": category, "page_project_uuid": "", "page_type": "page", "page_created_at": datetime.now().strftime("%Y-%m-%d"),
            "page_external_url": None, "page_author_name": author, "page_featured_img": DEFAULT_FEATURED_IMAGE,
            "page_featured_diagram": featured_diagram})
        
        pfile = os.path.join(PAGES_DB_DIR, f"{new_uuid}.json")
        New_Page_Content_Doc = {
            "Format": "BEJSON",
            "Format_Version": "104db",
            "Format_Creator": "Elton Boehnen",
            "Records_Type": ["PageMeta", "Content"],
            "Fields": [
                {"name": "Record_Type_Parent", "type": "string"},
                {"name": "meta_title", "type": "string"},
                {"name": "html_body", "type": "string"},
                {"name": "markdown_body", "type": "string"},
                {"name": "source_code", "type": "string"}
            ],
            "Values": [
                ["PageMeta", title, None, None, None],
                ["Content", None, f"<h2>{title}</h2><p>Start writing your content here...</p>", "", ""]
            ]
        }
        tmp = pfile + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(New_Page_Content_Doc, f, indent=2)
        os.replace(tmp, pfile)  # atomic write, matching cms-manage.py's pattern -- a crash mid-write must never leave a partial/corrupt content file
        
        return redirect(f'/edit/{new_uuid}')

    all_media_for_new = db.get_records("MediaAsset")
    diagram_assets_for_new = [
        a for a in all_media_for_new
        if (a.get('asset_mime_type') or '').lower() == 'application/vnd.bejson.diagram+json'
        or (a.get('asset_filename') or '').lower().endswith(('.diag.json', '.json', '.bejson'))
    ]
    html = '''
    <div class="page-header"><h1>Create New Page</h1><p>Add a new page to your website</p></div>
    <form method="POST" class="card">
        <div class="form-group"><label class="form-label">Page Title *</label><input type="text" name="title" class="form-control" required autofocus></div>
        <div class="grid grid-2">
            <div class="form-group"><label class="form-label">Category *</label><select name="category" class="form-control" required><option value="" disabled selected>-- Select Category --</option>{% for c in categories %}<option value="{{ c.cat_name }}">{{ c.cat_name }}</option>{% endfor %}</select></div>
            <div class="form-group"><label class="form-label">Author</label><select name="author" class="form-control"><option value="">-- Select author --</option>{% for a in authors %}<option value="{{ a.author_display_name }}">{{ a.author_display_name }}</option>{% endfor %}</select></div>
        </div>
        <div class="form-group">
            <label class="form-label">Header Diagram (Above Page Content / Below Featured Image)</label>
            <select name="page_featured_diagram" class="form-control">
                <option value="">-- No Header Diagram --</option>
                {% for d in diagram_assets %}<option value="{{ d.asset_filename }}">📊 {{ d.asset_original_name or d.asset_filename }}</option>{% endfor %}
            </select>
        </div>
        <div style="display:flex;gap:10px;margin-top:30px;"><button type="submit" class="btn btn-primary">Create Page</button><a href="/pages" class="btn btn-secondary">Cancel</a></div>
    </form>'''
    return R(html, categories=categories, authors=authors, diagram_assets=diagram_assets_for_new,
             breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/api/md2html', methods=['POST'])
@require_auth
def api_md2html():
    payload = request.get_json(silent=True) or {}
    md_text = payload.get('markdown', '')
    fallback_title = payload.get('fallback_title', 'Untitled Document')
    parsed = convert_markdown_to_cms_article(md_text, fallback_title)
    wrapped_html = f'<article class="bejson-cms-article">\n{parsed["html_body"]}\n</article>'
    return jsonify({
        "ok": True,
        "success": True,
        "title": parsed["title"],
        "slug": parsed["slug"],
        "html": wrapped_html,
        "html_body": wrapped_html,
        "excerpt": parsed["excerpt"],
    })


@pages_cube.route('/edit/<page_uuid>', methods=['GET', 'POST'])
def edit_content(page_uuid):
    pfile = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    if not os.path.exists(pfile):
        return "Content file not found", 404
    db.mount()
    pages = db.get_records("PageRecord")
    page = next((p for p in pages if p['page_uuid'] == page_uuid), None)
    
    if not page:
        return "Page not found", 404

    if request.method == 'POST':
        html_content = request.form.get('html_content', '')
        markdown_content = request.form.get('markdown_content', None)
        convert_md_on_save = request.form.get('convert_md_on_save') == 'on'
        title = request.form.get('title', page['page_title'])
        raw_featured_img = request.form.get('page_featured_img', '').strip()
        featured_img = raw_featured_img if raw_featured_img else page.get('page_featured_img', '')
        featured_diagram = request.form.get('page_featured_diagram', page.get('page_featured_diagram', ''))
        author = request.form.get('page_author_name', page.get('page_author_name', ''))
        category = request.form.get('page_cat_name', page.get('page_cat_name', ''))
        linked_project_uuid = request.form.get('page_project_uuid', '').strip()
        page_type = request.form.get('page_type', page.get('page_type', 'page'))

        if markdown_content and (convert_md_on_save or not html_content.strip()):
            parsed_md = convert_markdown_to_cms_article(markdown_content, title)
            html_content = f'<article class="bejson-cms-article">\n{parsed_md["html_body"]}\n</article>'

        # Update content file
        try:
            with open(pfile, "r") as f: data = json.load(f)
            field_map = bejson_core_get_field_map(data)
            p_idx = field_map.get("Record_Type_Parent", -1)
            h_idx = field_map.get("html_body", -1)
            md_idx = field_map.get("markdown_body", -1)
            m_idx = field_map.get("meta_title", -1)
            for row in data.get("Values", []):
                if p_idx != -1:
                    if row[p_idx] == "Content":
                        if h_idx != -1:
                            row[h_idx] = html_content
                        if md_idx != -1 and markdown_content is not None:
                            row[md_idx] = markdown_content
                    if row[p_idx] == "PageMeta" and m_idx != -1:
                        row[m_idx] = title
            bejson_core_atomic_write(pfile, data)
        except Exception as err: print(f"Content write error: {err}")

        # Update Master Record
        db.update_record("PageRecord", "page_uuid", page_uuid, {
            "page_title": title,
            "page_featured_img": featured_img,
            "page_featured_diagram": featured_diagram,
            "page_author_name": author,
            "page_cat_name": category,
            "page_project_uuid": linked_project_uuid,
            "page_type": page_type,
            "page_is_standalone_flag": (page_type == "page"),
        })
        flash("Changes saved successfully!", "success")
        return redirect(f"/edit/{page_uuid}")

    # GET - Load content
    html_content = ""
    markdown_content = ""
    try:
        with open(pfile, "r") as f: data = json.load(f)
        field_map = bejson_core_get_field_map(data)
        p_idx = field_map.get("Record_Type_Parent", -1)
        h_idx = field_map.get("html_body", -1)
        md_idx = field_map.get("markdown_body", -1)
        for row in data.get("Values", []):
            if p_idx != -1 and row[p_idx] == "Content":
                if h_idx != -1:
                    html_content = row[h_idx] or ""
                if md_idx != -1:
                    markdown_content = row[md_idx] or ""
                break
    except Exception: pass
    
    db.mount()
    media_assets = db.get_records("MediaAsset")
    media_assets.sort(key=lambda a: a.get('asset_uploaded_at') or '', reverse=True)
    diagram_assets = [
        a for a in media_assets
        if (a.get('asset_mime_type') or '').lower() == 'application/vnd.bejson.diagram+json'
        or (a.get('asset_filename') or '').lower().endswith(('.diag.json', '.json', '.bejson'))
    ]
    image_media_assets = [
        a for a in media_assets
        if a not in diagram_assets and not (a.get('asset_filename') or '').lower().endswith('.pdf')
    ]
    pdf_assets = [a for a in media_assets if (a.get('asset_filename') or '').lower().endswith('.pdf')]
    pdf_links = [e for e in db.get_records("ExternalMedia") if (e.get('extmedia_type') or '').lower() == 'pdf']
    video_links = [e for e in db.get_records("ExternalMedia") if (e.get('extmedia_type') or '').lower() == 'video']
    categories = db.get_records("Category")
    authors = db.get_records("AuthorProfile")

    html = '''
    <div class="page-header"><h1>Edit: {{ page.page_title }}</h1><p>UUID: {{ page_uuid }}</p></div>
    <form method="POST">
        <div class="card">
            <div class="form-group"><label class="form-label">Title</label><input type="text" name="title" id="page-title-input" class="form-control" value="{{ page.page_title }}"></div>
            <div class="grid grid-2">
                <div class="form-group">
                    <label class="form-label">Featured Image</label>
                    <select name="page_featured_img" id="featured_img_select" class="form-control">
                        <option value="">-- No image --</option>
                        {% for a in image_media_assets %}<option value="{{ a.asset_filename }}" {% if a.asset_filename == page.page_featured_img and page.page_featured_img and page.page_featured_img != 'None' %}selected{% endif %}>{{ a.asset_original_name or a.asset_filename }}</option>{% endfor %}
                    </select>
                    <div style="display:flex; align-items:center; gap:8px; margin-top:8px;">
                        <input type="file" id="featured_img_upload" accept="image/*" style="flex:1; font-size:0.8rem;">
                        <button type="button" class="btn btn-secondary btn-sm" onclick="uploadFeaturedImage()">&#8593; Upload New</button>
                    </div>
                    <div id="featured_img_upload_status" style="font-size:0.8rem; color:var(--text-secondary); margin-top:4px;"></div>
                    <div id="featured_img_preview" style="margin-top:8px;">{% if page.page_featured_img and page.page_featured_img != 'None' %}<img src="/assets/{{ page.page_featured_img }}" style="max-height:80px;border-radius:6px;border:1px solid var(--border);" alt="current">{% endif %}</div>
                </div>
                <div class="form-group">
                    <label class="form-label">Header Diagram (Above Page Content / Below Featured Image)</label>
                    <select name="page_featured_diagram" id="featured_diagram_select" class="form-control">
                        <option value="">-- No Header Diagram --</option>
                        {% for d in diagram_assets %}<option value="{{ d.asset_filename }}" {% if d.asset_filename == page.page_featured_diagram and page.page_featured_diagram and page.page_featured_diagram != 'None' %}selected{% endif %}>📊 {{ d.asset_original_name or d.asset_filename }}</option>{% endfor %}
                    </select>
                    <div style="display:flex; align-items:center; gap:8px; margin-top:8px;">
                        <input type="file" id="featured_diagram_upload" accept=".json,.bejson,.html" style="flex:1; font-size:0.8rem;">
                        <button type="button" class="btn btn-secondary btn-sm" onclick="uploadFeaturedDiagram()">&#8593; Validate &amp; Upload Diagram</button>
                    </div>
                    <div id="featured_diagram_upload_status" style="font-size:0.8rem; color:var(--text-secondary); margin-top:4px;"></div>
                    <div id="featured_diagram_preview_link" style="margin-top:6px;">
                        {% if page.page_featured_diagram and page.page_featured_diagram != 'None' %}
                        <a href="/assets/diagram/preview/{{ page.page_featured_diagram }}" target="_blank" class="btn btn-secondary btn-sm">📊 Preview &amp; Validate Selected Header Diagram</a>
                        {% endif %}
                    </div>
                </div>
                <div class="form-group">
                    <label class="form-label">Author</label>
                    <select name="page_author_name" class="form-control">
                        <option value="">-- Select author --</option>
                        {% for a in authors %}<option value="{{ a.author_display_name }}" {% if a.author_display_name == page.page_author_name %}selected{% endif %}>{{ a.author_display_name }}</option>{% endfor %}
                    </select>
                </div>
                <div class="form-group"><label class="form-label">Category</label><select name="page_cat_name" class="form-control">{% for c in categories %}<option value="{{ c.cat_name }}" {% if c.cat_name == page.page_cat_name %}selected{% endif %}>{{ c.cat_name }}</option>{% endfor %}</select></div>
                <div class="form-group"><label class="form-label">Linked Project (Auto-Injects Link Strip Below Hero)</label><select name="page_project_uuid" class="form-control"><option value="">None</option>{% for prj in all_projects %}<option value="{{ prj.page_uuid }}" {% if prj.page_uuid == page.page_project_uuid %}selected{% endif %}>{{ prj.page_title }}</option>{% endfor %}</select></div>
                <div class="form-group">
                    <label class="form-label">Page Type</label>
                    <select name="page_type" class="form-control">
                        <option value="page" {% if (page.page_type or 'page') == 'page' %}selected{% endif %}>page</option>
                        <option value="blog" {% if page.page_type == 'blog' %}selected{% endif %}>blog</option>
                        <option value="article" {% if page.page_type == 'article' %}selected{% endif %}>article</option>
                    </select>
                </div>
            </div>
        </div>
        <div class="card">
            <div class="card-header">
                <span class="card-title">&#128221; Markdown Source (MD_To_HTML)</span>
                <div style="display:flex;align-items:center;gap:10px;">
                    <label style="font-size:0.8rem;color:var(--text-secondary);display:flex;align-items:center;gap:6px;margin:0;cursor:pointer;">
                        <input type="checkbox" name="convert_md_on_save" id="convert_md_on_save" style="accent-color:var(--accent);"> Re-compile HTML on Save
                    </label>
                    <button type="button" class="btn btn-primary btn-sm" onclick="convertMarkdownToHtml()">&#9889; Convert Markdown &rarr; HTML</button>
                </div>
            </div>
            <textarea id="md-editor" name="markdown_content" class="editor-area" style="min-height:180px;" placeholder="Paste or author Markdown here (supports GFM tables, callouts > [!NOTE], task lists, and syntax fenced code)..."></textarea>
            <div id="md2html-status" style="font-size:0.8rem;color:var(--text-secondary);margin-top:6px;"></div>
        </div>
        <div class="card">
            <div class="card-header"><span class="card-title">HTML Content Editor</span><div><button type="button" class="btn btn-secondary btn-sm" onclick="openModal(\'asset-modal\')">&#128444; Insert Image</button> <button type="button" class="btn btn-secondary btn-sm" onclick="openModal(\'diagram-insert-modal\')">📊 Insert Diagram</button> <button type="button" class="btn btn-secondary btn-sm" onclick="openModal(\'pdf-insert-modal\')">&#128196; Insert PDF</button> <button type="button" class="btn btn-secondary btn-sm" onclick="openModal(\'yt-insert-modal\')">&#9654; Insert YouTube</button></div></div>
            <div class="editor-toolbar"><button type="button" onclick="insertTag(\'h2\')">H2</button><button type="button" onclick="insertTag(\'h3\')">H3</button><button type="button" onclick="insertTag(\'p\')">P</button><button type="button" onclick="insertTag(\'b\')">Bold</button><button type="button" onclick="insertTag(\'br\')">Break</button><button type="button" onclick="insertTag(\'a\')">Link</button></div>
            <textarea id="html-editor" name="html_content" class="editor-area"></textarea>
            <script>
            document.addEventListener('DOMContentLoaded',function(){
                document.getElementById('html-editor').value={{ html_content | tojson }};
                document.getElementById('md-editor').value={{ markdown_content | tojson }};
            });
            async function convertMarkdownToHtml() {
                var mdText = document.getElementById('md-editor').value;
                var statusEl = document.getElementById('md2html-status');
                var titleInput = document.getElementById('page-title-input');
                if (!mdText.trim()) {
                    statusEl.textContent = 'Enter Markdown content first.';
                    return;
                }
                statusEl.textContent = 'Converting Markdown to style-agnostic CMS HTML...';
                try {
                    var res = await fetch('/api/md2html', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({
                            markdown: mdText,
                            fallback_title: titleInput ? titleInput.value : 'Untitled Document'
                        })
                    });
                    var data = await res.json();
                    if (data.success) {
                        document.getElementById('html-editor').value = data.html_body;
                        statusEl.style.color = '#10b981';
                        statusEl.textContent = 'Converted Markdown into <article class="bejson-cms-article"> HTML!';
                    } else {
                        statusEl.style.color = '#ef4444';
                        statusEl.textContent = 'Conversion failed.';
                    }
                } catch (e) {
                    statusEl.style.color = '#ef4444';
                    statusEl.textContent = 'Error converting Markdown: ' + e;
                }
            }
            </script>
            <script>
            function uploadFeaturedImage() {
                var input = document.getElementById('featured_img_upload');
                var statusEl = document.getElementById('featured_img_upload_status');
                if (!input.files || !input.files[0]) {
                    statusEl.textContent = 'Choose a file first.';
                    return;
                }
                var select = document.getElementById('featured_img_select');
                var before = new Set();
                for (var i = 0; i < select.options.length; i++) { before.add(select.options[i].value); }

                var fd = new FormData();
                fd.append('files', input.files[0]);
                statusEl.textContent = 'Uploading...';

                fetch('/assets/upload', { method: 'POST', body: fd })
                    .then(function() {
                        statusEl.textContent = 'Processing...';
                        pollForNewAsset(before, 0);
                    })
                    .catch(function() { statusEl.textContent = 'Upload failed.'; });
            }

            function pollForNewAsset(before, attempt) {
                var statusEl = document.getElementById('featured_img_upload_status');
                if (attempt > 15) {
                    statusEl.textContent = 'Still processing -- reload the page in a moment and select it from the dropdown.';
                    return;
                }
                fetch('/assets/list.json')
                    .then(function(r) { return r.json(); })
                    .then(function(data) {
                        var newFile = (data.files || []).find(function(f) { return !before.has(f.asset_filename); });
                        if (newFile) {
                            var select = document.getElementById('featured_img_select');
                            var opt = document.createElement('option');
                            opt.value = newFile.asset_filename;
                            opt.textContent = newFile.asset_original_name || newFile.asset_filename;
                            opt.selected = true;
                            select.appendChild(opt);
                            select.value = newFile.asset_filename;
                            document.getElementById('featured_img_preview').innerHTML =
                                '<img src="/assets/' + newFile.asset_filename + '" style="max-height:80px;border-radius:6px;border:1px solid var(--border);" alt="new">';
                            statusEl.textContent = 'Uploaded and selected.';
                            document.getElementById('featured_img_upload').value = '';
                        } else {
                            setTimeout(function() { pollForNewAsset(before, attempt + 1); }, 600);
                        }
                    })
                    .catch(function() { statusEl.textContent = 'Could not check upload status.'; });
            }

            function uploadFeaturedDiagram() {
                var input = document.getElementById('featured_diagram_upload');
                var statusEl = document.getElementById('featured_diagram_upload_status');
                if (!input.files || !input.files[0]) {
                    statusEl.textContent = 'Choose a .json, .bejson, or .html diagram file first.';
                    return;
                }
                var select = document.getElementById('featured_diagram_select');
                var before = new Set();
                for (var i = 0; i < select.options.length; i++) { before.add(select.options[i].value); }

                var fd = new FormData();
                fd.append('files', input.files[0]);
                statusEl.textContent = 'Validating & uploading diagram...';

                fetch('/assets/upload', { method: 'POST', body: fd })
                    .then(function() {
                        statusEl.textContent = 'Processing validated diagram...';
                        pollForNewDiagram(before, 0);
                    })
                    .catch(function() { statusEl.textContent = 'Diagram upload failed.'; });
            }

            function pollForNewDiagram(before, attempt) {
                var statusEl = document.getElementById('featured_diagram_upload_status');
                if (attempt > 15) {
                    statusEl.textContent = 'Validation failed or still processing -- check Media Library for error details.';
                    return;
                }
                fetch('/api/media/diagrams')
                    .then(function(r) { return r.json(); })
                    .then(function(data) {
                        var newDiag = (data.diagrams || []).find(function(d) { return !before.has(d.asset_filename); });
                        if (newDiag) {
                            var select = document.getElementById('featured_diagram_select');
                            var opt = document.createElement('option');
                            opt.value = newDiag.asset_filename;
                            opt.textContent = '📊 ' + (newDiag.asset_original_name || newDiag.asset_filename);
                            opt.selected = true;
                            select.appendChild(opt);
                            select.value = newDiag.asset_filename;
                            document.getElementById('featured_diagram_preview_link').innerHTML =
                                '<a href="/assets/diagram/preview/' + newDiag.asset_filename + '" target="_blank" class="btn btn-secondary btn-sm">📊 Preview &amp; Validate Selected Header Diagram</a>';
                            statusEl.style.color = '#10b981';
                            statusEl.textContent = 'Passed 104 Validation and selected as Header Diagram!';
                            document.getElementById('featured_diagram_upload').value = '';
                        } else {
                            setTimeout(function() { pollForNewDiagram(before, attempt + 1); }, 600);
                        }
                    })
                    .catch(function() { statusEl.textContent = 'Could not check diagram upload status.'; });
            }

            function insertInlineDiagramComponent(filename) {
                fetch('/api/media/diagram/render_inline/' + encodeURIComponent(filename))
                    .then(function(r) { return r.json(); })
                    .then(function(data) {
                        if (!data.success || !data.inline_html) {
                            alert('Diagram validation failed: ' + (data.error || 'Unknown error'));
                            return;
                        }
                        var ta = document.getElementById('html-editor');
                        var start = ta.selectionStart || ta.value.length;
                        var end = ta.selectionEnd || ta.value.length;
                        ta.value = ta.value.substring(0, start) + '\\n' + data.inline_html + '\\n' + ta.value.substring(end);
                        closeModal('diagram-insert-modal');
                    })
                    .catch(function(err) { alert('Failed to render inline diagram: ' + err); });
            }
            </script>
        </div>
        <div style="display:flex;gap:10px;margin-top:20px;"><button type="submit" class="btn btn-primary">&#128190; Save Changes</button><a href="/pages" class="btn btn-secondary">&#8592; Back to Pages</a></div>
    </form>
    <div id="asset-modal" class="modal-overlay" onclick="if(event.target===this)closeModal(\'asset-modal\')"><div class="modal"><div class="modal-header"><h3>Select Image</h3><button class="close-btn" onclick="closeModal(\'asset-modal\')">&times;</button></div><div class="modal-body"><div class="asset-grid">{% for a in image_media_assets %}<div class="asset-item" onclick="insertImage(\'{{ a.asset_filename }}\')"><img src="/assets/{{ a.asset_filename }}" alt="{{ a.asset_original_name or a.asset_filename }}" loading="lazy"><div class="asset-name">{{ a.asset_original_name or a.asset_filename }}</div></div>{% endfor %}</div></div></div></div>
    <div id="diagram-insert-modal" class="modal-overlay" onclick="if(event.target===this)closeModal(\'diagram-insert-modal\')">
      <div class="modal">
        <div class="modal-header"><h3>Insert Interactive 3-Tab Diagram Component</h3><button class="close-btn" onclick="closeModal(\'diagram-insert-modal\')">&times;</button></div>
        <div class="modal-body">
          <p style="font-size:0.85rem;color:var(--text-secondary);margin-bottom:12px;">Click a validated diagram below to inject its self-contained 3-tab HTML component at the cursor position (or use the <strong>Header Diagram</strong> dropdown above to place it at the top of the page below the Featured Image).</p>
          {% if diagram_assets %}
          <div class="asset-grid">
            {% for d in diagram_assets %}
            <div class="asset-item" onclick="insertInlineDiagramComponent(\'{{ d.asset_filename }}\')" style="cursor:pointer;padding:14px;text-align:center;">
              <div style="font-size:2rem;">📊</div>
              <div class="asset-name">{{ d.asset_original_name or d.asset_filename }}</div>
            </div>
            {% endfor %}
          </div>
          {% else %}
          <div style="padding:20px;text-align:center;color:var(--text-secondary);font-size:.85rem;">No diagrams uploaded yet — use the Header Diagram uploader above or upload under Media Library.</div>
          {% endif %}
        </div>
      </div>
    </div>
    <div id="pdf-insert-modal" class="modal-overlay" onclick="if(event.target===this)closeModal(\'pdf-insert-modal\')">
      <div class="modal">
        <div class="modal-header"><h3>Insert PDF</h3><button class="close-btn" onclick="closeModal(\'pdf-insert-modal\')">&times;</button></div>
        <div class="modal-body">
          <div style="display:flex;border-bottom:1px solid var(--border);margin-bottom:14px;">
            <button type="button" class="pdf-src-tab-cc active" id="pdfTabLibraryCC" onclick="pdfShowTabCC(\'library\')" style="flex:1;padding:8px 12px;background:transparent;border:none;border-bottom:2px solid var(--accent);color:var(--text);font-size:.85rem;font-weight:700;cursor:pointer;">From Media Library</button>
            <button type="button" class="pdf-src-tab-cc" id="pdfTabUrlCC" onclick="pdfShowTabCC(\'url\')" style="flex:1;padding:8px 12px;background:transparent;border:none;border-bottom:2px solid transparent;color:var(--text-secondary);font-size:.85rem;font-weight:700;cursor:pointer;">External URL</button>
          </div>
          <div id="pdfPaneLibraryCC">
            {% if pdf_assets or pdf_links %}
            <div class="asset-grid">
              {% for a in pdf_assets %}<div class="asset-item picker-insert-item" data-action="pdf" data-url="../../../assets/{{ a.asset_filename }}" data-label="{{ a.asset_original_name or a.asset_filename }}" style="cursor:pointer;padding:14px;text-align:center;"><div style="font-size:2rem;">&#128196;</div><div class="asset-name">{{ a.asset_original_name or a.asset_filename }}</div></div>{% endfor %}
              {% for e in pdf_links %}<div class="asset-item picker-insert-item" data-action="pdf" data-url="{{ e.extmedia_url }}" data-label="{{ e.extmedia_name or e.extmedia_url }}" style="cursor:pointer;padding:14px;text-align:center;"><div style="font-size:2rem;">&#128279;</div><div class="asset-name">{{ e.extmedia_name or e.extmedia_url }}</div></div>{% endfor %}
            </div>
            {% else %}
            <div style="padding:20px;text-align:center;color:var(--text-secondary);font-size:.85rem;">No PDFs yet — upload one under Media Library, or use the External URL tab.</div>
            {% endif %}
          </div>
          <div id="pdfPaneUrlCC" style="display:none;">
            <div class="form-group"><label class="form-label">PDF URL</label><input type="url" id="pdfExternalUrlCC" class="form-control" placeholder="https://example.com/file.pdf"></div>
            <button type="button" class="btn btn-primary btn-sm" onclick="insertPdfFromUrlCC()">Insert</button>
          </div>
        </div>
      </div>
    </div>
    <div id="yt-insert-modal" class="modal-overlay" onclick="if(event.target===this)closeModal('yt-insert-modal')">
      <div class="modal">
        <div class="modal-header"><h3>Insert YouTube Video</h3><button class="close-btn" onclick="closeModal('yt-insert-modal')">&times;</button></div>
        <div class="modal-body">
          <div style="display:flex;border-bottom:1px solid var(--border);margin-bottom:14px;">
            <button type="button" class="pdf-src-tab-cc active" id="ytTabLibraryCC" onclick="ytShowTabCC('library')" style="flex:1;padding:8px 12px;background:transparent;border:none;border-bottom:2px solid var(--accent);color:var(--text);font-size:.85rem;font-weight:700;cursor:pointer;">From Saved Links</button>
            <button type="button" class="pdf-src-tab-cc" id="ytTabUrlCC" onclick="ytShowTabCC('url')" style="flex:1;padding:8px 12px;background:transparent;border:none;border-bottom:2px solid transparent;color:var(--text-secondary);font-size:.85rem;font-weight:700;cursor:pointer;">Paste URL / ID</button>
          </div>
          <div id="ytPaneLibraryCC">
            {% if video_links %}
            <div class="asset-grid">
              {% for e in video_links %}<div class="asset-item picker-insert-item" data-action="yt" data-url="{{ e.extmedia_url }}" data-label="{{ e.extmedia_name or e.extmedia_url }}" style="cursor:pointer;padding:14px;text-align:center;"><div style="font-size:2rem;">&#9654;</div><div class="asset-name">{{ e.extmedia_name or e.extmedia_url }}</div></div>{% endfor %}
            </div>
            {% else %}
            <div style="padding:20px;text-align:center;color:var(--text-secondary);font-size:.85rem;">No saved video links yet — add one under Media Library, or use the Paste URL/ID tab.</div>
            {% endif %}
          </div>
          <div id="ytPaneUrlCC" style="display:none;">
            <div class="form-group"><label class="form-label">YouTube URL or Video ID</label><input type="url" id="ytExternalUrlCC" class="form-control" placeholder="https://www.youtube.com/watch?v=dQw4w9WgXcQ"></div>
            <button type="button" class="btn btn-primary btn-sm" onclick="insertYtFromUrlCC()">Insert</button>
          </div>
        </div>
      </div>
    </div>'''
    breadcrumbs = [{'label': 'Content', 'href': '/content'}, {'label': 'Pages', 'href': '/pages'}, {'label': page['page_title'], 'href': None}]
    return R(html, page=page, page_uuid=page_uuid, html_content=html_content, markdown_content=markdown_content, media_assets=media_assets, all_projects=[p for p in (db.get_records('PageRecord') or []) if p.get('page_type') == 'project'],
             image_media_assets=image_media_assets, diagram_assets=diagram_assets,
             pdf_assets=pdf_assets, pdf_links=pdf_links, video_links=video_links,
             categories=categories, authors=authors, breadcrumbs=breadcrumbs, active_section='content')


@pages_cube.route('/pages/delete/<page_uuid>', methods=['POST'])
def delete_page(page_uuid):
    db.mount()
    deleted = db.delete_record("PageRecord", "page_uuid", page_uuid)
    
    if deleted:
        pfile = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
        if os.path.exists(pfile):
            os.remove(pfile)
        flash('Page deleted.', 'success')
    else:
        flash('Error: page could not be deleted from database.', 'error')
    return redirect('/pages')


@pages_cube.route('/pages/duplicate/<page_uuid>', methods=['POST'])
def duplicate_page(page_uuid):
    # Common CMS convenience feature this project didn't have at all: clone
    # an existing page (record + real content) as a starting point for a
    # similar one, rather than building from scratch every time.
    db.mount()
    pages = db.get_records("PageRecord")
    source = next((p for p in pages if p.get("page_uuid") == page_uuid), None)
    if not source:
        flash('Page not found.', 'error')
        return redirect('/pages')
    if source.get('page_type') == 'external_link':
        flash('External links cannot be duplicated -- add a new one instead.', 'error')
        return redirect('/pages')

    new_uuid = str(uuid.uuid4())
    new_title = f"Copy of {source.get('page_title', '')}"
    base_slug = re.sub(r'[^a-z0-9]', '-', new_title.lower()).strip('-')
    existing_slugs = {p.get('page_slug') for p in pages}
    slug = base_slug
    Duplicate_Slug_Suffix_Counter = 2
    while slug in existing_slugs:
        slug = f"{base_slug}-{Duplicate_Slug_Suffix_Counter}"
        Duplicate_Slug_Suffix_Counter += 1

    db.add_record("PageRecord", {
        "page_uuid": new_uuid, "page_title": new_title, "page_slug": slug,
        "page_cat_name": source.get("page_cat_name"), "page_type": source.get("page_type", "page"),
        "page_created_at": datetime.now().strftime("%Y-%m-%d"), "page_external_url": None,
        "page_author_name": source.get("page_author_name"), "page_featured_img": source.get("page_featured_img"),
        "page_featured_diagram": source.get("page_featured_diagram", ""),
        "page_template_key": source.get("page_template_key"),
    })

    src_file = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    new_file = os.path.join(PAGES_DB_DIR, f"{new_uuid}.json")
    if os.path.exists(src_file):
        with open(src_file, 'r') as f:
            content_data = json.load(f)
        # Update the copy's own PageMeta title to match; leave the actual
        # body content (html_body/markdown_body/source_code) untouched --
        # that's the whole point of duplicating.
        content_field_map_cache = bejson_core_get_field_map(content_data) if content_data.get("Fields") else {}
        parent_type_col_idx = content_field_map_cache.get("Record_Type_Parent", 0)
        title_idx = content_field_map_cache.get("meta_title", -1)
        for row in content_data.get("Values", []):
            if row and row[parent_type_col_idx] == "PageMeta" and title_idx != -1:
                row[title_idx] = new_title
        bejson_core_atomic_write(new_file, content_data)

    flash(f'Duplicated as "{new_title}". Edit the copy below.', 'success')
    return redirect(f'/edit/{new_uuid}')


@pages_cube.route('/links')
def links_list():
    db.mount()
    links = [p for p in db.get_records("PageRecord") if p.get('page_type') == 'external_link']
    
    html = '''
    <div class="page-header"><h1>External Links</h1><p>Manage external link references</p></div>
    <div class="toolbar"><a href="/links/new" class="btn btn-primary">+ Add External Link</a></div>
    <div class="card">{% if links %}<div class="table-container"><table><thead><tr><th>Label</th><th>URL</th><th>Category</th><th>Actions</th></tr></thead><tbody>
    {% for l in links %}<tr><td>&#128279; {{ l.page_title }}</td><td><a href="{{ l.page_external_url }}" target="_blank" style="color:var(--accent);">{{ l.page_external_url[:60] if l.page_external_url else \'\' }}</a></td><td>{{ l.page_cat_name or \'Uncategorized\' }}</td>
    <td><form method="post" action="/pages/delete/{{ l.page_uuid }}" style="display:inline;" onsubmit="return confirm(\'Delete this page?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form></td></tr>{% endfor %}
    </tbody></table></div>{% else %}<div class="empty-state"><h3>No external links</h3><p>Add links to external resources</p><br><a href="/links/new" class="btn btn-primary">Add Link</a></div>{% endif %}</div>'''
    return R(html, links=links, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/links/new', methods=['GET', 'POST'])
def link_new():
    db.mount()
    categories = db.get_records("Category")
    
    if request.method == 'POST':
        label = request.form.get('label', '').strip()
        Submitted_External_Link_Url = request.form.get('url', '').strip()
        category = request.form.get('category', 'Uncategorized')
        if not label or not Submitted_External_Link_Url:
            flash('Label and URL are required.', 'error')
            return redirect('/links/new')
        new_uuid = str(uuid.uuid4())
        slug = re.sub(r'[^a-z0-9]', '-', label.lower()).strip('-')
        db.mount()
        db.add_record("PageRecord", {"page_uuid": new_uuid, "page_title": label, "page_slug": slug,
            "page_cat_name": category, "page_type": "external_link", "page_external_url": Submitted_External_Link_Url,
            "page_created_at": datetime.now().strftime("%Y-%m-%d"), "page_author_name": "", "page_featured_img": ""})
        
        flash('External link added.', 'success')
        return redirect('/links')
    html = '''
    <div class="page-header"><h1>Add External Link</h1></div>
    <form method="POST" class="card">
        <div class="form-group"><label class="form-label">Label *</label><input type="text" name="label" class="form-control" required autofocus></div>
        <div class="form-group"><label class="form-label">URL *</label><input type="url" name="url" class="form-control" required placeholder="https://"></div>
        <div class="form-group"><label class="form-label">Category</label><select name="category" class="form-control">{% for c in categories %}<option value="{{ c.cat_name }}">{{ c.cat_name }}</option>{% endfor %}</select></div>
        <div style="display:flex;gap:10px;margin-top:20px;"><button type="submit" class="btn btn-primary">Add Link</button><a href="/links" class="btn btn-secondary">Cancel</a></div>
    </form>'''
    return R(html, categories=categories, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/categories')
def categories_list():
    db.mount()
    categories = db.get_records("Category")
    
    html = '''
    <div class="page-header"><h1>Categories</h1><p>Organize your content by category</p></div>
    <div class="toolbar">
        <form action="/categories/add" method="POST" style="display:flex;gap:10px;flex:1;">
            <input type="text" name="cat_name" class="form-control" placeholder="New category name..." required>
            <button type="submit" class="btn btn-primary">Add Category</button>
        </form>
    </div>
    <div class="card"><div class="table-container"><table><thead><tr><th>Category Name</th><th>Slug</th><th>Actions</th></tr></thead><tbody>
    {% for c in categories %}<tr><td>{{ c.cat_name }}</td><td><code style="background:var(--bg-secondary);padding:2px 8px;border-radius:4px;">{{ c.cat_slug }}</code></td>
    <td>{% if c.cat_name != \'Uncategorized\' %}<form method="post" action="/categories/delete/{{ c.cat_name }}" style="display:inline;" onsubmit="return confirm(\'Delete category?\')"><button type="submit" class="btn btn-danger btn-sm">Delete</button></form>{% endif %}</td></tr>{% endfor %}
    </tbody></table></div></div>'''
    return R(html, categories=categories, breadcrumbs=get_breadcrumbs(request.path), active_section='content')


@pages_cube.route('/categories/add', methods=['POST'])
def categories_add():
    name = request.form.get('cat_name', '').strip()
    if name:
        slug = re.sub(r'[^a-z0-9]', '-', name.lower()).strip('-')
        db.mount()
        exists = any(c.get('cat_name', '').lower() == name.lower() for c in db.get_records("Category"))
        if not exists:
            db.add_record("Category", {"cat_name": name, "cat_slug": slug})
            flash(f'Category "{name}" added.', 'success')
        else:
            flash(f'Category "{name}" already exists.', 'error')
    return redirect('/categories')


@pages_cube.route("/categories/delete/<name>", methods=['POST'])
def categories_delete(name):
    if name == "Uncategorized":
        flash("Cannot delete Uncategorized.", "error")
        return redirect("/categories")
    
    # Delete the category
    db.delete_record("Category", "cat_name", name)
    
    # Reassign pages to Uncategorized using orchestrator
    pages = db.get_records("PageRecord")
    for p in pages:
        if p.get("page_cat_name") == name:
            db.update_record("PageRecord", "page_uuid", p["page_uuid"], {"page_cat_name": "Uncategorized"})
            
    flash(f"Category '{name}' deleted. Pages reassigned to Uncategorized.", "success")
    return redirect("/categories")


# =============================================================================
# ROUTES — ASSETS (Media Library — rebuilt v18.9, memory-conscious)



@pages_cube.route('/site/authors', methods=['GET', 'POST'])
def manage_authors():
    db.mount()
    if request.method == 'POST':
        action = request.form.get('action', 'add')
        if action == 'add':
            name = request.form.get('author_display_name', '').strip()
            Submitted_Author_Bio  = request.form.get('author_bio', '')
            Submitted_Author_Image_Filename  = request.form.get('author_avatar_url', '')
            if name:
                existing = any(a.get('author_display_name', '').lower() == name.lower() for a in db.get_records("AuthorProfile"))
                if existing:
                    flash(f'An author named "{name}" already exists.', 'error')
                else:
                    db.add_record("AuthorProfile", {"author_display_name": name, "author_bio": Submitted_Author_Bio, "author_avatar_url": Submitted_Author_Image_Filename})
                    db.commit()
                    flash(f'Author "{name}" added.', 'success')
        elif action == 'edit':
            name = request.form.get('author_display_name', '').strip()
            Submitted_Author_Bio  = request.form.get('author_bio', '')
            Submitted_Author_Image_Filename  = request.form.get('author_avatar_url', '')
            db.update_record("AuthorProfile", "author_display_name", name, {"author_bio": Submitted_Author_Bio, "author_avatar_url": Submitted_Author_Image_Filename})
            db.commit()
            flash(f'Author "{name}" updated.', 'success')
        elif action == 'delete':
            name = request.form.get('author_display_name', '')
            db.delete_record("AuthorProfile", "author_display_name", name)
            db.commit()
            flash('Author deleted.', 'success')
        return redirect('/site/authors')

    authors = db.get_records("AuthorProfile")
    assets  = get_image_assets()

    html = '''
    <style>
        .author-edit-panel { display:none; margin-top:12px; padding:12px; background:rgba(0,0,0,0.3); border-radius:6px; border:1px solid var(--border); }
        /* Author row: classic flex-overflow bug -- the text block had no
           min-width:0 so it never shrank/wrapped and collided with the
           Edit/Delete buttons on narrow screens instead of wrapping under
           them. Fixed pkg77. */
        .author-row { display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:10px; }
        .author-row-info { display:flex; gap:12px; align-items:center; min-width:0; flex:1 1 200px; }
        .author-row-info .author-name-bio { min-width:0; overflow-wrap:break-word; }
        .author-row-info .author-name-bio strong { overflow-wrap:break-word; word-break:break-word; }
        .author-row-actions { display:flex; gap:6px; flex-shrink:0; }
        @media (max-width: 480px) {
            .author-row-actions { width:100%; justify-content:flex-end; }
        }
    </style>
    <div class="page-header"><h1>Manage Authors</h1><p>Manage author profiles for your site</p></div>
    <div class="grid grid-2">
        <div class="card">
            <div class="card-header"><span class="card-title">Add New Author</span></div>
            <form method="POST">
                <input type="hidden" name="action" value="add">
                <div class="form-group"><label class="form-label">Author Name *</label><input type="text" name="author_display_name" class="form-control" required></div>
                <div class="form-group"><label class="form-label">Bio</label><textarea name="author_bio" class="form-control" rows="3"></textarea></div>
                <div class="form-group"><label class="form-label">Profile Image</label>
                    <select name="author_avatar_url" class="form-control"><option value="">-- No image --</option>{% for a in assets %}<option value="{{ a }}">{{ a }}</option>{% endfor %}</select>
                </div>
                <button type="submit" class="btn btn-primary">Add Author</button>
            </form>
        </div>
        <div class="card">
            <div class="card-header"><span class="card-title">Existing Authors ({{ authors|length }})</span></div>
            {% for auth in authors %}
            {% set aid = auth.author_display_name | replace(\' \', \'_\') %}
            <div style="padding:15px;background:var(--bg-secondary);margin-bottom:10px;border-radius:8px;">
                <div class="author-row">
                    <div class="author-row-info">
                        {% if auth.author_avatar_url %}
                        <img src="/assets/{{ auth.author_avatar_url }}" style="width:48px;height:48px;border-radius:50%;object-fit:cover;border:2px solid var(--border);flex-shrink:0;">
                        {% else %}
                        <div style="width:48px;height:48px;border-radius:50%;background:var(--border);display:flex;align-items:center;justify-content:center;font-size:1.3rem;flex-shrink:0;">👤</div>
                        {% endif %}
                        <div class="author-name-bio">
                            <strong>{{ auth.author_display_name }}</strong>
                            <p style="margin-top:3px;color:var(--text-secondary);font-size:0.85rem;">{{ auth.author_bio[:80] if auth.author_bio else \'No bio\' }}</p>
                        </div>
                    </div>
                    <div class="author-row-actions">
                        <button class="btn btn-secondary btn-sm toggle-edit-btn" data-aid="{{ aid }}" type="button">Edit</button>
                        <form method="POST" style="display:inline;">
                            <input type="hidden" name="action" value="delete">
                            <input type="hidden" name="author_display_name" value="{{ auth.author_display_name }}">
                            <button type="submit" class="btn btn-danger btn-sm" onclick="return confirm(\'Delete author?\')">Delete</button>
                        </form>
                    </div>
                </div>
                <div id="edit-{{ aid }}" class="author-edit-panel">
                    <form method="POST">
                        <input type="hidden" name="action" value="edit">
                        <input type="hidden" name="author_display_name" value="{{ auth.author_display_name }}">
                        <div class="form-group"><label class="form-label" style="font-size:0.8rem;">Bio</label>
                            <textarea name="author_bio" class="form-control" rows="3">{{ auth.author_bio or \'\'  }}</textarea>
                        </div>
                        <div class="form-group"><label class="form-label" style="font-size:0.8rem;">Profile Image</label>
                            <select name="author_avatar_url" class="form-control">
                                <option value="">-- No image --</option>
                                {% for a in assets %}<option value="{{ a }}" {% if a == auth.author_avatar_url %}selected{% endif %}>{{ a }}</option>{% endfor %}
                            </select>
                        </div>
                        <div style="display:flex;gap:8px;">
                            <button type="submit" class="btn btn-primary btn-sm">Save</button>
                            <button type="button" class="btn btn-secondary btn-sm toggle-edit-btn" data-aid="{{ aid }}">Cancel</button>
                        </div>
                    </form>
                </div>
            </div>
            {% else %}<div class="empty-state"><h3>No authors yet</h3></div>{% endfor %}
        </div>
    </div>
    <script>
        // Event delegation via data-aid, not inline onclick string interpolation --
        // an author name containing a raw quote (e.g. O'Brien) previously broke
        // out of the onclick JS-string context once the browser HTML-decoded the
        // attribute value (HTML-escaping a name is not enough to make it safe
        // inside inline event-handler JS source; a data attribute read via
        // .dataset never has this problem, since it's never parsed as JS source).
        document.querySelectorAll(\'.toggle-edit-btn\').forEach(function(btn) {
            btn.addEventListener(\'click\', function() { toggleEdit(btn.dataset.aid); });
        });
        function toggleEdit(aid) {
            var el = document.getElementById(\'edit-\' + aid);
            if (el) el.style.display = el.style.display === \'block\' ? \'none\' : \'block\';
        }
    </script>'''
    return R(html, authors=authors, assets=assets, breadcrumbs=get_breadcrumbs(request.path), active_section='site')



# PROJECT PAGES (page_type = "project")
# =============================================================================

def _read_project_page_doc(page_uuid):
    """Reads html_body and ProjectMeta fields from storage/mfdb/pages_db/<uuid>.json."""
    content_file = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    result = {
        "html_body": "",
        "project_github_url": "",
        "project_gemini_notepad_url": "",
        "project_featured_links": "",
        "project_youtube_links": "",
        "project_asset_links": "",
        "project_bejson_era": "",
    }
    if not os.path.exists(content_file):
        return result
    try:
        with open(content_file, "r", encoding="utf-8") as file_handle:
            doc = json.load(file_handle)
        field_map = Core.bejson_core_get_field_map(doc)
        idx_parent = field_map.get("Record_Type_Parent", 0)
        idx_html = field_map.get("html_body", -1)
        idx_gh = field_map.get("project_github_url", -1)
        idx_gem = field_map.get("project_gemini_notepad_url", -1)
        idx_feat = field_map.get("project_featured_links", -1)
        idx_yt = field_map.get("project_youtube_links", -1)
        idx_assets = field_map.get("project_asset_links", -1)
        idx_era = field_map.get("project_bejson_era", -1)

        for row in doc.get("Values", []):
            rec_type = row[idx_parent] if len(row) > idx_parent else ""
            if rec_type == "Content" and idx_html != -1 and len(row) > idx_html:
                result["html_body"] = row[idx_html] or ""
            elif rec_type == "ProjectMeta":
                if idx_gh != -1 and len(row) > idx_gh:
                    result["project_github_url"] = row[idx_gh] or ""
                if idx_gem != -1 and len(row) > idx_gem:
                    result["project_gemini_notepad_url"] = row[idx_gem] or ""
                if idx_feat != -1 and len(row) > idx_feat:
                    result["project_featured_links"] = row[idx_feat] or ""
                if idx_yt != -1 and len(row) > idx_yt:
                    result["project_youtube_links"] = row[idx_yt] or ""
                if idx_assets != -1 and len(row) > idx_assets:
                    result["project_asset_links"] = row[idx_assets] or ""
                if idx_era != -1 and len(row) > idx_era:
                    result["project_bejson_era"] = row[idx_era] or ""
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return result


def _write_project_page_doc(page_uuid, title, html_body, project_meta):
    """Writes canonical E11-compliant 104db page file with PageMeta, Content, and ProjectMeta rows."""
    content_file = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    os.makedirs(PAGES_DB_DIR, exist_ok=True)
    raw_gh = (project_meta.get("project_github_url", "") or "").strip()
    clean_gh = re.sub(r"\.git/?$", "", raw_gh, flags=re.IGNORECASE) if raw_gh else ""
    era_val = (project_meta.get("project_bejson_era", "") or "").strip()
    if era_val not in ("104", "105"):
        era_val = ""
    project_doc = {
        "Format": "BEJSON",
        "Format_Version": "104db",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content", "ProjectMeta"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_title", "type": "string", "Record_Type_Parent": "PageMeta"},
            {"name": "html_body", "type": "string", "Record_Type_Parent": "Content"},
            {"name": "markdown_body", "type": "string", "Record_Type_Parent": "Content"},
            {"name": "source_code", "type": "string", "Record_Type_Parent": "Content"},
            {"name": "project_github_url", "type": "string", "Record_Type_Parent": "ProjectMeta"},
            {"name": "project_gemini_notepad_url", "type": "string", "Record_Type_Parent": "ProjectMeta"},
            {"name": "project_youtube_links", "type": "string", "Record_Type_Parent": "ProjectMeta"},
            {"name": "project_asset_links", "type": "string", "Record_Type_Parent": "ProjectMeta"},
            {"name": "project_featured_links", "type": "string", "Record_Type_Parent": "ProjectMeta"},
            {"name": "project_bejson_era", "type": "string", "Record_Type_Parent": "ProjectMeta"},
        ],
        "Values": [
            ["PageMeta", title, None, None, None, None, None, None, None, None, None],
            ["Content", None, html_body, "", "", None, None, None, None, None, None],
            [
                "ProjectMeta",
                None,
                None,
                None,
                None,
                clean_gh,
                project_meta.get("project_gemini_notepad_url", ""),
                project_meta.get("project_youtube_links", ""),
                project_meta.get("project_asset_links", ""),
                project_meta.get("project_featured_links", ""),
                era_val,
            ],
        ],
    }
    temp_file = content_file + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file_handle:
        json.dump(project_doc, file_handle, indent=2)
        file_handle.flush()
        os.fsync(file_handle.fileno())
    os.replace(temp_file, content_file)


@pages_cube.route('/projects')
def projects_list():
    db.mount()
    project_pages = [
        record for record in db.get_records("PageRecord")
        if record.get("page_type") == "project"
    ]
    enriched_projects = []
    for proj in project_pages:
        proj_meta = _read_project_page_doc(proj.get("page_uuid", ""))
        enriched = dict(proj)
        enriched.update(proj_meta)
        enriched_projects.append(enriched)

    html = '''
    <div class="page-header">
        <h1>Projects</h1>
        <p>Dedicated project pages with featured video, GitHub, YouTube, and Gemini Notepad links</p>
    </div>
    <div class="toolbar">
        <a href="/projects/new" class="btn btn-primary">+ New Project Page</a>
    </div>
    <div class="card">
        {% if projects %}
        <div class="table-container">
            <table>
                <thead>
                    <tr>
                        <th>Project Title</th>
                        <th>Category</th>
                        <th>Resources</th>
                        <th>Created</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                {% for proj in projects %}
                    <tr>
                        <td><strong>{{ proj.page_title }}</strong><br><code style="font-size:0.75rem;color:var(--text-secondary);">/project/{{ proj.page_slug }}</code></td>
                        <td>{{ proj.page_cat_name or 'Projects' }}</td>
                        <td>
                            {% if proj.page_featured_video_url %}<span class="badge" style="background:#7f1d1d;color:#fca5a5;">Video</span> {% endif %}
                            {% if proj.project_bejson_era %}<span class="badge" style="background:{{ '#DE2626' if proj.project_bejson_era == '105' else '#111111' }};color:#FFFFFF;">{{ proj.project_bejson_era }}</span> {% endif %}{% if proj.project_github_url %}<span class="badge" style="background:#1f2937;color:#e5e7eb;">GitHub</span> {% endif %}
                            {% if proj.project_gemini_notepad_url %}<span class="badge" style="background:#14532d;color:#86efac;">Gemini Notepad</span> {% endif %}
                        </td>
                        <td>{{ proj.page_created_at or '' }}</td>
                        <td style="white-space:nowrap;">
                            <a href="/projects/edit/{{ proj.page_uuid }}" class="btn btn-secondary btn-sm">Edit</a>
                            <form method="post" action="/pages/delete/{{ proj.page_uuid }}" style="display:inline;" onsubmit="return confirm('Delete this project page?')">
                                <button type="submit" class="btn btn-danger btn-sm">Delete</button>
                            </form>
                        </td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
        {% else %}
        <div class="empty-state">
            <h3>No project pages yet</h3>
            <p>Create a dedicated project page with featured video, GitHub, YouTube, and Gemini Notepad links.</p>
            <br>
            <a href="/projects/new" class="btn btn-primary">+ New Project Page</a>
        </div>
        {% endif %}
    </div>'''
    return R(html, projects=enriched_projects, breadcrumbs=get_breadcrumbs(request.path), active_section='projects')


@pages_cube.route('/projects/new', methods=['GET', 'POST'])
def project_new():
    db.mount()
    categories = db.get_records("Category")
    authors = db.get_records("AuthorProfile")
    all_media = db.get_records("MediaAsset")
    image_media_assets = [
        asset for asset in all_media
        if (asset.get('asset_mime_type') or '').startswith('image/')
        or (asset.get('asset_filename') or '').lower().endswith(('.webp', '.png', '.jpg', '.jpeg', '.svg', '.gif'))
    ]

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        category = request.form.get('category', '').strip() or 'Projects'
        author = request.form.get('author', '').strip()
        if not title:
            flash('Project title is required.', 'error')
            return redirect('/projects/new')

        new_uuid = str(uuid.uuid4())
        slug_raw = request.form.get('slug', '').strip() or title
        slug = re.sub(r'[^a-z0-9]+', '-', slug_raw.lower()).strip('-')
        featured_img = request.form.get('page_featured_img', '').strip() or DEFAULT_FEATURED_IMAGE
        featured_video_url = request.form.get('page_featured_video_url', '').strip()
        html_body = request.form.get('html_body', '').strip() or f"<h2>{title}</h2><p>Project overview...</p>"

        project_meta = {
            "project_github_url": request.form.get('project_github_url', '').strip(),
            "project_gemini_notepad_url": request.form.get('project_gemini_notepad_url', '').strip(),
            "project_featured_links": request.form.get('project_featured_links', '').strip(),
            "project_youtube_links": request.form.get('project_youtube_links', '').strip(),
            "project_asset_links": request.form.get('project_asset_links', '').strip(),
            "project_bejson_era": request.form.get('project_bejson_era', '').strip(),
        }

        db.mount()
        db.add_record("PageRecord", {
            "page_uuid": new_uuid,
            "page_title": title,
            "page_slug": slug,
            "page_cat_name": category,
            "page_type": "project",
            "page_created_at": datetime.now().strftime("%Y-%m-%d"),
            "page_external_url": None,
            "page_author_name": author,
            "page_featured_img": featured_img,
            "page_featured_video_url": featured_video_url,
            "page_featured_diagram": "",
        })
        _write_project_page_doc(new_uuid, title, html_body, project_meta)
        flash('Project page created.', 'success')
        return redirect(f'/projects/edit/{new_uuid}')

    html = '''
    <div class="page-header"><h1>New Project Page</h1></div>
    <form method="POST" class="card" onsubmit="syncFeaturedLinks()">
        <div class="form-group"><label class="form-label">Project Title *</label><input type="text" name="title" class="form-control" required autofocus></div>
        <div class="form-group"><label class="form-label">Slug (optional)</label><input type="text" name="slug" class="form-control" placeholder="auto-generated-from-title"></div>
        <div class="form-group"><label class="form-label">Category</label>
            <select name="category" class="form-control">
                {% for c in categories %}<option value="{{ c.cat_name }}" {% if c.cat_name|lower == 'projects' %}selected{% endif %}>{{ c.cat_name }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Author</label>
            <select name="author" class="form-control">
                <option value="">-- Default --</option>
                {% for a in authors %}<option value="{{ a.auth_name }}">{{ a.auth_name }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Featured Image</label>
            <select name="page_featured_img" class="form-control">
                <option value="">Default</option>
                {% for a in image_media_assets %}<option value="{{ a.asset_filename }}">{{ a.asset_original_name or a.asset_filename }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Featured Video URL (YouTube)</label><input type="url" name="page_featured_video_url" class="form-control" placeholder="https://www.youtube.com/watch?v=..."></div>
        <div class="form-group"><label class="form-label">BEJSON Era (104 or 105)</label><select name="project_bejson_era" class="form-control"><option value="">Unspecified</option><option value="105">BEJSON 105 (Integrity Era)</option><option value="104">BEJSON 104 (Foundational Era)</option></select></div>
        <div class="form-group"><label class="form-label">GitHub Repository URL</label><input type="url" name="project_github_url" class="form-control" placeholder="https://github.com/..."></div>
        <div class="form-group"><label class="form-label">Public Gemini Notepad URL</label><input type="url" name="project_gemini_notepad_url" class="form-control" placeholder="https://gemini.google.com/..."></div>
        <div class="form-group">
            <label class="form-label">Featured Links (Highlighted Action Buttons)</label>
            <div id="featured_links_rows" style="display:flex;flex-direction:column;gap:8px;margin-bottom:8px;"></div>
            <button type="button" class="btn btn-secondary btn-sm" onclick="addFeaturedLinkRow('', '')">+ Add Featured Link</button>
            <input type="hidden" name="project_featured_links" id="project_featured_links_input" value="">
        </div>
        <div class="form-group"><label class="form-label">Project YouTube Links (one per line: Label | URL or URL)</label><textarea name="project_youtube_links" class="form-control" rows="3" placeholder="Demo Walkthrough | https://youtube.com/watch?v=..."></textarea></div>
        <div class="form-group"><label class="form-label">Other Asset Links (one per line: Label | URL or URL)</label><textarea name="project_asset_links" class="form-control" rows="3" placeholder="Live Demo | https://...&#10;Documentation | https://..."></textarea></div>
        <div class="form-group"><label class="form-label">Project Overview / Body (HTML)</label><textarea name="html_body" class="form-control" rows="8" placeholder="<h2>Overview</h2><p>...</p>"></textarea></div>
        <div style="display:flex;gap:10px;margin-top:20px;">
            <button type="submit" class="btn btn-primary">Create Project Page</button>
            <a href="/projects" class="btn btn-secondary">Cancel</a>
        </div>
    </form>
    <script>
    function addFeaturedLinkRow(label, url) {
        var container = document.getElementById('featured_links_rows');
        var row = document.createElement('div');
        row.style.cssText = 'display:flex;gap:8px;align-items:center;';
        row.innerHTML = '<input type="text" class="form-control feat-lbl" placeholder="Button Label (e.g. Play Live)" style="flex:1;">' +
                        '<input type="url" class="form-control feat-url" placeholder="https://..." style="flex:2;">' +
                        '<button type="button" class="btn btn-danger btn-sm" onclick="this.parentElement.remove(); syncFeaturedLinks();">Remove</button>';
        row.querySelector('.feat-lbl').value = label || '';
        row.querySelector('.feat-url').value = url || '';
        container.appendChild(row);
    }
    function syncFeaturedLinks() {
        var rows = document.querySelectorAll('#featured_links_rows > div');
        var lines = [];
        rows.forEach(function(r) {
            var lbl = (r.querySelector('.feat-lbl').value || '').trim();
            var url = (r.querySelector('.feat-url').value || '').trim();
            if (url) { lines.push(lbl ? (lbl + ' | ' + url) : url); }
        });
        document.getElementById('project_featured_links_input').value = lines.join('\\n');
    }
    </script>'''
    return R(html, categories=categories, authors=authors, image_media_assets=image_media_assets,
             breadcrumbs=get_breadcrumbs(request.path), active_section='projects')


@pages_cube.route('/projects/edit/<page_uuid>', methods=['GET', 'POST'])
def project_edit(page_uuid):
    db.mount()
    records = db.get_records("PageRecord")
    page_rec = next((rec for rec in records if rec.get("page_uuid") == page_uuid), None)
    if not page_rec:
        flash('Project page not found.', 'error')
        return redirect('/projects')

    categories = db.get_records("Category")
    authors = db.get_records("AuthorProfile")
    all_media = db.get_records("MediaAsset")
    image_media_assets = [
        asset for asset in all_media
        if (asset.get('asset_mime_type') or '').startswith('image/')
        or (asset.get('asset_filename') or '').lower().endswith(('.webp', '.png', '.jpg', '.jpeg', '.svg', '.gif'))
    ]

    if request.method == 'POST':
        title = request.form.get('title', '').strip() or page_rec.get('page_title', '')
        category = request.form.get('category', '').strip() or page_rec.get('page_cat_name', 'Projects')
        author = request.form.get('author', '').strip()
        slug_raw = request.form.get('slug', '').strip() or page_rec.get('page_slug', '') or title
        slug = re.sub(r'[^a-z0-9]+', '-', slug_raw.lower()).strip('-')
        featured_img = request.form.get('page_featured_img', '').strip() or page_rec.get('page_featured_img', '')
        featured_video_url = request.form.get('page_featured_video_url', '').strip()
        html_body = request.form.get('html_body', '')

        project_meta = {
            "project_github_url": request.form.get('project_github_url', '').strip(),
            "project_gemini_notepad_url": request.form.get('project_gemini_notepad_url', '').strip(),
            "project_featured_links": request.form.get('project_featured_links', '').strip(),
            "project_youtube_links": request.form.get('project_youtube_links', '').strip(),
            "project_asset_links": request.form.get('project_asset_links', '').strip(),
            "project_bejson_era": request.form.get('project_bejson_era', '').strip(),
        }

        db.update_record("PageRecord", "page_uuid", page_uuid, {
            "page_title": title,
            "page_slug": slug,
            "page_cat_name": category,
            "page_type": "project",
            "page_author_name": author,
            "page_featured_img": featured_img,
            "page_featured_video_url": featured_video_url,
        })
        _write_project_page_doc(page_uuid, title, html_body, project_meta)
        flash('Project page updated.', 'success')
        return redirect(f'/projects/edit/{page_uuid}')

    proj_doc = _read_project_page_doc(page_uuid)
    html = '''
    <div class="page-header"><h1>Edit Project Page: {{ page.page_title }}</h1></div>
    <form method="POST" class="card" onsubmit="syncFeaturedLinks()">
        <div class="form-group"><label class="form-label">Project Title *</label><input type="text" name="title" class="form-control" value="{{ page.page_title }}" required></div>
        <div class="form-group"><label class="form-label">Slug</label><input type="text" name="slug" class="form-control" value="{{ page.page_slug }}"></div>
        <div class="form-group"><label class="form-label">Category</label>
            <select name="category" class="form-control">
                {% for c in categories %}<option value="{{ c.cat_name }}" {% if c.cat_name == page.page_cat_name %}selected{% endif %}>{{ c.cat_name }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Author</label>
            <select name="author" class="form-control">
                <option value="">-- Default --</option>
                {% for a in authors %}<option value="{{ a.auth_name }}" {% if a.auth_name == page.page_author_name %}selected{% endif %}>{{ a.auth_name }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Featured Image</label>
            <select name="page_featured_img" class="form-control">
                <option value="">Default</option>
                {% for a in image_media_assets %}<option value="{{ a.asset_filename }}" {% if a.asset_filename == page.page_featured_img %}selected{% endif %}>{{ a.asset_original_name or a.asset_filename }}</option>{% endfor %}
            </select>
        </div>
        <div class="form-group"><label class="form-label">Featured Video URL (YouTube)</label><input type="url" name="page_featured_video_url" class="form-control" value="{{ page.page_featured_video_url or '' }}"></div>
        <div class="form-group"><label class="form-label">BEJSON Era (104 or 105)</label><select name="project_bejson_era" class="form-control"><option value="">Unspecified</option><option value="105" {% if proj.project_bejson_era == '105' %}selected{% endif %}>BEJSON 105 (Integrity Era)</option><option value="104" {% if proj.project_bejson_era == '104' %}selected{% endif %}>BEJSON 104 (Foundational Era)</option></select></div>
        <div class="form-group"><label class="form-label">GitHub Repository URL</label><input type="url" name="project_github_url" class="form-control" value="{{ proj.project_github_url }}"></div>
        <div class="form-group"><label class="form-label">Public Gemini Notepad URL</label><input type="url" name="project_gemini_notepad_url" class="form-control" value="{{ proj.project_gemini_notepad_url }}"></div>
        <div class="form-group">
            <label class="form-label">Featured Links (Highlighted Action Buttons)</label>
            <div id="featured_links_rows" style="display:flex;flex-direction:column;gap:8px;margin-bottom:8px;"></div>
            <button type="button" class="btn btn-secondary btn-sm" onclick="addFeaturedLinkRow('', '')">+ Add Featured Link</button>
            <input type="hidden" name="project_featured_links" id="project_featured_links_input" value="{{ proj.project_featured_links }}">
        </div>
        <div class="form-group"><label class="form-label">Project YouTube Links (one per line: Label | URL or URL)</label><textarea name="project_youtube_links" class="form-control" rows="3">{{ proj.project_youtube_links }}</textarea></div>
        <div class="form-group"><label class="form-label">Other Asset Links (one per line: Label | URL or URL)</label><textarea name="project_asset_links" class="form-control" rows="3">{{ proj.project_asset_links }}</textarea></div>
        <div class="form-group"><label class="form-label">Project Overview / Body (HTML)</label><textarea name="html_body" class="form-control" rows="10">{{ proj.html_body }}</textarea></div>
        <div style="display:flex;gap:10px;margin-top:20px;">
            <button type="submit" class="btn btn-primary">Save Project Page</button>
            <a href="/projects" class="btn btn-secondary">Back to Projects</a>
        </div>
    </form>
    <script>
    function addFeaturedLinkRow(label, url) {
        var container = document.getElementById('featured_links_rows');
        var row = document.createElement('div');
        row.style.cssText = 'display:flex;gap:8px;align-items:center;';
        row.innerHTML = '<input type="text" class="form-control feat-lbl" placeholder="Button Label (e.g. Play Live)" style="flex:1;">' +
                        '<input type="url" class="form-control feat-url" placeholder="https://..." style="flex:2;">' +
                        '<button type="button" class="btn btn-danger btn-sm" onclick="this.parentElement.remove(); syncFeaturedLinks();">Remove</button>';
        row.querySelector('.feat-lbl').value = label || '';
        row.querySelector('.feat-url').value = url || '';
        container.appendChild(row);
    }
    function syncFeaturedLinks() {
        var rows = document.querySelectorAll('#featured_links_rows > div');
        var lines = [];
        rows.forEach(function(r) {
            var lbl = (r.querySelector('.feat-lbl').value || '').trim();
            var url = (r.querySelector('.feat-url').value || '').trim();
            if (url) { lines.push(lbl ? (lbl + ' | ' + url) : url); }
        });
        document.getElementById('project_featured_links_input').value = lines.join('\\n');
    }
    (function initFeaturedLinks() {
        var raw = document.getElementById('project_featured_links_input').value || '';
        raw.split(/\\r?\\n/).forEach(function(line) {
            var trimmed = line.trim();
            if (!trimmed) return;
            if (trimmed.indexOf('|') !== -1) {
                var parts = trimmed.split('|');
                addFeaturedLinkRow(parts[0].trim(), parts.slice(1).join('|').trim());
            } else {
                addFeaturedLinkRow(trimmed, trimmed);
            }
        });
    })();
    </script>'''
    return R(html, page=page_rec, proj=proj_doc, categories=categories, authors=authors,
             image_media_assets=image_media_assets, breadcrumbs=get_breadcrumbs(request.path), active_section='projects')


