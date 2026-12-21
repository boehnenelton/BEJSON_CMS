# Plan: `news` Post Type & Editorial Homepage Skeleton (`Home_News_Skeleton.html`)
- **Domains**: `[global, document, data_bejson, branding, libraries_104]`

**Target System:** `BEJSON_CMS` (v19.2.x / Unified Admin & 6-Tier Architecture)  
**Date:** 2026-12-06  
**Status:** Implemented & Verified (v19.3.0 — Desktop Left News / Right Link List; Mobile Top 5 Links / Below News)

---

## 1. Objective & Design Intent

Introduce a dedicated **`news`** (bulletin-style) post type and a major new homepage layout skeleton (**`Home_News_Skeleton.html`**) that shifts the homepage from a uniform card grid to a sleek, editorial front page:

1. **Featured News Stage (Primary Focal Area — Majority of the Page):** Displays the newest (or pinned) `news` post prominently with its featured image (or seamless theme-matched overlay), headline, date/category badge (transparent border, light `#FFFFFF`/`#DE2626`, dark `#000000`/`#FFFFFF`), full summary excerpt, and direct article link.
2. **Most Recent Post Spotlight:** Highlights the latest non-news post/article (`page_type` in `page`, `post`, `article`, `project`) with its **featured image** (`page_featured_img` or theme default overlay), title, metadata, and excerpt.
3. **Newest Pages Link List (Image-Free):** A clean, minimal vertical list of the newest pages/posts rendered strictly as **text links with no images** (title + subtle category/type label + date), keeping the page fast, scannable, and clutter-free.

---

## 2. Data Model & Schema Impact (Zero Breaking Changes)

No destructive MFDB schema changes are required — `PageRecord` already supports polymorphic `page_type` values:

| Field | Existing Support | New Behavior for `news` |
| --- | --- | --- |
| `PageRecord.page_type` | `"page"`, `"post"`, `"project"`, `"video"`, `"document"`, `"external_link"` | Add `"news"` as a first-class option in Admin UI, CLI, Renderers, and Static Builder |
| `PageRecord.page_featured_img` | Already stored per page | Used as hero visual on the Featured News Stage & Most Recent Post spotlight |
| `PageRecord.page_cat_name` | Already stored per page | Optional category (defaults to `"News"` or `"Uncategorized"`) |
| `SiteConfig.active_home_skeleton` | Already selects any `Home_*.html` skeleton | Registers `"Home_News_Skeleton.html"` cleanly alongside `Home_Skeleton.html` and `Home_Bulletin_Skeleton.html` |

*Optional enhancement:* Seed a default `"News"` category (`cat_slug: "news"`) in `svc_system_lifecycle.py` only if desired, without altering existing categories.

---

## 3. Tier-by-Tier Implementation Blueprint

### Tier 3: Pure Domain Engines (`src/domain/`)

1. **`src/domain/dom_page_renderers.py`**
   - Register `"news": StandardPageRenderer()` (or a dedicated `NewsPageRenderer` subclass adding a clean, borderless news dateline/bulletin header above the body) in `RENDERER_REGISTRY`.
2. **`src/domain/dom_card_renderer.py`**
   - Add `"news": "News"` to `TYPE_BREADCRUMB_LABELS` so news posts render breadcrumbs as:
     `Home / News / <Category> / <Title>`
   - Add 3 pure, XSS-safe HTML builders (zero Flask imports, explicit `theme_stylesheet`):
     - `generate_featured_news_stage_html(news_entry, rel_prefix, theme_stylesheet)` — renders the dominant hero news feature with full-bleed 16:9 featured image (or theme overlay fallback), transparent-border `NEWS` badge, large headline, excerpt, timestamp, and read CTA.
     - `generate_recent_post_spotlight_html(post_entry, rel_prefix, theme_stylesheet)` — renders the single most recent standard post/article with its featured image, title, excerpt, and link.
     - `generate_minimal_link_list_html(entries, limit=12)` — renders the **Newest Pages** feed as a crisp, image-free list of links (`<ul class="minimal-feed-list">`) showing title, compact type/category tag, and date with zero thumbnails.
3. **`src/domain/dom_skeleton_engine.py` + `resources/templates/Home_News_Skeleton.html`**
   - Add `Home_News_Skeleton.html` to `SKELETON_DISPLAY_LABELS` (`"Editorial News Frontpage — Featured News Stage, Recent Post Spotlight & Minimal Link Feed (Home_News_Skeleton.html)"`).
   - Add `SkeletonBuilder.build_home_news_skeleton()` and write `resources/templates/Home_News_Skeleton.html` with these exact template tags:
     - `{{category_bar_above_html}}` / `{{category_bar_below_html}}`
     - `{{featured_news_stage}}` (majority-of-page hero section)
     - `{{recent_post_spotlight}}` (most recent post with featured image)
     - `{{newest_pages_link_list}}` (minimal image-free list of newest page links)
   - Responsive CSS grid inside `Home_News_Skeleton.html`:
     - **Desktop (`>= 960px`):** Featured News Stage spans full width (or ~68% primary column) at the top; below or beside it sits the Most Recent Post spotlight (with featured image) paired with the clean Newest Pages link list.
     - **Mobile (`360px`) & Tablet (`768px`):** Clean single-column vertical stack, `overflow-x: hidden` safe, `scrollWidth == innerWidth`.
4. **`src/domain/dom_theme_engine.py` + `resources/styles/light.css` & `dark.css`**
   - Add minimal styles for `.featured-news-stage`, `.recent-post-spotlight`, and `.minimal-feed-list` strictly honoring V10/V12 theme tokens:
     - Seamless transparent borders on badges (`--badge-bg`, `--badge-fg`, `--badge-border: transparent`)
     - Light theme: `#FFFFFF` surface, `#111111` ink, `#DE2626` red accent links
     - Dark theme: `#000000` / `#121212` surface, `#FFFFFF` ink & white links

### Tier 4: Static Site Builder (`src/services/svc_site_builder.py`)

- Update `_build_single_page()`:
  - Route `page_type == "news"` to `news/<cat_slug>/<page_slug>/index.html` (or `news/<page_slug>/index.html` — confirm preference before coding) and mark `feed_items` entry `"type": "news"`.
- Update `_build_feeds()`:
  - Partition `feed_items` cleanly:
    - `news_entries`: sorted newest-first where `entry["type"] == "news"`. The top item feeds `{{featured_news_stage}}` (if no `news` post exists yet, gracefully falls back to the newest post or hides the stage cleanly).
    - `latest_post_entry`: newest non-news, non-external-link post (`type in ("page", "post", "project")`) feeding `{{recent_post_spotlight}}` with its featured image.
    - `newest_link_entries`: remaining newest pages/posts (excluding the featured news item to avoid duplicate top rows) feeding `{{newest_pages_link_list}}` with **no images**.
  - Inject `featured_news_stage`, `recent_post_spotlight`, and `newest_pages_link_list` into `home_tags` so `Home_News_Skeleton.html` works seamlessly while keeping `Home_Skeleton.html` and `Home_Bulletin_Skeleton.html` 100% backward compatible!

### Tier 5: Admin UI & CLI (`src/web/blueprints/bp_pages.py`, `src/cms-manage.py`)

- **`bp_pages.py` (`/pages/new`, `/edit/<page_uuid>`, `/pages`):**
  - Add `<option value="news">News / Bulletin</option>` to the Page Type selector and a `badge-news` style pill in the pages table.
- **`bp_publisher.py` (`/publish`):**
  - `Home_News_Skeleton.html` automatically appears in the **Homepage Body Skeleton** dropdown via `list_slot_skeleton_options("active_home_skeleton")`.
- **`src/cms-manage.py`:**
  - Add `"news"` to the allowed `--type` choices for `cms-manage.py page add`.

---

## 4. Verification Plan (Before Packaging)

1. **Headless Unit Tests (`tests/test_unified_admin_refactor.py`):**
   - Creating a `news` page via `svc_content_manager.create_page(page_type="news", ...)`
   - Verifying `generate_breadcrumbs_html("news", ...)` outputs `Home / News / <Category> / <Title>`
   - Verifying `generate_minimal_link_list_html()` contains **zero `<img>` tags**
   - Running isolated light & dark builds with `active_home_skeleton="Home_News_Skeleton.html"` and asserting `featured-news-stage`, `recent-post-spotlight` (with featured image), and `minimal-feed-list` (with zero images) render cleanly.
2. **Full `pytest` Suite:** Confirm 154+ tests remain 100% green.
3. **Playwright Visual Audit:** Verify Mobile (`360×640`), Tablet (`768×1024`), and Desktop (`1280×720`) in both `light.css` and `dark.css` with `overflow=False`, `console_errors=0`, `page_errors=0`.

---

## 5. Quick Decisions Before Implementation

1. **News URL Structure:** Should news posts publish under `news/<slug>/index.html` (like `projects/<slug>/index.html`) or `news/<cat_slug>/<slug>/index.html` (like `page/<cat_slug>/<slug>/index.html`)? *(Default: `news/<cat_slug>/<slug>/index.html` so category breadcrumbs align directly.)*
2. **Desktop Proportion:** Should the **Featured News Stage** sit full-width at the top above a 2-column row (**Most Recent Post with image** + **Newest Pages link list**), or side-by-side (`70%` Featured News / `30%` Newest Pages list) with the Most Recent Post spotlight right beneath? *(Default: Full-width Featured News Stage on top, 2-column Most Recent Post + Newest Pages link list directly below — cleanest on both desktop and mobile.)*
3. **Default Active Home Skeleton:** Keep `Home_Bulletin_Skeleton.html` as default until you select `Home_News_Skeleton.html` in `/publish`, or switch the default immediately? *(Default: Make `Home_News_Skeleton.html` selectable in `/publish` without breaking existing `Home_Bulletin_Skeleton` tests.)*
