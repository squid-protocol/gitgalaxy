"""#11114: the LE condition-handling shapes the model leaves refused are reached by no burned program.

The input class: every `CALL` of an LE condition service in the burned DBB MortgageApplication COBOL. The ASSUMED model
(register L8) covers a literal CALL of each service; a dynamic CALL through a written item, a resume into an XML PARSE
processing procedure and similar shapes stay refused by name. This pins that no burned source needs them, so the
checklist item closes with those shapes listed as sibling gaps. It asserts the shape under test, never a count.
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

LE_SERVICES = {"CEEHDLR", "CEEHDLU", "CEESGL", "CEENCOD", "CEEMRCE", "CEE3SRP", "CEEMGET", "CEEMSG", "CEECMI"}
CALL_RE = re.compile(r"\bCALL\s+('[^']*'|\"[^\"]*\"|[A-Za-z][A-Za-z0-9-]*)", re.IGNORECASE)


def _code(path: Path) -> str:
    lines = read_source(path).text.splitlines()
    return "\n".join(ln[6:72] for ln in lines if len(ln) > 6 and ln[6] not in "*/")


def _sources() -> list[Path]:
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    return sorted(SRC.glob("*.cbl"))


def test_every_le_condition_call_in_a_burned_program_is_a_literal_call():
    seen = 0
    for path in _sources():
        for target in CALL_RE.findall(_code(path)):
            name = target.strip("'\"").upper()
            if target[0] in "'\"":
                seen += name in LE_SERVICES
            else:
                assert name not in LE_SERVICES, (path.name, target)
    assert seen, "no LE condition CALL found: the corpus layout moved"


def test_no_burned_program_names_an_le_service_in_a_written_item():
    """A `MOVE 'CEEHDLR' TO X` or a service name in a table is the dynamic shape; only a VALUE clause (alias item) is lowered."""
    for path in _sources():
        code = _code(path)
        for svc in LE_SERVICES:
            for m in re.finditer(rf"\bMOVE\s+'{svc}'", code, re.IGNORECASE):
                raise AssertionError((path.name, code[m.start() : m.end() + 30]))


def test_every_condition_the_program_signals_is_signalled_with_its_handler_unregistered():
    """The recovery point is set inside the XML PARSE processing procedure; a CEEMRCE resume into it after the parse ended
    would need a handler still registered at a CEESGL made after the parse. Each `PERFORM SIGNAL-CONDITION` of epscsmrd
    follows an unregister (the ON EXCEPTION branch, after the parse, included) or is the parameter check (MSGNO 294) that
    runs before REGISTER-EXCEPTION-HANDLER, so the handler never sees one."""
    code = (
        _code(SRC / "epscsmrd.cbl")
        if (SRC / "epscsmrd.cbl").is_file()
        else pytest.skip("epscsmrd.cbl is not available")
    )
    lines = [ln.strip().upper() for ln in code.splitlines() if ln.strip()]
    sites = [i for i, ln in enumerate(lines) if ln == "PERFORM SIGNAL-CONDITION"]
    assert sites, "no PERFORM SIGNAL-CONDITION found: the corpus layout moved"
    for i in sites:
        assert lines[i - 1] in ("PERFORM UNREGISTER-EXCEPTION-HANDLER", "MOVE 294 TO MSGNO"), (i, lines[i - 1])
