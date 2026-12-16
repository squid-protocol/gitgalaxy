"""#9631: a case that borrows a copybook from another corpus (evidence policy section 11, register X81), and the two
things its LINKed program needs: a load module name that is not its PROGRAM-ID, and a record the engine's scan of the
estate cannot lay out."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests" / "tools"))
import det_survey  # noqa: E402  (bare import: tests/ has no __init__.py)
import equivalence_cics  # noqa: E402
import evidence_report as er  # noqa: E402
import ladder_exclusions as lx  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det.engine_layout import EngineLayouts, LayoutDisagrees  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.layout import Item  # noqa: E402

# the owner's rulings: a new borrow needs one, and a line here
RULED = {"health-hcprestw": ["../cics-genapp/base/src"]}
# the same for the ladder's translation survey (#11170)
RULED_SURVEY = {("example-health-apis", "hcp1bu01.cbl"): ("../cics-genapp/base/src",)}


def test_only_the_ruled_cases_borrow_and_the_borrowed_library_is_searched_last():
    borrows = {}
    for path in sorted((REPO / "tests" / "equivalence").glob("*/case.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        for dirs in (case.get("copy_dirs", []), (case.get("db2") or {}).get("include_dirs", [])):
            out = [d for d in dirs if ".." in Path(d).parts or Path(d).is_absolute()]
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


def test_hcprestw_and_hcmrestw_are_held_below_l4_whatever_their_own_coverage_reaches(monkeypatch):
    """Policy sections 11 and 4: the report says L3 even when every bar of its own is met; no other program is held."""
    estate = "example-health-apis"
    monkeypatch.setattr(er, "level_of", lambda p, bars: ("L4", []))
    monkeypatch.setattr(
        er.pb, "equivalence_runs", dict
    )  # no level is computed from them here, and reading them is slow
    monkeypatch.setattr(er.pb, "ledger_linked", lambda cases: {})
    # the two rows under test, built here: the estate's report is generated, git-ignored and absent in test CI
    row = {"statements": 1, "translated": 1, "holes": []}
    measured = {
        "survey": {},
        "programs": [{"program": f"{name}.cbl", "row": row} for name in ("HCPRESTW", "HCMRESTW", "HCTRESTW")],
    }
    built = er.build(measured, estate, {"paragraphs": 100, "branches": 100})
    rows = {Path(p["program"]).stem: p for p in built["programs"]}
    assert rows["HCPRESTW"]["level"] == "L3" and "LGUCDB01" in rows["HCPRESTW"]["next"][0]
    assert rows["HCMRESTW"]["level"] == "L3" and "HCM1BA01" in rows["HCMRESTW"]["next"][0]
    assert rows["HCTRESTW"]["level"] == "L4"


def test_the_cap_never_raises_a_level():
    assert er.capped("example-health-apis", "x/HCPRESTW.cbl", "L1", ["a case"]) == ("L1", ["a case"])
