"""Docs-site front matter stays search-ready: every docs/wiki page's `description` is plain text of a length search
engines show whole, and no front-matter `title` carries emoji.

Why: Google shows `description` as the snippet under a search result and `title` in the result and the browser tab.
Before this test, 112 pages showed raw markdown (`**Code is art...**` on the homepage), 43 showed a cut-off
"File Reference: [path](https://..." link, and 19 ran past the length Google displays.
"""

import json
import re
from pathlib import Path

WIKI = Path(__file__).resolve().parents[1] / "docs" / "wiki"
MAX_DESCRIPTION = 160
EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf]")
MARKDOWN = re.compile(r"\*\*|`|\]\(|^\s*>|^\s*#|^File Reference", re.M)


def _front_matter(path):
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        return {}
    out = {}
    for key in ("title", "description"):
        km = re.search(rf"^{key}:\s*(.*)$", m.group(1), re.M)
        if km:
            raw = km.group(1).strip()
            out[key] = json.loads(raw) if raw.startswith('"') else raw.strip("'")
    return out


PAGES = sorted(p for p in WIKI.rglob("*.md") if _front_matter(p))


def test_the_wiki_has_pages_with_front_matter():
    assert len(PAGES) > 300


def test_descriptions_are_plain_text():
    bad = {
        str(p.relative_to(WIKI)): d[:70] for p in PAGES if MARKDOWN.search(d := _front_matter(p).get("description", ""))
    }
    assert not bad, f"markdown in front-matter descriptions (shown raw in search results): {bad}"


def test_descriptions_fit_in_a_search_snippet():
    long = {
        str(p.relative_to(WIKI)): len(d)
        for p in PAGES
        if len(d := _front_matter(p).get("description", "")) > MAX_DESCRIPTION
    }
    assert not long, f"descriptions over {MAX_DESCRIPTION} characters get cut off by search engines: {long}"


def test_front_matter_titles_have_no_emoji():
    bad = [str(p.relative_to(WIKI)) for p in PAGES if EMOJI.search(_front_matter(p).get("title", ""))]
    assert not bad, f"emoji in front-matter titles: {bad}"
