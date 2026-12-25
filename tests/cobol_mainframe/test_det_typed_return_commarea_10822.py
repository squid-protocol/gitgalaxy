"""#10822: RETURN and XCTL only read their COMMAREA, so a typed item stays typed: its bytes are packed into its record's
own storage (`Gen.operand`) and passed from there. A LINK writes the area, which stays as it was."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

PKG = "com.example"

STUB = (
    "package com.example.service;\nimport com.example.cics.CicsTask;\n"
    "public class DemoService {\n    public void runTask(CicsTask task) {}\n}\n"
)


def _dto(cls: str, record: str, picture: str, jtype: str, size: int, usage: str = "") -> str:
    prop = cls[0].lower() + cls[1:]
    return (
        f"package {PKG}.dto.contract;\n\n// COBOL record {record} (WORKING-STORAGE), {size} bytes\n"
        f"public class {cls} {{\n\n    // {record}: PIC {picture}{usage}, offset 0, {size} bytes\n"
        f"    private {jtype} {prop};\n\n"
        f"    public {jtype} get{cls}() {{\n        return {prop};\n    }}\n\n"
        f"    public void set{cls}({jtype} v) {{\n        this.{prop} = v;\n    }}\n}}\n"
    )


def _translate(tmp_path: Path, command: str, typed: bool = True) -> tuple[set[str], str]:
    """(the lifted items, the Java) of a program that ends in `command` over a text and a packed COMMAREA."""
    dto = tmp_path / "proj/src/main/java/com/example/dto/contract"
    dto.mkdir(parents=True)
    (dto / "WsCa.java").write_text(_dto("WsCa", "WS-CA", "X(4)", "String", 4), encoding="utf-8")
    (dto / "WsNum.java").write_text(
        _dto("WsNum", "WS-NUM", "S9(7)", "Integer", 4, " COMP-3"), encoding="utf-8"
    )
    (tmp_path / "DEMO.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-CA                PIC X(4) VALUE 'NEXT'.\n"
        "       01 WS-NUM               PIC S9(7) COMP-3 VALUE 7.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           MOVE 'AB' TO WS-CA\n           ADD 5 TO WS-NUM\n           DISPLAY WS-CA WS-NUM\n"
        f"           EXEC CICS {command}\n           END-EXEC.\n",
        encoding="utf-8",
    )
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, PKG, {}, tmp_path / "proj", style="structured",
                      typed=typed, groups=typed)  # fmt: skip
    assert not res.stats.get("holes"), res.stats["holes"]
    return set(res.stats.get("lift_reasons", {})), res.java


@pytest.mark.parametrize(
    "command",
    [
        "RETURN TRANSID('DEMO') COMMAREA({a})",
        "RETURN TRANSID('DEMO') COMMAREA({a}) LENGTH(4)",
        "RETURN TRANSID('DEMO') COMMAREA({a}) LENGTH(2)",
        "XCTL PROGRAM('NEXT') COMMAREA({a})",
    ],
    ids=["return", "length", "shorter", "xctl"],
)
@pytest.mark.parametrize("area", ["WS-CA", "WS-NUM"])
def test_a_commarea_that_is_only_passed_on_stays_typed(tmp_path: Path, command: str, area: str) -> None:
    lifted, java = _translate(tmp_path, command.format(a=area))
    assert {"WS-CA", "WS-NUM"} <= lifted
    assert f"pack_{'wsCa' if area == 'WS-CA' else 'wsNum'}()" in java


def test_a_link_still_reads_its_commarea_back(tmp_path: Path) -> None:
    """The LINKed program may write it, so the typed item is unpacked after the command."""
    _, java = _translate(tmp_path, "LINK PROGRAM('NEXT') COMMAREA(WS-CA)")
    assert "unpack_wsCa();" in java


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def _passed(tmp_path: Path, area: str, typed: bool) -> str:
    """Run one task of the port and print the bytes its RETURN passes to the next one."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge import CICS_SPEC_JAVA, CICS_TASK_JAVA

    _, java = _translate(tmp_path, f"RETURN TRANSID('DEMO') COMMAREA({area})", typed)
    proj = tmp_path / "proj/src/main/java/com/example"
    files = {
        "cics/CicsTask.java": CICS_TASK_JAVA.replace("__PACKAGE__", PKG).replace("__ZONE__", "UTC"),
        "cics/CicsSpec.java": CICS_SPEC_JAVA.replace("__PACKAGE__", PKG),
        "entity/vsam/CobolRecords.java": f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{\n"
        "    public static java.nio.charset.Charset charset() {\n"
        "        return java.nio.charset.StandardCharsets.ISO_8859_1;\n    }\n}\n",
        **{f"dto/contract/{p.name}": p.read_text(encoding="utf-8") for p in (proj / "dto/contract").glob("*.java")},
        "service/DemoService.java": java.replace("import org.springframework.stereotype.Service;\n", "").replace(
            "@Service\n", ""
        ),
        "Main.java": f"package {PKG};\npublic class Main {{\n    public static void main(String[] a) {{\n"
        f'        var task = new {PKG}.cics.CicsTask("DEMO", "ENTER", null, java.util.Map.of())\n'
        "                .withClock(java.time.LocalDateTime.of(2026, 1, 1, 0, 0));\n"
        f"        new {PKG}.service.DemoService().runTask(task);\n"
        "        System.out.println(java.util.HexFormat.of().formatHex(task.returnedBytes()));\n    }\n}\n",
        **{k: v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/sql/")},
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
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{PKG}.Main"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout.split()[-1]  # fmt: skip


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize(("area", "expected"), [("WS-CA", "41422020"), ("WS-NUM", "0000012c")])
def test_the_typed_port_passes_the_bytes_the_byte_port_passes(tmp_path: Path, area: str, expected: str) -> None:
    assert _passed(tmp_path / "typed", area, True) == _passed(tmp_path / "bytes", area, False) == expected
