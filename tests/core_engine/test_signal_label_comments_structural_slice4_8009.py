"""gitgalaxy#8009: the structural_boundaries rule header in acs, zscript, ada, rexx names the signal by its
display name (it carried the rule key alone)."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
RELABELLED = ("acs", "zscript", "ada", "rexx")


def test_relabelled_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["structural_boundaries"][1].split(" (")[0]
    for stem in RELABELLED:
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"# structural_boundaries ({name})" in text or f"# 3. structural_boundaries ({name})" in text, stem
