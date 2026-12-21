# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:        BEJSON_CMS_Renderers
Family:         BEJSON_CMS
Description:    Backward-compatible shim re-exporting Tier 3 `src/domain/dom_page_renderers.py`.
Version:        1.2.0
Author:         Elton Boehnen
Date:           2026-12-05
RELATIONAL_ID:  dbc538fb-1a03-4f12-9d70-951c1ab1cbc1
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from domain.dom_page_renderers import (  # noqa: E402, F401
    DocumentPageRenderer,
    PageTypeRenderer,
    ProjectPageRenderer,
    RENDERER_REGISTRY,
    StandardPageRenderer,
    VideoPageRenderer,
    _parse_labeled_links,
    _yt_id_from_url,
    render_page,
    render_project_link_strip,
)
