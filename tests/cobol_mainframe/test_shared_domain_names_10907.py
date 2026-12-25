"""A computed class name says which record it is: no bare `Area`, no `ErrorMsg2` for a program's own record (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


def _cics(program: str, storage: list[str], area: str) -> str:
    return _cobol(
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {program}.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *storage,
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        "    EXEC CICS WRITEQ TD QUEUE('CSMT')",
        f"         FROM({area})",
        "    END-EXEC",
        "    GOBACK.",
    )


def _seed(tmp_path: Path, programs: dict, copybooks: dict | None = None, previous: dict | None = None) -> tuple:
    files = {f"cpy/{n}.cpy": _cobol(*lines) for n, lines in (copybooks or {}).items()}
    files.update({f"cbl/{n.lower()}.cbl": _cics(n, *p) for n, p in programs.items()})
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    plan, glossary = SD.seed(tmp_path, previous=previous)
    assert not plan["unreadable"]
    return plan, glossary


def _names(plan: dict) -> list[str]:
    return sorted(r["java"] for r in plan["records"])


def _group(name: str, *items: str) -> list[str]:
    return [f"01 {name}.", *(f"   03 {i}." for i in items)]


ERR_A = _group("ERROR-MSG", "ERR-DATE PIC X(8)", "ERR-TEXT PIC X(40)")
ERR_B = _group("ERROR-MSG", "ERR-DATE PIC X(8)", "ERR-CODE PIC 9(4)", "ERR-TEXT PIC X(40)")


def test_records_of_one_name_are_told_apart_by_their_program(tmp_path):
    plan, _ = _seed(tmp_path, {"PROGA": (ERR_A, "ERROR-MSG"), "PROGB": (ERR_B, "ERROR-MSG")})
    assert _names(plan) == ["ProgaErrorMsg", "ProgbErrorMsg"]


def test_a_copybook_record_keeps_the_name_and_the_program_s_is_qualified(tmp_path):
    copybooks = {"ERR": _group("ERROR-MSG", "ERR-ID PIC X(4)", "ERR-LEN PIC 9(4)")}
    programs = {"PROGA": (["COPY ERR."], "ERROR-MSG"), "PROGB": (ERR_B, "ERROR-MSG")}
    plan, _ = _seed(tmp_path, programs, copybooks)
    assert _names(plan) == ["ErrorMsg", "ProgbErrorMsg"]


def test_a_name_only_one_record_has_is_not_qualified(tmp_path):
    plan, _ = _seed(tmp_path, {"PROGA": (ERR_A, "ERROR-MSG")})
    assert _names(plan) == ["ErrorMsg"]


@pytest.mark.parametrize("word", ["AREA", "DATA", "KEY", "MSG", "REC", "RECORD"])
def test_a_generic_word_alone_is_no_name(word):
    assert SD._class_name(f"CA-{word}", "CA-") not in ("Area", "Data", "Key", "Msg", "Rec", "Record")


def test_a_word_that_names_something_still_loses_the_prefix():
    assert SD._class_name("CA-CUSTOMER", "CA-") == "Customer"


def test_two_areas_of_one_generic_name(tmp_path):
    one = _group("CA-AREA", "CA-NUM PIC X(10)", "CA-NAME PIC X(5)")
    two = _group("CA-AREA", "CA-TYPE PIC X", "CA-NUM PIC X(10)")
    plan, _ = _seed(tmp_path, {"PROGA": (one, "CA-AREA"), "PROGB": (two, "CA-AREA")})
    assert _names(plan) == ["ProgaCaArea", "ProgbCaArea"]


def test_an_earlier_glossary_name_wins(tmp_path):
    previous = {"names": {"cbl/proga.cbl/ERROR-MSG": {"java": "AuditLine", "kind": "class", "status": "reviewed"}}}
    programs = {"PROGA": (ERR_A, "ERROR-MSG"), "PROGB": (ERR_B, "ERROR-MSG")}
    plan, _ = _seed(tmp_path, programs, previous=previous)
    assert _names(plan) == ["AuditLine", "ProgbErrorMsg"]
