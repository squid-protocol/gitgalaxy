"""#10208: the per-job S1 (wired) test -- two numbers, a census it must cover, and "not measured" never 0."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s1_wired as s1

PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           STOP RUN.
"""
RUNS = "//RUNJOB   JOB (A),'X'\n//STEP1    EXEC PGM=HELLO\n"
CONDJOB = "//CONDJOB  JOB (A),'X'\n//S1       EXEC PGM=HELLO\n//S2       EXEC PGM=HELLO,COND=(4,LT,S1)\n"
# ADRDSSU has no forge model, so this utility job is not generated (#10492 generates one of modelled utilities only)
UTIL = (
    "//UTILJOB  JOB (A),'X'\n//DEL      EXEC PGM=IEFBR14\n//DEF      EXEC PGM=IDCAMS\n//SYSIN DD *\n  LISTCAT\n/*\n"
    "//DSS      EXEC PGM=ADRDSSU\n"
)
TWO = "//ONE JOB (A)\n//A EXEC PGM=HELLO\n//TWO JOB (A)\n//B EXEC PGM=HELLO\n"
PROC = "//MYPROC PROC\n//P1 EXEC PGM=HELLO\n//  PEND\n"


@pytest.fixture(scope="module")
def estate(tmp_path_factory):
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    root = tmp_path_factory.mktemp("estate") / "est"
    (root / "cbl").mkdir(parents=True)
    (root / "jcl").mkdir()
    (root / "cbl" / "HELLO.cbl").write_text(PROG, encoding="utf-8")
    for name, text in {"RUNS": RUNS, "CONDJOB": CONDJOB, "UTIL": UTIL, "TWO": TWO}.items():
        (root / "jcl" / f"{name}.jcl").write_text(text, encoding="utf-8")
    (root / "jcl" / "MYPROC.proc").write_text(PROC, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(root, root.parent / "scan"))
    return root, s1.measure_ir("synthetic", root, ir)


def test_the_census_counts_jobs_not_files_or_procs(estate):
    root, _ = estate
    names = sorted(j for _, j in s1.census_jobs(root))
    assert names == ["CONDJOB", "ONE", "RUNJOB", "TWO", "UTILJOB"]  # a PROC has no JOB statement; TWO.jcl holds two


def test_the_census_is_the_one_estate_size_reports(estate):
    import estate_size

    root, _ = estate
    assert estate_size.measure_estate(root, [], "synthetic")["jcl_jobs"] == len(s1.census_jobs(root))


def test_every_censused_job_gets_a_record_and_a_forged_application_job_has_no_hole(estate):
    _, res = estate
    by = {j.job: j for j in res.jobs}
    assert sorted(by) == ["CONDJOB", "ONE", "RUNJOB", "TWO", "UTILJOB"]
    assert by["RUNJOB"].kind == "application" and by["RUNJOB"].no_hole is True and not by["RUNJOB"].holes
    assert by["RUNJOB"].flow == "modelled_no_tests"
    assert by["CONDJOB"].flow == "modelled_tests"


def test_a_job_the_forge_does_not_generate_is_a_hole_not_a_pass(estate):
    _, res = estate
    util = next(j for j in res.jobs if j.job == "UTILJOB")
    assert util.no_hole is False and util.holes and "not generated" in util.holes[0]
    assert util.flow in s1.FLOW_MET  # the two halves are reported apart: flow met, hole not


def test_counts_come_from_the_records_and_not_measured_is_not_zero(estate):
    _, res = estate
    c = res.counts()
    assert c["jobs"] == 5 and c["tested"] + c["not_measured"] == 5
    res.jobs[0].not_measured = "x"
    try:
        c2 = res.counts()
        assert c2["not_measured"] == 1 and c2["tested"] == 4
    finally:
        res.jobs[0].not_measured = ""


def test_the_second_job_of_a_file_is_matched_by_position(estate):
    _, res = estate
    assert [(j.job, j.ordinal) for j in res.jobs if j.file.endswith("TWO.jcl")] == [("ONE", 0), ("TWO", 1)]
    assert all(not j.not_measured for j in res.jobs)


def test_a_result_that_does_not_cover_the_census_is_refused():
    jobs = [s1.JobS1("a.jcl", "A", 0)]
    with pytest.raises(s1.CensusMismatch):
        s1.Result("e", [("a.jcl", "A"), ("b.jcl", "B")], jobs)  # a job nobody ran
    with pytest.raises(s1.CensusMismatch):
        s1.Result("e", [], jobs)  # a number for a job outside the census


def test_an_unreproduced_answer_is_a_mismatch_and_typrun_is_not_acted_on():
    from gitgalaxy.core import job_flow

    rows = job_flow.jcl_job_flow("//J JOB (A),TYPRUN=SCAN\n//A EXEC PGM=X\n")
    assert s1._flow_of("m.jcl", "J", rows, {}, "")[0] == "unacted"
    bad = {
        "m.jcl": {
            "job": "J",
            "rows": rows,
            "scenarios": [{"id": "s", "given": {"A": {"rc": 0}}, "expect": {"A": "bypass"}}],
        }
    }
    assert s1._flow_of("m.jcl", "J", rows, bad, "")[0] == "mismatch"
    assert s1._flow_of("m.jcl", "J", rows, {}, "why")[0] == "unacted"  # TYPRUN comes before a refusal
    plain = job_flow.jcl_job_flow("//J JOB (A)\n//A EXEC PGM=X\n")
    assert s1._flow_of("m.jcl", "J", plain, {}, "IF nested too deep")[0] == "refused"


def test_fixture_payload_and_load_roundtrip(estate, tmp_path):
    _, res = estate
    payload = s1.fixture_payload([res])
    assert payload["format"] == s1.FORMAT
    row = payload["estates"]["synthetic"]
    assert row["counts"] == res.counts()
    assert row["census_jobs"] == ["CONDJOB", "ONE", "RUNJOB", "TWO", "UTILJOB"]
    assert row["wired_jobs"] == ["CONDJOB", "ONE", "RUNJOB", "TWO"]
    out = tmp_path / "s1.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert s1.load(out) == payload["estates"]
    assert s1.load(tmp_path / "missing.json") == {}


def test_census_and_estate_size_skip_hidden_dot_directories(tmp_path):
    """Hidden dirs like `.expanded/` are skipped by Aperture and must not be double-counted in the JCL census."""
    import estate_size

    root = tmp_path / ".corpora" / "est"  # hidden parent above root stays allowed
    (root / "jcl" / ".expanded").mkdir(parents=True)
    (root / "jcl" / "RUN.jcl").write_text(RUNS, encoding="utf-8")
    (root / "jcl" / ".expanded" / "RUN.JCL").write_text(RUNS, encoding="utf-8")
    assert s1.census_jobs(root) == [("jcl/RUN.jcl", "RUNJOB")]
    measured = estate_size.measure_estate(root, [], "est")
    assert measured["jcl_members"] == 1 and measured["jcl_jobs"] == 1


# CardDemo TRANREPT's shape (#10495): a PROC step runs IDCAMS with its SYSIN in a control library member, then a program
REPROC = (
    "//REPROC PROC CNTLLIB=\n//PRC001 EXEC PGM=IDCAMS\n//FILEIN DD DSN=A.IN,DISP=SHR\n"
    "//FILEOUT DD DSN=A.OUT,DISP=SHR\n//SYSIN DD DSN=&CNTLLIB(REPROCT),DISP=SHR\n//  PEND\n"
)
CALLER = "//REPT     JOB (A),'X'\n//         JCLLIB ORDER=('A.PROC')\n//STEP05R  EXEC PROC=REPROC,CNTLLIB=A.CNTL\n//STEP10R  EXEC PGM=HELLO\n"
REPRO = "  REPRO INFILE(FILEIN) OUTFILE(FILEOUT)\n"
CARDDEMO = "aws-mainframe-modernization-carddemo"


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    root = tmp_path_factory.mktemp("library") / "est"
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/REPT.jcl": CALLER,
        "proc/REPROC.proc": REPROC,
        "app/ctl/REPROCT.ctl": REPRO,
        "ctl/BAD.ctl": "  EXPORT A.IN\n",
    }.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root, load_galaxy_ir(scan_to_db(root, root.parent / "scan"))


def _rept(library, estate="synthetic", members=None):
    root, ir = library
    (job,) = s1.measure_ir(estate, root, ir, members).jobs
    return job


@pytest.mark.parametrize("key", ["A.CNTL(REPROCT)", "REPROCT"])
def test_a_supplied_control_member_is_not_a_hole(library, key):
    job = _rept(library, members={key: "app/ctl/REPROCT.ctl"})
    assert job.no_hole is True and not job.holes and not job.not_measured


@pytest.mark.parametrize(
    "members",
    [
        {},
        {"OTHER.CNTL(REPROCT)": "app/ctl/REPROCT.ctl"},  # a LIB(MEMBER) key matches only its library
        {"REPROCT": "ctl/BAD.ctl"},  # supplied, but a command the forge does not model
    ],
)
def test_a_control_member_not_supplied_or_not_modelled_stays_a_hole(library, members):
    job = _rept(library, members=members)
    assert job.no_hole is False and job.holes and not job.not_measured


def test_a_named_member_file_the_corpus_lacks_is_not_measured(library):
    job = _rept(library, members={"REPROCT": "ctl/ABSENT.ctl"})
    assert job.no_hole is None and "FileNotFoundError" in job.not_measured


def test_with_no_override_the_estates_own_table_row_is_supplied(library, monkeypatch):
    assert s1.CONTROL_MEMBERS[CARDDEMO] == {"AWS.M2.CARDDEMO.CNTL(REPROCT)": "app/ctl/REPROCT.ctl"}
    assert _rept(library).no_hole is False  # an estate with no row supplies nothing
    monkeypatch.setitem(s1.CONTROL_MEMBERS, "synthetic", {"A.CNTL(REPROCT)": "app/ctl/REPROCT.ctl"})
    assert _rept(library).no_hole is True


def test_operating_counts_name_each_unwired_operating_job_and_its_hole():
    jobs = [
        s1.JobS1("a.jcl", "A", 0, no_hole=True, flow="modelled_no_tests"),
        s1.JobS1("b.jcl", "B", 0, no_hole=False, holes=["S1: no port"], flow="modelled_no_tests"),
        s1.JobS1("c.jcl", "C", 0, no_hole=True, flow="refused", flow_note="why"),
        s1.JobS1("d.jcl", "D", 0, no_hole=False, holes=["build"], flow="modelled_no_tests"),  # not operating
    ]
    res = s1.Result("e", [(j.file, j.job) for j in jobs], jobs)
    keys = {"a.jcl#0": "A", "b.jcl#0": "B", "c.jcl#0": "C", "z.jcl#0": "Z"}
    (row,) = s1.operating_counts([res], {"e": {"operating_keys": keys}})
    assert (row["operating"], row["wired"]) == (4, 1)
    assert row["unwired"] == ["B (b.jcl#0): S1: no port", "C (c.jcl#0): flow refused: why", "Z (z.jcl#0): no S1 record"]
    assert "| e | 4 | 1 |" in s1.render_operating([row])
    assert s1.operating_counts([res], {}) == []  # an estate with no class record gets no number


def test_every_operating_training_job_is_wired_in_the_committed_records():
    """#11321: the S1 denominator is the operating jobs; all of them are wired, so a lost one must show."""
    import job_class

    wired, classes = s1.load(), job_class.load()
    assert set(classes) == set(wired) == set(s1.RECORDED)
    lost = {e: sorted(set(c["operating_keys"]) - set(wired[e]["wired_keys"])) for e, c in classes.items()}
    lost.pop(s1.LEVEL_ESTATE)  # written to be hard (#7065): its unwired jobs are the work, listed by `s_ladder.py next`
    assert not {e: keys for e, keys in lost.items() if keys}


def test_the_level_estate_is_read_from_its_measured_apps_only(tmp_path, monkeypatch):
    import mainframe_corpus

    for app in (*s1.LEVEL_APPS, "HELDOUT"):
        jcl = tmp_path / "checkout" / "estate" / "apps" / app / "jcl"
        jcl.mkdir(parents=True)
        (jcl / f"{app}.jcl").write_text(f"//{app[:8]} JOB\n//S1 EXEC PGM=IEFBR14\n", encoding="utf-8")
    monkeypatch.setattr(mainframe_corpus, "require_clone", lambda corpus: tmp_path / "checkout")
    root = s1.estate_dir(tmp_path / "corpora", s1.LEVEL_ESTATE, tmp_path / "work")
    assert [job for _, job in s1.census_jobs(root)] == list(s1.LEVEL_APPS)


def test_a_training_estate_the_corpora_lack_is_no_directory(tmp_path):
    assert s1.estate_dir(tmp_path, "zecs", tmp_path) is None


def test_the_recorded_level_jobs_come_from_the_measured_apps():
    keys = s1.load()[s1.LEVEL_ESTATE]["wired_keys"]
    assert keys and {k.split("/")[2] for k in keys} == set(s1.LEVEL_APPS)


def test_an_include_groups_dds_are_read_from_the_scanned_tree(tmp_path):
    """#12139: the scan holds no member text, so the measure hands the tree over, as the refractor controller does."""
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    root = tmp_path / "est"
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/INC.jcl": "//INC      JOB (A),'X'\n//         JCLLIB ORDER=A.PROCLIB\n//STEP1    EXEC PGM=IEBGENER\n"
        "//         INCLUDE MEMBER=OUTDDS\n//SYSUT1   DD DSN=A.IN,DISP=SHR\n//SYSIN    DD DUMMY\n",
        "proclib/OUTDDS.prc": "//SYSPRINT DD SYSOUT=*\n//SYSUT2   DD SYSOUT=A\n",
    }.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (job,) = s1.measure_ir("synthetic", root, load_galaxy_ir(scan_to_db(root, tmp_path / "scan"))).jobs
    assert (job.no_hole, job.flow) == (True, "modelled_no_tests"), (job.holes, job.flow_note)
