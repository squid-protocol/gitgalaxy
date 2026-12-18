"""#9631, #11192: a case that borrows from another corpus (evidence policy section 11, register X81), and what its
LINKed programs need: a load module name that is not its PROGRAM-ID, a record the engine's scan of the estate cannot lay
out, and a translation against the project of the corpus they come from."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests" / "tools"))
import det_port  # noqa: E402  (bare import: tests/ has no __init__.py)
import det_survey  # noqa: E402
import equivalence_cics  # noqa: E402
import evidence_report as er  # noqa: E402
import fact_crosscheck  # noqa: E402
import ladder_exclusions as lx  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det.engine_layout import EngineLayouts, LayoutDisagrees  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.layout import Item  # noqa: E402

# the owner's rulings: a new borrow needs one, and a line here
RULED = {"health-hcp1bu01": ["../cics-genapp/base/src"], "health-hcprestw": ["../cics-genapp/base/src"]}
_CHAIN = [f"../cics-genapp/base/src/{name}.cbl" for name in ("lgucdb01", "lgucvs01", "lgstsq")]
RULED_SOURCES = {"health-hcp1bu01": _CHAIN, "health-hcprestw": _CHAIN}
# a Db2 DDL / seed member borrowed from another corpus (#11318, owner ruling 2026-12-16 #11192, register X81)
RULED_DB2 = {"health-hcp1bu01": ["../cics-genapp/base/cntl/db2cre.jcl"]}
# the same for the ladder's translation survey (#11170)
RULED_SURVEY = {("example-health-apis", "hcp1bu01.cbl"): ("../cics-genapp/base/src",)}


def _outside(path: str) -> bool:
    return ".." in Path(path).parts or Path(path).is_absolute()


def test_only_the_ruled_cases_borrow_program_source():
    borrows = {}
    for path in sorted((REPO / "tests" / "equivalence").glob("*/case.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        sources = [e.get("program_source", "") for e in (case, *case.get("programs", []))]
        out = [s for s in (*sources, *case.get("subprograms", [])) if _outside(s)]
        if out:
            borrows[path.parent.name] = out
    assert borrows == RULED_SOURCES


@pytest.mark.parametrize(
    "path, other",
    [
        ("../other/base/src/p.cbl", ("other", "base/src/p.cbl")),
        ("../other/lib", ("other", "lib")),
        ("src/p.cbl", None),
        ("@case/p.cbl", None),
        ("../p.cbl", None),
        ("", None),
    ],
)
def test_only_a_sibling_corpus_path_is_borrowed(tmp_path, path, other):
    got = det_port.borrowed(tmp_path / "estate", path)
    assert got == (None if other is None else (tmp_path / other[0], other[1]))


@pytest.mark.parametrize(
    "extra",
    [
        {"programs": [{"program": "A", "program_source": "../b/a.cbl"}]},
        {"subprograms": ["../b/a.cbl", "src/b.cbl"]},  # a subprogram is named by its path alone
    ],
)
def test_every_borrowed_corpus_of_a_case_is_named_once(extra):
    case = {
        "program": "MAIN",
        "program_source": "src/main.cbl",
        "copy_dirs": ["src", "../a/copy", "../b/copy"],
        "db2": {"include_dirs": ["../c/include"]},
    }
    assert det_port.borrowed_corpora({**case, **extra}) == ["a", "b", "c"]
    assert det_port.borrowed_corpora({"program": "MAIN", "program_source": "src/main.cbl", "copy_dirs": ["src"]}) == []


def _java(root: Path, rel: str, text: str) -> Path:
    path = root / "src/main/java" / det_port.PKG_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_borrowed_programs_classes_come_with_what_they_name_in_turn(tmp_path):
    owner, home, port = tmp_path / "owner", tmp_path / "home", tmp_path / "port"
    _java(owner, "repository/ARepo.java", "class ARepo { AnEntity find(); }")
    _java(owner, "entity/AnEntity.java", "class AnEntity { AShared key; }")
    _java(owner, "dto/AShared.java", "class AShared {}")
    _java(owner, "entity/Unused.java", "class Unused {}")
    _java(home, "dto/AShared.java", "class AShared {}")  # the home project's own, identical
    det_port._lend_classes(home, owner, ["ARepo repo;"], port)
    lent = sorted(p.relative_to(port).as_posix() for p in port.rglob("*.java"))
    assert lent == ["entity/AnEntity.java", "repository/ARepo.java"]


def test_a_borrowed_class_that_differs_from_the_homes_is_refused_not_overwritten(tmp_path):
    owner, home, port = tmp_path / "owner", tmp_path / "home", tmp_path / "port"
    _java(owner, "entity/AnEntity.java", "class AnEntity { int a; }")
    mine = _java(home, "entity/AnEntity.java", "class AnEntity { int b; }")
    with pytest.raises(ValueError, match="AnEntity"):
        det_port._lend_classes(home, owner, ["AnEntity e;"], port)
    assert mine.read_text(encoding="utf-8") == "class AnEntity { int b; }" and not list(port.rglob("*.java"))


def test_a_borrowed_program_is_no_file_of_the_borrowing_estate_in_the_fact_crosscheck():
    """The engine never scans it there, so comparing the two would report a file that is not in the master DB."""
    sources = fact_crosscheck.case_programs()["example-health-apis"]
    assert sources and not [s for s in sources if _outside(s)]


def test_only_the_ruled_cases_borrow_and_the_borrowed_library_is_searched_last():
    borrows = {}
    for path in sorted((REPO / "tests" / "equivalence").glob("*/case.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        for dirs in (case.get("copy_dirs", []), (case.get("db2") or {}).get("include_dirs", [])):
            out = [d for d in dirs if _outside(d)]
            if out:
                assert dirs[-len(out) :] == out, f"{path.parent.name}: the estate's own members must win"
                borrows.setdefault(path.parent.name, []).extend(out)
    assert borrows == RULED


def test_only_the_ruled_programs_borrow_in_the_survey_and_are_no_longer_excluded():
    assert det_survey.BORROWED_COPY_DIRS == RULED_SURVEY
    assert lx.lookup("example-health-apis", "x/HCP1BU01.cbl") is None


@pytest.mark.parametrize(
    "estate, name, borrows",
    [
        ("example-health-apis", "HCP1BU01.cbl", True),
        ("example-health-apis", "HCPRESTW.cbl", False),
        ("another-estate", "HCP1BU01.cbl", False),
    ],
)
def test_the_survey_searches_a_borrowed_library_last_and_resolved(tmp_path, monkeypatch, estate, name, borrows):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    seen: list[list[Path]] = []

    def translate(program, dirs, *args, **kwargs):
        seen.append(dirs)
        raise ValueError("stop here: only the search order is under test")

    monkeypatch.setattr(P, "translate", translate)
    corpus = tmp_path / estate
    src, lib = corpus / "src", corpus / "copylib"
    det_survey.survey_program(
        src / name, corpus, tmp_path / "project", [lib, src], tmp_path / "work", layouts=None,
        estate_files={}, source_text="",
    )  # fmt: skip
    borrowed = [tmp_path.resolve() / "cics-genapp" / "base" / "src"] if borrows else []
    assert seen == [[src, lib, *borrowed]]


@pytest.mark.parametrize("clause", ["PROGRAM-ID. LGUCUS01.", "PROGRAM-ID LGUCUS01.", "PROGRAM-ID. 'LGUCUS01'."])
def test_a_linked_program_is_compiled_under_its_load_module_name(clause):
    source = f"000001 IDENTIFICATION DIVISION.\n000002 {clause}\n000003     MOVE 'LGUCUS01' TO X.\n"
    got = equivalence_cics.as_load_module(source, "HCP1BU01")
    assert got == source.replace(clause, clause.replace("LGUCUS01", "HCP1BU01"))


def _layouts(root: Path) -> EngineLayouts:
    """An engine that knows the record but could not expand `COPY BORROWED` in it."""
    records = SimpleNamespace(layout=lambda *_: {"bytes": None, "unexpanded": ["BORROWED"], "fields": []})
    return EngineLayouts(records, root)


def _record(member: Path, root: Path) -> tuple[list[Item], list]:
    lines = [SimpleNamespace(file=str(root / "P.cbl"), line=1), SimpleNamespace(file=str(member), line=1)]
    child = Item(5, "A", "LINKAGE", pic="X", line=2)
    return [Item(1, "DFHCOMMAREA", "LINKAGE", line=1, children=[child])], lines


def test_a_member_from_outside_the_estate_leaves_the_record_to_the_translator(tmp_path):
    root = tmp_path / "estate"
    records, lines = _record(tmp_path / "other" / "borrowed.cpy", root)
    layouts = _layouts(root)
    assert layouts.apply(records, lines) == records
    assert layouts.own == ["DFHCOMMAREA"] and not layouts.consumed


@pytest.mark.parametrize("member", ["estate/borrowed.cpy", "other/another.cpy"])
def test_an_estate_member_or_a_different_name_is_still_refused(tmp_path, member):
    root = tmp_path / "estate"
    records, lines = _record(tmp_path / member, root)
    with pytest.raises(LayoutDisagrees, match="unexpanded: BORROWED"):
        _layouts(root).apply(records, lines)


def test_only_hcmrestw_is_held_below_l4_whatever_its_own_coverage_reaches(monkeypatch):
    """Policy section 4: the report says L3 even when every bar of its own is met; no other program is held."""
    estate = "example-health-apis"
    monkeypatch.setattr(er, "level_of", lambda p, bars: ("L4", []))
    monkeypatch.setattr(
        er.pb, "equivalence_runs", dict
    )  # no level is computed from them here, and reading them is slow
    monkeypatch.setattr(er.pb, "ledger_linked", lambda cases: {})
    # the rows under test, built here: the estate's report is generated, git-ignored and absent in test CI
    row = {"statements": 1, "translated": 1, "holes": []}
    measured = {
        "survey": {},
        "programs": [{"program": f"{name}.cbl", "row": row} for name in ("HCPRESTW", "HCMRESTW", "HCTRESTW")],
    }
    built = er.build(measured, estate, {"paragraphs": 100, "branches": 100})
    rows = {Path(p["program"]).stem: p for p in built["programs"]}
    assert rows["HCPRESTW"]["level"] == "L4"
    assert rows["HCMRESTW"]["level"] == "L3" and "HCM1BA01" in rows["HCMRESTW"]["next"][0]
    assert rows["HCTRESTW"]["level"] == "L4"


def test_the_cap_never_raises_a_level():
    assert er.capped("example-health-apis", "x/HCMRESTW.cbl", "L1", ["a case"]) == ("L1", ["a case"])


def test_only_the_ruled_cases_borrow_db2_ddl_and_seed():
    borrows = {}
    for path in sorted((REPO / "tests" / "equivalence").glob("*/case.json")):
        db2 = json.loads(path.read_text(encoding="utf-8")).get("db2") or {}
        out = sorted({p for p in (*db2.get("ddl", []), db2.get("seed", "")) if p and _outside(p)})
        if out:
            borrows[path.parent.name] = out
    assert borrows == RULED_DB2
