"""gitgalaxy#8009: rule comments in swift (api + encapsulation) and abap, apex, cobol, scala
(encapsulation) name the signal by its display name, not the pre-rename label."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE = (
    "# 10. api (Public Surface Area)",
    "# 47. encapsulation (Access Modifiers / Encapsulation)",
    "# 47. encapsulation (Encapsulation / Access Modifiers)",
)
API_RELABELLED = ("swift",)
ENC_RELABELLED = ("swift", "abap", "apex", "cobol")


def _text(stem):
    return (LANGS / f"{stem}.py").read_text(encoding="utf-8")


def test_relabelled_files_carry_no_stale_label():
    for stem in ENC_RELABELLED:
        for stale in STALE:
            assert stale not in _text(stem), (stem, stale)


def test_relabelled_comments_use_the_display_name():
    api = SIGNAL_DISPLAY_NAMES["api"][1]
    enc = SIGNAL_DISPLAY_NAMES["encapsulation"][1].replace(" (", ": ").rstrip(")")
    for stem in API_RELABELLED:
        assert f"# 10. api ({api})" in _text(stem), stem
    for stem in ENC_RELABELLED:
        assert f"# 47. encapsulation ({enc})" in _text(stem), stem
