"""Status fields no 88 names: an enum from the literals the code moves and tests (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


def _program(name: str, storage: list[str], *code: str) -> str:
    return _cobol(
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {name}.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *storage,
        "01 OUT-AREA PIC X(10).",
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        *(f"    {c}" for c in code),
        "    GOBACK.",
    )


STATUS = _cobol(
    "01 REPLY-AREA.",
    "   05 RA-CODE   PIC XX.",
    "   05 RA-FLAG   PIC X.",
    "   05 RA-COUNT  PIC 9(2).",
)


def _plan(tmp_path: Path, *programs: str, copy: str = STATUS) -> dict:
    files = {"cpy/REPLY.cpy": copy}
    for i, text in enumerate(programs):
        files[f"cbl/P{i}.cbl"] = text
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    plan, _ = SD.seed(tmp_path)
    (rec,) = [r for r in plan["records"] if r["copybook"].endswith("REPLY.cpy")]
    return {f["cobol"]: f for f in rec["fields"]}


def _prog(*code: str) -> str:
    return _program("P", ["COPY REPLY."], *code)


def test_a_field_only_moved_and_compared_with_literals_is_an_enum(tmp_path):
    fields = _plan(
        tmp_path,
        _prog(
            "MOVE '00' TO RA-CODE",
            "MOVE '04' TO RA-CODE",
            "IF RA-CODE = '08' OR RA-CODE NOT = '12'",
            "   MOVE 'x' TO OUT-AREA",
            "END-IF",
        ),
    )
    enum = fields["RA-CODE"]["enum"]
    assert enum["source"] == "literals"
    assert [(c["java"], c["values"]) for c in enum["constants"]] == [
        ("V_00", ["'00'"]), ("V_04", ["'04'"]), ("V_08", ["'08'"]), ("V_12", ["'12'"]),
    ]  # fmt: skip
    assert enum["java"] == "ReplyAreaCode" or enum["java"].endswith("Code")
    assert "open" not in enum
    assert "literal_uses" not in fields["RA-CODE"]


def test_evaluate_when_literals_and_a_numeric_field(tmp_path):
    fields = _plan(
        tmp_path,
        _prog(
            "MOVE 1 TO RA-COUNT",
            "EVALUATE RA-COUNT",
            "   WHEN 2 MOVE 'a' TO OUT-AREA",
            "   WHEN OTHER CONTINUE",
            "END-EVALUATE",
        ),
    )
    assert [c["values"] for c in fields["RA-COUNT"]["enum"]["constants"]] == [["1"], ["2"]]


def test_the_value_clause_counts(tmp_path):
    copy = _cobol("01 REPLY-AREA.", "   05 RA-CODE PIC XX VALUE '00'.", "   05 RA-FLAG PIC X.")
    fields = _plan(tmp_path, _prog("MOVE '04' TO RA-CODE"), copy=copy)
    assert [c["values"] for c in fields["RA-CODE"]["enum"]["constants"]] == [["'00'"], ["'04'"]]


@pytest.mark.parametrize(
    "use",
    [
        "MOVE RA-CODE TO OUT-AREA",
        "DISPLAY RA-CODE",
        "MOVE RA-CODE OF REPLY-AREA TO OUT-AREA",
        "STRING RA-CODE DELIMITED BY SIZE INTO OUT-AREA",
        "CALL 'SUB' USING RA-CODE",
        "MOVE RA-CODE(1:1) TO OUT-AREA",
        "IF RA-CODE > '05' MOVE 'x' TO OUT-AREA END-IF",
        "IF RA-CODE = OUT-AREA MOVE 'x' TO OUT-AREA END-IF",
        "MOVE OUT-AREA TO RA-CODE",
        "EVALUATE RA-CODE WHEN '09' THRU '10' CONTINUE END-EVALUATE",
        "PERFORM UNTIL RA-CODE = '99' CONTINUE END-PERFORM",
    ],
)
def test_any_other_use_refuses_the_field_with_a_reason(tmp_path, use):
    fields = _plan(tmp_path, _prog("MOVE '00' TO RA-CODE", "MOVE '04' TO RA-CODE", use))
    f = fields["RA-CODE"]
    assert "enum" not in f
    assert f["enum_refused"]


def test_a_single_literal_is_not_an_enum_and_an_88_field_keeps_its_88s(tmp_path):
    fields = _plan(tmp_path, _prog("MOVE '00' TO RA-CODE"))
    assert "enum" not in fields["RA-CODE"]
    assert "enum_refused" not in fields["RA-CODE"]
    copy = _cobol("01 REPLY-AREA.", "   05 RA-CODE PIC X.", "      88 RA-OK VALUE 'A'.", "   05 RA-FLAG PIC X.")
    fields = _plan(tmp_path, _prog("MOVE 'B' TO RA-CODE"), copy=copy)
    assert fields["RA-CODE"]["enum"].get("source") != "literals"


def test_a_group_named_whole_keeps_it_but_open(tmp_path):
    fields = _plan(tmp_path, _prog("MOVE '00' TO RA-CODE", "MOVE '04' TO RA-CODE", "MOVE OUT-AREA TO REPLY-AREA"))
    assert fields["RA-CODE"]["enum"]["open"] is True


def test_every_program_of_a_shared_record_must_qualify_and_values_are_the_union(tmp_path):
    a = _prog("MOVE '00' TO RA-CODE")
    b = _prog("MOVE '04' TO RA-CODE")
    fields = _plan(tmp_path, a, b)
    assert [c["values"] for c in fields["RA-CODE"]["enum"]["constants"]] == [["'00'"], ["'04'"]]
    c = _prog("MOVE RA-CODE TO OUT-AREA")
    fields = _plan(tmp_path / "second", a, b, c)
    assert "enum" not in fields["RA-CODE"]
    assert "other than" in fields["RA-CODE"]["enum_refused"]


def test_redefines_occurs_and_a_repeated_name_are_refused(tmp_path):
    copy = _cobol(
        "01 REPLY-AREA.",
        "   05 RA-CODE PIC XX.",
        "   05 RA-ALIAS REDEFINES RA-CODE PIC 99.",
        "   05 RA-TAB PIC X OCCURS 3.",
    )
    fields = _plan(tmp_path, _prog("MOVE '00' TO RA-CODE", "MOVE '04' TO RA-CODE", "MOVE 'a' TO RA-TAB(1)"), copy=copy)
    assert "enum" not in fields["RA-CODE"]
    assert "enum" not in fields["RA-TAB"]


def test_a_rerun_is_identical_and_a_reviewed_name_wins(tmp_path):
    import json

    code = _prog("MOVE '00' TO RA-CODE", "MOVE '04' TO RA-CODE")
    _plan(tmp_path, code)
    plan1, gloss1 = SD.seed(tmp_path)
    plan2, _ = SD.seed(tmp_path, previous=gloss1)
    assert json.dumps(plan1, sort_keys=True) == json.dumps(plan2, sort_keys=True)
    key = next(k for k in gloss1["names"] if k.endswith("RA-CODE#enum"))
    gloss1["names"][key].update({"java": "ReturnCode", "reviewed": True})
    plan3, _ = SD.seed(tmp_path, previous=gloss1)
    (rec,) = [r for r in plan3["records"] if r["copybook"].endswith("REPLY.cpy")]
    assert {f["cobol"]: f for f in rec["fields"]}["RA-CODE"]["enum"]["java"] == "ReturnCode"


def test_the_prompt_says_the_values_come_from_the_code(tmp_path):
    _plan(tmp_path, _prog("MOVE '00' TO RA-CODE", "MOVE '04' TO RA-CODE"))
    plan, _ = SD.seed(tmp_path)
    text = SD.prompt_section(plan, ["cbl/P0.cbl"])
    assert "no 88: the values are the literals" in text


def test_message_text_and_blank_padded_values_are_not_status_codes(tmp_path):
    fields = _plan(tmp_path, _prog("MOVE 'NO COMMAREA RECEIVED' TO RA-CODE", "MOVE 'ok' TO RA-CODE"))
    assert "enum" not in fields["RA-CODE"]
    assert "text" in fields["RA-CODE"]["enum_refused"]
