"""#9200: Erlang, Julia, Nim and R name their classes from their own `class_start`, with spans that own only
their own members. Every source goes through the real Prism and detector, as a scan does."""

import pytest

from gitgalaxy.core.detector import _CLASS_START_NAMED_EXTRACTION_LANGS, StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _scan(lang, source):
    code = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, lang)["code_stream"]
    result = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    classes = [c["name"] for c in result["classes"]]
    owners = {f["name"]: f.get("parent_class_name") for f in result["functions"]}
    return classes, owners


@pytest.mark.parametrize("lang", ["erlang", "julia", "nim", "r"])
def test_language_is_enrolled(lang):
    assert lang in _CLASS_START_NAMED_EXTRACTION_LANGS


@pytest.mark.parametrize(
    "lang, source, expected",
    [
        ("erlang", "-module(t).\n", ["t"]),
        ("erlang", "-module('Elixir.T').\n", ["'Elixir.T'"]),
        ("erlang", "-behaviour(gen_server).\n-behavior(ranch_protocol).\n", ["gen_server", "ranch_protocol"]),
        ("erlang", "-record(state, {}).\n-record(opts, {\n    a = 1.0,\n    b\n}).\n", ["state", "opts"]),
        ("julia", "struct A\n    x\nend\n", ["A"]),
        ("julia", "mutable struct B{T} <: AbstractVector{T}\n    x::T\nend\n", ["B"]),
        ("julia", "abstract type C <: Any end\nprimitive type D 8 end\n", ["C", "D"]),
        ("julia", "module E\nend\nbaremodule F\nend\n", ["E", "F"]),
        ("julia", "Base.@kwdef struct G\n    x = 1\nend\n", ["G"]),
        ("nim", "type\n  A = object\n    x: int\n  B* = ref object of A\n  C = ptr object\n", ["A", "B", "C"]),
        ("nim", "type\n  D = enum\n    d1, d2\n  E = tuple\n    x: int\n  F = distinct int\n", ["D", "E", "F"]),
        ("nim", "type G*[T] {.pure.} = object\n  x: T\n\ntype H = concept x\n  x.len\n", ["G", "H"]),
        ("r", 'setClass("A", representation(x = "numeric"))\nsetClassUnion("B", c("A"))\n', ["A", "B"]),
        ("r", 'C <- setRefClass("C", fields = list(x = "numeric"))\n', ["C"]),
        ("r", 'D <- R6Class("D", public = list())\nE = R6::R6Class("E")\n', ["D", "E"]),
    ],
)
def test_every_declaration_form_is_named(lang, source, expected):
    assert _scan(lang, source)[0] == expected


@pytest.mark.parametrize(
    "lang, source",
    [
        ("erlang", "%% -record(no, {}).\nf() -> \"-record(no, {}).\".\n"),
        ("julia", "# struct No\nx = 1\n#= module No =#\n"),
        ("nim", "# type No = object\nlet x = object_count\n"),
        ("r", '# setClass("No")\nx <- list(a = 1)\n'),
    ],
)
def test_comments_and_plain_code_name_no_class(lang, source):
    assert _scan(lang, source)[0] == []


def test_erlang_attributes_own_no_function():
    source = "-module(t).\n-record(state, {a}).\n-export([init/1]).\n\ninit(A) ->\n    {ok, #state{a = A}}.\n"
    classes, owners = _scan("erlang", source)
    assert classes == ["t", "state"]
    assert owners["init"] is None
    assert not any(owners.values())


def test_julia_struct_owns_its_inner_constructor_only():
    source = (
        "struct P{T}\n"
        "    x::T\n"
        "    function P(x)\n"
        "        new{typeof(x)}(x)\n"
        "    end\n"
        "end\n"
        "\n"
        "function after(a)\n"
        "    a' * a\n"
        "end\n"
    )
    classes, owners = _scan("julia", source)
    assert classes == ["P"]
    assert owners == {"P": "P", "after": None}


def test_julia_adjoint_does_not_swallow_the_dedent():
    # an unbounded char literal paired the two adjoints and blanked the `end` / next header between them
    source = "struct S\n    x = a'\nend\nfunction after(b)\n    b'\nend\n"
    assert _scan("julia", source)[1] == {"after": None}


def test_julia_module_owns_only_an_indented_body():
    indented = "module M\n    function inside(a)\n        a\n    end\nend\n"
    assert _scan("julia", indented)[1] == {"inside": "M"}
    flush = "module M\nfunction inside(a)\n    a\nend\nend\n"
    assert _scan("julia", flush)[1] == {"inside": None}


def test_nim_type_owns_no_following_proc():
    source = "type\n  Foo = object\n    x: int\n\nproc get(f: Foo): int =\n  f.x\n"
    classes, owners = _scan("nim", source)
    assert classes == ["Foo"]
    assert owners == {"get": None}


def test_r_class_call_owns_its_methods_only():
    source = (
        'Gen <- R6Class("Gen",\n'
        "  public = list(\n"
        "    add = function(x) {\n"
        "      x + 1\n"
        "    },\n"
        "    sub = function(x) {\n"
        "      x - 1\n"
        "    }\n"
        "  )\n"
        ")\n"
        "after <- function(y) {\n"
        "  y\n"
        "}\n"
    )
    classes, owners = _scan("r", source)
    assert classes == ["Gen"]
    assert owners == {"add": "Gen", "sub": "Gen", "after": None}
