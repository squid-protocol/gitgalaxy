"""#10822: `MOVE item TO typed-item(start:length)` keeps the receiver typed: the MOVE runs through a scratch item that
holds the receiver's text (`Cobol.moveTextInto`). A literal or figurative sender, a table receiver and an item moved into itself keep
the receiver as bytes, as before."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

PKG = "com.example"

STUB = "package com.example.service;\npublic class DemoService {\n    public void run() {}\n}\n"


def _translate(tmp_path: Path, statements: list[str], typed: bool = True) -> tuple[set[str], str]:
    """(the lifted items, the Java) of a program that runs `statements` and then displays both receivers."""
    body = "".join(f"           {s}\n" for s in statements)
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "DEMO.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-CA                PIC X(20) VALUE ALL '.'.\n"
        "       01 WS-GRP.\n"
        "          05 WS-A              PIC X(3) VALUE 'ABC'.\n"
        "          05 WS-N              PIC 9(3) VALUE 42.\n"
        "       01 WS-U                 PIC 9(3) VALUE 7.\n"
        "       01 WS-S                 PIC S9(3) VALUE -12.\n"
        "       01 WS-P                 PIC S9(5) COMP-3 VALUE 123.\n"
        "       01 WS-HOLD.\n"
        "          05 WS-HELD           PIC X(8) VALUE ALL '-'.\n"
        "       01 WS-I                 PIC 9(2) VALUE 5.\n"
        "       01 WS-T                 PIC X(4) VALUE 'TYPE'.\n"
        "       01 WS-TAB.\n          05 WS-ROW            PIC X(8) OCCURS 2.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        f"           DISPLAY WS-GRP\n{body}"
        "           DISPLAY WS-CA WS-HELD WS-I WS-T\n"
        "           GOBACK.\n",
        encoding="utf-8",
    )
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, PKG, {}, tmp_path / "proj", style="structured",
                      typed=typed, groups=typed)  # fmt: skip
    assert not res.stats.get("holes"), res.stats["holes"]
    return set(res.stats.get("lift_reasons", {})), res.java


@pytest.mark.parametrize(
    "move",
    [
        "MOVE WS-GRP TO WS-CA(3:11)",
        "MOVE WS-U TO WS-CA(3:5)",
        "MOVE WS-S TO WS-CA(3:5)",
        "MOVE WS-P TO WS-CA(3:7)",
        "MOVE WS-GRP(2:3) TO WS-CA(3:5)",
        "MOVE WS-GRP TO WS-CA(LENGTH OF WS-GRP + 1 : LENGTH OF WS-GRP)",
        "MOVE WS-GRP TO WS-CA(WS-I + 1 : WS-I)",
        "MOVE WS-GRP TO WS-CA(WS-I:)",
        "MOVE WS-GRP TO WS-HELD(2:4)",
        "MOVE WS-T TO WS-CA(3:5)",
        "MOVE WS-T(2:2) TO WS-CA(3:5)",
    ],
    ids=[
        "group",
        "number",
        "signed",
        "packed",
        "part",
        "lengths",
        "variables",
        "to-end",
        "held",
        "typed-text",
        "typed-part",
    ],
)
def test_a_refmod_receiver_stays_typed(tmp_path: Path, move: str) -> None:
    lifted, java = _translate(tmp_path, [move])
    target = "WS-HELD" if "WS-HELD" in move else "WS-CA"
    assert target in lifted
    assert "Cobol.moveTextInto(" in java


@pytest.mark.parametrize(
    ("move", "target"),
    [
        ("MOVE 'XY' TO WS-CA(3:5)", "WS-CA"),
        ("MOVE SPACES TO WS-CA(3:5)", "WS-CA"),
        ("MOVE WS-GRP TO WS-ROW(2)(1:3)", "WS-ROW"),
        ("MOVE WS-CA(1:4) TO WS-CA(3:4)", "WS-CA"),
    ],
    ids=["literal", "figurative", "subscripted", "overlapping"],
)
def test_other_shapes_translate_as_before(tmp_path: Path, move: str, target: str) -> None:
    lifted, java = _translate(tmp_path, [move])
    assert target not in lifted
    assert "Cobol.moveTextInto(" not in java


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def _output(tmp_path: Path, statements: list[str], typed: bool) -> str:
    """Compile the port and return what it displays."""
    _, java = _translate(tmp_path, statements, typed)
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
def test_the_typed_port_holds_the_bytes_the_byte_port_holds(tmp_path: Path) -> None:
    statements = [
        "MOVE WS-GRP TO WS-CA(3:11)",
        "DISPLAY WS-CA",
        "MOVE WS-S TO WS-CA(WS-I + 10 : WS-I)",
        "DISPLAY WS-CA",
        "MOVE WS-P TO WS-CA(WS-I:)",
        "DISPLAY WS-CA",
        "MOVE WS-GRP TO WS-HELD(2:4)",
        "MOVE WS-T TO WS-CA(14:6)",
        "MOVE WS-T(2:2) TO WS-CA(1:2)",
        "DISPLAY WS-CA",
    ]
    typed = _output(tmp_path / "typed", statements, True)
    assert typed == _output(tmp_path / "bytes", statements, False)
    assert "..ABC042" in typed
