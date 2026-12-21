# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: HTML & Markdown Bulk Import Pipeline.

Pure Python — zero Flask dependency. Handles Word HTML cleanup, frontmatter/
title extraction, Markdown-to-HTML conversion, and transactional handoff to
`svc_content_manager.create_page()`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from infra.inf_paths import CMSPaths, ensure_lib_on_syspath
from services.svc_content_manager import create_page

ensure_lib_on_syspath()
import lib_bejson_CMS_md2html as md2html  # noqa: E402


def strip_word_html(html_text: str) -> str:
    """Clean noisy Microsoft Word / Google Docs inline styles and Mso markup."""
    if not html_text:
        return ""
    cleaned = re.sub(r"<!--\[if.*?<!\[endif\]-->", "", html_text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<o:p>\s*</o:p>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+class="Mso[^"]*"', "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+style="[^"]*mso-[^"]*"', "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def extract_from_html(raw_html: str, fallback_title: str = "Imported Page") -> tuple[str, str]:
    """Extract (title, body_html) from a raw HTML document."""
    title = fallback_title
    m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    if m_title and m_title.group(1).strip():
        title = re.sub(r"<[^>]+>", "", m_title.group(1)).strip()
    else:
        m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", raw_html, re.IGNORECASE | re.DOTALL)
        if m_h1 and m_h1.group(1).strip():
            title = re.sub(r"<[^>]+>", "", m_h1.group(1)).strip()

    m_body = re.search(r"<body[^>]*>(.*?)</body>", raw_html, re.IGNORECASE | re.DOTALL)
    body = m_body.group(1) if m_body else raw_html
    return title, strip_word_html(body)


def extract_from_import_file(filepath: str | Path) -> tuple[str, str, str]:
    """
    Parse an uploaded `.html`, `.htm`, or `.md` file into
    `(title, html_body, markdown_body)`.
    """
    p = Path(filepath)
    raw = p.read_text(encoding="utf-8", errors="replace")
    fallback_title = p.stem.replace("_", " ").replace("-", " ").strip().title() or "Imported Page"
    if p.suffix.lower() in (".md", ".markdown"):
        title = fallback_title
        for line in raw.splitlines():
            s = line.strip()
            if s.startswith("# "):
                title = s[2:].strip()
                break
        body_html = md2html.cms_md_to_html(raw) if hasattr(md2html, "cms_md_to_html") else raw
        return title, body_html, raw
    title, body_html = extract_from_html(raw, fallback_title=fallback_title)
    return title, body_html, ""


def import_staged_file(
    filepath: str | Path,
    title: Optional[str] = None,
    category: str = "Uncategorized",
    author: str = "Anonymous",
    page_type: str = "page",
    paths: Optional[CMSPaths] = None,
) -> dict:
    """Import a staged file into MFDB via `svc_content_manager.create_page()`."""
    extracted_title, html_body, md_body = extract_from_import_file(filepath)
    final_title = (title or "").strip() or extracted_title
    return create_page(
        title=final_title,
        html_body=html_body,
        markdown_body=md_body,
        category=category,
        page_type=page_type,
        author=author,
        paths=paths,
    )
