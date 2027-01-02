"""Tests for the 4 idiomatic Java passes (det/idiomatic.py + empty-section pruning)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class BillingService {
    public int handleCall() {
        return 0;
    }
}
"""

IDIOMATIC_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. BILL01.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-TEMP               PIC S9(4) COMP VALUE 0.
       01 WS-LABEL              PIC X(8) VALUE "INIT    ".
       01 WS-OUT                PIC X(8) VALUE SPACES.
       01 WS-RATE               PIC S9(5)V99 COMP-3 VALUE 10.25.
       01 WS-BONUS              PIC S9(5)V99 COMP-3 VALUE 5.50.
       01 WS-ACCOUNT-REC.
          05 WS-ACCT-ID         PIC X(10) VALUE "ACCT000001".
          05 WS-ACCT-BAL        PIC S9(7)V99 COMP-3 VALUE 250.00.
          05 WS-ACCT-SEQ        PIC S9(4) COMP VALUE 1.
       PROCEDURE DIVISION.
       MAIN-SEC SECTION.
       MAIN-START.
           MOVE "READY   " TO WS-LABEL
           PERFORM CALC-SEC
           PERFORM FORMAT-LEAF
           GOBACK.
       MAIN-EXIT.
           EXIT.
       CALC-SEC SECTION.
       CALC-BODY.
           MOVE 42 TO WS-TEMP
           ADD 1 TO WS-TEMP
           COMPUTE WS-RATE = WS-RATE + 5.50.
       CALC-EXIT.
           EXIT.
       FORMAT-LEAF SECTION.
       FORMAT-BODY.
           MOVE WS-LABEL TO WS-OUT.
       FORMAT-EXIT.
           EXIT.
"""


def test_all_four_idiomatic_passes_and_javac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """All 4 passes run together cleanly and produce javac-compilable Java + Java 17 record DTOs."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")  # (#10900: what this checks is the emitter's own shape)
    src = tmp_path / "BILL01.cbl"
    src.write_text(IDIOMATIC_COBOL, encoding="utf-8")

    res = P.translate(
        src,
        [],
        STUB,
        "com.example",
        project=tmp_path,
        style="structured",
        typed=True,
        idiomatic=True,
        telemetry_counts={},
    )
    ist = res.stats["idiomatic"]

    # Pass 1: calls to empty SECTION headers and EXIT-only paragraphs pruned; each keeps its method (#8488)
    assert ist["pruned_empty_paras"] >= 6
    assert "private void mainExit()" in res.java
    assert "        mainExit();" not in res.java
    assert "private void calcExit()" in res.java
    assert "        calcExit();" not in res.java
    assert "private void formatExit()" in res.java
    assert "        formatExit();" not in res.java

    # Pass 2: single-paragraph def-before-use lifted field promoted to local variable
    assert "wsTemp" in ist["promoted_locals"]
    assert "    private long wsTemp;" not in res.java
    assert "        long wsTemp = 42L;" in res.java

    # Pass 3: exit-route arithmetic simplification applied when telemetry shows 0 quirk hits
    assert ist["exit_route_rewrites"] >= 1
    assert ".add(" in res.java

    # Pass 4a: leaf method `formatBody` parameterized with read-only lifted field `wsLabel`
    param_methods = {entry["method"]: entry["params"] for entry in ist["parameterized_methods"]}
    assert "formatBody" in param_methods
    assert "wsLabel" in param_methods["formatBody"]
    assert "private void formatBody(String wsLabel)" in res.java
    assert "formatBody(wsLabel);" in res.java

    # Pass 4b: Java 17 record DTO emitted for 01 WS-ACCOUNT-REC
    assert ist["record_dtos"] == "BillingServiceRecords"
    dto = next(ex for ex in res.extra if ex.service == "BillingServiceRecords")
    assert "public record WsAccountRec(" in dto.java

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


def test_apply_exit_route_respects_quirk_gate() -> None:
    """Exit-route rewriter does NOT rewrite arithmetic if a governing quirk fired in telemetry."""
    sample = "        wsRate = Cobol.add(wsRate, K0);\n"
    rewritten, changes = IDIOM.apply_exit_route(sample, {"RT-NUM-PACKED-SIGN": 10})
    assert len(changes) == 1
    assert "(wsRate).add(K0)" in rewritten

    # the runtime's own names (#10789): subtract and multiply, nested calls included
    nested = "        x = Cobol.subtract(Cobol.multiply(a, b), c);\n"
    assert IDIOM.apply_exit_route(nested, {})[0] == "        x = ((a).multiply(b)).subtract(c);\n"

    kept, blocked = IDIOM.apply_exit_route(sample, {"RT-NUM-NONDIGIT-ARITHMETIC": 1})
    assert blocked == []
    assert kept == sample
