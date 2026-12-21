# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: CSS Theme Engine (Light/Dark Stylesheet Defaults & Detection).

Pure Python — zero Flask dependency, zero global `_state` coupling.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from infra.inf_paths import (
    DEFAULT_FEED_CARD_DARK,
    DEFAULT_FEED_CARD_LIGHT,
    get_default_paths,
)

# STYLESHEET MANAGER
# Writes light.css and dark.css to Stylesheets/ on first launch.
# Users copy and customise these to build their own themes.
# ==============================================================================

_LIGHT_ROOT = """\
:root {
    --bg-body: #FFFFFF;
    --bg-nav: #FFFFFF;
    --bg-card: #FFFFFF;
    --card-bg: var(--bg-card);
    --bg-footer: #F8F9FA;
    --text-main: #121212;
    --text-muted: #555555;
    --accent-color: #DE2626;
    --border-color: #E5E5E5;
    --card-border: #EEEEEE;
    --shadow-hover: 0 10px 30px rgba(0,0,0,0.08);
    --font-main: 'Inter', sans-serif;
    --container-width: 1100px;
    --radius: 0px;
    --code-bg: #F4F4F4;
    --code-text: #111111;
    --img-placeholder: #f0f0f0;
    --social-bg: #FFFFFF;
    --social-border: #DDDDDD;
}
"""

_DARK_ROOT = """\
:root {
    --bg-body: #050505;
    --bg-nav: rgba(10, 10, 10, 0.8);
    --bg-card: #0F0F0F;
    --card-bg: var(--bg-card);
    --bg-footer: #080808;
    --text-main: #FFFFFF;
    --text-muted: #888888;
    --accent-color: #DE2626;
    --border-color: #1A1A1A;
    --card-border: #151515;
    --shadow-hover: 0 20px 40px rgba(0,0,0,0.6);
    --font-main: 'Inter', sans-serif;
    --container-width: 1200px;
    --radius: 4px;
    --code-bg: #0A0A0A;
    --code-text: #E0E0E0;
    --img-placeholder: #111111;
    --social-bg: #121212;
    --social-border: #222222;
}
"""

_CSS_SHARED = """\
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: var(--font-main); background-color: var(--bg-body); color: var(--text-main); line-height: 1.6; min-height: 100vh; display: flex; flex-direction: column; font-size: 16px; overflow-x: hidden; -webkit-font-smoothing: antialiased; }
a { color: inherit; text-decoration: none; transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1); }
a:hover { color: var(--accent-color); }
ul { list-style: none; }
img { max-width: 100%; height: auto; display: block; }

.container { width: 100%; max-width: var(--container-width); margin: 0 auto; padding: 0 30px; }

.site-header { background: var(--bg-nav); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); color: var(--text-main); height: 60px; display: flex; align-items: center; position: sticky; top: 0; z-index: 100; border-bottom: 1px solid var(--border-color); }
.nav-wrap { display: flex; justify-content: space-between; align-items: center; width: 100%; }
.logo { font-weight: 900; font-size: 1.6rem; color: var(--text-main); letter-spacing: -1.5px; text-transform: uppercase; }
.logo span { color: var(--accent-color); }
.nav-menu { display: flex; gap: 40px; align-items: center; }
.nav-menu a { color: var(--text-main); font-weight: 700; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1.5px; opacity: 0.7; }
.nav-menu a:hover { opacity: 1; color: var(--accent-color); }

.nav-dropdown { position: relative; }
.nav-dropdown .chevron { font-size: 0.6rem; margin-left: 5px; opacity: 0.5; vertical-align: middle; }
.dropdown-content { position: absolute; top: 100%; left: 0; background: var(--bg-card); border: 1px solid var(--border-color); min-width: 220px; box-shadow: var(--shadow-hover); opacity: 0; visibility: hidden; transform: translateY(10px); transition: all 0.3s ease; z-index: 1000; padding: 15px 0; border-radius: var(--radius); }
.nav-dropdown:hover .dropdown-content { opacity: 1; visibility: visible; transform: translateY(0); }
.dropdown-content li a { display: block; padding: 10px 25px; font-size: 0.8rem; text-transform: none; opacity: 0.8; letter-spacing: 0.5px; }
.dropdown-content li a:hover { background: rgba(222, 38, 38, 0.1); opacity: 1; color: var(--accent-color); padding-left: 30px; }

.main-layout { display: flex; gap: 60px; margin-top: 40px; }
.main-content { flex: 1; min-width: 0; text-align: left; }
.sidebar { width: 320px; flex-shrink: 0; text-align: left; }

/* Collapsible Sidebar Styles */
.sidebar-collapsible { margin-bottom: 30px; border: 1px solid var(--border-color); border-radius: var(--radius); background: var(--bg-card); overflow: hidden; }
.collapse-trigger { width: 100%; padding: 15px 20px; background: none; border: none; color: var(--accent-color); font-weight: 900; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 2px; display: flex; justify-content: space-between; align-items: center; cursor: pointer; transition: background 0.3s; }
.collapse-trigger:hover { background: rgba(222, 38, 38, 0.05); }
.collapse-trigger .chevron { transition: transform 0.3s ease; font-size: 0.6rem; }
.sidebar-collapsible.active .collapse-trigger .chevron { transform: rotate(180deg); }
.collapse-content { max-height: 0; overflow: hidden; transition: max-height 0.4s cubic-bezier(0, 1, 0, 1); background: var(--bg-body); }
.sidebar-collapsible.active .collapse-content { max-height: 1000px; transition: max-height 0.4s cubic-bezier(1, 0, 1, 0); }
.category-list { padding: 10px 0; }
.category-list li a { display: block; padding: 12px 20px; font-weight: 700; font-size: 0.85rem; border-bottom: 1px solid var(--border-color); opacity: 0.8; }
.category-list li:last-child a { border-bottom: none; }
.category-list a:hover { opacity: 1; color: var(--accent-color); background: rgba(255,255,255,0.02); padding-left: 25px; }

.card { background: var(--bg-card); border: 1px solid var(--card-border); border-radius: var(--radius); display: flex; flex-direction: column; transition: all 0.3s ease; height: 100%; overflow: hidden; text-align: left; }
.card:hover { transform: translateY(-8px); border-color: var(--accent-color); box-shadow: var(--shadow-hover); }
.card-img-container { width: 100%; height: 220px; background: var(--img-placeholder); overflow: hidden; position: relative; border-bottom: 1px solid var(--border-color); }
.card-img { width: 100%; height: 100%; object-fit: cover; transition: transform 0.6s cubic-bezier(0.165, 0.84, 0.44, 1); }
.card:hover .card-img { transform: scale(1.08); }
.card-default-media { position: relative; overflow: hidden; }
.card-text-overlay { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 18px 22px; pointer-events: none; }
.card-default-media.card-theme-light .card-text-overlay { background: radial-gradient(circle at center, rgba(255,255,255,0.78) 0%, rgba(255,255,255,0.22) 72%, rgba(255,255,255,0) 100%); }
.card-default-media.card-theme-dark .card-text-overlay { background: radial-gradient(circle at center, rgba(11,11,14,0.82) 0%, rgba(11,11,14,0.28) 72%, rgba(11,11,14,0) 100%); }
.card-text-overlay-fallback { display: none; }
.card-default-media.card-overlay-visible .card-text-overlay-fallback { display: flex; }
.card-overlay-title { font-size: clamp(0.95rem, 1.55vw, 1.25rem); font-weight: 900; letter-spacing: 0.08em; line-height: 1.22; text-transform: uppercase; max-width: 92%; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; word-break: break-word; }
.card-default-media.card-theme-light .card-overlay-title { color: #111111; }
.card-default-media.card-theme-dark .card-overlay-title { color: #FFFFFF; }
.card-overlay-accent { width: 48px; height: 3px; background: #DE2626; margin: 10px auto 8px auto; display: block; }
.card-overlay-meta { font-size: 0.68rem; font-weight: 800; letter-spacing: 0.16em; text-transform: uppercase; }
.card-default-media.card-theme-light .card-overlay-meta { color: #555555; }
.card-default-media.card-theme-dark .card-overlay-meta { color: #B5B5C0; }
.article-featured-default-wrap { position: relative; width: 100%; aspect-ratio: 16/9; max-height: 500px; overflow: hidden; margin-bottom: 40px; border: 1px solid var(--border-color); }
.article-featured-default-wrap .article-featured-image { width: 100%; height: 100%; margin-bottom: 0; object-fit: cover; display: block; }
.article-featured-default-wrap .card-overlay-title { font-size: clamp(1.35rem, 3vw, 2.35rem); max-width: 82%; }
.article-featured-default-wrap .card-overlay-meta { font-size: 0.8rem; }
.card-content { padding: 30px; flex: 1; display: flex; flex-direction: column; }
.card-type { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 2px; color: var(--accent-color); font-weight: 900; margin-bottom: 12px; }
.card h3 { margin-bottom: 12px; font-size: 1.4rem; line-height: 1.2; color: var(--text-main); font-weight: 800; }
.card-meta { margin-top: auto; font-size: 0.8rem; color: var(--text-muted); padding-top: 20px; border-top: 1px solid var(--border-color); display: flex; justify-content: space-between; }

.article-header { margin-bottom: 50px; }
.article-title { font-size: clamp(2.5rem, 6vw, 4rem); line-height: 1; margin-bottom: 20px; color: var(--text-main); font-weight: 900; letter-spacing: -2px; }
.article-meta { color: var(--accent-color); font-size: 0.85rem; font-weight: 800; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 15px; display: block; }
.article-body { font-size: 1.2rem; line-height: 1.8; color: var(--text-main); width: 100%; overflow-wrap: break-word; }
.article-body h1, .bejson-cms-article h1 { margin-top: 50px; margin-bottom: 24px; font-size: 2.5rem; font-weight: 900; color: var(--text-main); letter-spacing: -1.5px; line-height: 1.15; }
.article-body h2, .bejson-cms-article h2 { margin-top: 60px; margin-bottom: 25px; font-size: 2.2rem; font-weight: 900; color: var(--text-main); letter-spacing: -1px; border-left: 5px solid var(--accent-color); padding-left: 20px; line-height: 1.15; }
.article-body h3, .article-body h4, .article-body h5, .article-body h6,
.bejson-cms-article h3, .bejson-cms-article h4, .bejson-cms-article h5, .bejson-cms-article h6 { margin-top: 36px; margin-bottom: 16px; line-height: 1.25; font-weight: 900; color: var(--accent-color); }
.article-body h3, .bejson-cms-article h3 { font-size: 1.55rem; }
.article-body h4, .bejson-cms-article h4 { font-size: 1.25rem; }
.article-body a, .bejson-cms-article a { color: var(--accent-color); text-decoration: underline; }
.article-body strong, .article-body b, .bejson-cms-article strong, .bejson-cms-article b { color: var(--accent-color); font-weight: 700; }
.article-body p, .bejson-cms-article p { margin-bottom: 30px; }
.article-body ul, .bejson-cms-article ul { list-style-type: disc; padding-left: 1.75rem; margin: 0 0 25px 0; }
.article-body ol, .bejson-cms-article ol { list-style-type: decimal; padding-left: 1.75rem; margin: 0 0 25px 0; }
.article-body li, .bejson-cms-article li { margin: 0.4rem 0; }
.article-body .task-list, .bejson-cms-article .task-list { list-style: none !important; padding-left: 0 !important; margin: 0 0 25px 0; }
.article-body .task-item, .bejson-cms-article .task-item { display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.45rem; }
.article-body .task-item input[type="checkbox"], .bejson-cms-article .task-item input[type="checkbox"] { accent-color: var(--accent-color); width: 16px; height: 16px; }
.article-body code, .bejson-cms-article code { font-family: monospace; background: var(--code-bg); color: var(--code-text); padding: 0.15em 0.4em; border-radius: 3px; font-size: 0.88em; border: 1px solid var(--border-color); }
.article-body pre, .bejson-cms-article pre { background: var(--code-bg); padding: 25px; border-radius: 4px; border: 1px solid var(--border-color); border-left: 4px solid var(--accent-color); margin-bottom: 35px; font-family: monospace; font-size: 0.95rem; overflow-x: auto; -webkit-overflow-scrolling: touch; }
.article-body pre code, .bejson-cms-article pre code { background: none; border: none; padding: 0; font-size: 0.92em; }
.article-body blockquote, .bejson-cms-article blockquote { border-left: 4px solid var(--accent-color); padding: 14px 22px; margin: 25px 0; background: var(--bg-card); color: var(--text-muted); border-radius: 0 4px 4px 0; }
.article-body blockquote p:last-child, .bejson-cms-article blockquote p:last-child { margin-bottom: 0; }
.article-body .callout, .bejson-cms-article .callout { border-left: 4px solid var(--accent-color); padding: 14px 22px; margin: 25px 0; background: var(--bg-card); color: var(--text-main); border-radius: 0 4px 4px 0; }
.article-body .callout-note, .bejson-cms-article .callout-note { border-left-color: var(--text-main); }
.article-body .callout-tip, .bejson-cms-article .callout-tip { border-left-color: var(--text-muted); }
.article-body .callout-important, .bejson-cms-article .callout-important { border-left-color: var(--primary-color, #DE2626); }
.article-body .callout-warning, .bejson-cms-article .callout-warning { border-left-color: var(--primary-color, #DE2626); }
.article-body .callout-caution, .bejson-cms-article .callout-caution { border-left-color: var(--primary-color, #DE2626); }
.article-body hr, .bejson-cms-article hr { border: none; border-top: 1px solid var(--border-color); margin: 40px 0; }
.article-body del, .bejson-cms-article del { color: var(--text-muted); text-decoration: line-through; }
.table-container, .table-responsive, .horizontal-scroll-container { width: 100%; max-width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; margin: 25px 0 35px 0; border: 1px solid var(--border-color); border-radius: var(--radius); background: var(--bg-card); }
.table-container table, .table-responsive table { width: 100%; border-collapse: collapse; margin: 0; font-size: 0.95rem; text-align: left; min-width: 600px; display: table; }
.article-body table { width: 100%; border-collapse: collapse; margin: 25px 0 35px 0; font-size: 0.95rem; text-align: left; display: block; max-width: 100% !important; overflow-x: auto; -webkit-overflow-scrolling: touch; border: 1px solid var(--border-color); border-radius: var(--radius); background: var(--bg-card); }
.article-body th, .article-body td { padding: 12px 18px; border-bottom: 1px solid var(--border-color); border-right: 1px solid var(--border-color); line-height: 1.5; }
.article-body th:last-child, .article-body td:last-child { border-right: none; }
.article-body tr:last-child td { border-bottom: none; }
.article-body th { background: rgba(222, 38, 38, 0.12); color: var(--accent-color); font-weight: 800; text-transform: uppercase; font-size: 0.8rem; letter-spacing: 1px; white-space: nowrap; }
.article-body tr:hover { background: rgba(222, 38, 38, 0.05); }

.sidebar-widget { margin-bottom: 50px; }
.widget-title { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 3px; color: var(--accent-color); font-weight: 900; margin-bottom: 25px; display: flex; align-items: center; gap: 15px; }
.widget-title::after { content: ""; height: 1px; background: var(--border-color); flex: 1; }
.category-list li { margin-bottom: 12px; }
.category-list a { display: block; padding: 10px 15px; background: var(--bg-card); border: 1px solid var(--border-color); font-weight: 700; font-size: 0.9rem; border-radius: var(--radius); }
.category-list a:hover { background: var(--accent-color); border-color: var(--accent-color); color: white; transform: translateX(5px); }

.site-footer { background: var(--bg-footer); color: var(--text-muted); padding: 80px 0; border-top: 1px solid var(--border-color); margin-top: auto; }
.footer-content { display: flex; justify-content: space-between; align-items: center; }
.footer-bottom-notice { text-align: center; font-size: 0.75rem; margin-top: 25px; color: var(--text-muted); }
.footer-bottom-notice a { color: inherit; text-decoration: underline; }
.footer-bottom-notice a:hover { color: var(--accent-color); }
.copyright strong { color: var(--text-main); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(350px, 1fr)); gap: 40px; }

/* --- Topical Links 2-Column Grid --- */
.topical-links-section { margin: 35px 0 24px 0; padding-top: 20px; border-top: 1px solid var(--border); box-sizing: border-box; }
.topical-links-heading { font-size: 1.15rem; font-weight: 700; margin-bottom: 16px; color: var(--text-main); display: flex; align-items: center; gap: 8px; }
.topical-links-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; width: 100%; box-sizing: border-box; }
.topical-link-card { display: flex; align-items: flex-start; gap: 14px; background: var(--card-bg, #ffffff); border: 1px solid var(--border, #e5e7eb); border-radius: 6px; padding: 14px 16px; text-decoration: none !important; color: inherit !important; transition: transform 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease; box-sizing: border-box; }
.topical-link-card:hover { border-color: #DE2626 !important; transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.08); }
.topical-link-icon { font-size: 1.5rem; line-height: 1; flex-shrink: 0; margin-top: 2px; }
.topical-link-details { display: flex; flex-direction: column; gap: 3px; min-width: 0; flex: 1; }
.topical-link-badge { font-size: 0.68rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: #DE2626; }
.topical-link-title { font-size: 0.95rem; font-weight: 600; color: var(--text-main, #111827); line-height: 1.3; word-break: break-word; }
.topical-link-host { font-size: 0.78rem; color: var(--text-muted, #6b7280); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 600px) {
    .topical-links-grid { grid-template-columns: 1fr; }
}
"""




_CSS_SHARED = _CSS_SHARED + """
/* === SITE BREADCRUMBS === */
.site-breadcrumbs {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: nowrap;
    overflow-x: auto;
    white-space: nowrap;
    scrollbar-width: none;
    -webkit-overflow-scrolling: touch;
    margin: 0 0 10px 0;
    padding: 2px 0;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: var(--text-muted);
}
.site-breadcrumbs::-webkit-scrollbar { display: none; }
.site-breadcrumbs .crumb-link {
    color: var(--crumb-link-color, #DE2626);
    text-decoration: none;
    transition: color 0.15s ease, opacity 0.15s ease;
}
.site-breadcrumbs .crumb-link:hover {
    color: var(--crumb-link-hover, #991B1B);
    text-decoration: underline;
}
.site-breadcrumbs .crumb-sep {
    color: var(--text-muted);
    opacity: 0.45;
    user-select: none;
}
.site-breadcrumbs .crumb-current {
    color: var(--text-muted);
    font-weight: 500;
}
"""


_CSS_SHARED = _CSS_SHARED + """
/* === COMPACT MOBILE-SAFE FOOTER & SIDEBAR CONNECT === */
.site-footer {
    padding: 28px 0 22px !important;
    margin-top: 40px !important;
}
.footer-content {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px 20px;
}
.footer-links {
    display: flex;
    flex-wrap: wrap;
    gap: 14px 18px !important;
}
.social-links-sidebar {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.social-links-sidebar .social-btn {
    display: block;
    background: transparent !important;
    border: none !important;
    padding: 6px 2px !important;
    color: var(--text-main) !important;
    font-weight: 600;
    font-size: 0.9rem;
    text-decoration: none;
    text-align: left;
}
.social-links-sidebar .social-btn:hover {
    color: var(--primary-color) !important;
}
"""


def ensure_default_stylesheets(styles_dir: Optional[str | Path] = None, force: bool = False) -> list[str]:
    """Write light.css and dark.css into `styles_dir` if missing (or when `force=True`)."""
    target_dir = str(styles_dir) if styles_dir else str(get_default_paths().styles_dir)
    os.makedirs(target_dir, exist_ok=True)
    written: list[str] = []
    for fname, content in (
        ("light.css", _LIGHT_ROOT + _CSS_SHARED),
        ("dark.css", _DARK_ROOT + _CSS_SHARED),
    ):
        fpath = os.path.join(target_dir, fname)
        if force or not os.path.exists(fpath):
            with open(fpath, "w", encoding="utf-8") as fh:
                fh.write(content)
            written.append(fpath)
    return written


def list_stylesheets(styles_dir: Optional[str | Path] = None) -> list[str]:
    """Return sorted list of `.css` filenames in `styles_dir`."""
    target_dir = str(styles_dir) if styles_dir else str(get_default_paths().styles_dir)
    if not os.path.exists(target_dir):
        return []
    return sorted(f for f in os.listdir(target_dir) if f.endswith(".css"))


def is_dark_theme(stylesheet_name: Optional[str] = None) -> bool:
    sheet = (stylesheet_name or "light.css").lower()
    return "dark" in sheet


def get_theme_default_card(stylesheet_name: Optional[str] = None) -> str:
    return DEFAULT_FEED_CARD_DARK if is_dark_theme(stylesheet_name) else DEFAULT_FEED_CARD_LIGHT


# Backward-compatible aliases
_write_default_stylesheets = ensure_default_stylesheets
_list_stylesheets = list_stylesheets
_is_dark_theme = is_dark_theme
_get_theme_default_card = get_theme_default_card
