"""#10126 (Part of #3641): a stylesheet's `@import` rules are read whole (lists, Less options, minified
text, never text inside a string or comment), and outside Sass a target is a URL: never a same-named file
elsewhere."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

CSS = LANGUAGE_DEFINITIONS["css"]


def _tokens(source: str) -> set[str]:
    return extract_raw_imports(CSS["rules"]["_dependency_capture"], source, CSS)


@pytest.mark.parametrize(
    "source, expected",
    [
        ("@import 'a.css';", {"a.css"}),
        ('@IMPORT "a.css";', {"a.css"}),
        ("@import url(a.css);", {"a.css"}),
        ('@import url( "a b.css" );', {"a b.css"}),
        ("@import 'a', \"b\";", {"a", "b"}),
        ("@import 'a',\n    /* second */\n    'b';", {"a", "b"}),
        ("@import url(a.css), url('b.css');", {"a.css", "b.css"}),
        ('@import (reference) "foo";', {"foo"}),
        ("@import (css, optional) url('x');", {"x"}),
        ("@import\"x.css\";@import'y.css';", {"x.css", "y.css"}),
        ('@charset "u";@import "a";@import "b";.k{x:1}', {"a", "b"}),
        ('@import"https://f.test/css?family=U:300,700italic";', {"https://f.test/css?family=U:300,700italic"}),
        ("@import url(//f.test/a.css);\n@import 'b';", {"//f.test/a.css", "b"}),
        ("@import url(a.css) screen and (min-width: 1px), print;", {"a.css"}),
        ('@use "a" with ($e: "f.css"), "g";\n@forward "h" show i;', {"a", "h"}),
        ("a { b: url(http://f.test/i.png) }\n@import 'c';", {"c"}),
    ],
)
def test_capture(source, expected):
    assert _tokens(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "/*\n@import 'c';\n*/",
        "// @import 'c';",
        ".k{} // @import 'c';",
        ".k { content: \"@import 'z';\"; }",
        ".k { content: \"a\\\n@import 'z';\"; }",
        "@imports 'a';\n@important 'b';\n@user 'c';",
        "@import a, b\n",
        "@use url(a.css);",
        "@import '';",
    ],
)
def test_capture_nothing(source):
    assert _tokens(source) == set()


@pytest.mark.parametrize("unit", ['"\\', "url(", "/*", "@import ", "@import 'a', ", "@import (", "@import url( "])
def test_capture_is_linear(unit):
    assert_cpu_below(lambda: _tokens(unit * 5000), REDOS_LIMIT_S)


OTHERS = [
    "web/s/sib.css",
    "web/s/sub/deep.css",
    "web/shared/up.css",
    "web/s/part.less",
    "web/s/part.styl",
    "web/s/part.css.bak",
    "web/s/a b.css",
    "static/root.css",
    "far/only.css",
    "far/tailwindcss.css",
    "far/700.css",
    "far/pkg/x.css",
]


def _edges(importer: str, specs: list[str]) -> set[str]:
    files = [{"path": importer, "name": importer.rsplit("/", 1)[-1], "lang_id": "css", "raw_imports": specs}]
    files += [{"path": p, "name": p.rsplit("/", 1)[-1], "lang_id": "css", "raw_imports": []} for p in OTHERS]
    return {target for _, target in NetworkRiskSensor().resolve_import_edges(files)}


@pytest.mark.parametrize("importer", ["web/s/main.css", "web/s/main.pcss", "web/s/main.less", "web/s/main.styl"])
@pytest.mark.parametrize(
    "spec, target",
    [
        ("sib.css", "web/s/sib.css"),
        ("./sib.css?v=2", "web/s/sib.css"),
        ("sub/deep.css", "web/s/sub/deep.css"),
        ("../shared/up.css", "web/shared/up.css"),
        ("a%20b.css", "web/s/a b.css"),
        ("/static/root.css", "static/root.css"),
    ],
)
def test_url_resolution(importer, spec, target):
    assert _edges(importer, [spec]) == {target}


@pytest.mark.parametrize("importer", ["web/s/main.css", "web/s/main.less", "web/s/main.styl"])
@pytest.mark.parametrize(
    "spec",
    [
        "only.css",
        "./only.css",
        "../b/only.css",
        "tailwindcss",
        "700",
        "~pkg/x.css",
        "@scope/pkg/x.css",
        "https://f.test/only.css",
        "//f.test/only.css",
        "@{dir}/sib.css",
        "../../../sib.css",
    ],
)
def test_no_edge(importer, spec):
    assert _edges(importer, [spec]) == set()


def test_implied_suffix_is_the_importers_own():
    assert _edges("web/s/main.less", ["part"]) == {"web/s/part.less"}
    assert _edges("web/s/main.styl", ["part"]) == {"web/s/part.styl"}
    assert _edges("web/s/main.css", ["part"]) == set()
