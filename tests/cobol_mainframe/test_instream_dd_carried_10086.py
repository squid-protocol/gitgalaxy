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


# -- #10086: a program run inside its step by a runner is handed the step's in-stream DDs ----------------------------
def _under(runner: str, dds: str, program: str = "POSTIT") -> str:
    """One step that runs `program` through `runner`, with `dds` as its in-stream DDs."""
    if runner == "DFSRRC00":
        return f"//J JOB 1\n//S1 EXEC PGM=DFSRRC00,PARM='BMP,{program},PSB1'\n{dds}"
    systsin = f"//SYSTSIN DD *\n DSN SYSTEM(DB2)\n RUN PROGRAM({program}) PLAN(P)\n END\n/*\n"
    return f"//J JOB 1\n//S1 EXEC PGM={runner}\n{systsin}{dds}"


RUNNER_PROGRAMS = ["IKJEFT01", "IKJEFT1A", "IKJEFT1B", "DFSRRC00"]


@pytest.mark.parametrize("runner", RUNNER_PROGRAMS)
@pytest.mark.parametrize(
    ("dds", "want"),
    [
        ("//SYSIN DD *\nONE\n/*\n", ['Dd.instream("SYSIN", "ONE")']),
        ("//INFILE DD *\nONE\n/*\n", ['Dd.instream("INFILE", "ONE\\n")']),
        ("//INFILE DD DATA\n//NOT JCL\n/*\n", ['Dd.instream("INFILE", "//NOT JCL\\n")']),
        ("//INFILE DD *\n/*\n", ['Dd.instream("INFILE", "")']),
        ("//INFILE DD *\nA\n/*\n//  DD *\nB\n/*\n", ['Dd.instream("INFILE", "A\\n"), Dd.instream("INFILE", "B\\n")']),
    ],
    ids=["sysin", "data-dd", "dd-data", "empty", "concatenation"],
)
def test_a_program_run_by_a_runner_is_handed_the_steps_in_stream_dds(tmp_path, runner, dds, want):
    got = _dds(tmp_path, _under(runner, dds))
    assert all(w in got for w in want), got
    assert "unbindable" not in got and '"SYSTSIN"' not in got


@pytest.mark.parametrize("runner", RUNNER_PROGRAMS)
def test_a_runner_whose_program_is_not_in_the_estate_is_handed_no_in_stream_dd(tmp_path, runner):
    got = _dds(tmp_path, _under(runner, "//SYSIN DD *\nONE\n/*\n", program="DSNTEP2"))
    assert "Dd.instream" not in got


def test_an_unnamed_data_member_of_an_estate_programs_concatenation_is_carried(tmp_path):
    jcl = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//INFILE DD DSN=A.FIRST,DISP=SHR\n//  DD *\nMID\n/*\n"
    got = _dds(tmp_path, jcl)
    assert 'Dd.instream("INFILE", "MID\\n")' in got and "unbindable" not in got


# -- #10086: a utility step's in-stream data DD is a row; the forge never reads it as control statements --------------
def _forge(tmp_path, jcl: str):
    repo = tmp_path / "jobs"
    repo.mkdir()
    (repo / "J.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    sections = {
        "job_steps": {"facts": ir.job_steps()},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    return ir, BatchForge({}, {"sections": sections, "control_members": {}}, "com.gitgalaxy", load_target(None))


@pytest.mark.parametrize(("program", "dd"), [("SORT", "SORTIN"), ("IDCAMS", "INFILE")])
def test_a_utility_steps_in_stream_input_is_answered_and_still_refused_by_name(tmp_path, program, dd):
    control = " SORT FIELDS=COPY" if program == "SORT" else f" REPRO INFILE({dd}) OUTFILE(OUT)"
    out = "SORTOUT" if program == "SORT" else "OUT"
    jcl = f"//J JOB 1\n//S1 EXEC PGM={program}\n//{dd} DD *\nB\nA\n/*\n//{out} DD DSN=A.OUT,DISP=(NEW,CATLG)\n"
    jcl += f"//SYSIN DD *\n{control}\n/*\n"
    ir, forge = _forge(tmp_path, jcl)
    assert [(d["dd"], d["body"]) for d in ir.job_sysin() if d["dd"] == dd] == [(dd, "B\nA\n")]
    (job,) = forge.jobs
    assert dd in job.steps[0].refused


def test_in_stream_data_that_reads_like_a_define_adds_nothing_to_the_catalog_model(tmp_path):
    deck = " DEFINE GDG(NAME(A.BASE) LIMIT(5))\n DEFINE CLUSTER(NAME(A.KSDS) RECORDSIZE(80 80))\n"
    _, forge = _forge(tmp_path, f"//J JOB 1\n//S1 EXEC PGM=SORT\n//SORTIN DD *\n{deck}/*\n")
    assert forge.gdg_defines == [] and "A.BASE" not in forge.gdg_bases and "A.KSDS" not in forge.cluster_sizes


# -- #10086: a DD whose operands may change its cards is allocated, but its data is not carried ------------------------
@pytest.mark.parametrize("operand", ["SYMBOLS=JCLONLY", "LRECL=100", "DCB=LRECL=100"])
def test_a_programs_dd_whose_data_is_not_carried_is_listed_and_refused_by_name(tmp_path, operand):
    jcl = f"//J JOB 1\n//S1 EXEC PGM=POSTIT\n//INFILE DD *,{operand}\n&B\n/*\n//BARE DD *\n/*\n"
    got = _dds(tmp_path, jcl)
    assert 'Dd.unbindable("INFILE", "an in-stream DD whose operands may change its data' in got
    assert 'Dd.instream("INFILE"' not in got and 'Dd.instream("BARE", "")' in got
    (tmp_path / "ir").mkdir()
    ir, _ = _forge(tmp_path / "ir", jcl)
    assert {d["dd"]: d.get("not_kept") for d in ir.job_sysin()} == {"INFILE": True, "BARE": None}


def test_a_programs_dd_with_an_operand_that_cannot_change_a_card_is_bound(tmp_path):
    got = _dds(tmp_path, "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//INFILE DD *,DCB=(LRECL=80,BLKSIZE=800)\nB\n/*\n")
    assert got == 'Dd.instream("INFILE", "B\\n")'


def test_an_iebgener_copy_of_data_that_is_not_carried_is_still_refused(tmp_path):
    jcl = "//J JOB 1\n//S1 EXEC PGM=IEBGENER\n//SYSUT1 DD *,LRECL=100\nB\n/*\n//SYSUT2 DD DSN=A.OUT,DISP=(NEW,CATLG)\n"
    ir, forge = _forge(tmp_path, jcl + "//SYSIN DD DUMMY\n")
    assert [d["not_kept"] for d in ir.job_sysin() if d["dd"] == "SYSUT1"] == [True]
    (job,) = forge.jobs
    assert "its SYSUT1 is not a dataset" in job.steps[0].refused and not forge.card_datasets


# -- #10086: a control deck that asks JES to substitute symbols is not passed on as written ----------------------------
_CONTROL = ["SYSIN", "SYMNAMES", "SORTCNTL", "DFSPARM", "TOOLIN", "CTL1CNTL", "SYSTSIN", "STDPARM", "ISFIN"]


def _bodies(tmp_path, jcl: str) -> dict:
    ir, _ = _forge(tmp_path, jcl)
    return {d["dd"]: (d["body"], d.get("not_kept")) for d in ir.job_sysin()}


@pytest.mark.parametrize(
    "statement",
    [
        "*,SYMBOLS=JCLONLY",
        "DATA,SYMBOLS=EXECSYS",
        "*,SYMBOLS=(JCLONLY,LOG)",
        "*,DLM=ZZ,SYMBOLS=CNVTSYS",
        "*,\n//             SYMBOLS=JCLONLY",
    ],
    ids=["star", "data", "logging-dd", "dlm", "continued"],
)
def test_a_control_deck_that_asks_for_substitution_keeps_no_records(tmp_path, statement):
    jcl = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n"
    jcl += "".join(f"//{dd} DD {statement}\n ID=&VAL\n{'ZZ' if 'DLM' in statement else '/*'}\n" for dd in _CONTROL)
    assert _bodies(tmp_path, jcl) == dict.fromkeys(_CONTROL, ("", True))


@pytest.mark.parametrize(
    ("statement", "card"),
    [("*,SYMBOLS=JCLONLY", " ID=VAL"), ("*", " ID=&VAL"), ("*,DLM=ZZ", " ID=&&VAL")],
    ids=["no-ampersand", "no-symbols", "dlm-no-symbols"],
)
def test_a_control_deck_with_nothing_to_substitute_is_kept(tmp_path, statement, card):
    end = "ZZ" if "DLM" in statement else "/*"
    got = _bodies(tmp_path, f"//J JOB 1\n//S1 EXEC PGM=POSTIT\n//SYSIN DD {statement}\n{card}\n{end}\n")
    assert got == {"SYSIN": (card, None)}


@pytest.mark.parametrize(
    "program",
    [
        "SORT",
        "ICETOOL",
        "IDCAMS",
        "IEBGENER",
        "IEBUPDTE",
        "IEBPTPCH",
        "IEBCOMPR",
        "SDSF",
        "DSNTIAUL",
        "DSNTEP2",
        "DSNTIAD",
        "POSTIT",
    ],
)
def test_a_step_whose_control_deck_is_not_substituted_is_refused(tmp_path, program):
    dd = {"ICETOOL": "TOOLIN", "SDSF": "ISFIN"}.get(program, "SYSIN")
    runner = program.startswith("DSNT")
    jcl = f"//J JOB 1\n//S1 EXEC PGM={'IKJEFT01' if runner else program}\n"
    if runner:
        jcl += f"//SYSTSIN DD *\n DSN SYSTEM(DB2)\n RUN PROGRAM({program}) PLAN(P)\n END\n/*\n"
    jcl += f"//{dd} DD *,SYMBOLS=JCLONLY\n X &VAL\n/*\n"
    _, forge = _forge(tmp_path, jcl)
    assert not any("&VAL" in body for bodies in forge.sysin.values() for body in bodies)
    (job,) = forge.jobs
    (step,) = job.steps
    assert step.refused or step.call_refused


@pytest.mark.parametrize("runner", [None, *RUNNER_PROGRAMS])
def test_an_estate_program_is_never_handed_an_unsubstituted_deck(tmp_path, runner):
    dds = "//SYSIN DD *,SYMBOLS=JCLONLY\n&VAL\n/*\n"
    jcl = _under(runner, dds) if runner else f"//J JOB 1\n//S1 EXEC PGM=POSTIT\n{dds}"
    got = _dds(tmp_path, jcl)
    assert 'Dd.unbindable("SYSIN"' in got and "&VAL" not in got


@pytest.mark.parametrize("override", ["RUN.SYSIN", "SYSIN"])
def test_an_override_that_asks_for_substitution_does_not_fall_back_to_the_procedures_deck(tmp_path, override):
    jcl = (
        "//J JOB 1\n//P PROC\n//RUN EXEC PGM=SORT\n//SYSIN DD *\n SORT FIELDS=COPY\n/*\n//  PEND\n"
        f"//S1 EXEC PROC=P\n//{override} DD *,SYMBOLS=JCLONLY\n SORT FIELDS=(&F,8,CH,A)\n/*\n"
    )
    _, forge = _forge(tmp_path, jcl)
    (job,) = forge.jobs
    assert job.steps[0].refused
