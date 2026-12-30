"""#12139: an ICETOOL step with COUNT, SELECT, OCCUR and STATS in it (BDLDUT3 step ICE010's shape) becomes one COBOL
program that GnuCOBOL runs and the det port translates. What IBM does not fix (report headings, STATS with no
message data set produced) is register X98, assumed."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import equivalence_forged_spring as efs
from test_det_programs import _cobol
from test_dfsort_4268 import _java_step, _need_java

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db
from gitgalaxy.tools.cobol_to_java.det import dfsort

TOOLIN = (
    "  COUNT FROM(IN) EMPTY",
    "  SELECT FROM(IN) TO(OUT) ON(1,10,CH) ALLDUPS",
    "  OCCUR FROM(IN) LIST(RPT) ON(1,10,CH)",
    "  STATS FROM(IN) ON(21,5,ZD)",
)
LRECL = 40


def _record(key: str, amount: int) -> bytes:
    return (key.ljust(20) + f"{amount:05d}").ljust(LRECL).encode("ascii")


# 70 keys, so the OCCUR list runs over its 58-line page; key 0 occurs once, every other key twice or more
KEYS = ["KEY000"] + [f"KEY{1 + (i * 37) % 69:03d}" for i in range(150)]
DATA = b"".join(_record(k, i) for i, k in enumerate(KEYS))


def _program() -> str:
    ops, indd = dfsort.parse_icetool_report("\n".join(TOOLIN))
    return dfsort.icetool_report_program(ops, LRECL, indd)


def test_the_operators_are_read_in_order():
    ops, indd = dfsort.parse_icetool_report("\n".join(TOOLIN))
    assert indd == "IN"
    assert [(o.verb, o.to, o.rule) for o in ops] == [
        ("COUNT", "", "EMPTY"),
        ("SELECT", "OUT", "ALLDUPS"),
        ("OCCUR", "RPT", ""),
        ("STATS", "", ""),
    ]


@pytest.mark.parametrize(
    ("toolin", "why"),
    [
        ("COUNT FROM(IN) EMPTY\nDISPLAY FROM(IN) LIST(L) ON(1,4,CH)", "DISPLAY"),
        ("COUNT FROM(IN) HIGHER(3)\nSTATS FROM(IN) ON(1,4,ZD)", "COUNT"),
        ("SELECT FROM(IN) TO(O) ON(1,4,CH) FIRST\nSTATS FROM(IN) ON(1,4,ZD)", "SELECT"),
        ("COUNT FROM(IN) EMPTY\nSTATS FROM(OTHER) ON(1,4,ZD)", "input DDs"),
        ("SELECT FROM(IN) TO(O) ON(1,4,CH) NODUPS\nOCCUR FROM(IN) LIST(O) ON(1,4,CH)", "O"),
    ],
)
def test_what_is_not_modelled_is_refused_by_name(toolin, why):
    with pytest.raises(dfsort.Refused, match=why):
        dfsort.parse_icetool_report(toolin)


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container")
@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"),
                    reason="needs EQUIVALENCE_E2E=1 and Docker")  # fmt: skip
def test_the_port_writes_gnucobols_bytes(tmp_path):
    _need_java()
    src = _program()
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "IN").write_bytes(DATA)
    _cobol(src, cob)
    want = [(cob / dd).read_bytes() for dd in ("OUT", "RPT")]
    (tmp_path / "port").mkdir()
    got = _java_step(src, tmp_path / "port", {"IN": DATA}, ("OUT", "RPT"))
    assert got == want
    # SELECT ALLDUPS: every record but the lone key's, in key order, equal keys in input order
    dups = sorted((r for r in (DATA[i : i + LRECL] for i in range(0, len(DATA), LRECL)) if b"KEY000" not in r),
                  key=lambda r: r[:10])  # fmt: skip
    assert got[0] == b"".join(dups)
    lines = [got[1][i : i + 121] for i in range(0, len(got[1]), 121)]
    assert len(lines) == 70 + 2  # one line a key, a heading on each of the two pages
    assert [n for n, x in enumerate(lines) if x.startswith(b"1")] == [0, 58]
    assert lines[1].rstrip() == b" KEY000" + b" " * 17 + b"000000000000001"


def _lines(dd: str, *cards: str) -> str:
    return f"//{dd} DD *\n" + "".join(f"{c}\n" for c in cards) + "/*\n"


def _step(name: str, dsn: str, out: str) -> str:
    return (
        f"//{name}      EXEC PGM=ICETOOL\n//TOOLMSG  DD SYSOUT=*\n//DFSMSG   DD SYSOUT=*\n"
        f"//IN       DD DSN={dsn},DISP=SHR\n"
        f"//OUT      DD DSN={out},DISP=(NEW,CATLG,DELETE),\n"
        f"//            DCB=(RECFM=FB,LRECL={LRECL})\n//RPT      DD SYSOUT=*\n" + _lines("TOOLIN  ", *TOOLIN)
    )


JCL = (
    "//ICE JOB (1),CLASS=A\n" + _step("ICE010", "PRB.X.IN", "PRB.X.DUPS")
    + _step("ICE020", "PRB.X.NONE", "PRB.X.DUPS2")
)  # fmt: skip

needs_spring = pytest.mark.skipif(efs.classpath() is None, reason="no Spring Batch jars in the local Maven repository")


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged job under Spring Batch once")
def test_a_forged_job_runs_the_step_and_an_empty_input_ends_rc_12(tmp_path):
    (tmp_path / "estate" / "jcl").mkdir(parents=True)
    (tmp_path / "estate" / "cbl").mkdir()
    (tmp_path / "estate" / "jcl" / "P.jcl").write_bytes(JCL.encode("utf-8"))
    ir = load_galaxy_ir(scan_to_db(tmp_path / "estate", tmp_path / "scan"))
    forge = efs.forge_estate(ir, tmp_path / "estate", "cbl", {"P": "P.jcl"}, utility_jobs=["ICE"])
    assert all(j.forged for j in forge.jobs)
    (tmp_path / "in").write_bytes(DATA)
    seeds = {"PRB.X.IN": {"bytes": str(tmp_path / "in"), "lrecl": LRECL}, "PRB.X.NONE": {"empty": True}}
    spool = ("-Dgg.spool=SYSOUT.RPT.1",)
    run = efs.run_forged(forge, {}, tmp_path / "datasets", tmp_path / "build", seeds=seeds, jvm=spool)
    assert run is not None
    steps = run["strict"]["ICE"]["steps"]
    assert (steps["ICE010"][0], steps["ICE020"][0]) == ("RC=0", "RC=12")
    files = {p.name: p.read_bytes() for p in (tmp_path / "datasets").rglob("*") if p.is_file()}
    assert len(files["PRB.X.DUPS"]) == (len(KEYS) - 1) * LRECL
    assert files["PRB.X.DUPS2"] == b""
    assert run["datasets_by_job"]["strict"]["ICE"]["SYSOUT.RPT.1"]["size"] == 72 * 121
