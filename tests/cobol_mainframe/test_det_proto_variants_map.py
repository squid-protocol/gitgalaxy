"""proto `variants` (#10905): SEND MAP FROM a variant view makes that view current and reads its typed fields.

The symbolic map is the usual pair of 01s, <map>I and <map>O REDEFINES it; DetCics reads the subfields' bytes, so a typed
subfield is flushed into them first (the view stays current)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class DemoService {
    public void runTask(CicsTask task) {
    }
}
"""

SCREEN = """class DemoScreen {
    public static final String MAP = "DEMOA";
    public static final String MAPSET = "DEMO";
    public static final List<ScreenField> LAYOUT = List.of(
            new ScreenField("NAME", 2, 10, 4, true, false, false, false, false, null, null, 1, null));
    public Map<String, String> screenValues() {
        values.put("NAME", name);
    }
}
"""

MAP = """       01 DEMOAI.
          02 FILLER            PIC X(12).
          02 NAMEL             PIC S9(4) COMP.
          02 NAMEF             PIC X.
          02 FILLER REDEFINES NAMEF.
             03 NAMEA          PIC X.
          02 FILLER            PIC X(4).
          02 NAMEI             PIC X(4).
       01 DEMOAO REDEFINES DEMOAI.
          02 FILLER            PIC X(12).
          02 FILLER            PIC X(3).
          02 NAMEC             PIC X.
          02 NAMEP             PIC X.
          02 NAMEH             PIC X.
          02 NAMEV             PIC X.
          02 NAMEO             PIC X(4).
       01 WS-OUT               PIC X(40).
"""

# (one clause a line: fixed-format text past column 72 is cut)
SEND = """           EXEC CICS SEND MAP('DEMOA') MAPSET('DEMO')
               FROM(DEMOAO) {opts}
           END-EXEC"""


def _java(tmp_path: Path, proc: str, layout: str = MAP, out: str = "           MOVE 'B' TO NAMEO") -> str:
    screen = tmp_path / "src/main/java/x/dto/screen"
    screen.mkdir(parents=True, exist_ok=True)
    (screen / "DemoScreen.java").write_text(SCREEN, encoding="utf-8")
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    named = ["           MOVE 'A' TO NAMEI", out]  # both views named: a variant family
    body = [*head, *layout.strip("\n").splitlines(), "       PROCEDURE DIVISION.", "       MAIN-PARA.", *named,
            *proc.splitlines(), "           GOBACK."]  # fmt: skip
    f = tmp_path / "DEMO.cbl"
    f.write_text("\n".join(body) + "\n", encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=tmp_path, style="structured", typed=True).java


@pytest.fixture
def variants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "variants")


def _calls(java: str, name: str) -> int:
    return len(re.findall(rf"^\s+{name}\w*\(.*\);", java, re.M))


@pytest.mark.usefixtures("variants")
@pytest.mark.parametrize("opts", ["", "DATAONLY ", "ERASE "])
def test_send_map_reads_the_typed_field_of_the_from_view(tmp_path: Path, opts: str) -> None:
    java = _java(tmp_path, SEND.format(opts=opts))
    assert re.search(r'\.put\("NAME", demoaoView\.nameo\);', java)
    assert _calls(java, "release") == 0 and "violation" not in java.lower()
    # NAMEC / NAMEH are typed: written for DetCics to read, the view left current
    assert re.search(r"flushDemoai\(.*\);\n\s+\w+\.put\(\"NAME\", demoaoView\.nameo\);", java)


@pytest.mark.usefixtures("variants")
def test_send_map_from_an_item_over_a_typed_field_keeps_its_release(tmp_path: Path) -> None:
    # DEMOAI is the input view: its NAMEI lies on the output view's bytes, so NAMEO is not read as current there
    java = _java(tmp_path, SEND.format(opts="").replace("FROM(DEMOAO)", "FROM(DEMOAI)"))
    assert not re.search(r'\.put\("NAME", demoaoView\.nameo\);', java)
    assert _calls(java, "release") == 1


@pytest.mark.usefixtures("variants")
def test_receive_map_still_releases(tmp_path: Path) -> None:
    # RECEIVE MAP writes the whole area as bytes: there is no view to keep current
    proc = """           EXEC CICS RECEIVE MAP('DEMOA') MAPSET('DEMO')
               INTO(DEMOAI)
           END-EXEC"""
    assert _calls(_java(tmp_path, proc), "release") == 1


def test_without_the_switch_send_map_reads_the_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    java = _java(tmp_path, SEND.format(opts=""))
    assert re.search(r'\.put\("NAME", Cobol\.text\(', java) and "flushDemoai" not in java


@pytest.mark.usefixtures("variants")
def test_send_map_over_a_numeric_item_keeps_its_release(tmp_path: Path) -> None:
    # #10905 item 4: a typed number is not a value the screen takes as text -- its bytes, released
    numeric = MAP.replace("02 NAMEO             PIC X(4).", "02 NAMEO             PIC 9(4).")
    java = _java(tmp_path, SEND.format(opts=""), numeric, "           MOVE 2 TO NAMEO")
    assert "BigDecimal nameo;" in java
    assert not re.search(r'\.put\("NAME", demoaoView\.nameo', java)
    assert _calls(java, "release") == 1
