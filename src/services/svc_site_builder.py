# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Static Site Build Orchestrator (`SiteBuildManager`).

Decomposed into cohesive single-responsibility build stages:
- `_prepare_assets_and_theme()`
- `_index_project_metadata()`
- `_build_pages()`
- `_copy_standalone_apps()`
- `_build_feeds()`
- `_finalize_seo_and_scrub()`

Pure Python — zero Flask dependency, thread-safe with `threading.RLock`.
"""

from __future__ import annotations

import html as _html_mod
import json
import logging
import os
import re
import shutil
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from domain.dom_card_renderer import (
    generate_ad_block,
    generate_breadcrumbs_html,
    generate_card_html,
    generate_featured_news_stage_html,
    generate_minimal_link_list_html,
    generate_recent_post_spotlight_html,
    generate_excerpt,
    generate_horizontal_category_bar,
    generate_related_block,
    generate_topical_links_block,
    get_apps_nav_html,
    get_custom_nav_html,
    get_projects_nav_html,
    get_sidebar_html,
    is_missing_or_default_image,
    sanitize_href,
    render_default_overlay_card_media,
)
from domain.dom_page_renderers import render_page, render_project_link_strip
from domain.dom_seo_generator import build_seo_meta_tags, write_sitemap_and_robots, write_web_manifest
from domain.dom_skeleton_engine import (
    SkeletonBuilder,
    apply_tags,
    build_home_bulletin_tags,
    get_skeleton_config,
    read_skel,
)
from domain.dom_theme_engine import (
    ensure_default_stylesheets,
    get_theme_default_card,
    list_stylesheets,
)
from infra.inf_db_context import DB_WRITE_LOCK, get_db
from infra.inf_paths import (
    CMSPaths,
    DEFAULT_FEED_CARD_DARK,
    DEFAULT_FEED_CARD_LIGHT,
    ensure_lib_on_syspath,
    get_default_paths,
)
from services.svc_github_sync import (
    check_connectivity as gh_check_connectivity,
    extract_github_owner_repo as gh_extract_owner_repo,
    get_github_settings as gh_get_settings,
    get_repo_stats_with_fallback as gh_get_stats,
    load_stats_cache as gh_load_cache,
    resolve_github_token as gh_resolve_token,
    save_stats_cache as gh_save_cache,
)

ensure_lib_on_syspath()
import lib_bejson_Core_bejson_core as Core  # noqa: E402
from lib_bejson_Core_bejson_path_guard import bejson_safe_join  # noqa: E402

PROJECT_META_COLUMNS = (
    "project_github_url",
    "project_gemini_notepad_url",
    "project_featured_links",
    "project_youtube_links",
    "project_asset_links",
    "project_bejson_era",
)


@dataclass
class BuildOptions:
    output_dir: Optional[str | Path] = None
    stylesheet: str = "light.css"
    base_url_override: Optional[str] = None
    github_token: Optional[str] = None
    persist_captured_images: bool = False
    probe_github_online: bool = True


def scrub_token_from_output(output_dir: str | Path, token: str) -> int:
    """Scrub any accidental occurrence of a secret token from generated text files."""
    if not token:
        return 0
    scrubbed_count = 0
    for root_dir, _subdirs, filenames in os.walk(str(output_dir)):
        for filename in filenames:
            if not filename.endswith((".html", ".xml", ".txt", ".json", ".css", ".js")):
                continue
            filepath = os.path.join(root_dir, filename)
            try:
                content = Path(filepath).read_text(encoding="utf-8")
                if token in content:
                    Path(filepath).write_text(content.replace(token, "[REDACTED]"), encoding="utf-8")
                    scrubbed_count += 1
            except OSError as exc:
                logging.debug("[SiteBuilder] Skipped token scrub for %s: %s", filepath, exc)
    return scrubbed_count


class SiteBuildManager:
    """Thread-safe static site build manager with structured ring-buffer log."""

    def __init__(self, paths: Optional[CMSPaths] = None, max_log_lines: int = 1000):
        self._paths = paths or get_default_paths()
        self._lock = threading.RLock()
        self._build_running = False
        self._log_lines: deque[str] = deque(maxlen=max_log_lines)
        self._stylesheet: str = "light.css"
        self._output_dir: str = str(self._paths.publish_dir)
        self._last_build_iso: str = ""

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._build_running

    @property
    def stylesheet(self) -> str:
        with self._lock:
            return self._stylesheet

    @property
    def output_dir(self) -> str:
        with self._lock:
            return self._output_dir

    def log(self, message: str) -> None:
        formatted_line = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
        with self._lock:
            self._log_lines.append(formatted_line)

    def clear_log(self) -> None:
        with self._lock:
            self._log_lines.clear()

    def get_log_snapshot(self, deploy_running: bool = False) -> dict:
        with self._lock:
            out_dir = self._output_dir
            built_exists = os.path.exists(out_dir) and any(os.scandir(out_dir)) if os.path.exists(out_dir) else False
            return {
                "running": self._build_running,
                "deploy_running": deploy_running,
                "lines": list(self._log_lines),
                "log": list(self._log_lines),
                "last_build_iso": self._last_build_iso,
                "built_exists": built_exists,
                "stylesheet": self._stylesheet,
                "output_dir": out_dir,
            }

    def get_status(self) -> dict:
        return self.get_log_snapshot()

    def validate_web_output_dir(self, requested_dir: Optional[str]) -> Path:
        """Confine web-supplied output_dir strictly inside `self._paths.storage_root`."""
        if not requested_dir or not str(requested_dir).strip():
            return self._paths.publish_dir
        candidate = Path(str(requested_dir).strip()).resolve()
        storage_root = self._paths.storage_root.resolve()
        mfdb_root = self._paths.mfdb_dir.resolve()
        try:
            candidate.relative_to(storage_root)
        except ValueError as exc:
            raise ValueError(f"Output directory must reside inside {storage_root}") from exc
        if candidate == storage_root or candidate == mfdb_root or mfdb_root in candidate.parents:
            raise ValueError("Output directory cannot overwrite storage root or mfdb directory.")
        return candidate

    def run_build(self, options: Optional[BuildOptions] = None) -> bool:
        """Execute a full synchronous static site build via modular stages."""
        opts = options or BuildOptions(output_dir=self._output_dir, stylesheet=None)
        output_dir = str(opts.output_dir) if opts.output_dir else str(self._paths.publish_dir)
        requested_css = (opts.stylesheet or "").strip()
        if not requested_css and self._paths.manifest_path.exists():
            try:
                _tmp_db = get_db(paths=self._paths)
                _tmp_db.mount()
                _cfg_row = next(
                    (r for r in _tmp_db.get_records("SiteConfig") if r.get("sys_key") == "active_stylesheet"),
                    None,
                )
                if _cfg_row and str(_cfg_row.get("sys_value") or "").strip():
                    requested_css = str(_cfg_row["sys_value"]).strip()
            except Exception:
                pass
        requested_css = requested_css or self._stylesheet or "light.css"

        with self._lock:
            self._output_dir = output_dir
            self._stylesheet = requested_css

        self.log("Initializing Build...")
        if not self._paths.manifest_path.exists():
            self.log("ERROR: Master DB missing.")
            return False

        try:
            SkeletonBuilder(force=False, output_dir=self._paths.templates_dir).build_all_skeletons()
        except OSError as exc:
            logging.debug("[SiteBuilder] Skeleton refresh skipped: %s", exc)

        selected_css = self._prepare_assets_and_theme(output_dir, requested_css)
        build_ctx = self._load_site_dataset(opts, selected_css)
        project_meta_index = self._index_project_metadata(build_ctx)

        feed_items = self._build_pages(output_dir, build_ctx, project_meta_index, opts)
        feed_items.extend(self._copy_standalone_apps(output_dir, build_ctx["standalone_apps"]))
        self._build_feeds(output_dir, build_ctx, feed_items)
        self._finalize_seo_and_scrub(output_dir, build_ctx, feed_items)

        with self._lock:
            self._last_build_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self.log("Build Complete!")
        return True

    def _prepare_assets_and_theme(self, output_dir: str, requested_css: str) -> str:
        """Copy media assets, ensure light/dark card backdrops, and apply allowlisted CSS."""
        os.makedirs(output_dir, exist_ok=True)
        dst_assets = os.path.join(output_dir, "assets")
        if self._paths.assets_dir.exists():
            if os.path.exists(dst_assets):
                shutil.rmtree(dst_assets)
            shutil.copytree(str(self._paths.assets_dir), dst_assets)
            self.log("Assets copied.")
        else:
            os.makedirs(dst_assets, exist_ok=True)

        for card_backdrop in (DEFAULT_FEED_CARD_LIGHT, DEFAULT_FEED_CARD_DARK):
            dst_card = os.path.join(dst_assets, card_backdrop)
            src_card = self._paths.brand_assets_dir / card_backdrop
            if not os.path.exists(dst_card) and src_card.exists():
                shutil.copy2(str(src_card), dst_card)

        seo_pack_dir = self._paths.brand_assets_dir / "seo"
        if seo_pack_dir.exists():
            icons_src = seo_pack_dir / "icons"
            if icons_src.exists():
                for icon_file in icons_src.iterdir():
                    if icon_file.is_file():
                        shutil.copy2(str(icon_file), os.path.join(output_dir, icon_file.name))
            for sub in ("og", "rich"):
                sub_src = seo_pack_dir / sub
                if sub_src.exists():
                    sub_dst = os.path.join(dst_assets, sub)
                    os.makedirs(sub_dst, exist_ok=True)
                    for asset_file in sub_src.iterdir():
                        if asset_file.is_file():
                            shutil.copy2(str(asset_file), os.path.join(sub_dst, asset_file.name))

        ensure_default_stylesheets(self._paths.styles_dir)
        allowed_sheets = set(list_stylesheets(self._paths.styles_dir))
        selected_css = requested_css
        if selected_css not in allowed_sheets:
            self.log(f"Warning: Rejected invalid stylesheet '{selected_css}'; falling back to light.css")
            selected_css = "light.css"
        css_source_path = Path(bejson_safe_join(str(self._paths.styles_dir), selected_css))
        shutil.copy2(str(css_source_path), os.path.join(output_dir, "style.css"))
        self.log(f"Stylesheet applied: {selected_css}")
        return selected_css

    def _load_site_dataset(self, opts: BuildOptions, selected_css: str) -> dict[str, Any]:
        """Load all MFDB entities, SiteConfig, skeleton config, and GitHub settings."""
        db = get_db(paths=self._paths)
        db.mount()

        site_conf = {
            row["sys_key"]: row["sys_value"]
            for row in db.get_records("SiteConfig")
            if "sys_key" in row
        }
        gh_settings = gh_get_settings(db=db, paths=self._paths)
        gh_stats_enabled = gh_settings.get("github_stats_enabled", "true") == "true"
        gh_is_online = False
        if gh_stats_enabled and opts.probe_github_online:
            gh_is_online = gh_check_connectivity(timeout=2.0)
            self.log(f"GitHub connectivity probe: {'ONLINE' if gh_is_online else 'OFFLINE (using cached stats fallback)'}.")

        categories = db.get_records("Category")
        pages = db.get_records("PageRecord")
        nav_records = db.get_records("NavLink")
        social_records = db.get_records("SocialLink")
        standalone_apps = db.get_records("StandaloneApp")
        ad_units = db.get_records("AdUnit")
        external_media = db.get_records("ExternalMedia")

        site_title = site_conf.get("title", "boehnenelton2024")
        site_desc = site_conf.get("description", "Personal project showcase")
        default_author = site_conf.get("creator", "The Architect")
        base_url = opts.base_url_override or site_conf.get("base_url", "https://boehnenelton2024-blog.pages.dev")
        skeleton_config = get_skeleton_config(site_conf, skel_dir=self._paths.templates_dir, db=db, paths=self._paths)

        social_html = "".join(
            f'<a href="{sanitize_href(record.get("social_target_url", "#"))}" target="_blank" rel="noopener noreferrer" class="social-btn">'
            f'{_html_mod.escape(str(record.get("social_platform_name", "Social")))}</a>'
            for record in social_records
        )

        self.log(f"Global Shell: {skeleton_config['active_global_skeleton']} | Home Body: {skeleton_config['active_home_skeleton']}")
        return {
            "db": db,
            "selected_css": selected_css,
            "site_title": site_title,
            "site_desc": site_desc,
            "default_author": default_author,
            "base_url": base_url,
            "categories": categories,
            "pages": pages,
            "project_items": [page for page in pages if page.get("page_type") == "project"],
            "nav_records": nav_records,
            "standalone_apps": standalone_apps,
            "ad_units": ad_units,
            "external_media": external_media,
            "skeleton_config": skeleton_config,
            "wrapper_skel": read_skel(skeleton_config["active_global_skeleton"], skel_dir=self._paths.templates_dir),
            "base_tags": {
                "site_title": site_title,
                "site_description": site_desc,
                "current_year": datetime.now().year,
                "social_media_links": social_html,
                "custom_nav_links": get_custom_nav_html(nav_records, ""),
            },
            "gh_stats_enabled": gh_stats_enabled,
            "gh_strip_enabled": gh_settings.get("github_post_strip_enabled", "true") == "true",
            "gh_is_online": gh_is_online,
            "active_github_token": gh_resolve_token(db=db, explicit_token=opts.github_token, paths=self._paths),
        }

    def _index_project_metadata(self, build_ctx: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Read ProjectMeta rows and resolve optional GitHub telemetry for all Project pages."""
        gh_stats_enabled = build_ctx["gh_stats_enabled"]
        gh_is_online = build_ctx["gh_is_online"]
        active_token = build_ctx["active_github_token"]
        stats_cache = gh_load_cache(paths=self._paths) if gh_stats_enabled else {}
        project_meta_index: dict[str, dict[str, Any]] = {}

        for project_record in build_ctx["project_items"]:
            page_file = self._paths.pages_db_dir / f"{project_record['page_uuid']}.json"
            if not page_file.exists():
                continue
            try:
                project_doc = json.loads(page_file.read_text(encoding="utf-8"))
                project_field_map = Core.bejson_core_get_field_map(project_doc)
                parent_col_idx = project_field_map.get("Record_Type_Parent", 0)
                project_meta_row = next(
                    (row for row in project_doc.get("Values", []) if len(row) > parent_col_idx and row[parent_col_idx] == "ProjectMeta"),
                    None,
                )
                project_meta: dict[str, Any] = {}
                if project_meta_row:
                    for col_name in PROJECT_META_COLUMNS:
                        col_idx = project_field_map.get(col_name, -1)
                        if col_idx != -1 and len(project_meta_row) > col_idx:
                            project_meta[col_name] = project_meta_row[col_idx] or ""
                if gh_stats_enabled:
                    owner_repo = gh_extract_owner_repo(project_meta)
                    if owner_repo:
                        repo_stats = gh_get_stats(owner_repo[0], owner_repo[1], active_token, gh_is_online, stats_cache)
                        if repo_stats:
                            project_meta["project_github_stats"] = repo_stats
                project_meta_index[project_record["page_uuid"]] = {"item": project_record, "meta": project_meta}
            except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
                logging.debug("[SiteBuilder] Skipped project metadata for %s: %s", project_record.get("page_uuid"), exc)

        if gh_stats_enabled and gh_is_online and stats_cache:
            gh_save_cache(stats_cache, paths=self._paths)
        return project_meta_index

    def _build_pages(
        self,
        output_dir: str,
        build_ctx: dict[str, Any],
        project_meta_index: dict[str, dict[str, Any]],
        opts: BuildOptions,
    ) -> list[dict[str, Any]]:
        """Render all PageRecord entries (standard, project, external_link) to static HTML."""
        feed_items: list[dict[str, Any]] = []
        categories = build_ctx["categories"]
        selected_css = build_ctx["selected_css"]

        for page_item in build_ctx["pages"]:
            page_type = page_item.get("page_type", "page")
            if page_type == "external_link":
                feed_items.append({
                    "date": page_item.get("page_created_at") or datetime.now().strftime("%Y-%m-%d"),
                    "item": page_item,
                    "link": page_item.get("page_external_url", "#"),
                    "type": "external_link",
                    "target_attr": " target='_blank' rel='noopener noreferrer'",
                    "desc": "",
                })
                continue

            built_entry = self._build_single_page(output_dir, page_item, build_ctx, project_meta_index, opts, categories, selected_css)
            if built_entry is not None:
                feed_items.append(built_entry)
        return feed_items

    def _build_single_page(
        self,
        output_dir: str,
        page_item: dict[str, Any],
        build_ctx: dict[str, Any],
        project_meta_index: dict[str, dict[str, Any]],
        opts: BuildOptions,
        categories: list[dict],
        selected_css: str,
    ) -> Optional[dict[str, Any]]:
        page_type = page_item.get("page_type", "page")
        self.log(f"Building Page: {page_item.get('page_title', '')}")
        cat_record = next((cat for cat in categories if cat.get("cat_name") == page_item.get("page_cat_name")), None)
        cat_slug = cat_record["cat_slug"] if cat_record and cat_record.get("cat_slug") else "uncategorized"

        if page_type == "project":
            page_rel_link = f"projects/{page_item['page_slug']}/index.html"
            page_rel_prefix = "../../"
            target_dir = os.path.join(output_dir, "projects", page_item["page_slug"])
        else:
            page_rel_link = f"{page_type}/{cat_slug}/{page_item['page_slug']}/index.html"
            page_rel_prefix = "../../../"
            target_dir = os.path.join(output_dir, page_type, cat_slug, page_item["page_slug"])
        os.makedirs(target_dir, exist_ok=True)

        body_file = self._paths.pages_db_dir / f"{page_item['page_uuid']}.json"
        if not body_file.exists():
            return None

        try:
            page_doc = json.loads(body_file.read_text(encoding="utf-8"))
            field_map = Core.bejson_core_get_field_map(page_doc)
            idx_html = field_map.get("html_body", -1)
            idx_parent = field_map.get("Record_Type_Parent", 0)
            idx_desc = field_map.get("meta_description", -1)

            content_row = next((row for row in page_doc["Values"] if row[idx_parent] == "Content"), None)
            html_body = content_row[idx_html] if content_row and idx_html != -1 else ""
            meta_row = next((row for row in page_doc["Values"] if row[idx_parent] == "PageMeta"), None) if idx_desc != -1 else None
            page_desc = (meta_row[idx_desc] or "") if meta_row else ""
            if not page_desc:
                page_desc = generate_excerpt(html_body)

            page_author = page_item.get("page_author_name") or build_ctx["default_author"]
            page_date = page_item.get("page_created_at") or datetime.now().strftime("%Y-%m-%d")
            featured_img = page_item.get("page_featured_img")
            if is_missing_or_default_image(featured_img):
                captured = self._discover_featured_image(page_item, page_type, html_body, content_row, field_map, build_ctx["standalone_apps"])
                if captured:
                    featured_img = captured
                    page_item = dict(page_item, page_featured_img=captured)
                    if opts.persist_captured_images:
                        with DB_WRITE_LOCK:
                            try:
                                build_ctx["db"].update_record("PageRecord", "page_uuid", page_item["page_uuid"], {"page_featured_img": captured})
                            except Exception as exc:
                                logging.debug("[SiteBuilder] Could not persist captured image: %s", exc)

            if is_missing_or_default_image(featured_img):
                feat_img_html = render_default_overlay_card_media(
                    title=page_item.get("page_title", "Untitled"),
                    category=page_item.get("page_cat_name") or page_type.upper(),
                    rel_prefix=page_rel_prefix,
                    theme_stylesheet=selected_css,
                    wrapper_class="article-featured-default-wrap",
                    img_class="article-featured-image",
                )
            else:
                feat_img_html = f'<img src="{_html_mod.escape(str(page_rel_prefix), quote=True)}assets/{_html_mod.escape(str(featured_img), quote=True)}" class="article-featured-image">'

            feat_diag_html = self._render_featured_diagram(page_item)
            project_meta_data = dict((project_meta_index.get(page_item["page_uuid"]) or {}).get("meta") or {}) if page_type == "project" else {}
            rendered_body = render_page(
                page_type,
                {
                    "page_title": page_item.get("page_title", ""),
                    "html_body": html_body,
                    "page_external_url": page_item.get("page_external_url"),
                    "page_featured_img": featured_img,
                    "page_featured_video_url": page_item.get("page_featured_video_url"),
                },
                meta_data=project_meta_data or None,
            )

            linked_proj_uuid = (page_item.get("page_project_uuid") or "").strip()
            if page_type != "project" and build_ctx["gh_strip_enabled"] and linked_proj_uuid in project_meta_index:
                linked_entry = project_meta_index[linked_proj_uuid]
                linked_item = linked_entry["item"]
                linked_href = f"{page_rel_prefix}projects/{linked_item['page_slug']}/index.html"
                feat_img_html = feat_img_html + "\n" + render_project_link_strip(linked_item.get("page_title", "Project"), linked_href, linked_entry["meta"])

            if page_type == "project":
                rendered_body += self._render_bound_project_posts(page_item, build_ctx["pages"], categories, page_rel_prefix)

            article_skel_name = self._resolve_article_skeleton(page_item, build_ctx["skeleton_config"]["active_article_skeleton"])
            article_skel = read_skel(article_skel_name, skel_dir=self._paths.templates_dir)
            if feat_diag_html and "{{featured_diagram_html}}" not in article_skel:
                feat_img_html = feat_img_html + "\n" + feat_diag_html

            base_url = build_ctx["base_url"]
            og_img_url, og_img_mime = self._resolve_social_og_image(output_dir, base_url, featured_img, selected_css)
            page_tags = build_ctx["base_tags"].copy()
            page_tags.update({
                "page_title": page_item.get("page_title", ""),
                "rel_prefix": page_rel_prefix,
                "custom_nav_links": get_custom_nav_html(build_ctx["nav_records"], page_rel_prefix),
                "sidebar_categories": get_sidebar_html(categories, page_rel_prefix),
                "nav_apps": get_apps_nav_html(build_ctx["standalone_apps"], page_rel_prefix),
                "nav_projects": get_projects_nav_html(build_ctx["project_items"], categories, page_rel_prefix),
                "breadcrumb_html": generate_breadcrumbs_html(
                    page_type=page_type,
                    title=page_item.get("page_title", ""),
                    rel_prefix=page_rel_prefix,
                    cat_name=page_item.get("page_cat_name", "Uncategorized"),
                    cat_slug=cat_slug,
                ),
                **build_seo_meta_tags(
                    page_type=page_type,
                    title=page_item.get("page_title", ""),
                    description=page_desc or build_ctx["site_desc"],
                    current_url=f"{base_url.rstrip('/')}/{page_rel_link}" if base_url else "",
                    site_title=build_ctx["site_title"],
                    base_url=base_url,
                    og_image_url=og_img_url,
                    og_image_type=og_img_mime,
                    date_published=page_date,
                    author=page_author,
                ),
                "article_title": page_item.get("page_title", ""),
                "category": page_item.get("page_cat_name", "Uncategorized"),
                "article_body": rendered_body,
                "featured_image_html": feat_img_html,
                "featured_diagram_html": feat_diag_html,
                "topical_links_section": generate_topical_links_block(page_item, build_ctx["external_media"]),
                "related_content_section": (
                    generate_related_block(build_ctx["pages"], page_item, build_ctx["default_author"], categories, page_rel_prefix, theme_stylesheet=selected_css)
                    + generate_ad_block(build_ctx["ad_units"], page_rel_prefix)
                ),
                "timestamp": f"{page_date} \u2022 {page_author}",
            })
            page_tags["main_content_injection"] = apply_tags(article_skel, page_tags)
            final_html = apply_tags(apply_tags(build_ctx["wrapper_skel"], page_tags), page_tags)
            Path(target_dir, "index.html").write_text(final_html, encoding="utf-8")

            return {
                "date": page_date,
                "item": page_item,
                "link": page_rel_link,
                "type": page_type if page_type in ("project", "news") else "page",
                "desc": page_desc,
                "era": project_meta_data.get("project_bejson_era", ""),
            }
        except Exception as exc:
            self.log(f"Error processing {page_item.get('page_title', '')}: {exc}")
            return None

    def _render_featured_diagram(self, page_item: dict[str, Any]) -> str:
        diagram_name = (page_item.get("page_featured_diagram") or "").strip()
        if not diagram_name or diagram_name.lower() == "none":
            return ""
        diagram_path = self._paths.assets_dir / diagram_name
        if not diagram_path.exists():
            return ""
        try:
            from lib_bejson_CMS_diagrams import cms_diagrams_render_inline_from_file
            return cms_diagrams_render_inline_from_file(str(diagram_path)) or ""
        except Exception as exc:
            self.log(f"Warning: Error rendering Header Diagram '{diagram_name}': {exc}")
            return ""

    def _render_bound_project_posts(
        self,
        project_item: dict[str, Any],
        all_pages: list[dict],
        categories: list[dict],
        rel_prefix: str,
    ) -> str:
        bound_posts = [
            post for post in all_pages
            if post.get("page_type") != "project" and (post.get("page_project_uuid") or "").strip() == project_item["page_uuid"]
        ]
        if not bound_posts:
            return ""
        list_items = []
        for post in bound_posts:
            post_cat = next((cat for cat in categories if cat.get("cat_name") == post.get("page_cat_name")), None)
            post_cat_slug = post_cat["cat_slug"] if post_cat and post_cat.get("cat_slug") else "uncategorized"
            post_href = f"{rel_prefix}{post.get('page_type', 'page')}/{post_cat_slug}/{post['page_slug']}/index.html"
            list_items.append(
                f'<li style="margin-bottom:6px;"><a href="{post_href}" style="color:var(--primary-color,#DE2626);text-decoration:underline;font-weight:600;">'
                f'{post.get("page_title", "Post")}</a> <span style="color:var(--text-muted,#666);font-size:0.82rem;">({post.get("page_created_at") or ""})</span></li>'
            )
        return (
            '<div style="margin-top:28px;padding-top:18px;border-top:1px solid var(--border-color,#E0E0E0);">'
            '<h3 style="margin:0 0 10px;">Linked Articles &amp; Devlogs</h3>'
            '<ul style="margin:0;padding-left:18px;">' + "".join(list_items) + "</ul></div>"
        )

    def _resolve_article_skeleton(self, page_item: dict[str, Any], default_skel: str) -> str:
        override = (page_item.get("page_template_key") or "").strip()
        if not override or override in ("blank", "default"):
            return default_skel
        candidate = override if override.endswith(".html") else f"Article_{override}_Skeleton.html"
        return candidate if (self._paths.templates_dir / candidate).exists() else default_skel

    def _copy_standalone_apps(self, output_dir: str, standalone_apps: list[dict]) -> list[dict[str, Any]]:
        app_feed_items: list[dict[str, Any]] = []
        for app_record in standalone_apps:
            src_dir = self._paths.apps_storage_dir / app_record["app_uuid"]
            dst_dir = os.path.join(output_dir, "apps", app_record["app_slug"])
            if not src_dir.exists():
                continue
            if os.path.exists(dst_dir):
                shutil.rmtree(dst_dir)
            shutil.copytree(str(src_dir), dst_dir)
            app_feed_items.append({
                "date": app_record.get("app_created_at", datetime.now().strftime("%Y-%m-%d")),
                "item": {
                    "page_title": app_record["app_name"],
                    "page_featured_img": app_record.get("app_featured_img"),
                    "page_uuid": app_record["app_uuid"],
                },
                "link": f"apps/{app_record['app_slug']}/{app_record.get('app_entry_file', 'index.html')}",
                "type": "app",
                "desc": app_record.get("app_description", ""),
            })
        return app_feed_items

    def _write_feed_page(self, output_path: Path, skel_name: str, tags: dict[str, Any], wrapper_skel: str) -> None:
        tags["main_content_injection"] = apply_tags(read_skel(skel_name, skel_dir=self._paths.templates_dir), tags)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(apply_tags(apply_tags(wrapper_skel, tags), tags), encoding="utf-8")

    def _build_feeds(self, output_dir: str, build_ctx: dict[str, Any], feed_items: list[dict[str, Any]]) -> None:
        """Render Home, Applications, Projects, and per-Category index pages."""
        skel_cfg = build_ctx["skeleton_config"]
        categories = build_ctx["categories"]
        selected_css = build_ctx["selected_css"]
        default_author = build_ctx["default_author"]
        wrapper_skel = build_ctx["wrapper_skel"]

        def _nav_tags(rel_prefix: str) -> dict[str, Any]:
            tags = build_ctx["base_tags"].copy()
            tags.update({
                "rel_prefix": rel_prefix,
                "sidebar_categories": get_sidebar_html(categories, rel_prefix),
                "nav_apps": get_apps_nav_html(build_ctx["standalone_apps"], rel_prefix),
                "nav_projects": get_projects_nav_html(build_ctx["project_items"], categories, rel_prefix),
                "custom_nav_links": get_custom_nav_html(build_ctx["nav_records"], rel_prefix),
            })
            return tags

        # 1. Home feed
        self.log(f"Generating Home Feed ({skel_cfg['active_home_skeleton']})...")
        recent_items = sorted(feed_items, key=lambda entry: entry["date"] or "", reverse=True)[:15]
        home_grid = "".join(
            generate_card_html(entry["item"], entry["link"], entry.get("target_attr", ""), entry["type"].upper(), entry["date"], default_author, "", entry.get("desc", ""), theme_stylesheet=selected_css)
            for entry in recent_items
        )
        home_feed_enabled = str(skel_cfg.get("home_feed_enabled", "true")).lower() in ("true", "1", "yes", "on")
        bar_pos = str(skel_cfg.get("home_category_bar_position", "below_bulletin")).lower().strip()
        category_bar_html = generate_horizontal_category_bar(categories, "")
        home_tags = _nav_tags("")
        sorted_all = sorted(feed_items, key=lambda entry: entry["date"] or "", reverse=True)
        news_entries = [entry for entry in sorted_all if entry["type"] == "news"]
        non_news_posts = [entry for entry in sorted_all if entry["type"] in ("page", "project")]
        featured_news_entry = news_entries[0] if news_entries else (non_news_posts[0] if non_news_posts else None)
        featured_news_uuid = ((featured_news_entry or {}).get("item") or {}).get("page_uuid")
        recent_post_entry = next(
            (entry for entry in non_news_posts if (entry.get("item") or {}).get("page_uuid") != featured_news_uuid),
            non_news_posts[0] if non_news_posts else None,
        )
        link_list_entries = [
            entry for entry in sorted_all
            if entry["type"] != "app" and (entry.get("item") or {}).get("page_uuid") != featured_news_uuid
        ]
        home_tags.update({
            "page_title": "Home",
            "featured_news_stage": generate_featured_news_stage_html(featured_news_entry, "", theme_stylesheet=selected_css),
            "recent_post_spotlight": generate_recent_post_spotlight_html(recent_post_entry, "", theme_stylesheet=selected_css),
            "newest_pages_link_list": generate_minimal_link_list_html(link_list_entries, limit=10),
            "breadcrumb_html": generate_breadcrumbs_html("home", rel_prefix=""),
            **build_seo_meta_tags(
                page_type="home",
                title=build_ctx["site_title"],
                description=build_ctx["site_desc"],
                current_url=f"{build_ctx['base_url'].rstrip('/')}/" if build_ctx["base_url"] else "",
                site_title=build_ctx["site_title"],
                base_url=build_ctx["base_url"],
                og_image_url=self._resolve_social_og_image(output_dir, build_ctx["base_url"], None, selected_css)[0],
                og_image_type="image/png",
                author=build_ctx["default_author"],
            ),
            "content_grid": home_grid + generate_ad_block(build_ctx["ad_units"], ""),
            "home_feed_display_style": "" if home_feed_enabled else "display:none;",
            "category_bar_above_html": category_bar_html if bar_pos == "above_bulletin" else "",
            "category_bar_below_html": category_bar_html if bar_pos == "below_bulletin" else "",
        })
        home_tags.update(build_home_bulletin_tags(skel_cfg, rel_prefix=""))
        self._write_feed_page(Path(output_dir, "index.html"), skel_cfg["active_home_skeleton"], home_tags, wrapper_skel)

        # 2. Apps feed
        self.log(f"Generating Apps Feed ({skel_cfg['active_apps_skeleton']})...")
        apps_grid = "".join(
            generate_card_html(entry["item"], entry["link"].replace("apps/", ""), "", "APP", entry["date"], default_author, "../", entry.get("desc", ""), theme_stylesheet=selected_css)
            for entry in feed_items if entry["type"] == "app"
        )
        apps_tags = _nav_tags("../")
        apps_tags.update({
            "page_title": "Applications",
            "breadcrumb_html": generate_breadcrumbs_html("app", title="Applications", rel_prefix="../", is_feed=True),
            **build_seo_meta_tags(
                page_type="app",
                title="Applications",
                description="Interactive web tools, standalone utilities, and browser applications.",
                current_url=f"{build_ctx['base_url'].rstrip('/')}/apps/" if build_ctx["base_url"] else "",
                site_title=build_ctx["site_title"],
                base_url=build_ctx["base_url"],
                og_image_url=self._resolve_social_og_image(output_dir, build_ctx["base_url"], None, selected_css, "default_og_apps.png")[0],
                og_image_type="image/png",
                author=build_ctx["default_author"],
            ),
            "content_grid": apps_grid + generate_ad_block(build_ctx["ad_units"], "../"),
        })
        self._write_feed_page(Path(output_dir, "apps", "index.html"), skel_cfg["active_apps_skeleton"], apps_tags, wrapper_skel)

        # 3. Projects feed
        self.log(f"Generating Projects Feed ({skel_cfg['active_projects_skeleton']})...")
        projects_only = sorted([entry for entry in feed_items if entry["type"] == "project"], key=lambda entry: entry["date"] or "", reverse=True)
        projects_grid = "".join(
            generate_card_html(
                entry["item"], f"../{entry['link']}", entry.get("target_attr", ""),
                f"PROJECT · {entry['era']}" if entry.get("era") else "PROJECT",
                entry["date"], default_author, "../", entry.get("desc", ""), theme_stylesheet=selected_css,
            )
            for entry in projects_only
        )
        projects_tags = _nav_tags("../")
        projects_tags.update({
            "page_title": "Projects",
            "breadcrumb_html": generate_breadcrumbs_html("project", title="Projects", rel_prefix="../", is_feed=True),
            **build_seo_meta_tags(
                page_type="project_feed",
                title="Projects",
                description="Technical projects, repositories, video walkthroughs, and public design notepads.",
                current_url=f"{build_ctx['base_url'].rstrip('/')}/projects/" if build_ctx["base_url"] else "",
                site_title=build_ctx["site_title"],
                base_url=build_ctx["base_url"],
                og_image_url=self._resolve_social_og_image(output_dir, build_ctx["base_url"], None, selected_css, "default_og_projects.png")[0],
                og_image_type="image/png",
                author=build_ctx["default_author"],
            ),
            "content_grid": projects_grid + generate_ad_block(build_ctx["ad_units"], "../"),
        })
        self._write_feed_page(Path(output_dir, "projects", "index.html"), skel_cfg["active_projects_skeleton"], projects_tags, wrapper_skel)

        # 4. Category feeds
        for cat in categories:
            cat_name = cat.get("cat_name") or cat.get("category_name")
            if not cat_name:
                continue
            cat_slug = cat.get("cat_slug") or cat.get("category_slug") or "uncategorized"
            self.log(f"Generating Category: {cat_name} ({skel_cfg['active_category_skeleton']})")
            cat_items = [
                entry for entry in feed_items
                if entry["type"] in ("page", "project", "news", "external_link") and entry["item"].get("page_cat_name") == cat_name
            ]
            cat_grid = "".join(
                generate_card_html(
                    entry["item"],
                    entry["link"] if entry["type"] == "external_link" else f"../../{entry['link']}",
                    entry.get("target_attr", ""), entry["type"].upper(), entry["date"],
                    default_author, "../../", entry.get("desc", ""), theme_stylesheet=selected_css,
                )
                for entry in cat_items
            )
            cat_tags = _nav_tags("../../")
            cat_tags.update({
                "page_title": cat_name,
                "breadcrumb_html": generate_breadcrumbs_html("category", title=cat_name, rel_prefix="../../", is_feed=True),
                **build_seo_meta_tags(
                    page_type="category",
                    title=cat_name,
                    description=f"Browsing all posts and projects in {cat_name}.",
                    current_url=f"{build_ctx['base_url'].rstrip('/')}/category/{cat_slug}/" if build_ctx["base_url"] else "",
                    site_title=build_ctx["site_title"],
                    base_url=build_ctx["base_url"],
                    og_image_url=self._resolve_social_og_image(output_dir, build_ctx["base_url"], None, selected_css)[0],
                    og_image_type="image/png",
                    author=build_ctx["default_author"],
                ),
                "category_name": cat_name,
                "category_description": f"Browsing all items in {cat_name}.",
                "content_grid": cat_grid + generate_ad_block(build_ctx["ad_units"], "../../"),
            })
            self._write_feed_page(Path(output_dir, "category", cat_slug, "index.html"), skel_cfg["active_category_skeleton"], cat_tags, wrapper_skel)

    def _resolve_social_og_image(
        self,
        output_dir: str,
        base_url: str,
        featured_img: Optional[str],
        selected_css: str,
        default_og_filename: Optional[str] = None,
    ) -> tuple[str, str]:
        """Return (absolute_og_url, mime_type) for 1200x630 PNG/JPG social cards.

        Auto-transcodes custom page images (including .webp) into 1200x630 sRGB JPEG
        twins under assets/og/ so social crawlers never receive WebP or bad ratios.
        """
        base = (base_url or "").rstrip("/")
        if not base:
            return "", "image/png"

        fallback_name = default_og_filename or (
            "default_og_dark.png" if "dark" in (selected_css or "").lower() else "default_og_light.png"
        )
        og_dir = Path(output_dir) / "assets" / "og"
        og_dir.mkdir(parents=True, exist_ok=True)

        if featured_img and not is_missing_or_default_image(featured_img):
            assets_root = (Path(output_dir) / "assets").resolve()
            try:
                src_img = (assets_root / str(featured_img)).resolve()
                src_img.relative_to(assets_root)
            except (ValueError, OSError):
                src_img = None
            if src_img is not None and src_img.exists() and src_img.is_file() and src_img.stat().st_size <= 20 * 1024 * 1024:
                safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", src_img.stem).strip("_")[:80] or "page"
                out_name = f"{safe_stem}_og.jpg"
                out_path = og_dir / out_name
                if not out_path.exists():
                    try:
                        from PIL import Image, ImageOps
                        Image.MAX_IMAGE_PIXELS = 40_000_000
                        with Image.open(src_img) as im:
                            rgb = im.convert("RGB")
                            fitted = ImageOps.fit(rgb, (1200, 630), method=Image.Resampling.LANCZOS)
                            fitted.save(out_path, format="JPEG", quality=86, optimize=True)
                    except Exception as exc:
                        logging.debug("[SiteBuilder] OG transcode fallback for %s: %s", featured_img, exc)
                if out_path.exists():
                    return f"{base}/assets/og/{out_name}", "image/jpeg"

        return f"{base}/assets/og/{fallback_name}", "image/png"

    def _finalize_seo_and_scrub(self, output_dir: str, build_ctx: dict[str, Any], feed_items: list[dict[str, Any]]) -> None:
        self.log("Generating sitemap.xml, robots.txt, and site.webmanifest...")
        write_sitemap_and_robots(output_dir, build_ctx["base_url"], feed_items, build_ctx["categories"])
        is_dark = "dark" in (build_ctx["selected_css"] or "").lower()
        write_web_manifest(
            output_dir,
            build_ctx["site_title"],
            build_ctx["site_desc"],
            theme_color="#DE2626",
            background_color="#000000" if is_dark else "#FFFFFF",
        )
        token = build_ctx["active_github_token"]
        if token:
            leaked_count = scrub_token_from_output(output_dir, token)
            if leaked_count:
                self.log(f"Security guard scrubbed token reference from {leaked_count} output file(s).")

    def _discover_featured_image(
        self,
        page_item: dict,
        page_type: str,
        html_body: str,
        content_row: Optional[list],
        field_map: dict,
        standalone_apps: list[dict],
    ) -> Optional[str]:
        """Read-only featured image discovery for pages missing an explicit image."""
        external_link = page_item.get("page_external_url") or ""
        if page_type == "app" or "/apps/" in external_link:
            for app_record in standalone_apps:
                if (
                    app_record.get("app_uuid") == page_item.get("page_uuid")
                    or (app_record.get("app_slug") and f"/apps/{app_record.get('app_slug')}/" in external_link)
                    or app_record.get("app_name") == page_item.get("page_title")
                ):
                    app_img = app_record.get("app_featured_img")
                    if app_img and not is_missing_or_default_image(app_img):
                        return app_img

        if html_body:
            for asset_match in re.findall(r'(?:src|content)=[\'"](?:(?:\.\.\/)*|\/)assets\/([^\'"\?#]+)', html_body):
                basename = os.path.basename(asset_match)
                if (self._paths.assets_dir / basename).exists() and not is_missing_or_default_image(basename):
                    return basename

        idx_md = field_map.get("markdown_body", -1)
        md_body = content_row[idx_md] if content_row and idx_md != -1 else ""
        if md_body:
            fm_match = re.search(r"^---\s*\n(.*?)\n---", md_body, re.DOTALL)
            if fm_match:
                img_match = re.search(
                    r"(?:featured_img|featured_image|image|hero_image|cover_image):\s*[\'\"]?([^\'\"\r\n]+)",
                    fm_match.group(1),
                    re.IGNORECASE,
                )
                if img_match:
                    basename = os.path.basename(img_match.group(1).strip())
                    if (self._paths.assets_dir / basename).exists():
                        return basename
            for asset_match in re.findall(r'!\[[^\]]*\]\((?:(?:\.\.\/)*|\/)assets\/([^\'"\)\?#]+)\)', md_body):
                basename = os.path.basename(asset_match)
                if (self._paths.assets_dir / basename).exists() and not is_missing_or_default_image(basename):
                    return basename

        if page_item.get("page_slug"):
            clean_slug = page_item["page_slug"].replace("-", "_")
            for ext in (".webp", ".png", ".svg", ".jpg", ".jpeg"):
                for pattern in (f"{clean_slug}_hero{ext}", f"{clean_slug}{ext}"):
                    if (self._paths.assets_dir / pattern).exists():
                        return pattern
        return None

    def start_build_async(
        self,
        stylesheet: Optional[str] = None,
        output_dir: Optional[str | Path] = None,
        github_token: Optional[str] = None,
    ) -> tuple[bool, str]:
        with self._lock:
            if self._build_running:
                return False, "A static site build is already running."
            self._build_running = True
            self._log_lines.clear()
            target_sheet = (stylesheet or self._stylesheet or "light.css").strip()
            target_out = str(output_dir) if output_dir else self._output_dir
            self._stylesheet = target_sheet
            self._output_dir = target_out

        opts = BuildOptions(output_dir=target_out, stylesheet=target_sheet, github_token=github_token)

        def _build_worker():
            try:
                self.run_build(opts)
            except Exception as exc:
                self.log(f"[Build Error] {exc}")
            finally:
                with self._lock:
                    self._build_running = False

        threading.Thread(target=_build_worker, name="cms-site-builder", daemon=True).start()
        return True, "Build started."
