"""#10086: a DISP-only override of a procedure's DD (`//STEP.DD DISP=...` after the EXEC) is merged into that DD.

JCL Reference (overriding DD parameters): a parameter coded on an override replaces the procedure's own, so the whole
DISP is replaced (an omitted status is NEW). Until now `job_dds` dropped the row and kept the procedure's DISP.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

_PROC = ["//P        PROC", "//S1       EXEC PGM=IEFBR14", "//D        DD DSN=A.B,DISP=(NEW,CATLG,DELETE)"]


def _dds(tmp_path, *after_call: str, proc=_PROC, refusal=False):
    repo = tmp_path / "repo"
    (repo / "jcl").mkdir(parents=True)
    (repo / "proc").mkdir()
    (repo / "jcl/J.jcl").write_text("\n".join(["//J        JOB 1", "//C1       EXEC P", *after_call]) + "\n")
    (repo / "proc/P.prc").write_text("\n".join(proc) + "\n")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    if refusal:
        (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
        return fact["steps"][0].get("dd_override_refused")
    return [d for d in ir.job_dds() if d["file"].startswith("jcl/")]


def test_a_disp_override_replaces_the_whole_disp_of_the_procedure_dd(tmp_path):
    (row,) = _dds(tmp_path, "//S1.D     DD DISP=(OLD,KEEP)")
    assert (row["dsn"], row["disp"], row["disp_normal"], row.get("disp_abnormal")) == ("A.B", "OLD", "KEEP", None)


def test_the_override_drops_an_abnormal_disposition_it_does_not_code(tmp_path):
    (row,) = _dds(tmp_path, "//S1.D     DD DISP=(MOD,CATLG)")
    assert (row["disp"], row["disp_normal"], "disp_abnormal" in row) == ("MOD", "CATLG", False)


def test_a_disp_override_of_a_dd_the_procedure_lacks_is_refused_by_name(tmp_path):
    assert "S1.NOPE, which procedure P does not hold" in _dds(tmp_path, "//S1.NOPE  DD DISP=SHR", refusal=True)
    # a call-step qualifier is not a procedure step: the merge would not find it, so the call says so
    assert "C1.D, which procedure P does not hold" in _dds(tmp_path / "x", "//C1.D     DD DISP=SHR", refusal=True)
    assert _dds(tmp_path / "y", "//S1.D     DD DISP=SHR", refusal=True) is None


def test_the_procedure_dd_stays_when_no_override_is_coded(tmp_path):
    (row,) = _dds(tmp_path)
    assert (row["disp"], row["disp_normal"], row["disp_abnormal"]) == ("NEW", "CATLG", "DELETE")
