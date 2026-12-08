"""F# calls written without parentheses (#10126): pipelines, `<|` and the bang forms of computation expressions."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

PATTERN = LANGUAGE_DEFINITIONS["fsharp"]["rules"]["calls_out"]


def _unit(body):
    code = "let main x =\n" + "".join(f"    {line}\n" for line in body.split("\n"))
    functions = StructuralExtractor("fsharp", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(fn for fn in functions if fn["name"] == "main")


def _calls(body):
    return set(_unit(body)["calls_out_to"])


@pytest.mark.parametrize(
    ("body", "calls"),
    [
        # the right operand of a forward pipe
        ("x |> save", {"save"}),
        ("x|>save", {"save"}),
        ("x |> List.map step |> Seq.sum", {"map", "sum"}),
        ("(x, x) ||> combine", {"combine"}),
        ("(x, x, x) |||> combine3", {"combine3"}),
        ("x\n|> save\n|> load'", {"save", "load'"}),
        ("x |>\n    save", {"save"}),
        ("x |> Some", {"Some"}),
        # the head of an expression before a backward pipe
        ("save <| x", {"save"}),
        ("let y = Log.warn <| x\ny", {"warn"}),
        ("(wrap <| x)", {"wrap"}),
        ("[ first <| x; second <| x ]", {"first", "second"}),
        ("match x with\n| 1 -> one <| x\n| _ -> other <|| (x, x)", {"one", "other"}),
        ("if x then yes <| x else no <| x", {"yes", "no"}),
        # a function with an argument after a bang keyword
        ("do! save item", {"save"}),
        ("do! Async.Sleep 100", {"Sleep"}),
        ("return! load x", {"load"}),
        ("yield! expand x", {"expand"}),
        ("match! tryFind x with\n| _ -> ()", {"tryFind"}),
        ('let! a = fetch "u"\nand! b = fetch2 x\nuse! c = openIt (x)', {"fetch", "fetch2", "openIt"}),
        ("let! (a, b) =\n    fetchPair x\na", {"fetchPair"}),
    ],
)
def test_parenless_application(body, calls):
    assert _calls(body) == calls


@pytest.mark.parametrize(
    "body",
    [
        "p <|> q",  # a custom operator, not a pipe
        "p |>> q",
        "p <!|> q",
        "x |> fun y -> y",
        "x |> function _ -> 1",
        "x |> _.Name",
        "x |> (+) 1 |> ignore2.[0]",
        "let (|>) a b = a\nx",
        "a b <| x",  # juxtaposition: `a` is applied, `b` is its argument, neither is read
        "x <= limit <| x",
        "return! pending",  # a value, not an application
        "yield! items",
        "do! work :> Task",
        "match! x with\n| _ -> ()",
        "return! task { () }",
        "let! a = pending\na",
        "save item",  # plain juxtaposition stays unread
        'printfn "x |> save"',
        "x // |> save",
    ],
)
def test_not_a_call(body):
    assert _calls(body) == set()


def test_parenthesised_calls_are_read_once():
    for body in ("save(x)", "save (x)", "x |> save(1)", "x |> save (1)", "do! save (x)", "return! save(x)"):
        assert [m.group(1) for m in PATTERN.finditer(body)] == ["save"], body
    assert _calls("outer (inner x) |> Seq.map (fun y -> g(y))") == {"outer", "map", "g"}


def test_qualifier_is_kept():
    unit = _unit("x |> List.map step\ndo! Async.Sleep 1\nLog.warn <| x")
    assert {name: unit["calls_out_qualifiers"].get(name) for name in ("map", "Sleep", "warn")} == {
        "map": ["List"],
        "Sleep": ["Async"],
        "warn": ["Log"],
    }


@pytest.mark.parametrize("piece", ["a.", "|> ", "let! a ", "do! f ", "= ", "((", "x <| ", "    "])
def test_linear(piece):
    assert_scales_linearly(lambda n: list(PATTERN.finditer(piece * n)), 20000, 80000, what=repr(piece))
