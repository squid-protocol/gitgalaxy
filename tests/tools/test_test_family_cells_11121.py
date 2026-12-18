"""#11121: every language with a `test` parser oracle keeps a measured, healthy `test` cell.

Reads the committed validity baseline only (no tree-sitter), so a refresh that turns one of these cells red,
drops it or leaves it unmeasured fails here before the grid is read.
"""

import json
from pathlib import Path

import pytest

BASELINE = Path(__file__).resolve().parents[1] / "family_validity_baseline.json"
FLOOR = 0.8
# Languages whose `test` family has a parser oracle (family_oracle*.py): item 1 of #11121 and its siblings.
TEST_ORACLE_LANGUAGES = (
    "python",
    "javascript",
    "typescript",
    "go",
    "java",
    "rust",
    "kotlin",
    "csharp",
    "php",
    "ruby",
    "swift",
    "cpp",
    "c",
    "shell",
)


@pytest.fixture(scope="module")
def cells():
    return json.loads(BASELINE.read_text(encoding="utf-8"))["cells"]


@pytest.mark.parametrize("lang", TEST_ORACLE_LANGUAGES)
def test_the_test_cell_is_measured_and_above_the_floor(cells, lang):
    cell = cells.get(lang, {}).get("test")
    assert cell is not None, f"{lang} has no `test` cell"
    assert cell["status"] == "ok", (lang, cell)
    assert cell["recall"] >= FLOOR, (lang, "recall", cell["recall"])
    assert cell["precision"] >= FLOOR, (lang, "precision", cell["precision"])
    assert cell["n_oracle"] > 0, (lang, "an oracle that found no site proves nothing")
