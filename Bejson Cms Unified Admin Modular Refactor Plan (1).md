# BEJSON_CMS Architectural Refactoring Plan: Unified Admin Flask App & Anatomical Backend Decomposition

**Target System:** `BEJSON_CMS` (Release 18.x / BEJSON 104 / MFDB v1.31)  
**Author / Owner:** Elton Boehnen  
**Plan Date:** 2026-12-05  
**Scope:** Merge `BEJSON_CMS_Publisher.py` into the primary `BEJSON_CMS_Admin.py` Flask dashboard and anatomically decompose all monolithic backend, rendering, publishing, deployment, and content-management logic into clean, single-responsibility modular components under strict Separation of Concerns (SoC).

---

## 1. Executive Summary & Architectural Diagnosis

### 1.1 Current State Forensics (Verified Codebase Metrics)

A static audit of `src/web/` and the root launcher scripts reveals severe architectural gravity concentrated in four monolithic web modules, alongside fragmented multi-process Flask hosting:

| Current Module | Lines | Size | Flask Hosting Model | Primary Concerns Tangled Together |
| --- | ---: | ---: | --- | --- |
| `src/web/BEJSON_CMS_Publisher.py` | 3,143 | 160.5 KB | Standalone Flask app (port `5001`, bumped to `5011`) | Static site build engine, skeleton templates, CSS theme defaults, feed/card/overlay HTML builders, SEO/sitemap generator, preview HTTP server, Cloudflare Pages CLI deploy, build log streaming, duplicate admin HTML shell, duplicate Factory Reset routes |
| `src/web/BEJSON_CMS_Content.py` | 3,125 | 176.6 KB | Blueprint (`content_cube`) on Admin | Pages CRUD, Categories CRUD, External Links, Authors CRUD, Standalone Apps ZIP ingest/serving, HTML/Markdown bulk importer, BKS 4-part AI blog job orchestration |
| `src/web/BEJSON_CMS_PageEditor.py` | 2,985 | 126.7 KB | Standalone Flask app (port `5003`) | Block/code/gallery/video editor UI, direct MFDB page writes, media listing APIs, topical links modal & API |
| `src/web/BEJSON_CMS_ProfileManager.py` | 1,871 | 87.0 KB | Standalone Flask app (port `5004`) | 24-field `AI_Profile` CRUD, avatar sanitization, AuthorProfile sync, built-in persona seeding |
| `src/web/BEJSON_CMS_Media.py` | 976 | 50.3 KB | Blueprint (`media_cube`) on Admin | Local asset upload queue/worker, SHA-256 deduplication, PIL thumbnailing, external media CRUD, BEJSON diagram validation/preview |
| `src/web/BEJSON_CMS_APIPublisher.py` | 941 | 34.6 KB | Standalone Flask app | Blogger & Substack API sync, cross-platform lineage correlation, secureenv token lookup, standalone dashboard |
| `src/web/BEJSON_CMS_Shared.py` | 867 | 45.6 KB | Shared module | Path constants, auth guard, Jinja/HTML shell `R()`, breadcrumbs, shared asset serving, port config |
| `src/web/BEJSON_CMS_System.py` | 839 | 37.9 KB | Blueprint (`system_cube`) on Admin | `site_master` bootstrap, `_migrate_db()`, BEJSON 104a Schema Blueprint Cache & parity guard, SiteConfig UI, DB/asset ZIP export, Factory Reset |
| `src/web/BEJSON_CMS_FileBrowser.py` | 648 | 27.5 KB | Blueprint (`filebrowser_cube`, `/fb`) | Sandboxed filesystem roots, directory listing, chunked copy, thumbnail cache |
| `src/web/BEJSON_CMS_GitHub.py` | 400 | 18.6 KB | Blueprint (`github_cube`) on Admin | GitHub token resolution, repo stats cache, repo import into Project pages |
| `src/web/BEJSON_CMS_Renderers.py` | 367 | 19.2 KB | Pure library (no routes) | Strategy renderers (`StandardPageRenderer`, `VideoPageRenderer`, `DocumentPageRenderer`, `ProjectPageRenderer`, `render_project_link_strip`) |
| `src/web/BEJSON_CMS_Interface.py` | 345 | 20.6 KB | Blueprint (`interface_cube`) on Admin | Dashboard home (`/`), NavLink CRUD, SocialLink CRUD, AdUnit CRUD, dead-end `/publish` stub linking to port `5001`/`5011` |
| `src/web/BEJSON_CMS_Admin.py` | 78 | 3.0 KB | Primary Flask host (port `5001`) | Thin blueprint shell registering 6 blueprints + auth guard + 404 handler |

### 1.2 Why the Split Publisher Architecture Hurts Reliability & Velocity

1. **Port Collision & Split-Brain UX:** Both `admin_port` and `publisher_port` default to `5001` in `config.json`. Launching both requires `advanced_launcher.py` to auto-bump Publisher by `+10` (`5011`), while `BEJSON_CMS_Interface.py`'s `/publish` page merely renders a static link (`http://localhost:{PUBLISHER_PORT}/`) that fails whenever the second process isn't running.
2. **Duplicated Critical Infrastructure:** `BEJSON_CMS_Publisher.py` duplicates its own HTML chrome (`_page()`), its own path constants (`PROJECT_ROOT`, `MFDB_DIR`, `ASSETS_SRC`), its own `DEFAULT_FEATURED_IMAGE` constant, its own `db = CMSCore(...)` instance, and its own `/reset` + `/reset/confirm` routes. Every time Admin evolves (e.g., Factory Reset schema seeding or auth hardening), Publisher drifts behind—exactly as our factory-reset audit exposed.
3. **Zero Reusability Across CLI & Web:** `src/cms-manage.py` and `server_manager.py` cannot cleanly invoke static site builds, Cloudflare deploys, or theme/skeleton operations without importing a 3,143-line Flask file (`BEJSON_CMS_Publisher.py`) that binds routes and mutates module-level `_state` at import time.
4. **Testing Friction:** Importing `BEJSON_CMS_Publisher.py` or `BEJSON_CMS_System.py` in unit tests triggers Flask/Werkzeug imports, side-effecting directory creation, and database bootstrapping at module load time—making fast, deterministic, headless unit tests painful to maintain.

### 1.3 Target North Star

- **One Primary Admin Flask Application (`src/web/BEJSON_CMS_Admin.py` on port `5001`):** Hosts the entire CMS dashboard, including the **full Publisher UI** directly under `/publish/*` inside the unified Admin shell (`R()`), with unified authentication (`register_auth_guard(app)`), unified navigation, and a single authoritative Factory Reset (`/reset`).
- **Anatomically Decomposed 6-Tier Backend (`src/lib/` + `src/services/` + `src/web/blueprints/`):** Every business capability (static site build pipeline, skeleton registry, CSS theme engine, feed/card/overlay renderer, preview HTTP server, Cloudflare deploy, content CRUD, media pipeline, GitHub sync, BKS jobs, schema lifecycle) lives in pure, Flask-free Python modules that can be imported identically by the Flask blueprints, `src/cms-manage.py`, `server_manager.py`, and headless unit tests.
- **Zero Data / Storage / Export Regressions:** `storage/mfdb/`, `storage/builds/`, `resources/default_brand_assets/` (`feed_img_light.webp`, `feed_img_dark.webp`), and `resources/schema_blueprint.104a.bejson` remain 100% compatible with zero destructive schema changes.

---

## 2. Target 6-Tier Layered Architecture

Every file in the refactored `BEJSON_CMS` maps strictly to one architectural tier. **Dependency flow is strictly downward** (Tier 6 → Tier 5 → Tier 4 → Tier 3 → Tier 2 → Tier 1). Lower tiers must **never** import Flask, `request`, `session`, `flash`, or any web blueprint.

```text
Tier 6: Entry Points & Launchers
  ├── src/web/BEJSON_CMS_Admin.py        (Single primary Flask app factory & server runner)
  ├── src/cms-manage.py                  (CLI management interface calling Tier 4 Services)
  ├── server_manager.py                  (Headless build & preview daemon calling Tier 4 Services)
  ├── advanced_launcher.py               (Simplified single-admin launcher + optional legacy tools)
  └── pydroid_start.py                   (Android/Pydroid3 thin entry wrapper)

Tier 5: Web Presentation & Thin Flask Blueprints (src/web/blueprints/)
  ├── bp_dashboard.py                    (Home /, /site/nav, /site/social, /site/ads)
  ├── bp_publisher.py                    (Merged Publisher UI: /publish, /publish/build, /publish/log,
  │                                       /publish/skeletons/save, /publish/regen, /publish/server/*,
  │                                       /publish/cloudflare)
  ├── bp_pages.py                        (/content, /pages/*, /edit/*, /links/*, /categories/*, /site/authors)
  ├── bp_apps.py                         (/apps/*, /api/apps/scan_zip)
  ├── bp_importer.py                     (/import, /import/preview, /import/confirm, /api/import/process_item)
  ├── bp_bks_jobs.py                     (/jobs, /api/bks/*)
  ├── bp_media.py                        (/assets/*, /api/media/*)
  ├── bp_github.py                       (/github/*)
  ├── bp_system.py                       (/site, /export/*, /reset, /reset/confirm — sole reset authority)
  ├── bp_filebrowser.py                  (/fb/*)
  └── [Phase 2 Optional Mounts]
      ├── bp_page_editor.py              (Optional /editor/* mount of PageEditor)
      ├── bp_profiles.py                 (Optional /profiles/* mount of ProfileManager)
      └── bp_api_publisher.py            (Optional /syndication/* mount of APIPublisher)

Tier 4: Application Services & Orchestrators (src/services/)
  ├── svc_site_builder.py                (Static site build orchestrator: build_site(), build state/log bus)
  ├── svc_cloudflare_deploy.py           (Cloudflare Pages config, secureenv lookup, wrangler runner)
  ├── svc_preview_server.py              (Managed local HTTP preview server lifecycle)
  ├── svc_content_manager.py             (PageRecord + pages_db atomic 2-part CRUD, duplicate, delete)
  ├── svc_app_manager.py                 (StandaloneApp ZIP scan, extract, validate, CRUD)
  ├── svc_media_pipeline.py              (Upload queue worker, SHA-256 dedup, PIL thumbnailing, external media)
  ├── svc_import_pipeline.py             (HTML/Markdown ingestion, asset capture, batch import)
  ├── svc_github_sync.py                 (GitHub API client, stats cache, repo-to-project import)
  ├── svc_system_lifecycle.py            (init_master_db, _migrate_db, blueprint cache, seeding, factory_reset)
  └── svc_syndication.py                 (Blogger/Substack lineage & sync extracted from APIPublisher)

Tier 3: Pure Domain Engines & Renderers (src/domain/)
  ├── dom_skeleton_engine.py             (SkeletonBuilder, slot discovery, tag interpolation _apply_tags)
  ├── dom_theme_engine.py                (Light/Dark CSS defaults, stylesheet listing, theme detection)
  ├── dom_card_renderer.py               (Feed cards, feed_img_light/dark dynamic title overlays, excerpts,
  │                                       sidebar, nav, ads, related blocks, topical links)
  ├── dom_page_renderers.py              (Moved/cleaned from BEJSON_CMS_Renderers.py: Standard/Video/Doc/Project)
  ├── dom_seo_generator.py               (sitemap.xml, robots.txt, OpenGraph/Twitter meta resolver)
  ├── dom_schema_blueprint.py            (BEJSON 104a monotonic union-merge, live DB introspection, parity guard)
  └── dom_diagram_service.py             (Diagram validation & inline SVG rendering wrapper)

Tier 2: Persistence & Infrastructure Adapters (src/infra/)
  ├── inf_paths.py                       (Single canonical source of truth for ALL paths & constants)
  ├── inf_config.py                      (config.json port resolution, SiteConfig & ExternalConfig accessors)
  ├── inf_db_context.py                  (Thread-safe singleton CMSCore + MFDB write lock / mutex)
  ├── inf_secrets.py                     (Unified secureenv / ENV: pointer resolution — zero duplicate code)
  └── inf_web_shell.py                   (Flask auth guard, CSRF/same-origin guard, R() shell renderer, breadcrumbs)

Tier 1: Core Libraries (src/lib/ — Unchanged Heritage BEJSON / MFDB / Writing / AI Families)
  ├── lib_bejson_Core_*                  (BEJSON 104/104a/104db, MFDB, path guard, atomic write, field_map)
  ├── lib_bejson_CMS_*                   (cms_core, cms_ports, md2html, taxonomy, diagrams, bks_blog_jobs, feed_generator)
  ├── lib_bejson_Writing_*               (BKS-1 book engine)
  └── lib_bejson_AI_*                    (AI gateway & profiles)
```

---

## 3. Anatomical Breakdown of `BEJSON_CMS_Publisher.py` (3,143 Lines → 8 Clean Modules)

This is the centerpiece of the refactor. Every single class, constant, helper, and route inside `src/web/BEJSON_CMS_Publisher.py` has an exact destination with zero orphan logic:

### 3.1 Function-by-Function Extraction Map

| Current Symbol(s) in `BEJSON_CMS_Publisher.py` | Approx. Lines | Target Module | Target Tier | Refactoring Notes |
| --- | --- | --- | --- | --- |
| `PROJECT_ROOT`, `STORAGE_ROOT`, `MFDB_DIR`, `MANIFEST_PATH`, `PAGES_DB_DIR`, `APPS_STORAGE`, `ASSETS_SRC`, `EXPORTS_DIR`, `DEFAULT_OUT_DIR`, `RESOURCES_ROOT`, `DEFAULT_BRAND_ASSETS_DIR`, `SKEL_DIR`, `STYLESHEETS_DIR`, `DEFAULT_FEATURED_IMAGE`, `DEFAULT_FEED_CARD_LIGHT`, `DEFAULT_FEED_CARD_DARK` | 80–115 | `src/infra/inf_paths.py` | Tier 2 | Eliminate 100% duplication with `BEJSON_CMS_Shared.py` and `BEJSON_CMS_System.py`. Single immutable `CMSPaths` dataclass. |
| `resolve_secure_secret()`, `get_cloudflare_config()` | 116–225 | `src/infra/inf_secrets.py` + `src/services/svc_cloudflare_deploy.py` | Tier 2 / 4 | Unify secret resolution with `BEJSON_CMS_GitHub.py` and `BEJSON_CMS_APIPublisher.py`. Never log raw tokens. |
| `SkeletonBuilder`, `_list_slot_skeleton_options()`, `_get_skeleton_config()`, `_save_skeleton_config()`, `_apply_tags()`, `_read_skel()`, `_build_home_bulletin_tags()`, `_extract_youtube_id()` | 270–980 | `src/domain/dom_skeleton_engine.py` | Tier 3 | Pure functions taking `skel_dir` & `site_conf` as explicit arguments (zero global `_state` coupling). |
| `_LIGHT_ROOT`, `_DARK_ROOT`, `_CSS_SHARED`, `_write_default_stylesheets()`, `_list_stylesheets()` | 984–1185 | `src/domain/dom_theme_engine.py` | Tier 3 | Move default CSS templates out of Python string literals into `resources/styles/light.css` & `dark.css` (keep minimal fallback only if missing). |
| `_get_sidebar_html()`, `_get_apps_nav_html()`, `_get_projects_nav_html()`, `_get_custom_nav_html()`, `_generate_horizontal_category_bar()`, `_generate_excerpt()`, `_is_dark_theme()`, `_get_theme_default_card()`, `_is_missing_or_default_image()`, `_escape_overlay_text()`, `_render_default_overlay_card_media()`, `_generate_card_html()`, `_generate_ad_block()`, `_generate_related_block()`, `_generate_topical_links_block()` | 1186–1460 | `src/domain/dom_card_renderer.py` | Tier 3 | Pure deterministic HTML builders. `theme_stylesheet` passed explicitly everywhere—zero implicit `_state` reads. Guarantees `feed_img_light.webp` & `feed_img_dark.webp` dynamic overlays work identically in CLI & Web builds. |
| `_write_sitemap_and_robots()` | 1309–1356 | `src/domain/dom_seo_generator.py` | Tier 3 | Pure generator taking `output_dir`, `base_url`, `feed_items`, `categories`. |
| `_execute()`, `_state`, `_log()`, background build thread runner | 1550–2120 | `src/services/svc_site_builder.py` | Tier 4 | Encapsulate `_state` inside a thread-safe `SiteBuildManager` class with a `threading.Lock`, structured ring-buffer log, explicit `BuildOptions` dataclass (`output_dir`, `stylesheet`, `base_url_override`), and synchronous `run_build()` for CLI + async `start_build_async()` for Web. |
| `Handler`, `_start_preview()`, `_stop_preview()`, preview port management | 2121–2180 | `src/services/svc_preview_server.py` | Tier 4 | Encapsulate in `PreviewServerManager` class with clean `start(directory, port)`, `stop()`, `status()`, and `atexit` shutdown hook so preview sockets never leak on Admin restart. |
| `deploy_cloudflare()`, Wrangler subprocess runner | 3009–3098 | `src/services/svc_cloudflare_deploy.py` | Tier 4 | Encapsulate in `CloudflareDeployManager` sharing the same structured job log stream as `SiteBuildManager`. |
| Standalone HTML shell (`_page()`, `#sb-overlay`, CSS), `/`, `/reset`, `/reset/confirm` | 2137–2320, 2910–3003 | **DELETED** | N/A | Replaced 100% by `inf_web_shell.py` (`R()`) and `bp_system.py` (`/reset`). Eliminates ~450 lines of dead duplicated UI and duplicate reset code. |
| `/publish`, `/publish/skeletons/save`, `/publish/build`, `/publish/log`, `/publish/server/start`, `/publish/server/stop`, `/publish/regen`, `/publish/cloudflare` | 2321–2909 | `src/web/blueprints/bp_publisher.py` | Tier 5 | Thin Flask blueprint (`publisher_cube`, `url_prefix="/publish"`) rendering inside Admin's `R()` shell and delegating all work to Tier 4 services. |

### 3.2 Merged Publisher UI Inside Admin Dashboard (`/publish`)

When the user clicks **Publish** in the Admin sidebar (previously a stub in `BEJSON_CMS_Interface.py` lines 311–343):

1. **Unified Route Ownership:**
   - Remove `publish_interface()` from `BEJSON_CMS_Interface.py`.
   - Register `publisher_cube` (`url_prefix="/publish"`) directly in `BEJSON_CMS_Admin.py`.
   - All routes inherit Admin's single `register_auth_guard(app)` automatically—no unauthenticated second port, no port-bumping, no "connection refused" errors.
2. **Route Contract Map (100% Backwards-Compatible URLs):**

| Endpoint | Method | Handler (`bp_publisher.py`) | Tier 4 Service Call | UI Behavior |
| --- | --- | --- | --- | --- |
| `/publish` | `GET` | `publish_dashboard()` | `build_mgr.get_status()`, `preview_mgr.status()`, `theme_engine.list_stylesheets()`, `skeleton_engine.get_config()` | Full Publisher workspace rendered inside Admin `R()` chrome: Build Controls, Theme Selector (`light.css` / `dark.css`), Skeleton Slot Manager, Live Preview toggle, Cloudflare Deploy card, Export DB/Assets shortcuts, Live Build Log console |
| `/publish/build` | `POST` | `publish_build()` | `build_mgr.start_build_async(stylesheet, output_dir)` | Starts background static build; returns JSON `{started: true}` for AJAX or redirects to `/publish` |
| `/publish/log` | `GET` | `publish_log()` | `build_mgr.get_log_snapshot()` | JSON `{running, deploy_running, lines, last_build_iso, built_exists}` polled by the UI log viewer |
| `/publish/skeletons/save` | `POST` | `publish_save_skeletons()` | `skeleton_engine.save_config(db, form_data)` | Saves active home/article/category/apps/projects/author skeletons & home bulletin settings |
| `/publish/regen` | `POST` | `publish_regen_defaults()` | `skeleton_engine.regenerate_defaults()`, `theme_engine.ensure_default_stylesheets()` | Regenerates missing default skeletons/stylesheets without overwriting custom themes unless forced |
| `/publish/server/start` | `POST` | `publish_preview_start()` | `preview_mgr.start(PUBLISH_DIR, port)` | Starts local static preview server on dedicated preview port (e.g., `8000`) |
| `/publish/server/stop` | `POST` | `publish_preview_stop()` | `preview_mgr.stop()` | Stops local static preview server cleanly |
| `/publish/cloudflare` | `POST` | `publish_cloudflare_deploy()` | `cf_mgr.start_deploy_async(project_name, PUBLISH_DIR)` | Runs `wrangler pages deploy` asynchronously with live log streaming into `/publish/log` |

3. **Eliminating the Legacy Standalone `BEJSON_CMS_Publisher.py` Entry Point:**
   - Replace `src/web/BEJSON_CMS_Publisher.py` with a thin 30-line backward-compatibility shim (or deprecate it cleanly) that exposes `deploy_cloudflare()` and `_generate_card_html()` re-exports for any legacy scripts/tests while printing a deprecation notice if launched directly—directing users to `http://localhost:5001/publish`.

---

## 4. Anatomical Decomposition of Remaining Monoliths

Merging Publisher into Admin is only half the win. To prevent `BEJSON_CMS_Admin.py` from merely hosting a collection of 3,000-line blueprints, the remaining heavyweight modules must be decomposed along domain boundaries.

### 4.1 Decomposing `BEJSON_CMS_Content.py` (3,125 Lines, 40 Routes → 4 Blueprints + 4 Services)

Currently `BEJSON_CMS_Content.py` combines four completely unrelated subsystems into one 176 KB file. Split it cleanly into:

1. **Pages, Links, Categories & Authors (`bp_pages.py` + `svc_content_manager.py`)**
   - Routes: `/content`, `/pages`, `/pages/new`, `/edit/<page_uuid>`, `/pages/delete/<page_uuid>`, `/pages/duplicate/<page_uuid>`, `/api/md2html`, `/links`, `/links/new`, `/categories`, `/categories/add`, `/categories/delete/<name>`, `/site/authors`.
   - Service (`svc_content_manager.py`): Owns the **two-part atomic page write** (`PageRecord` row in `site_master` + JSON body in `storage/mfdb/pages_db/<uuid>.json`), slug generation/deduplication, `page_project_uuid` referential validation, page duplication, and cascading cleanup on delete.
   - Reused by: `bp_pages.py`, `BEJSON_CMS_PageEditor.py`, `svc_github_sync.py`, `svc_import_pipeline.py`, and `src/cms-manage.py`—eliminating 4 separate copies of two-part page write logic!

2. **Standalone Apps Manager (`bp_apps.py` + `svc_app_manager.py`)**
   - Routes: `/apps`, `/apps/new`, `/apps/edit/<app_uuid>`, `/api/apps/scan_zip`, `/apps/delete/<app_uuid>`, `/apps/view/<app_uuid>`, `/apps/view/<app_uuid>/<path:filename>`.
   - Service (`svc_app_manager.py`): Owns ZIP slip protection (`bejson_safe_join`), entry HTML file detection, `storage/mfdb/standalone_apps/<uuid>/` extraction, and `StandaloneApp` entity CRUD.

3. **HTML / Markdown Bulk Importer (`bp_importer.py` + `svc_import_pipeline.py`)**
   - Routes: `/import`, `/import/preview`, `/import/confirm`, `/api/import/process_item`.
   - Service (`svc_import_pipeline.py`): Owns `storage/tmp/html_imports/` staging, frontmatter extraction, Markdown-to-HTML conversion (`lib_bejson_CMS_md2html`), featured image discovery, and transactional handoff to `svc_content_manager.create_page()`.

4. **BKS 4-Part AI Blog Jobs (`bp_bks_jobs.py`)**
   - Routes: `/jobs`, `/api/bks/bootstrap`, `/api/bks/context_files*`, `/api/bks/job/<job_slug>`, `/api/bks/create_plan`, `/api/bks/update_plan`, `/api/bks/execute_part`, `/api/bks/execute_all`, and publish-to-CMS action.
   - Delegates directly to the existing `src/lib/lib_bejson_CMS_bks_blog_jobs.py` (Tier 1) and hands off finished articles to `svc_content_manager.create_page()`.

### 4.2 Decomposing `BEJSON_CMS_Media.py` (976 Lines → `bp_media.py` + `svc_media_pipeline.py`)

- **`src/services/svc_media_pipeline.py` (Tier 4):**
  - Owns `_asset_process_queue`, background `_asset_worker` thread, `_get_file_hash()` (chunked SHA-256), `_make_thumbnail()` (with guaranteed `THUMBS_DIR.mkdir(parents=True, exist_ok=True)`), `_THUMBABLE_EXT`, `register_uploaded_asset()`, `delete_asset_with_thumb()`, `replace_asset()`, `rename_asset()`, and `ExternalMedia` CRUD.
  - Pure Python, zero Flask imports—allowing `svc_system_lifecycle.py` (factory reset seeding) and `src/cms-manage.py` to call `svc_media_pipeline.make_thumbnail()` and `svc_media_pipeline.compute_sha256()` directly without ever importing a Flask Blueprint!
- **`src/web/blueprints/bp_media.py` (Tier 5):**
  - Thin HTTP layer (~300 lines) for `/assets/*` and `/api/media/*`, delegating all file I/O, hashing, thumbnailing, and diagram validation to `svc_media_pipeline` and `dom_diagram_service`.

### 4.3 Decomposing `BEJSON_CMS_System.py` (839 Lines → `bp_system.py` + `svc_system_lifecycle.py` + `dom_schema_blueprint.py`)

- **`src/domain/dom_schema_blueprint.py` (Tier 3):**
  - Houses the BEJSON 104a Schema Blueprint Cache & Anti-Regression Guard: `_merge_entity_specs()`, `_read_live_db_schemas()`, `_load_schema_blueprint_file()`, `snapshot_live_schema_to_blueprint()`, `verify_reset_schema_parity()`.
  - Pure domain logic with zero Flask imports and zero import-time side effects.
- **`src/services/svc_system_lifecycle.py` (Tier 4):**
  - Houses `CANONICAL_ENTITY_SPECS` (single source of truth for all 14 `site_master` entities, including `PageRecord.page_project_uuid` and `ExternalConfig`), `init_master_db()`, `migrate_db()`, `ensure_uncategorized_category()`, `seed_default_site_config()`, `seed_default_brand_and_author()`, `export_db_snapshot()`, `export_assets_zip()`, and **`execute_factory_reset(take_safety_backup=False)`**.
  - **Critical Improvement — Explicit Initialization Instead of Import-Time Side Effects:** Remove the module-bottom side effects (`init_master_db(); _migrate_db(); ...`) from import time. Call `svc_system_lifecycle.bootstrap_on_startup()` explicitly inside `BEJSON_CMS_Admin.create_app()` and `cms-manage.py`. This eliminates accidental DB mutations during unit tests and CLI inspections.
- **`src/web/blueprints/bp_system.py` (Tier 5):**
  - Thin routes for `/site`, `/export/db`, `/export/assets`, `/reset`, and `/reset/confirm`. **The single authoritative Web Factory Reset endpoint.**

### 4.4 Decomposing `BEJSON_CMS_GitHub.py` (400 Lines → `bp_github.py` + `svc_github_sync.py`)

- **`src/services/svc_github_sync.py` (Tier 4):** `get_github_settings()`, `save_github_settings()`, `resolve_github_token()` (via `inf_secrets.py`), `check_connectivity()`, `extract_github_owner_repo()`, `load_stats_cache()`, `save_stats_cache()`, `fetch_github_repo_stats()`, `get_repo_stats_with_fallback()`, and `import_repo_as_project_page()` (calling `svc_content_manager`).
- **`src/web/blueprints/bp_github.py` (Tier 5):** Thin 5-route UI layer (`/github/*`).

### 4.5 Future Consolidation Path for Secondary Standalone Apps (Phase 2)

Once the core Admin + Publisher merge is rock-solid, the three remaining standalone Flask apps can optionally be mounted as blueprints under the same `BEJSON_CMS_Admin.py` app factory (keeping zero-port-collision single-process execution):

| Secondary App | Current Port | Target Blueprint Prefix | Extracted Tier 4 Service |
| --- | --- | --- | --- |
| `BEJSON_CMS_PageEditor.py` (2,985 lines) | `5003` | `/editor/*` (`bp_page_editor.py`) | Reuses `svc_content_manager.py` & `svc_media_pipeline.py` directly |
| `BEJSON_CMS_ProfileManager.py` (1,871 lines) | `5004` | `/profiles/*` (`bp_profiles.py`) | `svc_profile_manager.py` (24-field `AI_Profile` CRUD, avatar sanitizer, author sync) |
| `BEJSON_CMS_APIPublisher.py` (941 lines) | Dynamic | `/syndication/*` (`bp_api_publisher.py`) | `svc_syndication.py` (Blogger/Substack API readers + lineage correlator) |

---

## 5. Shared Infrastructure, State Management & Concurrency Design

### 5.1 Single Source of Truth for Paths & Constants (`src/infra/inf_paths.py`)

Eliminate the 5 duplicated definitions of `PROJECT_ROOT`, `MFDB_DIR`, `ASSETS_SRC`, and `DEFAULT_FEATURED_IMAGE` across `BEJSON_CMS_Shared.py`, `BEJSON_CMS_Publisher.py`, `BEJSON_CMS_System.py`, `BEJSON_CMS_PageEditor.py`, and `cms-manage.py`:

```python
@dataclass(frozen=True)
class CMSPaths:
    project_root: Path
    storage_root: Path          # project_root / "storage"
    mfdb_dir: Path              # storage_root / "mfdb"
    site_master_dir: Path       # mfdb_dir / "site_master"
    manifest_path: Path         # site_master_dir / "104a.mfdb.bejson"
    pages_db_dir: Path          # mfdb_dir / "pages_db"
    apps_storage_dir: Path      # mfdb_dir / "standalone_apps"
    assets_dir: Path            # mfdb_dir / "assets"
    thumbs_dir: Path            # assets_dir / "_thumbs"
    exports_dir: Path           # storage_root / "exports"
    publish_dir: Path           # storage_root / "builds"
    tmp_dir: Path               # storage_root / "tmp"
    upload_tmp_dir: Path        # tmp_dir / "html_imports"
    resources_root: Path        # project_root / "resources"
    brand_assets_dir: Path      # resources_root / "default_brand_assets"
    templates_dir: Path         # resources_root / "templates"
    styles_dir: Path            # resources_root / "styles"
    schema_blueprint_path: Path # resources_root / "schema_blueprint.104a.bejson"
```

Default media constants centralized in `inf_paths.py`:
- `DEFAULT_FEATURED_IMAGE = "default_page_image.webp"`
- `DEFAULT_FEED_CARD_LIGHT = "feed_img_light.webp"`
- `DEFAULT_FEED_CARD_DARK = "feed_img_dark.webp"`

### 5.2 Thread-Safe Database & Build Concurrency (`src/infra/inf_db_context.py`)

Merging Publisher into Admin means the Flask process (`threaded=True`) can simultaneously handle:
- A background static build thread (`SiteBuildManager`) reading all `PageRecord`, `Category`, `StandaloneApp`, `AdUnit`, `SiteConfig`, and `ExternalMedia` tables;
- The background asset upload worker thread (`MediaPipeline`) writing to `MediaAsset`;
- Interactive Admin POST requests (saving a page, editing SiteConfig, or triggering Factory Reset).

**Concurrency Protection Rules:**
1. **Shared `RLock` (`DB_WRITE_LOCK`):** Wrap all mutating `CMSCore` operations (`add_record`, `update_record`, `delete_record`, `sync_manifest_count`) and `execute_factory_reset()` with a process-wide `threading.RLock` in `inf_db_context.py`.
2. **Build-vs-Reset Mutual Exclusion:** `execute_factory_reset()` must refuse to run (HTTP `409 Conflict` / flash error) while `SiteBuildManager.is_running` or `CloudflareDeployManager.is_running` is `True`, and must gracefully stop `PreviewServerManager` before wiping `storage/builds/`!
3. **Atomic Writes Everywhere:** Every BEJSON write continues using `bejson_core_atomic_write` (temp file + `fsync` + atomic `os.replace`) so a concurrent reader in the build thread never observes a half-written JSON file.
4. **No Accidental DB Mutations During Static Build:** In the old `BEJSON_CMS_Publisher.py`, `_execute()` mutated `PageRecord` rows mid-build when auto-capturing featured images. Under the refactored `SiteBuildManager`, featured-image capture either runs as an explicit pre-build pass under `DB_WRITE_LOCK` or resolves read-only in memory without mutating the database unexpectedly.

### 5.3 Unified Secrets Adapter (`src/infra/inf_secrets.py`)

Currently `resolve_secure_secret()` is duplicated across `BEJSON_CMS_Publisher.py`, `BEJSON_CMS_APIPublisher.py`, and `BEJSON_CMS_GitHub.py`. Consolidate into `inf_secrets.py` with a single deterministic lookup chain:
1. `ENV:<VAR_NAME>` pointer → `os.environ.get(VAR_NAME)`
2. `secureenv` local encrypted store lookup (if available)
3. Strict redaction helper (`redact_secret()`) ensuring no token ever appears in `/publish/log`, Flask templates, or terminal output.

### 5.4 Application Factory Pattern (`src/web/BEJSON_CMS_Admin.py`)

Convert `BEJSON_CMS_Admin.py` from module-level `app = Flask(__name__)` into a clean `create_app(paths: CMSPaths = None, start_workers: bool = True) -> Flask` factory:
- Calls `svc_system_lifecycle.bootstrap_on_startup(paths)` explicitly (never on bare import).
- Attaches `app.extensions["cms"]` container holding `paths`, `db`, `build_mgr`, `preview_mgr`, `cf_mgr`, and `media_pipeline`.
- Registers all blueprints cleanly (`bp_dashboard`, `bp_publisher`, `bp_pages`, `bp_apps`, `bp_importer`, `bp_bks_jobs`, `bp_media`, `bp_github`, `bp_system`, `bp_filebrowser`).
- Registers `register_auth_guard(app)` once across every route (including `/publish/*`).
- Registers an `atexit` hook to stop `preview_mgr` and drain `media_pipeline` cleanly on `CTRL+C`.
- Makes `app.test_client()` testing trivial with an isolated `tmp_path` `CMSPaths`—zero risk of touching live `storage/mfdb/` during test runs!

---

## 6. Launcher, CLI & Configuration Consolidation

Merging Publisher into Admin simplifies every entry point in the repository:

| Entry Point | Current Behavior | Post-Refactor Behavior |
| --- | --- | --- |
| `config.json` | Defines both `admin_port: 5001` and `publisher_port: 5001` (collision!) | Keep `admin_port: 5001` as primary; add optional `preview_port: 8000`; mark `publisher_port` deprecated/aliased to `admin_port` for backward compatibility |
| `advanced_launcher.py` | Launches `BEJSON_CMS_Admin.py` AND `BEJSON_CMS_Publisher.py` separately, bumping Publisher port by `+10` | Launches unified `BEJSON_CMS_Admin.py` on `5001` (covering both Admin & `/publish`); remove duplicate Publisher service row & port-bump workaround |
| `cms_launcher.sh` | Starts multiple background Flask servers including Publisher | Starts unified Admin server; updates menu URL for Publisher to `http://localhost:5001/publish` |
| `server_manager.py` | Imports `BEJSON_CMS_Publisher` directly to run headless builds and preview servers | Imports `svc_site_builder.SiteBuildManager` and `svc_preview_server.PreviewServerManager` directly—zero Flask import overhead |
| `src/cms-manage.py` | Imports `BEJSON_CMS_System` (Flask blueprint!) during `factory-reset` | Imports pure Tier 4 `svc_system_lifecycle` and `svc_content_manager`—works even in minimal headless Python environments without Flask installed! |
| `pydroid_start.py` | Launches Admin | Unchanged UX, now gives mobile Pydroid3 users full Publish + Preview + Cloudflare Deploy from one tab |

---

## 7. Phased Implementation Roadmap

Execute in **6 sequential, independently verifiable phases**. Every phase leaves the CMS 100% runnable, passes all tests, and never damages `storage/mfdb/` or `storage/builds/`.

### Phase 1: Foundation Layer (`src/infra/` + `src/domain/dom_schema_blueprint.py`)
- **Create:** `src/infra/__init__.py`, `inf_paths.py`, `inf_config.py`, `inf_db_context.py`, `inf_secrets.py`, `inf_web_shell.py`.
- **Extract:** Move `SCHEMA_BLUEPRINT_PATH` & the BEJSON 104a blueprint cache/parity guard from `BEJSON_CMS_System.py` into `src/domain/dom_schema_blueprint.py`.
- **Extract:** Move `init_master_db`, `migrate_db`, seeding, export, and `execute_factory_reset()` into `src/services/svc_system_lifecycle.py` (removing import-time side effects).
- **Compatibility:** Keep `BEJSON_CMS_Shared.py` re-exporting from `inf_paths.py` and `inf_web_shell.py` during transition so unmigrated modules keep working seamlessly.
- **Exit Gate:** Isolated factory-reset test passes with zero Flask imports; live `storage/mfdb/` untouched.

### Phase 2: Pure Publishing Domain Engines (`src/domain/`)
- **Create:**
  - `src/domain/dom_skeleton_engine.py` (extract `SkeletonBuilder`, slot config, tag engine, home bulletin builder)
  - `src/domain/dom_theme_engine.py` (extract stylesheet listing, light/dark detection, default CSS writer)
  - `src/domain/dom_card_renderer.py` (extract `_generate_card_html`, `feed_img_light.webp` / `feed_img_dark.webp` dynamic title overlay renderer, excerpts, nav/sidebar/ad/related/topical-links builders)
  - `src/domain/dom_seo_generator.py` (extract `sitemap.xml` & `robots.txt` builder)
  - `src/domain/dom_page_renderers.py` (relocate `BEJSON_CMS_Renderers.py` cleanly, keeping a re-export shim)
- **Exit Gate:** All feed card tests (`test_default_theme_feed_cards.py`, `test_bejson_cms_skeleton_and_bulletin.py`, `test_bejson_cms_project_pages.py`) run headlessly in < 2 seconds with zero Flask stubs needed!

### Phase 3: Publishing, Preview & Cloudflare Services (`src/services/`)
- **Create:**
  - `src/services/svc_site_builder.py` (`SiteBuildManager` with `RLock`, structured build log, sync `build()` and async `start_build_async()`)
  - `src/services/svc_preview_server.py` (`PreviewServerManager` with clean start/stop/status + `atexit` cleanup)
  - `src/services/svc_cloudflare_deploy.py` (`CloudflareDeployManager` using `inf_secrets.py`)
- **Update:** `server_manager.py` to call `SiteBuildManager` and `PreviewServerManager` directly.
- **Exit Gate:** Run an isolated static site build into `tmp_path/builds` from a copy of `storage/mfdb/` and diff generated HTML, `sitemap.xml`, `robots.txt`, `style.css`, and `assets/` (verifying `feed_img_light.webp` & `feed_img_dark.webp` presence) against the current build output.

### Phase 4: Merge Publisher UI into Unified Admin (`bp_publisher.py` + `BEJSON_CMS_Admin.py`)
- **Create:** `src/web/blueprints/bp_publisher.py` (`publisher_cube`, `url_prefix="/publish"`) rendering all Publisher panels inside Admin's `R()` shell with unified sidebar navigation (`active_section='publish'`).
- **Update:**
  - Remove the dead-end `/publish` stub from `BEJSON_CMS_Interface.py`.
  - Refactor `BEJSON_CMS_Admin.py` to `create_app()` and register `publisher_cube`.
  - Wire `execute_factory_reset()` to block if `build_mgr.is_running` or `cf_mgr.is_running`, and auto-stop `preview_mgr` before wiping `storage/builds/`.
  - Replace `src/web/BEJSON_CMS_Publisher.py` with a thin deprecation/re-export shim.
  - Update `advanced_launcher.py`, `cms_launcher.sh`, and `config.json` to remove the duplicate Publisher process and port collision.
- **Exit Gate:** Single Flask process on `http://localhost:5001` serves Dashboard (`/`), Content (`/pages`), Media (`/assets`), GitHub (`/github`), Publish (`/publish`), Preview toggle, Cloudflare deploy, and Factory Reset (`/reset`) under one auth session.

### Phase 5: Decompose `BEJSON_CMS_Content.py`, `BEJSON_CMS_Media.py`, `BEJSON_CMS_GitHub.py` & `BEJSON_CMS_System.py`
- **Extract Tier 4 Services:** `svc_content_manager.py`, `svc_app_manager.py`, `svc_import_pipeline.py`, `svc_media_pipeline.py`, `svc_github_sync.py`.
- **Split Tier 5 Blueprints:** `bp_pages.py`, `bp_apps.py`, `bp_importer.py`, `bp_bks_jobs.py`, `bp_media.py`, `bp_github.py`, `bp_system.py`, `bp_dashboard.py`, `bp_filebrowser.py`.
- **Update `src/cms-manage.py`:** Switch all CLI commands (`add-page`, `delete-page`, `factory-reset`, etc.) to call Tier 4 services directly instead of importing Flask blueprints.
- **Delete/Shim Legacy Monoliths:** Keep thin backward-compatible re-exports only where external tests still import old module names, then migrate test imports cleanly.
- **Exit Gate:** Every blueprint file in `src/web/blueprints/` is strictly < 500 lines; every business rule is testable without Flask.

### Phase 6: Optional Secondary App Unification & Final Hardening
- Evaluate mounting `PageEditor` (`/editor/*`), `ProfileManager` (`/profiles/*`), and `APIPublisher` (`/syndication/*`) as blueprints in `create_app()` behind feature flags in `config.json`.
- Run full regression suite, static AST check confirming zero upward tier imports (`src/domain/` and `src/services/` have zero `flask` imports), and update `CHANGELOG.md` + `dev/change-log.md`.

---

## 8. Verification & Test Matrix

Every phase must pass these concrete automated gates before advancing:

| Test Category | Verification Scope | Success Criteria |
| --- | --- | --- |
| **Static Layer Enforcement** | AST import scan across `src/infra/`, `src/domain/`, `src/services/` | Zero `import flask` or `from flask` outside `src/web/` and `inf_web_shell.py` |
| **Static Build Parity** | Isolated build from live `storage/mfdb/` snapshot into `tmp_path/builds` | All pages, categories, projects, apps, `sitemap.xml`, `robots.txt`, `style.css`, and `assets/` generate with 0 errors; both `feed_img_light.webp` & `feed_img_dark.webp` copied |
| **Theme Default Overlays** | Build under `light.css` and `dark.css` with imageless page/post | Light uses `feed_img_light.webp` + `card-theme-light` + dynamic title overlay; Dark uses `feed_img_dark.webp` + `card-theme-dark` + dynamic title overlay; custom images keep custom `src` + `onerror` fallback |
| **Factory Reset Anti-Regression** | Isolated wipe + re-bootstrap with synthetic un-hardcoded entity & column | `verify_reset_schema_parity()` returns `[]`; all 14+ entities, `PageRecord.page_project_uuid`, `ExternalConfig`, `feed_img_light/dark.webp` + thumbnails, and `Projects` category survive |
| **Concurrency & Locking** | Trigger Factory Reset while mock build is active | Returns `409 Conflict` / clean error without corrupting `storage/mfdb/` or `storage/builds/` |
| **Unified Auth Guard** | Unauthenticated `GET`/`POST` to `/publish`, `/publish/build`, `/publish/cloudflare`, `/reset/confirm` | All rejected with `401` / login redirect; zero unauthenticated bypasses |
| **CLI Headless Parity** | Run `cms-manage.py` & `server_manager.py` in a Python environment without Flask | 100% of CLI commands (`backup`, `factory-reset`, `build`, `preview`) execute cleanly without `ModuleNotFoundError: flask` |
| **Existing Test Suite** | All 15+ test modules in `tests/` | 100% pass rate with zero skipped regressions |

---

## 9. Risk Register & Mitigations

| Risk | Severity | Likelihood | Mitigation Strategy |
| --- | --- | --- | --- |
| **Route collision when merging Publisher into Admin** (`/`, `/reset`, `/publish`) | High | High | Drop Publisher's duplicate `/` and `/reset` routes completely; remove `BEJSON_CMS_Interface.py`'s `/publish` stub before registering `bp_publisher` at `url_prefix="/publish"`. |
| **Race condition between background build thread and Admin edits / Factory Reset** | High | Medium | Enforce process-wide `DB_WRITE_LOCK` (`threading.RLock`) in `inf_db_context.py`, block Factory Reset while build/deploy is active, and auto-stop `PreviewServerManager` before wiping `storage/builds/`. |
| **Broken relative links or JS polling URLs in merged Publisher UI** | Medium | Medium | Audit all `fetch('/publish/...')` and form `action="/publish/..."` paths in `bp_publisher.py`; verify under Flask `test_client()`. |
| **Legacy scripts or external tools importing `BEJSON_CMS_Publisher` directly** | Medium | Low | Retain a lightweight compatibility shim at `src/web/BEJSON_CMS_Publisher.py` re-exporting `deploy_cloudflare`, `_generate_card_html`, and `SkeletonBuilder` until all callers are migrated. |
| **Preview HTTP server port leak on Flask reload or crash** | Medium | Medium | Bind preview server with `allow_reuse_address = True`, track server handle inside `PreviewServerManager`, and register `atexit` shutdown. |
| **Module-import side effects mutating live `storage/mfdb/` during tests** | High | Medium | Eliminate all module-level `init_master_db()` / `_seed_*()` calls; execute bootstrap strictly inside `create_app()` or explicit CLI entry points. |
| **CSS variable clashes between Admin dark chrome and Publisher preview/controls** | Low | Medium | Render Publisher admin controls using Admin's native `R()` classes (`.card`, `.btn`, `.form-control`, `.grid`) instead of porting Publisher's custom inline CSS. |

---

## 10. File-by-File Target Directory Tree (Post-Refactor)

```text
BEJSON_CMS/
├── advanced_launcher.py                 # Simplified single-admin launcher (port 5001)
├── cms_launcher.sh                      # Updated menu pointing Publish -> :5001/publish
├── server_manager.py                    # Headless CLI calling svc_site_builder & svc_preview_server
├── pydroid_start.py                     # Thin mobile launcher for unified Admin
├── config.json                          # admin_port=5001, preview_port=8000 (no port collision)
├── bejson_project.json                  # Project tracker
├── CHANGELOG.md
├── dev/
│   └── change-log.md
├── resources/
│   ├── schema_blueprint.104a.bejson     # Protected BEJSON 104a anti-regression schema cache
│   ├── default_brand_assets/
│   │   ├── feed_img_light.webp          # Light theme default title-overlay backdrop
│   │   ├── feed_img_dark.webp           # Dark theme default title-overlay backdrop
│   │   ├── default_page_image.webp
│   │   └── bejson_brand_*.{jpeg,webp}
│   ├── styles/
│   │   ├── light.css
│   │   └── dark.css
│   └── templates/                       # All 12 canonical HTML skeletons
├── src/
│   ├── cms-manage.py                    # Headless CLI calling src/services/ directly
│   ├── infra/                           # Tier 2: Paths, Config, DB Mutex, Secrets, Web Shell
│   │   ├── __init__.py
│   │   ├── inf_paths.py
│   │   ├── inf_config.py
│   │   ├── inf_db_context.py
│   │   ├── inf_secrets.py
│   │   └── inf_web_shell.py
│   ├── domain/                          # Tier 3: Pure, Flask-free Domain Engines
│   │   ├── __init__.py
│   │   ├── dom_schema_blueprint.py
│   │   ├── dom_skeleton_engine.py
│   │   ├── dom_theme_engine.py
│   │   ├── dom_card_renderer.py
│   │   ├── dom_page_renderers.py
│   │   ├── dom_seo_generator.py
│   │   └── dom_diagram_service.py
│   ├── services/                        # Tier 4: Pure, Flask-free Business Orchestrators
│   │   ├── __init__.py
│   │   ├── svc_system_lifecycle.py
│   │   ├── svc_site_builder.py
│   │   ├── svc_preview_server.py
│   │   ├── svc_cloudflare_deploy.py
│   │   ├── svc_content_manager.py
│   │   ├── svc_app_manager.py
│   │   ├── svc_media_pipeline.py
│   │   ├── svc_import_pipeline.py
│   │   └── svc_github_sync.py
│   ├── web/                             # Tier 5 & 6: Thin Flask Host & Modular Blueprints
│   │   ├── BEJSON_CMS_Admin.py          # Unified create_app() Flask host (port 5001)
│   │   ├── fb_assets/
│   │   └── blueprints/
│   │       ├── __init__.py
│   │       ├── bp_dashboard.py
│   │       ├── bp_publisher.py          # Merged Publisher UI (/publish/*)
│   │       ├── bp_pages.py
│   │       ├── bp_apps.py
│   │       ├── bp_importer.py
│   │       ├── bp_bks_jobs.py
│   │       ├── bp_media.py
│   │       ├── bp_github.py
│   │       ├── bp_system.py             # Sole authoritative /reset & /site & /export
│   │       └── bp_filebrowser.py
│   └── lib/                             # Tier 1: Heritage BEJSON / MFDB / Writing / AI libraries
├── storage/                             # Untouched runtime data, MFDB, and builds
├── tests/                               # Fast headless unit tests + Flask integration tests
└── tools/
```

---

## 11. Recommended Execution Order & Quick-Start Decision Checklist

Before starting Phase 1 implementation, confirm these 3 operational preferences (sensible defaults are pre-selected):

1. **Secondary Apps (`PageEditor`, `ProfileManager`, `APIPublisher`):** Keep them working standalone during Phases 1–5 and fold them into Admin in Phase 6 (recommended to keep scope tight and risk low), or fold them into Admin immediately in Phase 4.
2. **Legacy `BEJSON_CMS_Publisher.py` File:** Keep a 30-line backward-compatibility shim for 1 release cycle before removal (recommended), or remove immediately in Phase 4.
3. **Preview Server Default Port:** Dedicated `8000` (separate from Admin's `5001`) so toggling local preview never interferes with the Admin dashboard.

With this architecture in place, `BEJSON_CMS` transitions from a multi-process set of 3,000-line monoliths into a **single unified Admin Flask app** backed by clean, testable, CLI-reusable domain and service layers—eliminating port collisions, duplicate UI/reset paths, and schema regressions permanently.
