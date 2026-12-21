# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Content Manager (Atomic 2-part PageRecord + pages_db
CRUD, Duplicate, Delete, ProjectMeta, Categories, External Links, Authors).

Pure Python — zero Flask dependency. Reusable by Flask blueprints, PageEditor,
GitHub sync, Import pipeline, and `src/cms-manage.py`.
"""

from __future__ import annotations

import logging

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from infra.inf_db_context import DB_WRITE_LOCK, get_db
from infra.inf_paths import CMSPaths, DEFAULT_FEATURED_IMAGE, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
from lib_bejson_Core_bejson_core import (  # noqa: E402
    bejson_core_atomic_write,
    bejson_core_get_field_map,
)


def slugify(text: str, fallback: str = "untitled") -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return cleaned or fallback


def deduplicate_slug(db: Any, base_slug: str, exclude_uuid: Optional[str] = None) -> str:
    existing = {
        r.get("page_slug")
        for r in db.get_records("PageRecord")
        if r.get("page_uuid") != exclude_uuid
    }
    if base_slug not in existing:
        return base_slug
    counter = 2
    while f"{base_slug}-{counter}" in existing:
        counter += 1
    return f"{base_slug}-{counter}"


def _build_page_body_doc(
    html_body: str = "",
    markdown_body: str = "",
    meta_description: str = "",
    project_meta: Optional[dict] = None,
) -> dict:
    if project_meta is not None:
        return {
            "Format": "BEJSON",
            "Format_Version": "104db",
            "Format_Creator": "Elton Boehnen",
            "Records_Type": ["PageMeta", "Content", "ProjectMeta"],
            "Fields": [
                {"name": "Record_Type_Parent", "type": "string"},
                {"name": "meta_description", "type": "string"},
                {"name": "html_body", "type": "string"},
                {"name": "markdown_body", "type": "string"},
                {"name": "project_github_url", "type": "string"},
                {"name": "project_gemini_notepad_url", "type": "string"},
                {"name": "project_featured_links", "type": "string"},
                {"name": "project_youtube_links", "type": "string"},
                {"name": "project_asset_links", "type": "string"},
                {"name": "project_bejson_era", "type": "string"},
            ],
            "Values": [
                ["PageMeta", meta_description or "", None, None, None, None, None, None, None, None],
                ["Content", None, html_body or "", markdown_body or "", None, None, None, None, None, None],
                [
                    "ProjectMeta",
                    None,
                    None,
                    None,
                    project_meta.get("project_github_url", ""),
                    project_meta.get("project_gemini_notepad_url", ""),
                    project_meta.get("project_featured_links", ""),
                    project_meta.get("project_youtube_links", ""),
                    project_meta.get("project_asset_links", ""),
                    project_meta.get("project_bejson_era", ""),
                ],
            ],
        }
    return {
        "Format": "BEJSON",
        "Format_Version": "104db",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_description", "type": "string"},
            {"name": "html_body", "type": "string"},
            {"name": "markdown_body", "type": "string"},
        ],
        "Values": [
            ["PageMeta", meta_description or "", None, None],
            ["Content", None, html_body or "", markdown_body or ""],
        ],
    }


def read_page_body_doc(page_uuid: str, paths: Optional[CMSPaths] = None) -> dict:
    """Read HTML body, markdown body, meta_description, and optional ProjectMeta from `pages_db/<uuid>.json`."""
    resolved = paths or get_default_paths()
    result = {
        "html_body": "",
        "markdown_body": "",
        "meta_description": "",
        "project_github_url": "",
        "project_gemini_notepad_url": "",
        "project_featured_links": "",
        "project_youtube_links": "",
        "project_asset_links": "",
        "project_bejson_era": "",
    }
    pfile = resolved.pages_db_dir / f"{page_uuid}.json"
    if not pfile.exists():
        return result
    try:
        with open(pfile, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        fmap = bejson_core_get_field_map(doc)
        idx_parent = fmap.get("Record_Type_Parent", 0)
        for row in doc.get("Values", []):
            if not isinstance(row, list) or len(row) <= idx_parent:
                continue
            rtype = row[idx_parent]
            if rtype == "Content":
                for col in ("html_body", "markdown_body"):
                    ci = fmap.get(col, -1)
                    if ci != -1 and len(row) > ci and row[ci] is not None:
                        result[col] = str(row[ci])
            elif rtype == "PageMeta":
                ci = fmap.get("meta_description", -1)
                if ci != -1 and len(row) > ci and row[ci] is not None:
                    result["meta_description"] = str(row[ci])
            elif rtype == "ProjectMeta":
                for col in (
                    "project_github_url",
                    "project_gemini_notepad_url",
                    "project_featured_links",
                    "project_youtube_links",
                    "project_asset_links",
                    "project_bejson_era",
                ):
                    ci = fmap.get(col, -1)
                    if ci != -1 and len(row) > ci and row[ci] is not None:
                        result[col] = str(row[ci])
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return result


def write_page_body_doc(
    page_uuid: str,
    html_body: str = "",
    markdown_body: str = "",
    meta_description: str = "",
    project_meta: Optional[dict] = None,
    paths: Optional[CMSPaths] = None,
) -> Path:
    resolved = paths or get_default_paths()
    resolved.pages_db_dir.mkdir(parents=True, exist_ok=True)
    doc = _build_page_body_doc(
        html_body=html_body,
        markdown_body=markdown_body,
        meta_description=meta_description,
        project_meta=project_meta,
    )
    target = resolved.pages_db_dir / f"{page_uuid}.json"
    bejson_core_atomic_write(str(target), doc)
    return target


def create_page(
    title: str,
    html_body: str = "",
    markdown_body: str = "",
    category: str = "Uncategorized",
    page_type: str = "page",
    author: str = "Anonymous",
    slug: Optional[str] = None,
    featured_img: str = DEFAULT_FEATURED_IMAGE,
    external_url: str = "",
    template_key: str = "default",
    featured_video_url: str = "",
    topical_links: str = "",
    featured_diagram: str = "",
    project_uuid: str = "",
    meta_description: str = "",
    project_meta: Optional[dict] = None,
    paths: Optional[CMSPaths] = None,
) -> dict:
    """Atomically create a 2-part PageRecord + `pages_db/<uuid>.json` document."""
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        page_uuid = str(uuid.uuid4())
        final_slug = deduplicate_slug(db, slugify(slug or title))
        created_at = datetime.now().strftime("%Y-%m-%d")

        # Referential check on project_uuid if provided
        clean_proj_uuid = (project_uuid or "").strip()
        if clean_proj_uuid:
            valid_projects = {
                r.get("page_uuid") for r in db.get_records("PageRecord") if r.get("page_type") == "project"
            }
            if clean_proj_uuid not in valid_projects:
                clean_proj_uuid = ""

        record = {
            "page_uuid": page_uuid,
            "page_title": title.strip(),
            "page_slug": final_slug,
            "page_cat_name": category or "Uncategorized",
            "page_type": page_type or "page",
            "page_created_at": created_at,
            "page_external_url": external_url or "",
            "page_author_name": author or "Anonymous",
            "page_featured_img": featured_img or DEFAULT_FEATURED_IMAGE,
            "page_template_key": template_key or "default",
            "page_featured_video_url": featured_video_url or "",
            "page_topical_links": topical_links or "",
            "page_featured_diagram": featured_diagram or "",
            "page_project_uuid": clean_proj_uuid,
        }
        db.add_record("PageRecord", record)
        if page_type != "external_link":
            write_page_body_doc(
                page_uuid=page_uuid,
                html_body=html_body,
                markdown_body=markdown_body,
                meta_description=meta_description,
                project_meta=project_meta if page_type == "project" else None,
                paths=resolved,
            )
        return record


def delete_page(page_uuid: str, paths: Optional[CMSPaths] = None) -> bool:
    """Atomically delete PageRecord row and its `pages_db/<uuid>.json` body file."""
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        db.delete_record("PageRecord", "page_uuid", page_uuid)
        body_file = resolved.pages_db_dir / f"{page_uuid}.json"
        if body_file.exists():
            try:
                body_file.unlink()
            except OSError:
                pass
        return True


def duplicate_page(page_uuid: str, paths: Optional[CMSPaths] = None) -> Optional[dict]:
    """Duplicate an existing PageRecord and its `pages_db/<uuid>.json` body file."""
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        orig = next((r for r in db.get_records("PageRecord") if r.get("page_uuid") == page_uuid), None)
        if not orig:
            return None
        body = read_page_body_doc(page_uuid, paths=resolved)
        proj_meta = (
            {k: body[k] for k in body if k.startswith("project_")}
            if orig.get("page_type") == "project"
            else None
        )
        return create_page(
            title=f"{orig.get('page_title', 'Untitled')} (Copy)",
            html_body=body["html_body"],
            markdown_body=body["markdown_body"],
            category=orig.get("page_cat_name", "Uncategorized"),
            page_type=orig.get("page_type", "page"),
            author=orig.get("page_author_name", "Anonymous"),
            slug=f"{orig.get('page_slug', 'page')}-copy",
            featured_img=orig.get("page_featured_img", DEFAULT_FEATURED_IMAGE),
            external_url=orig.get("page_external_url", ""),
            template_key=orig.get("page_template_key", "default"),
            featured_video_url=orig.get("page_featured_video_url", ""),
            topical_links=orig.get("page_topical_links", ""),
            featured_diagram=orig.get("page_featured_diagram", ""),
            project_uuid=orig.get("page_project_uuid", ""),
            meta_description=body["meta_description"],
            project_meta=proj_meta,
            paths=resolved,
        )


def add_category(name: str, paths: Optional[CMSPaths] = None) -> dict:
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        clean_name = name.strip()
        slug = slugify(clean_name, "category")
        existing = db.get_records("Category")
        if not any(c.get("cat_name") == clean_name for c in existing):
            db.add_record("Category", {"cat_name": clean_name, "cat_slug": slug})
        return {"cat_name": clean_name, "cat_slug": slug}


def delete_category(name: str, paths: Optional[CMSPaths] = None) -> bool:
    if name == "Uncategorized":
        return False
    resolved = paths or get_default_paths()
    db = get_db(resolved)
    with DB_WRITE_LOCK:
        db.mount()
        db.delete_record("Category", "cat_name", name)
        return True
