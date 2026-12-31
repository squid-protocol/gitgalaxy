"""#10086: an in-stream DD coded on an `EXEC PROC` with no procstepname is an override of the step IBM gives it
(z/OS MVS JCL Reference, "Modifying a procedure": the step the previous override named, else the first). It replaces
that procedure step's deck; it was listed with no procedure step, so the procedure's own deck ran, and a data DD was
dropped."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

JOB = "//GENJOB   JOB 1\n"
ONE = "//S1       EXEC PGM=POSTIT\n//SYSIN    DD *\n PROC ONE\n/*\n//INFILE   DD *\n DATA ONE\n/*\n"
TWO = "//S2       EXEC PGM=POSTIT\n//SYSIN    DD *\n PROC TWO\n/*\n"


def _inline(steps: str, override: str, caller: str = "RUN") -> str:
    return f"{JOB}//P        PROC\n{steps}//         PEND\n//{caller:<8} EXEC PROC=P\n{override}"


def _read(tmp_path, jcl: str, **members: str):
    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "GENJOB.jcl").write_text(jcl, encoding="utf-8")
    for name, text in members.items():
        (repo / f"{name}.prc").write_text(text, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    facts = {"job_steps": ir.job_steps(), "job_dds": ir.job_dds(), "job_sysin": ir.job_sysin()}
    forge = BatchForge(
        {}, {"sections": {k: {"facts": v} for k, v in facts.items()}}, "com.gitgalaxy", load_target(None)
    )
    return forge, facts


def _decks(forge: BatchForge, dd: str) -> list:
    """The body each step of the job reads from `dd`."""
    unit = next(k[0] for k in forge.sysin)
    (job,) = forge.jobs
    return [[x.strip() for x in forge._deck(unit, st.ordinal, st, dd)] for st in job.steps]


@pytest.mark.parametrize("dd", ["SYSIN", "INFILE"])
def test_an_unqualified_override_replaces_the_first_steps_deck(tmp_path, dd):
    forge, facts = _read(tmp_path, _inline(ONE + TWO, f"//{dd:<8} DD *\n OVERRIDE\n/*\n"))
    mine = [r for r in facts["job_sysin"] if r["dd"] == dd]
    assert [(r["proc_step"], r["body"].strip()) for r in mine if "OVERRIDE" in r["body"]] == [("S1", "OVERRIDE")]
    assert not any(r["proc_step"] == "S1" and "ONE" in r["body"] for r in mine)
    assert _decks(forge, dd)[0] == ["OVERRIDE"]
    if dd == "SYSIN":
        assert _decks(forge, dd)[1] == ["PROC TWO"]  # the second step keeps its own


def test_an_unqualified_override_follows_the_step_the_previous_one_named(tmp_path):
    forge, _ = _read(tmp_path, _inline(ONE + TWO, "//S2.OTHER DD *\n X\n/*\n//SYSIN    DD *\n OVERRIDE\n/*\n"))
    assert _decks(forge, "SYSIN") == [["PROC ONE"], ["OVERRIDE"]]


def test_a_procedure_with_no_deck_gets_the_override_on_its_first_step_only(tmp_path):
    steps = "//S1       EXEC PGM=POSTIT\n//S2       EXEC PGM=POSTIT\n"
    forge, _ = _read(tmp_path, _inline(steps, "//SYSIN    DD *\n OVERRIDE\n/*\n"))
    assert _decks(forge, "SYSIN") == [["OVERRIDE"], []]


def test_a_concatenated_member_stays_with_its_override(tmp_path):
    forge, _ = _read(tmp_path, _inline(ONE, "//SYSIN    DD *\n FIRST\n/*\n//         DD *\n SECOND\n/*\n"))
    assert _decks(forge, "SYSIN") == [["FIRST", "SECOND"]]


def test_a_cataloged_procedure_is_overridden_too(tmp_path):
    member = "//P        PROC\n" + ONE
    forge, _ = _read(tmp_path, JOB + "//RUN      EXEC P\n//SYSIN    DD *\n OVERRIDE\n/*\n", P=member)
    assert _decks(forge, "SYSIN") == [["OVERRIDE"]]


def test_an_override_that_cannot_be_carried_still_drops_the_procedure_deck(tmp_path):
    forge, facts = _read(tmp_path, _inline(ONE, "//INFILE   DD *,LRECL=121\n OVERRIDE\n/*\n"))
    assert not any("DATA ONE" in r["body"] for r in facts["job_sysin"])
    assert [(r["proc_step"], r.get("not_kept")) for r in facts["job_sysin"] if r["dd"] == "INFILE"] == [("S1", True)]
    assert _decks(forge, "INFILE") == [[]]


def test_an_unqualified_override_of_a_dataset_dd_refuses_the_call(tmp_path):
    steps = "//S1       EXEC PGM=POSTIT\n//INFILE   DD DSN=A.IN,DISP=SHR\n"
    _, facts = _read(tmp_path, _inline(steps, "//INFILE   DD *\n OVERRIDE\n/*\n"))
    assert [s for j in facts["job_steps"] for s in j["steps"] if "dd_override_refused" in s]


def test_a_qualified_override_and_a_program_step_are_unchanged(tmp_path):
    forge, _ = _read(
        tmp_path,
        _inline(ONE + TWO, "//S2.SYSIN DD *\n OVERRIDE\n/*\n")
        + "//LAST     EXEC PGM=POSTIT\n//SYSIN    DD *\n OWN\n/*\n",
    )
    assert _decks(forge, "SYSIN") == [["PROC ONE"], ["OVERRIDE"], ["OWN"]]
