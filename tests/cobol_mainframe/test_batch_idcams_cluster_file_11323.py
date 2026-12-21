"""#11323: a generated job's DEFINE CLUSTER makes the data set and DELETE removes it, so the steps around an IDCAMS
model step see what it did. Before this, the catalog lived only in memory: CardDemo's delete / define / REPRO load jobs
failed at the REPRO with "DISP=OLD but no such data set exists". The generated jobs are compiled and run."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_forged_spring as spring  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

KSDS = "APP.MASTER.KSDS"
JCL = f"""//LOADJOB JOB 'LOAD'
//STEP05 EXEC PGM=IDCAMS
//SYSIN    DD *
   DELETE {KSDS} CLUSTER
   SET MAXCC = 0
/*
//STEP10 EXEC PGM=IDCAMS
//SYSIN    DD *
   DEFINE CLUSTER (NAME({KSDS}) -
          KEYS(4 0) RECORDSIZE(10 10) INDEXED)
/*
//STEP15 EXEC PGM=IDCAMS
//IN       DD DISP=SHR,DSN=APP.MASTER.PS
//OUT      DD DISP=OLD,DSN={KSDS}
//SYSIN    DD *
   REPRO INFILE(IN) OUTFILE(OUT)
/*
"""
RECORDS = b"0001AAAAAA0002BBBBBB"


DELETE_AFTER = f"""//STEP20 EXEC PGM=IDCAMS
//SYSIN    DD *
   DELETE {KSDS} CLUSTER
/*
"""


@pytest.mark.parametrize(("jcl", "left"), [(JCL, RECORDS), (JCL + DELETE_AFTER, None)], ids=["load", "delete"])
def test_a_generated_jobs_clusters_are_data_sets_for_its_other_steps(tmp_path, jcl, left):
    corpus = tmp_path / "corpus"
    (corpus / "jcl").mkdir(parents=True)
    (corpus / "cbl").mkdir()
    (corpus / "cbl" / "POSTIT.cbl").write_text("", encoding="utf-8")  # the batch runtime needs an estate with a program
    (corpus / "jcl" / "LOADJOB.jcl").write_text(jcl, encoding="utf-8")
    (tmp_path / "seed").write_bytes(RECORDS[:10] + b"\n" + RECORDS[10:] + b"\n")
    ir = load_galaxy_ir(scan_to_db(corpus, tmp_path / "scan"))
    forge = spring.forge_estate(ir, corpus, "cbl", {"LOADJOB": "LOADJOB.jcl"}, utility_jobs=["LOADJOB"])
    seeds = {"APP.MASTER.PS": {"job": "LOADJOB", "lrecl": 10, "recfm": "FB", "seed": str(tmp_path / "seed")}}
    run = spring.run_forged(forge, {}, tmp_path / "data", tmp_path / "build", seeds)
    if run is None:
        pytest.skip("no Spring Batch jars or JDK")
    job = run["strict"]["LOADJOB"]
    assert job["status"] == "COMPLETED", job
    file = tmp_path / "data" / "strict" / "LoadjobJobConfig" / KSDS
    assert (file.read_bytes() if file.exists() else None) == left
