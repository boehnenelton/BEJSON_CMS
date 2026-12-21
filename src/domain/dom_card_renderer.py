# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: Deterministic Feed Cards, Dynamic Light/Dark Default
Overlay Media, Navigation Bars, Sidebar, Excerpts, Ads, Related Blocks, and
Topical Links.

Pure Python — zero Flask dependency, zero implicit `_state` coupling.
`theme_stylesheet` is passed explicitly everywhere.
"""

from __future__ import annotations

import logging

import html as _html_mod
import json
import random
import re
from typing import Any, Optional
from urllib.parse import urlparse

from domain.dom_theme_engine import get_theme_default_card, is_dark_theme
from infra.inf_paths import (
    DEFAULT_FEATURED_IMAGE,
    DEFAULT_FEED_CARD_DARK,
    DEFAULT_FEED_CARD_LIGHT,
)



def sanitize_href(raw_url: Any, fallback: str = "#") -> str:
    """Allow only http(s), relative paths, or fragment anchors; block javascript:/data:/vbscript:."""
    cleaned = str(raw_url or "").strip()
    if not cleaned:
        return fallback
    lower = cleaned.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:")):
        return fallback
    return _html_mod.escape(cleaned, quote=True)


def generate_horizontal_category_bar(categories: list[dict], rel_prefix: str = "") -> str:
    """Generate a single-row horizontal scroll category inline link list (dock strip)."""
    pills = [f'<a href="{rel_prefix}index.html" class="home-category-pill">All</a>']
    for c in categories:
        c_name = c.get("cat_name") or c.get("category_name")
        c_slug = c.get("cat_slug") or c.get("category_slug")
        if c_name and c_slug:
            esc_name = _html_mod.escape(str(c_name))
            pills.append(f'<a href="{rel_prefix}category/{c_slug}/index.html" class="home-category-pill">{esc_name}</a>')

    pills_html = "".join(pills)
    return (
        '<div class="home-category-bar-wrap">'
        '<span class="home-category-bar-label">Categories</span>'
        f'<nav class="home-category-bar" aria-label="Categories">{pills_html}</nav>'
        '</div>'
    )


def get_sidebar_html(categories: list[dict], rel_prefix: str) -> str:
    html = ""
    for c in categories:
        c_name = c.get("cat_name")
        c_slug = c.get("cat_slug")
        if c_name and c_slug:
            html += f'<li><a href="{_html_mod.escape(rel_prefix, quote=True)}category/{_html_mod.escape(str(c_slug), quote=True)}/index.html">{_html_mod.escape(str(c_name))}</a></li>'
    return html


def get_apps_nav_html(standalone_apps: list[dict], rel_prefix: str) -> str:
    html = f'<li><a href="{rel_prefix}apps/index.html">All Applications</a></li>'
    for sa in standalone_apps:
        app_name = sa.get("app_name")
        app_slug = sa.get("app_slug")
        app_entry = sa.get("app_entry_file", "index.html")
        if app_name and app_slug:
            html += f'<li><a href="{_html_mod.escape(rel_prefix, quote=True)}apps/{_html_mod.escape(str(app_slug), quote=True)}/{_html_mod.escape(str(app_entry), quote=True)}">{_html_mod.escape(str(app_name))}</a></li>'
    return html


def get_projects_nav_html(project_items: list[dict], categories: list[dict], rel_prefix: str) -> str:
    """Build dropdown/sidebar sublinks for All Projects and individual project pages."""
    html = f'<li><a href="{rel_prefix}projects/index.html">All Projects</a></li>'
    for proj in project_items:
        p_title = proj.get("page_title")
        p_slug = proj.get("page_slug")
        if p_title and p_slug:
            html += f'<li><a href="{_html_mod.escape(rel_prefix, quote=True)}projects/{_html_mod.escape(str(p_slug), quote=True)}/index.html">{_html_mod.escape(str(p_title))}</a></li>'
    return html


def get_custom_nav_html(nav_records: list[dict], rel_prefix: str) -> str:
    """Build custom nav links using relative traversal for internal leading-'/' paths."""
    parts: list[str] = []
    for n in nav_records:
        raw_url = str(n.get("nav_target_url", "#")).strip()
        if raw_url.startswith("/apps/") or raw_url.startswith("apps/"):
            continue
        if raw_url.startswith("/") and not raw_url.startswith("//"):
            resolved_url = f"{rel_prefix}{raw_url.lstrip('/')}"
        else:
            resolved_url = raw_url
        parts.append(f"<li><a href='{sanitize_href(resolved_url)}'>{_html_mod.escape(str(n.get('nav_display_label', 'Link')))}</a></li>")
    return "".join(parts)


def generate_excerpt(html_content: str, word_limit: int = 30) -> str:
    """Plain-text excerpt from an HTML body: strip tags, collapse whitespace, truncate."""
    if not html_content:
        return ""
    stripped = _html_mod.unescape(re.sub(r"<[^>]+>", " ", html_content))
    stripped = re.sub(r"\s+", " ", stripped).strip()
    words = stripped.split(" ")
    if len(words) <= word_limit:
        return stripped
    return " ".join(words[:word_limit]) + "..."


def is_missing_or_default_image(img_name: Optional[str]) -> bool:
    if not img_name:
        return True
    cleaned = str(img_name).strip().lower()
    return cleaned in (
        "",
        "none",
        DEFAULT_FEATURED_IMAGE.lower(),
        DEFAULT_FEED_CARD_LIGHT.lower(),
        DEFAULT_FEED_CARD_DARK.lower(),
        "bejson_brand_3_icon.jpeg",
    )


def escape_overlay_text(text: Any) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def render_default_overlay_card_media(
    title: str,
    category: str,
    rel_prefix: str,
    theme_stylesheet: Optional[str] = None,
    wrapper_class: str = "card-img-container",
    img_class: str = "card-img",
    img_fit_style: str = "",
) -> str:
    is_dark = is_dark_theme(theme_stylesheet)
    theme_cls = "card-theme-dark" if is_dark else "card-theme-light"
    base_img = get_theme_default_card(theme_stylesheet)
    base_url = f"{rel_prefix}assets/{base_img}"
    safe_title = escape_overlay_text(title or "Untitled")
    safe_cat = escape_overlay_text(category or "BEJSON")
    style_attr = f' style="{img_fit_style}"' if img_fit_style else ""
    return (
        f'<div class="{wrapper_class} card-default-media {theme_cls}">'
        f'<img src="{base_url}" class="{img_class}"{style_attr} alt="{safe_title}">'
        f'<div class="card-text-overlay">'
        f'<span class="card-overlay-title">{safe_title}</span>'
        f'<span class="card-overlay-accent"></span>'
        f'<span class="card-overlay-meta">{safe_cat}</span>'
        f'</div>'
        f'</div>'
    )


def generate_card_html(
    item: dict,
    link: str,
    target_attr: str,
    label: str,
    p_date: str,
    p_auth: str,
    rel_prefix: str,
    desc: str = "",
    theme_stylesheet: Optional[str] = None,
) -> str:
    f_img = item.get("page_featured_img")
    page_title = item.get("page_title", "")
    cat_meta = item.get("page_cat_name") or label or "BEJSON"
    is_dark = is_dark_theme(theme_stylesheet)
    theme_cls = "card-theme-dark" if is_dark else "card-theme-light"
    fallback_url = f"{rel_prefix}assets/{get_theme_default_card(theme_stylesheet)}"

    img_fit_style = "object-fit:contain; background:var(--img-placeholder);" if label == "APP" else ""

    if not is_missing_or_default_image(f_img):
        img_path = f"{rel_prefix}assets/{f_img}"
        safe_title = escape_overlay_text(page_title)
        safe_cat = escape_overlay_text(cat_meta)
        img_html = (
            f'<div class="card-img-container {theme_cls}">'
            f'<img src="{img_path}" class="card-img" style="{img_fit_style}" alt="{safe_title}" '
            f'onerror="this.onerror=null;this.src=\'{fallback_url}\';this.parentElement.classList.add(\'card-default-media\',\'card-overlay-visible\')">'
            f'<div class="card-text-overlay card-text-overlay-fallback">'
            f'<span class="card-overlay-title">{safe_title}</span>'
            f'<span class="card-overlay-accent"></span>'
            f'<span class="card-overlay-meta">{safe_cat}</span>'
            f'</div>'
            f'</div>'
        )
    else:
        img_html = render_default_overlay_card_media(
            title=page_title,
            category=cat_meta,
            rel_prefix=rel_prefix,
            theme_stylesheet=theme_stylesheet,
            wrapper_class="card-img-container",
            img_class="card-img",
            img_fit_style="",
        )

    safe_desc = _html_mod.escape(_html_mod.unescape(str(desc))) if desc else ""
    desc_html = (
        f'<p class="card-desc" style="font-size:0.85rem; color:var(--text-muted); margin-top:10px; '
        f'display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden;">{safe_desc}</p>'
        if safe_desc
        else ""
    )
    return (
        f'<a href="{sanitize_href(link)}" class="card"{target_attr}>{img_html}'
        f'<div class="card-content"><span class="card-type">{_html_mod.escape(str(label))}</span>'
        f'<h3>{_html_mod.escape(str(page_title))}</h3>{desc_html}<div class="card-meta">{_html_mod.escape(str(p_date))}</div></div></a>'
    )


def generate_ad_block(ad_units: list[dict], rel_prefix: str, zone: str = "sidebar") -> str:
    active = [a for a in ad_units if a.get("ad_active") and a.get("ad_zone", "sidebar") == zone]
    if not active:
        return ""
    selected = random.choice(active)
    return f'''
    <div class="sidebar-widget ad-widget">
        <h3 class="widget-title">Sponsored</h3>
        <a href="{sanitize_href(selected.get('ad_target_url', '#'))}" target="_blank" rel="noopener noreferrer">
            <img src="{_html_mod.escape(rel_prefix, quote=True)}assets/{_html_mod.escape(str(selected.get('ad_banner_url', '')), quote=True)}" style="width:100%; height:auto;">
        </a>
    </div>'''


def generate_related_block(
    items: list[dict],
    current_item: dict,
    default_author: str,
    categories: list[dict],
    rel_prefix: str = "../../../",
    theme_stylesheet: Optional[str] = None,
) -> str:
    rel_cat = current_item.get("page_cat_name")
    related = [
        i
        for i in items
        if i.get("page_cat_name") == rel_cat and i.get("page_uuid") != current_item.get("page_uuid")
    ]
    if not related:
        return ""

    random.shuffle(related)
    selected = related[:3]
    grid_html = ""
    for s in selected:
        cat_obj = next((c for c in categories if c.get("cat_name") == s.get("page_cat_name")), None)
        cat_slug = cat_obj["cat_slug"] if cat_obj and cat_obj.get("cat_slug") else "uncategorized"
        itype = s.get("page_type", "page")
        permalink = (
            f"{rel_prefix}projects/{s['page_slug']}/index.html"
            if itype == "project"
            else f"{rel_prefix}{itype}/{cat_slug}/{s['page_slug']}/index.html"
        )
        p_date = s.get("page_created_at") or ""
        grid_html += generate_card_html(
            s,
            permalink,
            "",
            itype.upper(),
            p_date,
            default_author,
            rel_prefix,
            theme_stylesheet=theme_stylesheet,
        )

    return f"""
    <hr style="border:0; border-top:1px solid #eee; margin:40px 0;">
    <h3 style="margin-bottom:20px; font-weight:800; color:#333;">Related Content</h3>
    <div class="grid">{grid_html}</div>
    """


def generate_topical_links_block(item: dict, external_media_records: list[dict]) -> str:
    raw_links = item.get("page_topical_links")
    if not raw_links:
        return ""

    link_ids: list[str] = []
    if isinstance(raw_links, list):
        link_ids = [str(x).strip() for x in raw_links if str(x).strip()]
    elif isinstance(raw_links, str):
        raw_trimmed = raw_links.strip()
        if raw_trimmed.startswith("[") and raw_trimmed.endswith("]"):
            try:
                parsed = json.loads(raw_trimmed)
                if isinstance(parsed, list):
                    link_ids = [str(x).strip() for x in parsed if str(x).strip()]
            except Exception as exc:
                logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
        if not link_ids:
            link_ids = [x.strip() for x in raw_trimmed.replace(",", " ").split() if x.strip()]

    if not link_ids:
        return ""

    external_map = {str(rec.get("extmedia_uuid")): rec for rec in external_media_records if rec.get("extmedia_uuid")}
    matched_records = [external_map[lid] for lid in link_ids if lid in external_map]
    if not matched_records:
        return ""

    type_meta = {
        "github": {"icon": "💻", "badge": "GitHub Repository"},
        "video": {"icon": "🎬", "badge": "Video Showcase"},
        "youtube": {"icon": "🎬", "badge": "Video Showcase"},
        "demo": {"icon": "🚀", "badge": "Live Project Demo"},
        "doc": {"icon": "📄", "badge": "Documentation"},
        "pdf": {"icon": "📑", "badge": "PDF Document"},
        "website": {"icon": "🌐", "badge": "External Resource"},
        "image": {"icon": "🖼️", "badge": "Image Embed"},
        "other": {"icon": "🔗", "badge": "Related Link"},
    }

    cards_html: list[str] = []
    for rec in matched_records:
        raw_type = (rec.get("extmedia_type") or "other").lower().strip()
        meta = type_meta.get(raw_type, {"icon": "🔗", "badge": raw_type.title() or "Related Link"})
        name = _html_mod.escape(rec.get("extmedia_name") or "Link")
        url = rec.get("extmedia_url") or "#"
        try:
            parsed_url = urlparse(url)
            display_host = parsed_url.netloc or url
        except Exception:
            display_host = url
        display_host = _html_mod.escape(display_host)

        cards_html.append(
            f'''        <a href="{_html_mod.escape(url)}" target="_blank" rel="noopener noreferrer" class="topical-link-card type-{_html_mod.escape(raw_type)}">
            <div class="topical-link-icon">{meta["icon"]}</div>
            <div class="topical-link-details">
                <span class="topical-link-badge">{meta["badge"]}</span>
                <strong class="topical-link-title">{name}</strong>
                <span class="topical-link-host">{display_host} &nearr;</span>
            </div>
        </a>'''
        )

    grid_html = "\n".join(cards_html)
    return f"""
    <section class="topical-links-section">
        <h3 class="topical-links-heading">Topical Links &amp; Project Resources</h3>
        <div class="topical-links-grid">
{grid_html}
        </div>
    </section>
    """




TYPE_BREADCRUMB_LABELS = {
    "post": "Posts",
    "blog": "Posts",
    "article": "Posts",
    "page": "Pages",
    "project": "Projects",
    "app": "Applications",
    "video": "Videos",
    "document": "Documents",
    "news": "News",
    "category": "Categories",
}


def generate_breadcrumbs_html(
    page_type: str,
    title: str = "",
    rel_prefix: str = "",
    cat_name: str = "",
    cat_slug: str = "",
    is_feed: bool = False,
) -> str:
    """
    Build a semantic, type-anchored HTML breadcrumb trail:
    - Home:           (omitted — returns empty string)
    - Post / Page:    Home / Posts (or Pages) / <Category> / <Title>
    - Project:        Home / Projects / <Title>
    - Projects Feed:  Home / Projects
    - Apps Feed:      Home / Applications
    - Category Feed:  Home / Categories / <Category>
    """
    norm_type = (page_type or "page").strip().lower()
    safe_prefix = _html_mod.escape(rel_prefix or "", quote=True)
    crumbs: list[tuple[str, Optional[str]]] = []

    if norm_type == "home":
        return ""
    else:
        crumbs.append(("Home", f"{safe_prefix}index.html"))
        type_label = TYPE_BREADCRUMB_LABELS.get(norm_type, norm_type.capitalize())

        if is_feed:
            if norm_type == "category" and title:
                crumbs.append(("Categories", f"{safe_prefix}index.html"))
                crumbs.append((title, None))
            else:
                crumbs.append((title or type_label, None))
        elif norm_type == "project":
            crumbs.append(("Projects", f"{safe_prefix}projects/index.html"))
            if title:
                crumbs.append((title, None))
        elif norm_type == "app":
            crumbs.append(("Applications", f"{safe_prefix}apps/index.html"))
            if title:
                crumbs.append((title, None))
        else:
            # Post / Page / Video / Document: anchor on type, then category, then title
            crumbs.append((type_label, f"{safe_prefix}index.html"))
            if cat_name:
                slug = _html_mod.escape(cat_slug or "uncategorized", quote=True)
                crumbs.append((cat_name, f"{safe_prefix}category/{slug}/index.html"))
            if title:
                crumbs.append((title, None))

    parts: list[str] = []
    for idx, (label, href) in enumerate(crumbs):
        safe_label = _html_mod.escape(str(label))
        is_last = idx == len(crumbs) - 1
        if idx > 0:
            parts.append('<span class="crumb-sep" aria-hidden="true">/</span>')
        if href and not is_last:
            parts.append(f'<a href="{href}" class="crumb-link">{safe_label}</a>')
        else:
            parts.append(f'<span class="crumb-current" aria-current="page">{safe_label}</span>')
    return '<nav class="site-breadcrumbs" aria-label="Breadcrumb">' + "".join(parts) + "</nav>"




def generate_featured_news_stage_html(
    news_entry: Optional[dict],
    rel_prefix: str = "",
    theme_stylesheet: Optional[str] = None,
) -> str:
    """Render the primary Featured News stage (dominant right column on desktop, below Recent Pages on mobile)."""
    if not news_entry:
        return ""
    item = news_entry.get("item") or {}
    title = item.get("page_title") or "Latest News"
    cat = item.get("page_cat_name") or "News"
    date = news_entry.get("date") or ""
    link = sanitize_href(news_entry.get("link") or "#")
    desc = _html_mod.escape(_html_mod.unescape(str(news_entry.get("desc") or "")))
    f_img = item.get("page_featured_img")

    if not is_missing_or_default_image(f_img):
        safe_title = escape_overlay_text(title)
        fallback_url = f"{rel_prefix}assets/{get_theme_default_card(theme_stylesheet)}"
        media_html = (
            f'<div class="featured-news-media">'
            f'<img src="{_html_mod.escape(rel_prefix, quote=True)}assets/{_html_mod.escape(str(f_img), quote=True)}" '
            f'alt="{safe_title}" class="featured-news-img" '
            f'onerror="this.onerror=null;this.src=\'{fallback_url}\'">'
            f'</div>'
        )
    else:
        media_html = render_default_overlay_card_media(
            title=title,
            category=cat,
            rel_prefix=rel_prefix,
            theme_stylesheet=theme_stylesheet,
            wrapper_class="featured-news-media",
            img_class="featured-news-img",
        )

    desc_html = f'<p class="featured-news-excerpt">{desc}</p>' if desc else ""
    return (
        f'<article class="featured-news-stage">'
        f'<a href="{link}" class="featured-news-media-link">{media_html}</a>'
        f'<div class="featured-news-body">'
        f'<div class="featured-news-kicker">FEATURED NEWS &middot; {_html_mod.escape(str(cat))}</div>'
        f'<h2 class="featured-news-title"><a href="{link}">{_html_mod.escape(str(title))}</a></h2>'
        f'{desc_html}'
        f'<div class="featured-news-footer">'
        f'<span class="featured-news-date">{_html_mod.escape(str(date))}</span>'
        f'<a href="{link}" class="featured-news-cta">Read Full Story &rarr;</a>'
        f'</div>'
        f'</div>'
        f'</article>'
    )


def generate_recent_post_spotlight_html(
    post_entry: Optional[dict],
    rel_prefix: str = "",
    theme_stylesheet: Optional[str] = None,
) -> str:
    """Render the Most Recent Post spotlight card including its featured image."""
    if not post_entry:
        return ""
    item = post_entry.get("item") or {}
    title = item.get("page_title") or "Untitled"
    cat = item.get("page_cat_name") or post_entry.get("type", "POST").upper()
    date = post_entry.get("date") or ""
    link = sanitize_href(post_entry.get("link") or "#")
    desc = _html_mod.escape(_html_mod.unescape(str(post_entry.get("desc") or "")))
    f_img = item.get("page_featured_img")

    if not is_missing_or_default_image(f_img):
        safe_title = escape_overlay_text(title)
        fallback_url = f"{rel_prefix}assets/{get_theme_default_card(theme_stylesheet)}"
        media_html = (
            f'<div class="spotlight-media">'
            f'<img src="{_html_mod.escape(rel_prefix, quote=True)}assets/{_html_mod.escape(str(f_img), quote=True)}" '
            f'alt="{safe_title}" class="spotlight-img" '
            f'onerror="this.onerror=null;this.src=\'{fallback_url}\'">'
            f'</div>'
        )
    else:
        media_html = render_default_overlay_card_media(
            title=title,
            category=cat,
            rel_prefix=rel_prefix,
            theme_stylesheet=theme_stylesheet,
            wrapper_class="spotlight-media",
            img_class="spotlight-img",
        )

    desc_html = f'<p class="spotlight-excerpt">{desc}</p>' if desc else ""
    return (
        f'<section class="recent-post-spotlight">'
        f'<div class="spotlight-section-label">Most Recent Post</div>'
        f'<a href="{link}" class="spotlight-card">'
        f'{media_html}'
        f'<div class="spotlight-body">'
        f'<span class="spotlight-kicker">{_html_mod.escape(str(cat))}</span>'
        f'<h3 class="spotlight-title">{_html_mod.escape(str(title))}</h3>'
        f'{desc_html}'
        f'<span class="spotlight-date">{_html_mod.escape(str(date))}</span>'
        f'</div>'
        f'</a>'
        f'</section>'
    )


def generate_minimal_link_list_html(entries: list[dict], limit: int = 10) -> str:
    """Render an image-free minimal list of newest page links (mobile caps at top 5 via CSS)."""
    selected = [e for e in (entries or []) if e.get("item")][:limit]
    if not selected:
        return '<p class="minimal-feed-empty">No recent pages yet.</p>'
    rows: list[str] = []
    for entry in selected:
        item = entry.get("item") or {}
        title = _html_mod.escape(str(item.get("page_title") or "Untitled"))
        link = sanitize_href(entry.get("link") or "#")
        target = entry.get("target_attr") or ""
        date = _html_mod.escape(str(entry.get("date") or ""))
        cat = _html_mod.escape(str(item.get("page_cat_name") or entry.get("type", "page").upper()))
        rows.append(
            f'<li class="minimal-feed-item">'
            f'<a href="{link}"{target} class="minimal-feed-link">'
            f'<span class="minimal-feed-title">{title}</span>'
            f'<span class="minimal-feed-meta">{cat} &middot; {date}</span>'
            f'</a>'
            f'</li>'
        )
    return '<ul class="minimal-feed-list">' + "".join(rows) + '</ul>'


# Backward-compatible aliases
_generate_horizontal_category_bar = generate_horizontal_category_bar
_get_sidebar_html = get_sidebar_html
_get_apps_nav_html = get_apps_nav_html
_get_projects_nav_html = get_projects_nav_html
_get_custom_nav_html = get_custom_nav_html
_generate_excerpt = generate_excerpt
_is_missing_or_default_image = is_missing_or_default_image
_escape_overlay_text = escape_overlay_text
_render_default_overlay_card_media = render_default_overlay_card_media
_generate_card_html = generate_card_html
_generate_ad_block = generate_ad_block
_generate_related_block = generate_related_block
_generate_topical_links_block = generate_topical_links_block
