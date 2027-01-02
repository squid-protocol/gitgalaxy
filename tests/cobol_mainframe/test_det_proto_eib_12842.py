"""Proto `eib` (#12842): the CICS status block's fields as plain Java fields, and the programs that keep its bytes."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

from test_det_typed_signed_eibresp_10822 import STUB, _source

ITEMS = ["01 WS-T PIC X(4).", "01 WS-N PIC 9(7).", "01 WS-P POINTER.", "01 WS-Q PIC X(4)."]
ASK = ["EXEC CICS DELETEQ TS QUEUE('QQ') NOHANDLE END-EXEC"]


def _java(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, switch: str, *body: str) -> str:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    f = tmp_path / "LECALL.cbl"
    f.write_text(_source(ITEMS, [*ASK, *body]), encoding="utf-8")
    return P.translate(f, [], STUB, "com.x", project=tmp_path, typed=True, groups=True, style="structured").java


def test_a_response_is_an_assignment_and_a_plain_test(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, monkeypatch, "eib", "IF EIBRESP NOT = 0 DISPLAY 'BAD' END-IF.")
    assert re.search(r"^ +private long eibresp;", java, re.M)
    assert re.search(r"^ +eibresp = [^;]*;", java, re.M)
    assert "Cobol.store(eibresp" not in java and "Cobol.num(eibresp" not in java


def test_what_no_statement_reads_is_gone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, monkeypatch, "eib", "MOVE EIBTRNID TO WS-T", "DISPLAY WS-T.")
    assert re.search(r"^ +eibtrnid = Cobol\.fit\(task\.transid\(\), 4\);", java, re.M)
    assert not re.search(r"\beib(?:resp2?|time|date|taskn|calen|trmid)\b|s_DFHEIBLK", java)


def test_off_keeps_the_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, monkeypatch, "-eib", "IF EIBRESP NOT = 0 DISPLAY 'BAD' END-IF.")
    assert "Cobol.store(eibresp, " in java and "private long eibresp;" not in java


@pytest.mark.parametrize(
    "statement",
    [
        "EXEC CICS ADDRESS EIB(WS-P) END-EXEC",
        "EXEC CICS ADDRESS EIB (WS-P) END-EXEC",
        "MOVE DFHEIBLK TO WS-Q",
        "CALL 'OTHER' USING DFHEIBLK",
    ],
)
def test_a_program_that_reaches_the_block_keeps_the_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statement: str
) -> None:
    java = _java(tmp_path, monkeypatch, "eib", statement, "IF EIBRESP NOT = 0 DISPLAY 'BAD' END-IF.")
    assert "private long eibresp;" not in java and "private final Field eibresp " in java


def test_fields_whose_bytes_are_no_text_or_number_stay_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, monkeypatch, "eib", "MOVE EIBRCODE(1:4) TO WS-T", "DISPLAY WS-T EIBDS EIBREQID.")
    for name in ("eibrcode", "eibds", "eibreqid"):
        assert f"private final Field {name} " in java


def test_a_field_used_by_its_bytes_goes_back_to_bytes_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = ["ADD 1 TO EIBTASKN", "MOVE EIBTASKN TO WS-N", "DISPLAY WS-N", "IF EIBRESP = 0 DISPLAY 'OK' END-IF."]
    java = _java(tmp_path, monkeypatch, "eib", *body)
    assert "private long eibresp;" in java
    assert re.search(r"eibtaskn = Cobol\.packed\(", java)  # (a program may write one: as any typed item)


@pytest.mark.parametrize("field", ["EIBRESP", "EIBRESP2", "EIBCALEN", "EIBTASKN"])
def test_a_signed_number_that_takes_one_stays_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    monkeypatch.setitem(globals(), "ITEMS", [*ITEMS, "01 WS-S PIC S9(4)."])
    java = _java(tmp_path, monkeypatch, "eib", f"MOVE {field} TO WS-S", "DISPLAY WS-S.")
    assert "BigDecimal wsS" in java and "Field wsS " not in java  # (CICS sets no negative value: no negative zero)


def test_what_a_command_wrote_is_read_back_before_its_response_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(globals(), "ITEMS", [*ITEMS, "01 WS-L PIC S9(4) COMP VALUE 4."])
    read = ["EXEC CICS READQ TS QUEUE('QQ') INTO(WS-T)", "  LENGTH(WS-L) NOHANDLE END-EXEC"]
    java = _java(tmp_path, monkeypatch, "eib", *read, "IF EIBRESP = 0 DISPLAY WS-T WS-L END-IF.")
    assert re.search(r"unpack_wsT\(\);\n(?:\s+unpack_\w+\(\);\n)*\s+eibresp = ", java)
