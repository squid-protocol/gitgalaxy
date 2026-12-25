"""#10822: SEND MAP only reads the symbolic map's items (O, L, A / F, C, H), so a typed one stays typed: its bytes are
packed for DetCics (`Gen.operand`) and nothing is read back. RECEIVE MAP writes them, which stays as it was.

The same mechanism: a named counter's raw-area value (PIC X over the binary number) that DEFINE / UPDATE only read."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = "package com.example.service;\npublic class DemoService {\n    public void runTask(CicsTask task) {\n    }\n}\n"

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
          02 NAMEI             PIC X(4).
       01 DEMOAO.
          02 FILLER            PIC X(12).
          02 FILLER            PIC X(3).
          02 NAMEC             PIC X.
          02 NAMEH             PIC X.
          02 NAMEO             PIC {o}.
"""

SEND = "           EXEC CICS SEND MAP('DEMOA') MAPSET('DEMO')\n               FROM(DEMOAO)\n           END-EXEC\n"


def _translate(tmp_path: Path, proc: str, picture: str = "X(4)", layout: str = MAP) -> tuple[set[str], str]:
    """(the lifted items, the Java) of a program that runs `proc` over the symbolic map."""
    dto = tmp_path / "src/main/java/x/dto/screen"
    dto.mkdir(parents=True)
    (dto / "DemoScreen.java").write_text(SCREEN, encoding="utf-8")
    src = tmp_path / "DEMO.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"{layout.format(o=picture)}"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        f"{proc}"
        "           GOBACK.\n",
        encoding="utf-8",
    )
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=True, groups=True)
    assert not res.stats.get("holes"), res.stats["holes"]
    return set(res.stats.get("lift_reasons", {})), res.java


@pytest.mark.parametrize("picture", ["X(4)", "9(4)", "S9(4)", "S9(5) COMP-3", "S9(4) COMP"])
def test_the_output_item_of_any_usage_stays_typed(tmp_path: Path, picture: str) -> None:
    value = "'AB'" if picture == "X(4)" else "12"
    lifted, java = _translate(tmp_path, f"           MOVE {value} TO NAMEO\n{SEND}           DISPLAY NAMEO\n", picture)
    assert "NAMEO" in lifted
    assert 'put("NAME", Cobol.text(pack_nameo(), CS))' in java
    assert "unpack_nameo" not in java.split("MapSubfields")[1].split("sendMap")[0]


def test_a_number_that_was_never_set_stays_typed(tmp_path: Path) -> None:
    lifted, java = _translate(tmp_path, f"{SEND}           MOVE 1 TO NAMEO\n           DISPLAY NAMEO\n", "9(4)")
    assert "NAMEO" in lifted and "pack_nameo()" in java


@pytest.mark.parametrize("item", ["NAMEL", "NAMEA", "NAMEC", "NAMEH"])
def test_a_typed_subfield_stays_typed(tmp_path: Path, item: str) -> None:
    value = "4" if item == "NAMEL" else "'A'"
    lifted, java = _translate(tmp_path, f"           MOVE {value} TO {item}\n{SEND}           DISPLAY {item}\n")
    assert item in lifted
    assert f"pack_{item.lower()}()" in java.split("DetCics.subfields(")[1]


def test_the_flag_byte_stands_in_for_a_missing_attribute(tmp_path: Path) -> None:
    proc = f"           MOVE 'A' TO NAMEF\n{SEND}           DISPLAY NAMEF\n"
    layout = MAP.replace("          02 FILLER REDEFINES NAMEF.\n             03 NAMEA          PIC X.\n", "")
    lifted, java = _translate(tmp_path, proc, layout=layout)
    assert "NAMEF" in lifted and "pack_namef()" in java.split("DetCics.subfields(")[1]


def test_a_group_clear_before_the_send_keeps_the_item_typed(tmp_path: Path) -> None:
    proc = f"           MOVE SPACES TO DEMOAO\n           MOVE 'AB' TO NAMEO\n{SEND}           DISPLAY NAMEO\n"
    assert "NAMEO" in _translate(tmp_path, proc)[0]


def test_a_receive_into_the_item_keeps_it_bytes(tmp_path: Path) -> None:
    receive = (
        "           EXEC CICS RECEIVE MAP('DEMOA') MAPSET('DEMO')\n               INTO(DEMOAI)\n           END-EXEC\n"
    )
    proc = f"           MOVE 'AB' TO NAMEI\n{receive}{SEND}           DISPLAY NAMEI\n"
    assert "NAMEI" not in _translate(tmp_path, proc)[0]


COUNTER = """       01 WS-AREA              PIC X(4).
"""


@pytest.mark.parametrize(
    "command",
    [
        "DEFINE COUNTER('C') VALUE(WS-AREA)",
        "DEFINE COUNTER('C') VALUE(1)\n               MINIMUM(WS-AREA)",
        "DEFINE COUNTER('C') VALUE(1)\n               MAXIMUM(WS-AREA)",
        "DEFINE DCOUNTER('C') VALUE(WS-AREA)",
        "UPDATE COUNTER('C') VALUE(WS-AREA)",
    ],
    ids=["value", "minimum", "maximum", "dcounter", "update"],
)
def test_a_raw_counter_value_that_is_only_read_stays_typed(tmp_path: Path, command: str) -> None:
    picture = "X(8)" if "DCOUNTER" in command else "X(4)"
    proc = (
        f"           MOVE 'AB' TO WS-AREA\n           EXEC CICS\n               {command}\n"
        "           END-EXEC\n           DISPLAY WS-AREA\n"
    )
    layout = MAP + COUNTER.replace("X(4)", picture)
    lifted, java = _translate(tmp_path, proc, layout=layout)
    assert "WS-AREA" in lifted
    assert "Cobol.rawUnsigned(pack_wsArea())" in java


def test_a_raw_counter_value_that_is_written_stays_bytes(tmp_path: Path) -> None:
    proc = (
        "           MOVE 'AB' TO WS-AREA\n           EXEC CICS\n               QUERY COUNTER('C') VALUE(WS-AREA)\n"
        "           END-EXEC\n           DISPLAY WS-AREA\n"
    )
    assert "WS-AREA" not in _translate(tmp_path, proc, layout=MAP + COUNTER)[0]
