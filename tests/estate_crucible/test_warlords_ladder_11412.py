"""#11412 Open World L1-L4 (cap L4): every Warlords of the Message Seas (MQSA) equivalence case holds L3 and L4 in the det
sweep's committed ledger, net of its stated infeasible outcomes, and the level carries no det mutation ledger
(mainframe-evidence-policy.md rule 2, #11407). The cases are globbed, so a new MQSA case is held to the same bar.
A glob cannot miss a case that is not there, so MEMBERS names every MQSA program at the estate pin: each has one case."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "tests" / "tools"))
import estate_crucible  # noqa: E402
import infeasible_outcomes  # noqa: E402

EQUIVALENCE = REPO / "tests" / "equivalence"
CASES = sorted(p.parent.name for p in EQUIVALENCE.glob("est-mqsa-*/case.json"))
MEMBERS = {
    "MQSAAVL",
    "MQSABKO",
    "MQSABRW",
    "MQSACB2",
    "MQSACB3",
    "MQSACBF",
    "MQSACBK",
    "MQSACNX",
    "MQSACOP",
    "MQSADLQ",
    "MQSADYN",
    "MQSAFLR",
    "MQSAGCM",
    "MQSAGET",
    "MQSAGLO",
    "MQSAGRP",
    "MQSAGST",
    "MQSAINQ",
    "MQSALCK",
    "MQSAMDL",
    "MQSAMHB",
    "MQSAMHG",
    "MQSAMRK",
    "MQSAP1G",
    "MQSAPMH",
    "MQSAPRP",
    "MQSAPUT",
    "MQSAREP",
    "MQSARRS",
    "MQSASEG",
    "MQSASET",
    "MQSASGB",
    "MQSASRQ",
    "MQSASTA",
    "MQSASUB",
    "MQSATMC",
    "MQSATRG",
    "MQSAUCR",
}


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


def test_every_mqsa_program_has_exactly_one_warlords_case():
    programs = [json.loads((EQUIVALENCE / c / "case.json").read_text(encoding="utf-8"))["program"] for c in CASES]
    assert sorted(programs) == sorted(MEMBERS)


def test_the_member_list_is_the_pinned_estates_mqsa_programs():
    path = estate_crucible.crucible_path(None)
    sources = path / "estate" / "apps" / "MQSA" / "cobol"
    if not sources.is_dir():
        pytest.skip(f"no estate-crucible checkout at {path} (set {estate_crucible.PATH_ENV})")
    if msg := estate_crucible.pin_mismatch(path):
        pytest.skip(msg)
    assert sorted(p.stem for p in sources.glob("*.cbl")) == sorted(MEMBERS)
