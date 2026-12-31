"""#12139: the committed BDLDUT3 job case (estate-crucible): ICE010, SRT020 and the `ieb` slice of its remaining JCL steps."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence_dsntiaul as generated  # noqa: E402
import equivalence_forged_spring as efs  # noqa: E402
import equivalence_iebutil as ieb  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dfsort  # noqa: E402

CASE = ROOT / "tests/equivalence/est-bdld-sort-bdldut3"
JOBS = ROOT / "tests/equivalence/jobs"

SRT020 = " SORT FIELDS=(1,10,CH,A)\n INREC IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(36:C'ACTIVE'))\n"


def test_the_committed_sort_is_the_lowering_of_srt020s_cards():
    lowered = dfsort.cobol_program(dfsort.parse(SRT020), 40, ["SORTIN"], lrecl=40)
    assert (CASE / "DFSORTST.cbl").read_text(encoding="utf-8") == lowered


def test_the_shared_xrefin_suits_both_the_sort_and_icetool():
    """One PROD.BDLD.XREFIN feeds every step. ICETOOL needs repeated keys; SORT has no EQUALS (register F4), so records
    that share a key must be byte-identical or their order, and the proof, would not be fixed."""
    rows = (JOBS / "bdld-ut3-xrefin.txt").read_text(encoding="utf-8").splitlines()
    assert (CASE / "sortin.txt").read_text(encoding="utf-8").splitlines() == rows
    assert {len(r) for r in rows} == {40}
    by_key = {key: {r for r in rows if r[:10] == key} for key in (r[:10] for r in rows)}
    assert len(by_key) < len(rows), "ICETOOL's ALLDUPS has nothing to select without a repeated key"
    assert all(len(records) == 1 for records in by_key.values())
    assert sorted(by_key, key=lambda k: k.encode("cp037")) != sorted(by_key), "EBCDIC and ASCII order must differ"
    flags = {r[34] for r in rows}
    assert "A" in flags and flags - {"A"}, "position 35, the byte SRT020's IFTHEN reads"


def test_the_job_case_runs_the_ieb_steps_on_the_sorts_output():
    job = json.loads((JOBS / "estate-job-bdldut3.json").read_text(encoding="utf-8"))
    assert "assumed_steps" not in job, "every JCL step is run"
    ice, sort, ieb = job["steps"]
    assert ice["inputs"] == {"IN": "bdld-ut3-xrefin.txt"} and sort["inputs"] == {"SORTIN": "bdld-ut3-xrefin.txt"}
    assert ieb["ieb"]["steps"] == ["SRT030", "UPD040", "PCH050", "CMP060", "ALC070", "DEL080"]
    assert ieb["inputs"] == {"PROD.BDLD.XREFIN": "bdld-ut3-xrefin.txt"}
    assert ieb["feeds"] == {"PROD.BDLD.XREFFLG": {"step": sort["case"], "dd": "SORTOUT"}}


def test_the_forged_spec_runs_the_job_cases_steps():
    """The S3 spec (#12139) claims the same JCL steps as the job case, and their outputs, from one seeded XREFIN."""
    spec = json.loads((JOBS / "estate-job-bdldut3.forged.json").read_text(encoding="utf-8"))
    job = json.loads((JOBS / "estate-job-bdldut3.json").read_text(encoding="utf-8"))
    assert spec["case"] == "estate-job-bdldut3" and spec["forge_utility_jobs"] == [job["job"]]
    assert [s["case"] for s in spec["steps"]] == [s["case"] for s in job["steps"]]
    assert spec["steps"][-1]["jcl_steps"] == job["steps"][-1]["ieb"]["steps"]
    assert spec["datasets"]["PROD.BDLD.XREFIN"]["seed"].endswith("/bdld-ut3-xrefin.txt")


def test_each_jcl_step_of_an_ieb_case_step_is_held_to_its_own_return_code():
    """One case step, three JCL steps, three codes: the Spring run is compared with each (IEBCOMPR ends RC 8)."""
    spec = {"steps": [{"case": "ieb", "job": "J", "jcl_steps": ["UPD", "CMP"]}]}
    report = {"steps": [{"case": "ieb", "return_code": {"assumed": [0, 8]}}]}
    per_step = efs.step_rcs(spec, report)
    assert per_step == {("ieb", "UPD"): 0, ("ieb", "CMP"): 8}
    forge = SimpleNamespace(jobs=[SimpleNamespace(job="J", forged=True, kind="utility", reason="", steps=[])])

    def statuses(cmp_code):
        jr = {"status": "COMPLETED", "steps": {"UPD": ("RC=0", None), "CMP": (cmp_code, None)}}
        (row,) = efs.compare_run(forge, spec, {}, {"ieb"}, {m: {"J": jr} for m in ("strict", "skip")}, per_step)
        return {m: r["status"] for m, r in row["modes"].items()}

    assert statuses("RC=8") == {"strict": "equal", "skip": "equal"}
    assert statuses("RC=0") == {"strict": "differs", "skip": "differs"}


# estate-crucible is not in this checkout: a made-up job with BDLDUT3's SRT030 / ALC070 / DEL080 shapes
UTILITIES = """//MADEUP   JOB CLASS=A
//ENDS     EXEC PGM=SORT
//SORTIN   DD DSN=MADE.UP.CSV,DISP=SHR
//SYSOUT   DD SYSOUT=*
//OUT1     DD DSN=MADE.UP.PARSED,DISP=(NEW,CATLG,DELETE),UNIT=SYSDA,
//             SPACE=(CYL,(1,1)),DCB=(RECFM=FB,LRECL=40)
//SYSIN    DD *
 SORT FIELDS=COPY
 INREC PARSE=(%01=(ENDBEFR=C',',FIXLEN=10)),BUILD=(%01,11:C'X')
 OUTFIL FNAMES=OUT1,OVERLAY=(41:C'ZZ')
/*
//ALC      EXEC PGM=IEFBR14
//NEWDD    DD DSN=MADE.UP.WORK,DISP=(NEW,CATLG),UNIT=SYSDA,
//             SPACE=(CYL,(1,1)),DCB=(RECFM=FB,LRECL=40)
//DEL      EXEC PGM=IEFBR14
//OLDDD    DD DSN=MADE.UP.WORK,DISP=(OLD,DELETE)
"""


def test_an_ice222a_sort_ends_rc_16_and_iefbr14_only_allocates_and_deletes():
    steps = ieb.slice_jcl(UTILITIES, ["ENDS", "ALC", "DEL"])[1]
    assert ieb.model(steps, {}) == ({"MADE.UP.PARSED": b""}, [16, 0, 0])
    assert ieb.model(steps[:2], {})[0] == {"MADE.UP.PARSED": b"", "MADE.UP.WORK": b""}
    with pytest.raises(Unsupported, match="no earlier step left"):
        ieb.model(steps[2:], {})


def test_a_sort_ibm_does_not_end_is_refused():
    steps = ieb.slice_jcl(UTILITIES.replace("LRECL=40)\n//SYSIN", "LRECL=42)\n//SYSIN"), ["ENDS"])[1]
    with pytest.raises(Unsupported, match="ICE222A"):
        ieb.model(steps, {})


@pytest.mark.skipif(not generated.can_run_java(db2_jar=False), reason="needs a JDK and the Spring jars")
@pytest.mark.slow(reason="compiles and runs the generated Spring job")
def test_the_generated_job_catalogs_the_ended_sorts_output_and_deletes_the_work_data_set(tmp_path):
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "MADEUP.jcl").write_bytes(UTILITIES.encode())
    spec = {"jcl": "@corpus/MADEUP.jcl", "steps": ["ENDS", "ALC", "DEL"], "datasets": {}}
    report: dict = {"steps": []}
    step = {"case": "made-up-utilities", "ieb": spec}
    ok = ieb.run(None, {"corpus": "made-up"}, step, {}, {}, report, tmp_path / "corpus", tmp_path / "work", False)
    (entry,) = report["steps"]
    assert ok, entry
    assert entry["return_code"] == {"assumed": [16, 0, 0], "java": ["RC=16", "RC=0", "RC=0"]}
    assert entry["outputs"] == {"MADE.UP.PARSED": {"equal": 0, "records": 0}}
