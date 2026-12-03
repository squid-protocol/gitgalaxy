"""#9328: a C++ user-defined literal calls its literal operator.

`"name"_a` writes the suffix at the site, so the unit holding it calls `operator""_a`, and the definition is named
`operator""_a` too. The standard library's suffixes (no leading `_`), string contents, comments, preprocessor lines
and the definition's own header are no calls. C has no literal operators.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LITERALS = """
namespace literals {
constexpr int operator""_a(const char* s, unsigned long n) { return helper(n); }
inline int operator"" _spaced(unsigned long long v) { return 0; }
}
"""


def _units(code: str, lang: str = "cpp") -> dict[str, list[str]]:
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "use.cc")
    return {f["name"]: list(f.get("calls_out_to") or []) for f in res["functions"]}


@pytest.mark.parametrize(
    ("literal", "suffix"),
    [
        ('"x"_a', "_a"),
        ('L"x"_w', "_w"),
        ('u8"x"_u', "_u"),
        ('R"(x)"_raw', "_raw"),
        ("'c'_ch", "_ch"),
        ("42_km", "_km"),
        ("1.5_m", "_m"),
        (".5_m", "_m"),
        ("0xff_k", "_k"),
        ("1'000_deg", "_deg"),
        ("1e+5_x", "_x"),
    ],
)
def test_each_literal_form_calls_its_operator(literal, suffix):
    assert _units(f"void use() {{\n  auto v = {literal};\n}}\n")["use"] == [f'operator""{suffix}']


def test_a_suffix_that_is_called_is_no_function_of_that_name():
    assert _units('void use() {\n  "{}"_cf(1);\n}\n')["use"] == ['operator""_cf']


@pytest.mark.parametrize(
    "body",
    [
        'auto s = "x"s;',
        "auto t = 10ms;",
        'printf("%" PRId64, n);',
        "int n = 1'000'000;",
        "int m = x1_a + v.n_b;",
        'auto s = "1_a x";',
        '// "x"_a\n  /* 42_km */ int n = 0;',
        '\n#define NAMED "x"_a\n',
    ],
)
def test_what_is_not_a_repo_literal(body):
    calls = _units(f"void use() {{\n  {body}\n}}\n")["use"]
    assert not [c for c in calls if c.startswith('operator""')]


def test_the_definition_is_named_as_written_and_does_not_call_its_own_suffix():
    units = _units(_LITERALS)
    assert units['operator""_a'] == ["helper"]
    assert units['operator""_spaced'] == []


def test_a_conversion_operator_keeps_its_name():
    units = _units("struct S {\n  operator _Type() const { return {}; }\n};\n")
    assert "operator _Type" in units


def test_a_c_file_gets_no_literal_calls():
    assert not [c for c in _units('void use() {\n  puts("x"_a);\n}\n', "c")["use"] if c.startswith("operator")]


def test_the_call_links_to_the_literal_operator():
    files = {"lit.h": _LITERALS, "use.cc": '#include "lit.h"\nvoid use() {\n  print("{n}", "n"_a = 1);\n}\n'}
    ext = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS)
    parsed = []
    for path, code in files.items():
        res = ext.splice(code, path)
        res["path"] = path
        res["lang_id"] = "cpp"
        parsed.append(res)
    sites, _ = resolve_calls(parsed, [{"src": "use.cc", "dst": "lit.h"}])
    rows = [s for s in sites if s["src_name"] == "use" and s["callee"] == 'operator""_a']
    assert [(r["dst_path"], r["dst_line"]) for r in rows if r["resolution"] in CONFIDENT_RESOLUTIONS] == [("lit.h", 3)]


def test_the_doom_oracle_reads_the_same_literals():
    pack = pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "doom_speedrun"))
    import callgraph_oracle

    code = b'void use() { wait(500_ms); log("x"_a, L"y"_w, std_one("z"s)); }'
    tree = pack.get_parser("cpp").parse(code)
    body = callgraph_oracle.Body(callgraph_oracle.function_nodes(tree)[0])
    assert {c for c in body.calls if c.startswith("operator")} == {'operator""_ms', 'operator""_a', 'operator""_w'}
    # the text fallback, used where tree-sitter loses the function: same literals, none from comments or `#define`
    fallback = callgraph_oracle.TextBody(
        b'void use() {\n  // 1_c\n#define N 2_d\n  wait(0.0_s, 1\'000, "x"_a);\n}\n', 1
    )
    assert {c for c in fallback.calls if c.startswith("operator")} == {'operator""_s', 'operator""_a'}
