"""#4890: an in-stream utility deck written inside a PROC definition reaches the forge's utility refusal checks.
`GalaxyIR.job_sysin` lists it under the calling step with the procedure step as `proc_step`; an IEBGENER control
statement there is refused by name, never copied; a `//PROCSTEP.SYSIN` override replaces it; symbols are refused."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402


def _jcl(deck: str, override: str = "") -> str:
    return (
        "//GENJOB   JOB 1\n//GENP     PROC\n//GEN      EXEC PGM=IEBGENER\n//SYSUT1   DD DSN=A.IN,DISP=SHR\n"
        f"//SYSUT2   DD DSN=A.OUT,DISP=(NEW,CATLG)\n//SYSIN    DD *\n{deck}/*\n//         PEND\n"
        f"//S1       EXEC PROC=GENP\n{override}"
    )


def _forge(tmp_path, jcl: str) -> BatchForge:
    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "GENJOB.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    sections = {
        "job_steps": {"facts": ir.job_steps()},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    return BatchForge({}, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    (job,) = forge.jobs
    (st,) = job.steps
    return st


def test_a_proc_deck_is_listed_under_the_calling_step(tmp_path):
    forge = _forge(tmp_path, _jcl(" GENERATE MAXFLDS=1\n"))
    assert any(k[2] == "GEN" and k[3] == "SYSIN" for k in forge.sysin)


def test_an_iebgener_control_statement_in_a_proc_is_refused_not_copied(tmp_path):
    st = _step(_forge(tmp_path, _jcl(" GENERATE MAXFLDS=1\n")))
    assert st.refused and "GENERATE" in st.refused


def test_a_proc_without_a_control_statement_is_still_a_copy(tmp_path):
    assert _step(_forge(tmp_path, _jcl("* only a comment\n"))).refused is None


def test_a_job_level_override_replaces_the_proc_deck(tmp_path):
    forge = _forge(tmp_path, _jcl(" GENERATE MAXFLDS=1\n", "//GEN.SYSIN DD *\n* nothing\n/*\n"))
    assert _step(forge).refused is None


def test_a_symbol_in_a_proc_deck_is_refused_by_name(tmp_path):
    st = _step(_forge(tmp_path, _jcl("* &NAME\n")))
    assert st.refused and "symbols" in st.refused
