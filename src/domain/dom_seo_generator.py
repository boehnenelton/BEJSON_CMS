"""
Tier 3 Domain Engine: SEO Sitemap, Robots.txt, and OpenGraph Meta Generator.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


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
    base = (base_url or "https://example.com").rstrip("/")

    urls: list[tuple[str, Optional[str]]] = [
        (base + "/", None),
        (f"{base}/apps/", None),
    ]
    for cat in categories:
        c_slug = cat.get("cat_slug") or "uncategorized"
        urls.append((f"{base}/category/{c_slug}/", None))

    for x in feed_items:
        if x.get("type") not in ("page", "app", "project"):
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


def resolve_og_meta(
    title: str,
    description: str,
    base_url: str,
    rel_url: str = "",
    featured_image: str = "",
) -> dict[str, str]:
    """Compute canonical OpenGraph / Twitter meta tags for a published page."""
    base = (base_url or "https://example.com").rstrip("/")
    canonical = f"{base}/{rel_url.lstrip('/')}" if rel_url else f"{base}/"
    og_image = f"{base}/assets/{featured_image}" if featured_image else ""
    return {
        "og_title": title or "",
        "og_description": description or "",
        "og_url": canonical,
        "og_image": og_image,
    }


_write_sitemap_and_robots = write_sitemap_and_robots
