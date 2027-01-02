"""#11410 Open World L1-L4 (cap L4): the Alternate Index Archipelago's committed det-sweep ledgers hold L3 (every live
paragraph) and L4 (every net branch outcome: covered, or a reviewed infeasible entry) for every case. AIXAVAR's last arm
(`3000-ODD-READ` 60:true, a record below the FD minimum: IBM answers 04, GnuCOBOL 00) is reached by an injected 04 on the
first READ NEXT, planned on both sides and ASSUMED (IBM text, register F1). The level carries no det mutation ledger
(mainframe-evidence-policy.md rule 2, #11407)."""

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
EQ = REPO / "tests" / "equivalence"
AT_L4 = (
    "est-aixa-aixacic",
    "est-aixa-aixaesd",
    "est-aixa-aixaesu",
    "est-aixa-aixafes",
    "est-aixa-aixaflk",
    "est-aixa-aixafop",
    "est-aixa-aixafrl",
    "est-aixa-aixafsq",
    "est-aixa-aixaks2",
    "est-aixa-aixaks3",
    "est-aixa-aixaksd",
    "est-aixa-aixamod",
    "est-aixa-aixarrd",
    "est-aixa-aixarrs",
    "est-aixa-aixauxf",
    "est-aixa-aixauxr",
    "est-aixa-aixavar",
    "est-aixa-aixavkw",
    "est-aixa-aixavrw",
)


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


def test_aixavar_reaches_its_odd_read_arm_by_a_planned_04():
    case = json.loads((EQ / "est-aixa-aixavar" / "case.json").read_text(encoding="utf-8"))
    plans = [f["plan"] for f in case["faults"]]
    assert [{"dd": "NOTKSD", "op": "READ", "nth": 1, "status": "04"}] in plans


def test_the_archipelago_cases_carry_no_det_mutation_ledger():
    mutation = EQ / "det_mutation_survivors"
    stray = sorted(p.name for p in mutation.glob("*aixa*")) if mutation.is_dir() else []
    assert stray == []


def test_every_archipelago_case_is_pinned():
    cases = {p.name for p in EQ.glob("est-aixa-*") if p.is_dir()}
    assert cases == set(AT_L4)
