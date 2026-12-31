#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Build the gitgalaxy.io blog as static files.

    python site/tools/build_blog.py            # write the generated files
    python site/tools/build_blog.py --check    # exit 1 if the committed files are stale

Input : site/blog/posts/*.md        (front matter: title, date, description; optional slug, draft, canonical)
        site/blog/catalog.yml       (categories -> systems -> posts, including posts built elsewhere)
        site/stories.json           (the viewer's Story tab; every story with a text gets a plain page)
Output: site/blog/index.html (front page), site/blog/<category>/index.html, site/blog/<system>/index.html,
        site/blog/all/index.html, site/blog/<slug>/index.html, site/blog/feed.xml,
        site/sitemap.xml, site/robots.txt, site/stories/index.html, site/stories/<slug>/index.html, site/llms.txt

Output is deterministic (no build timestamps) so --check can run in CI. Needs `markdown` and `pyyaml`.
nginx serves the result as plain static files; nothing here runs on the server.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from email.utils import format_datetime
from pathlib import Path

import markdown
import yaml

SITE_URL = "https://gitgalaxy.io"
DOCS_URL = "/docs/"
GITHUB_URL = "https://github.com/squid-protocol/gitgalaxy"
BLOG_TITLE = "GitGalaxy blog"
STORIES_DESC = "Why famous programs matter, who wrote them, and podcasts and videos to continue with."
EMPTY_CATEGORY = '<p class="pending">First post coming soon.</p>\n'
BLOG_DESC = "Studies of real software, from the Apollo 11 flight programs to mainframe COBOL and AI-written code."

SITE = Path(__file__).resolve().parent.parent
POSTS = SITE / "blog" / "posts"
CATALOG = SITE / "blog" / "catalog.yml"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FRONT_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)

# Locations the viewer's data and nginx already use; a post slug must not shadow them.
RESERVED = {"data", "backend", "museum", "api", "css", "js", "tools", "config", "blog", "all", "media", "posts"}


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


class Post:
    def __init__(self, path: Path):
        raw = path.read_text(encoding="utf-8")
        m = FRONT_RE.match(raw)
        if not m:
            raise SystemExit(f"{path.name}: missing front matter (--- ... ---)")
        meta = yaml.safe_load(m.group(1)) or {}
        for key in ("title", "date", "description"):
            if not meta.get(key):
                raise SystemExit(f"{path.name}: front matter needs '{key}'")
        self.title = str(meta["title"])
        d = meta["date"]
        self.date = d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d))
        self.description = str(meta["description"])
        self.slug = str(meta.get("slug") or path.stem)
        _check_slug(self.slug, path.name)
        self.draft = bool(meta.get("draft", False))
        self.status = str(meta.get("status") or "").strip().lower()
        self.series = str(meta.get("series") or "").strip()
        self.series_order = int(meta.get("series_order") or 0)
        self.canonical = meta.get("canonical") or f"{SITE_URL}/blog/{self.slug}/"
        self.body_html = markdown.markdown(m.group(2), extensions=["fenced_code", "tables", "toc", "sane_lists"])

    @property
    def url(self) -> str:
        return f"{SITE_URL}/blog/{self.slug}/"


def load_posts() -> list[Post]:
    posts = [Post(p) for p in sorted(POSTS.glob("*.md")) if not p.name.startswith(("_", "README"))]
    posts = [p for p in posts if not p.draft]
    slugs = [p.slug for p in posts]
    if len(slugs) != len(set(slugs)):
        raise SystemExit("duplicate post slugs")
    return sorted(posts, key=lambda p: (p.date, p.slug), reverse=True)


class Listed:
    """One line of a list: a native post, or a catalog entry that another repo or the docs site builds."""

    def __init__(self, title: str, url: str, description: str, date: dt.date | None, group: str = ""):
        self.title, self.url, self.description, self.date, self.group = title, url, description, date, group

    @property
    def absolute(self) -> str:
        return SITE_URL + self.url if self.url.startswith("/") else self.url


class System:
    def __init__(self, raw: dict, posts: list[Post]):
        self.title = str(raw["title"])
        self.description = str(raw["description"])
        self.heading = str(raw.get("heading") or self.title)
        self.intro, self.outro = str(raw.get("intro") or ""), str(raw.get("outro") or "")
        self.groups: list[dict] = raw.get("groups") or []
        self.series = str(raw.get("series") or "")
        self.native = sorted((p for p in posts if self.series and p.series == self.series), key=_series_key)
        # A series' own landing post is the system page, so it is not counted or listed as one of its parts.
        landing = self.native[0] if self.native and self.native[0].series_order == 0 else None
        self.generated = not self.series
        if self.generated:
            self.slug = str(raw["slug"])
            _check_slug(self.slug, "catalog.yml")
            self.items = [
                Listed(str(i["title"]), str(i["url"]), str(i["description"]), i.get("date"), str(i.get("group") or ""))
                for i in raw["posts"]
            ]
            unknown = {i.group for i in self.items} - {g["id"] for g in self.groups} - {""}
            if unknown or (self.groups and any(not i.group for i in self.items)):
                raise SystemExit(f"catalog.yml: {self.title}: every post needs one of the system's group ids")
        else:
            if landing is None:
                raise SystemExit(f"catalog.yml: series '{self.series}' has no landing post (series_order: 0)")
            self.slug = landing.slug
            members = raw.get("members") or {}
            stray = set(members) - {p.slug for p in self.native}
            if stray:
                raise SystemExit(f"catalog.yml: {self.title}: no such post in the series: {sorted(stray)}")
            self.items = [
                Listed(str(members.get(p.slug, p.title)), f"/blog/{p.slug}/", p.description, p.date)
                for p in self.native
                if p is not landing
            ]

    @property
    def url(self) -> str:
        return f"/blog/{self.slug}/"

    @property
    def count(self) -> str:
        return f"{len(self.items)} post" + ("" if len(self.items) == 1 else "s")


class Category:
    def __init__(self, raw: dict, posts: list[Post]):
        self.slug = str(raw["slug"])
        _check_slug(self.slug, "catalog.yml")
        self.title, self.description = str(raw["title"]), str(raw["description"])
        self.systems = [System(s, posts) for s in raw["systems"]]

    @property
    def url(self) -> str:
        return f"/blog/{self.slug}/"


def _series_key(p: Post) -> tuple[int, str]:
    return p.series_order, p.slug


def _check_slug(slug: str, where: str) -> None:
    if not SLUG_RE.match(slug) or slug in RESERVED:
        raise SystemExit(f"{where}: bad or reserved slug '{slug}'")


def load_catalog(posts: list[Post]) -> list[Category]:
    cats = [Category(c, posts) for c in yaml.safe_load(CATALOG.read_text(encoding="utf-8"))["categories"]]
    systems = [s for c in cats for s in c.systems]
    slugs = [c.slug for c in cats] + [s.slug for s in systems if s.generated] + [p.slug for p in posts]
    dupes = sorted({s for s in slugs if slugs.count(s) > 1})
    if dupes:
        raise SystemExit(f"catalog.yml: two pages would share a URL: {dupes}")
    placed = {s.series for s in systems if s.series}
    lost = [p.slug for p in posts if p.series not in placed]
    if lost:
        raise SystemExit(f"catalog.yml: posts whose series is in no category: {lost}")
    return cats


def shell(
    title: str,
    description: str,
    canonical: str,
    body: str,
    *,
    current: str = "",
    extra_head: str = "",
) -> str:
    def cur(name: str) -> str:
        return ' aria-current="page"' if name == current else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta name="theme-color" content="#010103">
<meta property="og:site_name" content="GitGalaxy">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="twitter:card" content="summary">
<link rel="alternate" type="application/rss+xml" title="{esc(BLOG_TITLE)}" href="/blog/feed.xml">
<link rel="stylesheet" href="/blog/blog.css">
{extra_head}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
<a class="brand" href="/">GitGalaxy</a>
<nav aria-label="Site">
<a href="/">Viewer</a>
<a href="/blog/"{cur("blog")}>Blog</a>
<a href="/about/">About</a>
<a href="{DOCS_URL}">Docs</a>
<a href="{GITHUB_URL}">GitHub</a>
</nav>
</header>
<main id="main">
{body}</main>
<footer class="site-footer">GitGalaxy &middot; <a href="{GITHUB_URL}">source</a> &middot; <a href="/blog/feed.xml">RSS</a></footer>
</body>
</html>
"""


def _series_parts(p: Post, siblings: list[Post]) -> tuple[str, str]:
    """Track label above a series post and the previous / series map / next pager below it.

    The post with the lowest series_order (0 by convention) is the series landing page: the
    track label and the pager's middle cell link to it. Other posts are numbered 1..N.
    """
    if not p.series or not siblings:
        return "", ""
    ordered = sorted(siblings, key=_series_key)
    landing = ordered[0] if ordered[0].series_order == 0 else None
    numbered = [x for x in ordered if x is not landing]
    series_link = f'<a href="/blog/{esc(landing.slug)}/">{esc(p.series)}</a>' if landing else esc(p.series)
    if p is landing:
        track = f'<p class="track">{series_link} &middot; start here</p>\n'
    else:
        track = f'<p class="track">{series_link} &middot; {numbered.index(p) + 1} of {len(numbered)}</p>\n'
    i = ordered.index(p)
    prev_p = ordered[i - 1] if i > 0 else None
    next_p = ordered[i + 1] if i + 1 < len(ordered) else None

    def cell(post: Post | None, label: str, cls: str) -> str:
        if post is None:
            return f'<span class="{cls}"></span>'
        return f'<a class="{cls}" href="/blog/{esc(post.slug)}/"><small>{label}</small>{esc(post.title)}</a>'

    map_cell = (
        f'<a class="map" href="/blog/{esc(landing.slug)}/"><small>Series map</small>{esc(p.series)}</a>'
        if landing and p is not landing
        else '<a class="map" href="/blog/"><small>All posts</small>GitGalaxy blog</a>'
    )
    pager = (
        f'<nav class="pager" aria-label="Series">{cell(prev_p, "Previous", "prev")}'
        f"{map_cell}{cell(next_p, 'Next', 'next')}</nav>\n"
    )
    return track, pager


def render_post(p: Post, siblings: list[Post] | None = None, crumbs: str = "") -> str:
    ld = (
        '{"@context":"https://schema.org","@type":"BlogPosting",'
        f'"headline":{_json(p.title)},"datePublished":"{p.date.isoformat()}",'
        f'"description":{_json(p.description)},"mainEntityOfPage":{_json(p.canonical)},'
        '"author":{"@type":"Person","name":"Joe Esquibel"}}'
    )
    head = f'<script type="application/ld+json">{ld}</script>\n'
    badge = ' <span class="badge-draft">Draft</span>' if p.status == "draft" else ""
    track, pager = _series_parts(p, siblings or [])
    body = (
        f"{crumbs}<article>\n{track}<h1>{esc(p.title)}</h1>\n"
        f'<p class="meta"><time datetime="{p.date.isoformat()}">{p.date.isoformat()}</time>{badge}</p>\n'
        f"{p.body_html}\n{pager}</article>\n"
    )
    return shell(
        f"{p.title} | GitGalaxy",
        p.description,
        p.canonical,
        body,
        current="blog",
        extra_head=head,
    )


def _json(value: str) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _crumbs(*trail: tuple[str, str]) -> str:
    """Breadcrumb line: every step is a link except the page itself, which the h1 names."""
    links = "".join(f'<a href="{esc(url)}">{esc(name)}</a>' for name, url in (("Blog", "/blog/"), *trail))
    return f'<nav class="crumbs" aria-label="Breadcrumb">{links}</nav>\n'


def _entries(items: list[Listed]) -> str:
    rows = []
    for i in items:
        date = f'<span class="date">{i.date.isoformat()}</span><br>' if i.date else ""
        rows.append(
            f'<li>{date}<a class="title" href="{esc(i.url)}">{esc(i.title)}</a>'
            f'<span class="desc">{esc(i.description)}</span></li>\n'
        )
    return '<ul class="entries">\n' + "".join(rows) + "</ul>\n"


def _dated(cats: list[Category]) -> list[Listed]:
    items = [i for c in cats for s in c.systems for i in s.items if i.date]
    return sorted(items, key=lambda i: i.date, reverse=True)


def render_front(cats: list[Category]) -> str:
    """The front page: categories and the systems in each. The posts themselves are one step further in."""
    parts = [f"<h1>{esc(BLOG_TITLE)}</h1>\n", f'<p class="lede">{esc(BLOG_DESC)}</p>\n']
    for c in cats:
        parts.append(
            f'<section class="category">\n<h2><a href="{esc(c.url)}">{esc(c.title)}</a></h2>\n'
            f"<p>{esc(c.description)}</p>\n"
        )
        if not c.systems:
            parts.append(EMPTY_CATEGORY + "</section>\n")
            continue
        parts.append('<ul class="systems">\n')
        parts.extend(
            f'<li><a href="{esc(s.url)}"><strong>{esc(s.title)}</strong><span>{esc(s.description)}</span>'
            f"<small>{s.count}</small></a></li>\n"
            for s in c.systems
        )
        parts.append("</ul>\n</section>\n")
    parts.append('<p class="all-posts"><a href="/blog/all/">All posts, newest first</a></p>\n')
    return shell(BLOG_TITLE, BLOG_DESC, f"{SITE_URL}/blog/", "".join(parts), current="blog")


def render_category(c: Category) -> str:
    parts = [_crumbs(), f"<h1>{esc(c.title)}</h1>\n", f'<p class="lede">{esc(c.description)}</p>\n']
    for s in c.systems:
        parts.append(
            f'<h2 class="series"><a href="{esc(s.url)}">{esc(s.title)}</a></h2>\n<p>{esc(s.description)}</p>\n<ul class="titles">\n'
        )
        parts.extend(f'<li><a href="{esc(i.url)}">{esc(i.title)}</a></li>\n' for i in s.items)
        parts.append("</ul>\n")
    if not c.systems:
        parts.append(EMPTY_CATEGORY)
    return shell(f"{c.title} | GitGalaxy", c.description, SITE_URL + c.url, "".join(parts), current="blog")


def render_system(s: System, c: Category) -> str:
    """Landing page of a system whose posts are built elsewhere (a native series writes its own)."""
    parts = [
        _crumbs((c.title, c.url)),
        f"<h1>{esc(s.heading)}</h1>\n",
        f'<p class="lede">{esc(s.description)}</p>\n',
        markdown.markdown(s.intro) + "\n",
    ]
    for g in s.groups:
        parts.append(f'<h2 id="{esc(g["id"])}">{esc(g["title"])}</h2>\n<p>{esc(g["description"])}</p>\n')
        items = [i for i in s.items if i.group == g["id"]]
        if items:
            parts.append(_entries(items))
        if g.get("pending"):
            parts.append(f'<p class="pending">{esc(g["pending"])}</p>\n')
    if not s.groups:
        parts.append("<h2>Posts</h2>\n" + _entries(s.items))
    if s.outro:
        parts.append("<hr>\n" + markdown.markdown(s.outro) + "\n")
    return shell(f"{s.heading} | GitGalaxy", s.description, SITE_URL + s.url, "".join(parts), current="blog")


def render_all(cats: list[Category]) -> str:
    desc = "Every post on the GitGalaxy blog, newest first."
    undated = [i for c in cats for s in c.systems for i in s.items if not i.date]
    parts = [_crumbs(), "<h1>All posts</h1>\n", f'<p class="lede">{desc}</p>\n', _entries(_dated(cats))]
    if undated:
        parts.append("<h2>Interactive studies on the docs site</h2>\n" + _entries(undated))
    return shell("All posts | GitGalaxy", desc, f"{SITE_URL}/blog/all/", "".join(parts), current="blog")


def render_feed(items_: list[Listed]) -> str:
    def rfc822(d: dt.date) -> str:
        return format_datetime(dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.UTC))

    items = "".join(
        f'<item><title>{esc(p.title)}</title><link>{esc(p.absolute)}</link><guid isPermaLink="true">{esc(p.absolute)}</guid>'
        f"<pubDate>{rfc822(p.date)}</pubDate><description>{esc(p.description)}</description></item>\n"
        for p in items_[:30]
        if p.date
    )
    last = f"<lastBuildDate>{rfc822(items_[0].date)}</lastBuildDate>\n" if items_ and items_[0].date else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0">\n<channel>\n'
        f"<title>{esc(BLOG_TITLE)}</title>\n<link>{SITE_URL}/blog/</link>\n<description>{esc(BLOG_DESC)}</description>\n"
        f"<language>en</language>\n{last}{items}</channel>\n</rss>\n"
    )


def render_sitemap(posts: list[Post], cats: list[Category], stories: list[Story] | None = None) -> str:
    dated = _dated(cats)
    urls = [
        (f"{SITE_URL}/", None),
        (f"{SITE_URL}/blog/", dated[0].date if dated else None),
        (f"{SITE_URL}/about/", None),
    ]
    urls.append((f"{SITE_URL}/blog/all/", dated[0].date if dated else None))
    for c in cats:
        if c.systems:  # an empty category has nothing to index yet
            urls.append((SITE_URL + c.url, None))
        for s in c.systems:
            if s.generated:
                urls.append((SITE_URL + s.url, None))
                # posts served from this domain by another repo; docs-site pages have their own sitemap
                urls += [(i.absolute, i.date) for i in s.items if i.url.startswith("/")]
    urls += [(p.url, p.date) for p in posts]
    if stories:
        urls += [(f"{SITE_URL}/stories/", None), *((SITE_URL + s.url, None) for s in stories)]
    # The docs are built by build_docs.py, so run that first.
    docs = SITE / "docs"
    pages = sorted(p.parent.relative_to(docs).as_posix() for p in docs.rglob("index.html"))
    urls += [(f"{SITE_URL}/docs/" + ("" if p == "." else f"{p}/"), None) for p in pages]
    body = "".join(
        f"<url><loc>{esc(u)}</loc>" + (f"<lastmod>{d.isoformat()}</lastmod>" if d else "") + "</url>\n" for u, d in urls
    )
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n'


class Story:
    """A program's story from site/stories.json. Its code notes stay in the viewer: their numbers come from old scans."""

    def __init__(self, galaxy: str, raw: dict):
        self.galaxy, self.title = galaxy, str(raw["title"])
        self.slug = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        self.status, self.why, self.who = (str(raw[k]).strip() for k in ("status", "why", "who"))
        self.paragraphs = [p.strip() for p in str(raw["significance"]).split("\n") if p.strip()]
        self.link = str(raw["link"])
        self.artifacts: list[dict] = raw["artifacts"]

    @property
    def url(self) -> str:
        return f"/stories/{self.slug}/"

    @property
    def description(self) -> str:
        return " ".join(t if t.endswith((".", "?", "!")) else f"{t}." for t in (self.status, self.why) if t)


def load_stories() -> list[Story]:
    path = SITE / "stories.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    stories = [Story(galaxy, s) for galaxy, s in raw.items() if s["significance"]]
    if len({s.slug for s in stories}) != len(stories):
        raise SystemExit("stories.json: two stories would share a URL")
    return sorted(stories, key=lambda s: s.title.lower())


def render_story(s: Story, cats: list[Category]) -> str:
    """One story as plain HTML, for readers and crawlers that do not run the viewer."""
    ld = (
        '{"@context":"https://schema.org","@type":"Article",'
        f'"headline":{_json(s.title)},"description":{_json(s.description)},"mainEntityOfPage":{_json(SITE_URL + s.url)},'
        '"author":{"@type":"Person","@id":"https://gitgalaxy.io/about/#joe","name":"Joe Esquibel"}}'
    )
    parts = [
        '<nav class="crumbs" aria-label="Breadcrumb"><a href="/stories/">Stories</a></nav>\n',
        f'<article>\n<h1>{esc(s.title)}</h1>\n<p class="lede">{esc(s.status)}</p>\n',
    ]
    if s.why:
        parts.append(f"<h2>Why it matters</h2>\n<p>{esc(s.why)}</p>\n")
    if s.who:
        parts.append(f"<h2>Who wrote it</h2>\n<p>{esc(s.who)}</p>\n")
    parts.append("<h2>The story</h2>\n" + "".join(f"<p>{esc(p)}</p>\n" for p in s.paragraphs))
    if s.artifacts:
        parts.append('<h2>Listen, watch and read</h2>\n<ul class="entries">\n')
        for a in s.artifacts:
            title = esc(a["title"])
            link = f'<a class="title" href="{esc(a["url"])}">{title}</a>' if a["url"] else f"<strong>{title}</strong>"
            parts.append(f'<li>{link}<span class="desc">{esc(a["description"])}</span></li>\n')
        parts.append("</ul>\n")
    parts.append(f'<h2>See the code</h2>\n<ul>\n<li><a href="/?galaxy={esc(s.galaxy)}">Open the 3D galaxy</a></li>\n')
    if s.link:
        parts.append(f'<li><a href="{esc(s.link)}">Source repository</a></li>\n')
    parts.extend(
        f'<li><a href="{esc(y.url)}">Blog: {esc(y.heading)}</a></li>\n'
        for c in cats
        for y in c.systems
        if y.slug == s.slug
    )
    parts.append("</ul>\n</article>\n")
    head = f'<script type="application/ld+json">{ld}</script>\n'
    return shell(f"{s.title} | GitGalaxy stories", s.description, SITE_URL + s.url, "".join(parts), extra_head=head)


def render_stories_index(stories: list[Story]) -> str:
    items = [Listed(s.title, s.url, s.description, None) for s in stories]
    body = f'<h1>Stories</h1>\n<p class="lede">{esc(STORIES_DESC)}</p>\n' + _entries(items)
    return shell("Stories | GitGalaxy", STORIES_DESC, f"{SITE_URL}/stories/", body)


def render_llms(cats: list[Category], stories: list[Story]) -> str:
    """https://llmstxt.org: a Markdown map of the site for language models."""

    def line(i: Listed) -> str:
        return f"- [{i.title}]({i.absolute}): {i.description}\n"

    parts = [
        "# GitGalaxy\n\n"
        + "> GitGalaxy scans a code repository without building it and maps it down to the function. "
        + "This site has a 3D viewer for the scans, the stories of famous programs, and studies of real software.\n\n",
        "The viewer needs JavaScript. The pages below are plain HTML.\n\n## About\n\n",
        f"- [Documentation]({SITE_URL}{DOCS_URL}): how the engine works and what it measures\n",
        f"- [Source code]({GITHUB_URL}): the engine and this site\n",
        f"- [About Joe Esquibel]({SITE_URL}/about/): who builds GitGalaxy and why\n",
    ]
    if stories:
        parts.append(f"\n## Stories\n\n- [All stories]({SITE_URL}/stories/): {STORIES_DESC}\n")
        parts.extend(line(Listed(s.title, s.url, s.description, None)) for s in stories)
    for c in cats:
        for s in c.systems:
            parts.append(f"\n## Blog: {s.title}\n\n" + line(Listed(s.heading, s.url, s.description, None)))
            parts.extend(line(i) for i in s.items)
    return "".join(parts)


def render_robots() -> str:
    # The galaxy data files are large JSON that no search result needs; keep crawlers off them.
    return (
        "User-agent: *\nAllow: /\nDisallow: /data/\nDisallow: /backend/\nDisallow: /museum/\nDisallow: /api/\n\n"
        f"Sitemap: {SITE_URL}/sitemap.xml\n"
    )


def _feed_items(posts: list[Post], cats: list[Category]) -> list[Listed]:
    """Native posts under their full titles (series landing pages included) plus the dated posts built elsewhere."""
    items = [Listed(p.title, f"/blog/{p.slug}/", p.description, p.date) for p in posts]
    items += [i for c in cats for s in c.systems if s.generated for i in s.items if i.date]
    return sorted(items, key=lambda i: i.date, reverse=True)


def build() -> dict[Path, str]:
    posts = load_posts()
    cats = load_catalog(posts)
    stories = load_stories()
    blog = SITE / "blog"
    out: dict[Path, str] = {
        blog / "index.html": render_front(cats),
        blog / "all" / "index.html": render_all(cats),
        blog / "feed.xml": render_feed(_feed_items(posts, cats)),
        SITE / "sitemap.xml": render_sitemap(posts, cats, stories),
        SITE / "robots.txt": render_robots(),
        SITE / "llms.txt": render_llms(cats, stories),
    }
    if stories:
        out[SITE / "stories" / "index.html"] = render_stories_index(stories)
    for story in stories:
        out[SITE / "stories" / story.slug / "index.html"] = render_story(story, cats)
    for c in cats:
        out[blog / c.slug / "index.html"] = render_category(c)
        for s in c.systems:
            if s.generated:
                out[blog / s.slug / "index.html"] = render_system(s, c)
            for p in s.native:
                trail = [(c.title, c.url)] + ([] if p.slug == s.slug else [(s.title, s.url)])
                out[blog / p.slug / "index.html"] = render_post(p, s.native, _crumbs(*trail))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--check",
        action="store_true",
        help="fail if committed output differs from a fresh build",
    )
    args = ap.parse_args()
    files = build()
    if args.check:
        stale = [
            str(p.relative_to(SITE))
            for p, text in files.items()
            if not p.exists() or p.read_text(encoding="utf-8") != text
        ]
        if stale:
            print(
                "stale generated files (run: python site/tools/build_blog.py):",
                *stale,
                sep="\n  ",
            )
            return 1
        print(f"blog up to date ({len(files)} files)")
        return 0
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
