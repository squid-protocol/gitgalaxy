"""#10126: an F# `open` names a declared module, never a file.

`open System.Text.Json` drew an edge to a repo `Json.fs`, and a module declared in a
differently named file was not found. Sources here are this test's own.
"""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def edges(sources: dict, importer: str = "src/App.fs") -> set:
    """The files `importer` links to, with tokens captured by the language's own rule."""
    capture = LANGUAGE_DEFINITIONS["fsharp"]["rules"]["_dependency_capture"]
    files = []
    for path, text in sources.items():
        lang = "csharp" if path.endswith(".cs") else "fsharp"
        tokens = sorted({m.group(1) for m in capture.finditer(text)}) if lang == "fsharp" else []
        files.append({"path": path, "lang_id": lang, "raw_imports": tokens, "content": text})
    sensor = NetworkRiskSensor()
    resolution_map = sensor._build_resolution_map(files)
    out = set()
    for f in files:
        if f["path"] != importer:
            continue
        for token in f["raw_imports"]:
            hit = sensor._resolve_target(token, resolution_map, importer, src_lang="fsharp")
            if hit:
                out.add(hit)
    return out


@pytest.mark.parametrize(
    "statement",
    [
        "open System.Text.Json",
        "open Newtonsoft.Json",
        "open global.System.Text.Json",
        "open Json",
        "open type System.Text.Json",
    ],
)
def test_external_name_never_matches_a_file_by_its_last_segment(statement):
    sources = {"src/App.fs": f"module App\n{statement}\n", "src/Json.fs": "module Shop.Serialiser\nlet a = 1\n"}
    assert edges(sources) == set()


def test_namespace_open_draws_no_edge_to_a_like_named_file():
    sources = {
        "src/App.fs": "module App\nopen Shop.Billing\n",
        "src/Billing.fs": "namespace Shop.Billing\n\ntype Invoice = { Id: int }\n",
        "src/Tax.fs": "namespace Shop.Billing\n\nmodule Tax =\n    let rate = 2\n",
    }
    assert edges(sources) == set()


@pytest.mark.parametrize(
    "statement, declaration",
    [
        ("open Shop.Money", "module Shop.Money\nlet a = 1\n"),
        ("open Shop.Money", "namespace Shop\n\nmodule Money =\n    let a = 1\n"),
        ("open Shop.Money", "namespace Shop\n\n[<AutoOpen>]\nmodule internal Money =\n    let a = 1\n"),
        ("open Shop.Money", "module rec Shop.Money\nlet a = 1\n"),
        ("open Shop.Money.Rounding", "module Shop.Money\n\nmodule Rounding =\n    let up = 1\n"),
        (
            "open Shop.Money.Rounding",
            "namespace Shop\nmodule Money =\n    [<AutoOpen>] module Rounding = begin\n    end\n",
        ),
        ("open global.Shop.Money", "module Shop.Money\n"),
        ("open Shop.Money.Odd", "module Shop.``Money``.Odd\n"),
        ("open type Shop.Money.Coin", "namespace Shop.Money\n\ntype Coin() =\n    static member One = 1\n"),
        ("open type Shop.Money.Note", "namespace Shop.Money\ntype Coin = A\nand Note = B\n"),
    ],
)
def test_a_module_is_found_in_a_differently_named_file(statement, declaration):
    sources = {"src/App.fs": f"module App\n{statement}\n", "src/Helpers.fs": declaration}
    assert edges(sources) == {"src/Helpers.fs"}


@pytest.mark.parametrize(
    "importer",
    [
        "namespace Shop\nmodule App =\n    open Money\n",
        "module Shop.Web.App\nopen Money\n",
        "module App\nopen Shop\nopen Money\n",
    ],
)
def test_a_name_relative_to_the_enclosing_or_an_earlier_open(importer):
    sources = {"src/App.fs": importer, "src/Helpers.fs": "module Shop.Money\nlet a = 1\n"}
    assert edges(sources) == {"src/Helpers.fs"}


@pytest.mark.parametrize(
    "importer",
    [
        "module App\nopen global.Money\n",
        "module App\nopen Money\nopen Shop\n",  # a later open does not reach back
        "module App\nmodule Inner =\n    open Shop\nopen Money\n",  # nor does an inner scope's
        "namespace Shop\nmodule A =\n    let a = 1\nnamespace Other\nmodule App =\n    open Money\n",
    ],
)
def test_a_name_out_of_scope_draws_no_edge(importer):
    sources = {"src/App.fs": importer, "src/Helpers.fs": "module Shop.Money\nlet a = 1\n"}
    assert edges(sources) == set()


@pytest.mark.parametrize(
    "importer",
    [
        "module App\n(*\nopen Shop.Money\n*)\n",
        "module App\n(* outer (* inner *)\nopen Shop.Money\n*)\n",
        'module App\nlet doc = """\nopen Shop.Money\n"""\n',
        'module App\nlet doc = @"\nopen Shop.Money\n"\n',
    ],
)
def test_an_open_inside_a_comment_or_string_draws_no_edge(importer):
    sources = {"src/App.fs": importer, "src/Helpers.fs": "module Shop.Money\nlet a = 1\n"}
    assert edges(sources) == set()


@pytest.mark.parametrize(
    "declaration",
    [
        "namespace X\n// module Money =\nlet a = 1\n",
        "(*\nmodule Shop.Money\n*)\n",
        "namespace Shop\nmodule Money = Other.Money\n",  # an abbreviation declares nothing
    ],
)
def test_text_that_declares_no_module_is_not_one(declaration):
    sources = {"src/App.fs": "module App\nopen Shop.Money\n", "src/Money.fs": declaration}
    assert edges(sources) == set()


def test_a_signature_and_its_implementation_are_one_target():
    sources = {
        "src/App.fs": "module App\nopen Shop.Money\n",
        "src/Money.fsi": "module Shop.Money\nval a: int\n",
        "src/Money.fs": "module Shop.Money\nlet a = 1\n",
    }
    assert edges(sources) == {"src/Money.fs"}


def test_a_name_declared_by_two_files_draws_no_edge():
    sources = {
        "src/App.fs": "module App\nopen Shop.Money\n",
        "one/Money.fs": "module Shop.Money\n",
        "two/Money.fs": "module Shop.Money\n",
    }
    assert edges(sources) == set()


def test_a_test_copy_does_not_shadow_the_source_for_a_source_importer():
    sources = {
        "src/App.fs": "module App\nopen Shop.Money\n",
        "src/Money.fs": "module Shop.Money\n",
        "tests/Money.fs": "module Shop.Money\n",
    }
    assert edges(sources) == {"src/Money.fs"}


def test_a_module_the_importer_declares_itself_draws_no_edge():
    sources = {
        "src/App.fs": "module App\nmodule Views =\n    let a = 1\nopen Views\n",
        "other/App.fs": "module App\nmodule Views =\n    let a = 1\n",
    }
    assert edges(sources) == set()


def test_no_edge_into_another_language_and_none_without_source():
    sources = {"src/App.fs": "module App\nopen Shop.Money\n", "src/Money.cs": "namespace Shop;\nclass Money {}\n"}
    assert edges(sources) == set()
    files = [
        {"path": "src/App.fs", "lang_id": "fsharp", "raw_imports": ["Money"]},
        {"path": "src/Money.fs", "lang_id": "fsharp", "raw_imports": []},
    ]
    sensor = NetworkRiskSensor()
    resolution_map = sensor._build_resolution_map(files)
    assert sensor._resolve_target("Money", resolution_map, "src/App.fs", src_lang="fsharp") is None
