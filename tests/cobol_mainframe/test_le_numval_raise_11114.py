"""#11114 [c:1fce8281]: LE raises a condition of its own for an invalid FUNCTION NUMVAL / NUMVAL-C argument, and a
handler registered with CEEHDLR gets it (DBB epscsmrd: EPSCSMRI registers EPSCSMRA, which resumes at a SERVICE LABEL).

GnuCOBOL raises no such condition, so there is no oracle row: ASSUMED from IBM's text (register L8), never proven.
The rows translate a program, compile the Java and run it; the refusal rows only translate."""

import os
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_le_resume_cursor_11114 import (  # noqa: E402 -- the sibling's translate-and-run harness
    _DATA,
    _holes,
    _jdk,
    _point,
    _register,
    _run_port,
    _source,
    _translate,
)

_STYLES = ["dispatch", "structured"]
_NUM = [*_DATA, "01 TXT PIC X(12).", "01 L PIC 9(4) BINARY VALUE 3.", "01 V PIC S9(7)V99.", "01 K PIC 99 VALUE 0."]
_runs = pytest.mark.skipif(_jdk() is None, reason="needs a JDK (JDK_17 / JAVA_HOME)")


def _handler(name: str, result: int, move_cursor: bool) -> list[str]:
    """Shows the condition it was given, as EPSCSMRA reads it: the message number and `FACILITY = 'IGZ'`."""
    data = ["WORKING-STORAGE SECTION.", "01 MFC PIC X(12).", "LINKAGE SECTION.", "01 A.",
            "05 SEV PIC S9(4) BINARY.", "05 MNO PIC S9(4) BINARY.", "05 FLG PIC X.", "05 FAC PIC XXX.",
            "05 ISI PIC X(4).", "01 B PIC X(4).", "01 C PIC S9(9) BINARY.", "01 D PIC X(12)."]  # fmt: skip
    body = [f"DISPLAY '{name}'", "IF FAC = 'IGZ' AND MNO = 151 AND SEV = 3", "DISPLAY 'IGZ0151S'", "END-IF"]
    if move_cursor:
        body += ["CALL 'CEEMRCE' USING B MFC"]
    return _source(name, data, [*body, f"MOVE {result} TO C", "GOBACK."], " USING A B C D")


_RESUMES = _handler("HAND", 10, True)


def _each(function: str, values: list[str]) -> list[str]:
    """One recovery point; every arrival at it takes the next value, so each raise moves on to the next one."""
    body = ["MAIN-PARA.", "CALL 'CEE3SRP' USING TOK1 FC", "SERVICE LABEL", "ADD 1 TO K",
            f"IF K > {len(values)} STOP RUN END-IF", "DISPLAY 'K=' K", "IF K = 1", *_register(), "END-IF",
            "EVALUATE K"]  # fmt: skip
    for n, value in enumerate(values, 1):
        body += [f"WHEN {n} MOVE {value} TO TXT"]
    return [*body, "END-EVALUATE", f"COMPUTE V = FUNCTION {function}(TXT)", "DISPLAY 'NO-RAISE'", "STOP RUN."]


_INVALID = {
    "NUMVAL-C": ["'abc'", "'+1-'", "'1 2'", "SPACES", "'+'", "'1.2.3'", "'-1CR'"],
    "NUMVAL": ["'abc'", "'$5'", "'1,000'", "SPACES", "'--1'"],
}


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
@pytest.mark.parametrize("style", _STYLES)
@pytest.mark.parametrize("function", list(_INVALID))
def test_every_invalid_argument_raises_and_the_handler_resumes(function, style):
    values = _INVALID[function]
    run = _run_port([_source("HNDL", _NUM, _each(function, values)), _RESUMES], style)
    assert run.returncode == 0, run.stderr
    want = [row for n in range(1, len(values) + 1) for row in (f"K={n:02d}", "HAND", "IGZ0151S")]
    assert run.stdout.split() == want


_VALID = {
    "NUMVAL-C": ["' +12.50 '", "'-3'", "'12 CR'", "'12db'", "'$1,234.50'", "'7.'", "'.5'"],
    "NUMVAL": ["' +12.50 '", "'-3'", "'12 CR'", "'3-'", "'.5'"],
}


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
@pytest.mark.parametrize("function", list(_VALID))
def test_a_valid_argument_raises_nothing(function):
    body = ["MAIN-PARA.", *_register()]
    for value in _VALID[function]:
        body += [f"MOVE {value} TO TXT", f"COMPUTE V = FUNCTION {function}(TXT)", "DISPLAY 'OK'"]
    run = _run_port([_source("HNDL", _NUM, [*body, "STOP RUN."]), _RESUMES], "dispatch")
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["OK"] * len(_VALID[function])


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
@pytest.mark.parametrize("style", _STYLES)
def test_a_resume_from_a_performed_paragraph_inside_an_if_then_a_valid_call(style):
    """EPSCSMRI's shape: reference-modified argument, in a performed paragraph. The valid call after the resume takes
    no stale jump."""
    body = ["MAIN-PARA.", *_point(1), "IF N1 = 1", *_register(), "MOVE 'abc' TO TXT", "PERFORM RAISE-IT",
            "END-IF", "STOP RUN.", "RAISE-IT.", "IF L > 0", "COMPUTE V = FUNCTION NUMVAL-C(TXT (1:L))",
            "DISPLAY 'NOT-REACHED'", "END-IF."]  # fmt: skip
    run = _run_port([_source("HNDL", _NUM, body), _RESUMES], style)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["P1=1", "HAND", "IGZ0151S", "P1=2"]
    valid = ["MAIN-PARA.", *_point(1), *_register(), "MOVE '12' TO TXT", "MOVE FUNCTION NUMVAL(TXT) TO V",
             "DISPLAY 'END'", "STOP RUN."]  # fmt: skip
    run = _run_port([_source("HNDL", _NUM, valid), _RESUMES], style)
    assert run.stdout.split() == ["P1=1", "END"], run.stderr


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
def test_a_percolated_condition_reaches_the_earlier_handler():
    body = ["MAIN-PARA.", *_point(1), "IF N1 = 1", *_register(), "SET PERC TO ENTRY 'PASS'",
            "CALL 'CEEHDLR' USING PERC TOK2 FC", "MOVE 'abc' TO TXT", "COMPUTE V = FUNCTION NUMVAL(TXT)",
            "END-IF", "STOP RUN."]  # fmt: skip
    run = _run_port([_source("HNDL", _NUM, body), _RESUMES, _handler("PASS", 20, False)], "dispatch")
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["P1=1", "PASS", "IGZ0151S", "HAND", "IGZ0151S", "P1=2"]


_NOT_MODELLED = {
    "unhandled": (None, "an unhandled invalid argument"),
    "no_ceemrce": (_handler("HAND", 10, False), "with the invalid argument (no CEEMRCE)"),
    "all_percolate": (_handler("HAND", 20, False), "an unhandled invalid argument"),
}


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
@pytest.mark.parametrize("name", list(_NOT_MODELLED))
def test_what_the_runtime_does_not_model_is_refused_by_name(name):
    handler, why = _NOT_MODELLED[name]
    register = _register()
    if handler is None:  # registered, then unregistered: the unit is guarded and no handler is left
        handler, register = _RESUMES, [*register, "CALL 'CEEHDLU' USING ROUTINE FC"]
    body = ["MAIN-PARA.", *register, "MOVE 'abc' TO TXT", "COMPUTE V = FUNCTION NUMVAL(TXT)", "STOP RUN."]
    run = _run_port([_source("HNDL", _NUM, body), handler], "dispatch")
    assert run.returncode != 0 and "FUNCTION NUMVAL: " in run.stderr and why in run.stderr, run.stderr


_REFUSED = {
    "condition": (["IF FUNCTION NUMVAL(TXT) > 0", "CONTINUE", "END-IF"], "only a COMPUTE or MOVE is guarded"),
    "evaluate": (["EVALUATE FUNCTION NUMVAL-C(TXT)", "WHEN 0 CONTINUE", "END-EVALUATE"],
                 "only a COMPUTE or MOVE is guarded"),
    "add": (["ADD FUNCTION NUMVAL(TXT) TO V"], "only a COMPUTE or MOVE is guarded"),
    "literal": (["COMPUTE V = FUNCTION NUMVAL('1')"], "its argument is not one data item"),
    "nested": (["COMPUTE V = FUNCTION NUMVAL(FUNCTION TRIM(TXT))"], "its argument is not one data item"),
    "two_arguments": (["COMPUTE V = FUNCTION NUMVAL-C(TXT, '$')"], "its argument is not one data item"),
}  # fmt: skip


@pytest.mark.parametrize("name", list(_REFUSED))
def test_a_shape_the_guard_cannot_cover_is_refused_at_translation(name):
    stmts, why = _REFUSED[name]
    holes = _holes([_source("HNDL", _NUM, ["MAIN-PARA.", *_register(), *stmts, "STOP RUN."])])
    assert any(why in h for h in holes), holes


def test_a_unit_without_a_handler_is_unchanged():
    body = ["MAIN-PARA.", "IF FUNCTION NUMVAL(TXT) > 0", "CONTINUE", "END-IF", "COMPUTE V = FUNCTION NUMVAL(TXT)",
            "STOP RUN."]  # fmt: skip
    r, _ = _translate([_source("HNDL", _NUM, body)])
    assert r.stats["holes"] == [] and "Ceecond" not in r.java


@_runs
@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
def test_decimal_point_is_comma_moves_with_the_argument():
    body = ["MAIN-PARA.", *_register(), "MOVE '1.234,50' TO TXT", "COMPUTE V = FUNCTION NUMVAL-C(TXT)",
            "DISPLAY 'OK'", "STOP RUN."]  # fmt: skip
    source = _source("HNDL", _NUM, body)
    source[2:2] = ["ENVIRONMENT DIVISION.", "CONFIGURATION SECTION.", "SPECIAL-NAMES.", "    DECIMAL-POINT IS COMMA."]
    run = _run_port([source, _RESUMES], "dispatch")
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["OK"]


def test_the_lowering_guards_the_real_epscsmri_conversions():
    """DBB epscsmrd's EPSCSMRI: four NUMVAL-C statements, each with the jump to its one SERVICE LABEL after it. The unit
    stays refused for its national text (PIC N), so only the lowering is read."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.core.source_text import read_source
    from gitgalaxy.tools.cobol_to_java.det import bll as B
    from gitgalaxy.tools.cobol_to_java.det.source import expand, logical_lines

    root = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or HERE.parents[1] / ".mainframe_corpora")
    src = root / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    lines = expand(logical_lines(read_source(src).text.splitlines(), "x"), [])
    at = next(i for i, ln in enumerate(lines) if re.search(r"PROGRAM-ID\.\s+'?EPSCSMRI", ln.text.upper()))
    end = next(i for i in range(at, len(lines)) if re.search(r"END\s+PROGRAM\s+'?EPSCSMRI", lines[i].text.upper()))
    unit = lines[at - 1 : end + 1]
    plan = B.plan(unit, [], "x")
    out = "\n".join(t.strip() for i, ln in enumerate(unit) for t in plan.edits.get(i, [ln.text]))
    calls = re.findall(r"CALL 'GGCLENVC' USING ELE-CON \(1:ELE-CON-LEN\)\nCALL 'GGCLERES' USING GGC-LE-POINT\n", out)
    assert len(calls) == 4
