"""#10497: CardDemo's four IMS program jobs as one-step job cases, and what the job harness still refuses."""

import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_job  # noqa: E402

JOBS = ROOT / "tests/equivalence/jobs"
IMS_JOBS = ["cbpaup0j", "loadpadb", "unldgsam", "unldpadb"]
STEP = {"corpus": "c", "program": "P", "job": "J", "datasets": {}, "ims": {}}


@pytest.mark.parametrize("name", IMS_JOBS)
def test_each_ims_job_passes_the_job_rules(name):
    job = json.loads((JOBS / f"carddemo-job-{name}.json").read_text())

    def load(case):
        return json.loads((ROOT / "tests/equivalence" / case / "case.json").read_text())

    assert job["job"] == name.upper()
    equivalence_job.check_job(job, equivalence_job.load_steps(job, load))


@pytest.mark.parametrize(
    ("job", "cases", "why"),
    [
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "job": "OTHER"}}, "at least two"),
        ({"steps": [{"case": "a"}]}, {"a": STEP}, "at least two"),
        ({"job": "J", "steps": [{"case": "a"}, {"case": "b"}]}, {"a": STEP, "b": {**STEP, "ims": None}}, "ims step"),
        ({"job": "J", "steps": [{"case": "a", "inputs": {}}]}, {"a": STEP}, "ims step"),
        ({"job": "J", "steps": [{"case": "a", "gdg_out": {}}]}, {"a": STEP}, "ims step"),
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "db2": {}}}, "db2 step"),
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "kind": "cics"}}, "cics step"),
        ({"job": "J", "steps": [{"case": "a"}]}, {"a": {**STEP, "kind": "call"}}, "call step"),
    ],
)
def test_an_ims_step_is_accepted_only_alone(job, cases, why):
    with pytest.raises(equivalence_job.Unsupported, match=why):
        equivalence_job.check_job(job, cases)


@pytest.fixture
def swept(tmp_path, monkeypatch):
    """A tests/equivalence tree with one case of each kind, and the det translator stubbed."""
    cases = {"unrecorded": None, "listed": None, "model": {"port": {}}, "recorded": {"port": {"det_port": True}}}
    for name, evidence in cases.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "case.json").write_text("{}")
        if evidence:
            (tmp_path / name / "evidence.json").write_text(json.dumps(evidence))
    (tmp_path / "ported/port").mkdir(parents=True)
    (tmp_path / "ported/case.json").write_text("{}")
    (tmp_path / "det_sweep_baseline.json").write_text(json.dumps({"det": {"listed": "#1"}}))
    monkeypatch.setattr(equivalence_job, "JOBS", tmp_path / "jobs")
    stub = types.SimpleNamespace(estate=lambda _corpus, _work: None, port_case=lambda *_: {})
    monkeypatch.setitem(sys.modules, "det_port", stub)
    return tmp_path


@pytest.mark.parametrize("name", ["unrecorded", "recorded"])
def test_a_swept_case_with_no_committed_port_is_translated(swept, name):
    assert equivalence_job.det_port_dir(name, {}, swept, swept) == swept / name / "port"


@pytest.mark.parametrize("name", ["listed", "model", "ported", "no-such-case"])
def test_every_other_case_is_not_translated(swept, name):
    assert equivalence_job.det_port_dir(name, {}, swept, swept) is None
