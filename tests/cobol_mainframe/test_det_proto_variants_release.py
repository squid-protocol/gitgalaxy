"""proto `variants` (#10905): release<Family>() only where the bytes used overlap a typed item of some view."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

# REC-A types A-CODE and A-TEXT (X items); its bytes 2..6 are the numeric A-NUM, which stays byte storage.
# REC-B's numeric B-AMT sits on A-NUM (disjoint from every typed item); numeric B-NUM2 sits on typed A-TEXT.
WS = """       01 REC-A.
          05 A-CODE            PIC X(2).
          05 A-NUM             PIC 9(4).
          05 A-TEXT            PIC X(4).
       01 REC-B REDEFINES REC-A.
          05 B-CODE            PIC X(2).
          05 B-AMT             PIC 9(4).
          05 B-NUM2             PIC 9(4).
       01 WS-OUT               PIC X(12).
       01 WS-SUB               PIC 9 VALUE 1.
"""


def _java(tmp_path: Path, proc: str, ws: str = WS) -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    named = ["           MOVE 'A' TO A-CODE", "           MOVE 'B' TO B-CODE"]  # both views named: a variant family
    body = [
        *head,
        *ws.strip("\n").splitlines(),
        "       PROCEDURE DIVISION.",
        "       MAIN-PARA.",
        *named,
        *proc.splitlines(),
    ]
    f = tmp_path / "DEMO.cbl"
    f.write_text("\n".join(body) + "\n", encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=tmp_path, style="structured", typed=True).java


@pytest.fixture(autouse=True)
def _variants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "variants")


def _releases(java: str) -> int:
    return len(re.findall(r"^\s+releaseRecA\(\);", java, re.M))


def test_a_byte_use_overlapping_no_typed_item_gets_no_release(tmp_path: Path) -> None:
    java = _java(tmp_path, "           MOVE B-AMT TO WS-OUT\n           GOBACK.")
    assert _releases(java) == 0
    assert "violation" not in java.lower()


def test_a_byte_use_overlapping_a_typed_item_keeps_its_release(tmp_path: Path) -> None:
    assert _releases(_java(tmp_path, "           MOVE B-NUM2 TO WS-OUT\n           GOBACK.")) == 1


def test_a_group_move_keeps_its_release(tmp_path: Path) -> None:
    assert _releases(_java(tmp_path, "           MOVE REC-A TO WS-OUT\n           GOBACK.")) == 1


def test_a_subscripted_use_counts_as_the_whole_item(tmp_path: Path) -> None:
    ws = WS.replace("05 B-NUM2             PIC 9(4).", "05 B-NUM2             PIC 9 OCCURS 4.")
    assert _releases(_java(tmp_path, "           MOVE B-NUM2 (WS-SUB) TO WS-OUT\n           GOBACK.", ws)) == 1


def test_a_view_use_beside_a_disjoint_byte_use_is_no_violation(tmp_path: Path) -> None:
    java = _java(tmp_path, "           MOVE A-CODE TO WS-OUT\n           MOVE B-AMT TO A-CODE\n           GOBACK.")
    assert "lift violation" not in java
