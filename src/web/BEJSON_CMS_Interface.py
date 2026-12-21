# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Interface (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     Delegates to Tier 5 `src/web/blueprints/bp_dashboard.py`.
                 The dead-end `/publish` stub has been removed in favor of
                 `bp_publisher.publisher_cube`.
Version:         19.00
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from web.blueprints.bp_dashboard import (  # noqa: E402, F401
    dashboard,
    dashboard_cube as interface_cube,
    manage_ads,
    site_nav,
    site_social,
)
