"""#11320 (register X88): a TSO step whose whole SYSTSIN is one %TXT2PDF command is lowered to `steps.txt2pdf`, which writes the
PDF with our own writer; any other deck, or an input whose record length no job states, stays a named hole. And the job
case that runs it (CardDemo TXT2PDF1): the shapes it takes. No JVM and no corpus."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence_job  # noqa: E402
import equivalence_job_java as job_java  # noqa: E402
import equivalence_txt2pdf as txt2pdf  # noqa: E402
import s2_job_proofs  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

FILE = "jcl/UTIL.jcl"
DECK = " %TXT2PDF BROWSE Y IN DD:INDD +\n OUT 'A.B.C.PDF'\n"
FB80 = {"lrecl": 80, "recfm": "FB"}
JOB = json.loads((ROOT / "tests/equivalence/jobs/carddemo-job-txt2pdf1.json").read_text())
JCL = """//MYJOB JOB 'PDF'
//S1      EXEC PGM=IKJEFT1B,DYNAMNBR=50,
//  PARM=(''),
//  COND=(0,NE)
//INDD     DD  DISP=SHR,DSN=A.B.C
//SYSTSPRT DD  SYSOUT=*
//SYSTSIN  DD  *
 %TXT2PDF BROWSE Y IN DD:INDD +
 OUT 'A.B.C.PDF'
/*
"""


def _forge(deck: str | None = DECK, dds: tuple = (("INDD", "A.B.C"),), written: dict | None = FB80) -> BatchForge:
    """A two-step utility job (IEFBR14, TXT2PDF) and an application job that writes A.B.C with the DCB `written`."""
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT1B", "parm": ""}
    if deck is not None:
        step["runner_programs"] = [{"program": "TXT2PDF", "via": "TSO EXEC"}]
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": dd, "kind": "DATASET", "dsn": dsn, "disp": "SHR"} for dd, dsn in dds]
    writer = {"file": "jcl/APP.jcl", "ordinal": 1, "proc_step": None, "dd": "OUTDD", "kind": "DATASET", "dsn": "A.B.C"}
    rows.append({**writer, **(written or {})})
    first = {"step": "S1", "ordinal": 1, "line": 1, "program": "IEFBR14"}
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}
    jobs = [
        {"file": FILE, "job": "UTILJOB", "steps": [first, step]},
        {"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]},
    ]
    decks = [{**where, "dd": "SYSTSIN", "body": deck}] if deck is not None else []
    sections = {"job_steps": {"facts": jobs}, "job_dds": {"facts": rows}, "job_sysin": {"facts": decks}}
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    job = next(j for j in forge.jobs if j.job == "UTILJOB")
    return job, job.steps[1]


def test_the_step_runs_our_writer_with_the_length_the_writing_job_states():
    forge = _forge()
    job, st = _step(forge)
    assert job.forged and forge._step_todo(st) is None and not st.assumed
    sources = forge.sources()
    cfg = next(t for k, t in sources[("base_pkg", "batch")].items() if k.endswith("UtiljobJobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if 'steps.txt2pdf("S2"' in ln)
    assert "%TXT2PDF BROWSE Y IN DD:INDD OUT 'A.B.C.PDF'\", 80)" in line
    steps = sources[("base_pkg", "batch")]["JclSteps"]
    assert "public Tasklet txt2pdf(" in steps and "//{" not in steps
    assert "Txt2pdf" in sources[("base_pkg", "cobolrt/job")]


def test_an_estate_with_no_such_step_carries_no_writer():
    sources = _forge(deck=None).sources()
    assert "txt2pdf" not in sources[("base_pkg", "batch")]["JclSteps"].lower()
    assert ("base_pkg", "cobolrt/job") not in sources


@pytest.mark.parametrize(
    "deck",
    [
        None,
        DECK + " %OTHER\n",
        " %OTHER\n" + DECK,
        " %TXT2PDF IN DD:INDD OUT 'A.B.C.PDF'\n",
        " %TXT2PDF BROWSE Y IN 'A.B.C' OUT 'A.B.C.PDF'\n",
        " %TXT2PDF BROWSE Y IN DD:INDD OUT A.B.C.PDF\n",
    ],
)
def test_another_tso_deck_stays_refused(deck):
    job, st = _step(_forge(deck))
    assert st.txt2pdf is None and not job.forged


def test_a_step_without_its_input_dd_stays_refused():
    job, st = _step(_forge(dds=(("OTHER", "A.B.C"),)))
    assert st.txt2pdf is None and not job.forged


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"written": None}, "record length is not known"),
        ({"written": {"lrecl": 84, "recfm": "VB"}}, "RECFM=VB"),
        ({"dds": (("INDD", "A.B.C"), ("INDD", "A.B.D"))}, "not one data set"),
    ],
)
def test_an_input_it_cannot_split_into_records_is_a_named_hole(change, why):
    forge = _forge(**change)
    job, st = _step(forge)
    assert st.txt2pdf is None and not job.forged
    assert why in forge._step_todo(st)


def test_the_case_reads_the_data_sets_from_the_jcl():
    assert txt2pdf.call(JCL, "MYJOB") == ("A.B.C", "A.B.C.PDF")


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("PARM=('')", "PARM=('X')", "PARM"),
        ("PGM=IKJEFT1B", "PGM=IEFBR14", "PGM"),
        ("BROWSE Y", "BROWSE N", "SYSTSIN"),
        ("DD:INDD", "DD:OTHER", "names no data set"),
        ("//S1 ", "//S0      EXEC PGM=IEFBR14\n//S1 ", "one plain step"),
        ("MYJOB", "OTHER", "JOB is"),
    ],
)
def test_the_case_refuses_any_other_jcl(old, new, why):
    assert old in JCL
    with pytest.raises(txt2pdf.Unsupported, match=why):
        txt2pdf.call(JCL.replace(old, new, 1), "MYJOB")


def test_the_committed_job_passes_the_job_rules():
    cases = equivalence_job.load_steps(JOB, lambda name: pytest.fail(f"no case.json is read for {name}"))
    equivalence_job.check_job(JOB, cases)


@pytest.mark.parametrize(
    "change",
    [{"job": ""}, {"steps": [{**JOB["steps"][0], "inputs": {}}]}, {"steps": [{"case": "x", "txt2pdf": {"jcl": "a"}}]}],
)
def test_another_shape_of_case_is_refused(change):
    job = {**JOB, **change}
    with pytest.raises(txt2pdf.Unsupported):
        txt2pdf.check(job, job["steps"][0])


def test_a_pdf_that_is_wrong_is_not_equal(tmp_path):
    ok, why = txt2pdf.compare(["A".ljust(80).encode("cp037")], b"%PDF-1.4\nnothing", tmp_path)
    assert not ok and "broken" in why


def test_the_job_counts_as_assumed_and_never_as_proven():
    key = ("aws-mainframe-modernization-carddemo", "TXT2PDF1")
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "X88"
    assert key in s2_job_proofs.ASSUMED_CREDIT
    assert (key[0], "TXT2PDF") not in s2_job_proofs.NO_ORACLE_STEP


DAY = json.loads((ROOT / "tests/equivalence/jobs/carddemo-job-s4-business-day.json").read_text())
PDF = next(s for s in DAY["steps"] if "txt2pdf" in s)
FEED = {"INDD": {"step": "writes", "dd": "OUT"}}


@pytest.mark.parametrize(
    "change",
    [{"feeds": {}}, {"feeds": {**FEED, "X": FEED["INDD"]}}, {"txt2pdf": JOB["steps"][0]["txt2pdf"]}, {"inputs": {}}],
)
def test_another_shape_of_cycle_step_is_refused(change):
    txt2pdf.check(DAY, PDF)
    with pytest.raises(txt2pdf.Unsupported, match="in a cycle"):
        txt2pdf.check(DAY, {**PDF, **change})


class _Api:
    def load_case(self, name):
        return {"name": name}

    def data_encoding(self, case):
        return "latin-1"


@pytest.mark.parametrize(("java", "equal"), [("total 10.00", True), ("total 10.01", False)])
def test_in_an_all_java_cycle_the_pdf_is_javas_statement_held_to_cobols(java, equal, tmp_path, monkeypatch):
    """The generated job must print what Java left, and one changed amount there must show."""
    (tmp_path / "MY.JCL").write_text(JCL)
    cobol, printed = ("total 10.00".ljust(80).encode(), java.ljust(80).encode())
    chain = job_java.Chain(None)
    chain.outputs["writes"] = {"OUT": printed}

    def generated(work, case, jcl, job, sources, jvm, written_by):
        ((dsn, (reclen, held)),) = sources.items()
        left = work / "datasets" / "strict" / job
        left.mkdir(parents=True)
        monkeypatch.setattr(txt2pdf.generated, "_left", lambda _dir: {dsn: held, "A.B.C.PDF": held})
        return {"exit": "RC=0", "generated_job": {"job": job}}

    monkeypatch.setattr(txt2pdf.generated, "can_run_java", lambda db2_jar: True)
    monkeypatch.setattr(txt2pdf.generated, "run_generated", generated)
    monkeypatch.setattr(txt2pdf, "compare", lambda records, pdf, work: (b"".join(records) == pdf, {}))
    spec = {"jcl": "@corpus/MY.JCL", "written_by": "@corpus/MY.JCL", "reclen": 80}
    step = {"case": "pdf", "job": "MYJOB", "txt2pdf": spec, "feeds": FEED}
    report = {"steps": []}
    job = {"job": "DAY", "cycle": True}
    ok = txt2pdf.run(_Api(), job, step, report, tmp_path, tmp_path, False, {"writes": {"OUT": cobol}}, chain)
    assert ok is equal and "stopped" not in report["steps"][0]
    assert chain.handed == [
        {"step": "pdf", "dd": "INDD", "from": "writes.OUT", "records": 1, "differing_bytes": int(not equal)}
    ]


def test_a_feed_for_a_dd_the_exec_does_not_read_is_refused():
    with pytest.raises(txt2pdf.Unsupported, match="reads DD INDD"):
        txt2pdf._fed(_Api(), {"feeds": {"OTHER": FEED["INDD"]}}, JCL, {}, None)
