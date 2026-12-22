"""#11320 (register X87, ASSUMED): a DFSURGU0 `ULU` unload under DFSRRC00 and a batch FTP step that receives nothing end
RC 0, move nothing, and say so in the log; the job they are in is generated. Any other shape keeps its named refusal."""

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/UTIL.jcl"
PUT = " 10.0.0.1\n someuser\n somepass\n ASCII\n PUT 'A.B.C' remote.txt\n QUIT\n"


def _forge(program: str, *, parm: str | None = None, deck: str | None = None, runner: str | None = None) -> BatchForge:
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": runner or program, "parm": parm}
    if runner:
        step["runner_programs"] = [{"program": program, "via": runner}]
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": "SYSIN", "kind": "INSTREAM"}] if deck is not None else []
    decks = [{**where, "dd": "SYSIN", "body": deck}] if deck is not None else []
    first = {"step": "S1", "ordinal": 1, "line": 1, "program": "IEFBR14"}
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "UTILJOB", "steps": [first, step]}]},
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": decks},
    }
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}  # a utility job is generated beside an app job
    sections["job_steps"]["facts"].append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]})
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    job = next(j for j in forge.jobs if j.job == "UTILJOB")
    return job, job.steps[1]


def _tasklet(forge: BatchForge) -> str:
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("UtiljobJobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if 'steps.ended("S2"' in ln or 'steps.utility("S2"' in ln)
    return line.strip()


@pytest.mark.parametrize("parm", ["ULU,DFSURGU0,DBPAUTP0", "(ULU,DFSURGU0,DBPAUTP0)"])
def test_the_hd_unload_ends_rc_0_and_says_it_wrote_nothing(parm):
    forge = _forge("DFSURGU0", parm=parm, runner="DFSRRC00")
    job, st = _step(forge)
    assert st.assumed and forge._step_todo(st) is None and job.forged
    line = _tasklet(forge)
    assert 'steps.ended("S2", "S2", null, null, null, 0, ' in line and "ASSUMED" in line and "not written" in line


@pytest.mark.parametrize("parm", ["ULU,DFSURGL0,DBPAUTP0", "DLI,DFSURGU0,DBPAUTP0", "ULU,DFSURGU0", None])
def test_another_ims_region_shape_stays_refused(parm):
    forge = _forge("DFSURGU0", parm=parm, runner="DFSRRC00")
    job, st = _step(forge)
    assert not st.assumed and not job.forged
    assert "IMS" in (forge._step_todo(st) or "")


def test_an_ftp_step_that_only_sends_ends_rc_0_and_never_quotes_the_logon():
    forge = _forge("FTP", deck=PUT)
    job, st = _step(forge)
    assert st.assumed and forge._step_todo(st) is None and job.forged
    line = _tasklet(forge)
    assert 'steps.ended("S2", "S2", null, null, null, 0, ' in line and "nothing was sent or received" in line
    assert "somepass" not in line and "someuser" not in line


@pytest.mark.parametrize("command", ["GET remote.txt 'A.B.C'", "mget *.txt", "RECV x y", "append x y"])
def test_an_ftp_step_that_receives_a_file_stays_refused(command):
    forge = _forge("FTP", deck=f" host\n user\n pw\n {command}\n QUIT\n")
    job, st = _step(forge)
    assert not st.assumed and not job.forged
    assert "FTP" in forge._step_todo(st)


TXT2PDF = " %TXT2PDF BROWSE Y IN DD:INDD +\n OUT 'A.B.C.PDF'\n"


def _tso(deck: str | None, dd: str = "INDD") -> BatchForge:
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT1B", "parm": ""}
    if deck is not None:
        step["runner_programs"] = [{"program": "TXT2PDF", "via": "TSO EXEC"}]
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": dd, "kind": "DATASET", "dsn": "A.B.C"}]
    decks = [{**where, "dd": "SYSTSIN", "body": deck}] if deck is not None else []
    first = {"step": "S1", "ordinal": 1, "line": 1, "program": "IEFBR14"}
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}
    sections = {
        "job_steps": {
            "facts": [
                {"file": FILE, "job": "UTILJOB", "steps": [first, step]},
                {"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]},
            ]
        },
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": decks},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def test_a_txt2pdf_step_ends_rc_0_and_says_it_wrote_no_pdf():
    forge = _tso(TXT2PDF)
    job, st = _step(forge)
    assert st.assumed and forge._step_todo(st) is None and job.forged
    line = _tasklet(forge)
    assert 'steps.ended("S2", "S2", null, null, null, 0, ' in line and "PDF data set is not written" in line


@pytest.mark.parametrize(
    "deck",
    [
        None,
        TXT2PDF + " %OTHER\n",
        " %OTHER\n" + TXT2PDF,
        " %TXT2PDF IN DD:INDD OUT 'A.B.C.PDF'\n",
        " %TXT2PDF BROWSE Y IN 'A.B.C' OUT 'A.B.C.PDF'\n",
    ],
)
def test_another_tso_deck_stays_refused(deck):
    job, st = _step(_tso(deck))
    assert not st.assumed and not job.forged


def test_a_txt2pdf_step_without_its_input_dd_stays_refused():
    job, st = _step(_tso(TXT2PDF, dd="OTHER"))
    assert not st.assumed and not job.forged


def test_the_s1_hole_kind_is_not_reported_for_a_modelled_step():
    for program, kw in (("FTP", {"deck": PUT}), ("DFSURGU0", {"parm": "ULU,DFSURGU0,D1", "runner": "DFSRRC00"})):
        forge = _forge(program, **kw)
        _, st = _step(forge)
        assert forge._step_todo(st) is None
