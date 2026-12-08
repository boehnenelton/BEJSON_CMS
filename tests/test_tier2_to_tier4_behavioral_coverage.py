"""
Behavioral Coverage Suite for Tier 2 (Infra), Tier 3 (Domain), and Tier 4 (Services).

Remediates TCA-01 through TCA-06 from `dev/TEST_COVERAGE_QUALITY_AUDIT.md`:
- Zero live workspace mutations (every filesystem/DB test uses isolated temp directories).
- Real behavioral assertions (no tautologies, no source-grep-only shortcuts).
- Headless stdlib `unittest` execution (no Flask runtime dependency required).
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _free_ephemeral_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestInfSecretsBehavioral(unittest.TestCase):
    """TCA-01: Direct behavioral tests for src/infra/inf_secrets.py."""

    def test_resolve_secure_secret_env_indirection_and_redaction(self):
        from infra.inf_secrets import redact_secret, resolve_secure_secret

        env_key = "BEJSON_CMS_TEST_SECRET_TOKEN_999"
        old_val = os.environ.get(env_key)
        try:
            os.environ[env_key] = "ghp_superSecretTokenValue12345"
            self.assertEqual(resolve_secure_secret(f"ENV:{env_key}"), "ghp_superSecretTokenValue12345")
            self.assertEqual(resolve_secure_secret(env_key), "ghp_superSecretTokenValue12345")
            self.assertEqual(resolve_secure_secret("ENV:NON_EXISTENT_BEJSON_VAR_XYZ"), "")

            redacted = redact_secret("ghp_superSecretTokenValue12345", visible_tail=4)
            self.assertNotIn("superSecretToken", redacted)
            self.assertTrue(redacted.endswith("2345"))
            self.assertEqual(redact_secret("", visible_tail=4), "<unset>")
        finally:
            if old_val is None:
                os.environ.pop(env_key, None)
            else:
                os.environ[env_key] = old_val


class TestDomainRenderersAndThemeEngine(unittest.TestCase):
    """TCA-02: Direct behavioral tests for dom_page_renderers.py and dom_theme_engine.py."""

    def test_render_page_dispatch_standard_news_video_project(self):
        from domain.dom_page_renderers import render_page, render_project_link_strip

        std_html = render_page("page", {"html_body": "<p>Hello World</p>"})
        self.assertIn("<p>Hello World</p>", std_html)

        news_html = render_page("news", {"html_body": "<p>Breaking Bulletin</p>"})
        self.assertIn("<p>Breaking Bulletin</p>", news_html)

        vid_html = render_page(
            "video",
            {"html_body": "<p>Notes</p>"},
            meta_data={"video_embed_url": "https://www.youtube.com/embed/dQw4w9WgXcQ"},
        )
        self.assertIn("dQw4w9WgXcQ", vid_html)
        self.assertIn("<p>Notes</p>", vid_html)

        proj_html = render_page(
            "project",
            {"page_title": "BEJSON 105", "html_body": "<p>Spec</p>"},
            meta_data={
                "project_status": "Active",
                "project_bejson_era": "105",
                "project_github_url": "https://github.com/boehnenelton/libraries_105",
            },
        )
        self.assertIn("BEJSON 105", proj_html)
        self.assertIn("Spec", proj_html)

        strip = render_project_link_strip(
            "BEJSON 105",
            "../../projects/bejson-105/index.html",
            {"project_status": "Active", "project_bejson_era": "105"},
        )
        self.assertIn("BEJSON 105", strip)
        self.assertIn("../../projects/bejson-105/index.html", strip)

    def test_theme_engine_generates_lists_and_detects_dark_mode(self):
        from domain.dom_theme_engine import (
            ensure_default_stylesheets,
            get_theme_default_card,
            is_dark_theme,
            list_stylesheets,
        )

        with tempfile.TemporaryDirectory() as tmp:
            styles_dir = Path(tmp) / "styles"
            ensure_default_stylesheets(styles_dir)
            sheets = list_stylesheets(styles_dir)
            self.assertIn("light.css", sheets)
            self.assertIn("dark.css", sheets)
            self.assertTrue(is_dark_theme("dark.css"))
            self.assertFalse(is_dark_theme("light.css"))
            self.assertIn("dark", get_theme_default_card("dark.css").lower())
            self.assertIn("light", get_theme_default_card("light.css").lower())


class TestTier4ServicesIsolatedBehavioral(unittest.TestCase):
    """TCA-03 & TCA-04: Isolated behavioral tests for Tier 4 services and config ports."""

    def test_app_manager_uuid_validation_and_zip_slip_blocking(self):
        from services.svc_app_manager import extract_zip_safely, is_valid_app_uuid, scan_zip_html_entries

        self.assertTrue(is_valid_app_uuid("a1b2c3d4-e5f6-4789-abcd-1234567890ef"))
        self.assertFalse(is_valid_app_uuid("../../etc/passwd"))
        self.assertFalse(is_valid_app_uuid("not-a-uuid"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            good_zip = tmp_path / "good.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("index.html", "<h1>App</h1>")
                zf.writestr("app.js", "console.log(1);")

            htmls = scan_zip_html_entries(str(good_zip))
            self.assertIn("index.html", htmls)

            dest = tmp_path / "out_good"
            extract_zip_safely(str(good_zip), str(dest))
            self.assertTrue((dest / "index.html").exists())

            evil_zip = tmp_path / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../../escape.txt", "pwned")
            with self.assertRaises(Exception):
                extract_zip_safely(str(evil_zip), str(tmp_path / "out_evil"))

    def test_import_pipeline_strips_word_bloat_and_extracts_html_body(self):
        from services.svc_import_pipeline import extract_from_html, strip_word_html

        messy = '<p class="MsoNormal"><!--[if gte mso 9]><xml>bad</xml><![endif]-->Hello <b>CMS</b></p>'
        cleaned = strip_word_html(messy)
        self.assertIn("Hello", cleaned)
        self.assertNotIn("MsoNormal", cleaned)

        raw_doc = "<html><head><title>Imported Spec</title></head><body><p>Body text</p></body></html>"
        title, body = extract_from_html(raw_doc, fallback_title="Fallback")
        self.assertEqual(title, "Imported Spec")
        self.assertIn("Body text", body)

    def test_media_pipeline_yt_id_and_file_hash(self):
        from services.svc_media_pipeline import get_file_hash, yt_id_from_url

        self.assertEqual(yt_id_from_url("https://www.youtube.com/watch?v=h7WtEqdrKm8"), "h7WtEqdrKm8")
        self.assertEqual(yt_id_from_url("https://youtu.be/h7WtEqdrKm8"), "h7WtEqdrKm8")
        self.assertIsNone(yt_id_from_url("not-a-url"))

        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "sample.bin"
            f.write_bytes(b"bejson-media-test")
            h1 = get_file_hash(str(f))
            h2 = get_file_hash(str(f))
            self.assertEqual(h1, h2)
            self.assertEqual(len(h1), 64)

    def test_cloudflare_deploy_manager_validates_project_names(self):
        from services.svc_cloudflare_deploy import CloudflareDeployManager
        from infra.inf_paths import CMSPaths

        with tempfile.TemporaryDirectory() as tmp:
            paths = CMSPaths.from_project_root(Path(tmp))
            mgr = CloudflareDeployManager(paths=paths)
            self.assertFalse(mgr.is_running)
            self.assertTrue(mgr.validate_project_name("boehnenelton2024"))
            self.assertFalse(mgr.validate_project_name("bad project; rm -rf /"))
            self.assertFalse(mgr.validate_project_name(""))

    def test_preview_server_start_status_stop_lifecycle_isolated(self):
        from services.svc_preview_server import PreviewServerManager
        from infra.inf_paths import CMSPaths

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = CMSPaths.from_project_root(root)
            paths.publish_dir.mkdir(parents=True, exist_ok=True)
            (paths.publish_dir / "index.html").write_text("<h1>Preview OK</h1>", encoding="utf-8")

            mgr = PreviewServerManager(default_directory=str(paths.publish_dir))
            port = _free_ephemeral_port()
            ok, msg = mgr.start(directory=paths.publish_dir, port=port)
            try:
                self.assertTrue(ok, f"Preview server failed to start: {msg}")
                self.assertTrue(mgr.is_running)
                self.assertEqual(mgr.port, port)
                st = mgr.status()
                self.assertTrue(st.get("running"))
            finally:
                mgr.stop()
            self.assertFalse(mgr.is_running)

    def test_isolated_service_port_roundtrip_and_collision_rejection(self):
        from infra.inf_config import get_service_ports, set_service_port
        from infra.inf_paths import CMSPaths

        with tempfile.TemporaryDirectory() as tmp:
            paths = CMSPaths.from_project_root(Path(tmp))
            ports = get_service_ports(paths)
            # Collision with admin_port rejected
            ok_col, msg_col = set_service_port("preview_port", ports["admin_port"], paths=paths)
            self.assertFalse(ok_col)
            self.assertIn("collides", msg_col)
            # Out-of-range rejected
            ok_low, _ = set_service_port("preview_port", 80, paths=paths)
            self.assertFalse(ok_low)
            # Valid unique port persisted cleanly in isolated tmp config.json
            ok_good, _ = set_service_port("preview_port", 8123, paths=paths)
            self.assertTrue(ok_good)
            self.assertEqual(get_service_ports(paths)["preview_port"], 8123)


if __name__ == "__main__":
    unittest.main()
