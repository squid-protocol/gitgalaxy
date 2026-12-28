"""tests/tools/harness_gap_rollup.py: harness-gap survivors grouped by cause."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import equivalence  # noqa: E402
import equivalence_cics_faults as cics_faults  # noqa: E402
import harness_gap_rollup as hgr  # noqa: E402


def _ledger(directory: Path, case: str, survivors: list[dict]) -> None:
    body = {"format": "det-mutation-survivors/1", "case": case, "survivors": survivors}
    (directory / f"{case}.json").write_text(json.dumps(body), encoding="utf-8")


def _s(sid: str, verdict: str, reason: str) -> dict:
    return {"id": sid, "line": 1, "verdict": verdict, "reason": reason}


DTO = "in_FooArea (DTO getter 151) moves the DTO fields into FOO-AREA; it runs only when handleCall gets no caller area"
WAIT = "The wait value reaches only MVSWAIT, a site routine both sides model as returning at once"


def test_classify_known_causes_and_unclassified():
    assert hgr.classify(DTO) == "dto-call-entry"
    assert hgr.classify(WAIT) == "site-routine-noop"
    assert hgr.classify("the port's CobolFiles does not track open/closed state") == "file-open-state"
    assert hgr.classify("something nobody has written a cause for") == hgr.UNCLASSIFIED


def test_first_match_wins_narrow_before_broad():
    # A faulted-SYNCPOINT reason that also names an MQ option belongs to the SYNCPOINT cause (listed first).
    reason = "only a faulted SYNCPOINT shows it; the MQGMO options are untouched"
    assert hgr.classify(reason) == "faulted-syncpoint-oracle-differs"


def test_dto_mapping_not_asserted_is_distinct_from_dto_call_entry():
    # #11415 sibling (mortgage-mpmt/nbrvl, 2026-12-21): a mapping method's result is simply never checked -- a
    # different mechanism from dto-call-entry's "the DTO path never runs", and must not collide with it.
    reason = "Test harness does not assert or compare typed DTO mapping results in method in_Epspdata() at line 81."
    assert hgr.classify(reason) == "dto-mapping-not-asserted"
    assert hgr.classify(DTO) == "dto-call-entry"


def test_dto_call_entry_catches_the_cics_crucible_wording_too():
    # Same mechanism as the DTO-getter/setter reasons above, a different ledger's phrasing (cruc-pc-immediate-l).
    for reason in (
        "DTO entry only; not compared.",
        "CON at line 105: ... DTO return value only; the harness does not compare it.",
        "the end-of-task refresh of the DTO reads from base 1. Returned DTO only; not compared.",
        "DTO-only path (handleLink with a PcimmlDfhcommarea); the harness feeds bytes.",
        "Only the DTO entry runs this; the harness never passes a DTO, so the shifted copy is not observed.",
        "same entry (handleLink with a DTO) no harness input calls.",
        "The equivalence harness enters runTask with COMMAREA bytes only, so the guard is never evaluated.",
        "fill_ runs from caBack; the harness compares bytes, never the returned DTO.",
        "the DTO is not refreshed from COMMAREA storage at the end of the task. The returned DTO is never compared.",
        "Reached only via handleLink(PcimmlDfhcommarea); not by harness bytes.",
    ):
        assert hgr.classify(reason) == "dto-call-entry", reason


def test_java_commarea_object():
    for reason in (
        "CDEMO-TO-TRANID is left unset on the COMMAREA object a Java caller or XCTL target receives",
        "CA-FROM-TRANID of the program's own commarea part is read from base - 8.",
    ):
        assert hgr.classify(reason) == "java-commarea-object"


def test_typed_commarea_entry():
    for reason in (
        "Guard on the typed COMMAREA entry's null record; no scenario enters with one.",
        "Only a typed DFHCOMMAREA caller reaches this move.",
    ):
        assert hgr.classify(reason) == "typed-commarea-entry"


def test_web_close_fault_unplannable():
    # #11415 sibling (zecs-ecs001, 2026-12-21): 11 survivors, one root cause -- a failed WEB CLOSE can't be
    # stated as a fault at all, so nothing downstream of it is ever observed.
    reason = "A failed WEB CLOSE cannot be stated: no fault is plannable on it and a session the task opened always answers NORMAL."
    assert hgr.classify(reason) == "web-close-fault-unplannable"


def test_collect_reads_only_harness_gaps_of_the_prefix(tmp_path):
    _ledger(tmp_path, "carddemo-a", [_s("1", "harness-gap", DTO), _s("2", "equivalent", DTO)])
    _ledger(tmp_path, "carddemo-b", [_s("3", "harness-gap", WAIT), _s("4", "case-gap", WAIT)])
    _ledger(tmp_path, "cbsa-c", [_s("5", "harness-gap", DTO)])
    rows = hgr.collect(tmp_path, "carddemo-")
    assert sorted(r["id"] for r in rows) == ["1", "3"]


def test_rollup_orders_by_count_and_puts_unclassified_last(tmp_path):
    _ledger(
        tmp_path,
        "carddemo-a",
        [_s("1", "harness-gap", DTO), _s("2", "harness-gap", DTO), _s("3", "harness-gap", "mystery")],
    )
    _ledger(tmp_path, "carddemo-b", [_s("4", "harness-gap", DTO), _s("5", "harness-gap", WAIT)])
    groups = hgr.rollup(hgr.collect(tmp_path, "carddemo-"))
    assert [g["cause"] for g in groups] == ["dto-call-entry", "site-routine-noop", hgr.UNCLASSIFIED]
    assert groups[0]["survivors"] == 3
    assert groups[0]["cases"] == {"carddemo-a": 2, "carddemo-b": 1}


def test_checklist_lines_are_unchecked_items(tmp_path, capsys):
    _ledger(tmp_path, "carddemo-a", [_s("1", "harness-gap", DTO)])
    assert hgr.main(["--dir", str(tmp_path), "--checklist"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out == [line for line in out if line.startswith("- [ ] `")]
    assert "(1: a 1)" in out[0]


def test_unclassified_lists_the_reason(tmp_path, capsys):
    _ledger(tmp_path, "carddemo-a", [_s("x9", "harness-gap", "mystery reason"), _s("1", "harness-gap", DTO)])
    assert hgr.main(["--dir", str(tmp_path), "--unclassified"]) == 0
    assert capsys.readouterr().out.strip() == "carddemo-a x9 line 1: mystery reason"


def test_cause_keys_are_unique():
    keys = [c.key for c in hgr.CAUSES]
    assert len(keys) == len(set(keys)) and hgr.UNCLASSIFIED not in keys


def test_committed_ledgers_parse(capsys):
    # Smoke test on the real ledgers; deliberately does not require zero unclassified, so a new reason
    # in an L5 PR never fails CI here: it shows up in `--unclassified` instead.
    assert hgr.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["prefix"] == "carddemo-"


def test_a_mapping_note_left_open_after_dto_calls_keeps_its_cause():
    reason = "#11664: the via:dto calls run this record-to-DTO copy, but none shows a change to the Number mapping."
    assert [c.key for c in hgr.CAUSES if c.matches(reason)][0] == "dto-mapping-not-asserted"


def test_the_timestamp_blank_note_has_its_cause():
    # #11415: this wording must not drop back to `unclassified`. #11193: the note itself is gone (the bound text is
    # compared now), so the cause is checked on its words and no committed CardDemo note may still name it.
    reason = "separated only by how Db2 reads a blank inside the timestamp string ('SS ddd00' for 'SSddd000')"
    assert [c.key for c in hgr.CAUSES if c.matches(reason)][0] == "db2-timestamp-blank"
    causes = {(r["case"], r["id"]): r["cause"] for r in hgr.collect()}
    # the FW note is gone: the injector plants FW now (#11193), so no committed note names it
    assert not any(c == "ims-fault-status-fw" for c in causes.values())


IMS_CASE = {"ims": {"psb": "x"}}  # a case with an ims section (an empty one is falsy and refused first)


# IBM (IMS V9 Application Programming: EXEC DLI Commands for CICS and IMS, SC18-7811-04, "Specifying the DL/I Interface
# Block (DIB)"): FW is returned "For GU, GN, GNP, DLET, REPL, ISRT, and POS commands"; POS and CHKP are not modelled, SCHD is not
# a database call.
@pytest.mark.parametrize("op", equivalence.DLI_WARNING_FUNCTIONS)
def test_a_batch_fault_plan_plants_fw_on_the_calls_ibm_documents_it_for(op):
    plan = equivalence.fault_plan({"name": "fw", "plan": [{"dd": "DLI", "op": op, "nth": 2, "status": "FW"}]})
    assert plan == f"# DLI {op} 2 FW\n"
    assert equivalence.dli_fault_plan(plan) == f"{op} 2 FW\n"


def test_a_batch_fault_plan_refuses_fw_on_chkp():
    with pytest.raises(ValueError, match="bad DL/I function / status"):
        equivalence.fault_plan({"name": "fw", "plan": [{"dd": "DLI", "op": "CHKP", "status": "FW"}]})


@pytest.mark.parametrize("op", equivalence.DLI_WARNING_FUNCTIONS)
def test_a_cics_scenario_plants_fw_on_the_calls_ibm_documents_it_for(op):
    scenario = {"name": "fw", "dli_faults": [{"op": op, "nth": 1, "status": "FW"}]}
    assert cics_faults.dli_fault_lines(IMS_CASE, scenario) == [f"{op} 1 FW"]


def test_a_cics_scenario_refuses_fw_on_schd():
    scenario = {"name": "fw", "dli_faults": [{"op": "SCHD", "nth": 1, "status": "FW"}]}
    with pytest.raises(cics_faults.ec.Unsupported, match="dli_fault"):
        cics_faults.dli_fault_lines(IMS_CASE, scenario)


def test_a_failure_status_still_plants_on_every_call():
    for op in equivalence.DLI_FAULT_FUNCTIONS:
        assert equivalence.dli_fault_ok(op, "AC")
    assert not equivalence.dli_fault_ok("GU", "ZZ")
