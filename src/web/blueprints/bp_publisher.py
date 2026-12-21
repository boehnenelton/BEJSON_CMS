# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 5 Web Blueprint: Unified Publisher UI (`/publish/*`).

Replaces the standalone `BEJSON_CMS_Publisher.py` Flask process by mounting
directly inside `BEJSON_CMS_Admin.py` under Admin's unified `R()` shell and
single HTTP Basic Auth guard. All business logic delegates to Tier 3 Domain
Engines and Tier 4 Services.
"""

from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, request

from domain.dom_skeleton_engine import (
    DEFAULT_SKELETON_SITE_CONFIG,
    SKELETON_DISPLAY_LABELS,
    SKELETON_SLOT_DEFINITIONS,
    get_skeleton_config,
    list_slot_skeleton_options,
    regenerate_defaults,
    save_skeleton_config,
)
from domain.dom_theme_engine import ensure_default_stylesheets, list_stylesheets
from infra.inf_config import get_admin_port, get_preview_port
from infra.inf_db_context import get_db
from infra.inf_paths import CMSPaths, get_default_paths
from infra.inf_web_shell import R, get_breadcrumbs, get_cms_ctx
from services.svc_cloudflare_deploy import CloudflareDeployManager, get_cloudflare_config
from services.svc_preview_server import PreviewServerManager
from services.svc_site_builder import SiteBuildManager

publisher_cube = Blueprint("publisher", __name__, url_prefix="/publish")


def _publisher_ctx() -> dict:
    """Resolve active CMS container via `get_cms_ctx()`, honoring legacy `BEJSON_CMS_Publisher` test monkeypatches."""
    import sys as _sys
    ext = dict(get_cms_ctx())
    pub_mod = _sys.modules.get("BEJSON_CMS_Publisher")
    if pub_mod is not None and hasattr(pub_mod, "_effective_paths") and hasattr(pub_mod, "db"):
        eff_paths = pub_mod._effective_paths()
        if str(eff_paths.manifest_path) != str(ext["paths"].manifest_path):
            ext["paths"] = eff_paths
            ext["db"] = pub_mod.db
    if "build_mgr" in ext:
        return ext
    paths = get_default_paths()
    build_mgr = SiteBuildManager(paths=paths)
    preview_mgr = PreviewServerManager(
        default_directory=paths.publish_dir,
        default_port=get_preview_port(paths),
        log_fn=build_mgr.log,
    )
    cf_mgr = CloudflareDeployManager(
        paths=paths,
        log_fn=build_mgr.log,
        clear_log_fn=build_mgr.clear_log,
    )
    return {
        "paths": paths,
        "db": get_db(paths),
        "build_mgr": build_mgr,
        "preview_mgr": preview_mgr,
        "cf_mgr": cf_mgr,
    }


@publisher_cube.route("", methods=["GET"])
@publisher_cube.route("/", methods=["GET"])
def publish_dashboard():
    ctx = _publisher_ctx()
    paths: CMSPaths = ctx["paths"]
    db = ctx["db"]
    build_mgr: SiteBuildManager = ctx["build_mgr"]
    preview_mgr: PreviewServerManager = ctx["preview_mgr"]
    cf_mgr: CloudflareDeployManager = ctx["cf_mgr"]

    ensure_default_stylesheets(paths.styles_dir)
    stylesheets = list_stylesheets(paths.styles_dir)
    skel_cfg = get_skeleton_config(skel_dir=paths.templates_dir, db=db, paths=paths)
    slot_options = {
        slot_key: [
            {"file": fname, "label": SKELETON_DISPLAY_LABELS.get(fname, fname)}
            for fname in list_slot_skeleton_options(slot_key, skel_dir=paths.templates_dir)
        ]
        for slot_key in SKELETON_SLOT_DEFINITIONS
    }
    cf_cfg = get_cloudflare_config(db, paths=paths)
    build_status = build_mgr.get_log_snapshot(deploy_running=cf_mgr.is_running)
    preview_status = preview_mgr.status()

    html = """
    <div class="page-header">
        <h1>Publish &amp; Static Site Builder</h1>
        <p>Build your static site, manage skeletons &amp; themes, preview locally, and deploy to Cloudflare Pages — all inside Admin.</p>
    </div>

    <div class="grid grid-2" style="margin-bottom:24px;">
        <div class="card">
            <div class="card-header"><span class="card-title">Static Site Build</span></div>
            <form method="POST" action="/publish/build">
                <div class="form-group">
                    <label class="form-label">Active Theme Stylesheet</label>
                    <select name="stylesheet" class="form-control">
                        {% for css in stylesheets %}
                        <option value="{{ css }}" {% if css == build_status.stylesheet %}selected{% endif %}>{{ css }}</option>
                        {% endfor %}
                    </select>
                </div>
                <div class="form-group">
                    <label class="form-label">Output Directory</label>
                    <input type="text" name="output_dir" class="form-control" value="{{ build_status.output_dir }}">
                </div>
                <div style="display:flex;gap:10px;flex-wrap:wrap;">
                    <button type="submit" class="btn btn-primary" {% if build_status.running %}disabled{% endif %}>&#128296; Build Static Site</button>
                    <button type="submit" formaction="/publish/regen" class="btn btn-secondary">&#9881; Regenerate Defaults</button>
                </div>
            </form>
            <p style="margin-top:14px;font-size:0.85rem;color:var(--text-secondary);">
                {% if build_status.built_exists %}&#9989; Published site detected{% else %}No published site yet — run a build above.{% endif %}
                {% if build_status.last_build_iso %}<br>Last build: <code>{{ build_status.last_build_iso }}</code>{% endif %}
            </p>
        </div>

        <div class="card">
            <div class="card-header"><span class="card-title">Local Preview &amp; Cloudflare Deploy</span></div>
            <div style="margin-bottom:18px;padding:12px;background:var(--bg-secondary);border-radius:6px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                    <div>
                        <strong>Local Preview Server</strong><br>
                        <span style="font-size:0.85rem;color:var(--text-secondary);">
                            {% if preview_status.running %}
                            &#9989; Running at <a href="{{ preview_status.url }}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">{{ preview_status.url }}</a>
                            {% else %}
                            Stopped (Port {{ preview_status.port }})
                            {% endif %}
                        </span>
                    </div>
                    <div>
                        {% if preview_status.running %}
                        <form method="POST" action="/publish/server/stop" style="display:inline;">
                            <button type="submit" class="btn btn-danger btn-sm">&#9632; Stop Preview</button>
                        </form>
                        {% else %}
                        <form method="POST" action="/publish/server/start" style="display:inline-flex;gap:6px;align-items:center;">
                            <input type="number" name="port" value="{{ preview_status.port }}" class="form-control" style="width:92px;padding:6px;">
                            <button type="submit" class="btn btn-primary btn-sm">&#9654; Start Preview</button>
                        </form>
                        {% endif %}
                    </div>
                </div>
            </div>

            <form method="POST" action="/publish/cloudflare" style="margin-bottom:16px;">
                <div class="form-group">
                    <label class="form-label">Cloudflare Pages Project Name</label>
                    <input type="text" name="cf_project" class="form-control" value="{{ cf_cfg.project_name }}" placeholder="my-site-pages">
                </div>
                <button type="submit" class="btn btn-primary" {% if build_status.deploy_running %}disabled{% endif %}>&#9729; Deploy to Cloudflare Pages</button>
            </form>

            <div style="display:flex;gap:10px;flex-wrap:wrap;padding-top:12px;border-top:1px solid var(--border);">
                <a href="/export/db" class="btn btn-secondary btn-sm">&#128190; Export DB Manifest</a>
                <a href="/export/assets" class="btn btn-secondary btn-sm">&#128444; Export Assets ZIP</a>
            </div>
        </div>
    </div>

    <div class="card" style="margin-bottom:24px;">
        <div class="card-header">
            <span class="card-title">Live Build &amp; Deploy Log</span>
            <span id="pub-status-badge" class="badge" style="background:var(--bg-secondary);">
                {% if build_status.running %}Building...{% elif build_status.deploy_running %}Deploying...{% else %}Idle{% endif %}
            </span>
        </div>
        <pre id="pub-log-box" style="background:#0d0d0d;color:#d4d4d4;padding:14px;border-radius:6px;max-height:260px;overflow-y:auto;font-size:0.82rem;line-height:1.5;white-space:pre-wrap;">{{ build_status.lines | join('\n') or 'No build output yet.' }}</pre>
    </div>

    <div class="card">
        <div class="card-header"><span class="card-title">Skeleton &amp; Layout Control Center</span></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;"><span class="badge" style="background:var(--bg-secondary);">Global Shell (Global)</span><span class="badge" style="background:var(--bg-secondary);">Homepage Body (Local)</span></div>
        <form method="POST" action="/publish/skeletons/save">
            <div class="grid grid-2">
                {% for slot_key, meta in slot_defs.items() %}
                <div class="form-group">
                    <label class="form-label">{{ meta.label }}</label>
                    <select name="{{ slot_key }}" class="form-control">
                        {% for opt in slot_options[slot_key] %}
                        <option value="{{ opt.file }}" {% if skel_cfg[slot_key] == opt.file %}selected{% endif %}>{{ opt.label }}</option>
                        {% endfor %}
                    </select>
                </div>
                {% endfor %}
            </div>
            <div class="grid grid-2" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--border);">
                <div class="form-group">
                    <label class="form-label">Home Bulletin Enabled</label>
                    <select name="home_bulletin_enabled" class="form-control">
                        <option value="true" {% if skel_cfg.home_bulletin_enabled == 'true' %}selected{% endif %}>Enabled</option>
                        <option value="false" {% if skel_cfg.home_bulletin_enabled != 'true' %}selected{% endif %}>Disabled</option>
                    </select>
                </div>
                <div class="form-group">
                    <label class="form-label">Home Bulletin Mode</label>
                    <select name="home_bulletin_mode" class="form-control">
                        <option value="standard" {% if skel_cfg.home_bulletin_mode == 'standard' %}selected{% endif %}>Standard</option>
                        <option value="video" {% if skel_cfg.home_bulletin_mode == 'video' %}selected{% endif %}>Video (YouTube)</option>
                    </select>
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Badge</label>
                    <input type="text" name="home_bulletin_badge" class="form-control" value="{{ skel_cfg.home_bulletin_badge }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Title</label>
                    <input type="text" name="home_bulletin_title" class="form-control" value="{{ skel_cfg.home_bulletin_title }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Text</label>
                    <textarea name="home_bulletin_text" class="form-control" rows="2">{{ skel_cfg.home_bulletin_text }}</textarea>
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Video URL (YouTube)</label>
                    <input type="text" name="home_bulletin_video_url" class="form-control" value="{{ skel_cfg.home_bulletin_video_url }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Link URL</label>
                    <input type="text" name="home_bulletin_link" class="form-control" value="{{ skel_cfg.home_bulletin_link }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Bulletin Link Label</label>
                    <input type="text" name="home_bulletin_link_label" class="form-control" value="{{ skel_cfg.home_bulletin_link_label }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Homepage Feed Display</label>
                    <select name="home_feed_enabled" class="form-control">
                        <option value="true" {% if skel_cfg.home_feed_enabled == 'true' %}selected{% endif %}>Enabled</option>
                        <option value="false" {% if skel_cfg.home_feed_enabled != 'true' %}selected{% endif %}>Disabled</option>
                    </select>
                </div>
                <div class="form-group">
                    <label class="form-label">Category Inline Dock Strip Position</label>
                    <select name="home_category_bar_position" class="form-control">
                        <option value="below_bulletin" {% if skel_cfg.home_category_bar_position == 'below_bulletin' %}selected{% endif %}>Below Bulletin</option>
                        <option value="above_bulletin" {% if skel_cfg.home_category_bar_position == 'above_bulletin' %}selected{% endif %}>Above Bulletin</option>
                        <option value="hidden" {% if skel_cfg.home_category_bar_position == 'hidden' %}selected{% endif %}>Hidden</option>
                    </select>
                </div>
            </div>
            <button type="submit" class="btn btn-primary" style="margin-top:12px;">&#128190; Save Skeleton &amp; Bulletin Settings</button>
        </form>
    </div>

    <script>
    (function pollPubLog() {
        const box = document.getElementById('pub-log-box');
        const badge = document.getElementById('pub-status-badge');
        if (!box) return;
        fetch('/publish/log')
            .then(r => r.ok ? r.json() : null)
            .then(data => {
                if (!data) return;
                if (data.lines && data.lines.length) {
                    box.textContent = data.lines.join('\\n');
                    box.scrollTop = box.scrollHeight;
                }
                if (badge) {
                    badge.textContent = data.running ? 'Building...' : (data.deploy_running ? 'Deploying...' : 'Idle');
                }
                if (data.running || data.deploy_running) {
                    setTimeout(pollPubLog, 1000);
                }
            })
            .catch(() => {});
    })();
    </script>
    """
    return R(
        html,
        stylesheets=stylesheets,
        skel_cfg=skel_cfg,
        slot_defs=SKELETON_SLOT_DEFINITIONS,
        slot_options=slot_options,
        cf_cfg=cf_cfg,
        build_status=build_status,
        preview_status=preview_status,
        breadcrumbs=get_breadcrumbs(request.path),
        active_section="publish",
    )


@publisher_cube.route("/build", methods=["POST"])
def publish_build():
    ctx = _publisher_ctx()
    paths: CMSPaths = ctx["paths"]
    build_mgr: SiteBuildManager = ctx["build_mgr"]
    cf_mgr: CloudflareDeployManager = ctx["cf_mgr"]

    if cf_mgr.is_running:
        msg = "Cannot start build while a Cloudflare deployment is running."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"started": False, "message": msg}), 409
        flash(msg, "error")
        return redirect("/publish")

    ensure_default_stylesheets(paths.styles_dir)
    allowed_sheets = set(list_stylesheets(paths.styles_dir))
    stylesheet = request.form.get("stylesheet", "").strip() or build_mgr.stylesheet
    if stylesheet not in allowed_sheets:
        msg = f"Invalid stylesheet selection: {stylesheet}"
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"started": False, "message": msg}), 400
        flash(msg, "error")
        return redirect("/publish")

    raw_out_dir = request.form.get("output_dir", "").strip()
    try:
        safe_out_dir = build_mgr.validate_web_output_dir(raw_out_dir)
    except ValueError as exc:
        msg = str(exc)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"started": False, "message": msg}), 400
        flash(msg, "error")
        return redirect("/publish")

    started, msg = build_mgr.start_build_async(stylesheet=stylesheet, output_dir=safe_out_dir)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({"started": started, "message": msg}), (200 if started else 409)
    flash(msg, "success" if started else "error")
    return redirect("/publish")


@publisher_cube.route("/log", methods=["GET"])
def publish_log():
    ctx = _publisher_ctx()
    build_mgr: SiteBuildManager = ctx["build_mgr"]
    cf_mgr: CloudflareDeployManager = ctx["cf_mgr"]
    return jsonify(build_mgr.get_log_snapshot(deploy_running=cf_mgr.is_running))


@publisher_cube.route("/skeletons/save", methods=["POST"])
def publish_save_skeletons():
    ctx = _publisher_ctx()
    updates = {k: request.form.get(k, "") for k in DEFAULT_SKELETON_SITE_CONFIG if k in request.form}
    ok, msg = save_skeleton_config(updates, db=ctx["db"], paths=ctx["paths"])
    flash(msg, "success" if ok else "error")
    return redirect("/publish")


@publisher_cube.route("/regen", methods=["POST"])
def publish_regen_defaults():
    ctx = _publisher_ctx()
    paths: CMSPaths = ctx["paths"]
    force = request.form.get("force", "").lower() in ("1", "true", "yes", "on")
    ok, msg = regenerate_defaults(skel_dir=paths.templates_dir, force=force)
    ensure_default_stylesheets(paths.styles_dir, force=force)
    flash(msg if ok else f"Regeneration failed: {msg}", "success" if ok else "error")
    return redirect("/publish")


@publisher_cube.route("/server/start", methods=["POST"])
def publish_preview_start():
    ctx = _publisher_ctx()
    paths: CMSPaths = ctx["paths"]
    preview_mgr: PreviewServerManager = ctx["preview_mgr"]
    build_mgr: SiteBuildManager = ctx["build_mgr"]
    raw_port = request.form.get("port", "").strip()
    try:
        port = int(raw_port) if raw_port else preview_mgr.port
    except ValueError:
        flash("Invalid preview port number.", "error")
        return redirect("/publish")
    admin_port = get_admin_port(paths)
    if port < 1024 or port > 65535 or port == admin_port:
        flash(f"Preview port must be between 1024 and 65535 and must not equal Admin port ({admin_port}).", "error")
        return redirect("/publish")
    ok, msg = preview_mgr.start(directory=build_mgr.output_dir, port=port)
    flash(msg, "success" if ok else "error")
    return redirect("/publish")


@publisher_cube.route("/server/stop", methods=["POST"])
def publish_preview_stop():
    ctx = _publisher_ctx()
    ctx["preview_mgr"].stop()
    flash("Preview server stopped.", "success")
    return redirect("/publish")


@publisher_cube.route("/cloudflare", methods=["POST"])
def publish_cloudflare_deploy():
    ctx = _publisher_ctx()
    cf_mgr: CloudflareDeployManager = ctx["cf_mgr"]
    build_mgr: SiteBuildManager = ctx["build_mgr"]
    if build_mgr.is_running:
        msg = "Cannot deploy to Cloudflare while a static site build is running."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"started": False, "message": msg}), 409
        flash(msg, "error")
        return redirect("/publish")
    project_name = request.form.get("cf_project", "").strip()
    if project_name and not cf_mgr.validate_project_name(project_name):
        return jsonify({"error": "Invalid project name. Use only letters, numbers, and hyphens."}), 400
    started, msg = cf_mgr.start_deploy_async(project_name=project_name or None, output_dir=build_mgr.output_dir)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({"started": started, "message": msg}), (200 if started else 409)
    flash(msg, "success" if started else "error")
    return redirect("/publish")
