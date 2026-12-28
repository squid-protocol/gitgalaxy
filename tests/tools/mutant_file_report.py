#!/usr/bin/env python3
"""Mutants per file: one row per program of every estate's published evidence report (#11660, item 1).

Each `report.json` (`evidence_report.py`, published on the `generated` branch) holds a program's det-mutation numbers,
but nothing joins them to the program's size or lays them out as one sortable table. This does, and nothing else: it
reads the reports, counts each source file's lines in the local corpus checkout, and prints.

    python tests/tools/mutant_file_report.py                    # markdown, most unaccounted survivors first
    python tests/tools/mutant_file_report.py --sort loc         # or any of SORTS
    python tests/tools/mutant_file_report.py --json --out F     # machine-readable, to a file
    python tests/tools/mutant_file_report.py --reports DIR      # DIR/<estate>/report.json instead of `generated`

A row's `state`:

    current       measured, and the report calls the measurement current
    drifted       current, but the report names inputs that differ from the tree since the run
    stale         the port, case or source moved: the numbers are the last measured ones
    not-measured  no det mutation run for the program
    out-of-scope  det mutation is not run for the program's estate (#11407)

A number the report does not carry is blank (`null` in JSON), never 0. LOC is the physical lines of the file in the
checkout under `mainframe_corpus.corpus_root`; it is blank when the file is not there.

Read-only: writes nothing but `--out`.

Evidence Refresh runs it on the reports it has just built (where the corpora are checked out, for LOC) and publishes
`docs/language_status/mutant_files/mutant_files.md` / `.json` to the `generated` branch; read one with
`python tests/tools/generated_branch.py show <path>`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import generated_branch as gb  # noqa: E402
import mainframe_corpus as mc  # noqa: E402

PUBLISHED = "docs/language_status/evidence_report"
MUTATION_COUNTS = ("mutants", "chosen", "killed", "survived", "accounted", "unaccounted")
NUMBERS = ("statements", "loc", *MUTATION_COUNTS)
SORTS = ("unaccounted", "survived", "mutants", "statements", "loc", "program")
STATES = ("current", "drifted", "stale", "not-measured", "out-of-scope")
CAVEATS = (
    "`unaccounted` counts survivors with no accounting verdict (the L5 measure). It is not a mutation kill rate.",
    "`mutants` is the port's whole mutant space; a run judges the `sampled` ones.",
    "Every number is re-read from the latest reports and can grow (a translator change, a wider corpus).",
    "A `stale` row carries its last measured numbers, and the totals include them.",
)


def published_reports(root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """Every estate's report.json on `generated`, read into memory: nothing is written into the tree."""
    tip = gb.fetch_tip(root)
    if not tip:
        return []
    names = gb._git(root, "ls-tree", "-r", "--name-only", tip, "--", PUBLISHED).splitlines()
    out = []
    for name in sorted(n for n in names if n.endswith("/report.json")):
        data = gb.read_at(tip, name, root)
        if data is None:
            raise RuntimeError(f"cannot read {name} at {tip}")
        out.append(json.loads(data.decode("utf-8")))
    return out


def local_reports(directory: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*/report.json"))]


def state_of(mutation: dict[str, Any]) -> str:
    """Which of STATES a program's `mutation` block is."""
    if "survived" not in mutation:
        return "out-of-scope" if str(mutation.get("det_port", "")).startswith("not in scope") else "not-measured"
    if not mutation.get("current"):
        return "stale"
    return "drifted" if mutation.get("drifted") else "current"


def corpus_loc(corpora: Path) -> Callable[[str, str], int | None]:
    """(estate, program) -> physical lines of the source file in the local checkout, or None when it is not there."""
    roots: dict[str, Path] = {}

    def loc(estate: str, program: str) -> int | None:
        if estate not in roots:
            roots[estate] = mc.corpus_root(estate, corpora)
        path = roots[estate] / program
        return len(path.read_bytes().splitlines()) if path.is_file() else None

    return loc


def rows_of(reports: list[dict[str, Any]], loc: Callable[[str, str], int | None]) -> list[dict[str, Any]]:
    rows = []
    for report in reports:
        estate = report["estate"]
        for p in report["programs"]:
            mutation = p.get("mutation") or {}
            rows.append(
                {
                    "estate": estate,
                    "program": p["program"],
                    "state": state_of(mutation),
                    "statements": (p.get("translation") or {}).get("statements"),
                    "loc": loc(estate, p["program"]),
                    **{k: mutation.get(k) for k in MUTATION_COUNTS},
                }
            )
    return rows


def sort_rows(rows: list[dict[str, Any]], by: str = "unaccounted") -> list[dict[str, Any]]:
    """Largest first (by name for `program`); rows with no number go last."""
    named = sorted(rows, key=lambda r: (r["estate"], r["program"]))
    if by == "program":
        return named
    return sorted(named, key=lambda r: (r[by] is None, -(r[by] or 0)))


def totals(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One total per estate and one for all: each number summed over the rows that have it (None when none does)."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["estate"], []).append(row)
    out = []
    for estate, members in [*sorted(groups.items()), ("all", rows)]:
        total: dict[str, Any] = {"estate": estate, "programs": len(members)}
        total.update({s: sum(r["state"] == s for r in members) for s in STATES})
        for key in NUMBERS:
            have = [r[key] for r in members if r[key] is not None]
            total[key] = sum(have) if have else None
        total["loc_missing"] = sum(r["loc"] is None for r in members)
        out.append(total)
    return out


def _cell(value: Any) -> str:
    return "" if value is None else str(value)


def render(rows: list[dict[str, Any]]) -> str:
    sums = totals(rows)
    every = sums[-1]
    heads = ("statements", "LOC", "mutants", "sampled", "killed", "survived", "accounted", "unaccounted")
    lines = ["# Mutants per file", ""]
    lines += [f"- {c}" for c in CAVEATS]
    lines += [
        (
            f"- LOC is counted in the local corpus checkouts; {every['loc_missing']} of {every['programs']} programs "
            "have none."
        ),
        "",
        "## Estates",
        "",
        "| estate | programs | " + " | ".join((*STATES, *heads)) + " |",
        "|---|" + "---:|" * (1 + len(STATES) + len(heads)),
    ]
    lines += [
        f"| {t['estate']} | {t['programs']} | " + " | ".join(_cell(t[k]) for k in (*STATES, *NUMBERS)) + " |"
        for t in sums
    ]
    lines += [
        "",
        "## Programs",
        "",
        "| estate | program | state | " + " | ".join(heads) + " |",
        "|---|---|---|" + "---:|" * len(heads),
    ]
    lines += [
        f"| {r['estate']} | `{r['program']}` | {r['state']} | " + " | ".join(_cell(r[k]) for k in NUMBERS) + " |"
        for r in rows
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--reports", type=Path, help="read DIR/<estate>/report.json instead of the `generated` branch")
    ap.add_argument("--corpora", type=Path, help=f"corpus checkouts (default: ${mc.CACHE_ENV})")
    ap.add_argument("--no-loc", action="store_true", help="do not read the corpora")
    ap.add_argument("--sort", choices=SORTS, default="unaccounted", help="largest first (default: %(default)s)")
    ap.add_argument("--json", action="store_true", help="print rows and totals as JSON")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    reports = local_reports(args.reports) if args.reports else published_reports()
    if not reports:
        print(f"no evidence report found in {args.reports or f'the `{gb.BRANCH}` branch'}", file=sys.stderr)
        return 1
    loc = (lambda _e, _p: None) if args.no_loc else corpus_loc(args.corpora or mc.cache_root())
    rows = sort_rows(rows_of(reports, loc), args.sort)
    text = json.dumps({"rows": rows, "totals": totals(rows)}, indent=1) + "\n" if args.json else render(rows)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
