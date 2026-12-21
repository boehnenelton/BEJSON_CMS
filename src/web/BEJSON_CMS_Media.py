# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_Media (Backward-Compatibility Shim)
Family:          BEJSON_CMS
Description:     Re-exports Tier 4 `svc_media_pipeline` (pure Python, zero Flask)
                 and Tier 5 `bp_media.media_cube` (when Flask is installed).
Version:         19.00
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from services.svc_media_pipeline import (  # noqa: E402, F401
    MediaUploadWorker,
    _THUMBABLE_EXT,
    _get_file_hash,
    _make_thumbnail,
    _yt_id_from_url,
    add_external_media,
    delete_asset_with_thumb,
    delete_external_media,
    get_file_hash,
    register_uploaded_asset,
    yt_id_from_url,
)

try:
    from web.blueprints.bp_media import media_cube  # noqa: E402, F401
except ImportError:
    media_cube = None
