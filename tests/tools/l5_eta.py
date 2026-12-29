#!/usr/bin/env python3
"""How long until L5: PRs and calendar days to account for the open det-mutation survivors (#11660, item 5).

It re-measures the backlog from the ledgers on every run (no translate, no z3, no mutation run) and divides it by the
throughput of survivor PRs already merged (CALIBRATION). The answer is a range with a ceiling, not a date to promise,
and every output carries the assumptions behind it.

    python tests/tools/det_mutation.py fetch        # the published runs, not on main
    python tests/tools/l5_eta.py
    python tests/tools/cluster_worklist.py --work DIR --json --out WORK.json     # optional: what the facts pass settles
    python tests/tools/mutant_file_report.py --json --out FILES.json             # optional: which programs are stale
    python tests/tools/l5_eta.py --worklist WORK.json --mutant-files FILES.json

The work is split three ways:

    facts    a facts pass settles it with no new code (only known from `--worklist`)
    fix      low to high: the rest at the best and at the worst yield of a merged fix PR
    ceiling  one PR per open shape, for the case where no fix settles more than its own shape

Read-only: writes nothing but `--out`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import cluster_catalog as cc  # noqa: E402
import cluster_worklist as cw  # noqa: E402
import det_mutation as dm  # noqa: E402

FORMAT = "survivor-l5-eta/1"
# (kind, survivors settled, PRs, the PRs): merged 2026-12-20..21. A later measurement belongs here.
CALIBRATION: tuple[tuple[str, int, int, str], ...] = (
    ("facts", 830, 2, "#11621, #11623"),
    ("fix", 799, 1, "#11644"),
    ("fix", 144, 1, "#11639"),
)
PRS_PER_DAY = 2.0  # the four PRs above over those two days
SHARES = (50, 80)
ASSUMPTIONS = (
    "This is survivor accounting (L5), not the mutation kill rate.",
    "Counts are re-measured each run and can grow (a translator change, a wider corpus, new mutants).",
    "Yields come from a few PRs on large recurring shapes. None was measured on a shape with one survivor.",
    "The default rate is a two-day burst of those PRs, not a sustained rate: the calendar is likely optimistic.",
    "A program with no mutation run has no survivors here, so its work is not in the estimate.",
    "Orphaned gap entries also hold a program at L4 and are not counted (`l5_gap_report.py` lists them).",
)


def yields(kind: str) -> list[float]:
    """Survivors per PR of each calibration row of one kind."""
    return [survivors / prs for k, survivors, prs, _ in CALIBRATION if k == kind]


def cells_for(share: int, sizes: list[int], total: int) -> int | None:
    """How many of the largest cells hold `share` percent of `total`; None when all of them hold less."""
    held = 0
    for count, size in enumerate(sorted(sizes, reverse=True), 1):
        held += size
        if held * 100 >= total * share:
            return count
    return None


def when(prs: int, rate: float, today: datetime.date) -> dict[str, Any]:
    days = math.ceil(prs / rate)
    return {"prs": prs, "days": days, "date": (today + datetime.timedelta(days=days)).isoformat()}


def estimate(
    catalog: dict[str, Any],
    today: datetime.date,
    rate: float = PRS_PER_DAY,
    worklist: dict[str, Any] | None = None,
    mutant_files: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The estimate for the backlog `catalog` holds now; the other two reports only refine and caveat it."""
    totals = catalog["totals"]
    open_ = totals["open"]
    cells = {c["id"]: c["open"] for c in catalog["cells"] if c["open"]}
    measured = {c["id"]: c for c in (worklist or {}).get("cells", [])}
    # The worklist can be older than the ledgers, so it never settles more than is open now.
    auto = min(worklist["totals"]["auto"], open_) if worklist else 0
    rest = open_ - auto
    facts_prs = math.ceil(auto / max(yields("facts")))
    sizes = [min(measured[i]["fix"], n) if i in measured else n for i, n in cells.items()]
    shapes = min(rest, sum(size > 0 for size in sizes) + totals["uncataloged_open"])
    low = min(math.ceil(rest / max(yields("fix"))), shapes)
    high = min(math.ceil(rest / min(yields("fix"))), shapes)
    files = None
    if mutant_files:
        every = next(t for t in mutant_files["totals"] if t["estate"] == "all")
        files = {k: every.get(k) for k in ("programs", "unaccounted", "stale", "drifted", "not-measured")}
    return {
        "format": FORMAT,
        "date": today.isoformat(),
        "prs_per_day": rate,
        "backlog": {
            "open": open_,
            "facts": auto if worklist else None,
            "fix": rest,
            "cells": len(cells),
            "small_shapes_open": totals["uncataloged_open"],
            "unmeasured": worklist["totals"]["unmeasured"] if worklist else None,
            "worklist_open": worklist["totals"]["open"] if worklist else None,
            "worklist_measured": worklist.get("measured") if worklist else None,
        },
        "facts_prs": facts_prs,
        "low": when(facts_prs + low, rate, today),
        "high": when(facts_prs + high, rate, today),
        "ceiling": when(facts_prs + shapes, rate, today),
        "top_cells": {str(share): cells_for(share, sizes, rest) if rest else 0 for share in SHARES},
        "mutant_files": files,
        "calibration": [dict(zip(("kind", "survivors", "prs", "source"), row, strict=True)) for row in CALIBRATION],
        "assumptions": list(ASSUMPTIONS),
    }


def render(doc: dict[str, Any]) -> str:
    b = doc["backlog"]
    lines = ["# Time to L5", "", f"As of {doc['date']}, at {doc['prs_per_day']:g} PRs a day.", ""]
    lines += ["| estimate | PRs | days | date |", "|---|---:|---:|---|"]
    lines += [f"| {k} | {doc[k]['prs']} | {doc[k]['days']} | {doc[k]['date']} |" for k in ("low", "high", "ceiling")]
    lines += ["", "## Backlog", ""]
    lines.append(f"- {b['open']} open survivors: {b['cells']} recurring cells have some, and ")
    lines[-1] += f"{b['small_shapes_open']} are alone in their shape."
    if b["facts"] is None:
        lines.append("- No worklist given: what the facts pass would settle is unknown and counted as fix work.")
    else:
        lines.append(f"- {b['facts']} need only a facts pass ({doc['facts_prs']} PRs, in every row above); ")
        lines[-1] += f"{b['fix']} need a fix or an attack."
        lines.append(f"- Worklist: {b['worklist_measured'] or 'date unknown'}, over {b['worklist_open']} open ")
        lines[-1] += f"survivors, {b['unmeasured']} of them not measured (counted as fix work)."
    for share, count in doc["top_cells"].items():
        held = f"the top {count} cells hold it" if count is not None else "all the cells together hold less"
        lines.append(f"- {share}% of the fix work: {held}.")
    files = doc["mutant_files"]
    if files:
        n = {k: "unknown" if v is None else v for k, v in files.items()}
        lines.append(
            f"- Mutants-per-file report (as published, may be older): {n['unaccounted']} unaccounted across {n['programs']} programs; "
        )
        lines[-1] += f"{n['stale']} stale, {n['drifted']} drifted, {n['not-measured']} not measured."
    lines += ["", "## Calibration", ""]
    lines += [
        f"- {c['kind']}: {c['survivors']} survivors in {c['prs']} PR(s), {c['source']}" for c in doc["calibration"]
    ]
    lines += ["", "## Assumptions", ""]
    lines += [f"- {a}" for a in doc["assumptions"]]
    return "\n".join(lines) + "\n"


def read_input(path: Path, ok: Any, kind: str) -> dict[str, Any]:
    """A report given by path. A wrong or missing file stops the run: it must not silently drop from the estimate."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"l5_eta: cannot read {path}: {e}") from e
    if not (isinstance(doc, dict) and ok(doc)):
        raise SystemExit(f"l5_eta: {path} is not {kind}")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--worklist", type=Path, help="`cluster_worklist.py --json` output, over every case")
    ap.add_argument("--mutant-files", type=Path, help="`mutant_file_report.py --json` output")
    ap.add_argument("--prs-per-day", type=float, default=PRS_PER_DAY, help="default: %(default)s")
    ap.add_argument("--today", type=datetime.date.fromisoformat, help="YYYY-MM-DD (default: today, UTC)")
    ap.add_argument("--json", action="store_true", help="the estimate as JSON")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    if not 0 < args.prs_per_day < math.inf:
        print("l5_eta: --prs-per-day must be a number above 0", file=sys.stderr)
        return 1
    ledger = dm.load()
    if not ledger:  # a failed fetch must not read as "nothing left"
        print("l5_eta: no ledger: run `det_mutation.py fetch` first", file=sys.stderr)
        return 1
    worklist = mutant_files = None
    if args.worklist:
        worklist = read_input(args.worklist, lambda d: d.get("format") == cw.FORMAT, f"a {cw.FORMAT} file")
    if args.mutant_files:
        mutant_files = read_input(
            args.mutant_files,
            lambda d: any(t.get("estate") == "all" for t in d.get("totals", []) if isinstance(t, dict)),
            "a mutant_file_report.py --json file",
        )
    doc = estimate(
        cc.catalog(ledger, dm.load_survivors()),
        args.today or datetime.datetime.now(tz=datetime.timezone.utc).date(),
        args.prs_per_day,
        worklist,
        mutant_files,
    )
    text = json.dumps(doc, indent=1) + "\n" if args.json else render(doc)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
