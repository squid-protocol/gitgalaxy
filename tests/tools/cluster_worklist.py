#!/usr/bin/env python3
"""Which survivor cells the facts pass would settle today, and which to build a fix for first (#11660, items 3 and 4).

A dry run over the cells of `cluster_catalog.py`: it translates each case's port and reads the facts
`survivor_attack.py facts-all --auto-state` would read, and states nothing. Every open survivor (no accounting verdict)
lands in one bucket:

    auto         unstated, a fact settles it, and `det_mutation.py state` would accept the verdict: bookkeeping
    fix          measured and not auto: it needs a built fix or an attack
    unmeasured   its port did not translate, or the Java line the run mutated has moved: never counted as auto

    python tests/tools/det_mutation.py fetch          # the published runs, not on main
    tests/tools/box/heavy-run.sh python tests/tools/cluster_worklist.py --work DIR --out LIST.md

The list is the cells with open survivors, most `fix` first. `--json` gives every cell. A translated port under
`--work` is reused, so start with a fresh directory after a translator change.

Read-only: writes nothing but `--work` and `--out`.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import datetime
import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import cluster_catalog as cc  # noqa: E402
import det_mutation as dm  # noqa: E402
import survivor_attack as sa  # noqa: E402

FORMAT = "survivor-cell-worklist/1"
BUCKETS = ("auto", "fix", "unmeasured")
BOOKKEEPING_ROWS = 20


def moved(port: Path, survivor: dict[str, Any]) -> bool:
    """The port no longer has the run's line where the run had it, so a fact read there would be about other code."""
    path = port / str(survivor.get("file", ""))
    if not path.is_file():
        return True
    lines = path.read_text(encoding="utf-8").splitlines()
    at = int(survivor["line"]) - 1
    return not (0 <= at < len(lines) and lines[at].strip() == str(survivor.get("before", "")).strip())


def refusals(
    case: str, entry: dict[str, Any], triage: dict[str, dict[str, Any]], attempts: dict[str, list[dict[str, Any]]]
) -> list[str]:
    """Why `det_mutation.py state` would refuse this triage. One refusal refuses all of the case's, as it does there."""
    if not triage:
        return []
    out = [
        f"{mid}: {problem}"
        for mid, t in sorted(triage.items())
        for problem in [
            *dm.reason_problems(t["verdict"], t["reason"], entry.get("coverage")),
            *dm.attempt_problems(t["verdict"], attempts.get(mid, []), dm.RULED_UNDEFINED.get((case, mid), (None,))[0]),
        ]
    ]
    lines = {s["id"]: s.get("line") for s in entry.get("survived", [])}
    proposed = {e["id"]: e for e in dm.load_survivors(case=case).get(case, [])}
    for mid, t in triage.items():
        tried = [a.get("result") for a in attempts.get(mid, [])]
        proposed[mid] = {"id": mid, "line": lines.get(mid), "verdict": t["verdict"], "reason": t["reason"],
                         "tried": tried}  # fmt: skip
    return out + dm.template_problems(case, list(proposed.values()), set(triage))


def measure_case(case: str, entry: dict[str, Any], work: Path) -> dict[str, Any]:
    """{"buckets": {id: bucket}, "regap": [stated gaps a fact now settles], "problem": why something was not counted}."""
    stated = dm.stated(case)
    open_ = [s for s in entry.get("survived", []) if stated.get(s["id"], {}).get("verdict") not in dm.ACCOUNTED]
    out: dict[str, Any] = {"buckets": {}, "regap": [], "problem": ""}
    if not open_:
        return out
    try:
        port = sa.det_port(case, work)
        live = [s for s in open_ if not moved(port, s)]
        settled = sa.settle(case, work, live)[0] if live else {}
    except (Exception, SystemExit) as e:  # one unreadable case must not lose the others
        out["buckets"] = {s["id"]: "unmeasured" for s in open_}
        out["problem"] = f"not measured: {type(e).__name__}: {e}"[:200]
        return out
    attempts = {mid: [record] for mid, record in settled.items()}
    triage = sa.facts_triage(live, stated, attempts)
    refused = refusals(case, entry, triage, attempts)
    if refused:
        out["problem"] = f"`state` would refuse all {len(triage)} verdicts: {refused[0]}"[:200]
        triage = {}
    measured = {s["id"] for s in live}
    for s in open_:
        mid = s["id"]
        out["buckets"][mid] = "auto" if mid in triage else "fix" if mid in measured else "unmeasured"
        if mid in stated and settled.get(mid, {}).get("result") in dm.ATTACK_SETTLED:
            out["regap"].append(mid)
    return out


def measure(ledger: dict[str, dict[str, Any]], cases: list[str], work: Path) -> dict[str, dict[str, Any]]:
    """`measure_case` of every case in scope, the ports translated once per corpus."""
    by_corpus: dict[str, list[str]] = collections.defaultdict(list)
    for case in sorted(ledger):
        if not cases or case in cases:
            by_corpus[cc.estate_of(case)].append(case)
    out = {}
    for corpus, members in sorted(by_corpus.items()):
        cwork = work / corpus
        missing = [c for c in members if not (cwork / "det" / c / "port").is_dir()]
        if missing:
            cwork.mkdir(parents=True, exist_ok=True)
            try:
                dm.translate(missing, cwork)
            except subprocess.CalledProcessError as e:  # `det_port` then translates the missing ones one at a time
                print(f"{corpus}: batch translate failed (exit {e.returncode})", file=sys.stderr)
        for case in members:
            out[case] = measure_case(case, ledger[case], cwork)
    return out


@contextlib.contextmanager
def progress_to_stderr() -> Iterator[None]:
    """The translator (a child process) and the facts print progress: stdout is the report's."""
    sys.stdout.flush()
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def effort(cell: dict[str, Any]) -> str:
    """A guess from the split and the spread, not a promise."""
    if not cell["fix"]:
        return "not measured" if cell["unmeasured"] else "facts pass only"
    if cell["mixed"] or cell["auto"]:
        return "mixed: attacks per site"
    if cell["fix_cases"] == 1:
        return "one case: attack"
    return "likely 1 PR"


def worklist(
    ledger: dict[str, dict[str, Any]],
    stated: dict[str, list[dict[str, Any]]],
    measured: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """The cells with open survivors among the measured cases, each split by bucket, most to fix first."""
    scope = {case: entry for case, entry in ledger.items() if case in measured}
    split: dict[str, dict[str, Any]] = collections.defaultdict(
        lambda: {**dict.fromkeys(BUCKETS, 0), "cases": set(), "fix_cases": set()}
    )
    for case, entry in scope.items():
        for s in entry.get("survived", []):
            bucket = measured[case]["buckets"].get(s["id"])
            if bucket is None:
                continue
            key = f"{s.get('op', '')} | {sa._norm_snippet(str(s.get('before', '')))} | "
            row = split[cc.cell_id(key + sa._norm_snippet(str(s.get("after", ""))))]
            row[bucket] += 1
            row["cases"].add(case)
            if bucket == "fix":
                row["fix_cases"].add(case)
    catalog = cc.catalog(scope, stated)
    cells = []
    for c in catalog["cells"]:
        if not c["open"]:
            continue
        row = split[c["id"]]
        cell = {
            **{k: c[k] for k in ("id", "op", "before", "after", "status", "open", "accounted", "issue", "mixed")},
            **{b: row[b] for b in BUCKETS},
            "case_count": len(row["cases"]),
            "fix_cases": len(row["fix_cases"]),
            "estates": sorted({cc.estate_of(case) for case in row["cases"]}),
        }
        cell["effort"] = effort(cell)
        cells.append(cell)
    cells.sort(key=lambda c: (-c["fix"], -c["open"], c["id"]))
    totals = {
        "cells": len(cells),
        "open": catalog["totals"]["open"],
        **{b: sum(row[b] for row in split.values()) for b in BUCKETS},
        "facts_only_cells": sum(c["effort"] == "facts pass only" for c in cells),
        "regap": sum(len(m["regap"]) for m in measured.values()),
        "uncataloged_shapes": catalog["totals"]["uncataloged_shapes"],
        "uncataloged_open": catalog["totals"]["uncataloged_open"],
    }
    problems = {case: m["problem"] for case, m in sorted(measured.items()) if m["problem"]}
    return {"format": FORMAT, "totals": totals, "problems": problems, "cells": cells}


def snippets(before: str, after: str, width: int = 60) -> tuple[str, str]:
    """`width` characters of each side, starting near where they differ, so two long lines do not look the same."""
    first = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b), 0)
    start = first - 20 if first >= width else 0
    lead = "..." if start else ""
    out = [(lead + text[start : start + width]).replace("|", "\\|") for text in (before, after)]
    return out[0], out[1]


def _table(cells: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| cell | fix | auto | unmeasured | cases | estates | effort | issue | op | before | after |",
        "|---|---:|---:|---:|---:|---:|---|---|---|---|---|",
    ]
    for c in cells:
        before, after = snippets(c["before"], c["after"])
        issue = f"#{c['issue']}" if c["issue"] else ""
        lines.append(
            f"| [{c['id']}] | {c['fix']} | {c['auto']} | {c['unmeasured']} | {c['case_count']} | {len(c['estates'])} | "
            f"{c['effort']} | {issue} | {c['op']} | `{before}` | `{after}` |"
        )
    return lines


def render(doc: dict[str, Any], limit: int) -> str:
    t = doc["totals"]
    bookkeeping = sorted((c for c in doc["cells"] if c["auto"]), key=lambda c: (-c["auto"], c["id"]))
    head = f"{doc.get('measured', 'A dry run')}. No verdict was stated. This is a snapshot: regenerate it with "
    head += "`tests/tools/cluster_worklist.py` (see its header)."
    split = f"- {t['open']} open survivors: {t['auto']} the facts pass would settle with no new code, "
    split += f"{t['fix']} need a fix or an attack, {t['unmeasured']} not measured."
    cells = f"- {t['cells']} cells have open survivors; {t['facts_only_cells']} of them need only the facts pass."
    regap = f"- {t['regap']} survivors stated as gaps are now settled by a fact: re-triage them (`auto-state` skips "
    regap += "them)."
    small = f"- {t['uncataloged_open']} of the open ones are in {t['uncataloged_shapes']} shapes too small to "
    small += "catalog; they are in the totals and not in the tables."
    scope = "- This measures survivor accounting (L5), not the mutation kill rate. Counts are re-measured and can grow."
    guess = "- Effort is a guess: `likely 1 PR` is one shape in several cases; `mixed` is a known mixed family or a "
    guess += "shape the facts only partly settle; `one case` has its fix survivors in a single case."
    stale = "- Not measured: the port's line moved since the mutation run (or the case did not translate), so no fact "
    stale += "is read there. A fresh run re-measures them."
    lines = ["# Survivor cell worklist", "", head, "", split, stale, cells, regap, small, scope, guess]
    if not doc.get("solver", True):
        lines.append("- Measured without z3: the solver facts are missing, so `auto` is an undercount.")
    lines += ["", f"## Attack order (top {limit} by `fix`)", "", *_table(doc["cells"][:limit])]
    lines += ["", f"## Bookkeeping (top {BOOKKEEPING_ROWS} by `auto`)", "", *_table(bookkeeping[:BOOKKEEPING_ROWS])]
    if doc["problems"]:
        lines += ["", "## Cases with a problem", ""]
        lines += [f"- {case}: {why}".replace("\n", " ") for case, why in doc["problems"].items()]
    return "\n".join(lines) + "\n"


def stamp() -> str:
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,  # noqa: S603, S607
                         capture_output=True, text=True, check=False).stdout.strip()  # fmt: skip
    return f"Dry run of {datetime.date.today().isoformat()} at commit {sha or 'unknown'}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("cases", nargs="*", help="only these cases (default: every case with a ledger)")
    ap.add_argument("--work", type=Path, required=True, help="where the ports are translated")
    ap.add_argument("--json", action="store_true", help="every cell as JSON")
    ap.add_argument("--limit", type=int, default=100, help="rows of the attack table (default: %(default)s)")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    ap.add_argument("--no-solver", action="store_true", help="measure without z3 (`auto` is then an undercount)")
    args = ap.parse_args(argv)

    solver = importlib.util.find_spec("z3") is not None
    if not solver and not args.no_solver:
        print("cluster_worklist: z3 is missing: install the `solver` extra, or pass --no-solver", file=sys.stderr)
        return 1
    ledger = dm.load()
    if not ledger:
        print("cluster_worklist: no ledger: run `det_mutation.py fetch` first", file=sys.stderr)
        return 1
    with progress_to_stderr():
        measured = measure(ledger, args.cases, args.work.resolve())
    doc = {**worklist(ledger, dm.load_survivors(), measured), "measured": stamp(), "solver": solver}
    text = json.dumps(doc, indent=1) + "\n" if args.json else render(doc, args.limit)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
