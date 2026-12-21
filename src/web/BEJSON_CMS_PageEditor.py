#!/usr/bin/env python3
# Domains: [global, python, data_bejson, branding, libraries_104]
"""
SCRIPT_NAME:    BEJSON_CMS_PageEditor
SCRIPT_VERSION: 16.3
RELATIONAL_ID:  5c8e3f19-7a2b-4d64-9e08-2b4f7c1d8a35
AUTHOR:         Elton Boehnen
EMAIL:          boehnenelton2024@gmail.com
GITHUB:         github.com/boehnenelton
CHANGE (2026-10-25): Centralized authentication guard via BEJSON_CMS_Shared.register_auth_guard.
CHANGE (2026-08-06): PKG74 - added an Insert PDF toolbar button (new
pdfModal, mirrors the existing YouTube/Code File modal pattern). Lets
you pick an already-uploaded PDF from the Media Library, pick a saved
External Media Link tagged type=pdf, or paste a one-off external URL,
then inserts the same bej-pdf-wrap <object> embed (inline reader with
a download fallback) used by the existing "PDF Viewer" full-page
template - but now wired to a real file/URL instead of a manual
PDF_FILENAME.pdf placeholder. New route: /list_pdf_media.
CHANGE (2026-07-07): Fixed @app.route('/new') accidentally decorating
_get_assets() instead of r_new() - the New Page form was completely
unreachable (GET /new returned a raw JSON file listing). Moved the
decorator to the correct function. Also replaced the free-text Author
field with a combo-box of real AuthorProfile records (new _get_authors()
helper) in both the New Page and Edit Page forms.
SITE:           https://boehnenelton2024.pages.dev
DESCRIPTION:    Dedicated page creation and editing tool for the BEJSON CMS.
                Refactored to use BEJSON_Standard_Lib & BEJSON_Extended_Lib.

RUNS ON: http://localhost:5003
"""

VERSION = 163

from flask import Flask, render_template_string, request, redirect, url_for, flash, jsonify, Response
import json
import os
import re
import uuid
import sys
import html as _html_mod
import random
import threading
import base64
import zipfile
import urllib.request
import urllib.error
from datetime import datetime
from queue import Queue, Empty
from werkzeug.utils import secure_filename

# Import BEJSON Libraries
# Import New MFDB Orchestrator
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_DIR = os.path.join(PROJECT_ROOT, "src", "lib")
if LIB_DIR not in sys.path:
    sys.path.append(LIB_DIR)
import lib_bejson_CMS_cms_core as CMSCore
import lib_bejson_CMS_cms_ports as CMSPorts
from lib_bejson_CMS_diagrams import (
    cms_diagrams_validate_and_remediate,
    cms_diagrams_validate_file,
    cms_diagrams_render_inline_from_file,
)
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
PAGEEDITOR_PORT = CMSPorts.get_port(CONFIG_PATH, "pageeditor_port", "CMS_PAGEEDITOR_PORT")
PAGEEDITORV2_PORT = CMSPorts.get_port(CONFIG_PATH, "pageeditorv2_port", "CMS_PAGEEDITORV2_PORT")
ADMIN_PORT = CMSPorts.get_port(CONFIG_PATH, "admin_port", "CMS_ADMIN_PORT")
PUBLISHER_PORT = CMSPorts.get_port(CONFIG_PATH, "publisher_port", "CMS_PUBLISHER_PORT")

# =============================================================================
# APP
# =============================================================================

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('CMS_SECRET_KEY') or os.urandom(24).hex()  # Set CMS_SECRET_KEY env var in production
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024

from BEJSON_CMS_Shared import register_auth_guard

register_auth_guard(app)


# =============================================================================
# PATH CONFIGURATION (Clean Root Architecture)
# =============================================================================

# (Duplicate PROJECT_ROOT removed by patch_cms.py)

# Storage Domains
STORAGE_ROOT = os.path.join(PROJECT_ROOT, "storage")
MFDB_DIR = os.path.join(STORAGE_ROOT, "mfdb")
MANIFEST_PATH = os.path.join(MFDB_DIR, "site_master", "104a.mfdb.bejson")
PAGES_DB_DIR = os.path.join(MFDB_DIR, "pages_db")

ASSETS_DIR = os.path.join(MFDB_DIR, "assets")
APPS_STORAGE = os.path.join(MFDB_DIR, "standalone_apps")
EXPORTS_DIR = os.path.join(STORAGE_ROOT, "exports")
PUBLISH_DIR = os.path.join(STORAGE_ROOT, "builds")
UPLOAD_TMP  = os.path.join(STORAGE_ROOT, "tmp", "html_imports")

# Resources Domain
RESOURCES_ROOT = os.path.join(PROJECT_ROOT, "resources")
TEMPLATE_DIR = os.path.join(RESOURCES_ROOT, "templates")

for d in [MFDB_DIR, PAGES_DB_DIR, ASSETS_DIR, APPS_STORAGE, EXPORTS_DIR, PUBLISH_DIR, UPLOAD_TMP, TEMPLATE_DIR]:
    os.makedirs(d, exist_ok=True)

db = CMSCore.CMSCore(MANIFEST_PATH)
if os.path.exists(MANIFEST_PATH): db.mount()


# =============================================================================
# BEJSON LIB  (embedded — identical logic to Flask_CMS.py)
# =============================================================================

def _slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')

def _get_categories():
    if not os.path.exists(MANIFEST_PATH):
        return [{'cat_name': 'Uncategorized', 'cat_slug': 'uncategorized'}]
    db.mount()
    cats = db.get_records("Category")
    return cats or [{'cat_name': 'Uncategorized', 'cat_slug': 'uncategorized'}]

def _get_authors():
    if not os.path.exists(MANIFEST_PATH):
        return []
    db.mount()
    return db.get_records("AuthorProfile")

def _get_diagram_assets():
    if not os.path.exists(MANIFEST_PATH):
        return []
    db.mount()
    all_assets = db.get_records("MediaAsset")
    diag_list = [
        a for a in all_assets
        if (a.get("asset_mime_type") or "").lower() == "application/vnd.bejson.diagram+json"
        or (a.get("asset_filename") or "").lower().endswith((".diag.json", ".json", ".bejson"))
    ]
    diag_list.sort(key=lambda a: a.get("asset_uploaded_at") or "", reverse=True)
    return diag_list

def _get_pages():
    if not os.path.exists(MANIFEST_PATH):
        return []
    db.mount()
    pages = db.get_records("PageRecord")
    
    return sorted(pages, key=lambda p: p.get('page_created_at', ''), reverse=True)

def _get_page_body(page_uuid):
    """Read html_body from pages_db/<uuid>.json — returns empty string if missing."""
    import lib_bejson_Core_bejson_core as Core
    pfile = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    if not os.path.exists(pfile):
        return ""
    try:
        import json
        with open(pfile, 'r') as f:
            data = json.load(f)
        recs    = data.get("Values", [])
        field_map = Core.bejson_core_get_field_map(data)
        p_idx   = field_map.get("Record_Type_Parent", -1)
        hb_idx  = field_map.get("html_body", -1)
        
        for row in recs:
            if p_idx != -1 and hb_idx != -1 and row[p_idx] == "Content":
                return row[hb_idx] or ""
        return ""
    except Exception:
        return ""

def _write_page_record(page_uuid, title, category, author, body_html, is_new=True, featured_img=None, template_key='blank', topical_links='', featured_diagram=None):
    """
    Write a PageRecord to master DB and write/update the pages_db content file.
    Exactly mirrors how Flask_CMS.py creates pages.
    Now idempotent: checks for existing title to reuse UUID and preserve data.
    """
    import lib_bejson_Core_bejson_core as Core
    page_slug = _slug(title)
    today     = datetime.now().strftime("%Y-%m-%d")

    existing_pages = db.get_records("PageRecord")
    existing_page = next((p for p in existing_pages if p.get('page_uuid') == page_uuid), None)
    
    if is_new:
        final_img = (featured_img or "").strip()
        if not final_img:
            asset_matches = re.findall(r'(?:src|content)=[\'"](?:(?:\.\.\/)*|\/)assets\/([^\'"\?#]+)', body_html)
            for candidate_match in asset_matches:
                candidate_basename = os.path.basename(candidate_match)
                if os.path.exists(os.path.join(ASSETS_DIR, candidate_basename)):
                    final_img = candidate_basename
                    break
        db.add_record("PageRecord", {
            "page_uuid":    page_uuid,
            "page_title":   title,
            "page_slug":    page_slug,
            "page_cat_name": category,
            "page_type":    "page",
            "page_created_at":   today,
            "page_external_url": None,
            "page_author_name":   author,
            "page_featured_img": final_img or DEFAULT_FEATURED_IMAGE,
            "page_featured_diagram": featured_diagram or "",
            "page_template_key": template_key,
            "page_featured_video_url": "",
            "page_topical_links": topical_links,
        })
    else:
        updates = {
            "page_title":   title,
            "page_slug":    page_slug,
            "page_cat_name": category,
            "page_author_name":   author,
            "page_template_key": template_key,
            "page_topical_links": topical_links,
        }
        if featured_img is not None and featured_img.strip():
            updates["page_featured_img"] = featured_img.strip()
        if featured_diagram is not None:
            updates["page_featured_diagram"] = featured_diagram
            
        db.update_record("PageRecord", "page_uuid", page_uuid, updates)
    
    # --- Per-page content file ---
    pfile = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    import json
    if not os.path.exists(pfile):
        data = {
            "Format": "BEJSON",
            "Format_Version": "104db",
            "Format_Creator": "Elton Boehnen",
            "Records_Type": ["PageMeta", "Content"],
            "Fields": [
                {"name": "Record_Type_Parent", "type": "string"},
                {"name": "meta_title", "type": "string"},
                {"name": "html_body", "type": "string"},
                {"name": "markdown_body", "type": "string"},
                {"name": "source_code", "type": "string"},
                {"name": "topical_links", "type": "string"}
            ],
            "Values": [
                ["PageMeta", title, None, None, None, topical_links],
                ["Content", None, body_html, "", "", None]
            ]
        }
        with open(pfile, 'w') as f:
            json.dump(data, f, indent=2)
    else:
        try:
            with open(pfile, 'r') as f:
                data = json.load(f)
            field_map = Core.bejson_core_get_field_map(data)
            if "topical_links" not in field_map:
                data.setdefault("Fields", []).append({"name": "topical_links", "type": "string"})
                for r in data.get("Values", []):
                    r.append(None)
                data.pop("_bejson_field_map", None)
                field_map = Core.bejson_core_get_field_map(data)

            p_idx   = field_map.get("Record_Type_Parent", -1)
            hb_idx  = field_map.get("html_body", -1)
            mt_idx  = field_map.get("meta_title", -1)
            tl_idx  = field_map.get("topical_links", -1)
            for row in data.get("Values", []):
                if p_idx != -1 and hb_idx != -1 and row[p_idx] == "Content":
                    row[hb_idx] = body_html
                if p_idx != -1 and mt_idx != -1 and row[p_idx] == "PageMeta":
                    row[mt_idx] = title
                    if tl_idx != -1:
                        row[tl_idx] = topical_links
            with open(pfile, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print("Save error:", e)

# =============================================================================
# PAGE TEMPLATES
# =============================================================================

TEMPLATES = {
    "blank": {
        "label": "Blank Page",
        "icon":  "📄",
        "desc":  "Start from scratch with an empty HTML body.",
        "html":  "<p></p>",
    },
    "article": {
        "label": "Article",
        "icon":  "📰",
        "desc":  "Standard article layout with intro, sections, and a conclusion.",
        "html":  """\
<p>
  Introduction paragraph — write a brief overview of what this article covers.
</p>

<h2>Section One</h2>
<p>
  Body text for section one. Replace this placeholder with your content.
</p>

<h2>Section Two</h2>
<p>
  Body text for section two. You can add as many sections as needed.
</p>

<h2>Section Three</h2>
<p>
  Body text for section three.
</p>

<h2>Conclusion</h2>
<p>
  Wrap up the article here with key takeaways or a call to action.
</p>""",
    },
    "youtube": {
        "label": "YouTube Embed",
        "icon":  "▶️",
        "desc":  "Responsive video embed with title, description, and optional notes.",
        "html":  """\
<p>
  Brief description of what this video covers.
</p>

<div class="bej-video-wrap" style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;max-width:100%;margin:30px 0;">
  <iframe
    src="https://www.youtube.com/embed/VIDEO_ID_HERE"
    title="Video Title"
    frameborder="0"
    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
    allowfullscreen
    style="position:absolute;top:0;left:0;width:100%;height:100%;">
  </iframe>
</div>

<h2>About This Video</h2>
<p>
  Add notes, a transcript excerpt, or additional context about the video below.
</p>

<h2>Key Points</h2>
<p>
  Summarise the important takeaways from the video content here.
</p>""",
    },
    "code": {
        "label": "Code Showcase",
        "icon":  "💻",
        "desc":  "Display source code with syntax-highlighted blocks and documentation.",
        "html":  """\
<p>
  Description of what this code does and what problem it solves.
</p>

<h2>Source Code</h2>
<div class="bej-code-block">
<pre><code>
# Paste or type your source code here
# Use the "Attach Code File" button in the toolbar to auto-fill from a file

def example():
    print("Hello, BEJSON!")
</code></pre>
</div>

<h2>How It Works</h2>
<p>
  Explain the logic, key functions, or algorithms used in the code above.
</p>

<h2>Usage</h2>
<div class="bej-code-block">
<pre><code>
# Example usage
example()
</code></pre>
</div>

<h2>Requirements</h2>
<p>
  List any dependencies, Python version requirements, or setup steps here.
</p>""",
    },
    "tutorial": {
        "label": "Tutorial / How-To",
        "icon":  "📋",
        "desc":  "Step-by-step guide with numbered steps, code blocks, and tips.",
        "html":  """\
<p>
  Overview: what the reader will learn and what they need before starting.
</p>

<h2>Prerequisites</h2>
<p>
  List what the reader needs before following this tutorial.
</p>

<h2>Step 1 — Setup</h2>
<p>
  Describe the first step clearly.
</p>
<div class="bej-code-block">
<pre><code>
# Step 1 command or code example
pip install example-package
</code></pre>
</div>

<h2>Step 2 — Configuration</h2>
<p>
  Describe the second step.
</p>
<div class="bej-code-block">
<pre><code>
# Step 2 example
config = {"key": "value"}
</code></pre>
</div>

<h2>Step 3 — Running It</h2>
<p>
  Describe how to run or execute the result.
</p>
<div class="bej-code-block">
<pre><code>
python3 your_script.py
</code></pre>
</div>

<h2>Troubleshooting</h2>
<p>
  Common errors and how to fix them.
</p>

<h2>Next Steps</h2>
<p>
  Suggest what the reader can explore or build on from here.
</p>""",
    },

    "image_gallery": {
        "label": "Image Gallery",
        "icon":  "🖼️",
        "desc":  "Lightbox-enabled image gallery with captions and grid layout.",
        "html":  """\
<p>
  A short description of this image collection or gallery.
</p>

<h2>Gallery</h2>

<!-- Image gallery grid — each bej-gallery-item opens in lightbox -->
<div class="bej-gallery" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:20px;margin:30px 0;">

  <figure class="bej-gallery-item" style="margin:0;cursor:zoom-in;">
    <img src="../../../assets/IMAGE_FILENAME_1.jpg"
         alt="Image description 1"
         style="width:100%;height:200px;object-fit:cover;border-radius:4px;"
         onclick="this.closest('figure').querySelector('figcaption') && openLightbox(this.src)">
    <figcaption style="font-size:.82rem;color:#666;padding:8px 0;text-align:center;">Caption for image 1</figcaption>
  </figure>

  <figure class="bej-gallery-item" style="margin:0;cursor:zoom-in;">
    <img src="../../../assets/IMAGE_FILENAME_2.jpg"
         alt="Image description 2"
         style="width:100%;height:200px;object-fit:cover;border-radius:4px;">
    <figcaption style="font-size:.82rem;color:#666;padding:8px 0;text-align:center;">Caption for image 2</figcaption>
  </figure>

  <figure class="bej-gallery-item" style="margin:0;cursor:zoom-in;">
    <img src="../../../assets/IMAGE_FILENAME_3.jpg"
         alt="Image description 3"
         style="width:100%;height:200px;object-fit:cover;border-radius:4px;">
    <figcaption style="font-size:.82rem;color:#666;padding:8px 0;text-align:center;">Caption for image 3</figcaption>
  </figure>

</div>

<p style="font-size:.85rem;color:#888;margin-top:10px;">
  Click any image to view full size.
</p>

<h2>About This Gallery</h2>
<p>
  Add any additional context, credits, or description about the images here.
</p>""",
    },

    "pdf_viewer": {
        "label": "PDF Viewer",
        "icon":  "📑",
        "desc":  "Embedded PDF document with inline viewer and download fallback.",
        "html":  """\
<p>
  Description of the document — what it covers and why it is useful.
</p>

<!-- Responsive PDF embed — replace PDF_FILENAME.pdf with your file in assets/ -->
<div class="bej-pdf-wrap" style="width:100%;margin:30px 0;border:1px solid #e5e5e5;border-radius:4px;overflow:hidden;">
  <object
    data="../../../assets/PDF_FILENAME.pdf"
    type="application/pdf"
    style="width:100%;height:820px;display:block;">
    <!-- Fallback for browsers that cannot render inline PDFs -->
    <div style="padding:40px;text-align:center;background:#f8f8f8;">
      <p style="font-size:1.1rem;margin-bottom:16px;">
        Your browser cannot display this PDF inline.
      </p>
      <a href="../../../assets/PDF_FILENAME.pdf"
         download
         style="display:inline-block;padding:12px 28px;background:#DE2626;color:#fff;font-weight:700;text-decoration:none;border-radius:4px;">
        ⬇ Download PDF
      </a>
    </div>
  </object>
</div>

<div style="margin-top:16px;display:flex;gap:14px;flex-wrap:wrap;align-items:center;">
  <a href="../../../assets/PDF_FILENAME.pdf"
     download
     style="display:inline-block;padding:10px 22px;background:#DE2626;color:#fff;font-weight:700;text-decoration:none;border-radius:4px;font-size:.9rem;">
    ⬇ Download PDF
  </a>
  <a href="../../../assets/PDF_FILENAME.pdf"
     target="_blank"
     style="display:inline-block;padding:10px 22px;border:1px solid #ccc;color:#333;font-weight:700;text-decoration:none;border-radius:4px;font-size:.9rem;">
    ↗ Open in New Tab
  </a>
</div>

<h2>Document Details</h2>
<p>
  Add any relevant metadata here — author, publication date, version, number of pages, etc.
</p>""",
    },

    "review": {
        "label": "Review",
        "icon":  "⭐",
        "desc":  "Product, app, or service review with star rating, pros/cons, and verdict.",
        "html":  """\
<p>
  One-paragraph introduction — what you are reviewing and your overall first impression.
</p>

<!-- Star rating block -->
<div class="bej-rating" style="display:flex;align-items:center;gap:14px;background:#f8f8f8;padding:18px 22px;margin:24px 0;border-left:4px solid #DE2626;">
  <div style="font-size:2rem;letter-spacing:2px;">★★★★☆</div>
  <div>
    <div style="font-size:1.4rem;font-weight:900;">4 / 5</div>
    <div style="font-size:.85rem;color:#666;margin-top:2px;">Overall Rating</div>
  </div>
</div>

<h2>Overview</h2>
<p>
  Describe the product, app, or service being reviewed. Include version, price, platform, and any key context the reader needs.
</p>

<h2>What I Tested</h2>
<p>
  Describe your testing conditions — how long you used it, what tasks you performed, and on what hardware or environment.
</p>

<h2>Pros</h2>
<ul style="list-style:none;padding:0;margin:0 0 24px;">
  <li style="padding:8px 0 8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#16a34a;font-weight:700;flex-shrink:0;">✓</span> Strength one — explain why this matters.</li>
  <li style="padding:8px 0 8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#16a34a;font-weight:700;flex-shrink:0;">✓</span> Strength two.</li>
  <li style="padding:8px 0 8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#16a34a;font-weight:700;flex-shrink:0;">✓</span> Strength three.</li>
</ul>

<h2>Cons</h2>
<ul style="list-style:none;padding:0;margin:0 0 24px;">
  <li style="padding:8px 0 8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">✗</span> Weakness one — explain impact.</li>
  <li style="padding:8px 0 8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">✗</span> Weakness two.</li>
</ul>

<h2>Performance</h2>
<p>
  Discuss speed, reliability, or any measurable benchmarks that are relevant to this review.
</p>

<h2>Verdict</h2>
<div style="background:#f8f8f8;border-left:4px solid #DE2626;padding:20px 24px;margin:24px 0;">
  <strong style="display:block;font-size:1.1rem;margin-bottom:8px;">Bottom Line</strong>
  <p style="margin:0;">
    Your final summary verdict — who should buy/use this and who should skip it.
  </p>
</div>

<p>
  <strong>Best for:</strong> Audience description.<br>
  <strong>Not for:</strong> Who should avoid it.
</p>""",
    },

    "multi_youtube": {
        "label": "Multi-Video Page",
        "icon":  "🎬",
        "desc":  "Grid of multiple YouTube embeds — playlist, series, or curated collection.",
        "html":  "",
    },
    "youtube_video": {
        "label": "YouTube Video",
        "icon":  "🎥",
        "desc":  "Standalone YouTube video with title and description.",
        "html":  "",
    },

    "github_project": {
        "label": "GitHub Project",
        "icon":  "🐙",
        "desc":  "Project showcase page with repo stats, install instructions, and feature list.",
        "html":  """\
<p>
  One-paragraph summary of the project — what it does, the problem it solves, and who it is for.
</p>

<!-- Project header card -->
<div class="bej-project-header" style="background:#f8f8f8;border:1px solid #e5e5e5;border-radius:6px;padding:24px 28px;margin:24px 0;display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start;">
  <div style="flex:1;min-width:200px;">
    <div style="font-size:1.4rem;font-weight:900;margin-bottom:6px;">project-name</div>
    <div style="font-size:.9rem;color:#555;margin-bottom:14px;">Short tagline — one sentence.</div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;">
      <a href="https://github.com/USERNAME/REPO"
         target="_blank"
         style="display:inline-flex;align-items:center;gap:6px;padding:8px 16px;background:#24292e;color:#fff;font-weight:700;font-size:.85rem;text-decoration:none;border-radius:4px;">
        🐙 View on GitHub
      </a>
      <a href="https://github.com/USERNAME/REPO/archive/refs/heads/main.zip"
         style="display:inline-flex;align-items:center;gap:6px;padding:8px 16px;border:1px solid #ccc;color:#333;font-weight:700;font-size:.85rem;text-decoration:none;border-radius:4px;">
        ⬇ Download ZIP
      </a>
    </div>
  </div>
  <div style="display:flex;gap:24px;flex-wrap:wrap;font-size:.85rem;">
    <div style="text-align:center;">
      <div style="font-size:1.5rem;font-weight:900;color:#DE2626;">⭐ 0</div>
      <div style="color:#888;">Stars</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:1.5rem;font-weight:900;color:#DE2626;">🍴 0</div>
      <div style="color:#888;">Forks</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:1.5rem;font-weight:900;color:#DE2626;">v1.0</div>
      <div style="color:#888;">Version</div>
    </div>
  </div>
</div>

<h2>Features</h2>
<ul style="list-style:none;padding:0;margin:0 0 24px;">
  <li style="padding:8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">→</span> Feature one — brief explanation.</li>
  <li style="padding:8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">→</span> Feature two.</li>
  <li style="padding:8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">→</span> Feature three.</li>
  <li style="padding:8px 0;border-bottom:1px solid #eee;display:flex;gap:10px;"><span style="color:#DE2626;font-weight:700;flex-shrink:0;">→</span> Feature four.</li>
  </ul>

  <h2>Installation</h2>
  <div class="bej-code-block">
  <pre><code>
  # Clone the repo
  git clone https://github.com/USERNAME/REPO.git
  cd REPO

  # Install dependencies (Python example) pip install -r requirements.txt </code></pre> </div>  <h2>Usage</h2> <div class="bej-code-block"> <pre><code> # Basic usage example python3 main.py  # With options python3 main.py --flag value </code></pre> </div>  <h2>Requirements</h2> <p>   List language versions, OS compatibility, or system dependencies here. </p>  <h2>File Structure</h2> <div class="bej-code-block"> <pre><code> REPO/ ├── main.py          # Entry point ├── requirements.txt ├── README.md └── src/     ├── module_a.py     └── module_b.py </code></pre> </div>  <h2>License</h2> <p>   State the license (e.g. MIT, Apache 2.0, GPL) and link to the LICENSE file on GitHub. </p>  <h2>Contributing</h2> <p>   Describe how others can contribute — pull requests, issue reports, coding standards. </p>""",
    },

    "multi_file_code": {
        "label": "Code Project (Multi-File)",
        "icon":  "💻",
        "desc":  "Showcase full code projects with tabbed files and a ZIP download.",
        "html":  "<!-- DYNAMIC_CODE_EDITOR -->",
    },
  }

# =============================================================================
# BASE HTML SHELL
# =============================================================================

_SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>{{ page_title }} — BEJSON Page Editor</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&family=Source+Code+Pro&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#0f0f0f;--panel:#161616;--card:#1c1c1c;--acc:#DE2626;
  --border:#2a2a2a;--fg:#f0f0f0;--muted:#888;--green:#16a34a;
  --sb-w:230px;
}
*{box-sizing:border-box;margin:0;padding:0;}
html,body{height:100%;}
body{font-family:'Inter',sans-serif;background:var(--bg);color:var(--fg);font-size:15px;overflow-x:hidden;}
a{color:var(--acc);text-decoration:none;} a:hover{opacity:.8;text-decoration:underline;}
strong, b{color:var(--acc);font-weight:700;}
em, i{color:var(--acc);opacity:.9;}

#sb-overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:90;}
#sb-overlay.show{display:block;}

.sb{position:fixed;top:0;left:0;height:100%;width:var(--sb-w);background:var(--panel);border-right:1px solid var(--border);display:flex;flex-direction:column;z-index:100;transition:transform .25s ease;}
.sb-logo{padding:18px 16px;border-bottom:2px solid var(--acc);font-size:1.15rem;font-weight:900;letter-spacing:-1px;color:#fff;flex-shrink:0;}
.sb-logo span{color:var(--acc);}
.sb-logo small{font-size:.65rem;font-weight:400;color:var(--muted);display:block;margin-top:2px;letter-spacing:.5px;}
.sb nav{flex:1;overflow-y:auto;}
.sb nav a{display:flex;align-items:center;gap:10px;padding:12px 16px;color:var(--muted);font-size:.88rem;font-weight:600;transition:.15s;border-left:3px solid transparent;}
.sb nav a:hover{color:#fff;background:rgba(222,38,38,.1);}
.sb nav a.on{color:#fff;background:rgba(222,38,38,.15);border-left-color:var(--acc);}
.sb-sect{padding:10px 16px 4px;font-size:.65rem;text-transform:uppercase;letter-spacing:1px;color:#444;font-weight:700;}
.sb-foot{padding:12px 16px;font-size:.68rem;color:#444;border-top:1px solid var(--border);flex-shrink:0;}

.topbar{position:fixed;top:0;left:var(--sb-w);right:0;height:52px;background:var(--panel);border-bottom:1px solid var(--border);display:flex;align-items:center;padding:0 20px;gap:14px;z-index:80;}
.topbar h2{font-size:.93rem;font-weight:800;color:var(--acc);flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.hamburger{display:none;background:none;border:none;color:var(--fg);font-size:1.4rem;cursor:pointer;padding:4px 6px;line-height:1;flex-shrink:0;}

.main{margin-left:var(--sb-w);margin-top:52px;min-height:calc(100vh - 52px);display:flex;flex-direction:column;}
.content{padding:22px;width:100%;max-width:1100px;}

.card{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:20px;margin-bottom:16px;}
.card-hd{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;padding-bottom:12px;border-bottom:1px solid var(--border);gap:10px;flex-wrap:wrap;}
.card-hd h3{font-size:.93rem;font-weight:700;}

.btn{display:inline-flex;align-items:center;gap:6px;padding:9px 16px;border:none;border-radius:6px;font-family:inherit;font-weight:700;font-size:.82rem;cursor:pointer;text-decoration:none;transition:.15s;white-space:nowrap;touch-action:manipulation;}
.btn-red{background:var(--acc);color:#fff;} .btn-red:hover{background:#b91c1c;}
.btn-grey{background:#2a2a2a;color:#ccc;border:1px solid var(--border);} .btn-grey:hover{background:#333;}
.btn-green{background:var(--green);color:#fff;} .btn-green:hover{background:#15803d;}
.btn-sm{padding:6px 11px;font-size:.76rem;}
.btn:disabled{opacity:.4;cursor:default;}
.btn-row{display:flex;gap:10px;flex-wrap:wrap;margin-top:4px;}

label{display:block;margin-bottom:5px;font-size:.8rem;font-weight:600;color:var(--muted);}
input[type=text],input[type=url],select,textarea{
  width:100%;padding:10px 13px;background:#111;border:1px solid var(--border);
  border-radius:6px;color:#fff;font-family:inherit;font-size:.95rem;
  -webkit-appearance:none;
}
input:focus,textarea:focus,select:focus{outline:none;border-color:var(--acc);}
.fg{margin-bottom:14px;}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px;}
.grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px;}

/* ── EDITOR ── */
.editor-wrap{border:1px solid var(--border);border-radius:8px;overflow:hidden;}
.editor-toolbar{background:#111;border-bottom:1px solid var(--border);padding:10px 12px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;}
.tb-btn{background:#1e1e1e;border:1px solid var(--border);color:#ccc;border-radius:5px;padding:6px 11px;font-family:'Source Code Pro',monospace;font-size:.76rem;cursor:pointer;transition:.15s;white-space:nowrap;}
.tb-btn:hover{background:var(--acc);color:#fff;border-color:var(--acc);}
.tb-sep{width:1px;height:22px;background:var(--border);flex-shrink:0;margin:0 2px;}
.editor-area{width:100%;min-height:480px;padding:16px;background:#0a0a0a;border:none;color:#e8e8e8;font-family:'Source Code Pro',monospace;font-size:.85rem;line-height:1.7;resize:vertical;display:block;}

/* ── TEMPLATE CARDS ── */
.tpl-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:14px;margin-top:8px;}
.tpl-card{background:#111;border:2px solid var(--border);border-radius:8px;padding:20px 18px;cursor:pointer;transition:.2s;text-align:center;}
.tpl-card:hover{border-color:var(--acc);background:rgba(222,38,38,.05);}
.tpl-card.selected{border-color:var(--acc);background:rgba(222,38,38,.1);}
.tpl-card .tpl-icon{font-size:2rem;margin-bottom:10px;}
.tpl-card .tpl-label{font-size:.9rem;font-weight:700;margin-bottom:6px;}
.tpl-card .tpl-desc{font-size:.75rem;color:var(--muted);line-height:1.5;}

/* ── PAGE LIST ── */
table{width:100%;border-collapse:collapse;}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--border);font-size:.86rem;}
th{font-size:.68rem;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);}
tr:hover{background:rgba(255,255,255,.02);}
td:last-child{white-space:nowrap;}
.badge{display:inline-block;padding:3px 8px;border-radius:4px;font-size:.68rem;font-weight:700;text-transform:uppercase;}
.b-page{background:#1e3a5f;color:#60a5fa;}
.b-cat{background:#1e2a1e;color:#86efac;}

/* ── ALERTS ── */
.alert{padding:12px 16px;border-radius:6px;margin-bottom:16px;font-size:.88rem;}
.a-ok{background:rgba(34,197,94,.1);border:1px solid rgba(34,197,94,.25);color:#4ade80;}
.a-err{background:rgba(220,38,38,.1);border:1px solid rgba(220,38,38,.3);color:#f87171;}

/* ── MODAL ── */
.modal-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.75);z-index:200;align-items:center;justify-content:center;}
.modal-bg.open{display:flex;}
.modal{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:24px;width:100%;max-width:520px;}
.modal h3{font-size:1rem;font-weight:700;margin-bottom:14px;color:var(--acc);}
.modal .fg{margin-bottom:12px;}
.pdf-src-tab{flex:1;padding:8px 12px;background:transparent;border:none;border-bottom:2px solid transparent;color:var(--muted);font-size:.82rem;font-weight:700;cursor:pointer;}
.pdf-src-tab.active{color:var(--acc);border-bottom-color:var(--acc);}
.pdf-picker-row:hover{background:rgba(222,38,38,0.06);}

/* ── MOBILE ── */
@media(max-width:700px){
  :root{--sb-w:230px;}
  .sb{transform:translateX(calc(-1 * var(--sb-w)));}
  .sb.open{transform:translateX(0);}
  .topbar{left:0;}
  .main{margin-left:0;}
  .hamburger{display:block;}
  .grid2,.grid3{grid-template-columns:1fr;}
  .content{padding:14px;}
  .card{padding:14px;}
  .editor-area{min-height:320px;}
  .tpl-grid{grid-template-columns:1fr 1fr;}
  input[type=text],input[type=url],select{font-size:16px;}
}
</style>
</head>
<body>
<div id="sb-overlay" onclick="closeSb()"></div>
<div class="sb" id="sidebar">
  <div class="sb-logo">BEJSON<span>.</span><small>Page Editor</small></div>
    <nav>
    <div class="sb-sect">Editor</div>
    <a href="/"      class="{{ 'on' if active=='list'   else '' }}">&#9783; All Pages</a>
    <a href="/new"   class="{{ 'on' if active=='new'    else '' }}">&#43; New Page</a>
    <div class="sb-sect">Next Gen</div>
    <a href="{{ editorv2_url }}" target="_blank" style="color:var(--green);">&#128640; Try Editor V2 (Beta)</a>
    <div class="sb-sect">Tools</div>
    <a href="{{ admin_url }}" target="_blank">&#8599; Open CMS</a>
    <a href="{{ publisher_url }}" target="_blank">&#9654; Open Publisher</a>
  </nav>
  <div class="sb-foot">port 5003 &mdash; same Data/ dir as CMS</div>
</div>
<div class="topbar">
  <button class="hamburger" onclick="toggleSb()">&#9776;</button>
  <h2>{{ page_title }}</h2>
  {% if extra_buttons %}{{ extra_buttons | safe }}{% endif %}
</div>
<div class="main">
  <div class="content">
    {% with msgs = get_flashed_messages(with_categories=true) %}
      {% if msgs %}{% for cat, msg in msgs %}
      <div class="alert {{ 'a-ok' if cat == 'success' else 'a-err' }}">{{ msg }}</div>
      {% endfor %}{% endif %}
    {% endwith %}
    {{ body | safe }}
  </div>
</div>

<script>
function closeSb(){document.getElementById('sidebar').classList.remove('open');document.getElementById('sb-overlay').classList.remove('show');}
</script>
</body>
</html>"""


def _page(title, active, body, extra_buttons=""):
    return render_template_string(
        _SHELL,
        page_title=title, active=active, body=body,
        extra_buttons=extra_buttons,
        editorv2_url=f"http://localhost:{PAGEEDITORV2_PORT}/",
        admin_url=f"http://localhost:{ADMIN_PORT}/",
        publisher_url=f"http://localhost:{PUBLISHER_PORT}/publish"
    )


def _multi_code_editor_html():
    """Dynamic multi-file code editor UI with multi-file upload support."""
    return """
<div id="multi-code-editor">
  <p style="font-size:.82rem;color:var(--muted);margin-bottom:14px;">
    Add multiple code files. Enter a filename and the source code for each.
    You can also <b>upload multiple files at once</b> to populate this list.
  </p>
  
  <div class="fg" style="max-width:600px;">
    <label>Project Introduction / Description</label>
    <textarea name="code_intro" placeholder="Explain what this project does..." style="min-height:80px;"></textarea>
  </div>

  <div class="fg">
    <label>Bulk Upload Files</label>
    <input type="file" id="code-bulk-upload" multiple class="btn btn-grey btn-sm" style="width:auto;padding:5px;" onchange="handleBulkUpload(event)">
  </div>

  <div id="code-file-rows">
    <!-- Rows injected by JS -->
  </div>

  <div style="margin-top:12px;display:flex;gap:10px;">
    <button type="button" class="btn btn-grey btn-sm" onclick="addCodeFileRow()">+ Add File Manually</button>
    <label style="display:inline-flex;align-items:center;gap:8px;font-size:.8rem;color:var(--muted);margin:0;">
      <input type="checkbox" name="include_zip" checked value="true"> Generate ZIP download for this project
    </label>
  </div>
</div>

<script>
var _codeFileCount = 0;

function addCodeFileRow(filename, content){
  _codeFileCount++;
  var n = _codeFileCount;
  var row = document.createElement('div');
  row.id = 'cfrow-'+n;
  row.className = 'card';
  row.style = 'margin-bottom:10px;padding:15px;background:#111;';
  row.innerHTML = `
    <div style="display:flex;gap:10px;margin-bottom:10px;align-items:center;">
      <input type="text" name="cf_name_${n}" placeholder="filename.py" value="${filename||''}" style="flex:1;" required>
      <button type="button" onclick="removeCodeFileRow(${n})" style="background:#3a0a0a;color:#f87171;border:1px solid #7f1d1d;border-radius:4px;padding:5px 10px;cursor:pointer;font-size:.8rem;">✕</button>
    </div>
    <textarea name="cf_content_${n}" placeholder="Paste code here..." style="font-family:monospace;min-height:150px;">${content||''}</textarea>
  `;
  document.getElementById('code-file-rows').appendChild(row);
}

function removeCodeFileRow(n){
  var el = document.getElementById('cfrow-'+n);
  if(el) el.remove();
}

function handleBulkUpload(event){
  const files = event.target.files;
  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    const reader = new FileReader();
    reader.onload = (e) => {
      addCodeFileRow(file.name, e.target.result);
    };
    reader.readAsText(file);
  }
}

// Start with one empty row
addCodeFileRow();
</script>
"""

def _gallery_editor_html(existing_html=""):
    """Gallery dynamic editor — upgraded with visual asset picker."""
    return """
<div id="gallery-editor">
  <div class="card" style="padding:15px;border-style:dashed;margin-bottom:20px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <h3 style="font-size:.9rem;margin:0;">Gallery Images</h3>
      <button type="button" class="btn btn-primary btn-sm" onclick="openMediaPicker('gallery')">&#128194; Open Media Library</button>
    </div>
    <p style="font-size:.8rem;color:var(--muted);">Add images from your media library. Drag to reorder (coming soon).</p>
    <div id="gallery-rows" style="margin-top:15px;">
      <!-- rows injected by JS -->
    </div>
    <button type="button" class="btn btn-grey btn-sm" style="margin-top:10px;width:100%;" onclick="addGalleryRow()">+ Add Empty Slot</button>
  </div>
  <div class="fg" style="max-width:480px;">
    <label>Gallery Introduction</label>
    <input type="text" name="gallery_intro" placeholder="Optional context or description for this gallery...">
  </div>
</div>

<!-- Media Picker Modal -->
<div id="media-picker-modal" class="modal-overlay" style="display:none;z-index:2000;" onclick="if(event.target===this)closeMediaPicker()">
  <div class="modal" style="max-width:900px;width:90%;max-height:85vh;">
    <div class="modal-header">
      <h3 id="media-picker-title">Select Media</h3>
      <button type="button" class="close-btn" onclick="closeMediaPicker()">&times;</button>
    </div>
    <div class="modal-body">
      <div id="media-picker-grid" class="asset-grid" style="grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:15px;">
        <!-- Assets loaded here -->
      </div>
    </div>
  </div>
</div>

<script>
var _galleryCount = 0;
var _activePickerTarget = null;

function openMediaPicker(target){
  _activePickerTarget = target;
  document.getElementById('media-picker-modal').style.display = 'flex';
  loadMediaPickerAssets();
}

function closeMediaPicker(){
  document.getElementById('media-picker-modal').style.display = 'none';
}

function loadMediaPickerAssets(){
  const grid = document.getElementById('media-picker-grid');
  grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:40px;">Loading library...</div>';
  
  fetch('/list_assets').then(r=>r.json()).then(d=>{
    grid.innerHTML = '';
    if(!d.files || !d.files.length){
      grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:40px;color:var(--muted);">Media library is empty.</div>';
      return;
    }
    d.files.forEach(f => {
      const isImg = /\\.(jpg|jpeg|png|gif|webp|svg)$/i.test(f);
      const div = document.createElement('div');
      div.className = 'asset-item';
      div.style = 'cursor:pointer;position:relative;border-radius:6px;overflow:hidden;border:1px solid var(--border);background:var(--card);aspect-ratio:1;';
      div.onclick = () => selectMediaFile(f);
      
      if(isImg){
        div.innerHTML = '<img src="/assets/'+f+'" style="width:100%;height:100%;object-fit:cover;" loading="lazy">';
      } else {
        div.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;font-size:2rem;">📄</div>';
      }
      div.innerHTML += '<div style="position:absolute;bottom:0;left:0;right:0;background:rgba(0,0,0,0.7);color:#fff;font-size:0.65rem;padding:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">'+f+'</div>';
      grid.appendChild(div);
    });
  });
}

function selectMediaFile(f){
  if(_activePickerTarget === 'gallery'){
    addGalleryRow(f);
  } else if(_activePickerTarget === 'featured'){
    document.querySelector('select[name="featured_img"]').value = f;
  }
  closeMediaPicker();
}

function addGalleryRow(fname){
  _galleryCount++;
  var n = _galleryCount;
  var row = document.createElement('div');
  row.id = 'grow-'+n;
  row.className = 'card';
  row.style = 'display:flex;gap:12px;align-items:center;margin-bottom:12px;padding:10px;background:var(--bg);';
  row.innerHTML = '<div style="width:60px;height:60px;background:var(--card);border-radius:4px;display:flex;align-items:center;justify-content:center;overflow:hidden;flex-shrink:0;">'
    + (fname ? '<img src="/assets/'+fname+'" style="width:100%;height:100%;object-fit:cover;">' : '<span style="color:var(--muted);font-size:1.5rem;">?</span>')
    + '</div>'
    + '<div style="flex:1;">'
    + '  <input type="text" name="gallery_file_'+n+'" placeholder="filename.jpg" value="'+(fname||'')+'" style="width:100%;margin-bottom:5px;font-family:monospace;font-size:.85rem;" required>'
    + '  <input type="text" name="gallery_caption_'+n+'" placeholder="Add a caption..." style="width:100%;font-size:.85rem;">'
    + '</div>'
    + '<button type="button" onclick="removeGalleryRow('+n+')" style="background:#3a0a0a;color:#f87171;border:1px solid #7f1d1d;border-radius:4px;padding:8px 12px;cursor:pointer;font-size:1rem;flex-shrink:0;">✕</button>';
  document.getElementById('gallery-rows').appendChild(row);
}

function removeGalleryRow(n){
  var el = document.getElementById('grow-'+n);
  if(el) el.remove();
}
</script>
"""


def _youtube_editor_html(existing_html=""):
    """Single YouTube video editor."""
    return """
<div id="youtube-editor">
  <div class="card" style="padding:20px;background:var(--bg);border-style:dashed;">
    <div class="fg">
      <label>YouTube Video URL or ID *</label>
      <input type="text" name="yt_url" placeholder="https://www.youtube.com/watch?v=... or VIDEO_ID" required>
    </div>
    <div class="fg" style="margin-top:15px;">
      <label>Video Caption / Description</label>
      <input type="text" name="yt_caption" placeholder="A short description for this video...">
    </div>
  </div>
</div>
"""


def _multivideo_editor_html(existing_html=""):
    """Multi-video dynamic editor — add/remove YouTube URL + label rows."""
    return """
<div id="multivideo-editor">
  <p style="font-size:.82rem;color:var(--muted);margin-bottom:14px;">
    Enter YouTube URLs or video IDs. Add a label for each video.
    The embed grid is generated on save.
  </p>
  <div class="fg" style="max-width:600px;">
    <label>Page Introduction (optional)</label>
    <input type="text" name="video_intro" placeholder="Introduction to this video collection.">
  </div>
  <div style="font-size:.75rem;color:var(--muted);margin-bottom:10px;display:grid;grid-template-columns:1fr 2fr 30px;gap:10px;padding:0 4px;">
    <span>YouTube URL / ID</span><span>Label</span><span></span>
  </div>
  <div id="video-rows"></div>
  <div style="margin-top:12px;">
    <button type="button" class="btn btn-grey btn-sm" onclick="addVideoRow()">+ Add Video</button>
  </div>
</div>
<script>
var _videoCount = 0;
function addVideoRow(url, label){
  _videoCount++;
  var n = _videoCount;
  var row = document.createElement('div');
  row.id = 'vrow-'+n;
  row.style = 'display:grid;grid-template-columns:1fr 2fr 30px;gap:10px;margin-bottom:10px;align-items:center;';
  row.innerHTML = '<input type="url" name="video_url_'+n+'" placeholder="https://youtu.be/..." value="'+(url||'')+'">'
    + '<input type="text" name="video_label_'+n+'" placeholder="Video title" value="'+(label||'')+'">'
    + '<button type="button" onclick="removeVideoRow('+n+')" style="background:#3a0a0a;color:#f87171;border:1px solid #7f1d1d;border-radius:4px;padding:5px 8px;cursor:pointer;font-size:.8rem;">✕</button>';
  document.getElementById('video-rows').appendChild(row);
}
function removeVideoRow(n){
  var el = document.getElementById('vrow-'+n);
  if(el) el.remove();
}
addVideoRow();
addVideoRow();
addVideoRow();
</script>"""


def _code_editor_html(existing_source="", existing_md=""):
    """Code showcase editor with source textarea + optional markdown attach tab."""
    return f"""
<div id="code-editor">
  <div class="fg">
    <label>Description (optional)</label>
    <input type="text" name="code_desc" placeholder="What does this code do?">
  </div>
  <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:14px;">
    <div class="fg" style="flex:1;min-width:180px;">
      <label>Source File Name (for tab label)</label>
      <input type="text" name="code_filename" placeholder="main.py">
    </div>
    <div class="fg" style="flex:1;min-width:180px;">
      <label>Markdown File Name (for tab label)</label>
      <input type="text" name="md_filename" placeholder="README.md">
    </div>
  </div>

  <!-- Tab headers -->
  <div style="display:flex;gap:0;border-bottom:2px solid var(--acc);">
    <button type="button" id="code-tab-src" onclick="switchCodeTab('src')"
      style="padding:8px 18px;background:var(--acc);color:#fff;border:none;font-weight:700;cursor:pointer;font-size:.85rem;">
      Source Code
    </button>
    <button type="button" id="code-tab-md" onclick="switchCodeTab('md')"
      style="padding:8px 18px;background:#1e1e1e;color:#aaa;border:none;font-weight:700;cursor:pointer;font-size:.85rem;">
      Markdown File
    </button>
  </div>

  <!-- Source pane -->
  <div id="code-pane-src">
    <textarea name="source_code_raw" id="source_code_raw"
      class="editor-area" style="min-height:380px;" spellcheck="false"
      placeholder="Paste or type your source code here...">{existing_source}</textarea>
    <div style="margin-top:8px;">
      <label>Or upload a code file:</label>
      <input type="file" id="codeFileInputInline"
             accept=".py,.js,.ts,.html,.htm,.css,.json,.xml,.sh,.bash,.txt,.md,.csv,.sql,.yaml,.yml,.ini,.cfg,.toml,.c,.cpp,.java,.rb,.go,.rs"
             style="background:#111;border:1px solid var(--border);border-radius:6px;padding:8px;color:#ccc;width:100%;margin-top:6px;">
      <button type="button" class="btn btn-grey btn-sm" style="margin-top:6px;" onclick="loadCodeFileInline()">Load File into Editor</button>
      <div id="code-load-status" style="font-size:.78rem;color:var(--muted);margin-top:4px;"></div>
    </div>
  </div>

  <!-- Markdown pane -->
  <div id="code-pane-md" style="display:none;">
    <textarea name="markdown_raw" id="markdown_raw"
      class="editor-area" style="min-height:380px;" spellcheck="false"
      placeholder="Paste Markdown content here, or attach a .md file below...">{existing_md}</textarea>
    <div style="margin-top:8px;">
      <label>Or upload a Markdown file:</label>
      <input type="file" id="mdFileInput" accept=".md,.txt,.markdown"
             style="background:#111;border:1px solid var(--border);border-radius:6px;padding:8px;color:#ccc;width:100%;margin-top:6px;">
      <button type="button" class="btn btn-grey btn-sm" style="margin-top:6px;" onclick="loadMdFile()">Load File into Editor</button>
      <div id="md-load-status" style="font-size:.78rem;color:var(--muted);margin-top:4px;"></div>
    </div>
  </div>
</div>
<script>
function switchCodeTab(which){{
  if(which==='src'){{
    document.getElementById('code-pane-src').style.display='block';
    document.getElementById('code-pane-md').style.display='none';
    document.getElementById('code-tab-src').style.background='var(--acc)';
    document.getElementById('code-tab-src').style.color='#fff';
    document.getElementById('code-tab-md').style.background='#1e1e1e';
    document.getElementById('code-tab-md').style.color='#aaa';
  }} else {{
    document.getElementById('code-pane-src').style.display='none';
    document.getElementById('code-pane-md').style.display='block';
    document.getElementById('code-tab-src').style.background='#1e1e1e';
    document.getElementById('code-tab-src').style.color='#aaa';
    document.getElementById('code-tab-md').style.background='var(--acc)';
    document.getElementById('code-tab-md').style.color='#fff';
  }}
}}
function loadCodeFileInline(){{
  var input = document.getElementById('codeFileInputInline');
  var status = document.getElementById('code-load-status');
  if(!input.files.length){{ status.textContent='Select a file first.'; return; }}
  var file = input.files[0];
  var fd = new FormData(); fd.append('code_file', file);
  fetch('/upload_code',{{method:'POST',body:fd}})
    .then(r=>r.json()).then(d=>{{
      if(d.ok){{
        // Strip the bej-code-block wrapper for the raw editor
        var raw = d.snippet.replace(/<div class="bej-code-block">[\\s\\S]*?<pre><code>\\n?/,'').replace(/\\n?<\\/code><\\/pre>\\n<\\/div>\\n?/,'');
        document.getElementById('source_code_raw').value = raw;
        status.textContent='✓ ' + d.filename + ' loaded.';
        status.style.color='#4ade80';
      }} else {{
        status.textContent='✗ ' + d.error;
        status.style.color='#f87171';
      }}
    }});
}}
function loadMdFile(){{
  var input = document.getElementById('mdFileInput');
  var status = document.getElementById('md-load-status');
  if(!input.files.length){{ status.textContent='Select a file first.'; return; }}
  var file = input.files[0];
  var fd = new FormData(); fd.append('md_file', file);
  fetch('/upload_markdown',{{method:'POST',body:fd}})
    .then(r=>r.json()).then(d=>{{
      if(d.ok){{
        document.getElementById('markdown_raw').value = d.content;
        status.textContent='✓ ' + d.filename + ' loaded.';
        status.style.color='#4ade80';
      }} else {{
        status.textContent='✗ ' + d.error;
        status.style.color='#f87171';
      }}
    }});
}}
</script>"""


# =============================================================================
# ROUTE — PAGE LIST
# =============================================================================

@app.route('/')
def r_list():
    pages = _get_pages()
    rows  = ""
    for p in pages:
        del_form = (
            f"<form method='POST' action='/delete/{p['page_uuid']}' style='display:inline;' "
            f"onsubmit=\"return confirm('Delete this page?')\">"
            f"<button class='btn btn-sm' style='background:#3a0a0a;color:#f87171;border:1px solid #7f1d1d;'>Delete</button>"
            f"</form>"
        )
        rows += (
            f"<tr>"
            f"<td><a href='/edit/{p['page_uuid']}' style='color:var(--fg);font-weight:600;'>{p['page_title']}</a></td>"
            f"<td><span class='badge b-cat'>{p.get('page_cat_name','—')}</span></td>"
            f"<td style='color:var(--muted);'>{p.get('page_created_at','')}</td>"
            f"<td style='color:var(--muted);'>{p.get('page_author_name','') or '—'}</td>"
            f"<td><a href='/edit/{p['page_uuid']}' class='btn btn-grey btn-sm'>Edit</a> {del_form}</td>"
            f"</tr>"
        )

    body = f"""
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;flex-wrap:wrap;gap:10px;">
      <div>
        <div style="font-size:1.4rem;font-weight:900;color:var(--acc);">{len(pages)}</div>
        <div style="font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;">Total Pages</div>
      </div>
      <a href="/new" class="btn btn-red">&#43; New Page</a>
    </div>
    <div class="card">
      <div class="card-hd"><h3>All Pages</h3></div>
      {"<div style='overflow-x:auto;'><table><thead><tr><th>Title</th><th>Category</th><th>Created</th><th>Author</th><th></th></tr></thead><tbody>" + rows + "</tbody></table></div>"
        if pages else "<p style='color:var(--muted);text-align:center;padding:30px 0;'>No pages yet. <a href='/new'>Create the first one.</a></p>"}
    </div>"""
    return _page("All Pages", "list", body)


# =============================================================================
# ROUTE — NEW PAGE  (template chooser)
# =============================================================================

def _get_assets():
    """Same fix as get_image_assets() in BEJSON_CMS_Shared.py (this file has
    its own separate copy of the same os.listdir(ASSETS_DIR) bug, not
    flagged by the original audit report but confirmed live the same way --
    a raw directory listing shows every file physically on disk whether or
    not it's a tracked, current MediaAsset, so deleted/orphaned files stay
    visible in this picker forever). Reads the real MediaAsset MFDB table,
    filtered to image MIME types. Returns a flat filename list, matching
    the old function's return shape, since both call sites render each
    entry directly as both the <option> value and label."""
    db.mount()
    assets = db.get_records("MediaAsset")
    assets.sort(key=lambda a: a.get('asset_uploaded_at') or '', reverse=True)
    return [a['asset_filename'] for a in assets if (a.get('asset_mime_type') or '').startswith('image/')]


def _topical_links_modal_html():
    return """
<!-- Topical Links Selection Modal -->
<div class="modal-bg" id="topicalLinksModal">
  <div class="modal" style="max-width:680px; width:92%; max-height:85vh; display:flex; flex-direction:column;">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; border-bottom:1px solid var(--border); padding-bottom:8px;">
      <h3 style="margin:0; font-size:1rem; color:var(--acc);">Select Topical Links (Media Library)</h3>
      <button type="button" class="btn btn-grey btn-sm" onclick="closeModal('topicalLinksModal')">&times;</button>
    </div>
    
    <p style="font-size:0.8rem; color:var(--muted); margin:0 0 10px 0;">
      Links selected here will be displayed in a responsive 2-column resource grid below your post content.
    </p>

    <div style="display:flex; gap:10px; margin-bottom:12px;">
      <input type="text" id="topical-links-filter" placeholder="Filter links by name or URL..." style="flex:1;" oninput="_filterTopicalLinks()">
      <button type="button" class="btn btn-primary btn-sm" onclick="_toggleTopicalQuickAdd()">+ New Link</button>
    </div>

    <!-- Quick Add Sub-panel -->
    <div id="topical-quick-add-panel" style="display:none; background:rgba(0,0,0,0.03); border:1px solid var(--border); border-radius:6px; padding:12px; margin-bottom:12px;">
      <h4 style="margin:0 0 8px 0; font-size:0.85rem; color:var(--acc);">Add New Link to Media Library</h4>
      <div style="display:grid; grid-template-columns:1fr 1fr 130px; gap:8px; margin-bottom:8px;">
        <input type="text" id="new-topical-name" placeholder="Title / Label (e.g. GitHub Repo)">
        <input type="url" id="new-topical-url" placeholder="https://...">
        <select id="new-topical-type">
          <option value="github">GitHub (💻)</option>
          <option value="video">Video (🎬)</option>
          <option value="demo">Demo (🚀)</option>
          <option value="doc">Doc (📄)</option>
          <option value="website">Website (🌐)</option>
          <option value="other">Other (🔗)</option>
        </select>
      </div>
      <div style="display:flex; justify-content:flex-end; gap:8px;">
        <button type="button" class="btn btn-grey btn-sm" onclick="_toggleTopicalQuickAdd()">Cancel</button>
        <button type="button" class="btn btn-red btn-sm" onclick="_submitTopicalQuickAdd()">Save &amp; Select</button>
      </div>
    </div>

    <!-- Links List -->
    <div id="topical-links-list" style="flex:1; overflow-y:auto; max-height:42vh; border:1px solid var(--border); border-radius:6px; padding:8px; display:flex; flex-direction:column; gap:6px;">
      <div style="text-align:center; padding:30px; color:var(--muted);">Loading links from Media Library...</div>
    </div>

    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px; border-top:1px solid var(--border); padding-top:10px;">
      <span style="font-size:0.8rem; color:var(--muted);"><span id="topical-modal-selected-count">0</span> link(s) selected</span>
      <div style="display:flex; gap:8px;">
        <button type="button" class="btn btn-grey btn-sm" onclick="closeModal('topicalLinksModal')">Cancel</button>
        <button type="button" class="btn btn-red btn-sm" onclick="_applyTopicalLinks()">Apply Selection</button>
      </div>
    </div>
  </div>
</div>

<script>
var _allTopicalLinks = [];
var _selectedTopicalLinkUuids = [];

function openTopicalLinksModal() {
  var rawVal = (document.getElementById('page_topical_links').value || '').trim();
  if (rawVal) {
    if (rawVal.startsWith('[') && rawVal.endsWith(']')) {
      try { _selectedTopicalLinkUuids = JSON.parse(rawVal); } catch(e) { _selectedTopicalLinkUuids = []; }
    } else {
      _selectedTopicalLinkUuids = rawVal.split(',').map(s=>s.trim()).filter(Boolean);
    }
  } else {
    _selectedTopicalLinkUuids = [];
  }
  openModal('topicalLinksModal');
  _loadTopicalLinksList();
}

function _loadTopicalLinksList() {
  var listEl = document.getElementById('topical-links-list');
  listEl.innerHTML = '<div style="text-align:center; padding:30px; color:var(--muted);">Loading links...</div>';
  fetch('/api/topical_links')
    .then(r => r.json())
    .then(data => {
      _allTopicalLinks = (data && data.links) || [];
      _renderTopicalLinksList();
    })
    .catch(err => {
      listEl.innerHTML = '<div style="text-align:center; padding:30px; color:red;">Failed to load links: ' + err + '</div>';
    });
}

function _renderTopicalLinksList() {
  var listEl = document.getElementById('topical-links-list');
  var filterTxt = (document.getElementById('topical-links-filter').value || '').toLowerCase().trim();
  var filtered = _allTopicalLinks.filter(l => {
    if (!filterTxt) return true;
    return (l.extmedia_name || '').toLowerCase().includes(filterTxt) ||
           (l.extmedia_url || '').toLowerCase().includes(filterTxt);
  });

  if (!filtered.length) {
    listEl.innerHTML = '<div style="text-align:center; padding:25px; color:var(--muted);">No links found. Click "+ New Link" to add one!</div>';
    _updateTopicalModalCount();
    return;
  }

  var iconMap = {
    'github': '💻',
    'video': '🎬',
    'youtube': '🎬',
    'demo': '🚀',
    'doc': '📄',
    'pdf': '📑',
    'website': '🌐',
    'image': '🖼️',
    'other': '🔗'
  };

  listEl.innerHTML = filtered.map(l => {
    var uuid = l.extmedia_uuid;
    var isChecked = _selectedTopicalLinkUuids.indexOf(uuid) !== -1;
    var type = (l.extmedia_type || 'other').toLowerCase();
    var icon = iconMap[type] || '🔗';
    return `
      <label style="display:flex; align-items:center; gap:10px; padding:8px 10px; border:1px solid var(--border); border-radius:4px; cursor:pointer; background: ${isChecked ? 'rgba(222,38,38,0.06)' : 'var(--bg)'};">
        <input type="checkbox" value="${uuid}" ${isChecked ? 'checked' : ''} onchange="_toggleTopicalItem('${uuid}', this.checked)" style="accent-color:#DE2626;">
        <span style="font-size:1.1rem;">${icon}</span>
        <div style="flex:1; min-width:0;">
          <div style="font-weight:600; font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${_escapeHtml(l.extmedia_name || 'Untitled')}</div>
          <div style="font-size:0.75rem; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${_escapeHtml(l.extmedia_url || '')}</div>
        </div>
        <span style="font-size:0.68rem; font-weight:700; text-transform:uppercase; color:#DE2626; padding:2px 6px; border-radius:3px; background:rgba(222,38,38,0.08);">${type}</span>
      </label>
    `;
  }).join('');
  _updateTopicalModalCount();
}

function _toggleTopicalItem(uuid, checked) {
  var idx = _selectedTopicalLinkUuids.indexOf(uuid);
  if (checked && idx === -1) {
    _selectedTopicalLinkUuids.push(uuid);
  } else if (!checked && idx !== -1) {
    _selectedTopicalLinkUuids.splice(idx, 1);
  }
  _updateTopicalModalCount();
  _renderTopicalLinksList();
}

function _updateTopicalModalCount() {
  var countEl = document.getElementById('topical-modal-selected-count');
  if (countEl) countEl.textContent = _selectedTopicalLinkUuids.length;
}

function _filterTopicalLinks() {
  _renderTopicalLinksList();
}

function _toggleTopicalQuickAdd() {
  var p = document.getElementById('topical-quick-add-panel');
  p.style.display = (p.style.display === 'none') ? 'block' : 'none';
}

function _submitTopicalQuickAdd() {
  var name = document.getElementById('new-topical-name').value.trim();
  var url = document.getElementById('new-topical-url').value.trim();
  var type = document.getElementById('new-topical-type').value.trim();
  if (!name || !url) {
    alert('Please provide both link name and URL.');
    return;
  }
  fetch('/api/topical_links/add', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({extmedia_name: name, extmedia_url: url, extmedia_type: type})
  })
  .then(r => r.json())
  .then(res => {
    if (res.ok && res.link) {
      _allTopicalLinks.unshift(res.link);
      _selectedTopicalLinkUuids.push(res.link.extmedia_uuid);
      document.getElementById('new-topical-name').value = '';
      document.getElementById('new-topical-url').value = '';
      _toggleTopicalQuickAdd();
      _renderTopicalLinksList();
    } else {
      alert('Error saving link: ' + (res.error || 'Unknown error'));
    }
  })
  .catch(err => alert('Failed to save link: ' + err));
}

function _applyTopicalLinks() {
  var hiddenInput = document.getElementById('page_topical_links');
  hiddenInput.value = _selectedTopicalLinkUuids.join(',');
  _refreshTopicalChips();
  closeModal('topicalLinksModal');
}

function _removeTopicalChip(uuid) {
  var hiddenInput = document.getElementById('page_topical_links');
  var current = (hiddenInput.value || '').split(',').map(s=>s.trim()).filter(Boolean);
  var filtered = current.filter(id => id !== uuid);
  hiddenInput.value = filtered.join(',');
  _refreshTopicalChips();
}

function _refreshTopicalChips() {
  var hiddenInput = document.getElementById('page_topical_links');
  if (!hiddenInput) return;
  var rawVal = (hiddenInput.value || '').trim();
  var ids = rawVal ? rawVal.split(',').map(s=>s.trim()).filter(Boolean) : [];
  var countEl = document.getElementById('topical-links-count');
  if (countEl) countEl.textContent = ids.length;
  var container = document.getElementById('topical-links-chips');
  if (!container) return;
  if (!ids.length) {
    container.innerHTML = '<span style="font-size:0.75rem; color:var(--muted); font-style:italic;">No topical links attached yet.</span>';
    return;
  }
  if (!_allTopicalLinks.length) {
    fetch('/api/topical_links').then(r=>r.json()).then(d=>{
      _allTopicalLinks = (d && d.links) || [];
      _renderChipsFromData(ids, container);
    });
  } else {
    _renderChipsFromData(ids, container);
  }
}

function _renderChipsFromData(ids, container) {
  var map = {};
  _allTopicalLinks.forEach(l => { map[l.extmedia_uuid] = l; });
  container.innerHTML = ids.map(id => {
    var l = map[id];
    var title = l ? l.extmedia_name : id;
    var type = l ? (l.extmedia_type || 'link') : 'link';
    return `
      <span style="display:inline-flex; align-items:center; gap:6px; background:var(--card); border:1px solid var(--border); padding:3px 10px; border-radius:14px; font-size:0.8rem; font-weight:600;">
        <span style="color:#DE2626; font-size:0.7rem; text-transform:uppercase;">${type}</span>
        <span>${_escapeHtml(title)}</span>
        <button type="button" onclick="_removeTopicalChip('${id}')" style="background:none; border:none; cursor:pointer; font-weight:bold; color:var(--muted); padding:0 2px;">&times;</button>
      </span>
    `;
  }).join('');
}

function _escapeHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

document.addEventListener('DOMContentLoaded', function(){
  _refreshTopicalChips();
});
</script>
"""


@app.route('/new')
def r_new():
    cats = _get_categories()
    authors = _get_authors()
    assets = _get_assets()
    diagram_assets = _get_diagram_assets()

    tpl_cards = ""
    for key, tpl in TEMPLATES.items():
        tpl_cards += (
            f"<div class='tpl-card' id='tpl-{key}' onclick=\"selectTemplate('{key}')\">"
            f"<div class='tpl-icon'>{tpl['icon']}</div>"
            f"<div class='tpl-label'>{tpl['label']}</div>"
            f"<div class='tpl-desc'>{tpl['desc']}</div>"
            f"</div>"
        )

    # Build JSON map of template HTML for JS injection (non-dynamic templates only)
    _dynamic_tpls = {'image_gallery', 'multi_youtube', 'youtube_video', 'code', 'multi_file_code'}
    tpl_json = json.dumps({k: v['html'] for k, v in TEMPLATES.items() if k not in _dynamic_tpls})

    cat_opts = "".join(
        f"<option value='{c['cat_name']}'>{c['cat_name']}</option>"
        for c in cats
    )

    author_opts = "<option value=''>-- No author --</option>" + "".join(
        f"<option value='{a['author_display_name']}'>{a['author_display_name']}</option>"
        for a in authors
    )

    asset_opts = "".join(
        f"<option value='{a}'>{a}</option>"
        for a in assets
    )

    diagram_opts = "".join(
        f"<option value='{_html_mod.escape(d.get('asset_filename',''))}'>📊 {_html_mod.escape(d.get('asset_original_name') or d.get('asset_filename',''))}</option>"
        for d in diagram_assets
    )

    gallery_editor_html  = _gallery_editor_html()
    youtube_editor_html  = _youtube_editor_html()
    multivideo_editor_html = _multivideo_editor_html()
    code_editor_html     = _code_editor_html()
    multi_code_editor_html = _multi_code_editor_html()

    body = f"""
    <form method="POST" action="/save" id="pageForm" enctype="multipart/form-data">
      <input type="hidden" name="action"    value="create">
      <input type="hidden" name="page_uuid" value="{uuid.uuid4()}">
      <input type="hidden" name="template_key" id="template_key" value="blank">

      <!-- Template chooser -->
      <div class="card">
        <div class="card-hd"><h3>1. Choose a Template</h3></div>
        <div class="tpl-grid">{tpl_cards}</div>
      </div>

      <!-- Page meta -->
      <div class="card">
        <div class="card-hd"><h3>2. Page Details</h3></div>
        <div class="grid3">
          <div class="fg" style="grid-column:1/3;">
            <label>Page Title *</label>
            <input type="text" name="page_title" id="page_title" required placeholder="My Awesome Page">
          </div>
          <div class="fg">
            <label>Category</label>
            <select name="category">{cat_opts}</select>
          </div>
        </div>
        <div class="grid3">
          <div class="fg">
            <label>Author (optional)</label>
            <select name="author">{author_opts}</select>
          </div>
          <div class="fg">
            <label>Featured Image</label>
            <select name="featured_img">
              <option value="">-- No image --</option>
              {asset_opts}
            </select>
          </div>
          <div class="fg">
            <label>Header Diagram (Above Content)</label>
            <select name="featured_diagram" id="featured_diagram">
              <option value="">-- No Header Diagram --</option>
              {diagram_opts}
            </select>
          </div>
        </div>
        <div class="fg" style="margin-top:14px; padding-top:12px; border-top:1px solid var(--border);">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <label style="margin:0; font-weight:600;">Topical Links (Below Post)</label>
            <button type="button" class="btn btn-secondary btn-sm" onclick="openTopicalLinksModal()">
              🔗 Manage Topical Links (<span id="topical-links-count">0</span>)
            </button>
          </div>
          <input type="hidden" name="page_topical_links" id="page_topical_links" value="">
          <div id="topical-links-chips" style="display:flex; flex-wrap:wrap; gap:8px; margin-top:8px;"></div>
        </div>
      </div>

      <!-- Content editor — dynamic based on template type -->
      <div class="card">
        <div class="card-hd"><h3>3. Page Content</h3></div>

        <!-- Standard HTML editor (default / most templates) -->
        <div id="editor-standard">
          {_editor_html("html_body", "", include_modals=True)}
        </div>

        <!-- Gallery dynamic editor -->
        <div id="editor-gallery" style="display:none;">
          {gallery_editor_html}
        </div>

        <!-- YouTube dynamic editor -->
        <div id="editor-youtube" style="display:none;">
          {youtube_editor_html}
        </div>

        <!-- Multi-video dynamic editor -->
        <div id="editor-multivideo" style="display:none;">
          {multivideo_editor_html}
        </div>

        <!-- Code showcase dynamic editor -->
        <div id="editor-code" style="display:none;">
          {code_editor_html}
        </div>

        <!-- Multi-file Code dynamic editor -->
        <div id="editor-multi-code" style="display:none;">
          {multi_code_editor_html}
        </div>
      </div>

      <div class="btn-row">
        <button type="submit" class="btn btn-red">&#10003; Save &amp; Create Page</button>
        <a href="/" class="btn btn-grey">Cancel</a>
      </div>
    </form>

    <script>
    const TEMPLATES = {tpl_json};
    const DYNAMIC_EDITORS = {{
      'image_gallery':  'gallery',
      'youtube_video':  'youtube',
      'multi_youtube':  'multivideo',
      'code':           'code',
      'multi_file_code': 'multi-code'
    }};

    function selectTemplate(key) {{
      // Visual selection
      document.querySelectorAll('.tpl-card').forEach(c => c.classList.remove('selected'));
      document.getElementById('tpl-' + key).classList.add('selected');
      document.getElementById('template_key').value = key;

      // Switch editor panel
      var dynKey = DYNAMIC_EDITORS[key];
      ['standard','gallery','youtube','multivideo','code','multi-code'].forEach(function(n){{
        var el = document.getElementById('editor-'+n);
        if(el) el.style.display = 'none';
      }});
      if(dynKey){{
        var el = document.getElementById('editor-'+dynKey);
        if(el) el.style.display = 'block';
      }} else {{
        document.getElementById('editor-standard').style.display = 'block';
        var ta = document.getElementById('html_body');
        ta.value = TEMPLATES[key] || '';
      }}
    }}

    // Auto-select blank on load
    selectTemplate('blank');
    </script>
    {_topical_links_modal_html()}
    """

    return _page("New Page", "new", body)


# =============================================================================
# ROUTE — EDIT PAGE
# =============================================================================

@app.route('/edit/<page_uuid>')
def r_edit(page_uuid):
    pages = _get_pages()
    page  = next((p for p in pages if p['page_uuid'] == page_uuid), None)
    if not page:
        flash('Page not found.', 'error')
        return redirect('/')

    cats    = _get_categories()
    authors = _get_authors()
    assets  = _get_assets()
    diagram_assets = _get_diagram_assets()
    content = _get_page_body(page_uuid)
    safe_c  = _html_mod.escape(content)
    tpl_key = page.get('page_template_key', 'blank')

    cat_opts = "".join(
        f"<option value='{c['cat_name']}' {'selected' if c['cat_name'] == page.get('page_cat_name') else ''}>{c['cat_name']}</option>"
        for c in cats
    )

    author_opts = "<option value=''>-- No author --</option>" + "".join(
        f"<option value='{a['author_display_name']}' {'selected' if a['author_display_name'] == page.get('page_author_name') else ''}>{a['author_display_name']}</option>"
        for a in authors
    )

    asset_opts = "".join(
        f"<option value='{a}' {'selected' if a == page.get('page_featured_img') else ''}>{a}</option>"
        for a in assets
    )

    diagram_opts = "".join(
        f"<option value='{_html_mod.escape(d.get('asset_filename',''))}' {'selected' if d.get('asset_filename') == page.get('page_featured_diagram') else ''}>📊 {_html_mod.escape(d.get('asset_original_name') or d.get('asset_filename',''))}</option>"
        for d in diagram_assets
    )

    # Build JSON map of template HTML for JS injection (non-dynamic templates only)
    _dynamic_tpls = {'image_gallery', 'multi_youtube', 'youtube_video', 'code', 'multi_file_code'}
    tpl_json = json.dumps({k: v['html'] for k, v in TEMPLATES.items() if k not in _dynamic_tpls})

    gallery_editor_html  = _gallery_editor_html()
    youtube_editor_html  = _youtube_editor_html()
    multivideo_editor_html = _multivideo_editor_html()
    code_editor_html     = _code_editor_html()
    multi_code_editor_html = _multi_code_editor_html()

    body = f"""
    <form method="POST" action="/save" id="pageForm">
      <input type="hidden" name="action"    value="update">
      <input type="hidden" name="page_uuid" value="{page_uuid}">
      <input type="hidden" name="template_key" id="template_key" value="{tpl_key}">

      <!-- Page meta -->
      <div class="card">
        <div class="card-hd"><h3>Page Details</h3></div>
        <div class="grid3">
          <div class="fg" style="grid-column:1/3;">
            <label>Page Title *</label>
            <input type="text" name="page_title" id="page_title" required value="{_html_mod.escape(page.get('page_title',''))}">
          </div>
          <div class="fg">
            <label>Category</label>
            <select name="category">{cat_opts}</select>
          </div>
        </div>
        <div class="grid3">
          <div class="fg">
            <label>Author</label>
            <select name="author">{author_opts}</select>
          </div>
          <div class="fg">
            <label>Featured Image</label>
            <select name="featured_img">
              <option value="">-- No image --</option>
              {asset_opts}
            </select>
          </div>
          <div class="fg">
            <label>Header Diagram (Above Content)</label>
            <select name="featured_diagram" id="featured_diagram">
              <option value="">-- No Header Diagram --</option>
              {diagram_opts}
            </select>
          </div>
        </div>
        <div class="fg" style="margin-top:14px; padding-top:12px; border-top:1px solid var(--border);">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <label style="margin:0; font-weight:600;">Topical Links (Below Post)</label>
            <button type="button" class="btn btn-secondary btn-sm" onclick="openTopicalLinksModal()">
              🔗 Manage Topical Links (<span id="topical-links-count">0</span>)
            </button>
          </div>
          <input type="hidden" name="page_topical_links" id="page_topical_links" value="{_html_mod.escape(page.get('page_topical_links') or '')}">
          <div id="topical-links-chips" style="display:flex; flex-wrap:wrap; gap:8px; margin-top:8px;"></div>
        </div>
        <p style="font-size:.75rem;color:var(--muted);margin-top:6px;">
          Created: {page.get('page_created_at','—')} &nbsp;|&nbsp; UUID: <code style="color:#666;">{page_uuid}</code>
        </p>
      </div>

      <!-- Content editor — dynamic based on template type -->
      <div class="card">
        <div class="card-hd"><h3>Page Content</h3></div>

        <!-- Standard HTML editor (default / most templates) -->
        <div id="editor-standard">
          {_editor_html("html_body", safe_c, include_modals=True)}
        </div>

        <!-- Gallery dynamic editor -->
        <div id="editor-gallery" style="display:none;">
          {gallery_editor_html}
        </div>

        <!-- YouTube dynamic editor -->
        <div id="editor-youtube" style="display:none;">
          {youtube_editor_html}
        </div>

        <!-- Multi-video dynamic editor -->
        <div id="editor-multivideo" style="display:none;">
          {multivideo_editor_html}
        </div>

        <!-- Code showcase dynamic editor -->
        <div id="editor-code" style="display:none;">
          {code_editor_html}
        </div>

        <!-- Multi-file Code dynamic editor -->
        <div id="editor-multi-code" style="display:none;">
          {multi_code_editor_html}
        </div>
      </div>

      <div class="btn-row">
        <button type="submit" class="btn btn-red">&#10003; Save Changes</button>
        <a href="/" class="btn btn-grey">Cancel</a>
        <form method="POST" action="/delete/{page_uuid}" style="display:inline;"
              onsubmit="return confirm('Delete this page permanently?')">
          <button class="btn btn-sm" style="background:#3a0a0a;color:#f87171;border:1px solid #7f1d1d;">&#128465; Delete Page</button>
        </form>
      </div>
    </form>

    <script>
    const TEMPLATES = {tpl_json};
    const DYNAMIC_EDITORS = {{
      'image_gallery':  'gallery',
      'youtube_video':  'youtube',
      'multi_youtube':  'multivideo',
      'code':           'code',
      'multi_file_code': 'multi-code'
    }};

    function selectTemplate(key) {{
      // Update hidden input
      document.getElementById('template_key').value = key;

      // Switch editor panel
      var dynKey = DYNAMIC_EDITORS[key];
      ['standard','gallery','youtube','multivideo','code','multi-code'].forEach(function(n){{
        var el = document.getElementById('editor-'+n);
        if(el) el.style.display = 'none';
      }});
      
      if(dynKey){{
        var el = document.getElementById('editor-'+dynKey);
        if(el) el.style.display = 'block';
      }} else {{
        document.getElementById('editor-standard').style.display = 'block';
      }}
    }}

    // Auto-select based on record on load
    window.addEventListener('load', function() {{
        selectTemplate('{tpl_key}');
    }});
    </script>
    {_topical_links_modal_html()}
    """

    return _page(
        f"Edit — {page.get('page_title','...')}",
        "list",
        body,
        extra_buttons=f"<a href='/' class='btn btn-grey btn-sm'>&#8592; All Pages</a>"
    )


# =============================================================================
# ROUTE — SAVE  (create or update)
# =============================================================================

@app.route('/save', methods=['POST'])
def r_save():
    if not os.path.exists(MANIFEST_PATH):
        flash('Master DB not found. Open the CMS first to initialise the database.', 'error')
        return redirect('/')

    action       = request.form.get('action', 'create')
    page_uuid    = request.form.get('page_uuid', '').strip()
    title        = request.form.get('page_title', '').strip()
    category     = request.form.get('category', 'Uncategorized')
    author       = request.form.get('author', '').strip()
    featured_img = request.form.get('featured_img', '').strip()
    featured_diagram = request.form.get('featured_diagram', '').strip()
    tpl_type      = request.form.get('template_key', 'blank')
    topical_links = request.form.get('page_topical_links', '').strip()

    # --- Determine final html_body based on editor mode ---
    if tpl_type == 'image_gallery':
        body_html = _build_gallery_html(request.form)
    elif tpl_type == 'youtube_video':
        body_html = _build_youtube_html(request.form)
    elif tpl_type == 'multi_youtube':
        body_html = _build_multivideo_html(request.form)
    elif tpl_type == 'code':
        body_html = _build_code_html(request.form)
    elif tpl_type == 'multi_file_code':
        body_html = _build_multi_code_html(request.form)
    else:
        body_html = request.form.get('html_body', '')

    if not title:
        flash('Page title is required.', 'error')
        return redirect(request.referrer or '/')

    if not page_uuid:
        page_uuid = str(uuid.uuid4())

    try:
        _write_page_record(
            page_uuid     = page_uuid,
            title         = title,
            category      = category,
            author        = author,
            body_html     = body_html,
            is_new        = (action == 'create'),
            featured_img  = featured_img,
            template_key  = tpl_type,
            topical_links = topical_links,
            featured_diagram = featured_diagram,
        )
        verb = "created" if action == 'create' else "updated"
        flash(f'✅ Page "{title}" {verb} successfully.', 'success')
    except Exception as e:
        flash(f'Error saving page: {e}', 'error')
        return redirect(request.referrer or '/')

    return redirect(f'/edit/{page_uuid}')


# =============================================================================
# ROUTE — DELETE
# =============================================================================

@app.route('/delete/<page_uuid>', methods=['POST'])
def r_delete(page_uuid):
    if not os.path.exists(MANIFEST_PATH):
        flash('Master DB not found.', 'error')
        return redirect('/')

    # Read title before deleting for flash message
    db.mount()
    pages = db.get_records("PageRecord")
    page  = next((p for p in pages if p['page_uuid'] == page_uuid), None)
    title = page['page_title'] if page else page_uuid
    db.delete_record("PageRecord", "page_uuid", page_uuid)
    

    # Remove content file
    pfile = os.path.join(PAGES_DB_DIR, f"{page_uuid}.json")
    if os.path.exists(pfile):
        os.remove(pfile)

    flash(f'Page "{title}" deleted.', 'success')
    return redirect('/')


# =============================================================================
# ROUTE — CODE FILE UPLOAD (AJAX)
# Returns escaped file content as JSON for the editor to insert
# =============================================================================

@app.route('/upload_code', methods=['POST'])
def r_upload_code():
    f = request.files.get('code_file')
    if not f or not f.filename:
        return jsonify({'ok': False, 'error': 'No file received'})
    fname = secure_filename(f.filename)
    ext   = os.path.splitext(fname)[1].lower()
    # Accept text-like files
    allowed = {'.py','.js','.ts','.html','.htm','.css','.json','.xml','.sh',
               '.bash','.txt','.md','.csv','.sql','.yaml','.yml','.ini',
               '.cfg','.toml','.c','.cpp','.java','.rb','.go','.rs'}
    if ext not in allowed:
        return jsonify({'ok': False, 'error': f'File type {ext} not supported. Use: {", ".join(sorted(allowed))}'})
    try:
        raw = f.read().decode('utf-8', errors='replace')
        # Escape for HTML embedding
        escaped = _html_mod.escape(raw)
        snippet = (
            f'\n<div class="bej-code-block">\n'
            f'<pre><code>\n{escaped}\n</code></pre>\n'
            f'</div>\n'
        )
        return jsonify({'ok': True, 'snippet': snippet, 'filename': fname})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})


# =============================================================================
# ROUTE — MARKDOWN FILE UPLOAD (AJAX)
# Returns raw markdown content for the editor to store
# =============================================================================

@app.route('/upload_markdown', methods=['POST'])
def r_upload_markdown():
    f = request.files.get('md_file')
    if not f or not f.filename:
        return jsonify({'ok': False, 'error': 'No file received'})
    fname = secure_filename(f.filename)
    ext   = os.path.splitext(fname)[1].lower()
    if ext not in {'.md', '.txt', '.markdown'}:
        return jsonify({'ok': False, 'error': 'Only .md / .markdown / .txt files accepted'})
    try:
        raw = f.read().decode('utf-8', errors='replace')
        return jsonify({'ok': True, 'content': raw, 'filename': fname})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})


# =============================================================================
# ROUTE — LIST ASSETS (AJAX)
# Returns list of image files in the assets directory
# =============================================================================

@app.route('/list_assets')
def r_list_assets():
    img_exts = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.avif'}
    if not os.path.exists(ASSETS_DIR):
        return jsonify({'ok': True, 'files': []})
    try:
        files = [
            f for f in os.listdir(ASSETS_DIR)
            if os.path.splitext(f)[1].lower() in img_exts
        ]
        files.sort()
        return jsonify({'ok': True, 'files': files})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})


# =============================================================================
# ROUTE — LIST PDF-EMBEDDABLE MEDIA (AJAX)
# Combined list for the Insert PDF modal: uploaded MediaAsset rows whose
# filename ends in .pdf, plus ExternalMedia rows tagged extmedia_type == 'pdf'.
# Each item carries its own `src` — already the correct value to drop into
# the <object data="..."> tag (relative "../../../assets/<file>" for an
# uploaded asset, the raw absolute URL for an external link) — so the
# frontend never has to guess path conventions.
# =============================================================================

@app.route('/list_pdf_media')
def r_list_pdf_media():
    db.mount()
    items = []
    try:
        for a in db.get_records("MediaAsset"):
            fname = a.get("asset_filename") or ""
            if fname.lower().endswith(".pdf"):
                items.append({
                    "kind": "asset",
                    "label": a.get("asset_original_name") or fname,
                    "src": f"../../../assets/{fname}",
                })
    except Exception:
        pass

    try:
        for ext in db.get_records("ExternalMedia"):
            if (ext.get("extmedia_type") or "").lower() == "pdf":
                url = ext.get("extmedia_url") or ""
                if url:
                    items.append({
                        "kind": "external",
                        "label": ext.get("extmedia_name") or url,
                        "src": url,
                    })
    except Exception:
        pass

    items.sort(key=lambda i: i["label"].lower())
    return jsonify({"ok": True, "items": items})


@app.route('/list_diagram_media')
def r_list_diagram_media():
    diag_records = _get_diagram_assets()
    items = [
        {
            "filename": d.get("asset_filename") or "",
            "label": d.get("asset_original_name") or d.get("asset_filename") or "",
        }
        for d in diag_records
        if d.get("asset_filename")
    ]
    return jsonify({"ok": True, "items": items})


@app.route('/render_diagram_inline/<path:filename>')
def r_render_diagram_inline(filename):
    safe_fname = secure_filename(filename)
    diag_path = os.path.join(ASSETS_DIR, safe_fname)
    if not os.path.isfile(diag_path):
        return jsonify({"ok": False, "error": "Diagram file not found."}), 404
    val_report = cms_diagrams_validate_file(diag_path)
    if not val_report.get("diagram"):
        return jsonify({
            "ok": False,
            "error": "; ".join(val_report.get("errors") or ["Invalid diagram schema."]),
        }), 400
    inline_html = cms_diagrams_render_inline_from_file(diag_path)
    return jsonify({"ok": True, "inline_html": inline_html, "validation": val_report})


# =============================================================================
# ROUTE — LIST SAVED VIDEO LINKS (AJAX)
# Feeds the "From Saved Links" tab of the Insert YouTube modal: ExternalMedia
# rows tagged extmedia_type == 'video'. YouTube videos are never uploaded
# files (unlike PDFs/images), so this only ever draws from saved external
# links -- there's no MediaAsset side to this one.
# =============================================================================
@app.route('/list_video_media')
def r_list_video_media():
    db.mount()
    items = []
    try:
        for ext in db.get_records("ExternalMedia"):
            if (ext.get("extmedia_type") or "").lower() == "video":
                url = ext.get("extmedia_url") or ""
                if url:
                    items.append({
                        "label": ext.get("extmedia_name") or url,
                        "url": url,
                    })
    except Exception:
        pass

    items.sort(key=lambda i: i["label"].lower())
    return jsonify({"ok": True, "items": items})


# =============================================================================
# ROUTE — TOPICAL LINKS API (AJAX)
# =============================================================================

@app.route('/api/topical_links', methods=['GET'])
def api_topical_links():
    db.mount()
    records = db.get_records("ExternalMedia")
    records.sort(key=lambda r: r.get('extmedia_created_at') or '', reverse=True)
    return jsonify({"ok": True, "links": records})


@app.route('/api/topical_links/add', methods=['POST'])
def api_topical_links_add():
    db.mount()
    data = request.get_json(silent=True) or request.form
    media_name = (data.get('extmedia_name') or '').strip()
    media_url = (data.get('extmedia_url') or '').strip()
    media_type = (data.get('extmedia_type') or 'other').strip().lower()
    if not media_name or not media_url:
        return jsonify({"ok": False, "error": "Name and URL are required."}), 400

    new_uuid = str(uuid.uuid4())
    db.add_record("ExternalMedia", {
        "extmedia_uuid": new_uuid,
        "extmedia_name": media_name,
        "extmedia_type": media_type,
        "extmedia_url": media_url,
        "extmedia_created_at": datetime.utcnow().isoformat(),
    })
    return jsonify({
        "ok": True,
        "link": {
            "extmedia_uuid": new_uuid,
            "extmedia_name": media_name,
            "extmedia_type": media_type,
            "extmedia_url": media_url
        }
    })


# =============================================================================
# DYNAMIC EDITOR HTML BUILDERS
# Convert form data from dynamic editors into publishable HTML
# =============================================================================

def _build_gallery_html(form):
    """Build gallery HTML from gallery_file_* and gallery_caption_* form fields."""
    intro = form.get('gallery_intro', '').strip()
    items_html = ""
    for i in range(1, 21): # Support up to 20 images
        fname   = form.get(f'gallery_file_{i}', '').strip()
        caption = form.get(f'gallery_caption_{i}', '').strip()
        if not fname:
            continue
        cap_html = f'<figcaption style="font-size:.85rem;color:var(--accent-color);font-weight:700;padding:10px 0;text-align:center;background:rgba(222,38,38,0.05);">{_html_mod.escape(caption)}</figcaption>' if caption else ''
        items_html += f"""
  <figure class="bej-gallery-item" style="margin:0;cursor:zoom-in;border:1px solid var(--border-color);border-radius:4px;overflow:hidden;transition:transform 0.3s ease;background:var(--bg-card);">
    <img src="../../../assets/{_html_mod.escape(fname)}"
         alt="{_html_mod.escape(caption or fname)}"
         style="width:100%;height:220px;object-fit:cover;display:block;">
    {cap_html}
  </figure>"""

    if not items_html:
        return '<p>No images selected.</p>'

    intro_html = f'<div style="margin-bottom:30px;font-size:1.1rem;line-height:1.6;border-left:4px solid var(--accent-color);padding-left:20px;">{_html_mod.escape(intro)}</div>\n\n' if intro else ''
    return f"""{intro_html}
<div class="section-divider" style="margin-bottom:30px;"><h2 class="section-label">Gallery</h2><div class="label-line"></div></div>
<div class="bej-gallery" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:30px;margin:30px 0;">{items_html}
</div>
<p style="font-size:.8rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:1px;text-align:center;">&mdash; Click any image to expand &mdash;</p>
<style>.bej-gallery-item:hover {{ transform: translateY(-5px); border-color: var(--accent-color); box-shadow: var(--shadow-hover); }}</style>"""


def _build_youtube_html(form):
    """Build single YouTube embed HTML."""
    url     = form.get('yt_url', '').strip()
    caption = form.get('yt_caption', '').strip()
    
    if not url:
        return '<p>No video selected.</p>'
        
    # Extract ID
    vid_id = url
    if 'v=' in url:
        vid_id = url.split('v=')[1].split('&')[0]
    elif 'youtu.be/' in url:
        vid_id = url.split('youtu.be/')[1].split('?')[0]
    elif '/embed/' in url:
        vid_id = url.split('/embed/')[1].split('?')[0]

    cap_html = f'<p style="font-size:.9rem;color:var(--text-muted);margin-top:15px;text-align:center;font-style:italic;">{_html_mod.escape(caption)}</p>' if caption else ''
    
    return f"""
<div class="bej-video-wrap" style="max-width:800px;margin:40px auto;">
  <div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;border-radius:8px;border:1px solid var(--border-color);background:#000;">
    <iframe src="https://www.youtube.com/embed/{vid_id}" 
            frameborder="0" 
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
            allowfullscreen
            style="position:absolute;top:0;left:0;width:100%;height:100%;"></iframe>
  </div>
  {cap_html}
</div>
"""


def _build_multivideo_html(form):
    """Build multi-video HTML from video_url_* and video_label_* form fields."""
    intro = form.get('video_intro', '').strip()
    videos_html = ""
    for i in range(1, 21):
        raw_url = form.get(f'video_url_{i}', '').strip()
        label   = form.get(f'video_label_{i}', '').strip() or f'Video {i}'
        if not raw_url:
            continue
        # Extract video ID
        vid = re.search(r'(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})', raw_url)
        vid_id = vid.group(1) if vid else (raw_url if re.match(r'^[A-Za-z0-9_-]{11}$', raw_url) else None)
        if not vid_id:
            continue
        videos_html += f"""
  <div class="bej-video-item">
    <div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;border-radius:4px;">
      <iframe src="https://www.youtube.com/embed/{vid_id}"
              title="{_html_mod.escape(label)}"
              frameborder="0"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowfullscreen
              style="position:absolute;top:0;left:0;width:100%;height:100%;"></iframe>
    </div>
    <h3 style="margin-top:14px;font-size:1.05rem;">{_html_mod.escape(label)}</h3>
  </div>"""

    if not videos_html:
        return '<p>No valid YouTube URLs provided.</p>'

    intro_html = f'<p>{_html_mod.escape(intro)}</p>\n\n' if intro else ''
    return f"""{intro_html}<div class="bej-video-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:32px;margin:30px 0;">{videos_html}
</div>"""


def _build_code_html(form):
    """Build code showcase HTML from source_code_raw and markdown_raw form fields."""
    source   = form.get('source_code_raw', '').strip()
    md_raw   = form.get('markdown_raw', '').strip()
    desc     = form.get('code_desc', '').strip()
    filename = form.get('code_filename', '').strip() or 'source'
    md_fname = form.get('md_filename', '').strip() or 'README.md'

    desc_html = f'<p>{_html_mod.escape(desc)}</p>\n\n' if desc else ''
    src_escaped = _html_mod.escape(source) if source else '# Paste your source code here'

    # Build tab structure if markdown is present
    if md_raw:
        md_escaped = _html_mod.escape(md_raw)
        return f"""{desc_html}<div class="bej-code-tabs" style="margin:24px 0;">
  <div style="display:flex;gap:0;border-bottom:2px solid #DE2626;margin-bottom:0;">
    <button onclick="bejTab(this,'bej-src')" class="bej-tab-btn" style="padding:8px 18px;background:#DE2626;color:#fff;border:none;font-weight:700;cursor:pointer;font-size:.85rem;">{_html_mod.escape(filename)}</button>
    <button onclick="bejTab(this,'bej-md')" class="bej-tab-btn" style="padding:8px 18px;background:#1e1e1e;color:#aaa;border:none;font-weight:700;cursor:pointer;font-size:.85rem;">{_html_mod.escape(md_fname)}</button>
  </div>
  <div id="bej-src" class="bej-tab-pane">
    <div class="bej-code-block"><pre><code>{src_escaped}</code></pre></div>
  </div>
  <div id="bej-md" class="bej-tab-pane" style="display:none;">
    <pre style="background:var(--code-bg);color:var(--code-text);padding:20px;overflow-x:auto;font-size:.88rem;white-space:pre-wrap;">{md_escaped}</pre>
  </div>
</div>
<script>
function bejTab(btn,paneid){{
  document.querySelectorAll('.bej-tab-btn').forEach(function(b){{b.style.background='#1e1e1e';b.style.color='#aaa';}});
  document.querySelectorAll('.bej-tab-pane').forEach(function(p){{p.style.display='none';}});
  btn.style.background='#DE2626';btn.style.color='#fff';
  document.getElementById(paneid).style.display='block';
}}
</script>"""
    else:
        return f"""{desc_html}<div class="bej-code-block"><pre><code>{src_escaped}</code></pre></div>"""


# =============================================================================
# EDITOR HTML COMPONENT
# Renders the toolbar + textarea + modals.  Reused by both /new and /edit.
# =============================================================================

def _build_multi_code_html(form):
    """Build multi-file code showcase HTML with tabs and optional ZIP download."""
    intro = form.get('code_intro', '').strip()
    include_zip = form.get('include_zip') == 'true'
    
    files = {}
    # Extract files from form (cf_name_N, cf_content_N)
    # We don't know the exact count but we can iterate through the form keys
    for key in form.keys():
        if key.startswith('cf_name_'):
            idx = key.split('_')[-1]
            fname = form.get(f'cf_name_{idx}', '').strip()
            content = form.get(f'cf_content_{idx}', '').strip()
            if fname:
                files[fname] = content

    if not files:
        return '<p>No code files provided.</p>'

    # 1. Generate ZIP if requested
    zip_link_html = ""
    if include_zip:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_name = f"project_{timestamp}.zip"
        zip_path = os.path.join(ASSETS_DIR, zip_name)
        try:
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for fname, content in files.items():
                    zf.writestr(fname, content)
            zip_link_html = f"""
<div style="margin:20px 0;padding:15px;background:#f8f8f8;border:1px solid #e5e5e5;border-radius:6px;display:flex;align-items:center;justify-content:space-between;">
  <div>
    <strong style="display:block;font-size:1.1rem;">Project Source Bundle</strong>
    <span style="font-size:.85rem;color:#666;">Full project files in a single archive.</span>
  </div>
  <a href="../../../assets/{zip_name}" download class="btn" style="background:#24292e;color:#fff;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;">⬇ Download ZIP</a>
</div>"""
        except Exception as e:
            zip_link_html = f"<p style='color:#DE2626;'>Error generating ZIP: {e}</p>"

    # 2. Build Tabbed Interface
    tabs_html = ""
    panes_html = ""
    for i, (fname, content) in enumerate(files.items()):
        pane_id = f"mc-pane-{i}"
        active_btn = "background:#DE2626;color:#fff;" if i == 0 else "background:#1e1e1e;color:#aaa;"
        active_display = "block" if i == 0 else "none"
        
        tabs_html += f'<button type="button" onclick="mcTab(this,\'{pane_id}\')" class="mc-tab-btn" style="padding:8px 18px;{active_btn}border:none;font-weight:700;cursor:pointer;font-size:.85rem;white-space:nowrap;">{_html_mod.escape(fname)}</button>'
        panes_html += f'<div id="{pane_id}" class="mc-tab-pane" style="display:{active_display};"><div class="bej-code-block"><pre><code>{_html_mod.escape(content)}</code></pre></div></div>'

    intro_html = f'<p>{_html_mod.escape(intro)}</p>\n\n' if intro else ''
    
    return f"""{intro_html}
<div class="mc-code-viewer" style="margin:24px 0;">
  <div style="display:flex;gap:0;border-bottom:2px solid #DE2626;overflow-x:auto;scrollbar-width:thin;">
    {tabs_html}
  </div>
  <div style="border:1px solid #2a2a2a;border-top:none;">
    {panes_html}
  </div>
</div>
{zip_link_html}
<script>
function mcTab(btn,paneid){{
  var viewer = btn.closest('.mc-code-viewer');
  viewer.querySelectorAll('.mc-tab-btn').forEach(function(b){{b.style.background='#1e1e1e';b.style.color='#aaa';}});
  viewer.querySelectorAll('.mc-tab-pane').forEach(function(p){{p.style.display='none';}});
  btn.style.background='#DE2626';btn.style.color='#fff';
  document.getElementById(paneid).style.display='block';
}}
</script>"""


def _editor_html(field_name, current_value, include_modals=True):
    """Return the full editor widget HTML string."""

    toolbar = """
    <div class="editor-toolbar">
      <button type="button" class="tb-btn" onclick="ins('<h2>','</h2>')">H2</button>
      <button type="button" class="tb-btn" onclick="ins('<h3>','</h3>')">H3</button>
      <button type="button" class="tb-btn" onclick="ins('<p>','</p>')">¶ P</button>
      <div class="tb-sep"></div>
      <button type="button" class="tb-btn" onclick="ins('<strong>','</strong>')"><b>B</b></button>
      <button type="button" class="tb-btn" onclick="ins('<em>','</em>')"><i>I</i></button>
      <div class="tb-sep"></div>
      <button type="button" class="tb-btn" onclick="ins('<code>','</code>')">&#96;code&#96;</button>
      <button type="button" class="tb-btn" onclick="insBlock('<div class=\\'bej-code-block\\'>\\n<pre><code>','</code></pre>\\n</div>')">pre</button>
      <div class="tb-sep"></div>
      <button type="button" class="tb-btn" onclick="insLine('<hr style=\\'border:0;border-top:1px solid #eee;margin:30px 0;\\'>')">—HR</button>
      <button type="button" class="tb-btn" onclick="insLink()">&#128279; Link</button>
      <div class="tb-sep"></div>
      <button type="button" class="tb-btn btn-yt"  onclick="openYtModal()">&#9654; YouTube</button>
      <button type="button" class="tb-btn btn-code" onclick="openModal('codeModal')">&#128190; Code File</button>
      <button type="button" class="tb-btn btn-pdf" onclick="openPdfModal()">&#128196; PDF</button>
      <button type="button" class="tb-btn" onclick="openDiagramModal()">📊 Diagram</button>
    </div>"""

    textarea = f"""
    <textarea id="{field_name}" name="{field_name}"
              class="editor-area"
              spellcheck="false">{current_value}</textarea>"""

    modals = ""
    if include_modals:
        modals = """
<!-- ── YOUTUBE MODAL ── -->
<div class="modal-bg" id="ytModal">
  <div class="modal">
    <h3>&#9654; Insert YouTube Video</h3>
    <div style="display:flex;gap:0;border-bottom:1px solid var(--border);margin-bottom:14px;">
      <button type="button" class="pdf-src-tab active" id="ytTabLibrary" onclick="ytShowTab('library')">From Saved Links</button>
      <button type="button" class="pdf-src-tab" id="ytTabUrl" onclick="ytShowTab('url')">Paste URL / ID</button>
    </div>
    <div id="ytPaneLibrary">
      <div id="ytPickerList" style="max-height:260px;overflow-y:auto;border:1px solid var(--border);border-radius:6px;">
        <div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">Loading…</div>
      </div>
    </div>
    <div id="ytPaneUrl" style="display:none;">
      <div class="fg">
        <label>YouTube URL or Video ID</label>
        <input type="url" id="ytUrl" placeholder="https://www.youtube.com/watch?v=dQw4w9WgXcQ"
               style="font-size:.88rem;">
      </div>
      <p style="font-size:.75rem;color:var(--muted);">
        One-off insert only. To reuse this link elsewhere, save it under
        Media Library &rarr; Links (type: Video) first.
      </p>
    </div>
    <div class="fg" style="margin-top:10px;">
      <label>Caption / Title (optional)</label>
      <input type="text" id="ytCaption" placeholder="Video title or description">
    </div>
    <div id="ytSelectedStatus" style="font-size:.8rem;color:var(--muted);margin-bottom:8px;"></div>
    <div class="btn-row">
      <button type="button" class="btn btn-red" onclick="insertYouTube()">Insert</button>
      <button type="button" class="btn btn-grey" onclick="closeModal('ytModal')">Cancel</button>
    </div>
  </div>
</div>

<!-- ── CODE FILE MODAL ── -->
<div class="modal-bg" id="codeModal">
  <div class="modal">
    <h3>&#128190; Attach Code File</h3>
    <p style="color:var(--muted);font-size:.82rem;margin-bottom:14px;">
      Select a .py / .js / .txt / .html or any text-based source file.
      Its contents will be inserted as a syntax-highlighted block.
    </p>
    <div class="fg">
      <label>Select File</label>
      <input type="file" id="codeFileInput"
             accept=".py,.js,.ts,.html,.htm,.css,.json,.xml,.sh,.bash,.txt,.md,.csv,.sql,.yaml,.yml,.ini,.cfg,.toml,.c,.cpp,.java,.rb,.go,.rs"
             style="background:#111;border:1px solid var(--border);border-radius:6px;padding:10px;color:#ccc;width:100%;">
    </div>
    <div id="codeFileStatus" style="font-size:.8rem;color:var(--muted);margin-bottom:12px;"></div>
    <div class="btn-row">
      <button type="button" class="btn btn-red" id="codeInsertBtn" onclick="insertCodeFile()">Insert</button>
      <button type="button" class="btn btn-grey" onclick="closeModal('codeModal')">Cancel</button>
    </div>
  </div>
</div>

<!-- ── PDF MODAL ── -->
<div class="modal-bg" id="pdfModal">
  <div class="modal">
    <h3>&#128196; Insert PDF</h3>
    <div style="display:flex;gap:0;border-bottom:1px solid var(--border);margin-bottom:14px;">
      <button type="button" class="pdf-src-tab active" id="pdfTabLibrary" onclick="pdfShowTab('library')">From Media Library</button>
      <button type="button" class="pdf-src-tab" id="pdfTabUrl" onclick="pdfShowTab('url')">External URL</button>
    </div>
    <div id="pdfPaneLibrary">
      <div id="pdfPickerList" style="max-height:260px;overflow-y:auto;border:1px solid var(--border);border-radius:6px;">
        <div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">Loading…</div>
      </div>
    </div>
    <div id="pdfPaneUrl" style="display:none;">
      <div class="fg">
        <label>PDF URL</label>
        <input type="url" id="pdfExternalUrl" placeholder="https://example.com/document.pdf">
      </div>
      <p style="font-size:.75rem;color:var(--muted);">
        One-off insert only. To reuse this link elsewhere, save it under
        Media Library &rarr; Links (type: PDF) first.
      </p>
    </div>
    <div class="fg" style="margin-top:10px;">
      <label>Caption / Title (optional)</label>
      <input type="text" id="pdfCaption" placeholder="Document title or description">
    </div>
    <div id="pdfSelectedStatus" style="font-size:.8rem;color:var(--muted);margin-bottom:8px;"></div>
    <div class="btn-row">
      <button type="button" class="btn btn-red" onclick="insertPdf()">Insert</button>
      <button type="button" class="btn btn-grey" onclick="closeModal('pdfModal')">Cancel</button>
    </div>
  </div>
</div>

<!-- ── DIAGRAM MODAL ── -->
<div class="modal-bg" id="diagramModal">
  <div class="modal">
    <h3>📊 Insert Interactive 3-Tab Diagram</h3>
    <p style="font-size:.8rem;color:var(--muted);margin-bottom:12px;">
      Select a validated BEJSON 104 Diagram from the Media Library to inject its self-contained 3-tab HTML component at the cursor (or use the <b>Header Diagram</b> dropdown in Page Details to place it above page content right below the Featured Image).
    </p>
    <div id="diagramPickerList" style="max-height:260px;overflow-y:auto;border:1px solid var(--border);border-radius:6px;margin-bottom:10px;">
      <div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">Loading…</div>
    </div>
    <div id="diagramSelectedStatus" style="font-size:.8rem;color:var(--muted);margin-bottom:8px;"></div>
    <div class="btn-row">
      <button type="button" class="btn btn-red" onclick="insertDiagramInline()">Insert 3-Tab Component</button>
      <button type="button" class="btn btn-grey" onclick="closeModal('diagramModal')">Cancel</button>
    </div>
  </div>
</div>

<script>
// ── Modal helpers ──
function openModal(id){document.getElementById(id).classList.add('open');}
function closeModal(id){document.getElementById(id).classList.remove('open');}
document.querySelectorAll('.modal-bg').forEach(function(m){
  m.addEventListener('click',function(e){if(e.target===m)m.classList.remove('open');});
});

// ── Textarea insertion helpers ──
function getTA(){return document.getElementById('html_body');}

function ins(open, close){
  const ta=getTA(), s=ta.selectionStart, e=ta.selectionEnd;
  const sel=ta.value.substring(s,e);
  const rep=open+(sel||'text here')+close;
  ta.setRangeText(rep, s, e, 'end');
  ta.focus();
}

function insBlock(open, close){
  const ta=getTA(), s=ta.selectionStart, e=ta.selectionEnd;
  const sel=ta.value.substring(s,e);
  const rep='\\n'+open+'\\n'+(sel||'// code here')+'\\n'+close+'\\n';
  ta.setRangeText(rep, s, e, 'end');
  ta.focus();
}

function insLine(tag){
  const ta=getTA(), s=ta.selectionStart;
  const rep='\\n'+tag+'\\n';
  ta.setRangeText(rep, s, s, 'end');
  ta.focus();
}

function insLink(){
  const url = prompt('URL:', 'https://');
  if(!url) return;
  const label = prompt('Link text:', 'Click here') || url;
  ins('<a href="'+url+'">', '</a>');
  // Replace the placeholder
  const ta=getTA();
  ta.value = ta.value.replace('<a href="'+url+'">text here</a>',
                              '<a href="'+url+'">'+label+'</a>');
  ta.focus();
}

// ── YouTube insertion ──
function openYtModal(){
  _ytSelected = null;
  document.getElementById('ytSelectedStatus').textContent = '';
  ytShowTab('library');
  openModal('ytModal');
  loadYtPickerList();
}

function ytShowTab(which){
  const libTab = document.getElementById('ytTabLibrary'), urlTab = document.getElementById('ytTabUrl');
  const libPane = document.getElementById('ytPaneLibrary'), urlPane = document.getElementById('ytPaneUrl');
  if(which === 'library'){
    libTab.classList.add('active'); urlTab.classList.remove('active');
    libPane.style.display = 'block'; urlPane.style.display = 'none';
  } else {
    urlTab.classList.add('active'); libTab.classList.remove('active');
    urlPane.style.display = 'block'; libPane.style.display = 'none';
  }
}

var _ytSelected = null;

function loadYtPickerList(){
  const list = document.getElementById('ytPickerList');
  fetch('/list_video_media').then(r=>r.json()).then(d=>{
    list.innerHTML = '';
    if(!d.ok || !d.items || !d.items.length){
      list.innerHTML = '<div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">No saved video links yet — add one under Media Library &rarr; Links (type: Video), or use the Paste URL/ID tab.</div>';
      return;
    }
    d.items.forEach(item => {
      const row = document.createElement('div');
      row.className = 'pdf-picker-row';
      row.style = 'padding:10px 14px;cursor:pointer;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:10px;';
      row.innerHTML = '<span style="font-size:1.1rem;">&#9654;</span>'
        + '<span style="flex:1;font-size:.85rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + item.label + '</span>';
      row.onclick = () => {
        document.querySelectorAll('#ytPickerList .pdf-picker-row').forEach(r => r.style.background = '');
        row.style.background = 'rgba(222,38,38,0.12)';
        _ytSelected = {url: item.url, label: item.label};
        document.getElementById('ytSelectedStatus').textContent = 'Selected: ' + item.label;
      };
      list.appendChild(row);
    });
  }).catch(() => {
    list.innerHTML = '<div style="padding:20px;text-align:center;color:#f87171;font-size:.85rem;">Failed to load saved links.</div>';
  });
}

function ytIdFromUrl(raw){
  raw = raw.trim();
  // Already an ID (11 chars, no slash)
  if(/^[A-Za-z0-9_-]{11}$/.test(raw)) return raw;
  const m = raw.match(/(?:v=|youtu\\.be\\/|embed\\/)([A-Za-z0-9_-]{11})/);
  return m ? m[1] : null;
}

function insertYouTube(){
  const usingLibrary = document.getElementById('ytPaneLibrary').style.display !== 'none';
  const caption = document.getElementById('ytCaption').value.trim();
  let raw;
  if(usingLibrary){
    if(!_ytSelected){ alert('Select a saved video from the list first, or switch to the Paste URL/ID tab.'); return; }
    raw = _ytSelected.url;
  } else {
    raw = document.getElementById('ytUrl').value.trim();
  }
  const vid = ytIdFromUrl(raw);
  if(!vid){
    alert('Could not extract a YouTube video ID from that URL. Try pasting the full watch URL or just the 11-character ID.');
    return;
  }
  const captionHtml = caption
    ? '\\n<p style="font-size:.9rem;color:#666;margin-top:10px;text-align:center;font-style:italic;">'+caption+'</p>'
    : '';
  const snippet = `
<div class="bej-video-wrap" style="max-width:800px;margin:40px auto;">
  <div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;border-radius:8px;border:1px solid #333;background:#000;">
    <iframe
      src="https://www.youtube.com/embed/${vid}"
      title="${caption || 'YouTube Video'}"
      frameborder="0"
      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
      allowfullscreen
      style="position:absolute;top:0;left:0;width:100%;height:100%;">
    </iframe>
  </div>${captionHtml}
</div>
`;
  const ta=getTA(), pos=ta.selectionStart;
  ta.setRangeText(snippet, pos, pos, 'end');
  ta.focus();
  closeModal('ytModal');
  document.getElementById('ytUrl').value = '';
  document.getElementById('ytCaption').value = '';
  _ytSelected = null;
}

// ── Code file insertion ──
function insertCodeFile(){
  const input = document.getElementById('codeFileInput');
  const status = document.getElementById('codeFileStatus');
  if(!input.files.length){
    status.textContent = 'Please select a file first.';
    status.style.color = '#f87171';
    return;
  }
  const file = input.files[0];
  status.textContent = 'Uploading ' + file.name + '…';
  status.style.color = 'var(--muted)';

  const fd = new FormData();
  fd.append('code_file', file);

  fetch('/upload_code', {method:'POST', body: fd})
    .then(r => r.json())
    .then(data => {
      if(data.ok){
        const ta = getTA(), pos = ta.selectionStart;
        ta.setRangeText(data.snippet, pos, pos, 'end');
        ta.focus();
        status.textContent = '✓ ' + data.filename + ' inserted.';
        status.style.color = '#4ade80';
        setTimeout(() => closeModal('codeModal'), 800);
        input.value = '';
      } else {
        status.textContent = '✗ ' + data.error;
        status.style.color = '#f87171';
      }
    })
    .catch(err => {
      status.textContent = '✗ Upload failed: ' + err;
      status.style.color = '#f87171';
    });
}

// ── PDF insertion ──
var _pdfSelected = null;   // {src, label} chosen from the library list

function openPdfModal(){
  _pdfSelected = null;
  document.getElementById('pdfSelectedStatus').textContent = '';
  pdfShowTab('library');
  openModal('pdfModal');
  loadPdfPickerList();
}

function pdfShowTab(which){
  const libTab = document.getElementById('pdfTabLibrary'), urlTab = document.getElementById('pdfTabUrl');
  const libPane = document.getElementById('pdfPaneLibrary'), urlPane = document.getElementById('pdfPaneUrl');
  if(which === 'library'){
    libTab.classList.add('active'); urlTab.classList.remove('active');
    libPane.style.display = 'block'; urlPane.style.display = 'none';
  } else {
    urlTab.classList.add('active'); libTab.classList.remove('active');
    urlPane.style.display = 'block'; libPane.style.display = 'none';
  }
}

function loadPdfPickerList(){
  const list = document.getElementById('pdfPickerList');
  fetch('/list_pdf_media').then(r=>r.json()).then(d=>{
    list.innerHTML = '';
    if(!d.ok || !d.items || !d.items.length){
      list.innerHTML = '<div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">No PDFs yet — upload one under Media Library, or use the External URL tab.</div>';
      return;
    }
    d.items.forEach(item => {
      const row = document.createElement('div');
      row.className = 'pdf-picker-row';
      row.style = 'padding:10px 14px;cursor:pointer;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:10px;';
      row.innerHTML = '<span style="font-size:1.1rem;">' + (item.kind === 'external' ? '&#128279;' : '&#128196;') + '</span>'
        + '<span style="flex:1;font-size:.85rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + item.label + '</span>';
      row.onclick = () => {
        document.querySelectorAll('.pdf-picker-row').forEach(r => r.style.background = '');
        row.style.background = 'rgba(222,38,38,0.12)';
        _pdfSelected = {src: item.src, label: item.label};
        document.getElementById('pdfSelectedStatus').textContent = 'Selected: ' + item.label;
      };
      list.appendChild(row);
    });
  }).catch(() => {
    list.innerHTML = '<div style="padding:20px;text-align:center;color:#f87171;font-size:.85rem;">Failed to load media list.</div>';
  });
}

function insertPdf(){
  const usingUrl = document.getElementById('pdfPaneUrl').style.display !== 'none';
  const caption = document.getElementById('pdfCaption').value.trim();
  let src, label;

  if(usingUrl){
    src = document.getElementById('pdfExternalUrl').value.trim();
    if(!src){ alert('Enter a PDF URL first.'); return; }
    label = caption || src;
  } else {
    if(!_pdfSelected){ alert('Select a PDF from the list first, or switch to the External URL tab.'); return; }
    src = _pdfSelected.src;
    label = caption || _pdfSelected.label;
  }

  const captionHtml = caption
    ? '\\n<p style="font-size:.9rem;color:#666;margin-top:10px;text-align:center;">'+caption+'</p>'
    : '';
  const snippet = `
<div class="bej-pdf-wrap" style="width:100%;margin:30px 0;border:1px solid #e5e5e5;border-radius:4px;overflow:hidden;">
  <object
    data="${src}"
    type="application/pdf"
    style="width:100%;height:820px;display:block;">
    <div style="padding:40px;text-align:center;background:#f8f8f8;">
      <p style="font-size:1.1rem;margin-bottom:16px;">Your browser cannot display this PDF inline.</p>
      <a href="${src}" download style="display:inline-block;padding:12px 28px;background:#DE2626;color:#fff;font-weight:700;text-decoration:none;border-radius:4px;">⬇ Download PDF</a>
    </div>
  </object>
</div>${captionHtml}
`;
  const ta = getTA(), pos = ta.selectionStart;
  ta.setRangeText(snippet, pos, pos, 'end');
  ta.focus();
  closeModal('pdfModal');
  document.getElementById('pdfExternalUrl').value = '';
  document.getElementById('pdfCaption').value = '';
  _pdfSelected = null;
}

// ── Diagram insertion ──
var _diagramSelected = null;

function openDiagramModal(){
  _diagramSelected = null;
  document.getElementById('diagramSelectedStatus').textContent = '';
  openModal('diagramModal');
  loadDiagramPickerList();
}

function loadDiagramPickerList(){
  const list = document.getElementById('diagramPickerList');
  fetch('/list_diagram_media').then(r=>r.json()).then(d=>{
    list.innerHTML = '';
    if(!d.ok || !d.items || !d.items.length){
      list.innerHTML = '<div style="padding:20px;text-align:center;color:var(--muted);font-size:.85rem;">No diagrams uploaded yet — upload a .json, .bejson, or .html diagram in the CMS Media Library first.</div>';
      return;
    }
    d.items.forEach(item => {
      const row = document.createElement('div');
      row.className = 'pdf-picker-row';
      row.style = 'padding:10px 14px;cursor:pointer;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:10px;';
      row.innerHTML = '<span style="font-size:1.1rem;">📊</span>'
        + '<span style="flex:1;font-size:.85rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + item.label + '</span>';
      row.onclick = () => {
        document.querySelectorAll('#diagramPickerList .pdf-picker-row').forEach(r => r.style.background = '');
        row.style.background = 'rgba(222,38,38,0.12)';
        _diagramSelected = {filename: item.filename, label: item.label};
        document.getElementById('diagramSelectedStatus').textContent = 'Selected: ' + item.label;
      };
      list.appendChild(row);
    });
  }).catch(() => {
    list.innerHTML = '<div style="padding:20px;text-align:center;color:#f87171;font-size:.85rem;">Failed to load diagram list.</div>';
  });
}

function insertDiagramInline(){
  if(!_diagramSelected){ alert('Select a diagram from the list first.'); return; }
  document.getElementById('diagramSelectedStatus').textContent = 'Validating & compiling 3-tab component…';
  fetch('/render_diagram_inline/' + encodeURIComponent(_diagramSelected.filename))
    .then(r => r.json())
    .then(d => {
      if(!d.ok || !d.inline_html){
        alert('Diagram validation failed: ' + (d.error || 'Unknown error'));
        return;
      }
      const ta = getTA(), pos = ta.selectionStart;
      ta.setRangeText('\\n' + d.inline_html + '\\n', pos, pos, 'end');
      ta.focus();
      closeModal('diagramModal');
      _diagramSelected = null;
    })
    .catch(err => alert('Failed to render diagram: ' + err));
}
</script>"""

    return f"""
    <div class="editor-wrap">
      {toolbar}
      {textarea}
    </div>
    {modals}
    <p style="font-size:.75rem;color:var(--muted);margin-top:8px;">
      Write raw HTML. Use the toolbar buttons to insert elements at the cursor position.
    </p>"""


# =============================================================================
# ERROR HANDLER
# =============================================================================

@app.errorhandler(404)
def not_found(e):
    body = """<div style="text-align:center;padding:60px 0;">
    <div style="font-size:4rem;color:var(--acc);font-weight:900;">404</div>
    <p style="color:var(--muted);margin:12px 0 20px;">Page not found.</p>
    <a href="/" class="btn btn-grey">&#8592; Back</a>
    </div>"""
    return _page("404", "", body), 404


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == '__main__':
    _legacy = [f for f in ["Flask_CMS.py", "Flask_CMS_Publisher.py", "Flask_Page_Editor.py",
                            "Flask_Profile_Manager.py", "Page_Editor_v2.py"]
               if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), f))]
    if _legacy:
        print(f"\n    !! WARNING: old pre-rename file(s) still present: {', '.join(_legacy)} -- delete them, they are unmaintained leftovers from before the Blueprint split.\n")
    print(f"""
============================================================
  BEJSON Page Editor
------------------------------------------------------------
  Dedicated page creation & editing tool.

  Templates (10):
    Blank, Article, YouTube Embed,
    Code Showcase, Tutorial / How-To,
    Image Gallery, PDF Viewer, Review,
    Multi-Video Page, GitHub Project

  Dynamic Editors:
    Gallery     → asset browser, up to 10 images
    Multi-Video → add/remove YouTube URL rows
    Code        → tabbed source + Markdown editor

  Features:
    - HTML editor with toolbar
    - YouTube URL → responsive iframe insertion
    - Code file attach (.py / .js / .txt / etc.)
      uploaded → inserted as bej-code-block
    - Markdown file attach (Code type)
    - Category + author assignment
    - Full create / edit / delete

  Shares data with BEJSON_CMS_Admin.py (Category/AuthorProfile/PageRecord)

  http://localhost:{PAGEEDITOR_PORT}
============================================================""")
    # Port resolved via config.json (pageeditor_port) / CMS_PAGEEDITOR_PORT env.
    app.run(host='0.0.0.0', port=PAGEEDITOR_PORT, debug=False)
