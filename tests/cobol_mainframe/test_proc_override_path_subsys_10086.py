"""#10086: a call override of a procedure DD by a parameter that names another source.

z/OS MVS JCL Reference, DD DUMMY, "Relationship to other control statements": on an override, a DSNAME other than
NULLFILE, a PATH other than /dev/null, or a SUBSYS or SYSOUT (with a value) nullifies the procedure's DUMMY. PATH and
SUBSYS are not coded with SYSOUT (and PATH not with DSNAME), so the procedure's parameter is nullified too. Such a
step must never be left bound to the old DUMMY, SYSOUT or data set."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from gitgalaxy.core.jcl_flow import JclFlow
from gitgalaxy.core.jcl_gdg import JclGdgRefused, resolve_gdg
from gitgalaxy.core.jcl_proc import expand_flow_rows, resolve_job
from gitgalaxy.core.job_flow import jcl_job_flow

JOB = "//GENJOB   JOB 1\n"
DUMMY, SPOOL, DATA = "DUMMY", "SYSOUT=A", "DSN=P.D,DISP=SHR"


def _jcl(base: str, override: str, ref: str = "S1.INFILE") -> str:
    proc = f"//P        PROC\n//S1       EXEC PGM=POSTIT\n//INFILE   DD {base}\n//         PEND\n"
    return f"{JOB}{proc}//RUN      EXEC PROC=P\n//{ref:<9} DD {override}\n"


def _flat(base: str, override: str, ref: str = "S1.INFILE") -> list:
    rows = expand_flow_rows(jcl_job_flow(_jcl(base, override, ref)), "GENJOB")
    return [(r["kind"], r.get("dsn")) for r in rows if r.get("dd_name") == "INFILE"]


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize("base", [DUMMY, SPOOL, DATA])
@pytest.mark.parametrize("override", ["PATH='/u/x'", "SUBSYS=JES2"])
def test_path_and_subsys_take_the_place_of_the_procedure_source(ref, base, override):
    assert _flat(base, override, ref) == [("UNCARRIED", None)]


@pytest.mark.parametrize("override", ["PATH=/dev/null", "PATH='/dev/null'", "SYSOUT="])
def test_dev_null_and_a_bare_sysout_keep_the_procedure_dummy(override):
    assert _flat(DUMMY, override) == [("DUMMY", None)]


def test_dev_null_over_a_data_set_drops_it():
    assert _flat(DATA, "PATH=/dev/null") == [("UNCARRIED", None)]


@pytest.mark.parametrize("base", [DUMMY, SPOOL])
def test_a_dsn_replaces_the_dummy_or_sysout(base):
    assert _flat(base, "DSN=A.B,DISP=SHR") == [("DD", "A.B")]


@pytest.mark.parametrize("base", [DUMMY, SPOOL])
def test_a_sysout_replaces_the_dummy_or_the_class(base):
    rows = expand_flow_rows(jcl_job_flow(_jcl(base, "SYSOUT=*")), "GENJOB")
    assert [(r["kind"], r.get("sysout")) for r in rows if r.get("dd_name") == "INFILE"] == [("SYSOUT", "*")]


def test_a_plain_step_path_dd_gets_no_row():
    rows = jcl_job_flow(f"{JOB}//S1       EXEC PGM=POSTIT\n//INFILE   DD PATH='/u/x'\n")
    assert [r["kind"] for r in rows if r.get("dd_name") == "INFILE"] == []


def test_a_concatenated_override_is_not_marked_twice():
    assert _flat(DUMMY, "PATH='/u/x'\n//         DD PATH='/u/y'") == [("UNCARRIED", None), ("UNCARRIED", None)]


@pytest.mark.parametrize("override", ["PATH='/u/x'", "SUBSYS=JES2"])
def test_a_generation_dd_so_overridden_is_refused(override):
    rows = expand_flow_rows(jcl_job_flow(_jcl("DSN=P.D(+1),DISP=(NEW,CATLG)", override)), "GENJOB")
    with pytest.raises(JclGdgRefused, match="names a generation"):
        resolve_gdg(rows, "GENJOB", {"P.D": {"generations": []}}, JclFlow(rows).run("GENJOB", {"RUN.S1": {"rc": 0}}))


@pytest.mark.parametrize("override", ["PATH='/u/x'", "SUBSYS=JES2", "SYSOUT=A"])
def test_resolve_job_does_not_keep_the_procedure_dsn(override):
    steps = resolve_job(_jcl(DATA, override), {}, "GENJOB")
    assert [s["dd"] for s in steps.values()] == [{}]


# The forge's facts (`job_dds`), which need a scan.
SKELETONS = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}


def _read(tmp_path, jcl: str):
    """(the generated DDs of the one step, its `job_dds` rows)."""
    pytest.importorskip("tree_sitter_language_pack")
    from scan_server import scan_to_db

    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
    from gitgalaxy.tools.cobol_to_java.java_target import load_target

    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "GENJOB.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    facts = {"job_steps": ir.job_steps(), "job_dds": ir.job_dds(), "job_sysin": ir.job_sysin()}
    sections = {k: {"facts": v} for k, v in facts.items()}
    forge = BatchForge(SKELETONS, {"sections": sections}, "com.gitgalaxy", load_target(None))
    (job,) = forge.jobs
    (step,) = job.steps
    return BatchForge._dds(step), facts["job_dds"]


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize(("base", "override"), [(DUMMY, "PATH='/u/x'"), (SPOOL, "SUBSYS=JES2")])
def test_the_forge_refuses_the_dd_by_name(tmp_path, ref, base, override):
    one, rows = _read(tmp_path, _jcl(base, override, ref))
    assert [(r["proc_step"], r["dd"], r.get("kind")) for r in rows] == [("S1", "INFILE", "UNCARRIED")]
    assert 'Dd.unbindable("INFILE"' in one


@pytest.mark.parametrize("override", ["PATH=/dev/null", "SYSOUT="])
def test_the_job_dds_dummy_stays(tmp_path, override):
    one, rows = _read(tmp_path, _jcl(DUMMY, override))
    assert [r.get("kind") for r in rows] == ["DUMMY"]
    assert 'Dd.dummy("INFILE")' in one
    assert "keeps_dummy" not in rows[0]
