"""#12592: `short_circuit` rules for fsharp, hcl, ocaml and tcl, run through the real extractor."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _hits(lang: str, src: str, signal: str = "short_circuit") -> int:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return int((res.get("equations") or {}).get(signal, 0))


# language: (sources with exactly one site, sources with none)
_CASES = {
    "fsharp": (
        [
            "let f a b = a && b",
            "let f a b = a || b",
            "let f a =\n    if a > 0\n    && a < 9 then 1 else 0",
            "let f xs = (xs = []) || List.isEmpty xs",
        ],
        [
            "let x = 1 &&& 3",
            "let x = 1 ||| 3",
            "let r = (a, b) ||> List.fold2 g 0",
            "let r = g <|| (1, 2)",
            "let e : int[] = [||]",
            "let p = &&x",
            "NativePtr.write (&&x) 1",
            "buffer <- &&x",
            "let all = List.reduce (&&) flags",
            "let any = List.reduce ( || ) flags",
            'let s = "a && b || c"',
            "// a && b\nlet x = 1",
            "(* a || b *)\nlet x = 1",
        ],
    ),
    "hcl": (
        [
            "locals {\n  ok = var.a && var.b\n}",
            "locals {\n  ok = var.a || var.b\n}",
        ],
        [
            'locals {\n  s = "a && b || c"\n}',
            "# a && b\nlocals {\n  x = 1\n}",
            "// a || b\nlocals {\n  x = 1\n}",
            "locals {\n  ok = !var.a\n}",
        ],
    ),
    "ocaml": (
        [
            "let f a b = a && b",
            "let f a b = a || b",
            "let f a b = a or b",
            "let f a =\n  a > 0\n  || a < -9",
        ],
        [
            "let x = a ||| b",
            "let x = a &&& b",
            "let r = xs ||> f",
            "let e = [||]",
            "let all = List.fold_left ( && ) true flags",
            "let any = List.fold_left (||) false flags",
            "let g = Stdlib.(or)",
            "let color = error_for floor",
            'let s = "true && false or not"',
            "(* this or that && more *)\nlet x = 1",
        ],
    ),
    "tcl": (
        [
            "if {$a && $b} { puts x }",
            "if {[info exists a] || [info exists b]} { puts x }",
            "set r [expr {$a > 0 && ($b < 2)}]",
            'if {$a eq "x" || "y" eq $b} { puts x }',
            "while {$n > 0 && !$done} { incr n -1 }",
            "if {$a &&\n    $b} { puts x }",
            "if {$a || abs($b) > 1} { puts x }",
        ],
        [
            "db eval {SELECT first || ' ' || last FROM t}",
            "db eval {SELECT a || b FROM t}",
            'puts "a && b"',
            "# $a && $b\nset x 1",
            "set r [expr {$a & $b}]",
        ],
    ),
}


@pytest.mark.parametrize("lang,src", [(lang, src) for lang, (pos, _) in _CASES.items() for src in pos])
def test_one_site(lang, src):
    assert _hits(lang, src) == 1


@pytest.mark.parametrize("lang,src", [(lang, src) for lang, (_, neg) in _CASES.items() for src in neg])
def test_no_site(lang, src):
    assert _hits(lang, src) == 0


@pytest.mark.parametrize("lang", sorted(_CASES))
def test_rule_scales_linearly(lang):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["short_circuit"]
    assert_scales_linearly(lambda n: rule.findall("&& || or ( [ \\\n" * n), 20_000, 160_000)
