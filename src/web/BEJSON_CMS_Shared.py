# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Shared
Family:          BEJSON_CMS
Description:     Backward-compatible re-export substrate delegating to Tier 2
                 infrastructure (`src/infra/inf_paths.py`, `inf_config.py`,
                 `inf_db_context.py`, `inf_web_shell.py`).
Version:         18.27
Library_Version: 61
Date:            2026-12-05
RELATIONAL_ID:   1774b907-0b7d-426b-aeb8-2e80aed2498b
"""

import sys
from pathlib import Path

VERSION = 1827

def get_script_path() -> Path:
    return Path(__file__).resolve().parent

SCRIPT_PATH = get_script_path()
PROJECT_ROOT = SCRIPT_PATH.parent.parent
_SRC_DIR = PROJECT_ROOT / "src"
LIB_DIR = _SRC_DIR / "lib"

for _p in (str(_SRC_DIR), str(LIB_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from infra.inf_paths import (  # noqa: E402
    CMSPaths,
    DEFAULT_FEATURED_IMAGE,
    DEFAULT_FEED_CARD_LIGHT,
    DEFAULT_FEED_CARD_DARK,
    DEFAULT_AUTHOR_NAME,
    ANONYMOUS_AUTHOR_NAME,
    get_default_paths,
)
from infra.inf_config import (  # noqa: E402
    get_admin_port,
    get_preview_port,
    get_publisher_port,
    get_service_ports,
)
from infra.inf_db_context import DB_WRITE_LOCK, get_db  # noqa: E402
from infra.inf_web_shell import (  # noqa: E402
    BASE_TEMPLATE,
    ContextAwareDBProxy,
    enforce_same_origin_mutations,
    get_cms_ctx,
    NAV_SECTIONS,
    R,
    R_raw,
    _CMS_PASS,
    _CMS_USER,
    _USING_DEFAULT_PASSWORD,
    _check_auth,
    _unauthorized,
    enforce_auth_everywhere,
    get_breadcrumbs,
    get_image_assets,
    init_cms_logging,
    register_auth_guard,
    require_auth,
    serve_shared_asset,
    serve_shared_thumb,
    warn_about_legacy_files,
)

import lib_bejson_CMS_cms_core as CMSCore  # noqa: E402
import lib_bejson_Core_mfdb_core as MFDBCore  # noqa: E402
import lib_bejson_CMS_cms_config as CMSConfig  # noqa: E402
import lib_bejson_CMS_cms_ports as CMSPorts  # noqa: E402
from lib_bejson_Core_bejson_path_guard import bejson_safe_join  # noqa: E402

_PATHS = get_default_paths()
CONFIG_PATH = _PATHS.config_path
SERVICE_PORTS = get_service_ports(_PATHS)
ADMIN_PORT = get_admin_port(_PATHS)
PUBLISHER_PORT = get_publisher_port(_PATHS)
PREVIEW_PORT = get_preview_port(_PATHS)

STORAGE_ROOT = _PATHS.storage_root
MFDB_DIR = _PATHS.mfdb_dir
MANIFEST_PATH = _PATHS.manifest_path
PAGES_DB_DIR = _PATHS.pages_db_dir
ASSETS_DIR = _PATHS.assets_dir
THUMBS_DIR = _PATHS.thumbs_dir
APPS_STORAGE = _PATHS.apps_storage_dir
LOGS_DIR = _PATHS.logs_dir
EXPORTS_DIR = _PATHS.exports_dir
PUBLISH_DIR = _PATHS.publish_dir
UPLOAD_TMP = _PATHS.upload_tmp_dir
RESOURCES_ROOT = _PATHS.resources_root
TEMPLATE_DIR = _PATHS.templates_dir

db = ContextAwareDBProxy()
