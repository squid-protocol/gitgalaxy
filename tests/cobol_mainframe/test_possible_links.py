"""Links read across statements or files: a CICS transfer through a field, a program's screens, a CSD deck's programs."""

from typing import Any

import pytest

from gitgalaxy.core.invocation_resolver import program_index
from gitgalaxy.core.mainframe_boundary import extract_boundary
from gitgalaxy.core.possible_links import possible_links


def _cobol(path: str, text: str, *programs: tuple[str, int]) -> dict[str, Any]:
    b = extract_boundary("cobol", text)
    return {
        "path": path,
        "lang_id": "cobol",
        "classes": [{"name": name, "start_line": line} for name, line in programs],
        "call_sites": b["calls"],
        "record_layouts": b.get("records", []),
        "data_moves": b.get("data_moves", []),
        "cics_resources": b.get("cics_resources", []),
    }


def _program(name: str, data: str, code: str, path: str = "") -> dict[str, Any]:
    text = (
        f"       IDENTIFICATION DIVISION.\n       PROGRAM-ID. {name}.\n       DATA DIVISION.\n"
        f"       WORKING-STORAGE SECTION.\n{data}       PROCEDURE DIVISION.\n       MAIN-PARA.\n{code}"
    )
    return _cobol(path or f"cbl/{name}.cbl", text, (name, 2))


def _stub(name: str, path: str = "") -> dict[str, Any]:
    return _program(name, "", "           GOBACK.\n", path)


def _links(*files: dict[str, Any], copies: tuple = (), certain: tuple = ()) -> list[tuple[str, str, str]]:
    found = possible_links(list(files), program_index(list(files)), copies, certain)
    return [(e["edge_kind"], e["src"].split("/")[-1], e["dst"].split("/")[-1]) for e in found]


NEXT = "       01 NEXT-PGM PIC X(8).\n"
GO = "           EXEC CICS XCTL PROGRAM(NEXT-PGM) END-EXEC.\n"
MENU = """       01 OPTS.
          05 OPT-DATA.
             10 FILLER PIC 9(2) VALUE 1.
             10 FILLER PIC X(8) VALUE 'PGMB'.
             10 FILLER PIC 9(2) VALUE 2.
             10 FILLER PIC X(8) VALUE 'PGMC'.
          05 OPT-TABLE REDEFINES OPT-DATA.
             10 OPT OCCURS 2 TIMES.
                15 OPT-NUM PIC 9(2).
                15 OPT-PGM PIC X(8).
"""
B_AND_C = [("possible", "PGMA.cbl", "PGMB.cbl"), ("possible", "PGMA.cbl", "PGMC.cbl")]


def test_each_literal_moved_into_the_field_is_a_possible_target() -> None:
    code = "           MOVE 'PGMB' TO NEXT-PGM.\n           MOVE 'PGMC' TO NEXT-PGM.\n" + GO
    assert _links(_program("PGMA", NEXT, code), _stub("PGMB"), _stub("PGMC"), _stub("PGMD")) == B_AND_C


def test_a_constant_moved_into_the_field() -> None:
    data = NEXT + "       01 LIT-B PIC X(8) VALUE 'PGMB'.\n"
    assert _links(_program("PGMA", data, "           MOVE LIT-B TO NEXT-PGM.\n" + GO), _stub("PGMB")) == B_AND_C[:1]


def test_a_menu_table_gives_each_of_its_programs() -> None:
    code = "           EXEC CICS XCTL PROGRAM(OPT-PGM(WS-I)) END-EXEC.\n"
    assert _links(_program("PGMA", MENU, code), _stub("PGMB"), _stub("PGMC")) == B_AND_C


def test_a_menu_table_and_a_field_in_copybooks_one_inside_the_other() -> None:
    code = "           EXEC CICS XCTL PROGRAM(OPT-PGM(WS-I)) END-EXEC.\n"
    a, outer, menu = _program("PGMA", "", code), _cobol("cpy/OUTER.cpy", ""), _cobol("cpy/MENU.cpy", MENU)
    copies = (("cbl/PGMA.cbl", "cpy/OUTER.cpy"), ("cpy/OUTER.cpy", "cpy/MENU.cpy"))
    assert _links(a, outer, menu, _stub("PGMB"), _stub("PGMC"), copies=copies) == B_AND_C


def test_a_transfer_in_a_copybook_belongs_to_the_program_that_copies_it() -> None:
    a = _program("PGMA", NEXT, "           MOVE 'PGMB' TO NEXT-PGM.\n")
    other = _program("PGMD", NEXT, "           MOVE 'PGMC' TO NEXT-PGM.\n")
    copies = (("cbl/PGMA.cbl", "cpy/GO.cpy"), ("cbl/PGMD.cbl", "cpy/GO.cpy"))
    found = _links(a, other, _cobol("cpy/GO.cpy", GO), _stub("PGMB"), _stub("PGMC"), copies=copies)
    assert found == [("possible", "PGMA.cbl", "PGMB.cbl"), ("possible", "PGMD.cbl", "PGMC.cbl")]


@pytest.mark.parametrize(
    "code",
    [
        "           MOVE WS-CALLER TO NEXT-PGM.\n",  # its content arrives at run time
        "           MOVE 'NOTHERE' TO NEXT-PGM.\n",  # no such program in the repository
        "           MOVE 'PGMB' TO OTHER-FIELD.\n",
        "           MOVE 'PGMA' TO NEXT-PGM.\n",  # itself
        "           MOVE SPACES TO NEXT-PGM.\n",
    ],
)
def test_nothing_is_guessed(code: str) -> None:
    data = NEXT + "       01 WS-CALLER PIC X(8).\n       01 OTHER-FIELD PIC X(8).\n"
    assert _links(_program("PGMA", data, code + GO), _stub("PGMB")) == []


def test_a_sibling_programs_field_of_the_same_name_is_other_storage() -> None:
    one = _program("PGMA", NEXT, "           MOVE 'PGMB' TO NEXT-PGM.\n" + GO)
    text = (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PGMA.\n       PROCEDURE DIVISION.\n"
        "           MOVE 'PGMB' TO NEXT-PGM.\n" + GO + "       END PROGRAM PGMA.\n"
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PGMX.\n       PROCEDURE DIVISION.\n"
        "           MOVE 'PGMC' TO NEXT-PGM.\n       END PROGRAM PGMX.\n"
    )
    two = _cobol("cbl/PGMA.cbl", text, ("PGMA", 2), ("PGMX", 8))
    for a in (one, two):
        assert _links(a, _stub("PGMB"), _stub("PGMC")) == B_AND_C[:1]


def test_a_certain_call_gets_no_second_edge_and_the_nearest_program_wins() -> None:
    a = _program("PGMA", NEXT, "           MOVE 'PGMB' TO NEXT-PGM.\n" + GO, "app/cbl/PGMA.cbl")
    near, far = _stub("PGMB", "app/cbl/PGMB.cbl"), _stub("PGMB", "old/x/y/FAR.cbl")
    assert _links(a, far, near) == [("possible", "PGMA.cbl", "PGMB.cbl")]
    assert _links(a, near, certain=(("app/cbl/PGMA.cbl", "app/cbl/PGMB.cbl"),)) == []


def test_a_program_links_to_its_screens() -> None:
    bms = "MENUSET  DFHMSD TYPE=&SYSPARM,MODE=INOUT\nMENUMAP  DFHMDI SIZE=(24,80)\n"
    screen = {"path": "bms/MENU.bms", "lang_id": "bms", "screen_fields": extract_boundary("bms", bms)["screen_fields"]}
    send = "           EXEC CICS SEND MAP('MENUMAP') MAPSET('{}') END-EXEC.\n"
    assert _links(_program("PGMA", "", send.format("MENUSET")), screen) == [("screen", "PGMA.cbl", "MENU.bms")]
    assert _links(_program("PGMA", "", send.format("GONESET")), screen) == []
    own_name = "           EXEC CICS SEND MAP('MENUSET') END-EXEC.\n"  # no MAPSET: the map's name is the mapset's
    assert _links(_program("PGMA", "", own_name), screen) == [("screen", "PGMA.cbl", "MENU.bms")]


def test_a_deck_links_to_the_programs_it_defines() -> None:
    text = "DEFINE TRANSACTION(AA00) GROUP(G) PROGRAM(PGMA)\nDEFINE PROGRAM(PGMB) GROUP(G)\nDEFINE PROGRAM(DFHX) GROUP(G)\n"
    b = extract_boundary("csd", text)
    deck = {"path": "csd/APP.csd", "lang_id": "csd", "transaction_defs": b["transactions"]}
    deck["csd_resources"] = b["csd_resources"]
    assert _links(deck, _stub("PGMA"), _stub("PGMB")) == [
        ("csd", "APP.csd", "PGMA.cbl"),
        ("csd", "APP.csd", "PGMB.cbl"),
    ]
