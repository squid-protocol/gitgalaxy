"""#12139: the committed BDLDUT3 job case (estate-crucible): ICE010, SRT020 and the `ieb` step its own JCL states."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence_forged_spring as efs  # noqa: E402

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
    assert job["assumed_steps"] == {"SRT030": "F4"}, "ICE222A: no job step states that end"
    ice, sort, ieb = job["steps"]
    assert ice["inputs"] == {"IN": "bdld-ut3-xrefin.txt"} and sort["inputs"] == {"SORTIN": "bdld-ut3-xrefin.txt"}
    assert ieb["ieb"]["steps"] == ["UPD040", "PCH050", "CMP060"]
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
