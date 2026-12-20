"""#11410 Open World L1-L4 (cap L4): the Alternate Index Archipelago's committed det-sweep ledgers hold L3 (every live
paragraph) and L4 (every net branch outcome: covered, or a reviewed infeasible entry) for every case but AIXAVAR, whose one
open arm (`3000-ODD-READ` 60:true, a record below the FD minimum: IBM answers 04, GnuCOBOL 00, register F1) waits on the
oracle. AIXAFLK joined when its case landed (#11584). The level carries no det mutation ledger
(mainframe-evidence-policy.md rule 2, #11407)."""

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
EQ = REPO / "tests" / "equivalence"
AT_L4 = (
    "est-aixa-aixacic",
    "est-aixa-aixaesd",
    "est-aixa-aixaesu",
    "est-aixa-aixaflk",
    "est-aixa-aixafop",
    "est-aixa-aixaks2",
    "est-aixa-aixaks3",
    "est-aixa-aixaksd",
    "est-aixa-aixamod",
    "est-aixa-aixarrd",
    "est-aixa-aixarrs",
    "est-aixa-aixauxf",
    "est-aixa-aixauxr",
    "est-aixa-aixavkw",
    "est-aixa-aixavrw",
)
HELD = "est-aixa-aixavar"


def _ledger(case):
    return json.loads((EQ / "det_sweep_coverage" / f"{case}.json").read_text(encoding="utf-8"))


def _stated_infeasible(case):
    path = EQ / "infeasible_outcomes" / f"{case}.json"
    if not path.is_file():
        return 0
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    return sum(1 for e in entries if e["kind"] != "PARAGRAPH")


def test_the_archipelago_cases_hold_l3_and_l4_in_the_det_sweep_ledger():
    for case in AT_L4:
        ledger = _ledger(case)
        paragraphs, branches = ledger["paragraphs"], ledger["branches"]
        assert paragraphs["live"] > 0 and paragraphs["covered"] == paragraphs["live"], (case, paragraphs)
        assert branches["covered"] + _stated_infeasible(case) == branches["total"], (case, branches)


def test_aixavar_holds_l3_and_one_open_arm_for_the_oracle():
    ledger = _ledger(HELD)
    paragraphs, branches = ledger["paragraphs"], ledger["branches"]
    assert paragraphs["covered"] == paragraphs["live"], paragraphs
    assert branches["total"] - branches["covered"] - _stated_infeasible(HELD) == 1, branches


def test_the_archipelago_cases_carry_no_det_mutation_ledger():
    mutation = EQ / "det_mutation_survivors"
    stray = sorted(p.name for p in mutation.glob("*aixa*")) if mutation.is_dir() else []
    assert stray == []


def test_every_archipelago_case_is_pinned():
    cases = {p.name for p in EQ.glob("est-aixa-*") if p.is_dir()}
    assert cases == set(AT_L4) | {HELD}
