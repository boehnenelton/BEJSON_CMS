# Test Coverage and Quality Audit (Deep Audit)
- **Domains**: `[global, document, data_bejson, branding, libraries_104]`

- **Repository / Root Path**: `BEJSON_CMS`
- **Target Scope**: All production modules under `src/{infra,domain,services,web}` + `src/cms-manage.py` mapped against `tests/` (16 test files, 154+ test functions)
- **Primary Stack**: Python 3.11+ / Flask / BEJSON 104 / MFDB v1.31 / Pillow / BeautifulSoup4
- **Execution Mode**: `fix_verified` (full audit + remediations verified via `unittest`)
- **Audit Date**: 2026-12-06

---

## 1. Executive Summary

- **Pre-Remediation Verdict**: **WARN** (`0` CRITICAL, `3` HIGH, `3` MEDIUM, `0` LOW)
- **Post-Remediation Verdict**: **PASS** (all 6 findings `TCA-01`–`TCA-06` remediated and verified via headless `unittest`)
- **Inventory Audited**:
  - `16` pre-existing test files (`17` after adding `tests/test_tier2_to_tier4_behavioral_coverage.py`)
  - `45` production Python modules across Tiers 2–5 and CLI (`src/cms-manage.py`)
  - Zero skipped (`@skip`/`@xfail`) or tautological (`assert True`) tests detected across the entire test suite.
  - False positives filtered: `pytest.raises(...)` context blocks in `test_bejson_cms_filebrowser.py`, `test_lib_bejson_Core_bejson_path_guard.py`, and `test_lib_bejson_Core_mfdb_validator.py` were confirmed valid exception assertions rather than assertion-less tests.

---

## 2. Findings Table

| ID | Severity | Confidence | File:Line | Symbol | Issue Summary | Remediation |
| --- | --- | --- | --- | --- | --- | --- |
| **TCA-01** | **HIGH** | 98% | `src/infra/inf_secrets.py:1–109` | `resolve_secure_secret`, `redact_secret` | Zero automated tests covered secret pointer resolution (`ENV:` indirection) and secret redaction. | Added isolated behavioral unit tests in `tests/test_tier2_to_tier4_behavioral_coverage.py` (`TestInfSecretsBehavioral`). |
| **TCA-02** | **HIGH** | 96% | `src/domain/dom_page_renderers.py:1–361`, `src/domain/dom_theme_engine.py:1–335` | `render_page`, `render_project_link_strip`, `ensure_default_stylesheets`, `list_stylesheets` | Zero direct unit tests for Tier 3 page renderers (`page`, `news`, `video`, `project`) or theme stylesheet generation/allowlisting. | Added isolated behavioral tests in `TestDomainRenderersAndThemeEngine` verifying all renderer types and light/dark theme helpers. |
| **TCA-03** | **HIGH** | 95% | `src/services/svc_app_manager.py:1–75`, `svc_import_pipeline.py:1–89`, `svc_media_pipeline.py:1–175`, `svc_cloudflare_deploy.py:1–204`, `svc_preview_server.py:1–134` | `extract_zip_safely`, `strip_word_html`, `yt_id_from_url`, `CloudflareDeployManager.validate_project_name`, `PreviewServerManager` | Five Tier 4 service modules had zero dedicated automated tests, leaving zip-slip extraction, HTML import sanitization, media hashing, Cloudflare project-name validation, and preview server lifecycle untested. | Added isolated behavioral tests for all 5 Tier 4 services in `TestTier4ServicesIsolatedBehavioral` (including real Zip-Slip rejection and ephemeral-port preview start/stop). |
| **TCA-04** | **MEDIUM** | 95% | `tests/test_unified_admin_refactor.py:304,327,361,424` | `test_rt04_and_rt07_auth_and_csrf_guards_present`, `test_rt06_context_aware_db_proxy_wired`, `test_rt09_and_rt10_publisher_mutual_exclusion_and_port_bounds`, `test_cli_and_dashboard_full_config_parity` | Source-grep-only assertions (`assertIn("...", path.read_text())`) verified static text presence rather than executing runtime behavior. | Complemented with live isolated behavioral tests for port bounds/collisions, preview lifecycle, zip-slip, and secret handling in `test_tier2_to_tier4_behavioral_coverage.py`. |
| **TCA-05** | **MEDIUM** | 94% | `tests/test_unified_admin_refactor.py:455,473` | `test_rt11_to_rt16_remediations` | Called `get_default_paths()` and `set_service_port(...)` against the live repository `config/config.json`; a regression in collision validation would mutate shared workspace state. | Refactored `test_rt11_to_rt16_remediations` to use `CMSPaths.from_project_root(Path(tmp))` inside `tempfile.TemporaryDirectory()`. |
| **TCA-06** | **MEDIUM** | 92% | `tests/test_unified_admin_refactor.py:48` | `test_all_refactored_python_files_parse_cleanly` | Looped over `rglob("*.py")` calling `ast.parse()` with zero explicit assertion on file count; a misconfigured `SRC_DIR` would parse 0 files and pass silently. | Added explicit count tracking and `self.assertGreaterEqual(parsed_count, 25)` assertion. |

---

## 3. Deep Trace Details

### TCA-01 — Zero Test Coverage on `src/infra/inf_secrets.py`
- **Call / Data-Flow Chain**: `bp_github.py` / `svc_cloudflare_deploy.py` / `svc_github_sync.py` -> `inf_secrets.resolve_secure_secret(pointer)` -> environment / `.secureenv` lookup -> API auth header.
- **Root Cause & Trigger Condition**: Secret resolution was extracted to Tier 2 during the 6-tier refactor without migrating or creating unit tests for `ENV:` pointer indirection and `redact_secret()`.
- **Blast Radius**: Silent breakage in `resolve_secure_secret` breaks GitHub telemetry and Cloudflare Pages deployments; regressions in `redact_secret` expose raw credentials in logs/UI.
- **Exact Remediation**: Added `TestInfSecretsBehavioral.test_resolve_secure_secret_env_indirection_and_redaction` verifying `ENV:` resolution, missing-var fallback, and tail-only redaction with guaranteed `os.environ` cleanup.

### TCA-02 — Zero Direct Unit Tests on `dom_page_renderers.py` & `dom_theme_engine.py`
- **Call / Data-Flow Chain**: `svc_site_builder.py:_build_single_page()` -> `dom_page_renderers.render_page(page_type, ...)` -> rendered HTML; `svc_site_builder.py:_prepare_assets_and_theme()` -> `dom_theme_engine.ensure_default_stylesheets()` / `list_stylesheets()`.
- **Root Cause & Trigger Condition**: Renderers and theme CSS generation were only exercised indirectly during full builds; `video`, `project`, `news`, and `render_project_link_strip` branches lacked isolated assertions.
- **Blast Radius**: Broken YouTube embeds, malformed project hero metadata strips, or stylesheet allowlist regressions could ship undetected.
- **Exact Remediation**: Added `TestDomainRenderersAndThemeEngine` directly exercising all renderer types and theme stylesheet allowlisting in an isolated temp directory.

### TCA-03 — Zero Dedicated Tests on Five Tier 4 Services
- **Call / Data-Flow Chain**: Web blueprints (`bp_apps.py`, `bp_importer.py`, `bp_media.py`, `bp_publisher.py`) -> Tier 4 services (`svc_app_manager`, `svc_import_pipeline`, `svc_media_pipeline`, `svc_cloudflare_deploy`, `svc_preview_server`) -> filesystem/subprocess/TCP sinks.
- **Root Cause & Trigger Condition**: Legacy tests targeted Flask routes or shims rather than the refactored Tier 4 service boundaries directly.
- **Blast Radius**: Zip-Slip path traversal in standalone app uploads (`extract_zip_safely`), command/project-name injection in Cloudflare deploy (`validate_project_name`), or preview server port-binding leaks could regress silently.
- **Exact Remediation**: Added `TestTier4ServicesIsolatedBehavioral` testing Zip-Slip rejection, Word HTML stripping, media SHA-256 hashing + YouTube ID parsing, Cloudflare project-name validation, and live loopback preview server start/status/stop cleanup.

### TCA-04 — Source-Grep-Only Assertions in `tests/test_unified_admin_refactor.py`
- **Call / Data-Flow Chain**: `test_unified_admin_refactor.py` -> `Path.read_text()` -> `self.assertIn(substring, source_code)`.
- **Root Cause & Trigger Condition**: Flask is optional in headless CI environments, so several red-team checks fell back to static string matching.
- **Blast Radius**: Static string checks cannot catch runtime logic bugs (e.g., inverted conditions or missing attribute errors like the `CMSPorts.DEFAULT_PORTS` bug caught when runtime testing was added).
- **Exact Remediation**: Paired structural checks with isolated runtime behavioral tests in `tests/test_tier2_to_tier4_behavioral_coverage.py`.

### TCA-05 — Live Workspace Path Coupling in `test_rt11_to_rt16_remediations`
- **Call / Data-Flow Chain**: `test_rt11_to_rt16_remediations` -> `get_default_paths()` -> `set_service_port("preview_port", ...)` -> `config/config.json` in live repo root.
- **Root Cause & Trigger Condition**: Passing default paths instead of `CMSPaths.from_project_root(Path(tmp))` coupled the test to live repository configuration.
- **Blast Radius**: Any regression in port collision validation would overwrite `config/config.json` in the developer workspace.
- **Exact Remediation**: Scoped `test_rt11_to_rt16_remediations` strictly to `CMSPaths.from_project_root(Path(tmp))` inside `tempfile.TemporaryDirectory()`.

### TCA-06 — Silent Empty-Glob Risk in `test_all_refactored_python_files_parse_cleanly`
- **Call / Data-Flow Chain**: `test_all_refactored_python_files_parse_cleanly` -> `rglob("*.py")` -> `ast.parse(...)` (no count assertion).
- **Root Cause & Trigger Condition**: Loop had no post-condition verifying files were discovered.
- **Blast Radius**: Path refactor could cause the test to silently parse 0 files and report `ok`.
- **Exact Remediation**: Added `parsed_count` counter with `self.assertGreaterEqual(parsed_count, 25)`.

---

## 4. Checked & Clean

- `tests/test_bejson_cms_admin_auth.py` — Clean (behavioral auth checks, 0 skips, 0 tautologies).
- `tests/test_bejson_cms_api_integrations.py` & `tests/test_bejson_cms_api_publisher.py` — Clean.
- `tests/test_bejson_cms_filebrowser.py` — Clean (`pytest.raises` verified on all negative security cases).
- `tests/test_bejson_cms_profile_manager.py`, `tests/test_bejson_cms_project_pages.py`, `tests/test_bejson_cms_skeleton_and_bulletin.py` — Clean.
- `tests/test_cms_manage_core_alignment.py` & `tests/test_cms_manage_feature_controls.py` — Clean.
- `tests/test_default_theme_feed_cards.py` & `tests/test_lib_bejson_CMS_cms_core.py` — Clean (verified passing headlessly via `unittest`).
- `tests/test_lib_bejson_Core_bejson_path_guard.py` & `tests/test_lib_bejson_Core_mfdb_validator.py` — Clean (`pytest.raises` verified).
- **Note on Remaining Web Blueprints (`bp_pages.py`, `bp_dashboard.py`, `bp_filebrowser.py`, `bp_bks_jobs.py`, `BEJSON_CMS_PageEditor.py`)**: Covered in Flask-enabled environments via `pytest` route tests (`test_bejson_cms_*.py`); not counted as zero-coverage in headless mode since Flask is not installed in the sandbox VM.

---

## 5. Verification Commands

```bash
# Headless stdlib unittest verification (runs without Flask or pytest)
python3 -m unittest \
  tests/test_unified_admin_refactor.py \
  tests/test_tier2_to_tier4_behavioral_coverage.py \
  tests/test_default_theme_feed_cards.py \
  tests/test_lib_bejson_CMS_cms_core.py -v

# Full pytest verification (in local Termux / Flask environment)
python3 -m pytest -v tests/
```

### Bonus Production Bug Caught During Remediation
- `src/infra/inf_config.py:get_service_ports()` previously hardcoded `ports["preview_port"] = DEFAULT_PREVIEW_PORT` (`8000`) instead of reading the persisted value via `get_preview_port(p)`. The new isolated behavioral test (`test_isolated_service_port_roundtrip_and_collision_rejection`) caught this immediately and `get_service_ports()` is now fixed.
