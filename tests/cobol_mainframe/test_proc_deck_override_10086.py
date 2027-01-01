"""#10086: a call override that is not in-stream, over a procedure's in-stream deck.

`job_sysin` kept the procedure's deck listed, so a utility or runner was answered from it. DUMMY is mutually exclusive
with `*` / DATA (z/OS MVS JCL Reference, DUMMY "Relationship to other parameters") and an override adding a mutually
exclusive parameter nullifies the procedure's (Rules for modifying OUTPUT JCL or DD parameters): the deck is gone.
DSNAME may be coded with `*` ("* Parameter", "Relationship to other parameters"), and IBM's pages do not say which is
read: those overrides, like SYSOUT=, PATH=, SUBSYS= and a temporary, refuse the step by name."""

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
SKELETONS = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
OTHER = ["DSN=A.CTL,DISP=SHR", "SYSOUT=*", "PATH='/u/x'", "SUBSYS=ABC", "UNIT=SYSDA,SPACE=(TRK,1)"]
REFUSED = "overrides a procedure's in-stream deck"


def _inline(steps: str, override: str) -> str:
    return f"{JOB}//P        PROC\n{steps}//         PEND\n//RUN      EXEC PROC=P\n{override}"


def _proc(program: str, dd: str, star: str = "*", rest: str = "") -> str:
    return f"//S1       EXEC PGM={program}\n//{dd:<8} DD {star}\n OLD CARD\n/*\n{rest}"


def _read(tmp_path, jcl: str, **members: str):
    """(the one forged step, its `job_sysin` rows)."""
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
    return job.steps[0], facts["job_sysin"]


@pytest.mark.parametrize("ref", ["S1.INFILE", "INFILE"])
@pytest.mark.parametrize("star", ["*", "DATA"])
def test_dummy_nullifies_the_procedure_deck(tmp_path, ref, star):
    st, decks = _read(tmp_path, _inline(_proc("POSTIT", "INFILE", star), f"//{ref:<9} DD DUMMY\n"))
    assert decks == []
    assert BatchForge._dds(st) == 'Dd.dummy("INFILE")'


@pytest.mark.parametrize("over", ["DUMMY", *OTHER])
def test_no_utility_is_answered_from_a_replaced_deck(tmp_path, over):
    st, decks = _read(tmp_path, _inline(_proc("IDCAMS", "SYSIN"), f"//S1.SYSIN  DD {over}\n"))
    assert st.refused and not [d for d in decks if d["body"]]


@pytest.mark.parametrize("over", OTHER)
def test_another_source_over_a_deck_is_refused_by_name(tmp_path, over):
    st, decks = _read(tmp_path, _inline(_proc("IDCAMS", "SYSIN"), f"//S1.SYSIN  DD {over}\n"))
    assert [(d["dd"], d["body"]) for d in decks] == [("SYSIN", "")] and decks[0]["overridden"]
    assert REFUSED in st.refused


@pytest.mark.parametrize("over", OTHER)
def test_an_estate_program_is_refused_the_dd_not_handed_the_old_deck(tmp_path, over):
    st, _ = _read(tmp_path, _inline(_proc("POSTIT", "INFILE"), f"//S1.INFILE DD {over}\n"))
    dds = BatchForge._dds(st)
    assert dds.count('"INFILE"') == 1 and 'Dd.unbindable("INFILE"' in dds and "OLD CARD" not in dds


def test_a_runner_does_not_run_the_deck_a_member_overrides(tmp_path):
    steps = "//S1       EXEC PGM=IKJEFT01\n//SYSTSIN  DD *\n DSN SYSTEM(DB2)\n RUN PROGRAM(POSTIT)\n END\n/*\n"
    st, _ = _read(tmp_path, _inline(steps, "//S1.SYSTSIN DD DSN=A.CNTL(OTHER),DISP=SHR\n"))
    assert REFUSED in st.refused


def test_iebgener_does_not_copy_a_replaced_sysut1_deck(tmp_path):
    rest = "//SYSIN    DD DUMMY\n//SYSUT2   DD DSN=A.B,DISP=(NEW,CATLG)\n"
    st, _ = _read(tmp_path, _inline(_proc("IEBGENER", "SYSUT1", rest=rest), "//S1.SYSUT1 DD DSN=A.IN,DISP=SHR\n"))
    assert REFUSED in st.refused


def test_a_dummy_over_a_control_deck_leaves_iebgener_a_plain_copy(tmp_path):
    rest = "//SYSUT1   DD DSN=A.IN,DISP=SHR\n//SYSUT2   DD DSN=A.B,DISP=(NEW,CATLG)\n"
    steps = f"//S1       EXEC PGM=IEBGENER\n//SYSIN    DD *\n GENERATE MAXFLDS=1\n/*\n{rest}"
    st, _ = _read(tmp_path, _inline(steps, "//S1.SYSIN  DD DUMMY\n"))
    assert st.refused is None


def test_a_cataloged_procedure_deck_is_nullified(tmp_path):
    proc = f"//P        PROC\n{_proc('POSTIT', 'INFILE')}"
    _, decks = _read(tmp_path, f"{JOB}//RUN      EXEC P\n//S1.INFILE DD DUMMY\n", P=proc)
    assert decks == []


@pytest.mark.parametrize(
    "override",
    ["", "//S1.OTHER  DD DUMMY\n", "//S1.INFILE DD DISP=SHR\n", "//S1.INFILE DD SYSOUT=\n"],
)
def test_the_deck_stays_without_another_source(tmp_path, override):
    _, decks = _read(tmp_path, _inline(_proc("POSTIT", "INFILE"), override))
    assert [(d["dd"], d["body"]) for d in decks] == [("INFILE", " OLD CARD\n")]


def test_a_later_concatenated_deck_stays(tmp_path):
    steps = "//S1       EXEC PGM=POSTIT\n//INFILE   DD DSN=A.B,DISP=SHR\n//         DD *\n OLD CARD\n/*\n"
    _, decks = _read(tmp_path, _inline(steps, "//S1.INFILE DD DUMMY\n"))
    assert [(d["dd"], d["body"]) for d in decks] == [("INFILE", " OLD CARD\n")]


def test_an_override_whose_body_is_not_kept_does_not_leave_the_old_deck(tmp_path):
    st, decks = _read(tmp_path, _inline(_proc("POSTIT", "INFILE"), "//S1.INFILE DD *,LRECL=100\nNEW\n/*\n"))
    assert [(d["dd"], d["body"], d["overridden"]) for d in decks] == [("INFILE", "", "DD_STAR")]
    dds = BatchForge._dds(st)
    assert 'Dd.unbindable("INFILE"' in dds and "OLD CARD" not in dds
