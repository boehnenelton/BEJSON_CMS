# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: GitHub Hub Sync, Connectivity Probe, BEJSON 104a
Stats Cache, and Repo-to-Project Importer.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import logging

import json
import re
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from infra.inf_db_context import get_db
from infra.inf_paths import CMSPaths, DEFAULT_FEATURED_IMAGE, ensure_lib_on_syspath, get_default_paths
ensure_lib_on_syspath()
from lib_bejson_Core_bejson_core import bejson_core_atomic_write
from infra.inf_secrets import resolve_secure_secret

# Ephemeral in-memory session token only (never written to disk, configs, or logs)
_SESSION_GITHUB_TOKEN: str = ""
_CACHED_REPO_LIST: list[dict] = []


def set_session_github_token(token: str) -> None:
    global _SESSION_GITHUB_TOKEN
    _SESSION_GITHUB_TOKEN = (token or "").strip()


def get_session_github_token() -> str:
    return _SESSION_GITHUB_TOKEN


def get_cached_repo_list() -> list[dict]:
    return list(_CACHED_REPO_LIST)


def set_cached_repo_list(repos: list[dict]) -> None:
    global _CACHED_REPO_LIST
    _CACHED_REPO_LIST = list(repos or [])


def get_stats_cache_path(paths: Optional[CMSPaths] = None) -> Path:
    resolved = paths or get_default_paths()
    return resolved.mfdb_dir / "data" / "github_stats_cache.104a.bejson"


def get_github_settings(db: Any = None, paths: Optional[CMSPaths] = None) -> dict[str, str]:
    """Read non-secret GitHub integration settings and ENV pointer from SiteConfig."""
    settings = {
        "github_username": "boehnenelton",
        "github_token_pointer": "ENV:GITHUB_TOKEN",
        "github_stats_enabled": "true",
        "github_post_strip_enabled": "true",
    }
    try:
        db_obj = db or get_db(paths=paths)
        for row in db_obj.get_records("SiteConfig") or []:
            k = row.get("sys_key") or row.get("config_key") or row.get("key") or ""
            v = (
                row.get("sys_value")
                if "sys_value" in row
                else (row.get("config_value") if "config_value" in row else row.get("value"))
            )
            if k in settings and v is not None and str(v).strip() != "":
                settings[k] = str(v).strip()
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    return settings


def save_github_settings(updates: dict, db: Any = None, paths: Optional[CMSPaths] = None) -> None:
    """Persist non-secret GitHub settings (never raw tokens) into SiteConfig."""
    allowed = {"github_username", "github_token_pointer", "github_stats_enabled", "github_post_strip_enabled"}
    db_obj = db or get_db(paths=paths)
    existing = {
        (r.get("sys_key") or r.get("config_key") or r.get("key")): r
        for r in (db_obj.get_records("SiteConfig") or [])
    }
    for k, v in updates.items():
        if k not in allowed:
            continue
        val_str = str(v).strip()
        if k in existing:
            key_col = "sys_key" if "sys_key" in existing[k] else ("config_key" if "config_key" in existing[k] else "key")
            val_col = "sys_value" if "sys_value" in existing[k] else ("config_value" if "config_value" in existing[k] else "value")
            db_obj.update_record("SiteConfig", key_col, k, {val_col: val_str})
        else:
            db_obj.add_record("SiteConfig", {"sys_key": k, "sys_value": val_str})


def resolve_github_token(db: Any = None, explicit_token: Optional[str] = None, paths: Optional[CMSPaths] = None) -> str:
    """Resolve GitHub token strictly in memory: explicit -> session -> ENV/secureenv pointer -> GITHUB_TOKEN."""
    if explicit_token and explicit_token.strip():
        return explicit_token.strip()
    if _SESSION_GITHUB_TOKEN:
        return _SESSION_GITHUB_TOKEN
    cfg = get_github_settings(db=db, paths=paths)
    ptr = cfg.get("github_token_pointer", "ENV:GITHUB_TOKEN").strip()
    resolved = resolve_secure_secret(ptr)
    if resolved:
        return resolved.strip()
    return resolve_secure_secret("GITHUB_TOKEN").strip()


def check_connectivity(timeout: float = 2.0) -> bool:
    """Fast pre-flight connectivity probe (Google 204 endpoint with GitHub API fallback)."""
    for probe_url in ("https://www.google.com/generate_204", "https://api.github.com"):
        try:
            req = urllib.request.Request(probe_url, method="HEAD", headers={"User-Agent": "BEJSON_CMS-ConnectivityCheck"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= resp.status < 400:
                    return True
        except Exception as exc:
            logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
            continue
    return False


def extract_github_owner_repo(project_meta: dict) -> Optional[tuple[str, str]]:
    """Extract (owner, repo) from project_github_url or project_featured_links."""
    candidates: list[str] = []
    if project_meta.get("project_github_url"):
        candidates.append(str(project_meta["project_github_url"]))
    raw_feat = str(project_meta.get("project_featured_links") or "")
    for line in raw_feat.splitlines():
        line = line.strip()
        if not line:
            continue
        candidates.append(line.split("|", 1)[1].strip() if "|" in line else line)
    gh_re = re.compile(
        r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/|$|\?|#)",
        re.IGNORECASE,
    )
    for url in candidates:
        m = gh_re.search(url)
        if m:
            return m.group(1), m.group(2)
    return None


def load_stats_cache(cache_path: Optional[Path | str] = None, paths: Optional[CMSPaths] = None) -> dict:
    """Load public GitHub stats cache from BEJSON 104a file (keyed by lowercase owner/repo)."""
    cache_target_path = Path(cache_path) if cache_path else get_stats_cache_path(paths)
    if not cache_target_path.exists():
        return {}
    try:
        cache_doc = json.loads(cache_target_path.read_text(encoding="utf-8"))
        field_index = {field["name"]: idx for idx, field in enumerate(cache_doc.get("Fields", []))}
        stats_by_repo: dict = {}
        for row in cache_doc.get("Values", []):
            full_name = str(row[field_index["full_name"]]).strip()
            stats_by_repo[full_name.lower()] = {
                "full_name": full_name,
                "stars": int(row[field_index["stars"]]),
                "forks": int(row[field_index["forks"]]),
                "open_issues": int(row[field_index["open_issues"]]),
                "language": str(row[field_index["language"]] or ""),
                "license": str(row[field_index["license"]] or ""),
                "pushed_at": str(row[field_index["pushed_at"]] or ""),
                "cached_at": str(row[field_index["cached_at"]] or ""),
                "is_cached": True,
            }
        return stats_by_repo
    except Exception:
        return {}


def save_stats_cache(cache_map: dict, cache_path: Optional[Path | str] = None, paths: Optional[CMSPaths] = None) -> None:
    """Atomically write public GitHub stats (never tokens) into BEJSON 104a cache."""
    cache_target_path = Path(cache_path) if cache_path else get_stats_cache_path(paths)
    cache_target_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for _, item in sorted(cache_map.items()):
        rows.append([
            str(item.get("full_name", "")),
            int(item.get("stars", 0)),
            int(item.get("forks", 0)),
            int(item.get("open_issues", 0)),
            str(item.get("language", "")),
            str(item.get("license", "")),
            str(item.get("pushed_at", "")),
            str(item.get("cached_at", datetime.now().strftime("%Y-%m-%d"))),
        ])
    cache_doc = {
        "Format": "BEJSON",
        "Format_Version": "104a",
        "Format_Creator": "Elton Boehnen",
        "Schema_Name": "GitHub_Stats_Cache",
        "Records_Type": ["GitHubRepoStats"],
        "Fields": [
            {"name": "full_name", "type": "string"},
            {"name": "stars", "type": "integer"},
            {"name": "forks", "type": "integer"},
            {"name": "open_issues", "type": "integer"},
            {"name": "language", "type": "string"},
            {"name": "license", "type": "string"},
            {"name": "pushed_at", "type": "string"},
            {"name": "cached_at", "type": "string"},
        ],
        "Values": rows,
    }
    bejson_core_atomic_write(str(cache_target_path), cache_doc)


def fetch_github_repo_stats(owner: str, repo: str, token: str = "") -> Optional[dict]:
    """Fetch public repo metrics via GitHub REST API using stdlib urllib."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "BEJSON_CMS-GitHubHub",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        lic = data.get("license")
        lic_name = lic.get("spdx_id") or lic.get("name") if isinstance(lic, dict) else ""
        return {
            "full_name": data.get("full_name") or f"{owner}/{repo}",
            "stars": int(data.get("stargazers_count", 0)),
            "forks": int(data.get("forks_count", 0)),
            "open_issues": int(data.get("open_issues_count", 0)),
            "language": data.get("language") or "",
            "license": lic_name or "",
            "pushed_at": data.get("pushed_at") or "",
            "cached_at": datetime.now().strftime("%Y-%m-%d"),
            "is_cached": False,
        }
    except Exception:
        return None


def get_repo_stats_with_fallback(
    owner: str,
    repo: str,
    token: str = "",
    is_online: bool = True,
    cache_map: Optional[dict] = None,
) -> Optional[dict]:
    key = f"{owner}/{repo}".lower()
    if is_online:
        fresh = fetch_github_repo_stats(owner, repo, token=token)
        if fresh:
            if cache_map is not None:
                cache_map[key] = fresh
            return fresh
    if cache_map and key in cache_map:
        return cache_map[key]
    return None


def fetch_user_repos(username: str, token: str = "", per_page: int = 50) -> list[dict]:
    """Fetch public/accessible repos for `username` via GitHub REST API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "BEJSON_CMS-GitHubHub",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/users/{username}/repos?sort=updated&per_page={per_page}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, list):
        return []
    repos = []
    for r in data:
        repos.append({
            "name": r.get("name", ""),
            "full_name": r.get("full_name", ""),
            "html_url": r.get("html_url", ""),
            "description": r.get("description") or "",
            "language": r.get("language") or "",
            "stargazers_count": int(r.get("stargazers_count", 0)),
            "forks_count": int(r.get("forks_count", 0)),
            "pushed_at": r.get("pushed_at") or "",
        })
    return repos


def import_repo_as_project_page(
    repo_name: str,
    repo_url: str,
    repo_desc: str = "",
    bejson_era: str = "104",
    db: Any = None,
    paths: Optional[CMSPaths] = None,
) -> dict:
    """Create a canonical BEJSON 104db Project PageRecord + pages_db JSON for a GitHub repo."""
    resolved = paths or get_default_paths()
    db_obj = db or get_db(paths=resolved)
    db_obj.mount()

    slug = re.sub(r"[^a-z0-9]+", "-", (repo_name or "project").lower()).strip("-") or "project"
    page_uuid = str(uuid.uuid4())
    today = datetime.now().strftime("%Y-%m-%d")

    db_obj.add_record("PageRecord", {
        "page_uuid": page_uuid,
        "page_title": repo_name,
        "page_slug": slug,
        "page_cat_name": "Projects",
        "page_type": "project",
        "page_created_at": today,
        "page_external_url": repo_url,
        "page_author_name": "boehnenelton2024",
        "page_featured_img": DEFAULT_FEATURED_IMAGE,
        "page_template_key": "default",
        "page_featured_video_url": "",
        "page_topical_links": "",
        "page_featured_diagram": "",
        "page_project_uuid": "",
    })

    resolved.pages_db_dir.mkdir(parents=True, exist_ok=True)
    body_html = f"<p>{repo_desc or 'Imported GitHub repository.'}</p>"
    page_doc = {
        "Format": "BEJSON",
        "Format_Version": "104db",
        "Format_Creator": "Elton Boehnen",
        "Records_Type": ["PageMeta", "Content", "ProjectMeta"],
        "Fields": [
            {"name": "Record_Type_Parent", "type": "string"},
            {"name": "meta_description", "type": "string"},
            {"name": "html_body", "type": "string"},
            {"name": "markdown_body", "type": "string"},
            {"name": "project_github_url", "type": "string"},
            {"name": "project_gemini_notepad_url", "type": "string"},
            {"name": "project_featured_links", "type": "string"},
            {"name": "project_youtube_links", "type": "string"},
            {"name": "project_asset_links", "type": "string"},
            {"name": "project_bejson_era", "type": "string"},
        ],
        "Values": [
            ["PageMeta", repo_desc or repo_name, None, None, None, None, None, None, None, None],
            ["Content", None, body_html, repo_desc or "", None, None, None, None, None, None],
            ["ProjectMeta", None, None, None, repo_url, "", "", "", "", bejson_era],
        ],
    }
    page_file = resolved.pages_db_dir / f"{page_uuid}.json"
    with open(page_file, "w", encoding="utf-8") as fh:
        json.dump(page_doc, fh, indent=2)

    return {"page_uuid": page_uuid, "page_slug": slug, "page_title": repo_name}
