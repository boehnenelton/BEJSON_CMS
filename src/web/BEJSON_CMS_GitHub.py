# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_GitHub (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     Re-exports Tier 4 `svc_github_sync` (pure Python, zero Flask)
                 and Tier 5 `bp_github.github_cube` (when Flask is installed).
Version:         19.02
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from infra.inf_db_context import get_db  # noqa: E402, F401
from services.svc_github_sync import (  # noqa: E402, F401
    _CACHED_REPO_LIST,
    _SESSION_GITHUB_TOKEN,
    check_connectivity,
    extract_github_owner_repo,
    fetch_github_repo_stats,
    fetch_user_repos,
    get_cached_repo_list,
    get_github_settings,
    get_repo_stats_with_fallback,
    get_stats_cache_path,
    import_repo_as_project_page,
    load_stats_cache,
    resolve_github_token,
    save_github_settings,
    save_stats_cache,
    set_cached_repo_list,
    set_session_github_token,
)

STATS_CACHE_PATH = str(get_stats_cache_path())

try:
    from web.blueprints.bp_github import (  # noqa: E402, F401
        github_clear_token,
        github_cube,
        github_dashboard,
        github_fetch_repos,
        github_import_repo,
        github_save_settings,
    )
except ImportError:
    github_cube = None
