"""#10124 (IMP-JS-035 / IMP-TS-022): a member named `require` / `import` / `dofile` is not the loader."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def tokens(language: str, source: str) -> set[str]:
    lang = LANGUAGE_DEFINITIONS[language]
    return extract_raw_imports(lang["rules"]["_dependency_capture"], source + "\n", lang)


NOT_A_LOAD = [
    "loader.require('./h')",
    "loader?.require('./h')",
    "this.#require('./h')",
    "#require('./h')",
    "$require('./h')",
    "a.b.require(`./h`)",
    "loader\n  .require('./h')",
    "loader.import('./h')",
    "loader?.import('./h')",
    "this.#import('./h')",
    "$import('./h')",
    "x.import(`./h`)",
    "app.module.require('./h')",
    "my$window.require('./h')",
    "foo.System.import('./h')",
    "loader.System.require('./h')",
    "module.import('./h')",
    "System.require('./h')",
    'api.export(x, \'copied from "./h"\')',
    'db.import(rows, \'read from "./h"\')',
    '$export(x, \'copied from "./h"\')',
]

LOADS = [
    "require('./h')",
    "const h = require('./h')",
    "await import('./h')",
    "const o = {...require('./h')}",
    "const a = [...await import('./h')]",
    "f(...import('./h'))",
    "module.require('./h')",
    "window.require('./h')",
    "global.require('./h')",
    "globalThis.require('./h')",
    "System.import('./h')",
    "!require('./h')",
    "a?require('./h'):0",
    "require(`./h`)",
    "import x from './h'",
    "a();import{b}from'./h'",
    "export*from'./h'",
    "}export * from './h'",
]


@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("source", NOT_A_LOAD)
def test_a_member_or_prefixed_name_draws_no_import(language, source):
    assert tokens(language, source) == set()


@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("source", LOADS)
def test_a_real_load_is_still_read(language, source):
    assert tokens(language, source) == {"./h"}


@pytest.mark.parametrize("language", ["javascript", "typescript"])
def test_a_member_call_does_not_hide_the_next_load(language):
    source = "loader.require('./a');\nconst b = require('./b');\nx.export();\nexport { c } from './c';"
    assert tokens(language, source) == {"./b", "./c"}


@pytest.mark.parametrize(
    "source",
    [
        "loader.require('h')",
        "loader:require('h')",
        'loader.require "h"',
        "a.b.dofile('h')",
        "obj:dofile('h')",
        "app._G.require('h')",
    ],
)
def test_a_lua_member_draws_no_import(source):
    assert tokens("lua", source) == set()


@pytest.mark.parametrize(
    "source",
    [
        "require('h')",
        'local x = require "h"',
        "dofile('h')",
        "x = prefix..require('h')",
        "_G.require('h')",
        "_ENV.dofile('h')",
        "pcall(require, 'h')",
        "xpcall(dofile, handler, 'h')",
    ],
)
def test_a_real_lua_load_is_still_read(source):
    assert tokens("lua", source) == {"h"}


@pytest.mark.parametrize("language", ["javascript", "typescript", "lua"])
def test_a_long_run_of_loader_names_stays_fast(language):
    source = "a.require.import.dofile " * 20000 + "x.require(" * 5000
    assert_cpu_below(lambda: tokens(language, source), 1.0, what=f"{language} _dependency_capture")
