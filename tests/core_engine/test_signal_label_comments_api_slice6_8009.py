"""gitgalaxy#8009: the `api` rule header in apex, abap, cobol, objectivec names the signal by its display name,
not the pre-rename label."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE_API = "# 10. api: Public Surface Area."
RELABELLED = ("apex", "abap", "cobol", "objectivec")


def _text(stem):
    return (LANGS / f"{stem}.py").read_text(encoding="utf-8")


def test_relabelled_files_carry_no_stale_label():
    for stem in RELABELLED:
        assert STALE_API not in _text(stem), stem


def test_relabelled_comments_use_the_display_name():
    api = SIGNAL_DISPLAY_NAMES["api"][1]
    for stem in RELABELLED:
        assert f"# 10. api ({api})." in _text(stem), stem
