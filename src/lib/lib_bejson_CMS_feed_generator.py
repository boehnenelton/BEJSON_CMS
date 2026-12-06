"""
Name:           lib_bejson_CMS_feed_generator.py
Description:    Deterministic programmatic feed image generator for BEJSON_CMS.
                Generates clean, subtle 16:9 / 2:1 post feed graphics modeled after
                the Library 105 project image aesthetic: clean white substrate,
                isometric grid, floating translucent cube accents with red edges,
                bold uppercase post titles, and category metadata overlays.
                Zero AI generation required.
Version:        1.0.0
Date:           2026-11-25
Author:         Elton Boehnen · boehnenelton2024@gmail.com
RELATIONAL_ID:  7e189a42-536f-4c8e-b14a-8329b3c4105a
License:        PolyForm-Noncommercial-1.0.0
"""

import os
import sys
import re
import hashlib
import mimetypes
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# Project path resolution
SCRIPT_PATH = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_PATH.parent.parent
STORAGE_ASSETS = REPO_ROOT / "storage" / "mfdb" / "assets"
SUBSTRATE_PATH = STORAGE_ASSETS / "library_105_substrate.png"
MASTER_105_IMAGE = STORAGE_ASSETS / "BEJSON_105_Project_Image.jpg"


def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Finds best available TrueType font on Linux / Android Termux."""
    bold_candidates = [
        "/system/fonts/DroidSans-Bold.ttf",
        "/system/fonts/Roboto-Regular.ttf",
        "/system/fonts/DroidSansMono.ttf",
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    regular_candidates = [
        "/system/fonts/Roboto-Regular.ttf",
        "/system/fonts/DroidSans.ttf",
        "/system/fonts/DroidSansMono.ttf",
        "/system/fonts/CutiveMono.ttf",
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
    ]
    candidates = bold_candidates if bold else regular_candidates
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def draw_spaced_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int] = (17, 17, 17),
    spacing: int = 0,
    anchor: str = "center",
) -> tuple[int, int, int, int]:
    """Draws letter-spaced text, returning (start_x, start_y, total_width, height)."""
    widths = []
    height = 0
    for char in text:
        bbox = draw.textbbox((0, 0), char, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        widths.append(w)
        if h > height:
            height = h
    total_w = sum(widths) + (len(text) - 1) * spacing

    if anchor == "center":
        curr_x = xy[0] - total_w // 2
        curr_y = xy[1] - height // 2
    else:
        curr_x, curr_y = xy

    start_x = curr_x
    for i, char in enumerate(text):
        draw.text((curr_x, curr_y), char, fill=fill, font=font)
        curr_x += widths[i] + spacing
    return (start_x, curr_y, total_w, height)


def _ensure_pure_substrate(dest_path: Path) -> Image.Image:
    """Creates or loads the clean Library 105 base substrate image."""
    if dest_path.exists():
        try:
            return Image.open(dest_path).convert("RGB")
        except Exception:
            pass

    # Source from BEJSON_105_Project_Image.jpg by clearing the central text arena
    if MASTER_105_IMAGE.exists():
        im = Image.open(MASTER_105_IMAGE).convert("RGB")
        pixels = im.load()
        # Tight clearance of text arena
        for x in range(950, 1805):
            for y in range(708, 868):
                pixels[x, y] = (255, 255, 255)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest_path, format="PNG")
        return im

    # Fallback: Procedural drawing of isometric grid and cubes if master file is missing
    return _generate_procedural_substrate(2752, 1536)


def _generate_procedural_substrate(w: int, h: int) -> Image.Image:
    """Generates an algorithmic isometric grid and floating cube layout."""
    im = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(im)

    # 1. Subtle isometric grid
    grid_color = (244, 244, 246)
    slope = 0.57735  # tan(30 deg)
    step = 120
    for offset in range(-h * 2, w * 2, step):
        # / lines
        draw.line([(0, offset), (w, int(offset + w * slope))], fill=grid_color, width=1)
        # \ lines
        draw.line([(0, offset), (w, int(offset - w * slope))], fill=grid_color, width=1)

    # 2. Six floating cubes in isometric diamond formation
    cube_positions = [
        (960, 420, 140),
        (1792, 420, 140),
        (720, 920, 130),
        (2032, 920, 130),
        (1020, 1140, 130),
        (1732, 1140, 130),
    ]

    for cx, cy, size in cube_positions:
        _draw_isometric_cube(draw, cx, cy, size)

    return im


def _draw_isometric_cube(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int):
    """Draws a translucent isometric cube with subtle crimson accent edges."""
    dx = int(size * 0.866)
    dy = int(size * 0.5)
    dh = size

    # Top face
    p_top = (cx, cy - dy)
    p_right = (cx + dx, cy)
    p_bottom = (cx, cy + dy)
    p_left = (cx - dx, cy)
    draw.polygon([p_top, p_right, p_bottom, p_left], fill=(248, 248, 250), outline=(225, 225, 230))

    # Left face
    p_left_bot = (cx - dx, cy + dh)
    p_center_bot = (cx, cy + dy + dh)
    draw.polygon([p_left, p_bottom, p_center_bot, p_left_bot], fill=(242, 242, 245), outline=(225, 225, 230))

    # Right face
    p_right_bot = (cx + dx, cy + dh)
    draw.polygon([p_bottom, p_right, p_right_bot, p_center_bot], fill=(238, 238, 242), outline=(225, 225, 230))

    # Red accent lines on leading edges
    draw.line([p_left, p_bottom], fill=(222, 38, 38), width=2)
    draw.line([p_bottom, p_center_bot], fill=(222, 38, 38), width=2)


def generate_feed_image(
    title: str,
    category: str = "BEJSON",
    slug: str = None,
    out_dir: Path = None,
    target_width: int = 1200,
    target_height: int = 675,
) -> str:
    """
    Renders a clean, subtle Library-105-styled feed card with overlaid title & category.
    Returns the generated asset filename (e.g. '<slug>_feed.webp').
    """
    out_dir = Path(out_dir) if out_dir else STORAGE_ASSETS
    out_dir.mkdir(parents=True, exist_ok=True)

    if slug and (slug.endswith(".webp") or slug == "default_page_image"):
        filename = slug if slug.endswith(".webp") else f"{slug}.webp"
    else:
        clean_slug = re.sub(r"[^a-zA-Z0-9]+", "_", (slug or title).lower()).strip("_")
        filename = f"{clean_slug}_feed.webp"
    target_file = out_dir / filename

    substrate_file = out_dir / "library_105_substrate.png"
    im = _ensure_pure_substrate(substrate_file)
    draw = ImageDraw.Draw(im)

    cx, cy = 1376, 755
    words = title.strip().upper().split()

    font_size = 80
    spacing = 7
    font_bold = get_font(font_size, bold=True)

    def calc_line_w(text_str, f, sp):
        return sum(
            draw.textbbox((0, 0), c, font=f)[2] - draw.textbbox((0, 0), c, font=f)[0]
            for c in text_str
        ) + (len(text_str) - 1) * sp

    max_allowed_w = 1140
    single_w = calc_line_w(" ".join(words), font_bold, spacing)

    if single_w <= max_allowed_w:
        lines = [" ".join(words)]
    else:
        # Wrap into 2 balanced lines
        mid = len(words) // 2
        line1 = " ".join(words[:mid])
        line2 = " ".join(words[mid:])
        font_size = 64
        spacing = 5
        font_bold = get_font(font_size, bold=True)
        while (calc_line_w(line1, font_bold, spacing) > max_allowed_w or
               calc_line_w(line2, font_bold, spacing) > max_allowed_w) and font_size > 42:
            font_size -= 4
            font_bold = get_font(font_size, bold=True)
        lines = [line1, line2]

    # Render Title
    line_h = font_size + 16
    total_title_h = len(lines) * line_h
    start_y = cy - (total_title_h // 2) - 18

    max_line_w = 0
    for i, line in enumerate(lines):
        ly = start_y + i * line_h
        tx, ty, lw, lh = draw_spaced_text(
            draw, (cx, ly), line, font_bold, fill=(17, 17, 17), spacing=spacing, anchor="center"
        )
        if lw > max_line_w:
            max_line_w = lw

    # Crimson accent line centered with title block
    acc_y = start_y + total_title_h + 8
    draw.line([(cx - max_line_w // 2, acc_y), (cx + max_line_w // 2, acc_y)], fill=(222, 38, 38), width=4)
    # Technical accent dot
    draw.rectangle(
        [(cx + max_line_w // 2 + 10, acc_y - 2), (cx + max_line_w // 2 + 15, acc_y + 2)],
        fill=(222, 38, 38)
    )

    # Subtitle / Category
    sub_font = get_font(28, bold=False)
    sub_text = (category or "BEJSON").upper().strip()
    draw_spaced_text(
        draw, (cx, acc_y + 28), sub_text, sub_font, fill=(100, 100, 100), spacing=6, anchor="center"
    )

    # Downscale cleanly to target dimensions if different from master
    if (target_width, target_height) != im.size:
        export_im = im.resize((target_width, target_height), Image.Resampling.LANCZOS)
    else:
        export_im = im

    export_im.save(target_file, format="WEBP", quality=95, method=6)
    return filename


def register_media_asset(db, filename: str, filepath: Path):
    """Registers the generated feed image in the MediaAsset MFDB entity table."""
    try:
        file_size = os.path.getsize(filepath)
        with open(filepath, "rb") as fh:
            file_hash = hashlib.sha256(fh.read()).hexdigest()
        mime_type, _ = mimetypes.guess_type(str(filepath))
        mime_type = mime_type or "image/webp"

        existing = next((r for r in db.get_records("MediaAsset") if r.get("asset_filename") == filename), None)
        record = {
            "asset_filename": filename,
            "asset_original_name": filename,
            "asset_file_hash": file_hash,
            "asset_file_size": file_size,
            "asset_mime_type": mime_type,
        }
        if existing:
            db.update_record("MediaAsset", "asset_filename", filename, record)
        else:
            db.add_record("MediaAsset", record)
    except Exception as err:
        pass


def generate_default_fallback_card(out_dir: Path = None) -> str:
    """Generates the canonical default_page_image.webp in Library 105 style."""
    out_dir = Path(out_dir) if out_dir else STORAGE_ASSETS
    return generate_feed_image(
        title="BEJSON ARCHITECTURE",
        category="ZERO-SQL · DATA ARCHITECTURE",
        slug="default_page_image",
        out_dir=out_dir,
        target_width=1200,
        target_height=675,
    )


DEFAULT_FEED_CARD_LIGHT = "feed_img_light.webp"
DEFAULT_FEED_CARD_DARK = "feed_img_dark.webp"


def _draw_isometric_cube_dark(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int):
    """Draws a dark-theme translucent isometric cube with crimson accent edges."""
    dx = int(size * 0.866)
    dy = int(size * 0.5)
    dh = size

    p_top = (cx, cy - dy)
    p_right = (cx + dx, cy)
    p_bottom = (cx, cy + dy)
    p_left = (cx - dx, cy)
    draw.polygon([p_top, p_right, p_bottom, p_left], fill=(24, 24, 30), outline=(44, 44, 54))

    p_left_bot = (cx - dx, cy + dh)
    p_center_bot = (cx, cy + dy + dh)
    draw.polygon([p_left, p_bottom, p_center_bot, p_left_bot], fill=(18, 18, 24), outline=(44, 44, 54))

    p_right_bot = (cx + dx, cy + dh)
    draw.polygon([p_bottom, p_right, p_right_bot, p_center_bot], fill=(14, 14, 19), outline=(44, 44, 54))

    # Crimson accent lines on leading edges
    draw.line([p_left, p_bottom], fill=(222, 38, 38), width=3)
    draw.line([p_bottom, p_center_bot], fill=(222, 38, 38), width=3)


def _generate_procedural_substrate_dark(w: int, h: int) -> Image.Image:
    """Generates a dark-theme algorithmic isometric grid and floating cube layout."""
    im = Image.new("RGB", (w, h), (11, 11, 14))
    draw = ImageDraw.Draw(im)

    grid_color = (24, 24, 32)
    slope = 0.57735
    step = 120
    for offset in range(-h * 2, w * 2, step):
        draw.line([(0, offset), (w, int(offset + w * slope))], fill=grid_color, width=1)
        draw.line([(0, offset), (w, int(offset - w * slope))], fill=grid_color, width=1)

    cube_positions = [
        (960, 420, 140),
        (1792, 420, 140),
        (720, 920, 130),
        (2032, 920, 130),
        (1020, 1140, 130),
        (1732, 1140, 130),
    ]
    for cx, cy, size in cube_positions:
        _draw_isometric_cube_dark(draw, cx, cy, size)

    return im


def generate_theme_base_cards(
    out_dir: Path = None,
    target_width: int = 1200,
    target_height: int = 675,
) -> tuple[str, str]:
    """
    Generates the 2 clean text-free theme base feed card images:
      - feed_img_light.webp (light theme substrate)
      - feed_img_dark.webp  (dark theme substrate)
    Designed for dynamic HTML/CSS page title overlays on feed cards and headers.
    """
    out_dir = Path(out_dir) if out_dir else (REPO_ROOT / "resources" / "default_brand_assets")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Light base image (clean text-free substrate)
    light_im = _generate_procedural_substrate(2752, 1536)
    if (target_width, target_height) != light_im.size:
        light_im = light_im.resize((target_width, target_height), Image.Resampling.LANCZOS)
    light_path = out_dir / DEFAULT_FEED_CARD_LIGHT
    light_im.save(light_path, format="WEBP", quality=92, method=6)

    # Dark base image (clean text-free substrate)
    dark_im = _generate_procedural_substrate_dark(2752, 1536)
    if (target_width, target_height) != dark_im.size:
        dark_im = dark_im.resize((target_width, target_height), Image.Resampling.LANCZOS)
    dark_path = out_dir / DEFAULT_FEED_CARD_DARK
    dark_im.save(dark_path, format="WEBP", quality=92, method=6)

    return (DEFAULT_FEED_CARD_LIGHT, DEFAULT_FEED_CARD_DARK)
