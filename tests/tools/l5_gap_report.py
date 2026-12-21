#!/usr/bin/env python3
"""Which cases carry open `harness-gap` / `case-gap` ledger entries, and which of them are nonetheless L5.

#11662 checklist item 4. The det-mutation ledgers (tests/equivalence/det_mutation_survivors/<case>.json) record a
verdict per survivor. Three of them are *accounted* (det_mutation.ACCOUNTED: `equivalent`, `unreachable`,
`undefined-by-ibm`); the other two, `harness-gap` and `case-gap`, say in their own text that the work is open. A
live survivor holding one of those is unaccounted, so it already holds the case below L5 -- the ladder handles it.

What the ladder does not see: a ledger is a superset of the run's live survivors and nothing removes an entry when
its mutant leaves the sample. `det_mutation.account()` walks the *entry's* `survived` list, so a gap entry whose
mutant is no longer a live survivor is never read, and the case can reach L5 with that gap entry still on file.
This report finds those by joining each ledger against its tests/equivalence/det_mutation/<case>.json entry and
bucketing every gap entry by where its mutant now is:

    live       still in the entry's `survived`: unaccounted, already holds the case below L5
    killed     now in the entry's `killed`: the gap really was closed, and the ledger entry is stale bookkeeping
               (det_mutation: "a `case-gap` / `harness-gap` entry is the gap closed: its entry is simply removed")
    stillborn  now in the entry's `stillborn`: javac refused the mutant, so no run can judge it
    gone       in none of them: the mutant is not in the current sample at all. Whether the weakness it named
               still exists in today's port is unrecorded -- this is the bucket the ladder is blind to.

    python tests/tools/l5_gap_report.py                  # every case holding gap entries, worst first
    python tests/tools/l5_gap_report.py --l5-only        # only the cases that are L5 *and* hold gap entries
    python tests/tools/l5_gap_report.py --json           # machine-readable
    python tests/tools/l5_gap_report.py --ids CASE       # the gap entries of one case, bucket by bucket
    python tests/tools/l5_gap_report.py --prefix mortgage-

Not the same view as tests/tools/harness_gap_rollup.py (#11415 / #11664), which groups `harness-gap` survivors by
*cause* to make a harness backlog. This one is keyed to the ladder, counts `case-gap` too, and is about whether a
recorded gap is still being measured at all.

L6 is a *proposal* (#11662), not a rung: this report names the cases a rung like it would catch and says which of
them are only stale bookkeeping, so the ruling can be made on the numbers. It asserts no level of its own.

Read-only: it reads the two committed ledger directories and writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SURVIVORS = REPO_ROOT / "tests" / "equivalence" / "det_mutation_survivors"
ENTRIES = REPO_ROOT / "tests" / "equivalence" / "det_mutation"
GAP_VERDICTS = ("harness-gap", "case-gap")
BUCKETS = ("live", "killed", "stillborn", "gone")
# The buckets whose gap entries are not being measured by any current run: a case can be L5 while holding them.
UNMEASURED = ("killed", "stillborn", "gone")


def _ids(entry: dict[str, Any], key: str) -> set[str]:
    """The mutant ids of one of an entry's result lists (they hold dicts; tolerate bare ids)."""
    return {x["id"] if isinstance(x, dict) else x for x in entry.get(key) or []}


def bucket_of(mutant_id: str, entry: dict[str, Any]) -> str:
    """Where the current run leaves this mutant: live / killed / stillborn, else gone (not in the sample)."""
    for bucket, key in (("live", "survived"), ("killed", "killed"), ("stillborn", "stillborn")):
        if mutant_id in _ids(entry, key):
            return bucket
    return "gone"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _entry_of(entries_dir: Path, case: str) -> dict[str, Any]:
    """The case's det_mutation entry body, or {} when it has none."""
    path = entries_dir / f"{case}.json"
    if not path.is_file():
        return {}
    return _load(path).get("entry") or {}


def _default_measured(case: str) -> dict[str, Any] | None:
    """det_mutation's own l5 / current for the case: the single source of truth, never recomputed here."""
    sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))
    import det_mutation  # noqa: PLC0415

    return det_mutation.measured(case)


def collect(
    survivors_dir: Path | None = None,
    entries_dir: Path | None = None,
    prefix: str = "",
    measured: Callable[[str], dict[str, Any] | None] | None = None,
) -> list[dict[str, Any]]:
    """One row per case holding gap entries: its buckets, its gap verdict split, and det_mutation's l5 / current.

    `measured` is injectable so the tests need no committed case; it defaults to `det_mutation.measured`.
    """
    survivors_dir = survivors_dir or SURVIVORS
    entries_dir = entries_dir or ENTRIES
    measured = measured or _default_measured

    rows: list[dict[str, Any]] = []
    for path in sorted(survivors_dir.glob("*.json")):
        case = _load(path).get("case", path.stem)
        if not case.startswith(prefix):
            continue
        gaps = [s for s in _load(path).get("survivors", []) if s.get("verdict") in GAP_VERDICTS]
        if not gaps:
            continue
        entry = _entry_of(entries_dir, case)
        m = measured(case) or {}
        counts = dict.fromkeys(BUCKETS, 0)
        ids: dict[str, list[dict[str, Any]]] = {b: [] for b in BUCKETS}
        for s in gaps:
            b = bucket_of(s.get("id"), entry) if entry else "gone"
            counts[b] += 1
            ids[b].append({"id": s.get("id"), "verdict": s.get("verdict"), "line": s.get("line")})
        rows.append(
            {
                "case": case,
                "has_entry": bool(entry),
                "l5": bool(m.get("l5")),
                "current": bool(m.get("current")),
                "at_l5": bool(m.get("l5") and m.get("current")),  # what evidence_report.level_of actually requires
                "gaps": len(gaps),
                "harness_gap": sum(s.get("verdict") == "harness-gap" for s in gaps),
                "case_gap": sum(s.get("verdict") == "case-gap" for s in gaps),
                **counts,
                "unmeasured": sum(counts[b] for b in UNMEASURED),
                "ids": ids,
            }
        )
    rows.sort(key=lambda r: (not r["at_l5"], -r["gaps"], r["case"]))
    return rows


def render_table(rows: list[dict[str, Any]]) -> str:
    at_l5 = [r for r in rows if r["at_l5"]]
    lines = [
        f"{sum(r['gaps'] for r in rows)} open `harness-gap` / `case-gap` ledger entries in {len(rows)} cases; "
        f"{len(at_l5)} of those cases are at L5 anyway, holding {sum(r['gaps'] for r in at_l5)} of the entries.",
        "",
        "| case | L5 | gaps | harness / case | live | killed | stillborn | gone |",
        "|---|:-:|---:|---|---:|---:|---:|---:|",
    ]
    lines += [
        f"| `{r['case']}` | {'yes' if r['at_l5'] else 'no'} | {r['gaps']} | "
        f"{r['harness_gap']} / {r['case_gap']} | {r['live']} | {r['killed']} | {r['stillborn']} | {r['gone']} |"
        for r in rows
    ]
    lines += [
        "",
        "`live` entries already hold their case below L5. On a case that is at L5, every gap entry is "
        "`killed` (closed for real: delete the stale entry), `stillborn` (unjudgeable), or `gone` (the mutant "
        "left the sample and nothing re-checked the weakness).",
    ]
    return "\n".join(lines)


def render_ids(row: dict[str, Any]) -> str:
    out = [f"{row['case']}: {row['gaps']} gap entries (L5: {'yes' if row['at_l5'] else 'no'})"]
    for b in BUCKETS:
        entries = row["ids"][b]
        if not entries:
            continue
        out.append(f"  {b} ({len(entries)}):")
        out += [f"    {e['id']} {e['verdict']} line {e['line']}" for e in entries]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--prefix", default="", help="only cases whose name starts with this (default: every case)")
    ap.add_argument("--survivors-dir", type=Path, default=None, help="override the survivors directory")
    ap.add_argument("--entries-dir", type=Path, default=None, help="override the det_mutation directory")
    ap.add_argument("--l5-only", action="store_true", help="only the cases that are at L5 and hold gap entries")
    ap.add_argument("--ids", metavar="CASE", help="list one case's gap entries, bucket by bucket")
    ap.add_argument("--json", action="store_true", help="print the rows as JSON")
    args = ap.parse_args(argv)

    rows = collect(args.survivors_dir, args.entries_dir, args.prefix)
    if args.l5_only:
        rows = [r for r in rows if r["at_l5"]]
    if args.ids:
        match = [r for r in rows if r["case"] == args.ids]
        if not match:
            print(f"no case named {args.ids} holds gap entries", file=sys.stderr)
            return 1
        print(render_ids(match[0]))
    elif args.json:
        print(json.dumps({"prefix": args.prefix, "cases": rows}, indent=1))
    else:
        print(render_table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
