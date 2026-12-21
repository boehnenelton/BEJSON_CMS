# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_System (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     Re-exports Tier 5 `bp_system.system_cube`, Tier 4
                 `svc_system_lifecycle`, and Tier 3 `dom_schema_blueprint`
                 with ZERO import-time side effects.
Version:         19.00
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from domain.dom_schema_blueprint import (  # noqa: E402, F401
    _load_schema_blueprint_file,
    _merge_entity_specs,
    _read_live_db_schemas,
    snapshot_live_schema_to_blueprint,
    verify_reset_schema_parity,
)
from infra.inf_paths import get_default_paths  # noqa: E402
from services.svc_system_lifecycle import (  # noqa: E402, F401
    AI_PROFILE_SCHEMA as _AI_PROFILE_SCHEMA,
    CANONICAL_ENTITY_SPECS,
    DEFAULT_SITE_CONFIG,
    bootstrap_on_startup,
    ensure_uncategorized_category as _ensure_uncategorized_category,
    execute_factory_reset,
    init_master_db,
    migrate_db as _migrate_db,
    seed_default_brand_and_author as _seed_default_brand_and_author,
    seed_default_site_config as _seed_default_site_config,
)

SCHEMA_BLUEPRINT_PATH = get_default_paths().schema_blueprint_path

try:
    from web.blueprints.bp_system import (  # noqa: E402, F401
        export_assets,
        export_db,
        factory_reset,
        factory_reset_confirm,
        site_config,
        system_cube,
    )
except ImportError:
    system_cube = None
