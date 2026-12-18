# ruff: noqa: S101
"""#11122: the structural_boundaries decision brief names every language it measures, and the rule still counts the mixed vocabulary it describes."""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from gitgalaxy.standards import language_standards as ls  # noqa: E402
from gitgalaxy.standards import signal_contracts as sc  # noqa: E402

BRIEF = REPO / "docs" / "structural_boundaries_decision.md"
LANGS = ["c", "cpp", "csharp", "go", "java", "javascript", "kotlin", "php", "python", "rust", "typescript"]


def test_brief_has_a_row_per_measured_language():
    text = BRIEF.read_text(encoding="utf-8")
    for lang in LANGS:
        assert re.search(rf"^\| {lang} \|", text, re.M), lang


def test_rule_counts_the_vocabulary_the_brief_describes():
    rx = ls.LANGUAGE_DEFINITIONS["python"]["rules"]["structural_boundaries"]
    found = {m.group(0) for m in rx.finditer("def f():\n    return 1\nimport os\n")}
    assert {"def", "return", "import"} <= found  # overlaps func_start and imports, as the brief says


def test_contract_still_declared_so_the_brief_applies():
    assert sc.CONTRACTS["structural_boundaries"].status == "declared"
    assert "structural_boundaries_decision.md" in (REPO / "docs" / "family_levels.md").read_text(encoding="utf-8")
