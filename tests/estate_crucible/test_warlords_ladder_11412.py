"""#11412 Open World L1-L4 (cap L4): every Warlords of the Message Seas (MQSA) equivalence case holds L3 and L4 in the det
sweep's committed ledger, net of its stated infeasible outcomes, and the level carries no det mutation ledger
(mainframe-evidence-policy.md rule 2, #11407). The cases are globbed, so a new MQSA case is held to the same bar."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "tests" / "tools"))
import infeasible_outcomes  # noqa: E402

EQUIVALENCE = REPO / "tests" / "equivalence"
CASES = sorted(p.parent.name for p in EQUIVALENCE.glob("est-mqsa-*/case.json"))


@pytest.mark.parametrize("case", CASES)
def test_the_warlords_case_holds_l3_and_l4_in_the_det_sweep_ledger(case):
    ledger = json.loads((EQUIVALENCE / "det_sweep_coverage" / f"{case}.json").read_text(encoding="utf-8"))
    paragraphs, branches = ledger["paragraphs"], ledger["branches"]
    counts = (paragraphs["covered"], paragraphs["live"], branches["covered"], branches["total"])
    net, _netted, _reached = infeasible_outcomes.adjust(case, counts, None)
    covered_paragraphs, live_paragraphs, covered_branches, total_branches = net
    assert paragraphs["live"] > 0 and covered_paragraphs >= live_paragraphs, (case, paragraphs)
    assert covered_branches >= total_branches, (case, branches)


def test_the_warlords_cases_carry_no_det_mutation_ledger():
    assert CASES
    stray = sorted(p.name for p in (EQUIVALENCE / "det_mutation_survivors").glob("est-mqsa-*"))
    assert stray == []
