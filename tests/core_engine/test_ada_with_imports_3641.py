"""#3641 step 5: an Ada `with` names a compilation unit, not a file (shape family `with-clause`).

The engine read only the first name of a list and resolved it as a file name, so no Ada `with` made an edge.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

ADA = LANGUAGE_DEFINITIONS["ada"]


def _tokens(src):
    return extract_raw_imports(ADA["rules"]["_dependency_capture"], src, ADA)


@pytest.mark.parametrize(
    "src, names",
    [
        ("with Buttons;", {"Buttons"}),
        ("with A, B.C, D;", {"A", "B.C", "D"}),
        ("with A,\n     B,\n     C;\n", {"A", "B", "C"}),
        ("limited with A.B;", {"A.B"}),
        ("private with A;", {"A"}),
        ("limited private with A;", {"A"}),
        ("with A; with B;\n", {"A", "B"}),
        ("with A; use A; with B; use B;", {"A", "B"}),
        ("WITH Mixed_Case;", {"Mixed_Case"}),
    ],
)
def test_every_context_clause_form_is_captured(src, names):
    assert _tokens(src) == names


@pytest.mark.parametrize(
    "src",
    [
        "use Ada.Text_IO;",
        "   with Pre => X > 0;",
        "   with Inline;",
        "type T is new Base with record\n",
        "type T is new Base with private;",
        "type T is new Base with null record;",
        "generic\n   with procedure Put (X : Integer);\n   with package P is new G (<>);\n",
        '   Put ("; with Decoy;");\n',
        '   C : Character := \'"\'; S : String := "; with Decoy;";\n',
    ],
)
def test_other_uses_of_with_capture_nothing(src):
    assert _tokens(src) == set()


def test_declaration_capture_reads_library_unit_names():
    src = (
        "package Pkg.Child is\n   procedure Nested;\nend Pkg.Child;\n"
        "private package Hidden is\nend Hidden;\npackage body Impl is\n"
        "procedure Main is\nfunction F return Integer;\n"
    )
    found = [m.group(1) for m in ADA["rules"]["_declaration_capture"].finditer(src)]
    assert found == ["Pkg.Child", "Hidden", "Impl", "Main", "F"]


def _edges(token, decls, importer="app/main.adb", lang="ada"):
    """`decls` maps path -> declared names, as the detector records them."""
    files = [{"path": importer, "lang_id": lang, "raw_imports": [token]}]
    files += [{"path": p, "lang_id": lang, "raw_imports": [], "declared_names": n} for p, n in decls.items()]
    return {dst for (src, dst) in NetworkRiskSensor()._resolve_edges(files) if src == importer}


@pytest.mark.parametrize("token", ["Pkg.Child", "pkg.child", "PKG.CHILD"])
def test_unit_name_finds_its_file_in_any_case(token):
    assert _edges(token, {"src/pkg-child.ads": ["Pkg.Child"]}) == {"src/pkg-child.ads"}


def test_spec_beats_body():
    decls = {"src/buttons.ads": ["Buttons"], "src/buttons.adb": ["Buttons"]}
    assert _edges("Buttons", decls) == {"src/buttons.ads"}


def test_a_unit_with_only_a_body_resolves_to_it():
    assert _edges("Tool", {"src/tool.adb": ["Tool"]}) == {"src/tool.adb"}


def test_a_body_does_not_link_itself():
    assert _edges("Main", {}, importer="app/main.adb") == set()


@pytest.mark.parametrize("token", ["Ada.Text_IO", "System", "Interfaces.C"])
def test_an_undeclared_unit_never_falls_back_to_a_file_name(token):
    stem = token.rsplit(".", 1)[-1]
    files = [
        {"path": "app/main.adb", "lang_id": "ada", "raw_imports": [token]},
        {"path": f"lib/{token}.ads", "lang_id": "ada", "raw_imports": []},
        {"path": f"lib/{stem}.ads", "lang_id": "ada", "raw_imports": []},
        {"path": f"lib/{stem}.c", "lang_id": "c", "raw_imports": []},
    ]
    assert NetworkRiskSensor()._resolve_edges(files) == {}


def test_own_directory_picks_one_of_several():
    decls = {"boards/f4/config.ads": ["Config"], "boards/f7/config.ads": ["Config"]}
    assert _edges("Config", decls, importer="boards/f7/main.adb") == {"boards/f7/config.ads"}


def test_parallel_tree_picks_one_of_several():
    decls = {"arch/f4/drivers/config.ads": ["Config"], "arch/f7/drivers/config.ads": ["Config"]}
    assert _edges("Config", decls, importer="examples/f4/main.adb") == {"arch/f4/drivers/config.ads"}


@pytest.mark.parametrize(
    "decls",
    [
        {"arch/f4/config.ads": ["Config"], "arch/f7/config.ads": ["Config"]},
        {"boards/a/config.ads": ["Config"], "other/deep/b/config.ads": ["Config"]},
        {"app/config.ads": ["Config"], "app/config_alt.ads": ["Config"]},
    ],
)
def test_several_declarers_the_path_does_not_pick_draw_no_edge(decls):
    assert _edges("Config", decls) == set()


def test_a_declaration_in_another_language_is_not_a_unit():
    files = [
        {"path": "app/main.adb", "lang_id": "ada", "raw_imports": ["Config"]},
        {"path": "lib/config.f90", "lang_id": "fortran", "raw_imports": [], "declared_names": ["config"]},
    ]
    assert NetworkRiskSensor()._resolve_edges(files) == {}


def test_fortran_bare_use_still_resolves_by_declaration():
    assert _edges("mod_a", {"src/other.f90": ["mod_a"]}, importer="src/main.f90", lang="fortran") == {"src/other.f90"}


@pytest.mark.parametrize("src", ["with " + "A, " * 40000, "with A" + " \n" * 40000, "; " * 40000 + "with"])
def test_capture_stays_fast_on_adversarial_input(src):
    assert_cpu_below(lambda: _tokens(src), 2.0)
