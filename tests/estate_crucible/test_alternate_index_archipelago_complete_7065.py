"""#7065 Alternate Index Archipelago: every construct the issue's checklist line names (ESDS, RRDS, AIX + PATH with
duplicate keys, RBA / RRN access, their file status codes) is planted, scored PASS at the pinned release, and the level's
first-time run is recorded. A construct dropped from levels.json, or a horror that regresses, fails here."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEVELS = json.loads((HERE / "levels.json").read_text(encoding="utf-8"))["levels"]
BASELINE = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))["horrors"]
AIXA = next(lv for lv in LEVELS if lv["app"] == "AIXA")

# The checklist line of #7065, one needle per construct it names, matched against the level's construct names.
ISSUE_CONSTRUCTS = {
    "ESDS": "ESDS",
    "RRDS": "RRDS",
    "AIX": "ALTERNATEINDEX",
    "PATH": "PATH",
    "duplicate alternate keys": "WITH DUPLICATES",
    "RBA / RRN access": "RBA / RRN",
    "file status codes": "file status",
}


def test_every_construct_the_issue_names_is_planted_and_passes():
    names = [c["name"] for c in AIXA["constructs"]]
    for label, needle in ISSUE_CONSTRUCTS.items():
        owners = [c for c in AIXA["constructs"] if needle.lower() in c["name"].lower()]
        assert owners, f"no Alternate Index Archipelago construct for {label}: {names}"
        for c in owners:
            assert c["horrors"], c["name"]
            for h in c["horrors"]:
                assert BASELINE.get(h) == "PASS", f"{h} ({c['name']}) is {BASELINE.get(h)} at the pin"


def test_every_listed_horror_passes_at_the_pin():
    horrors = [h for c in AIXA["constructs"] for h in c["horrors"]]
    assert horrors, "Alternate Index Archipelago lists no horrors"
    assert [h for h in horrors if BASELINE.get(h) != "PASS"] == []


def test_every_construct_has_a_horror():
    # H-0133 (v0.9.0) scores the upgrade set, the last unscored construct. A new unscored construct must be a decision.
    assert [c["name"] for c in AIXA["constructs"] if not c["horrors"]] == []


def test_the_file_status_horrors_added_at_v0_9_0_are_listed():
    listed = {h for c in AIXA["constructs"] for h in c["horrors"]}
    assert {f"H-0{n}" for n in range(129, 139)} <= listed


def test_the_first_time_run_is_recorded_once_with_scan_and_translate():
    run = AIXA["first_run"]
    assert run["date"] and run["engine"] and run["key"]
    assert run["scan"]["horrors"] == run["scan"]["pass"] + len(run["scan"]["fail"])
    t = run["translate"]
    assert t["programs"] == t["whole"] + t["holes"] + t["refused"]


# #11410 (Open World L1-L4, cap L4): the det sweep's committed ledger for each AIXA program that has a case. A program
# whose paragraph or net-branch coverage drops below the bar, or whose case is dropped, fails here.
REPO = HERE.parent.parent
LADDER_CASES = (
    "est-aixa-aixaesd",
    "est-aixa-aixaesu",
    "est-aixa-aixafop",
    "est-aixa-aixauxf",
    "est-aixa-aixauxr",
    "est-aixa-aixavkw",
    "est-aixa-aixavrw",
    "est-aixa-aixarrd",
    "est-aixa-aixarrs",
)
# L4 net of reviewed infeasible outcomes: covered + stated == total (a stated outcome a run reaches refutes it).
NET_L4_CASES = {"est-aixa-aixaks2": 1}
# Held at L3: paragraphs all run, one branch open. AIXAVAR 60:true needs a stored record outside the FD's 30..50 bytes:
# IBM answers 04, GnuCOBOL 00 (register F1), so no oracle-backed input exists and it is not infeasible.
HELD_AT_L3 = {"est-aixa-aixavar": (2, 1)}


def _ledger(case):
    path = REPO / "tests" / "equivalence" / "det_sweep_coverage" / f"{case}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _stated(case):
    path = REPO / "tests" / "equivalence" / "infeasible_outcomes" / f"{case}.json"
    return len(json.loads(path.read_text(encoding="utf-8"))["entries"]) if path.is_file() else 0


def test_the_net_l4_and_held_cases_keep_their_bar():
    for case, stated in NET_L4_CASES.items():
        ledger = _ledger(case)
        paragraphs, branches = ledger["paragraphs"], ledger["branches"]
        assert paragraphs["covered"] == paragraphs["live"], (case, paragraphs)
        assert _stated(case) == stated, case
        assert branches["covered"] + stated == branches["total"], (case, branches)
    for case, (stated, open_outcomes) in HELD_AT_L3.items():
        ledger = _ledger(case)
        paragraphs, branches = ledger["paragraphs"], ledger["branches"]
        assert paragraphs["covered"] == paragraphs["live"], (case, paragraphs)
        assert _stated(case) == stated, case
        assert branches["total"] - branches["covered"] - stated == open_outcomes, (case, branches)


def test_the_alternate_index_archipelago_cases_hold_l3_and_l4_in_the_det_sweep_ledger():
    for case in LADDER_CASES:
        ledger = json.loads(
            (REPO / "tests" / "equivalence" / "det_sweep_coverage" / f"{case}.json").read_text(encoding="utf-8")
        )
        paragraphs, branches = ledger["paragraphs"], ledger["branches"]
        assert paragraphs["live"] > 0 and paragraphs["covered"] == paragraphs["live"], (case, paragraphs)
        assert branches["covered"] == branches["total"], (case, branches)


def test_the_alternate_index_archipelago_cases_carry_no_det_mutation_ledger():
    # The level apps are capped at L4: no L5 work (mainframe-evidence-policy.md rule 2, #11407).
    mutation = REPO / "tests" / "equivalence" / "det_mutation_survivors"
    stray = sorted(p.name for p in mutation.glob("*aixa*")) if mutation.is_dir() else []
    assert stray == []
