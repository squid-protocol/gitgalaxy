"""#11114: DBB epscsmrd's LE handler token record (`address-of-record`) translates on the real source, no hole.

The input class: every unit of the burned DBB `epscsmrd.cbl` that takes `ADDRESS OF` a record: the main program's
`SET TOKEN TO ADDRESS OF ERROR-RESPONSE` (a record with no LINKAGE storage of its own, handed to CEEHDLR as the handler
token) and the handler program's `SET ADDRESS OF ERROR-RESPONSE TO TOKEN`. Each translates onto the ASSUMED L8 model
(`DetMvs.addressOf` / `setAddressOfItem`, register L8: the handle is no z/OS address) and owns no hole that
`refusal_map.json` maps to `address-of-record`. The synthetic shapes still refused by name are pinned in
test_det_epscsmrd_holes_5106.py; this asserts the real source only, never a count.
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

PKG = "t"
SRC = (
    Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
)
# the units that name ERROR-RESPONSE: the registering main program and the handler program
UNITS = (None, "EPSCSMRF")


def _translate(unit: str | None):
    pytest.importorskip("tree_sitter_language_pack")
    if not SRC.is_file():
        pytest.skip("no dbb-mortgage-application corpus (GITGALAXY_MAINFRAME_CORPORA)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    project = Path(tempfile.mkdtemp(prefix="t11114tok")) / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    return P.translate(
        SRC, [], "public class EpscsmrdService {\n}\n", PKG, None, project, **({"unit": unit} if unit else {})
    )


@pytest.mark.slow(reason="#11114: translates the real epscsmrd as two units")
@pytest.mark.parametrize("unit", UNITS)
def test_no_unit_of_the_real_epscsmrd_owns_an_address_of_record_hole(unit):
    holes = _translate(unit).stats["holes"]
    owned = [h for h in holes if "address-of-record" in [e["id"] for e in sm.classify(h, sm.load_map())]]
    assert owned == [], owned
    assert not [h for h in holes if re.search(r"ADDRESS OF ERROR-RESPONSE", h)], holes
