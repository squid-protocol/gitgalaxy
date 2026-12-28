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


SHAPE = "INDEXED=true NUMBERED=false KEYS(2 0) RECORDSIZE(4 4) REUSE=false RECORDS=0 BYTES=0"


def _defining(**step):
    job = copy.deepcopy(JOB)
    whole = {"starts": {}, "writes": {}, "defines": {"S0": {"step": "load", "dd": "VSAM", "dsn": KSDS, **step}}}
    job["steps"][2]["forged_job"]["whole_job"] = whole
    return job


def _defined(left=SHAPE, codes=b"S0 RC=0\n", reference=SHAPE):
    report = {"steps": [{"case": "load", "rc": 0, "clusters": {"VSAM": reference} if reference else {}}]}
    java = {java_side.JOB_STEP_CODES: codes, **({java_side.job_step_key("S0"): left.encode()} if left else {})}
    return ej.compare_whole_job(_defining(), 2, {}, {}, report, java)["S0"]["ok"]


def test_a_define_step_is_held_to_the_cluster_it_leaves():
    ej.check_whole_job(_defining(), 2, {})
    assert _defined()


@pytest.mark.parametrize(
    "change",
    [
        {"left": SHAPE.replace("KEYS(2 0)", "KEYS(2 1)")},
        {"left": SHAPE.replace("RECORDS=0 BYTES=0", "RECORDS=1 BYTES=4")},  # the old cluster was never deleted
        {"left": None},
        {"left": None, "reference": None},
        {"codes": b"S0 RC=8\n"},
    ],
)
def test_another_cluster_or_none_is_a_difference(change):
    assert not _defined(**change)


def test_the_job_starts_with_an_old_cluster_that_holds_a_record(tmp_path):
    staged = ej.stage_whole_job(_defining(), 2, {}, {}, tmp_path)
    assert Path(staged[KSDS]).read_bytes() == b"XXXX"


def test_a_define_names_the_cluster_of_its_reference_step():
    with pytest.raises(ej.Unsupported, match="is not the cluster"):
        ej.check_whole_job(_defining(dsn="APP.OTHER"), 2, {})


def test_install_tokens_fill_the_estate_or_are_refused(tmp_path):
    estate = tmp_path / "06_skeleton" / "estate.json"
    estate.parent.mkdir()
    estate.write_text('{"dsn": "@HLQ@.CUSTOMER"}')
    java_side.install_tokens(tmp_path, {"@HLQ@": "APP.ONE"})
    assert estate.read_text() == '{"dsn": "APP.ONE.CUSTOMER"}'
    for tokens in ({"@HLQ@": "APP"}, {"HLQ": "APP"}, {"@HLQ@": '"x'}):  # no longer there, no token, no name
        with pytest.raises(SystemExit):
            java_side.install_tokens(tmp_path, tokens)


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
        (("writes",), {}, "writes or defines something"),
        (("writes", "S1.PRC001", "dd"), "IN", "not a compared output"),
        (("writes", "S1.PRC001", "dd"), "NOPE", "no other step"),
        (("writes", "S1.PRC001", "step"), "report", "no other step"),
        (("starts", KSDS, "step"), "report", "no earlier step"),
        (("stubs",), {}, "is {'starts', 'writes', 'defines'}"),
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


@pytest.mark.parametrize(("code", "ok"), [("BYPASSED", True), ("RC=0", False), (None, False)])
def test_a_step_after_ibms_stop_must_be_bypassed_by_the_launch(monkeypatch, code, ok):
    job = {**copy.deepcopy(JOB), "ibm_bypasses": ["S3"]}
    monkeypatch.setattr(ej, "ibm_stop", lambda j: 2)
    codes = b"S1.PRC001 RC=0\nS2 RC=16\n" + (f"S3 {code}\n".encode() if code else b"")
    java = {java_side.JOB_STEP_CODES: codes, java_side.job_step_key("S1.PRC001"): b"aaaabbbb"}
    assert ej.compare_whole_job(job, 2, {}, OUTPUTS, REPORT, java)["S3"]["ok"] is ok


# ---- the feeds of an operating cycle (#11324) ----
RECODE = {"step": "load", "dd": "VSAM", "recode": "cp037"}


def test_a_copied_ebcdic_file_is_read_as_the_readers_text():
    left = {"load": {"VSAM": "AB 1".encode("cp037")}}
    assert ej.fed_bytes(left, RECODE, "ascii") == b"AB 1"
    assert ej.fed_bytes(left, RECODE, "cp037") == left["load"]["VSAM"]
    assert ej.fed_bytes({}, RECODE, "ascii") is None


def test_bytes_that_are_not_text_are_never_recoded():
    with pytest.raises(ej.Unsupported, match="is not text"):
        ej.fed_bytes({"load": {"VSAM": b"\xc1\x00"}}, RECODE, "ascii")


KEY, ALT = {"offset": 0, "length": 2}, {"offset": 2, "length": 2}


def _feed(feed=RECODE, reader="cics", keys=(KEY,), src_kind="idcams", **out):
    base = {"organization": "indexed", "reclen": 4, "keys": [KEY], "compare": True, **out}
    cases = {"load": {"kind": src_kind, "datasets": {"VSAM": base}}}
    spec = {"organization": "indexed", "reclen": 4, "keys": list(keys)}
    ej._check_feed("read", "F", feed, {"kind": reader, "datasets": {"F": spec}}, ["load"], cases)


def test_a_reader_may_take_an_idcams_cluster_with_its_own_alternate_keys():
    _feed()
    _feed(keys=(KEY, ALT))
    _feed(organization="sequential", path=True)  # a task reads the base through its alternate index


@pytest.mark.parametrize(
    "change",
    [
        {"feed": {**RECODE, "recode": "cp1047"}},
        {"feed": {**RECODE, "encoding": "x"}},
        {"src_kind": "batch"},  # only what IDCAMS copied is a shipped file's own bytes
        {"reader": "idcams"},
        {"keys": (ALT, KEY)},  # another primary key
        {"organization": "sequential"},  # a flat file is no keyed file
        {"organization": "sequential", "path": True, "reader": "batch"},
    ],
)
def test_any_other_feed_of_a_copied_file_is_refused(change):
    with pytest.raises(ej.Unsupported):
        _feed(**change)


def _input_start(step=None, spec=None):
    """A job whose first step's input DD is what the generated job finds (#12139)."""
    cases = {"sort": {"datasets": {"SORTIN": spec or {"input": "in.txt", "reclen": 4}}}}
    whole = {"starts": {"APP.TRANS": {"step": "sort", "dd": "SORTIN"}}, "writes": {}}
    whole["writes"]["SRT"] = {"step": "sort", "dd": "SORTOUT", "dsn": "APP.WORK"}
    cases["sort"]["datasets"]["SORTOUT"] = {"reclen": 4, "compare": True}
    job = {"steps": [{"case": "sort", **(step or {})}, {"case": "report", "forged_job": {"whole_job": whole}}]}
    return job, cases


def test_an_input_start_is_the_records_the_reference_step_read(tmp_path):
    job, cases = _input_start()
    ej.check_whole_job(job, 1, cases)
    staged = ej.stage_whole_job(job, 1, cases, {"sort": {"SORTOUT": b"bbbb"}}, tmp_path, {"sort": {"SORTIN": b"zzzz"}})
    assert Path(staged["APP.TRANS"]).read_bytes() == b"zzzz"
    with pytest.raises(ej.Unsupported, match="left no"):  # nothing read: never an empty or made-up file
        ej.stage_whole_job(job, 1, cases, {}, tmp_path, {})


def test_a_compared_output_that_is_missing_never_falls_back_to_the_input(tmp_path):
    job, cases = _input_start(spec={"input": "in.txt", "reclen": 4, "compare": True})
    with pytest.raises(ej.Unsupported, match="left no"):
        ej.stage_whole_job(job, 1, cases, {}, tmp_path, {"sort": {"SORTIN": b"zzzz"}})


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"step": {"feeds": {"SORTIN": {"step": "x", "dd": "O"}}}}, "name the step that wrote it"),
        ({"step": {"gdg_in": {"SORTIN": {"base": "B", "gen": 0}}}}, "name the step that wrote it"),
        ({"spec": {"reclen": 4}}, "neither an input nor"),
        ({"spec": {"input": "i", "reclen": 4, "organization": "indexed"}}, "sequential fixed-length"),
        ({"spec": {"input": "i", "reclen": 4, "record_format": "V"}}, "sequential fixed-length"),
    ],
)
def test_an_input_start_that_is_not_the_cases_own_records_is_refused(change, why):
    with pytest.raises(ej.Unsupported, match=why):
        ej.check_whole_job(*_input_start_args(change))


def _input_start_args(change):
    job, cases = _input_start(**change)
    return job, 1, cases


_TEMP = {**WHOLE, "writes": {"QTR.SRT010": {"step": "unload", "dd": "OUT", "dsn": "&&WORK"}}}


def test_a_temporary_is_copied_out_as_the_job_ends_and_not_after():
    before, after = java_side.whole_job_java({"job": "OVR", "whole_job": _TEMP})
    key = java_side.job_step_key("QTR.SRT010")
    assert f'keepTemporary("OVR", "QTR.SRT010", "&&WORK", "{key}");' in before
    assert "keepWritten" not in after
    helpers = java_side.kept_at_end_java({"whole_job": _TEMP}, [])
    assert "registerJobExecutionListener" in helpers and '"_TEMP"' in helpers
    assert java_side.kept_at_end_java({"whole_job": WHOLE}, []) == ""
    bad = {**_TEMP, "writes": {"S1": {"step": "unload", "dd": "OUT", "dsn": '&&A"); evil("'}}}
    with pytest.raises(SystemExit, match="not JCL step or data set names"):
        java_side.whole_job_java({"job": "OVR", "whole_job": bad})


def _forged(step, compare=True):
    fj = {"job": "OVR", "step": step, "config": "OvrJobConfig", "dds": "DDS_QTR_RPT020"}
    return {"name": "rpt", "forged_job": fj, "datasets": {"RPTOUT": {"compare": compare}}}


def test_a_compared_output_the_jcl_spools_is_read_from_the_spool():
    call, helpers = java_side.forged_job_parts(_forged("QTR.RPT020"))  # a proc's step name
    assert '"QTR.RPT020"' in call
    assert '"SYSOUT".equals(dd.kind()) && "RPTOUT".equals(dd.name())' in helpers
    assert "void keepSpool(" in helpers and "mine.size() == 1" in helpers  # two spools of a name: neither is picked
    assert "keepSpool" not in java_side.forged_job_parts(_forged("QTR.RPT020", compare=False))[1]


@pytest.mark.parametrize("step", ['S2"); evil("', "QTR.", ".RPT020"])
def test_a_step_name_that_is_not_a_jcl_step_is_refused(step):
    with pytest.raises(SystemExit, match="are not names"):
        java_side.forged_job_parts(_forged(step))


# ---- a launch that starts before the job's last steps (#12139) ----
def _later(codes=b"RPT RC=0\nERR BYPASSED\n", wrote=b"aaaa", rc=0, later=True):
    """LOAD is the launch (case `load`); RPT writes after it (case `rpt`); ERR is the IF's ELSE branch."""
    cases = {"load": {"datasets": {}}, "rpt": {"datasets": {"OUT": {"reclen": 4, "compare": True}}}}
    fj = {"step": "LOAD", "whole_job": {"starts": {}, "writes": {"RPT": {"step": "rpt", "dd": "OUT", "dsn": "*"}}}}
    job = {"steps": [{"case": "load", "forged_job": fj}, {"case": "rpt"}], "jcl_ifs": [("LOAD", 0, ["RPT"], ["ERR"])]}
    ej.check_whole_job(job, 0, cases)
    report = {"steps": [{"case": "load", "return_code": {"cobol": rc}}, {"case": "rpt", "rc": 0}]}
    java = {java_side.JOB_STEP_CODES: codes, java_side.job_step_key("RPT"): wrote}
    return ej.compare_whole_job(job, 0, cases, {"rpt": {"OUT": b"aaaa"}}, report, java, later=later)


def test_a_later_step_and_the_bypassed_branch_are_judged_after_the_chain():
    assert _later(later=False) == {}  # nothing to hold them to before the reference side ran them
    got = _later()
    assert got["RPT"]["ok"] and got["ERR"]["ok"] and got["ERR"]["return_code"]["java"] == "BYPASSED"


@pytest.mark.parametrize(
    "change, bad",
    [
        ({"wrote": b"bbbb"}, "RPT"),
        ({"codes": b"RPT RC=0\nERR RC=0\n"}, "ERR"),  # the job ran the branch IBM bypasses
        ({"codes": b"RPT RC=0\n"}, "ERR"),
        ({"rc": 4}, "RPT"),  # the IF is false, so IBM bypasses the THEN step the case names
    ],
)
def test_a_wrong_later_step_or_branch_is_a_difference(change, bad):
    assert not _later(**change)[bad]["ok"]


def test_an_if_with_no_reference_return_code_is_not_ok():
    got = _later(rc=None)
    assert not got["LOAD"]["ok"] and "no reference return code" in got["LOAD"]["stopped"]


def test_the_decks_if_blocks_are_read():
    deck = "//J JOB\n//A EXEC PGM=X\n// IF (A.RC = 0) THEN\n//B EXEC PGM=Y\n// ELSE\n//C EXEC PGM=Z\n// ENDIF\n"
    assert ej.jcl_ifs(deck) == [("A", 0, ["B"], ["C"])]


@pytest.mark.parametrize(
    "deck, why",
    [
        ("// IF (A.RC > 0) THEN\n// ENDIF\n", "only `step.RC = n`"),
        ("// IF (A.RC = 0) THEN\n// IF (B.RC = 0) THEN\n// ENDIF\n// ENDIF\n", "nested IF"),
        ("// ELSE\n", "with no IF"),
        ("// IF (A.RC = 0) THEN\n", "no complete IF"),
        ("//A EXEC PGM=X\n", "no complete IF"),
        ("// INCLUDE MEMBER=M\n", "INCLUDE"),
    ],
)
def test_any_other_if_is_refused(deck, why):
    with pytest.raises(ej.Unsupported, match=why):
        ej.jcl_ifs("//J JOB\n" + deck)


def test_the_other_program_steps_of_a_launch_bring_their_ports(monkeypatch, tmp_path):
    monkeypatch.setattr(ej, "det_port_dir", lambda name, case, corpus, work: tmp_path / name if name == "det" else None)
    monkeypatch.setattr(ej, "has_committed_port", lambda name, case: name == "hand")
    writes = {s: {"step": n} for s, n in [("A", "det"), ("B", "hand"), ("C", "sort"), ("D", "load")]}
    step = {"case": "load", "forged_job": {"whole_job": {"writes": writes}}}
    cases = {n: {} for n in ("det", "hand", "sort", "load")}
    got = ej.launched_ports(step, cases, tmp_path, tmp_path)
    assert got == [str(tmp_path / "det"), str(ej.JOBS.parent / "hand" / "port")]


def test_a_step_output_is_copied_before_a_later_step_deletes_it_and_a_spool_is_read():
    writes = {**_TEMP["writes"], "RPT": {"step": "report", "dd": "RPTOUT", "dsn": "*"}}
    before, after = java_side.whole_job_java({"job": "OVR", "whole_job": {**_TEMP, "writes": writes}})
    assert f'keepSpool("OVR", "RPTOUT", out.resolve("{java_side.job_step_key("RPT")}"));' in before
    assert "keepWritten" not in after  # a spool is no data set
    helpers = java_side.kept_at_end_java({"whole_job": _TEMP}, [])
    assert "registerStepExecutionListener" in helpers


def _later_start(spec=None, step=None):
    """A program step followed by a copy step whose input no step of the job writes (#12139)."""
    job, cases = _input_start(step, spec)
    job["steps"].reverse()
    return job, cases


def test_a_later_steps_input_file_can_be_a_start(tmp_path):
    job, cases = _later_start()
    ej.check_whole_job(job, 0, cases)
    staged = ej.stage_whole_job(job, 0, cases, {}, tmp_path, {}, lambda step, dd: b"given-"[:4])
    assert Path(staged["APP.TRANS"]).read_bytes() == b"give"
    with pytest.raises(ej.Unsupported, match="left no"):  # no reader of the file: nothing is made up
        ej.stage_whole_job(job, 0, cases, {}, tmp_path, {})


@pytest.mark.parametrize(
    "change",
    [{"spec": {"input": "in.txt", "reclen": 4, "compare": True}}, {"step": {"inputs": {"SORTIN": "@case/x"}}}],
)
def test_a_later_start_is_only_the_cases_own_input_file(change):
    job, cases = _later_start(**change)
    with pytest.raises(ej.Unsupported):
        ej.check_whole_job(job, 0, cases)


def test_a_later_start_a_step_writes_is_refused():
    job, cases = _later_start()
    job["steps"][0]["forged_job"]["whole_job"]["writes"]["SRT"]["dsn"] = "APP.TRANS"
    with pytest.raises(ej.Unsupported, match="not a given input"):
        ej.check_whole_job(job, 0, cases)


ONLY_DECK = """//J JOB
//A EXEC PGM=P
//B EXEC PGM=IEBGENER,COND=EVEN
//C EXEC PGM=IEBGENER,COND=((4,LT,A),ONLY)
"""


def test_a_cond_only_step_and_the_steps_before_it_are_read_from_the_jcl():
    assert ej.jcl_only_steps(ONLY_DECK) == [("C", ["A", "B"])]
    for deck in ("//J JOB\n//A EXEC PGM=P\n", "//J JOB\n//A EXEC MYPROC\n//C EXEC PGM=P,COND=ONLY\n"):
        with pytest.raises(ej.Unsupported):
            ej.jcl_only_steps(deck)


@pytest.mark.parametrize(
    ("second", "code", "ok"),
    [
        ({"rc": 0}, "BYPASSED", True),
        ({"rc": 0}, "COMPLETED", False),  # the generated job ran it
        ({"rc": 0, "abend": {"cobol": "S0C7"}}, "BYPASSED", False),  # IBM would run it
        (None, "BYPASSED", False),  # no reference run: nothing shows there was no abend
    ],
)
def test_a_cond_only_step_is_bypassed_only_when_nothing_before_it_abended(second, code, ok):
    whole = {"starts": {}, "writes": {"B": {"step": "copy"}}}
    job = {
        "steps": [{"case": "main", "forged_job": {"step": "A", "whole_job": whole}}, {"case": "copy"}],
        "jcl_only": ej.jcl_only_steps(ONLY_DECK),
    }
    ran = [{"case": "main", "return_code": {"cobol": 0}}]
    ran += [] if second is None else [{"case": "copy", **second}]
    assert ej.if_bypass_rows(job, 0, {"steps": ran}, {"C": code})["C"]["ok"] is ok
