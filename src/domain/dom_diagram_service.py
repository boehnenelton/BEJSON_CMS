# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: Diagram Validation & Inline SVG Rendering Wrapper.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import logging

from typing import Any, Tuple

from infra.inf_paths import ensure_lib_on_syspath

ensure_lib_on_syspath()


def validate_diagram_payload(raw_json_or_dict: Any) -> Tuple[bool, list[str]]:
    """Validate a BEJSON diagram payload using `lib_bejson_CMS_diagrams`."""
    try:
        import lib_bejson_CMS_diagrams as cms_diagrams

        if hasattr(cms_diagrams, "validate_diagram"):
            return cms_diagrams.validate_diagram(raw_json_or_dict)
    except Exception as exc:
        return False, [str(exc)]
    return True, []


def render_diagram_html(diagram_payload: Any, title: str = "Diagram") -> str:
    """Render a BEJSON diagram payload into embeddable HTML/SVG."""
    try:
        import lib_bejson_CMS_diagrams as cms_diagrams

        if hasattr(cms_diagrams, "render_diagram_widget"):
            return cms_diagrams.render_diagram_widget(diagram_payload, title=title)
        if hasattr(cms_diagrams, "render_diagram_svg"):
            return cms_diagrams.render_diagram_svg(diagram_payload)
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return ""
