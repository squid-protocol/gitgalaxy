"""ALTER and GO TO loops in the structured style (#10904, part of #10900). Tried only when the plain structured
forms (program.jump_plan) refuse, so a program they already take is emitted as before.

* ALTER: an altered GO TO is a `switch` over the targets it can ever hold, its own and every ALTERed one (IBM,
  ALTER). `lowered` shows the analysis that list: a GO TO that never falls through.
* A paragraph's GO TO to itself restarts it: a labelled loop around its body (no PERFORM ends on the way).
* A loop head H (CBSTM03A's 0000-START): H GOes TO its arms, and an arm comes back with GO TO H. An arm is a run of
  paragraphs that ends in GO TO H or ends the task; in Java it returns, and H's call to it is followed by
  `continue`. `loop_arms` proves that nothing else can reach an arm that returns; anything else keeps the dispatcher.

Pure functions of the parsed procedure: no I/O.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import replace

from gitgalaxy.tools.cobol_to_java.det import stmt as S

ALTERED = "ALTER"  # the `depending` of a lowered altered GO TO


def alter_targets(proc: S.Procedure) -> dict[int, list[str]] | None:
    """Each altered paragraph's possible targets (its own first), or None when an ALTER is not modelled (IBM: the
    altered paragraph holds one sentence, a GO TO without DEPENDING)."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    out: dict[int, list[str]] = {}
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind == "HOLE" and re.match(r"(?i)\A\s*ALTER\b", s.text):
                return None
            for name, target in s.data.get("pairs", []) if s.kind == "ALTER" else []:
                i = index.get(name)
                if i is None or target not in index:
                    return None
                q = proc.paragraphs[i]
                if q.section == q.name or len(q.body) != 1 or q.body[0].kind != "GOTO":
                    return None
                own = q.body[0].data["targets"]
                if q.body[0].data.get("depending") is not None or len(own) > 1 or any(t not in index for t in own):
                    return None
                targets = out.setdefault(i, list(own))
                if target not in targets:
                    targets.append(target)
    return out


def lowered(proc: S.Procedure, altered: dict[int, list[str]]) -> S.Procedure:
    """`proc` as the analysis reads it: each altered GO TO carries all its targets."""
    paragraphs = list(proc.paragraphs)
    for i, targets in altered.items():
        goto = paragraphs[i].body[0]
        data = {**goto.data, "targets": targets, "depending": ALTERED, "altered": True}
        paragraphs[i] = replace(paragraphs[i], body=[replace(goto, data=data)])
    return replace(proc, paragraphs=paragraphs)


def is_altered(body: list) -> bool:
    return bool(body) and bool(body[0].data.get("altered"))


def _gotos(proc: S.Procedure) -> Iterator[tuple[int, int, S.Stmt]]:
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                for t in s.data.get("targets") or []:
                    if t in index:
                        yield i, index[t], s


def recurses(endings: set[tuple[int, int]], paths: dict[int, int], head: int | None) -> bool:
    """Whether the calls a task-ending GO TO makes can come back to its own paragraph (recursion without a bound).
    An arm's GO TO the head is a return, not a call."""
    calls: dict[int, set[int]] = {}
    for i, j in endings:
        if j != head or i == head:
            calls.setdefault(i, set()).update(range(j, paths[j] + 1))
    done: set[int] = set()
    for start in calls:
        seen: set[int] = set()
        todo = list(calls[start])
        while todo:
            m = todo.pop()
            if m == start:
                return True
            if m not in seen and m not in done:
                seen.add(m)
                todo.extend(calls.get(m, ()))
        done.add(start)
    return False


def cut_short(returns: set[tuple[int, int]], endings: set[tuple[int, int]], paths: dict[int, int]) -> bool:
    """Whether a GO TO the next paragraph (emitted as `return`) sits at the end of a run a task-ending GO TO calls:
    the run would stop there, and the next paragraph would not be run."""
    return any(j <= i <= paths[j] < t for i, t in returns for _, j in endings)


def self_gotos(proc: S.Procedure) -> set[tuple[int, int]]:
    """The GO TOs (i, i) to their own paragraph (no DEPENDING)."""
    return {(i, j) for i, j, s in _gotos(proc) if i == j and s.data.get("depending") is None}


def head_candidates(proc: S.Procedure) -> list[int]:
    """The paragraphs a later paragraph GOes back to."""
    return sorted({j for i, j, _ in _gotos(proc) if j < i})


def loop_arms(
    proc: S.Procedure,
    head: int,
    paths: dict[int, int],
    performed: list[tuple[int, int]],
    labels: set[int],
    returns: set[tuple[int, int]],
    transfers: Callable[[int], bool],
) -> set[int] | None:
    """The arms of loop head `head` that return (their first paragraph), or None when the loop form does not hold.
    `paths`: each paragraph whose fall-through ends in GO TO `head` or ends the task, with its last paragraph;
    `performed`: the PERFORM ranges; `labels`: the HANDLE labels; `transfers`: whether a paragraph never falls into
    the next; `returns`: the GO TOs emitted as `return` into the next paragraph."""
    gotos = list(_gotos(proc))
    arms = {j: k for j, k in paths.items() if not j <= head <= k}
    back: set[int] = set()
    while True:
        new = {
            j for j, k in arms.items() if any(j <= i <= k and i != t and (t == head or t in back) for i, t, _ in gotos)
        }
        if new == back:
            break
        back = new
    inside = {q for j in back for q in range(j, arms[j] + 1)}
    loop = inside | {head}
    if not back or loop & labels or any(a <= q <= b for q in loop for a, b in performed):
        return None
    for i, t, s in gotos:
        if t == head and i != head and i not in inside:
            return None  # only an arm's GO TO is the return the head continues from
        if t != head and t in paths and t <= head <= paths[t]:
            return None  # a run that goes through the head again is not an arm
        if t not in loop or i == t:
            continue
        if i not in loop or (s.data.get("depending") is not None and not s.data.get("altered")):
            return None
        if (i, t) not in returns and any(
            j <= i < arms[j] for j in back
        ):  # after its return the arm's next paragraph would run
            return None
    entries = {0, *labels, *(t for _, t, _ in gotos)}  # where a run starts other than by PERFORM
    for m in inside:
        if any(j < m <= arms[j] for j in back):
            continue
        j = m - 1
        while j >= 0 and not transfers(j):  # fallen into from outside its arm: that run has no loop to return to
            if j in entries:
                return None
            j -= 1
    return back
