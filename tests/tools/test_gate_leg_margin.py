# ruff: noqa: S101, E402, I001
"""#8701: the gate-leg margin check reads leg caps from job names and flags a leg within 3 min of its step cap (offline)."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import gate_leg_margin as glm
import suite_shard_plan as ssp


def _t(minutes: float) -> str:
    s = int(minutes * 60)
    return f"2026-11-21T{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}Z"


def _job(name: str, step_min: float | None, job_min: float = 30, conclusion: str = "success") -> dict:
    steps = []
    if step_min is not None:
        steps = [
            {"name": "Install dependencies", "started_at": _t(0), "completed_at": _t(5)},
            {
                "name": "Full Suite (x, Python 3.12)",
                "started_at": _t(5),
                "completed_at": _t(5 + step_min),
                "conclusion": conclusion,
            },
        ]
    return {"name": name, "conclusion": conclusion, "started_at": _t(0), "completed_at": _t(job_min), "steps": steps}


W312 = "full-suite-matrix (windows-latest, 3.12, 1, 3, true, 33, 30)"
W311 = "full-suite-matrix (windows-latest, 3.11, 2, 3, 28, 25)"
UBU = "full-suite-matrix (ubuntu-latest, 3.11, 1, 2, 24, 21)"


def test_parse_leg_with_and_without_the_even_flag():
    assert glm.parse_leg(W312) == {
        "os": "windows-latest", "python": "3.12", "part": 1, "splits": 3, "timeout": 33, "step_timeout": 30,
    }  # fmt: skip
    assert glm.parse_leg(W311)["step_timeout"] == 25
    assert glm.parse_leg("matrix") is None
    assert glm.parse_leg("full-suite-matrix (a, b)") is None


def test_the_step_wall_is_used_not_the_job_wall_and_job_wall_is_the_fallback():
    assert glm.step_minutes(_job(W312, 20, job_min=29)) == 20
    assert glm.step_minutes(_job(W312, None, job_min=27)) == 27


def test_a_margin_of_exactly_the_minimum_is_not_tight():
    rows = glm.margins([[_job(W312, 27)]], "windows")  # cap 30, wall 27
    assert glm.tight(rows, 3) == []
    rows = glm.margins([[_job(W312, 27.5)]], "windows")
    assert glm.tight(rows, 3) == [("windows-latest", "3.12", 1)]


def test_a_leg_cut_at_its_cap_is_tight_and_worst_over_runs_counts():
    cut = _job(W311, 25, conclusion="cancelled")
    rows = glm.margins([[_job(W311, 10)], [cut]], "windows")
    assert rows[("windows-latest", "3.11", 2)] == (25, 25.0, 2)
    assert glm.tight(rows, 3) == [("windows-latest", "3.11", 2)]


def test_only_the_selected_os_is_checked_and_skipped_legs_are_ignored():
    rows = glm.margins([[_job(UBU, 20), _job(W311, 5, conclusion="skipped")]], "windows")
    assert rows == {}
    assert ("ubuntu-latest", "3.11", 1) in glm.margins([[_job(UBU, 20)]], "")


def test_fewer_than_the_required_scheduled_runs_is_unconfirmed(monkeypatch, capsys):
    monkeypatch.setattr(glm, "main_jobs", lambda *_a: [[_job(W312, 10)]])
    assert glm.main(["--runs", "5"]) == 1
    assert "UNCONFIRMED: 1 of 5 main runs measured" in capsys.readouterr().out
    monkeypatch.setattr(glm, "main_jobs", lambda *_a: [[_job(W312, 10)]] * 5)
    assert glm.main(["--runs", "5"]) == 0


def test_each_observation_is_judged_against_its_own_runs_cap():
    old = _job("full-suite-matrix (windows-latest, 3.12, 1, 2, true, 28, 25)", 24)  # margin 1 under the old plan
    new = _job(W312, 20)  # margin 10 under the new cap
    rows = glm.margins([[new], [old]], "windows")
    assert rows[("windows-latest", "3.12", 1)] == (25, 24.0, 2)
    assert glm.margins([[new]], "windows")[("windows-latest", "3.12", 1)] == (30, 20.0, 1)


def test_a_leg_that_failed_early_or_never_reached_the_step_is_not_an_observation():
    early = _job(W312, 1, conclusion="failure")  # e.g. an import error at collection
    no_step = _job(W312, None, job_min=27)
    assert glm.margins([[early, no_step]], "windows") == {}
    assert glm.measured_runs([[early, no_step]], "windows") == 0


def test_a_step_cut_at_its_cap_is_an_observation_and_unmeasured_runs_do_not_count(monkeypatch, capsys):
    cut = _job(W312, 30, conclusion="cancelled")
    assert glm.margins([[cut]], "windows")[("windows-latest", "3.12", 1)] == (30, 30.0, 1)
    early = _job(W312, 1, conclusion="failure")
    monkeypatch.setattr(glm, "main_jobs", lambda *_a: [[_job(W312, 10)]] * 3 + [[early]] * 2)
    assert glm.main(["--runs", "5"]) == 1
    assert "UNCONFIRMED: 3 of 5 main runs measured (5 sampled)" in capsys.readouterr().out


# #10204: `--replan` judges a passed step against the cap the planner's next run writes from the same walls.
W311P3 = "full-suite-matrix (windows-latest, 3.11, 3, 3, true, 27, 24)"
W311P3_KEY = ("windows-latest", "3.11", 3)
UBU_KEY = ("ubuntu-latest", "3.11", 1)


def _runs(name: str, *walls: float) -> list[list[dict]]:
    return [[_job(name, w)] for w in walls]


def test_a_new_worst_the_next_plan_already_covers_is_not_tight():
    by_run = _runs(W311P3, 21.6, 13.7, 14.9, 19.3)  # the 2026-12-05 report: step cap 24, wall 21.6, margin 2.4
    assert glm.tight(glm.margins(by_run, ""), 3) == [W311P3_KEY]
    rows = glm.margins(by_run, "", replan=True)
    assert glm.tight(rows, 3) == []
    assert rows[W311P3_KEY] == (26, 21.6, 4)  # ceil(21.6 + 3 + 1)


def test_replan_keeps_a_cut_step_on_the_cap_that_cut_it():
    by_run = [*_runs(W311P3, 13, 14, 15), [_job(W311P3, 24, conclusion="cancelled")]]
    rows = glm.margins(by_run, "", replan=True)
    assert rows[W311P3_KEY][:2] == (24, 24.0)
    assert glm.tight(rows, 3) == [W311P3_KEY]


def test_replan_cannot_lift_a_cap_past_the_ceiling():
    at_max = f"full-suite-matrix (windows-latest, 3.12, 1, {ssp.GATE_MAX_PARTS}, true, 33, 30)"  # no part left to add
    top = ssp.GATE_TIMEOUT_CEILING - ssp.STEP_MARGIN_MIN
    rows = glm.margins(_runs(at_max, top - 1, 20, 20), "", replan=True)
    assert rows[("windows-latest", "3.12", 1)][0] == top
    assert glm.tight(rows, 3) == [("windows-latest", "3.12", 1)]


def test_replan_never_lowers_a_recorded_cap():
    assert glm.margins(_runs(W312, 10, 10, 10), "", replan=True)[("windows-latest", "3.12", 1)][0] == 30


def test_a_leg_with_too_few_runs_and_no_table_entry_stays_on_its_recorded_cap():
    rows = glm.margins(_runs(UBU, 18.1, 12), "", replan=True)  # 2 < HISTORY_MIN_OBS, ubuntu has no table entry
    assert rows[UBU_KEY][:2] == (21, 18.1)
    assert glm.tight(rows, 3) == [UBU_KEY]


def test_a_leg_with_too_few_runs_is_judged_against_the_table_floor_only():
    # SLOWEST_SEEN_MIN windows 3.11 is 21, so the plan floors at step 25 whatever this one run took
    assert glm.margins(_runs(W311P3, 21.6), "", replan=True)[W311P3_KEY][0] == 25
    assert glm.tight(glm.margins(_runs(W311P3, 23), "", replan=True), 3) == [W311P3_KEY]


def test_runs_at_another_part_count_do_not_count_toward_the_floor():
    other = "full-suite-matrix (ubuntu-latest, 3.11, 1, 3, 24, 21)"
    rows = glm.margins([*_runs(UBU, 18.1), *_runs(other, 10, 10)], "", replan=True)
    assert glm.tight(rows, 3) == [UBU_KEY]


@pytest.mark.parametrize("os_name,py", [(o, p) for o, p, _speed in ssp.LEGS])
def test_the_replanned_cap_is_the_one_the_gate_plan_writes_for_every_leg(os_name, py):
    durations = {"t::a": 60.0}  # one part per leg, so the plan's cap is the history's floor
    name = f"full-suite-matrix ({os_name}, {py}, 1, 1, 23, 20)"
    by_run = _runs(name, 22, 21, 21)
    leg = glm.parse_leg(name)
    planned = next(
        g
        for g in ssp.gate_plan(durations, history=ssp.leg_walls(by_run))["matrix"]
        if (g["os"], g["python-version"]) == (os_name, py)
    )
    replanned = glm.replanned_cap(leg, ssp.leg_walls(by_run))
    assert replanned == ssp.step_floor(os_name, py, 1, ssp.leg_walls(by_run)) == 26
    assert planned["step_timeout"] >= replanned
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == []


def test_the_report_labels_a_replanned_cap(monkeypatch, capsys):
    monkeypatch.setattr(glm, "main_jobs", lambda *_a: _runs(W311P3, 21.6, 13, 14, 15, 16))
    assert glm.main(["--os", "", "--replan"]) == 0
    assert "part 3: next step cap 26 min, tightest 21.6 min" in capsys.readouterr().out
    assert glm.main(["--os", ""]) == 1
    assert "part 3: step cap 24 min" in capsys.readouterr().out


def test_the_runs_read_are_mains_nightlies_and_post_merge_dispatches(monkeypatch):
    """#10235: the nightly alone missed the dispatched runs, so a leg cut on one never raised the next plan."""
    runs = [
        {"id": 1, "event": "workflow_dispatch"},
        {"id": 2, "event": "push"},
        {"id": 3, "event": "schedule"},
        {"id": 4, "event": "workflow_dispatch"},
    ]
    asked: list[str] = []

    def fake_gh(path):
        asked.append(path)
        if "/jobs?" in path:
            return {"jobs": [{"run": int(path.split("/runs/")[1].split("/")[0])}]}
        return {"workflow_runs": runs}

    monkeypatch.setattr(glm.ci_rerun_stats, "_gh", fake_gh)
    assert glm.main_jobs(2) == [[{"run": 1}], [{"run": 3}]]  # another event is dropped before the count is applied
    assert "branch=main" in asked[0] and "event=" not in asked[0] and "created=" not in asked[0]
    asked.clear()
    assert len(glm.main_jobs(10, "2026-11-22")) == 3
    assert "created=%3E2026-11-22" in asked[0]


def test_a_rerun_does_not_hide_the_leg_the_first_attempt_cut(monkeypatch):
    cut = {"name": W312, "started_at": "2026-12-06T00:09:13Z", "conclusion": "failure"}
    kept = {"name": W311, "started_at": "2026-12-06T00:09:13Z", "conclusion": "success"}
    rerun = {"name": W312, "started_at": "2026-12-06T00:58:46Z", "conclusion": "success"}
    asked: list[str] = []

    def fake_gh(path):
        asked.append(path)
        return {"jobs": [cut, kept, rerun, dict(kept)]}  # attempt 2 lists the job it kept again

    monkeypatch.setattr(glm.ci_rerun_stats, "_gh", fake_gh)
    assert glm.run_jobs(7) == [cut, kept, rerun]
    assert "filter=all" in asked[0]


W312P3OF3 = "full-suite-matrix (windows-latest, 3.12, 3, 3, true, 27, 24)"
W312P3OF4 = "full-suite-matrix (windows-latest, 3.12, 3, 4, true, 27, 24)"
W312P3_KEY = ("windows-latest", "3.12", 3)


def test_a_cut_under_a_superseded_part_count_is_not_judged_against_the_current_plan():
    # the 2026-12-06 report: a 3-part plan's cut at 24.1 min, since rebalanced to 4 parts (4 runs of it measured)
    by_run = [*_runs(W312P3OF4, 16.1, 17.4, 19.3), [_job(W312P3OF3, 24.1, conclusion="failure")]]
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == []
    assert glm.tight(glm.margins(by_run, ""), 3) == [W312P3_KEY]  # without --replan nothing is skipped


def test_a_cut_stays_tight_while_the_larger_part_count_has_too_few_runs():
    by_run = [*_runs(W312P3OF4, 16.1, 17.4), [_job(W312P3OF3, 24.1, conclusion="failure")]]
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == [W312P3_KEY]


def test_a_cut_at_the_current_part_count_stays_tight():
    by_run = [*_runs(W312P3OF4, 16.1, 17.4, 19.3), [_job(W312P3OF4, 24.1, conclusion="failure")]]
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == [W312P3_KEY]


def test_another_leg_does_not_supersede_a_cut():
    other = "full-suite-matrix (windows-latest, 3.11, 3, 4, true, 27, 24)"
    by_run = [*_runs(other, 16, 17, 18), [_job(W312P3OF3, 24.1, conclusion="failure")]]
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == [W312P3_KEY]


# #10565: a cut the planner has already answered with a longer cap, at the same part count. Runs are newest first.
U3 = "full-suite-matrix (ubuntu-latest, 3.11, 3, 3, 25, 22)"
U3_SHORT = "full-suite-matrix (ubuntu-latest, 3.11, 3, 3, 20, 17)"
U3_KEY = ("ubuntu-latest", "3.11", 3)


def _cut(conclusion: str = "failure") -> dict:
    return _job(U3_SHORT, 17.2, conclusion=conclusion)


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out"])
def test_a_cut_a_newer_run_passed_under_a_higher_cap_is_not_tight(conclusion):
    by_run = [[_job(U3, 14.6)], [_cut(conclusion)]]  # the 2026-12-08 report: cut at 17, then 14.6 under 22
    rows = glm.margins(by_run, "", replan=True)
    assert rows[U3_KEY] == (22, 14.6, 1)
    assert glm.tight(rows, 3) == []
    assert glm.tight(glm.margins(by_run, ""), 3) == [U3_KEY]  # without --replan nothing is left out


@pytest.mark.parametrize(
    "by_run",
    [
        pytest.param([[_cut()]], id="no-pass"),
        pytest.param([[_cut()], [_job(U3, 14.6)]], id="the-pass-is-older"),
        pytest.param([[_job(U3_SHORT, 10)], [_cut()]], id="same-cap"),
        pytest.param([[_job(U3.replace("25, 22", "19, 16"), 10)], [_cut()]], id="lower-cap"),
        pytest.param([[_job(U3.replace("3, 3, 25", "2, 3, 25"), 14.6)], [_cut()]], id="another-part"),
        pytest.param([[_job(U3.replace("3.11", "3.12"), 14.6)], [_cut()]], id="another-python"),
        pytest.param([[_job(U3.replace("3, 3, 25", "3, 4, 25"), 14.6)], [_cut()]], id="another-part-count"),
        pytest.param([[_cut(), _job(U3, 14.6)]], id="a-rerun-in-the-same-run"),
        pytest.param([[_job(U3, 22, conclusion="failure")], [_cut()]], id="the-higher-cap-cut-too"),
    ],
)
def test_a_cut_no_newer_higher_cap_pass_answers_stays_tight(by_run):
    assert U3_KEY in glm.tight(glm.margins(by_run, "", replan=True), 3)


def test_a_newer_pass_that_is_itself_within_the_margin_stays_tight():
    cap, top = ssp.GATE_TIMEOUT_CEILING, ssp.GATE_TIMEOUT_CEILING - ssp.STEP_MARGIN_MIN
    other_os = f"full-suite-matrix (windows-latest, 3.12, 1, 3, true, {cap}, {top})"
    newer = other_os.replace(f"{cap}, {top}", "30, 27")
    rows = glm.margins([[_job(other_os, top - 1)], [_job(newer, 27, conclusion="failure")]], "", True)
    assert rows[("windows-latest", "3.12", 1)] == (top, top - 1, 1)  # the ceiling cannot cover it
    assert glm.tight(rows, 3) == [("windows-latest", "3.12", 1)]


# #10961: windows 3.11 at the old 4-part maximum measured 30.9 min against its 32 min ceiling cap; the planner now splits it
W311P3OF4 = "full-suite-matrix (windows-latest, 3.11, 3, 4, true, 35, 32)"
W311P3OF5 = "full-suite-matrix (windows-latest, 3.11, 3, 5, true, 35, 32)"
W311P3_KEY = ("windows-latest", "3.11", 3)


def test_a_slow_leg_below_the_part_maximum_is_left_to_the_planner_to_split():
    by_run = _runs(W311P3OF4, 30.9, 28.0, 26.0)
    assert ssp.GATE_MAX_PARTS > 4
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == []
    assert glm.tight(glm.margins(by_run, ""), 3) == [W311P3_KEY]  # the plain report still shows it


def test_a_slow_leg_at_the_part_maximum_stays_tight():
    at_max = f"full-suite-matrix (windows-latest, 3.11, 3, {ssp.GATE_MAX_PARTS}, true, 35, 32)"
    by_run = _runs(at_max, ssp.GATE_TIMEOUT_CEILING - ssp.STEP_MARGIN_MIN - 1, 28.0, 26.0)  # past any planned cap
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == [W311P3_KEY]


def test_a_leg_at_five_parts_with_a_sixth_available_is_left_to_the_planner_11392():
    # windows 3.11 at 5 parts measured 29.9 min against the 32 min cap (margin 2.1) on 2026-12-18
    assert ssp.GATE_MAX_PARTS > 5
    by_run = _runs(W311P3OF5, 29.9, 28.6, 28.3)
    assert glm.tight(glm.margins(by_run, "", replan=True), 3) == []


def test_a_leg_measured_under_the_split_threshold_is_still_judged():
    by_run = _runs(W311P3OF4, 22.0, 21.0, 20.0)
    assert W311P3_KEY in glm.margins(by_run, "", replan=True)
