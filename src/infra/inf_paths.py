# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 2 Infrastructure: Single Canonical Source of Truth for ALL BEJSON_CMS Paths
and Default Media Constants.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Canonical default media asset filenames (stored in resources/default_brand_assets/)
DEFAULT_FEATURED_IMAGE: str = "default_page_image.webp"
DEFAULT_FEED_CARD_LIGHT: str = "feed_img_light.webp"
DEFAULT_FEED_CARD_DARK: str = "feed_img_dark.webp"
DEFAULT_AUTHOR_NAME: str = "boehnenelton2024"
ANONYMOUS_AUTHOR_NAME: str = "Anonymous"


@dataclass(frozen=True)
class CMSPaths:
    """Immutable container of every canonical filesystem path in BEJSON_CMS."""

    project_root: Path
    src_dir: Path
    lib_dir: Path
    web_dir: Path
    config_path: Path
    storage_root: Path
    mfdb_dir: Path
    site_master_dir: Path
    manifest_path: Path
    pages_db_dir: Path
    apps_storage_dir: Path
    assets_dir: Path
    thumbs_dir: Path
    context_dir: Path
    exports_dir: Path
    publish_dir: Path
    tmp_dir: Path
    upload_tmp_dir: Path
    logs_dir: Path
    resources_root: Path
    brand_assets_dir: Path
    templates_dir: Path
    styles_dir: Path
    schema_blueprint_path: Path

    @classmethod
    def from_project_root(cls, project_root: Optional[Path | str] = None) -> "CMSPaths":
        """Build a complete CMSPaths instance anchored at `project_root`."""
        if project_root is None:
            # src/infra/inf_paths.py -> parents[2] is project root
            root = Path(__file__).resolve().parents[2]
        else:
            root = Path(project_root).resolve()

        src_dir = root / "src"
        lib_dir = src_dir / "lib"
        web_dir = src_dir / "web"
        storage_root = root / "storage"
        mfdb_dir = storage_root / "mfdb"
        site_master_dir = mfdb_dir / "site_master"
        assets_dir = mfdb_dir / "assets"
        tmp_dir = storage_root / "tmp"
        resources_root = root / "resources"

        return cls(
            project_root=root,
            src_dir=src_dir,
            lib_dir=lib_dir,
            web_dir=web_dir,
            config_path=root / "config.json",
            storage_root=storage_root,
            mfdb_dir=mfdb_dir,
            site_master_dir=site_master_dir,
            manifest_path=site_master_dir / "104a.mfdb.bejson",
            pages_db_dir=mfdb_dir / "pages_db",
            apps_storage_dir=mfdb_dir / "standalone_apps",
            assets_dir=assets_dir,
            thumbs_dir=assets_dir / "_thumbs",
            context_dir=mfdb_dir / "Context",
            exports_dir=storage_root / "exports",
            publish_dir=storage_root / "builds",
            tmp_dir=tmp_dir,
            upload_tmp_dir=tmp_dir / "html_imports",
            logs_dir=storage_root / "logs",
            resources_root=resources_root,
            brand_assets_dir=resources_root / "default_brand_assets",
            templates_dir=resources_root / "templates",
            styles_dir=resources_root / "styles",
            schema_blueprint_path=resources_root / "schema_blueprint.104a.bejson",
        )

    def ensure_runtime_dirs(self) -> None:
        """Idempotently create all mutable runtime directories."""
        for directory in (
            self.mfdb_dir,
            self.pages_db_dir,
            self.apps_storage_dir,
            self.assets_dir,
            self.thumbs_dir,
            self.context_dir,
            self.exports_dir,
            self.publish_dir,
            self.upload_tmp_dir,
            self.logs_dir,
            self.templates_dir,
            self.styles_dir,
        ):
            os.makedirs(str(directory), exist_ok=True)


def ensure_lib_on_syspath(paths: Optional[CMSPaths] = None) -> Path:
    """Ensure `src/lib` and `src` are present on `sys.path` for heritage imports."""
    resolved = paths or get_default_paths()
    for p in (str(resolved.lib_dir), str(resolved.src_dir)):
        if p not in sys.path:
            sys.path.insert(0, p)
    return resolved.lib_dir


_DEFAULT_PATHS: Optional[CMSPaths] = None


def get_default_paths() -> CMSPaths:
    """Return the process-wide default CMSPaths rooted at this repository."""
    global _DEFAULT_PATHS
    if _DEFAULT_PATHS is None:
        _DEFAULT_PATHS = CMSPaths.from_project_root()
    return _DEFAULT_PATHS
