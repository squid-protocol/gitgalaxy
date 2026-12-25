"""s_ladder.py: each operating job gets one rung and one blocker, read from the committed records."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s2_job_proofs
import s3_job_proofs
import s_ladder

S2 = {
    "proven_jobs": ["DONE", "HALF", "NORUN"],
    "unprovable_jobs": {"FTPJOB": {"program": "FTP", "kind": "no_oracle", "issue": "#1"}},
    "assumed_jobs": {"GUESS": {"cases": ["g"], "register": "F4", "issue": "#2"}},
}
S3 = {
    "proven_jobs": ["DONE"],
    "not_proven": {"HALF": "not run equal through the generated job: S2, S3", "NORUN": "no forged run of the job"},
}
WIRED = {"DONE", "HALF", "NORUN", "FTPJOB", "GUESS", "NEW"}
CASES = [
    {"case": "chain-of-three", "steps": 3, "verdict": "PROVEN"},
    {"case": "alone", "steps": 1, "verdict": "PROVEN"},
]


@pytest.mark.parametrize(
    ("job", "rung", "group", "detail"),
    [
        ("DONE", "S3", "", ""),
        ("HALF", "S2", "S3, not run equal through the generated job", "S2, S3"),
        ("NORUN", "S2", "S3, no forged run: why alone", "steps"),  # the shortest case explains the job
        ("FTPJOB", "S1", "unprovable (S2): no oracle runs it", "FTP, #1"),
        ("GUESS", "S1", "assumed (S2): register F4", "#2"),
        ("NEW", "S1", "no chain proof (S2)", "chain-of-three PROVEN; alone PROVEN"),
        ("HOLE", "S0", "not wired (S1)", "s1_wired.py names the hole"),
    ],
)
def test_a_job_has_one_rung_and_one_blocker(job, rung, group, detail):
    got = s_ladder.classify("est", job, WIRED, S2, S3, CASES, lambda name: (f"why {name}", "steps"))
    assert (got.rung, got.group, got.detail) == (rung, group, detail)


def test_no_s3_record_is_not_measured_never_not_proven():
    assert s_ladder.classify("est", "DONE", WIRED, S2, None, []).group == "S3 not measured"


def test_groups_are_biggest_first_and_unprovable_work_is_last():
    jobs = [s_ladder.Job("e", str(i), "S1", g) for i, g in enumerate(["unprovable (S2): x"] * 3 + ["b", "a", "a", ""])]
    assert [(g, len(m)) for g, m in s_ladder.groups(jobs)] == [("a", 2), ("b", 1), ("unprovable (S2): x", 3)]


def test_the_survey_agrees_with_the_committed_records():
    jobs = s_ladder.survey()
    s2, s3 = s2_job_proofs.load(), s3_job_proofs.load()
    for estate in {j.estate for j in jobs}:
        mine = [j for j in jobs if j.estate == estate]
        assert {j.job for j in mine if j.rung >= "S2"} == set(s2.get(estate, []))
        assert {j.job for j in mine if j.rung == "S3"} == set(s3.get(estate, []))
    assert all(bool(j.group) == (j.rung != "S3") for j in jobs)


def test_a_repeated_job_name_shows_its_member():
    jobs = [s_ladder.Job("e", "SAME", "S1", "g", file=f"{x}.jcl") for x in "ab"]
    text = s_ladder.render(jobs)
    assert "SAME [a.jcl]" in text and "SAME [b.jcl]" in text and "[1] " not in text


def test_an_unknown_estate_is_an_error():
    with pytest.raises(SystemExit):
        s_ladder.survey("no-such-estate")


def test_a_job_the_owner_allowed_on_an_assumption_is_counted_apart(monkeypatch):
    monkeypatch.setattr(s2_job_proofs, "ASSUMED_CREDIT", frozenset({("est", "GUESS")}))
    got = s_ladder.classify("est", "GUESS", WIRED, S2, S3, CASES)
    assert (got.rung, got.assumed) == ("S1", "S2")
    assert s_ladder.classify("other", "GUESS", WIRED, S2, S3, CASES).assumed == ""  # no ruling, no credit
    assert "est: 1 operating jobs; S1 1, S2 0 (+1 assumed), S3 0" in s_ladder.render([got])
    s3 = {**S3, "assumed_jobs": {"GUESS": {"register": "F4"}}}
    up = s_ladder.classify("est", "GUESS", WIRED, S2, s3, CASES)
    assert (up.rung, up.assumed) == ("S1", "S3")
    assert "S1 1, S2 0 (+1 assumed), S3 0 (+1 assumed)" in s_ladder.render([up])
    assert s_ladder.classify("other", "GUESS", WIRED, S2, s3, CASES).assumed == ""
    s3 = {**S3, "assumed_not": {"GUESS": "no forged run of the job"}}
    assert "not at S3 (assumed): no forged run" in s_ladder.classify("est", "GUESS", WIRED, S2, s3, CASES).detail


def test_only_jobs_recorded_as_assumed_have_a_ruling_and_none_is_proven():
    recorded = s2_job_proofs.load_assumed()
    for estate, job in s2_job_proofs.ASSUMED_CREDIT:
        assert job in recorded[estate] and job not in s2_job_proofs.load()[estate]
        assert job not in s3_job_proofs.load().get(estate, [])
        row = json.loads(s3_job_proofs.RECORD.read_text(encoding="utf-8"))["estates"][estate]
        assert (job in row.get("assumed_jobs", {})) != (
            job in row.get("assumed_not", {})
        )  # its S3 is stated either way
    for estate, jobs in s3_job_proofs.load_assumed().items():
        for job, why in jobs.items():
            assert (estate, job) in s2_job_proofs.ASSUMED_CREDIT
            assert why["register"] == recorded[estate][job]["register"]
