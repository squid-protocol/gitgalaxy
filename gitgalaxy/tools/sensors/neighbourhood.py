# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""`gitgalaxy neighbourhood SCAN_DB FUNCTION`: the functions that call a function and the functions it calls, two calls out.

    gitgalaxy neighbourhood SCAN_DB FUNCTION [--file F] [--line N] [--depth 2] [--top N] [--json FILE]

A checklist for changing a function, from a finished scan: callers and callees, those in other files first, each with its
hop distance, its file, and the resolver step of the link that reached it. Counts, not a score: nothing here says a function is likely to be wrong.
Only confident links are followed (`CONFIDENT_STEPS`); a call the resolver could not settle is listed as "not followed".
The database is opened read-only; nothing is written except `--json`.

`reachable` is the one bounded traversal of `fcall_data`: `tests/tools/function_blast_radius.py` calls it too.
"""

from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from gitgalaxy.tools.sensors.reach import open_scan_db

HEADER = "neighbourhood (counts, confident links only)"
TOP_LEVEL = "(top-level code)"

# The steps whose links are graph edges, as func_fan_in and func_pagerank count them. Written out because importing
# core/call_resolver.py takes over a second, on every `gitgalaxy` command; a test holds the list to the resolver's.
CONFIDENT_STEPS = ("class", "qualified", "typed", "file", "import", "unique", "proximate")
_STEPS_SQL = "(" + ", ".join(f"'{s}'" for s in CONFIDENT_STEPS) + ")"


def _marks(ids: list[int]) -> str:
    return ",".join(str(int(i)) for i in ids)


def reachable(
    con: sqlite3.Connection, targets: list[int], depth: int, downstream: bool = False
) -> list[tuple[int, str, str, int, int]]:
    """(function id, file, name, start line, hops) for every function within `depth` confident links of `targets`: its
    callers, or with `downstream` its callees. A target is never listed as its own neighbour (recursion, a call cycle)."""
    near, far = ("src_func_id", "dst_func_id") if downstream else ("dst_func_id", "src_func_id")
    # S608: interpolates two column names, the resolver's own step names and int()-ed ids.
    sql = f"""
    WITH RECURSIVE reach(func_id, depth) AS (
        SELECT id, 0 FROM function_data WHERE id IN ({_marks(targets)})
        UNION
        SELECT c.{far}, r.depth + 1
        FROM fcall_data c JOIN reach r ON c.{near} = r.func_id
        WHERE c.step IN {_STEPS_SQL} AND c.{far} IS NOT NULL AND r.depth < ?
    )
    SELECT fn.id, fd.file_path, fn.func_name, fn.start_line, MIN(r.depth)
    FROM reach r JOIN function_data fn ON fn.id = r.func_id JOIN file_data fd ON fd.id = fn.file_id
    GROUP BY r.func_id HAVING MIN(r.depth) > 0
    ORDER BY MIN(r.depth), fd.file_path, fn.start_line, fn.id
    """  # noqa: S608
    return [tuple(r) for r in con.execute(sql, (depth,))]


def definitions(
    con: sqlite3.Connection, name: str, file: str | None = None, line: int | None = None
) -> list[dict[str, Any]]:
    """Every definition of `name` in the scan, narrowed by file and start line."""
    sql = (
        "SELECT fn.id, fd.file_path, fn.start_line FROM function_data fn JOIN file_data fd ON fd.id = fn.file_id "
        "WHERE fn.func_name = ?"
    )
    args: list[Any] = [name]
    if file is not None:
        sql += " AND fd.file_path = ?"
        args.append(file)
    if line is not None:
        sql += " AND fn.start_line = ?"
        args.append(line)
    rows = con.execute(sql + " ORDER BY fd.file_path, fn.start_line, fn.id", args)
    return [{"id": i, "function": name, "path": p, "line": n} for i, p, n in rows]


def _side(
    con: sqlite3.Connection, target: int, depth: int, downstream: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One direction of the view: the reachable functions, each with the link(s) from the hop before it, and the calls
    not followed on the way (of the function itself and of every neighbour closer than `depth`)."""
    rows = reachable(con, [target], depth, downstream)
    hop = {target: 0} | {r[0]: r[4] for r in rows}
    names = {r[0]: r[2] for r in rows}
    near, far = ("src_func_id", "dst_func_id") if downstream else ("dst_func_id", "src_func_id")
    links: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    inner = [i for i, d in hop.items() if d < depth]
    for ids in _batches(inner):
        found = con.execute(
            f"SELECT DISTINCT {near}, {far}, step, kind FROM fcall_data WHERE step IN {_STEPS_SQL} "  # noqa: S608
            f"AND {near} IN ({_marks(ids)}) AND {far} IS NOT NULL ORDER BY {near}, step, kind"
        )
        for a, b, step, kind in found:
            if b in hop and hop[b] == hop[a] + 1:
                links[b].append({"through": names.get(a), "step": step, "kind": kind})
    neighbours = [
        {"function": name, "path": path, "line": line, "hops": hops, "links": links[i]}
        for i, path, name, line, hops in rows
    ]
    all_names = names | dict(con.execute("SELECT id, func_name FROM function_data WHERE id = ?", (target,)))
    unsettled = _possible_callees if downstream else _possible_callers
    return neighbours, unsettled(con, {i: all_names[i] for i in inner}, set(hop))


def _has_table(con: sqlite3.Connection, name: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _batches(items: list[Any], size: int = 500) -> Iterator[list[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _possible_callers(con: sqlite3.Connection, inner: dict[int, str], listed: set[int]) -> list[dict[str, Any]]:
    """Unsettled calls that may land on one of `inner` (id -> name). A tie names no destination, so a caller is matched on
    the name it wrote and may mean another function of that name. A caller already in the view is left out."""
    found: set[tuple[str, int | None, str, str, str]] = set()
    cols = "f.file_path, fn.start_line, fn.func_name, c.src_func_id, c.callee"
    joins = "JOIN file_data f ON f.id = c.src_file_id LEFT JOIN function_data fn ON fn.id = c.src_func_id"
    for names in _batches(sorted(set(inner.values()))):
        rows = con.execute(
            f"SELECT DISTINCT {cols}, c.step FROM fcall_data c {joins} "  # noqa: S608
            f"WHERE c.step NOT IN {_STEPS_SQL} AND c.callee IN ({','.join('?' * len(names))})",
            names,
        )
        found |= {(p, ln, n or TOP_LEVEL, c, w) for p, ln, n, src, c, w in rows if src not in listed}
    if _has_table(con, "fcall_dispatch_candidates"):  # absent from a scan older than #9042
        for ids in _batches(sorted(inner)):
            rows = con.execute(
                f"SELECT DISTINCT {cols}, c.dst_func_id FROM fcall_dispatch_candidates c {joins} "  # noqa: S608
                f"WHERE c.dst_func_id IN ({_marks(ids)})"
            )
            found |= {
                (p, ln, n or TOP_LEVEL, inner[dst], f"function pointer .{field}")
                for p, ln, n, src, field, dst in rows
                if src not in listed
            }
    return [
        {"function": n, "path": p, "line": ln, "may_call": callee, "why": why}
        for p, ln, n, callee, why in sorted(found, key=lambda r: (r[0], r[1] or 0, *r[2:]))
    ]


def _possible_callees(con: sqlite3.Connection, inner: dict[int, str], listed: set[int]) -> list[dict[str, Any]]:
    """Unsettled calls that one of `inner` (id -> name) makes. A callee already in the view is left out."""
    found: set[tuple[str, int | None, str, str, str]] = set()
    dispatch = _has_table(con, "fcall_dispatch_candidates")
    for ids in _batches(sorted(inner)):
        rows = con.execute(
            "SELECT DISTINCT f.file_path, fn.start_line, c.src_func_id, c.callee, c.step FROM fcall_data c "  # noqa: S608
            "JOIN function_data fn ON fn.id = c.src_func_id JOIN file_data f ON f.id = fn.file_id "
            f"WHERE c.step NOT IN {_STEPS_SQL} AND c.src_func_id IN ({_marks(ids)})"
        )
        found |= {(p, ln, inner[src], callee, step) for p, ln, src, callee, step in rows}
        if dispatch:
            rows = con.execute(
                "SELECT DISTINCT f.file_path, fn.start_line, c.src_func_id, d.func_name, c.callee, c.dst_func_id "  # noqa: S608
                "FROM fcall_dispatch_candidates c JOIN function_data fn ON fn.id = c.src_func_id "
                "JOIN file_data f ON f.id = fn.file_id JOIN function_data d ON d.id = c.dst_func_id "
                f"WHERE c.src_func_id IN ({_marks(ids)})"
            )
            found |= {
                (p, ln, inner[src], callee, f"function pointer .{field}")
                for p, ln, src, callee, field, dst in rows
                if dst not in listed
            }
    return [
        {"function": n, "path": p, "line": ln, "may_call": callee, "why": why}
        for p, ln, n, callee, why in sorted(found, key=lambda r: (r[0], r[1] or 0, *r[2:]))
    ]


def build(con: sqlite3.Connection, target: dict[str, Any], depth: int = 2) -> dict[str, Any]:
    """The whole view for one definition (a row of `definitions`)."""
    top_level = con.execute(
        "SELECT DISTINCT f.file_path FROM fcall_data c JOIN file_data f ON f.id = c.src_file_id "  # noqa: S608
        f"WHERE c.dst_func_id = ? AND c.src_func_id IS NULL AND c.step IN {_STEPS_SQL} ORDER BY 1",
        (target["id"],),
    )
    callers, callers_not_followed = _side(con, target["id"], depth, downstream=False)
    callees, callees_not_followed = _side(con, target["id"], depth, downstream=True)
    return {
        "target": {k: target[k] for k in ("function", "path", "line")},
        "depth": depth,
        "callers": callers,
        "callees": callees,
        "called_from_top_level_of": [r[0] for r in top_level],
        "not_followed": {"callers": callers_not_followed, "callees": callees_not_followed},
    }


def _where(row: dict[str, Any]) -> str:
    return f"{row['path']}:{row['line']}" if row["line"] is not None else str(row["path"])


def _link_text(row: dict[str, Any]) -> str:
    """`unique`, or past the first hop `unique, through b (+2 more)`; the kind is named when it is not a plain call."""
    first = row["links"][0]
    text = first["step"] + (f" {first['kind']}" if first["kind"] not in (None, "call") else "")
    if first["through"] is not None:
        others = len({link["through"] for link in row["links"]}) - 1
        text += f", through {first['through']}" + (f" (+{others} more)" if others else "")
    return text


def _shown(lines: list[str], top: int) -> list[str]:
    if top <= 0 or len(lines) <= top:
        return lines
    return [*lines[:top], f"  ... {len(lines) - top} more (--top 0 lists all)"]


def report(view: dict[str, Any], top: int = 50) -> str:
    t, depth = view["target"], view["depth"]
    out = [f"{HEADER}: {t['function']}  {_where(t)}"]
    sides = (("Callers", "callers"), ("Callees", "callees"))
    for title, key in sides:
        per_hop = collections.Counter(r["hops"] for r in view[key])
        out.append(f"{title}: " + ", ".join(f"{per_hop[h]} at hop {h}" for h in range(1, depth + 1)))
    # other files first: the function's own file is easy to read through, these are not
    for heading, here in (("In other files", False), ("In this file", True)):
        out.append(f"{heading}:")
        for title, key in sides:
            rows = [r for r in view[key] if (r["path"] == t["path"]) is here]
            out.append(f"  {title}: {len(rows)}")
            out += _shown([f"    {r['hops']}  {_where(r)}  {r['function']}  [{_link_text(r)}]" for r in rows], top)
    if view["called_from_top_level_of"]:
        out.append(f"Called from the top-level code of {len(view['called_from_top_level_of'])} file(s):")
        out += _shown([f"  {p}" for p in view["called_from_top_level_of"]], top)
    for key in ("callers", "callees"):
        rows = view["not_followed"][key]
        out.append(f"Not followed, {key} (the scan could not settle which function is meant): {len(rows)}")
        out += _shown([f"  {_where(r)}  {r['function']} may call {r['may_call']}  [{r['why']}]" for r in rows], top)
    out.append(
        "Counts are lower bounds: a call through a function pointer, or to a name the scan did not resolve, is no link."
    )
    return "\n".join(out)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("db", help="the scan's *_galaxy_master.db")
    p.add_argument("function", help="the function's name")
    p.add_argument("--file", help="the file that defines it, when several do (the path as the scan stores it)")
    p.add_argument("--line", type=int, help="its start line, when one file defines the name more than once")
    p.add_argument("--depth", type=_positive, default=2, help="how many calls out to go (default 2)")
    p.add_argument("--top", type=int, default=50, help="rows shown per list (default 50; 0 lists all)")
    p.add_argument("--json", type=Path, metavar="FILE", help="also write the full result as JSON")


def run(args: argparse.Namespace) -> int:
    if not Path(args.db).is_file():
        print(f"gitgalaxy neighbourhood: no such database: {args.db}", file=sys.stderr)
        return 2
    con = open_scan_db(args.db)
    try:
        found = definitions(con, args.function, args.file, args.line)
        if len(found) != 1:
            print(f"gitgalaxy neighbourhood: {len(found)} definitions of {args.function} match", file=sys.stderr)
            for text in _shown([f"  --file {d['path']} --line {d['line']}" for d in found], args.top):
                print(text, file=sys.stderr)
            return 2
        view = build(con, found[0], args.depth)
    except sqlite3.Error as exc:
        print(f"gitgalaxy neighbourhood: cannot read {args.db}: {exc}", file=sys.stderr)
        return 2
    finally:
        con.close()
    print(report(view, args.top))
    if args.json:
        args.json.write_text(json.dumps(view, indent=1), encoding="utf-8")
    return 0
