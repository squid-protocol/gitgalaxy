"""#11321: the batch forge stubs the DSNTIAD shapes the model covers (IKJEFT01, `RUN PROGRAM(DSNTIAD)`, no PARMS, one
in-stream SYSIN of non-SELECT statements): the step ends RC 0 and the log says no SQL was run. Every other shape stays a
Db2 SQL utility step, refused by name. What the stub stands in for is ASSUMED (register Q12)."""

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import dsntiad
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/TIAD.jcl"
SQL = "  CREATE DATABASE <DB2DBID>\n     STOGROUP GENASG01;\n  GRANT ALL ON DATABASE <DB2DBID> TO PUBLIC;\n  COMMIT;\n"


def _forge(*, deck: str | None = SQL, parms: str | None = None, program: str = "DSNTIAD", sysin_dsn: str | None = None, ssid: str = "DB2A") -> BatchForge:  # fmt: skip
    tail = f" PARMS('{parms}')" if parms is not None else ""
    systsin = f" DSN SYSTEM({ssid})\n RUN PROGRAM({program}) PLAN(ZZPLAN) -\n   LIB('ZZ.RUN.LOAD'){tail}\n END\n"
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT01",
            "runner_programs": [{"program": program, "via": "RUN PROGRAM"}]}  # fmt: skip
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": "SYSTSIN", "kind": "INSTREAM"}, {**where, "dd": "SYSPRINT", "kind": "SYSOUT"}]
    decks = [{**where, "dd": "SYSTSIN", "body": systsin}]
    if deck is not None:
        rows.append({**where, "dd": "SYSIN", "kind": "INSTREAM", "dsn": sysin_dsn})
        decks.append({**where, "dd": "SYSIN", "body": deck})
    sections = {
        "job_steps": {
            "facts": [
                {
                    "file": FILE,
                    "job": "TIADJOB",
                    "steps": [{"step": "S1", "ordinal": 1, "line": 1, "program": "POSTIT"}, step],
                }
            ]
        },
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": decks},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    forge = BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))
    return forge


def _line(forge: BatchForge) -> str:
    (text,) = (t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in text.splitlines() if '("S2", "S2"' in ln and "steps." in ln)
    return line.strip()


def test_a_modelled_step_is_stubbed_with_rc_0():
    forge = _forge()
    line = _line(forge)
    assert 'steps.ended("S2", "S2"' in line and ", 0, " in line
    assert "DSNTIAD SQL not run (ASSUMED, Q12)" in line
    assert "0 utility steps to port" in forge.audit_line()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"parms": "RC0"},
        {"program": "DSNTEP4"},
        {"deck": None},
        {"deck": " SELECT * FROM ZZ.T;\n"},
        {"deck": " -- note\n DROP TABLE ZZ.T;\n"},
        {"deck": " DROP TABLE ZZ.T\n"},
        {"sysin_dsn": "ZZ.SQL.LIB"},
    ],
)
def test_every_other_shape_stays_a_hole(kwargs):
    forge = _forge(**kwargs)
    assert "Q12" not in _line(forge)
    assert "0 utility steps to port" not in forge.audit_line()


def test_the_model_reads_columns_1_to_72_and_splits_on_semicolons():
    assert dsntiad.check(None, "DROP TABLE A;DROP TABLE B;\n  COMMIT;") == ["DROP TABLE A", "DROP TABLE B", "COMMIT"]
    # column 73 on is not read: a terminator past it is lost
    with pytest.raises(Refused, match="closing semicolon"):
        dsntiad.check(None, "DROP TABLE A" + " " * 60 + ";")


@pytest.mark.parametrize(
    ("parms", "sysin", "why"),
    [
        ("PKGSET(X)", "COMMIT;", "PARMS"),
        (None, "", "no statement"),
        (None, "SELECT 1 FROM T;", "runs no query"),
        (None, "WITH X AS (SELECT 1) SELECT * FROM X;", "runs no query"),
        (None, "COMMIT; /* c */", "comment"),
        (None, "COMMIT; -- c", "comment"),
        (None, "INSERT INTO T VALUES ('a\nb');", "continues onto the next record"),
    ],
)
def test_the_model_refuses_by_name(parms, sysin, why):
    with pytest.raises(Refused, match=why):
        dsntiad.check(parms, sysin)


def test_a_long_blank_run_is_linear():
    dsntiad.check(None, "COMMIT;" + " " * 200000 + "\n")


@pytest.mark.parametrize(
    ("ssid", "stubbed"), [("<DB2SSID>", True), ("@DB2_SUBSYSTEM@", True), ("<DB2 SSID>", False), ("<>", False)]
)
def test_an_install_placeholder_subsystem_is_recorded_not_compared(ssid, stubbed):
    assert ("Q12" in _line(_forge(ssid=ssid))) is stubbed
