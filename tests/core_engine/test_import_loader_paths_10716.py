"""#10716: Tcl `source [file join [file dirname [info script]] x.tcl]` and Lua `loadfile("x.lua")` name one file."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import import_graph_accuracy as iga  # noqa: E402

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_HERE = "[file dirname [info script]]"


def _tokens(lang: str, source: str) -> set[str]:
    lang_def = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(lang_def["rules"]["_dependency_capture"], source, lang_def)


@pytest.mark.parametrize(
    "statement,token",
    [
        (f"source [file join {_HERE} util.tcl]", "__DIR__/util.tcl"),
        (f"source -encoding utf-8 [file join {_HERE} .. lib util.tcl]", "__DIR__/../lib/util.tcl"),
        (f"if {{1}} {{ source [file join {_HERE} lib/util.tcl] }}", "__DIR__/lib/util.tcl"),
        ("source [file join [file dirname [file normalize [info script]]] util.tcl]", "__DIR__/util.tcl"),
        (f'source [file join {_HERE} "util.tcl"]', "__DIR__/util.tcl"),
    ],
)
def test_tcl_join_onto_script_dir_is_one_token(statement: str, token: str) -> None:
    assert _tokens("tcl", statement + "\n") == {token}


@pytest.mark.parametrize(
    "statement",
    [
        f"source [file join {_HERE} $name]",
        f"source [file join {_HERE} lib $name.tcl]",
        "source [file join $testdir util.tcl]",
        f"source [file join [file dirname {_HERE}] util.tcl]",
        f"set path [file join {_HERE} util.tcl]",
    ],
)
def test_tcl_unknown_path_names_nothing(statement: str) -> None:
    assert _tokens("tcl", statement + "\n") == set()


def test_tcl_token_resolves_from_the_importers_directory_only() -> None:
    mapper = NetworkRiskSensor()
    paths = ("test/main.tcl", "lib/util.tcl", "test/util.tcl")
    resolution_map = mapper._build_resolution_map([{"path": p, "lang_id": "tcl"} for p in paths])

    def resolve(token: str):
        return mapper._resolve_target(token, resolution_map, "test/main.tcl", src_lang="tcl")

    assert resolve("__DIR__/../lib/util.tcl") == "lib/util.tcl"
    assert resolve("__DIR__/util.tcl") == "test/util.tcl"
    assert resolve("__DIR__/missing/util.tcl") is None


@pytest.mark.parametrize(
    "statement",
    [
        'local f = loadfile("util/helper.lua")',
        "local f = loadfile 'util/helper.lua'",
        'local f = _G.loadfile("util/helper.lua", "t", env)',
        'local ok, f = pcall(loadfile, "util/helper.lua")',
    ],
)
def test_lua_loadfile_of_a_literal(statement: str) -> None:
    assert _tokens("lua", statement + "\n") == {"util/helper.lua"}


@pytest.mark.parametrize(
    "statement",
    [
        "local f = loadfile(path)",
        'local f = loadfile("util/" .. name)',
        'local f = loader.loadfile("util/helper.lua")',
        'local f = testloadfile("return 1")',
        'T.testC("loadfile 2; return *", ".")',
    ],
)
def test_lua_loadfile_of_an_unknown_path_names_nothing(statement: str) -> None:
    assert _tokens("lua", statement + "\n") == set()


def test_lua_loadfile_counts_as_an_import() -> None:
    rule = LANGUAGE_DEFINITIONS["lua"]["rules"]["import"]
    assert rule.search('loadfile("util/helper.lua")')
    assert not rule.search("loadfile(path)")


def test_accuracy_truth_reads_the_script_directory(tmp_path):
    for name in ("m.tcl", "misc.tcl"):
        (tmp_path / name).write_text("")
    group = iga.Group({"m.tcl", "misc.tcl"}, tmp_path)
    for directory in ("[info script]", "[file normalize [info script]]"):
        for word in ("misc.tcl", '"misc.tcl"'):
            src = f"source [file join [file dirname {directory}] {word}]\n".encode()
            assert iga.tcl_imports(src, "m.tcl", group) == [{"misc.tcl"}]
