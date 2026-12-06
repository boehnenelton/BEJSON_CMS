"""
Name:           test_cms_manage_feature_controls.py
Description:    Unit and regression test suite for feature controls in src/cms-manage.py:
                project info, project delete, page info, app update, app info,
                navlink update, navlink info, config get, category info, author info.
                All tests run against an isolated throw-away MFDB in tmp_path.
Version:        1.0
Date:           2026-11-25
Author:         Elton Boehnen
RELATIONAL_ID:  9d410e7a-9fea-4f72-b9a9-dda303d1d4f4
"""
import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path
import pytest

PROJECT_SRC = os.path.join(os.path.dirname(__file__), "..", "src")
sys.path.insert(0, os.path.join(PROJECT_SRC, "lib"))

import lib_bejson_Core_mfdb_core as mfdb_core


PAGE_FIELDS = [
    "page_uuid", "page_title", "page_slug", "page_cat_name", "page_type",
    "page_created_at", "page_external_url", "page_author_name", "page_featured_img",
    "page_template_key", "page_featured_video_url", "page_topical_links", "page_featured_diagram",
]


@pytest.fixture()
def cms_env(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("cms_manage_feat_test", os.path.join(PROJECT_SRC, "cms-manage.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    site_master = tmp_path / "storage" / "mfdb" / "site_master"
    mfdb_core.mfdb_core_create_database(
        root_dir=str(site_master),
        db_name="test_site_master",
        entities=[
            {
                "name": "PageRecord",
                "primary_key": "page_uuid",
                "fields": [{"name": n, "type": "string"} for n in PAGE_FIELDS]
            },
            {
                "name": "Category",
                "primary_key": "cat_slug",
                "fields": [{"name": "cat_name", "type": "string"}, {"name": "cat_slug", "type": "string"}]
            },
            {
                "name": "AuthorProfile",
                "primary_key": "author_display_name",
                "fields": [{"name": n, "type": "string"} for n in ("author_display_name", "author_bio", "author_avatar_url")]
            },
            {
                "name": "StandaloneApp",
                "primary_key": "app_uuid",
                "fields": [{"name": n, "type": "string"} for n in ("app_uuid", "app_name", "app_slug", "app_description", "app_entry_file", "app_featured_img")]
            },
            {
                "name": "NavLink",
                "primary_key": "nav_display_label",
                "fields": [{"name": "nav_display_label", "type": "string"}, {"name": "nav_target_url", "type": "string"}]
            },
            {
                "name": "SiteConfig",
                "primary_key": "sys_key",
                "fields": [{"name": "sys_key", "type": "string"}, {"name": "sys_value", "type": "string"}]
            },
        ]
    )

    manifest_path = str(site_master / "104a.mfdb.bejson")
    pages_db_dir = tmp_path / "storage" / "mfdb" / "pages_db"
    pages_db_dir.mkdir(parents=True, exist_ok=True)
    apps_dir = tmp_path / "storage" / "mfdb" / "standalone_apps"
    apps_dir.mkdir(parents=True, exist_ok=True)
    builds_dir = tmp_path / "storage" / "builds"
    builds_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(module, "get_live_manifest_path", lambda: manifest_path)
    monkeypatch.setattr(module, "get_pages_db_dir", lambda: str(pages_db_dir))
    monkeypatch.setattr(module, "_project_pages_db_dir", lambda: pages_db_dir)
    monkeypatch.setattr(module, "get_live_apps_dir", lambda: str(apps_dir))
    monkeypatch.setattr(module, "get_live_storage_root", lambda: str(tmp_path / "storage"))

    module.TEST_PAGES_DIR = str(pages_db_dir)
    module.TEST_APPS_DIR = str(apps_dir)
    module.TEST_STORAGE = tmp_path / "storage"

    return module


def _write_content_doc(pages_dir, page_uuid, title="Test Title", body="<p>Test Body</p>", meta_links=""):
    doc = {
        "Format": "BEJSON",
        "Format_Version": "104db",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content", "ProjectMeta"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_title", "type": "string"},
            {"name": "html_body", "type": "string"},
            {"name": "markdown_body", "type": "string"},
            {"name": "source_code", "type": "string"},
            {"name": "project_github_url", "type": "string"},
            {"name": "project_gemini_notepad_url", "type": "string"},
            {"name": "project_youtube_links", "type": "string"},
            {"name": "project_asset_links", "type": "string"},
            {"name": "project_featured_links", "type": "string"},
        ],
        "Values": [
            ["PageMeta", title, None, None, None, None, None, None, None, None],
            ["Content", None, body, "", "", None, None, None, None, None],
            ["ProjectMeta", None, None, None, None, "https://github.com/test/repo", "", "", "", meta_links],
        ]
    }
    target = os.path.join(pages_dir, f"{page_uuid}.json")
    with open(target, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)


class TestPageInfo:
    def test_page_info_found_by_uuid(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("PageRecord", {
            "page_uuid": "p-100",
            "page_title": "Sample Article",
            "page_slug": "sample-article",
            "page_cat_name": "Tutorials",
            "page_type": "article",
            "page_created_at": "2026-11-25",
            "page_author_name": "Elton",
            "page_featured_img": "hero.webp",
            "page_featured_video_url": "https://youtube.com/watch?v=123",
            "page_featured_diagram": "",
        })
        _write_content_doc(cms_env.TEST_PAGES_DIR, "p-100", title="Sample Article", body="<h1>Heading</h1>\n<p>Body</p>")

        cms_env.cmd_page_info(argparse.Namespace(uuid="p-100"))
        out = capsys.readouterr().out
        assert "UUID:             p-100" in out
        assert "Title:            Sample Article" in out
        assert "Slug:             sample-article" in out
        assert "Type:             article" in out
        assert "Content Size:     28 chars (2 lines)" in out

    def test_page_info_found_by_slug(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("PageRecord", {
            "page_uuid": "p-101",
            "page_title": "Slug Search",
            "page_slug": "slug-search-test",
            "page_cat_name": "Tutorials",
            "page_type": "blog",
            "page_created_at": "2026-11-25",
            "page_author_name": "Elton",
            "page_featured_img": "",
            "page_featured_video_url": "",
            "page_featured_diagram": "",
        })
        _write_content_doc(cms_env.TEST_PAGES_DIR, "p-101", title="Slug Search", body="Short body")

        cms_env.cmd_page_info(argparse.Namespace(uuid="slug-search-test"))
        out = capsys.readouterr().out
        assert "UUID:             p-101" in out
        assert "Title:            Slug Search" in out

    def test_page_info_not_found(self, cms_env, capsys):
        cms_env.cmd_page_info(argparse.Namespace(uuid="non-existent-page"))
        out = capsys.readouterr().out
        assert "[!] Page not found: non-existent-page" in out


class TestProjectControls:
    def test_project_info_and_delete(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("PageRecord", {
            "page_uuid": "proj-uuid-999",
            "page_title": "Shadow Link Odyssey",
            "page_slug": "shadow-link-odyssey",
            "page_cat_name": "Projects",
            "page_type": "project",
            "page_created_at": "2026-11-25",
            "page_author_name": "Elton Boehnen",
            "page_featured_img": "project.jpg",
            "page_featured_video_url": "https://youtube.com/watch?v=xyz",
            "page_featured_diagram": "",
        })
        _write_content_doc(cms_env.TEST_PAGES_DIR, "proj-uuid-999", title="Shadow Link Odyssey", body="<p>Project documentation</p>", meta_links="Live Demo | https://example.com")

        # Test info
        cms_env.cmd_project_info(argparse.Namespace(uuid="proj-uuid-999"))
        out = capsys.readouterr().out
        assert "Shadow Link Odyssey" in out
        assert "GitHub URL:       https://github.com/test/repo" in out
        assert "Featured Links (1):" in out
        assert "Live Demo | https://example.com" in out

        # Test info by slug
        cms_env.cmd_project_info(argparse.Namespace(uuid="shadow-link-odyssey"))
        out2 = capsys.readouterr().out
        assert "Shadow Link Odyssey" in out2

        # Test delete
        cms_env.cmd_project_delete(argparse.Namespace(uuid="shadow-link-odyssey", publish=False))
        out_del = capsys.readouterr().out
        assert "[✓] Deleted project page 'Shadow Link Odyssey' (proj-uuid-999)" in out_del

        # Verify record and file are removed
        records = [r for r in db.get_records("PageRecord") if r.get("page_uuid") == "proj-uuid-999"]
        assert len(records) == 0
        content_path = os.path.join(cms_env.TEST_PAGES_DIR, "proj-uuid-999.json")
        assert not os.path.exists(content_path)


class TestAppControls:
    def test_app_info_and_update(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("StandaloneApp", {
            "app_uuid": "app-555",
            "app_name": "Demo Game",
            "app_slug": "demo-game",
            "app_description": "Initial description",
            "app_entry_file": "index.html",
            "app_featured_img": "initial.png",
        })

        # Test info by uuid
        cms_env.cmd_app_info(argparse.Namespace(uuid="app-555"))
        out = capsys.readouterr().out
        assert "Demo Game" in out
        assert "demo-game" in out
        assert "Initial description" in out

        # Test info by slug
        cms_env.cmd_app_info(argparse.Namespace(uuid="demo-game"))
        out_slug = capsys.readouterr().out
        assert "Demo Game" in out_slug

        # Test update with a dummy entry file
        entry_file = Path(cms_env.TEST_STORAGE) / "game.html"
        entry_file.write_text("<!DOCTYPE html><html><body>Test</body></html>", encoding="utf-8")

        cms_env.cmd_app_update(argparse.Namespace(
            uuid="app-555",
            name="Demo Game Remastered",
            desc="Updated high performance engine",
            image="remastered.png",
            entry=str(entry_file),
            publish=False
        ))
        out_upd = capsys.readouterr().out
        assert "[✓] App updated: app-555" in out_upd

        # Verify changes persisted
        rec = next(r for r in db.get_records("StandaloneApp") if r.get("app_uuid") == "app-555")
        assert rec.get("app_name") == "Demo Game Remastered"
        assert rec.get("app_description") == "Updated high performance engine"
        assert rec.get("app_featured_img") == "remastered.png"
        assert rec.get("app_entry_file") == "game.html"


class TestNavLinkControls:
    def test_nav_info_and_update(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("NavLink", {
            "nav_display_label": "Documentation",
            "nav_target_url": "/docs/"
        })

        # Test info
        cms_env.cmd_nav_info(argparse.Namespace(label="Documentation"))
        out = capsys.readouterr().out
        assert "Label:            Documentation" in out
        assert "Target URL:       /docs/" in out

        # Test update
        cms_env.cmd_nav_update(argparse.Namespace(
            label="Documentation",
            new_label="API Docs",
            url="/api/v1/docs/",
            publish=False
        ))
        out_upd = capsys.readouterr().out
        assert "[✓] Nav link updated: Documentation" in out_upd

        # Verify persistence
        rec = next((r for r in db.get_records("NavLink") if r.get("nav_display_label") == "API Docs"), None)
        assert rec is not None
        assert rec.get("nav_target_url") == "/api/v1/docs/"


class TestConfigGet:
    def test_config_get(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("SiteConfig", {
            "sys_key": "site_name",
            "sys_value": "BEJSON Central"
        })

        cms_env.cmd_config_get(argparse.Namespace(key="site_name"))
        out = capsys.readouterr().out
        assert "site_name: BEJSON Central" in out

        cms_env.cmd_config_get(argparse.Namespace(key="missing_key"))
        out_missing = capsys.readouterr().out
        assert "Config key not found: missing_key" in out_missing


class TestCategoryAndAuthorInfo:
    def test_category_info_and_author_info(self, cms_env, capsys):
        db = cms_env.get_db()
        db.add_record("Category", {"cat_name": "Tutorials", "cat_slug": "tutorials"})
        db.add_record("AuthorProfile", {
            "author_display_name": "Elton Boehnen",
            "author_bio": "Lead Architect",
            "author_avatar_url": "avatar.jpg"
        })
        db.add_record("PageRecord", {
            "page_uuid": "p-1",
            "page_title": "Lesson 1",
            "page_slug": "lesson-1",
            "page_cat_name": "Tutorials",
            "page_type": "article",
            "page_created_at": "2026-11-25",
            "page_author_name": "Elton Boehnen",
            "page_featured_img": "",
            "page_featured_video_url": "",
            "page_featured_diagram": "",
        })

        # Category info
        cms_env.cmd_category_info(argparse.Namespace(name="Tutorials"))
        out_cat = capsys.readouterr().out
        assert "Name:             Tutorials" in out_cat
        assert "Assigned Pages:   1" in out_cat
        assert "Lesson 1" in out_cat

        # Author info
        cms_env.cmd_author_info(argparse.Namespace(name="Elton Boehnen"))
        out_auth = capsys.readouterr().out
        assert "Name:             Elton Boehnen" in out_auth
        assert "Bio:              Lead Architect" in out_auth
        assert "Published Pages:  1" in out_auth
        assert "Lesson 1" in out_auth
