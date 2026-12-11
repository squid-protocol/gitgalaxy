"""Tests for #4715: det translator provably-safe lifting extensions & readability metrics."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import program as P
from tests.tools import evidence_report as er

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

SAMPLE_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. LIFT4715.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-ALPHA              PIC A(8) VALUE "ABCDEFGH".
       01 WS-SIGN-TRAIL         PIC S9(4) SIGN IS TRAILING SEPARATE
                                VALUE -42.
       01 WS-SIGN-LEAD          PIC S9(3)V99 SIGN IS LEADING SEPARATE
                                VALUE +12.34.
       01 WS-BIG-REC.
          05 WS-PREFIX          PIC X(4) VALUE "AAAA".
          05 WS-TAIL-TEXT       PIC X(6) VALUE "TAIL01".
          05 WS-TAIL-COUNT      PIC S9(4) COMP VALUE 7.
       01 WS-SHORT-REDEF REDEFINES WS-BIG-REC.
          05 WS-REDEF-BYTES     PIC X(4).
       LOCAL-STORAGE SECTION.
       01 LS-FLAG               PIC X(1) VALUE "Y".
       01 LS-COUNTER            PIC S9(4) COMP VALUE 10.
       01 LS-AMOUNT             PIC S9(5)V99 COMP-3 VALUE 100.50.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE "Z" TO LS-FLAG
           ADD 1 TO LS-COUNTER
           ADD 5 TO WS-TAIL-COUNT
           ADD 10 TO WS-SIGN-TRAIL
           ADD 1.00 TO WS-SIGN-LEAD
           ADD 2.50 TO LS-AMOUNT
           IF WS-SIGN-TRAIL < 0 AND WS-SIGN-LEAD > 0
               MOVE "HELLO   " TO WS-ALPHA
           END-IF
           IF LS-COUNTER > 0 AND WS-TAIL-COUNT > 0 AND LS-AMOUNT > 0
               MOVE "DONE  " TO WS-TAIL-TEXT
           END-IF
           DISPLAY WS-ALPHA WS-TAIL-TEXT LS-FLAG
           GOBACK.
"""


def _translate_sample(tmp_path: Path, cobol: str = SAMPLE_COBOL) -> P.Result:
    src = tmp_path / "LIFT4715.cbl"
    src.write_text(cobol, encoding="utf-8")
    return P.translate(src, [], STUB, "com.example", project=tmp_path, typed=True)


def test_decode_number_sign_separate_and_binary() -> None:
    """decode_number supports SIGN SEPARATE DISPLAY and BINARY/COMP-5 (scaled & unscaled)."""
    trail = L.Item(1, "T", "WORKING-STORAGE", pic="S9(4)", usage="DISPLAY", sign_separate=True, sign_leading=False)
    L.layout(trail)
    assert str(L.decode_number(trail, b"0042-")) == "-42"
    assert str(L.decode_number(trail, b"0042+")) == "42"
    assert L.decode_number(trail, b"0042?") is None

    lead = L.Item(1, "LD", "WORKING-STORAGE", pic="S9(3)V99", usage="DISPLAY", sign_separate=True, sign_leading=True)
    L.layout(lead)
    assert str(L.decode_number(lead, b"+01234")) == "12.34"
    assert str(L.decode_number(lead, b"-00005")) == "-0.05"

    sbin = L.Item(1, "SB", "WORKING-STORAGE", pic="S9(4)V99", usage="BINARY")
    L.layout(sbin)
    raw = (-12345).to_bytes(sbin.size, "big", signed=True)
    assert str(L.decode_number(sbin, raw)) == "-123.45"


def test_extended_lifting_and_reasons(tmp_path: Path) -> None:
    """#4715: ALPHABETIC, SIGN SEPARATE, LOCAL-STORAGE, and non-overlapped 01 REDEFINES tail lift with reasons."""
    res = _translate_sample(tmp_path)
    reasons: dict[str, str] = res.stats["lift_reasons"]

    # Newly lifted fields must be present with plain Java types and explicit reasons
    expected_lifted = {
        "WS-ALPHA": "private String ",
        "WS-SIGN-TRAIL": "private BigDecimal ",
        "WS-SIGN-LEAD": "private BigDecimal ",
        "WS-TAIL-TEXT": "private String ",
        "WS-TAIL-COUNT": "private long ",
        "LS-FLAG": "private String ",
        "LS-COUNTER": "private long ",
        "LS-AMOUNT": "private BigDecimal ",
    }
    for cobol_name, java_decl_prefix in expected_lifted.items():
        assert cobol_name in reasons, f"{cobol_name} should be lifted with a recorded reason"
        assert reasons[cobol_name], f"{cobol_name} must have a non-empty safety reason"
        assert any(
            line.strip().startswith(java_decl_prefix.strip()) and cobol_name in line for line in res.java.splitlines()
        ), f"{cobol_name} should be declared as {java_decl_prefix}"

    # The redefiner is never lifted. The prefix it overlaps is: no word of the program names WS-SHORT-REDEF, so
    # WS-BIG-REC is the one named view of those bytes (#10822)
    assert "#10822" in reasons["WS-PREFIX"]
    assert "WS-REDEF-BYTES" not in reasons

    # Initial values decoded accurately for SIGN SEPARATE
    assert 'new BigDecimal("-42")' in res.java
    assert 'new BigDecimal("12.34")' in res.java


def test_readability_metrics_in_stats(tmp_path: Path) -> None:
    """#4715: stats['readability'] tracks lifted share, runtime calls/stmt, and method sizes."""
    res = _translate_sample(tmp_path)
    rd: dict[str, Any] = res.stats["readability"]
    reasons: dict[str, str] = res.stats["lift_reasons"]

    assert rd["fields_lifted"] == len(reasons)
    assert rd["fields_lifted"] >= 8
    assert rd["fields_lifted"] + rd["fields_byte_backed"] == rd["fields_total"]
    assert rd["lifted_share"] == round(rd["fields_lifted"] / rd["fields_total"], 4)
    assert 0.0 < rd["lifted_share"] <= 1.0
    assert rd["runtime_calls"] >= 0
    assert rd["runtime_calls_per_statement"] >= 0.0
    assert rd["method_count"] >= 1
    assert rd["method_lines_median"] >= 1
    assert rd["method_lines_max"] >= rd["method_lines_median"]
    assert sum(rd["lifted_by_kind"].values()) == rd["fields_lifted"]


def test_generated_java_compiles_with_javac(tmp_path: Path) -> None:
    """Generated Java using all newly lifted kinds compiles cleanly against cobolrt."""
    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    res = _translate_sample(tmp_path)
    src_root = tmp_path / "src"
    svc_dir = src_root / "com/example/service"
    rt_dir = src_root / "com/example/cobolrt"
    standalone_dir = rt_dir / "standalone"
    vsam_dir = src_root / "com/example/entity/vsam"
    spring_dir = src_root / "org/springframework/stereotype"
    for d in (svc_dir, standalone_dir, vsam_dir, spring_dir):
        d.mkdir(parents=True, exist_ok=True)

    (svc_dir / f"{res.service}.java").write_text(res.java, encoding="utf-8")
    for jf in P.RUNTIME.glob("*.java"):
        text = jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (rt_dir / jf.name).write_text(text, encoding="utf-8")
    for jf in (P.RUNTIME / "standalone").glob("*.java"):
        text = jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (standalone_dir / jf.name).write_text(text, encoding="utf-8")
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


def test_evidence_report_surfaces_and_validates_readability() -> None:
    """#4715: evidence_report renders and validates per-program readability when present."""
    rd = {
        "fields_lifted": 12,
        "fields_byte_backed": 4,
        "fields_total": 16,
        "lifted_share": 0.75,
        "runtime_calls": 18,
        "runtime_calls_per_statement": 1.5,
        "method_count": 6,
        "method_lines_median": 8,
        "method_lines_max": 22,
        "lifted_by_kind": {"X": 6, "BIN": 3, "NUM": 3},
    }
    prog: dict[str, Any] = {
        "program": "DEMO01",
        "level": "L1",
        "level_current": True,
        "next": ["add equivalence case"],
        "translation": {
            "statements": 12,
            "translated": 12,
            "hole_count": 0,
            "holes": [],
            "whole": True,
            "refused": None,
            "source_defects": [],
        },
        "equivalence": {"cases": [], "chosen": None},
        "coverage": {"source": None, "infeasible_stated": []},
        "mutation": {"det_port": "not measured"},
        "oracle_backing": [],
        "assumptions": {
            "named_by_commands": [],
            "facts_stated": [],
            "facts_unstated": [],
            "reach": None,
            "source_read": True,
        },
        "residual": {
            "holes": 0,
            "refused": None,
            "paragraphs_unrun": None,
            "branch_outcomes_unrun": None,
            "facts_unstated": 0,
            "assumed_or_differs_named": [],
            "commands_not_backed": [],
            "commands": 0,
            "commands_backed": 0,
        },
        "readability": rd,
    }
    rendered = "\n".join(er.program_section(prog))
    assert "**Readability (#4715):** 12/16 fields lifted (75.0%)" in rendered
    assert "18 runtime calls (1.50/stmt)" in rendered
    assert "6 methods (median 8 lines, max 22)" in rendered

    # Absent readability is omitted (preserves backwards compatibility)
    prog_without = {k: v for k, v in prog.items() if k != "readability"}
    assert "Readability (#4715)" not in "\n".join(er.program_section(prog_without))

    # Validation catches mismatched totals
    bad_rep: dict[str, Any] = {
        "schema_version": 1,
        "programs": [{"program": "DEMO01", "level": "L1", "readability": {**rd, "fields_total": 99}}],
        "summary": {"programs": 1, "histogram": {"L0": 0, "L1": 1, "L2": 0, "L3": 0, "L4": 0}},
        "measured": {"survey": {}, "programs": [], "sweeps": {}, "record_status": {}, "det_coverage": {}},
    }
    errs = er.validate(bad_rep)
    assert any("fields_lifted + fields_byte_backed != fields_total" in e for e in errs)
