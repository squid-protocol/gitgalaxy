"""#9631, #11192: a case that borrows from another corpus (evidence policy section 11, register X81 and X85), and what
its LINKed programs need: a load module name that is not its PROGRAM-ID, a record the engine's scan of the estate cannot
lay out, and a service stub the forge never made."""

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
import equivalence_cics  # noqa: E402
import evidence_report as er  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det.engine_layout import EngineLayouts, LayoutDisagrees  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.layout import Item  # noqa: E402

# the owner's rulings: a new borrow needs one, and a line here
RULED = {"health-hcprestw": ["../cics-genapp/base/src"]}
RULED_SOURCES = {
    "health-hcprestw": [f"../cics-genapp/base/src/{name}.cbl" for name in ("lgucdb01", "lgucvs01", "lgstsq")]
}


def _outside(path: str) -> bool:
    return ".." in Path(path).parts or Path(path).is_absolute()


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


def test_only_the_ruled_cases_borrow_program_source():
    borrows = {}
    for path in sorted((REPO / "tests" / "equivalence").glob("*/case.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        entries = [case, *case.get("programs", []), *case.get("subprograms", [])]
        out = [e["program_source"] for e in entries if isinstance(e, dict) and _outside(e.get("program_source", ""))]
        if out:
            borrows[path.parent.name] = out
    assert borrows == RULED_SOURCES


def test_a_link_target_the_forge_never_saw_gets_the_translators_own_stub(tmp_path):
    stub = det_port._service_stub(tmp_path, "LGSTSQ", RULED_SOURCES["health-hcprestw"][2])
    assert "class LgstsqService" in stub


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
