"""#3641: JS/TS static dependency spellings -- side-effect `import "x"` and a constant-template specifier."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

LANGS = ("javascript", "typescript")


def tokens(lang: str, source: str) -> set[str]:
    definition = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(definition["rules"]["_dependency_capture"], source + "\n", definition)


def hits(lang: str, source: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["import"].findall(source + "\n"))


# source, the specifiers the graph reads, the `import` count (one per statement)
LOADS = [
    ("import './a';", {"./a"}, 1),
    ('import "./a"', {"./a"}, 1),
    ("import'./a';", {"./a"}, 1),
    ("  import './a.scss';", {"./a.scss"}, 1),
    ("import 'reflect-metadata';", {"reflect-metadata"}, 1),
    ("import\n  './a';", {"./a"}, 1),
    ("run(); import './a';", {"./a"}, 1),
    ("if (x) {}import './a';", {"./a"}, 1),
    ("if (x) {import './a';", {"./a"}, 1),
    ("import './a'\nimport './b'", {"./a", "./b"}, 2),
    ("import './a'\nimport x from './b'", {"./a", "./b"}, 2),
    ("  import './a'\n  import { x } from './b'", {"./a", "./b"}, 2),
    ("export const n = 1\nimport './a'\nimport x from './b'", {"./a", "./b"}, 2),
    ("import x from './b'\nimport './a'", {"./a", "./b"}, 2),
    ("import {\n  x,\n  y,\n} from './b'", {"./b"}, 1),
    ("export * from './b'", {"./b"}, 1),
    ("const h = import(`./a`);", {"./a"}, 1),
    ("const h = require(`./a`);", {"./a"}, 1),
    ("const h = import(\n  `./a`\n);", {"./a"}, 1),
    ("const h = import(`./a`, options);", {"./a"}, 1),
]

# no static specifier here
NOT_SPECIFIERS = [
    "const words = ['import', 'export'];",
    "const words = [\n  'import', 'export',\n];",
    "log('cannot import ' + name + ' here');",
    "const s = 'import \"./a\"';",
    "const url = import.meta.url;",
    "const h = import(`./a/${name}`);",
    "const h = require(`./a` + suffix);",
    "const h = import(name);",
    "reimport './a';",
]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("source,expected,count", LOADS)
def test_a_static_spelling_is_captured_and_counted_once(lang, source, expected, count):
    assert tokens(lang, source) == expected
    assert hits(lang, source) == count


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("source", NOT_SPECIFIERS)
def test_text_that_is_no_static_specifier_draws_nothing(lang, source):
    assert tokens(lang, source) == set()


def test_typescript_type_forms_beside_a_side_effect_import():
    source = "import './a'\nimport type { T } from './t'\nexport type { U } from './u'"
    assert tokens("typescript", source) == {"./a", "./t", "./u"}
    assert hits("typescript", source) == 3


# the shapes the new alternatives walk: indentation, blank lines, openers, an unclosed template or quote
PAYLOADS = [
    " " * 50_000 + "x",
    "\n" * 50_000,
    ";" + " " * 50_000,
    "{" * 20_000,
    "import" + " " * 50_000,
    "import '" + "a" * 50_000,
    "import(`" + "a" * 50_000,
    "import x\n" + " " * 50_000 + "from",
]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("rule", ("import", "_dependency_capture"))
def test_the_patterns_stay_fast_on_near_misses(lang, rule):
    pattern = LANGUAGE_DEFINITIONS[lang]["rules"][rule]
    assert_cpu_below(lambda: [pattern.findall(payload) for payload in PAYLOADS], 1.0)
