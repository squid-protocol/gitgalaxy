"""#11114: the LE recovery-point shapes the model leaves refused are reached by no burned program.

The input class: every `CALL 'CEE3SRP'` and `SERVICE LABEL` of the burned DBB MortgageApplication COBOL. The ASSUMED
model
(register L8, assumption 20) takes the pair at the top level of a paragraph or section, or one level inside an
`IF` / `EVALUATE`; a point two levels deep, an unpaired `SERVICE LABEL` or `CEE3SRP`, a dynamic CEE3SRP and the other
shapes listed in L8 stay refused by name. This pins that no burned source needs them and that both burned points lower
without refusal. It asserts the shape under test, never a count.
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


def _sources() -> list[Path]:
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    return sorted(SRC.glob("*.cbl"))


def test_every_cee3srp_is_a_literal_call_directly_followed_by_its_service_label():
    seen = 0
    for path in _sources():
        text = " ".join(_code(path).upper().split())
        assert len(re.findall(r"\bSERVICE LABEL\b", text)) == len(re.findall(r"CALL 'CEE3SRP'", text)), path.name
        assert not re.search(r"\bCALL\s+(?!')[A-Z0-9-]*SRP", text), path.name  # no dynamic CEE3SRP
        for m in re.finditer(r"CALL 'CEE3SRP'", text):
            seen += 1
            assert re.match(r"CALL 'CEE3SRP' USING [A-Z0-9-]+ [A-Z0-9-]+ SERVICE LABEL\b", text[m.start() :]), (
                path.name,
                text[m.start() : m.start() + 80],
            )  # a token that is named (not OMITTED), and the label right after
    assert seen, "no CEE3SRP found: the corpus layout moved"


def test_both_burned_recovery_points_lower_without_refusal():
    """EPSCSMRI's stands in a `WHEN` arm of XML-HANDLER's EVALUATE (one level inside); EPSCSMRO's is at the top level
    of its MAINLINE SECTION. Each unit lowers to a resume paragraph, so neither is refused."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import bll as B
    from gitgalaxy.tools.cobol_to_java.det.source import expand, logical_lines

    path = SRC / "epscsmrd.cbl"
    if not path.is_file():
        pytest.skip("epscsmrd.cbl is not available")
    lines = expand(logical_lines(read_source(path).text.splitlines(), "x"), [])
    for name in ("EPSCSMRI", "EPSCSMRO"):
        at = next(i for i, ln in enumerate(lines) if re.search(rf"PROGRAM-ID\.\s+'?{name}\b", ln.text.upper()))
        end = next(i for i in range(at, len(lines)) if re.search(rf"END\s+PROGRAM\s+'?{name}\b", lines[i].text.upper()))
        unit = lines[at - 1 : end + 1]
        plan = B.plan(unit, [], "x")  # raises Refused for a shape the model does not cover
        out = "\n".join(t for i, ln in enumerate(unit) for t in plan.edits.get(i, [ln.text]))
        assert B.LE_LABEL in out, name
