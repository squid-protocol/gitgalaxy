"""#10086: a SYSOUT override (`//STEP.DD DD SYSOUT=A`) of a procedure DD that names a data set replaces that DD.

JCL Reference (overriding DD parameters): a parameter coded on an override replaces the procedure's, and SYSOUT is
mutually exclusive with DSNAME, so the data set name is nullified. (The ibm.com page was not fetchable when this was
written: the rule is read from the existing DUMMY override, which the same table governs.) The refusal `job_dds` raised
("names a dataset, with a statement that names none") is lifted for SYSOUT only; an in-stream or DISP-only-less
override of a dataset DD stays refused, since there the procedure's DSN is kept.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tools"))
sys.path.insert(0, str(HERE))
import test_jcl_forged_job_proc as proc  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

_PROC = ["//P        PROC", "//S1       EXEC PGM=IEFBR14", "//D        DD DSN=A.B,DISP=SHR"]


def _ir(tmp_path, *after_call: str):
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "proc").mkdir()
    (repo / "jcl/J.jcl").write_text("\n".join(["//J        JOB 1", "//C1       EXEC P", *after_call]) + "\n")
    (repo / "proc/P.prc").write_text("\n".join(_PROC) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
    return fact["steps"][0].get("dd_override_refused"), [d for d in ir.job_dds() if d["file"].startswith("jcl/")]


def test_a_sysout_override_replaces_the_procedure_dd_and_is_not_refused(tmp_path):
    why, rows = _ir(tmp_path, "//S1.D     DD SYSOUT=A")
    assert why is None
    (row,) = rows
    assert (row["dd"], row["kind"], row["sysout"], row["dsn"]) == ("D", "SYSOUT", "A", None)


def test_an_unqualified_sysout_override_stays_refused(tmp_path):
    """The override row is not matched to the procedure's first step, so lifting it would leave the DSN bound."""
    why, _rows = _ir(tmp_path, "//D        DD SYSOUT=*")
    assert why is not None and "names a dataset, with a statement that names none" in why


def test_a_sysout_override_of_a_nested_procedure_dd_replaces_it(tmp_path):
    _forge, job, dds = proc._nested(tmp_path, proc._outer("//Q1.D     DD SYSOUT=A"), proc._INNER)
    assert not any(st.call_refused or st.refused or st.job_refused for st in job.steps)
    q1 = [d for d in dds if d["file"].startswith("jcl/") and d["proc_step"] == "Q1"]
    assert [(d["dd"], d["kind"], d["dsn"]) for d in q1] == [("D", "SYSOUT", None)]


def test_an_in_stream_override_of_a_dataset_dd_stays_refused(tmp_path):
    why, _rows = _ir(tmp_path, "//S1.D     DD *", "DATA")
    assert why is not None and "names a dataset, with a statement that names none" in why
