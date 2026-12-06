#!/data/data/com.termux/files/usr/bin/env python3
"""
Name:           generate_seo_assets.py
Description:    Deterministic SEO, Open Graph / X Social Card, Google Rich Results,
                and Multi-Platform Favicon/PWA Icon generator for BEJSON_CMS.
                Uses libraries_105 Canvas Graphics (Lib_PY/Graphics) primitives
                and Playwright still-frame capture with Pillow post-processing.
Version:        100
Date Created:   2026-12-06
Author Credit:  Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
License:        PolyForm-Noncommercial-1.0.0
RELATIONAL_ID:  9c4f2a18-7d3e-4b91-a6c2-5e8d1f0b3a47
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import html
import logging
import math
import os
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Dict, List, Tuple

if sys.version_info < (3, 10):
    raise RuntimeError("generate_seo_assets.py requires Python 3.10 or newer.")

from PIL import Image

_ADMIN_LIBS_105_ROOT = Path(
    os.environ.get(
        "ADMIN_LIBRARIES_105",
        "/storage/emulated/0/Admin/Libraries/libraries_105",
    )
)
_GRAPHICS_LIB_DIR = _ADMIN_LIBS_105_ROOT / "Lib_PY" / "Graphics"
_CANVAS_LIB_DIR = _ADMIN_LIBS_105_ROOT / "Lib_PY" / "Canvas"

for _lib_dir_path in (_GRAPHICS_LIB_DIR, _CANVAS_LIB_DIR):
    if _lib_dir_path.exists() and str(_lib_dir_path) not in sys.path:
        sys.path.insert(0, str(_lib_dir_path))

import lib_bejson_Graphics_graphics_core as graphics_core  # noqa: E402

_PLAYWRIGHT_MONITOR_DIR = Path("/storage/emulated/0/Admin/System/playwright_monitor")
if _PLAYWRIGHT_MONITOR_DIR.exists() and str(_PLAYWRIGHT_MONITOR_DIR) not in sys.path:
    sys.path.insert(0, str(_PLAYWRIGHT_MONITOR_DIR))

try:
    from feed_helper import async_snap_feed  # type: ignore
    _HAS_LIVE_FEED = True
except ImportError:
    async_snap_feed = None
    _HAS_LIVE_FEED = False


LOGGER_SEO_GENERATOR = logging.getLogger("bejson_cms.seo_assets")

PALETTE_ACCENT_RED: str = getattr(graphics_core, "COLOR_RED", "#DE2626")
PALETTE_PURE_BLACK: str = getattr(graphics_core, "COLOR_BLACK", "#000000")
PALETTE_PURE_WHITE: str = getattr(graphics_core, "COLOR_WHITE", "#FFFFFF")
PALETTE_DARK_SURFACE: str = "#0E0E0E"
PALETTE_LIGHT_SURFACE: str = "#F5F5F5"
PALETTE_MUTED_DARK: str = "#A1A1AA"
PALETTE_MUTED_LIGHT: str = "#52525B"
PALETTE_GRID_DARK: str = "#1C1C24"
PALETTE_GRID_LIGHT: str = "#E4E4E7"

FONT_SANS_STACK: str = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"
FONT_MONO_STACK: str = "'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, monospace"


def _build_isometric_cube_group(
    center_x: float,
    center_y: float,
    radius: float,
    theme: str = "dark",
    stroke_width: float = 2.5,
) -> str:
    """
    Build a crisp Tri-Color isometric cube SVG <g> element using libraries_105
    30-degree isometric projection geometry.
    Top face: light/white; Left face: dark/black; Right face: #DE2626 accent.
    """
    cube_iso_delta_x = radius * math.cos(math.radians(30))
    cube_iso_delta_y = radius * math.sin(math.radians(30))

    if theme == "light":
        face_top_fill = PALETTE_PURE_WHITE
        face_left_fill = PALETTE_PURE_BLACK
        face_right_fill = PALETTE_ACCENT_RED
        cube_stroke_hex = PALETTE_PURE_BLACK
        inner_cutout_hex = PALETTE_LIGHT_SURFACE
    else:
        face_top_fill = PALETTE_PURE_WHITE
        face_left_fill = "#18181B"
        face_right_fill = PALETTE_ACCENT_RED
        cube_stroke_hex = PALETTE_PURE_WHITE
        inner_cutout_hex = PALETTE_DARK_SURFACE

    top_face_points = (
        f"{center_x:.2f},{center_y - radius:.2f} "
        f"{center_x + cube_iso_delta_x:.2f},{center_y - cube_iso_delta_y:.2f} "
        f"{center_x:.2f},{center_y:.2f} "
        f"{center_x - cube_iso_delta_x:.2f},{center_y - cube_iso_delta_y:.2f}"
    )
    left_face_points = (
        f"{center_x:.2f},{center_y:.2f} "
        f"{center_x - cube_iso_delta_x:.2f},{center_y - cube_iso_delta_y:.2f} "
        f"{center_x - cube_iso_delta_x:.2f},{center_y + radius - cube_iso_delta_y:.2f} "
        f"{center_x:.2f},{center_y + radius:.2f}"
    )
    right_face_points = (
        f"{center_x:.2f},{center_y:.2f} "
        f"{center_x + cube_iso_delta_x:.2f},{center_y - cube_iso_delta_y:.2f} "
        f"{center_x + cube_iso_delta_x:.2f},{center_y + radius - cube_iso_delta_y:.2f} "
        f"{center_x:.2f},{center_y + radius:.2f}"
    )

    inner_cutout_radius = radius * 0.44
    inner_iso_delta_x = inner_cutout_radius * math.cos(math.radians(30))
    inner_iso_delta_y = inner_cutout_radius * math.sin(math.radians(30))
    inner_center_y = center_y - (radius * 0.5)
    inner_top_points = (
        f"{center_x:.2f},{inner_center_y - inner_iso_delta_y:.2f} "
        f"{center_x + inner_iso_delta_x:.2f},{inner_center_y:.2f} "
        f"{center_x:.2f},{inner_center_y + inner_iso_delta_y:.2f} "
        f"{center_x - inner_iso_delta_x:.2f},{inner_center_y:.2f}"
    )

    return (
        f'<g stroke="{cube_stroke_hex}" stroke-width="{stroke_width:.2f}" stroke-linejoin="round">\n'
        f'  <polygon points="{top_face_points}" fill="{face_top_fill}" />\n'
        f'  <polygon points="{inner_top_points}" fill="{inner_cutout_hex}" stroke="none" />\n'
        f'  <polygon points="{left_face_points}" fill="{face_left_fill}" />\n'
        f'  <polygon points="{right_face_points}" fill="{face_right_fill}" />\n'
        f"</g>"
    )


def _build_grid_pattern_defs(pattern_id: str, stroke_color: str, step: int = 40) -> str:
    """Create a subtle geometric grid SVG <pattern> definition."""
    return (
        f'<pattern id="{pattern_id}" width="{step}" height="{step}" patternUnits="userSpaceOnUse">\n'
        f'  <path d="M {step} 0 L 0 0 0 {step}" fill="none" stroke="{stroke_color}" stroke-width="1" />\n'
        f"</pattern>"
    )


def _wrap_headline_lines(title: str, max_chars_per_line: int = 24, max_lines: int = 3) -> List[str]:
    """Wrap headline text deterministically to stay inside the 80% safe zone."""
    cleaned_title = " ".join(title.strip().split())
    if not cleaned_title:
        return ["BEJSON_CMS"]
    wrapped_lines = textwrap.wrap(cleaned_title, width=max_chars_per_line, break_long_words=True)
    if len(wrapped_lines) > max_lines:
        wrapped_lines = wrapped_lines[:max_lines]
        if len(wrapped_lines[-1]) > 3:
            wrapped_lines[-1] = wrapped_lines[-1][: max(1, max_chars_per_line - 3)].rstrip() + "..."
    return wrapped_lines


def build_og_card_svg(
    title: str,
    subtitle: str,
    kicker: str,
    date_label: str = "",
    theme: str = "dark",
) -> str:
    """
    Build a 1200x630 Open Graph / X social card SVG.
    All focal elements, text, accent bars, and cube marks are strictly placed
    inside the center 80% safe zone: x in [120, 1080], y in [63, 567].
    """
    is_light_theme = theme.lower() == "light"
    bg_outer_hex = PALETTE_PURE_WHITE if is_light_theme else PALETTE_PURE_BLACK
    bg_card_hex = PALETTE_LIGHT_SURFACE if is_light_theme else PALETTE_DARK_SURFACE
    grid_line_hex = PALETTE_GRID_LIGHT if is_light_theme else PALETTE_GRID_DARK
    text_primary_hex = PALETTE_PURE_BLACK if is_light_theme else PALETTE_PURE_WHITE
    text_secondary_hex = PALETTE_MUTED_LIGHT if is_light_theme else PALETTE_MUTED_DARK
    card_border_hex = "#D4D4D8" if is_light_theme else "#27272A"

    headline_lines = _wrap_headline_lines(title, max_chars_per_line=22, max_lines=3)
    headline_font_size = 54 if len(headline_lines) <= 2 else 46
    headline_line_height = int(headline_font_size * 1.18)

    # Center 80% safe zone: [120..1080] x [63..567] (960x504)
    safe_zone_x = 120
    safe_zone_y = 63
    safe_zone_width = 960
    safe_zone_height = 504

    accent_bar_x = safe_zone_x + 28
    text_column_x = accent_bar_x + 32
    kicker_baseline_y = safe_zone_y + 72
    headline_start_y = kicker_baseline_y + 68
    subtitle_baseline_y = headline_start_y + (len(headline_lines) * headline_line_height) + 26
    footer_baseline_y = safe_zone_y + safe_zone_height - 42

    headline_tspan_list: List[str] = []
    for line_index, line_content in enumerate(headline_lines):
        tspan_offset_y = 0 if line_index == 0 else headline_line_height
        headline_tspan_list.append(
            f'<tspan x="{text_column_x}" dy="{tspan_offset_y}">{html.escape(line_content)}</tspan>'
        )
    headline_tspan_markup = "\n      ".join(headline_tspan_list)

    cube_center_x = safe_zone_x + safe_zone_width - 150
    cube_center_y = safe_zone_y + (safe_zone_height / 2)
    cube_group_svg = _build_isometric_cube_group(
        center_x=cube_center_x,
        center_y=cube_center_y,
        radius=108.0,
        theme=theme,
        stroke_width=3.0,
    )

    date_telemetry_markup = (
        f'<text x="{text_column_x + 260}" y="{footer_baseline_y}" fill="{text_secondary_hex}" '
        f'font-family="{FONT_MONO_STACK}" font-size="16" font-weight="600" letter-spacing="1.2">'
        f'{html.escape(date_label)}</text>'
        if date_label
        else ""
    )

    return f"""<svg width="1200" height="630" viewBox="0 0 1200 630" xmlns="http://www.w3.org/2000/svg">
  <defs>
    {_build_grid_pattern_defs("ogGrid", grid_line_hex, step=40)}
  </defs>
  <rect width="1200" height="630" fill="{bg_outer_hex}" />
  <rect width="1200" height="630" fill="url(#ogGrid)" opacity="0.65" />

  <!-- Center 80% Safe-Zone Panel (960x504) -->
  <rect x="{safe_zone_x}" y="{safe_zone_y}" width="{safe_zone_width}" height="{safe_zone_height}" fill="{bg_card_hex}" stroke="{card_border_hex}" stroke-width="1.5" />

  <!-- Corner Registration Marks inside Safe Zone -->
  <path d="M {safe_zone_x} {safe_zone_y + 18} L {safe_zone_x} {safe_zone_y} L {safe_zone_x + 18} {safe_zone_y}" fill="none" stroke="{PALETTE_ACCENT_RED}" stroke-width="2.5" />
  <path d="M {safe_zone_x + safe_zone_width - 18} {safe_zone_y} L {safe_zone_x + safe_zone_width} {safe_zone_y} L {safe_zone_x + safe_zone_width} {safe_zone_y + 18}" fill="none" stroke="{PALETTE_ACCENT_RED}" stroke-width="2.5" />
  <path d="M {safe_zone_x} {safe_zone_y + safe_zone_height - 18} L {safe_zone_x} {safe_zone_y + safe_zone_height} L {safe_zone_x + 18} {safe_zone_y + safe_zone_height}" fill="none" stroke="{PALETTE_ACCENT_RED}" stroke-width="2.5" />
  <path d="M {safe_zone_x + safe_zone_width - 18} {safe_zone_y + safe_zone_height} L {safe_zone_x + safe_zone_width} {safe_zone_y + safe_zone_height} L {safe_zone_x + safe_zone_width} {safe_zone_y + safe_zone_height - 18}" fill="none" stroke="{PALETTE_ACCENT_RED}" stroke-width="2.5" />

  <!-- Left Red Accent Bar -->
  <rect x="{accent_bar_x}" y="{safe_zone_y + 44}" width="8" height="{safe_zone_height - 88}" fill="{PALETTE_ACCENT_RED}" />

  <!-- Monospace Kicker -->
  <text x="{text_column_x}" y="{kicker_baseline_y}" fill="{PALETTE_ACCENT_RED}" font-family="{FONT_MONO_STACK}" font-size="20" font-weight="700" letter-spacing="3">{html.escape(kicker.upper())}</text>

  <!-- Primary Headline -->
  <text x="{text_column_x}" y="{headline_start_y}" fill="{text_primary_hex}" font-family="{FONT_SANS_STACK}" font-size="{headline_font_size}" font-weight="800" letter-spacing="-1">
      {headline_tspan_markup}
  </text>

  <!-- Secondary Subtitle -->
  <text x="{text_column_x}" y="{subtitle_baseline_y}" fill="{text_secondary_hex}" font-family="{FONT_SANS_STACK}" font-size="24" font-weight="500">{html.escape(subtitle)}</text>

  <!-- Telemetry Footer inside Safe Zone -->
  <line x1="{text_column_x}" y1="{footer_baseline_y - 30}" x2="{safe_zone_x + safe_zone_width - 310}" y2="{footer_baseline_y - 30}" stroke="{card_border_hex}" stroke-width="1" />
  <text x="{text_column_x}" y="{footer_baseline_y}" fill="{text_secondary_hex}" font-family="{FONT_MONO_STACK}" font-size="16" font-weight="600" letter-spacing="1.4">boehnenelton2024 // BEJSON_CMS</text>
  {date_telemetry_markup}

  <!-- Subtle Telemetry Crosshair behind Cube -->
  <line x1="{cube_center_x}" y1="{safe_zone_y + 48}" x2="{cube_center_x}" y2="{safe_zone_y + safe_zone_height - 48}" stroke="{grid_line_hex}" stroke-width="1.5" stroke-dasharray="6,6" />
  <line x1="{cube_center_x - 135}" y1="{cube_center_y}" x2="{cube_center_x + 135}" y2="{cube_center_y}" stroke="{grid_line_hex}" stroke-width="1.5" stroke-dasharray="6,6" />
  <circle cx="{cube_center_x}" cy="{cube_center_y}" r="130" fill="none" stroke="{card_border_hex}" stroke-width="1" stroke-dasharray="4,8" />

  <!-- Isometric Brand Cube -->
  {cube_group_svg}
</svg>"""


def build_rich_result_svg(width_px: int, height_px: int) -> str:
    """
    Build a center-weighted Google Rich Results fallback image SVG (16:9, 4:3, or 1:1).
    No edge-hugging text; centered isometric cube emblem with subtle geometric grid.
    """
    rich_center_x = width_px / 2.0
    rich_center_y = height_px / 2.0
    min_canvas_dim = min(width_px, height_px)
    cube_radius = min_canvas_dim * 0.22
    cube_group_svg = _build_isometric_cube_group(
        center_x=rich_center_x,
        center_y=rich_center_y - 18,
        radius=cube_radius,
        theme="dark",
        stroke_width=3.5,
    )

    frame_margin_px = int(min_canvas_dim * 0.1)
    frame_rect_w = width_px - (2 * frame_margin_px)
    frame_rect_h = height_px - (2 * frame_margin_px)
    label_baseline_y = rich_center_y + cube_radius + 54

    return f"""<svg width="{width_px}" height="{height_px}" viewBox="0 0 {width_px} {height_px}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    {_build_grid_pattern_defs("richGrid", PALETTE_GRID_DARK, step=48)}
  </defs>
  <rect width="{width_px}" height="{height_px}" fill="{PALETTE_PURE_BLACK}" />
  <rect width="{width_px}" height="{height_px}" fill="url(#richGrid)" opacity="0.7" />

  <!-- Subtle Centered Frame -->
  <rect x="{frame_margin_px}" y="{frame_margin_px}" width="{frame_rect_w}" height="{frame_rect_h}" fill="{PALETTE_DARK_SURFACE}" fill-opacity="0.72" stroke="#27272A" stroke-width="1.5" />

  <!-- Telemetry Crosshairs -->
  <line x1="{rich_center_x}" y1="{frame_margin_px + 24}" x2="{rich_center_x}" y2="{height_px - frame_margin_px - 24}" stroke="#27272A" stroke-width="1" stroke-dasharray="6,6" />
  <line x1="{frame_margin_px + 24}" y1="{rich_center_y - 18}" x2="{width_px - frame_margin_px - 24}" y2="{rich_center_y - 18}" stroke="#27272A" stroke-width="1" stroke-dasharray="6,6" />
  <circle cx="{rich_center_x}" cy="{rich_center_y - 18}" r="{cube_radius * 1.45:.1f}" fill="none" stroke="{PALETTE_ACCENT_RED}" stroke-width="1.5" stroke-opacity="0.45" stroke-dasharray="8,8" />

  {cube_group_svg}

  <text x="{rich_center_x}" y="{label_baseline_y:.1f}" text-anchor="middle" fill="{PALETTE_PURE_WHITE}" font-family="{FONT_SANS_STACK}" font-size="34" font-weight="800" letter-spacing="2">BEJSON_CMS</text>
  <text x="{rich_center_x}" y="{label_baseline_y + 34:.1f}" text-anchor="middle" fill="{PALETTE_MUTED_DARK}" font-family="{FONT_MONO_STACK}" font-size="16" font-weight="600" letter-spacing="2.5">boehnenelton2024 // ZERO-SQL ARCHITECTURE</text>
</svg>"""


def build_square_icon_svg(
    canvas_size: int,
    padding_px: int,
    stroke_width: float = 2.0,
) -> str:
    """
    Build a centered 1:1 isometric cube icon SVG on a solid #000000 background
    with exact optical padding.
    """
    icon_center_x = canvas_size / 2.0
    icon_center_y = canvas_size / 2.0
    usable_half_span = (canvas_size - (2 * padding_px)) / 2.0
    cube_radius = max(4.0, usable_half_span - stroke_width)
    cube_group_svg = _build_isometric_cube_group(
        center_x=icon_center_x,
        center_y=icon_center_y,
        radius=cube_radius,
        theme="dark",
        stroke_width=stroke_width,
    )
    return f"""<svg width="{canvas_size}" height="{canvas_size}" viewBox="0 0 {canvas_size} {canvas_size}" xmlns="http://www.w3.org/2000/svg">
  <rect width="{canvas_size}" height="{canvas_size}" fill="{PALETTE_PURE_BLACK}" />
  {cube_group_svg}
</svg>"""


def build_adaptive_favicon_svg() -> str:
    """
    Build a clean vector favicon.svg (viewBox="0 0 32 32") with embedded
    @media (prefers-color-scheme: dark) styles adapting light/dark tab bars
    while preserving #DE2626 as the red accent face.
    """
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">
  <style>
    .cube-stroke { stroke: #000000; stroke-width: 1.5; stroke-linejoin: round; }
    .face-top { fill: #FFFFFF; }
    .face-top-cutout { fill: #E4E4E7; }
    .face-left { fill: #000000; }
    .face-right { fill: #DE2626; }
    @media (prefers-color-scheme: dark) {
      .cube-stroke { stroke: #FFFFFF; }
      .face-top { fill: #FFFFFF; }
      .face-top-cutout { fill: #18181B; }
      .face-left { fill: #0E0E0E; }
      .face-right { fill: #DE2626; }
    }
  </style>
  <polygon class="face-top cube-stroke" points="16,4 26.4,10 16,16 5.6,10" />
  <polygon class="face-top-cutout" points="16,7.3 21.2,10.3 16,13.3 10.8,10.3" />
  <polygon class="face-left cube-stroke" points="16,16 5.6,10 5.6,22 16,28" />
  <polygon class="face-right cube-stroke" points="16,16 26.4,10 26.4,22 16,28" />
</svg>
"""


async def _render_svg_to_raster_async(
    svg_markup: str,
    target_width: int,
    target_height: int,
    output_path: Path,
    image_format: str = "PNG",
    bg_hex: str = PALETTE_PURE_BLACK,
    device_scale: int = 2,
    jpeg_quality: int = 88,
) -> Path:
    """
    Render SVG markup through libraries_105 Graphics `render_still_frame` at high DPI,
    then downsample with Pillow LANCZOS to exact target dimensions in opaque sRGB.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="bejson_seo_stage_") as temp_stage_dir:
        raw_png_path = Path(temp_stage_dir) / "raw_render.png"
        await graphics_core.render_still_frame(
            width_px=target_width,
            height_px=target_height,
            output_path=str(raw_png_path),
            svg_markup=svg_markup,
            bg_theme=bg_hex,
            device_scale=device_scale,
        )

        with Image.open(raw_png_path) as raw_rendered_image:
            rgb_converted_image = raw_rendered_image.convert("RGB")
            if rgb_converted_image.size != (target_width, target_height):
                rgb_converted_image = rgb_converted_image.resize(
                    (target_width, target_height),
                    Image.Resampling.LANCZOS,
                )

            if image_format.upper() == "JPEG":
                rgb_converted_image.save(
                    output_path,
                    format="JPEG",
                    quality=jpeg_quality,
                    optimize=True,
                    subsampling=0,
                )
            else:
                rgb_converted_image.save(
                    output_path,
                    format="PNG",
                    optimize=True,
                )

    LOGGER_SEO_GENERATOR.info(
        "Exported %s (%dx%d, %s, %d bytes)",
        output_path,
        target_width,
        target_height,
        image_format.upper(),
        output_path.stat().st_size,
    )
    return output_path


def render_page_og_card(
    title: str,
    category: str,
    date: str,
    theme: str,          # "dark" | "light"
    output_path: str,    # writes 1200x630 PNG or JPG
) -> str:
    """
    Reusable dynamic OG card generator compatible with BEJSON_CMS/src/services/svc_site_builder.py.
    Renders a 1200x630 social card inside the center 80% safe zone and writes PNG or JPG.
    """
    normalized_theme = "light" if str(theme).strip().lower() == "light" else "dark"
    resolved_output_path = Path(output_path).expanduser().resolve()
    output_file_suffix = resolved_output_path.suffix.lower()
    target_image_format = "JPEG" if output_file_suffix in {".jpg", ".jpeg"} else "PNG"
    card_background_hex = PALETTE_PURE_WHITE if normalized_theme == "light" else PALETTE_PURE_BLACK

    og_svg_markup = build_og_card_svg(
        title=title,
        subtitle="Zero-SQL BEJSON & System Architecture",
        kicker=category or "ARTICLE",
        date_label=date,
        theme=normalized_theme,
    )

    render_coroutine = _render_svg_to_raster_async(
        svg_markup=og_svg_markup,
        target_width=1200,
        target_height=630,
        output_path=resolved_output_path,
        image_format=target_image_format,
        bg_hex=card_background_hex,
        device_scale=2,
        jpeg_quality=88,
    )

    try:
        asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as worker_pool:
            worker_pool.submit(asyncio.run, render_coroutine).result()
    except RuntimeError:
        asyncio.run(render_coroutine)

    return str(resolved_output_path)


async def generate_all_seo_assets(output_root: Path) -> Dict[str, Path]:
    """Generate the complete 12-deliverable SEO, Rich Results, and Icon suite."""
    og_output_dir = output_root / "og"
    rich_output_dir = output_root / "rich"
    icons_output_dir = output_root / "icons"
    for target_dir in (og_output_dir, rich_output_dir, icons_output_dir):
        target_dir.mkdir(parents=True, exist_ok=True)

    generated_asset_paths: Dict[str, Path] = {}

    # 1. Open Graph & X Social Cards (1200x630 PNG, opaque sRGB)
    og_card_specs = [
        (
            "default_og_dark.png",
            "boehnenelton2024",
            "Zero-SQL BEJSON & System Architecture",
            "BEJSON_CMS // ARCHITECTURE",
            "dark",
        ),
        (
            "default_og_light.png",
            "boehnenelton2024",
            "Zero-SQL BEJSON & System Architecture",
            "BEJSON_CMS // ARCHITECTURE",
            "light",
        ),
        (
            "default_og_projects.png",
            "Technical Repositories & Architecture",
            "Deterministic Flat-File Tooling & Libraries",
            "PROJECTS",
            "dark",
        ),
        (
            "default_og_apps.png",
            "Interactive Web Tools & Utilities",
            "Client-Side & Local-First Web Applications",
            "APPLICATIONS",
            "dark",
        ),
    ]

    for filename, card_title, card_subtitle, card_kicker, card_theme in og_card_specs:
        og_svg_markup = build_og_card_svg(
            title=card_title,
            subtitle=card_subtitle,
            kicker=card_kicker,
            theme=card_theme,
        )
        card_background_hex = PALETTE_PURE_WHITE if card_theme == "light" else PALETTE_PURE_BLACK
        exported_og_path = await _render_svg_to_raster_async(
            svg_markup=og_svg_markup,
            target_width=1200,
            target_height=630,
            output_path=og_output_dir / filename,
            image_format="PNG",
            bg_hex=card_background_hex,
            device_scale=2,
        )
        generated_asset_paths[filename] = exported_og_path

    # 2. Google Rich Results Multi-Ratio Fallbacks (JPEG, quality 88, sRGB)
    rich_card_specs: List[Tuple[str, int, int]] = [
        ("default_rich_16x9.jpg", 1200, 675),
        ("default_rich_4x3.jpg", 1200, 900),
        ("default_rich_1x1.jpg", 1200, 1200),
    ]
    for filename, width_px, height_px in rich_card_specs:
        rich_svg_markup = build_rich_result_svg(width_px=width_px, height_px=height_px)
        exported_rich_path = await _render_svg_to_raster_async(
            svg_markup=rich_svg_markup,
            target_width=width_px,
            target_height=height_px,
            output_path=rich_output_dir / filename,
            image_format="JPEG",
            bg_hex=PALETTE_PURE_BLACK,
            device_scale=2,
            jpeg_quality=88,
        )
        generated_asset_paths[filename] = exported_rich_path

    # 3. Favicon, Apple Touch Icon & PWA Icon Set (1:1 square)
    icon_512_svg = build_square_icon_svg(canvas_size=512, padding_px=60, stroke_width=8.0)
    icon_512_path = await _render_svg_to_raster_async(
        svg_markup=icon_512_svg,
        target_width=512,
        target_height=512,
        output_path=icons_output_dir / "icon-512.png",
        image_format="PNG",
        bg_hex=PALETTE_PURE_BLACK,
        device_scale=2,
    )
    generated_asset_paths["icon-512.png"] = icon_512_path

    # Crisp 192x192 PWA icon
    with Image.open(icon_512_path) as master_512_img:
        icon_192_path = icons_output_dir / "icon-192.png"
        master_512_img.resize((192, 192), Image.Resampling.LANCZOS).save(
            icon_192_path, format="PNG", optimize=True
        )
        generated_asset_paths["icon-192.png"] = icon_192_path
        LOGGER_SEO_GENERATOR.info("Exported %s (192x192, PNG)", icon_192_path)

    # Apple Touch Icon: 180x180 opaque PNG with exact 20px padding
    apple_icon_svg = build_square_icon_svg(canvas_size=180, padding_px=20, stroke_width=3.5)
    apple_icon_path = await _render_svg_to_raster_async(
        svg_markup=apple_icon_svg,
        target_width=180,
        target_height=180,
        output_path=icons_output_dir / "apple-touch-icon.png",
        image_format="PNG",
        bg_hex=PALETTE_PURE_BLACK,
        device_scale=2,
    )
    generated_asset_paths["apple-touch-icon.png"] = apple_icon_path

    # Standalone 32x32, 16x16 PNGs (rendered at 128x128 supersampled stage + LANCZOS) + 48x48 frame for multi-res favicon.ico
    favicon_32_svg = build_square_icon_svg(canvas_size=128, padding_px=12, stroke_width=6.4)
    favicon_32_stage_path = await _render_svg_to_raster_async(
        svg_markup=favicon_32_svg,
        target_width=128,
        target_height=128,
        output_path=icons_output_dir / "favicon-32x32.png",
        image_format="PNG",
        bg_hex=PALETTE_PURE_BLACK,
        device_scale=2,
    )
    with Image.open(favicon_32_stage_path) as fav_32_raw:
        fav_32_raw.resize((32, 32), Image.Resampling.LANCZOS).save(
            favicon_32_stage_path, format="PNG", optimize=True
        )
    favicon_32_path = favicon_32_stage_path
    generated_asset_paths["favicon-32x32.png"] = favicon_32_path

    favicon_16_svg = build_square_icon_svg(canvas_size=128, padding_px=8, stroke_width=9.6)
    favicon_16_stage_path = await _render_svg_to_raster_async(
        svg_markup=favicon_16_svg,
        target_width=128,
        target_height=128,
        output_path=icons_output_dir / "favicon-16x16.png",
        image_format="PNG",
        bg_hex=PALETTE_PURE_BLACK,
        device_scale=2,
    )
    with Image.open(favicon_16_stage_path) as fav_16_raw:
        fav_16_raw.resize((16, 16), Image.Resampling.LANCZOS).save(
            favicon_16_stage_path, format="PNG", optimize=True
        )
    favicon_16_path = favicon_16_stage_path
    generated_asset_paths["favicon-16x16.png"] = favicon_16_path

    favicon_ico_path = icons_output_dir / "favicon.ico"
    with Image.open(icon_512_path) as master_ico_img:
        ico_frame_48 = master_ico_img.resize((48, 48), Image.Resampling.LANCZOS).convert("RGBA")
        with Image.open(favicon_32_path) as raw_32_img, Image.open(favicon_16_path) as raw_16_img:
            ico_frame_32 = raw_32_img.convert("RGBA")
            ico_frame_16 = raw_16_img.convert("RGBA")
            ico_frame_48.save(
                favicon_ico_path,
                format="ICO",
                sizes=[(16, 16), (32, 32), (48, 48)],
                append_images=[ico_frame_32, ico_frame_16],
            )
    generated_asset_paths["favicon.ico"] = favicon_ico_path
    LOGGER_SEO_GENERATOR.info(
        "Exported %s (multi-res ICO 16/32/48, %d bytes)",
        favicon_ico_path,
        favicon_ico_path.stat().st_size,
    )

    # Adaptive vector favicon.svg
    favicon_svg_path = icons_output_dir / "favicon.svg"
    favicon_svg_path.write_text(build_adaptive_favicon_svg(), encoding="utf-8")
    generated_asset_paths["favicon.svg"] = favicon_svg_path
    LOGGER_SEO_GENERATOR.info("Exported %s (vector SVG)", favicon_svg_path)

    return generated_asset_paths


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    output_root = Path(os.path.expanduser("~/cms_assets")).resolve()
    LOGGER_SEO_GENERATOR.info("Generating BEJSON_CMS SEO asset suite into %s", output_root)
    asyncio.run(generate_all_seo_assets(output_root))
    LOGGER_SEO_GENERATOR.info("Asset generation completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
