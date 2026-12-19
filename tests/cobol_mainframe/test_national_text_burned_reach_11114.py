"""#11114: the national text of the burned DBB MortgageApplication is one PIC N item, used by the three X86 statements.

The input class: every national item (PIC N / USAGE NATIONAL) and every use of XML-NTEXT / FUNCTION DISPLAY-OF in the
burned COBOL. The ASSUMED model (register X86) takes one elementary `PIC N USAGE NATIONAL` item as the receiver of
MOVE SPACE or MOVE XML-NTEXT and the argument of FUNCTION DISPLAY-OF; every other use is refused by name. This pins that
the only burned user is epscsmrd's EPSCSMRI, that it declares exactly that shape, and that its unit translates with no
national hole. It asserts the shape under test, never a count.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pytest

from gitgalaxy.core.source_text import read_source

REPO = Path(__file__).resolve().parents[2]
CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or REPO / ".mainframe_corpora")
SRC = CORPORA / "dbb-mortgage-application" / "zBuilder" / "MortgageApplication" / "cobol"


def _code(path: Path) -> str:
    lines = read_source(path).text.splitlines()
    return "\n".join(ln[6:72] for ln in lines if len(ln) > 6 and ln[6] not in "*/")


def _sources() -> dict[str, str]:
    if not SRC.is_dir():
        pytest.skip("the dbb-mortgage-application corpus is not available (GITGALAXY_MAINFRAME_CORPORA)")
    paths = [*sorted(SRC.glob("*.cbl")), *sorted(SRC.glob("*.cpy"))]
    return {p.name: " ".join(_code(p).upper().split()) for p in paths}


_NATIONAL_ITEM = re.compile(r"\b\d+ ([A-Z0-9-]+)\s+(?:PIC(?:TURE)?(?: IS)? +N\b[^.]*|[^.]*USAGE(?: IS)? NATIONAL)\.")


def test_only_epscsmrd_declares_a_national_item_and_it_is_the_one_character_shape():
    found = {name: _NATIONAL_ITEM.findall(text) for name, text in _sources().items()}
    found = {name: items for name, items in found.items() if items}
    assert found, "no national item found: the corpus layout moved"
    assert set(found) == {"epscsmrd.cbl"}, found
    for name, text in _sources().items():
        for m in re.finditer(r"\b\d+ [A-Z0-9-]+\s+PIC(?:TURE)?(?: IS)? +N\b([^.]*)\.", text):
            assert re.fullmatch(r" USAGE(?: IS)? NATIONAL", m.group(1)), (name, m.group(0))


def test_every_burned_use_is_a_move_or_display_of_argument():
    """XML-NTEXT is only moved; the national item is only the target of those moves and the DISPLAY-OF argument."""
    for name, text in _sources().items():
        for m in re.finditer(r"XML-NTEXT", text):
            tail = text[max(0, m.start() - 30) : m.end() + 30]
            assert re.search(r"MOVE XML-NTEXT TO XML-NAT-CHAR|FUNCTION LENGTH \(XML-NTEXT\)", tail), (name, tail)
        for m in re.finditer(r"XML-NAT-CHAR", text):
            tail = text[max(0, m.start() - 40) : m.end() + 30]
            assert re.search(
                r"MOVE SPACE TO XML-NAT-CHAR|MOVE XML-NTEXT TO XML-NAT-CHAR|DISPLAY-OF \(XML-NAT-CHAR\)|"
                r"1 XML-NAT-CHAR PIC N USAGE NATIONAL",
                tail,
            ), (name, tail)
        for m in re.finditer(r"DISPLAY-OF\s*\(([^)]*)\)", text):
            assert m.group(1).strip() == "XML-NAT-CHAR", (name, m.group(0))


@pytest.mark.slow(reason="#11114: translates every sibling program of epscsmrd's source")
def test_the_burned_national_user_translates_with_no_national_hole():
    pytest.importorskip("tree_sitter_language_pack")
    import sys

    sys.path.insert(0, str(REPO / "tests" / "tools"))
    import support_matrix as sm

    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = SRC / "epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    project = Path(tempfile.mkdtemp(prefix="t11114n")) / "project"
    (project / "src/main/java/t/service").mkdir(parents=True)
    for unit in (None, "EPSCSMRI"):
        kw = {"unit": unit} if unit else {}
        holes = P.translate(src, [], "public class EpscsmrdService {\n}\n", "t", None, project, **kw).stats["holes"]
        assert not [h for h in holes if "no service of its own" in h], (unit, holes)
        for h in holes:
            ids = [e["id"] for e in sm.classify(h.split(": ", 1)[-1], sm.load_map())]
            assert "national-text" not in ids, (unit, h)
