"""gitgalaxy#8009: rule comments in ruby, java, c, csharp name the panics_and_aborts and immutability_locks
signals by their display names, not the stored column names (state_bailout_hits, def_freeze_hits)."""

from __future__ import annotations

import pathlib

import pytest

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"


@pytest.mark.parametrize("stem", ["ruby", "java", "c", "csharp"])
def test_comments_use_display_names_not_columns(stem):
    text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
    assert "bailout_hits" not in text
    assert "freeze_hits" not in text
    assert SIGNAL_DISPLAY_NAMES["panics_and_aborts"][1].split(" (")[0] in text
    assert SIGNAL_DISPLAY_NAMES["immutability_locks"][1].split(" (")[0] in text
