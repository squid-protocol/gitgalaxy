#!/usr/bin/env python3
"""Survivor cell catalog: a durable number for every recurring det-mutation survivor shape (#11660, item 2).

A *cell* is one normalized (op, before, after) shape -- the one `survivor_attack.py clusters` and `cluster_audit.py`
group by -- with an id that does not change when survivors are re-keyed: `c:` + 8 hex of the shape's sha1, the
checklist convention, except that case is kept (Java is case-sensitive). It reads the ledgers only: no translate, no
Docker, no mutation run.

    python tests/tools/det_mutation.py fetch          # the published runs, not on main
    python tests/tools/cluster_catalog.py             # markdown, most open survivors first
    python tests/tools/cluster_catalog.py --json --previous OLD.json --out NEW.json

A cell's `status`:

    unsolved          survivors are open and none is accounted
    partially-solved  some are accounted, some open
    solved            none open, all accounted
    gone              cataloged before (`--previous`), and no ledger carries the shape now (not called solved:
                      a translator change that re-keys a line does this too)

`open` counts every survivor with no accounting verdict, so a `harness-gap` / `case-gap` one is open (mainframe
evidence policy section 12); `gaps` says how many of `open` those are. A shape enters the catalog at MIN_SIZE
survivors (open plus accounted) and is never dropped once `--previous` holds it. Evidence Refresh publishes the
catalog to the `generated` branch as PUBLISHED, which is the previous one for its next run.

Read-only: writes nothing but `--out`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import det_mutation as dm  # noqa: E402
import survivor_attack as sa  # noqa: E402

PUBLISHED = "docs/language_status/cluster_catalog.json"
FORMAT = "survivor-cell-catalog/1"
MIN_SIZE = 2
SNIPPET = 240  # a LIT mutant of an image fill is thousands of characters; the id is taken over the whole shape
STATUSES = ("unsolved", "partially-solved", "solved", "gone")
# (issue that owns the shape, known mixed difficulty, pattern over "op | before | after"): the first match wins.
# The families of #11612; #11639 found the GOTO guard to split into a label-free part and one that needs real attacks.
FAMILIES: tuple[tuple[int, bool, re.Pattern[str]], ...] = (
    (11612, True, re.compile(r"if \(to >= 0\) return GOTO \| to;")),
    (11612, False, re.compile(r"\binstanceof\b")),
    (11612, False, re.compile(r"Cobol\.swap(?:Trunc|Numproc)\w*\(")),
    (11612, False, re.compile(r"^CON \| .*\bGG_RETURN_CODE\b")),
    (
        11612,
        False,
        re.compile(r"Cobol\.(?:store|move)\(.*fN_EIB|\beibCalen\(|returnTransid\(null, null\)|\bcaBack\.run\(\)"),
    ),
)


def cell_id(key: str) -> str:
    """The id of a shape key (`op | before | after`)."""
    return "c:" + hashlib.sha1(" ".join(key.split()).encode("utf-8"), usedforsecurity=False).hexdigest()[:8]


def family_of(key: str) -> tuple[int | None, bool]:
    """(owning issue, mixed difficulty) of a shape."""
    for issue, mixed, pattern in FAMILIES:
        if pattern.search(key):
            return issue, mixed
    return None, False


def _short(text: str) -> str:
    return text if len(text) <= SNIPPET else text[:SNIPPET] + "..."


def estate_of(case: str) -> str:
    """The corpus the case runs on (`case.json`)."""
    path = dm.CASES / case / "case.json"
    if not path.is_file():
        return "unknown"
    return str(json.loads(path.read_text(encoding="utf-8")).get("corpus") or "unknown")


def shapes(
    ledger: dict[str, dict[str, Any]], stated: dict[str, list[dict[str, Any]]]
) -> dict[str, dict[str, Any]]:  # fmt: skip
    """{id: every survivor of one shape, counted}."""
    out: dict[str, dict[str, Any]] = {}
    for case, entry in sorted(ledger.items()):
        verdicts = {s["id"]: s.get("verdict") for s in stated.get(case, [])}
        for s in entry.get("survived", []):
            op = str(s.get("op", ""))
            before = sa._norm_snippet(str(s.get("before", "")))
            after = sa._norm_snippet(str(s.get("after", "")))
            key = f"{op} | {before} | {after}"
            cell = out.setdefault(cell_id(key), {"key": key, "op": op, "before": before, "after": after, "open": 0,
                                                 "accounted": 0, "gaps": 0, "cases": set()})  # fmt: skip
            if cell["key"] != key:
                raise SystemExit(
                    f"cluster_catalog: two shapes share the id {cell_id(key)}: {cell['key']!r} and {key!r}"
                )
            verdict = verdicts.get(s["id"])
            cell["accounted" if verdict in dm.ACCOUNTED else "open"] += 1
            cell["gaps"] += verdict in dm.GAPS
            cell["cases"].add(case)
    return out


def status_of(open_: int, accounted: int) -> str:
    if open_:
        return "partially-solved" if accounted else "unsolved"
    return "solved" if accounted else "gone"


def catalog(
    ledger: dict[str, dict[str, Any]],
    stated: dict[str, list[dict[str, Any]]],
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The catalog of the ledgers as they are now, keeping every cell `previous` holds."""
    found = shapes(ledger, stated)
    old = {c["id"]: c for c in (previous or {}).get("cells", [])}
    cells = []
    for cid, s in found.items():
        if s["open"] + s["accounted"] < MIN_SIZE and cid not in old:
            continue
        issue, mixed = family_of(s["key"])
        cases = sorted(s["cases"])
        cells.append(
            {
                "id": cid,
                "op": s["op"],
                "before": _short(s["before"]),
                "after": _short(s["after"]),
                "status": status_of(s["open"], s["accounted"]),
                "open": s["open"],
                "accounted": s["accounted"],
                "gaps": s["gaps"],
                "case_count": len(cases),
                "cases": cases,
                "estates": sorted({estate_of(c) for c in cases}),
                "issue": issue,
                "mixed": mixed,
            }
        )
    empty = {"status": "gone", "open": 0, "accounted": 0, "gaps": 0, "case_count": 0, "cases": [], "estates": []}
    cells.extend({**old[cid], **empty} for cid in old.keys() - found.keys())
    cells.sort(key=lambda c: (-c["open"], -c["accounted"], c["id"]))
    rare = [s for cid, s in found.items() if s["open"] + s["accounted"] < MIN_SIZE and cid not in old]
    totals = {
        "cells": len(cells),
        **{status: sum(c["status"] == status for c in cells) for status in STATUSES},
        "open": sum(s["open"] for s in found.values()),
        "accounted": sum(s["accounted"] for s in found.values()),
        "gaps": sum(s["gaps"] for s in found.values()),
        "uncataloged_shapes": len(rare),
        "uncataloged_open": sum(s["open"] for s in rare),
    }
    return {"format": FORMAT, "totals": totals, "cells": cells}


def render(doc: dict[str, Any], limit: int) -> str:
    t = doc["totals"]
    lines = [
        "# Survivor cells",
        "",
        f"- {t['cells']} cells: " + ", ".join(f"{t[s]} {s}" for s in STATUSES) + ".",
        f"- {t['open']} open survivors ({t['gaps']} stated as gaps), {t['accounted']} accounted.",
        f"- {t['uncataloged_open']} of the open ones are in {t['uncataloged_shapes']} shapes too small to catalog.",
        "- Counts are re-measured from the latest runs and can grow.",
        "",
        "| cell | status | open | accounted | cases | estates | issue | op | before | after |",
        "|---|---|---:|---:|---:|---:|---|---|---|---|",
    ]
    for c in doc["cells"][:limit]:
        issue = f"#{c['issue']}{' (mixed)' if c['mixed'] else ''}" if c["issue"] else ""
        before, after = (c[k][:60].replace("|", "\\|") for k in ("before", "after"))
        lines.append(
            f"| [{c['id']}] | {c['status']} | {c['open']} | {c['accounted']} | {c['case_count']} | "
            f"{len(c['estates'])} | {issue} | {c['op']} | `{before}` | `{after}` |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--previous", type=Path, help="an earlier --json output whose cells are kept (absent: none)")
    ap.add_argument("--json", action="store_true", help="the whole catalog as JSON")
    ap.add_argument("--limit", type=int, default=40, help="rows of the markdown table (default: %(default)s)")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    ledger = dm.load()
    if not ledger:  # a failed fetch must not mark every cell gone
        print("cluster_catalog: no ledger: run `det_mutation.py fetch` first", file=sys.stderr)
        return 1
    previous = None
    if args.previous and args.previous.is_file():
        previous = json.loads(args.previous.read_text(encoding="utf-8"))
        if previous.get("format") != FORMAT:
            print(f"cluster_catalog: {args.previous} is not a {FORMAT} file", file=sys.stderr)
            return 1
    doc = catalog(ledger, dm.load_survivors(), previous)
    text = json.dumps(doc, indent=1) + "\n" if args.json else render(doc, args.limit)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
