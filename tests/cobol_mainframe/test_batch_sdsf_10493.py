"""#10493: a `PGM=SDSF` step of a generated JCL job. It is modelled only while every command of its in-stream ISFIN asks
a CICS region to open, close, enable or disable a file (no data effect: RC 0, the commands logged, register J2); every
other command or shape is refused by name as an SDSF operator command step, never as a utility step to port."""

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/OPS.jcl"
DDS = [{"dd": "ISFOUT", "kind": "SYSOUT"}, {"dd": "CMDOUT", "kind": "SYSOUT"}, {"dd": "ISFIN", "kind": "INSTREAM"}]
CLOSE = " /F CICSAWSA,'CEMT SET FIL(CARDDAT ) CLO'\n"


def _forge(decks: list[str], dds: list[dict] = DDS, programs: tuple = ("POSTIT", "SDSF"), **sdsf) -> BatchForge:
    steps = [{"step": f"S{n}", "ordinal": n, "line": n, "program": p} for n, p in enumerate(programs, 1)]
    at = programs.index("SDSF") + 1
    steps[at - 1].update(sdsf)
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "OPSJOB", "steps": steps}]},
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
