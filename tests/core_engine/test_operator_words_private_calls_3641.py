"""#3641: JS/TS `in` / `instanceof` / for-head `of` before `(` call nothing; `this.#if()` calls `if` (contract C2)."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402

UNITS = {
    "javascript": "function main(p, m, x) {\n%s\n}\n",
    "typescript": "function main(p: any, m: any, x: any) {\n%s\n}\n",
}
LANGS = sorted(UNITS)


def _units(lang: str, code: str) -> dict[str, dict]:
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: f for f in out["functions"]}


def _unit(lang: str, body: str) -> dict:
    return _units(lang, UNITS[lang] % body)["main"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body,word",
    [
        ("  for (const e of (x.list)) { p(e); }", "of"),
        ("  for await (const [a, b] of (x)) { p(a, b); }", "of"),
        ("  for (let { a } of(x)) { p(a); }", "of"),
        ("  for (m.v of (x)) { p(); }", "of"),
        ("  for (m[0] of (x)) { p(); }", "of"),
        ("  for (e\n    of (x)) { p(); }", "of"),
        ("  if (p in (x)) { m(); }", "in"),
        ("  if (p instanceof (x)) { m(); }", "instanceof"),
        ("  for (const k in (x)) { m(k); }", "in"),
    ],
)
def test_operator_word_is_not_a_call(lang, body, word):
    assert word not in _unit(lang, body)["calls_out_to"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body,callee",
    [
        ("  return of(x);", "of"),
        ("  Array.of(x); m.of(x);", "of"),
        ("  for (let i = of(x); i; i--) { p(); }", "of"),
        ("  for (; of(x);) { p(); }", "of"),
        ("  for (of(x); p;) { m(); }", "of"),
        ("  for (const e of of(x)) { p(e); }", "of"),
        ("  for (void of(x); p;) { m(); }", "of"),
        ("  m.in(x);", "in"),
        ("  this.#if(x);", "if"),
        ("  this?.#catch(x);", "catch"),
        ("  m.#in(x);", "in"),
        ("  this.#run(x);", "run"),
    ],
)
def test_real_call_is_kept(lang, body, callee):
    assert callee in _unit(lang, body)["calls_out_to"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("name", ["run", "if"])
def test_private_call_keeps_its_receiver(lang, name):
    assert _unit(lang, f"  this.#{name}(x);")["calls_out_qualifiers"][name] == ["this"]


@pytest.mark.parametrize("lang", LANGS)
def test_nested_unit_rescan_drops_the_operator(lang):
    code = "function main(x) {\n  function inner() { return of(1); }\n  for (const e of (x)) { inner(); }\n}\n"
    units = _units(lang, code)
    assert "of" not in units["main"]["calls_out_to"]
    assert "of" in units["inner"]["calls_out_to"]


@pytest.mark.parametrize("filler", ["of(x); ", "a of (", "      ", "[of(", "for (a.b "])
def test_the_scan_stays_linear(filler):
    def work(n):
        _unit("javascript", "  for (const e of (x)) {}\n  " + filler * n)

    assert_scales_linearly(work, 2_000, 8_000, repeats=3, what=f"operator-word scan of {filler!r}")


@pytest.mark.parametrize(
    "head",
    [
        "for (const e of (x as Y).list)",
        "for (const e of (x satisfies Y).list)",
        "for (const e of (x as Y[]))",
        "for await (const e of (x as Y).list)",
        "for ((m as any).v of (x as Y).list)",
    ],
)
def test_for_of_over_a_typescript_cast_is_not_a_call(head):
    # #10124: the head is legal TypeScript only; the body call proves the unit was still read.
    calls = _unit("typescript", f"  {head} {{ run(); }}")["calls_out_to"]
    assert "of" not in calls
    assert "run" in calls


def test_private_keyword_call_after_a_non_null_assertion():
    unit = _unit("typescript", "  m.x!.#if(x);")
    assert "if" in unit["calls_out_to"]
