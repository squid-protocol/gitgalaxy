"""#10702: OCaml `calls_out` reads application by juxtaposition, `|>` and `@@`, and not a constructor, type or cons."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import CALLS_OUT_OCAML, QUALIFIED_CALLS_OUT_PATTERNS


def _fns(src: str) -> dict[str, list[str]]:
    fns = StructuralExtractor("ocaml", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in fns}


def _calls(body: str) -> list[str]:
    return _fns(f"let run x =\n  {body}\n")["run"]


def test_the_pattern_is_registered_as_qualified():
    assert CALLS_OUT_OCAML in QUALIFIED_CALLS_OUT_PATTERNS


@pytest.mark.parametrize(
    "body, expected",
    [
        ("step x", ["step"]),
        ("step ~a:1 ~b x", ["step"]),
        ("x |> step |> Util.help", ["step", "help"]),
        ("step @@ x", ["step"]),
        ("Util.help 1", ["help"]),
        ("List.map (fun e -> helper e) x", ["map", "helper"]),
        ("let open Util in helper 1", ["helper"]),
        ('print_string "a"; step x', ["print_string", "step"]),
    ],
)
def test_a_call_is_listed(body, expected):
    assert _calls(body) == expected


@pytest.mark.parametrize("body", ["x", "Some x", "1 :: x"])
def test_a_constructor_cons_or_value_is_no_call(body):
    assert _calls(body) == []


def test_a_type_abbreviation_is_no_call():
    assert _fns("type t = int list\nlet run x = x\n")["run"] == []


def test_a_top_level_call_belongs_to_the_module_unit():
    assert _fns("let helper x = x\nlet () = helper 1\n")["__global_context__"] == ["helper"]
