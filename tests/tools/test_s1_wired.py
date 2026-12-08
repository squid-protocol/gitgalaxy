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
UTIL = "//UTILJOB  JOB (A),'X'\n//DEL      EXEC PGM=IEFBR14\n//DEF      EXEC PGM=IDCAMS\n//SYSIN DD *\n  LISTCAT\n/*\n"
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


def test_an_open_sdsf_step_is_its_own_hole_kind_not_utility(tmp_path):
    """#10493, scanned from JCL: a refused SDSF step counts under "sdsf", a modelled one leaves only its job's kind (the
    scan must carry ISFIN for that), and a compile job that issues one stays a build."""
    deck = "//ISFIN DD *\n /S CICSAWSA\n/*\n"
    shut = "//ISFIN DD *\n /F CICSAWSA,'CEMT SET FIL(CARDDAT ) CLO'\n/*\n"
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/SHUT.jcl": f"//SHUTJOB  JOB (A),'X'\n//CMD      EXEC PGM=SDSF\n{shut}",
        "jcl/OPS.jcl": f"//OPSJOB   JOB (A),'X'\n//CMD      EXEC PGM=SDSF\n{deck}",
        "jcl/CMP.jcl": f"//CMPJOB   JOB (A),'X'\n//COB      EXEC PGM=IGYCRCTL\n//CMD      EXEC PGM=SDSF\n{deck}",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    result = s1.measure_ir("synthetic", tmp_path, load_galaxy_ir(scan_to_db(tmp_path, tmp_path.parent / "sdsf_scan")))
    assert {j.job: (j.kind, j.no_hole, j.hole_kind) for j in result.jobs} == {
        "OPSJOB": ("utility", False, "sdsf"),
        "CMPJOB": ("build", False, ""),
        "SHUTJOB": ("utility", False, ""),
    }
    assert result.counts()["holes_by_kind"] == {"build": 1, "sdsf": 1, "utility": 1}
