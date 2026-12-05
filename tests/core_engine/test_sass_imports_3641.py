"""#10126 (Part of #3641): Sass `@use` / `@forward` are captured, and a Sass file's load rules
resolve by Sass's own lookup: partials and index files, never a same-named file elsewhere."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

CSS_RULES = LANGUAGE_DEFINITIONS["css"]["rules"]


def _edges(importer: str, specs: list[str], others: list[str]) -> set[str]:
    files = [{"path": importer, "name": importer.rsplit("/", 1)[-1], "lang_id": "css", "raw_imports": specs}]
    files += [{"path": p, "name": p.rsplit("/", 1)[-1], "lang_id": "css", "raw_imports": []} for p in others]
    return {target for _, target in NetworkRiskSensor().resolve_import_edges(files)}


def test_load_rules_are_captured_and_counted():
    source = (
        '@use "a";\n@use "b" as c;\n  @use "d" with ($e: "f.css");\n@forward "g" show h;\n'
        "@import 'i';\n@import url(j.css);\n// @use \"commented\";\n.k { content: '@use'; }\n"
    )
    assert CSS_RULES["_dependency_capture"].findall(source) == ["a", "b", "d", "g", "i", "j.css"]
    assert len(CSS_RULES["import"].findall('@use "a";\n@forward "b";\n@import "c";')) == 3
    assert not CSS_RULES["import"].search("@user-defined {}\n@forwarded;")


@pytest.mark.parametrize(
    "spec, target",
    [
        ("mixins", "web/s/_mixins.scss"),
        ("./mixins.scss", "web/s/_mixins.scss"),
        ("./mixins", "web/s/_mixins.scss"),
        ("plain.scss", "web/s/plain.scss"),
        ("old", "web/s/_old.sass"),
        ("raw", "web/s/raw.css"),
        ("theme", "web/s/theme/_index.scss"),
        ("./theme/", "web/s/theme/_index.scss"),
        ("../shared/tokens", "web/shared/_tokens.scss"),
        ("vendor/grid", "lib/vendor/_grid.scss"),
    ],
)
def test_sass_lookup(spec, target):
    others = [
        "web/s/_mixins.scss",
        "web/s/plain.scss",
        "web/s/_old.sass",
        "web/s/raw.css",
        "web/s/theme/_index.scss",
        "web/shared/_tokens.scss",
        "lib/vendor/_grid.scss",
        "elsewhere/mixins.scss",
    ]
    assert _edges("web/s/main.scss", [spec], others) == {target}


@pytest.mark.parametrize(
    "spec",
    [
        "sass:math",
        "https://x.test/a.css",
        "//x.test/a.css",
        "~pkg/a",
        "@carbon/react",
        "/abs/a",
        "#{$dir}/a",
        "twice",  # `twice.scss` beside `_twice.scss`: Sass rejects it
        "far",  # a bare name that only another directory has
        "./only/here",  # a relative miss is never searched for
        "dup/grid",  # two files end in this path
    ],
)
def test_no_edge(spec):
    others = [
        "s/math.scss",
        "s/a.scss",
        "pkg/a.scss",
        "carbon/react.scss",
        "abs/a.scss",
        "s/twice.scss",
        "s/_twice.scss",
        "other/_far.scss",
        "other/only/_here.scss",
        "one/dup/_grid.scss",
        "two/dup/grid.scss",
    ]
    assert _edges("s/main.scss", [spec], others) == set()


def test_partial_lookup_is_sass_only():
    assert _edges("s/main.css", ["mixins"], ["s/_mixins.scss"]) == set()
    assert _edges("s/_main.sass", ["mixins"], ["s/_mixins.scss"]) == {"s/_mixins.scss"}
