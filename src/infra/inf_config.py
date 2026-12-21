# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 2 Infrastructure: Configuration, Canonical Schema Registry & Port Adapter.

Wraps `lib_bejson_CMS_cms_ports` (config.json) and provides typed SiteConfig /
ExternalConfig accessors plus the single-source-of-truth configuration schema
shared by both `cms-manage.py` (CLI) and the Admin Dashboard (`/site`, `/publish`),
without importing Flask.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
import lib_bejson_CMS_cms_ports as CMSPorts  # noqa: E402

DEFAULT_PREVIEW_PORT: int = 8000

# Canonical catalog of all SiteConfig keys managed by BEJSON_CMS (CLI + Dashboard parity).
SITE_CONFIG_SCHEMA: List[Dict[str, Any]] = [
    # --- Site Identity & Theme ---
    {
        "key": "title",
        "section": "site",
        "label": "Site Title",
        "type": "text",
        "default": "boehnenelton2024",
        "description": "Primary website title shown in header, hero, and SEO tags.",
    },
    {
        "key": "creator",
        "section": "site",
        "label": "Author / Creator",
        "type": "text",
        "default": "Elton Boehnen",
        "description": "Default site author used in SEO metadata and fallback bylines.",
    },
    {
        "key": "description",
        "section": "site",
        "label": "Site Description",
        "type": "textarea",
        "default": "Zero-SQL BEJSON & System Architecture",
        "description": "Tagline shown in the homepage hero, SEO description, and manifest.",
    },
    {
        "key": "base_url",
        "section": "site",
        "label": "Canonical Base URL",
        "type": "text",
        "default": "https://boehnenelton2024.pages.dev",
        "description": "Absolute production URL used for canonical links, Open Graph, and sitemap.xml.",
    },
    {
        "key": "active_stylesheet",
        "section": "site",
        "label": "Default Theme Stylesheet",
        "type": "stylesheet",
        "default": "light.css",
        "description": "Default CSS theme applied during CLI and Dashboard static builds.",
    },
    # --- Skeleton & Layout Slots ---
    {
        "key": "active_global_skeleton",
        "section": "skeletons",
        "label": "Global Master Shell",
        "type": "skeleton",
        "default": "Global_Skeleton.html",
        "description": "Master wrapper skeleton (header, sidebar, breadcrumbs, footer).",
    },
    {
        "key": "active_home_skeleton",
        "section": "skeletons",
        "label": "Homepage Body Skeleton",
        "type": "skeleton",
        "default": "Home_Skeleton.html",
        "description": "Homepage body layout (Home_Skeleton, Home_Bulletin_Skeleton, Home_News_Skeleton).",
    },
    {
        "key": "active_article_skeleton",
        "section": "skeletons",
        "label": "Article / Page Body Skeleton",
        "type": "skeleton",
        "default": "Article_Skeleton.html",
        "description": "Default skeleton for posts, pages, projects, and news articles.",
    },
    {
        "key": "active_category_skeleton",
        "section": "skeletons",
        "label": "Category Feed Skeleton",
        "type": "skeleton",
        "default": "Category_Skeleton.html",
        "description": "Layout for /category/<slug>/ feed pages.",
    },
    {
        "key": "active_apps_skeleton",
        "section": "skeletons",
        "label": "Applications Feed Skeleton",
        "type": "skeleton",
        "default": "Apps_Feed_Skeleton.html",
        "description": "Layout for /apps/ index feed.",
    },
    {
        "key": "active_projects_skeleton",
        "section": "skeletons",
        "label": "Projects Feed Skeleton",
        "type": "skeleton",
        "default": "Projects_Feed_Skeleton.html",
        "description": "Layout for /projects/ index feed.",
    },
    {
        "key": "active_app_detail_skeleton",
        "section": "skeletons",
        "label": "Application Detail Skeleton",
        "type": "skeleton",
        "default": "App_Skeleton.html",
        "description": "Detail template for standalone app wrappers.",
    },
    {
        "key": "active_author_skeleton",
        "section": "skeletons",
        "label": "Author Profile Skeleton",
        "type": "skeleton",
        "default": "Author_Skeleton.html",
        "description": "Layout for author profile pages.",
    },
    # --- Homepage Bulletin & Feed ---
    {
        "key": "home_bulletin_enabled",
        "section": "bulletin",
        "label": "Home Bulletin Enabled",
        "type": "bool",
        "default": "true",
        "choices": ["true", "false"],
        "description": "Show or hide the featured bulletin card on Home_Bulletin_Skeleton.",
    },
    {
        "key": "home_bulletin_mode",
        "section": "bulletin",
        "label": "Home Bulletin Mode",
        "type": "select",
        "default": "standard",
        "choices": ["standard", "video"],
        "description": "Render standard text bulletin or YouTube video masterclass stage.",
    },
    {
        "key": "home_bulletin_badge",
        "section": "bulletin",
        "label": "Bulletin Kicker / Badge",
        "type": "text",
        "default": "FEATURED BULLETIN",
        "description": "Uppercase kicker label above the bulletin headline.",
    },
    {
        "key": "home_bulletin_title",
        "section": "bulletin",
        "label": "Bulletin Title",
        "type": "text",
        "default": "System Architecture Update",
        "description": "Main headline inside the featured bulletin card.",
    },
    {
        "key": "home_bulletin_text",
        "section": "bulletin",
        "label": "Bulletin Body Text",
        "type": "textarea",
        "default": "Explore the latest technical documentation, system releases, and architectural specifications.",
        "description": "Short summary copy displayed inside the bulletin card.",
    },
    {
        "key": "home_bulletin_video_url",
        "section": "bulletin",
        "label": "Bulletin YouTube Video URL",
        "type": "text",
        "default": "",
        "description": "YouTube URL or 11-char ID embedded when mode is 'video'.",
    },
    {
        "key": "home_bulletin_link",
        "section": "bulletin",
        "label": "Bulletin CTA Link URL",
        "type": "text",
        "default": "",
        "description": "Relative or absolute URL for the bulletin call-to-action link.",
    },
    {
        "key": "home_bulletin_link_label",
        "section": "bulletin",
        "label": "Bulletin CTA Link Label",
        "type": "text",
        "default": "Read Announcement",
        "description": "Label text for the bulletin call-to-action link.",
    },
    {
        "key": "home_feed_enabled",
        "section": "bulletin",
        "label": "Homepage Feed Enabled",
        "type": "bool",
        "default": "true",
        "choices": ["true", "false"],
        "description": "Toggle the Latest Entries card grid on the homepage.",
    },
    {
        "key": "home_category_bar_position",
        "section": "bulletin",
        "label": "Category Dock Strip Position",
        "type": "select",
        "default": "below_bulletin",
        "choices": ["below_bulletin", "above_bulletin", "hidden"],
        "description": "Position of the horizontal category pill bar on the homepage.",
    },
    # --- Cloudflare Pages Deployment ---
    {
        "key": "cf_project",
        "section": "cloudflare",
        "label": "Cloudflare Pages Project Name",
        "type": "text",
        "default": "",
        "description": "Target Cloudflare Pages project slug for wrangler deployments.",
    },
    {
        "key": "cf_account_pointer",
        "section": "cloudflare",
        "label": "Cloudflare Account ID Pointer",
        "type": "text",
        "default": "ENV:CLOUDFLARE_ACCOUNT_ID",
        "description": "Environment pointer (e.g. ENV:CLOUDFLARE_ACCOUNT_ID) for Cloudflare account ID.",
    },
    {
        "key": "cf_token_pointer",
        "section": "cloudflare",
        "label": "Cloudflare API Token Pointer",
        "type": "secret",
        "default": "ENV:CLOUDFLARE_API_TOKEN",
        "description": "Environment pointer (e.g. ENV:CLOUDFLARE_API_TOKEN) for Wrangler token.",
    },
    # --- GitHub Integration & Telemetry ---
    {
        "key": "github_username",
        "section": "github",
        "label": "GitHub Username",
        "type": "text",
        "default": "",
        "description": "Default GitHub account owner for repository sync and telemetry.",
    },
    {
        "key": "github_token_pointer",
        "section": "github",
        "label": "GitHub Token Pointer",
        "type": "secret",
        "default": "ENV:GITHUB_TOKEN",
        "description": "Environment pointer (e.g. ENV:GITHUB_TOKEN) for GitHub API requests.",
    },
    {
        "key": "github_stats_enabled",
        "section": "github",
        "label": "GitHub Live Stats Enabled",
        "type": "bool",
        "default": "true",
        "choices": ["true", "false"],
        "description": "Fetch/display repository stars, forks, and language badges during builds.",
    },
    {
        "key": "github_post_strip_enabled",
        "section": "github",
        "label": "Linked Project Strip on Posts",
        "type": "bool",
        "default": "true",
        "choices": ["true", "false"],
        "description": "Render linked project metadata strip on articles bound to a project.",
    },
]

SITE_CONFIG_SCHEMA_MAP: Dict[str, Dict[str, Any]] = {item["key"]: item for item in SITE_CONFIG_SCHEMA}

SITE_CONFIG_SECTIONS: List[tuple[str, str]] = [
    ("site", "Site Identity, SEO & Theme"),
    ("skeletons", "Skeleton & Layout Slots"),
    ("bulletin", "Homepage Bulletin & Feed"),
    ("cloudflare", "Cloudflare Pages Deployment"),
    ("github", "GitHub Integration & Telemetry"),
]


def is_secret_config_key(key: str) -> bool:
    low = (key or "").lower()
    return any(tok in low for tok in ("token", "secret", "password", "apikey", "api_key"))


def get_service_ports(paths: Optional[CMSPaths] = None) -> Dict[str, int]:
    """Return all configured ports from config.json layered over defaults."""
    p = paths or get_default_paths()
    ports = CMSPorts.get_all_ports(str(p.config_path))
    ports["preview_port"] = get_preview_port(p)
    return ports


def set_service_port(port_key: str, port_value: int, paths: Optional[CMSPaths] = None) -> tuple[bool, str]:
    """Validate and persist a service port setting in config/config.json (BEJSON 104a)."""
    p = paths or get_default_paths()
    current_ports = get_service_ports(p)
    allowed_keys = set(current_ports.keys()) | {"preview_port"}
    if port_key not in allowed_keys:
        return False, f"Unknown port key '{port_key}'. Valid keys: {', '.join(sorted(allowed_keys))}"
    try:
        pval = int(port_value)
    except (TypeError, ValueError):
        return False, f"Port must be an integer (got {port_value!r})."
    if pval < 1024 or pval > 65535:
        return False, f"Port {pval} out of allowed non-privileged range (1024-65535)."

    alias_pair = {"admin_port", "publisher_port"}
    for other_key, other_val in current_ports.items():
        if other_key == port_key:
            continue
        if {port_key, other_key} == alias_pair:
            continue
        if int(other_val) == pval:
            return False, f"Port {pval} collides with '{other_key}' (must be unique)." 
    try:
        from lib_bejson_Core_bejson_core import bejson_core_atomic_write, bejson_core_get_field_map

        doc = CMSPorts.ensure_config(str(p.config_path))
        fmap = bejson_core_get_field_map(doc) if doc.get("Fields") else {}
        k_idx = fmap.get("setting_name", 0)
        v_idx = fmap.get("setting_value", 1)
        updated = False
        for row in doc.get("Values", []):
            if row and len(row) > max(k_idx, v_idx) and str(row[k_idx]).strip() == port_key:
                row[v_idx] = str(pval)
                updated = True
                break
        if not updated:
            row = [""] * max(len(doc.get("Fields", [])), max(k_idx, v_idx) + 1)
            row[k_idx] = port_key
            row[v_idx] = str(pval)
            doc.setdefault("Values", []).append(row)
        p.config_path.parent.mkdir(parents=True, exist_ok=True)
        bejson_core_atomic_write(str(p.config_path), doc)
        return True, f"Updated {port_key} = {pval}"
    except Exception as exc:
        return False, f"Failed to persist port '{port_key}': {exc}"


def get_admin_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve primary unified Admin/Publisher port (CMS_ADMIN_PORT > config.json > 5001)."""
    p = paths or get_default_paths()
    return CMSPorts.get_port(str(p.config_path), "admin_port", "CMS_ADMIN_PORT")


def get_publisher_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve publisher port (aliased to unified admin_port unless explicitly overridden)."""
    p = paths or get_default_paths()
    if os.environ.get("CMS_PUBLISHER_PORT"):
        return CMSPorts.get_port(str(p.config_path), "publisher_port", "CMS_PUBLISHER_PORT")
    return get_admin_port(p)


def get_preview_port(paths: Optional[CMSPaths] = None) -> int:
    """Resolve local static preview server port (CMS_PREVIEW_PORT > config.json > 8000)."""
    env_val = os.environ.get("CMS_PREVIEW_PORT")
    if env_val:
        try:
            return int(env_val)
        except ValueError:
            pass
    p = paths or get_default_paths()
    try:
        doc = CMSPorts.ensure_config(str(p.config_path))
        from lib_bejson_Core_bejson_core import bejson_core_get_field_map

        fmap = bejson_core_get_field_map(doc) if doc.get("Fields") else {}
        k_idx = fmap.get("setting_name", 0)
        v_idx = fmap.get("setting_value", 1)
        for row in doc.get("Values", []):
            if row and len(row) > max(k_idx, v_idx) and str(row[k_idx]).strip() == "preview_port":
                return int(row[v_idx])
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return DEFAULT_PREVIEW_PORT


def get_site_config_map(db: Any) -> Dict[str, str]:
    """Return all SiteConfig records as a flat {sys_key: sys_value} dictionary."""
    result: Dict[str, str] = {}
    try:
        for row in db.get_records("SiteConfig"):
            key = row.get("sys_key")
            if key:
                result[str(key)] = "" if row.get("sys_value") is None else str(row.get("sys_value"))
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return result


def get_effective_site_config(db: Any) -> Dict[str, str]:
    """Return all canonical defaults overlaid with live SiteConfig values."""
    merged = {item["key"]: str(item.get("default", "")) for item in SITE_CONFIG_SCHEMA}
    merged.update(get_site_config_map(db))
    return merged


def set_site_config_value(db: Any, key: str, value: str) -> None:
    """Upsert a single key/value pair into SiteConfig."""
    existing = db.get_records("SiteConfig")
    match = next((r for r in existing if r.get("sys_key") == key), None)
    if match is not None:
        db.update_record("SiteConfig", "sys_key", key, {"sys_value": str(value)})
    else:
        db.add_record("SiteConfig", {"sys_key": key, "sys_value": str(value)})


def delete_site_config_value(db: Any, key: str) -> bool:
    """Delete a single key from SiteConfig."""
    return bool(db.delete_record("SiteConfig", "sys_key", key))


def get_external_config_records(db: Any, service_name: Optional[str] = None) -> list[dict]:
    """Return ExternalConfig records, optionally filtered by service_name."""
    try:
        records = db.get_records("ExternalConfig")
    except Exception:
        return []
    if service_name is None:
        return records
    return [r for r in records if r.get("service_name") == service_name]
