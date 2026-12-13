# aelhadii.github.io

The personal site of **Ahmed Elhady**, Product Security Engineer at Buguard. He built **Dark Atlas Brand Protection** and also works on building the wider **Dark Atlas** platform.

Live: **https://aelhadii.github.io**

A minimal white site with four sections:

- **Home**: role, short introduction, links, recent posts.
- **About**: background, focus, tools, and contact links.
- **Posts**: all writing, newest first.
- **Categories**: posts grouped by topic.
- **Six essays** on distributed systems, storage, agents, tooling, data, and design.

No site JavaScript, no dark mode, no analytics. Post pages load the giscus widget for comments.

## Comments

Every post page includes giscus, backed by GitHub Discussions in this repository.

- Repository: `aelhadii/aelhadii.github.io`
- Repository ID: `R_kgDOWQh6AQ`
- Category: `General`
- Category ID: `DIC_kwDOWQh6Ac4DNW38`
- Mapping: `pathname`, strict matching

GitHub Discussions is enabled and each post already has a matching discussion. The one remaining setup step is installing the giscus GitHub App on this repository:

1. Open https://github.com/apps/giscus/installations/new
2. Sign in as `aelhadii`
3. Choose **Only select repositories** and select `aelhadii/aelhadii.github.io`
4. Click **Install**

Until that is done, the widget shows an installation prompt instead of comments. No site rebuild is needed after installing it.

## Stack

| Layer | Choice |
| --- | --- |
| Content | Markdown + YAML frontmatter |
| Build | Python, Python-Markdown, Pygments, Jinja2, PyYAML |
| Front end | Static HTML and CSS |
| Type | Inter & OpenMono, self-hosted WOFF2 (SIL OFL 1.1) |
| Host | GitHub Pages, serving `docs/` from `main` |

## Structure

```text
build.py                 static site generator
content/site.yaml        name, role, links
content/posts/*.md       essays with a category
templates/               Jinja templates
static/                  stylesheet, favicon, fonts
docs/                    generated site (committed for Pages)
```

## Build locally

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python build.py

python3 -m http.server 4173 --directory docs
# http://localhost:4173
```

## Add a post

Create `content/posts/my-post.md`:

````markdown
---
title: "A title"
slug: my-post
description: One sentence for listings and metadata.
date: 2026-12-12
category: Security
---

Opening paragraph.

```go title="example.go"
func main() {}
```
````

Rebuild to regenerate the post, category grouping, and sitemap.

## Deploy

GitHub Pages serves `main` → `/docs`. Commit the regenerated `docs/` folder and push.

---

© 2026 Ahmed Elhady
