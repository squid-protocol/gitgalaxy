"""#10822: a MOVE of a literal or figurative constant keeps its receiver typed: into `typed-item(start:length)`
(`Cobol.moveTextInto` / `moveFigurativeInto` / `moveAllInto`), a numeric literal into a typed String (its digits), and
a nonnumeric literal of digits, or ALL 'digit', into a typed unsigned integer (its low-order digits). Each is checked
against the port that keeps every item as bytes."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

PKG = "com.example"

STUB = "package com.example.service;\npublic class DemoService {\n    public void run() {}\n}\n"


def _translate(tmp_path: Path, statements: list[str], typed: bool = True):
    """The translation of a program that runs `statements` between DISPLAYs of its receivers."""
    body = "".join(f"           {s}\n" for s in statements)
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "DEMO.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-CA                PIC X(20) VALUE ALL '.'.\n"
        "       01 WS-I                 PIC 9(2) VALUE 5.\n"
        "       01 WS-U                 PIC 9(4) VALUE 7.\n"
        "       01 WS-P                 PIC 9(5) COMP-3 VALUE 123.\n"
        "       01 WS-S                 PIC S9(3) VALUE 1.\n"
        "       01 WS-D                 PIC 9(3)V99 VALUE 1.\n"
        "       01 WS-TAB.\n          05 WS-ROW            PIC X(8) OCCURS 2.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        f"{body}"
        "           DISPLAY WS-CA WS-I WS-U WS-P\n"
        "           GOBACK.\n",
        encoding="utf-8",
    )
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, PKG, {}, tmp_path / "proj", style="structured",
                      typed=typed, groups=typed)  # fmt: skip
    assert not res.stats.get("holes"), res.stats["holes"]
    return res


@pytest.mark.parametrize(
    ("move", "target", "emitted"),
    [
        ("MOVE 'XY' TO WS-CA(3:5)", "WS-CA", "Cobol.moveTextInto("),
        ("MOVE 'LONGER-THAN' TO WS-CA(3:4)", "WS-CA", "Cobol.moveTextInto("),
        ("MOVE X'4142' TO WS-CA(WS-I:3)", "WS-CA", "Cobol.moveTextInto("),
        ("MOVE 0012 TO WS-CA(3:6)", "WS-CA", "Cobol.moveTextInto("),
        ("MOVE SPACES TO WS-CA(3:5)", "WS-CA", "Cobol.moveFigurativeInto("),
        ("MOVE ZEROS TO WS-CA(WS-I + 1 : WS-I)", "WS-CA", "Cobol.moveFigurativeInto("),
        ("MOVE LOW-VALUES TO WS-CA(WS-I:)", "WS-CA", "Cobol.moveFigurativeInto("),
        ("MOVE HIGH-VALUES TO WS-CA(1:2)", "WS-CA", "Cobol.moveFigurativeInto("),
        ("MOVE QUOTES TO WS-CA(1:2)", "WS-CA", "Cobol.moveFigurativeInto("),
        ("MOVE ALL 'AB' TO WS-CA(3:5)", "WS-CA", "Cobol.moveAllInto("),
        ("MOVE 5 TO WS-CA", "WS-CA", None),
        ("MOVE 000123 TO WS-CA", "WS-CA", None),
        ("MOVE '05' TO WS-U", "WS-U", None),
        ("MOVE '9999999999' TO WS-U", "WS-U", None),
        ("MOVE '000000' TO WS-P", "WS-P", None),
        ("MOVE ALL '9' TO WS-U", "WS-U", None),
    ],
    ids=[
        "string",
        "long-string",
        "hex",
        "number",
        "spaces",
        "zeros-variables",
        "low-to-end",
        "high",
        "quotes",
        "all",
        "number-whole",
        "number-zeros",
        "digits",
        "digits-truncated",
        "digits-packed",
        "all-digit",
    ],
)
def test_the_receiver_stays_typed(tmp_path: Path, move: str, target: str, emitted: str | None) -> None:
    res = _translate(tmp_path, [move])
    assert target in res.stats.get("lift_reasons", {}), "the receiver must stay typed"
    if emitted:
        assert emitted in res.java


@pytest.mark.parametrize(
    ("move", "target"),
    [
        ("MOVE 'XY' TO WS-ROW(2)(1:3)", "WS-ROW"),
        ("MOVE '-1' TO WS-U", "WS-U"),
        ("MOVE '1A' TO WS-U", "WS-U"),
        ("MOVE SPACES TO WS-U", "WS-U"),
        ("MOVE ALL '12' TO WS-U", "WS-U"),
        ("MOVE HIGH-VALUES TO WS-U", "WS-U"),
        ("MOVE '12' TO WS-S", "WS-S"),
        ("MOVE '12' TO WS-D", "WS-D"),
    ],
    ids=["subscripted", "sign", "letter", "spaces", "all-two", "high", "signed", "scaled"],
)
def test_other_shapes_stay_bytes(tmp_path: Path, move: str, target: str) -> None:
    assert target not in _translate(tmp_path, [move]).stats.get("lift_reasons", {})


def test_a_noninteger_literal_into_text_is_still_refused(tmp_path: Path) -> None:
    """IBM, MOVE, Table 47: invalid. The typed receiver takes no other path."""
    with pytest.raises(AssertionError, match="noninteger literal"):
        _translate(tmp_path, ["MOVE 1.5 TO WS-CA"])


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def _output(tmp_path: Path, statements: list[str], typed: bool) -> str:
    """Compile the port and return what it displays."""
    java = _translate(tmp_path, statements, typed).java
    files = {
        "entity/vsam/CobolRecords.java": f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{\n"
        "    public static java.nio.charset.Charset charset() {\n"
        "        return java.nio.charset.StandardCharsets.ISO_8859_1;\n    }\n}\n",
        "service/DemoService.java": java.replace("import org.springframework.stereotype.Service;\n", "").replace(
            "@Service\n", ""
        ),
        "service/Main.java": f"package {PKG}.service;\npublic class Main {{\n    public static void main(String[] a) {{\n"
        f"        new DemoService().runProgram();\n    }}\n}}\n",
        **{
            k: v
            for k, v in P.runtime_files(PKG, batch=False).items()
            if not k.startswith(("cobolrt/sql/", "cobolrt/cics/", "cics/"))
        },
    }
    src = tmp_path / "java"
    for rel, text in files.items():
        (src / PKG.replace(".", "/") / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / PKG.replace(".", "/") / rel).write_text(text, encoding="utf-8")
    jdk = _jdk()
    classes = tmp_path / "classes"
    built = subprocess.run(  # noqa: S603
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), *map(str, src.rglob("*.java"))],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr
    return subprocess.run(  # noqa: S603
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{PKG}.service.Main"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_typed_port_holds_what_the_byte_port_holds(tmp_path: Path) -> None:
    moves = [
        "MOVE 'XY' TO WS-CA(3:5)",
        "MOVE 'LONGER-THAN' TO WS-CA(9:4)",
        "MOVE X'4142' TO WS-CA(WS-I:3)",
        "MOVE 0012 TO WS-CA(14:6)",
        "MOVE ZEROS TO WS-CA(WS-I + 1 : WS-I)",
        "MOVE ALL 'AB' TO WS-CA(3:5)",
        "MOVE QUOTES TO WS-CA(1:2)",
        "MOVE SPACES TO WS-CA(19:)",
        "MOVE 000123 TO WS-CA",
        "MOVE '9999999999' TO WS-U",
        "MOVE '05' TO WS-P",
        "MOVE ALL '9' TO WS-I",
    ]
    statements = []
    for move in moves:
        statements += [move, "DISPLAY WS-CA WS-I WS-U WS-P"]
    typed = _output(tmp_path / "typed", statements, True)
    assert typed == _output(tmp_path / "bytes", statements, False)
    assert "000123" in typed
