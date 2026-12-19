"""#11114: DBB epscsmrd's LE recovery points and GETMAINs translate on the real source, no hole.

The input class: every unit of the burned DBB `epscsmrd.cbl`. EPSCSMRI holds a `CALL 'CEE3SRP'` / `SERVICE LABEL` pair
one level inside a `WHEN` arm, EPSCSMRO one at the top level of its MAINLINE SECTION, and the main program issues the
two `EXEC CICS GETMAIN` without INITIMG. Each unit translates onto the ASSUMED L8 / X47 models and owns no hole that
`refusal_map.json` maps to one of the closed LE items (`le-recovery-point`, `getmain-initimg`, `le-condition-handling`,
`procedure-pointer`, `address-of-record`). A unit translated alone keeps holes of other items (a sibling's omitted-item
`ADDRESS OF` test resolves only with its caller), so hole-freedom is not asserted here. The synthetic shapes still refused by
name are pinned in test_det_epscsmrd_holes_5106.py and the leftovers in test_le_recovery_point_burned_reach_11114.py;
this asserts the real source only, never a count.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import support_matrix as sm  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402

PKG = "t"
SRC = (
    Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
)
CLOSED = ("le-recovery-point", "getmain-initimg", "le-condition-handling", "procedure-pointer", "address-of-record")


def _units() -> list[str | None]:
    """The first program (None) and every other PROGRAM-ID of the source, read from it."""
    if not SRC.is_file():
        return [None]
    ids = re.findall(r"PROGRAM-ID\.\s+'?([A-Z0-9-]+)", read_source(SRC).text.upper())
    return [None, *ids[1:]]


def _translate(unit: str | None):
    pytest.importorskip("tree_sitter_language_pack")
    if not SRC.is_file():
        pytest.skip("no dbb-mortgage-application corpus (GITGALAXY_MAINFRAME_CORPORA)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    project = Path(tempfile.mkdtemp(prefix="t11114srp")) / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    return P.translate(
        SRC, [], "public class EpscsmrdService {\n}\n", PKG, None, project, **({"unit": unit} if unit else {})
    )


@pytest.mark.slow(reason="#11114: translates every unit of the real epscsmrd")
@pytest.mark.parametrize("unit", _units(), ids=lambda u: u or "first")
def test_no_unit_of_the_real_epscsmrd_owns_a_closed_le_hole(unit):
    holes = _translate(unit).stats["holes"]
    owned = [h for h in holes if set(CLOSED) & {e["id"] for e in sm.classify(h, sm.load_map())}]
    assert owned == [], owned
    assert not [h for h in holes if re.search(r"SERVICE LABEL|CEE3SRP|GETMAIN", h)], holes
