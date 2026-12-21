# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 5 Web Blueprint: GitHub Hub (`/github/*`).

Thin presentation layer delegating all GitHub API calls, token resolution,
stats caching, and repo-to-project import logic to Tier 4 `src/services/svc_github_sync.py`.
"""

from __future__ import annotations

import logging

from flask import Blueprint, flash, redirect, request

from infra.inf_web_shell import R, get_cms_ctx
from services.svc_github_sync import (
    check_connectivity,
    fetch_user_repos,
    get_cached_repo_list,
    get_github_settings,
    import_repo_as_project_page,
    load_stats_cache,
    resolve_github_token,
    save_github_settings,
    set_cached_repo_list,
    set_session_github_token,
    get_session_github_token,
)

github_cube = Blueprint("github_cube", __name__)


@github_cube.route("/github", methods=["GET"])
def github_dashboard():
    ctx = get_cms_ctx()
    db = ctx["db"]
    paths = ctx["paths"]
    settings = get_github_settings(db=db, paths=paths)
    token_active = bool(resolve_github_token(db=db, paths=paths))
    token_source = (
        "Session Memory"
        if get_session_github_token()
        else ("ENV / SecureEnv Pointer" if token_active else "None (Public API)")
    )
    online = check_connectivity(timeout=1.5)
    cache_map = load_stats_cache(paths=paths)
    cached_repos = get_cached_repo_list()

    existing_urls = set()
    try:
        for row in db.get_records("PageRecord") or []:
            if row.get("page_type") == "project" and row.get("page_external_url"):
                existing_urls.add(str(row["page_external_url"]).rstrip("/").lower())
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    html = """
    <div class="page-header">
        <h1>GitHub Hub</h1>
        <p>Configure GitHub telemetry, inspect cached stats, and import repositories as Project pages.</p>
    </div>

    <div class="grid grid-2" style="margin-bottom:24px;">
        <div class="card">
            <div class="card-header"><span class="card-title">Integration Settings</span></div>
            <form method="POST" action="/github/settings">
                <div class="form-group">
                    <label class="form-label">GitHub Username</label>
                    <input type="text" name="github_username" class="form-control" value="{{ settings.github_username }}" required>
                </div>
                <div class="form-group">
                    <label class="form-label">Token Pointer (ENV:VAR_NAME — never raw token)</label>
                    <input type="text" name="github_token_pointer" class="form-control" value="{{ settings.github_token_pointer }}">
                </div>
                <div class="form-group">
                    <label class="form-label">Ephemeral Session Token (Memory Only, Optional)</label>
                    <input type="password" name="session_github_token" class="form-control" placeholder="Leave blank to keep current">
                </div>
                <div class="form-group" style="display:flex;gap:16px;flex-wrap:wrap;">
                    <label><input type="checkbox" name="github_stats_enabled" {% if settings.github_stats_enabled == 'true' %}checked{% endif %}> Enable Build Stats</label>
                    <label><input type="checkbox" name="github_post_strip_enabled" {% if settings.github_post_strip_enabled == 'true' %}checked{% endif %}> Enable Post Project Strip</label>
                </div>
                <div style="display:flex;gap:10px;flex-wrap:wrap;">
                    <button type="submit" class="btn btn-primary">Save Settings</button>
                    <button type="submit" formaction="/github/clear-token" class="btn btn-secondary">Clear Session Token</button>
                </div>
            </form>
        </div>

        <div class="card">
            <div class="card-header"><span class="card-title">Status &amp; Repository Discovery</span></div>
            <p style="margin-bottom:10px;"><strong>Connectivity:</strong> {% if online %}&#9989; Online{% else %}&#9888; Offline (Cached fallback){% endif %}</p>
            <p style="margin-bottom:10px;"><strong>Active Token Source:</strong> {{ token_source }}</p>
            <p style="margin-bottom:18px;"><strong>Cached Repo Stats:</strong> {{ cache_count }} entries</p>
            <form method="POST" action="/github/fetch-repos">
                <button type="submit" class="btn btn-primary">&#128269; Fetch Repositories for {{ settings.github_username }}</button>
            </form>
        </div>
    </div>

    {% if repos %}
    <div class="card">
        <div class="card-header"><span class="card-title">Fetched Repositories ({{ repos|length }})</span></div>
        <div class="table-container">
            <table>
                <thead><tr><th>Repository</th><th>Language</th><th>Stars</th><th>Action</th></tr></thead>
                <tbody>
                {% for repo in repos %}
                <tr>
                    <td>
                        <strong>{{ repo.name }}</strong><br>
                        <small style="color:var(--text-secondary);">{{ repo.description }}</small>
                    </td>
                    <td>{{ repo.language or '—' }}</td>
                    <td>{{ repo.stargazers_count }}</td>
                    <td>
                        {% if repo.html_url.rstrip('/').lower() in existing_urls %}
                        <span class="badge badge-active">Imported</span>
                        {% else %}
                        <form method="POST" action="/github/import-repo" style="display:inline-flex;gap:6px;align-items:center;">
                            <input type="hidden" name="repo_name" value="{{ repo.name }}">
                            <input type="hidden" name="repo_url" value="{{ repo.html_url }}">
                            <input type="hidden" name="repo_desc" value="{{ repo.description }}">
                            <select name="bejson_era" class="form-control" style="width:82px;padding:4px;">
                                <option value="104">104</option>
                                <option value="105">105</option>
                            </select>
                            <button type="submit" class="btn btn-primary btn-sm">Import</button>
                        </form>
                        {% endif %}
                    </td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
    {% endif %}
    """
    return R(
        html,
        settings=settings,
        online=online,
        token_source=token_source,
        cache_count=len(cache_map),
        repos=cached_repos,
        existing_urls=existing_urls,
        breadcrumbs=[{"label": "GitHub", "href": None}],
        active_section="github",
    )


@github_cube.route("/github/settings", methods=["POST"])
def github_save_settings():
    ctx = get_cms_ctx()
    updates = {
        "github_username": request.form.get("github_username", "boehnenelton").strip(),
        "github_token_pointer": request.form.get("github_token_pointer", "ENV:GITHUB_TOKEN").strip(),
        "github_stats_enabled": "true" if request.form.get("github_stats_enabled") else "false",
        "github_post_strip_enabled": "true" if request.form.get("github_post_strip_enabled") else "false",
    }
    save_github_settings(updates, db=ctx["db"], paths=ctx["paths"])
    sess_tok = request.form.get("session_github_token", "").strip()
    if sess_tok:
        set_session_github_token(sess_tok)
    flash("GitHub settings saved.", "success")
    return redirect("/github")


@github_cube.route("/github/clear-token", methods=["POST"])
def github_clear_token():
    set_session_github_token("")
    flash("In-memory GitHub session token cleared.", "success")
    return redirect("/github")


@github_cube.route("/github/fetch-repos", methods=["POST"])
def github_fetch_repos():
    ctx = get_cms_ctx()
    settings = get_github_settings(db=ctx["db"], paths=ctx["paths"])
    user = settings.get("github_username", "boehnenelton")
    token = resolve_github_token(db=ctx["db"], paths=ctx["paths"])
    try:
        repos = fetch_user_repos(user, token=token)
        set_cached_repo_list(repos)
        flash(f"Loaded {len(repos)} repositories for {user}.", "success")
    except Exception as exc:
        flash(f"Failed to fetch GitHub repositories: {exc}", "error")
    return redirect("/github")


@github_cube.route("/github/import-repo", methods=["POST"])
def github_import_repo():
    ctx = get_cms_ctx()
    repo_name = request.form.get("repo_name", "").strip()
    repo_url = request.form.get("repo_url", "").strip()
    repo_desc = request.form.get("repo_desc", "").strip()
    bejson_era = request.form.get("bejson_era", "104").strip()
    if bejson_era not in ("104", "105"):
        bejson_era = "104"
    if not repo_name or not repo_url:
        flash("Repository name and URL are required.", "error")
        return redirect("/github")
    try:
        created = import_repo_as_project_page(
            repo_name=repo_name,
            repo_url=repo_url,
            repo_desc=repo_desc,
            bejson_era=bejson_era,
            db=ctx["db"],
            paths=ctx["paths"],
        )
        flash(f"Imported '{created['page_title']}' as a Project page.", "success")
    except Exception as exc:
        flash(f"Failed to import repository: {exc}", "error")
    return redirect("/github")
