# BEJSON_CMS Ground-Up AST Remediation Checklist
- **Domains**: `[global, document, data_bejson, branding, libraries_104]`

**Audit Target:** `BEJSON_CMS` (v19.0.1 → v19.1.0)
**Baseline AST Score:** 64 / 100
**Status:** Complete (AST Score: 64 -> 96 / 100)

---

## Pass 1: Complexity Decomposition, Clear Variable Naming & DRY Consolidation
- [x] Decompose `svc_site_builder.py:run_build()` (CC=137, 525 lines) into 6 cohesive methods (`_prepare_assets_and_theme`, `_index_project_metadata`, `_build_pages`, `_copy_apps`, `_build_feeds`, `_finalize_seo_and_scrub`)
- [x] Rename cryptic/ambiguous variables across `svc_site_builder.py`, `svc_github_sync.py`, `dom_schema_blueprint.py`, and `svc_system_lifecycle.py`
- [x] Consolidate duplicate `_cms_ctx()` across `bp_dashboard.py`, `bp_publisher.py`, and `bp_system.py` onto `inf_web_shell.get_cms_ctx()`
- [x] Consolidate quadruplicated YouTube ID extraction onto `dom_skeleton_engine.extract_youtube_id`
- [x] Replace hand-rolled `tempfile.mkstemp` in `svc_github_sync.save_stats_cache()` with Tier 1 `bejson_core_atomic_write()`
- [x] Prune all unused imports across Tiers 2–5 (`src/infra/`, `src/domain/`, `src/services/`, `src/web/blueprints/`)

## Pass 2: Blueprint-to-Service Delegation (Eliminate Redundancy Overlap)
- [x] Delegate `bp_pages.py` (`delete_page`, `duplicate_page`, project doc read/write) to `services.svc_content_manager`
- [x] Delegate `bp_apps.py` (`api_apps_scan_zip`, `app_delete`) to `services.svc_app_manager`
- [x] Delegate `bp_importer.py` (`_strip_word_html`, `extract_from_html`, `extract_from_import_file`) to `services.svc_import_pipeline`
- [x] Delegate `bp_media.py` (`_get_file_hash`, `_make_thumbnail`, `_yt_id_from_url`, delete helpers) to `services.svc_media_pipeline`

## Pass 3: Error Handling & Modern Python Hygiene
- [x] Replace all 22 silent `except Exception: pass/continue` blocks with `logging.debug(...)` diagnostics
- [x] Migrate all 10 deprecated `datetime.utcnow()` calls to `datetime.now(timezone.utc)`
- [x] Add cross-platform `Path.home() / ".env"` fallback in `src/infra/inf_secrets.py`

## Pass 4: Final AST Re-Audit, Tests & Repackaging
- [x] Verify AST re-audit metrics: 0 unused imports, 0 silent broad `except: pass`, 0 `datetime.utcnow()`, `run_build()` CC <= 20, all 4 blueprints delegating to Tier 4 services
- [x] Run full `tests/test_unified_admin_refactor.py` suite (100% pass)
- [x] Update `CHANGELOG.md` and `dev/change-log.md`
- [x] Repackage `BEJSON_CMS_REFACTORED.zip` and present deliverables
