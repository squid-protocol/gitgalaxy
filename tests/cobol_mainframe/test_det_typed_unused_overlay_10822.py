"""#10822: an item of a REDEFINES view no statement names has no Java member (its byte Field is dropped), so the typed
groups profile declares it as a typed field. It is a declaration only: nothing packs it into the storage, whose bytes
stay the other view's."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402


@pytest.fixture(autouse=True)
def _emitted_as_is(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the emitter writes, before `lean` (#10900) drops the items a small program never reads."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")


STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. UNUSED.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOLD.
          05 WS-DATE             PIC X(8) VALUE "20261210".
          05 WS-DATE-R REDEFINES WS-DATE.
             10 WS-ALPHA         PIC X(2).
             10 WS-ZONED         PIC 9(2).
             10 WS-PACK          PIC S9(3) COMP-3.
             10 WS-BIN           PIC S9(4) COMP.
             10 FILLER           PIC X(1).
             10 WS-JUST          PIC X(1) JUSTIFIED RIGHT.
       01 WS-TAB.
          05 WS-CELLS            PIC X(4) VALUE "ABCD".
          05 WS-CELLS-R REDEFINES WS-CELLS.
             10 WS-CELL          PIC X OCCURS 4 TIMES.
       01 WS-DEAD-BASE.
          05 WS-BASE             PIC X(4) VALUE "WXYZ".
          05 WS-OVER REDEFINES WS-BASE.
             10 WS-OVER-A        PIC X(2).
             10 WS-OVER-B        PIC X(2).
       01 WS-TOP                 PIC X(4) VALUE "TOPS".
       01 WS-TOP-R REDEFINES WS-TOP.
          05 WS-TOP-GRP.
             10 WS-TOP-1         PIC X(2).
             10 WS-TOP-2         PIC X(2).
       01 WS-OUT                 PIC X(8).
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-DATE WS-OVER-A
           MOVE WS-HOLD TO WS-OUT
           DISPLAY WS-OUT
           DISPLAY WS-CELLS WS-TOP
           MOVE "19991231" TO WS-DATE
           MOVE WS-HOLD TO WS-OUT
           DISPLAY WS-OUT
           GOBACK.
"""


def _translate(tmp_path: Path, src: str = COBOL, name: str = "UNUSED", **kw) -> P.Result:
    f = tmp_path / f"{name}.cbl"
    f.write_text(src, encoding="utf-8")
    kw = {"typed": True, "groups": True, "style": "structured", **kw}
    return P.translate(f, [], STUB, "com.example", project=tmp_path, **kw)


def _declared(res: P.Result) -> dict[str, str]:
    """{COBOL name: Java type} of the fields declared for unnamed views (a lifted field reads the same way)."""
    types = {name: kind for kind, name in re.findall(r"^    private (\w+) \w+;  // (\S+) PIC", res.java, re.M)}
    return {name: types[name] for name in res.stats.get("unused_typed", [])}


@pytest.mark.parametrize("style", ["structured", "dispatch"])
def test_the_items_of_an_unnamed_view_are_declared_typed(tmp_path: Path, style: str) -> None:
    res = _translate(tmp_path, style=style)
    types = _declared(res)
    # in views no statement names: WS-DATE-R's parts (WS-OVER-B's view is named through WS-OVER-A)
    assert {"WS-ALPHA", "WS-ZONED", "WS-PACK", "WS-BIN"} <= set(types)
    assert types["WS-ALPHA"] == "String" and types["WS-BIN"] == "long"
    assert types["WS-ZONED"] == types["WS-PACK"] == "BigDecimal"
    assert not {"WS-CELL", "WS-JUST", "FILLER"} & set(types)  # OCCURS, JUSTIFIED, FILLER
    assert not set(types) & set(res.stats["lift_reasons"])  # never synced with the storage


def test_the_declarations_are_the_only_change_to_the_java(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "after").mkdir()
    res = _translate(tmp_path / "after")
    monkeypatch.setattr(P, "unused_overlay_items", lambda *a: [])
    (tmp_path / "before").mkdir()
    before = _translate(tmp_path / "before").java
    added = res.java
    for name in res.stats["unused_typed"]:
        added = re.sub(rf"^    private \w+ \w+;  // {name} PIC .*\n", "", added, flags=re.M)
    assert added == before != res.java


@pytest.mark.parametrize("kw", [{"typed": False}, {"groups": False}])
def test_only_the_typed_groups_profile_declares_them(tmp_path: Path, kw: dict) -> None:
    assert "unused_typed" not in _translate(tmp_path, **kw).stats


def test_a_field_the_java_names_keeps_its_bytes(tmp_path: Path) -> None:
    """INITIALIZE of the group names the view's items: they keep their byte Field."""
    (tmp_path / "plain").mkdir()
    assert "WS-ALPHA" in _declared(_translate(tmp_path / "plain"))
    src = COBOL.replace("           GOBACK.", "           INITIALIZE WS-DATE-R\n           GOBACK.")
    assert "WS-ALPHA" not in _translate(tmp_path, src).stats.get("unused_typed", [])


def test_a_screen_map_and_a_duplicate_name_are_left_alone(tmp_path: Path) -> None:
    data = """       01 MAPI.
          02 FILLER              PIC X(12).
          02 MAP-TEXT            PIC X(4).
       01 MAPO REDEFINES MAPI.
          02 FILLER              PIC X(12).
          02 MAP-OUT             PIC X(4).
       01 WS-ONE.
          05 WS-TWIN-X           PIC X(4).
          05 WS-TWIN-R REDEFINES WS-TWIN-X.
             10 WS-TWIN          PIC X(4).
       01 WS-TWO.
          05 WS-TWIN             PIC X(4).
"""
    src = COBOL.replace("       01 WS-OUT                 PIC X(8).\n", "       01 WS-OUT PIC X(8).\n" + data)
    src = src.replace("           GOBACK.", "           DISPLAY MAP-TEXT WS-TWIN-X\n           GOBACK.")
    names = set(_translate(tmp_path, src).stats["unused_typed"])
    assert not names & {"MAP-TEXT", "MAP-OUT", "WS-TWIN"}
    assert "WS-ALPHA" in names


def test_the_bytes_read_through_the_named_view_are_unchanged(tmp_path: Path) -> None:
    """Compiled and run: a group MOVE over the typed-but-unused view gives the same bytes as the rule translation."""
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:  # javac on PATH is not enough: the helper compiles with JDK_17 / JAVA_HOME (#10948)
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    p0 = _java_run("UNUSED", COBOL, tmp_path / "p0")
    typed = _java_run("UNUSED", COBOL, tmp_path / "typed", typed=True, groups=True, style="structured")
    assert typed == p0
    assert "20261210\n" in typed and "19991231\n" in typed
