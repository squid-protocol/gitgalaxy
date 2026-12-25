"""#11114: GETMAIN without INITIMG is issued by exactly two burned statements, both in DBB epscsmrd.

The input class: every `EXEC CICS GETMAIN` of the burned DBB MortgageApplication COBOL. The ASSUMED model (register
X47, assumption 5) runs a GETMAIN with no INITIMG as a stand-in zero fill (`CicsTask.getmainUndefined`); a valid length
through `CicsTask.getmain(.., -1)` and the oracle stub stay refused by name. This pins that the only burned users of
the shape are epscsmrd's two work-area allocations, that none carries INITIMG, and that every one is the plain
`SET FLENGTH` form with its block bound by `SET ADDRESS OF`. It asserts the shape under test, never a count.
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


def _code(path: Path) -> str:
    lines = read_source(path).text.splitlines()
    return "\n".join(ln[6:72] for ln in lines if len(ln) > 6 and ln[6] not in "*/")


def _getmains() -> list[tuple[str, str]]:
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    found: list[tuple[str, str]] = []
    for path in sorted(SRC.glob("*.cbl")):
        text = " ".join(_code(path).upper().split())
        found.extend((path.name, m.group(1).strip()) for m in re.finditer(r"EXEC CICS GETMAIN\b(.*?)END-EXEC", text))
    return found


def test_only_epscsmrd_issues_a_getmain_and_none_carries_initimg():
    found = _getmains()
    assert found, "no GETMAIN found: the corpus layout moved"
    assert {name for name, _ in found} == {"epscsmrd.cbl"}
    for name, body in found:
        assert "INITIMG" not in body, (name, body)


def test_every_burned_getmain_is_the_set_flength_form():
    """No SHARED, NOSUSPEND, USERDATAKEY or fixed LENGTH operand: only `SET(ptr) FLENGTH(item)`."""
    for name, body in _getmains():
        assert re.fullmatch(r"SET\([A-Z0-9-]+\) FLENGTH\([A-Z0-9-]+\)", body), (name, body)


def test_each_burned_block_is_bound_by_set_address_of():
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    text = " ".join(_code(SRC / "epscsmrd.cbl").upper().split())
    n_getmain = len(re.findall(r"EXEC CICS GETMAIN\b", text))
    n_bound = len(
        re.findall(r"EXEC CICS GETMAIN SET\(([A-Z0-9-]+)\)[^.]*?END-EXEC SET ADDRESS OF [A-Z0-9-]+ TO \1\b", text)
    )
    assert n_getmain == n_bound


def test_the_recorded_rule_matches_the_runtime():
    """The decision (stand-in zero fill, ASSUMED, no L2+) is the same in the register, the refusal map and the code."""
    import json

    x47 = (REPO / "docs/language_status/register/X47.md").read_text(encoding="utf-8")
    assert "stand-in zero fill, ASSUMED" in x47 and "no L2+ level rests on it" in x47
    entries = {e["id"]: e for e in json.loads((REPO / "docs/language_status/refusal_map.json").read_text())["entries"]}
    note = entries["getmain-initimg"]["note"]
    assert "zero bytes" in note and "ASSUMED" in note and "no L2+" in note
    storage = (REPO / "gitgalaxy/tools/cobol_to_java/cics_task_storage.py").read_text(encoding="utf-8")
    assert "getmainUndefined" in storage and "new byte[(int) length]" in storage
