"""#8888: S4 credits a job only in a real cycle: batch and online over the same data, every step equal in its generated job."""

import copy
import json

import equivalence_job as ej
import pytest
import s4_cycle_proofs as s4

CASE = {
    "job": "CYCLE",
    "steps": [
        {"case": "post", "job": "POST"},
        {"case": "pay", "cics": {"shows": {"MSG": "paid"}}, "feeds": {"T": {"step": "post", "dd": "T"}}},
        {"case": "copy", "job": "BKP", "feeds": {"IN": {"step": "pay", "dd": "T"}}, "gdg_out": {"OUT": "B"}},
        {"case": "sort", "job": "COMB", "gdg_in": {"IN": {"base": "B", "gen": "0"}}},
        {"case": "load", "feeds": {"IN": {"step": "sort", "dd": "OUT"}}},
        {"case": "alone", "job": "ALONE"},
    ],
}
STEPS = {"POST": ["S1"], "BKP": ["S1"], "COMB": ["S1", "S2"], "ALONE": ["S1"]}
PARTS = [{"kind": "spec", "run": "r", "forge": STEPS, "covered": [[j, s] for j, ss in STEPS.items() for s in ss]}]


def _credit(case=CASE, parts=PARTS, s3=frozenset(STEPS), **rows):
    report = {"steps": [{"case": s["case"], "ok": True, **rows.get(s["case"], {})} for s in case["steps"]]}
    return s4.credit(case, report, parts, set(s3))


def test_the_jobs_that_exchange_data_with_a_task_are_credited():
    proven, missing = _credit()
    assert proven == ["BKP", "COMB", "POST"]  # COMB only through BKP's generation
    assert missing == {"ALONE": "no data passed between it and an online task"}


def test_a_step_with_no_job_belongs_to_the_job_before_it():
    assert s4.job_steps(CASE)["COMB"] == ["sort", "load"]


@pytest.mark.parametrize("step", ["post", "pay", "load", "alone"])
def test_one_unequal_step_credits_nobody(step):
    assert _credit(**{step: {"ok": False}})[0] == []


def test_a_step_that_never_ran_credits_nobody():
    assert s4.credit(CASE, {"steps": []}, PARTS, set(STEPS))[0] == []


def test_an_assumed_step_takes_its_job_and_those_after_it():
    proven, missing = _credit(sort={"assumed": ["x"]})
    assert proven == ["BKP", "POST"] and "assumed" in missing["COMB"]
    assert _credit(copy={"assumed": ["x"]})[0] == ["POST"]


def test_a_generated_step_that_did_not_run_equal_or_a_job_below_s3_is_not_credited():
    part = {**PARTS[0], "covered": [c for c in PARTS[0]["covered"] if c != ["COMB", "S2"]]}
    proven, missing = _credit(parts=[part])
    assert proven == ["BKP", "POST"] and "S2" in missing["COMB"]
    assert _credit(s3={"POST"})[0] == ["POST"]


def _without(step, key):
    case = copy.deepcopy(CASE)
    case["steps"][step].pop(key)
    return case


def test_a_chain_that_does_not_cross_both_ways_is_no_cycle():
    for case in (_without(1, "feeds"), _without(2, "feeds")):  # the task reads no batch; no batch reads the task
        with pytest.raises(SystemExit, match="not a cycle"):
            s4.check(case)


def test_a_task_that_does_not_say_what_it_shows_is_refused():
    case = copy.deepcopy(CASE)
    case["steps"][1]["cics"] = {}
    with pytest.raises(SystemExit, match="shows"):
        s4.check(case)


def test_the_screen_must_hold_what_the_task_says_it_shows():
    screens = [{"event": "SEND-MAP", "screen": {"MSG": "paid"}}, {"event": "SEND-MAP", "screen": {"MSG": "not found"}}]
    assert ej._not_shown({"MSG": "paid"}, screens[:1]) == []
    assert ej._not_shown({"MSG": "paid"}, screens) == ["MSG shows 'not found', not 'paid'"]  # the last screen counts
    assert ej._not_shown({"MSG": "paid"}, [])


def test_the_record_names_each_s3_job_no_cycle_credits():
    row = {"case": "c", "corpus": "e", "spec_case": CASE}
    got = s4.record(
        [(row, {"proven": ["POST"], "missing": {"ALONE": "why"}})], {"e": ["POST", "ALONE", "OTHER"], "f": ["X"]}
    )
    assert got["estates"]["e"] == {"proven_jobs": ["POST"], "not_proven": {"ALONE": "why", "OTHER": "in no cycle case"}}
    assert got["estates"]["f"]["proven_jobs"] == []


def test_no_record_is_not_measured_not_zero(tmp_path):
    assert s4.load(tmp_path / "absent.json") is None


def test_the_committed_cycles_are_cycles_and_the_record_is_of_s3_jobs():
    assert s4.cycles()  # no corpus: CI has none
    s3 = json.loads(s4.s3_job_proofs.RECORD.read_text())["estates"]
    for estate, jobs in s4.load().items():
        assert set(jobs) <= set(s3[estate]["proven_jobs"])
