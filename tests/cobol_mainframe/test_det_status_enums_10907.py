"""#10907: `build_status_enums`, the `<Service>Statuses` companion: an enum per item that two or more plain-literal 88s
name the states of. A companion only: the port is the same with the switch on and off."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import program as P

HEAD = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
"""
TAIL = """       PROCEDURE DIVISION.
           GOBACK.
"""
STUB = "package com.example.service;\n\npublic class DemoService {\n    public int handleCall() {\n        return 0;\n    }\n}\n"

SHAPES = """       01 WS-GROUP.
          05 ACCT-STATUS        PIC X.
             88 ACCT-ACTIVE     VALUE 'A'.
             88 ACCT-CLOSED     VALUE 'C' 'X'.
          05 CA-RETURN-CODE     PIC 99.
             88 RC-OK           VALUE 0.
             88 RC-NOT-FOUND    VALUE 13.
          05 WS-ONE             PIC X.
             88 ONE-ONLY        VALUE 'Y'.
          05 WS-RANGE           PIC 99.
             88 RANGE-LOW       VALUE 1 THRU 5.
             88 RANGE-HIGH      VALUE 6.
          05 WS-FALSE           PIC X.
             88 FALSE-ON        VALUE 'Y' WHEN SET TO FALSE 'N'.
             88 FALSE-OTHER     VALUE 'Z'.
          05 WS-FIG             PIC X.
             88 FIG-SPACE       VALUE SPACES.
             88 FIG-Y           VALUE 'Y'.
          05 WS-DUP             PIC X.
             88 DUP-A           VALUE 'A'.
             88 DUP-B           VALUE 'A'.
          05 WS-TOO-LONG        PIC X.
             88 LONG-A          VALUE 'AB'.
             88 LONG-B          VALUE 'C'.
          05 WS-TABLE           OCCURS 2 TIMES PIC X.
             88 TBL-A           VALUE 'A'.
             88 TBL-B           VALUE 'B'.
          05 WS-DIGIT           PIC X.
             88 1ST-STATE       VALUE 'A'.
             88 2ND-STATE       VALUE 'B'.
          05 WS-SUFFIXED        PIC X.
             88 WS-SUFFIXED-ON  VALUE 'Y'.
             88 WS-SUFFIXED-OFF VALUE 'N'.
       01 WS-VIEW               REDEFINES WS-GROUP PIC X(20).
"""


def _records(tmp_path: Path, ws: str) -> list:
    f = tmp_path / "DEMO.cbl"
    f.write_text(HEAD + ws + TAIL, encoding="utf-8")
    return L.records(f, [])


def _views(tmp_path: Path, ws: str = SHAPES) -> dict[str, I.StatusView]:
    return {v.item.name: v for v in I.status_views(_records(tmp_path, ws))}


def test_which_items_are_enums(tmp_path: Path) -> None:
    got = _views(tmp_path)
    assert set(got) == {"ACCT-STATUS", "CA-RETURN-CODE", "WS-DIGIT", "WS-SUFFIXED"}


def test_constants_drop_the_shared_words_and_hold_every_literal(tmp_path: Path) -> None:
    got = _views(tmp_path)
    acct = got["ACCT-STATUS"]
    assert acct.type_name == "AcctStatus" and not acct.numeric
    assert [(c, v) for c, _, v in acct.constants] == [("ACTIVE", ("A",)), ("CLOSED", ("C", "X"))]
    rc = got["CA-RETURN-CODE"]
    assert rc.numeric and [(c, v) for c, _, v in rc.constants] == [("OK", ("0",)), ("NOT_FOUND", ("13",))]
    assert [c for c, _, _ in got["WS-DIGIT"].constants] == ["_1ST_STATE", "_2ND_STATE"]
    # the leading words every 88 of the item shares are dropped
    assert [c for c, _, _ in got["WS-SUFFIXED"].constants] == ["ON", "OFF"]


def test_skipped_shapes(tmp_path: Path) -> None:
    got = _views(tmp_path)
    for name in ("WS-ONE", "WS-RANGE", "WS-FALSE", "WS-FIG", "WS-DUP", "WS-TOO-LONG", "WS-TABLE"):
        assert name not in got, name


def test_no_status_item_gives_no_companion(tmp_path: Path) -> None:
    ws = "       01 WS-A PIC X.\n          88 A-ON VALUE 'Y'.\n"
    assert I.build_status_enums("DemoService", "com.example", _records(tmp_path, ws)) is None


def test_emitted_enum_text(tmp_path: Path) -> None:
    out = I.build_status_enums("DemoService", "com.example", _records(tmp_path, SHAPES))
    assert out is not None and out[0] == "DemoServiceStatuses"
    java = out[1]
    assert "public enum AcctStatus {" in java and 'CLOSED("C", "X")' in java
    assert "public enum CaReturnCode {" in java and "import java.math.BigDecimal;" in java
    assert 'OK("0"),' in java and "public static Optional<CaReturnCode> of(BigDecimal value)" in java


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_companion_compiles_and_matches(tmp_path: Path) -> None:
    out = I.build_status_enums("DemoService", "com.example", _records(tmp_path / "..", SHAPES))
    assert out is not None
    src = tmp_path / "src" / "com/example/service"
    src.mkdir(parents=True)
    (src / "DemoServiceStatuses.java").write_text(out[1], encoding="utf-8")
    (src / "Main.java").write_text(
        "package com.example.service;\nimport java.math.BigDecimal;\n"
        "public class Main { public static void main(String[] a) {\n"
        '  var s = DemoServiceStatuses.AcctStatus.of("X");\n'
        '  var r = DemoServiceStatuses.CaReturnCode.of(new BigDecimal("13.0"));\n'
        '  System.out.println(s.get() + " " + r.get() + " " + DemoServiceStatuses.AcctStatus.of("Q").isPresent());\n'
        "}}\n",
        encoding="utf-8",
    )
    cls = tmp_path / "cls"
    subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(cls), *map(str, src.glob("*.java"))], check=True, capture_output=True
    )
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "com.example.service.Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode("utf-8").split() == ["CLOSED", "NOT_FOUND", "false"]


def _translate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proto: str) -> P.Result:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
    f = tmp_path / "DEMO.cbl"
    f.write_text(HEAD + SHAPES + TAIL, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", style="structured", idiomatic=True)


def test_the_port_is_the_same_with_the_switch_on_and_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    off = _translate(tmp_path, monkeypatch, "")
    on = _translate(tmp_path, monkeypatch, "enums")
    assert on.java == off.java
    assert not any(s.stats.get("companion") == "statuses" for s in off.extra)
    (status,) = [s for s in on.extra if s.stats.get("companion") == "statuses"]
    assert status.service == "DemoServiceStatuses" and on.stats["idiomatic"]["status_enums"] == "DemoServiceStatuses"
    assert "status_enums" not in off.stats["idiomatic"]
    off_again = _translate(tmp_path, monkeypatch, "enums,-enums")
    assert not any(s.stats.get("companion") == "statuses" for s in off_again.extra)
