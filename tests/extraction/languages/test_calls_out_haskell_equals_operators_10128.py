"""#10128: a haskell operator that contains `=` is not a definition's `=`, so its line opens no function."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from _timing import assert_cpu_below  # noqa: E402 # type: ignore

_RULES = LANGUAGE_DEFINITIONS["haskell"]["rules"]

# operators that end on `=`, start on it, or hold it in the middle
_OPERATORS = (
    "=<< <=< >=> >>= == /= <= >= .= .=? += -= *= //= ^= |= ||= &= &&= ?= %= <>= <~= %~= := #= $= =~ =: =. =!"
).split()


def _functions(body: str) -> dict[str, set[str]]:
    code = "run :: Int -> Int\n" + body
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {func["name"]: set(func["calls_out_to"]) for func in funcs}


@pytest.mark.parametrize("operator", _OPERATORS)
def test_an_operator_line_opens_no_function(operator: str) -> None:
    line = f"  first second {operator} third fourth\n"
    assert _RULES["func_start"].search(line) is None
    assert _RULES["args"].search(line) is None


@pytest.mark.parametrize(
    ("statement", "head", "callee"),
    [
        ("libTs <- mapM stamp . filter good =<< allFiles x", "libTs", "allFiles"),
        ("io . flush =<< asks display", "io", "asks"),
        ("maybe empty pure . sequenceA =<< traverse getEnv x", "maybe", "traverse"),
        ("traverse_ grab =<< mkGrabs =<< asks keys", "traverse_", "asks"),
        ("pairs x .= encode x", "pairs", "encode"),
    ],
)
def test_the_calls_stay_with_the_enclosing_function(statement: str, head: str, callee: str) -> None:
    functions = _functions(f"run x = do\n  {statement}\n  pure ()\n")
    assert head not in functions
    assert callee in functions["run"]


@pytest.mark.parametrize(
    "equation",
    [
        "  go n = n",
        "  go n =n",
        "  go n =-n",
        "  go n =\\m -> m",
        "  go n =$(splice n)",
        "  go n =[n]",
        "  go n =(n)",
        "  go n = a == n",
        "  go n = a /= n",
        "  go n = load =<< n",
        "  go (x:xs) = xs",
        "  go !n = n",
        "  go n\n    | n > 0 = n",
    ],
)
def test_a_local_equation_is_still_a_function(equation: str) -> None:
    assert "go" in _functions(f"run x = go x\n where\n{equation}\n")
    assert _RULES["args"].search(equation + "\n") is not None


def test_a_long_operator_line_is_fast() -> None:
    line = "  name " + "arg " * 20_000 + "=<< x\n"
    assert_cpu_below(lambda: (_RULES["func_start"].search(line), _RULES["args"].search(line)), 1.0)
