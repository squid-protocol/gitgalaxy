"""Tests for structured SECTION translation and idiomatic Java companion artifacts (Port + Codec)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det import stmt as S

STUB = """package com.example.service;

public class AccountService {
    public int handleCall() {
        return 0;
    }
}
"""

SECTION_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. SECDEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-COUNT             PIC S9(4) COMP VALUE 0.
       01 WS-MSG               PIC X(8) VALUE "INIT    ".
       PROCEDURE DIVISION.
       MAIN-SEC SECTION.
           PERFORM WORK-SEC
           IF WS-COUNT > 0
               GO TO EXIT-PARA
           END-IF
           GOBACK.
       WORK-SEC SECTION.
       WORK-STEP-1.
           ADD 1 TO WS-COUNT
           MOVE "DONE    " TO WS-MSG.
       EXIT-PARA.
           GOBACK.
"""

EXIT_SECTION_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. EXITSEC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-X                 PIC 9(4) VALUE 0.
       PROCEDURE DIVISION.
       A-SEC SECTION.
           IF WS-X = 0
               EXIT SECTION
           END-IF
           ADD 1 TO WS-X.
           GOBACK.
"""


def test_structurable_accepts_clean_sections_and_rejects_exit_section(tmp_path: Path) -> None:
    """Clean SECTION programs are structurable; EXIT SECTION stays on the dispatcher."""
    src_ok = tmp_path / "SECDEMO.cbl"
    src_ok.write_text(SECTION_COBOL, encoding="utf-8")
    proc_ok = S.parse(P.program_lines(src_ok, []))
    assert P.structurable(proc_ok) is True

    src_exit = tmp_path / "EXITSEC.cbl"
    src_exit.write_text(EXIT_SECTION_COBOL, encoding="utf-8")
    proc_exit = S.parse(P.program_lines(src_exit, []))
    assert P.structurable(proc_exit) is False


def test_structured_section_emits_named_methods_without_dispatcher(tmp_path: Path) -> None:
    """Structured mode on a SECTION program emits named void methods and drops the int dispatcher."""
    src = tmp_path / "SECDEMO.cbl"
    src.write_text(SECTION_COBOL, encoding="utf-8")
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=True)

    assert "private void mainSec()" in res.java
    assert "private void workSec()" in res.java
    assert "private void workStep1()" in res.java
    assert "private int p0()" not in res.java
    assert "private void perform(int" not in res.java
    assert "private int run(int i)" not in res.java


def test_companions_emit_port_and_codec_and_compile(tmp_path: Path) -> None:
    """emit_companions=True generates compilable <Service>Port interface and <Service>Codec class."""
    src = tmp_path / "SECDEMO.cbl"
    src.write_text(SECTION_COBOL, encoding="utf-8")
    res = P.translate(
        src,
        [],
        STUB,
        "com.example",
        project=tmp_path,
        style="structured",
        typed=True,
        emit_companions=True,
    )

    assert res.stats["companions"] == ["AccountServicePort", "AccountServiceCodec"]
    assert "implements AccountServicePort" in res.java
    by_name = {ex.service: ex for ex in res.extra}
    assert "AccountServicePort" in by_name
    assert "AccountServiceCodec" in by_name
    assert "public interface AccountServicePort {" in by_name["AccountServicePort"].java
    assert "int handleCall();" in by_name["AccountServicePort"].java
    assert "public final class AccountServiceCodec {" in by_name["AccountServiceCodec"].java

    if shutil.which("javac") is None:
        pytest.skip("javac not installed")

    src_root = tmp_path / "src"
    svc_dir = src_root / "com/example/service"
    rt_dir = src_root / "com/example/cobolrt"
    standalone_dir = rt_dir / "standalone"
    vsam_dir = src_root / "com/example/entity/vsam"
    spring_dir = src_root / "org/springframework/stereotype"
    for d in (svc_dir, standalone_dir, vsam_dir, spring_dir):
        d.mkdir(parents=True, exist_ok=True)

    (svc_dir / f"{res.service}.java").write_text(res.java, encoding="utf-8")
    for ex in res.extra:
        (svc_dir / f"{ex.service}.java").write_text(ex.java, encoding="utf-8")
    for jf in P.RUNTIME.glob("*.java"):
        (rt_dir / jf.name).write_text(
            jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example"), encoding="utf-8"
        )
    for jf in (P.RUNTIME / "standalone").glob("*.java"):
        (standalone_dir / jf.name).write_text(
            jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example"), encoding="utf-8"
        )
    (vsam_dir / "CobolRecords.java").write_text(
        "package com.example.entity.vsam;\n"
        "import java.nio.charset.Charset;\n"
        "import java.nio.charset.StandardCharsets;\n"
        "public final class CobolRecords {\n"
        "    public static Charset charset() { return StandardCharsets.ISO_8859_1; }\n"
        "}\n",
        encoding="utf-8",
    )
    (spring_dir / "Service.java").write_text(
        "package org.springframework.stereotype;\npublic @interface Service {}\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "classes"
    out_dir.mkdir()
    java_files = [str(p) for p in src_root.rglob("*.java")]
    proc = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(out_dir), *java_files],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"javac failed:\n{proc.stderr}"


def test_port_follows_extends_and_carries_wildcard_imports() -> None:
    """A det service `extends DetProgram` (#10799): `implements` goes after it, not before; and a facade typed with a
    COMMAREA DTO that the service imports by wildcard (`dto.contract.*`) keeps that import in the Port, which 125 of
    160 burned-estate programs needed."""
    from gitgalaxy.tools.cobol_to_java.det import companions as C

    svc = (
        "package com.example.service;\n\n"
        "import com.example.cics.CicsTask;\n"
        "import com.example.dto.contract.*;\n"
        "import com.example.cobolrt.DetProgram;\n\n"
        "public class XService extends DetProgram {\n"
        "    public XDfhcommarea handleTransaction(String transid, XDfhcommarea request) {\n"
        "        return request;\n"
        "    }\n"
        "}\n"
    )
    port, updated = C.build_port_interface("XService", "com.example", svc)
    assert "public class XService extends DetProgram implements XServicePort {" in updated
    assert "import com.example.dto.contract.*;" in port.java
    assert "XDfhcommarea handleTransaction(String transid, XDfhcommarea request);" in port.java
    _, twice = C.build_port_interface("XService", "com.example", updated)  # idempotent
    assert twice == updated
    joined = svc.replace("extends DetProgram {", "extends DetProgram implements Runnable {")
    _, both = C.build_port_interface("XService", "com.example", joined)
    assert "extends DetProgram implements XServicePort, Runnable {" in both
