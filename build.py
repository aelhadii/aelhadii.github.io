#!/usr/bin/env python3
"""Build a small, dependency-light static blog.

Content lives in content/posts/*.md (YAML frontmatter). Markdown is rendered
with Python-Markdown; fenced code is rendered by Pygments into a custom
figure with a filename bar and copy button. Everything is written to docs/,
which GitHub Pages serves directly from the main branch.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown.extensions.toc import slugify
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
THEME = ROOT / "theme"
STATIC = THEME / "static"
OUT = ROOT / "docs"
POSTS_DIR = CONTENT / "posts"

CODE_FENCE = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
CODE_SLOT = '<div class="code-slot" data-code="{index}"></div>'

LEXER_ALIASES = {
    "sh": "bash",
    "shell": "bash",
    "ts": "typescript",
    "js": "javascript",
    "py": "python",
    "yml": "yaml",
    "proto": "protobuf",
    "docker": "docker",
}


def load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta = yaml.safe_load(parts[1]) or {}
    return meta, parts[2].lstrip("\n")


def plain_text(markdown_html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", markdown_html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_fence_info(info: str) -> tuple[str, str | None]:
    info = info.strip()
    title = None
    match = re.search(r'(?:title|file|filename)="([^"]+)"', info)
    if match:
        title = match.group(1)
        info = (info[: match.start()] + info[match.end() :]).strip()
    lang = info.split()[0] if info else "text"
    if lang.startswith("{"):
        lang = "text"
    return lang, title


def render_code(code: str, lang: str, title: str | None) -> str:
    lang = (lang or "text").lower()
    lexer_name = LEXER_ALIASES.get(lang, lang)
    try:
        lexer = get_lexer_by_name(lexer_name)
        display_lang = lexer_name
    except ClassNotFound:
        lexer = TextLexer()
        display_lang = "text"

    highlighted = highlight(code.rstrip("\n"), lexer, HtmlFormatter(nowrap=True))
    file_label = html.escape(title) if title else html.escape(
        {"bash": "terminal", "text": "snippet"}.get(display_lang, f"snippet.{display_lang}")
    )
    return f"""<figure class="code-block" data-lang="{html.escape(display_lang)}">
  <figcaption class="code-bar">
    <span class="code-file">
      <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3"><path d="M4.5 2.5h4.6L12.5 6v7a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-9.5a1 1 0 0 1 1-1Z"/><path d="M9 2.8V6h3.2"/></svg>
      {file_label}
    </span>
    <span class="code-lang">{html.escape(display_lang)}</span>
    <button class="code-copy" type="button" aria-label="Copy code"><svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3"><rect x="5.5" y="5.5" width="8" height="8" rx="1.2"/><path d="M10.5 5.5v-2a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/></svg><span>Copy</span></button>
  </figcaption>
  <pre class="codehilite"><code>{highlighted}</code></pre>
</figure>"""


def render_markdown(body: str) -> tuple[str, list[dict[str, Any]], str]:
    """Return (html, toc_tokens, plain_text)."""
    blocks: list[str] = []

    def stash(match: re.Match[str]) -> str:
        lang, title = parse_fence_info(match.group(1))
        blocks.append(render_code(match.group(2), lang, title))
        return "\n\n" + CODE_SLOT.format(index=len(blocks) - 1) + "\n\n"

    prepared = CODE_FENCE.sub(stash, body)
    parser = markdown.Markdown(
        extensions=["extra", "smarty", "toc", "sane_lists"],
        extension_configs={"toc": {"slugify": slugify, "toc_depth": "2-3"}},
        output_format="html5",
    )
    rendered = parser.convert(prepared)
    for index, block in enumerate(blocks):
        rendered = rendered.replace(CODE_SLOT.format(index=index), block)

    # Give external links a safe, consistent rel.
    rendered = re.sub(
        r'<a href="(https?://[^"]+)"',
        r'<a href="\1" rel="noopener noreferrer"',
        rendered,
    )
    return rendered, parser.toc_tokens, plain_text(rendered)


def build_toc(tokens: list[dict[str, Any]], depth: int = 1) -> str:
    items = [token for token in tokens if token.get("level", 2) <= 3]
    if not items:
        return ""
    out = ['<ol class="toc-list">']
    for token in items:
        out.append(
            f'<li class="toc-item"><a href="#{html.escape(token["id"])}">'
            f'{html.escape(token["name"])}</a>'
        )
        children = token.get("children") or []
        if children:
            out.append(build_toc(children, depth + 1))
        out.append("</li>")
    out.append("</ol>")
    return "".join(out)


def reading_minutes(text: str) -> int:
    words = len(re.findall(r"\b[\w'-]+\b", text))
    return max(3, math.ceil(words / 215))


def load_posts() -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
        rendered, toc_tokens, text = render_markdown(body)
        published = date.fromisoformat(str(meta["date"]))
        slug = str(meta.get("slug") or path.stem)
        posts.append(
            {
                "slug": slug,
                "title": meta["title"],
                "description": meta["description"],
                "date": published,
                "date_display": f"{published.strftime('%b')} {published.day}, {published.year}",
                "date_short": f"{published.strftime('%b')} {published.day}",
                "date_iso": published.isoformat(),
                "tags": meta.get("tags", []),
                "featured": bool(meta.get("featured", False)),
                "draft": bool(meta.get("draft", False)),
                "html": rendered,
                "toc": build_toc(toc_tokens),
                "toc_tokens": toc_tokens,
                "reading": reading_minutes(text),
                "body_text": text,
                "url": f"posts/{slug}/",
            }
        )
    posts = [post for post in posts if not post["draft"]]
    posts.sort(key=lambda post: post["date"], reverse=True)
    return posts


def json_ld(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> None:
    site = load_yaml(CONTENT / "site.yaml")
    projects = load_yaml(CONTENT / "projects.yaml")
    posts = load_posts()

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    # Copy theme static assets into the output.
    for source in STATIC.iterdir():
        destination = OUT / "assets" / source.name
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)

    version_source = b""
    for asset in (STATIC / "css" / "style.css", STATIC / "js" / "main.js"):
        version_source += asset.read_bytes()
    asset_version = hashlib.sha256(version_source).hexdigest()[:10]

    env = Environment(
        loader=FileSystemLoader(THEME / "templates"),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["jsonld"] = json_ld
    today = date.today()

    def page_context(
        *,
        root: str,
        page: str,
        title: str,
        description: str,
        canonical_path: str,
        json_ld_data: dict[str, Any] | None = None,
        og_type: str = "website",
        **extra: Any,
    ) -> dict[str, Any]:
        return {
            "site": site,
            "root": root,
            "page": page,
            "title": title,
            "description": description,
            "canonical": site["base_url"].rstrip("/") + "/" + canonical_path.lstrip("/"),
            "canonical_path": canonical_path,
            "json_ld": json_ld_data,
            "og_type": og_type,
            "asset_version": asset_version,
            "year": today.year,
            "posts": posts,
            "projects": projects,
            **extra,
        }

    person = {
        "@type": "Person",
        "name": site["name"],
        "url": site["base_url"],
        "image": site["base_url"] + "/assets/img/avatar.jpg",
        "jobTitle": "Backend Engineer",
        "worksFor": {"@type": "Organization", "name": "Buguard"},
        "address": {"@type": "PostalAddress", "addressCountry": "EG"},
        "sameAs": [social["url"] for social in site["socials"]],
    }

    def render(template: str, output: str, **context: Any) -> None:
        html_doc = env.get_template(template).render(**context)
        write(OUT / output, html_doc)

    featured_post = next((post for post in posts if post["featured"]), posts[0] if posts else None)
    recent_posts = [post for post in posts if post is not featured_post][:4]

    homepage_ld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": site["name"],
        "url": site["base_url"],
        "description": site["description"],
        "publisher": person,
        "potentialAction": {
            "@type": "SearchAction",
            "target": site["base_url"] + "/search/?q={search_term_string}",
            "query-input": "required name=search_term_string",
        },
    }
    render(
        "home.html",
        "index.html",
        **page_context(
            root="",
            page="home",
            title=f"{site['name']} — {site['role']}",
            description=site["description"],
            canonical_path="",
            json_ld_data=homepage_ld,
            featured=featured_post,
            recent=recent_posts,
            selected_projects=projects[:3],
        ),
    )

    writing_ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Writing",
        "url": site["base_url"] + "/writing/",
        "description": "Essays and field notes on systems, storage, and tooling.",
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": index + 1,
                    "url": site["base_url"] + "/" + post["url"],
                    "name": post["title"],
                }
                for index, post in enumerate(posts)
            ],
        },
    }
    render(
        "writing.html",
        "writing/index.html",
        **page_context(
            root="../",
            page="writing",
            title="Writing — " + site["name"],
            description="Essays and field notes on storage engines, distributed systems, and developer tooling.",
            canonical_path="writing/",
            json_ld_data=writing_ld,
        ),
    )

    work_ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Work",
        "url": site["base_url"] + "/work/",
        "description": "Selected open-source projects by Ahmed Elhady.",
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": index + 1,
                    "url": project["url"],
                    "name": project["name"],
                }
                for index, project in enumerate(projects)
            ],
        },
    }
    render(
        "work.html",
        "work/index.html",
        **page_context(
            root="../",
            page="work",
            title="Work — " + site["name"],
            description="Selected open-source work: storage engines, event-driven systems, terminal tools, and agent infrastructure.",
            canonical_path="work/",
            json_ld_data=work_ld,
        ),
    )

    about_ld = {
        "@context": "https://schema.org",
        "@type": "ProfilePage",
        "url": site["base_url"] + "/about/",
        "mainEntity": person,
        "description": site["description"],
    }
    render(
        "about.html",
        "about/index.html",
        **page_context(
            root="../",
            page="about",
            title="About — " + site["name"],
            description="Ahmed Elhady is a backend engineer at Buguard, based in Egypt, writing about systems and building tools that make them legible.",
            canonical_path="about/",
            json_ld_data=about_ld,
        ),
    )

    colophon_ld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": "Colophon",
        "url": site["base_url"] + "/colophon/",
        "description": "How this site is designed and built: type, color, code, and static tooling.",
    }
    render(
        "colophon.html",
        "colophon/index.html",
        **page_context(
            root="../",
            page="colophon",
            title="Colophon — " + site["name"],
            description="The type, palette, code highlighting and static tooling behind this site.",
            canonical_path="colophon/",
            json_ld_data=colophon_ld,
        ),
    )

    search_ld = {
        "@context": "https://schema.org",
        "@type": "SearchResultsPage",
        "name": "Search",
        "url": site["base_url"] + "/search/",
    }
    render(
        "search.html",
        "search/index.html",
        **page_context(
            root="../",
            page="search",
            title="Search — " + site["name"],
            description="Search writing on storage engines, distributed systems, and tooling.",
            canonical_path="search/",
            json_ld_data=search_ld,
        ),
    )

    for index, post in enumerate(posts):
        newer = posts[index - 1] if index > 0 else None
        older = posts[index + 1] if index + 1 < len(posts) else None
        post_ld = {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": post["title"],
            "description": post["description"],
            "datePublished": post["date_iso"],
            "dateModified": post["date_iso"],
            "url": site["base_url"] + "/" + post["url"],
            "mainEntityOfPage": site["base_url"] + "/" + post["url"],
            "image": site["base_url"] + "/assets/img/og.png",
            "author": person,
            "publisher": person,
            "keywords": ", ".join(post["tags"]),
            "articleSection": post["tags"][0] if post["tags"] else "Engineering",
            "wordCount": len(re.findall(r"\b[\w'-]+\b", post["body_text"])),
            "timeRequired": f"PT{post['reading']}M",
            "inLanguage": "en",
        }
        breadcrumb_ld = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": 1,
                    "name": "Writing",
                    "item": site["base_url"] + "/writing/",
                },
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": post["title"],
                    "item": site["base_url"] + "/" + post["url"],
                },
            ],
        }
        render(
            "post.html",
            f"posts/{post['slug']}/index.html",
            **page_context(
                root="../../",
                page="post",
                title=post["title"] + " — " + site["name"],
                description=post["description"],
                canonical_path=post["url"],
                json_ld_data=[post_ld, breadcrumb_ld],
                og_type="article",
                post=post,
                newer=newer,
                older=older,
            ),
        )

    # 404 (served from the site root by GitHub Pages).
    render(
        "404.html",
        "404.html",
        **page_context(
            root="",
            page="404",
            title="Not found — " + site["name"],
            description="That page does not exist.",
            canonical_path="404.html",
        ),
    )

    # Search index consumed by the command palette.
    search_index = [
        {
            "title": post["title"],
            "url": post["url"],
            "date": post["date_display"],
            "tags": post["tags"],
            "description": post["description"],
            "body": post["body_text"][:6000],
        }
        for post in posts
    ]
    write(OUT / "assets" / "search.json", json.dumps(search_index, ensure_ascii=False))

    # RSS
    items = []
    for post in posts:
        items.append(
            f"""    <item>
      <title>{html.escape(post["title"])}</title>
      <link>{site["base_url"]}/{post["url"]}</link>
      <guid isPermaLink="true">{site["base_url"]}/{post["url"]}</guid>
      <pubDate>{post["date"].strftime("%a, %d %b %Y 00:00:00 +0000")}</pubDate>
      <description>{html.escape(post["description"])}</description>
    </item>"""
        )
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{html.escape(site["name"])} — Writing</title>
    <link>{site["base_url"]}/</link>
    <description>{html.escape(site["description"])}</description>
    <language>en</language>
    <lastBuildDate>{datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")}</lastBuildDate>
    <atom:link href="{site["base_url"]}/feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(items)}
  </channel>
</rss>
"""
    write(OUT / "feed.xml", feed)

    # Sitemap
    urls = [
        ("", "1.0"),
        ("writing/", "0.9"),
        ("work/", "0.8"),
        ("about/", "0.8"),
        ("colophon/", "0.4"),
        ("search/", "0.3"),
    ] + [(post["url"], "0.8") for post in posts]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, priority in urls:
        lastmod = today.isoformat()
        if path.startswith("posts/"):
            match = next((post for post in posts if post["url"] == path), None)
            lastmod = match["date_iso"] if match else lastmod
        sitemap.append(
            f"  <url><loc>{site['base_url']}/{path}</loc><lastmod>{lastmod}</lastmod>"
            f"<priority>{priority}</priority></url>"
        )
    sitemap.append("</urlset>")
    write(OUT / "sitemap.xml", "\n".join(sitemap))

    write(
        OUT / "robots.txt",
        f"User-agent: *\nAllow: /\n\nSitemap: {site['base_url']}/sitemap.xml\n",
    )
    write(OUT / ".nojekyll", "")

    print(f"Built {len(posts)} posts, {len(projects)} projects into {OUT}")
    for post in posts:
        print(f"  {post['date_iso']}  {post['slug']}")


if __name__ == "__main__":
    main()
