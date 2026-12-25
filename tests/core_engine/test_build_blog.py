"""site/tools/build_blog.py: front matter rules, generated files, and that the committed output is fresh."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("markdown")
pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("build_blog", ROOT / "site" / "tools" / "build_blog.py")
bb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bb)

POST = "---\ntitle: {title}\ndate: {date}\ndescription: {desc}\nseries: S\nseries_order: {order}\n{extra}---\n\nHello **world**.\n"


CATALOG = """categories:
  - slug: cat
    title: Cat
    description: About cats
    systems:
      - {title: Native, series: S, description: Native series}
      - title: Moon
        slug: moon
        description: Built elsewhere
        groups:
          - {id: g1, title: G1, description: First}
          - {id: g2, title: G2, description: Second, pending: In draft.}
        posts:
          - {group: g1, title: Local, url: /blog/moon/a.html, date: 2026-12-01, description: Same domain}
          - {group: g1, title: Docs, url: "https://example.org/m/t/", description: Docs site}
"""


def _post(title="T", date="2026-11-21", desc="d", extra="", order=1):
    return POST.format(title=title, date=date, desc=desc, extra=extra, order=order)


def _site(tmp_path, monkeypatch, posts: dict[str, str], catalog: str = CATALOG):
    (tmp_path / "blog" / "posts").mkdir(parents=True)
    for name, text in {"landing.md": _post("Landing", order=0), **posts}.items():
        (tmp_path / "blog" / "posts" / name).write_text(text, encoding="utf-8")
    (tmp_path / "blog" / "catalog.yml").write_text(catalog, encoding="utf-8")
    monkeypatch.setattr(bb, "SITE", tmp_path)
    monkeypatch.setattr(bb, "POSTS", tmp_path / "blog" / "posts")
    monkeypatch.setattr(bb, "CATALOG", tmp_path / "blog" / "catalog.yml")


def test_committed_output_is_up_to_date():
    stale = [p for p, text in bb.build().items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    assert not stale, f"run python site/tools/build_blog.py ({[str(p) for p in stale]})"


def test_post_is_built_listed_and_in_sitemap(tmp_path, monkeypatch):
    _site(
        tmp_path,
        monkeypatch,
        {"my-post.md": _post(title="A <b>title</b>", date="2026-11-21", desc="Why & how", extra="")},
    )
    out = bb.build()
    page = out[tmp_path / "blog" / "my-post" / "index.html"]
    assert "<strong>world</strong>" in page and 'rel="canonical" href="https://gitgalaxy.io/blog/my-post/"' in page
    assert "A &lt;b&gt;title&lt;/b&gt;" in page, "titles must be HTML-escaped"
    assert "/blog/my-post/" in out[tmp_path / "blog" / "all" / "index.html"]
    assert "<loc>https://gitgalaxy.io/blog/my-post/</loc>" in out[tmp_path / "sitemap.xml"]
    assert "<title>A &lt;b&gt;title&lt;/b&gt;</title>" in out[tmp_path / "blog" / "feed.xml"]


def test_front_page_shows_categories_and_systems_not_posts(tmp_path, monkeypatch):
    _site(tmp_path, monkeypatch, {"p.md": _post("Part one")})
    front = bb.build()[tmp_path / "blog" / "index.html"]
    assert 'href="/blog/cat/"' in front and 'href="/blog/landing/"' in front and 'href="/blog/moon/"' in front
    assert "Part one" not in front and "/blog/moon/a.html" not in front
    assert "1 post<" in front, "a series landing page is not counted as one of its posts"


def test_category_and_all_pages_reach_every_post(tmp_path, monkeypatch):
    _site(tmp_path, monkeypatch, {"p.md": _post("Part one")})
    out = bb.build()
    for page in ("cat", "all"):
        text = out[tmp_path / "blog" / page / "index.html"]
        for url in ("/blog/p/", "/blog/moon/a.html", "https://example.org/m/t/"):
            assert f'href="{url}"' in text, f"{url} missing from {page}"


def test_posts_built_elsewhere_get_landing_page_feed_and_sitemap(tmp_path, monkeypatch):
    _site(tmp_path, monkeypatch, {})
    out = bb.build()
    landing = out[tmp_path / "blog" / "moon" / "index.html"]
    assert '<h2 id="g1">' in landing and "In draft." in landing and "/blog/moon/a.html" in landing
    assert "<link>https://gitgalaxy.io/blog/moon/a.html</link>" in out[tmp_path / "blog" / "feed.xml"]
    sitemap = out[tmp_path / "sitemap.xml"]
    assert "<loc>https://gitgalaxy.io/blog/moon/a.html</loc><lastmod>2026-12-01</lastmod>" in sitemap
    assert "example.org" not in sitemap, "pages on another domain do not belong in this sitemap"
    assert "Sitemap: https://gitgalaxy.io/sitemap.xml" in out[tmp_path / "robots.txt"]


def test_empty_category_is_shown_but_not_in_sitemap(tmp_path, monkeypatch):
    empty = CATALOG + "  - {slug: news, title: News, description: Soon, systems: []}\n"
    _site(tmp_path, monkeypatch, {}, empty)
    out = bb.build()
    assert 'href="/blog/news/"' in out[tmp_path / "blog" / "index.html"]
    assert "coming soon" in out[tmp_path / "blog" / "news" / "index.html"]
    assert "/blog/news/" not in out[tmp_path / "sitemap.xml"]


def test_posts_carry_breadcrumbs(tmp_path, monkeypatch):
    _site(tmp_path, monkeypatch, {"p.md": _post()})
    page = bb.build()[tmp_path / "blog" / "p" / "index.html"]
    assert '<a href="/blog/cat/">Cat</a><a href="/blog/landing/">Native</a></nav>' in page


@pytest.mark.parametrize(
    ("posts", "catalog", "message"),
    [
        ({"p.md": _post(extra="slug: moon\n")}, CATALOG, "share a URL"),
        ({"p.md": _post().replace("series: S", "series: Other")}, CATALOG, "in no category"),
        ({}, CATALOG.replace("group: g1", "group: nope"), "group ids"),
        ({}, CATALOG.replace("series: S", "series: Gone"), "no landing post"),
        ({}, CATALOG.replace("slug: moon", "slug: all"), "reserved slug"),
    ],
)
def test_catalog_mistakes_fail_the_build(tmp_path, monkeypatch, posts, catalog, message):
    _site(tmp_path, monkeypatch, posts, catalog)
    with pytest.raises(SystemExit, match=message):
        bb.build()


def test_drafts_and_underscore_files_are_skipped(tmp_path, monkeypatch):
    _site(
        tmp_path,
        monkeypatch,
        {
            "d.md": _post(title="D", date="2026-11-21", desc="d", extra="draft: true\n"),
            "_x.md": _post(title="X", date="2026-11-21", desc="x", extra=""),
            "README.md": "# not a post",
        },
    )
    assert not any("blog/d/" in str(p) or "blog/_x/" in str(p) for p in bb.build())


@pytest.mark.parametrize("slug", ["data", "api", "Bad Slug", "../x"])
def test_reserved_or_bad_slugs_are_rejected(tmp_path, monkeypatch, slug):
    _site(
        tmp_path,
        monkeypatch,
        {"p.md": _post(title="T", date="2026-11-21", desc="d", extra=f'slug: "{slug}"\n')},
    )
    with pytest.raises(SystemExit):
        bb.build()


def test_missing_front_matter_fails_clearly(tmp_path, monkeypatch):
    _site(tmp_path, monkeypatch, {"p.md": "no front matter"})
    with pytest.raises(SystemExit, match="front matter"):
        bb.build()
