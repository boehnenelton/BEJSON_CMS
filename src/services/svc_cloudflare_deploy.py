# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Cloudflare Pages Deployment Manager.

Pure Python — zero Flask dependency. Resolves credentials via `inf_secrets.py`
without ever logging raw tokens, and shares the structured log bus with
`SiteBuildManager`.
"""

from __future__ import annotations

import logging

import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from infra.inf_db_context import get_db
from infra.inf_paths import CMSPaths, get_default_paths
from infra.inf_secrets import resolve_secure_secret

PROJECT_NAME_RE = re.compile(r"^[a-zA-Z0-9\-]{1,64}$")


def get_cloudflare_config(db_instance: Any = None, paths: Optional[CMSPaths] = None) -> dict[str, str]:
    """
    Retrieve Cloudflare deployment configuration from MFDB (`ExternalConfig` or
    `SiteConfig`), resolving credentials dynamically via `resolve_secure_secret()`.
    """
    cf_cfg = {
        "project_name": "boehnenelton2024-blog",
        "account_id": "",
        "api_token": "",
    }
    db_obj = db_instance or get_db(paths=paths)

    # 1. ExternalConfig entity
    try:
        ext_records = db_obj.get_records("ExternalConfig")
        cf_records = [r for r in ext_records if r.get("service_name") == "cloudflare"]
        if cf_records:
            for r in cf_records:
                k = r.get("config_key")
                v = r.get("config_val")
                ptr = r.get("pointer_ref")
                if k == "project_name" and v:
                    cf_cfg["project_name"] = str(v).strip()
                elif k == "account_id":
                    cf_cfg["account_id"] = resolve_secure_secret(ptr or v or "ENV:CLOUDFLARE_ACCOUNT_ID")
                elif k == "api_token":
                    cf_cfg["api_token"] = resolve_secure_secret(ptr or v or "ENV:CLOUDFLARE_API_TOKEN")
            if cf_cfg["api_token"]:
                return cf_cfg
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    # 2. SiteConfig fallback
    try:
        site_records = db_obj.get_records("SiteConfig")
        site_map = {r.get("sys_key"): r.get("sys_value") for r in site_records if "sys_key" in r}
        if site_map.get("cf_project"):
            cf_cfg["project_name"] = str(site_map["cf_project"]).strip()
        if "cf_account_pointer" in site_map:
            cf_cfg["account_id"] = resolve_secure_secret(site_map["cf_account_pointer"])
        if "cf_token_pointer" in site_map:
            cf_cfg["api_token"] = resolve_secure_secret(site_map["cf_token_pointer"])
        if cf_cfg["api_token"]:
            return cf_cfg
    except Exception as exc:
        logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    # 3. Direct secureenv / ENV fallback
    if not cf_cfg["account_id"]:
        cf_cfg["account_id"] = resolve_secure_secret("CLOUDFLARE_ACCOUNT_ID")
    if not cf_cfg["api_token"]:
        cf_cfg["api_token"] = resolve_secure_secret("CLOUDFLARE_API_TOKEN")
    return cf_cfg


class CloudflareDeployManager:
    """Thread-safe async/sync Cloudflare Pages wrangler deploy manager."""

    def __init__(
        self,
        paths: Optional[CMSPaths] = None,
        log_fn: Optional[Callable[[str], None]] = None,
        clear_log_fn: Optional[Callable[[], None]] = None,
    ):
        self._paths = paths or get_default_paths()
        self._lock = threading.RLock()
        self._deploy_running = False
        self._log_fn = log_fn
        self._clear_log_fn = clear_log_fn

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._deploy_running

    def _emit(self, msg: str) -> None:
        if self._log_fn is not None:
            self._log_fn(msg)

    def validate_project_name(self, project_name: str) -> bool:
        return bool(PROJECT_NAME_RE.match(project_name or ""))

    def deploy_sync(
        self,
        project_name: Optional[str] = None,
        output_dir: Optional[str | Path] = None,
    ) -> bool:
        db = get_db(paths=self._paths)
        cf_cfg = get_cloudflare_config(db, paths=self._paths)
        target_project = (project_name or "").strip() or cf_cfg.get("project_name", "boehnenelton2024-blog")
        target_dir = str(output_dir) if output_dir else str(self._paths.publish_dir)

        if not os.path.exists(target_dir) or not os.listdir(target_dir):
            self._emit("[Error] Output directory is empty. Run build first.")
            return False

        deploy_env = os.environ.copy()
        if cf_cfg.get("account_id"):
            deploy_env["CLOUDFLARE_ACCOUNT_ID"] = cf_cfg["account_id"]
        if cf_cfg.get("api_token"):
            deploy_env["CLOUDFLARE_API_TOKEN"] = cf_cfg["api_token"]

        if not deploy_env.get("CLOUDFLARE_API_TOKEN"):
            self._emit("[Error] Cloudflare API Token could not be retrieved from secureenv.")
            return False

        self._emit("[Cloudflare] Cloudflare credentials retrieved securely from secureenv.")
        self._emit(f"[Cloudflare] Running wrangler pages deploy for '{target_project}' (production)...")
        cmd = [
            "wrangler",
            "pages",
            "deploy",
            target_dir,
            "--project-name",
            target_project,
            "--branch",
            "main",
            "--force",
            "--commit-dirty=true",
        ]
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=deploy_env,
            )
            if proc.stdout is not None:
                for line in proc.stdout:
                    clean_line = line.strip()
                    if clean_line:
                        self._emit(f"[wrangler] {clean_line}")
            proc.wait()
            if proc.returncode == 0:
                self._emit("[Cloudflare] Deployment successful!")
                return True
            self._emit(f"[Cloudflare] Deployment completed with code {proc.returncode}")
            return False
        except Exception as exc:
            self._emit(f"[Cloudflare] Critical Error: {exc}")
            return False

    def start_deploy_async(
        self,
        project_name: Optional[str] = None,
        output_dir: Optional[str | Path] = None,
    ) -> tuple[bool, str]:
        cleaned = (project_name or "").strip()
        if cleaned and not self.validate_project_name(cleaned):
            return False, "Invalid project name. Use only letters, numbers, and hyphens."

        with self._lock:
            if self._deploy_running:
                return False, "A Cloudflare deployment is already running."
            self._deploy_running = True

        if self._clear_log_fn is not None:
            self._clear_log_fn()
        self._emit(f"[Cloudflare] Starting deployment for project: {cleaned or '(default)'}")

        def _worker():
            try:
                self.deploy_sync(project_name=cleaned or None, output_dir=output_dir)
            finally:
                with self._lock:
                    self._deploy_running = False

        threading.Thread(target=_worker, name="cms-cf-deploy", daemon=True).start()
        return True, "Cloudflare deployment started."


def deploy_cloudflare(
    project_name: Optional[str] = None,
    output_dir: Optional[str | Path] = None,
    paths: Optional[CMSPaths] = None,
) -> bool:
    """Standalone CLI helper to deploy the built static site to Cloudflare Pages."""
    mgr = CloudflareDeployManager(paths=paths, log_fn=print)
    return mgr.deploy_sync(project_name=project_name, output_dir=output_dir)
