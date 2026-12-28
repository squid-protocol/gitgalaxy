"""tests/tools/l5_gap_report.py: open gap ledger entries, bucketed by where their mutant now is."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import l5_gap_report as lgr  # noqa: E402


def _ledger(directory: Path, case: str, survivors: list[dict]) -> None:
    body = {"format": "det-mutation-survivors/1", "case": case, "survivors": survivors}
    (directory / f"{case}.json").write_text(json.dumps(body), encoding="utf-8")


def _entry(directory: Path, case: str, **lists: list[str]) -> None:
    entry = {k: [{"id": i} for i in v] for k, v in lists.items()}
    body = {"format": "det-mutation/1", "case": case, "entry": entry}
    (directory / f"{case}.json").write_text(json.dumps(body), encoding="utf-8")


def _s(sid: str, verdict: str) -> dict:
    return {"id": sid, "line": 1, "verdict": verdict, "reason": "why"}


def _dirs(tmp_path: Path) -> tuple[Path, Path]:
    s, e = tmp_path / "survivors", tmp_path / "entries"
    s.mkdir()
    e.mkdir()
    return s, e


def _measured(l5: bool = False, current: bool = True):
    return lambda case: {"l5": l5, "current": current}


def test_gap_verdicts_match_det_mutations_own_list():
    """One source of truth: the report keeps its own tuple to stay stdlib-only, so pin it to the schema (#11662)."""
    import det_mutation as dm

    assert set(lgr.GAP_VERDICTS) == set(dm.GAPS)
    assert set(lgr.ORPHANED_BUCKETS) | set(lgr.CLOSED_BUCKETS) | {"live"} == set(lgr.BUCKETS)


def test_bucket_of_reads_the_three_result_lists():
    entry = {"survived": [{"id": "a"}], "killed": [{"id": "b"}], "stillborn": [{"id": "c"}]}
    assert lgr.bucket_of("a", entry) == "live"
    assert lgr.bucket_of("b", entry) == "killed"
    assert lgr.bucket_of("c", entry) == "stillborn"
    assert lgr.bucket_of("d", entry) == "gone"


def test_only_gap_verdicts_count_accounted_ones_are_ignored(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap"), _s("2", "equivalent"), _s("3", "unreachable"), _s("4", "case-gap")])
    _entry(e, "a", survived=["1", "2", "3", "4"])
    (row,) = lgr.collect(s, e, measured=_measured())
    assert (row["gaps"], row["harness_gap"], row["case_gap"]) == (2, 1, 1)
    assert row["live"] == 2


def test_a_case_with_no_gap_entries_is_left_out(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "clean", [_s("1", "equivalent")])
    _entry(e, "clean", survived=["1"])
    assert lgr.collect(s, e, measured=_measured()) == []


def test_buckets_split_live_killed_and_gone(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap"), _s("2", "harness-gap"), _s("3", "case-gap"), _s("4", "case-gap")])
    _entry(e, "a", survived=["1"], killed=["2"], stillborn=["3"])  # "4" is in no list: gone
    (row,) = lgr.collect(s, e, measured=_measured())
    assert (row["live"], row["killed"], row["stillborn"], row["gone"]) == (1, 1, 1, 1)
    assert row["orphaned"] == 2  # stillborn + gone: what keeps the program at L4 (#11662)
    assert row["stale_closed"] == 1  # killed: the gap closed, the line just needs deleting


def test_at_l5_follows_the_latest_run_stale_or_not(tmp_path):
    """Owner 2026-12-28: L5 slides like L0-L4, so a stale run keeps the level it measured."""
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap")])
    _entry(e, "a", killed=["1"])
    assert lgr.collect(s, e, measured=_measured(l5=True, current=True))[0]["at_l5"] is True
    assert lgr.collect(s, e, measured=_measured(l5=True, current=False))[0]["at_l5"] is True
    assert lgr.collect(s, e, measured=_measured(l5=False, current=True))[0]["at_l5"] is False


def test_a_case_with_no_entry_file_buckets_every_gap_as_gone(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "orphan", [_s("1", "harness-gap"), _s("2", "case-gap")])
    (row,) = lgr.collect(s, e, measured=_measured())
    assert row["has_entry"] is False
    assert (row["gone"], row["live"]) == (2, 0)


def test_rows_put_the_l5_cases_first_then_most_gaps(tmp_path):
    s, e = _dirs(tmp_path)
    for case, n in (("big", 3), ("small", 1), ("l5case", 2)):
        _ledger(s, case, [_s(f"{case}{i}", "case-gap") for i in range(n)])
        _entry(e, case, survived=[f"{case}{i}" for i in range(n)])
    rows = lgr.collect(s, e, measured=lambda c: {"l5": c == "l5case", "current": True})
    assert [r["case"] for r in rows] == ["l5case", "big", "small"]


def test_prefix_filters_by_case_name(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "carddemo-a", [_s("1", "harness-gap")])
    _ledger(s, "mortgage-b", [_s("2", "harness-gap")])
    _entry(e, "carddemo-a", survived=["1"])
    _entry(e, "mortgage-b", survived=["2"])
    rows = lgr.collect(s, e, prefix="mortgage-", measured=_measured())
    assert [r["case"] for r in rows] == ["mortgage-b"]


def test_l5_only_keeps_just_the_l5_cases(tmp_path, capsys):
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap")])
    _entry(e, "a", survived=["1"])
    argv = ["--survivors-dir", str(s), "--entries-dir", str(e), "--l5-only", "--json"]
    assert lgr.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["cases"] == []  # not L5: a live gap holds it down


def test_ids_lists_the_entries_bucket_by_bucket(tmp_path, capsys):
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap"), _s("2", "case-gap")])
    _entry(e, "a", survived=["1"])
    assert lgr.main(["--survivors-dir", str(s), "--entries-dir", str(e), "--ids", "a"]) == 0
    out = capsys.readouterr().out
    assert "live (1):" in out and "1 harness-gap" in out
    assert "gone (1):" in out and "2 case-gap" in out


def test_ids_of_an_unknown_case_fails(tmp_path):
    s, e = _dirs(tmp_path)
    _ledger(s, "a", [_s("1", "harness-gap")])
    _entry(e, "a", survived=["1"])
    assert lgr.main(["--survivors-dir", str(s), "--entries-dir", str(e), "--ids", "nope"]) == 1


def test_committed_ledgers_parse(capsys):
    """Smoke test on the real data: no threshold, so an L5 PR that adds a gap entry never fails CI here."""
    assert lgr.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    for row in data["cases"]:
        assert row["gaps"] == row["harness_gap"] + row["case_gap"]
        assert row["gaps"] == sum(row[b] for b in lgr.BUCKETS)
        assert not (row["at_l5"] and row["live"]), f"{row['case']}: a live gap entry cannot sit at L5"
        # #11662 (owner, 2026-12-21): nor can an orphaned one, since the ruling landed
        assert not (row["at_l5"] and row["orphaned"]), f"{row['case']}: an orphaned gap entry cannot sit at L5"
