"""#10086: an in-stream DD overriding a procedure DD that names no dataset.

SYSOUT=: `*` / DATA are mutually exclusive with SYSOUT, and the override nullifies the procedure's parameter (MVS JCL
Reference GC28-1757-07, "Rules for Modifying OUTPUT JCL or DD Parameters"), so the step reads the cards. A system-named
temporary is not dropped: it stays refused, never an empty data set.

DUMMY: an in-stream DD overriding it nullifies DUMMY (z/OS MVS JCL Reference, DD DUMMY,
"Overriding a procedure DD statement": a `*` or DATA parameter on the override), so the step reads the cards.
`job_dds` kept the procedure's DUMMY row beside the deck (refused as a clash), and a deck whose body is not kept
left the DUMMY bound: an empty data set where the step reads cards."""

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
PROG = "//S1       EXEC PGM=POSTIT\n//INFILE   DD DUMMY\n//OTHER    DD DUMMY\n"
TWO = "//S2       EXEC PGM=POSTIT\n//INFILE   DD DUMMY\n"
CARDS = " CARD\n/*\n"
SKELETONS = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}


def _inline(steps: str, override: str) -> str:
    return f"{JOB}//P        PROC\n{steps}//         PEND\n//RUN      EXEC PROC=P\n{override}"


def _read(tmp_path, jcl: str, **members: str):
    """(the generated DDs of each step, the `job_dds` rows that are DUMMY, all `job_dds` rows)."""
    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "GENJOB.jcl").write_text(jcl, encoding="utf-8")
    for name, text in members.items():
        (repo / f"{name}.prc").write_text(text, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    facts = {"job_steps": ir.job_steps(), "job_dds": ir.job_dds(), "job_sysin": ir.job_sysin()}
    sections = {k: {"facts": v} for k, v in facts.items()}
    forge = BatchForge(SKELETONS, {"sections": sections}, "com.gitgalaxy", load_target(None))
    (job,) = forge.jobs
    dummies = [(r["proc_step"], r["dd"]) for r in facts["job_dds"] if r.get("kind") == "DUMMY"]
    return [BatchForge._dds(st) for st in job.steps], dummies, facts["job_dds"]


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize("star", ["*", "DATA"])
def test_the_deck_nullifies_the_procedure_dummy(tmp_path, ref, star):
    (one, two), dummies, _ = _read(tmp_path, _inline(PROG + TWO, f"//{ref:<9} DD {star}\n{CARDS}"))
    assert dummies == [("S1", "OTHER"), ("S2", "INFILE")]
    assert 'Dd.instream("INFILE"' in one and "Dd.unbindable" not in one
    assert 'Dd.dummy("INFILE")' in two


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
def test_a_deck_that_is_not_carried_is_refused_by_name_never_dummy(tmp_path, ref):
    (one,), dummies, _ = _read(tmp_path, _inline(PROG, f"//{ref:<9} DD *,LRECL=100\n{CARDS}"))
    assert dummies == [("S1", "OTHER")]
    assert 'Dd.unbindable("INFILE"' in one


def test_a_cataloged_procedure_dummy_is_nullified(tmp_path):
    jcl = f"{JOB}//RUN      EXEC P\n//S1.INFILE DD *\n{CARDS}"
    (one,), dummies, _ = _read(tmp_path, jcl, P=f"//P        PROC\n{PROG}")
    assert dummies == [("S1", "OTHER")]
    assert 'Dd.instream("INFILE"' in one


def test_a_dataset_dd_is_not_dropped(tmp_path):
    steps = "//S1       EXEC PGM=POSTIT\n//INFILE   DD DSN=A.B,DISP=SHR\n"
    _, _, rows = _read(tmp_path, _inline(steps, f"//S1.INFILE DD *\n{CARDS}"))
    assert [r["dd"] for r in rows] == ["INFILE"]


def test_a_later_concatenated_member_stays(tmp_path):
    steps = "//S1       EXEC PGM=POSTIT\n//INFILE   DD DUMMY\n//         DD DSN=A.B,DISP=SHR\n"
    _, dummies, rows = _read(tmp_path, _inline(steps, f"//S1.INFILE DD *\n{CARDS}"))
    assert dummies == []
    assert [r["dsn"] for r in rows] == ["A.B"]


def test_without_an_override_the_dummy_stays(tmp_path):
    _, dummies, _ = _read(tmp_path, _inline(PROG, ""))
    assert dummies == [("S1", "INFILE"), ("S1", "OTHER")]


@pytest.mark.parametrize("ref", ["S1.SYSUT1", "SYSUT1"])
def test_iebgener_copies_the_cards_that_replace_a_dummy_sysut1(tmp_path, ref):
    steps = (
        "//S1       EXEC PGM=IEBGENER\n//SYSPRINT DD SYSOUT=*\n//SYSIN    DD DUMMY\n//SYSUT1   DD DUMMY\n"
        "//SYSUT2   DD DSN=A.B,DISP=(NEW,CATLG),DCB=(RECFM=FB,LRECL=80)\n"
    )
    (one,), dummies, rows = _read(tmp_path, _inline(steps, f"//{ref:<9} DD *\n{CARDS}"))
    assert dummies == [("S1", "SYSIN")]
    assert [r["dd"] for r in rows] == ["SYSPRINT", "SYSIN", "SYSUT2"]
    assert 'Dd.instream("SYSUT1"' in one


# The other procedure DDs that name no dataset: SYSOUT= and a system-named temporary.
SPOOL = "//S1       EXEC PGM=POSTIT\n//INFILE   DD SYSOUT=*\n//OTHER    DD SYSOUT=*\n"
SPOOL_TWO = "//S2       EXEC PGM=POSTIT\n//INFILE   DD SYSOUT=*\n"
TEMP = "//S1       EXEC PGM=POSTIT\n//INFILE   DD UNIT=SYSDA,SPACE=(TRK,1)\n"


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize("star", ["*", "DATA"])
def test_the_deck_nullifies_the_procedure_sysout(tmp_path, ref, star):
    (one, two), _, rows = _read(tmp_path, _inline(SPOOL + SPOOL_TWO, f"//{ref:<9} DD {star}\n{CARDS}"))
    assert [(r["proc_step"], r["dd"]) for r in rows] == [("S1", "OTHER"), ("S2", "INFILE")]
    assert 'Dd.instream("INFILE"' in one and "Dd.unbindable" not in one
    assert 'Dd.spool("INFILE"' in two


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize("star", ["*", "DATA"])
@pytest.mark.parametrize("proc_dd", [SPOOL, TEMP])
def test_a_deck_that_is_not_carried_never_leaves_the_sysout_or_temporary_bound(tmp_path, ref, star, proc_dd):
    (one,), _, rows = _read(tmp_path, _inline(proc_dd, f"//{ref:<9} DD {star},LRECL=100\n{CARDS}"))
    assert 'Dd.unbindable("INFILE"' in one
    assert 'Dd.spool("INFILE"' not in one and '"INFILE", "&&' not in one
    assert not [r for r in rows if r["dd"] == "INFILE" and r.get("kind") == "SYSOUT"]


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
def test_a_carried_deck_over_a_temporary_is_still_refused(tmp_path, ref):
    (one,), _, _ = _read(tmp_path, _inline(TEMP, f"//{ref:<9} DD *\n{CARDS}"))
    assert 'Dd.unbindable("INFILE"' in one and 'Dd.instream("INFILE"' not in one


def test_a_cataloged_procedure_sysout_is_nullified(tmp_path):
    jcl = f"{JOB}//RUN      EXEC P\n//S1.INFILE DD *\n{CARDS}"
    (one,), _, _ = _read(tmp_path, jcl, P=f"//P        PROC\n{SPOOL}")
    assert 'Dd.instream("INFILE"' in one and "Dd.unbindable" not in one
