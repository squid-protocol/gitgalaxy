"""gitgalaxy#8009: rule comments name immutability_locks by its display name, not the
pre-rename "Immutability Constraints" label (the column is def_freeze_hits and counts
const / readonly / final declarations)."""

from __future__ import annotations

import pathlib

import pytest

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE = "immutability_locks (Immutability Constraints)"


@pytest.mark.parametrize(
    "stem",
    [
        "c",
        "cpp",
        "python",
        "javascript",
        "java",
        "kotlin",
        "csharp",
        "typescript",
        "abap",
        "agc_assembly",
        "apex",
        "assembly",
        "cobol",
        "css",
        "dart",
        "dockerfile",
        "objectivec",
        "perl",
        "php",
        "powershell",
        "embedded_python",
        "fortran",
        "go",
        "groovy",
        "rust",
        "ruby",
        "scala",
        "scheme",
        "html",
        "lua",
        "m4",
        "matlab",
        "swift",
        "tcl",
        "sqlite",
        "haskell",
        "livecode",
        "zig",
        "shell",
        "solidity",
    ],
)
def test_immutability_comment_uses_the_display_name(stem):
    name = SIGNAL_DISPLAY_NAMES["immutability_locks"][1]
    text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
    assert f"immutability_locks ({name})" in text
    assert STALE not in text
