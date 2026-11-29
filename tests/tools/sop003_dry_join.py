#!/usr/bin/env python3
"""SOP-003 pilot, step P0: dry-join a drawn sample against the engine's function table and publish the unmatched rate (#8863).

    python tests/tools/sop003_dry_join.py SCAN_DB --data CRUCIBLE/data --sample docs/agents/sop003-python-r1-sample.json [--json OUT]

Before anyone labels a sample, this answers: how many of the sampled functions does the engine have a row for? It joins the way `family_oracle.score` does
(path resolved with `resolve_source`, then (name, line), a decorated function reachable by its `def` line or its first decorator's line, and a qualified
engine name reduced to its last component). It also reconciles the two populations: frame functions the engine has no row for, and engine rows (in the
oracle's extensions) that are not in the frame. Nothing is scored and no model is called. See docs/agents/labelled-sample-protocol.md (section 2, 4.1).
"""

from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle as fo  # noqa: E402

PYTHON_EXTS = (".py", ".pyi", ".pyw")


def engine_index(db: Path, data: Path, exts: tuple[str, ...]) -> tuple[set[tuple[str, str, int]], int]:
    """{(file relative to data, last name component, start line)} for every engine row in the oracle's extensions, and the row count."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    index: set[tuple[str, str, int]] = set()
    rows = 0
    resolved: dict[str, str | None] = {}
    for rel, name, line in con.execute(
        "SELECT f.file_path, u.func_name, u.start_line FROM function_data u JOIN file_data f ON f.id = u.file_id"
    ):
        if not str(rel).lower().endswith(exts):
            continue
        if rel not in resolved:
            path = fo.resolve_source(str(rel), data)
            resolved[rel] = path.relative_to(data).as_posix() if path else None
        if resolved[rel] is None:
            continue
        rows += 1
        index.add((resolved[rel], str(name).replace("::", ".").split(".")[-1], int(line)))
    return index, rows


def item_matched(item: dict, index: set[tuple[str, str, int]]) -> bool:
    keys = [(item["file"], item["name"], item["start"])]
    if item.get("alias_start") is not None:
        keys.append((item["file"], item["name"], item["alias_start"]))
    return any(k in index for k in keys)


def dry_join(index: set[tuple[str, str, int]], engine_rows: int, sample: dict) -> dict:
    items = sample["functions"]
    missing = [i for i in items if not item_matched(i, index)]
    by_dir = collections.Counter(i["file"].split("/")[0] for i in missing)
    return {
        "language": sample.get("language"),
        "phase": sample.get("phase"),
        "sample_functions": len(items),
        "unmatched": len(missing),
        "unmatched_rate": round(len(missing) / len(items), 4) if items else 0.0,
        "unmatched_by_top_directory": dict(by_dir.most_common()),
        "unmatched_examples": [{k: i[k] for k in ("file", "name", "start", "alias_start")} for i in missing[:10]],
        "engine_rows_in_oracle_extensions": engine_rows,
        "frame_population_functions": sample.get("population_functions"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("db", type=Path, help="a finished *_master.db of the pinned crucible's data/ tree")
    ap.add_argument("--data", type=Path, required=True, help="the crucible's data/ directory that was scanned")
    ap.add_argument("--sample", type=Path, required=True, help="a drawn sample (sop003_draw_sample.py output)")
    ap.add_argument("--json", type=Path, help="write the result here")
    a = ap.parse_args(argv)
    sample = json.loads(a.sample.read_text(encoding="utf-8"))
    index, rows = engine_index(a.db, a.data, PYTHON_EXTS)
    out = dry_join(index, rows, sample)
    text = json.dumps(out, indent=2) + "\n"
    if a.json:
        a.json.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
