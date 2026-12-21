#!/usr/bin/env python3
# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Script:        cms-manage.py
Description:   Unified CLI Toolkit for BEJSON_CMS management.
Version:       18.14
Author:        Elton Boehnen
Date:          2026-11-19
Relational_ID: 9d410e7a-9fea-4f72-b9a9-dda303d1d4f4
"""

VERSION = "18.15"


import os
import sys
from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(_Path(__file__).resolve().parent))
import argparse
import json
import shutil
import hashlib
import mimetypes
import uuid
import re
import logging
import zipfile
from pathlib import Path
from datetime import datetime, timezone

# --- SCRIPT_PATH Resolution (Mandate Sec 7.1) ---
def get_script_path() -> Path:
    return Path(__file__).resolve().parent
SCRIPT_PATH = get_script_path()
LOGGER = logging.getLogger("cms-manage")

# --- Library Bootstrapping (Mandate Sec 7.2) ---
LIB_DIR = SCRIPT_PATH / "lib"
if not LIB_DIR.exists():
    # Fallback to master if local is missing
    MASTER_LIB = Path("/storage/emulated/0/Admin/libraries")
    if MASTER_LIB.exists():
        os.makedirs(LIB_DIR, exist_ok=True)
        # In a real scenario, we'd copy, but for now we assume they exist or we fail gracefully
        pass

sys.path.append(str(LIB_DIR))

try:
    from lib_bejson_CMS_cms_mfdb import MFDB_CMS_Manager
    import lib_bejson_Core_bejson_core as BEJSONCore
    import lib_bejson_CMS_cms_core as CMSCore
    from lib_bejson_Core_bejson_path_guard import safe_extract_zip
except ImportError as e:
    print(f"FATAL: Missing dependencies. {e}")
    sys.path.append(str(SCRIPT_PATH.parent / "lib")) # Try parent lib
    from lib_bejson_CMS_cms_mfdb import MFDB_CMS_Manager
    import lib_bejson_Core_bejson_core as BEJSONCore
    import lib_bejson_CMS_cms_core as CMSCore
    from lib_bejson_Core_bejson_path_guard import safe_extract_zip

def get_manager():
    # Discover data root from env or default
    data_root = os.environ.get("CMS_DATA_ROOT", str(SCRIPT_PATH.parent / "storage"))
    return MFDB_CMS_Manager(data_root)

# --- Live-database access (added: see docs/security-notes.md / the CLI data-
# layer disconnect report) ---
# get_manager() above talks to a disconnected workspace/archive copy that
# has never been connected to the real site in this project. get_db() talks
# to the SAME manifest the 6 Flask apps actually read/write. Commands are
# being migrated from get_manager() to get_db() one at a time as each
# entity's real (not assumed) field shape is confirmed compatible -- see the
# report for which commands are converted vs. still on the old manager.
def get_live_manifest_path():
    data_root = os.environ.get("CMS_DATA_ROOT", str(SCRIPT_PATH.parent / "storage"))
    return os.path.join(data_root, "mfdb", "site_master", "104a.mfdb.bejson")

def get_db():
    return CMSCore.CMSCore(get_live_manifest_path())

def get_live_storage_root():
    return os.environ.get("CMS_DATA_ROOT", str(SCRIPT_PATH.parent / "storage"))

def get_pages_db_dir():
    return os.path.join(get_live_storage_root(), "mfdb", "pages_db")

def get_live_assets_dir():
    return os.path.join(get_live_storage_root(), "mfdb", "assets")

def get_live_apps_dir():
    return os.path.join(get_live_storage_root(), "mfdb", "standalone_apps")

DEFAULT_FEATURED_IMAGE = "default_page_image.webp"

_STATUS_ENTITIES = ["Category", "AuthorProfile", "NavLink", "SocialLink", "SiteConfig",
                    "PageRecord", "MediaAsset", "ExternalMedia", "StandaloneApp", "AdUnit"]

def cmd_status(args):
    print(f"CMS Data Root: {get_live_storage_root()}")
    live_manifest = get_live_manifest_path()
    manifest_exists = Path(live_manifest).exists()
    print(f"Live site manifest: {live_manifest} (exists: {manifest_exists})")
    if not manifest_exists:
        print("No live manifest found -- start an Admin app (self-heal) or run 'factory-reset' to bootstrap one.")
        return
    db = get_db()
    for entity_name in _STATUS_ENTITIES:
        if not db.get_field_map(entity_name):
            print(f"  {entity_name:<14} not present in live schema")
            continue
        print(f"  {entity_name:<14} {len(db.get_records(entity_name))} record(s)")
    print("NOTE: 'mount'/'commit' are deprecated legacy commands for a disconnected")
    print("      workspace copy and never touch live data. See docs/security-notes.md.")

def cmd_mount(args):
    print("'mount' operates on the old disconnected workspace/archive copy --")
    print("it does NOT touch live site data. Use 'backup'/'restore' for real")
    print("live-data snapshots instead. See docs/security-notes.md.")
    if not args.force:
        print("Pass --force to run the old disconnected mount anyway.")
        return
    mgr = get_manager()
    print(f"Mounting disconnected workspace at {mgr.data_root}...")
    mgr.mount_system(force=args.force)
    print("Mount complete (disconnected workspace only -- live site unchanged).")

def cmd_commit(args):
    print("'commit'/'repack' operates on the old disconnected workspace/archive")
    print("copy -- it does NOT touch live site data. Deprecated; no-op.")
    print("Use 'backup' for a real live-data snapshot instead.")

def _write_page_content_file(page_uuid, title, html_body, markdown_body=""):
    """Matches the exact live shape written by BEJSON_CMS_Content.py::page_new()
    -- confirmed against a real live content file before writing this, not
    assumed. Two-part write contract: this file plus a PageRecord row are
    both required; the row alone renders a broken edit page."""
    pfile = os.path.join(get_pages_db_dir(), f"{page_uuid}.json")
    doc = {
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
            ["Content", None, html_body, markdown_body or "", ""]
        ]
    }
    os.makedirs(os.path.dirname(pfile), exist_ok=True)
    tmp = pfile + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f, indent=2)
    os.replace(tmp, pfile)  # atomic write per Golden Rule/System Dev Policy conventions
    return pfile


def cmd_publish(args=None):
    """Compile and publish the static site directly from MFDB storage."""
    print("[*] Triggering static site publish...")
    try:
        web_dir = str(SCRIPT_PATH / "web")
        if web_dir not in sys.path:
            sys.path.insert(0, web_dir)
        from services.svc_site_builder import BuildOptions as _BuildOptions, SiteBuildManager as _SiteBuildManager
        from services.svc_cloudflare_deploy import deploy_cloudflare
        from domain.dom_skeleton_engine import save_skeleton_config as _save_skel_cfg

        home_skel = getattr(args, "home_skeleton", None)
        if home_skel:
            ok_s, msg_s = _save_skel_cfg({"active_home_skeleton": home_skel}, db=get_db())
            if not ok_s:
                print(f"[!] Invalid --home-skeleton: {msg_s}")
                return
            print(f"[*] Active homepage skeleton set to: {home_skel}")

        stylesheet = getattr(args, "stylesheet", None)
        output_dir = getattr(args, "output_dir", None)
        opts = _BuildOptions(output_dir=output_dir, stylesheet=stylesheet)
        _SiteBuildManager().run_build(opts)
        print("[✓] Static site successfully republished.")
        if getattr(args, "deploy", False):
            deploy_cloudflare(getattr(args, "project", None))
    except Exception as err:
        print(f"[!] Static site build error: {err}")

def cmd_deploy_cf(args=None):
    """Deploy the compiled static site to Cloudflare Pages securely."""
    try:
        web_dir = str(SCRIPT_PATH / "web")
        if web_dir not in sys.path:
            sys.path.insert(0, web_dir)
        from services.svc_cloudflare_deploy import deploy_cloudflare
        deploy_cloudflare(project_name=getattr(args, "project", None))
    except Exception as err:
        print(f"[!] Cloudflare deployment error: {err}")

ANONYMOUS_AUTHOR_NAME = "Anonymous"
ANONYMOUS_AUTHOR_BIO = "Unattributed posts."
_ANONYMOUS_AVATAR = "bejson_brand_3_icon.jpeg"


def _ensure_anonymous_author(db):
    """Idempotently create the built-in Anonymous AuthorProfile."""
    if any(a.get("author_display_name") == ANONYMOUS_AUTHOR_NAME for a in db.get_records("AuthorProfile")):
        return True
    avatar = _ANONYMOUS_AVATAR if any(
        a.get("asset_filename") == _ANONYMOUS_AVATAR for a in db.get_records("MediaAsset")) else ""
    return _checked_add(db, "AuthorProfile", {
        "author_display_name": ANONYMOUS_AUTHOR_NAME,
        "author_bio": ANONYMOUS_AUTHOR_BIO,
        "author_avatar_url": avatar,
    })


def _author_or_anonymous(db, requested_name):
    """Author name for a new page. Blank -> the built-in Anonymous profile
    (created on demand). An explicit name with no matching AuthorProfile is
    still accepted, but warned about: the page would show the name only, with
    no card, bio or author page."""
    name = (requested_name or "").strip()
    if not name:
        _ensure_anonymous_author(db)
        return ANONYMOUS_AUTHOR_NAME
    if name not in {a.get("author_display_name") for a in db.get_records("AuthorProfile")}:
        LOGGER.warning("Author '%s' has no AuthorProfile -- the page will show the name only, "
                       "with no author card or page. Create it with 'author add'.", name)
    return name


def _dropped_fields(db, entity_name, record):
    """Non-empty record keys CMSCore.add_record() would silently discard
    because the live entity has no such field (add_record skips unknown keys
    and still returns True). Returns None when the entity schema can't be read."""
    field_map = db.get_field_map(entity_name)
    if not field_map:
        return None
    return [key for key, value in record.items() if key not in field_map and value not in (None, "")]


def _schema_problem(db, entity_name, record):
    """Log and return True when the record can't be written safely."""
    dropped = _dropped_fields(db, entity_name, record)
    if dropped is None:
        LOGGER.error("Cannot read the live '%s' schema -- refusing to write.", entity_name)
        return True
    if dropped:
        LOGGER.error(
            "Live '%s' schema has no field(s) %s -- refusing to write, CMSCore would drop them silently. "
            "Is the taxonomy migration (tools/migrate_taxonomy.py) applied?",
            entity_name, ", ".join(dropped))
        return True
    return False


def _checked_add(db, entity_name, record, sync_count=True):
    """CMSCore.add_record() behind a live-schema guard."""
    if _schema_problem(db, entity_name, record):
        return False
    return db.add_record(entity_name, record, sync_count=sync_count)


def extract_featured_image_from_content(html_body="", markdown_body="", assets_dir=None):
    """Captures already defined featured image from markdown or HTML content."""
    if assets_dir is None:
        assets_dir = SCRIPT_PATH.parent / "storage" / "mfdb" / "assets"

    # 1. Frontmatter in markdown
    if markdown_body:
        frontmatter_match = re.search(r"^---\s*\n(.*?)\n---", markdown_body, re.DOTALL)
        if frontmatter_match:
            image_key_match = re.search(
                r"^(?:featured_img|featured_image|image|hero_image|cover_image):\s*['\"]?([^'\"\r\n]+)",
                frontmatter_match.group(1),
                re.MULTILINE | re.IGNORECASE
            )
            if image_key_match:
                candidate_filename = os.path.basename(image_key_match.group(1).strip())
                if (assets_dir / candidate_filename).exists():
                    return candidate_filename

    # 2. Markdown image syntax: ![alt](/assets/foo.png) or ![alt](foo.png)
    if markdown_body:
        for match_item in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", markdown_body):
            raw_url = match_item.group(1).split()[0].strip()
            candidate_filename = raw_url.split("/assets/")[-1].split("?")[0].split("#")[0] if "/assets/" in raw_url else os.path.basename(raw_url)
            if candidate_filename not in (DEFAULT_FEATURED_IMAGE, "bejson_brand_3_icon.jpeg") and (assets_dir / candidate_filename).exists():
                return candidate_filename

    # 3. HTML og:image or article-featured-image or first img in html
    if html_body:
        meta_match = re.search(r'<meta\s+[^>]*(?:property|name)=[\'"](?:og:image|twitter:image)[\'"]\s+content=[\'"]([^\'"]+)[\'"]', html_body, re.IGNORECASE)
        if meta_match:
            raw_url = meta_match.group(1).strip()
            candidate_filename = raw_url.split("/assets/")[-1].split("?")[0].split("#")[0] if "/assets/" in raw_url else os.path.basename(raw_url)
            if (assets_dir / candidate_filename).exists():
                return candidate_filename

        for match_item in re.finditer(r'<img\s+[^>]*src=[\'"]([^\'"]+)[\'"]', html_body, re.IGNORECASE):
            raw_url = match_item.group(1).strip()
            candidate_filename = raw_url.split("/assets/")[-1].split("?")[0].split("#")[0] if "/assets/" in raw_url else os.path.basename(raw_url)
            if candidate_filename not in (DEFAULT_FEATURED_IMAGE, "bejson_brand_3_icon.jpeg") and (assets_dir / candidate_filename).exists():
                return candidate_filename

    return None


def find_matching_hero_asset(slug="", title="", assets_dir=None):
    """Finds an existing hero asset in assets/ directory matching slug or title."""
    if assets_dir is None:
        assets_dir = SCRIPT_PATH.parent / "storage" / "mfdb" / "assets"
    if not assets_dir.exists():
        return None

    clean_slug = slug.replace("-", "_") if slug else ""
    for ext in [".webp", ".png", ".svg", ".jpg", ".jpeg"]:
        if clean_slug:
            for pat in [f"{clean_slug}_hero{ext}", f"{clean_slug}{ext}"]:
                if (assets_dir / pat).exists():
                    return pat
    return None


def _create_page(db, record, title, html_body, markdown_body="", sync_count=True):
    """Two-part page write (AGENTS.md): PageRecord row via CMSCore plus the
    pages_db content file. The content file goes first, so a failed row write
    leaves only an unreferenced file (removed here) instead of a row that
    points at nothing."""
    if _schema_problem(db, "PageRecord", record):
        return False

    # Capture already defined featured image or preserve existing
    current_img = record.get("page_featured_img")
    if not current_img or current_img == DEFAULT_FEATURED_IMAGE:
        page_slug = record.get("page_slug", "")
        existing = next((p for p in db.get_records("PageRecord") if (page_slug and p.get("page_slug") == page_slug) or p.get("page_title") == title), None)
        existing_img = existing.get("page_featured_img") if existing else None
        if existing_img and existing_img not in (DEFAULT_FEATURED_IMAGE, "None", "none", ""):
            record["page_featured_img"] = existing_img
        else:
            captured = extract_featured_image_from_content(html_body, markdown_body)
            if not captured:
                captured = find_matching_hero_asset(page_slug, title)
            if captured:
                record["page_featured_img"] = captured

    content_path = _write_page_content_file(record["page_uuid"], title, html_body, markdown_body)
    if db.add_record("PageRecord", record, sync_count=sync_count):
        return True
    try:
        os.remove(content_path)
    except OSError as cleanup_error:
        LOGGER.warning("Could not remove orphaned content file %s: %s", content_path, cleanup_error)
    return False


def cmd_page_add(args):
    db = get_db()
    new_uuid = str(uuid.uuid4())
    slug = getattr(args, "slug", None) or re.sub(r'[^a-z0-9]', '-', args.title.lower()).strip('-')
    
    html_body = ""
    if getattr(args, "body_file", None):
        with open(args.body_file, "r", encoding="utf-8") as f:
            html_body = f.read()
    elif getattr(args, "md_file", None):
        try:
            from lib_bejson_CMS_md2html import md_to_html
            with open(args.md_file, "r", encoding="utf-8") as f:
                html_body = md_to_html(f.read())
        except Exception:
            with open(args.md_file, "r", encoding="utf-8") as f:
                html_body = f"<pre>{f.read()}</pre>"
    elif getattr(args, "body", None):
        html_body = args.body
    else:
        html_body = f"<h2>{args.title}</h2><p>Start writing your content here...</p>"

    featured_img = getattr(args, "featured_img", None)
    if not featured_img or featured_img == DEFAULT_FEATURED_IMAGE:
        try:
            import lib_bejson_CMS_feed_generator as feed_gen
            assets_dir = Path(get_live_storage_root()) / "mfdb" / "assets"
            featured_img = feed_gen.generate_feed_image(title=args.title, category=args.category, slug=slug, out_dir=assets_dir)
            feed_gen.register_media_asset(db, featured_img, assets_dir / featured_img)
        except Exception:
            featured_img = DEFAULT_FEATURED_IMAGE

    if _create_page(db, {
        "page_uuid": new_uuid, "page_title": args.title, "page_slug": slug,
        "page_cat_name": args.category, "page_type": args.type,
        "page_created_at": datetime.now().strftime("%Y-%m-%d"),
        "page_external_url": "", "page_author_name": _author_or_anonymous(db, args.author),
        "page_featured_img": featured_img,
        "page_template_key": "post.html",
        "page_featured_video_url": getattr(args, "featured_video", "") or "",
        "page_featured_diagram": getattr(args, "featured_diagram", "") or ""
    }, args.title, html_body):
        print(f"[✓] Page created: {args.title} (UUID: {new_uuid}, Slug: {slug})")
        if getattr(args, "publish", False):
            cmd_publish(args)
    else:
        print(f"Failed to create page: {args.title}")

def cmd_page_append(args):
    db = get_db()
    pfile = os.path.join(get_pages_db_dir(), f"{args.uuid}.json")
    if not os.path.exists(pfile):
        print(f"Page file not found: {pfile}")
        return
    content_to_append = ""
    if getattr(args, "body_file", None):
        with open(args.body_file, "r", encoding="utf-8") as f:
            content_to_append = f.read()
    elif getattr(args, "md_file", None):
        try:
            from lib_bejson_CMS_md2html import md_to_html
            with open(args.md_file, "r", encoding="utf-8") as f:
                content_to_append = md_to_html(f.read())
        except Exception:
            with open(args.md_file, "r", encoding="utf-8") as f:
                content_to_append = f"<pre>{f.read()}</pre>"
    elif getattr(args, "body", None):
        content_to_append = args.body
    if not content_to_append:
        print("Error: No content provided to append. Specify --body, --body-file, or --md-file.")
        return
    with open(pfile, "r", encoding="utf-8") as f:
        data = json.load(f)
    field_map = BEJSONCore.bejson_core_get_field_map(data)
    p_idx = field_map.get("Record_Type_Parent", -1)
    h_idx = field_map.get("html_body", -1)
    updated = False
    for row in data.get("Values", []):
        if p_idx != -1 and row[p_idx] == "Content" and h_idx != -1:
            row[h_idx] = (row[h_idx] or "") + "\n" + content_to_append
            updated = True
    if updated:
        tmp = pfile + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, pfile)
        print(f"[✓] Successfully appended content to page {args.uuid}")
        if getattr(args, "publish", False):
            cmd_publish(args)
    else:
        print(f"Failed to locate Content row in {pfile}")

def cmd_quick_post(args):
    """High-speed one-command post creator with auto-category resolution and static compile."""
    db = get_db()
    new_uuid = str(uuid.uuid4())
    slug = getattr(args, "slug", None) or re.sub(r'[^a-z0-9]', '-', args.title.lower()).strip('-')
    
    # Auto-resolve / auto-create category
    cats = [c.get("cat_name") for c in db.get_records("Category")]
    if args.category not in cats:
        cat_slug = re.sub(r'[^a-z0-9]', '-', args.category.lower()).strip('-')
        _checked_add(db, "Category", {"cat_name": args.category, "cat_slug": cat_slug})
        print(f"[+] Auto-created missing category: '{args.category}' ({cat_slug})")
    
    html_body = ""
    if getattr(args, "body_file", None):
        with open(args.body_file, "r", encoding="utf-8") as f:
            html_body = f.read()
    elif getattr(args, "md_file", None):
        try:
            from lib_bejson_CMS_md2html import md_to_html
            with open(args.md_file, "r", encoding="utf-8") as f:
                html_body = md_to_html(f.read())
        except Exception:
            with open(args.md_file, "r", encoding="utf-8") as f:
                html_body = f"<pre>{f.read()}</pre>"
    elif getattr(args, "body", None):
        html_body = args.body
    else:
        html_body = f"<h2>{args.title}</h2><p>Content body...</p>"

    featured_img = getattr(args, "featured_img", None)
    if not featured_img or featured_img == DEFAULT_FEATURED_IMAGE:
        try:
            import lib_bejson_CMS_feed_generator as feed_gen
            assets_dir = Path(get_live_storage_root()) / "mfdb" / "assets"
            featured_img = feed_gen.generate_feed_image(title=args.title, category=args.category, slug=slug, out_dir=assets_dir)
            feed_gen.register_media_asset(db, featured_img, assets_dir / featured_img)
        except Exception:
            featured_img = DEFAULT_FEATURED_IMAGE
    author_name = _author_or_anonymous(db, getattr(args, "author", None))
    post_type = getattr(args, "type", None) or "blog"

    if _create_page(db, {
        "page_uuid": new_uuid, "page_title": args.title, "page_slug": slug,
        "page_cat_name": args.category, "page_type": post_type,
        "page_created_at": datetime.now().strftime("%Y-%m-%d"),
        "page_external_url": "", "page_author_name": author_name,
        "page_featured_img": featured_img,
        "page_template_key": "post.html",
        "page_featured_video_url": getattr(args, "featured_video", "") or "",
        "page_featured_diagram": getattr(args, "featured_diagram", "") or ""
    }, args.title, html_body):
        print(f"[✓] Quick post created: '{args.title}'")
        print(f"    UUID:     {new_uuid}")
        print(f"    Slug:     {slug}")
        print(f"    Category: {args.category}")
        print(f"    Author:   {author_name}")
        if getattr(args, "publish", False):
            cmd_publish(args)
    else:
        print(f"Failed to create quick post: {args.title}")

def cmd_page_update(args):
    db = get_db()
    pages = db.get_records("PageRecord")
    page = next((p for p in pages if p.get("page_uuid") == args.uuid), None)
    if not page:
        print(f"Page not found: {args.uuid}")
        return
    updates = {}
    if getattr(args, "title", None) is not None and args.title.strip():
        updates["page_title"] = args.title.strip()
    if getattr(args, "category", None):
        updates["page_cat_name"] = args.category
    if getattr(args, "author", None):
        updates["page_author_name"] = args.author
    featured_img_val = getattr(args, "featured_img", None)
    if featured_img_val is not None and featured_img_val.strip():
        updates["page_featured_img"] = featured_img_val.strip()
    if getattr(args, "featured_video", None) is not None:
        updates["page_featured_video_url"] = args.featured_video
    if getattr(args, "featured_diagram", None) is not None:
        updates["page_featured_diagram"] = args.featured_diagram
    if getattr(args, "type", None):
        updates["page_type"] = args.type
    if updates:
        if not db.update_record("PageRecord", "page_uuid", args.uuid, updates):
            print(f"Failed to update page record: {args.uuid}")
            return

    body_content = None
    if getattr(args, "body_file", None):
        with open(args.body_file, "r", encoding="utf-8") as bf:
            body_content = bf.read()
    elif getattr(args, "md_file", None):
        try:
            from lib_bejson_CMS_md2html import md_to_html
            with open(args.md_file, "r", encoding="utf-8") as mf:
                body_content = md_to_html(mf.read())
        except Exception:
            with open(args.md_file, "r", encoding="utf-8") as mf:
                body_content = f"<pre>{mf.read()}</pre>"
    elif getattr(args, "body", None) is not None:
        body_content = args.body

    new_title = getattr(args, "title", None)
    if body_content is not None or (new_title and new_title.strip()):
        pfile = os.path.join(get_pages_db_dir(), f"{args.uuid}.json")
        if os.path.exists(pfile):
            with open(pfile, "r", encoding="utf-8") as f:
                data = json.load(f)
            field_map = BEJSONCore.bejson_core_get_field_map(data)
            p_idx = field_map.get("Record_Type_Parent", -1)
            h_idx = field_map.get("html_body", -1)
            m_idx = field_map.get("meta_title", -1)
            for row in data.get("Values", []):
                if p_idx == -1:
                    continue
                if row[p_idx] == "Content" and h_idx != -1 and body_content is not None:
                    row[h_idx] = body_content
                if row[p_idx] == "PageMeta" and m_idx != -1 and new_title and new_title.strip():
                    row[m_idx] = new_title.strip()
            tmp = pfile + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, pfile)
    print(f"Page updated: {args.uuid}")
    if getattr(args, "publish", False):
        cmd_publish(args)


def cmd_page_feed_image(args):
    """Generate or update Library 105 styled feed card image for page(s)."""
    db = get_db()
    try:
        import lib_bejson_CMS_feed_generator as feed_gen
    except ImportError:
        sys.path.insert(0, str(SCRIPT_PATH / "lib"))
        import lib_bejson_CMS_feed_generator as feed_gen

    target_uuid = getattr(args, "uuid", None)
    target_all = getattr(args, "all", False)

    pages = db.get_records("PageRecord")
    if target_uuid:
        target = target_uuid.strip()
        pages = [p for p in pages if p.get("page_uuid") == target or p.get("page_slug") == target]
        if not pages:
            print(f"[!] Page not found: {target_uuid}")
            return
    elif not target_all:
        pages = [p for p in pages if not p.get("page_featured_img") or p.get("page_featured_img") in ("default_page_image.webp", "none", "")]
        if not pages:
            print("All pages already have dedicated feed images. Use --all to regenerate.")
            return

    assets_dir = Path(get_live_storage_root()) / "mfdb" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    generated_count = 0

    for page in pages:
        p_uuid = page.get("page_uuid")
        p_title = page.get("page_title", "Untitled")
        p_slug = page.get("page_slug", p_uuid)
        p_cat = page.get("page_cat_name", "BEJSON")
        filename = feed_gen.generate_feed_image(
            title=p_title,
            category=p_cat,
            slug=p_slug,
            out_dir=assets_dir
        )
        feed_gen.register_media_asset(db, filename, assets_dir / filename)
        db.update_record("PageRecord", "page_uuid", p_uuid, {"page_featured_img": filename})
        print(f"[✓] Generated Library 105 feed card '{filename}' for '{p_title}' ({p_uuid})")
        generated_count += 1

    print(f"Generated {generated_count} feed image(s).")
    if getattr(args, "publish", False):
        cmd_publish(argparse.Namespace(deploy=False, project=None))

def cmd_page_set_author(args):
    """Bulk re-author: point existing pages at an existing AuthorProfile."""
    db = get_db()
    if args.author not in {a.get("author_display_name") for a in db.get_records("AuthorProfile")}:
        print(f"Error: no AuthorProfile named '{args.author}'. Run 'author list' or 'author add' first.")
        return
    wanted_uuids = set(args.uuid or [])
    if not (wanted_uuids or args.category or args.type or args.current_author or args.since
            or args.title_contains or args.all):
        print("Error: give at least one filter (--uuid, --category, --type, --current-author, "
              "--since, --title-contains) or --all.")
        return
    matches = []
    for page in db.get_records("PageRecord"):
        if wanted_uuids and page.get("page_uuid") not in wanted_uuids: continue
        if args.category and page.get("page_cat_name") != args.category: continue
        if args.type and page.get("page_type") != args.type: continue
        if args.current_author and page.get("page_author_name") != args.current_author: continue
        if args.since and (page.get("page_created_at") or "")[:10] < args.since: continue
        if args.title_contains and args.title_contains.lower() not in (page.get("page_title") or "").lower(): continue
        if page.get("page_author_name") == args.author: continue
        matches.append(page)
    if not matches:
        print("No pages matched (or all matches already belong to that author).")
        return
    for page in matches:
        print(f"  {page.get('page_title')}  ({page.get('page_uuid')}): "
              f"{page.get('page_author_name') or '(none)'} -> {args.author}")
    if args.dry_run:
        print(f"[dry-run] {len(matches)} page(s) would be re-authored. Nothing written.")
        return
    changed = sum(1 for page in matches
                  if db.update_record("PageRecord", "page_uuid", page["page_uuid"], {"page_author_name": args.author}))
    print(f"[✓] Re-authored {changed}/{len(matches)} page(s) to '{args.author}'.")
    if changed and getattr(args, "publish", False):
        cmd_publish(args)

def cmd_page_delete(args):
    db = get_db()
    target = args.uuid.strip()
    page = next((p for p in db.get_records("PageRecord") if p.get("page_uuid") == target or p.get("page_slug") == target), None)
    target_uuid = page.get("page_uuid") if page else target
    page_slug = page.get("page_slug") if page else None
    page_type = page.get("page_type", "blog") if page else "blog"
    page_cat = page.get("page_cat_name", "Uncategorized") if page else "Uncategorized"
    
    deleted = db.delete_record("PageRecord", "page_uuid", target_uuid)
    if deleted:
        pfile = os.path.join(get_pages_db_dir(), f"{target_uuid}.json")
        if os.path.exists(pfile):
            os.remove(pfile)
        if page_slug:
            build_root = Path(get_live_storage_root()) / "builds"
            cat_slug = re.sub(r'[^a-z0-9]', '-', page_cat.lower()).strip('-')
            for candidate in [
                build_root / page_type / cat_slug / page_slug,
                build_root / page_type / page_slug,
                build_root / "page" / cat_slug / page_slug,
                build_root / "article" / cat_slug / page_slug,
                build_root / "blog" / cat_slug / page_slug,
                build_root / "projects" / page_slug,
            ]:
                if candidate.exists() and candidate.is_dir():
                    shutil.rmtree(candidate, ignore_errors=True)
        print(f"Page deleted: {target_uuid}")
        if getattr(args, "publish", False):
            cmd_publish(argparse.Namespace(deploy=False, project=None))
    else:
        print(f"Page not found: {target}")

def cmd_page_info(args):
    db = get_db()
    target = args.uuid.strip()
    page = next((p for p in db.get_records("PageRecord") if p.get("page_uuid") == target or p.get("page_slug") == target), None)
    if not page:
        print(f"[!] Page not found: {target}")
        return
    uuid_str = page.get("page_uuid", "")
    print(f"Page Details & Metadata:")
    print(f"  UUID:             {uuid_str}")
    print(f"  Title:            {page.get('page_title')}")
    print(f"  Slug:             {page.get('page_slug')}")
    print(f"  Type:             {page.get('page_type')}")
    print(f"  Category:         {page.get('page_cat_name')}")
    print(f"  Author:           {page.get('page_author_name')}")
    print(f"  Created:          {page.get('page_created_at')}")
    print(f"  Featured Image:   {page.get('page_featured_img') or '(none)'}")
    print(f"  Featured Video:   {page.get('page_featured_video_url') or '(none)'}")
    print(f"  Featured Diagram: {page.get('page_featured_diagram') or '(none)'}")
    if page.get("page_external_url"):
        print(f"  External URL:     {page.get('page_external_url')}")
    
    pfile = os.path.join(get_pages_db_dir(), f"{uuid_str}.json")
    if os.path.exists(pfile):
        try:
            with open(pfile, "r", encoding="utf-8") as f:
                content_doc = json.load(f)
            field_map = BEJSONCore.bejson_core_get_field_map(content_doc)
            h_idx = field_map.get("html_body", -1)
            m_idx = field_map.get("markdown_body", -1)
            body = ""
            for row in content_doc.get("Values", []):
                if h_idx != -1 and isinstance(row[h_idx], str) and row[h_idx]:
                    body = row[h_idx]
                    break
                elif m_idx != -1 and isinstance(row[m_idx], str) and row[m_idx]:
                    body = row[m_idx]
                    break
            print(f"  Content Size:     {len(body)} chars ({len(body.splitlines())} lines)")
            snippet = body.strip()[:180].replace("\n", " ")
            if len(body) > 180:
                snippet += "..."
            print(f"  Preview:          {snippet}")
        except Exception as e:
            print(f"  Content Read Err: {e}")
    else:
        print(f"  Content File:     [MISSING: {pfile}]")

def cmd_page_import(args):
    if args.html:
        if not Path(args.html).exists():
            print(f"Error: file not found: {args.html}")
            return
        html_bytes = Path(args.html).read_bytes()
        try:
            web_dir = str(SCRIPT_PATH / "web")
            if web_dir not in sys.path:
                sys.path.insert(0, web_dir)
            from services.svc_import_pipeline import extract_from_html
            extracted_title, html_body, _ = extract_from_html(html_bytes)
            title = args.title or (extracted_title if extracted_title != "Imported Page" else "") or Path(args.html).stem
        except Exception:
            raw_text = html_bytes.decode("utf-8", errors="replace")
            body_match = re.search(r"<body[^>]*>(.*?)</body>", raw_text, re.DOTALL | re.IGNORECASE)
            html_body = body_match.group(1).strip() if body_match else raw_text
            title = args.title or Path(args.html).stem
        db = get_db()
        new_uuid = str(uuid.uuid4())
        slug = re.sub(r'[^a-z0-9]', '-', title.lower()).strip('-')
        page_type = getattr(args, "type", "page") or "page"

        existing = next((p for p in db.get_records("PageRecord") if p.get("page_slug") == slug or p.get("page_title") == title), None)
        existing_img = existing.get("page_featured_img") if existing else None
        user_featured_img = getattr(args, "featured_img", None)
        if user_featured_img:
            featured_img = user_featured_img
        elif existing_img and existing_img not in (DEFAULT_FEATURED_IMAGE, "None", "none", ""):
            featured_img = existing_img
        else:
            captured = extract_featured_image_from_content(html_body=html_body)
            featured_img = captured or find_matching_hero_asset(slug, title) or DEFAULT_FEATURED_IMAGE

        if _create_page(db, {
            "page_uuid": new_uuid, "page_title": title, "page_slug": slug,
            "page_cat_name": args.category, "page_type": page_type,
            "page_created_at": datetime.now().strftime("%Y-%m-%d"),
            "page_external_url": None, "page_author_name": _author_or_anonymous(db, args.author),
            "page_featured_img": featured_img
        }, title, html_body):
            print(f"HTML imported as page: {title} (UUID: {new_uuid})")
        else:
            print(f"Failed to import HTML: {args.html}")
    elif args.app:
        # Looks up app by UUID, creates a PageRecord row + pages_db content
        # file that embeds the app via iframe. Live write shape confirmed
        # against BEJSON_CMS_Content.py::page_new() and app_new().
        # See docs/taxonomy_remediation_plan.md.
        db = get_db()
        apps = db.get_records("StandaloneApp")
        app = next((a for a in apps if a.get("app_uuid") == args.app), None)
        if not app:
            print(f"Error: StandaloneApp not found with UUID: {args.app}")
            print("Run 'db list apps' to see available app UUIDs.")
            return
        app_name = app.get("app_name", "")
        app_slug = app.get("app_slug", "")
        app_img = app.get("app_featured_img") or ""
        page_title = args.title or f"App: {app_name}"
        new_uuid = str(uuid.uuid4())
        page_slug = re.sub(r'[^a-z0-9]', '-', page_title.lower()).strip('-')

        existing = next((p for p in db.get_records("PageRecord") if p.get("page_slug") == page_slug or p.get("page_title") == page_title), None)
        existing_img = existing.get("page_featured_img") if existing else None
        user_featured_img = getattr(args, "featured_img", None)
        if user_featured_img:
            featured_img = user_featured_img
        elif existing_img and existing_img not in (DEFAULT_FEATURED_IMAGE, "None", "none", ""):
            featured_img = existing_img
        elif app_img and app_img not in (DEFAULT_FEATURED_IMAGE, "None", "none", ""):
            featured_img = app_img
        else:
            featured_img = DEFAULT_FEATURED_IMAGE

        # Iframe embed body -- matches the live renderer's expectation for item_type="app"
        html_body = (
            f"<div class='app-embed-container'>\n"
            f"  <iframe src='/apps/{app_slug}/' "
            f"style='width:100%;height:80vh;border:none;' "
            f"title='{app_name}' loading='lazy'></iframe>\n"
            f"</div>"
        )
        if _create_page(db, {
            "page_uuid": new_uuid, "page_title": page_title,
            "page_slug": page_slug,
            "page_cat_name": args.category,
            "page_type": "app",
            "page_created_at": datetime.now().strftime("%Y-%m-%d"),
            "page_external_url": f"/apps/{app_slug}/",
            "page_author_name": _author_or_anonymous(db, args.author),
            "page_featured_img": featured_img
        }, page_title, html_body):
            print(f"App '{app_name}' imported as page: {page_title} (UUID: {new_uuid})")
            print(f"  Embed route: /apps/{app_slug}/")
        else:
            print(f"Failed to create page for app: {app_name}")
    elif getattr(args, "md", None):
        cmd_page_md_import(argparse.Namespace(
            target=args.md,
            category=getattr(args, "category", "Uncategorized"),
            author=getattr(args, "author", None),
            type=getattr(args, "type", "blog"),
            featured_img=getattr(args, "featured_img", None),
            recursive=False,
            publish=False
        ))
    else:
        print("Error: Specify --html, --app, or --md for import.")

def _import_markdown_file(db, md_path, category, author, page_type, featured_img, sync_count=True):
    """Import one Markdown file through CMSCore. Only the pure converter from
    lib_bejson_CMS_md2html is reused -- its own import_markdown_file_to_cms()
    edits pagerecord.bejson and the manifest directly, which bypasses CMSCore
    and writes a non-live content-file shape (104a/PageContent)."""
    from lib_bejson_CMS_md2html import convert_markdown_to_cms_article
    md_path = Path(md_path)
    fallback_title = md_path.stem.replace("_", " ").replace("-", " ").title()
    raw_md_text = md_path.read_text(encoding="utf-8")
    parsed = convert_markdown_to_cms_article(raw_md_text, fallback_title)
    wrapped_html = f'<article class="bejson-cms-article">\n{parsed["html_body"]}\n</article>'
    new_uuid = str(uuid.uuid4())

    existing = next((p for p in db.get_records("PageRecord") if p.get("page_slug") == parsed["slug"] or p.get("page_title") == parsed["title"]), None)
    existing_img = existing.get("page_featured_img") if existing else None

    if featured_img and featured_img != DEFAULT_FEATURED_IMAGE:
        final_featured_img = featured_img
    elif existing_img and existing_img not in (DEFAULT_FEATURED_IMAGE, "None", "none", ""):
        final_featured_img = existing_img
    elif parsed.get("featured_image"):
        final_featured_img = parsed["featured_image"]
    else:
        captured = extract_featured_image_from_content(markdown_body=raw_md_text)
        final_featured_img = captured or find_matching_hero_asset(parsed["slug"], parsed["title"]) or DEFAULT_FEATURED_IMAGE

    page_record = {
        "page_uuid": new_uuid, "page_title": parsed["title"], "page_slug": parsed["slug"],
        "page_cat_name": category, "page_type": page_type,
        "page_created_at": datetime.now().strftime("%Y-%m-%d"),
        "page_external_url": None, "page_author_name": author,
        "page_featured_img": final_featured_img,
        "page_template_key": "post.html",
    }
    if not _create_page(db, page_record, parsed["title"], wrapped_html, parsed["markdown_body"], sync_count=sync_count):
        return None
    return {"page_uuid": new_uuid, "title": parsed["title"], "slug": parsed["slug"],
            "category": category, "page_type": page_type}


def cmd_page_md_import(args):
    target = Path(args.target).resolve()
    if not target.exists():
        print(f"Error: target not found: {args.target}")
        return

    lib_dir = str(SCRIPT_PATH / "lib")
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)

    try:
        import lib_bejson_CMS_md2html  # noqa: F401 -- fail early with a clear message
    except ImportError as import_error:
        print(f"Error importing lib_bejson_CMS_md2html: {import_error}")
        return

    category = getattr(args, "category", None) or "Uncategorized"
    page_type = getattr(args, "type", None) or "blog"
    featured_img = getattr(args, "featured_img", None) or DEFAULT_FEATURED_IMAGE
    db = get_db()
    author = _author_or_anonymous(db, getattr(args, "author", None))

    if category not in {c.get("cat_name") for c in db.get_records("Category")}:
        LOGGER.warning("Category '%s' does not exist -- imported pages will not resolve to a category until it is created ('category add').", category)

    if target.is_file():
        if target.suffix.lower() != ".md":
            print(f"Error: target is not a Markdown file (.md required): {target.name}")
            return
        res = _import_markdown_file(db, target, category, author, page_type, featured_img)
        if not res:
            print(f"Failed to import Markdown file: {target.name}")
            return
        print(f"[✓] Markdown article imported: '{res['title']}' (UUID: {res['page_uuid']}) -> Category: {res['category']}, Type: {res['page_type']}")
    elif target.is_dir():
        pattern = "**/*.md" if getattr(args, "recursive", False) else "*.md"
        results = []
        for md_file in sorted(target.glob(pattern)):
            try:
                res = _import_markdown_file(db, md_file, category, author, page_type, featured_img, sync_count=False)
            except Exception as import_error:
                LOGGER.error("Error importing %s: %s", md_file.name, import_error)
                continue
            if res:
                results.append(res)
        if results:
            db.sync_manifest_count("PageRecord")
        print(f"\n[✓] Batch imported {len(results)} Markdown article(s) into CMS:")
        for res in results:
            print(f"  - '{res['title']}' (UUID: {res['page_uuid']}) [{res['page_type']}]")
    else:
        print(f"Error: invalid target: {target}")
        return

    if getattr(args, "publish", False):
        print("\nTriggering static site publish...")
        try:
            web_dir = str(SCRIPT_PATH / "web")
            if web_dir not in sys.path:
                sys.path.insert(0, web_dir)
            from services.svc_site_builder import SiteBuildManager as _SiteBuildManager
            _execute = lambda: _SiteBuildManager().run_build()
            _execute()
            print("[✓] Static site successfully republished.")
        except Exception as err:
            print(f"Warning: Static site build error: {err}")

def cmd_author_add(args):
    # Live AuthorProfile schema (author_display_name, author_bio,
    # author_avatar_url) has no UUID field -- the name IS the key, matching BEJSON_CMS_ProfileManager.py.
    db = get_db()
    existing = next((a for a in db.get_records("AuthorProfile") if a.get("author_display_name") == args.name), None)
    if existing:
        print(f"Error: an author named '{args.name}' already exists.")
        return
    if _checked_add(db, "AuthorProfile", {"author_display_name": args.name, "author_bio": args.bio or "", "author_avatar_url": args.image or ""}):
        print(f"Author added: {args.name}")
    else:
        print(f"Failed to add author: {args.name}")

def cmd_author_update(args):
    db = get_db()
    updates = {}
    if args.bio is not None: updates["author_bio"] = args.bio
    if args.image is not None: updates["author_avatar_url"] = args.image
    if db.update_record("AuthorProfile", "author_display_name", args.name, updates):
        print(f"Author updated: {args.name}")
    else:
        print(f"Author not found: {args.name}")

def cmd_author_delete(args):
    db = get_db()
    if db.delete_record("AuthorProfile", "author_display_name", args.name):
        print(f"Author deleted: {args.name}")
    else:
        print(f"Author not found: {args.name}")

def cmd_author_list(args):
    db = get_db()
    print(json.dumps(db.get_records("AuthorProfile"), indent=2))

def cmd_author_info(args):
    db = get_db()
    target = args.name.strip()
    author = next((a for a in db.get_records("AuthorProfile") if a.get("author_display_name") == target), None)
    if not author:
        print(f"Author not found: {target}")
        return
    pages = [p for p in db.get_records("PageRecord") if p.get("page_author_name") == author.get("author_display_name")]
    print(f"Author Details:")
    print(f"  Name:             {author.get('author_display_name')}")
    print(f"  Bio:              {author.get('author_bio') or '(none)'}")
    print(f"  Avatar:           {author.get('author_avatar_url') or '(none)'}")
    print(f"  Published Pages:  {len(pages)}")
    for p in pages:
        print(f"    - [{p.get('page_type')}] {p.get('page_title')} ({p.get('page_slug')})")

def cmd_category_add(args):
    db = get_db()
    if getattr(args, "desc", None) or getattr(args, "type", None):
        print("Note: --desc/--type are not supported by the live Category schema "
              "(cat_name, cat_slug only) -- ignored.")
    slug = getattr(args, "slug", None) or re.sub(r'[^a-z0-9]', '-', args.name.lower()).strip('-')
    existing = next((c for c in db.get_records("Category") if c.get("cat_slug") == slug), None)
    if existing:
        print(f"Error: a category with slug '{slug}' already exists.")
        return
    if _checked_add(db, "Category", {"cat_name": args.name, "cat_slug": slug}):
        print(f"Category added: {args.name} ({slug})")
        if getattr(args, "publish", False):
            cmd_publish(args)
    else:
        print(f"Failed to add category: {args.name}")

def cmd_category_update(args):
    db = get_db()
    if db.update_record("Category", "cat_slug", args.slug, {"cat_name": args.name}):
        print(f"Category updated: {args.slug} -> {args.name}")
    else:
        print(f"Category not found: {args.slug}")

def cmd_category_delete(args):
    db = get_db()
    if db.delete_record("Category", "cat_slug", args.slug):
        print(f"Category deleted: {args.slug}")
    else:
        print(f"Category not found: {args.slug}")

def cmd_category_list(args):
    db = get_db()
    print(json.dumps(db.get_records("Category"), indent=2))

def cmd_category_info(args):
    db = get_db()
    target = args.name.strip()
    cat = next((c for c in db.get_records("Category") if c.get("cat_name") == target or c.get("cat_slug") == target), None)
    if not cat:
        print(f"Category not found: {target}")
        return
    pages = [p for p in db.get_records("PageRecord") if p.get("page_cat_name") == cat.get("cat_name")]
    print(f"Category Details:")
    print(f"  Name:             {cat.get('cat_name')}")
    print(f"  Slug:             {cat.get('cat_slug')}")
    print(f"  Assigned Pages:   {len(pages)}")
    for p in pages:
        print(f"    - [{p.get('page_type')}] {p.get('page_title')} ({p.get('page_slug')})")

def cmd_nav_add(args):
    db = get_db()
    if args.order:
        print("Note: --order is not supported by the live NavLink schema (nav_display_label, nav_target_url only) -- ignored.")
    if _checked_add(db, "NavLink", {"nav_display_label": args.label, "nav_target_url": args.url}):
        print(f"Nav link added: {args.label}")
    else:
        print(f"Failed to add nav link: {args.label}")

def cmd_nav_update(args):
    db = get_db()
    existing = next((n for n in db.get_records("NavLink") if n.get("nav_display_label") == args.label), None)
    if not existing:
        print(f"Nav link not found: {args.label}")
        return
    updates = {}
    if getattr(args, "new_label", None):
        updates["nav_display_label"] = args.new_label.strip()
    if getattr(args, "url", None):
        updates["nav_target_url"] = args.url.strip()
    if updates:
        if db.update_record("NavLink", "nav_display_label", args.label, updates):
            print(f"[✓] Nav link updated: {args.label}")
            if getattr(args, "publish", False):
                cmd_publish(argparse.Namespace(deploy=False, project=None))
        else:
            print(f"[!] Failed to update nav link: {args.label}")
    else:
        print("No updates specified.")

def cmd_nav_delete(args):
    db = get_db()
    if db.delete_record("NavLink", "nav_display_label", args.label):
        print(f"Nav link deleted: {args.label}")
    else:
        print(f"Nav link not found: {args.label}")

def cmd_nav_list(args):
    db = get_db()
    print(json.dumps(db.get_records("NavLink"), indent=2))

def cmd_nav_info(args):
    db = get_db()
    existing = next((n for n in db.get_records("NavLink") if n.get("nav_display_label") == args.label), None)
    if not existing:
        print(f"Nav link not found: {args.label}")
        return
    print(f"Nav Link Details:")
    print(f"  Label:            {existing.get('nav_display_label')}")
    print(f"  Target URL:       {existing.get('nav_target_url')}")

def cmd_ad_add(args):
    db = get_db()
    ad_uid = str(uuid.uuid4())
    if _checked_add(db, "AdUnit", {
        "ad_uuid": ad_uid, "ad_name": args.name, "ad_banner_url": args.img,
        "ad_target_url": args.link, "ad_zone": args.zone, "ad_active": not args.inactive
    }):
        print(f"Ad added: {args.name} (UUID: {ad_uid})")
    else:
        print(f"Failed to add ad: {args.name}")

def cmd_ad_update(args):
    db = get_db()
    if db.update_record("AdUnit", "ad_uuid", args.uuid, {
        "ad_name": args.name, "ad_banner_url": args.img, "ad_target_url": args.link,
        "ad_zone": args.zone, "ad_active": not args.inactive
    }):
        print(f"Ad updated: {args.uuid}")
    else:
        print(f"Ad not found: {args.uuid}")

def cmd_ad_delete(args):
    db = get_db()
    if db.delete_record("AdUnit", "ad_uuid", args.uuid):
        print(f"Ad deleted: {args.uuid}")
    else:
        print(f"Ad not found: {args.uuid}")

def cmd_ad_list(args):
    db = get_db()
    print(json.dumps(db.get_records("AdUnit"), indent=2))

def cmd_asset_add(args):
    src = Path(args.file)
    if not src.exists() or not src.is_file():
        print(f"Error: file not found: {src}")
        return

    assets_dir = Path(get_live_assets_dir())
    assets_dir.mkdir(parents=True, exist_ok=True)
    db = get_db()

    ext = src.suffix.lower()
    if ext in (".json", ".bejson", ".html"):
        from lib_bejson_CMS_diagrams import cms_diagrams_validate_file
        validation = cms_diagrams_validate_file(str(src))
        if not validation.get("valid") or not validation.get("diagram"):
            errs = "; ".join(validation.get("errors", []))
            print(f"Error: Diagram validation failed for '{src.name}': {errs}")
            return
        remediated_json = json.dumps(validation["diagram"], indent=2)
        remediated_bytes = remediated_json.encode("utf-8")
        file_hash = hashlib.sha256(remediated_bytes).hexdigest()
        existing = next((a for a in db.get_records("MediaAsset") if a.get("asset_file_hash") == file_hash), None)
        if existing:
            print(f"Diagram already registered (dedup by hash): {existing.get('asset_filename')} ('{existing.get('asset_original_name')}')")
            return
        dest_name = f"{uuid.uuid4()}.diag.json"
        dest = assets_dir / dest_name
        dest.write_bytes(remediated_bytes)
        file_size = len(remediated_bytes)
        mime_type = "application/vnd.bejson.diagram+json"
        if _checked_add(db, "MediaAsset", {
            "asset_filename": dest_name, "asset_original_name": src.name, "asset_file_hash": file_hash,
            "asset_file_size": file_size, "asset_mime_type": mime_type,
            "asset_uploaded_at": datetime.now(timezone.utc).isoformat()
        }, sync_count=False):
            db.sync_manifest_count("MediaAsset")
            diag_obj = validation.get("diagram") or {}
            print(f"[✓] Diagram validated & imported: {dest_name} (Original: {src.name})")
            print(f"    Format:      {validation.get('detected_format')}")
            print(f"    Title:       {diag_obj.get('name')}")
            print(f"    Stats:       {validation.get('shape_count', 0)} shapes, {validation.get('connector_count', 0)} connectors, {validation.get('territory_count', 0)} territories")
        else:
            print(f"Failed to register diagram asset: {src.name}")
            dest.unlink(missing_ok=True)
        return

    dest = assets_dir / src.name
    file_hash = hashlib.sha256(src.read_bytes()).hexdigest()
    if dest.exists():
        if src.resolve() == dest.resolve():
            existing = next((a for a in db.get_records("MediaAsset") if a.get("asset_filename") == dest.name or a.get("asset_file_hash") == file_hash), None)
            if existing and not getattr(args, "force", False):
                print(f"Asset '{dest.name}' is already registered in MediaAsset.")
                return
            file_size = dest.stat().st_size
            mime_type = mimetypes.guess_type(str(dest))[0] or "application/octet-stream"
            if existing:
                db.update_record("MediaAsset", "asset_filename", dest.name, {
                    "asset_file_hash": file_hash, "asset_file_size": file_size,
                    "asset_mime_type": mime_type, "asset_uploaded_at": datetime.now(timezone.utc).isoformat()
                })
                print(f"Asset record updated in place: {dest.name} ({file_size} bytes, {mime_type})")
            elif _checked_add(db, "MediaAsset", {
                "asset_filename": dest.name, "asset_original_name": dest.name, "asset_file_hash": file_hash,
                "asset_file_size": file_size, "asset_mime_type": mime_type,
                "asset_uploaded_at": datetime.now(timezone.utc).isoformat()
            }, sync_count=False):
                db.sync_manifest_count("MediaAsset")
                print(f"Asset registered in place: {dest.name} ({file_size} bytes, {mime_type})")
            else:
                print(f"Failed to register asset: {dest.name}")
            return
        elif not getattr(args, "force", False):
            print(f"Error: an asset named '{src.name}' already exists -- pass --force to overwrite, or rename the source file.")
            return

    if not getattr(args, "force", False) and any(a.get("asset_file_hash") == file_hash for a in db.get_records("MediaAsset")):
        print(f"Error: a file with identical content is already registered (dedup by hash) -- not adding '{src.name}'.")
        return

    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    file_size = dest.stat().st_size
    mime_type = mimetypes.guess_type(str(dest))[0] or "application/octet-stream"

    existing_rec = next((a for a in db.get_records("MediaAsset") if a.get("asset_filename") == dest.name), None)
    if existing_rec:
        db.update_record("MediaAsset", "asset_filename", dest.name, {
            "asset_file_hash": file_hash, "asset_file_size": file_size,
            "asset_mime_type": mime_type, "asset_uploaded_at": datetime.now(timezone.utc).isoformat()
        })
        print(f"Asset overwritten & updated: {dest.name} ({file_size} bytes, {mime_type})")
    elif _checked_add(db, "MediaAsset", {
        "asset_filename": dest.name, "asset_original_name": src.name, "asset_file_hash": file_hash,
        "asset_file_size": file_size, "asset_mime_type": mime_type,
        "asset_uploaded_at": datetime.now(timezone.utc).isoformat()
    }, sync_count=False):
        db.sync_manifest_count("MediaAsset")
        print(f"Asset added: {dest.name} ({file_size} bytes, {mime_type})")
    else:
        print(f"Failed to register asset: {src.name}")
        dest.unlink(missing_ok=True)

def cmd_diagram_validate(args):
    from lib_bejson_CMS_diagrams import cms_diagrams_validate_file
    result = cms_diagrams_validate_file(args.file)
    diag_obj = result.get("diagram") or {}
    report = {
        "valid": result.get("valid"),
        "detected_format": result.get("detected_format"),
        "title": diag_obj.get("name"),
        "shape_count": result.get("shape_count", 0),
        "connector_count": result.get("connector_count", 0),
        "territory_count": result.get("territory_count", 0),
        "errors": result.get("errors"),
        "warnings": result.get("warnings"),
    }
    print(json.dumps(report, indent=2))

def cmd_diagram_import(args):
    cmd_asset_add(args)

def cmd_diagram_list(args):
    db = get_db()
    diagrams = [
        a for a in db.get_records("MediaAsset")
        if a.get("asset_mime_type") == "application/vnd.bejson.diagram+json"
        or str(a.get("asset_filename", "")).endswith(".diag.json")
    ]
    print(json.dumps(diagrams, indent=2))

def cmd_asset_delete(args):
    db = get_db()
    if db.delete_record("MediaAsset", "asset_filename", args.asset_filename):
        assets_dir = Path(get_live_assets_dir())
        (assets_dir / args.asset_filename).unlink(missing_ok=True)
        print(f"Asset deleted: {args.asset_filename}")
    else:
        print(f"Asset not found: {args.asset_filename}")

def cmd_asset_add_external(args):
    db = get_db()
    muuid = str(uuid.uuid4())
    if _checked_add(db, "ExternalMedia", {
        "extmedia_uuid": muuid, "extmedia_name": args.name, "extmedia_type": args.type,
        "extmedia_url": args.url, "extmedia_created_at": datetime.now(timezone.utc).isoformat()
    }):
        print(f"External media added: {muuid} ({args.type}) -> {args.url}")
    else:
        print(f"Failed to add external media: {args.name}")

def cmd_asset_delete_external(args):
    db = get_db()
    if db.delete_record("ExternalMedia", "extmedia_uuid", args.uuid):
        print(f"External media deleted: {args.uuid}")
    else:
        print(f"External media not found: {args.uuid}")

def cmd_asset_list_external(args):
    db = get_db()
    print(json.dumps(db.get_records("ExternalMedia"), indent=2))

def cmd_asset_optimize(args):
    """Reimplemented against live data (storage/mfdb/assets/ + CMSCore).
    Converts PNG assets to WebP, updates live MediaAsset rows, then patches
    any pages_db/<uuid>.json content files that reference the old filename.
    Verified to match the live write contract -- no positional indexing, all
    reads via Field Map Cache. See docs/remediation_checklist.md Issue 1.
    """
    try:
        from PIL import Image
    except ImportError:
        print("Error: Pillow library not found. Install with: pip install pillow")
        return

    dry_run = getattr(args, 'dry_run', False)
    assets_dir = Path(get_live_assets_dir())
    if not assets_dir.exists():
        print(f"Error: live assets directory not found: {assets_dir}")
        return

    db = get_db()
    assets = db.get_records("MediaAsset")
    pngs = [a for a in assets if a.get("asset_filename", "").lower().endswith(".png")]

    if not pngs:
        print("No PNG assets found in live MediaAsset registry.")
        return

    print(f"Found {len(pngs)} PNG asset(s) to optimize{' (dry run)' if dry_run else ''}.")
    updated_names = {}  # old_filename -> new_filename

    for asset in pngs:
        old_name = asset.get("asset_filename", "")
        new_name = old_name.rsplit(".", 1)[0] + ".webp"
        old_path = assets_dir / old_name
        new_path = assets_dir / new_name

        if not old_path.exists():
            print(f"  SKIP {old_name}: source file not found on disk")
            continue
        if new_path.exists():
            print(f"  SKIP {old_name}: {new_name} already exists")
            continue
        if dry_run:
            print(f"  DRY-RUN: would convert {old_name} -> {new_name}")
            updated_names[old_name] = new_name
            continue

        # Convert via Pillow
        try:
            img = Image.open(old_path)
            img.save(new_path, "webp")
            webp_size = new_path.stat().st_size
            if webp_size == 0:
                raise IOError(f"WebP conversion produced a 0-byte file: {new_name}")
        except Exception as e:
            print(f"  FAIL {old_name}: {e}")
            new_path.unlink(missing_ok=True)
            continue

        # Compute new hash
        new_hash = hashlib.sha256(new_path.read_bytes()).hexdigest()

        # Update live MediaAsset row (Field Map Cache, no positional indexing)
        updated = db.update_record("MediaAsset", "asset_filename", old_name, {
            "asset_filename": new_name,
            "asset_mime_type": "image/webp",
            "asset_file_size": webp_size,
            "asset_file_hash": new_hash
        })
        if not updated:
            print(f"  FAIL {old_name}: could not update MediaAsset row -- WebP file written but NOT registered. Remove {new_name} manually.")
            continue

        # Remove old PNG
        old_path.unlink(missing_ok=True)
        updated_names[old_name] = new_name
        print(f"  OK {old_name} -> {new_name} ({webp_size} bytes)")

    if not updated_names:
        print("No assets converted.")
        return

    # Uses Field Map Cache lookups -- no positional indexing (BEJSON Core Mandate).
    pages_dir = Path(get_pages_db_dir())
    patched_pages = 0
    for pfile in pages_dir.glob("*.json"):
        try:
            with open(pfile, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            field_map = BEJSONCore.bejson_core_get_field_map(data)
            h_idx = field_map.get("html_body", -1)
            m_idx = field_map.get("markdown_body", -1)
            changed = False
            for row in data.get("Values", []):
                if h_idx != -1 and isinstance(row[h_idx], str):
                    for old, new in updated_names.items():
                        if old in row[h_idx]:
                            row[h_idx] = row[h_idx].replace(old, new)
                            changed = True
                if m_idx != -1 and isinstance(row[m_idx], str):
                    for old, new in updated_names.items():
                        if old in row[m_idx]:
                            row[m_idx] = row[m_idx].replace(old, new)
                            changed = True
            if changed and not dry_run:
                tmp = str(pfile) + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, indent=2)
                os.replace(tmp, str(pfile))
                patched_pages += 1
            elif changed and dry_run:
                print(f"  DRY-RUN: would patch references in {pfile.name}")
                patched_pages += 1
        except Exception as e:
            print(f"  WARNING: could not scan {pfile.name}: {e}")

    # Update PageRecord.page_featured_img references in pagerecord.bejson
    for page in db.get_records("PageRecord"):
        current_img = page.get("page_featured_img")
        if current_img in updated_names:
            if not dry_run:
                db.update_record("PageRecord", "page_uuid", page["page_uuid"], {
                    "page_featured_img": updated_names[current_img]
                })
            print(f"  OK updated page '{page.get('page_title')}' featured_img: {current_img} -> {updated_names[current_img]}")

    # Update StandaloneApp.app_featured_img references in standaloneapp.bejson
    for app in db.get_records("StandaloneApp"):
        current_img = app.get("app_featured_img")
        if current_img in updated_names:
            if not dry_run:
                db.update_record("StandaloneApp", "app_uuid", app["app_uuid"], {
                    "app_featured_img": updated_names[current_img]
                })
            print(f"  OK updated app '{app.get('app_name')}' app_featured_img: {current_img} -> {updated_names[current_img]}")

    print(f"Done. Converted {len(updated_names)} asset(s). Updated references in {patched_pages} page content file(s).")

def cmd_app_add(args):
    # Live StandaloneApp schema has no 'category' field (confirmed against
    # app_new() in BEJSON_CMS_Content.py) -- dropped, matching category.md
    # convention used elsewhere in this remediation.
    if args.category:
        print("Note: --category is not supported by the live StandaloneApp schema -- ignored.")
    db = get_db()
    new_uuid = str(uuid.uuid4())
    slug = re.sub(r'[^a-z0-9]', '-', args.name.lower()).strip('-')
    entry_file = args.entry or "index.html"
    if args.entry:
        # Matches app_new(): a real entry file must live under
        # storage/mfdb/standalone_apps/<uuid>/ for the app to actually load.
        src = Path(args.entry)
        if not src.exists():
            print(f"Error: entry file not found: {src}")
            return
        app_dir = Path(get_live_apps_dir()) / new_uuid
        app_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, app_dir / src.name)
        entry_file = src.name
    if _checked_add(db, "StandaloneApp", {
        "app_uuid": new_uuid, "app_name": args.name, "app_slug": slug,
        "app_description": args.desc or "", "app_entry_file": entry_file, "app_featured_img": args.image or ""
    }):
        print(f"App created: {args.name} (UUID: {new_uuid})")
    else:
        print(f"Failed to create app: {args.name}")

def cmd_app_delete(args):
    db = get_db()
    if db.delete_record("StandaloneApp", "app_uuid", args.uuid):
        app_dir = Path(get_live_apps_dir()) / args.uuid
        if app_dir.exists():
            shutil.rmtree(app_dir, ignore_errors=True)
        print(f"App deleted: {args.uuid}")
    else:
        print(f"App not found: {args.uuid}")

def cmd_app_list(args):
    db = get_db()
    print(json.dumps(db.get_records("StandaloneApp"), indent=2))

def cmd_app_update(args):
    db = get_db()
    target = args.uuid.strip()
    app = next((a for a in db.get_records("StandaloneApp") if a.get("app_uuid") == target or a.get("app_slug") == target), None)
    if not app:
        print(f"App not found: {target}")
        return
    uuid_str = app.get("app_uuid")
    updates = {}
    if getattr(args, "name", None):
        updates["app_name"] = args.name.strip()
        updates["app_slug"] = re.sub(r'[^a-z0-9]', '-', args.name.lower()).strip('-')
    if getattr(args, "desc", None) is not None:
        updates["app_description"] = args.desc.strip()
    if getattr(args, "image", None) is not None:
        updates["app_featured_img"] = args.image.strip()
    if getattr(args, "entry", None):
        src = Path(args.entry)
        if not src.exists():
            print(f"Error: entry file not found: {src}")
            return
        app_dir = Path(get_live_apps_dir()) / uuid_str
        app_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, app_dir / src.name)
        updates["app_entry_file"] = src.name
    if updates:
        if db.update_record("StandaloneApp", "app_uuid", uuid_str, updates):
            print(f"[✓] App updated: {uuid_str}")
            if getattr(args, "publish", False):
                cmd_publish(argparse.Namespace(deploy=False, project=None))
        else:
            print(f"[!] Failed to update app: {uuid_str}")
    else:
        print("No updates specified.")

def cmd_app_info(args):
    db = get_db()
    target = args.uuid.strip()
    app = next((a for a in db.get_records("StandaloneApp") if a.get("app_uuid") == target or a.get("app_slug") == target), None)
    if not app:
        print(f"App not found: {target}")
        return
    uuid_str = app.get("app_uuid")
    print(f"Standalone App Details:")
    print(f"  UUID:             {uuid_str}")
    print(f"  Name:             {app.get('app_name')}")
    print(f"  Slug:             {app.get('app_slug')}")
    print(f"  Description:      {app.get('app_description') or '(none)'}")
    print(f"  Entry File:       {app.get('app_entry_file')}")
    print(f"  Featured Image:   {app.get('app_featured_img') or '(none)'}")
    app_dir = Path(get_live_apps_dir()) / uuid_str
    print(f"  Directory:        {app_dir} ({'exists' if app_dir.exists() else 'missing'})")
    linking = [p for p in db.get_records("PageRecord") if p.get("page_type") == "app" and (uuid_str in str(p.get("page_external_url", "")) or app.get("app_slug", "") in str(p.get("page_slug", "")))]
    print(f"  Linked Pages ({len(linking)}):")
    for lp in linking:
        print(f"    - [{lp.get('page_uuid')}] {lp.get('page_title')} ({lp.get('page_slug')})")

# Bootstrap data that the live site requires to function.
# Matches BEJSON_CMS_System.py's ensure_uncategorized_exists() and the
# default SiteConfig keys expected by Publisher + Admin UI.
_BOOTSTRAP_CATEGORIES = [
    {"cat_name": "Uncategorized", "cat_slug": "uncategorized"}
]
_BOOTSTRAP_SITE_CONFIG = [
    {"sys_key": "title",       "sys_value": "My BEJSON Site"},
    {"sys_key": "description", "sys_value": "A BEJSON CMS powered site"},
    {"sys_key": "creator",     "sys_value": "Admin"},
    {"sys_key": "base_url",    "sys_value": "https://example.com"},
]

def _bootstrap_live_schema(db):
    """Seed the minimal records required for the live CMS to operate.
    Called after a factory reset wipes storage/mfdb/.
    Must match the self-heal logic in BEJSON_CMS_System.py (confirmed).
    """
    for cat in _BOOTSTRAP_CATEGORIES:
        _checked_add(db, "Category", cat)
    for cfg in _BOOTSTRAP_SITE_CONFIG:
        _checked_add(db, "SiteConfig", cfg)
    _ensure_anonymous_author(db)
    print("Schema bootstrapped: Uncategorized category + default SiteConfig written.")

def cmd_reset(args):
    """Live factory reset -- wipes storage/mfdb/ (site_master, pages_db,
    assets, standalone_apps), takes a mandatory safety backup first, and
    re-bootstraps the minimum schema the live CMS needs to run.
    Decision recorded: docs/remediation_checklist.md Issue 4.
    """
    storage_root  = get_live_storage_root()
    mfdb_root     = os.path.join(storage_root, "mfdb")
    live_manifest = get_live_manifest_path()

    if not os.path.exists(mfdb_root):
        print(f"Error: live data directory not found: {mfdb_root}")
        return

    print("=" * 60)
    print(" BEJSON CMS -- LIVE FACTORY RESET")
    print("=" * 60)
    print()
    print("This will PERMANENTLY delete all live site data:")
    for sub in _LIVE_BACKUP_DIRS:
        sub_path = os.path.join(mfdb_root, sub)
        if os.path.isdir(sub_path):
            print(f"  - {sub_path}")
    print()
    print("A mandatory safety backup will be taken first.")
    print()

    confirm1 = input("Type 'RESET' to confirm you want to wipe all live data: ").strip()
    if confirm1 != "RESET":
        print("Reset cancelled.")
        return

    confirm2 = input("Type 'YES I AM SURE' to proceed (this is irreversible without the backup): ").strip()
    if confirm2 != "YES I AM SURE":
        print("Reset cancelled.")
        return

    # Step 1: mandatory safety backup
    print()
    print("Step 1/3: Taking mandatory safety backup before wiping...")
    cmd_backup(argparse.Namespace(dir=os.path.join(storage_root, "exports")))

    # Step 2: snapshot live schema blueprint BEFORE wiping (anti-regression guard)
    web_dir = str(SCRIPT_PATH / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    from domain.dom_schema_blueprint import snapshot_live_schema_to_blueprint, verify_reset_schema_parity
    pre_wipe_blueprint = snapshot_live_schema_to_blueprint()

    print()
    print("Step 2/3: Wiping live data...")
    for sub in _LIVE_BACKUP_DIRS:
        sub_path = os.path.join(mfdb_root, sub)
        if os.path.isdir(sub_path):
            shutil.rmtree(sub_path)
            print(f"  Deleted: {sub_path}")
    # Also wipe builds/ and tmp/html_imports for parity with the web reset
    # (BEJSON_CMS_System.py factory_reset_confirm()) -- NOT exports/, since
    # that's where the mandatory safety backup taken in Step 1 just landed;
    # wiping it here would destroy the very backup this reset just made.
    for extra in ("builds", os.path.join("tmp", "html_imports")):
        extra_path = os.path.join(storage_root, extra)
        if os.path.isdir(extra_path):
            shutil.rmtree(extra_path)
            print(f"  Deleted: {extra_path}")
    os.makedirs(os.path.join(storage_root, "tmp", "html_imports"), exist_ok=True)
    # Remove the site master manifest so CMSCore recreates it fresh
    site_master_dir = os.path.join(mfdb_root, "site_master")
    os.makedirs(site_master_dir, exist_ok=True)
    os.makedirs(os.path.join(mfdb_root, "pages_db"), exist_ok=True)
    os.makedirs(os.path.join(mfdb_root, "assets"), exist_ok=True)
    os.makedirs(os.path.join(mfdb_root, "assets", "_thumbs"), exist_ok=True)
    os.makedirs(os.path.join(mfdb_root, "standalone_apps"), exist_ok=True)
    os.makedirs(os.path.join(storage_root, "builds"), exist_ok=True)

    # Step 3: bootstrap minimum schema
    print()
    print("Step 3/3: Re-bootstrapping live schema...")
    web_dir = str(SCRIPT_PATH / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    from services.svc_system_lifecycle import (
        init_master_db,
        migrate_db,
        ensure_uncategorized_category,
        seed_default_site_config,
        seed_default_brand_and_author,
    )
    init_master_db()
    migrate_db()
    ensure_uncategorized_category()
    seed_default_site_config()
    seed_default_brand_and_author()
    try:
        from lib_bejson_CMS_bks_blog_jobs import cms_bks_bootstrap
        cms_bks_bootstrap(SCRIPT_PATH.parent)
    except Exception:
        pass
    parity_issues = verify_reset_schema_parity(pre_wipe_blueprint)
    if parity_issues:
        print(f"WARNING: Schema parity issues detected after reset: {parity_issues}")
    snapshot_live_schema_to_blueprint()
    db = get_db()
    _bootstrap_live_schema(db)

    print()
    print("Factory reset complete. Live site is now empty with default schema.")
    print("Your pre-reset data is in the safety backup under:")
    print(f"  {os.path.join(storage_root, 'exports')}")

_LIVE_BACKUP_DIRS = ["site_master", "pages_db", "assets", "standalone_apps", "bks_jobs"]

def cmd_backup(args):
    # Real live-data backup: zips storage/mfdb/{site_master,pages_db,assets,
    # standalone_apps} -- the same directories the 5 Flask apps read/write.
    storage_root = get_live_storage_root()
    mfdb_root = os.path.join(storage_root, "mfdb")
    backup_dir = args.dir or os.path.join(storage_root, "exports")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(backup_dir, f"BEJSON_CMS_live_backup_{ts}.zip")
    print(f"Creating live-data backup: {out_path}")
    file_count = 0
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sub in _LIVE_BACKUP_DIRS:
            src_dir = os.path.join(mfdb_root, sub)
            if not os.path.isdir(src_dir):
                continue
            for root, _, files in os.walk(src_dir):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    arcname = os.path.join("mfdb", os.path.relpath(fpath, mfdb_root))
                    zf.write(fpath, arcname)
                    file_count += 1
    print(f"Backup created successfully: {out_path} ({file_count} files)")

def cmd_restore(args):
    if not Path(args.file).exists():
        print(f"Error: Backup file not found: {args.file}")
        return
    storage_root = get_live_storage_root()
    mfdb_root = os.path.join(storage_root, "mfdb")
    print("WARNING: this will overwrite live site data currently served by")
    print("all 5 Flask apps (storage/mfdb/site_master, pages_db, assets, standalone_apps).")
    if input(f"Restore from {args.file}? (y/N): ").lower() != 'y':
        print("Restore cancelled.")
        return

    # Automatic safety backup first -- never overwrite live data without
    # a way back out, per Golden Rule discretion on destructive operations.
    print("Taking an automatic safety backup of current live data first...")
    cmd_backup(argparse.Namespace(dir=os.path.join(storage_root, "exports")))

    with zipfile.ZipFile(args.file, "r") as zf:
        names = zf.namelist()
        if not any(n.startswith("mfdb/") for n in names):
            print("Error: this zip doesn't look like a live-data backup from "
                  "'cms-manage.py backup' (no mfdb/ prefix found) -- refusing to restore.")
            return
        try:
            safe_extract_zip(zf, storage_root)
        except ValueError as e:
            print(f"Error: restore rejected -- {e}")
            print("This zip contains a member that would extract outside the storage root.")
            return
    print("Restore complete.")

def _apply_validated_config_kv(db, key: str, value: str) -> tuple[bool, str]:
    from infra.inf_config import SITE_CONFIG_SCHEMA_MAP, set_site_config_value
    from domain.dom_skeleton_engine import DEFAULT_SKELETON_SITE_CONFIG, save_skeleton_config
    from domain.dom_theme_engine import ensure_default_stylesheets, list_stylesheets
    from infra.inf_paths import get_default_paths

    paths = get_default_paths()
    if key == "active_stylesheet":
        ensure_default_stylesheets(paths.styles_dir)
        allowed = list_stylesheets(paths.styles_dir)
        if value not in allowed:
            return False, f"Invalid stylesheet '{value}'. Available: {', '.join(allowed)}"
        set_site_config_value(db, key, value)
        return True, f"Config set: {key} = {value}"

    if key in DEFAULT_SKELETON_SITE_CONFIG:
        ok, msg = save_skeleton_config({key: value}, db=db, paths=paths)
        return ok, (f"Config set: {key} = {value}" if ok else msg)

    schema_entry = SITE_CONFIG_SCHEMA_MAP.get(key)
    if schema_entry and schema_entry.get("choices") and value not in schema_entry["choices"]:
        return False, f"Invalid value '{value}' for {key}. Allowed: {', '.join(schema_entry['choices'])}"

    set_site_config_value(db, key, value)
    if key == "title":
        set_site_config_value(db, "site_name", value)
    return True, f"Config set: {key} = {value}"

def cmd_config_set(args):
    db = get_db()
    if getattr(args, "desc", None):
        print("Note: --desc is not supported by the live SiteConfig schema (sys_key, sys_value only) -- ignored.")
    ok, msg = _apply_validated_config_kv(db, args.key, args.value)
    print(msg if ok else f"Error: {msg}")

def cmd_config_set_many(args):
    db = get_db()
    for pair in (args.pairs or []):
        if "=" not in pair:
            print(f"Error: expected KEY=VALUE format, got '{pair}'")
            continue
        k, v = pair.split("=", 1)
        ok, msg = _apply_validated_config_kv(db, k.strip(), v.strip())
        print(msg if ok else f"Error: {msg}")

def cmd_config_list(args):
    from infra.inf_config import get_effective_site_config, get_site_config_map, is_secret_config_key
    db = get_db()
    data = get_effective_site_config(db) if getattr(args, "all", False) else get_site_config_map(db)
    if not getattr(args, "show_secrets", False):
        data = {k: ("<REDACTED>" if (is_secret_config_key(k) and v and not str(v).startswith("ENV:")) else v) for k, v in data.items()}
    print(json.dumps(data, indent=2))

def cmd_config_schema(args):
    from infra.inf_config import SITE_CONFIG_SCHEMA, SITE_CONFIG_SECTIONS, get_effective_site_config
    from domain.dom_skeleton_engine import SKELETON_SLOT_DEFINITIONS, list_slot_skeleton_options
    from domain.dom_theme_engine import ensure_default_stylesheets, list_stylesheets
    from infra.inf_paths import get_default_paths

    db = get_db()
    paths = get_default_paths()
    effective = get_effective_site_config(db)
    ensure_default_stylesheets(paths.styles_dir)
    stylesheets = list_stylesheets(paths.styles_dir)

    enriched = []
    for item in SITE_CONFIG_SCHEMA:
        row = dict(item)
        row["current"] = effective.get(item["key"], item.get("default", ""))
        if item["type"] == "stylesheet":
            row["choices"] = stylesheets
        elif item["type"] == "skeleton" and item["key"] in SKELETON_SLOT_DEFINITIONS:
            row["choices"] = list_slot_skeleton_options(item["key"], skel_dir=paths.templates_dir)
        enriched.append(row)

    if getattr(args, "json", False):
        print(json.dumps(enriched, indent=2))
        return

    for sec_id, sec_title in SITE_CONFIG_SECTIONS:
        print(f"\n=== {sec_title} ===")
        for row in enriched:
            if row["section"] != sec_id:
                continue
            choices = f" | options: {', '.join(row['choices'])}" if row.get("choices") else ""
            print(f"  {row['key']} = {row['current']!r}{choices}")
            print(f"      {row['description']}")

def cmd_config_ports(args):
    from infra.inf_config import get_service_ports, set_service_port
    if getattr(args, "set_pairs", None):
        for pair in args.set_pairs:
            if "=" not in pair:
                print(f"Error: expected PORT_KEY=PORT_NUM, got '{pair}'")
                continue
            k, v = pair.split("=", 1)
            ok, msg = set_service_port(k.strip(), v.strip())
            print(msg if ok else f"Error: {msg}")
    print(json.dumps(get_service_ports(), indent=2))

def cmd_config_delete(args):
    db = get_db()
    if db.delete_record("SiteConfig", "sys_key", args.key):
        print(f"Config deleted: {args.key}")
    else:
        print(f"Config key not found: {args.key}")

def cmd_config_get(args):
    from infra.inf_config import SITE_CONFIG_SCHEMA_MAP
    db = get_db()
    recs = db.get_records("SiteConfig")
    entry = next((r for r in recs if r.get("sys_key") == args.key), None)
    if entry:
        print(f"{entry.get('sys_key')}: {entry.get('sys_value')}")
    elif args.key in SITE_CONFIG_SCHEMA_MAP:
        print(f"{args.key}: {SITE_CONFIG_SCHEMA_MAP[args.key].get('default', '')} (default)")
    else:
        print(f"Config key not found: {args.key}")

def cmd_serve(args):
    scripts = {
        "cms": "BEJSON_CMS_Admin.py",
        "editor": "BEJSON_CMS_PageEditor.py",
        "editorv2": "BEJSON_CMS_PageEditorV2.py",
        "profiles": "BEJSON_CMS_ProfileManager.py",
        "publisher": "BEJSON_CMS_Admin.py"
    }
    script_name = scripts.get(args.service)
    script_path = SCRIPT_PATH / "web" / script_name
    if not script_path.exists():
        print(f"Error: Script not found at {script_path}")
        return

    print(f"Starting {args.service} service...")
    import subprocess
    try:
        subprocess.run([sys.executable, str(script_path)])
    except KeyboardInterrupt:
        print("\nService stopped.")

_DB_ENTITY_MAP = {
    "authors": ("AuthorProfile", None),
    "pages": ("PageRecord", "page_cat_name"),
    "categories": ("Category", None),
    "assets": ("MediaAsset", None),
    "apps": ("StandaloneApp", None),
    "ads": ("AdUnit", None),
    "navlinks": ("NavLink", None),
}

def cmd_db_list(args):
    entry = _DB_ENTITY_MAP.get(args.entity)
    if not entry:
        print("Unknown entity type.")
        return
    entity_name, filter_field = entry
    db = get_db()
    recs = db.get_records(entity_name)
    if args.filter and filter_field:
        recs = [r for r in recs if r.get(filter_field) == args.filter]
    elif args.filter and not filter_field:
        print(f"Note: --filter is not supported for '{args.entity}' -- ignored.")
    print(json.dumps(recs, indent=2))


# ─── BKS-1 Standardized Blog Post Job System CLI Commands ─────────────────────
def cmd_job_templates(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    BKSJobs.cms_bks_bootstrap()
    print(json.dumps(BKSJobs.cms_bks_list_templates(), indent=2))


def cmd_job_list(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    BKSJobs.cms_bks_bootstrap()
    print(json.dumps(BKSJobs.cms_bks_list_jobs(), indent=2))


def cmd_job_create(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    detail = BKSJobs.cms_bks_create_blog_job(
        topic=args.topic or args.title or "Untitled Blog Post",
        title=args.title or "",
        book_type_id=args.template or "blog_post_4part",
        target_page_uuid=args.target_uuid or "",
        category_name=args.category or "Uncategorized",
        author_name=args.author or "Elton Boehnen",
        provider=args.provider or "gemini",
        model_id=args.model or None,
        use_ai_plan=not getattr(args, "no_ai_plan", False),
    )
    print(json.dumps({
        "ok": detail.get("ok"),
        "job_slug": detail.get("job_slug"),
        "title": detail.get("book", {}).get("title"),
        "book_type_id": detail.get("book", {}).get("book_type_id"),
        "target_page_uuid": detail.get("link", {}).get("target_page_uuid"),
        "chapters": [
            {"index": c.get("index"), "title": c.get("title"), "brief": c.get("brief")}
            for c in detail.get("chapters", [])
        ],
    }, indent=2))


def cmd_job_run(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    if getattr(args, "all", False) or not args.part:
        res = BKSJobs.cms_bks_execute_all_parts(
            args.job_slug,
            provider=args.provider or None,
            model_id=args.model or None,
            author_name=args.author or None,
        )
    else:
        res = BKSJobs.cms_bks_execute_part(
            args.job_slug,
            int(args.part),
            provider=args.provider or None,
            model_id=args.model or None,
            author_name=args.author or None,
        )
    print(json.dumps({
        "ok": res.get("ok"),
        "job_slug": args.job_slug,
        "status": res.get("detail", {}).get("book", {}).get("status"),
        "word_count": res.get("merged", {}).get("word_count") if res.get("merged") else res.get("word_count"),
    }, indent=2))


def cmd_job_merge(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    res = BKSJobs.cms_bks_merge_parts(args.job_slug)
    print(json.dumps({
        "ok": res.get("ok"),
        "job_slug": args.job_slug,
        "word_count": res.get("word_count"),
        "merged_md_path": res.get("merged_md_path"),
        "merged_html_path": res.get("merged_html_path"),
    }, indent=2))


def cmd_job_approve(args):
    import lib_bejson_CMS_bks_blog_jobs as BKSJobs
    res = BKSJobs.cms_bks_approve_and_overwrite_post(
        args.job_slug,
        target_page_uuid=args.target_uuid or None,
        title=args.title or None,
        category_name=args.category or None,
        author_name=args.author or None,
    )
    if getattr(args, "publish", False):
        try:
            sys.path.insert(0, str(SCRIPT_PATH / "web"))
            from services.svc_site_builder import SiteBuildManager as _SiteBuildManager
            _SiteBuildManager().run_build()
            res["published"] = True
        except Exception as pub_err:
            res["publish_error"] = str(pub_err)
    print(json.dumps({
        "ok": res.get("ok"),
        "job_slug": res.get("job_slug"),
        "target_page_uuid": res.get("target_page_uuid"),
        "title": res.get("title"),
        "word_count": res.get("word_count"),
        "published": res.get("published", False),
    }, indent=2))


def _project_pages_db_dir():
    return Path(__file__).resolve().parent.parent / "storage" / "mfdb" / "pages_db"


def _read_project_meta_doc(page_uuid):
    content_file = _project_pages_db_dir() / f"{page_uuid}.json"
    result = {
        "html_body": "",
        "project_github_url": "",
        "project_gemini_notepad_url": "",
        "project_featured_links": "",
        "project_youtube_links": "",
        "project_asset_links": "",
    }
    if not content_file.exists():
        return result
    try:
        with open(content_file, "r", encoding="utf-8") as file_handle:
            doc = json.load(file_handle)
        field_map = BEJSONCore.bejson_core_get_field_map(doc)
        idx_parent = field_map.get("Record_Type_Parent", 0)
        idx_html = field_map.get("html_body", -1)
        for row in doc.get("Values", []):
            rec_type = row[idx_parent] if len(row) > idx_parent else ""
            if rec_type == "Content" and idx_html != -1 and len(row) > idx_html:
                result["html_body"] = row[idx_html] or ""
            elif rec_type == "ProjectMeta":
                for key in ("project_github_url", "project_gemini_notepad_url", "project_featured_links", "project_youtube_links", "project_asset_links"):
                    idx_key = field_map.get(key, -1)
                    if idx_key != -1 and len(row) > idx_key:
                        result[key] = row[idx_key] or ""
    except Exception:
        pass
    return result


def _write_project_meta_doc(page_uuid, title, html_body, project_meta):
    pages_dir = _project_pages_db_dir()
    pages_dir.mkdir(parents=True, exist_ok=True)
    content_file = pages_dir / f"{page_uuid}.json"
    doc = {
        "Format": "BEJSON",
        "Format_Version": "104db",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content", "ProjectMeta"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_title", "type": "string"},
            {"name": "html_body", "type": "string"},
            {"name": "markdown_body", "type": "string"},
            {"name": "source_code", "type": "string"},
            {"name": "project_github_url", "type": "string"},
            {"name": "project_gemini_notepad_url", "type": "string"},
            {"name": "project_youtube_links", "type": "string"},
            {"name": "project_asset_links", "type": "string"},
            {"name": "project_featured_links", "type": "string"},
        ],
        "Values": [
            ["PageMeta", title, None, None, None, None, None, None, None, None],
            ["Content", None, html_body, "", "", None, None, None, None, None],
            [
                "ProjectMeta",
                None,
                None,
                None,
                None,
                project_meta.get("project_github_url", ""),
                project_meta.get("project_gemini_notepad_url", ""),
                project_meta.get("project_youtube_links", ""),
                project_meta.get("project_asset_links", ""),
                project_meta.get("project_featured_links", ""),
            ],
        ],
    }
    tmp_path = str(content_file) + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as file_handle:
        json.dump(doc, file_handle, indent=2)
    os.replace(tmp_path, content_file)


def cmd_project_list(args):
    db = get_db()
    projects = [r for r in db.get_records("PageRecord") if r.get("page_type") == "project"]
    print(f"Projects ({len(projects)}):")
    for proj in projects:
        meta = _read_project_meta_doc(proj.get("page_uuid", ""))
        feat_count = len([l for l in meta.get("project_featured_links", "").splitlines() if l.strip()])
        print(f" - [{proj.get('page_uuid')}] {proj.get('page_title')} (slug: {proj.get('page_slug')}, featured_links: {feat_count})")


def cmd_project_add(args):
    db = get_db()
    new_uuid = str(uuid.uuid4())
    title = args.title.strip()
    slug = (args.slug or re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-")
    category = (args.category or "Projects").strip()
    body = args.body or f"<h2>{title}</h2><p>Project overview.</p>"
    if args.body_file and os.path.exists(args.body_file):
        with open(args.body_file, "r", encoding="utf-8") as file_handle:
            body = file_handle.read()

    project_meta = {
        "project_github_url": (args.github or "").strip(),
        "project_gemini_notepad_url": (args.gemini_notepad or "").strip(),
        "project_featured_links": "\n".join(args.featured_link or []),
        "project_youtube_links": "\n".join(args.youtube_link or []),
        "project_asset_links": "\n".join(args.asset_link or []),
    }
    db.add_record("PageRecord", {
        "page_uuid": new_uuid,
        "page_title": title,
        "page_slug": slug,
        "page_cat_name": category,
        "page_type": "project",
        "page_created_at": datetime.now().strftime("%Y-%m-%d"),
        "page_external_url": None,
        "page_author_name": args.author or "Elton Boehnen",
        "page_featured_img": args.featured_img or DEFAULT_FEATURED_IMAGE,
        "page_featured_video_url": (args.featured_video or "").strip(),
        "page_featured_diagram": "",
    })
    _write_project_meta_doc(new_uuid, title, body, project_meta)
    print(f"[✓] Created project page '{title}' ({new_uuid})")
    if getattr(args, "publish", False):
        cmd_publish(argparse.Namespace(deploy=False, project=None))


def cmd_project_update(args):
    db = get_db()
    page = next((p for p in db.get_records("PageRecord") if p.get("page_uuid") == args.uuid), None)
    if not page:
        print(f"[!] Project page not found: {args.uuid}")
        return

    updates = {"page_type": "project"}
    if args.title:
        updates["page_title"] = args.title.strip()
    if args.slug:
        updates["page_slug"] = args.slug.strip()
    if args.category:
        updates["page_cat_name"] = args.category.strip()
    if args.featured_img:
        updates["page_featured_img"] = args.featured_img.strip()
    if args.featured_video is not None:
        updates["page_featured_video_url"] = args.featured_video.strip()

    db.update_record("PageRecord", "page_uuid", args.uuid, updates)

    meta = _read_project_meta_doc(args.uuid)
    body = meta["html_body"]
    if args.body:
        body = args.body
    elif args.body_file and os.path.exists(args.body_file):
        with open(args.body_file, "r", encoding="utf-8") as file_handle:
            body = file_handle.read()

    if args.github is not None:
        meta["project_github_url"] = args.github.strip()
    if args.gemini_notepad is not None:
        meta["project_gemini_notepad_url"] = args.gemini_notepad.strip()
    if args.featured_link is not None:
        meta["project_featured_links"] = "\n".join(args.featured_link)
    if args.youtube_link is not None:
        meta["project_youtube_links"] = "\n".join(args.youtube_link)
    if args.asset_link is not None:
        meta["project_asset_links"] = "\n".join(args.asset_link)

    _write_project_meta_doc(args.uuid, updates.get("page_title", page.get("page_title", "")), body, meta)
    print(f"[✓] Updated project page {args.uuid}")
    if getattr(args, "publish", False):
        cmd_publish(argparse.Namespace(deploy=False, project=None))


def cmd_project_add_featured_link(args):
    db = get_db()
    page = next((p for p in db.get_records("PageRecord") if p.get("page_uuid") == args.uuid), None)
    if not page:
        print(f"[!] Project page not found: {args.uuid}")
        return
    meta = _read_project_meta_doc(args.uuid)
    existing_lines = [line.strip() for line in meta.get("project_featured_links", "").splitlines() if line.strip()]
    new_entry = f"{args.label.strip()} | {args.url.strip()}" if args.label.strip() else args.url.strip()
    if new_entry not in existing_lines:
        existing_lines.append(new_entry)
    meta["project_featured_links"] = "\n".join(existing_lines)
    _write_project_meta_doc(args.uuid, page.get("page_title", ""), meta["html_body"], meta)
    print(f"[✓] Added featured link '{new_entry}' to project {args.uuid}")
    if getattr(args, "publish", False):
        cmd_publish(argparse.Namespace(deploy=False, project=None))


def cmd_project_delete(args):
    db = get_db()
    target = args.uuid.strip()
    page = next((p for p in db.get_records("PageRecord") if (p.get("page_uuid") == target or p.get("page_slug") == target) and p.get("page_type") == "project"), None)
    if not page:
        print(f"[!] Project page not found: {target}")
        return
    uuid_str = page.get("page_uuid")
    title = page.get("page_title", "")
    slug = page.get("page_slug", "")
    if db.delete_record("PageRecord", "page_uuid", uuid_str):
        pfile = os.path.join(get_pages_db_dir(), f"{uuid_str}.json")
        if os.path.exists(pfile):
            os.remove(pfile)
        if slug:
            build_dir = Path(get_live_storage_root()) / "builds" / "projects" / slug
            if build_dir.exists() and build_dir.is_dir():
                shutil.rmtree(build_dir, ignore_errors=True)
        print(f"[✓] Deleted project page '{title}' ({uuid_str})")
        if getattr(args, "publish", False):
            cmd_publish(argparse.Namespace(deploy=False, project=None))
    else:
        print(f"[!] Failed to delete project page: {uuid_str}")


def cmd_project_info(args):
    db = get_db()
    target = args.uuid.strip()
    page = next((p for p in db.get_records("PageRecord") if (p.get("page_uuid") == target or p.get("page_slug") == target) and p.get("page_type") == "project"), None)
    if not page:
        print(f"[!] Project page not found: {target}")
        return
    uuid_str = page.get("page_uuid")
    meta = _read_project_meta_doc(uuid_str)
    print(f"Project Details & Metadata:")
    print(f"  UUID:             {uuid_str}")
    print(f"  Title:            {page.get('page_title')}")
    print(f"  Slug:             {page.get('page_slug')}")
    print(f"  Category:         {page.get('page_cat_name')}")
    print(f"  Author:           {page.get('page_author_name')}")
    print(f"  Created:          {page.get('page_created_at')}")
    print(f"  Featured Image:   {page.get('page_featured_img') or '(none)'}")
    print(f"  Featured Video:   {page.get('page_featured_video_url') or '(none)'}")
    print(f"  GitHub URL:       {meta.get('project_github_url') or '(none)'}")
    print(f"  Gemini Notepad:   {meta.get('project_gemini_notepad_url') or '(none)'}")
    print(f"  BEJSON Era:       {meta.get('project_bejson_era') or '(none)'}")
    feat_links = [l.strip() for l in (meta.get("project_featured_links") or "").splitlines() if l.strip()]
    print(f"  Featured Links ({len(feat_links)}):")
    for fl in feat_links:
        print(f"    - {fl}")
    yt_links = [l.strip() for l in (meta.get("project_youtube_links") or "").splitlines() if l.strip()]
    print(f"  YouTube Links ({len(yt_links)}):")
    for yl in yt_links:
        print(f"    - {yl}")
    asset_links = [l.strip() for l in (meta.get("project_asset_links") or "").splitlines() if l.strip()]
    print(f"  Asset Links ({len(asset_links)}):")
    for al in asset_links:
        print(f"    - {al}")
    body = meta.get("html_body") or ""
    print(f"  Body Size:        {len(body)} chars ({len(body.splitlines())} lines)")
    snippet = body.strip()[:180].replace("\n", " ")
    if len(body) > 180:
        snippet += "..."
    print(f"  Preview:          {snippet}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=f"BEJSON_CMS CLI Toolkit v{VERSION}")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    
    subparsers = parser.add_subparsers(dest="command", help="Management commands")

    # Status
    subparsers.add_parser("status", help="Show system status")

    # Reset
    subparsers.add_parser("factory-reset", help="FACTORY RESET the CMS system")

    # Backup/Restore
    p_backup = subparsers.add_parser("backup", help="Create a site backup")
    p_backup.add_argument("--dir", help="Target backup directory")
    
    p_restore = subparsers.add_parser("restore", help="Restore site from backup")
    p_restore.add_argument("file", help="Path to backup zip file")

    # Mount/Commit
    p_mount = subparsers.add_parser("mount", help="Mount MFDB archives to workspace")
    p_mount.add_argument("--force", action="store_true", help="Force mount")
    
    subparsers.add_parser("commit", help="Commit workspace changes to archives")

    # Page Management
    p_page = subparsers.add_parser("page", help="Page operations")
    page_sub = p_page.add_subparsers(dest="op")
    
    p_padd = page_sub.add_parser("add", help="Add a new page")
    p_padd.add_argument("title", help="Page title")
    p_padd.add_argument("--category", default="Uncategorized", help="Category NAME (not slug) -- must match a live Category's cat_name exactly, e.g. 'Uncategorized' or 'BEJSON'. Run 'category list' to see valid names.")
    p_padd.add_argument("--type", default="blog", help="Page type")
    p_padd.add_argument("--slug", help="Custom page slug (auto-derived if omitted)")
    p_padd.add_argument("--body", help="HTML body content")
    p_padd.add_argument("--body-file", help="Path to file containing raw HTML content")
    p_padd.add_argument("--md-file", help="Path to markdown file to convert and insert")
    p_padd.add_argument("--author", help="(default: Anonymous) Author NAME (not UUID) -- must match a live AuthorProfile's author_display_name exactly. Run 'author list' to see valid names.")
    p_padd.add_argument("--image", "--featured-img", dest="featured_img", help="Featured image filename (in storage/mfdb/assets)")
    p_padd.add_argument("--featured-video", help="Featured YouTube video -- a full watch URL or bare 11-character video ID. Rendered above the article body on publish.")
    p_padd.add_argument("--featured-diagram", help="Header Diagram asset filename (in storage/mfdb/assets, e.g. <uuid>.diag.json). Rendered below the Featured Image and above the page body on publish.")
    p_padd.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after creation")

    p_papp = page_sub.add_parser("append", help="Append content to an existing page's html_body")
    p_papp.add_argument("uuid", help="Page UUID")
    p_papp.add_argument("--body", help="HTML string to append")
    p_papp.add_argument("--body-file", help="File containing HTML to append")
    p_papp.add_argument("--md-file", help="Markdown file to convert and append")
    p_papp.add_argument("--publish", action="store_true", help="Trigger immediate static site republish")

    p_pupd = page_sub.add_parser("update", help="Update a page")
    p_pupd.add_argument("uuid", help="Page UUID")
    p_pupd.add_argument("title", nargs="?", default=None, help="Page title (optional if unchanged)")
    p_pupd.add_argument("--category", help="Category NAME (not slug) -- must match a live Category's cat_name exactly. Run 'category list' to see valid names.")
    p_pupd.add_argument("--type", help="Page type")
    p_pupd.add_argument("--body", help="HTML body content")
    p_pupd.add_argument("--body-file", help="Path to file containing raw HTML content")
    p_pupd.add_argument("--md-file", help="Path to markdown file to convert and insert")
    p_pupd.add_argument("--author", help="Author NAME (not UUID) -- must match a live AuthorProfile's author_display_name exactly. Run 'author list' to see valid names.")
    p_pupd.add_argument("--image", "--featured-img", dest="featured_img", help="Featured image filename (in storage/mfdb/assets). Pass an empty string to keep current.")
    p_pupd.add_argument("--featured-video", help="Featured YouTube video -- a full watch URL or bare 11-character video ID. Pass an empty string to clear it.")
    p_pupd.add_argument("--featured-diagram", help="Header Diagram asset filename (in storage/mfdb/assets). Pass an empty string to clear it.")
    p_pupd.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after update")

    p_pfeed = page_sub.add_parser("feed-image", help="Generate or update minimalist 840x420 feed card image for page(s)")
    p_pfeed.add_argument("--uuid", help="Page UUID (default: all pages)")
    p_pfeed.add_argument("--all", action="store_true", help="Generate feed graphics for all pages")
    p_pfeed.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after generation")

    p_psa = page_sub.add_parser("set-author", help="Bulk re-author existing pages to an existing AuthorProfile")
    p_psa.add_argument("author", help="Author NAME (must already exist; see 'author list')")
    p_psa.add_argument("--uuid", action="append", help="Page UUID (repeatable)")
    p_psa.add_argument("--category", help="Only pages in this category NAME")
    p_psa.add_argument("--type", help="Only pages of this type (blog, article, page...)")
    p_psa.add_argument("--current-author", help="Only pages currently attributed to this name")
    p_psa.add_argument("--since", help="Only pages created on/after YYYY-MM-DD")
    p_psa.add_argument("--title-contains", help="Only pages whose title contains this text (case-insensitive)")
    p_psa.add_argument("--all", action="store_true", help="Required to re-author with no filter")
    p_psa.add_argument("--dry-run", action="store_true", help="List matches, write nothing")
    p_psa.add_argument("--publish", action="store_true", help="Republish the static site afterwards")

    p_pdel = page_sub.add_parser("delete", help="Delete a page")
    p_pdel.add_argument("uuid", help="Page UUID")
    p_pdel.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after deletion")

    p_pimp = page_sub.add_parser("import", help="Import a page from HTML or App")
    p_pimp.add_argument("--html", help="HTML file path")
    p_pimp.add_argument("--app", help="App UUID")
    p_pimp.add_argument("--md", help="Markdown file path to convert and import")
    p_pimp.add_argument("--title", help="Page title (for HTML import)")
    p_pimp.add_argument("--category", default="Uncategorized", help="Category NAME (not slug) -- must match a live Category's cat_name exactly, e.g. 'Uncategorized' or 'BEJSON'. Run 'category list' to see valid names.")
    p_pimp.add_argument("--author", help="Author NAME (not UUID) -- must match a live AuthorProfile's author_display_name exactly. Run 'author list' to see valid names.")
    p_pimp.add_argument("--type", default="blog", choices=["blog", "article", "page"], help="Page type (default: blog, e.g. blog, article, page)")
    p_pimp.add_argument("--image", "--featured-img", dest="featured_img", help="Featured image filename (in storage/mfdb/assets)")
    p_pimp.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after import")

    p_pmd = page_sub.add_parser("md-import", help="Import Markdown file or batch convert directory drops into native CMS articles")
    p_pmd.add_argument("target", help="Markdown (.md) file path or directory containing .md files")
    p_pmd.add_argument("--category", default="Uncategorized", help="Category NAME (default: Uncategorized)")
    p_pmd.add_argument("--author", help="Author NAME (default: Anonymous)")
    p_pmd.add_argument("--type", default="blog", choices=["blog", "article", "page"], help="Page type: blog (default), article, or page")
    p_pmd.add_argument("--image", "--featured-img", dest="featured_img", default="default_page_image.webp", help="Featured image filename in storage/mfdb/assets")
    p_pmd.add_argument("--recursive", "-r", action="store_true", help="Recursively search directory for .md files")
    p_pmd.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after import")

    page_sub.add_parser("list", help="List pages")

    p_pinfo = page_sub.add_parser("info", help="Show page details, metadata, and preview")
    p_pinfo.add_argument("uuid", help="Page UUID or slug")

    # BKS-1 Standardized 4-Part Blog Post Job Management
    p_job = subparsers.add_parser("job", help="BKS-1 Standardized 4-Part Blog Post Job operations (CLI_AI 48)")
    job_sub = p_job.add_subparsers(dest="op")

    job_sub.add_parser("templates", help="List BKS-1 BookTypes and 4-Part Blog Post Job templates")
    job_sub.add_parser("list", help="List all BKS-1 Blog Post Jobs")

    p_jcreate = job_sub.add_parser("create", help="Create a 4-part blog post job & plan")
    p_jcreate.add_argument("--topic", required=True, help="Blog post topic / thesis / prompt")
    p_jcreate.add_argument("--title", default="", help="Blog post title (optional)")
    p_jcreate.add_argument("--template", default="blog_post_4part", help="BookType ID (default: blog_post_4part)")
    p_jcreate.add_argument("--target-uuid", default="", help="Target CMS page_uuid to overwrite on approve")
    p_jcreate.add_argument("--category", default="Uncategorized", help="Category name")
    p_jcreate.add_argument("--author", default="Elton Boehnen", help="Author / voice persona name")
    p_jcreate.add_argument("--provider", default="gemini", help="CLI_AI 48 provider (gemini, groq, openrouter, openai, etc.)")
    p_jcreate.add_argument("--model", default="", help="AI model ID")
    p_jcreate.add_argument("--no-ai-plan", action="store_true", help="Use deterministic 4-part template plan without calling AI")

    p_jrun = job_sub.add_parser("run", help="Execute 1 part or all 4 parts via CLI_AI 48 and merge")
    p_jrun.add_argument("job_slug", help="Job slug")
    p_jrun.add_argument("--part", type=int, help="Part index (1..4) to execute")
    p_jrun.add_argument("--all", action="store_true", help="Execute all 4 parts sequentially and merge")
    p_jrun.add_argument("--provider", default="", help="CLI_AI 48 provider override")
    p_jrun.add_argument("--model", default="", help="Model ID override")
    p_jrun.add_argument("--author", default="", help="Author / voice persona override")

    p_jmerge = job_sub.add_parser("merge", help="Merge the 4 parts into unified Markdown and BEJSON CMS HTML")
    p_jmerge.add_argument("job_slug", help="Job slug")

    p_japprove = job_sub.add_parser("approve", help="Approve merged 4-part post and overwrite target CMS post")
    p_japprove.add_argument("job_slug", help="Job slug")
    p_japprove.add_argument("--target-uuid", default="", help="Target CMS page_uuid to overwrite (overrides job link)")
    p_japprove.add_argument("--title", default="", help="Post title override")
    p_japprove.add_argument("--category", default="", help="Category override")
    p_japprove.add_argument("--author", default="", help="Author override")
    p_japprove.add_argument("--publish", action="store_true", help="Trigger immediate static site republish after overwriting target post")

    # Author Management
    p_author = subparsers.add_parser("author", help="Author operations")
    author_sub = p_author.add_subparsers(dest="op")
    
    p_aadd = author_sub.add_parser("add", help="Add an author")
    p_aadd.add_argument("name", help="Author name")
    p_aadd.add_argument("--bio", help="Author bio")
    p_aadd.add_argument("--image", help="Author image URL")

    p_aupd = author_sub.add_parser("update", help="Update an author")
    p_aupd.add_argument("name", help="Author name (identifies the record -- live schema has no UUID)")
    p_aupd.add_argument("--bio", help="Author bio")
    p_aupd.add_argument("--image", help="Author image URL")
    
    p_adel = author_sub.add_parser("delete", help="Delete an author")
    p_adel.add_argument("name", help="Author name (identifies the record -- live schema has no UUID)")
    
    author_sub.add_parser("list", help="List authors")

    p_ainfo = author_sub.add_parser("info", help="Show author details and page list")
    p_ainfo.add_argument("name", help="Author name")

    # Category Management
    p_cat = subparsers.add_parser("category", help="Category operations")
    cat_sub = p_cat.add_subparsers(dest="op")
    
    p_cadd = cat_sub.add_parser("add", help="Add a category")
    p_cadd.add_argument("name", help="Category name")
    p_cadd.add_argument("slug", nargs="?", default=None, help="Category slug (auto-derived if omitted)")
    p_cadd.add_argument("--desc", help="Category description")
    p_cadd.add_argument("--type", help="Feed type (blog, portfolio, etc)")
    p_cadd.add_argument("--publish", action="store_true", help="Trigger immediate static site republish")

    p_cupd = cat_sub.add_parser("update", help="Update a category")
    p_cupd.add_argument("slug", help="Category slug")
    p_cupd.add_argument("name", help="Category name")

    p_cdel = cat_sub.add_parser("delete", help="Delete a category")
    p_cdel.add_argument("slug", help="Category slug")
    
    cat_sub.add_parser("list", help="List categories")

    p_cinfo = cat_sub.add_parser("info", help="Show category details and page list")
    p_cinfo.add_argument("name", help="Category name or slug")

    # NavLink Management
    p_nav = subparsers.add_parser("navlink", help="Navigation link operations")
    nav_sub = p_nav.add_subparsers(dest="op")
    
    p_nadd = nav_sub.add_parser("add", help="Add a nav link")
    p_nadd.add_argument("label", help="Link label")
    p_nadd.add_argument("url", help="Link URL")
    p_nadd.add_argument("--order", type=int, default=0, help="Display order")

    p_navupd = nav_sub.add_parser("update", help="Update a navigation link")
    p_navupd.add_argument("label", help="Existing nav link display label")
    p_navupd.add_argument("--new-label", help="Updated display label")
    p_navupd.add_argument("--url", help="Updated target URL")
    p_navupd.add_argument("--publish", action="store_true", help="Trigger static republish after update")
    
    p_ndel = nav_sub.add_parser("delete", help="Delete a nav link")
    p_ndel.add_argument("label", help="Link label")
    
    nav_sub.add_parser("list", help="List nav links")

    p_navinfo = nav_sub.add_parser("info", help="Show navigation link details")
    p_navinfo.add_argument("label", help="Nav link display label")

    # Ad Management
    p_ad = subparsers.add_parser("ad", help="Advertisement operations")
    ad_sub = p_ad.add_subparsers(dest="op")
    
    p_adadd = ad_sub.add_parser("add", help="Add an ad unit")
    p_adadd.add_argument("name", help="Ad name")
    p_adadd.add_argument("img", help="Image URL")
    p_adadd.add_argument("link", help="Click URL")
    p_adadd.add_argument("zone", help="Ad zone")
    p_adadd.add_argument("--inactive", action="store_true", help="Set as inactive")

    p_adupd = ad_sub.add_parser("update", help="Update an ad unit")
    p_adupd.add_argument("uuid", help="Ad UUID")
    p_adupd.add_argument("name", help="Ad name")
    p_adupd.add_argument("img", help="Image URL")
    p_adupd.add_argument("link", help="Click URL")
    p_adupd.add_argument("zone", help="Ad zone")
    p_adupd.add_argument("--inactive", action="store_true", help="Set as inactive")

    p_addel = ad_sub.add_parser("delete", help="Delete an ad unit")
    p_addel.add_argument("uuid", help="Ad UUID")
    
    ad_sub.add_parser("list", help="List ad units")

    # Asset Management
    p_asset = subparsers.add_parser("asset", help="Media asset operations")
    asset_sub = p_asset.add_subparsers(dest="op")
    
    p_asadd = asset_sub.add_parser("add", help="Add a media asset")
    p_asadd.add_argument("file", help="Path to file")
    p_asadd.add_argument("--force", action="store_true", help="Force overwrite existing asset and update MediaAsset registry")
    
    p_asdel = asset_sub.add_parser("delete", help="Delete a media asset")
    p_asdel.add_argument("asset_filename", help="Asset filename")
    
    p_asopt = asset_sub.add_parser("optimize", help="Optimize assets: convert PNG to WebP (updates live data)")
    p_asopt.add_argument("--dry-run", dest="dry_run", action="store_true", help="Show what would be converted without changing anything")
    
    asset_sub.add_parser("list", help="List assets")

    # ExternalMedia (PDF-embed / linked-media feature, added BEJSON_CMS_Media.py
    p_asaddext = asset_sub.add_parser("add-external", help="Register an externally-hosted media item (e.g. a PDF URL)")
    p_asaddext.add_argument("name", help="Display name")
    p_asaddext.add_argument("url", help="Full URL to the external media")
    p_asaddext.add_argument("--type", default="pdf", help="Media type (default: pdf)")

    p_asdelext = asset_sub.add_parser("delete-external", help="Delete an external media record")
    p_asdelext.add_argument("uuid", help="media_uuid to delete")

    asset_sub.add_parser("list-external", help="List external media (e.g. embedded PDFs)")

    # App Management
    p_app = subparsers.add_parser("app", help="Standalone app operations")
    app_sub = p_app.add_subparsers(dest="op")
    
    p_apadd = app_sub.add_parser("add", help="Create a standalone app")
    p_apadd.add_argument("name", help="App name")
    p_apadd.add_argument("--desc", help="Description")
    p_apadd.add_argument("--category", help="Not supported by the live StandaloneApp schema -- accepted for backward compatibility but ignored (a warning is printed).")
    p_apadd.add_argument("--image", help="Featured image URL")
    p_apadd.add_argument("--entry", help="Entry file path")

    p_apdel = app_sub.add_parser("delete", help="Delete a standalone app")
    p_apdel.add_argument("uuid", help="App UUID")
    
    app_sub.add_parser("list", help="List apps")

    p_apupd = app_sub.add_parser("update", help="Update a standalone app")
    p_apupd.add_argument("uuid", help="App UUID or slug")
    p_apupd.add_argument("--name", help="App name")
    p_apupd.add_argument("--desc", help="Description")
    p_apupd.add_argument("--image", help="Featured image URL/filename")
    p_apupd.add_argument("--entry", help="New entry file path")
    p_apupd.add_argument("--publish", action="store_true", help="Trigger static republish after update")

    p_apinfo = app_sub.add_parser("info", help="Show standalone app details")
    p_apinfo.add_argument("uuid", help="App UUID or slug")

    # Config Management
    p_config = subparsers.add_parser("config", help="Full SiteConfig & service port configuration")
    config_sub = p_config.add_subparsers(dest="op")

    p_cset = config_sub.add_parser("set", help="Set and validate any config value")
    p_cset.add_argument("key", help="Config key")
    p_cset.add_argument("value", help="Config value")
    p_cset.add_argument("--desc", help="Config description")

    p_csetm = config_sub.add_parser("set-many", help="Set multiple KEY=VALUE config pairs at once")
    p_csetm.add_argument("pairs", nargs="+", help="One or more KEY=VALUE pairs")

    p_clist = config_sub.add_parser("list", help="List SiteConfig values")
    p_clist.add_argument("--all", action="store_true", help="Include all canonical defaults")
    p_clist.add_argument("--show-secrets", action="store_true", help="Show unredacted secret values")

    p_cschema = config_sub.add_parser("schema", help="Show all configurable CMS keys, defaults, valid choices, and live values")
    p_cschema.add_argument("--json", action="store_true", help="Emit schema as JSON")

    p_cports = config_sub.add_parser("ports", help="View or update service ports in config/config.json")
    p_cports.add_argument("--set", dest="set_pairs", nargs="+", help="Update one or more PORT_KEY=PORT pairs")

    p_cget = config_sub.add_parser("get", help="Get a specific config value (falls back to canonical default)")
    p_cget.add_argument("key", help="Config key")

    p_cdel = config_sub.add_parser("delete", help="Delete a config value")
    p_cdel.add_argument("key", help="Config key")

    # Service Management
    p_serve = subparsers.add_parser("serve", help="Start a single CMS service in the foreground (blocks until Ctrl+C -- for multiple services at once or persistent background operation, use advanced_launcher.py instead)")
    p_serve.add_argument("service", choices=["cms", "editor", "editorv2", "profiles", "publisher"], default="cms", help="Service to start")

    # DB Operations
    p_db = subparsers.add_parser("db", help="Database operations")
    db_sub = p_db.add_subparsers(dest="op")
    
    p_list = db_sub.add_parser("list", help="List records")
    p_list.add_argument("entity", choices=["authors", "pages", "categories", "assets", "apps", "ads", "navlinks"], help="Entity type")
    p_list.add_argument("--filter", help="Filter value (only supported for 'pages', matched against page_cat_name -- a category NAME like 'Uncategorized', not a slug)")

    # Quick Post
    p_qp = subparsers.add_parser("quick-post", help="High-speed atomic post creation with auto-category resolution and publishing")
    p_qp.add_argument("title", help="Post title")
    p_qp.add_argument("--category", default="Uncategorized", help="Category name (auto-created if missing)")
    p_qp.add_argument("--author", default=None, help="Author NAME (default: Anonymous)")
    p_qp.add_argument("--slug", help="Custom URL slug (auto-generated if omitted)")
    p_qp.add_argument("--body", help="HTML body content string")
    p_qp.add_argument("--body-file", help="Path to file containing raw HTML content")
    p_qp.add_argument("--md-file", help="Path to markdown file to convert and insert")
    p_qp.add_argument("--image", "--featured-img", dest="featured_img", default=DEFAULT_FEATURED_IMAGE, help="Featured image filename")
    p_qp.add_argument("--featured-video", help="Featured video watch URL or ID")
    p_qp.add_argument("--featured-diagram", help="Header Diagram asset filename (in storage/mfdb/assets)")
    p_qp.add_argument("--type", default="blog", choices=["blog", "article", "page"], help="Page type (default: blog)")
    p_qp.add_argument("--publish", action="store_true", help="Trigger immediate static build after creation")

    # Diagram Management
    p_diag = subparsers.add_parser("diagram", help="BEJSON 104 Diagram validation and media import operations")
    diag_sub = p_diag.add_subparsers(dest="op")

    p_dval = diag_sub.add_parser("validate", help="Validate a diagram file (.json, .mfdb132.bejson, or .html)")
    p_dval.add_argument("file", help="Path to diagram file")

    p_dimp = diag_sub.add_parser("import", help="Validate, remediate, and import a diagram file into Media Assets")
    p_dimp.add_argument("file", help="Path to diagram file")

    diag_sub.add_parser("list", help="List all imported diagram assets")

    # Project Page Management
    p_proj = subparsers.add_parser("project", help="Project page operations (page_type='project')")
    proj_sub = p_proj.add_subparsers(dest="op")

    proj_sub.add_parser("list", help="List all project pages")

    p_proj_add = proj_sub.add_parser("add", help="Create a new project page")
    p_proj_add.add_argument("title", help="Project title")
    p_proj_add.add_argument("--category", default="Projects", help="Category name (default: Projects)")
    p_proj_add.add_argument("--author", default="Elton Boehnen", help="Author name")
    p_proj_add.add_argument("--slug", help="Custom URL slug")
    p_proj_add.add_argument("--featured-img", help="Featured image filename in storage/mfdb/assets")
    p_proj_add.add_argument("--featured-video", help="Featured YouTube video URL or ID")
    p_proj_add.add_argument("--github", help="GitHub repository URL")
    p_proj_add.add_argument("--gemini-notepad", help="Public Gemini Notepad URL")
    p_proj_add.add_argument("--featured-link", action="append", help="Featured link ('Label | URL' or URL), repeatable")
    p_proj_add.add_argument("--youtube-link", action="append", help="Project YouTube link ('Label | URL' or URL), repeatable")
    p_proj_add.add_argument("--asset-link", action="append", help="Other asset link ('Label | URL' or URL), repeatable")
    p_proj_add.add_argument("--body", help="HTML body content")
    p_proj_add.add_argument("--body-file", help="Path to HTML body file")
    p_proj_add.add_argument("--publish", action="store_true", help="Trigger static publish after creation")

    p_proj_upd = proj_sub.add_parser("update", help="Update an existing project page")
    p_proj_upd.add_argument("uuid", help="Project page UUID")
    p_proj_upd.add_argument("--title", help="Updated title")
    p_proj_upd.add_argument("--slug", help="Updated slug")
    p_proj_upd.add_argument("--category", help="Updated category")
    p_proj_upd.add_argument("--featured-img", help="Featured image filename")
    p_proj_upd.add_argument("--featured-video", help="Featured YouTube video URL or ID")
    p_proj_upd.add_argument("--github", help="GitHub repository URL")
    p_proj_upd.add_argument("--gemini-notepad", help="Public Gemini Notepad URL")
    p_proj_upd.add_argument("--featured-link", action="append", help="Replace featured links ('Label | URL'), repeatable")
    p_proj_upd.add_argument("--youtube-link", action="append", help="Replace YouTube links ('Label | URL'), repeatable")
    p_proj_upd.add_argument("--asset-link", action="append", help="Replace asset links ('Label | URL'), repeatable")
    p_proj_upd.add_argument("--body", help="HTML body content")
    p_proj_upd.add_argument("--body-file", help="Path to HTML body file")
    p_proj_upd.add_argument("--publish", action="store_true", help="Trigger static publish after update")

    p_proj_fl = proj_sub.add_parser("add-featured-link", help="Append a featured link to an existing project page")
    p_proj_fl.add_argument("uuid", help="Project page UUID")
    p_proj_fl.add_argument("label", help="Button label")
    p_proj_fl.add_argument("url", help="Target URL")
    p_proj_fl.add_argument("--publish", action="store_true", help="Trigger static publish after adding link")

    p_proj_del = proj_sub.add_parser("delete", help="Delete a project page")
    p_proj_del.add_argument("uuid", help="Project page UUID or slug")
    p_proj_del.add_argument("--publish", action="store_true", help="Trigger static publish after deletion")

    p_proj_info = proj_sub.add_parser("info", help="Show project page details and metadata")
    p_proj_info.add_argument("uuid", help="Project page UUID or slug")

    # Static Publish
    p_pub = subparsers.add_parser("publish", help="Compile and publish static site to storage/builds")
    p_pub.add_argument("--stylesheet", help="Override theme stylesheet (e.g. dark.css or light.css; defaults to active_stylesheet)")
    p_pub.add_argument("--home-skeleton", dest="home_skeleton", help="Set active homepage skeleton before building (e.g. Home_News_Skeleton.html)")
    p_pub.add_argument("--output-dir", dest="output_dir", help="Optional build output directory override")
    p_pub.add_argument("--deploy", action="store_true", help="Deploy immediately to Cloudflare Pages after compilation")
    p_pub.add_argument("--project", help="Cloudflare Pages target project name")

    # Cloudflare Pages Deployment
    p_dcf = subparsers.add_parser("deploy-cf", help="Deploy compiled static site directly to Cloudflare Pages")
    p_dcf.add_argument("--project", help="Cloudflare Pages target project name")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    commands = {
        "status": cmd_status,
        "factory-reset": cmd_reset,
        "backup": cmd_backup,
        "restore": cmd_restore,
        "mount": cmd_mount,
        "commit": cmd_commit,
        "repack": cmd_commit,
        "publish": cmd_publish,
        "deploy-cf": cmd_deploy_cf,
        "quick-post": cmd_quick_post,
        "project": lambda a: {"list": cmd_project_list, "add": cmd_project_add, "update": cmd_project_update, "add-featured-link": cmd_project_add_featured_link, "delete": cmd_project_delete, "info": cmd_project_info, "get": cmd_project_info}.get(a.op, lambda _: p_proj.print_help())(a) if a.op else p_proj.print_help(),
        "page": lambda a: {"add": cmd_page_add, "append": cmd_page_append, "update": cmd_page_update, "delete": cmd_page_delete, "set-author": cmd_page_set_author, "import": cmd_page_import, "md-import": cmd_page_md_import, "feed-image": cmd_page_feed_image, "list": lambda _: cmd_db_list(argparse.Namespace(entity="pages", filter=None)), "info": cmd_page_info, "get": cmd_page_info}.get(a.op, lambda _: p_page.print_help())(a) if a.op else p_page.print_help(),
        "job": lambda a: {"templates": cmd_job_templates, "list": cmd_job_list, "create": cmd_job_create, "run": cmd_job_run, "merge": cmd_job_merge, "approve": cmd_job_approve}.get(a.op, lambda _: p_job.print_help())(a) if a.op else p_job.print_help(),
        "author": lambda a: {"add": cmd_author_add, "update": cmd_author_update, "delete": cmd_author_delete, "list": cmd_author_list, "info": cmd_author_info, "get": cmd_author_info}.get(a.op, lambda _: p_author.print_help())(a) if a.op else p_author.print_help(),
        "category": lambda a: {"add": cmd_category_add, "update": cmd_category_update, "delete": cmd_category_delete, "list": cmd_category_list, "info": cmd_category_info, "get": cmd_category_info}.get(a.op, lambda _: p_cat.print_help())(a) if a.op else p_cat.print_help(),
        "navlink": lambda a: {"add": cmd_nav_add, "update": cmd_nav_update, "delete": cmd_nav_delete, "list": cmd_nav_list, "info": cmd_nav_info, "get": cmd_nav_info}.get(a.op, lambda _: p_nav.print_help())(a) if a.op else p_nav.print_help(),
        "ad": lambda a: {"add": cmd_ad_add, "update": cmd_ad_update, "delete": cmd_ad_delete, "list": cmd_ad_list}.get(a.op, lambda _: p_ad.print_help())(a) if a.op else p_ad.print_help(),
        "asset": lambda a: {"add": cmd_asset_add, "delete": cmd_asset_delete, "optimize": cmd_asset_optimize, "list": lambda _: cmd_db_list(argparse.Namespace(entity="assets", filter=None)), "add-external": cmd_asset_add_external, "delete-external": cmd_asset_delete_external, "list-external": cmd_asset_list_external}.get(a.op, lambda _: p_asset.print_help())(a) if a.op else p_asset.print_help(),
        "diagram": lambda a: {"validate": cmd_diagram_validate, "import": cmd_diagram_import, "list": cmd_diagram_list}.get(a.op, lambda _: p_diag.print_help())(a) if a.op else p_diag.print_help(),
        "app": lambda a: {"add": cmd_app_add, "update": cmd_app_update, "delete": cmd_app_delete, "list": cmd_app_list, "info": cmd_app_info, "get": cmd_app_info}.get(a.op, lambda _: p_app.print_help())(a) if a.op else p_app.print_help(),
        "config": lambda a: {"set": cmd_config_set, "set-many": cmd_config_set_many, "get": cmd_config_get, "list": cmd_config_list, "schema": cmd_config_schema, "ports": cmd_config_ports, "delete": cmd_config_delete}.get(a.op, lambda _: p_config.print_help())(a) if a.op else p_config.print_help(),

        "serve": cmd_serve,
        "db": lambda a: cmd_db_list(a) if a.op == "list" else p_db.print_help()
    }

    func = commands.get(args.command)
    if func:
        try:
            func(args)
        except Exception as e:
            print(f"Error executing command '{args.command}': {e}")
    else:
        print("Invalid command.")

if __name__ == "__main__":
    main()

