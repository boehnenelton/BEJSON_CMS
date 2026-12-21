# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Library:         BEJSON_CMS_FileBrowser (Backward-Compatibility Module Alias)
Family:          BEJSON_CMS
Description:     Aliases directly to `web.blueprints.bp_filebrowser` so any
                 `monkeypatch.setattr(fb, ...)` in tests targets the live module.
Version:         19.10
Date:            2026-12-05
"""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import web.blueprints.bp_filebrowser as _bp_filebrowser  # noqa: E402

sys.modules[__name__] = _bp_filebrowser
