"""#10922: the COBOL lines behind a proof's first difference, one test per shape of difference."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cobol_source_line as csl  # noqa: E402

pytest.importorskip("tree_sitter_language_pack")


def _cobol(path: Path, *lines: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"       {ln}\n" for ln in lines), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def estate(tmp_path_factory) -> list[tuple[Path, list[Path]]]:
    root = tmp_path_factory.mktemp("estate")
    _cobol(
        root / "cpy/OUTREC.cpy",
        "01  OUT-REC.",
        "    05 OUT-AMT          PIC 9(4)V99.",
        "    05 OUT-NAME         PIC X(8).",
        "    05 OUT-DATE.",
        "       10 OUT-YEAR      PIC 9(4).",
        "    05 OUT-FLAG         PIC X.",
        "       88 OUT-DONE      VALUE 'Y'.",
        "    05 OUT-NEVER        PIC X.",
    )
    _cobol(root / "cpy/MOVES.cpy", "    MOVE 'COPIED' TO OUT-NAME.")
    main = _cobol(
        root / "cbl/MAIN.cbl",
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. MAIN.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        "01  WS-DATE              PIC 9(4).",
        "01  WS-ID                PIC 9(6).",
        "01  MAPO.",
        "    05 ACCTO             PIC X(6).",
        "COPY OUTREC.",
        "PROCEDURE DIVISION.",
        "100-FILL.",
        "    MOVE WS-DATE TO OUT-AMT",
        "    MOVE 25.00 TO OUT-AMT",
        "    IF WS-ID > 0",
        "        MOVE WS-DATE TO OUT-DATE",
        "        SET OUT-DONE TO TRUE",
        "    END-IF",
        "    MOVE WS-ID TO ACCTO.",
        "200-COPIED.",
        "    COPY MOVES.",
        "300-SHOW.",
        "    DISPLAY 'TOTAL '",
        "    DISPLAY 'TOTAL AMOUNT:' OUT-AMT",
        "    MOVE 8 TO RETURN-CODE",
        "    CALL 'CEE3ABD'.",
        "400-CICS.",
        "    EXEC CICS SEND MAP('M1') FROM(MAPO)",
        "    END-EXEC",
        "    EXEC CICS SEND TEXT FROM(OUT-NAME) END-EXEC",
        "    EXEC CICS ASKTIME",
        "        ABSTIME(WS-ID)",
        "    END-EXEC",
        "    EXEC CICS RETURN TRANSID('AAAA') END-EXEC.",
    )
    return [(main, [root / "cpy"])]


def _find(estate, field: str, cobol: object = "x", **more: object) -> list[str]:
    return csl.locate(estate, {"where": "main run", "field": field, "cobol": cobol, "java": "y", **more})


def test_a_field_names_the_statements_that_set_it_the_matching_literal_first(estate):
    assert _find(estate, "OUT-AMT", "25.00") == [
        "COBOL sets it at MAIN.cbl:13 (100-FILL): MOVE 25.00 TO OUT-AMT",
        "COBOL sets it at MAIN.cbl:12 (100-FILL): MOVE WS-DATE TO OUT-AMT",
    ]


@pytest.mark.parametrize("field", ["commarea.OUT-AMT", "commarea.dto.outAmt", "LK-AREA.OUT-AMT", "OUT-AMT(2)"])
def test_every_spelling_of_a_field_is_found(estate, field):
    assert "MAIN.cbl:12" in _find(estate, field)[0]


@pytest.mark.parametrize("field", ["screen.ACCT", "subfields.ACCT"])
def test_a_screen_field_is_its_symbolic_map_item(estate, field):
    assert "MOVE WS-ID TO ACCTO" in _find(estate, field)[0]


def test_a_statement_in_a_copy_member_names_the_member(estate):
    assert _find(estate, "OUT-NAME") == ["COBOL sets it at MOVES.cpy:1 (200-COPIED): MOVE 'COPIED' TO OUT-NAME"]


def test_a_condition_name_sets_its_item_inside_an_if(estate):
    assert "SET OUT-DONE TO TRUE" in _find(estate, "OUT-FLAG")[0]


def test_a_field_set_only_through_its_group_says_so(estate):
    (line,) = _find(estate, "OUT-YEAR")
    assert line.startswith("COBOL sets OUT-DATE, which holds OUT-YEAR, at MAIN.cbl:15")


def test_a_field_no_statement_sets_names_its_declaration(estate):
    (line,) = _find(estate, "OUT-NEVER")
    assert line.startswith("COBOL declares it at OUTREC.cpy:8: 05 OUT-NEVER")


def test_an_exec_block_sets_what_it_returns(estate):
    assert "MAIN.cbl:30 (400-CICS): EXEC CICS ASKTIME" in _find(estate, "WS-ID")[0]


def test_a_display_line_names_the_display_with_the_longest_literal(estate):
    (line,) = _find(estate, "(line)", "TOTAL AMOUNT:000100")
    assert "MAIN.cbl:23 (300-SHOW): DISPLAY 'TOTAL AMOUNT:'" in line


def test_abend_and_return_code(estate):
    assert "CALL 'CEE3ABD'" in _find(estate, "ABEND", "U0999")[0]
    assert "MOVE 8 TO RETURN-CODE" in _find(estate, "RETURN-CODE", 8)[0]


def test_a_cics_event_names_the_statement_of_its_kind(estate):
    assert "SEND MAP('M1')" in _find(estate, "map", "M1", kind="SEND-MAP")[0]
    assert "SEND TEXT" in _find(estate, "text", kind="SEND-TEXT")[0]
    assert "RETURN TRANSID" in _find(estate, "transid", kind="RETURN")[0]
    assert "RETURN TRANSID" in _find(estate, "(event)", "RETURN")[0]


@pytest.mark.parametrize("field", ["(record)", "(record length)", "(run)", "(events)", "FILLER@20", "NO-SUCH-ITEM"])
def test_a_difference_with_no_field_says_so(estate, field):
    (line,) = _find(estate, field)
    assert line.startswith("COBOL line: not located (")


def test_a_member_two_directories_hold_is_read_from_the_first(tmp_path):
    for d, value in (("one", "FIRST"), ("two", "SECOND")):
        _cobol(tmp_path / d / "SET.cpy", f"    MOVE '{value}' TO WS-X.")
    main = _cobol(
        tmp_path / "cbl/DUP.cbl",
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. DUP.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        "01  WS-X    PIC X(6).",
        "PROCEDURE DIVISION.",
        "100-SET.",
        "    COPY SET.",
    )
    (line,) = _find([(main, [tmp_path / "one", tmp_path / "two"])], "WS-X")
    assert line == "COBOL sets it at SET.cpy:1 (100-SET): MOVE 'FIRST' TO WS-X"


def test_a_program_that_cannot_be_read_says_why_and_the_next_one_is_still_searched(estate, tmp_path):
    missing = (tmp_path / "gone.cbl", [])
    (line,) = _find([missing], "OUT-AMT")
    assert line.startswith("COBOL line: not located (gone.cbl:")
    assert "MAIN.cbl:12" in _find([missing, *estate], "OUT-AMT")[0]
