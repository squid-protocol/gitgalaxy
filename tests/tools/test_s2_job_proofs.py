"""#8888: tests for tests/tools/s2_job_proofs.py (S2 chain-proven job proof aggregation and fixture loading)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import s2_job_proofs as s2  # noqa: E402


def test_discover_job_cases_finds_committed_carddemo_jobs():
    cases = s2.discover_job_cases()
    names = {c["case"] for c in cases}
    assert "carddemo-job-tranrept" in names
    assert "carddemo-nightly" in names
    nightly = next(c for c in cases if c["case"] == "carddemo-nightly")
    assert nightly["corpus"] == "aws-mainframe-modernization-carddemo"
    assert {"POSTTRAN", "INTCALC", "TRANBKP", "TRANIDX", "COMBTRAN", "CREASTMT"} <= set(nightly["declared_jobs"])


def test_proven_jobs_filters_failing_cases_and_synthetic_variant_names():
    results = [
        {"case": "carddemo-nightly", "corpus": "carddemo", "declared_jobs": ["POSTTRAN", "INTCALC"], "passed": True},
        {"case": "carddemo-job-forged", "corpus": "carddemo", "declared_jobs": ["CREASTMT-FORGED"], "passed": True},
        {"case": "carddemo-failing", "corpus": "carddemo", "declared_jobs": ["TRANREPT"], "passed": False},
    ]
    census = {"carddemo": {"POSTTRAN", "INTCALC", "TRANREPT", "CREASTMT"}}
    proven = s2.proven_jobs_by_estate(results, census)
    assert proven == {"carddemo": ["INTCALC", "POSTTRAN"]}


def test_load_reads_fixture_and_returns_empty_when_missing(tmp_path):
    assert s2.load(tmp_path / "missing.json") == {}
    payload = s2.build_payload(
        [{"case": "c1", "corpus": "est", "declared_jobs": ["J2", "J1", "J1"], "passed": True}],
        census_by_estate={"est": {"J1", "J2"}},
        commit="abc123456",
    )
    out = tmp_path / "s2.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert s2.load(out) == {"est": ["J1", "J2"]}


# -- #10496: S2 is per JCL job, not per case -----------------------------------------------------------------------

NIGHTLY = {
    "case": "nightly",
    "corpus": "est",
    "declared_jobs": ["A", "B", "C", "D"],
    "steps": 6,
    "step_cases": ["a1", "b1", "b2", "c1", "c2", "d1"],
    "step_jobs": ["A", "B", "B", "C", "C", "D"],
}


def _step(case, ok=True, **kw):
    return {"case": case, "ok": ok, **kw}


def test_discovered_cases_carry_each_steps_job():
    nightly = next(c for c in s2.discover_job_cases() if c["case"] == "carddemo-nightly")
    assert nightly["step_cases"][0] == "carddemo-posttran"
    assert nightly["step_jobs"][0] == "POSTTRAN"
    # an untagged step belongs to the job of the tagged step before it (COMBTRAN STEP10, CREASTMT STEP020)
    jobs = dict(zip(nightly["step_cases"], nightly["step_jobs"]))
    assert jobs["combtran-step10-idcams"] == "COMBTRAN"
    assert jobs["creastmt-step020"] == "CREASTMT"
    assert jobs["carddemo-tranidx"] == "TRANIDX"


def test_every_step_equal_proves_every_job():
    rep = {"proven": True, "steps": [_step(c) for c in NIGHTLY["step_cases"]]}
    assert s2.jobs_from_report(NIGHTLY, rep) == (["A", "B", "C", "D"], [])


def test_a_later_jobs_refusal_keeps_the_earlier_jobs():
    steps = [_step(c) for c in NIGHTLY["step_cases"][:-1]]
    steps.append(_step("d1", ok=False, model_only=True, stopped="the IDCAMS model refuses: ... IDC1646I ..."))
    assert s2.jobs_from_report(NIGHTLY, {"steps": steps}) == (["A", "B", "C"], ["D"])


def test_a_failure_in_the_first_job_proves_nothing_after_it():
    rep = {"steps": [_step("a1", ok=False, stopped="DIFFERS")]}  # the chain stops: nothing later ran
    assert s2.jobs_from_report(NIGHTLY, rep) == ([], ["A"])


def test_a_failure_inside_a_job_fails_it_and_everything_downstream_is_unproven():
    steps = [_step("a1"), _step("b1"), _step("b2", ok=False)]
    assert s2.jobs_from_report(NIGHTLY, {"steps": steps}) == (["A"], ["B"])


def test_steps_ibm_bypasses_count_as_ibms_outcome():
    steps = [_step("a1"), _step("b1"), _step("d1")]  # IBM ends B at b1 (ICE043A): b2 is bypassed, D still runs
    rep = {"steps": steps, "ibm_stop": {"step": "b1", "job": "B", "not_reached": ["b2"]}}
    info = {**NIGHTLY, "step_cases": ["a1", "b1", "b2", "d1"], "step_jobs": ["A", "B", "B", "D"]}
    assert s2.jobs_from_report(info, rep) == (["A", "B", "D"], [])


def test_a_model_only_or_cobol_only_step_is_not_equal():
    for flag in ("model_only", "cobol_only"):
        steps = [_step("a1", **{flag: True})]
        info = {**NIGHTLY, "step_cases": ["a1"], "step_jobs": ["A"]}
        assert s2.jobs_from_report(info, {"steps": steps}) == ([], ["A"])


def test_a_job_failed_in_any_case_is_not_credited():
    rows = [
        {"case": "x", "corpus": "est", "declared_jobs": ["A", "B"], "passed": False,
         "proven_jobs": ["A", "B"], "failed_jobs": []},
        {"case": "y", "corpus": "est", "declared_jobs": ["B"], "passed": False, "proven_jobs": [], "failed_jobs": ["B"]},
    ]  # fmt: skip
    assert s2.proven_jobs_by_estate(rows) == {"est": ["A"]}


def test_a_synthetic_job_name_is_still_filtered_by_the_census():
    rows = [{"case": "x", "corpus": "est", "declared_jobs": ["A-FORGED", "A"], "passed": True,
             "proven_jobs": ["A", "A-FORGED"], "failed_jobs": []}]  # fmt: skip
    assert s2.proven_jobs_by_estate(rows, {"est": {"A"}}) == {"est": ["A"]}


def test_result_row_from_the_nightlys_report_shape():
    steps = [_step(c) for c in NIGHTLY["step_cases"][:-1]]
    steps.append(_step("d1", ok=False, model_only=True, stopped="refused (IDC1646I)"))
    row = s2.result_row(NIGHTLY, {"proven": False, "steps": steps}, False, "NOT_PROVEN", 5)
    assert row["proven_jobs"] == ["A", "B", "C"]
    assert row["failed_jobs"] == ["D"]
    assert row["stopped"] == ["d1: refused (IDC1646I)"]
    assert s2.proven_jobs_by_estate([row]) == {"est": ["A", "B", "C"]}


def test_result_row_with_no_report_uses_the_case_verdict():
    row = s2.result_row(NIGHTLY, None, False, "ERROR", 0)
    assert row["proven_jobs"] == []
    assert row["failed_jobs"] == ["A", "B", "C", "D"]
    assert s2.result_row(NIGHTLY, None, True, "ERROR", 0)["proven_jobs"] == ["A", "B", "C", "D"]
