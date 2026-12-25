"""#11410: a variable-length KSDS (ORGANIZATION INDEXED, RECORD VARYING ... DEPENDING ON).

Translation only (no GnuCOBOL, no javac); the proofs are the est-aixa-aixavkw and est-aixa-aixavar cases."""

from __future__ import annotations

import pytest


def _program(proc: list[str], access: str = "SEQUENTIAL") -> str:
    lines = [
        "       IDENTIFICATION DIVISION.",
        "       PROGRAM-ID. VARTEST.",
        "       ENVIRONMENT DIVISION.",
        "       INPUT-OUTPUT SECTION.",
        "       FILE-CONTROL.",
        "           SELECT VAR-FILE ASSIGN TO VARDD",
        "               ORGANIZATION IS INDEXED",
        f"               ACCESS MODE IS {access}",
        "               RECORD KEY IS VAR-ID",
        "               FILE STATUS WS-ST.",
        "       DATA DIVISION.",
        "       FILE SECTION.",
        "       FD  VAR-FILE",
        "           RECORD VARYING FROM 30 TO 50 DEPENDING ON WS-LEN.",
        "       01  VAR-REC.",
        "           05  VAR-ID PIC X(8).",
        "           05  VAR-TEXT PIC X(42).",
        "       WORKING-STORAGE SECTION.",
        "       77  WS-ST PIC XX.",
        "       77  WS-LEN PIC 99.",
        "       PROCEDURE DIVISION.",
    ]
    lines += [f"           {x}" for x in proc] + ["           GOBACK."]
    return "\n".join(lines) + "\n"


# the generated service stub names the repository of each SELECT (stub_files reads this javadoc)
_STUB = (
    "public class VartestService {\n"
    "    /** PROD.VAR as BATCH SELECT VAR-FILE at line 6 */\n"
    "    void run() { varRecRepository.findAll(); }\n"
    "}\n"
)


def _translate(tmp_path, source: str):
    pytest.importorskip("tree_sitter_language_pack")  # the translator's parser (not in every CI job)
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "VARTEST.cbl").write_text(source)
    return P.translate(tmp_path / "VARTEST.cbl", [], _STUB, "p")


def test_a_varying_ksds_translates_with_its_bounds(tmp_path):
    proc = [
        "OPEN I-O VAR-FILE.",
        "READ VAR-FILE NEXT RECORD AT END DISPLAY 'END'.",
        "MOVE 40 TO WS-LEN.",
        "REWRITE VAR-REC.",
        "CLOSE VAR-FILE.",
    ]
    r = _translate(tmp_path, _program(proc))
    assert not r.stats["holes"], r.stats["holes"]
    assert ".withVarying(30, 50, true)" in r.java  # the bounds and the sequential access mode
    assert ".rewrite(" in r.java
    assert "lastLength()" in r.java  # the DEPENDING ON item takes each record's length


def test_a_write_of_a_varying_ksds_passes_its_length(tmp_path):
    proc = ["OPEN OUTPUT VAR-FILE.", "MOVE 60 TO WS-LEN.", "WRITE VAR-REC.", "CLOSE VAR-FILE."]
    r = _translate(tmp_path, _program(proc))
    assert not r.stats["holes"], r.stats["holes"]
    assert ".write(" in r.java


def test_a_keyed_read_of_a_varying_ksds_is_still_a_hole(tmp_path):
    proc = ["OPEN INPUT VAR-FILE.", "MOVE 'A' TO VAR-ID.", "READ VAR-FILE KEY IS VAR-ID."]
    r = _translate(tmp_path, _program(proc, access="RANDOM"))
    assert r.stats["holes"]
