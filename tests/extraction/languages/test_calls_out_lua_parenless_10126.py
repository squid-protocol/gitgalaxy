"""#10126: Lua calls written without parentheses, whose one argument is a string or a table."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _functions(code: str) -> dict:
    stream = _PRISM.split_streams(code, "lua")["code_stream"]
    res = StructuralExtractor("lua", LANGUAGE_DEFINITIONS).splice(stream, "", raw_content=code)
    return {f["name"]: f for f in res["functions"]}


def _calls(body: str) -> list[str]:
    return _functions("local function run(a)\n  " + body + "\nend\n")["run"]["calls_out_to"]


@pytest.mark.parametrize(
    "body, callee",
    [
        ('f"s"', "f"),
        ('f "s"', "f"),
        ("f'q'", "f"),
        ("f 'q'", "f"),
        ('f""', "f"),
        ("f[[s]]", "f"),
        ("f [==[ a ]] b ]==]", "f"),
        ("f[[\n  two lines\n]]", "f"),
        ("f{1}", "f"),
        ("f {}", "f"),
        ("f{\n    k = 1,\n  }", "f"),
        ('o:m"x"', "m"),
        ("o.n {k = 1}", "n"),
        ("a.b:c[[x]]", "c"),
        ("return f{1}", "f"),
        ('x = a or f"s"', "f"),
        ('x = "v: " .. f"s"', "f"),
    ],
)
def test_parenless_call_is_read(body, callee):
    assert _calls(body) == [callee]


def test_require_stays_on_the_global_ignore_list():
    assert _calls('x = require "a.b"') == _calls('x = require("a.b")') == []


def test_call_on_a_call_result_names_only_the_first():
    assert _calls('f"a""b"') == ["f"]
    assert _calls("g{}{}") == ["g"]


def test_calls_inside_a_table_argument_are_read_too():
    assert sorted(_calls('f{ g"x", h{}, i(1) }')) == ["f", "g", "h", "i"]


def test_receiver_is_kept_beside_the_callee():
    unit = _functions('local function run()\n  log.info "x"\nend\n')["run"]
    assert unit["calls_out_qualifiers"]["info"] == ["log"]


@pytest.mark.parametrize(
    "word",
    ["and", "do", "else", "in", "not", "or", "repeat", "return", "then", "until"],
)
@pytest.mark.parametrize("argument", ['"s"', "'s'", "[[s]]", "{}"])
def test_reserved_word_before_a_literal_is_no_call(word, argument):
    closer = " until z" if word == "repeat" else ""
    assert word not in _calls(f"x = y {word} {argument}{closer}")


@pytest.mark.parametrize(
    "body",
    [
        'local s = "a"',
        "local t = {}",
        'x = y .. "a"',
        'if x == "a" then end',
        "t[k] = {}",
        "t = { k = 'v', 'w' }",
        "x = \"g{} h'q'\"",
        'x = [[ g{} h"q" ]]',
        '-- g"x" h{}',
        'x = 1 -- see g{} and h "y"',
        'x = 1--[[ g"x" h{} ]]',
        "--[==[\n  g{}\n]==]",
        'local x = y\n  "a"',
        "local x = y\n  {}",
        "local function inner() end",
        "type Pair = { a: number }",
        "export type Box<T> = { v: T }",
        "local x: { number } = {}",
    ],
)
def test_no_call_is_invented(body):
    assert _calls(body) == []


def test_parenthesised_calls_are_unchanged():
    assert sorted(_calls("a(1)\n  b (2)\n  c\n  (3)")) == ["a", "b", "c"]


def test_nested_units_read_the_same_as_the_parenthesised_form():
    body = "local function run()\n  local function inner()\n    {}\n  end\n  {}\nend\n"
    bare = _functions(body.format('g"x"', "h{}"))
    parens = _functions(body.format('g("x")', "h({})"))
    assert bare["inner"]["calls_out_to"] == ["g"]
    assert {n: u["calls_out_to"] for n, u in bare.items()} == {n: u["calls_out_to"] for n, u in parens.items()}
