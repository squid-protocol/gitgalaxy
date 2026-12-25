"""#10493: a `PGM=SDSF` step of a generated JCL job. It is modelled only while every command of its in-stream ISFIN asks
a CICS region to open, close, enable or disable a file (no data effect: RC 0, the commands logged, register X79); every
other command or shape is refused by name as an SDSF operator command step, never as a utility step to port."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_worklist import classify
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import s1_wired  # noqa: E402

FILE = "jcl/OPS.jcl"
DDS = [{"dd": "ISFOUT", "kind": "SYSOUT"}, {"dd": "CMDOUT", "kind": "SYSOUT"}, {"dd": "ISFIN", "kind": "INSTREAM"}]
PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           STOP RUN.
"""
CLOSE = " /F CICSAWSA,'CEMT SET FIL(CARDDAT ) CLO'\n"


def _forge(
    decks: list[str], dds: list[dict] = DDS, programs: tuple = ("POSTIT", "SDSF"), beside: bool = False, **sdsf
) -> BatchForge:
    steps = [{"step": f"S{n}", "ordinal": n, "line": n, "program": p} for n, p in enumerate(programs, 1)]
    at = programs.index("SDSF") + 1
    steps[at - 1].update(sdsf)
    jobs = [{"file": FILE, "job": "OPSJOB", "steps": steps}]
    if beside:  # #10492: a utility job is generated only in an estate that has an application job
        run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}
        jobs.append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]})
    sections = {
        "job_steps": {"facts": jobs},
        "job_dds": {"facts": [{"file": FILE, "ordinal": at, "proc_step": None, **d} for d in dds]},
        "job_sysin": {
            "facts": [{"file": FILE, "ordinal": at, "proc_step": None, "dd": "ISFIN", "body": b} for b in decks]
        },
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _sdsf(forge: BatchForge):
    return next(st for st in forge.jobs[0].steps if st.program == "SDSF")


def _tasklet(forge: BatchForge) -> str:
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if any(f'steps.{m}("S2"' in ln for m in ("ended", "utility")))
    return line.strip()


@pytest.mark.parametrize(
    "deck",
    [
        CLOSE,
        " /F CICSAWSA,'CEMT SET FIL(CARDDAT ) OPE'\n",
        " /MODIFY CICSAWSA,'CEMT SET FILE(ACCTDAT) OPEN'\n",
        " /f cicsawsa,'cemt set fi(acctdat) closed'\n",
        "/F R1,'CEMT SET FIL(A) ENA'\n/F R1,'CEMT SET FIL(B) DISABLED'\n",
        f"\n{CLOSE}\n{CLOSE}",
    ],
)
def test_a_file_state_command_ends_rc_0_and_names_what_was_not_issued(deck):
    forge = _forge([deck])
    line = _tasklet(forge)
    assert 'steps.ended("S2"' in line and ", 0, " in line and "not issued" in line
    assert all(c.strip() in line for c in deck.split("\n") if c.strip())
    assert forge._step_todo(_sdsf(forge)) is None
    assert "0 utility steps to port" in forge.audit_line()


@pytest.mark.parametrize(
    "command",
    [
        "/S CICSAWSA",
        "/P CICSAWSA",
        "/F CICSAWSA,'CEMT SET TRAN(CC00) DIS'",
        "/MODIFY CICSAWSA,'CEMT SET PROG(CICSPGMN) NEWCOPY'",
        "/F CICSAWSA,'CEMT PERFORM SHUTDOWN'",
        "/F CICSAWSA,'CEMT SET FIL(CARDDAT) CLO FORCE'",
        "/F CICSAWSA,'CEMT SET FIL(*) CLO'",
        "/F CICSAWSA,'CEMT SET FIL(CARDDAT) C'",
        "/$DU",
        "DA",
        "ST",
        "PRINT ODSN 'APP.LOG' * SHR",
    ],
)
def test_any_other_command_is_refused_by_name(command):
    forge = _forge([f"{CLOSE} {command}\n"])
    todo = forge._step_todo(_sdsf(forge))
    assert command in todo and todo.endswith("an SDSF operator command step") and "utility" not in todo
    assert classify(todo).id == "batch-sdsf"
    assert 'steps.utility("S2"' in _tasklet(forge)
    assert _sdsf(forge).operator_commands == []


@pytest.mark.parametrize(
    ("decks", "dds", "extra", "named"),
    [
        ([], DDS[:2], {}, "0 in-stream ISFIN decks"),
        ([CLOSE, CLOSE], DDS, {}, "2 in-stream ISFIN decks"),
        (["\n"], DDS, {}, "an empty ISFIN"),
        ([], [*DDS[:2], {"dd": "ISFIN", "dsn": "APP.CMDS"}], {}, "APP.CMDS to ISFIN"),
        ([CLOSE], [{"dd": "ISFOUT", "dsn": "APP.LOG"}, DDS[2]], {}, "APP.LOG to ISFOUT"),
        ([CLOSE], DDS, {"parm": "++24,80"}, "PARM="),
    ],
)
def test_a_shape_the_model_does_not_read_is_refused_by_name(decks, dds, extra, named):
    forge = _forge(decks, dds, **extra)
    todo = forge._step_todo(_sdsf(forge))
    assert named in todo and todo.endswith("an SDSF operator command step")


def test_a_steplib_is_not_a_reason_to_refuse():
    forge = _forge([CLOSE], [*DDS, {"dd": "STEPLIB", "dsn": "ISF.SISFLOAD"}])
    assert forge._step_todo(_sdsf(forge)) is None


@pytest.mark.parametrize(
    ("programs", "kind"),
    [
        (("SDSF",), "utility"),
        (("SDSF", "IDCAMS"), "utility"),
        (("IGYCRCTL", "HEWL", "SDSF"), "build"),
        (("POSTIT", "SDSF"), "application"),
    ],
)
def test_the_job_kind(programs, kind):
    job = _forge([CLOSE], programs=programs).jobs[0]
    assert job.kind == kind
    assert kind != "build" or job.reason.startswith("builds / installs")


def test_only_an_sdsf_step_has_its_own_hole_kind():
    steps = _forge([CLOSE], programs=("SDSF", "IDCAMS")).jobs[0].steps
    assert [st.hole_kind for st in steps] == ["sdsf", ""]


def test_an_open_sdsf_step_is_its_own_hole_kind_not_utility(tmp_path):
    """#10493, scanned from JCL: a refused SDSF step counts under "sdsf", a modelled one leaves no hole (the scan must
    carry ISFIN for that), and a compile job that issues one stays a build."""
    deck = "//ISFIN DD *\n /S CICSAWSA\n/*\n"
    shut = "//ISFIN DD *\n /F CICSAWSA,'CEMT SET FIL(CARDDAT ) CLO'\n/*\n"
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/APP.jcl": "//APPJOB   JOB (A),'X'\n//RUN      EXEC PGM=HELLO\n",
        "jcl/SHUT.jcl": f"//SHUTJOB  JOB (A),'X'\n//CMD      EXEC PGM=SDSF\n{shut}",
        "jcl/OPS.jcl": f"//OPSJOB   JOB (A),'X'\n//CMD      EXEC PGM=SDSF\n{deck}",
        "jcl/CMP.jcl": f"//CMPJOB   JOB (A),'X'\n//COB      EXEC PGM=IGYCRCTL\n//CMD      EXEC PGM=SDSF\n{deck}",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    result = s1_wired.measure_ir(
        "synthetic", tmp_path, load_galaxy_ir(scan_to_db(tmp_path, tmp_path.parent / "sdsf_scan"))
    )
    assert {j.job: (j.kind, j.no_hole, j.hole_kind) for j in result.jobs} == {
        "OPSJOB": ("utility", False, "sdsf"),
        "CMPJOB": ("build", False, ""),
        "SHUTJOB": ("utility", True, ""),
        "APPJOB": ("application", True, ""),
    }
    assert result.counts()["holes_by_kind"] == {"build": 1, "sdsf": 1}


@pytest.mark.parametrize(("deck", "method"), [(CLOSE, "ended"), (" /S CICSAWSA\n", "utility")])
def test_an_sdsf_only_job_is_generated(deck, method):
    """#10493: SDSF is a modelled utility, so its job is generated; a refused deck is a named utility step in it."""
    forge = _forge([deck], programs=("SDSF",), beside=True)
    assert (forge.jobs[0].kind, forge.jobs[0].forged) == ("utility", True)
    assert f'steps.{method}("S1"' in forge.sources()[("base_pkg", "batch")][forge.jobs[0].cls]
    assert _forge([deck], programs=("SDSF",)).jobs[0].forged  # no application job, but a program to port (#11321)


def test_a_step_refused_after_its_deck_was_read_does_not_end_rc_0():
    """A later refusal (a symbolic in-stream deck inside the PROC) leaves the commands read but the step not run."""
    forge = _forge([CLOSE])
    _sdsf(forge).refused = "has an in-stream deck inside its PROC that holds symbols (not substituted here)"
    assert _sdsf(forge).operator_commands
    assert 'steps.utility("S2"' in _tasklet(forge)
