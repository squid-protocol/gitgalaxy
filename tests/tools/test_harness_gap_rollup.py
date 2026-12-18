"""tests/tools/harness_gap_rollup.py: harness-gap survivors grouped by cause."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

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
