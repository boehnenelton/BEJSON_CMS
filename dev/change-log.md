- **Domains**: `[global, document, data_bejson, branding, libraries_104]`
## [19.3.3] - 2026-12-08 - v31 Tri-Color Callout Remediation (PKG 10)
- Replaced off-palette callout border colors (`#2563EB`, `#16A34A`, `#7C3AED`, `#D97706`, `#DC2626`) in `resources/styles/dark.css`, `resources/styles/light.css`, and `src/domain/dom_theme_engine.py` with strict tri-color variables (`var(--primary-color, #DE2626)` for `.callout-important`, `.callout-warning`, `.callout-caution`; `var(--text-main)` for `.callout-note`; `var(--text-muted)` for `.callout-tip`).
- Rebuilt `storage/builds/` via `SiteBuildManager` with `dark.css` and packaged clean `v31.zip`.

## [19.3.2] - 2026-12-08 - v30 Post Theme Normalization & Clean Release Packaging (PKG 9)
- Converted 4 white-background benchmark chart SVGs (`bejson_105_metrics_wide50_storage_chart.svg`, `bejson_mfdb_5k_storage_chart.svg`, `bejson_mfdb_5k_tokens_chart.svg`, `bejson_mfdb_lookup_speed_chart.svg`) to the canonical dark tri-color palette (`#0C0C10` canvas, `#FFFFFF` text/bars, `#DE2626` accents) across `storage/mfdb/assets/` and `storage/mfdb/assets/svg/`.
- Normalized the 3 new v29 posts (`9d55dfb4`, `9ef5701e`, `dd928889`): stripped redundant leading `<h1>` tags inside `.bejson-cms-article`, replaced `#000000` chart/CTA borders with `#DE2626` / `var(--primary-color, #DE2626)`, and normalized captions and video wrappers to theme CSS variables (`--text-muted`, `--bg-card`).
- Normalized 3 legacy posts (`6da9e375`, `a72368ee`, `11a1a1b1`): replaced hardcoded hex colors/borders with canonical CSS variables (`--text-main`, `--text-muted`, `--border-color`, `--code-bg`, `--code-text`) and locked red-background badge text to `#FFFFFF` to prevent black-on-red contrast violations.
- Rebuilt `storage/builds/` cleanly via `SiteBuildManager` with `dark.css` and excluded `.git/` and `.wrangler/` from the release archive.

## [19.3.1] - 2026-12-08 - BKS-1 V103 Writing, Job & AI Writing Call Compliance (PKG 7)
- Replaced all 10 `src/lib/lib_bejson_Writing_bks_*.py` modules with the BKS-1 V103 (kit 1.1.6) compliant set from `libraries_104` v5.7.4.
- Installed the 4 BKS-1 compliant `src/lib/lib_bejson_Job_*.py` modules (`bejson_errors` 1.0.0, `job_core` 1.0.2, `job_validator` 1.0.0, `job_runner` 1.0.1) and `src/lib/lib_bejson_AI_ai_writing_call.py` (1.0.0).
- Updated `src/lib/lib_bejson_AI_ai_writing.py` (1.1.0 -> 1.2.0) to route `ai_writing_call()` through `lib_bejson_AI_ai_writing_call.ai_writing_call_run()` for bounded transient retries, typed error codes, secret scrubbing, and `WritingText` provenance.
- Updated `src/lib/lib_bejson_CMS_bks_blog_jobs.py` (1.1.0 -> 1.1.1) to route all JobMaker 104a plan/template loads, check-P validations, and PID-locked atomic saves through `lib_bejson_Job_job_core` and `lib_bejson_Job_job_validator`, and pass `slug=job_slug` to `bks_export_write` (BKS-1 Rule R6).
- Added `BKS-1_Rule_Book-V103.md` and `BKS-1_Official_Job_and_Writing_Schemas_and_Rules-V103.md` under `docs/`.

## [19.3.0] - 2026-12-06 — `news` Post Type & Editorial Homepage Skeleton (`Home_News_Skeleton.html`)
- Added `news` (bulletin) post type across `dom_page_renderers.py`, `dom_card_renderer.py` (`Home / News / <Category> / <Title>` breadcrumbs), `svc_site_builder.py`, and `bp_pages.py`.
- Created `Home_News_Skeleton.html` (and `SkeletonBuilder.build_home_news_skeleton()`):
  - **Desktop (`>= 900px`):** Left column (`1.75fr`) displays the **Featured News Stage** + **Most Recent Post** spotlight (with featured image); right column (`1fr`) displays the image-free **Newest Pages** minimal link list.
  - **Mobile (`< 900px`):** Single-column stack placing the **5 most recent pages** vertically first (`order: 1`), followed by the **Featured News** + **Most Recent Post** spotlight (`order: 2`).

## [19.2.3] - 2026-12-06 — Eliminated Wasted Top-of-Page Whitespace
- Reduced `.site-header` height (`80px` -> `60px`), `.main-layout` top margin (`40px` -> `14px`), `.site-breadcrumbs` bottom margin (`18px` -> `10px`), and `.home-hero` top padding (`18px` -> `4px`) to eliminate dead vertical space above the fold on mobile and desktop.

## [19.2.2] - 2026-12-06 — Mobile Spacing, Seamless Transparent Badges & Footer Wrap Fix
- Set `--badge-bg: transparent` across light & dark themes and removed padded dark boxes behind `.hero-tag`, `.home-bulletin-badge`, and `.home-bulletin-btn`.
- Tightened `.home-hero` vertical padding (`100px 0 60px` -> `18px 0 22px`) to eliminate dead vertical space on mobile.
- Styled sidebar `CONNECT` links flush with sidebar items and made `.footer-content` / `.footer-links` wrap cleanly with compact padding so footer links never clip on 360px mobile.

## [19.2.1] - 2026-12-06 — Minimal Themed Breadcrumbs & Editorial News Homepage Plan
- Tightened `.site-breadcrumbs` to minimal `0.72rem` typography with theme-scoped link colors (`light.css`: `#DE2626` red links; `dark.css`: `#FFFFFF` white links).
- Authored `dev/NEWS_HOMEPAGE_SKELETON_PLAN.md` specifying the upcoming `news` post type and `Home_News_Skeleton.html` layout (implementation pending approval).

## [19.2.0] - 2026-12-06 — Type-Anchored Global Site Breadcrumbs
- Integrated `<nav class="site-breadcrumbs" aria-label="Breadcrumb">{{breadcrumb_html}}</nav>` into `Global_Skeleton.html` (and `SkeletonBuilder.build_global_skeleton()`), rendering consistent breadcrumbs on every published page.
- Added `dom_card_renderer.generate_breadcrumbs_html()` anchoring trails on content type: Posts/Pages (`Home / Posts|Pages / Category / Title`), Projects (`Home / Projects / Title`), Feeds (`Home / Projects`, `Home / Applications`, `Home / Categories / Name`), and Home (`Home`).
- Styled `.site-breadcrumbs` in `light.css`, `dark.css`, and `dom_theme_engine.py` with horizontal scroll overflow protection for 360px mobile viewports.

## [19.1.5] - 2026-12-05 — Seamless Transparent Badge Borders & Dark-Mode Black/White Contrast
- Removed visible borders from `.hero-tag`, `.home-bulletin-badge`, `.home-bulletin-btn`, and Project badges/buttons (`border: 1px solid var(--badge-border, transparent)`).
- Added theme-scoped CSS variables: `light.css` uses `--badge-bg: #FFFFFF; --badge-fg: #DE2626;` and `dark.css` uses `--badge-bg: #000000; --badge-fg: #FFFFFF;`.

## [19.1.4] - 2026-12-05 — Sleek White/Subtle Red-Text Feed & Project Header Styling
- Updated `.hero-tag` ("Site Overview"), `.home-bulletin-badge` ("Featured Bulletin"), `.home-bulletin-btn`, and `ProjectPageRenderer` / `render_project_link_strip` badges & buttons from solid red fills to sleek subtle white backgrounds (`var(--bg-body, #FFFFFF)`) with `#DE2626` red typography and subtle red hairline borders.

## [19.1.3] - 2026-12-05 — Static Card Excerpt Entity Fix
- Added `html.unescape()` before escaping in `dom_card_renderer.generate_excerpt()` and `generate_card_html()` so `&amp;` and `&middot;` entities render cleanly without double-escaping while preserving full XSS protection.

## [19.1.2] - 2026-12-05 — UI Polish (Zero Console 404s & Desktop Table Fit)
- Added `/favicon.ico` route in `BEJSON_CMS_Admin.py` serving `bejson_brand_3_icon.jpeg` (fallback `204`) to eliminate browser console 404 errors.
- Tightened Dashboard **Recent Content** table column widths (`table-layout:fixed` with title ellipsis) so `Title`, `Type`, `Date`, and `Edit` all display cleanly without horizontal clipping at `1280x720`.

## [19.1.1] - 2026-12-05 — Legacy Pytest Suite 100% Backward-Compatibility Alignment
- Exposed lazy `BEJSON_CMS_Admin.app` and `BEJSON_CMS_Publisher.app` attributes for legacy `test_client()` callers and dynamic `CMS_PASSWORD` env lookup in `_check_auth()`.
- Exposed `APPS_STORAGE` & `db` on `BEJSON_CMS_Content.py` (with monkeypatch-aware `bp_apps.py` delegation), `_extract_github_owner_repo` / `OUTPUT_DIR` / `db` on `BEJSON_CMS_Publisher.py`, and aliased `BEJSON_CMS_FileBrowser` directly to `web.blueprints.bp_filebrowser` (fixing `fb_assets` path and `THUMB_CACHE_DIR` monkeypatching).
- Aligned `bp_publisher.py` control center labels (`Skeleton & Layout Control Center`, `Global Shell (Global)`, `Homepage Body (Local)`, `Homepage Feed Display`, `Category Inline Dock Strip Position`) with existing test assertions.

## [19.1.0] - 2026-12-05 — Ground-Up AST Code Quality & Efficiency Remediation
- Decomposed `SiteBuildManager.run_build()` from CC=137 (525 lines) down to CC=9 (33 lines) across 6 cohesive methods with clear variable naming.
- Pruned all 87+ unused imports across Tiers 2–5, replaced all 22 silent `except Exception: pass` blocks with `logging.debug()`, migrated all 10 `datetime.utcnow()` calls to `datetime.now(timezone.utc)`, consolidated `_cms_ctx()`, YouTube ID extraction, and `bejson_core_atomic_write()`, wired all Tier 5 blueprints to Tier 4 services, and added cross-platform `Path.home() / ".env"` fallback in `inf_secrets.py`.

## [19.0.1] - 2026-12-05 — Red Team Security & Integrity Hardening (RT-01..RT-10)
- Remediated all 10 findings from the Red Team audit: `output_dir`/`stylesheet`/skeleton path confinement, SSTI-safe `R_raw()`, `bp_github.py` runtime & token sync fix, same-origin CSRF guard, `ContextAwareDBProxy` DI isolation, constant-time `hmac.compare_digest()` auth + loopback guard, static card/nav XSS + URL scheme sanitization, build/Cloudflare mutual exclusion, and preview port bounds validation (13/13 tests passing).

## [19.0.0] - 2026-12-05 — Unified Admin Flask App & 6-Tier Modular Backend Refactor

### Architecture & Consolidation
- **Unified Admin + Publisher (`src/web/BEJSON_CMS_Admin.py`):** Refactored into `create_app(paths=None, start_workers=True)` hosting the entire CMS dashboard and merged Static Site Publisher UI at `/publish/*` (`src/web/blueprints/bp_publisher.py`) under one process (port `5001`) and one HTTP Basic Auth guard.
- **Tier 2 Infrastructure (`src/infra/`):** Added `inf_paths.py` (immutable `CMSPaths` + default media constants), `inf_config.py`, `inf_db_context.py` (`LockedCMSCore` + `DB_WRITE_LOCK`), `inf_secrets.py` (unified `ENV:`/`secureenv` resolver + redaction), and `inf_web_shell.py`.
- **Tier 3 Pure Domain Engines (`src/domain/`):** Extracted Flask-free `dom_schema_blueprint.py`, `dom_skeleton_engine.py`, `dom_theme_engine.py`, `dom_card_renderer.py`, `dom_page_renderers.py`, `dom_seo_generator.py`, and `dom_diagram_service.py`.
- **Tier 4 Application Services (`src/services/`):** Extracted Flask-free `svc_system_lifecycle.py`, `svc_site_builder.py` (`SiteBuildManager`), `svc_preview_server.py` (`PreviewServerManager`), `svc_cloudflare_deploy.py` (`CloudflareDeployManager`), `svc_content_manager.py`, `svc_app_manager.py`, `svc_import_pipeline.py`, `svc_media_pipeline.py`, and `svc_github_sync.py`.
- **Tier 5 Thin Blueprints (`src/web/blueprints/`):** Split monoliths into `bp_dashboard.py`, `bp_publisher.py`, `bp_pages.py`, `bp_apps.py`, `bp_importer.py`, `bp_bks_jobs.py`, `bp_media.py`, `bp_github.py`, `bp_system.py`, and `bp_filebrowser.py`, retaining backward-compatible shims at legacy `src/web/BEJSON_CMS_*.py` paths.
- **CLI & Launchers:** Updated `src/cms-manage.py`, `server_manager.py`, `advanced_launcher.py`, `cms_launcher.sh`, and `config.json` (`preview_port: 8000`) to eliminate Publisher port collisions and run CLI commands 100% headlessly without Flask.
- **Verification:** Added `tests/test_unified_admin_refactor.py` enforcing zero Flask imports in Tiers 2–4, Factory Reset anti-regression parity, busy-lock protection, and isolated light/dark static builds.

# BEJSON_CMS Change Log

## [1901-PKG6] - 2026-11-25

### Added & Integrated (Library 105 Default Feed Card Generator)
- **Library 105 Deterministic Feed Card Generator (`src/lib/lib_bejson_CMS_feed_generator.py`)**:
  - Adopted Elton's canonical Library 105 visual design (`BEJSON_105_Project_Image.jpg`): subtle off-white substrate, delicate isometric grid, floating translucent cubes, and crimson (`#DE2626`) accent lines.
  - Extracted clean, seamless master substrate `storage/mfdb/assets/library_105_substrate.png` (2752x1536) preserving all geometric cubes and isometric diamond borders.
  - Implemented dynamic title wrapping (single-line or two-line balanced splits), uppercase letter-spacing/tracking engine, category subtitles, and `#DE2626` accent divider with dot coordinate math.
  - Implemented procedural fallback substrate generation and automatic SHA-256 asset registration in `MediaAsset` table.
- **Pipeline & CLI Integration**:
  - Replaced `storage/mfdb/assets/default_page_image.webp` with canonical Library 105 card (`"BEJSON ARCHITECTURE"` / `"ZERO-SQL · DATA ARCHITECTURE"`).
  - Integrated into `src/cms-manage.py` (`page feed-image --uuid|--all`, `page add`, `quick-post`), generating post feed cards on creation when no image is supplied.
  - Integrated into `src/web/BEJSON_CMS_Publisher.py` to auto-generate customized feed cards during static compilation when page lacks a featured image.
  - Refactored `tools/generate_minimalist_post_feed_webp.py` to use `lib_bejson_CMS_feed_generator.py`.
- **Unit Testing**:
  - Added `tests/test_lib_bejson_CMS_feed_generator.py` with 5 unit tests covering rendering, multiline wrapping, procedural fallback, asset registration, and default fallback card generation.
  - Full repository test suite passes 100% (137/137 tests passing).

## [1901-PKG5] - 2026-11-25

### Added & Expanded (Feature Controls Expansion)
- **Canonical CMS Management CLI Controls (`src/cms-manage.py` v18.15)**:
  - Added `project delete <uuid|slug> [--publish]` to delete project records, remove 104db content documents, clean up orphaned static build directories in `storage/builds/projects/<slug>`, and trigger static republishing.
  - Added `project info <uuid|slug>` to inspect comprehensive project metadata, era tags, links, and content preview.
  - Added `page info <uuid|slug>` to view page details, categories, author attribution, and content length/preview.
  - Added `app update <uuid|slug> [--name] [--desc] [--image] [--entry] [--publish]` to mutate standalone app metadata and copy new entry files into `storage/mfdb/standalone_apps/<uuid>/`.
  - Added `app info <uuid|slug>` to inspect standalone app details, disk directory existence, and linked pages.
  - Added `navlink update <label> [--new-label] [--url] [--publish]` to update navigation link display labels and target URLs.
  - Added `navlink info <label>` to inspect navigation link details.
  - Added `config get <key>` to query specific configuration values from `siteconfig.bejson`.
  - Added `category info <name|slug>` to show category metadata and all assigned pages by type and title.
  - Added `author info <name>` to show author profiles and all published pages.
  - Fixed fallback import in `cms-manage.py` to include `BEJSONCore` and corrected `Core` -> `BEJSONCore` field map lookup in `_read_project_meta_doc`.
  - Wired all new subcommands into `argparse` and the `commands` dispatch dictionary.
- **Unit Testing**:
  - Added `tests/test_cms_manage_feature_controls.py` covering all new CRUD and inspection subcommands against isolated MFDBs (8/8 tests passing).
  - Maintained 100% test suite pass rate across repository (132/132 tests passing).

## [1901-PKG4] - 2026-11-24

### Fixed (Hostile Audit)
- **`BEJSON_CMS_Content.py`**: Fixed `NameError` in `/pages/new` (`page_project_uuid` defaulted to `""`), wired `page_project_uuid` persistence into `/edit/<page_uuid>` `db.update_record(...)`, and moved `all_projects` template context to `/edit/<page_uuid>`.
- **`BEJSON_CMS_GitHub.py`**: Aligned `get_github_settings()` and `save_github_settings()` to `siteconfig.bejson`'s actual `sys_key`/`sys_value` columns and verified live MFDB round-trip persistence.

## [1901-PKG3] - 2026-11-24

### Added & Integrated
- **Dedicated Admin GitHub Hub (`/github` — `BEJSON_CMS_GitHub.py`)**:
  - Moved GitHub token & feature toggles out of Publisher into `/github` (`NAV_SECTIONS['github']`), using `ENV:GITHUB_TOKEN` pointer + optional ephemeral in-memory session token (zero secrets on disk).
  - Added fast pre-flight connectivity check (`Google 204` / `GitHub API`) with automatic BEJSON 104a public stats cache fallback (`github_stats_cache.104a.bejson`).
  - Added 1-click **Fetch Repos -> Create Project Page** importer directly from GitHub.
- **Seamless Post-to-Project Integration (`page_project_uuid`)**:
  - Added `page_project_uuid` foreign-key column to `pagerecord.bejson` and **Linked Project** dropdown in the standard post editor (`BEJSON_CMS_Content.py`).
  - Auto-injects a **compact single horizontally scrolling row strip** of project links (`BEJSON 104`/`105` badge, Project Page, GitHub, Featured Links, Notepad, and live/cached stats) directly below the hero on linked posts (`render_project_link_strip()`).
  - Auto-appends reverse **Linked Articles & Devlogs** on each `/projects/<slug>/index.html` page.
- **UI Preference Logged**: Recorded the horizontal post strip layout directive in `dev/UIPref.md`.
- **Version Bump**: `Project_Version: 1901`, `Package_Version: 3` (`BEJSON_CMS-V1901-PKG3.zip`).

## [1901-PKG2] - 2026-11-24

### Added
- **Ephemeral GitHub Token & Static Project Repo Stats**:
  - Added a password-masked `github_token` input box to the Publisher Build Site form (`BEJSON_CMS_Publisher.py`), passed strictly in-memory to `_execute(github_token=...)` and never written to disk, configs, or logs.
  - Added `_extract_github_owner_repo()` (reads `project_github_url` and `project_featured_links` repo entries) and zero-dependency `_fetch_github_repo_stats()` via GitHub REST API.
  - Added static **GitHub Telemetry** strip (Stars, Forks, Issues, Language, License, Updated) to `ProjectPageRenderer` (`BEJSON_CMS_Renderers.py`).
  - Added `_scrub_token_from_output()` post-build safety guard guaranteeing zero credential leakage in `storage/builds/`.
- **Version Bump**: Set `Project_Version` to `1901` and `Package_Version` to `2` (`BEJSON_CMS-V1901-PKG2.zip`).

## [19-PKG160] - 2026-11-24

### Changed & Refined
- **Clean Project Page Routing & Era Badges**: Routed `page_type='project'` directly to `/projects/<slug>/index.html` (`rel_prefix="../../"`), removed stale `storage/builds/project/`, added `project_bejson_era` (`104` / `105`) across Admin CRUD, `ProjectPageRenderer`, and `Projects_Feed_Skeleton` cards, and stripped trailing `.git` from GitHub URLs.
- **BEJSON 104db E11 & SEO Fixes**: Added explicit `Record_Type_Parent` field descriptors and `os.fsync()` atomic writes to `_write_project_page_doc()`, converted internal `custom_nav_links` to calculated relative paths, populated `og:url` and fallback `og:image`, and added a **Projects** link to the site footer.
- **Legacy Dev Notes Archival & Code Comment Audit**: Consolidated 27 legacy dev notes, audit reports, stray build markdowns, and one-off scratch scripts into `dev/archive/legacy_dev_notes_20261124.zip`; audited 30 CMS Python modules (20 noisy/bug-fix comments removed, 5 concise module notes added); preserved immutable Core/AI libraries.
- **Version Bump**: Incremented `Project_Version` (`18.38` -> `19`) and `Package_Version` (`159` -> `160`) with fresh `RELATIONAL_ID` fingerprints across modified files.

## [18.38-PKG149] - 2026-11-12

### Changed
- **Homepage Featured Bulletin Banner**:
  - Removed embedded YouTube developer video frame (`home_bulletin_mode = standard`, `home_bulletin_video_url = ""`).
  - Set featured bulletin badge to `FEATURED CRASH COURSE`.
  - Promoted `BEJSON + MFDB Crash Course 23` as primary hero announcement with custom description and direct CTA button linking to `page/bejson/bejson-mfdb-crash-course-23/index.html`.
- **Interactive Benchmark Suite Per-Test Exportability**:
  - Added individual export engines to every benchmark card in `/storage/emulated/0/Admin/Dev/HTML_Apps/Development/BEJSON_Interactive_Benchmark_Suite.html`.
  - Added JSON and CSV exports for Token Economics, Parser Latency, Multi-Scale Matrix (5k-50k), MFDB Cascade Audit Trace, and full Canonical BEJSON 105 master suite dumps.
  - Recompiled static edge build and deployed to Cloudflare Pages (`boehnenelton2024.pages.dev`).

## [18.38-PKG148] - 2026-11-12

### Added
- **Leethaxor69 Flagship Masterclass Articles**:
  - *The JSON Attention Tax: Why Your $50k LLM Bill is Paying for Structural Garbage* (1,402 lines, 8 chapters, UUID: `a8a81b42-753a-493c-a539-47e8a659e04a`).
  - *Fort Knox in RAM: Why Your Database Password is an Ephemeral Ghost* (1,157 lines, 8 chapters, UUID: `5cbdda76-937c-48ed-a697-6b38eec5efbd`).
  - Statically compiled and published to edge builds.
- **Automated Google Blogger Syndication**:
  - Dispatched live syndication of both articles to `boehnenelton2024.blogspot.com` via `tools/blogger_publisher.py` with zero-dependency OAuth 2.0 token management and rate limit backoff.
- **Interactive Metrics Benchmark Platform & Standalone App**:
  - Mounted `/storage/emulated/0/Admin/Dev/HTML_Apps/Development/BEJSON_Interactive_Benchmark_Suite.html` into CMS Standalone Apps store (`UUID: c9e8553a-0d71-47a7-b522-411d4090ddb1`).
  - Compiled and published interactive benchmark runner to `/apps/bejson-benchmark-suite/index.html` for visitor tokenomics, parser latency, and payload compression evaluations.
- **Production Edge Deployment to Cloudflare Pages**:
  - Deployed static distribution build directly to Cloudflare Pages (`boehnenelton2024.pages.dev`) via `cms-manage.py deploy-cf`.

## [18.38-PKG147] - 2026-11-12

### Added
- **2-Tier Modular Skeleton Scope Architecture**:
  - Global Shell (`Global_Skeleton.html`) vs. Local Body slot mapping in `BEJSON_CMS_Publisher.py`.
  - Created `resources/templates/Home_Bulletin_Skeleton.html` supporting both text announcement links and 16:9 responsive YouTube video embeds.
  - Adaptive category dock strip (`{{category_bar_above_html}}` / `{{category_bar_below_html}}`) with single-row horizontal scrolling and mobile portrait overflow protection.
  - Homepage feed suppression toggle (`home_feed_enabled` flag and `home_category_bar_position` selector) for minimalist custom landing page compilation.
  - Asynchronous background server management tool `server_manager.py` with Termux clipboard synchronization and Android Activity Manager Chrome dispatch (`am start -n com.android.chrome/...`).
  - Unit test suite `tests/test_bejson_cms_skeleton_and_bulletin.py` (8 new tests, 108 total passing).
  - Cataloged future roadmap proposal #11 for Featured Card Carousel & GitHub Repo Stage (`Home_Carousel_Skeleton.html`) in `suggestions.md`, `notes_tool` (`not_024`), and architecture reports.

### Fixed
- **Dark/Light Theme Token Contrast Alignment**:
  - Bound category pills and buttons to `font-family: var(--font-main)` ('Inter', sans-serif).
  - Aligned unresolvable `--card-bg` references to semantic theme tokens `var(--bg-card, var(--card-bg))` and `var(--border-color)` across `light.css`, `dark.css`, `Category_Skeleton.html`, and `Home_Skeleton.html`.

## [18.38-PKG146] - 2026-11-10

### Changed (vendored libs)
- Google Search-free, versions bumped: `bejson_gemini` 2.5.1, `bejson_groq` 3.1.1, `bejson_openrouter` 3.2.1, `chat_gemini_engine` 1.0.1, `chat_interactions_engine` 1.2.1, `gemini_standard_profiles` 4.0.1, `Core_bejson_schema` 2.3.5. Code identical to libraries_104 and CLI_AI copies.
- From CLI_AI PKG57: `ai_constants` 1.3.0, `ai_context_bubble` 2.2.1, `bejson_ollamalocal`, `lib_ai_model_registry` (2 new OllamaLocal models). `ai_dispatch` 1.8.2.

### Open
- `lib_bejson_Core_bejson_env.py`: CMS has `DEFINITIONS_FILE` support the other trees lack; owner decision pending.

## [18.37-PKG145] - 2026-11-09

### Changed (vendored libs, user-approved)
- `lib_bejson_AI_bejson_litertlm.py` 1.0.0 -> 1.1.0, `lib_ai_model_registry.py` (OllamaLocal/LiteRTLM services) from libraries_104.
- `lib_bejson_AI_ai_dispatch.py` -> 1.8.2: routes `ollamalocal` and `litertlm`.
- `lib_bejson_AI_chat_gemini_engine.py`: header no longer claims Google Search (header only).

### Not changed
- Google Search stays out of the CMS libs; master/CLI_AI copies of those files were not adopted.
- `lib_bejson_Core_bejson_env.py`: CMS has `DEFINITIONS_FILE` support the other trees lack; owner decision pending.

## [18.36-PKG144] - 2026-11-09

### Added
- `cms-manage.py` (v18.13): `page set-author AUTHOR` bulk re-author with `--uuid/--category/--type/--current-author/--since/--title-contains`, `--all`, `--dry-run`, `--publish`. Requires an existing AuthorProfile. 5 tests. README usage added.

## [18.35-PKG143] - 2026-11-08

### Added
- Built-in **Anonymous** author, seeded by `BEJSON_CMS_System.py` (v18.25) at startup/after reset and on demand by `cms-manage.py` (v18.12).

### Changed
- `page add`, `quick-post`, `page import --html/--app` and `page md-import` default to Anonymous (previously empty / Leethaxor69 / boehnenelton2024). An explicit author with no AuthorProfile now logs a warning.

### Open
- Bulk re-author command and Publisher author cards/pages: packages 144/145. Job system (vendored) still defaults to boehnenelton2024.

## [18.34-PKG142] - 2026-11-08

### Fixed
- `cms-manage.py` (v18.11): `page add` and `quick-post` now write `page_created_at` as `YYYY-MM-DD`, matching every other writer. The Publisher renders the raw value, so CLI posts previously displayed a time. Existing timestamped rows not migrated; same-day ordering on the dashboard falls back to manifest order.

## [18.33-PKG141] - 2026-11-08

### Fixed
- `AGENTS.md`: test count 21 -> 91 (+ note on the 2 pre-existing failures); `PageEditorV2.py` map row marked deprecated/removed. Docs only.

## [18.32-PKG140] - 2026-11-08

### Fixed
- **`src/cms-manage.py` (v18.10) aligned with CMSCore**:
  - `page md-import` no longer calls `md2html.import_markdown_file_to_cms()` (direct `pagerecord.bejson` + manifest edits, `104a`/`PageContent` content file). It now writes through CMSCore via `_import_markdown_file()`, reusing only md2html's pure converter; directory mode defers the manifest sync (`sync_count=False` + one `sync_manifest_count()`).
  - New `_checked_add()` guard: CMSCore silently drops keys the live entity lacks and still returns `True`; every cms-manage add now refuses and names the missing fields (empty-valued unknown keys allowed).
  - New `_create_page()`: content file written before the PageRecord row, removed again if the row write fails. Used by `page add`, `quick-post`, `page import --html/--app`, `page md-import`.
  - `page update --type` is now applied; `update_record()` failure is reported instead of printing success.
  - `status` reads the live manifest and per-entity counts via CMSCore instead of the disconnected `MFDB_CMS_Manager`.
  - `page md-import` warns when the target category does not exist.

### Added
- `tests/test_cms_manage_core_alignment.py` (9 tests, throw-away MFDB only).
- `dev/checklist-20261108-052725.md`.

### Verification
- Suite: 89 passed, 2 failed. The same 2 (`test_bejson_cms_profile_manager.py` t5, t8) fail identically on the untouched uploaded ZIP (80 passed, 2 failed).

### Open (not changed)
- `md2html.import_markdown_file_to_cms()` / `batch_import_markdown_directory()` now have no callers (vendored, left in place).
- Live `104db` content-file shape (Content.py, PageEditor.py, bks_blog_jobs.py, cms-manage) fails `lib_bejson_Core_bejson_validator` (`meta_title missing Record_Type_Parent`).
- `CMS_DATA_ROOT` is honoured by cms-manage but not by `BEJSON_CMS_Shared.py`; `--publish` with an override publishes the project's own storage.

## [18.31-PKG139] - 2026-11-06

### Added
- **Consolidation & Clean Article Reset**:
  - Consolidated drift across development repositories, anchoring `/storage/emulated/0/Admin/Dev/Repos/BEJSON_CMS` as the sole canonical master repository.
  - Reset articles to exclusively host the 6 new deep-dive books/articles written in the `Leethaxor69` persona:
    1. *The Elite Hacker's No-BS Guide to BEJSON & MFDB Architecture* (`7573cc7d-8b2d-4c23-8007-98beb8db8328`)
    2. *BEJSON 105 & MFDB 1.40: The Identity Era & Cryptographic Integrity Masterclass* (`b9161aaf-c14c-4f5a-a444-9ff7399687b0`)
    3. *The Polyglot Parity Bible: BEJSON 104 Core Across Python, JS, TS, and Bash* (`7513e7fe-f937-4eaf-9908-96224251b66f`)
    4. *The Polyglot Parity Bible Part II: BEJSON 105 Core & MFDB v1.40 Across Python, JS, TS, and Bash* (`ebe88c9c-47bd-47a4-9f8d-35463bd523f1`)
    5. *The Polyglot Parity Bible Part III: Inside the BEJSON 104 Core AI Family* (`d0dc2f5b-ab44-47a1-ba62-fcf566309907`)
    6. *Shadow Link's Awakening: Dissecting the Zero-Hardcoded BEJSON 105 React Action-RPG Engine* (`89b6ebfa-ad88-4521-a700-bf6f43d2ac37`)
  - Integrated `Leethaxor69` AI profile into `ai_profile.bejson` matching the 24-field zero-leakage schema.
- **Rapid CLI Tooling**:
  - Upgraded `src/cms-manage.py` (v18.9) with atomic `quick-post`, $O(1)$ `page append`, headless `publish`, and optional category auto-slugs.
  - Added standalone `src/lib/cli/cms_quick_poster.py` (v100) utility.
- **Full Verification**:
  - All 73 tests in `tests/` pass. Static build compiles cleanly across `BEJSON`, `Projects`, and `Uncategorized`.

## [18.31-PKG135] - 2026-11-02

### Added
- **Consistent Graphics 105 Hero Banners & Architectural Blueprints**:
  - Authored canonical 1280x640 Policy §8.1 Tri-Color SVG hero banners (`project_chunker_ecosystem_hero.svg` and `bejson_105_integrity_era_hero.svg`) matching the existing articles (`newagent_runtime_hero.svg`, `bejson_104_telemetry_hero.svg`, `code_as_biological_substrate_hero.svg`, `antigravity_biological_substrate_hero.svg`) with 8-lane quantized geometry, 32px Ry rows, header HUD, 4 peripheral subsystem cards, and central isometric BEJSON cubes.
  - Authored 1280x720 16:9 3-pillar architectural blueprint slides using `lib_bejson_Graphics_graphics_core.render_branding_architecture_slide_svg()` (`project_chunker_architecture_diagram.svg` and `bejson_105_architecture_diagram.svg`).
  - Rendered high-DPI (2x scale) raster PNG captures for all 6 article heroes and 2 architecture diagrams using `lib_bejson_Graphics_graphics_core.render_still_frame()` with `termux_playwright`.
  - Compiled optimized WebP assets for all graphics using PIL.
- **Media Asset & Page Registration**:
  - Registered 24 new media assets (SVGs, PNGs, WebPs) in `storage/mfdb/site_master/data/mediaasset.bejson` with SHA-256 hashes, byte sizes, and MIME types.
  - Updated `pagerecord.bejson` linking `project_chunker_ecosystem_hero.svg` to Article 5 and `bejson_105_integrity_era_hero.svg` to Article 6.
  - Updated `pages_db` for both articles, replacing placeholder references and embedding the architecture blueprint diagrams into Section 2.
- **Static Site Compilation & Playwright Verification**:
  - Re-compiled static site distribution into `storage/builds/` via `BEJSON_CMS_Publisher._execute()`.
  - Verified with Playwright across Desktop (1280px) and Mobile (375px) that all articles render with 0 horizontal overflow.

## [18.31-PKG134] - 2026-11-02

### Fixed
- **Playwright Page Width Blowout & Button Overflow**:
  - Replaced `.toolbar-row` (which had `flex-wrap: nowrap`) in `#t-tasking` with `.workflow-bar` (`flex-wrap: wrap; gap: 10px; align-items: center;`). On mobile screens <= 640px, workflow buttons expand to full container width so labels like `3. Approve & Overwrite Target Post` are never truncated or pushed past the right viewport boundary.
- **Responsive Layout & Grid Collapsing**:
  - Replaced hardcoded inline grid columns (`grid-template-columns: 1fr 1fr` and `grid-template-columns: 1.2fr 0.9fr 1.2fr`) in `BEJSON_CMS_PageEditorV2.py` with responsive utility classes `.editor-grid-2` and `.editor-grid-3`. Added media queries collapsing 3-column rows at `<= 860px` and 2-column rows at `<= 640px`.
  - Tuned `.header` horizontal padding on mobile from 80px down to 20px, and reduced `.editor-wrap` container padding from 25px to 14px on screens `<= 640px` to maximize usable screen real estate.
- **Drawer Menu Trap**:
  - Fixed `showTab(id)` in `BEJSON_CMS_PageEditorV2.py` to call `closeMenu()` instead of `toggleMenu()`. Prevents the 300px sidebar drawer from popping open and covering the viewport when navigating directly or programmatically via Playwright.
- **Plan Card Flex Squishing**:
  - Added `flex-wrap: wrap` and `min-width: 200px` to the Part card header rows in both `BEJSON_CMS_PageEditorV2.py` and `BEJSON_CMS_Content.py` (`/jobs`), preventing the Part title input field from being compressed into an unreadable zero-width box on mobile screens.
- **Article & Preview Horizontal Containment**:
  - Added `overflow-x: auto; max-width: 100%;` to `#bks_merged_html_preview` in both editors.
- **Playwright Verification Suite Fixes**:
  - Updated `storage/tmp/playwright_cms_verify.py` Target 4 tab activator to trigger `showTab('tasking')` cleanly without locator timeouts, and corrected the published article route target to point to the active generated slug. Verified 0-overflow across desktop (1280px), tablet (768px), and mobile (375px) viewports.
