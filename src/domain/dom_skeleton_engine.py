# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 3 Domain Engine: Skeleton Builder, Slot Discovery, Tag Interpolation, and
Home Bulletin Compiler.

Pure Python — zero Flask dependency, zero global `_state` coupling.
"""

from __future__ import annotations

import html as _html_mod
import os
import re
from pathlib import Path
from typing import Any, Optional

from infra.inf_db_context import get_db
from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths
ensure_lib_on_syspath()
from lib_bejson_Core_bejson_path_guard import bejson_safe_join

class SkeletonBuilder:
    def __init__(self, force=False, output_dir=None):
        self.force = force
        self.output_dir = str(output_dir) if output_dir else str(get_default_paths().templates_dir)
        self._ensure_output_dir()

    def _ensure_output_dir(self):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except OSError:
            pass

    def build_all_skeletons(self):
        try:
            self.build_global_skeleton()
            self.build_article_skeleton()
            self.build_app_skeleton()
            self.build_home_skeleton()
            self.build_home_bulletin_skeleton()
            self.build_home_news_skeleton()
            self.build_category_skeleton()
            self.build_author_skeleton()
            self.build_apps_feed_skeleton()
            self.build_projects_feed_skeleton()
            return True, f"Successfully built 10 skeletons in:\n{self.output_dir}"
        except Exception as e:
            return False, str(e)

    def build_global_skeleton(self):
        html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{page_title}} | {{site_title}}</title>
    <meta name="description" content="{{seo_description}}">
    <meta name="author" content="{{seo_author}}">
    <meta name="robots" content="index, follow, max-image-preview:large">
    {{canonical_link_html}}
    <link rel="icon" href="{{rel_prefix}}favicon.ico" sizes="32x32">
    <link rel="icon" href="{{rel_prefix}}favicon.svg" type="image/svg+xml">
    <link rel="apple-touch-icon" href="{{rel_prefix}}apple-touch-icon.png">
    <link rel="manifest" href="{{rel_prefix}}site.webmanifest">
    <meta property="og:site_name" content="{{site_title}}">
    <meta property="og:title" content="{{page_title}}">
    <meta property="og:description" content="{{seo_description}}">
    <meta property="og:image" content="{{seo_image}}">
    <meta property="og:image:width" content="{{og_image_width}}">
    <meta property="og:image:height" content="{{og_image_height}}">
    <meta property="og:image:type" content="{{og_image_type}}">
    <meta property="og:image:alt" content="{{og_image_alt}}">
    <meta property="og:type" content="{{og_type}}">
    <meta property="og:url" content="{{current_url}}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{{page_title}}">
    <meta name="twitter:description" content="{{seo_description}}">
    <meta name="twitter:image" content="{{seo_image}}">
    <meta name="twitter:image:alt" content="{{og_image_alt}}">
    {{json_ld_html}}
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700;900&family=Source+Code+Pro&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="{{rel_prefix}}style.css">
</head>
<body>
    <header class="site-header">
        <div class="container">
            <div class="nav-wrap">
                <a href="{{rel_prefix}}index.html" class="logo">{{site_title}}</a>
                <nav>
                    <ul class="nav-menu" id="main-nav">
                        <li><a href="{{rel_prefix}}index.html">Home</a></li>
                        <li class="nav-dropdown">
                            <a href="#" onclick="return toggleNavDropdown(this, event);">Categories <span class="chevron">▼</span></a>
                            <ul class="dropdown-content">
                                {{sidebar_categories}}
                            </ul>
                        </li>
                        <li class="nav-dropdown">
                            <a href="#" onclick="return toggleNavDropdown(this, event);">Applications <span class="chevron">▼</span></a>
                            <ul class="dropdown-content">
                                {{nav_apps}}
                            </ul>
                        </li>
                        <li class="nav-dropdown">
                            <a href="#" onclick="return toggleNavDropdown(this, event);">Projects <span class="chevron">▼</span></a>
                            <ul class="dropdown-content">
                                {{nav_projects}}
                            </ul>
                        </li>
                        {{custom_nav_links}}
                    </ul>
                </nav>
                <button class="mobile-menu-toggle" onclick="toggleMenu()">&#9776;</button>
            </div>
        </div>
    </header>
    
    <div class="container main-layout">
        <main class="main-content">
            {{breadcrumb_html}}
            {{main_content_injection}}
        </main>
        <aside class="sidebar">
            <div class="sidebar-collapsible active" id="collapse-explore">
                <button class="collapse-trigger" onclick="toggleCollapse('collapse-explore')">
                    Explore <span class="chevron">▼</span>
                </button>
                <div class="collapse-content">
                    <ul class="category-list">
                        {{sidebar_categories}}
                    </ul>
                </div>
            </div>

            <div class="sidebar-collapsible" id="collapse-apps">
                <button class="collapse-trigger" onclick="toggleCollapse('collapse-apps')">
                    Applications <span class="chevron">▼</span>
                </button>
                <div class="collapse-content">
                    <ul class="category-list">
                        {{nav_apps}}
                    </ul>
                </div>
            </div>

            <div class="sidebar-collapsible" id="collapse-projects">
                <button class="collapse-trigger" onclick="toggleCollapse('collapse-projects')">
                    Projects <span class="chevron">▼</span>
                </button>
                <div class="collapse-content">
                    <ul class="category-list">
                        {{nav_projects}}
                    </ul>
                </div>
            </div>

            <div class="sidebar-collapsible" id="collapse-social">
                <button class="collapse-trigger" onclick="toggleCollapse('collapse-social')">
                    Connect <span class="chevron">▼</span>
                </button>
                <div class="collapse-content" style="padding: 10px 16px;">
                    <div class="social-links-sidebar">
                        {{social_media_links}}
                    </div>
                </div>
            </div>
        </aside>
    </div>

    <footer class="site-footer">
        <div class="container">
            <div class="footer-content">
                <div class="copyright">&copy; {{current_year}} <strong>{{site_title}}</strong></div>
                <div class="footer-links" style="display:flex; gap:20px;">
                    <a href="{{rel_prefix}}index.html">Home</a>
                    <a href="{{rel_prefix}}projects/index.html">Projects</a>
                    <a href="{{rel_prefix}}apps/index.html">Apps</a>
                </div>
            </div>
            <div class="footer-bottom-notice" style="text-align:center; font-size:0.75rem; margin-top:25px; color:var(--text-muted);">
                Polyform Non Commercial - <a href="https://github.com/boehnenelton/BEJSON_CMS" target="_blank" rel="noopener noreferrer" style="color:inherit; text-decoration:underline;">BEJSON_CMS</a>
            </div>
        </div>
    </footer>
    <div id="lightbox" class="lightbox">
        <span class="lightbox-close">&times;</span>
        <img class="lightbox-content" id="lightbox-img">
    </div>
    <script>
        function toggleMenu() {
            const nav = document.getElementById('main-nav');
            nav.classList.toggle('active');
        }

        function toggleNavDropdown(anchorEl, ev) {
            if (ev) ev.preventDefault();
            const parentLi = anchorEl.closest('.nav-dropdown');
            if (parentLi) parentLi.classList.toggle('open');
            return false;
        }

        function toggleCollapse(id) {
            const el = document.getElementById(id);
            el.classList.toggle('active');
        }

        const lightbox = document.getElementById('lightbox');
        const lightboxImg = document.getElementById('lightbox-img');
        const closeBtn = document.querySelector('.lightbox-close');
        document.querySelectorAll('.article-body img, .article-featured-image, .card-img').forEach(img => {
            img.onclick = function(){
                lightbox.style.display = "flex";
                lightboxImg.src = this.src;
            }
        });
        closeBtn.onclick = function() { lightbox.style.display = "none"; }
        lightbox.onclick = function(e) { if(e.target !== lightboxImg) lightbox.style.display = "none"; }
    </script>
</body>
</html>"""
        self._write_file("Global_Skeleton.html", html)

    def build_article_skeleton(self):
        html = """<article>
    <header class="article-header">
        <div class="article-meta">{{category}} &bull; {{timestamp}}</div>
        <h1 class="article-title">{{article_title}}</h1>
    </header>
    {{featured_image_html}}
    {{featured_diagram_html}}
    <div class="article-body">{{article_body}}</div>
    
    {{topical_links_section}}
    {{related_content_section}}
</article>"""
        self._write_file("Article_Skeleton.html", html)

    def build_app_skeleton(self):
        html = """<article>
    <header class="article-header">
        <span class="article-meta">Application</span>
        <h1 class="article-title">{{app_name}}</h1>
        <p style="color:#666;">{{category}} &bull; {{timestamp}}</p>
    </header>
    <div class="article-body">
        <div style="background:#F9F9F9; border:1px solid #EEE; padding:20px; margin-bottom:40px;">
            <h3 style="margin-top:0;">Source Code</h3>
            <textarea style="width:100%; height:150px; background:#fff; border:1px solid #ddd; padding:10px; font-family:monospace;" readonly>{{app_source_code}}</textarea>
            <button style="margin-top:10px; background:var(--accent-color); color:white; border:none; padding:10px 20px; font-weight:bold; cursor:pointer;" onclick="navigator.clipboard.writeText(this.previousElementSibling.value)">COPY SOURCE</button>
        </div>
        <hr style="border:0; border-top:1px solid #eee; margin:30px 0;">
        <h3>Documentation</h3>
        <div>{{doc_body}}</div>
    </div>
    
    {{related_content_section}}
</article>"""
        self._write_file("App_Skeleton.html", html)

    def build_home_skeleton(self):
        html = """<div class="home-hero">
    <div class="hero-content">
        <span class="hero-tag">Welcome to the future of content</span>
        <h1 class="hero-title">{{site_title}}</h1>
        <p class="hero-desc">{{site_description}}</p>
    </div>
</div>

{{category_bar_above_html}}
{{category_bar_below_html}}

<div class="home-feed-section" style="{{home_feed_display_style}}">
    <div class="section-divider">
        <h2 class="section-label">Latest Discoveries</h2>
        <div class="label-line"></div>
    </div>

    <div class="grid">
        {{content_grid}}
    </div>
</div>

<style>
.home-hero { padding: 2px 0 12px; text-align: left; border-bottom: 1px solid var(--border-color); margin-bottom: 14px; }
.hero-tag { display: inline-block; padding: 0; background: transparent; color: var(--badge-fg, #DE2626); border: none; font-family: var(--font-main); font-size: 0.72rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 6px; }
.hero-title { font-family: var(--font-main); font-size: clamp(3rem, 8vw, 6rem); font-weight: 900; line-height: 0.9; letter-spacing: -4px; color: var(--text-main); margin: 0 0 8px 0; word-break: break-word; }
.hero-desc { font-family: var(--font-main); font-size: 1.4rem; color: var(--text-muted); max-width: 700px; line-height: 1.4; margin: 0; }
.section-divider { display: flex; align-items: center; gap: 20px; margin-bottom: 40px; }
.section-label { font-family: var(--font-main); font-size: 0.8rem; font-weight: 900; text-transform: uppercase; letter-spacing: 3px; color: var(--accent-color); white-space: nowrap; }
.label-line { height: 1px; background: var(--border-color); flex: 1; }

.home-category-bar-wrap { display: flex; align-items: center; gap: 14px; margin-bottom: 20px; width: 100%; box-sizing: border-box; }
.home-category-bar-label { font-family: var(--font-main); font-size: 0.75rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; color: var(--accent-color); flex-shrink: 0; }
.home-category-bar { display: flex; gap: 10px; overflow-x: auto; flex-wrap: nowrap; -webkit-overflow-scrolling: touch; scrollbar-width: none; padding-bottom: 4px; width: 100%; box-sizing: border-box; }
.home-category-bar::-webkit-scrollbar { display: none; }
.home-category-pill {
    font-family: var(--font-main);
    display: inline-flex;
    align-items: center;
    padding: 7px 16px;
    background: var(--bg-card, var(--card-bg, #F8F8F8));
    border: 1px solid var(--border-color, #E0E0E0);
    border-radius: 9999px;
    color: var(--text-main) !important;
    font-size: 0.85rem;
    font-weight: 700;
    line-height: 1.2;
    white-space: nowrap;
    text-decoration: none !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    flex-shrink: 0;
}
.home-category-pill:hover, .home-category-pill.active {
    border-color: var(--accent-color, #DE2626);
    color: #ffffff !important;
    background: var(--accent-color, #DE2626) !important;
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(222, 38, 38, 0.3);
}

@media (max-width: 600px) {
    .home-hero { padding: 2px 0 10px; margin-bottom: 12px; }
    .home-category-bar-wrap { flex-direction: column; align-items: flex-start; gap: 8px; margin-bottom: 16px; }
}
</style>"""
        self._write_file("Home_Skeleton.html", html)

    def build_home_bulletin_skeleton(self):
        html = """<div class="home-hero">
    <div class="hero-content">
        <span class="hero-tag">Site Overview</span>
        <h1 class="hero-title">{{site_title}}</h1>
        <p class="hero-desc">{{site_description}}</p>
    </div>
</div>

{{category_bar_above_html}}

<section class="home-bulletin-card home-bulletin-mode-{{bulletin_mode}}" style="{{bulletin_display_style}}">
    <div class="home-bulletin-header">
        <span class="home-bulletin-badge">{{bulletin_badge}}</span>
        <h2 class="home-bulletin-title">{{bulletin_title}}</h2>
    </div>
    <div class="home-bulletin-content">
        <div class="home-bulletin-copy" style="{{bulletin_copy_style}}">
            <p class="home-bulletin-text">{{bulletin_text}}</p>
            {{bulletin_action_html}}
        </div>
        {{bulletin_video_html}}
    </div>
</section>

{{category_bar_below_html}}

<div class="home-feed-section" style="{{home_feed_display_style}}">
    <div class="section-divider">
        <h2 class="section-label">Latest Entries</h2>
        <div class="label-line"></div>
    </div>

    <div class="grid">
        {{content_grid}}
    </div>
</div>

<style>
.home-hero { padding: 2px 0 12px; text-align: left; border-bottom: 1px solid var(--border-color); margin-bottom: 14px; }
.hero-tag { display: inline-block; padding: 0; background: transparent; color: var(--badge-fg, #DE2626); border: none; font-family: var(--font-main); font-size: 0.72rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 6px; }
.hero-title { font-family: var(--font-main); font-size: clamp(2.5rem, 8vw, 6rem); font-weight: 900; line-height: 0.95; letter-spacing: -3px; color: var(--text-main); margin: 0 0 8px 0; word-break: break-word; }
.hero-desc { font-family: var(--font-main); font-size: 1.3rem; color: var(--text-muted); max-width: 700px; line-height: 1.4; margin: 0; }

.home-bulletin-card {
    background: var(--bg-card, var(--card-bg, #161616));
    border: 1px solid var(--border-color, #2a2a2a);
    border-left: 5px solid var(--accent-color, #DE2626);
    border-radius: var(--radius, 6px);
    padding: 28px;
    margin-bottom: 50px;
    box-sizing: border-box;
    width: 100%;
    color: var(--text-main);
}
.home-bulletin-header { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; margin-bottom: 16px; }
.home-bulletin-badge { display: inline-block; background: transparent; color: var(--badge-fg, #DE2626); border: none; font-family: var(--font-main); font-size: 0.72rem; font-weight: 900; text-transform: uppercase; letter-spacing: 1.5px; padding: 0; flex-shrink: 0; }
.home-bulletin-title { font-family: var(--font-main); font-size: 1.45rem; font-weight: 800; color: var(--text-main); margin: 0; line-height: 1.25; word-break: break-word; }
.home-bulletin-content { display: flex; flex-direction: column; gap: 20px; width: 100%; }
.home-bulletin-copy { display: flex; flex-direction: column; gap: 14px; }
.home-bulletin-text { font-family: var(--font-main); font-size: 1.02rem; color: var(--text-muted); line-height: 1.6; margin: 0; word-break: break-word; }
.home-bulletin-btn { display: inline-flex; align-items: center; align-self: flex-start; gap: 6px; background: transparent; color: var(--badge-fg, #DE2626) !important; border: none; font-family: var(--font-main); font-size: 0.82rem; font-weight: 800; text-transform: uppercase; letter-spacing: 1px; padding: 4px 0; text-decoration: none !important; transition: opacity 0.15s ease; }
.home-bulletin-btn:hover { opacity: 0.78; text-decoration: underline !important; }
.home-bulletin-video-stage { width: 100%; max-width: 860px; }
.home-bulletin-video-frame { position: relative; width: 100%; padding-bottom: 56.25%; height: 0; overflow: hidden; border-radius: 6px; border: 1px solid var(--border-color, #333); background: #000000; }
.home-bulletin-video-frame iframe { position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0; }

.section-divider { display: flex; align-items: center; gap: 20px; margin-bottom: 40px; }
.section-label { font-family: var(--font-main); font-size: 0.8rem; font-weight: 900; text-transform: uppercase; letter-spacing: 3px; color: var(--accent-color); white-space: nowrap; }
.label-line { height: 1px; background: var(--border-color); flex: 1; }

.home-category-bar-wrap { display: flex; align-items: center; gap: 14px; margin-bottom: 20px; width: 100%; box-sizing: border-box; }
.home-category-bar-label { font-family: var(--font-main); font-size: 0.75rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; color: var(--accent-color); flex-shrink: 0; }
.home-category-bar { display: flex; gap: 10px; overflow-x: auto; flex-wrap: nowrap; -webkit-overflow-scrolling: touch; scrollbar-width: none; padding-bottom: 4px; width: 100%; box-sizing: border-box; }
.home-category-bar::-webkit-scrollbar { display: none; }
.home-category-pill {
    font-family: var(--font-main);
    display: inline-flex;
    align-items: center;
    padding: 7px 16px;
    background: var(--bg-card, var(--card-bg, #F8F8F8));
    border: 1px solid var(--border-color, #E0E0E0);
    border-radius: 9999px;
    color: var(--text-main) !important;
    font-size: 0.85rem;
    font-weight: 700;
    line-height: 1.2;
    white-space: nowrap;
    text-decoration: none !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    flex-shrink: 0;
}
.home-category-pill:hover, .home-category-pill.active {
    border-color: var(--accent-color, #DE2626);
    color: #ffffff !important;
    background: var(--accent-color, #DE2626) !important;
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(222, 38, 38, 0.3);
}

@media (max-width: 600px) {
    .home-hero { padding: 2px 0 10px; margin-bottom: 12px; }
    .home-bulletin-card { padding: 18px; }
    .home-bulletin-title { font-size: 1.2rem; }
    .home-category-bar-wrap { flex-direction: column; align-items: flex-start; gap: 8px; margin-bottom: 16px; }
}
</style>"""
        self._write_file("Home_Bulletin_Skeleton.html", html)


    def build_home_news_skeleton(self):
        html = '<div class="home-hero">\n    <div class="hero-content">\n        <span class="hero-tag">Site Overview</span>\n        <h1 class="hero-title">{{site_title}}</h1>\n        <p class="hero-desc">{{site_description}}</p>\n    </div>\n</div>\n\n{{category_bar_above_html}}\n\n<div class="editorial-home-layout">\n    <aside class="editorial-links-col" aria-label="Newest Pages">\n        <div class="editorial-col-heading">Newest Pages</div>\n        {{newest_pages_link_list}}\n    </aside>\n\n    <div class="editorial-news-col">\n        {{featured_news_stage}}\n        {{recent_post_spotlight}}\n    </div>\n</div>\n\n{{category_bar_below_html}}\n\n<style>\n.home-hero { padding: 2px 0 12px; text-align: left; border-bottom: 1px solid var(--border-color); margin-bottom: 14px; }\n.hero-tag { display: inline-block; padding: 0; background: transparent; color: var(--badge-fg, #DE2626); border: none; font-family: var(--font-main); font-size: 0.72rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 6px; }\n.hero-title { font-family: var(--font-main); font-size: clamp(2.4rem, 7vw, 4.8rem); font-weight: 900; line-height: 0.96; letter-spacing: -2.5px; color: var(--text-main); margin: 0 0 8px 0; word-break: break-word; }\n.hero-desc { font-family: var(--font-main); font-size: 1.15rem; color: var(--text-muted); max-width: 680px; line-height: 1.45; margin: 0; }\n\n/* Desktop (>= 900px): Left = Newest Pages Link List (image-free), Right = Featured News + Most Recent Post (majority) */\n.editorial-home-layout {\n    display: grid;\n    grid-template-columns: minmax(240px, 1fr) minmax(0, 1.75fr);\n    gap: 32px;\n    align-items: start;\n    margin-bottom: 40px;\n}\n.editorial-links-col {\n    min-width: 0;\n    padding-right: 20px;\n    border-right: 1px solid var(--border-color);\n}\n.editorial-news-col {\n    display: flex;\n    flex-direction: column;\n    gap: 28px;\n    min-width: 0;\n}\n.editorial-col-heading {\n    font-family: var(--font-main);\n    font-size: 0.74rem;\n    font-weight: 900;\n    text-transform: uppercase;\n    letter-spacing: 1.8px;\n    color: var(--badge-fg, #DE2626);\n    margin-bottom: 14px;\n}\n\n/* Featured News Stage */\n.featured-news-stage {\n    background: var(--bg-card);\n    border: 1px solid var(--border-color);\n    border-radius: var(--radius, 6px);\n    overflow: hidden;\n}\n.featured-news-media-link { display: block; text-decoration: none; }\n.featured-news-media {\n    position: relative;\n    width: 100%;\n    aspect-ratio: 16 / 9;\n    overflow: hidden;\n    background: var(--img-placeholder);\n}\n.featured-news-img {\n    width: 100%;\n    height: 100%;\n    object-fit: cover;\n    display: block;\n}\n.featured-news-body { padding: 22px 24px 24px; }\n.featured-news-kicker {\n    font-size: 0.7rem;\n    font-weight: 900;\n    letter-spacing: 1.6px;\n    text-transform: uppercase;\n    color: var(--badge-fg, #DE2626);\n    margin-bottom: 8px;\n}\n.featured-news-title {\n    font-size: clamp(1.35rem, 2.5vw, 1.9rem);\n    font-weight: 900;\n    line-height: 1.18;\n    margin: 0 0 12px 0;\n}\n.featured-news-title a { color: var(--text-main); text-decoration: none; }\n.featured-news-title a:hover { color: var(--primary-color); }\n.featured-news-excerpt {\n    font-size: 0.96rem;\n    color: var(--text-muted);\n    line-height: 1.6;\n    margin: 0 0 16px 0;\n}\n.featured-news-footer {\n    display: flex;\n    justify-content: space-between;\n    align-items: center;\n    flex-wrap: wrap;\n    gap: 10px;\n}\n.featured-news-date { font-size: 0.78rem; color: var(--text-muted); }\n.featured-news-cta {\n    font-size: 0.8rem;\n    font-weight: 800;\n    text-transform: uppercase;\n    letter-spacing: 1px;\n    color: var(--badge-fg, #DE2626) !important;\n    text-decoration: none;\n}\n.featured-news-cta:hover { text-decoration: underline; }\n\n/* Most Recent Post Spotlight (with featured image) */\n.spotlight-section-label {\n    font-size: 0.72rem;\n    font-weight: 900;\n    text-transform: uppercase;\n    letter-spacing: 1.8px;\n    color: var(--text-muted);\n    margin-bottom: 10px;\n}\n.spotlight-card {\n    display: grid;\n    grid-template-columns: minmax(140px, 220px) minmax(0, 1fr);\n    gap: 18px;\n    align-items: center;\n    background: var(--bg-card);\n    border: 1px solid var(--border-color);\n    border-radius: var(--radius, 6px);\n    overflow: hidden;\n    text-decoration: none;\n    color: inherit;\n}\n.spotlight-media {\n    position: relative;\n    width: 100%;\n    aspect-ratio: 16 / 10;\n    overflow: hidden;\n    background: var(--img-placeholder);\n}\n.spotlight-img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.spotlight-body { padding: 14px 18px 14px 0; display: flex; flex-direction: column; gap: 6px; }\n.spotlight-kicker { font-size: 0.68rem; font-weight: 900; text-transform: uppercase; letter-spacing: 1.4px; color: var(--badge-fg, #DE2626); }\n.spotlight-title { font-size: 1.08rem; font-weight: 800; color: var(--text-main); margin: 0; line-height: 1.25; }\n.spotlight-excerpt { font-size: 0.84rem; color: var(--text-muted); line-height: 1.45; margin: 0; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }\n.spotlight-date { font-size: 0.75rem; color: var(--text-muted); }\n\n/* Image-Free Newest Pages Link List */\n.minimal-feed-list {\n    list-style: none;\n    margin: 0;\n    padding: 0;\n    display: flex;\n    flex-direction: column;\n}\n.minimal-feed-item {\n    border-bottom: 1px solid var(--border-color);\n}\n.minimal-feed-item:last-child { border-bottom: none; }\n.minimal-feed-link {\n    display: flex;\n    flex-direction: column;\n    gap: 3px;\n    padding: 11px 0;\n    text-decoration: none;\n}\n.minimal-feed-title {\n    font-size: 0.92rem;\n    font-weight: 700;\n    color: var(--text-main);\n    line-height: 1.3;\n}\n.minimal-feed-link:hover .minimal-feed-title {\n    color: var(--crumb-link-color, #DE2626);\n}\n.minimal-feed-meta {\n    font-size: 0.72rem;\n    color: var(--text-muted);\n    letter-spacing: 0.02em;\n}\n.minimal-feed-empty { font-size: 0.85rem; color: var(--text-muted); }\n\n.home-category-bar-wrap { display: flex; align-items: center; gap: 14px; margin-bottom: 24px; width: 100%; box-sizing: border-box; }\n.home-category-bar-label { font-family: var(--font-main); font-size: 0.72rem; font-weight: 900; text-transform: uppercase; letter-spacing: 2px; color: var(--accent-color); flex-shrink: 0; }\n.home-category-bar { display: flex; gap: 10px; overflow-x: auto; flex-wrap: nowrap; -webkit-overflow-scrolling: touch; scrollbar-width: none; padding-bottom: 4px; width: 100%; box-sizing: border-box; }\n.home-category-bar::-webkit-scrollbar { display: none; }\n.home-category-pill { font-family: var(--font-main); display: inline-flex; align-items: center; padding: 6px 14px; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: 9999px; color: var(--text-main) !important; font-size: 0.82rem; font-weight: 700; white-space: nowrap; flex-shrink: 0; text-decoration: none !important; }\n.home-category-pill:hover { border-color: var(--accent-color); color: var(--accent-color) !important; }\n\n/* Mobile (< 900px): Single column — 5 Recent Pages vertical list AT TOP, then Featured News + Spotlight below */\n@media (max-width: 899px) {\n    .editorial-home-layout {\n        grid-template-columns: 1fr;\n        gap: 24px;\n    }\n    .editorial-links-col {\n        padding-right: 0;\n        border-right: none;\n        padding-bottom: 18px;\n        border-bottom: 1px solid var(--border-color);\n    }\n    .minimal-feed-item:nth-child(n+6) {\n        display: none;\n    }\n    .spotlight-card {\n        grid-template-columns: 1fr;\n        gap: 0;\n    }\n    .spotlight-body {\n        padding: 14px 16px 16px;\n    }\n    .featured-news-body {\n        padding: 16px 16px 18px;\n    }\n}\n</style>\n'
        self._write_file("Home_News_Skeleton.html", html)

    def build_category_skeleton(self):
        html = """<div>
    <header class="article-header">
        <span class="article-meta">Browsing Category</span>
        <h1 class="article-title">{{category_name}}</h1>
        <p class="article-meta" style="color:#666; text-transform:none;">{{category_description}}</p>
    </header>
    <div class="grid">{{content_grid}}</div>
</div>"""
        self._write_file("Category_Skeleton.html", html)

    def build_author_skeleton(self):
        html = """<div class="author-profile">
    <div style="text-align:center; padding:40px; background:#F8F9FA; margin-bottom:40px;">
        {{author_img_html}}
        <h1 style="font-size:2.5rem; font-weight:900; margin:15px 0;">{{author_name}}</h1>
        <p style="max-width:600px; margin:0 auto; color:#555;">{{author_bio}}</p>
    </div>
    <h2 style="margin-bottom:20px; color:var(--accent-color); font-weight:800;">Posts by {{author_name}}</h2>
    <div class="grid">{{content_grid}}</div>
</div>"""
        self._write_file("Author_Skeleton.html", html)

    def build_apps_feed_skeleton(self):
        html = """<div class="section-header">
    <h1 class="article-title">Applications</h1>
    <p class="hero-desc" style="margin-top:-10px; margin-bottom:40px;">Professional web tools and standalone interactive experiences.</p>
</div>
<div class="grid">{{content_grid}}</div>"""
        self._write_file("Apps_Feed_Skeleton.html", html)

    def build_projects_feed_skeleton(self):
        html = """<div class="section-header">
    <h1 class="article-title">Projects</h1>
    <p class="hero-desc" style="margin-top:-10px; margin-bottom:40px;">Technical projects, repositories, video walkthroughs, and public design notepads.</p>
</div>
<div class="grid">{{content_grid}}</div>"""
        self._write_file("Projects_Feed_Skeleton.html", html)

    def _write_file(self, filename, content):
        path = os.path.join(self.output_dir, filename)
        if os.path.exists(path) and not self.force:
            # Skeleton exists, do not overwrite unless forced
            return
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)


SKELETON_DISPLAY_LABELS = {
    "Global_Skeleton.html": "Standard Global Shell — Header, Sidebar & Footer (Global_Skeleton.html)",
    "Home_Skeleton.html": "Standard Homepage — Hero & Card Grid (Home_Skeleton.html)",
    "Home_Bulletin_Skeleton.html": "Featured Bulletin Homepage — Standard / Video Bulletin (Home_Bulletin_Skeleton.html)",
    "Home_News_Skeleton.html": "Editorial News Frontpage — Minimal Pages List Left/Top, Featured News Stage Right (Home_News_Skeleton.html)",
    "Article_Skeleton.html": "Standard Article Body — Header, Media, Body & Related (Article_Skeleton.html)",
    "Category_Skeleton.html": "Standard Category Feed (Category_Skeleton.html)",
    "Apps_Feed_Skeleton.html": "Standard Applications Feed (Apps_Feed_Skeleton.html)",
    "Projects_Feed_Skeleton.html": "Standard Projects Feed (Projects_Feed_Skeleton.html)",
    "App_Skeleton.html": "Standard Application Detail (App_Skeleton.html)",
    "Author_Skeleton.html": "Standard Author Profile (Author_Skeleton.html)",
}

SKELETON_SLOT_DEFINITIONS = {
    "active_global_skeleton": {
        "scope": "global",
        "tab": "global",
        "label": "Global Master Shell (Header, Sidebar, Footer)",
        "default": "Global_Skeleton.html",
        "prefix": "Global_",
    },
    "active_home_skeleton": {
        "scope": "local",
        "tab": "home",
        "label": "Homepage Body Skeleton",
        "default": "Home_Skeleton.html",
        "prefix": "Home_",
    },
    "active_article_skeleton": {
        "scope": "local",
        "tab": "article",
        "label": "Default Article / Page Body Skeleton",
        "default": "Article_Skeleton.html",
        "prefix": "Article_",
    },
    "active_category_skeleton": {
        "scope": "local",
        "tab": "feeds",
        "label": "Category Feed Body Skeleton",
        "default": "Category_Skeleton.html",
        "prefix": "Category_",
    },
    "active_apps_skeleton": {
        "scope": "local",
        "tab": "feeds",
        "label": "Applications Feed Body Skeleton",
        "default": "Apps_Feed_Skeleton.html",
        "prefix": "Apps_Feed_",
    },
    "active_projects_skeleton": {
        "scope": "local",
        "tab": "feeds",
        "label": "Projects Feed Body Skeleton",
        "default": "Projects_Feed_Skeleton.html",
        "prefix": "Projects_Feed_",
    },
    "active_app_detail_skeleton": {
        "scope": "local",
        "tab": "feeds",
        "label": "Application Detail Body Skeleton",
        "default": "App_Skeleton.html",
        "prefix": "App_",
    },
    "active_author_skeleton": {
        "scope": "local",
        "tab": "feeds",
        "label": "Author Profile Body Skeleton",
        "default": "Author_Skeleton.html",
        "prefix": "Author_",
    },
}

DEFAULT_SKELETON_SITE_CONFIG = {
    "active_global_skeleton": "Global_Skeleton.html",
    "active_home_skeleton": "Home_Skeleton.html",
    "active_article_skeleton": "Article_Skeleton.html",
    "active_category_skeleton": "Category_Skeleton.html",
    "active_apps_skeleton": "Apps_Feed_Skeleton.html",
    "active_projects_skeleton": "Projects_Feed_Skeleton.html",
    "active_app_detail_skeleton": "App_Skeleton.html",
    "active_author_skeleton": "Author_Skeleton.html",
    "home_bulletin_enabled": "true",
    "home_bulletin_mode": "standard",
    "home_bulletin_badge": "FEATURED BULLETIN",
    "home_bulletin_title": "System Architecture Update",
    "home_bulletin_text": "Explore the latest technical documentation, system releases, and architectural specifications.",
    "home_bulletin_link": "",
    "home_bulletin_link_label": "Read Announcement",
    "home_bulletin_video_url": "",
    "home_feed_enabled": "true",
    "home_category_bar_position": "below_bulletin",
}


def extract_youtube_id(raw_video_input: str) -> str:
    """Extract an 11-character YouTube video ID from a URL or raw ID string."""
    cleaned_input = (raw_video_input or "").strip()
    if not cleaned_input:
        return ""
    if re.match(r"^[A-Za-z0-9_-]{11}$", cleaned_input):
        return cleaned_input
    matched_id = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})", cleaned_input)
    return matched_id.group(1) if matched_id else ""


def list_slot_skeleton_options(slot_key: str, skel_dir: Optional[str | Path] = None) -> list[str]:
    """Return available skeleton filenames on disk matching the given slot definition."""
    target_dir = str(skel_dir) if skel_dir else str(get_default_paths().templates_dir)
    slot_definition = SKELETON_SLOT_DEFINITIONS.get(slot_key, {})
    prefix_filter = slot_definition.get("prefix", "")
    default_filename = slot_definition.get("default", "")
    excluded_partials = {"Author_Card.html", "diagram_component_template.html"}

    discovered_files: list[str] = []
    if os.path.exists(target_dir):
        for candidate_file in sorted(os.listdir(target_dir)):
            if not candidate_file.endswith(".html") or candidate_file in excluded_partials:
                continue
            if prefix_filter == "App_" and candidate_file.startswith("Apps_Feed_"):
                continue
            if prefix_filter and candidate_file.startswith(prefix_filter):
                discovered_files.append(candidate_file)

    if default_filename and default_filename not in discovered_files:
        discovered_files.insert(0, default_filename)
    return discovered_files


def get_skeleton_config(
    site_conf_dict: Optional[dict] = None,
    skel_dir: Optional[str | Path] = None,
    db: Any = None,
    paths: Optional[CMSPaths] = None,
) -> dict:
    """Resolve current skeleton and bulletin settings from SiteConfig with defaults."""
    resolved_paths = paths or get_default_paths()
    target_skel_dir = str(skel_dir) if skel_dir else str(resolved_paths.templates_dir)

    if site_conf_dict is None:
        site_conf_dict = {}
        db_handle = db or (get_db(resolved_paths) if resolved_paths.manifest_path.exists() else None)
        if db_handle is not None:
            try:
                db_handle.mount()
                site_conf_dict = {
                    rec["sys_key"]: rec["sys_value"]
                    for rec in db_handle.get_records("SiteConfig")
                    if "sys_key" in rec
                }
            except Exception:
                site_conf_dict = {}

    resolved_config = dict(DEFAULT_SKELETON_SITE_CONFIG)
    for config_key in DEFAULT_SKELETON_SITE_CONFIG:
        if config_key in site_conf_dict and site_conf_dict[config_key] is not None:
            resolved_config[config_key] = str(site_conf_dict[config_key])

    for slot_key, slot_meta in SKELETON_SLOT_DEFINITIONS.items():
        selected_file = resolved_config.get(slot_key, slot_meta["default"])
        allowed_options = set(list_slot_skeleton_options(slot_key, skel_dir=target_skel_dir))
        try:
            safe_path = bejson_safe_join(target_skel_dir, selected_file)
        except ValueError:
            safe_path = ""
        if selected_file not in allowed_options or not safe_path or not os.path.exists(safe_path):
            resolved_config[slot_key] = slot_meta["default"]

    if resolved_config.get("home_bulletin_mode") not in ("standard", "video"):
        resolved_config["home_bulletin_mode"] = "standard"

    return resolved_config


def save_skeleton_config(
    submitted_updates: dict,
    db: Any = None,
    paths: Optional[CMSPaths] = None,
) -> tuple[bool, str]:
    """Persist skeleton slot choices and bulletin customizations to SiteConfig in MFDB."""
    resolved_paths = paths or get_default_paths()
    if db is None and not resolved_paths.manifest_path.exists():
        return False, "Master database manifest is missing."
    try:
        db_handle = db or get_db(resolved_paths)
        db_handle.mount()
        existing_records = db_handle.get_records("SiteConfig")
        existing_keys = {rec.get("sys_key") for rec in existing_records if rec.get("sys_key")}

        for sys_key, sys_val in submitted_updates.items():
            if sys_key not in DEFAULT_SKELETON_SITE_CONFIG:
                continue
            normalized_val = str(sys_val if sys_val is not None else "").strip()
            if sys_key in SKELETON_SLOT_DEFINITIONS:
                allowed = set(list_slot_skeleton_options(sys_key, skel_dir=resolved_paths.templates_dir))
                if normalized_val not in allowed:
                    return False, f"Invalid skeleton selection for {sys_key}: {normalized_val}" 
            if sys_key in existing_keys:
                db_handle.update_record("SiteConfig", "sys_key", sys_key, {"sys_value": normalized_val})
            else:
                db_handle.add_record("SiteConfig", {"sys_key": sys_key, "sys_value": normalized_val})
                existing_keys.add(sys_key)
        return True, "Skeleton and bulletin settings saved to SiteConfig."
    except Exception as save_err:
        return False, f"Failed to save skeleton settings: {save_err}"


def build_home_bulletin_tags(skeleton_config: dict, rel_prefix: str = "") -> dict:
    """Compile template replacement tags for Home_Bulletin_Skeleton.html (standard or video mode)."""
    bulletin_enabled = str(skeleton_config.get("home_bulletin_enabled", "true")).lower() in ("true", "1", "yes", "on")
    bulletin_mode = str(skeleton_config.get("home_bulletin_mode", "standard")).lower().strip()
    if bulletin_mode not in ("standard", "video"):
        bulletin_mode = "standard"

    bulletin_badge = _html_mod.escape(str(skeleton_config.get("home_bulletin_badge") or "FEATURED BULLETIN"))
    bulletin_title = _html_mod.escape(str(skeleton_config.get("home_bulletin_title") or ""))
    bulletin_text = _html_mod.escape(str(skeleton_config.get("home_bulletin_text") or ""))
    bulletin_link_raw = str(skeleton_config.get("home_bulletin_link") or "").strip()
    bulletin_link_label = _html_mod.escape(str(skeleton_config.get("home_bulletin_link_label") or "Read Announcement"))
    bulletin_video_raw = str(skeleton_config.get("home_bulletin_video_url") or "").strip()
    youtube_video_id = extract_youtube_id(bulletin_video_raw)

    if bulletin_link_raw:
        if bulletin_link_raw.startswith(("http://", "https://", "/", "#")):
            resolved_href = _html_mod.escape(bulletin_link_raw)
        else:
            resolved_href = _html_mod.escape(f"{rel_prefix}{bulletin_link_raw.lstrip('/')}")
        bulletin_action_html = f'<a href="{resolved_href}" class="home-bulletin-btn">{bulletin_link_label} &rarr;</a>'
    else:
        bulletin_action_html = ""

    if bulletin_mode == "video" and youtube_video_id:
        iframe_title = bulletin_title or "Featured Video Bulletin"
        bulletin_video_html = (
            '<div class="home-bulletin-video-stage">'
            '<div class="home-bulletin-video-frame">'
            f'<iframe src="https://www.youtube.com/embed/{youtube_video_id}" '
            f'title="{iframe_title}" '
            'frameborder="0" '
            'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
            'allowfullscreen></iframe>'
            '</div>'
            '</div>'
        )
    else:
        bulletin_video_html = ""

    bulletin_copy_style = "" if (bulletin_text or bulletin_action_html) else "display:none;"
    has_visible_payload = bool(bulletin_title or bulletin_text or bulletin_video_html or bulletin_action_html)
    bulletin_display_style = "" if (bulletin_enabled and has_visible_payload) else "display:none;"

    return {
        "bulletin_mode": bulletin_mode,
        "bulletin_badge": bulletin_badge,
        "bulletin_title": bulletin_title,
        "bulletin_text": bulletin_text,
        "bulletin_action_html": bulletin_action_html,
        "bulletin_video_html": bulletin_video_html,
        "bulletin_copy_style": bulletin_copy_style,
        "bulletin_display_style": bulletin_display_style,
    }


def apply_tags(html: str, tags: dict) -> str:
    if not html:
        return ""
    for k, v in tags.items():
        val = str(v) if v is not None and v != "None" else ""
        html = html.replace(f"{{{{{k}}}}}", val)
    return html


def read_skel(name: str, skel_dir: Optional[str | Path] = None) -> str:
    target_dir = str(skel_dir) if skel_dir else str(get_default_paths().templates_dir)
    try:
        path = bejson_safe_join(target_dir, name)
    except ValueError:
        return "<body>Skeleton Missing</body>"
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    return "<body>Skeleton Missing</body>"


def regenerate_defaults(skel_dir: Optional[str | Path] = None, force: bool = False) -> tuple[bool, str]:
    """Regenerate default HTML skeleton templates into `skel_dir`."""
    return SkeletonBuilder(force=force, output_dir=skel_dir).build_all_skeletons()


# Backward-compatible aliases
_extract_youtube_id = extract_youtube_id
_list_slot_skeleton_options = list_slot_skeleton_options
_get_skeleton_config = get_skeleton_config
_save_skeleton_config = save_skeleton_config
_build_home_bulletin_tags = build_home_bulletin_tags
_apply_tags = apply_tags
_read_skel = read_skel
