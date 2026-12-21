# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Content (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     Re-exports Tier 4 content/app/import services and Tier 5
                 modular blueprints (`bp_pages`, `bp_apps`, `bp_importer`,
                 `bp_bks_jobs`).
Version:         19.00
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from infra.inf_paths import get_default_paths as _get_default_paths
from infra.inf_db_context import get_db as _get_db
_DEFAULT_PATHS = _get_default_paths()
APPS_STORAGE = str(_DEFAULT_PATHS.apps_storage_dir)
db = _get_db(_DEFAULT_PATHS)

from services.svc_content_manager import (  # noqa: E402, F401
    add_category,
    create_page,
    deduplicate_slug,
    delete_category,
    delete_page,
    duplicate_page,
    read_page_body_doc,
    slugify,
    write_page_body_doc,
)
from services.svc_app_manager import (  # noqa: E402, F401
    delete_standalone_app,
    extract_zip_safely,
    is_valid_app_uuid,
    scan_zip_html_entries,
)
from services.svc_import_pipeline import (  # noqa: E402, F401
    extract_from_html,
    extract_from_import_file,
    import_staged_file,
    strip_word_html as _strip_word_html,
)

try:
    from web.blueprints.bp_pages import pages_cube as content_cube  # noqa: E402, F401
    from web.blueprints.bp_apps import apps_cube  # noqa: E402, F401
    from web.blueprints.bp_importer import importer_cube  # noqa: E402, F401
    from web.blueprints.bp_bks_jobs import bks_jobs_cube  # noqa: E402, F401
except ImportError:
    content_cube = None
    apps_cube = None
    importer_cube = None
    bks_jobs_cube = None
