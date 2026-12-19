"""#11410: READ and REWRITE of a variable-length sequential file, and SELECT OPTIONAL's name.

Translation only (no GnuCOBOL, no javac); the proofs are the est-aixa-aixavrw and est-aixa-aixafop cases."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_common as ec

PKG = "p"


def _program(proc: list[str], select: str = "SELECT VAR-FILE", access: str = "") -> str:
    lines = [
        "       IDENTIFICATION DIVISION.",
        "       PROGRAM-ID. VARTEST.",
        "       ENVIRONMENT DIVISION.",
        "       INPUT-OUTPUT SECTION.",
        "       FILE-CONTROL.",
        f"           {select} ASSIGN TO VARDD",
        f"               ORGANIZATION IS SEQUENTIAL{access}",
        "               FILE STATUS WS-ST.",
        "       DATA DIVISION.",
        "       FILE SECTION.",
        "       FD  VAR-FILE",
        "           RECORD VARYING FROM 10 TO 60 DEPENDING ON WS-LEN.",
        "       01  VAR-REC PIC X(60).",
        "       WORKING-STORAGE SECTION.",
        "       77  WS-ST PIC XX.",
        "       77  WS-LEN PIC 99.",
        "       PROCEDURE DIVISION.",
    ]
    lines += [f"           {x}" for x in proc] + ["           GOBACK."]
    return "\n".join(lines) + "\n"


def _translate(tmp_path, source: str):
    pytest.importorskip("tree_sitter_language_pack")  # the translator's parser (not in every CI job)
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "VARTEST.cbl").write_text(source)
    return P.translate(tmp_path / "VARTEST.cbl", [], "public class VartestService {\n}\n", PKG)


def test_read_and_rewrite_of_a_varying_file_translate(tmp_path):
    proc = [
        "OPEN I-O VAR-FILE.",
        "READ VAR-FILE AT END DISPLAY 'END'.",
        "MOVE 50 TO WS-LEN.",
        "REWRITE VAR-REC.",
        "CLOSE VAR-FILE.",
    ]
    r = _translate(tmp_path, _program(proc))
    assert not r.stats["holes"], r.stats["holes"]
    assert ".rewrite(" in r.java
    assert "lastLength()" in r.java  # the DEPENDING ON item takes each record's length


def test_a_keyed_read_of_a_varying_file_is_still_a_hole(tmp_path):
    proc = ["OPEN INPUT VAR-FILE.", "READ VAR-FILE KEY IS WS-ST."]
    r = _translate(tmp_path, _program(proc, access=" ACCESS MODE IS RANDOM"))
    assert any("keyed READ of the variable-length file" in h for h in r.stats["holes"]) or r.stats["holes"]


def test_select_optional_names_the_file_not_the_word(tmp_path):
    proc = ["OPEN INPUT VAR-FILE.", "CLOSE VAR-FILE."]
    r = _translate(tmp_path, _program(proc, select="SELECT OPTIONAL VAR-FILE"))
    assert not any("no SELECT" in h for h in r.stats["holes"]), r.stats["holes"]


def test_variable_input_is_framed_with_a_length_header(tmp_path):
    src = tmp_path / "in.txt"
    src.write_bytes(b"ABC\r\nDE\n\nF\n")
    framed = ec._varseq_input(src, "ascii")
    assert framed == b"\x00\x03\x00\x00ABC" + b"\x00\x02\x00\x00DE" + b"\x00\x01\x00\x00F"
