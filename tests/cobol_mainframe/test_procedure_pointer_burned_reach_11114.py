"""#11114: the procedure-pointer and address-of-record shapes the model leaves refused are reached by no burned program.

The input class: every `SET ... TO ENTRY` and every `ADDRESS OF` operand of a SET in the burned DBB MortgageApplication
COBOL. The ASSUMED model (register L8) takes `SET p TO ENTRY 'SIBLING'` where p reaches only CEEHDLR / CEEHDLU, and a
WORKING-STORAGE 01 record as the handler token; an identifier target, a program outside the source, a pointer used
elsewhere and a subordinate item or table element stay refused by name. This pins that no burned source needs them. It
asserts the shape under test, never a count.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from gitgalaxy.core.source_text import read_source

REPO = Path(__file__).resolve().parents[2]
CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", REPO / ".mainframe_corpora"))
SRC = CORPORA / "dbb-mortgage-application" / "zBuilder" / "MortgageApplication" / "cobol"

ENTRY_RE = re.compile(r"\bSET\s+(\S+)\s+TO\s+ENTRY\s+(\S+)", re.IGNORECASE)
PROGRAM_RE = re.compile(r"\bPROGRAM-ID\.\s+'?([A-Z0-9-]+)'?", re.IGNORECASE)
SET_ADDR_RE = re.compile(r"\bSET\s+(?:ADDRESS\s+OF\s+)?(\S+)\s+TO\s+ADDRESS\s+OF\s+(\S+?)\s*\.?(?=\s|$)", re.IGNORECASE)


def _code(path: Path) -> str:
    lines = read_source(path).text.splitlines()
    return "\n".join(ln[6:72] for ln in lines if len(ln) > 6 and ln[6] not in "*/")


def _sources() -> list[Path]:
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    return sorted(SRC.glob("*.cbl"))


def test_every_set_to_entry_names_a_sibling_program_by_literal():
    seen = 0
    for path in _sources():
        code = _code(path)
        programs = {p.upper() for p in PROGRAM_RE.findall(code)}
        for ptr, target in ENTRY_RE.findall(code):
            seen += 1
            assert target[0] in "'\"", (path.name, ptr, target)  # not an identifier
            assert target.strip("'\".").upper() in programs, (path.name, target)  # not a program outside the source
            assert "(" not in ptr, (path.name, ptr)  # not a subscripted pointer
    assert seen, "no SET TO ENTRY found: the corpus layout moved"


def test_a_procedure_pointer_is_named_only_in_its_declaration_set_to_entry_and_ceehdl_calls():
    for path in _sources():
        code = _code(path)
        for ptr in {p.upper() for p, _ in ENTRY_RE.findall(code)}:
            for m in re.finditer(rf"(?<![A-Z0-9-]){re.escape(ptr)}(?![A-Z0-9-])", code, re.IGNORECASE):
                line = " ".join(code[max(0, m.start() - 40) : m.end() + 60].upper().split())
                ok = (
                    re.fullmatch(rf".*\b(?:1|01)\s+{ptr}\s+PROCEDURE-POINTER\b.*", line)
                    or re.fullmatch(rf".*\bSET\s+{ptr}\s+TO\s+ENTRY\s+'[^']+'.*", line)
                    or re.fullmatch(rf".*\bCALL\s+'CEEHDL[RU]'\s+USING\s+{ptr}\b.*", line)
                )
                assert ok, (path.name, line)


def test_no_address_of_operand_is_a_table_element_and_every_set_address_target_is_a_01_record():
    """A subordinate item as the SOURCE of `ADDRESS OF` is modelled (a windowed item, DetMvs.setAddressOfItem); refused
    by name are a table element and a subordinate item as the `SET ADDRESS OF` TARGET."""
    seen = 0
    for path in _sources():
        code = _code(path)
        level01 = {m.upper() for m in re.findall(r"(?m)^\s*(?:01|1)\s+([A-Z0-9][\w-]*)", code, re.IGNORECASE)}
        for m in SET_ADDR_RE.finditer(code):
            seen += 1
            target, rec = m.group(1).upper(), m.group(2)
            assert "(" not in rec, (path.name, rec)  # not a table element
            if re.match(r"\s*SET\s+ADDRESS\s+OF\b", m.group(0), re.IGNORECASE):
                assert target in level01, (path.name, target)  # not a subordinate item
    assert seen, "no SET ... TO ADDRESS OF found: the corpus layout moved"


def test_the_handler_token_is_a_working_storage_record_of_epscsmrd():
    path = SRC / "epscsmrd.cbl"
    if not path.is_file():
        pytest.skip("epscsmrd.cbl is not available")
    code = _code(path)
    ws = code.upper().split("WORKING-STORAGE SECTION", 1)[1].split("LINKAGE SECTION", 1)[0]
    assert re.search(r"(?m)^\s*1\s+ERROR-RESPONSE\b", ws) or re.search(r"(?m)^\s*01\s+ERROR-RESPONSE\b", ws)
    assert re.search(r"SET\s+TOKEN\s+TO\s+ADDRESS\s+OF\s+ERROR-RESPONSE", code, re.IGNORECASE)
