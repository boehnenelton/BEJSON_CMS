# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 5 Web Blueprint: Unified System & Site Configuration, Exports, and Factory Reset.

Exposes 100% of BEJSON_CMS configuration options (Site Identity & SEO, Theme,
Skeleton Slots, Homepage Bulletin & Feed, Cloudflare Deployment, GitHub Telemetry,
Service Ports, and Custom SiteConfig Key-Value entries) with full parity to `cms-manage.py`.
"""

from __future__ import annotations

import re

from flask import Blueprint, flash, redirect, request, send_file

from domain.dom_skeleton_engine import (
    DEFAULT_SKELETON_SITE_CONFIG,
    SKELETON_DISPLAY_LABELS,
    SKELETON_SLOT_DEFINITIONS,
    list_slot_skeleton_options,
    save_skeleton_config,
)
from domain.dom_theme_engine import ensure_default_stylesheets, list_stylesheets
from infra.inf_config import (
    SITE_CONFIG_SCHEMA,
    SITE_CONFIG_SCHEMA_MAP,
    SITE_CONFIG_SECTIONS,
    delete_site_config_value,
    get_effective_site_config,
    get_service_ports,
    get_site_config_map,
    is_secret_config_key,
    set_service_port,
    set_site_config_value,
)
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
    paths = ctx["paths"]
    ensure_default_stylesheets(paths.styles_dir)
    stylesheets = list_stylesheets(paths.styles_dir)

    if request.method == "POST":
        action = (request.form.get("config_action") or "save_all").strip()

        if action == "save_ports":
            errors = []
            for port_key in get_service_ports(paths):
                if port_key in request.form:
                    raw_val = request.form.get(port_key, "").strip()
                    if raw_val:
                        ok, msg = set_service_port(port_key, raw_val, paths=paths)
                        if not ok:
                            errors.append(msg)
            if errors:
                flash("Port update errors: " + "; ".join(errors), "error")
            else:
                flash("Service ports saved to config/config.json.", "success")
            return redirect("/site")

        if action == "add_custom":
            ckey = (request.form.get("custom_key") or "").strip()
            cval = request.form.get("custom_value", "")
            if not ckey or not re.match(r"^[a-zA-Z0-9_.-]{1,64}$", ckey):
                flash("Invalid config key (use 1-64 chars: letters, digits, _, ., -).", "error")
            elif ckey in DEFAULT_SKELETON_SITE_CONFIG:
                ok, msg = save_skeleton_config({ckey: cval}, db=db, paths=paths)
                flash(msg if not ok else f"Saved skeleton config '{ckey}'.", "success" if ok else "error")
            elif ckey == "active_stylesheet":
                if cval in stylesheets:
                    set_site_config_value(db, ckey, cval)
                    flash(f"Saved active_stylesheet = '{cval}'.", "success")
                else:
                    flash(f"Rejected invalid stylesheet '{cval}'.", "error")
            else:
                set_site_config_value(db, ckey, cval)
                flash(f"Saved custom config key '{ckey}'.", "success")
            return redirect("/site")

        if action == "delete_custom":
            dkey = (request.form.get("delete_key") or "").strip()
            if dkey and delete_site_config_value(db, dkey):
                flash(f"Deleted config key '{dkey}'.", "success")
            else:
                flash(f"Config key '{dkey}' not found.", "error")
            return redirect("/site")

        # Default action: save all canonical SiteConfig sections atomically
        skeleton_updates = {}
        for item in SITE_CONFIG_SCHEMA:
            key = item["key"]
            if key not in request.form:
                continue
            val = request.form.get(key, "")
            if key == "active_stylesheet":
                if val in stylesheets:
                    set_site_config_value(db, key, val)
                else:
                    flash(f"Ignored invalid stylesheet '{val}'.", "error")
            elif key in DEFAULT_SKELETON_SITE_CONFIG:
                skeleton_updates[key] = val
            elif item.get("type") == "secret" and not val.strip():
                continue  # Leave existing secret intact when blank
            else:
                set_site_config_value(db, key, val)

        # Keep legacy site_name alias synced with title
        if "title" in request.form:
            set_site_config_value(db, "site_name", request.form.get("title", ""))

        if skeleton_updates:
            ok, msg = save_skeleton_config(skeleton_updates, db=db, paths=paths)
            if not ok:
                flash(msg, "error")
                return redirect("/site")

        flash("All site configuration settings saved!", "success")
        return redirect("/site")

    raw_effective = get_effective_site_config(db)
    effective = {}
    secret_placeholders = {}
    for k, v in raw_effective.items():
        if is_secret_config_key(k) and v and not str(v).startswith("ENV:"):
            effective[k] = ""
            secret_placeholders[k] = "•••••••• (configured — leave blank to keep)"
        else:
            effective[k] = v
            secret_placeholders[k] = SITE_CONFIG_SCHEMA_MAP.get(k, {}).get("default", "")
    raw_configs = get_site_config_map(db)
    known_keys = set(SITE_CONFIG_SCHEMA_MAP.keys()) | {"site_name"}
    custom_configs = {
        k: ("<REDACTED>" if (is_secret_config_key(k) and v and not str(v).startswith("ENV:")) else v)
        for k, v in sorted(raw_configs.items())
        if k not in known_keys
    }
    ports = get_service_ports(paths)

    slot_options = {}
    for slot_key in SKELETON_SLOT_DEFINITIONS:
        opts = list_slot_skeleton_options(slot_key, skel_dir=paths.templates_dir)
        slot_options[slot_key] = [
            {"file": fname, "label": SKELETON_DISPLAY_LABELS.get(fname, fname)} for fname in opts
        ]

    sections_data = []
    for sec_id, sec_title in SITE_CONFIG_SECTIONS:
        fields = [item for item in SITE_CONFIG_SCHEMA if item["section"] == sec_id]
        sections_data.append({"id": sec_id, "title": sec_title, "fields": fields})

    html = '''
    <div class="page-header">
        <h1>Complete Site &amp; System Configuration</h1>
        <p>Full parity with <code>cms-manage.py config</code> — edit identity, theme, skeletons, bulletin, Cloudflare, GitHub, ports, and custom keys.</p>
    </div>

    <form method="POST" action="/site" style="display:flex;flex-direction:column;gap:20px;margin-bottom:24px;">
        <input type="hidden" name="config_action" value="save_all">
        {% for sec in sections_data %}
        <div class="card">
            <div class="card-header"><span class="card-title">{{ sec.title }}</span></div>
            <div class="grid grid-2">
                {% for f in sec.fields %}
                <div class="form-group">
                    <label class="form-label" title="{{ f.key }}">{{ f.label }} <code style="font-size:0.75rem;opacity:0.7;">{{ f.key }}</code></label>
                    {% if f.type == 'textarea' %}
                        <textarea name="{{ f.key }}" class="form-control" rows="2">{{ effective.get(f.key, '') }}</textarea>
                    {% elif f.type == 'stylesheet' %}
                        <select name="{{ f.key }}" class="form-control">
                            {% for css in stylesheets %}
                            <option value="{{ css }}" {% if effective.get(f.key) == css %}selected{% endif %}>{{ css }}</option>
                            {% endfor %}
                        </select>
                    {% elif f.type == 'skeleton' %}
                        <select name="{{ f.key }}" class="form-control">
                            {% for opt in slot_options.get(f.key, []) %}
                            <option value="{{ opt.file }}" {% if effective.get(f.key) == opt.file %}selected{% endif %}>{{ opt.label }}</option>
                            {% endfor %}
                        </select>
                    {% elif f.type in ('bool', 'select') %}
                        <select name="{{ f.key }}" class="form-control">
                            {% for choice in f.choices %}
                            <option value="{{ choice }}" {% if effective.get(f.key) == choice %}selected{% endif %}>{{ choice }}</option>
                            {% endfor %}
                        </select>
                    {% else %}
                        <input type="{{ 'password' if (f.type == 'secret' and not effective.get(f.key, '').startswith('ENV:')) else 'text' }}" name="{{ f.key }}" class="form-control" value="{{ effective.get(f.key, '') }}" placeholder="{{ secret_placeholders.get(f.key, f.default) }}">
                    {% endif %}
                    <small style="color:var(--text-secondary);font-size:0.76rem;">{{ f.description }}</small>
                </div>
                {% endfor %}
            </div>
        </div>
        {% endfor %}
        <div>
            <button type="submit" class="btn btn-primary">&#128190; Save All Site Configuration</button>
        </div>
    </form>

    <div class="grid grid-2" style="margin-bottom:24px;">
        <div class="card">
            <div class="card-header"><span class="card-title">Service Ports (<code>config/config.json</code>)</span></div>
            <form method="POST" action="/site">
                <input type="hidden" name="config_action" value="save_ports">
                {% for pkey, pval in ports.items() %}
                <div class="form-group">
                    <label class="form-label"><code>{{ pkey }}</code></label>
                    <input type="number" name="{{ pkey }}" class="form-control" min="1024" max="65535" value="{{ pval }}">
                </div>
                {% endfor %}
                <button type="submit" class="btn btn-secondary">Save Service Ports</button>
            </form>
        </div>

        <div class="card">
            <div class="card-header"><span class="card-title">Custom &amp; Advanced SiteConfig Keys</span></div>
            <form method="POST" action="/site" style="margin-bottom:16px;">
                <input type="hidden" name="config_action" value="add_custom">
                <div class="form-group">
                    <label class="form-label">Key Name</label>
                    <input type="text" name="custom_key" class="form-control" placeholder="custom_setting_key" required>
                </div>
                <div class="form-group">
                    <label class="form-label">Value</label>
                    <input type="text" name="custom_value" class="form-control" placeholder="value">
                </div>
                <button type="submit" class="btn btn-secondary">Add / Update Custom Key</button>
            </form>
            {% if custom_configs %}
            <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px;">
                {% for ck, cv in custom_configs.items() %}
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:0.85rem;">
                    <span><code>{{ ck }}</code> = {{ cv }}</span>
                    <form method="POST" action="/site" style="margin:0;">
                        <input type="hidden" name="config_action" value="delete_custom">
                        <input type="hidden" name="delete_key" value="{{ ck }}">
                        <button type="submit" class="btn btn-danger btn-sm">Delete</button>
                    </form>
                </div>
                {% endfor %}
            </div>
            {% else %}
            <p style="color:var(--text-secondary);font-size:0.85rem;margin:0;">No custom keys defined outside the canonical schema.</p>
            {% endif %}
        </div>
    </div>'''
    return R(
        html,
        sections_data=sections_data,
        effective=effective,
        secret_placeholders=secret_placeholders,
        stylesheets=stylesheets,
        slot_options=slot_options,
        ports=ports,
        custom_configs=custom_configs,
        breadcrumbs=get_breadcrumbs(request.path),
        active_section="site",
    )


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
