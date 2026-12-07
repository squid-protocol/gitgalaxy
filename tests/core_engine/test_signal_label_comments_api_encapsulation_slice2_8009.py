"""gitgalaxy#8009: rule comments in c, cpp, python, ruby, assembly, css, go, java, m4, scheme, typescript and rust name api and encapsulation by
their display names, not the pre-rename "Public Surface Area" / "Access Modifiers /
Encapsulation" labels."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE = ("# 10. api (Public Surface Area)", "# 47. encapsulation (Access Modifiers / Encapsulation)")
RELABELLED = ("c", "cpp", "python", "ruby", "assembly", "css", "go", "java", "m4", "scheme", "typescript", "rust")


def _texts():
    for stem in RELABELLED:
        yield stem, (LANGS / f"{stem}.py").read_text(encoding="utf-8")


def test_relabelled_files_carry_no_stale_label():
    for stem, text in _texts():
        for stale in STALE:
            assert stale not in text, (stem, stale)


def test_relabelled_comments_use_the_display_name():
    api = SIGNAL_DISPLAY_NAMES["api"][1]
    # the comment writes the parenthesised hint as "Private Scope: private/static/_name"
    enc = SIGNAL_DISPLAY_NAMES["encapsulation"][1].replace(" (", ": ").rstrip(")")
    for stem, text in _texts():
        assert f"# 10. api ({api})" in text, stem
        assert f"# 47. encapsulation ({enc})" in text, stem
