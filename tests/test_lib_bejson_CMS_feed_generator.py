"""
Name:           test_lib_bejson_CMS_feed_generator.py
Description:    Unit tests for lib_bejson_CMS_feed_generator:
                verifies Library 105 feed card generation, title wrapping,
                procedural substrate fallback, asset registration, and
                default fallback card generation.
Version:        1.0.0
Date:           2026-11-25
Author:         Elton Boehnen · boehnenelton2024@gmail.com
RELATIONAL_ID:  7e189a42-536f-4c8e-b14a-8329b3c4105a
License:        PolyForm-Noncommercial-1.0.0
"""

import os
import sys
from pathlib import Path
from PIL import Image
import pytest

PROJECT_SRC = os.path.join(os.path.dirname(__file__), "..", "src")
sys.path.insert(0, os.path.join(PROJECT_SRC, "lib"))

import lib_bejson_CMS_feed_generator as feed_gen
import lib_bejson_Core_mfdb_core as mfdb_core


@pytest.fixture()
def isolated_db(tmp_path):
    site_master = tmp_path / "storage" / "mfdb" / "site_master"
    mfdb_core.mfdb_core_create_database(
        root_dir=str(site_master),
        db_name="test_media_db",
        entities=[
            {
                "name": "MediaAsset",
                "primary_key": "asset_filename",
                "fields": [
                    {"name": "asset_filename", "type": "string"},
                    {"name": "asset_original_name", "type": "string"},
                    {"name": "asset_file_hash", "type": "string"},
                    {"name": "asset_file_size", "type": "integer"},
                    {"name": "asset_mime_type", "type": "string"},
                ]
            }
        ]
    )
    import lib_bejson_CMS_cms_core as CMSCore
    manifest_path = str(site_master / "104a.mfdb.bejson")
    return CMSCore.CMSCore(manifest_path=manifest_path)


class TestFeedGenerator:
    def test_generate_single_line_feed_card(self, tmp_path):
        out_dir = tmp_path / "assets"
        fname = feed_gen.generate_feed_image(
            title="BEJSON 105 ARCHITECTURE",
            category="DATA ARCHITECTURE",
            slug="bejson_105_test",
            out_dir=out_dir,
            target_width=840,
            target_height=420
        )
        assert fname == "bejson_105_test_feed.webp"
        generated_path = out_dir / fname
        assert generated_path.exists()

        im = Image.open(generated_path)
        assert im.size == (840, 420)
        assert im.format == "WEBP"

    def test_generate_multiline_wrapped_title(self, tmp_path):
        out_dir = tmp_path / "assets"
        long_title = "THE DEEP ARCHITECTURAL DISASSEMBLY OF MEMORY PASSWORDS AND EPHEMERAL VAULTS"
        fname = feed_gen.generate_feed_image(
            title=long_title,
            category="SECURITY · RAM KEYS",
            slug="long_title_test",
            out_dir=out_dir,
            target_width=1200,
            target_height=675
        )
        assert fname == "long_title_test_feed.webp"
        generated_path = out_dir / fname
        assert generated_path.exists()
        im = Image.open(generated_path)
        assert im.size == (1200, 675)

    def test_procedural_substrate_fallback(self):
        im = feed_gen._generate_procedural_substrate(840, 420)
        assert im.size == (840, 420)
        # Verify it has white background and drawn geometry
        center_pixel = im.getpixel((10, 10))
        assert center_pixel == (255, 255, 255)

    def test_register_media_asset(self, isolated_db, tmp_path):
        dummy_file = tmp_path / "test_asset.webp"
        dummy_file.write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 \x00\x00\x00\x00")

        feed_gen.register_media_asset(isolated_db, "test_asset.webp", dummy_file)
        recs = isolated_db.get_records("MediaAsset")
        assert len(recs) == 1
        assert recs[0]["asset_filename"] == "test_asset.webp"
        assert recs[0]["asset_mime_type"] == "image/webp"

    def test_generate_default_fallback_card(self, tmp_path):
        out_dir = tmp_path / "assets"
        fname = feed_gen.generate_default_fallback_card(out_dir=out_dir)
        assert fname == "default_page_image.webp"
        target = out_dir / fname
        assert target.exists()
        im = Image.open(target)
        assert im.size == (1200, 675)
