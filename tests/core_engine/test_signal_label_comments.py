"""gitgalaxy#8009: language rule comments name panics_and_aborts by its display name,
not the pre-rename FRIENDLY_MAP label ("Fatal Aborts"), which misdescribes the rule.

No file may carry the stale label."""

from __future__ import annotations

import pathlib

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
STALE = "Execution Interrupts / Fatal Aborts"


def _stale_files() -> set[str]:
    return {p.stem for p in LANGS.glob("*.py") if STALE in p.read_text(encoding="utf-8")}


def test_no_stale_label_remains():
    assert not _stale_files(), f"stale panics_and_aborts comment: {sorted(_stale_files())}"


def test_relabelled_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["panics_and_aborts"][1].split(" (")[0]
    for stem in (
        "c",
        "cpp",
        "python",
        "javascript",
        "go",
        "rust",
        "java",
        "csharp",
        "abap",
        "agc_assembly",
        "apex",
        "assembly",
        "php",
        "shell",
        "typescript",
        "ruby",
        "cobol",
        "css",
        "dart",
        "dockerfile",
        "embedded_python",
        "fortran",
        "groovy",
        "haskell",
        "html",
        "livecode",
        "lua",
        "m4",
        "matlab",
        "objectivec",
        "perl",
        "sqlite",
        "swift",
        "tcl",
        "zig",
        "powershell",
        "scala",
        "scheme",
        "solidity",
    ):
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"panics_and_aborts ({name}:" in text, stem


def test_reflection_metaprogramming_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["reflection_metaprogramming"][1].split(" (")[0]
    for stem in (
        "livecode",
        "solidity",
        "css",
        "zig",
        "python",
        "javascript",
        "c",
        "cpp",
        "go",
        "rust",
        "java",
        "csharp",
        "php",
        "typescript",
        "lua",
        "abap",
        "agc_assembly",
        "apex",
        "assembly",
        "dart",
        "html",
        "dockerfile",
        "embedded_python",
        "sqlite",
        "swift",
        "m4",
        "objectivec",
        "fortran",
        "powershell",
        "groovy",
        "haskell",
        "tcl",
        "scala",
        "scheme",
        "shell",
        "ruby",
        "perl",
        "cobol",
        "matlab",
        "makefile",
        "ada",
        "csd",
        "acs",
        "crystal",
    ):
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"reflection_metaprogramming ({name}:" in text, stem
        assert "Metaprogramming & Reflection" not in text, stem


def test_safety_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["safety"][1].split(" (")[0]
    for stem in (
        "zig",
        "ruby",
        "dockerfile",
        "livecode",
        "abap",
        "agc_assembly",
        "apex",
        "assembly",
        "css",
        "sqlite",
        "python",
        "solidity",
        "kotlin",
        "rust",
        "scala",
        "groovy",
        "cpp",
        "embedded_python",
        "m4",
        "dart",
        "swift",
        "scheme",
        "haskell",
        "csharp",
        "cobol",
        "c",
        "shell",
        "html",
        "fortran",
        "go",
        "java",
        "javascript",
        "objectivec",
        "tcl",
        "lua",
        "typescript",
        "php",
        "perl",
        "powershell",
        "ada",
        "bms",
        "clist",
        "db2_sql",
        "acs",
        "zscript",
        "fsharp",
        "matlab",
        "hlasm",
        "jcl",
        "pli",
        "postgresql",
        "rexx",
        "makefile",
    ):
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"safety ({name}:" in text, stem
        assert "Defensive Programming" not in text, stem


def test_safety_bypasses_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["safety_bypasses"][1].split(" (")[0]
    for stem in (
        "c",
        "python",
        "javascript",
        "java",
        "typescript",
        "cpp",
        "csharp",
        "rust",
        "go",
        "ruby",
        "kotlin",
        "php",
        "abap",
        "apex",
        "dart",
        "perl",
        "acs",
        "ada",
        "agc_assembly",
        "assembly",
        "bms",
        "clist",
        "cobol",
        "crystal",
        "css",
        "db2_sql",
        "dockerfile",
        "embedded_python",
        "fortran",
        "fsharp",
        "groovy",
        "haskell",
        "hlasm",
        "html",
        "livecode",
        "lua",
        "m4",
        "matlab",
        "objectivec",
        "pli",
        "postgresql",
        "powershell",
        "rexx",
        "scala",
        "scheme",
        "shell",
        "solidity",
        "sqlite",
        "swift",
        "tcl",
        "zig",
        "zscript",
    ):
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"safety_bypasses ({name}:" in text, stem
        assert "Safety Bypasses" not in text, stem


def test_thread_sleeps_comments_use_the_display_name():
    name = SIGNAL_DISPLAY_NAMES["thread_sleeps"][1].split(" (")[0]
    for stem in (
        "c",
        "cpp",
        "python",
        "javascript",
        "kotlin",
        "tcl",
        "dockerfile",
        "agc_assembly",
        "cobol",
        "sqlite",
        "csharp",
        "m4",
        "abap",
        "lua",
        "php",
        "matlab",
        "solidity",
        "ruby",
        "scheme",
        "dart",
        "perl",
        "shell",
        "swift",
        "scala",
        "powershell",
        "java",
        "go",
        "haskell",
        "rust",
        "html",
        "livecode",
        "zig",
        "typescript",
        "assembly",
        "css",
        "apex",
        "fortran",
        "embedded_python",
        "groovy",
        "objectivec",
    ):
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        assert f"thread_sleeps ({name}:" in text, stem
        assert "Thread Blocking / Synchronous Pauses" not in text, stem


def test_language_how_to_names_thread_sleeps_by_its_display_name():
    doc = LANGS.parents[2] / "standards" / "how_to_add_a_language.md"
    text = doc.read_text(encoding="utf-8")
    assert "Thread Blocking / Synchronous Pauses" not in text
    assert "thread_sleeps (Sleeps & Timed Waits)" in text


def test_language_how_to_names_the_remaining_example_rules_by_display_name():
    doc = LANGS.parents[2] / "standards" / "how_to_add_a_language.md"
    text = doc.read_text(encoding="utf-8")
    for key in ("dead_code", "reflection_metaprogramming", "debug_prints", "encapsulation"):
        name = SIGNAL_DISPLAY_NAMES[key][1].split(" (")[0]
        assert f"# {key} ({name}):" in text, key
    for stale in (
        "Commented Logic / Deprecated Trails",
        "Cognitive Load / Metaprogramming Density",
        "Debug Artifacts / Unstructured Outputs",
        "Encapsulation / Access Modifiers",
    ):
        assert stale not in text, stale
