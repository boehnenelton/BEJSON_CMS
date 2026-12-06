# BEJSON_CMS Architectural Refactoring Checklist

**Target System:** `BEJSON_CMS` (Release 18.x / BEJSON 104 / MFDB v1.31)
**Plan Reference:** `Bejson Cms Unified Admin Modular Refactor Plan (1).md`
**Status:** Complete (All 6 Phases Verified)

---

## Phase 1: Foundation Layer (`src/infra/` + `src/domain/dom_schema_blueprint.py` + `src/services/svc_system_lifecycle.py`)
- [x] Create `src/infra/__init__.py`
- [x] Create `src/infra/inf_paths.py` (`CMSPaths` immutable dataclass + default media constants)
- [x] Create `src/infra/inf_config.py` (`config.json` port resolution, `SiteConfig` & `ExternalConfig` accessors)
- [x] Create `src/infra/inf_db_context.py` (Thread-safe singleton `CMSCore` + process-wide `DB_WRITE_LOCK` `RLock`)
- [x] Create `src/infra/inf_secrets.py` (Unified `ENV:` / `secureenv` resolver + `redact_secret()`)
- [x] Create `src/infra/inf_web_shell.py` (Flask auth guard, CSRF/same-origin guard, `R()` shell renderer, breadcrumbs, shared asset helpers)
- [x] Create `src/domain/__init__.py` and `src/domain/dom_schema_blueprint.py` (BEJSON 104a monotonic union-merge, live DB introspection, parity guard)
- [x] Create `src/services/__init__.py` and `src/services/svc_system_lifecycle.py` (`CANONICAL_ENTITY_SPECS`, `init_master_db`, `migrate_db`, seeding, export, `execute_factory_reset`, explicit `bootstrap_on_startup`)
- [x] Update `src/web/BEJSON_CMS_Shared.py` to re-export cleanly from `inf_paths.py` and `inf_web_shell.py`
- [x] **Phase 1 Exit Gate:** Isolated factory-reset & schema parity test passes with zero Flask imports; live `storage/mfdb/` untouched

## Phase 2: Pure Publishing Domain Engines (`src/domain/`)
- [x] Create `src/domain/dom_skeleton_engine.py` (`SkeletonBuilder`, slot discovery/config, tag interpolation `_apply_tags`, home bulletin tags, `_extract_youtube_id`)
- [x] Create `src/domain/dom_theme_engine.py` (Light/Dark CSS defaults, stylesheet listing, theme detection, `ensure_default_stylesheets`)
- [x] Create `src/domain/dom_card_renderer.py` (Feed cards, `feed_img_light.webp` / `feed_img_dark.webp` dynamic title overlays, excerpts, sidebar, nav, ads, related blocks, topical links)
- [x] Create `src/domain/dom_seo_generator.py` (`sitemap.xml`, `robots.txt`, OpenGraph/Twitter meta resolver)
- [x] Create `src/domain/dom_page_renderers.py` (Relocate/clean `BEJSON_CMS_Renderers.py` + keep backward-compatible re-export shim)
- [x] Create `src/domain/dom_diagram_service.py` (Diagram validation & inline SVG rendering wrapper)
- [x] **Phase 2 Exit Gate:** Feed card, skeleton/bulletin, and project page tests run headlessly with zero Flask imports

## Phase 3: Publishing, Preview & Cloudflare Services (`src/services/`)
- [x] Create `src/services/svc_site_builder.py` (`SiteBuildManager` with `RLock`, `BuildOptions`, ring-buffer log, sync `run_build()` & async `start_build_async()`)
- [x] Create `src/services/svc_preview_server.py` (`PreviewServerManager` with `allow_reuse_address`, start/stop/status, `atexit` hook)
- [x] Create `src/services/svc_cloudflare_deploy.py` (`CloudflareDeployManager` using `inf_secrets.py`, shared log bus, async wrangler deploy)
- [x] Update `server_manager.py` to import `SiteBuildManager` and `PreviewServerManager` directly (zero Flask import)
- [x] **Phase 3 Exit Gate:** Isolated static site build into temp dir from copy of `storage/mfdb/` produces valid HTML, `sitemap.xml`, `robots.txt`, `style.css`, and `assets/` (including `feed_img_light.webp` & `feed_img_dark.webp`)

## Phase 4: Merge Publisher UI into Unified Admin (`bp_publisher.py` + `BEJSON_CMS_Admin.py`)
- [x] Create `src/web/blueprints/__init__.py`
- [x] Create `src/web/blueprints/bp_publisher.py` (`publisher_cube`, `url_prefix="/publish"` inside Admin `R()` shell)
- [x] Remove dead-end `/publish` stub from `BEJSON_CMS_Interface.py`
- [x] Refactor `src/web/BEJSON_CMS_Admin.py` to `create_app(paths=None, start_workers=True)` factory registering `publisher_cube`, `app.extensions["cms"]`, unified auth guard, and `atexit` cleanup
- [x] Wire `execute_factory_reset()` to refuse reset while `build_mgr.is_running` or `cf_mgr.is_running` (`409 Conflict`) and auto-stop `preview_mgr` before wiping `storage/builds/`
- [x] Replace `src/web/BEJSON_CMS_Publisher.py` with a thin backward-compatibility shim & deprecation notice
- [x] Update `config.json`, `advanced_launcher.py`, `cms_launcher.sh` to remove duplicate Publisher process & port collision
- [x] **Phase 4 Exit Gate:** Unified Admin app factory wires all routes (`/`, `/publish/*`, `/reset/*`, etc.) under single auth guard with zero route collisions

## Phase 5: Decompose `BEJSON_CMS_Content.py`, `BEJSON_CMS_Media.py`, `BEJSON_CMS_GitHub.py`, `BEJSON_CMS_System.py`, `BEJSON_CMS_Interface.py` & `BEJSON_CMS_FileBrowser.py`
- [x] Create `src/services/svc_content_manager.py` (Atomic 2-part `PageRecord` + `pages_db` CRUD, duplicate, delete, categories, links, authors)
- [x] Create `src/services/svc_app_manager.py` (StandaloneApp ZIP scan, slip-safe extract, CRUD)
- [x] Create `src/services/svc_import_pipeline.py` (HTML/Markdown staging, frontmatter, asset capture, batch import)
- [x] Create `src/services/svc_media_pipeline.py` (Upload queue worker, chunked SHA-256 dedup, PIL thumbnailing, external media CRUD)
- [x] Create `src/services/svc_github_sync.py` (GitHub settings, token via `inf_secrets`, stats cache, repo-to-project import)
- [x] Create thin Tier 5 blueprints in `src/web/blueprints/`:
  - [x] `bp_dashboard.py` (`/`, `/site/nav`, `/site/social`, `/site/ads`)
  - [x] `bp_pages.py` (`/content`, `/pages/*`, `/edit/*`, `/links/*`, `/categories/*`, `/site/authors`)
  - [x] `bp_apps.py` (`/apps/*`, `/api/apps/scan_zip`)
  - [x] `bp_importer.py` (`/import*`, `/api/import/*`)
  - [x] `bp_bks_jobs.py` (`/jobs`, `/api/bks/*`)
  - [x] `bp_media.py` (`/assets/*`, `/api/media/*`)
  - [x] `bp_github.py` (`/github/*`)
  - [x] `bp_system.py` (`/site`, `/export/*`, `/reset`, `/reset/confirm`)
  - [x] `bp_filebrowser.py` (`/fb/*`)
- [x] Update `src/cms-manage.py` to call Tier 4 services directly (zero Flask dependency)
- [x] Convert legacy monoliths (`BEJSON_CMS_Content.py`, `BEJSON_CMS_Media.py`, `BEJSON_CMS_GitHub.py`, `BEJSON_CMS_System.py`, `BEJSON_CMS_Interface.py`, `BEJSON_CMS_FileBrowser.py`) into clean backward-compatible re-export shims
- [x] **Phase 5 Exit Gate:** All blueprints in `src/web/blueprints/` are modular & clean; CLI & services run 100% headlessly without Flask

## Phase 6: Final Hardening, Verification & Documentation
- [x] Static AST layer-enforcement audit: zero `flask` imports in `src/domain/`, `src/services/`, and `src/infra/` (except `inf_web_shell.py`)
- [x] Full automated test suite verification (unit + headless build + factory reset parity + concurrency lock + route wiring + existing tests)
- [x] Update `CHANGELOG.md` and `dev/change-log.md`
- [x] Package final refactored `BEJSON_CMS` archive and present deliverables

## Phase 7: Red Team Security & Integrity Remediations (RT-01 through RT-10)
- [x] **RT-01:** Confined web `output_dir` strictly inside `storage/` (excluding `mfdb/` & root) and allowlisted `stylesheet` against `list_stylesheets()` with `bejson_safe_join`
- [x] **RT-02:** Added SSTI-safe `R_raw()` in `inf_web_shell.py` and migrated all f-string HTML routes (`bp_apps.py`, `bp_importer.py`, `bp_media.py`) off `R()` + fixed `queue_json` placement in `bp_importer.py`
- [x] **RT-03:** Rewrote `bp_github.py` cleanly, eliminating missing imports and split-brain `_SESSION_GITHUB_TOKEN` / `_CACHED_REPO_LIST` globals
- [x] **RT-04:** Added `enforce_same_origin_mutations()` CSRF/same-origin `before_request` guard in `inf_web_shell.py`
- [x] **RT-05:** Enforced slot allowlist in `save_skeleton_config()` / `get_skeleton_config()` and `bejson_safe_join` in `read_skel()`
- [x] **RT-06:** Wired `BEJSON_CMS_Shared.db` to `ContextAwareDBProxy` so all 10 blueprints honor `create_app(paths=...)` isolation
- [x] **RT-07:** Upgraded `_check_auth()` to constant-time `hmac.compare_digest()` and added loopback-only bind guard when default password is active
- [x] **RT-08:** Escaped card/nav/ad HTML fields and added `sanitize_href()` blocking `javascript:`/`data:`/`vbscript:` schemes in `dom_card_renderer.py`
- [x] **RT-09:** Enforced mutual exclusion (`409 Conflict`) between `SiteBuildManager` and `CloudflareDeployManager` in `bp_publisher.py`
- [x] **RT-10:** Enforced preview port bounds (`1024 <= port <= 65535` and `port != admin_port`) in `bp_publisher.py`
- [x] Added automated regression tests for all 10 findings in `tests/test_unified_admin_refactor.py` (13/13 passing)
