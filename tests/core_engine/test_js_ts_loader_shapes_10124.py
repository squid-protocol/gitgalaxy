"""#10124 (remaining JS / TS import shapes): a comment between a loader's `(` and its specifier, and the host's own
loader spelled `require.main.require` / `process.mainModule.require` / `module?.require`."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

LANGS = ["javascript", "typescript"]


def tokens(language: str, source: str) -> set[str]:
    lang = LANGUAGE_DEFINITIONS[language]
    return extract_raw_imports(lang["rules"]["_dependency_capture"], source + "\n", lang)


LOADS = [
    'import(/* webpackChunkName: "x" */ "./h")',
    "import(/* a */ /* b */ './h')",
    "import(/* a */\n  './h')",
    "import(\n  // why\n  './h'\n)",
    "import(/* multi\n line */ './h')",
    "import(/* c */ `./h`)",
    "import(/* c */ './h', { with: { type: 'json' } })",
    "await import (/* c */ './h')",
    "require(/* c */ './h')",
    "require(// c\n './h')",
    "require(/* c */ `./h`)",
    'const h = require( /* c */ "./h" );',
    "module.require(/* c */ './h')",
    "module?.require('./h')",
    "window?.require('./h')",
    "global?.require('./h')",
    "globalThis?.require('./h')",
    "require.main.require('./h')",
    "require.main?.require('./h')",
    "process.mainModule.require('./h')",
    "process.mainModule?.require(/* c */ './h')",
    "x = cond ? module?.require('./h') : 0",
]

NOT_A_LOAD = [
    "loader.require(/* c */ './h')",
    "loader?.import(/* c */ './h')",
    "$require(/* c */ './h')",
    "this.#import(/* c */ './h')",
    "a.module.require('./h')",
    "a.module?.require('./h')",
    "my$module.require('./h')",
    "foo.require.main.require('./h')",
    "app.process.mainModule.require('./h')",
    "require.main.helper('./h')",
    "import(/* c */ x)",
    "import(/* never closed './h')",
    "require(/* a */ /* b */ /* c */ /* d */ /* e */ /* f */ './h')",
]


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("source", LOADS)
def test_a_load_is_read_through_a_comment_or_host_chain(language, source):
    assert tokens(language, source) == {"./h"}


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("source", NOT_A_LOAD)
def test_a_member_or_unreadable_argument_draws_no_import(language, source):
    assert tokens(language, source) == set()


@pytest.mark.parametrize("language", LANGS)
def test_a_comment_does_not_hide_the_next_load(language):
    source = "import(/* a */ './a');\nconst b = require(/* b */ './b');\nexport { c } from './c';"
    assert tokens(language, source) == {"./a", "./b", "./c"}


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        "import(" + "/* c */ " * 30000,
        "require(" + "// c\n" * 30000,
        "import(" + " " * 50000 + "/* c",
        "require.main." * 20000 + "x(",
    ],
)
def test_a_long_comment_run_stays_fast(language, source):
    assert_cpu_below(lambda: tokens(language, source), 1.0, what=f"{language} _dependency_capture")
