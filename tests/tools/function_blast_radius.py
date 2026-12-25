"""
Function blast radius from a master DB (#3330, Epic #3265 feature 3).

Which functions reach a given function through confident call links -- the
callers a change to it can break -- with the depth each is found at:

    python tests/tools/function_blast_radius.py out_master.db parse_config
    python tests/tools/function_blast_radius.py out_master.db save --file app/store.py --depth 3
    python tests/tools/function_blast_radius.py out_master.db save --downstream   # what it reaches

Reads fcall_data only (the rows core/call_resolver.py writes); ambiguous links
(unseen / nearest / receiver / overload / tie) are never followed, the same rule func_pagerank and
func_fan_in use. The traversal is `reachable` in gitgalaxy/tools/sensors/neighbourhood.py, shared with
`gitgalaxy neighbourhood`; the same query for sqlite3 is in docs/function_call_graph.md.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gitgalaxy.tools.sensors.neighbourhood import definitions, reachable


def blast_radius(
    db: str, name: str, file: str | None = None, depth: int = 50, downstream: bool = False
) -> list[tuple[str, str, int, int]]:
    conn = sqlite3.connect(db)
    try:
        targets = [d["id"] for d in definitions(conn, name, file)]
        return [r[1:] for r in reachable(conn, targets, depth, downstream)]
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("db")
    ap.add_argument("function")
    ap.add_argument("--file", help="restrict the target to one file (a name defined in several)")
    ap.add_argument("--depth", type=int, default=50)
    ap.add_argument("--downstream", action="store_true", help="what the function reaches, not what reaches it")
    a = ap.parse_args(argv)
    rows = blast_radius(a.db, a.function, a.file, a.depth, a.downstream)
    if not rows:
        print("no confident call links reach that function (or it was not found)")
        return 1
    for path, func, line, d in rows:
        print(f"{d:>3}  {path}:{line}  {func}")
    print(f"\n{len(rows)} function(s) {'reached' if a.downstream else 'upstream'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
