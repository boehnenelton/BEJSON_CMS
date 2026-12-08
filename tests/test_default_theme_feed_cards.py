"""
Name:           test_default_theme_feed_cards.py
Description:    Verifies light/dark default theme base feed card images and
                dynamic HTML/CSS page title overlays for pages/posts with no
                assigned custom image.
"""

import os
import sys
from pathlib import Path
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src" / "lib"))
sys.path.insert(0, str(PROJECT_ROOT / "src" / "web"))

import lib_bejson_CMS_feed_generator as feed_gen
import BEJSON_CMS_Publisher as publisher


def test_theme_base_cards_exist_and_match_luminance():
    brand_dir = PROJECT_ROOT / "resources" / "default_brand_assets"
    light_fp = brand_dir / feed_gen.DEFAULT_FEED_CARD_LIGHT
    dark_fp = brand_dir / feed_gen.DEFAULT_FEED_CARD_DARK
    assert light_fp.exists()
    assert dark_fp.exists()

    im_light = Image.open(light_fp).convert("RGB")
    im_dark = Image.open(dark_fp).convert("RGB")
    assert im_light.size == (2752, 1536)
    assert im_dark.size == (2752, 1536)

    lum_light = sum(0.299*r + 0.587*g + 0.114*b for r, g, b in im_light.resize((32, 32)).get_flattened_data()) / 1024
    lum_dark = sum(0.299*r + 0.587*g + 0.114*b for r, g, b in im_dark.resize((32, 32)).get_flattened_data()) / 1024
    assert lum_light > 230
    assert lum_dark < 30


def test_card_without_image_defaults_to_light_base_with_title_overlay():
    item = {"page_title": "Zero-SQL Architecture <v2>", "page_cat_name": "BEJSON", "page_featured_img": ""}
    html = publisher._generate_card_html(
        item, "page/bejson/test/index.html", "", "PAGE", "2026-12-05", "Author", "", theme_stylesheet="light.css"
    )
    assert "assets/feed_img_light.webp" in html
    assert "card-default-media card-theme-light" in html
    assert '<span class="card-overlay-title">Zero-SQL Architecture &lt;v2&gt;</span>' in html
    assert '<span class="card-overlay-meta">BEJSON</span>' in html


def test_card_without_image_defaults_to_dark_base_with_title_overlay():
    item = {"page_title": "Dark Mode Post", "page_cat_name": "Projects", "page_featured_img": "default_page_image.webp"}
    html = publisher._generate_card_html(
        item, "page/projects/dark/index.html", "", "POST", "2026-12-05", "Author", "../../", theme_stylesheet="dark.css"
    )
    assert "../../assets/feed_img_dark.webp" in html
    assert "card-default-media card-theme-dark" in html
    assert '<span class="card-overlay-title">Dark Mode Post</span>' in html


def test_card_with_custom_image_keeps_custom_src_and_theme_fallback_overlay():
    item = {"page_title": "Custom Hero Post", "page_cat_name": "BEJSON", "page_featured_img": "custom_hero.webp"}
    html = publisher._generate_card_html(
        item, "page/bejson/custom/index.html", "", "PAGE", "2026-12-05", "Author", "", theme_stylesheet="dark.css"
    )
    assert 'src="assets/custom_hero.webp"' in html
    assert "feed_img_dark.webp" in html
    assert "card-text-overlay-fallback" in html
    assert "card-overlay-visible" in html
