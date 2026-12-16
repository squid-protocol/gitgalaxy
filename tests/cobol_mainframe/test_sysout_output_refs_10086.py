"""#10086: `OUTPUT=*.name` on a SYSOUT DD must name an OUTPUT statement (this step's, else the job's; `*.STEP.NAME`).

JCL Reference (DD OUTPUT): the reference is to an OUTPUT JCL statement; one that names none is a JCL error. `job_dds`
marks such a row `output_unresolved` and the forged job refuses the DD by name (the dataflow model already does).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge_mod  # noqa: E402

_JCL = [
    "//J        JOB 1",
    "//JOBOUT   OUTPUT DEST=X",
    "//S1       EXEC PGM=RPT",
    "//STEPOUT  OUTPUT DEST=Y",
    "//A        DD SYSOUT=*,OUTPUT=*.STEPOUT",
    "//B        DD SYSOUT=*,OUTPUT=*.JOBOUT",
    "//C        DD SYSOUT=*,OUTPUT=*.S1.STEPOUT",
    "//D        DD SYSOUT=*,OUTPUT=*.NOPE",
    "//E        DD SYSOUT=*,OUTPUT=(*.JOBOUT,*.S1.MISSING)",
    "//F        DD SYSOUT=*",
    "//S2       EXEC PGM=RPT",
    "//G        DD SYSOUT=*,OUTPUT=*.STEPOUT",
]


def _rows(tmp_path):
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "jcl/J.jcl").write_text("\n".join(_JCL) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    return ir.job_dds()


def test_an_output_reference_that_names_no_output_statement_is_marked(tmp_path):
    got = {(d["step"], d["dd"]): d.get("output_unresolved") for d in _rows(tmp_path)}
    assert got[("S1", "A")] is None and got[("S1", "B")] is None and got[("S1", "C")] is None
    assert got[("S1", "D")] == ["*.NOPE"]
    assert got[("S1", "E")] == ["*.S1.MISSING"]
    assert got[("S1", "F")] is None
    # S2 has no OUTPUT statement of its own: *.STEPOUT is S1's, which a bare name does not reach
    assert got[("S2", "G")] == ["*.STEPOUT"]


def test_the_forged_job_refuses_it_by_name_and_keeps_the_resolved_ones_spooled(tmp_path):
    rows = _rows(tmp_path)
    st = type(
        "St",
        (),
        {"dds": [r for r in rows if r["step"] == "S1"], "concat": False, "lowered": None, "key": "S1", "name": "S1"},
    )()
    text = forge_mod.BatchForge._dds(st)
    assert 'Dd.unbindable("D", "a SYSOUT DD whose OUTPUT=*.NOPE names no OUTPUT statement of the job")' in text
    assert 'Dd.spool("A", "*", "*.STEPOUT")' in text and 'Dd.spool("F", "*", null)' in text


def test_a_procedures_sysout_dd_reaches_only_the_procedures_own_preceding_output_statement(tmp_path):
    # JCL Reference (DD OUTPUT, "Location in the JCL"): a sysout DD in a procedure cannot refer to an OUTPUT statement
    # in the calling step; the referenced one must precede the DD in the procedure
    jcl = [
        "//J        JOB 1",
        "//JOBOUT   OUTPUT DEST=X",
        "//P        PROC",
        "//POUT     OUTPUT DEST=Z",
        "//R        EXEC PGM=RPT",
        "//A        DD SYSOUT=*,OUTPUT=*.POUT",
        "//B        DD SYSOUT=*,OUTPUT=*.JOBOUT",
        "//LATE     OUTPUT DEST=W",
        "//C        DD SYSOUT=*,OUTPUT=*.LATE",
        "//         PEND",
        "//S1       EXEC PROC=P",
    ]
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "jcl/J.jcl").write_text("\n".join(jcl) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    got = {d["dd"]: d.get("output_unresolved") for d in ir.job_dds() if d["step"] == "S1"}
    assert got == {"A": None, "B": ["*.JOBOUT"], "C": None}


def test_a_call_overrides_sysout_dd_reaches_the_calling_job_stream_not_the_procedure(tmp_path):
    # a `//PROCSTEP.DD` override is written in the calling job stream: its OUTPUT=*.NAME names the calling EXEC step's
    # OUTPUT statement or the job's, never the procedure's own (the procedure rule is the test above)
    jcl = [
        "//J        JOB 1",
        "//JOBOUT   OUTPUT DEST=X",
        "//P        PROC",
        "//POUT     OUTPUT DEST=Z",
        "//R        EXEC PGM=RPT",
        "//A        DD SYSOUT=*",
        "//         PEND",
        "//S1       EXEC PROC=P",
        "//R.A      DD SYSOUT=*,OUTPUT=*.POUT",
        "//S2       EXEC PROC=P",
        "//R.A      DD SYSOUT=*,OUTPUT=*.JOBOUT",
        "//S3       EXEC PROC=P",
        "//S3OUT    OUTPUT DEST=Y",
        "//R.A      DD SYSOUT=*,OUTPUT=*.S3OUT",
    ]
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "jcl/J.jcl").write_text("\n".join(jcl) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    got = {d["step"]: d.get("output_unresolved") for d in ir.job_dds() if d["dd"] == "A"}
    assert got == {"S1": ["*.POUT"], "S2": None, "S3": None}


def test_a_nested_procedures_sysout_dd_is_judged_like_a_simple_calls(tmp_path):
    # the same rule at every level of a nested call (#10086): the inner procedure's DD names its own preceding OUTPUT
    # statement; the calling job's, or the outer procedure's, is unreachable
    jcl = [
        "//J        JOB 1",
        "//JOBOUT   OUTPUT DEST=X",
        "//INNER     PROC",
        "//IOUT     OUTPUT DEST=Z",
        "//R        EXEC PGM=RPT",
        "//A        DD SYSOUT=*,OUTPUT=*.IOUT",
        "//B        DD SYSOUT=*,OUTPUT=*.JOBOUT",
        "//         PEND",
        "//OUTER     PROC",
        "//OOUT     OUTPUT DEST=W",
        "//O1        EXEC PROC=INNER",
        "//O2        EXEC PGM=RPT",
        "//C        DD SYSOUT=*,OUTPUT=*.OOUT",
        "//D        DD SYSOUT=*,OUTPUT=*.JOBOUT",
        "//         PEND",
        "//S1       EXEC PROC=OUTER",
    ]
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "jcl/J.jcl").write_text("\n".join(jcl) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    got = {d["dd"]: d.get("output_unresolved") for d in ir.job_dds()}
    assert got == {"A": None, "B": ["*.JOBOUT"], "C": None, "D": ["*.JOBOUT"]}


def test_a_procedures_step_qualified_output_reference_names_an_earlier_output_of_a_procedure_step(tmp_path):
    # JCL Reference (DD OUTPUT, "Subparameter definition": *.stepname.name is an earlier OUTPUT statement in this step
    # or an earlier step; "Location in the JCL": in a procedure it must precede the DD, inside the procedure)
    jcl = [
        "//J        JOB 1",
        "//JOBOUT   OUTPUT DEST=X",
        "//P        PROC",
        "//R        EXEC PGM=RPT",
        "//ROUT     OUTPUT DEST=Z",
        "//A        DD SYSOUT=*,OUTPUT=*.R.ROUT",
        "//B        DD SYSOUT=*,OUTPUT=*.R.NOPE",
        "//C        DD SYSOUT=*,OUTPUT=*.OTHER.ROUT",
        "//D        DD SYSOUT=*,OUTPUT=*.S1.JOBOUT",
        "//         PEND",
        "//S1       EXEC PROC=P",
    ]
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "jcl/J.jcl").write_text("\n".join(jcl) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    got = {d["dd"]: d.get("output_unresolved") for d in ir.job_dds() if d["step"] == "S1"}
    assert got == {"A": None, "B": ["*.R.NOPE"], "C": ["*.OTHER.ROUT"], "D": ["*.S1.JOBOUT"]}
