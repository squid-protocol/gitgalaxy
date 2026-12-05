"""#10126 (Part of #3641): an HTML `<script src>` / `<link href>` is a URL resolved from the page by URL
rules: same-directory names that repeat across the repo are found, and a missing target never borrows a
same-named file elsewhere."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

PAGE = "site/pages/index.html"
FILES = [
    "site/pages/main.js",
    "site/pages/my file.js",
    "site/pages/sub/deep.css",
    "site/pages/manifest.json",
    "site/shared.css",
    "site/assets/app.js",
    "site/public/img/logo.svg",
    "other/main.js",
    "other/only-elsewhere.js",
    "root.css",
    "a/dup/x.css",
    "b/dup/x.css",
]


def _edges(specs: list[str], lang: str = "html", importer: str = PAGE) -> set[str]:
    files = [{"path": importer, "name": importer.rsplit("/", 1)[-1], "lang_id": lang, "raw_imports": specs}]
    files += [
        {
            "path": p,
            "name": p.rsplit("/", 1)[-1],
            "lang_id": "json" if p.endswith(".json") else "javascript",
            "raw_imports": [],
        }
        for p in FILES
    ]
    return {target for _, target in NetworkRiskSensor().resolve_import_edges(files)}


@pytest.mark.parametrize(
    "url, target",
    [
        ("main.js", "site/pages/main.js"),
        ("./main.js", "site/pages/main.js"),
        ("sub/deep.css", "site/pages/sub/deep.css"),
        ("sub\\deep.css", "site/pages/sub/deep.css"),
        ("../shared.css", "site/shared.css"),
        ("main.js?v=3", "site/pages/main.js"),
        ("main.js#top", "site/pages/main.js"),
        ("my%20file.js", "site/pages/my file.js"),
        ("manifest.json?v=2", "site/pages/manifest.json"),
        # root-absolute: the scan root, then the page's nearest ancestor, then one path ending in it
        ("/root.css", "root.css"),
        ("/assets/app.js", "site/assets/app.js"),
        ("~/assets/app.js", "site/assets/app.js"),
        ("/img/logo.svg", "site/public/img/logo.svg"),
    ],
)
def test_url_names_a_file(url, target):
    assert _edges([url]) == {target}


@pytest.mark.parametrize(
    "url",
    [
        "only-elsewhere.js",  # missing beside the page: the other directory's file is not it
        "./only-elsewhere.js",
        "js/main.js",
        "main",  # no extension is guessed
        "/dup/x.css",  # two files end in it
        "../../../main.js",  # leaves the scan root
        "/../root.css",
        "https://cdn.example.com/main.js",
        "//cdn.example.com/main.js",
        "data:text/css,main.js",
        "base /main.js",  # `{{ base }}/main.js` after capture
        "$root/main.js",
        "<%= base %>/main.js",
        "<?php echo $b ?>main.js",
        '% static "main.js" %',
        '@Url.Content("~/assets/app.js")',
        "",
        "#frag",
        "?v=1",
        "sub/",
        ".",
        "..",
        "index.html",  # itself
    ],
)
def test_url_draws_no_edge(url):
    assert _edges([url]) == set()


def test_real_markup_is_captured_and_resolved():
    source = (
        '<link rel="stylesheet" href="../shared.css">\n'
        "<script src='main.js?v=1' defer></script>\n"
        "<script src=/assets/app.js></script>\n"
        '<script src="only-elsewhere.js"></script>\n'
    )
    definition = LANGUAGE_DEFINITIONS["html"]
    tokens = extract_raw_imports(definition["rules"]["_dependency_capture"], source, definition)
    assert _edges(sorted(tokens)) == {"site/shared.css", "site/pages/main.js", "site/assets/app.js"}


def test_other_languages_keep_the_name_search():
    assert _edges(["only-elsewhere.js"], lang="javascript", importer="site/pages/index.js") == set()
    assert _edges(["./main"], lang="javascript", importer="site/pages/index.js") == {"site/pages/main.js"}
    assert _edges(["only-elsewhere.js"], lang="css", importer="site/pages/a.css") == {"other/only-elsewhere.js"}
