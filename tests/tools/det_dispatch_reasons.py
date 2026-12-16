#!/usr/bin/env python3
"""Why each det port still needs the paragraph dispatcher (milestone Jobol to Java in 1 Easy Step, #10900).

Runs `det_port.py run --translate-only` in the Java-like profile and, for every program the structured style refuses
(`det/program.jump_plan`), prints its reasons, one line per program:

    REASONS CBSTM03A.CBL {"alter": 4, "goto-back-ends": 5, "goto-back-loop": 1}

A GO TO that the `jumps` prototype takes (a return, a forward skip, a path that ends the task, a terminal target) is
not listed; the rest are classed `goto-<back|fwd>-ends` (the target's path ends the task, but something else blocks)
or `goto-<back|fwd>-loop` (it does not: a loop or a jump out of a PERFORM). `handle-<words>` is a HANDLE form
`handle_exits` does not read; `handle-exit-path` is one whose label it cannot prove ends the task. Set GITGALAXY_DET_PROTO as for the spot
loop (e.g. `variants,jumps`); without `jumps` every non-terminal GO TO is a reason.

    python3 tests/tools/det_dispatch_reasons.py WORK_DIR [case ...]
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import stmt as S  # noqa: E402


def reasons(proc: S.Procedure, records: list) -> dict[str, int]:
    """The dispatcher reasons of one procedure, counted."""
    ranges = P.perform_ranges(proc)
    returns = P.exit_gotos(proc, ranges)
    paths = P.ending_paths(proc, ranges, P.constant_flags(proc, records))
    endings = P.ending_gotos(proc, paths, returns) if P.proto("jumps") else set()
    skips = P.skip_gotos(proc, ranges, returns | endings) if P.proto("jumps") else set()
    taken = (returns | skips | endings) if P.proto("jumps") else set()
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    terminal = P._terminal_goto_targets(proc)
    out: dict[str, int] = {}

    def add(k: str) -> None:
        out[k] = out.get(k, 0) + 1

    if P.performs_cyclically(proc) and P.cycle_blocker(proc):
        add("cyclic-perform")
    if P.range_exit_reentry(proc):
        add("perform-range-exit")
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                t = s.data.get("targets") or []
                if s.data.get("depending") is not None:
                    add("goto-depending")
                    continue
                j = index.get(t[0] if t else "", -1)
                if (i, j) in taken or (len(t) == 1 and t[0] in terminal):
                    continue
                add(f"goto-{'back' if j <= i else 'fwd'}-{'ends' if j in paths else 'loop'}")
            elif s.kind in ("EXIT", "HOLE") and re.match(r"(?i)^\s*EXIT\s+SECTION\b", s.text):
                add("exit-section")
            elif s.kind == "ALTER":
                add("alter")
            elif (
                s.kind == "EXEC"
                and re.search(r"(?is)\bHANDLE\b", s.text)
                and not (P._HANDLE_LABELS.match(s.text) or P._PUSH_POP.match(s.text))
            ):
                add("handle-" + "-".join(s.text.split()[2:4]).lower())
            elif s.kind == "EXEC" and re.search(r"(?is)\bWHENEVER\b.*\bGO\s*TO\b", s.text):
                add("sql-whenever-goto")
    # a HANDLE whose forms are all read, but one label's path is not proved to end the task (or names no paragraph)
    handles = any(
        s.kind == "EXEC" and re.search(r"(?is)\bHANDLE\b", s.text) for p in proc.paragraphs for s in S.walk(p.body)
    )
    if handles and not any(k.startswith("handle-") for k in out) and P.handle_exits(proc, ranges, records) is None:
        add("handle-exit-path")
    if skips and not P.skips_nest(skips, [*ranges, (0, len(proc.paragraphs) - 1)]):
        add("skips-cross")
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    import det_port  # tests/tools

    current = ["?"]
    seen: set[tuple[str, tuple[str, ...]]] = set()
    translate, jump_plan = P._translate, P.jump_plan  # the translator calls jump_plan

    def named(program, *a, **k):
        current[0] = getattr(program, "name", str(program))
        return translate(program, *a, **k)

    def reporting(proc, records=None):
        plan = jump_plan(proc, records)
        key = (current[0], tuple(p.name for p in proc.paragraphs))
        if plan is None and key not in seen:
            seen.add(key)
            print("REASONS", current[0], json.dumps(dict(sorted(reasons(proc, records or []).items()))), flush=True)
        return plan

    P._translate, P.jump_plan = named, reporting
    style = ["--translate-only", "--style", "structured", "--typed", "--groups", "--idiomatic"]
    cases = argv[1:] or ["--all-cases"]
    sys.argv = ["det_port.py", "run", *cases, "--work", argv[0], "--jobs", "1", *style]
    with contextlib.suppress(SystemExit):
        det_port.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
