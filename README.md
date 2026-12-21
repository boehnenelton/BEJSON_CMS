# BEJSON_CMS
- **Domains**: `[global, document, data_bejson, branding, libraries_104]`

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/License-PolyForm_Noncommercial_1.0.0-black.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-red.svg)](https://www.python.org/)
[![Format: BEJSON 105 / MFDB](https://img.shields.io/badge/Data-BEJSON_105_%2F_MFDB-black.svg)](./bejson_project.json)

A flat-file BEJSON and Multi-File Database (MFDB) content management system with a modular Flask administration interface, CLI management suite, and static site compiler supporting light and dark themes.

---

## Table of Contents

- [Prerequisites & Setup](#prerequisites--setup)
- [Installation & Quick Start](#installation--quick-start)
- [Core Features & Usage](#core-features--usage)
- [System Architecture](#system-architecture)
- [Technical Specifications & Schemas](#technical-specifications--schemas)
- [CLI Reference](#cli-reference)
- [Testing & Verification](#testing--verification)
- [License & Attribution](#license--attribution)

---

## Prerequisites & Setup

- **Python**: 3.10 or higher
- **Required Packages**: `flask`, `markdown`, `pillow`, `requests`, `pytest`
- **Optional Environment Variables** (configured via environment or `ENV:<VAR>` pointers):
  - `CMS_HOST`: Bind host for the Admin server (default: `127.0.0.1`)
  - `CMS_ADMIN_PORT`: Port for the unified Admin/Publisher server (default: `5001`)
  - `CMS_USERNAME` / `CMS_PASSWORD`: HTTP Basic Auth credentials for the Admin interface
  - `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN`: Credentials for Cloudflare Pages deployment
  - `GITHUB_TOKEN`: Token for GitHub repository project sync

---

## Installation & Quick Start

1. **Clone the repository and enter the project root**:
   ```bash
   git clone https://github.com/boehnenelton/BEJSON_CMS.git
   cd BEJSON_CMS
   ```

2. **Install Python dependencies**:
   ```bash
   pip install flask markdown pillow requests pytest
   ```

3. **Initialize and check CMS status**:
   ```bash
   python3 src/cms-manage.py status
   ```

4. **Publish the static site build**:
   ```bash
   python3 src/cms-manage.py publish
   ```

5. **Launch the unified Admin & Publisher web interface**:
   ```bash
   CMS_PASSWORD="your-admin-password" python3 src/web/BEJSON_CMS_Admin.py
   ```
   Or use the process lifecycle manager:
   ```bash
   python3 server_manager.py start
   ```

---

## Core Features & Usage

- **Editorial & Page Publishing**: Create, update, and delete articles, news bulletins, and static pages (`page`, `quick-post`) with Markdown rendering and type-anchored global breadcrumbs.
- **Project Showcase & GitHub Sync**: Manage project showcase entries, import repository metadata, and render static project pages.
- **Standalone Apps Hosting**: Package, validate, and serve self-contained HTML/JS applications under `/apps/`.
- **Dual-Theme Static Compilation**: Compile responsive static HTML/CSS sites (`storage/builds/`) with `light.css` and `dark.css` themes, SVG/raster feed cards, `sitemap.xml`, and `robots.txt`.
- **Media & File Browser**: SHA-256 deduplicated asset storage, thumbnail generation, and directory-confined file browsing.
- **Cloudflare Pages Deployment**: Direct static build deployment via `src/cms-manage.py publish --deploy`.

---

## System Architecture

The codebase is organized into four strict architectural layers under `src/`:

```text
src/
├── infra/          # Path confinement, config resolution, secrets vault, DB context
├── domain/         # Page/card renderers, skeleton engine, theme CSS, SEO, diagrams
├── services/       # Content CRUD, site builder, media pipeline, GitHub/CF deploy, lifecycle
└── web/            # Flask Admin app (BEJSON_CMS_Admin.py) and modular Blueprints
    └── blueprints/ # bp_dashboard, bp_pages, bp_apps, bp_github, bp_media, bp_publisher, bp_system, ...
```

- **CLI Entrypoint**: `src/cms-manage.py` routes all headless content, project, config, backup, and publish operations through the service and core layers.
- **Web Admin Entrypoint**: `src/web/BEJSON_CMS_Admin.py` serves the unified Admin and Publisher UI protected by HTTP Basic Auth and CSRF tokens.
- **Storage**: `storage/mfdb/` holds the MFDB manifest (`104a.mfdb.bejson`) and BEJSON 105 entity tables (`PageRecord`, `DocumentRecord`, `ProjectShowcase`, `StandaloneApp`, `MediaAsset`, `Category`, `AuthorProfile`, `NavLink`, `AdRecord`, `ConfigRecord`).

---

## Technical Specifications & Schemas

All persistent data stores follow the canonical BEJSON envelope:

```json
{
  "Format": "BEJSON",
  "Format_Version": "105",
  "Format_Creator": "Elton Boehnen",
  "Records_Type": ["PageRecord"],
  "Fields": [
    {"name": "title", "type": "string", "field_uuid": "..."},
    {"name": "slug", "type": "string", "field_uuid": "..."}
  ],
  "Values": []
}
```

- **Entity Lookup**: All column accesses resolve dynamically through field-name maps rather than positional indices.
- **Path Safety**: Output directories, stylesheet names, skeleton slots, and standalone app paths are validated against directory-traversal escapes (`bejson_path_guard`).
- **Static Output**: Compiled output is written to `storage/builds/` with `index.html`, `style.css`, `sitemap.xml`, `robots.txt`, and route subdirectories (`projects/`, `apps/`, `category/`, `page/`).

---

## CLI Reference

Run `python3 src/cms-manage.py --help` for full subcommand options:

| Command | Purpose |
|---|---|
| `status` | Inspect MFDB health, entity counts, and build state |
| `page` | Create, list, update, inspect, or delete pages |
| `quick-post` | Publish a page entry in a single command |
| `project` | Manage project showcase records |
| `app` | Register, update, or remove standalone apps |
| `category` / `author` | Manage taxonomy categories and author profiles |
| `navlink` / `ad` | Manage navigation links and ad slots |
| `config` | Get, set, list, or delete CMS configuration keys |
| `publish` | Compile static site to `storage/builds/` (`--deploy` for Cloudflare Pages) |
| `backup` / `restore` | Create or restore MFDB storage snapshots |
| `factory-reset` | Reset MFDB records to clean schema defaults |

---

## Testing & Verification

Run the full automated test suite from the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -v tests/
```

Run the layered architecture and red-team verification suite:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests/test_unified_admin_refactor.py -v
```

---

## License & Attribution

- **License**: [PolyForm Noncommercial License 1.0.0](./LICENSE) (`PolyForm-Noncommercial-1.0.0`)
- **Author**: Elton Boehnen · boehnenelton2024@gmail.com · [boehnenelton2024.pages.dev](https://boehnenelton2024.pages.dev) · [github.com/boehnenelton](https://github.com/boehnenelton)
