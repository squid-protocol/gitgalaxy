"""The SOP-003 pilot grid is derived from the baseline by rule, not typed by hand (#8863)."""

from __future__ import annotations

import json

import sop003_p0_manifest as m


def _cell(recall, precision, n=50, corpus="language-crucible v1.9.0", pinned=True, status="ok"):
    return {
        "recall": recall,
        "precision": precision,
        "status": status,
        "n_oracle": n,
        "n_family": n,
        "functions": 100,
        "corpus": corpus,
        "pinned": pinned,
    }


CELLS = {
    "python": {
        "io": _cell(1.0, 0.797),  # flagged
        "panics_and_aborts": _cell(1.0, 0.899),  # 89.9: flagged, not rounded up to 90
        "branch": _cell(0.99, 0.99),
        "thread_sleeps": _cell(1.0, 1.0, n=9),  # too few positives
        "decorators": _cell(None, None, n=0, status="no-instances"),
    },
    "go": {"regex_execution": _cell(0.93, 1.0, corpus="prometheus", pinned=False), "branch": _cell(1.0, 1.0)},
    "kotlin": {"branch": _cell(0.1, 0.1)},  # not a pilot language
}


def test_grid_keeps_only_pinned_scored_cells_with_enough_positives():
    g = m.build(CELLS)
    dev = {(r["language"], r["family"]) for r in g["development"]["included"]}
    assert dev == {("python", "io"), ("python", "panics_and_aborts"), ("python", "branch")}
    held = {(r["language"], r["family"]) for r in g["held_out"]["included"]}
    assert held == {("go", "branch")}


def test_flag_is_strictly_below_ninety_unrounded():
    g = m.build(CELLS)
    flagged = {r["family"] for r in g["development"]["included"] if r["flagged"]}
    assert flagged == {"io", "panics_and_aborts"}


def test_every_excluded_cell_says_why():
    g = m.build(CELLS)
    reasons = {
        (r["language"], r["family"]): r["reason"] for r in g["development"]["excluded"] + g["held_out"]["excluded"]
    }
    assert "fewer than 10" in reasons[("python", "thread_sleeps")]
    assert "no instances" in reasons[("python", "decorators")]
    assert "not the pinned" in reasons[("go", "regex_execution")]
    assert all(lang != "kotlin" for lang, _ in reasons)


def test_manifest_records_the_pins(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"cells": CELLS}), encoding="utf-8")
    out = m.manifest(p)
    assert len(out["baseline_sha256"]) == 64 and out["engine_commit"]
    assert out["summary"]["development"] == {"cells": 3, "flagged": 2, "excluded": 2}
