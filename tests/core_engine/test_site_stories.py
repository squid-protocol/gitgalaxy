"""The viewer's hand-written stories (site/stories.json) are complete enough to show and safe to put in a page."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2] / "site"
STORIES = json.loads((SITE / "stories.json").read_text(encoding="utf-8"))
FIELDS = {"status", "why", "who", "significance", "link", "artifacts", "code_notes"}


@pytest.mark.parametrize("galaxy", sorted(STORIES))
def test_story_has_text_and_safe_links(galaxy: str) -> None:
    story = STORIES[galaxy]
    assert set(story) == FIELDS
    assert story["significance"] or story["code_notes"], "the Story tab would open on an empty panel"
    links = [story["link"], *(a["url"] for a in story["artifacts"])]
    assert all(not u or u.startswith("https://") for u in links)
    assert all(a["title"] for a in story["artifacts"])
    # The viewer builds the artifact list as HTML, so the file must hold plain text.
    text = json.dumps(story)
    assert "<" not in text and ">" not in text
    assert not any('"' in u or " " in u for u in links)


def test_viewer_loads_the_stories_file() -> None:
    assert "fetch('/stories.json')" in (SITE / "js" / "main.js").read_text(encoding="utf-8")
