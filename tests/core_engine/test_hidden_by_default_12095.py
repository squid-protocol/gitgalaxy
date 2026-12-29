"""#12095: in zig and nim, leaving the public mark off hides a function, so API exposure counts it as hidden.

Neither language has a hiding marker, so the `encapsulation` rule is None. Read as zero, that scored every such
file as fully public. The functions come from the real detector, so the test covers `is_public` too.

#11125: erlang is the same shape with an export list: its old `encapsulation` rule counted `-export(`, the PUBLIC
side (contract C3). julia's counted `export` / `public` and is now a stated absence, without hiding by default.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.metrics.signal_processor import _HIDDEN_BY_DEFAULT, SignalProcessor
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

PUBLIC = {
    "zig": "pub fn a{n}(x: u8) u8 {{\n    return x;\n}}\n\n",
    "nim": "proc a{n}*(x: int): int =\n  result = x\n\n",
    "lua": "function a{n}(x)\n  return x\nend\n\n",
}
PRIVATE = {
    "zig": "fn b{n}(x: u8) u8 {{\n    return x;\n}}\n\n",
    "nim": "proc b{n}(x: int): int =\n  result = x\n\n",
    "lua": "local function b{n}(x)\n  return x\nend\n\n",
}


@pytest.fixture(scope="module")
def processor():
    return SignalProcessor()


def _scan(lang, public, private):
    src = "".join(PUBLIC[lang].format(n=i) for i in range(public))
    src += "".join(PRIVATE[lang].format(n=i) for i in range(private))
    ref = PRISM.split_streams(src, lang)
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )


def _hidden(processor, lang, res):
    return processor._unmarked_hidden(lang, [f for f in res["functions"] if not f.get("is_synthetic_slice")])


def test_only_these_languages_hide_by_default():
    assert _HIDDEN_BY_DEFAULT == {"zig", "nim", "erlang"}
    for lang in _HIDDEN_BY_DEFAULT:
        assert LANGUAGE_DEFINITIONS[lang]["rules"]["encapsulation"] is None, f"{lang}: hidden functions count twice"


@pytest.mark.parametrize("lang", ["zig", "nim"])
def test_unmarked_functions_are_counted_from_a_real_scan(processor, lang):
    res = _scan(lang, public=3, private=2)
    assert res["equations"]["api"] == 3
    assert _hidden(processor, lang, res) == 2


def test_other_languages_with_no_encapsulation_rule_are_unchanged(processor):
    assert LANGUAGE_DEFINITIONS["lua"]["rules"]["encapsulation"] is None
    assert _hidden(processor, "lua", _scan("lua", public=3, private=2)) == 0


@pytest.mark.parametrize("lang", ["zig", "nim"])
def test_the_recorded_score_falls_as_private_functions_are_added(processor, lang):
    def score(private):
        res = _scan(lang, public=3, private=private)
        meta = {"path": "src/a.x", "name": "a", "lang_id": lang, "coding_loc": 40, "total_loc": 40, "telemetry": {}}
        meta |= {"popularity": 4, "functions": res["functions"], "equations": res["equations"]}
        vector = processor.calculate_risk_vector(meta, res["equations"])["risk_vector"]
        return vector[processor.RISK_SCHEMA.index("api_exposure")]

    fully_public, half = score(0), score(3)
    assert half == pytest.approx(fully_public / 2, rel=0.01)


def _erlang(header, body="a(X) -> X.\n\nb(X, Y) -> {X, Y}.\n\nc() -> ok.\n"):
    src = "-module(m).\n" + header + "\n" + body
    ref = PRISM.split_streams(src, "erlang")
    res = StructuralExtractor("erlang", LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return res, {f["name"]: f for f in res["functions"] if not f.get("is_synthetic_slice")}


@pytest.mark.parametrize(
    "header, public",
    [
        ("-export([a/1]).", {"a"}),
        ("-export([a/1, b/2]).", {"a", "b"}),
        ("-export([\n    a/1, % first\n    %% and\n    b/2\n]).", {"a", "b"}),
        ("-export([a/1]).\n-export([c/0]).", {"a", "c"}),
        ("-export([]).", set()),
        ("", set()),
        ("-export_type([a/0]).", set()),
        ("%% -export([a/1]).", set()),
        ("-compile(export_all).", {"a", "b", "c"}),
        ("-compile([debug_info, export_all]).", {"a", "b", "c"}),
        ("-compile([nowarn_export_all]).", set()),
    ],
)
def test_erlang_public_functions_are_the_exported_ones(processor, header, public):
    res, functions = _erlang(header)
    assert {name for name, f in functions.items() if f["is_public"]} == public
    assert res["equations"].get("encapsulation", 0) == 0
    assert _hidden(processor, "erlang", res) == 3 - len(public)


def test_julia_public_side_markers_are_not_encapsulation():
    assert LANGUAGE_DEFINITIONS["julia"]["rules"]["encapsulation"] is None
    src = "module M\nexport a\npublic b\n\nfunction a(x)\n  x\nend\n\nfunction b(x)\n  x\nend\nend\n"
    ref = PRISM.split_streams(src, "julia")
    res = StructuralExtractor("julia", LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    assert res["equations"].get("encapsulation", 0) == 0
    assert "julia" not in _HIDDEN_BY_DEFAULT
