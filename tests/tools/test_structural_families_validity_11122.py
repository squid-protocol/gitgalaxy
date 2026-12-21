# ruff: noqa: S101
"""#11122 / #11125: the three structural families the archetypes lean on each have a validity row or a recorded decision.

`class_start` and `func_start` are scored for every top-volume language. `structural_boundaries` has no oracle yet: it
waits on an owner ruling (keep narrowed, compute from leaves, or retire; docs/structural_boundaries_decision.md). It is
listed here so the gap is a decision, not an oversight. Scoring or retiring it makes the entry stale and fails the test.
"""

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "tests" / "family_validity_baseline.json"
BRIEF = REPO / "docs" / "structural_boundaries_decision.md"

TOP_VOLUME = ["c", "cpp", "typescript", "javascript", "python", "java", "csharp", "kotlin", "rust", "php", "go"]
SCORED = ("class_start", "func_start")
AWAITING_RULING = {"structural_boundaries": BRIEF}


def _cells():
    return json.loads(BASELINE.read_text(encoding="utf-8"))["cells"]


def test_scored_families_have_a_cell_in_every_top_volume_language():
    cells = _cells()
    for lang in TOP_VOLUME:
        for family in SCORED:
            cell = cells[lang].get(family)
            assert cell is not None, f"{lang} has no {family} cell"
            assert cell["status"] != "no-instances", f"{lang} {family} measured nothing"


def test_family_awaiting_a_ruling_has_no_cell_and_a_brief():
    cells = _cells()
    for family, brief in AWAITING_RULING.items():
        scored_in = [lang for lang, row in cells.items() if family in row]
        assert not scored_in, f"{family} is scored in {scored_in}: drop it from AWAITING_RULING"
        assert brief.is_file(), f"no decision brief for {family}"
        assert "owner ruling" in brief.read_text(encoding="utf-8")
