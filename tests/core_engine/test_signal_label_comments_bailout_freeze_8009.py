"""gitgalaxy#8009: rule comments across all language standards name the 11 renamed signals
by their display names, not the stored column names (safety_neg, bailout_hits, freeze_hits,
heat_triggers, halt_hits, struct_linear, etc.)."""

from __future__ import annotations

import pathlib

import pytest

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE_COLUMN_TOKENS = (
    "struct_linear",
    "safety_neg",
    "heat_triggers",
    "struct_args",
    "state_flux",
    "bailout_hits",
    "halt_hits",
    "freeze_hits",
    "def_safety",
    "arch_api",
    "def_encapsulation",
)
ALL_LANG_FILES = sorted(p for p in LANGS.glob("*.py") if p.name != "__init__.py")


@pytest.mark.parametrize("stem", ["ruby", "java", "c", "csharp"])
def test_comments_use_display_names_not_columns(stem):
    text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
    assert "bailout_hits" not in text
    assert "freeze_hits" not in text
    assert SIGNAL_DISPLAY_NAMES["panics_and_aborts"][1].split(" (")[0] in text
    assert SIGNAL_DISPLAY_NAMES["immutability_locks"][1].split(" (")[0] in text


@pytest.mark.parametrize("path", ALL_LANG_FILES, ids=lambda p: p.stem)
def test_no_language_standard_uses_stale_column_names_in_comments(path):
    offending = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if "#" not in line:
            continue
        comment = line[line.index("#") :]
        for token in STALE_COLUMN_TOKENS:
            if token in comment:
                offending.append(f"{path.name}:{lineno} ({token})")
    assert not offending, f"stale column names in comments: {offending}"
