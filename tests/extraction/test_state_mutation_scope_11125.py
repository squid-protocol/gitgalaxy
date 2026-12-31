"""#11125: `state_mutation` where the enclosing scope decides it -- Lua table-constructor fields, R first bindings."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _writes(lang: str, source: str) -> int:
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(source, "")["equations"].get("state_mutation", 0)


@pytest.mark.parametrize(
    "code, expected",
    [
        ("local t = {\n  a = 1,\n  func = function() end\n}\n", 0),
        ("local t = {..., n = 0}\n", 0),
        ("local t = { a = 1; b = 2 }\n", 0),
        ("local t = {\n  inner = {\n    b = 2\n  }\n}\n", 0),
        ("call({\n  __call = function (self) return 1 end\n})\n", 0),
        ("local t = {\n  f = function(x)\n    count = x\n  end\n}\n", 1),
        (
            "local t = {\n  f = function(x)\n    if x then\n      a = x\n    end\n    for i = 1, 2 do b = i end\n  end,\n  g = 1\n}\n",
            2,
        ),
        ("x.y = {}\n", 1),
        ("a, t[i] = 1, {\n  k = 2\n}\n", 1),
        ("local s = [[\n{\n]]\nx = 1\n", 1),
        ('local s = "{"\nx = 1\n', 1),
    ],
)
def test_lua_constructor_fields_are_not_writes(code, expected):
    assert _writes("lua", code) == expected


@pytest.mark.parametrize(
    "code, expected",
    [
        # a first binding declares; a top-level one is never a re-binding
        ("f <- function() {\n  x <- 1\n}\n", 0),
        ("x <- 1\nx <- 2\n", 0),
        ("f <- function() {\n  x <- 1\n  x <- 2\n}\n", 1),
        ("f <- function() {\n  x = 1\n  x = 2\n}\n", 1),
        ("f <- function() {\n  x <- 1\n  2 -> x\n}\n", 1),
        ("f <- function(x, y = c(1, 2), z) {\n  x <- 1\n  z <- y\n}\n", 2),
        ("f <- function(v) {\n  for (i in v) {\n    i <- 0\n  }\n}\n", 1),
        ("f <- function(n) if (n) n <- 2\n", 1),
        # named arguments of a multi-line call
        ("f <- function(a) {\n  g(1,\n    a = 2\n  )\n}\n", 0),
        # the two branches of one `if` are both first bindings; a later write is not
        ("f <- function(c) {\n  if (c) {\n    x <- 1\n  } else {\n    x <- 2\n  }\n  x <- 3\n}\n", 1),
        ("f <- function(c) {\n  if (c) {\n    x <- 1\n  } else if (c > 1) {\n    x <- 2\n  }\n}\n", 0),
        # a nested function has its own scope
        ("f <- function() {\n  x <- 1\n  g <- function() {\n    x <- 2\n  }\n}\n", 0),
        ('f <- function() {\n  s <- "x <- 1"\n  x <- 2\n}\n', 0),
        # the older arms are unchanged, and counted once
        ("x <- x + 1\n", 1),
        ("f <- function(x) {\n  x <- c(x, 1)\n}\n", 1),
        ("x <<- 1\n", 1),
        ("names(x) <- c('a')\n", 1),
        ("df$a <- 1\n", 1),
    ],
)
def test_r_first_bindings_are_not_writes(code, expected):
    assert _writes("r", code) == expected


def _f(body: str, parameters: str = "") -> str:
    return "function f(" + parameters + ")\n" + body + "\nend\n"


@pytest.mark.parametrize(
    "source, writes",
    [
        # #11125: a plain re-binding writes a name already bound and visible; a first binding does not
        (_f("    x = 1\n    x = 2"), 1),
        (_f("    x = 1\n    y = 2"), 0),
        ("x = 1\nx = 2\n", 0),
        (_f("    x = 2", "x"), 1),
        (_f("    x = 2", "a, x::Int = 1; k = 2"), 1),
        (_f("    k = 3", "a; k::Int = 2"), 1),
        (_f("    a = 2", "(a, b)::Tuple"), 1),
        (_f("    x = 2", "o::Obj{x}"), 0),
        (_f("    a = 1\n    a, b = g()"), 1),
        (_f("    a = 1\n    (a, b) = g()"), 1),
        (_f("    a, b = g()\n    b = 2"), 1),
        (_f("    x::Int = 0\n    x = 1"), 1),
        (_f("    local x = 0\n    x = 1"), 1),
        (_f("    x = 0\n    @inbounds x = 1"), 1),
        (_f("    a = 0; a = 1"), 1),
        (_f("    a = 0\n    c && (a = 1)\n    c || a = 2"), 2),
        (_f("    c && (a = 1)"), 0),
        (_f("    for i in v\n        i = i0\n    end"), 1),
        (_f("    for (k, val) in d\n        val = g(k)\n    end"), 1),
        (_f("    x = 0\n    for i in v\n        x = i\n    end"), 1),
        (_f("    for i in v\n        x = i\n    end\n    x = 0"), 0),
        (_f("    while c\n        x = 1\n    end\n    x = 0"), 0),
        (_f("    let a = 0\n        a = 1\n    end"), 1),
        (_f("    let a = 0\n    end\n    a = 1"), 0),
        (_f("    try\n        x = 1\n    catch\n    end\n    x = 0"), 0),
        (_f("    foreach(v) do e\n        e = 1\n    end"), 1),
        (_f("    foreach(v) do e\n        x = 1\n    end\n    x = 0"), 0),
        (_f("    g = y -> begin\n        x = 1\n    end\n    x = 0"), 0),
        (_f("    function g()\n        x = 1\n    end\n    x = 0"), 0),
        (_f("    x = 0\n    function g()\n        x = 1\n    end"), 1),
        (_f("    begin\n        x = 1\n    end\n    x = 0"), 1),
        (_f("    if c\n        x = 1\n    end\n    x = 0"), 1),
        (_f("    if c\n        x = 1\n    else\n        x = 2\n    end"), 0),
        (_f("    if c\n        x = 1\n    elseif d\n        x = 2\n    else\n        x = 3\n    end"), 0),
        (_f("    x = 0\n    if c\n        y = 1\n    else\n        x = 2\n    end"), 1),
        (_f("    y = v[end]\n    for i in v[2:end]\n    end\n    y = 1"), 1),
        (_f("    y = [a for a in v if a > 0]\n    y = 1"), 1),
        (_f("    y = [a for a in v]\n    a = 1"), 0),
        # keyword arguments and NamedTuple fields
        (_f("    x = 1\n    g(a,\n      x = 2)\n    h(;\n      x = 3)\n    t = (\n        x = 4,\n    )"), 0),
        (_f('    x = 1\n    s = "a; x = 2"\n    # x = 3'), 0),
        # short form
        ("f(x) = begin\n    x = 1\nend\n", 1),
        ("f(x) = g(x)\nx = 2\n", 0),
        # one hit for a statement another arm already reads
        (_f("    x = 1\n    x = x + 1"), 1),
        (_f("    x = 1\n    x = 2\n    x == 3\n    x != 4"), 1),
        # an unterminated block
        ("function f(x)\n    for i in v\n        x = 1\n", 1),
    ],
)
def test_julia_plain_rebinding(source: str, writes: int) -> None:
    assert _writes("julia", source) == writes


def test_julia_hostile_nesting_stays_fast() -> None:
    source = "function f(x)\n" + "if c\nfor i in v\n" * 500 + "x = 1\n" * 500
    assert _writes("julia", source) == 500


@pytest.mark.parametrize(
    ("source", "writes"),
    [
        ("proc f() =\n  x = 1\n", 1),
        ("var\n  x = 1\n\n  y = 2\nx = 3\n", 1),
        ("proc f() =\n  let\n    a = 1\n  a = 2\n", 1),
        ("const {.used.}\n  a = 1\n", 0),
        ("type\n  E = enum\n    a = 1\n  I = int\n", 0),
        ("type E* = enum\n  a = 1,\n  b = 2\n", 0),
        # a callback's statements sit inside a bracket; a named argument and a default follow `(` or `,`
        ("g(proc () =\n  if c:\n    buffer = nil\n)\n", 1),
        ("g(\n  a = 1,\n  b = 2)\nproc f(x = 1;\n       y = 2) = discard\n", 0),
        ("#[\nx = 1\n]#\ny = 2\n", 1),
        ("var\n  #[ note ]#\n  a = 1\n  b = 2\n", 0),
        # one-line arms, and one hit for a statement another arm already reads
        ("case c\nof '&': add(d, c)\nelse: add(d, c)\n", 2),
        ("result = 1\nx = x + 1\n", 2),
        # a write through an empty-paren accessor; a call's comparison or a named argument is none
        ("request.mget().url = v\nrequest.mget().headers = h\nlineFut.mget() = v\n", 3),
        ("a.b().c().d = v\nif c: a.get().b = v\n", 2),
        ("x.len() == 0\nf() == v\nf(a = 1)\nwhen compiles(a.b()): discard\n", 0),
    ],
)
def test_nim_plain_assignment(source: str, writes: int) -> None:
    assert _writes("nim", source) == writes


def test_nim_hostile_file_stays_fast() -> None:
    assert_scales_linearly(lambda n: _writes("nim", "var\n  a = 1\nx = 1\n#[ ]#\n" * n), 200, 1600)
