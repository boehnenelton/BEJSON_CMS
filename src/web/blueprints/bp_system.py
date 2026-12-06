"""
Tier 5 Web Blueprint: System Config, Exports, and Sole Authoritative Factory Reset.

Delegates all schema, migration, export, and reset logic to Tier 4
`src/services/svc_system_lifecycle.py`.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, request, send_file

from infra.inf_config import get_site_config_map, set_site_config_value
from infra.inf_web_shell import R, get_breadcrumbs, get_cms_ctx
from services.svc_system_lifecycle import (
    ResetBlockedError,
    execute_factory_reset,
    export_assets_zip,
    export_db_snapshot,
)

system_cube = Blueprint("system", __name__)




@system_cube.route("/site", methods=["GET", "POST"])
def site_config():
    ctx = get_cms_ctx()
    db = ctx["db"]

    if request.method == "POST":
        configs = {
            "site_name": request.form.get("site_title", ""),
            "title": request.form.get("site_title", ""),
            "creator": request.form.get("site_creator", ""),
            "description": request.form.get("site_desc", ""),
            "base_url": request.form.get("base_url", ""),
        }
        for k, v in configs.items():
            set_site_config_value(db, k, v)
        flash("Configuration saved!", "success")
        return redirect("/site")

    configs = get_site_config_map(db)
    html = '''
    <div class="page-header"><h1>Site Configuration</h1><p>Configure your website settings</p></div>
    <form method="POST" class="card">
        <div class="form-group"><label class="form-label">Site Title</label><input type="text" name="site_title" class="form-control" value="{{ configs.get('title', '') }}"></div>
        <div class="form-group"><label class="form-label">Author / Creator</label><input type="text" name="site_creator" class="form-control" value="{{ configs.get('creator', '') }}"></div>
        <div class="form-group"><label class="form-label">Description</label><textarea name="site_desc" class="form-control">{{ configs.get('description', '') }}</textarea></div>
        <div class="form-group"><label class="form-label">Base URL</label><input type="text" name="base_url" class="form-control" value="{{ configs.get('base_url', '') }}" placeholder="https://yoursite.com"></div>
        <button type="submit" class="btn btn-primary">Save Configuration</button>
    </form>'''
    return R(html, configs=configs, breadcrumbs=get_breadcrumbs(request.path), active_section="site")


@system_cube.route("/export/db")
def export_db():
    ctx = get_cms_ctx()
    snap = export_db_snapshot(paths=ctx["paths"])
    if snap and snap.exists():
        return send_file(str(snap), as_attachment=True, download_name="site_master.json")
    return "Database not found", 404


@system_cube.route("/export/assets")
def export_assets():
    ctx = get_cms_ctx()
    zip_path = export_assets_zip(paths=ctx["paths"])
    return send_file(str(zip_path), as_attachment=True, download_name="assets_export.zip")


@system_cube.route("/reset", methods=["GET"])
def factory_reset():
    html = '''
    <div class="page-header"><h1 style="color:var(--accent);">⚠️ Factory Reset</h1>
    <p>Permanently wipe all CMS data and return the system to a fresh state.</p></div>
    <div class="card" style="max-width:560px;">
      <div class="card-header"><span class="card-title" style="color:#f87171;">This action cannot be undone</span></div>
      <p style="color:var(--text-secondary);line-height:1.9;margin-bottom:20px;">
        This will permanently delete:<br>
        &bull; All pages, articles &amp; categories<br>
        &bull; All images / assets<br>
        &bull; All standalone apps<br>
        &bull; The published static website<br>
        &bull; All ZIP exports
      </p>
      <form method="POST" action="/reset/confirm"
            onsubmit="return confirm('Are you absolutely sure? ALL CMS data will be permanently lost.');">
        <div style="margin-bottom:14px;">
          <label style="color:var(--text-secondary);font-size:.9rem;">Type <strong style="color:var(--accent);">RESET</strong> to confirm:</label><br>
          <input type="text" name="confirm_word" class="form-control" placeholder="RESET" style="margin-top:6px;max-width:200px;" required>
        </div>
        <button class="btn btn-danger">🗑 Wipe Everything</button>
        <a href="/" class="btn btn-secondary" style="margin-left:10px;">Cancel</a>
      </form>
    </div>'''
    return R(html, breadcrumbs=get_breadcrumbs(request.path), active_section="reset")


@system_cube.route("/reset/confirm", methods=["POST"])
def factory_reset_confirm():
    confirm_word = request.form.get("confirm_word", "").strip()
    if confirm_word != "RESET":
        flash("Reset cancelled — you must type RESET to confirm.", "error")
        return redirect("/reset")

    ctx = get_cms_ctx()
    build_mgr = ctx.get("build_mgr")
    cf_mgr = ctx.get("cf_mgr")
    preview_mgr = ctx.get("preview_mgr")

    def _is_busy() -> bool:
        return bool(
            (build_mgr is not None and build_mgr.is_running)
            or (cf_mgr is not None and cf_mgr.is_running)
        )

    def _stop_preview() -> None:
        if preview_mgr is not None:
            preview_mgr.stop()

    try:
        res = execute_factory_reset(
            paths=ctx["paths"],
            is_busy_fn=_is_busy,
            stop_preview_fn=_stop_preview,
        )
    except ResetBlockedError as exc:
        flash(str(exc), "error")
        return str(exc), 409

    if res.errors:
        flash("Reset completed with errors: " + "; ".join(res.errors), "error")
    else:
        flash("✅ System reset complete. All data has been wiped and a fresh database created.", "success")
    return redirect("/")
