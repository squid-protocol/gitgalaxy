"""#11411 Open World L1-L4 (cap L4): the Hierarchy Keep's HKEPFIND and HKEPWALK cases hold L3 and L4 in the det sweep's committed
ledger, and the level carries no det mutation ledger (mainframe-evidence-policy.md rule 2, #11407)."""

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
LADDER_CASES = ("est-hkep-hkepfind", "est-hkep-hkepwalk", "est-hkep-hkepadd", "est-hkep-hkepupd")


def test_the_hierarchy_keep_cases_hold_l3_and_l4_in_the_det_sweep_ledger():
    for case in LADDER_CASES:
        ledger = json.loads(
            (REPO / "tests" / "equivalence" / "det_sweep_coverage" / f"{case}.json").read_text(encoding="utf-8")
        )
        paragraphs, branches = ledger["paragraphs"], ledger["branches"]
        assert paragraphs["live"] > 0 and paragraphs["covered"] == paragraphs["live"], (case, paragraphs)
        assert branches["total"] > 0 and branches["covered"] == branches["total"], (case, branches)


def test_the_hierarchy_keep_cases_carry_no_det_mutation_ledger():
    mutation = REPO / "tests" / "equivalence" / "det_mutation_survivors"
    stray = sorted(p.name for p in mutation.glob("*hkep*")) if mutation.is_dir() else []
    assert stray == []
