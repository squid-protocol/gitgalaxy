"""#11323: one launch of a generated job is held step by step: an earlier step that wrote other records, wrote none, or ended
with another return code is a difference, and a case may name only compared outputs of earlier steps."""

import copy
from pathlib import Path

import equivalence_java as java_side
import equivalence_job as ej
import pytest

KSDS, BKUP = "APP.KSDS", "APP.BKUP"
WHOLE = {
    "starts": {KSDS: {"step": "load", "dd": "VSAM"}},
    "writes": {"S1.PRC001": {"step": "unload", "dd": "OUT", "dsn": BKUP}},
}
JOB = {
    "steps": [
        {"case": "load", "idcams": {"dds": {"VSAM": {"cluster": KSDS, "reclen": 4}}}},
        {"case": "unload", "idcams": {"dds": {"OUT": {"reclen": 4, "compare": True}, "IN": {"reclen": 4}}}},
        {"case": "report", "forged_job": {"job": "RPT", "step": "S2", "whole_job": WHOLE}},
    ]
}
REPORT = {"steps": [{"case": "load", "rc": 0}, {"case": "unload", "rc": 0}]}
OUTPUTS = {"load": {"VSAM": b"aaaabbbb"}, "unload": {"OUT": b"aaaabbbb"}}


def _compare(wrote=b"aaaabbbb", codes=b"S1.PRC001 RC=0\nS2 RC=0\n", outputs=None):
    java = {java_side.JOB_STEP_CODES: codes}
    if wrote is not None:
        java[java_side.job_step_key("S1.PRC001")] = wrote
    return ej.compare_whole_job(JOB, 2, {}, outputs or OUTPUTS, REPORT, java)["S1.PRC001"]


def test_the_same_records_and_return_code_are_equal():
    got = _compare()
    assert got["ok"] and got["equal"] == got["records"] == 2


@pytest.mark.parametrize(
    "change",
    [
        {"wrote": b"aaaabbbX"},
        {"wrote": b"aaaa"},
        {"wrote": b"aaaabbbbcccc"},
        {"wrote": b"bbbbaaaa"},  # the same records in another order
        {"wrote": None},
        {"codes": b"S1.PRC001 RC=4\nS2 RC=0\n"},
        {"codes": b"S2 RC=0\n"},  # the launch never ran the step
        {"wrote": b"", "outputs": {"unload": {"OUT": b""}}},  # nothing moved shows nothing
        {"outputs": {"load": {}}},
    ],
)
def test_anything_else_the_step_did_is_a_difference(change):
    assert not _compare(**change)["ok"]


def test_bytes_that_are_not_whole_records_are_refused():
    with pytest.raises(ej.Unsupported, match="whole records"):
        _compare(wrote=b"aaaa\nbbbb\n")


def test_the_job_is_staged_with_what_the_reference_side_left(tmp_path):
    staged = ej.stage_whole_job(JOB, 2, {}, OUTPUTS, tmp_path)
    assert Path(staged[KSDS]).read_bytes() == b"aaaabbbb"
    with pytest.raises(ej.Unsupported, match="left no"):
        ej.stage_whole_job(JOB, 2, {}, {}, tmp_path)


def _changed(path, value):
    job = copy.deepcopy(JOB)
    at = job["steps"][2]["forged_job"]["whole_job"]
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return job


def test_the_named_steps_pass_the_check():
    ej.check_whole_job(JOB, 2, {})


@pytest.mark.parametrize(
    "path, value, why",
    [
        (("writes",), {}, "writes something"),
        (("writes", "S1.PRC001", "dd"), "IN", "not a compared output"),
        (("writes", "S1.PRC001", "dd"), "NOPE", "no earlier step"),
        (("writes", "S1.PRC001", "step"), "report", "no earlier step"),
        (("starts", KSDS, "step"), "report", "no earlier step"),
        (("stubs",), {}, "is {'starts', 'writes'}"),
    ],
)
def test_a_wrong_name_is_refused(path, value, why):
    with pytest.raises(ej.Unsupported, match=why):
        ej.check_whole_job(_changed(path, value), 2, {})


def test_the_launch_stages_the_starts_and_keeps_what_each_step_wrote():
    before, after = java_side.whole_job_java({"whole_job": WHOLE, "stage": {KSDS: "/w/ksds.dat"}})
    assert '"/w/ksds.dat"' in before and f'datasets.resolve("{KSDS}")' in before
    assert f'keepWritten("{BKUP}", "JOB S1.PRC001");' in after
    assert java_side.whole_job_java({}) == ("", "")
    with pytest.raises(SystemExit, match="not JCL step or data set names"):
        java_side.whole_job_java({"whole_job": {**WHOLE, "starts": {'x"); evil("': {}}}})
