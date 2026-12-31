"""site/tools/build_docs.py: the committed docs are fresh, plain, and not a maze of links."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("markdown")
pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("build_docs", ROOT / "site" / "tools" / "build_docs.py")
bd = importlib.util.module_from_spec(_spec)
sys.modules["build_docs"] = bd  # dataclasses look their module up while the file is loading
_spec.loader.exec_module(bd)


def _article(tmp_path, text):
    return bd.Article("a", tmp_path / "a.md", "Title", "Description", text, "t")


def test_committed_pages_are_fresh():
    assert bd.main(["--check"]) == 0


def test_a_page_has_few_links_around_its_content():
    """The old wiki had a median of 386 links on a page. Here the header, breadcrumb and footer hold about ten."""
    for path, page in bd.build().items():
        around = re.sub(r"<article>.*?</article>|<ul class=\"(entries|systems)\">.*?</ul>", "", page, flags=re.DOTALL)
        assert len(re.findall(r"<a [^>]*href=", around)) <= 12, path


def test_a_list_of_pages_stays_short():
    _, topics = bd.load()
    assert len(topics) <= 6
    for topic in topics:
        assert len(topic.articles) <= 8, topic.slug


def test_every_internal_docs_link_resolves():
    pages = bd.build()
    for page in pages.values():
        for url in re.findall(r'(?:href|src|poster)="(/docs/[^"#]*)', page):
            if url.startswith("/docs/media/"):
                assert (ROOT / url.lstrip("/")).is_file(), url
            elif url.endswith((".css", ".js", ".jpg")):
                assert (ROOT / "site" / url.lstrip("/")).is_file(), url
            else:
                assert bd.SITE / url.strip("/") / "index.html" in pages, url


def test_old_vocabulary_fails_the_build(tmp_path):
    with pytest.raises(SystemExit, match="constellations"):
        bd.render_body(_article(tmp_path, "Folders are constellations.\n"), [])


def test_code_keeps_its_own_names(tmp_path):
    assert "satellite" in bd.render_body(_article(tmp_path, "Read `satellite_id`, or `satellite`.\n"), [])


def test_an_unknown_page_link_fails_the_build(tmp_path):
    with pytest.raises(SystemExit, match="no such docs page"):
        bd.render_body(_article(tmp_path, "[x](page:nowhere)\n"), [])


def test_a_film_that_does_not_exist_fails_the_build(tmp_path):
    with pytest.raises(SystemExit, match="no such film"):
        bd.render_body(_article(tmp_path, "!film[nothing-here](A caption.)\n"), [])


def test_every_family_is_described_once_and_listed():
    snapshot, groups = bd._language_data()
    described = [key for g in groups for key in g["families"]]
    assert len(described) == len(set(described))
    page = bd.build()[bd.SITE / "docs" / "how-it-works" / "keyword-families" / "index.html"]
    assert page.count('href="/docs/languages/#') == len(snapshot["families"])


def test_the_languages_page_names_every_language_without_javascript():
    snapshot, _ = bd._language_data()
    page = re.sub(
        r"<select.*?</select>", "", bd.build()[bd.SITE / "docs" / "languages" / "index.html"], flags=re.DOTALL
    )
    for lang in snapshot["languages"].values():
        assert bd.blog.esc(lang["name"]) in page


def test_the_lookup_data_is_committed():
    """The page loads it by address, so an ignored file would leave the live lookup empty."""
    assert (ROOT / "site" / "docs" / "languages.json").is_file()


def test_every_blank_is_explained_on_the_page():
    """A language without a rule for a family is not built yet, not yet assessed, or N/A; never a silent blank."""
    page = bd.build()[bd.SITE / "docs" / "languages" / "index.html"]
    table = page.split('<table class="langs">', 1)[1]
    assert "<td></td>" not in table
    snapshot, _ = bd._language_data()
    for key, lang in snapshot["languages"].items():
        have, missing, unchecked = (set(lang[k]) for k in ("families", "missing", "unchecked"))
        assert not have & (missing | unchecked), key
        assert not missing & unchecked, key
        assert all(lang["missing"].values()), f"{key}: a known gap names the construct"


def test_every_result_is_a_pair_of_percentages_or_says_why_not():
    langs = bd._language_data()[0]["languages"]
    for key, lang in langs.items():
        for part, result in lang["results"].items():
            if result != "n/a":
                assert result["by"] in {"parser", "compiler", "list"}, f"{key} {part}"
                assert all(v is None or 0 <= v <= 100 for v in (result["found"], result["right"])), f"{key} {part}"
    table = bd._links_table(langs)
    assert table.count("<tr>") == 1 + sum("tool" in (v["results"].get("calls") or ()) for v in langs.values())


def test_the_status_counts_cover_every_square():
    snapshot, groups = bd._language_data()
    used = [v for v in snapshot["languages"].values() if v["families"]]
    assert sum(n for _, _, n in bd._tally(snapshot["languages"], groups)) == len(used) * len(snapshot["families"])


def _redirects():
    spec = importlib.util.spec_from_file_location("wiki_redirects", ROOT / "scripts" / "wiki_redirects.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_redirect_goes_from_a_wiki_page_to_a_docs_page():
    module = _redirects()
    _, moved = module.load()
    assert moved
    for old, url in moved.items():
        assert (ROOT / "docs" / "wiki" / f"{old}.md").is_file(), f"no such wiki page: {old}"
        assert (ROOT / "site" / "docs" / url.removeprefix(module.NEW) / "index.html").is_file(), f"no such page: {url}"


def test_redirects_replace_only_the_moved_pages(tmp_path):
    module = _redirects()
    for page in ("", "old", "kept"):
        (tmp_path / page).mkdir(exist_ok=True)
        (tmp_path / page / "index.html").write_text("wiki", encoding="utf-8")
    base = "https://squid-protocol.github.io/gitgalaxy/"
    urls = "".join(f"<url>\n<loc>{base}{p}</loc>\n</url>\n" for p in ("", "old/", "kept/"))
    (tmp_path / "sitemap.xml").write_text(f"<urlset>\n{urls}</urlset>", encoding="utf-8")
    module.write_redirects(tmp_path, {"index": module.NEW, "old": module.NEW + "languages/"})
    assert f"url={module.NEW}languages/" in (tmp_path / "old" / "index.html").read_text(encoding="utf-8")
    assert (tmp_path / "kept" / "index.html").read_text(encoding="utf-8") == "wiki"
    assert (tmp_path / "sitemap.xml").read_text(encoding="utf-8").count("<loc>") == 1


def test_the_sitemap_lists_every_docs_page():
    sitemap = (ROOT / "site" / "sitemap.xml").read_text(encoding="utf-8")
    pages = [p.parent.relative_to(ROOT / "site").as_posix() for p in (ROOT / "site" / "docs").rglob("index.html")]
    assert not [p for p in pages if f"<loc>https://gitgalaxy.io/{p}/</loc>" not in sitemap]


def test_the_docs_site_uses_the_score_bands_and_colors_of_the_charts():
    import re

    from tests.tools import chart_scale

    assert chart_scale.EDGES == bd.SCORE_EDGES
    script = (bd.SITE / "docs" / "explorer.js").read_text(encoding="utf-8")
    assert f"[{', '.join(map(str, bd.SCORE_EDGES))}]" in script
    css = (bd.SITE / "docs" / "explorer.css").read_text(encoding="utf-8")
    colors = re.findall(r"^i\.s[1-5] \{ background: (#\w+); \}", css, re.M)
    assert colors == [chart_scale.NO_SCORE, *(color for color, _label in chart_scale.SCALE)]
