"""#11114: DBB epscsmrd left "refused by design" (owner, 2026-12-15); the hand-written pages must not say it is refused."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import ladder_exclusions as lx  # noqa: E402


def test_epscsmrd_is_not_excluded_from_the_ladder():
    assert not [k for k in lx.EXCLUSIONS if k[1] == "epscsmrd.cbl"]


def test_estate_page_does_not_call_epscsmrd_refused():
    text = (ROOT / "docs" / "language_status" / "estate4_dbb_mortgage.md").read_text(encoding="utf-8")
    assert "EPSCSMRD is refused" not in text
    assert "EPSCSMRD has no case" not in text
    assert "assumed" in text.lower()


def test_port_blockers_ledger_does_not_leave_epscsmrd_refused_by_design():
    text = (ROOT / "tests" / "cobol_mainframe" / "port_blockers.json").read_text(encoding="utf-8")
    assert "epscsmrd stays L0 (refused by design)" not in text
