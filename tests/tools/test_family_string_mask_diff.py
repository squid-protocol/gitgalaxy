"""String-mask measurement (docs/agents/string-hits-measurement.md): what counts as a string literal, and a mutant that proves the diff can read zero."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle_ts
import family_string_mask_diff as fsm

pytest.importorskip("tree_sitter_language_pack")


def masked(lang: str, src: str) -> str:
    parser = family_oracle_ts.get_parser(fsm.LANGS[lang][0])
    data = src.encode("utf-8")
    return fsm.blank(data, fsm.mask_strings(fsm.string_literals(parser, lang, data)))


# (language, source, expected text after blanking). Quotes stay, interiors become spaces, newlines stay.
CASES = [
    ("python", 'x = "ab"\n', 'x = "  "\n'),
    ("python", "x = 'a\\'b'\n", "x = '    '\n"),
    ("python", 'x = """a\nb"""\n', 'x = """ \n """\n'),
    ("python", 'x = f"ab{c}de"\n', 'x = f"  {c}  "\n'),
    ("python", 'x = f"a{g("q")}b"\n', 'x = f" {g(" ")} "\n'),
    ("python", 'x = rb"a\\n"\n', 'x = rb"   "\n'),
    ("python", 'x = "a" "b"\n', 'x = " " " "\n'),
    ("python", 'x = "a\\\nb"\n', 'x = " \\\n "\n'.replace("\\", " ")),
    ("javascript", "x = \"ab\"; y = 'c';\n", "x = \"  \"; y = ' ';\n"),
    ("javascript", "x = `ab${c}de`;\n", "x = `  ${c}  `;\n"),
    ("javascript", "x = `a${f(`q`)}b`;\n", "x = ` ${f(` `)} `;\n"),
    ("javascript", 'import a from "pkg";\nx = "ab";\n', 'import a from "pkg";\nx = "  ";\n'),
    ("typescript", 'const x: string = "ab" + `c${d}`;\n', 'const x: string = "  " + ` ${d}`;\n'),
    ("java", "class A { String s = \"ab\"; char c = 'x'; }\n", "class A { String s = \"  \"; char c = 'x'; }\n"),
    ("java", 'class A { String s = """\n  ab\n  """; }\n', 'class A { String s = """\n    \n  """; }\n'),
    ("java", 'class A { String s = "a\\"b"; }\n', 'class A { String s = "    "; }\n'),
    ("c", '#include "x.h"\nchar *s = "ab";\n', '#include "x.h"\nchar *s = "  ";\n'),
    ("c", 'wchar_t *s = L"ab"; char *t = u8"cd";\n', 'wchar_t *s = L"  "; char *t = u8"  ";\n'),
    ("c", 'char *s = "a\\"b"\n"cd";\n', 'char *s = "    "\n"  ";\n'),
    ("cpp", 'auto s = R"x(a)"b)x"; auto t = "q";\n', 'auto s = R"x(    )x"; auto t = " ";\n'),
    (
        "go",
        'package p\nimport "fmt"\nvar s = "ab"\nvar r = `c\nd`\nvar c = \'x\'\n',
        'package p\nimport "fmt"\nvar s = "  "\nvar r = ` \n `\nvar c = \'x\'\n',
    ),
]


@pytest.mark.parametrize("lang,src,want", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_interior_blanked(lang: str, src: str, want: str) -> None:
    got = masked(lang, src)
    assert len(got) == len(src) and got.count("\n") == src.count("\n")
    assert got == want


def test_unterminated_string_is_left_alone() -> None:
    assert masked("python", 'x = "abc\n') == 'x = "abc\n'


PY_KEYWORD_IN_STRING = 'def f(x):\n    if x:\n        print("time.sleep(1) if while for raise")\n    return 1\n'


def test_keyword_in_string_is_counted_then_masked() -> None:
    a, b = fsm.measure_text("python", PY_KEYWORD_IN_STRING)
    assert sum(a.values()) > sum(b.values())  # the engine counts words inside the string, masking removes them
    assert a["branch"] > b["branch"] and a["debug_prints"] == b["debug_prints"] == 1


def test_fstring_code_is_still_counted() -> None:
    _, b = fsm.measure_text("python", 'def f(x):\n    s = f"if {x if x else 1} while"\n    return s\n')
    assert b["branch"] >= 1  # the conditional expression inside {} is code, not blanked


def test_mutant_masker_blanks_nothing() -> None:
    for lang, src in (
        ("python", PY_KEYWORD_IN_STRING),
        ("javascript", 'function f(x){ if (x) { var s = "if (x) { setTimeout(g,1); throw 1; }"; } }\n'),
    ):
        a, b = fsm.measure_text(lang, src, masker=fsm.mask_nothing)
        assert a == b
        a, b = fsm.measure_text(lang, src)
        assert a != b


def test_mutant_masker_on_a_corpus_slice_reads_zero(tmp_path: Path) -> None:
    (tmp_path / "python").mkdir()
    (tmp_path / "python" / "a.py").write_text(PY_KEYWORD_IN_STRING * 3, encoding="utf-8")
    r = fsm.diff_language("python", tmp_path, masker=fsm.mask_nothing)
    assert r["files"] == 1 and r["cells"]
    assert all(c["in_strings"] == 0 and c["side_effect"] == 0 for c in r["cells"].values())
    real = fsm.diff_language("python", tmp_path)
    assert real["cells"]["branch"]["in_strings"] > 0
