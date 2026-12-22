"""#11324 S4: a CICS step in a job case -- one online task, its datasets handed in and left out."""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_cics  # noqa: E402
import equivalence_job as ej  # noqa: E402
import mainframe_corpus as mc  # noqa: E402

FILES = {"T.KSDS": {"reclen": 4, "keys": [{"offset": 0, "length": 2}], "compare": True}}
CASE = {"name": "pay", "kind": "cics", "program": "PAYC", "corpus": "c",
        "datasets": {"T.KSDS": {"input": "app/t.txt", "append": "@case/more.txt"}, "X.KSDS": {"input": "app/x.txt"}},
        "scenarios": [{"name": "look"}, {"name": "pay"}]}  # fmt: skip
FACTS = [{"base": "T.KSDS", "reclen": 4, "key_offset": 0, "key_length": 2}]


def _job(**step):
    pay = {"case": "pay", "cics": {"scenario": "pay", "files": copy.deepcopy(FILES)}, **step}
    return {"kind": "job", "steps": [{"case": "load"}, pay]}


def _cases(job):
    load = {"datasets": {"OUT": {"reclen": 4, "keys": [{"offset": 0, "length": 2}], "compare": True,
                                 "organization": "indexed"}}}  # fmt: skip
    return ej.load_steps(job, lambda name: copy.deepcopy(CASE if name == "pay" else load))


def test_a_cics_step_reads_an_earlier_steps_dataset():
    job = _job(feeds={"T.KSDS": {"step": "load", "dd": "OUT"}})
    cases = _cases(job)
    ej.check_job(job, cases)
    assert cases["pay"]["datasets"]["T.KSDS"]["organization"] == "indexed"


@pytest.mark.parametrize(
    "change, said",
    [
        ({"gdg_out": {"T.KSDS": "B"}}, "takes no gdg_out"),
        ({"cics": {"scenario": "none", "files": FILES}}, "is not one scenario"),
        ({"feeds": {"X.KSDS": {"step": "load", "dd": "OUT"}}}, "needs its layout"),
        ({"inputs": {"Y.KSDS": "@corpus/app/y.txt"}}, "not datasets of the case"),
    ],
)
def test_a_cics_step_refuses_what_it_does_not_model(change, said):
    job = _job(**change)
    with pytest.raises(ej.Unsupported, match=said):
        ej.check_job(job, _cases(job))


def test_an_online_case_without_cics_stays_refused():
    job = {"kind": "job", "steps": [{"case": "load"}, {"case": "pay"}]}
    with pytest.raises(ej.Unsupported, match="a cics step is not modelled"):
        ej.check_job(job, _cases(job))


def test_a_cics_file_is_a_dataset_of_the_case():
    job = _job()
    job["steps"][1]["cics"]["files"] = {"Z.KSDS": {"reclen": 4}}
    with pytest.raises(ej.Unsupported, match="must be a dataset of the case"):
        _cases(job)


def _run(tmp_path, monkeypatch, verdict):
    """One step over a stand-in harness that leaves the KSDS out of key order."""
    seen = {}

    def run_case(case, corpus, work, **kw):
        seen["case"] = case
        left = work / "cobol" / "scenarios" / "pay" / "files"
        left.mkdir(parents=True)
        (left / "T.KSDS").write_bytes(b"02bb01aa")
        report = {"proven": True, "files": FACTS, "refused": {}, "outputs": {"pay": {}}, **verdict}
        (work / "report.json").write_text(json.dumps(report), encoding="utf-8")
        return 0 if report["proven"] else 1

    monkeypatch.setattr(equivalence_cics, "run_case", run_case)
    monkeypatch.setattr(mc, "select", lambda names: [names[0]])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    job = _job(feeds={"T.KSDS": {"step": "load", "dd": "OUT"}})
    outputs, report = {"load": {"OUT": b"01aa"}}, {"steps": []}
    api = SimpleNamespace(data_encoding=lambda case: "latin-1")
    ok = ej._cics_step(api, 1, job["steps"][1], _cases(job)["pay"], outputs, report, tmp_path, True, None, False)
    return ok, outputs, report["steps"][-1], seen.get("case")


def test_one_task_is_fed_and_leaves_its_file_in_key_order(tmp_path, monkeypatch):
    ok, outputs, row, ran = _run(tmp_path, monkeypatch, {})
    assert ok and row["ok"]
    assert outputs["pay"] == {"T.KSDS": b"01aa02bb"}
    assert row["outputs"] == {"T.KSDS": {"equal": 2, "records": 2}}
    assert [s["name"] for s in ran["scenarios"]] == ["pay"]
    fed = ran["datasets"]["T.KSDS"]
    assert Path(fed["input"]).read_bytes() == b"01aa\n" and "append" not in fed


@pytest.mark.parametrize(
    "verdict",
    [
        {"proven": False},
        {"refused": {"pay": "not run"}, "outputs": {}},
        {"files": [{**FACTS[0], "reclen": 8}]},
        {"files": []},
    ],
)
def test_a_task_that_is_not_proven_fails_the_step(tmp_path, monkeypatch, verdict):
    ok, _, row, _ = _run(tmp_path, monkeypatch, verdict)
    assert not ok and not row["ok"] and row["stopped"]


TYPED = {"name": "typed-here", "aid": "DFHENTER", "receive": {"M": {"ID": "02"}}}


def test_a_step_may_type_its_own_screen():
    job = _job(cics={"scenario": TYPED, "files": FILES})
    ej.check_job(job, _cases(job))
    assert ej._cics_task("pay", CASE, TYPED) == TYPED
    assert ej._cics_task("pay", CASE, "pay") == {"name": "pay"}


@pytest.mark.parametrize(
    "scenario, said",
    [
        ({"name": "typed-here"}, "a stated scenario is"),
        ({"aid": "DFHENTER"}, "a stated scenario is"),
        ({**TYPED, "name": "../up"}, "a stated scenario is"),
        ({**TYPED, "clock": "x"}, "a stated scenario is"),
        ({**TYPED, "name": "look"}, "already a scenario of the case"),
    ],
)
def test_a_stated_screen_is_refused_when_it_is_not_one(scenario, said):
    job = _job(cics={"scenario": scenario, "files": FILES})
    with pytest.raises(ej.Unsupported, match=said):
        ej.check_job(job, _cases(job))
