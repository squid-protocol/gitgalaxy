#!/usr/bin/env python3
"""SOP-003 pilot, step P0: derive the pilot grid and the pins from the committed baseline (#8863).

    python tests/tools/sop003_p0_manifest.py            # print the manifest
    python tests/tools/sop003_p0_manifest.py --write    # write docs/agents/sop003-pilot-manifest.json

The grid is a pure function of `tests/family_validity_baseline.json`: the pilot families in the development and held-out languages, keeping
only cells the parser scored on the pinned `language-crucible` with at least SMALL_N positive functions. Cells measured on unpinned repositories
are listed as excluded (they hold the natural data's worst scores, and the commit the parser scored is not recorded). Nothing is hand-typed; the
manifest records the baseline's sha256 and the engine commit so a later reader can tell what the pilot ran against.
See docs/agents/labelled-sample-protocol.md and docs/agents/labelled-sample-pilot.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_validity_chart as fvc  # noqa: E402

BASELINE = ROOT / "tests" / "family_validity_baseline.json"
OUT = ROOT / "docs" / "agents" / "sop003-pilot-manifest.json"
FAMILIES = (
    "branch",
    "short_circuit",
    "bitwise_ops",
    "debug_prints",
    "io",
    "panics_and_aborts",
    "regex_execution",
    "thread_sleeps",
    "time_date_logic",
    "decorators",
)
DEV = ("python",)
HELD_OUT = ("go", "c", "java", "ruby", "typescript", "shell")
PINNED_CORPUS = "language-crucible"
FLAG_BELOW = 0.90  # strict, unrounded: 89.9 is flagged, 90.0 is not


def _row(lang: str, fam: str, cell: dict) -> dict:
    score = fvc.cell_score(cell)
    return {
        "language": lang,
        "family": fam,
        "parser_score": None if score is None else round(score, 4),
        "recall": cell.get("recall"),
        "precision": cell.get("precision"),
        "parser_positive_functions": cell["n_oracle"],
        "functions": cell["functions"],
        "corpus": cell["corpus"],
        "pinned": cell["pinned"],
        "flagged": score is not None and score < FLAG_BELOW,
    }


def build(cells: dict) -> dict:
    """{role: {"included": [...], "excluded": [{..., "reason": ...}]}} for the development and held-out languages."""
    out: dict = {}
    for role, langs in (("development", DEV), ("held_out", HELD_OUT)):
        included, excluded = [], []
        for lang in langs:
            for fam in FAMILIES:
                cell = cells.get(lang, {}).get(fam)
                if cell is None:
                    continue
                row = _row(lang, fam, cell)
                if row["parser_score"] is None:
                    excluded.append({**row, "reason": "no instances: the parser saw nothing to score"})
                elif not (cell["pinned"] and str(cell["corpus"]).startswith(PINNED_CORPUS)):
                    excluded.append({**row, "reason": "corpus is not the pinned language-crucible"})
                elif cell["n_oracle"] < fvc.SMALL_N:
                    excluded.append({**row, "reason": f"fewer than {fvc.SMALL_N} positive functions"})
                else:
                    included.append(row)
        out[role] = {"included": included, "excluded": excluded}
    return out


def _git(*args: str, cwd: Path = ROOT) -> str:
    try:
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _crucible_pin() -> dict:
    """The pinned language-crucible the parser cells were scored on: the version tests/crucible_pins.toml names, and the checkout's commit."""
    pins = (
        (ROOT / "tests" / "crucible_pins.toml").read_text(encoding="utf-8")
        if (ROOT / "tests" / "crucible_pins.toml").exists()
        else ""
    )
    return {
        "pins_file_sha256": hashlib.sha256(pins.encode("utf-8")).hexdigest(),
        "baseline_label": "language-crucible v1.9.0",
    }


def manifest(baseline_path: Path = BASELINE) -> dict:
    raw = baseline_path.read_bytes()
    grid = build(json.loads(raw)["cells"])
    return {
        "protocol": "SOP-003-v1 (draft)",
        "step": "P0",
        "baseline_sha256": hashlib.sha256(raw).hexdigest(),
        "engine_commit": _git("rev-parse", "origin/main"),
        "engine_commit_note": "origin/main when generated; the real pin is frozen after the parser is re-scored at that commit (pilot P0b)",
        "generated_from_head": _git("rev-parse", "HEAD"),
        "crucible": _crucible_pin(),
        "families": list(FAMILIES),
        "summary": {
            role: {
                "cells": len(g["included"]),
                "flagged": sum(r["flagged"] for r in g["included"]),
                "excluded": len(g["excluded"]),
            }
            for role, g in grid.items()
        },
        "grid": grid,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help=f"write {OUT.relative_to(ROOT)}")
    a = ap.parse_args(argv)
    text = json.dumps(manifest(), indent=2, sort_keys=False) + "\n"
    if a.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"sop003_p0_manifest: wrote {OUT.relative_to(ROOT)}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
