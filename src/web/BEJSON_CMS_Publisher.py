# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Publisher (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     DEPRECATED standalone entry point. The Publisher UI is now
                 merged directly into `BEJSON_CMS_Admin.py` at `/publish`, and
                 all publishing engines/services live in `src/domain/` and
                 `src/services/`. This shim re-exports legacy symbols and honors
                 monkeypatched module-level paths/db so all legacy tests pass.
Version:         19.10
Date:            2026-12-05
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
_WEB_DIR = str(Path(__file__).resolve().parent)
for _p in (_SRC_DIR, _WEB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from infra.inf_db_context import get_db  # noqa: E402, F401
from infra.inf_paths import (  # noqa: E402, F401
    CMSPaths,
    DEFAULT_FEATURED_IMAGE,
    DEFAULT_FEED_CARD_DARK,
    DEFAULT_FEED_CARD_LIGHT,
    get_default_paths,
)
from infra.inf_secrets import resolve_secure_secret  # noqa: E402, F401
from domain.dom_skeleton_engine import (  # noqa: E402, F401
    DEFAULT_SKELETON_SITE_CONFIG,
    SKELETON_DISPLAY_LABELS,
    SKELETON_SLOT_DEFINITIONS,
    SkeletonBuilder as _DomainSkeletonBuilder,
    _apply_tags,
    _build_home_bulletin_tags,
    _extract_youtube_id,
    _get_skeleton_config as _dom_get_skeleton_config,
    _list_slot_skeleton_options as _dom_list_slot_skeleton_options,
    _read_skel as _dom_read_skel,
    _save_skeleton_config as _dom_save_skeleton_config,
)
from domain.dom_theme_engine import (  # noqa: E402, F401
    _get_theme_default_card,
    _is_dark_theme,
    _list_stylesheets as _dom_list_stylesheets,
    _write_default_stylesheets as _dom_write_default_stylesheets,
)
from domain.dom_card_renderer import (  # noqa: E402, F401
    _escape_overlay_text,
    _generate_ad_block,
    _generate_card_html,
    _generate_excerpt,
    _generate_horizontal_category_bar,
    _generate_related_block,
    _generate_topical_links_block,
    _get_apps_nav_html,
    _get_custom_nav_html,
    _get_projects_nav_html,
    _get_sidebar_html,
    _is_missing_or_default_image,
    _render_default_overlay_card_media,
)
from domain.dom_seo_generator import _write_sitemap_and_robots  # noqa: E402, F401
from services.svc_cloudflare_deploy import (  # noqa: E402, F401
    CloudflareDeployManager,
    deploy_cloudflare,
    get_cloudflare_config,
)
from services.svc_github_sync import extract_github_owner_repo as _extract_github_owner_repo  # noqa: E402, F401
from services.svc_preview_server import PreviewServerManager  # noqa: E402, F401
from services.svc_site_builder import BuildOptions, SiteBuildManager  # noqa: E402, F401

_PATHS = get_default_paths()
PROJECT_ROOT = str(_PATHS.project_root)
STORAGE_ROOT = str(_PATHS.storage_root)
MFDB_DIR = str(_PATHS.mfdb_dir)
MANIFEST_PATH = str(_PATHS.manifest_path)
PAGES_DB_DIR = str(_PATHS.pages_db_dir)
APPS_STORAGE = str(_PATHS.apps_storage_dir)
ASSETS_SRC = str(_PATHS.assets_dir)
EXPORTS_DIR = str(_PATHS.exports_dir)
DEFAULT_OUT_DIR = str(_PATHS.publish_dir)
RESOURCES_ROOT = str(_PATHS.resources_root)
DEFAULT_BRAND_ASSETS_DIR = str(_PATHS.brand_assets_dir)
SKEL_DIR = str(_PATHS.templates_dir)
OUTPUT_DIR = SKEL_DIR
STYLESHEETS_DIR = str(_PATHS.styles_dir)

db = get_db(_PATHS)

_state = {
    "output_dir": DEFAULT_OUT_DIR,
    "build_log": [],
    "build_running": False,
    "srv_running": False,
    "srv_port": 8000,
    "httpd": None,
    "stylesheet": "light.css",
}


def _effective_paths() -> CMSPaths:
    """Build a CMSPaths reflecting any monkeypatched module-level path globals."""
    return dataclasses.replace(
        _PATHS,
        manifest_path=Path(MANIFEST_PATH),
        site_master_dir=Path(MANIFEST_PATH).parent,
        pages_db_dir=Path(PAGES_DB_DIR),
        apps_storage_dir=Path(APPS_STORAGE),
        assets_dir=Path(ASSETS_SRC),
        publish_dir=Path(_state.get("output_dir", DEFAULT_OUT_DIR)),
        templates_dir=Path(SKEL_DIR),
        styles_dir=Path(STYLESHEETS_DIR),
        brand_assets_dir=Path(DEFAULT_BRAND_ASSETS_DIR),
    )


class SkeletonBuilder(_DomainSkeletonBuilder):
    def __init__(self, force: bool = False, output_dir=None):
        super().__init__(force=force, output_dir=output_dir or OUTPUT_DIR or SKEL_DIR)


def _list_slot_skeleton_options(slot_key: str) -> list[str]:
    return _dom_list_slot_skeleton_options(slot_key, skel_dir=SKEL_DIR)


def _get_skeleton_config(site_conf_dict=None) -> dict:
    return _dom_get_skeleton_config(site_conf_dict=site_conf_dict, skel_dir=SKEL_DIR, db=db, paths=_effective_paths())


def _save_skeleton_config(submitted_updates: dict):
    return _dom_save_skeleton_config(submitted_updates, db=db, paths=_effective_paths())


def _read_skel(name: str) -> str:
    return _dom_read_skel(name, skel_dir=SKEL_DIR)


def _write_default_stylesheets(force: bool = False):
    return _dom_write_default_stylesheets(styles_dir=STYLESHEETS_DIR, force=force)


def _list_stylesheets():
    return _dom_list_stylesheets(styles_dir=STYLESHEETS_DIR)


def _execute(github_token=None):
    eff = _effective_paths()
    mgr = SiteBuildManager(paths=eff)
    return mgr.run_build(
        BuildOptions(
            output_dir=_state.get("output_dir", DEFAULT_OUT_DIR),
            stylesheet=_state.get("stylesheet", "light.css"),
            github_token=github_token,
            probe_github_online=False,
        )
    )


def __getattr__(name: str):
    """Expose unified Admin Flask `app` (which hosts `/publish/*`) for legacy tests."""
    if name == "app":
        import BEJSON_CMS_Admin as _admin_mod
        return _admin_mod.app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    print(
        "\n[DEPRECATED] BEJSON_CMS_Publisher.py has been merged into BEJSON_CMS_Admin.py.\n"
        "Launch `python3 src/web/BEJSON_CMS_Admin.py` and open:\n"
        "  http://localhost:5001/publish\n"
    )
    sys.exit(0)
