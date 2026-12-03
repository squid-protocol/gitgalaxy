"""#10008: a JCL file with several JOB cards is several jobs, to every reader of its job-flow state."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402


def _program(name: str) -> str:
    return (
        "\n".join(
            "       " + line
            for line in (
                "IDENTIFICATION DIVISION.",
                f"PROGRAM-ID. {name}.",
                "ENVIRONMENT DIVISION.",
                "INPUT-OUTPUT SECTION.",
                "FILE-CONTROL.",
                "    SELECT IN-FILE ASSIGN TO INDD.",
                "DATA DIVISION.",
                "FILE SECTION.",
                "FD  IN-FILE.",
                "01  IN-REC PIC X(80).",
                "PROCEDURE DIVISION.",
                "    OPEN INPUT IN-FILE.",
                "    CLOSE IN-FILE.",
                "    GOBACK.",
            )
        )
        + "\n"
    )


# Two jobs in one member: equal step and DD names, an in-stream PROC of the same name with different bodies,
# an IF the first job leaves open, and a dataset the first job creates and the second reads.
PAIR = """\
//FIRST    JOB (1),'A',COND=(4,LT)
//WORK     PROC
//P1       EXEC PGM=PROGA
//INDD     DD DSN=APP.PROC.FIRST,DISP=SHR
// PEND
//STEP1    EXEC PGM=PROGA
//INDD     DD DSN=APP.IN.FIRST,DISP=SHR
//OUT      DD DSN=APP.SHARED,DISP=(NEW,CATLG)
//SYSIN    DD *
 FIRST DECK
/*
//CALL     EXEC WORK
//         IF STEP1.RC = 0 THEN
//LATE     EXEC PGM=IEFBR14
//SECOND   JOB (1),'B'
//WORK     PROC
//P2       EXEC PGM=PROGB
//INDD     DD DSN=APP.PROC.SECOND,DISP=SHR
// PEND
//STEP1    EXEC PGM=PROGB
//INDD     DD DSN=APP.IN.SECOND,DISP=SHR
//IN       DD DSN=APP.SHARED,DISP=SHR
//SYSIN    DD *
 SECOND DECK
/*
//CALL     EXEC WORK
"""

# A name only an earlier job defines in-stream: ELSEWHERE has a cataloged member, NOWHERE has none.
BORROW = """\
//OWNER    JOB
//ELSEWHERE PROC
//X1       EXEC PGM=PROGA
// PEND
//NOWHERE  PROC
//X2       EXEC PGM=PROGA
// PEND
//BORROWER JOB
//S1       EXEC ELSEWHERE
//S2       EXEC NOWHERE
"""

SAME_NAME = """\
//TWIN     JOB
//ONE      EXEC PGM=PROGA
//TWIN     JOB
//TWO      EXEC PGM=PROGB
"""

SOLO = """\
//SOLO     JOB
//STEP1    EXEC PGM=PROGA
//INDD     DD DSN=APP.SOLO,DISP=SHR
//SYSIN    DD *
 SOLO DECK
/*
"""

FILES = {
    "cbl/PROGA.cbl": _program("PROGA"),
    "cbl/PROGB.cbl": _program("PROGB"),
    "jcl/PAIR.jcl": PAIR,
    "jcl/BORROW.jcl": BORROW,
    "jcl/TWIN.jcl": SAME_NAME,
    "jcl/SOLO.jcl": SOLO,
    "proc/ELSEWHERE.prc": "//ELSEWHERE PROC\n//CAT1     EXEC PGM=PROGB\n// PEND\n",
}


@pytest.fixture(scope="module")
def ir(tmp_path_factory):
    repo = tmp_path_factory.mktemp("multijob")
    for name, text in FILES.items():
        path = repo / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return load_galaxy_ir(scan_to_db(repo, tmp_path_factory.mktemp("scan")))


def _of(rows, file):
    return [r for r in rows if r["file"] == file]


def test_each_job_card_is_a_job_with_its_own_steps_and_cond(ir):
    first, second = _of(ir.job_steps(), "jcl/PAIR.jcl")
    assert (first["job"], first["job_index"], first["cond"]) == ("FIRST", 1, "(4,LT)")
    assert (second["job"], second["job_index"], second["cond"]) == ("SECOND", 2, None)
    assert [(s["ordinal"], s["step"]) for s in first["steps"]] == [(1, "STEP1"), (2, "CALL"), (3, "LATE")]
    assert [(s["ordinal"], s["step"]) for s in second["steps"]] == [(1, "STEP1"), (2, "CALL")]
    # the IF the first job never closed does not guard the second job's steps
    assert first["steps"][2]["if_cond"] and not any(s["if_cond"] for s in second["steps"])


def test_a_call_sees_only_its_own_jobs_instream_procedure(ir):
    first, second = _of(ir.job_steps(), "jcl/PAIR.jcl")
    assert [s["step"] for s in first["steps"][1]["expands_to"]] == ["P1"]
    assert [s["step"] for s in second["steps"][1]["expands_to"]] == ["P2"]
    _owner, borrower = _of(ir.job_steps(), "jcl/BORROW.jcl")
    cataloged, unknown = borrower["steps"]
    assert (cataloged["proc_file"], [s["step"] for s in cataloged["expands_to"]]) == ("proc/ELSEWHERE.prc", ["CAT1"])
    assert (unknown["proc_file"], unknown["expands_to"]) == (None, [])


def test_equal_step_and_dd_names_stay_in_their_job(ir):
    dds = _of(ir.job_dds(), "jcl/PAIR.jcl")
    got = {(d["job_index"], d["step"], d["proc_step"], d["dd"]): d["dsn"] for d in dds}
    assert len(got) == len(dds)
    assert got == {
        (1, "STEP1", None, "INDD"): "APP.IN.FIRST",
        (1, "STEP1", None, "OUT"): "APP.SHARED",
        (1, "CALL", "P1", "INDD"): "APP.PROC.FIRST",
        (2, "STEP1", None, "INDD"): "APP.IN.SECOND",
        (2, "STEP1", None, "IN"): "APP.SHARED",
        (2, "CALL", "P2", "INDD"): "APP.PROC.SECOND",
    }
    decks = [(d["job"], d["job_index"], d["ordinal"], d["body"].strip()) for d in _of(ir.job_sysin(), "jcl/PAIR.jcl")]
    assert decks == [("FIRST", 1, 1, "FIRST DECK"), ("SECOND", 2, 1, "SECOND DECK")]


def test_lineage_binds_a_program_to_its_own_jobs_dd(ir):
    bound = {
        (e["program"], e["dsn"])
        for e in ir.dataset_lineage()
        if e["job"] == "jcl/PAIR.jcl" and e["step"] == "STEP1" and e["dd_name"] == "INDD"
    }
    assert bound == {("cbl/PROGA.cbl", "APP.IN.FIRST"), ("cbl/PROGB.cbl", "APP.IN.SECOND")}


def test_two_jobs_of_one_file_are_two_jobs_to_the_dataset_readers(ir):
    (edge,) = [e for e in ir.job_dataset_flow() if e["dataset"] == "APP.SHARED"]
    assert (edge["producer"]["job_index"], edge["consumer"]["job_index"], edge["same_job"]) == (1, 2, False)
    assert sorted(b["job_index"] for b in ir.shared_datasets()["APP.SHARED"]) == [1, 2]


def test_a_one_job_file_keeps_its_shape(ir):
    (job,) = _of(ir.job_steps(), "jcl/SOLO.jcl")
    rows = [job, *_of(ir.job_dds(), "jcl/SOLO.jcl"), *_of(ir.job_sysin(), "jcl/SOLO.jcl")]
    assert len(rows) == 3 and not any("job_index" in r for r in rows)


def test_the_forge_keeps_each_job_its_own_dds_decks_and_name(ir):
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in ("PROGA", "PROGB")}
    facts = {
        "job_steps": ir.job_steps(),
        "job_dds": ir.job_dds(),
        "job_sysin": ir.job_sysin(),
        "job_dataset_flow": ir.job_dataset_flow(),
    }
    estate = {"sections": {name: {"facts": rows} for name, rows in facts.items()}}
    forge = BatchForge(skeletons, estate, "com.gitgalaxy", load_target(None))
    first, second = [j for j in forge.jobs if j.file == "jcl/PAIR.jcl"]
    for job, mine, theirs in ((first, "FIRST", "SECOND"), (second, "SECOND", "FIRST")):
        plan = repr(job.steps)
        assert f"APP.IN.{mine}" in plan and f"APP.IN.{theirs}" not in plan
        assert f"APP.PROC.{theirs}" not in plan
    assert first.cls != second.cls and first.spring != second.spring
    twins = [j for j in forge.jobs if j.file == "jcl/TWIN.jcl"]
    assert [j.index for j in twins] == [1, 2] and len({j.spring for j in twins}) == 2
    # what a member of several jobs submits is not one job, so none of them stands for it
    assert not {"jcl/PAIR.jcl", "jcl/TWIN.jcl"} & set(forge.by_file)
    assert "jcl/SOLO.jcl" in forge.by_file
    assert forge.sources()
