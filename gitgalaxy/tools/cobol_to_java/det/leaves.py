"""GO TO out of a nested PERFORM, as an exception caught at the outer PERFORM (#10902, part of #10900).

The dispatcher's rule (`DetProgram.perform`, test GOTOOUT; GnuCOBOL, as IBM): a GO TO runs no end check; when control
falls off a paragraph, the innermost active PERFORM whose range ends there returns, abandoning the PERFORMs inside it.
So a GO TO to the last paragraph of an outer active range R (an *exit*) ends R, and a GO TO to R's first paragraph (a
*restart*, a Db2 deadlock retry) runs R again from the top, provided no other active range ends first.

Structured form: `throw new Leave(to)` at the GO TO; the PERFORM site of R catches it (end there, or loop for a
restart). The static proof is here: per paragraph, the ranges active on EVERY way control can reach it (`must`), and
the ranges active on SOME way (`may`). A GO TO is taken only when exactly one range R fits its target, R is must-active
at the GO TO, and no may-active range with other bounds could end first (exit: at the target; restart: anywhere in R).
Anything else keeps the dispatcher. Pure functions of the parsed procedure: no I/O.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import stmt as S

Range = tuple[int, int]


def _sites(proc: S.Procedure, index: dict[str, int]) -> list[tuple[int, Range]]:
    """Every PERFORM of a paragraph range: (the paragraph holding it, (first, last)); a SECTION's range is its paragraphs."""
    out: list[tuple[int, Range]] = []
    for q, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            t = s.data.get("target") if s.kind == "PERFORM" else None
            thru = (s.data.get("thru") or t) if t is not None else None
            if t not in index or thru not in index:
                continue
            if proc.paragraphs[index[t]].section == t and s.data.get("thru") is None:
                members = [i for i, x in enumerate(proc.paragraphs) if x.section == t]
                out.append((q, (min(members), max(members))))
            else:
                out.append((q, (index[t], index[thru])))
    return out


def _enters_dead(proc: S.Procedure, index: dict[str, int], s: Any, dead: set[int]) -> bool:
    """A PERFORM whose range starts, past a section's empty header, at a paragraph in `dead`."""
    if s.kind != "PERFORM" or s.data.get("target") not in index:
        return False
    a = index[s.data["target"]]
    while (
        not proc.paragraphs[a].body
        and a + 1 < len(proc.paragraphs)
        and proc.paragraphs[a + 1].section == proc.paragraphs[a].section
    ):
        a += 1
    return a in dead


def _dead(proc: S.Procedure, index: dict[str, int], ends: Callable[[list], bool]) -> set[int]:
    """Paragraphs control never leaves forward: their statements end the task or program (`ends`), directly or through
    a top-level PERFORM of a range whose first paragraph does (a `GET-ME-OUT-OF-HERE` section holding GOBACK)."""
    dead: set[int] = set()
    changed = True
    while changed:
        changed = False
        for k, p in enumerate(proc.paragraphs):
            if k in dead:
                continue
            hit = ends(p.body) or any(_enters_dead(proc, index, s, dead) for s in p.body)
            if hit:
                dead.add(k)
                changed = True
    return dead


def _falls_in(p: Any) -> bool:
    """Whether control can fall from paragraph `p` into the next (its last statement is not an unconditional jump or end)."""
    if not p.body:
        return True
    last = p.body[-1]
    if last.kind == "GOTO" and last.data.get("depending") is None:
        return False
    if last.kind in ("GOBACK", "STOP"):
        return False
    return not (last.kind == "EXIT" and (last.data.get("what") or [])[:1] == ["PROGRAM"])


def _active(
    proc: S.Procedure, index: dict[str, int], sites: list[tuple[int, Range]], entries: set[int], dead: set[int]
) -> tuple[list[set[Range]], list[set[Range]]]:
    """(must, may): per paragraph, the ranges active on every / on some way control reaches it. `entries` are the
    paragraphs control starts at with no PERFORM active (the program's first, HANDLE labels)."""
    n = len(proc.paragraphs)
    universe = {r for _, r in sites}
    performs: list[list[tuple[int, Range]]] = [[] for _ in range(n)]  # paragraph -> (site paragraph, range) entering it
    for q, r in sites:
        performs[r[0]].append((q, r))
    jumps: list[list[int]] = [[] for _ in range(n)]  # paragraph -> paragraphs with a GO TO into it
    for g, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                for t in s.data.get("targets") or []:
                    if t in index:
                        jumps[index[t]].append(g)
    prev = [k - 1 if k > 0 and k - 1 not in dead and _falls_in(proc.paragraphs[k - 1]) else -1 for k in range(n)]
    # a paragraph inside a range is entered by the PERFORM only at its first paragraph; the rest by fall-in or GO TO
    must: list[set[Range]] = [set() if k in entries else set(universe) for k in range(n)]
    changed = True
    while changed:
        changed = False
        for k in range(n):
            if k in entries:
                continue
            ways: list[set[Range]] = [must[q] | {r} for q, r in performs[k]]
            ways += [must[g] for g in jumps[k]]
            # falling off paragraph k-1 ends a range that ends there instead of entering k: a must-active one kills the way
            if prev[k] >= 0 and not any(r[1] == prev[k] for r in must[prev[k]]):
                ways.append(must[prev[k]])
            if not ways:
                continue
            new = set.intersection(*ways) & must[k]
            if new != must[k]:
                must[k] = new
                changed = True
    may: list[set[Range]] = [set() for _ in range(n)]
    changed = True
    while changed:
        changed = False
        for k in range(n):
            new = set(may[k])
            for q, r in performs[k]:
                new |= may[q] | {r}
            for g in jumps[k]:
                new |= may[g]
            if prev[k] >= 0:
                new |= {r for r in may[prev[k]] if r[1] != prev[k]}
            if new != may[k]:
                may[k] = new
                changed = True
    return must, may


def leave_gotos(
    proc: S.Procedure,
    known: set[tuple[int, int]],
    terminal: set[str],
    handle_labels: set[int],
    ends: Callable[[list], bool],
) -> tuple[set[tuple[int, int]], dict[Range, set[int]]]:
    """The GO TOs (from, to) a `Leave` can carry, and for each range R the targets its PERFORM sites catch
    ({last} an exit, {first} a restart). `known`: the GO TOs another jumps form already takes; `terminal`: names of
    paragraphs a GO TO to which is a tail call; `ends`: whether a statement list surely ends the task or program."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    sites = _sites(proc, index)
    if not sites:
        return set(), {}
    must, may = _active(proc, index, sites, {0, *handle_labels}, _dead(proc, index, ends))
    ranges = {r for _, r in sites}
    taken: set[tuple[int, int]] = set()
    catches: dict[Range, set[int]] = {}
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind != "GOTO" or s.data.get("depending") is not None:
                continue
            t = s.data.get("targets") or []
            if len(t) != 1 or t[0] not in index or t[0] in terminal:
                continue
            j = index[t[0]]
            if (i, j) in known:
                continue
            fits = [r for r in ranges if r in must[i] and (r[1] == j or (r[0] == j and r[0] < r[1]))]
            if len(fits) != 1:
                continue
            a, b = fits[0]
            others = [r for r in may[i] if r != (a, b)]
            if b == j:  # an exit: the target paragraph does nothing, and no other active range ends there
                if not _empty(proc.paragraphs[j]) or any(r[1] == j for r in others):
                    continue
            elif any(a <= r[1] <= b for r in others):  # a restart: none ends on the way from the top
                continue
            taken.add((i, j))
            catches.setdefault((a, b), set()).add(j)
    return taken, catches


def _empty(p: Any) -> bool:
    return all(s.kind in ("EXIT", "CONTINUE") and not (s.data.get("what") or []) for s in p.body)
