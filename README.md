# Ahmed Elhady — notebook

A small, static engineering blog for **Ahmed Elhady**, backend engineer at Buguard.

Live: **https://aelhadii.github.io**

The site is a hand-built static notebook: warm ink on warm paper, Inter for prose,
OpenMono for code and labels, and a build pipeline small enough to read in one
sitting. Six essays on storage engines, event-driven systems, agent tooling, CSV
pipelines, terminal readers and calm interface design — all grounded in public
repositories on [@aelhady03](https://github.com/aelhady03) and
[@aelhadii](https://github.com/aelhadii).

## What is here

- **Home** — introduction, featured essay, recent writing, selected work.
- **Writing** — archive with tag filters.
- **Posts** — long-form essays with syntax-highlighted code, filename bars,
  copy buttons, tables, a sticky table of contents and reading progress.
- **Work** — ten selected open-source projects.
- **About** — background, stack, timeline, links.
- **Colophon** — type, colour, code, build and privacy notes.
- **Search** — a `⌘K` command palette plus a full-text search page.
- **Dark / light themes** — persisted in `localStorage`, defaulting to dark.

The site emits schema.org JSON-LD (WebSite, Person, BlogPosting, BreadcrumbList,
ProfilePage, CollectionPage), an RSS feed and a sitemap.

## Stack

| Layer | Choice |
| --- | --- |
| Content | Markdown + YAML frontmatter |
| Build | Python 3.9+, Python-Markdown, Pygments, Jinja2, PyYAML |
| Front end | Hand-written HTML, CSS and vanilla JS — no framework |
| Type | Inter & OpenMono, self-hosted WOFF2 (SIL OFL 1.1) |
| Host | GitHub Pages, serving `docs/` from `main` |

No analytics, no cookies, no third-party requests at runtime.

## Structure

```text
build.py                  static site generator
content/
  site.yaml               profile, socials, navigation
  projects.yaml           curated work
  posts/*.md              essays
theme/
  templates/              Jinja templates
  static/css/style.css    design system and both themes
  static/js/main.js       theme, search, copy, TOC, filters
  static/fonts/           Inter + OpenMono and licenses
  static/img/             avatar, favicon, social image
docs/                     generated site (committed; served by Pages)
```

## Build locally

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python build.py

# preview
python3 -m http.server 4173 --directory docs
# http://localhost:4173
```

## Write a post

Create `content/posts/my-post.md`:

````markdown
---
title: "A title"
slug: my-post
description: One sentence used for cards, search and metadata.
date: 2026-12-12
tags: [go, storage]
featured: false
---

Opening paragraph.

```go title="internal/example.go"
func main() {}
```
````

Fenced code accepts an optional `title="file.ext"`, and the language is passed
to Pygments. Rebuild to regenerate the site, search index, feed and sitemap.

## Deploy

The generated `docs/` folder is committed and GitHub Pages is configured to serve
`main` → `/docs`. Push a commit and the site updates.

---

© 2026 Ahmed Elhady. Writing and images are personal work; the build tooling and
code samples are free to learn from.
