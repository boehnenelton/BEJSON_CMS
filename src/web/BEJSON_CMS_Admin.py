# Domains: [global, python, data_bejson, branding, libraries_104]
# Technical Note: Unified primary Flask admin shell hosting Dashboard, Publisher (/publish), Content, Media, GitHub, FileBrowser, and System blueprints.
"""
Library:         BEJSON_CMS_Admin
Family:          BEJSON_CMS
Description:     Unified primary Flask application factory (`create_app`) and
                 server runner for BEJSON_CMS. Hosts the entire CMS dashboard
                 including the merged Static Site Publisher UI at `/publish/*`
                 under one process, one port (5001), and one HTTP Basic Auth
                 guard.
Version:         19.00
Library_Version: 62
Date:            2026-12-05
RELATIONAL_ID:   120eced3-b0e6-431d-a99f-a2c48d90fd94
"""

from __future__ import annotations

import atexit
import logging
import os
import sys
from pathlib import Path
from typing import Optional

VERSION = 1900

_WEB_DIR = Path(__file__).resolve().parent
_SRC_DIR = _WEB_DIR.parent
_LIB_DIR = _SRC_DIR / "lib"
for _p in (str(_SRC_DIR), str(_LIB_DIR), str(_WEB_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from flask import Flask, send_file  # noqa: E402

from infra.inf_config import get_admin_port, get_preview_port  # noqa: E402
from infra.inf_db_context import get_db  # noqa: E402
from infra.inf_paths import CMSPaths, get_default_paths  # noqa: E402
from infra.inf_web_shell import (  # noqa: E402
    R,
    _USING_DEFAULT_PASSWORD,
    init_cms_logging,
    register_auth_guard,
    warn_about_legacy_files,
)
from services.svc_cloudflare_deploy import CloudflareDeployManager  # noqa: E402
from services.svc_preview_server import PreviewServerManager  # noqa: E402
from services.svc_site_builder import SiteBuildManager  # noqa: E402
from services.svc_system_lifecycle import bootstrap_on_startup  # noqa: E402


def create_app(paths: Optional[CMSPaths] = None, start_workers: bool = True) -> Flask:
    """
    Create and configure the unified BEJSON_CMS Admin + Publisher Flask app.

    Parameters:
        paths: Optional `CMSPaths` root (pass an isolated `tmp_path` in tests).
        start_workers: Whether to initialize background runtime services/logging.
    """
    resolved_paths = paths or get_default_paths()
    resolved_paths.ensure_runtime_dirs()

    if start_workers:
        init_cms_logging(resolved_paths)

    # Explicit startup bootstrap (never triggered on bare module import)
    bootstrap_on_startup(resolved_paths)

    db = get_db(resolved_paths)
    build_mgr = SiteBuildManager(paths=resolved_paths)
    preview_mgr = PreviewServerManager(
        default_directory=resolved_paths.publish_dir,
        default_port=get_preview_port(resolved_paths),
        log_fn=build_mgr.log,
    )
    cf_mgr = CloudflareDeployManager(
        paths=resolved_paths,
        log_fn=build_mgr.log,
        clear_log_fn=build_mgr.clear_log,
    )

    flask_app = Flask(__name__)
    flask_app.config["SECRET_KEY"] = os.environ.get("CMS_SECRET_KEY") or os.urandom(24).hex()
    flask_app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
    flask_app.extensions["cms"] = {
        "paths": resolved_paths,
        "db": db,
        "build_mgr": build_mgr,
        "preview_mgr": preview_mgr,
        "cf_mgr": cf_mgr,
    }

    # Register Tier 5 modular blueprints
    from web.blueprints.bp_dashboard import dashboard_cube
    from web.blueprints.bp_publisher import publisher_cube
    from web.blueprints.bp_system import system_cube

    flask_app.register_blueprint(system_cube)
    flask_app.register_blueprint(dashboard_cube)
    flask_app.register_blueprint(publisher_cube)

    # Register Content / Media / GitHub / FileBrowser blueprints (modularized in Phase 5)
    try:
        from web.blueprints.bp_pages import pages_cube
        from web.blueprints.bp_apps import apps_cube
        from web.blueprints.bp_importer import importer_cube
        from web.blueprints.bp_bks_jobs import bks_jobs_cube
        flask_app.register_blueprint(pages_cube)
        flask_app.register_blueprint(apps_cube)
        flask_app.register_blueprint(importer_cube)
        flask_app.register_blueprint(bks_jobs_cube)
    except ImportError:
        from BEJSON_CMS_Content import content_cube
        flask_app.register_blueprint(content_cube)

    try:
        from web.blueprints.bp_media import media_cube
        flask_app.register_blueprint(media_cube)
    except ImportError:
        from BEJSON_CMS_Media import media_cube
        flask_app.register_blueprint(media_cube)

    try:
        from web.blueprints.bp_github import github_cube
        flask_app.register_blueprint(github_cube)
    except ImportError:
        from BEJSON_CMS_GitHub import github_cube
        flask_app.register_blueprint(github_cube)

    try:
        from web.blueprints.bp_filebrowser import filebrowser_cube
        flask_app.register_blueprint(filebrowser_cube)
    except ImportError:
        from BEJSON_CMS_FileBrowser import filebrowser_cube
        flask_app.register_blueprint(filebrowser_cube)

    # Single unified HTTP Basic Auth guard covering Admin + Publisher (/publish/*)
    register_auth_guard(flask_app)


    @flask_app.route("/favicon.ico")
    def favicon():
        icon_path = resolved_paths.brand_assets_dir / "bejson_brand_3_icon.jpeg"
        if icon_path.exists():
            return send_file(str(icon_path), mimetype="image/jpeg")
        return ("", 204)

    @flask_app.errorhandler(404)
    def not_found(_e):
        html = (
            '<div class="empty-state"><h1 style="font-size:4rem;color:var(--accent);">404</h1>'
            '<h3>Page not found</h3><p>The page you\'re looking for doesn\'t exist.</p>'
            '<br><a href="/" class="btn btn-primary">Go Home</a></div>'
        )
        return R(html, breadcrumbs=[{"label": "404", "href": None}], active_section=""), 404

    atexit.register(preview_mgr.stop)
    return flask_app



_DEFAULT_APP = None


def __getattr__(name: str):
    """Backward-compatibility lazy `app` attribute for tests/WSGI servers."""
    global _DEFAULT_APP
    if name == "app":
        if _DEFAULT_APP is None:
            _DEFAULT_APP = create_app(start_workers=False)
        return _DEFAULT_APP
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    _paths = get_default_paths()
    _admin_port = get_admin_port(_paths)
    warn_about_legacy_files(_paths)
    app = create_app(paths=_paths, start_workers=True)
    logging.info(
        """
    ============================================
    BEJSON Web Manager (Unified Admin + Publish)
    ============================================
    Data Directory:    %s
    Assets Directory:  %s
    Publish Directory: %s

    Admin Dashboard:   http://localhost:%s/
    Publisher UI:      http://localhost:%s/publish
    Press CTRL+C to stop
    ============================================
    """,
        _paths.mfdb_dir,
        _paths.assets_dir,
        _paths.publish_dir,
        _admin_port,
        _admin_port,
    )
    if _USING_DEFAULT_PASSWORD:
        logging.warning(
            '!! WARNING: CMS_PASSWORD is not set — running with default password ("changeme").'
        )
    bind_host = os.environ.get("CMS_HOST", "127.0.0.1")
    if _USING_DEFAULT_PASSWORD and bind_host != "127.0.0.1":
        logging.warning("Refusing non-loopback bind with default password; forcing 127.0.0.1.")
        bind_host = "127.0.0.1"
    app.run(
        host=bind_host,
        port=_admin_port,
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        threaded=True,
        use_reloader=False,
    )
