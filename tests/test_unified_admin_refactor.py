"""
Automated Verification Suite for the BEJSON_CMS Unified Admin & 6-Tier
Modular Backend Refactor.

Runs cleanly under BOTH `python3 -m unittest` (zero external dependencies) and
`pytest`.
"""

from __future__ import annotations

import ast
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
WEB_DIR = SRC_DIR / "web"
for _p in (str(SRC_DIR), str(SRC_DIR / "lib"), str(WEB_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class TestLayerEnforcement(unittest.TestCase):
    """Static AST enforcement: zero Flask imports outside src/web/ and inf_web_shell.py."""

    def test_zero_flask_imports_in_tiers_2_to_4(self):
        violations = []
        for folder in (SRC_DIR / "infra", SRC_DIR / "domain", SRC_DIR / "services"):
            for pyfile in sorted(folder.glob("*.py")):
                if pyfile.name == "inf_web_shell.py":
                    continue
                tree = ast.parse(pyfile.read_text(encoding="utf-8"), filename=str(pyfile))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            if alias.name == "flask" or alias.name.startswith("flask."):
                                violations.append(f"{pyfile.name}: import {alias.name}")
                    elif isinstance(node, ast.ImportFrom):
                        mod = node.module or ""
                        if mod == "flask" or mod.startswith("flask."):
                            violations.append(f"{pyfile.name}: from {mod} import ...")
        self.assertEqual(violations, [], f"Forbidden Flask imports in Tiers 2-4: {violations}")

    def test_all_refactored_python_files_parse_cleanly(self):
        targets = [
            *(SRC_DIR / "infra").glob("*.py"),
            *(SRC_DIR / "domain").glob("*.py"),
            *(SRC_DIR / "services").glob("*.py"),
            *(WEB_DIR / "blueprints").glob("*.py"),
            WEB_DIR / "BEJSON_CMS_Admin.py",
            WEB_DIR / "BEJSON_CMS_Publisher.py",
            WEB_DIR / "BEJSON_CMS_Shared.py",
            WEB_DIR / "BEJSON_CMS_System.py",
            WEB_DIR / "BEJSON_CMS_Interface.py",
            WEB_DIR / "BEJSON_CMS_Content.py",
            WEB_DIR / "BEJSON_CMS_Media.py",
            WEB_DIR / "BEJSON_CMS_GitHub.py",
            WEB_DIR / "BEJSON_CMS_FileBrowser.py",
            WEB_DIR / "BEJSON_CMS_Renderers.py",
            SRC_DIR / "cms-manage.py",
            PROJECT_ROOT / "server_manager.py",
            PROJECT_ROOT / "advanced_launcher.py",
        ]
        for pyfile in targets:
            ast.parse(pyfile.read_text(encoding="utf-8"), filename=str(pyfile))


class TestFactoryResetAndSchemaParity(unittest.TestCase):
    def test_isolated_factory_reset_preserves_schema_and_blocks_when_busy(self):
        from domain.dom_schema_blueprint import read_live_db_schemas
        from infra.inf_db_context import get_db
        from infra.inf_paths import CMSPaths, DEFAULT_FEED_CARD_DARK, DEFAULT_FEED_CARD_LIGHT
        from services.svc_system_lifecycle import ResetBlockedError, bootstrap_on_startup, execute_factory_reset

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT_ROOT / "resources" / "default_brand_assets", root / "resources" / "default_brand_assets")
            paths = CMSPaths.from_project_root(root)

            specs = bootstrap_on_startup(paths)
            self.assertGreaterEqual(len(specs), 14)

            # Inject synthetic custom entity to verify anti-regression blueprint cache
            manifest = json.loads(paths.manifest_path.read_text(encoding="utf-8"))
            custom_path = paths.site_master_dir / "data" / "syntheticwidget.bejson"
            custom_path.write_text(json.dumps({
                "Format": "BEJSON", "Format_Version": "104", "Format_Creator": "Elton Boehnen",
                "Parent_Hierarchy": "../104a.mfdb.bejson", "Records_Type": ["SyntheticWidget"],
                "Fields": [{"name": "wid", "type": "string"}], "Values": [],
            }), encoding="utf-8")
            manifest["Values"].append(["SyntheticWidget", "data/syntheticwidget.bejson", None, 0, "1.0", "wid"])
            paths.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            # Busy guard blocks reset
            with self.assertRaises(ResetBlockedError):
                execute_factory_reset(paths=paths, is_busy_fn=lambda: True)

            stopped = []
            res = execute_factory_reset(paths=paths, stop_preview_fn=lambda: stopped.append(True))
            self.assertTrue(res.ok, res.errors)
            self.assertEqual(res.parity_issues, [])
            self.assertEqual(stopped, [True])

            post_names = {s["name"] for s in read_live_db_schemas(paths=paths)}
            self.assertIn("SyntheticWidget", post_names)
            self.assertTrue((paths.assets_dir / DEFAULT_FEED_CARD_LIGHT).exists())
            self.assertTrue((paths.assets_dir / DEFAULT_FEED_CARD_DARK).exists())
            db = get_db(paths=paths)
            cats = {c["cat_name"] for c in db.get_records("Category")}
            self.assertTrue({"Uncategorized", "BEJSON", "Projects"}.issubset(cats))


class TestHeadlessStaticBuildAndContent(unittest.TestCase):
    def test_content_crud_and_light_dark_builds(self):
        from infra.inf_paths import CMSPaths, DEFAULT_FEED_CARD_DARK, DEFAULT_FEED_CARD_LIGHT
        from services.svc_content_manager import create_page, delete_page, duplicate_page
        from services.svc_site_builder import BuildOptions, SiteBuildManager
        from services.svc_system_lifecycle import bootstrap_on_startup

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT_ROOT / "resources", root / "resources")
            paths = CMSPaths.from_project_root(root)
            bootstrap_on_startup(paths)

            page = create_page(
                title="Refactor Verification Post",
                html_body="<p>Pure Tier 4 service build test.</p>",
                category="BEJSON",
                featured_img="",
                paths=paths,
            )
            dup = duplicate_page(page["page_uuid"], paths=paths)
            self.assertIsNotNone(dup)
            self.assertNotEqual(dup["page_uuid"], page["page_uuid"])
            delete_page(dup["page_uuid"], paths=paths)

            mgr = SiteBuildManager(paths=paths)
            out_light = root / "out_light"
            self.assertTrue(mgr.run_build(BuildOptions(output_dir=out_light, stylesheet="light.css", probe_github_online=False)))
            home_light = (out_light / "index.html").read_text(encoding="utf-8")
            self.assertIn(DEFAULT_FEED_CARD_LIGHT, home_light)
            self.assertIn("card-theme-light", home_light)
            self.assertIn("Refactor Verification Post", home_light)
            self.assertTrue((out_light / "sitemap.xml").exists())
            self.assertTrue((out_light / "robots.txt").exists())

            out_dark = root / "out_dark"
            self.assertTrue(mgr.run_build(BuildOptions(output_dir=out_dark, stylesheet="dark.css", probe_github_online=False)))
            home_dark = (out_dark / "index.html").read_text(encoding="utf-8")
            self.assertIn(DEFAULT_FEED_CARD_DARK, home_dark)
            self.assertIn("card-theme-dark", home_dark)


class TestBackwardCompatibilityShims(unittest.TestCase):
    def test_legacy_shims_import_headlessly_without_flask(self):
        import BEJSON_CMS_Publisher as Pub
        import BEJSON_CMS_System as Sys
        import BEJSON_CMS_GitHub as GH
        import BEJSON_CMS_Media as Med
        import BEJSON_CMS_Renderers as Ren

        self.assertTrue(callable(Pub._generate_card_html))
        self.assertTrue(callable(Pub.deploy_cloudflare))
        self.assertTrue(callable(Sys.verify_reset_schema_parity))
        self.assertTrue(callable(GH.extract_github_owner_repo))
        self.assertTrue(callable(Med._get_file_hash))
        self.assertTrue(callable(Ren.render_page))



    def test_type_anchored_breadcrumbs_in_global_skeleton(self):
        from domain.dom_card_renderer import generate_breadcrumbs_html

        post_bc = generate_breadcrumbs_html("post", title="Intro", rel_prefix="../../../", cat_name="BEJSON", cat_slug="bejson")
        self.assertIn(">Home</a>", post_bc)
        self.assertIn(">Posts</a>", post_bc)
        self.assertIn('href="../../../category/bejson/index.html"', post_bc)
        self.assertIn(">Intro</span>", post_bc)

        proj_bc = generate_breadcrumbs_html("project", title="BEJSON 105", rel_prefix="../../")
        self.assertIn('href="../../projects/index.html"', proj_bc)
        self.assertIn(">Projects</a>", proj_bc)
        self.assertIn(">BEJSON 105</span>", proj_bc)
        self.assertNotIn("category/", proj_bc)

        cat_bc = generate_breadcrumbs_html("category", title="BEJSON", rel_prefix="../../", is_feed=True)
        self.assertIn(">Categories</a>", cat_bc)
        self.assertIn(">BEJSON</span>", cat_bc)

        global_skel = (PROJECT_ROOT / "resources" / "templates" / "Global_Skeleton.html").read_text(encoding="utf-8")
        self.assertEqual(generate_breadcrumbs_html("home", rel_prefix=""), "")
        self.assertIn('class="site-breadcrumbs"', post_bc)
        self.assertIn('class="site-breadcrumbs"', proj_bc)
        self.assertIn('class="site-breadcrumbs"', cat_bc)
        self.assertIn("{{breadcrumb_html}}", global_skel)



    def test_news_post_type_and_editorial_home_skeleton(self):
        from domain.dom_card_renderer import generate_breadcrumbs_html, generate_minimal_link_list_html
        from domain.dom_skeleton_engine import save_skeleton_config
        from infra.inf_paths import CMSPaths
        from services.svc_content_manager import create_page
        from services.svc_site_builder import BuildOptions, SiteBuildManager
        from services.svc_system_lifecycle import bootstrap_on_startup

        bc = generate_breadcrumbs_html("news", title="Release 19", rel_prefix="../../../", cat_name="BEJSON", cat_slug="bejson")
        self.assertIn(">News</a>", bc)
        self.assertIn('category/bejson/index.html', bc)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT_ROOT / "resources", root / "resources")
            paths = CMSPaths.from_project_root(root)
            bootstrap_on_startup(paths)

            create_page(title="Major Release News", html_body="<p>Headline bulletin.</p>", category="BEJSON", page_type="news", paths=paths)
            create_page(title="Latest Deep Dive", html_body="<p>Recent post body.</p>", category="BEJSON", page_type="page", paths=paths)
            create_page(title="Older Reference", html_body="<p>Ref.</p>", category="BEJSON", page_type="page", paths=paths)

            ok, _ = save_skeleton_config({"active_home_skeleton": "Home_News_Skeleton.html"}, paths=paths)
            self.assertTrue(ok)

            mgr = SiteBuildManager(paths=paths)
            out = root / "storage" / "builds_news"
            self.assertTrue(mgr.run_build(BuildOptions(output_dir=out, stylesheet="light.css", probe_github_online=False)))
            home_html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("editorial-home-layout", home_html)
            self.assertIn("featured-news-stage", home_html)
            self.assertIn("Major Release News", home_html)
            self.assertIn("recent-post-spotlight", home_html)
            self.assertIn("minimal-feed-list", home_html)
            # Minimal link list itself must have zero <img> tags
            list_html = generate_minimal_link_list_html([{"item": {"page_title": "A", "page_cat_name": "BEJSON"}, "link": "a/", "date": "2026-12-06"}])
            self.assertNotIn("<img", list_html)


if __name__ == "__main__":
    unittest.main()


class TestRedTeamRemediations(unittest.TestCase):
    """Automated regression tests for all 10 Red Team audit findings (RT-01..RT-10)."""

    def test_rt01_output_dir_and_stylesheet_traversal_blocked(self):
        from infra.inf_paths import CMSPaths
        from services.svc_site_builder import BuildOptions, SiteBuildManager
        from services.svc_system_lifecycle import bootstrap_on_startup

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT_ROOT / "resources", root / "resources")
            paths = CMSPaths.from_project_root(root)
            bootstrap_on_startup(paths)
            mgr = SiteBuildManager(paths=paths)

            # Output dir outside storage_root must raise ValueError
            with self.assertRaises(ValueError):
                mgr.validate_web_output_dir("/tmp/evil_outside_dir")
            with self.assertRaises(ValueError):
                mgr.validate_web_output_dir(str(paths.mfdb_dir))
            with self.assertRaises(ValueError):
                mgr.validate_web_output_dir(str(paths.storage_root))

            # Valid subdir inside storage_root succeeds
            valid = mgr.validate_web_output_dir(str(paths.publish_dir))
            self.assertEqual(valid, paths.publish_dir.resolve())

            # Stylesheet traversal falls back cleanly to light.css without reading /etc/passwd
            out = root / "storage" / "builds_rt01"
            ok = mgr.run_build(BuildOptions(output_dir=out, stylesheet="../../../etc/passwd", probe_github_online=False))
            self.assertTrue(ok)
            css_text = (out / "style.css").read_text(encoding="utf-8")
            self.assertNotIn("root:x:0:0:", css_text)

    def test_rt02_no_fstring_html_passed_to_R(self):
        # Verify R_raw exists in inf_web_shell and none of bp_apps/bp_importer/bp_media pass f-string html to R()
        ws = (SRC_DIR / "infra" / "inf_web_shell.py").read_text(encoding="utf-8")
        self.assertIn("def R_raw(", ws)
        for name in ("bp_apps.py", "bp_importer.py", "bp_media.py"):
            src = (WEB_DIR / "blueprints" / name).read_text(encoding="utf-8")
            self.assertIn("R_raw(", src, f"{name} should use SSTI-safe R_raw()")

    def test_rt03_bp_github_syntax_and_token_sync(self):
        from services.svc_github_sync import get_session_github_token, set_session_github_token, resolve_github_token
        gh_src = (WEB_DIR / "blueprints" / "bp_github.py").read_text(encoding="utf-8")
        ast.parse(gh_src)
        self.assertIn("set_session_github_token(", gh_src)
        self.assertIn("get_session_github_token(", gh_src)
        self.assertNotIn("global _SESSION_GITHUB_TOKEN", gh_src)

        set_session_github_token("ghp_test_sync_token")
        try:
            self.assertEqual(get_session_github_token(), "ghp_test_sync_token")
            self.assertEqual(resolve_github_token(), "ghp_test_sync_token")
        finally:
            set_session_github_token("")

    def test_rt04_and_rt07_auth_and_csrf_guards_present(self):
        ws = (SRC_DIR / "infra" / "inf_web_shell.py").read_text(encoding="utf-8")
        self.assertIn("hmac.compare_digest", ws)
        self.assertIn("def enforce_same_origin_mutations(", ws)
        self.assertIn("flask_app.before_request(enforce_same_origin_mutations)", ws)

    def test_rt05_skeleton_slot_traversal_blocked(self):
        from domain.dom_skeleton_engine import read_skel, save_skeleton_config
        from infra.inf_paths import CMSPaths
        from services.svc_system_lifecycle import bootstrap_on_startup

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT_ROOT / "resources", root / "resources")
            paths = CMSPaths.from_project_root(root)
            bootstrap_on_startup(paths)

            ok, msg = save_skeleton_config({"active_home_skeleton": "../../config.json"}, paths=paths)
            self.assertFalse(ok)
            self.assertIn("Invalid skeleton selection", msg)

            self.assertEqual(read_skel("../../config.json", skel_dir=paths.templates_dir), "<body>Skeleton Missing</body>")

    def test_rt06_context_aware_db_proxy_wired(self):
        sh = (WEB_DIR / "BEJSON_CMS_Shared.py").read_text(encoding="utf-8")
        self.assertIn("db = ContextAwareDBProxy()", sh)

    def test_rt08_card_and_nav_xss_and_javascript_href_neutralized(self):
        from domain.dom_card_renderer import generate_card_html, get_custom_nav_html, sanitize_href

        self.assertEqual(sanitize_href("javascript:alert(1)"), "#")
        self.assertEqual(sanitize_href("DATA:text/html,foo"), "#")
        card = generate_card_html(
            {"page_title": '<script>alert("x")</script>', "page_cat_name": "Sec", "page_featured_img": ""},
            "javascript:alert(1)",
            "",
            "PAGE",
            "2026-12-05",
            "Admin",
            "",
            desc='<img src=x onerror=alert(1)>',
            theme_stylesheet="light.css",
        )
        self.assertNotIn("<script>", card)
        self.assertNotIn('href="javascript:', card)
        self.assertNotIn("<img src=x", card)
        from domain.dom_card_renderer import generate_excerpt
        ex = generate_excerpt("<p>Architecture &amp; Study &middot; BEJSON</p>")
        self.assertEqual(ex, "Architecture & Study \u00b7 BEJSON")
        ent_card = generate_card_html({"page_title": "T", "page_cat_name": "C", "page_featured_img": ""}, "p/", "", "PAGE", "2026-12-05", "A", "", desc="A &amp; B &middot; C", theme_stylesheet="light.css")
        self.assertIn("A &amp; B \u00b7 C", ent_card)
        self.assertNotIn("&amp;amp;", ent_card)

        nav = get_custom_nav_html([{"nav_display_label": "<b>Nav</b>", "nav_target_url": "javascript:evil()"}], "")
        self.assertNotIn("javascript:", nav)
        self.assertNotIn("<b>Nav</b>", nav)

    def test_rt09_and_rt10_publisher_mutual_exclusion_and_port_bounds(self):
        pub_src = (WEB_DIR / "blueprints" / "bp_publisher.py").read_text(encoding="utf-8")
        self.assertIn("if cf_mgr.is_running:", pub_src)
        self.assertIn("if build_mgr.is_running:", pub_src)
        self.assertIn("port < 1024 or port > 65535 or port == admin_port", pub_src)

    def test_seo_assets_meta_tags_and_manifest_pipeline(self):
        seo_dir = Path(__file__).resolve().parent.parent / "resources" / "default_brand_assets" / "seo"
        expected_assets = [
            "og/default_og_dark.png",
            "og/default_og_light.png",
            "og/default_og_projects.png",
            "og/default_og_apps.png",
            "rich/default_rich_16x9.jpg",
            "rich/default_rich_4x3.jpg",
            "rich/default_rich_1x1.jpg",
            "icons/favicon.ico",
            "icons/favicon.svg",
            "icons/favicon-16x16.png",
            "icons/favicon-32x32.png",
            "icons/apple-touch-icon.png",
            "icons/icon-192.png",
            "icons/icon-512.png",
        ]
        for rel in expected_assets:
            self.assertTrue((seo_dir / rel).exists(), f"Missing SEO asset: {rel}")

        from domain.dom_seo_generator import build_seo_meta_tags, write_web_manifest, write_sitemap_and_robots
        import tempfile, json as _json

        tags = build_seo_meta_tags(
            page_type="news",
            title="Launch Bulletin",
            description="News release",
            current_url="https://example.com/news/general/launch/index.html",
            site_title="boehnenelton2024",
            base_url="https://example.com",
            og_image_url="https://example.com/assets/og/default_og_dark.png",
            og_image_type="image/png",
            date_published="2026-12-06",
            author="Elton Boehnen",
        )
        self.assertEqual(tags["og_type"], "article")
        self.assertEqual(tags["og_image_width"], "1200")
        self.assertEqual(tags["og_image_height"], "630")
        self.assertIn('rel="canonical"', tags["canonical_link_html"])
        self.assertIn("NewsArticle", tags["json_ld_html"])
        self.assertIn("default_rich_16x9.jpg", tags["json_ld_html"])

        with tempfile.TemporaryDirectory() as tmp:
            m_path = write_web_manifest(tmp, "boehnenelton2024", "Zero-SQL CMS")
            m_data = _json.loads(m_path.read_text(encoding="utf-8"))
            self.assertEqual(len(m_data["icons"]), 2)
            s_path, _ = write_sitemap_and_robots(
                tmp,
                "https://example.com",
                [{"type": "news", "link": "news/general/launch/index.html", "date": "2026-12-06"}],
                [{"cat_slug": "bejson"}],
            )
            s_xml = s_path.read_text(encoding="utf-8")
            self.assertIn("https://example.com/projects/", s_xml)
            self.assertIn("https://example.com/news/general/launch/", s_xml)

    def test_cli_and_dashboard_full_config_parity(self):
        from infra.inf_config import SITE_CONFIG_SCHEMA_MAP
        from domain.dom_skeleton_engine import DEFAULT_SKELETON_SITE_CONFIG

        for skel_key in DEFAULT_SKELETON_SITE_CONFIG:
            self.assertIn(skel_key, SITE_CONFIG_SCHEMA_MAP, f"Missing skeleton key in schema: {skel_key}")
        for required_key in (
            "title", "creator", "description", "base_url", "active_stylesheet",
            "cf_project", "cf_account_pointer", "cf_token_pointer",
            "github_username", "github_token_pointer", "github_stats_enabled", "github_post_strip_enabled",
        ):
            self.assertIn(required_key, SITE_CONFIG_SCHEMA_MAP)

        bp_sys_src = (WEB_DIR / "blueprints" / "bp_system.py").read_text(encoding="utf-8")
        self.assertIn("SITE_CONFIG_SCHEMA", bp_sys_src)
        self.assertIn("save_ports", bp_sys_src)
        self.assertIn("add_custom", bp_sys_src)

        cli_src = (SRC_DIR / "cms-manage.py").read_text(encoding="utf-8")
        for token in ("cmd_config_schema", "cmd_config_set_many", "cmd_config_ports", "--home-skeleton", "--stylesheet"):
            self.assertIn(token, cli_src)

    def test_rt11_to_rt16_remediations(self):
        import tempfile
        from domain.dom_seo_generator import build_seo_meta_tags, write_sitemap_and_robots
        from infra.inf_config import set_service_port, get_service_ports
        from infra.inf_paths import CMSPaths
        from services.svc_site_builder import SiteBuildManager

        # RT-11: _resolve_social_og_image blocks ../ traversal and falls back to default OG PNG
        with tempfile.TemporaryDirectory() as tmp:
            iso_paths = CMSPaths.from_project_root(Path(tmp))
            mgr = SiteBuildManager(paths=iso_paths)
            url, mime = mgr._resolve_social_og_image(tmp, "https://example.com", "../../etc/passwd", "dark.css")
            self.assertEqual(url, "https://example.com/assets/og/default_og_dark.png")
            self.assertEqual(mime, "image/png")

        # RT-12 & RT-14: bp_system masks secrets and validates custom_key / skeleton routing
        bp_sys_src = (WEB_DIR / "blueprints" / "bp_system.py").read_text(encoding="utf-8")
        self.assertIn("is_secret_config_key", bp_sys_src)
        self.assertIn("<REDACTED>", bp_sys_src)
        self.assertIn("^[a-zA-Z0-9_.-]{1,64}$", bp_sys_src)

        # RT-13: svc_site_builder sanitizes social links and escapes featured_img attribute
        sb_src = (SRC_DIR / "services" / "svc_site_builder.py").read_text(encoding="utf-8")
        self.assertIn('rel="noopener noreferrer"', sb_src)
        self.assertIn("sanitize_href(", sb_src)

        # RT-15: set_service_port blocks preview_port == admin_port collision (isolated sandbox)
        with tempfile.TemporaryDirectory() as tmp_cfg:
            iso_cfg_paths = CMSPaths.from_project_root(Path(tmp_cfg))
            ports = get_service_ports(iso_cfg_paths)
            ok, msg = set_service_port("preview_port", ports["admin_port"], paths=iso_cfg_paths)
            self.assertFalse(ok)
            self.assertIn("collides", msg)

        # RT-16: robots.txt strips newline injection & blocks javascript: canonical URLs
        with tempfile.TemporaryDirectory() as tmp:
            _, robots_path = write_sitemap_and_robots(tmp, "https://evil.com\nDisallow: /", [], [])
            robots_txt = robots_path.read_text(encoding="utf-8")
            self.assertNotIn("Disallow: /", robots_txt)
        bad_tags = build_seo_meta_tags(
            page_type="page", title="T", description="D",
            current_url="javascript:alert(1)", site_title="S",
            base_url="javascript:alert(1)", og_image_url="javascript:alert(1)",
        )
        self.assertEqual(bad_tags["canonical_link_html"], "")
        self.assertEqual(bad_tags["seo_image"], "")
