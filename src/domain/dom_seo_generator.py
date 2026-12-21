# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: SEO Sitemap, Robots.txt, Web Manifest, OpenGraph & JSON-LD Generator.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import html as _html_mod
import json
from pathlib import Path
from typing import Optional


def _sanitize_http_url(url: Optional[str]) -> str:
    """Reject CR/LF/NUL/whitespace-injected strings and allow only http:// or https:// URLs."""
    raw = (url or "").strip()
    if not raw or any(ch in raw for ch in ("\r", "\n", "\x00", " ", "\t")):
        return ""
    low = raw.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return raw
    return ""


def _xml_escape(text: Optional[str]) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def write_sitemap_and_robots(
    output_dir: str | Path,
    base_url: str,
    feed_items: list[dict],
    categories: list[dict],
) -> tuple[Path, Path]:
    """Write `sitemap.xml` and `robots.txt` into `output_dir`."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    base = (_sanitize_http_url(base_url) or "https://example.com").rstrip("/")

    urls: list[tuple[str, Optional[str]]] = [
        (base + "/", None),
        (f"{base}/apps/", None),
        (f"{base}/projects/", None),
    ]
    for cat in categories:
        c_slug = cat.get("cat_slug") or cat.get("category_slug") or "uncategorized"
        urls.append((f"{base}/category/{c_slug}/", None))

    for x in feed_items:
        if x.get("type") not in ("page", "app", "project", "news"):
            continue
        link = x.get("link") or ""
        if link.endswith("index.html"):
            link = link[: -len("index.html")]
        urls.append((f"{base}/{link.lstrip('/')}", x.get("date")))

    entries = []
    for loc, lastmod in urls:
        lastmod_tag = f"<lastmod>{_xml_escape(lastmod)}</lastmod>" if lastmod else ""
        entries.append(f"  <url><loc>{_xml_escape(loc)}</loc>{lastmod_tag}</url>")

    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    sitemap_path = out_path / "sitemap.xml"
    sitemap_path.write_text(sitemap_xml, encoding="utf-8")

    robots_txt = f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n"
    robots_path = out_path / "robots.txt"
    robots_path.write_text(robots_txt, encoding="utf-8")
    return sitemap_path, robots_path


def write_web_manifest(
    output_dir: str | Path,
    site_title: str,
    site_description: str,
    theme_color: str = "#DE2626",
    background_color: str = "#000000",
) -> Path:
    """Write `site.webmanifest` pointing to the generated 192x192 and 512x512 PWA icons."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": site_title or "BEJSON_CMS",
        "short_name": (site_title or "BEJSON")[:24],
        "description": site_description or "",
        "start_url": "/",
        "display": "standalone",
        "theme_color": theme_color,
        "background_color": background_color,
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    manifest_path = out_path / "site.webmanifest"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def build_json_ld_script(
    page_type: str,
    title: str,
    description: str,
    url: str,
    site_title: str,
    base_url: str,
    image_url: str = "",
    date_published: str = "",
    author: str = "",
    rich_images: Optional[list[str]] = None,
) -> str:
    """Emit an XSS-safe JSON-LD <script> block for WebSite, Article, NewsArticle, or CollectionPage."""
    base = _sanitize_http_url(base_url).rstrip("/")
    images: list[str] = []
    if image_url:
        images.append(image_url)
    for r_img in (rich_images or []):
        if r_img and r_img not in images:
            images.append(r_img)

    ptype = (page_type or "website").lower().strip()
    if ptype == "home":
        payload: dict = {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": site_title,
            "description": description,
            "url": url or (base + "/" if base else ""),
        }
    elif ptype in ("news", "page", "post", "project"):
        schema_type = "NewsArticle" if ptype == "news" else "Article"
        payload = {
            "@context": "https://schema.org",
            "@type": schema_type,
            "headline": title,
            "description": description,
            "mainEntityOfPage": url,
            "author": {"@type": "Person", "name": author or site_title},
            "publisher": {
                "@type": "Organization",
                "name": site_title,
                "logo": {"@type": "ImageObject", "url": f"{base}/icon-512.png"} if base else None,
            },
        }
        if date_published:
            payload["datePublished"] = date_published
        if images:
            payload["image"] = images
        if payload["publisher"]["logo"] is None:
            del payload["publisher"]["logo"]
    else:
        payload = {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": title,
            "description": description,
            "url": url,
        }
        if images:
            payload["image"] = images

    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{safe_json}</script>'


def build_seo_meta_tags(
    page_type: str,
    title: str,
    description: str,
    current_url: str,
    site_title: str,
    base_url: str,
    og_image_url: str,
    og_image_type: str = "image/png",
    date_published: str = "",
    author: str = "",
) -> dict[str, str]:
    """Build complete Open Graph, Twitter Card, Canonical, and JSON-LD template tags."""
    base = _sanitize_http_url(base_url).rstrip("/")
    rich_images = (
        [
            f"{base}/assets/rich/default_rich_16x9.jpg",
            f"{base}/assets/rich/default_rich_4x3.jpg",
            f"{base}/assets/rich/default_rich_1x1.jpg",
        ]
        if base
        else []
    )
    is_article = (page_type or "").lower() in ("page", "post", "news", "project")
    clean_current_url = _sanitize_http_url(current_url)
    clean_og_url = _sanitize_http_url(og_image_url)
    safe_url = _html_mod.escape(clean_current_url, quote=True)
    safe_alt = _html_mod.escape(
        f"{title} — {site_title}" if title and title != site_title else (site_title or title),
        quote=True,
    )
    canonical_html = f'<link rel="canonical" href="{safe_url}">' if clean_current_url else ""

    return {
        "seo_description": _html_mod.escape(description or "", quote=True),
        "seo_author": _html_mod.escape(author or site_title or "", quote=True),
        "seo_image": _html_mod.escape(clean_og_url, quote=True),
        "og_type": "article" if is_article else "website",
        "og_image_width": "1200",
        "og_image_height": "630",
        "og_image_type": og_image_type,
        "og_image_alt": safe_alt,
        "current_url": safe_url,
        "canonical_link_html": canonical_html,
        "json_ld_html": build_json_ld_script(
            page_type=page_type,
            title=title,
            description=description,
            url=clean_current_url,
            site_title=site_title,
            base_url=base_url,
            image_url=clean_og_url,
            date_published=date_published,
            author=author,
            rich_images=rich_images,
        ),
    }

# Backward-compatible alias
_write_sitemap_and_robots = write_sitemap_and_robots
