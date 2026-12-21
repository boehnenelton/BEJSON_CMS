# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: System Lifecycle, Schema Migration, Seeding,
Exports, and Authoritative Factory Reset.

Pure Python — zero Flask dependency, zero import-time side effects.
Call `bootstrap_on_startup(paths)` explicitly from entry points (`create_app()`,
`cms-manage.py`, etc.).
"""

from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import os
import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from domain.dom_schema_blueprint import (
    load_schema_blueprint_file,
    merge_entity_specs,
    snapshot_live_schema_to_blueprint,
    verify_reset_schema_parity,
)
from infra.inf_db_context import DB_WRITE_LOCK, get_db, reset_db_cache
from infra.inf_paths import (
    ANONYMOUS_AUTHOR_NAME,
    CMSPaths,
    DEFAULT_AUTHOR_NAME,
    ensure_lib_on_syspath,
    get_default_paths,
)

ensure_lib_on_syspath()
import lib_bejson_Core_mfdb_core as MFDBCore  # noqa: E402
from lib_bejson_Core_bejson_core import (  # noqa: E402
    bejson_core_atomic_write,
    bejson_core_get_field_map,
)

THUMBABLE_EXT: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff"})

AI_PROFILE_SCHEMA: dict = {
    "name": "AI_Profile",
    "primary_key": "Name",
    "fields": [
        {"name": "Record_Type_Parent", "type": "string"},
        {"name": "Name", "type": "string"},
        {"name": "Archetype", "type": "string"},
        {"name": "Persona", "type": "string"},
        {"name": "SystemInstruction", "type": "string"},
        {"name": "Active", "type": "boolean"},
        {"name": "MaxResponseTokens", "type": "integer"},
        {"name": "Creativity", "type": "number"},
        {"name": "Tone", "type": "array"},
        {"name": "Formality", "type": "string"},
        {"name": "Verbosity", "type": "string"},
        {"name": "EmotionalExpression_Enabled", "type": "boolean"},
        {"name": "EmotionalExpression_Intensity", "type": "number"},
        {"name": "CodeInterpreter_Enabled", "type": "boolean"},
        {"name": "EphemeralMemory", "type": "boolean"},
        {"name": "CodeParsing_Mode", "type": "string"},
        {"name": "CodeParsing_Languages", "type": "array"},
        {"name": "CodeParsing_StructureValidation", "type": "boolean"},
        {"name": "CodeParsing_VersionControl", "type": "boolean"},
        {"name": "Thinking_Supported", "type": "boolean"},
        {"name": "ForbiddenTopics", "type": "array"},
        {"name": "Avatar_Type", "type": "string"},
        {"name": "Avatar_sourceUrl", "type": "string"},
        {"name": "Avatar_Data", "type": "string"},
    ],
}

# Single canonical source of truth for all 14 site_master entities
CANONICAL_ENTITY_SPECS: list[dict] = [
    {
        "name": "Category",
        "primary_key": "cat_slug",
        "fields": [
            {"name": "cat_name", "type": "string"},
            {"name": "cat_slug", "type": "string"},
        ],
    },
    {
        "name": "PageRecord",
        "primary_key": "page_uuid",
        "fields": [
            {"name": "page_uuid", "type": "string"},
            {"name": "page_title", "type": "string"},
            {"name": "page_slug", "type": "string"},
            {"name": "page_cat_name", "type": "string"},
            {"name": "page_type", "type": "string"},
            {"name": "page_created_at", "type": "string"},
            {"name": "page_external_url", "type": "string"},
            {"name": "page_author_name", "type": "string"},
            {"name": "page_featured_img", "type": "string"},
            {"name": "page_template_key", "type": "string"},
            {"name": "page_featured_video_url", "type": "string"},
            {"name": "page_topical_links", "type": "string"},
            {"name": "page_featured_diagram", "type": "string"},
            {"name": "page_project_uuid", "type": "string"},
        ],
    },
    {
        "name": "StandaloneApp",
        "primary_key": "app_uuid",
        "fields": [
            {"name": "app_uuid", "type": "string"},
            {"name": "app_name", "type": "string"},
            {"name": "app_slug", "type": "string"},
            {"name": "app_description", "type": "string"},
            {"name": "app_entry_file", "type": "string"},
            {"name": "app_featured_img", "type": "string"},
        ],
    },
    {
        "name": "AuthorProfile",
        "primary_key": "author_display_name",
        "fields": [
            {"name": "author_display_name", "type": "string"},
            {"name": "author_bio", "type": "string"},
            {"name": "author_avatar_url", "type": "string"},
        ],
    },
    {
        "name": "AdUnit",
        "primary_key": "ad_uuid",
        "fields": [
            {"name": "ad_uuid", "type": "string"},
            {"name": "ad_name", "type": "string"},
            {"name": "ad_banner_url", "type": "string"},
            {"name": "ad_target_url", "type": "string"},
            {"name": "ad_zone", "type": "string"},
            {"name": "ad_active", "type": "boolean"},
        ],
    },
    {
        "name": "SiteConfig",
        "primary_key": "sys_key",
        "fields": [
            {"name": "sys_key", "type": "string"},
            {"name": "sys_value", "type": "string"},
        ],
    },
    {
        "name": "SocialLink",
        "primary_key": "social_platform_name",
        "fields": [
            {"name": "social_platform_name", "type": "string"},
            {"name": "social_target_url", "type": "string"},
        ],
    },
    {
        "name": "NavLink",
        "primary_key": "nav_display_label",
        "fields": [
            {"name": "nav_display_label", "type": "string"},
            {"name": "nav_target_url", "type": "string"},
        ],
    },
    {
        "name": "MediaAsset",
        "primary_key": "asset_filename",
        "fields": [
            {"name": "asset_filename", "type": "string"},
            {"name": "asset_original_name", "type": "string"},
            {"name": "asset_file_hash", "type": "string"},
            {"name": "asset_file_size", "type": "integer"},
            {"name": "asset_mime_type", "type": "string"},
            {"name": "asset_uploaded_at", "type": "string"},
        ],
    },
    {
        "name": "ExternalMedia",
        "primary_key": "extmedia_uuid",
        "fields": [
            {"name": "extmedia_uuid", "type": "string"},
            {"name": "extmedia_name", "type": "string"},
            {"name": "extmedia_type", "type": "string"},
            {"name": "extmedia_url", "type": "string"},
            {"name": "extmedia_created_at", "type": "string"},
        ],
    },
    AI_PROFILE_SCHEMA,
    {
        "name": "PageVideoMetadata",
        "primary_key": "video_meta_uuid",
        "fields": [
            {"name": "video_meta_uuid", "type": "string"},
            {"name": "page_uuid", "type": "string"},
            {"name": "video_embed_url", "type": "string"},
            {"name": "video_duration", "type": "string"},
            {"name": "video_provider", "type": "string"},
            {"name": "video_transcript_uuid", "type": "string"},
        ],
    },
    {
        "name": "PageDocumentMetadata",
        "primary_key": "doc_meta_uuid",
        "fields": [
            {"name": "doc_meta_uuid", "type": "string"},
            {"name": "page_uuid", "type": "string"},
            {"name": "doc_asset_uuid", "type": "string"},
            {"name": "doc_version", "type": "string"},
            {"name": "doc_file_size", "type": "integer"},
            {"name": "doc_download_rules", "type": "string"},
        ],
    },
    {
        "name": "ExternalConfig",
        "primary_key": "config_key",
        "fields": [
            {"name": "service_name", "type": "string"},
            {"name": "config_key", "type": "string"},
            {"name": "config_val", "type": "string"},
            {"name": "pointer_ref", "type": "string"},
            {"name": "description", "type": "string"},
        ],
    },
]

DEFAULT_SITE_CONFIG: dict[str, str] = {
    "title": "My BEJSON Site",
    "description": "A BEJSON CMS powered site",
    "creator": "Admin",
    "base_url": "https://example.com",
    "github_stats_enabled": "true",
    "github_post_strip_enabled": "true",
}


class ResetBlockedError(RuntimeError):
    """Raised when Factory Reset is refused because a build or deploy is active."""


@dataclass
class FactoryResetResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    parity_issues: list[str] = field(default_factory=list)
    safety_backup_path: Optional[str] = None


def compute_file_sha256(filepath: Path | str) -> str:
    """Compute SHA-256 hex digest of a file in 64KB chunks."""
    h = hashlib.sha256()
    with open(filepath, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_thumbnail(filename: str, paths: Optional[CMSPaths] = None, max_size: tuple[int, int] = (320, 320)) -> Optional[Path]:
    """Generate a JPEG thumbnail inside `paths.thumbs_dir` for an image in `paths.assets_dir`."""
    resolved = paths or get_default_paths()
    src_path = resolved.assets_dir / filename
    if not src_path.exists():
        return None
    if src_path.suffix.lower() not in THUMBABLE_EXT:
        return None
    resolved.thumbs_dir.mkdir(parents=True, exist_ok=True)
    thumb_path = resolved.thumbs_dir / (Path(filename).stem + ".jpg")
    try:
        from PIL import Image

        with Image.open(str(src_path)) as img:
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.thumbnail(max_size)
            img.save(str(thumb_path), "JPEG", quality=82, optimize=True)
        return thumb_path
    except Exception as exc:
        logging.warning("[CMS] Thumbnail generation skipped for %s: %s", filename, exc)
        return None


def init_master_db(paths: Optional[CMSPaths] = None) -> bool:
    """
    Bootstrap a fresh `site_master` MFDB database if the manifest does not exist.
    Union-merges `CANONICAL_ENTITY_SPECS` with the cached `schema_blueprint.104a.bejson`
    so Factory Reset never drops newly added entities or columns.
    Returns True if created, False if already present.
    """
    resolved = paths or get_default_paths()
    with DB_WRITE_LOCK:
        if resolved.manifest_path.exists():
            return False
        resolved.ensure_runtime_dirs()
        entities = merge_entity_specs(
            CANONICAL_ENTITY_SPECS,
            load_schema_blueprint_file(paths=resolved),
        )
        MFDBCore.mfdb_core_create_database(
            root_dir=resolved.site_master_dir,
            db_name="BEJSON CMS Site Master",
            entities=entities,
            db_description="Primary CMS database — pages, categories, authors, ads, config.",
        )
        MFDBCore.mfdb_core_add_entity_record(
            str(resolved.manifest_path), "Category", ["Uncategorized", "uncategorized"]
        )
        reset_db_cache(resolved.manifest_path)
        return True


def migrate_db(paths: Optional[CMSPaths] = None) -> dict[str, list[str]]:
    """
    Add missing entities and append missing columns to existing `site_master`
    entity tables without disturbing positional field ordering.
    """
    resolved = paths or get_default_paths()
    result: dict[str, list[str]] = {"added_entities": [], "field_migrated": []}
    with DB_WRITE_LOCK:
        if not resolved.manifest_path.exists():
            return result

        required = merge_entity_specs(
            CANONICAL_ENTITY_SPECS,
            load_schema_blueprint_file(paths=resolved),
        )
        try:
            with open(resolved.manifest_path, "r", encoding="utf-8") as fh:
                manifest = json.load(fh)

            fmap = bejson_core_get_field_map(manifest) if manifest.get("Fields") else {}
            idx_name = fmap.get("entity_name", 0)
            idx_path = fmap.get("file_path", 1)
            existing = {row[idx_name] for row in manifest.get("Values", []) if isinstance(row, list) and len(row) > idx_name}
            site_dir = resolved.manifest_path.parent

            for spec in required:
                name = spec["name"]
                if name in existing:
                    continue
                fp_rel = f"data/{name.lower()}.bejson"
                abs_path = site_dir / fp_rel
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                entity_doc = {
                    "Format": "BEJSON",
                    "Format_Version": "104",
                    "Format_Creator": "Elton Boehnen",
                    "Parent_Hierarchy": "../104a.mfdb.bejson",
                    "Records_Type": [name],
                    "Fields": spec["fields"],
                    "Values": [],
                }
                bejson_core_atomic_write(str(abs_path), entity_doc)
                manifest["Values"].append([name, fp_rel, None, 0, "1.0", spec.get("primary_key")])
                result["added_entities"].append(name)

            for spec in required:
                name = spec["name"]
                if name not in existing:
                    continue
                entity_row = next(
                    (v for v in manifest["Values"] if isinstance(v, list) and len(v) > max(idx_name, idx_path) and v[idx_name] == name),
                    None,
                )
                if not entity_row:
                    continue
                abs_path = site_dir / entity_row[idx_path]
                if not abs_path.exists():
                    continue
                with open(abs_path, "r", encoding="utf-8") as fh:
                    entity_doc = json.load(fh)
                efmap = bejson_core_get_field_map(entity_doc) if entity_doc.get("Fields") else {}
                missing_fields = [f for f in spec["fields"] if f["name"] not in efmap]
                if not missing_fields:
                    continue
                entity_doc["Fields"] = entity_doc.get("Fields", []) + missing_fields
                entity_doc["Values"] = [row + [None] * len(missing_fields) for row in entity_doc.get("Values", [])]
                bejson_core_atomic_write(str(abs_path), entity_doc)
                result["field_migrated"].append(f"{name}(+{len(missing_fields)} fields)")

            if result["added_entities"]:
                bejson_core_atomic_write(str(resolved.manifest_path), manifest)
                logging.info("[CMS] Migration: added missing entities %s", result["added_entities"])
            if result["field_migrated"]:
                logging.info("[CMS] Migration: backfilled fields %s", result["field_migrated"])
        except Exception as exc:
            logging.warning("[CMS] Migration warning (non-fatal): %s", exc)
    return result


def ensure_uncategorized_category(paths: Optional[CMSPaths] = None) -> None:
    """Guarantee 'Uncategorized' exists as a permanent Category record."""
    db = get_db(paths=paths)
    try:
        existing = db.get_records("Category")
        if not any(c.get("cat_name") == "Uncategorized" for c in existing):
            db.add_record("Category", {"cat_name": "Uncategorized", "cat_slug": "uncategorized"})
    except Exception as exc:
        logging.warning("[CMS] Failed to self-heal Uncategorized category: %s", exc)


def seed_default_site_config(paths: Optional[CMSPaths] = None) -> None:
    """Idempotently seed default SiteConfig keys without overwriting user edits."""
    db = get_db(paths=paths)
    try:
        existing_keys = {c.get("sys_key") for c in db.get_records("SiteConfig")}
        for key, value in DEFAULT_SITE_CONFIG.items():
            if key not in existing_keys:
                db.add_record("SiteConfig", {"sys_key": key, "sys_value": value})
    except Exception as exc:
        logging.warning("[CMS] Failed to seed default SiteConfig: %s", exc)


def seed_default_brand_and_author(paths: Optional[CMSPaths] = None) -> None:
    """
    Idempotently seed default categories (`BEJSON`, `Projects`), brand assets
    from `resources/default_brand_assets/` (including `feed_img_light.webp` and
    `feed_img_dark.webp`), thumbnails, and default author profiles.
    """
    resolved = paths or get_default_paths()
    db = get_db(paths=resolved)
    try:
        db.mount()
        cats = db.get_records("Category")
        if not any(c.get("cat_name") == "BEJSON" for c in cats):
            db.add_record("Category", {"cat_name": "BEJSON", "cat_slug": "bejson"})
        if not any(c.get("cat_name") == "Projects" for c in cats):
            db.add_record("Category", {"cat_name": "Projects", "cat_slug": "projects"})

        seeded_filenames: list[str] = []
        if resolved.brand_assets_dir.exists():
            resolved.assets_dir.mkdir(parents=True, exist_ok=True)
            resolved.thumbs_dir.mkdir(parents=True, exist_ok=True)
            existing_assets = db.get_records("MediaAsset")
            existing_hashes = {a.get("asset_file_hash") for a in existing_assets if a.get("asset_file_hash")}
            existing_filenames = {a.get("asset_filename") for a in existing_assets}
            added_any = False

            for src in sorted(resolved.brand_assets_dir.iterdir()):
                if not src.is_file():
                    continue
                dest = resolved.assets_dir / src.name
                if not dest.exists():
                    shutil.copy2(str(src), str(dest))
                seeded_filenames.append(src.name)
                if src.name in existing_filenames:
                    if src.suffix.lower() in THUMBABLE_EXT:
                        thumb = resolved.thumbs_dir / (src.stem + ".jpg")
                        if not thumb.exists():
                            make_thumbnail(src.name, paths=resolved)
                    continue
                file_hash = compute_file_sha256(dest)
                if file_hash in existing_hashes:
                    continue
                db.add_record(
                    "MediaAsset",
                    {
                        "asset_filename": src.name,
                        "asset_original_name": src.name,
                        "asset_file_hash": file_hash,
                        "asset_file_size": dest.stat().st_size,
                        "asset_mime_type": mimetypes.guess_type(src.name)[0] or "application/octet-stream",
                        "asset_uploaded_at": datetime.now(timezone.utc).isoformat(),
                    },
                    sync_count=False,
                )
                existing_hashes.add(file_hash)
                existing_filenames.add(src.name)
                added_any = True
                if src.suffix.lower() in THUMBABLE_EXT:
                    make_thumbnail(src.name, paths=resolved)

            if added_any:
                db.sync_manifest_count("MediaAsset")

        authors = db.get_records("AuthorProfile")
        if not any(a.get("author_display_name") == DEFAULT_AUTHOR_NAME for a in authors):
            default_avatar = (
                "bejson_brand_3_icon.jpeg"
                if "bejson_brand_3_icon.jpeg" in seeded_filenames
                else (seeded_filenames[0] if seeded_filenames else "")
            )
            db.add_record(
                "AuthorProfile",
                {
                    "author_display_name": DEFAULT_AUTHOR_NAME,
                    "author_bio": "",
                    "author_avatar_url": default_avatar,
                },
            )
        if not any(a.get("author_display_name") == ANONYMOUS_AUTHOR_NAME for a in authors):
            anonymous_avatar = "bejson_brand_3_icon.jpeg" if "bejson_brand_3_icon.jpeg" in seeded_filenames else ""
            db.add_record(
                "AuthorProfile",
                {
                    "author_display_name": ANONYMOUS_AUTHOR_NAME,
                    "author_bio": "Unattributed posts.",
                    "author_avatar_url": anonymous_avatar,
                },
            )
    except Exception as exc:
        logging.warning("[CMS] Failed to seed default brand/author content: %s", exc)


def bootstrap_on_startup(paths: Optional[CMSPaths] = None) -> list[dict]:
    """
    Explicit startup bootstrap sequence:
    init_master_db -> migrate_db -> ensure_uncategorized -> seed_config ->
    seed_brand_and_author -> snapshot_live_schema_to_blueprint.
    """
    resolved = paths or get_default_paths()
    resolved.ensure_runtime_dirs()
    init_master_db(paths=resolved)
    migrate_db(paths=resolved)
    ensure_uncategorized_category(paths=resolved)
    seed_default_site_config(paths=resolved)
    seed_default_brand_and_author(paths=resolved)
    return snapshot_live_schema_to_blueprint(paths=resolved)


def export_db_snapshot(paths: Optional[CMSPaths] = None) -> Optional[Path]:
    """Return path to the master MFDB manifest if present."""
    resolved = paths or get_default_paths()
    return resolved.manifest_path if resolved.manifest_path.exists() else None


def export_assets_zip(paths: Optional[CMSPaths] = None, filename: str = "assets_export.zip") -> Path:
    """Create a ZIP archive of `paths.assets_dir` inside `paths.exports_dir`."""
    resolved = paths or get_default_paths()
    resolved.exports_dir.mkdir(parents=True, exist_ok=True)
    zip_path = resolved.exports_dir / filename
    with zipfile.ZipFile(str(zip_path), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if resolved.assets_dir.exists():
            for entry in sorted(resolved.assets_dir.iterdir()):
                if entry.is_file():
                    zf.write(str(entry), entry.name)
    return zip_path


def execute_factory_reset(
    paths: Optional[CMSPaths] = None,
    take_safety_backup: bool = False,
    is_busy_fn: Optional[Callable[[], bool]] = None,
    stop_preview_fn: Optional[Callable[[], None]] = None,
) -> FactoryResetResult:
    """
    Authoritative, thread-safe Factory Reset:
    1. Refuses to run (raises `ResetBlockedError`) if a build or Cloudflare deploy is active.
    2. Snapshots the live DB schema to `resources/schema_blueprint.104a.bejson`.
    3. Stops any running preview HTTP server cleanly before wiping `storage/builds/`.
    4. Optionally writes a safety backup ZIP before wiping.
    5. Wipes `mfdb/`, `builds/`, `exports/`, `tmp/html_imports/`, re-creates clean
       skeleton dirs, re-bootstraps + seeds, and runs `verify_reset_schema_parity()`.
    """
    resolved = paths or get_default_paths()

    if is_busy_fn is not None and is_busy_fn():
        raise ResetBlockedError("Cannot perform Factory Reset while a static site build or Cloudflare deploy is running.")

    with DB_WRITE_LOCK:
        if is_busy_fn is not None and is_busy_fn():
            raise ResetBlockedError("Cannot perform Factory Reset while a static site build or Cloudflare deploy is running.")

        if stop_preview_fn is not None:
            try:
                stop_preview_fn()
            except Exception as exc:
                logging.warning("[CMS] Warning stopping preview server before reset: %s", exc)

        errors: list[str] = []
        safety_backup: Optional[str] = None

        pre_wipe_blueprint = snapshot_live_schema_to_blueprint(paths=resolved)

        if take_safety_backup and resolved.mfdb_dir.exists():
            try:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                backup_dir = resolved.storage_root / "safety_backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                backup_zip = backup_dir / f"pre_reset_{stamp}.zip"
                with zipfile.ZipFile(str(backup_zip), "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for root_str, _dirs, files in os.walk(str(resolved.mfdb_dir)):
                        for fname in files:
                            full = Path(root_str) / fname
                            zf.write(str(full), str(full.relative_to(resolved.mfdb_dir)))
                safety_backup = str(backup_zip)
            except Exception as exc:
                errors.append(f"Safety backup warning: {exc}")

        for target in (resolved.mfdb_dir, resolved.publish_dir, resolved.exports_dir, resolved.upload_tmp_dir):
            if target.exists():
                try:
                    shutil.rmtree(str(target))
                except Exception as exc:
                    errors.append(str(exc))

        resolved.ensure_runtime_dirs()
        reset_db_cache(resolved.manifest_path)

        init_master_db(paths=resolved)
        migrate_db(paths=resolved)
        ensure_uncategorized_category(paths=resolved)
        seed_default_site_config(paths=resolved)
        seed_default_brand_and_author(paths=resolved)

        try:
            from lib_bejson_CMS_bks_blog_jobs import cms_bks_bootstrap

            cms_bks_bootstrap(resolved.project_root)
        except Exception as exc:
            logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
        parity_issues = verify_reset_schema_parity(pre_wipe_blueprint, paths=resolved)
        if parity_issues:
            errors.extend(parity_issues)
        snapshot_live_schema_to_blueprint(paths=resolved)

        return FactoryResetResult(
            ok=(len(errors) == 0),
            errors=errors,
            parity_issues=parity_issues,
            safety_backup_path=safety_backup,
        )
