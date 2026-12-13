"""#10046: the equivalence harness reads a GSAM data set's DSNTYPE from the job DD that allocates it."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import equivalence_ims as ei  # noqa: E402

DBD = ("         DBD     NAME={name},ACCESS=(GSAM,{method})\n"
       "DSG001   DATASET {dds},RECORD=(100),RECFM=F\n"
       "         DBDGEN\n")  # fmt: skip


def _jcl(dd_operands: str, ddname: str = "OUT", step: str = "STEP01", job: str = "LOADJ", before: str = "") -> str:
    return f"//{job}    JOB 'X'\n{before}//{step}   EXEC PGM=DFSRRC00\n//{ddname}      DD {dd_operands}\n"


def _case(tmp_path: Path, jcl: str | None, stated: str | None = None, dds: str = "DD1=IN,DD2=OUT",
          method: str = "BSAM") -> dict:  # fmt: skip
    (tmp_path / "G.dbd").write_text(DBD.format(name="G", method=method, dds=dds), encoding="latin-1")
    if jcl is not None:
        (tmp_path / "jcl").mkdir()
        (tmp_path / "jcl" / "LOADJ.JCL").write_text(jcl, encoding="latin-1")
    gsam = {"G": {"dsntype": stated}} if stated else {}
    return {"job": "LOADJ", "step": "STEP01", "ims": {"dbd": ["G.dbd"], "gsam": gsam}}


def _large(tmp_path: Path, case: dict) -> bool:
    return ei.dbd_definitions(case, tmp_path)["G"].get("large", False)


@pytest.mark.parametrize(
    "operands, large",
    [
        ("DSN=A.B,DISP=(NEW,CATLG),DSNTYPE=LARGE", True),
        ("DSN=A.B,DISP=NEW,DSNTYPE=LARGE", True),
        ("DSN=A.B,DISP=(,CATLG),DSNTYPE=LARGE", True),  # status omitted: NEW
        ("DSN=A.B,DSNTYPE=LARGE", True),  # DISP omitted: NEW
        ("DSN=A.B,\n//             DSNTYPE=LARGE", True),  # continued
        ("DSN=A.B,DISP=(NEW,CATLG),DSNTYPE=BASIC", False),
        ("DSN=A.B,DISP=(NEW,CATLG)", False),
        ("DSN=A.B,DISP=OLD,DSNTYPE=LARGE", False),  # an existing data set: the DD settles nothing
        ("DSN=A.B,DISP=SHR,DSNTYPE=LARGE", False),
        ("DSN=A.B,DISP=(MOD,KEEP),DSNTYPE=LARGE", False),
        ("DUMMY,DSNTYPE=LARGE", False),
    ],
)
def test_the_output_dd_of_a_new_data_set_settles_its_format(tmp_path, operands, large):
    assert _large(tmp_path, _case(tmp_path, _jcl(operands))) is large


@pytest.mark.parametrize(
    "jcl",
    [
        _jcl("DSN=A.B,DSNTYPE=LARGE", ddname="IN"),  # the input DD, where DD2 names the output
        _jcl("DSN=A.B,DSNTYPE=LARGE", step="STEP02"),
        _jcl("DSN=A.B,DSNTYPE=LARGE", job="OTHER"),
        _jcl("DSN=A.B", before="//P PROC\n//STEP01 EXEC PGM=X\n//OUT DD DSNTYPE=LARGE\n// PEND\n"),
        None,  # the corpus holds no member of the job
    ],
)
def test_another_dd_step_or_job_settles_nothing(tmp_path, jcl):
    assert _large(tmp_path, _case(tmp_path, jcl)) is False


def test_dd1_is_the_output_where_the_dbd_names_no_dd2(tmp_path):
    case = _case(tmp_path, _jcl("DSN=A.B,DSNTYPE=LARGE", ddname="ONLY"), dds="DD1=ONLY")
    assert _large(tmp_path, case) is True


def test_a_vsam_gsam_database_takes_no_format_from_its_dd(tmp_path):
    assert _large(tmp_path, _case(tmp_path, _jcl("DSN=A.B,DSNTYPE=LARGE"), method="VSAM")) is False


def test_set_symbols_in_force_at_the_step_are_substituted(tmp_path):
    jcl = _jcl("DSN=A.B,DISP=(&ST,CATLG),DSNTYPE=&TYPE", before="//  SET TYPE=LARGE,ST=NEW\n")
    assert _large(tmp_path, _case(tmp_path, jcl)) is True


@pytest.mark.parametrize(
    "operands, why",
    [
        ("DSN=A.B,DSNTYPE=EXTREQ", "DSNTYPE=EXTREQ (only BASIC and LARGE"),
        ("DSN=A.B,DSNTYPE=EXTPREF", "DSNTYPE=EXTPREF"),
        ("DSN=A.B,DSNTYPE=(LIBRARY,2)", "DSNTYPE=LIBRARY"),
        ("DSN=A.B,DSNTYPE=PDS", "DSNTYPE=PDS"),
        ("DSN=A.B,DSNTYPE=&NOPE", "symbolic parameter &NOPE"),
    ],
)
def test_a_format_the_model_does_not_take_is_refused(tmp_path, operands, why):
    with pytest.raises(ei.Unsupported, match=re.escape(why)):
        ei.dbd_definitions(_case(tmp_path, _jcl(operands)), tmp_path)


@pytest.mark.parametrize("coded, stated", [("LARGE", "BASIC"), ("BASIC", "LARGE")])
def test_a_case_that_contradicts_its_job_is_refused(tmp_path, coded, stated):
    case = _case(tmp_path, _jcl(f"DSN=A.B,DSNTYPE={coded}"), stated=stated)
    with pytest.raises(ei.Unsupported, match=f"dsntype {stated}, but the job's DD OUT codes DSNTYPE={coded}"):
        ei.dbd_definitions(case, tmp_path)


@pytest.mark.parametrize(
    "operands, stated, large",
    [
        ("DSN=A.B,DSNTYPE=LARGE", "LARGE", True),
        ("DSN=A.B,DSNTYPE=BASIC", "BASIC", False),
        ("DSN=A.B,DISP=OLD", "LARGE", True),  # the DD settles nothing: the case's statement holds
    ],
)
def test_a_case_statement_the_job_does_not_contradict_holds(tmp_path, operands, stated, large):
    assert _large(tmp_path, _case(tmp_path, _jcl(operands), stated=stated)) is large


def test_members_of_the_job_that_disagree_are_refused(tmp_path):
    case = _case(tmp_path, _jcl("DSN=A.B,DSNTYPE=LARGE"))
    (tmp_path / "other.jcl").write_text(_jcl("DSN=A.B"), encoding="latin-1")
    with pytest.raises(ei.Unsupported, match="disagree on DSNTYPE"):
        ei.dbd_definitions(case, tmp_path)


def test_a_case_naming_no_job_reads_none(tmp_path):
    case = _case(tmp_path, _jcl("DSN=A.B,DSNTYPE=LARGE"))
    del case["job"]
    assert _large(tmp_path, case) is False


def test_each_database_takes_its_own_dd_through_to_psb_cfg(tmp_path):
    jcl = _jcl("DSN=A.B,DSNTYPE=LARGE") + "//OUTH     DD DSN=A.C,DSNTYPE=BASIC\n"
    case = _case(tmp_path, jcl)
    (tmp_path / "H.dbd").write_text(DBD.format(name="H", method="BSAM", dds="DD1=INH,DD2=OUTH"), encoding="latin-1")
    case["ims"]["dbd"].append("H.dbd")
    dbds = ei.dbd_definitions(case, tmp_path)
    text = "".join(f"{n}        PCB     TYPE=GSAM,DBDNAME={n},PROCOPT=LS\n" for n in "GH")
    text += "         PSBGEN  LANG=COBOL,PSBNAME=P\n"
    assert ei.config(dbds, ei.psb(text, "P.psb", dbds))[1].splitlines() == ["GSAM G LS 100 LARGE", "GSAM H LS 100"]
