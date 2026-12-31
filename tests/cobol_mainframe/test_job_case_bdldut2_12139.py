"""#12139: BDLDUT2's forged spec (estate-crucible). The job only ALTERs and PRINTs PROD.BDLD.XREF, which another job
DEFINEs, so the generated job's IDCAMS catalog must start with the KSDS the job case states."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence_forged_spring as efs  # noqa: E402

JOBS = ROOT / "tests/equivalence/jobs"
CASE = json.loads((JOBS / "estate-job-bdldut2.json").read_text(encoding="utf-8"))
SPEC = json.loads((JOBS / "estate-job-bdldut2.forged.json").read_text(encoding="utf-8"))
XREF = "PROD.BDLD.XREF"
DEFINE = f" DEFINE CLUSTER (NAME({XREF}) INDEXED -\n        KEYS(10 0) RECORDSIZE(40 40))\n"


def test_the_spec_runs_the_job_cases_steps_and_compares_the_renamed_cluster():
    assert [s["case"] for s in SPEC["steps"]] == [s["case"] for s in CASE["steps"]]
    idcams = CASE["steps"][0]["idcams"]["dds"]["XREF"]
    renamed = [f for f in SPEC["final_outputs"] if f["dataset"] == idcams["renamed_to"]]
    assert [(f["case"], f["dd"]) for f in renamed] == [(CASE["steps"][0]["case"], "XREF")]
    seed = (ROOT / SPEC["datasets"][XREF]["bytes"]).read_bytes()  # FB: no record separators
    assert seed and len(seed) % idcams["reclen"] == 0


def test_the_preloaded_cluster_is_defined_from_the_case():
    assert efs.cluster_seeds(SPEC["datasets"], CASE) == {"BDLDUT2": DEFINE}
    assert efs.cluster_seeds(SPEC["datasets"], CASE, {"BDLDUT2": "A\n"}) == {"BDLDUT2": "A\n" + DEFINE}
    assert efs.catalog_decks(SPEC["datasets"], CASE) == {}, "a cluster is not a GDG base to define from the case"


@pytest.mark.parametrize("wrong", [{"bytes": "other.dat"}, {"lrecl": 80}])
def test_a_seed_that_is_not_the_cases_starting_cluster_is_refused(wrong):
    datasets = {XREF: SPEC["datasets"][XREF] | wrong}
    with pytest.raises(ValueError, match="not the case's starting cluster"):
        efs.cluster_seeds(datasets, CASE)
