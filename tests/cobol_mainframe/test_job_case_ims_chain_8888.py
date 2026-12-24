"""#8888 S4: an IMS database handed from step to step of a job case, and what the hand-over refuses."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_ims  # noqa: E402
import equivalence_job as ej  # noqa: E402
import equivalence_job_ims as job_ims  # noqa: E402

CYCLE = json.loads((ROOT / "tests/equivalence/jobs/carddemo-job-s4-authorizations.json").read_text(encoding="utf-8"))
DB = "IMS DBPAUTP0"
ONE = {"name": "D", "segments": [{"name": "ROOT", "bytes": 2}]}
SEG = b"ROOT    "


def _check(job):
    def load(case):
        return json.loads((ROOT / "tests/equivalence" / case / "case.json").read_text(encoding="utf-8"))

    ej.check_job(job, ej.load_steps(job, load))


def _step(job, case):
    return next(s for s in job["steps"] if s["case"] == case)


def test_the_authorization_cycle_passes_the_job_rules():
    _check(CYCLE)


def _unfeed(job):
    del _step(job, "carddemo-cbpaup0c")["feeds"]


def _skip_the_task(job):
    _step(job, "carddemo-cbpaup0c")["feeds"][DB]["step"] = "carddemo-paudblod"


def _feed_the_load(job):
    _step(job, "carddemo-paudblod")["feeds"][DB] = {"step": "carddemo-dbunldgs", "dd": DB}


def _another_database(job):
    _step(job, "carddemo-dbunldgs")["feeds"][DB]["dd"] = "IMS PASFLDBD"


def _no_job(job):
    del _step(job, "carddemo-dbunldgs")["job"]


def _extra(job):
    _step(job, "carddemo-dbunldgs")["parm"] = "X"


def _restart(job):
    job["restart"] = {"step": "carddemo-dbunldgs"}


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_unfeed, "the case's seed is not it"),  # it would silently go back to the shipped database
        (_skip_the_task, "last left by carddemo-copaus1c"),
        (_feed_the_load, "starts with no DBPAUTP0"),
        (_another_database, "feed IMS DBPAUTP0 is"),
        (_no_job, "ims step is not modelled"),
        (_extra, "parm|ims step"),
        (_restart, "restart is not modelled"),
    ],
)
def test_a_broken_hand_over_is_refused(change, why):
    job = copy.deepcopy(CYCLE)
    change(job)
    with pytest.raises(ej.Unsupported, match=why):
        _check(job)


@pytest.mark.parametrize("replies", [{}, {"NO.SUCH.QUEUE": "x"}, {"CARD.DEMO.REPLY.AUTH": " "}])
def test_a_reply_names_a_queue_of_the_case_and_a_text(replies):
    job = copy.deepcopy(CYCLE)
    job["steps"][0]["cics"]["replies"] = replies
    with pytest.raises(ej.Unsupported, match="cics replies"):
        _check(job)


def test_a_task_that_left_another_reply_or_none_is_seen():
    left = [{"event": "MQ-QUEUES", "queues": {"R": ["00 " + b"id,05,4100".hex()], "E": []}}]
    assert job_ims.replies_not_left({"R": "05,4100"}, left, "latin-1") == []
    assert job_ims.replies_not_left({"R": "00,0000"}, left, "latin-1")
    assert job_ims.replies_not_left({"E": "x"}, left, "latin-1")
    assert job_ims.replies_not_left({"R": "05"}, [], "latin-1")


def _seed(tmp_path, data, scenario=None):
    (tmp_path / "db").write_bytes(data)
    case = {"ims": {"seed": {"D": {"left": str(tmp_path / "db")}}}}
    return equivalence_ims.seed(case, tmp_path, "D", ONE, scenario)


def test_the_next_step_starts_from_the_very_bytes_left(tmp_path):
    assert _seed(tmp_path, SEG + b"\x00\xff" + SEG + b"ab") == SEG + b"\x00\xff" + SEG + b"ab"


@pytest.mark.parametrize("data", [SEG + b"a", SEG + b"ab" + b"RO", b"OTHER   ab"])
def test_bytes_that_are_not_whole_segments_are_refused(tmp_path, data):
    with pytest.raises(equivalence_ims.Unsupported, match="earlier step left"):
        _seed(tmp_path, data)


def test_nothing_is_inserted_into_a_database_that_was_left(tmp_path):
    with pytest.raises(equivalence_ims.Unsupported, match="nothing is inserted"):
        _seed(tmp_path, SEG + b"ab", {"ims_seed": {"D": {"insert": []}}})


def _hand(tmp_path, monkeypatch, usage="COMP-3", outputs=None):
    monkeypatch.setattr(equivalence_ims, "_layout", lambda *_: [{"name": "F", "usage": usage}])
    monkeypatch.setattr(equivalence_ims, "dbd_definitions", lambda *_: {"D": ONE})
    case = {"ims": {"seed": {"D": {"unload": "shipped"}}, "segments": {"ROOT": {}}}}
    step = {"case": "b", "feeds": {"IMS D": {"step": "a", "dd": "IMS D"}}}
    given = {"a": {"IMS D": SEG + b"ab"}} if outputs is None else outputs
    return case, job_ims.hand_over(case, step, given, tmp_path, tmp_path / "feeds" / "2-b")


def test_the_step_is_seeded_with_what_was_left_not_with_its_own_seed(tmp_path, monkeypatch):
    case, (seeded, said) = _hand(tmp_path, monkeypatch)
    assert Path(seeded["ims"]["seed"]["D"]["left"]).read_bytes() == SEG + b"ab"
    assert said == {"IMS D": "a.IMS D (1 segments)"}
    assert case["ims"]["seed"]["D"] == {"unload": "shipped"}


@pytest.mark.parametrize("kw, why", [({"usage": "COMP-5"}, "COMP-5"), ({"outputs": {"a": {}}}, "left no IMS D")])
def test_a_database_that_cannot_be_handed_over_is_refused(tmp_path, monkeypatch, kw, why):
    with pytest.raises(ej.Unsupported, match=why):
        _hand(tmp_path, monkeypatch, **kw)
