"""#10715: Haskell `{-# SOURCE #-}` and literate imports, and Lua directory init modules."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports, unlit_haskell
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_HS = LANGUAGE_DEFINITIONS["haskell"]


def _hs_imports(source: str) -> set[str]:
    return extract_raw_imports(_HS["rules"]["_dependency_capture"], source, _HS)


@pytest.mark.parametrize(
    "line",
    [
        "import {-# SOURCE #-} A.B",
        "import {-# SOURCE #-} qualified A.B as C",
        "import {-#SOURCE#-} A.B (thing)",
        "import A.B",
    ],
)
def test_the_source_pragma_is_not_the_module(line):
    assert _hs_imports(line + "\n") == {"A.B"}


def test_bird_tracks_keep_code_and_blank_prose():
    source = "import Prose names no module.\n\n> module App where\n> import Util\n"
    assert unlit_haskell(source).count("\n") == source.count("\n")
    assert _hs_imports(unlit_haskell(source)) == {"Util"}


def test_latex_blocks_keep_code_and_blank_prose():
    source = "import Prose\n\\begin{code}\nimport Util\n\\end{code}\nimport More\n"
    assert _hs_imports(unlit_haskell(source)) == {"Util"}


def test_a_file_with_neither_marker_is_unchanged():
    source = "import Util\n"
    assert unlit_haskell(source) == source


def _lua_edges(token: str, *paths: str) -> list[str]:
    files = [{"path": "main.lua", "name": "main.lua", "lang_id": "lua", "raw_imports": [token]}]
    files += [{"path": p, "name": p.rsplit("/", 1)[-1], "lang_id": "lua", "raw_imports": []} for p in paths]
    edges = NetworkRiskSensor().resolve_import_edges(files)
    return [target for source, target in edges if source == "main.lua"]


@pytest.mark.parametrize(
    ("token", "paths", "want"),
    [
        ("pkg", ("pkg/init.lua",), ["pkg/init.lua"]),
        ("a.pkg", ("src/a/pkg/init.luau",), ["src/a/pkg/init.luau"]),
        ("pkg", ("pkg.lua", "pkg/init.lua"), ["pkg.lua"]),
        ("pkg.lua", ("pkg/lua/init.lua",), []),
        ("./pkg", ("pkg/init.lua",), []),
        ("other", ("pkg/init.lua",), []),
    ],
)
def test_a_module_may_be_a_directory_init_file(token, paths, want):
    assert _lua_edges(token, *paths) == want


def test_a_module_file_the_scan_left_out_still_shadows_the_init_file():
    files = [
        {"path": "main.lua", "name": "main.lua", "lang_id": "lua", "raw_imports": ["pkg"]},
        {"path": "pkg/init.lua", "name": "init.lua", "lang_id": "lua", "raw_imports": []},
    ]
    assert NetworkRiskSensor().resolve_import_edges(files, unscanned=["pkg.lua"]) == {}
