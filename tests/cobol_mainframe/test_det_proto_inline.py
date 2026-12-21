"""inline (#10911, part of #10900): a paragraph PERFORMed once sits at its call site in the structured style.

Behind GITGALAXY_DET_PROTO=inline; off, the port is unchanged. The refused shapes keep their methods."""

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

WS = """       01 WS-X                 PIC 9(4) VALUE 0.
"""


def _java(tmp_path: Path, proc: str, switch: str | None, monkeypatch: pytest.MonkeyPatch) -> str:
    if switch is None:
        monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    else:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    src = "\n".join([*head, *WS.strip("\n").splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()])
    f = tmp_path / "DEMO.cbl"
    f.write_text(src + "\n", encoding="utf-8")
    res = P.translate(f, [], STUB, "com.example", project=tmp_path, style="structured", typed=True)
    return res.java if hasattr(res, "java") else res.text


ONCE = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
"""

TWICE = """       MAIN-PARA.
           PERFORM A-PARA
           PERFORM A-PARA
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
"""

THRU = """       MAIN-PARA.
           PERFORM A-PARA THRU B-PARA
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
       B-PARA.
           ADD 2 TO WS-X.
"""

EXITING = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           IF WS-X = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO WS-X.
"""

FALLS_THROUGH = """       MAIN-PARA.
           ADD 2 TO WS-X.
       A-PARA.
           ADD 1 TO WS-X.
       C-PARA.
           PERFORM A-PARA
           GOBACK.
"""


def test_once_performed_paragraph_is_inlined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, ONCE, "inline", monkeypatch)
    assert "private void aPara()" not in java
    assert re.search(r"// A-PARA\n\s+// ADD 1 TO WS-X", java)
    assert "aPara();" not in java


def test_off_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, ONCE, None, monkeypatch)
    assert "private void aPara()" in java
    assert java == _java(tmp_path, ONCE, "-inline", monkeypatch)


@pytest.mark.parametrize(("name", "proc"), [("twice", TWICE), ("thru", THRU), ("exit paragraph", EXITING),
                                            ("falls through runAll", FALLS_THROUGH)])  # fmt: skip
def test_refused_shapes_keep_their_method(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, proc: str
) -> None:
    java = _java(tmp_path, proc, "inline", monkeypatch)
    assert "private void aPara()" in java, name
