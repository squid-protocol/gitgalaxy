"""#10124: JS / TS import text inside a string, template or regex literal draws no import; `${...}` code still does."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.template_holes import blank_import_text
from gitgalaxy.galaxyscope import extract_namespace_imports, extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly  # noqa: E402

LANGS = ("javascript", "typescript")

TEXT = [
    "const s = \"import { run } from './h'\";\n",
    "const s = \"require('./h')\";\n",
    "const s = 'import(\"./h\")';\n",
    "export const s = \"copied from './h'\";\n",
    "const s = \"x \\\" require('./h')\";\n",
    "const s = `\nimport { run } from './h';\n`;\n",
    "const s = `a ${`b require('./h')`} c`;\n",
    "const s = `${x} require('./h') ${y}`;\n",
    'const r = /require("h")/;\n',
    "return'require(\"./h\")';\n",
    "const s = \"import * as n from './h'\";\n",
    "const s = \"const { a } = require('./h')\";\n",
    "const s = \"export * from './h'\";\n",
]

CODE = [
    "import a from './h';\n",
    "import a from'./h';\n",
    "const x = require(\n  './h'\n);\n",
    'const t = `a ${require("./h")} b`;\n',
    "const t = `a ${ {k: `${require('./h')}`} } b`;\n",
    "const x = require(`./h`);\n",
    "const s = \"import\";\nimport a from './h';\n",
    "<p>Don't</p>;\nimport a from './h';\n",
    "const r = /[\"`]/;\nimport a from './h';\n",
    "const s = \"unclosed\nimport a from './h';\n",
    "const s = `unclosed\nimport a from './h';\n",
    "const a = <b c={1} />;\nimport a from './h';\n",
    "const q = x / y; const s = \"/\";\nimport a from './h';\n",
]


def _imports(code, lang):
    definition = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(definition["rules"]["_dependency_capture"], blank_import_text(code), definition)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("code", TEXT)
def test_literal_text_imports_nothing(lang, code):
    assert _imports(code, lang) == set()
    assert extract_namespace_imports(code, lang) == {}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("code", CODE)
def test_code_import_is_kept(lang, code):
    assert _imports(code, lang) == {"./h"}


def test_blanking_keeps_offsets_and_lines():
    for code in TEXT + CODE:
        blanked = blank_import_text(code)
        assert len(blanked) == len(code)
        assert blanked.count("\n") == code.count("\n")


@pytest.mark.parametrize(
    "unit",
    ["const s = \"require('./h')\";\n", "`a ${", "/require", 'x"', "require(`./h${", "const s = 'import';\n"],
)
def test_literal_walk_is_linear(unit):
    assert_scales_linearly(lambda n: blank_import_text(unit * n), 1000, 8000, what=f"literal walk of {unit!r}")
