#!/usr/bin/env python3
"""
Survivor Cluster Auditor (#11612)

Open det-mutation survivors recur as shapes: the same normalized (op, before, after) across many cases (the GOTO-dispatch
bound check, the EIB store boilerplate, ...). Settling one shape once settles it everywhere, so a shape that grows past a
size nobody has looked at yet should surface on its own, not be found by accident after N separately reasoned survivors.

This reads `survivor_attack.py clusters --json` (the committed ledgers only: no translate, no Docker) and flags every cluster
of at least MIN_SURVIVORS open survivors across at least MIN_CASES cases that the committed baseline does not know.

    python tests/cluster_audit.py            # report every cluster over the threshold
    python tests/cluster_audit.py --ci       # fail only on a big cluster the baseline lacks (a regression gate)
    python tests/cluster_audit.py --write-baseline   # accept the current set (a deliberate, reviewable edit)

Baseline-gated like ruff_audit / mypy_audit / dead_key_audit: a baselined cluster may grow or shrink without failing (its
family has an owner); a baselined one that dropped under the threshold is printed as an FYI. Keys are the cluster text, never
a survivor id, so a re-run that re-keys survivors does not move the baseline.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = Path(__file__).resolve().parent / "cluster_audit_baseline.json"
MIN_SURVIVORS = 20
MIN_CASES = 5


def cluster_key(row: dict) -> str:
    return f"{row['op']} | {row['before']} | {row['after']}"


def read_clusters() -> list[dict]:
    """Every open cluster (survivor_attack.py clusters --json, no row limit)."""
    res = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "tests" / "tools" / "survivor_attack.py"),
            "clusters",
            "--json",
            "--limit",
            "10000000",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)["clusters"]


def big(rows: list[dict]) -> dict[str, dict]:
    """The clusters at or over the threshold, by key, with the sizes the baseline records."""
    return {
        cluster_key(r): {"survivors": r["survivors"], "cases": len(r["cases"])}
        for r in rows
        if r["survivors"] >= MIN_SURVIVORS and len(r["cases"]) >= MIN_CASES
    }


def compare(current: dict[str, dict], baseline: dict[str, dict]) -> tuple[dict[str, dict], list[str]]:
    """(new big clusters, baselined keys no longer over the threshold)."""
    new = {k: v for k, v in current.items() if k not in baseline}
    gone = sorted(k for k in baseline if k not in current)
    return new, gone


def load_baseline() -> dict[str, dict]:
    if not BASELINE_PATH.is_file():
        return {}
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))["clusters"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ci", action="store_true", help="fail only on a big cluster the baseline lacks")
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args(argv)
    current = big(read_clusters())
    if args.write_baseline:
        doc = {"min_survivors": MIN_SURVIVORS, "min_cases": MIN_CASES, "clusters": dict(sorted(current.items()))}
        BASELINE_PATH.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(f"cluster_audit: baseline written, {len(current)} cluster(s)")
        return 0
    new, gone = compare(current, load_baseline())
    for k in gone:
        print(f"FYI: baselined cluster is under the threshold now (shrink the baseline): {k[:120]}")
    shown = new if args.ci else current
    for k, v in sorted(shown.items(), key=lambda kv: -kv[1]["survivors"]):
        print(f"{v['survivors']:5d} survivors in {v['cases']:3d} cases  {k[:150]}")
    if new:
        print(
            f"cluster_audit: {len(new)} NEW cluster(s) of >= {MIN_SURVIVORS} survivors in >= {MIN_CASES} cases: settle the "
            "shape once (survivor-attack skill) or, if it has an owner, run --write-baseline and say why in the PR"
        )
        return 1
    print(f"cluster_audit: OK, {len(current)} big cluster(s), none beyond the baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
