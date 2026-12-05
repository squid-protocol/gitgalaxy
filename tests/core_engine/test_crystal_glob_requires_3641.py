"""#10123 (import contract C9): a Crystal glob `require` is an edge to each file it names.

The engine captured `"./d/*"` and looked for a file with that name, so no edge was drawn.
"""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

CRYSTAL = LANGUAGE_DEFINITIONS["crystal"]

TREE = (
    "src/app.cr",
    "src/app/a.cr",
    "src/app/b.cr",
    "src/app/sub/c.cr",
    "src/app/sub/deeper/d.cr",
    "src/app/notes.txt",
    "src/app/native.c",
    "src/apple/e.cr",
    "spec/spec_helper.cr",
    "compiler/crystal/syntax.cr",
    "src/syntax.cr",
)
DIRECT = {"src/app/a.cr", "src/app/b.cr"}
WHOLE = DIRECT | {"src/app/sub/c.cr", "src/app/sub/deeper/d.cr"}


def _files(tokens, importer, lang="crystal"):
    paths = dict.fromkeys((importer, *TREE))
    return [{"path": p, "lang_id": lang, "raw_imports": tokens if p == importer else []} for p in paths]


def _edges(tokens, importer="src/app.cr", lang="crystal"):
    edges = NetworkRiskSensor()._resolve_edges(_files(tokens, importer, lang))
    return {dst: edge["import_statements"] for (src, dst), edge in edges.items() if src == importer}


@pytest.mark.parametrize(
    "token, importer, targets",
    [
        ("./app/*", "src/app.cr", DIRECT),
        ("./app/**", "src/app.cr", WHOLE),
        ("../src/app/*", "spec/spec_helper.cr", DIRECT),
        ("../src/app/**", "spec/spec_helper.cr", WHOLE),
        ("./*", "src/app/a.cr", {"src/app/b.cr"}),
        ("./**", "src/app/a.cr", WHOLE - {"src/app/a.cr"}),
        ("../*", "src/app/sub/c.cr", DIRECT),
    ],
)
def test_a_glob_draws_one_edge_per_file_it_names(token, importer, targets):
    assert _edges([token], importer) == dict.fromkeys(targets, 1)


@pytest.mark.parametrize(
    "token",
    [
        "./empty/*",
        "./missing/**",
        "../../outside/*",
        # a search-path glob (stdlib, a shard) never falls back to a name search
        "compiler/crystal/syntax/*",
        "syntax/*",
        "app/**",
        "*",
    ],
)
def test_a_glob_that_names_no_scanned_file_draws_nothing(token):
    assert _edges([token]) == {}


def test_a_file_both_globbed_and_required_is_one_edge_with_two_statements():
    assert _edges(["./app/*", "./app/a"]) == {"src/app/a.cr": 2, "src/app/b.cr": 1}


def test_other_languages_do_not_expand_globs():
    assert _edges(["./app/*"], lang="ruby") == {}


def test_coverage_mapping_expands_the_glob():
    files = _files(["../src/app/*"], "spec/test_app.cr")
    files[0]["functions"] = [{"calls_out_to": ["run"]}]
    assert set(NetworkRiskSensor().extract_test_coverage_mapping(files)) == DIRECT


def test_the_capture_keeps_the_glob_and_skips_a_commented_require():
    src = 'require "./app/*"\nrequire "./app/**"\n# require "./apple/*"\n'
    assert extract_raw_imports(CRYSTAL["rules"]["_dependency_capture"], src, CRYSTAL) == {"./app/*", "./app/**"}
