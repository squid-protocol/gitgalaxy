"""#10128: haskell application heads the engine dropped: a string argument before an operator, and names that are
keywords only in other languages."""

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

# operators from every operator-start character; a lone `=`, `|` or `::` after a string is syntax, not an operator
_OPERATORS = [
    ":",
    ":|",
    ":<>",
    "!",
    "!!",
    "~",
    "~=",
    "@?=",
    "\\\\",
    "#",
    "#.",
    "$",
    "$>",
    "%",
    "&",
    "&&",
    "*",
    "**",
    "+",
    "++",
    ".",
    ".=",
    "/",
    "/=",
    "<",
    "<>",
    "<=",
    "==",
    ">",
    ">>=",
    "?",
    "?=",
    "^",
    "||",
    "-",
]

_NOT_KEYWORDS = [
    "for",
    "while",
    "switch",
    "sizeof",
    "typeof",
    "alignof",
    "decltype",
    "using",
    "await",
    "require",
    "include",
    "def",
    "function",
    "require_once",
    "include_once",
    "except",
    "proc",
    "return",
    "try",
    "catch",
    "finally",
]


def _calls(code: str) -> set[str]:
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice("run :: Int -> Int\n" + code, "")["functions"]
    return {callee for func in funcs for callee in func["calls_out_to"]}


@pytest.mark.parametrize("operator", _OPERATORS)
@pytest.mark.parametrize("head", ["rawMd", "Str", "T.pack"])
def test_a_string_argument_before_an_operator_keeps_its_head(operator: str, head: str) -> None:
    assert head.split(".")[-1] in _calls(f'run x =\n  {head} "a" {operator} x\n')


@pytest.mark.parametrize("literal", ['""', '"a b"', '"a\\"b"', '"' + chr(0x2610) + '"'])
def test_any_string_before_a_cons_keeps_its_head(literal: str) -> None:
    assert "Str" in _calls(f"run x =\n  Str {literal} : Space : x\n")


@pytest.mark.parametrize("name", _NOT_KEYWORDS)
def test_a_keyword_of_another_language_is_a_haskell_call(name: str) -> None:
    assert name in _calls(f"run x =\n  {name} x 1\n")


@pytest.mark.parametrize("word", ["if", "case", "class", "import", "let", "of", "do", "mdo", "rec"])
def test_a_haskell_keyword_is_no_call(word: str) -> None:
    assert word not in _calls(f"run x =\n  {word} x 1\n")


@pytest.mark.parametrize(
    ("statement", "callee"),
    [
        ("for Dirs{ dataDir = XdgData }\n    $ \\dir -> pure dir", "for"),
        ("return (proc exe args){ cwd = Just x }", "proc"),
        ("createProcess (proc x [])", "proc"),
    ],
)
def test_the_reported_shapes(statement: str, callee: str) -> None:
    assert callee in _calls(f"run x =\n  {statement}\n")


@pytest.mark.parametrize(
    "code",
    [
        "run x = proc y -> g -< y\n",
        "run x = proc (a, b) -> g -< a\n",
        "run x = proc ((a, b), c) -> g -< a\n",
        "run x = arr x >>> proc ~y -> returnA -< y\n",
    ],
)
def test_arrow_notation_proc_is_no_call(code: str) -> None:
    assert "proc" not in _calls(code)


@pytest.mark.parametrize(
    "code",
    [
        'run (Str "a" : r) = r\n',
        'run x = case x of\n  Str "a" : rest -> rest\n',
        'run x = case x of\n  Str "a" : (Foo y) -> y\n',
        'run x = case x of\n  Str "a" : y : z | ok y -> z\n',
        'run x = case x of\n  Str "a" : rest\n    | ok rest -> rest\n',
        'run x = g (\\(Str "a" : r) -> r) x\n',
        'run x = do\n  (Str "a" : r) <- pure x\n  pure r\n',
        'run x = do\n  let Str "a" : r = x\n  pure r\n',
        'run x = [r | Str "a" : r <- x]\n',
        'run x\n  | Str "a" : r <- x = r\n',
    ],
)
def test_a_constructor_in_a_pattern_is_still_no_call(code: str) -> None:
    assert "Str" not in _calls(code)


def test_a_where_clause_pattern_keeps_only_the_right_side_constructor() -> None:
    code = 'run x = go x\n  where\n    go (Link "[" : is) = Str "y" : is\n    go is = is\n'
    calls = _calls(code)
    assert "Str" in calls
    assert "Link" not in calls


@pytest.mark.parametrize(
    "payload",
    [
        'f "' + "a" * 20000,
        'f "a" ' + ":" * 20000,
        'f "a" ' * 3000,
        "proc " * 5000,
        "proc " + "a " * 10000 + "-",
    ],
)
def test_the_rules_are_redos_safe(payload: str) -> None:
    assert_cpu_below(lambda: _RULES["calls_out"].findall(payload), 1.0, what="calls_out")
    assert_cpu_below(lambda: _RULES["_calls_out_rewrite"](payload), 1.0, what="_calls_out_rewrite")
