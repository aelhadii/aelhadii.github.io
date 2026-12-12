#!/usr/bin/env python3
"""Build the minimal site into docs/ for GitHub Pages."""

from __future__ import annotations

import html
import math
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
POSTS_DIR = CONTENT / "posts"
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"
OUT = ROOT / "docs"

CODE_FENCE = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
CODE_SLOT = '<div class="code-slot" data-code="{index}"></div>'

LEXER_ALIASES = {
    "sh": "bash",
    "shell": "bash",
    "ts": "typescript",
    "js": "javascript",
    "py": "python",
    "yml": "yaml",
}


def load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")


def plain_text(markdown_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", markdown_html)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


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
    file_label = html.escape(title) if title else html.escape(f"snippet.{display_lang}")
    return (
        '<figure class="code">'
        '<div class="code-head">'
        f'<span class="code-file">{file_label}</span>'
        f'<span class="code-lang">{html.escape(display_lang)}</span>'
        "</div>"
        f'<pre class="codehilite"><code>{highlighted}</code></pre>'
        "</figure>"
    )


def render_markdown(body: str) -> tuple[str, str]:
    blocks: list[str] = []

    def stash(match: re.Match[str]) -> str:
        lang, title = parse_fence_info(match.group(1))
        blocks.append(render_code(match.group(2), lang, title))
        return "\n\n" + CODE_SLOT.format(index=len(blocks) - 1) + "\n\n"

    prepared = CODE_FENCE.sub(stash, body)
    parser = markdown.Markdown(
        extensions=["extra", "smarty", "sane_lists", "toc"],
        extension_configs={"toc": {"toc_depth": "2-3"}},
        output_format="html5",
    )
    rendered = parser.convert(prepared)
    for index, block in enumerate(blocks):
        rendered = rendered.replace(CODE_SLOT.format(index=index), block)
    rendered = re.sub(
        r'<a href="(https?://[^"]+)"',
        r'<a href="\1" rel="noopener noreferrer"',
        rendered,
    )
    return rendered, plain_text(rendered)


def reading_minutes(text: str) -> int:
    words = len(re.findall(r"\b[\w'-]+\b", text))
    return max(2, math.ceil(words / 215))


def load_posts() -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
        rendered, text = render_markdown(body)
        published = meta["date"]
        if not isinstance(published, date):
            published = date.fromisoformat(str(published))
        slug = str(meta.get("slug") or path.stem)
        category = str(meta.get("category") or "Notes")
        posts.append(
            {
                "slug": slug,
                "title": meta["title"],
                "description": meta["description"],
                "date": published,
                "date_display": f"{published.strftime('%b')} {published.day}, {published.year}",
                "date_short": f"{published.strftime('%b')} {published.day}",
                "date_iso": published.isoformat(),
                "category": category,
                "category_slug": slugify(category),
                "reading": reading_minutes(text),
                "html": rendered,
                "url": f"posts/{slug}/",
            }
        )
    posts.sort(key=lambda post: post["date"], reverse=True)
    return posts


def build_categories(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = sorted({post["category"] for post in posts})
    return [
        {
            "name": name,
            "slug": slugify(name),
            "count": len([post for post in posts if post["category"] == name]),
            "posts": [post for post in posts if post["category"] == name],
        }
        for name in names
    ]


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> None:
    site = load_yaml(CONTENT / "site.yaml")
    posts = load_posts()
    categories = build_categories(posts)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    shutil.copytree(STATIC, OUT / "assets")
    write(OUT / ".nojekyll", "")

    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    year = date.today().year

    def render(template: str, output: str, **context: Any) -> None:
        document = env.get_template(template).render(
            site=site,
            posts=posts,
            categories=categories,
            year=year,
            base_url=site["base_url"].rstrip("/"),
            **context,
        )
        write(OUT / output, document)

    def meta(
        *, root: str, page: str, title: str, description: str, path: str, **extra: Any
    ) -> dict[str, Any]:
        return {
            "root": root,
            "page": page,
            "title": title,
            "description": description,
            "canonical": site["base_url"].rstrip("/") + "/" + path.lstrip("/"),
            "path": path,
            **extra,
        }

    render(
        "home.html",
        "index.html",
        **meta(
            root="",
            page="home",
            title=f"{site['name']} · {site['role']}",
            description=site["description"],
            path="",
            recent=posts[:3],
        ),
    )
    render(
        "about.html",
        "about/index.html",
        **meta(
            root="../",
            page="about",
            title=f"About · {site['name']}",
            description=f"{site['name']} is a {site['role']} at {site['company']}, based in {site['location']}.",
            path="about/",
        ),
    )
    render(
        "posts.html",
        "posts/index.html",
        **meta(
            root="../",
            page="posts",
            title=f"Posts · {site['name']}",
            description="Essays on systems, security, and the tools that make software easier to reason about.",
            path="posts/",
        ),
    )
    render(
        "categories.html",
        "categories/index.html",
        **meta(
            root="../",
            page="categories",
            title=f"Categories · {site['name']}",
            description="Browse posts by category.",
            path="categories/",
        ),
    )

    for post in posts:
        render(
            "post.html",
            f"posts/{post['slug']}/index.html",
            **meta(
                root="../../",
                page="post",
                title=f"{post['title']} · {site['name']}",
                description=post["description"],
                path=post["url"],
                post=post,
            ),
        )

    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod in [("", date.today().isoformat()), ("about/", date.today().isoformat()), ("posts/", date.today().isoformat()), ("categories/", date.today().isoformat())] + [(post["url"], post["date_iso"]) for post in posts]:
        sitemap.append(
            f"  <url><loc>{site['base_url'].rstrip('/')}/{path}</loc>"
            f"<lastmod>{lastmod}</lastmod></url>"
        )
    sitemap.append("</urlset>")
    write(OUT / "sitemap.xml", "\n".join(sitemap))
    write(OUT / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {site['base_url'].rstrip('/')}/sitemap.xml\n")

    print(f"Built {len(posts)} posts in {len(categories)} categories into {OUT}")
    for post in posts:
        print(f"  {post['date_iso']}  {post['category']:<22} {post['slug']}")


if __name__ == "__main__":
    main()
