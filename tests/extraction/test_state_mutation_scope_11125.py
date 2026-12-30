"""#11125: `state_mutation` where the enclosing scope decides it -- Lua table-constructor fields, R first bindings."""

import pytest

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
