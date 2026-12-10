"""#10497: a Db2 program job as a one-step job case (CardDemo MNTTRDB2), and what the job harness still refuses."""

import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_job  # noqa: E402

JOB = ROOT / "tests/equivalence/jobs/carddemo-job-mnttrdb2.json"
PLAIN = {"corpus": "c", "program": "P", "job": "J", "datasets": {}}
STEP = {**PLAIN, "db2": {"ddl": []}}


def _load(case):
    return json.loads((ROOT / "tests/equivalence" / case / "case.json").read_text())


def test_the_mnttrdb2_job_passes_the_job_rules():
    job = json.loads(JOB.read_text())
    cases = equivalence_job.load_steps(job, _load)
    assert job["job"] == "MNTTRDB2"
    assert cases["carddemo-cobtupdt"]["db2"]["compare"] == ["CARDDEMO.TRANSACTION_TYPE"]
    equivalence_job.check_job(job, cases)


@pytest.mark.parametrize(
    ("job", "cases", "why"),
    [
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "job": "OTHER"}}, "at least two"),
        ({"steps": [{"case": "a"}]}, {"a": STEP}, "at least two"),
        ({"job": "J", "steps": [{"case": "a"}, {"case": "b"}]}, {"a": STEP, "b": PLAIN}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a"}, {"case": "b"}]}, {"a": PLAIN, "b": STEP}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a", "feeds": {}}]}, {"a": STEP}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a", "inputs": {}}]}, {"a": STEP}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a", "gdg_in": {}}]}, {"a": STEP}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "kind": "cics"}}, "cics step"),
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "kind": "call"}}, "call step"),
    ],
)
def test_a_db2_step_is_accepted_only_alone(job, cases, why):
    with pytest.raises(equivalence_job.Unsupported, match=why):
        equivalence_job.check_job(job, cases)


@pytest.fixture
def db2_calls(monkeypatch):
    calls = []
    stub = types.SimpleNamespace(
        hold_lock=lambda: calls.append("lock"), create=lambda _case, corpus: calls.append(("create", corpus))
    )
    monkeypatch.setitem(sys.modules, "equivalence_db2", stub)
    return calls


def test_a_db2_step_takes_a_database_then_creates_its_tables(db2_calls):
    equivalence_job._prepare_db2(STEP, Path("estate"))
    assert db2_calls == ["lock", ("create", Path("estate"))]


@pytest.mark.parametrize("case", [{}, {"ims": {}}, {"datasets": {}}])
def test_a_step_with_no_db2_touches_no_database(db2_calls, case):
    equivalence_job._prepare_db2(case, Path("estate"))
    assert db2_calls == []
