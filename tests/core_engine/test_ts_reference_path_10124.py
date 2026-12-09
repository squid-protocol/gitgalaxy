"""#10124: a TypeScript `/// <reference path="...">` directive in the leading comment block is an import."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.galaxyscope import reference_directive_tokens  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

HIT = [
    ('/// <reference path="./a.d.ts" />\nx;', {"./a.d.ts"}),
    ('/// <reference path="a.d.ts" />\nx;', {"./a.d.ts"}),
    ("/// <reference path='../a/b.d.ts'/>\nx;", {"../a/b.d.ts"}),
    ('/* lic\n * text\n */\n/// <reference path="a.d.ts" />\nx;', {"./a.d.ts"}),
    ('// note\n\n/// <reference path="a.d.ts" />\n/// <reference path="b.d.ts" />\nx;', {"./a.d.ts", "./b.d.ts"}),
    ('\ufeff/// <reference path="a.d.ts" />\r\nx;\r\n', {"./a.d.ts"}),
    ('/// <reference path="a.d.ts" />', {"./a.d.ts"}),
]
MISS = [
    'x;\n/// <reference path="a.d.ts" />\n',
    'const s = `\n/// <reference path="a.d.ts" />`;\n',
    '/* /// <reference path="a.d.ts" /> */\nx;',
    '/// <reference types="node" />\n/// <reference lib="es2015" />\nx;',
    '// <reference path="a.d.ts" />\nx;',
    '/// <reference path="/abs/a.d.ts" />\nx;',
    '/// <reference path="http://h/a.d.ts" />\nx;',
    '/// <reference path="" />\nx;',
]


@pytest.mark.parametrize(("src", "want"), HIT)
def test_directive_is_read(src, want):
    assert reference_directive_tokens(src) == want


@pytest.mark.parametrize("src", MISS)
def test_decoy_is_no_edge(src):
    assert reference_directive_tokens(src) == set()


def test_typescript_opts_in_and_javascript_does_not():
    assert LANGUAGE_DEFINITIONS["typescript"]["imports_follow_reference_directives"] is True
    assert not LANGUAGE_DEFINITIONS["javascript"].get("imports_follow_reference_directives")


def test_many_directive_lines_are_linear():
    src = '/// <reference path="a.d.ts" />\n' * 5000 + "x;\n"
    assert_cpu_below(lambda: reference_directive_tokens(src), 1.0)
