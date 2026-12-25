# Blog posts

[GitGalaxy](../../../README.md) / [site](../../README.md) / **blog/posts**

One Markdown file per post. The file name (without `.md`) becomes the URL: `my-post.md` is `https://gitgalaxy.io/blog/my-post/`.

```
---
title: A short, specific title
date: 2026-11-21
description: One or two sentences. Shown in the blog list, search results and link previews.
---

Body in Markdown. Fenced code, tables and images work.
```

Optional front matter: `series` and `series_order` (see below), `slug` (override the URL), `draft: true` (built nowhere until removed), `canonical` (set this
if the post also lives somewhere else, so search engines credit one copy).

## Where a post shows up

`../catalog.yml` holds the blog's structure: categories, the systems in each, and the posts on each system. Give a new
post a `series:` that a system in the catalog uses (and a `series_order:`), or add a system for it; the build stops if a
post belongs to none. The front page `/blog/` lists categories and systems only, and `/blog/all/` lists every post.

Series built by another repository (Apollo 11, Crystals on a GPU) and studies on the docs site (DOOM, AI coding agents) are
listed post by post in the catalog. When one of those publishes a post, add it there: that puts it on its landing page
and in the feed and sitemap.

After adding or editing a post or the catalog, run `python site/tools/build_blog.py` and commit the generated files
(`site/blog/`, `site/sitemap.xml`). Files starting with `_` and this README are ignored.
