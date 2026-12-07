"""gitgalaxy#8009: the `api` rule header in dart, solidity, powershell, haskell names the signal by its display
name, not the pre-rename label (numbered `# 10. api:` and unnumbered `# api:` forms)."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
NUMBERED = ("dart", "solidity")
UNNUMBERED = ("powershell", "haskell")


def _text(stem):
    return (LANGS / f"{stem}.py").read_text(encoding="utf-8")


def test_relabelled_files_carry_no_stale_label():
    for stem in NUMBERED + UNNUMBERED:
        assert "api: Public Surface Area." not in _text(stem), stem


def test_relabelled_comments_use_the_display_name():
    api = SIGNAL_DISPLAY_NAMES["api"][1]
    for stem in NUMBERED:
        assert f"# 10. api ({api})." in _text(stem), stem
    for stem in UNNUMBERED:
        assert f"# api ({api})." in _text(stem), stem
