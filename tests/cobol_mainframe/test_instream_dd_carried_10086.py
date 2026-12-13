"""#10086: an in-stream DD of an estate program's step is carried into the forged job.

JCL Reference (DD *, DD DATA): the data following the statement is a sequential data set the step reads; a
concatenation's in-stream members are read in the order coded. `job_sysin` holds the deck bodies of the control DDs
(SYSIN and friends), `job_dds` the dataset DDs; the forge binds each deck as `Dd.instream` (a file of the job's own),
refuses by name a deck that shares its DD name with a procedure's dataset DD, and still refuses a member the facts
carry no deck for (`PATH=`)."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402


def _dds(tmp_path, jcl: str, program: str = "POSTIT") -> str:
    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "J.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    sections = {
        "job_steps": {"facts": ir.job_steps()},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    forge = BatchForge(skeletons, {"sections": sections, "control_members": {}}, "com.gitgalaxy", load_target(None))
    (job,) = forge.jobs
    return BatchForge._dds(job.steps[-1])


def test_a_plain_in_stream_sysin_is_a_dd_with_its_records(tmp_path):
    got = _dds(tmp_path, "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD *\nONE\n  TWO\n/*\n")
    assert got == 'Dd.instream("SYSIN", "ONE\\n  TWO")'


def test_an_empty_deck_is_an_empty_data_set(tmp_path):
    got = _dds(tmp_path, "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD *\n/*\n")
    assert got == 'Dd.instream("SYSIN", "")'


def test_in_stream_members_of_a_concatenation_are_both_carried_in_order(tmp_path):
    got = _dds(tmp_path, "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD *\nA\n/*\n//  DD *\nB\n/*\n")
    assert got == 'Dd.instream("SYSIN", "A"), Dd.instream("SYSIN", "B")'


def test_an_in_stream_member_between_datasets_keeps_its_place(tmp_path):
    jcl = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD DSN=A.FIRST,DISP=SHR\n//  DD *\nMID\n/*\n//  DD DSN=A.LAST,DISP=SHR\n"
    got = _dds(tmp_path, jcl)
    order = [got.index(x) for x in ('"A.FIRST"', 'Dd.instream("SYSIN", "MID")', '"A.LAST"')]
    assert order == sorted(order) and "unbindable" not in got


def test_a_member_the_facts_carry_no_deck_for_is_still_refused_by_name(tmp_path):
    jcl = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD DSN=A.FIRST,DISP=SHR\n//  DD PATH='/tmp/x'\n"
    got = _dds(tmp_path, jcl)
    assert 'Dd.unbindable("SYSIN", "a DD that names no dataset' in got and "instream" not in got


def test_a_utility_step_is_handed_no_in_stream_dd(tmp_path):
    got = _dds(tmp_path, "//J JOB 1\n//S1 EXEC PGM=SORT\n//SYSIN DD *\n SORT FIELDS=COPY\n/*\n", "SORT")
    assert "Dd.instream" not in got


def test_an_in_stream_dd_over_a_procedures_dataset_dd_is_refused_by_name(tmp_path):
    jcl = (
        "//J JOB 1\n//P PROC\n//RUN EXEC PGM=POSTIT\n//SYSIN DD DSN=A.IN,DISP=SHR\n//  PEND\n"
        "//S1 EXEC PROC=P\n//RUN.SYSIN DD *\nHELLO\n/*\n"
    )
    got = _dds(tmp_path, jcl)
    assert 'Dd.unbindable("SYSIN", "an in-stream DD over a procedure\'s dataset DD' in got
    assert "A.IN" not in got


def test_a_call_override_in_stream_data_dd_is_carried(tmp_path):
    jcl = (
        "//J JOB 1\n//P PROC\n//RUN EXEC PGM=POSTIT\n//OUT DD SYSOUT=*\n//  PEND\n"
        "//S1 EXEC PROC=P\n//RUN.INFILE DD *\nHELLO\n/*\n"
    )
    got = _dds(tmp_path, jcl)
    assert 'Dd.instream("INFILE", "HELLO\\n")' in got and "unbindable" not in got


def test_a_call_override_in_stream_data_dd_of_a_utility_step_is_not_handed_over(tmp_path):
    jcl = "//J JOB 1\n//P PROC\n//RUN EXEC PGM=SORT\n//  PEND\n//S1 EXEC PROC=P\n//RUN.SORTIN DD *\nB\nA\n/*\n"
    assert "Dd.instream" not in _dds(tmp_path, jcl, "SORT")
