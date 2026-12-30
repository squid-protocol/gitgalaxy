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


def test_an_article_page_has_few_links_around_the_article():
    """The old wiki had a median of 386 links on a page. Here: brand, 5 site links, skip, 2 crumbs, next, 2 in the footer."""
    for path, page in bd.build().items():
        outside = re.sub(r"<article>.*?</article>", "", page, flags=re.DOTALL)
        assert len(re.findall(r"<a [^>]*href=", outside)) <= 16, path


def test_every_internal_docs_link_has_a_page():
    pages = bd.build()
    for page in pages.values():
        for url in re.findall(r'href="(/docs/[^"#]*)', page):
            assert bd.SITE / url.strip("/") / "index.html" in pages, url


def test_old_vocabulary_fails_the_build(tmp_path):
    with pytest.raises(SystemExit, match="constellations"):
        bd.render_body(_article(tmp_path, "Folders are constellations.\n"), [])


def test_code_keeps_its_own_names(tmp_path):
    assert "satellite" in bd.render_body(_article(tmp_path, "Read `satellite_id`, or `satellite`.\n"), [])


def test_an_unknown_page_link_fails_the_build(tmp_path):
    with pytest.raises(SystemExit, match="no such docs page"):
        bd.render_body(_article(tmp_path, "[x](page:nowhere)\n"), [])
