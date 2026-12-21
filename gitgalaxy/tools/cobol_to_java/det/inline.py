"""Inline single-use paragraphs into their caller (#10911, part of #10900; proto `inline`, structured style only).

The structured style makes every paragraph a method called in order. A paragraph PERFORMed exactly once is a method a
reader has to jump to; it can sit at its call site instead, under the `// PERFORM NAME` comment the call already has,
as a block that opens with its COBOL name.

Static condition (refuse when any part is not met; the equivalence proof catches what it misses):

* exactly one PERFORM in the program covers the paragraph (its range, a SECTION's included), and that PERFORM names it
  alone (no THRU, not a SECTION), so it is not a range member;
* no GO TO, ALTER or entry names it, and the program has no HANDLE exit, `Leave`, skip, loop head, ALTER or restart
  (the plan's jump sets are empty): its call lines are then the plain `name();` ones;
* it is not reached by falling through `runAll`: an earlier paragraph that no PERFORM calls once ends the task
  (a top-level GOBACK / STOP RUN) with no `return` before it, so `runAll`'s own call of it is dead and dropped;
* its generated body has no `return`, `break`, `continue` or label (they would leave or bend the caller, not the
  paragraph), no text block, and does not call a paragraph that is inlined into it again (no cycle);
* its call is exactly one `name();` line in the generated Java.

Pure functions of the generated text and the parsed procedure: no I/O.
"""

from __future__ import annotations

import re

from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.jumps import perform_ranges

_BAD = re.compile(r'\b(?:return|break|continue)\b|^\s*\w+:\s*\{|"""')
_TYPES = ("int", "long", "boolean", "double", "String", "BigDecimal", "var", r"byte\[\]")
_DECL = re.compile(r"^\s*(?:final\s+)?(?:" + "|".join(_TYPES) + r"|[A-Z]\w*(?:<[^>]*>)?)\s+[a-z_]\w*\s*(?:=|;)")
_ENDS = "if (true) throw new Goback();"


def _targets_named(proc: S.Procedure) -> set[str]:
    """Paragraphs a GO TO, ALTER or PERFORM ... THRU names, or that a SECTION PERFORM covers: never inlined."""
    out: set[str] = set()
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                out.update(s.data.get("targets") or [])
            elif s.kind == "ALTER":
                out.update(str(x) for x in s.data.values() if isinstance(x, str))
            elif s.kind == "ENTRY":
                out.add(str(s.data.get("name")))
    return out


def single_use(proc: S.Procedure, plan_empty: bool) -> set[int]:
    """Indices of paragraphs covered by exactly one PERFORM that names them alone (no THRU, not a SECTION)."""
    if not plan_empty:
        return set()
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    covers = [0] * len(proc.paragraphs)
    for a, b in perform_ranges(proc):
        for i in range(a, b + 1):
            covers[i] += 1
    named = _targets_named(proc)
    sole: set[int] = set()
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            t = s.data.get("target") if s.kind == "PERFORM" else None
            if t is None or s.data.get("inline") or s.data.get("thru") not in (None, t) or t not in index:
                continue
            if proc.paragraphs[index[t]].section == t:
                continue
            sole.add(index[t])
    return {i for i in sole if covers[i] == 1 and proc.paragraphs[i].name not in named}


def _terminates(body: list[str]) -> bool:
    text = "\n".join(body)
    return not re.search(r"\breturn\b", text) and any(ln == f"        {_ENDS}" for ln in body)


def apply(bodies: list[list[str]], names: list[str], methods: list[str], pruned: set[int], cands: set[int],
          comments: list[list[str]]) -> tuple[list[list[str]], dict[int, int]]:  # fmt: skip
    """(bodies with the inlined paragraphs' calls replaced, {inlined index: caller index}); an inlined paragraph's own
    body is emptied by the caller (it has no method). `comments`: each paragraph's programmer notes, as `// ` lines."""
    n = len(bodies)
    terminators = [i for i in range(n) if i not in pruned and i not in cands and _terminates(bodies[i])]
    first_end = min(terminators, default=None)
    where: dict[int, int] = {}
    for k in sorted(cands):
        if k in pruned or first_end is None or first_end >= k:
            continue
        body = bodies[k]
        if not body or any(_BAD.search(ln) for ln in body):
            continue
        pat = re.compile(rf"^(\s*){re.escape(methods[k])}\(\);$")
        sites = [(i, j) for i in range(n) if i != k for j, ln in enumerate(bodies[i]) if pat.match(ln)]
        if len(sites) != 1:
            continue
        where[k] = sites[0][0]
    # a chain (k into j, j into i) resolves innermost first; a cycle is refused
    order = sorted(where, key=lambda k: -k)
    for k in order:
        seen, j = {k}, where[k]
        while j in where:
            if j in seen:
                break
            seen.add(j)
            j = where[j]
        else:
            continue
        del where[k]
    out = [list(b) for b in bodies]
    pending = set(where)
    while pending:
        ready = [k for k in pending if not any(where[x] == k for x in pending)]
        if not ready:  # unreachable (cycles removed); stay safe
            return bodies, {}
        for k in sorted(ready):
            pending.discard(k)
            i = where[k]
            pat = re.compile(rf"^(\s*){re.escape(methods[k])}\(\);$")
            j = next(j for j, ln in enumerate(out[i]) if pat.match(ln))
            pad = pat.match(out[i][j]).group(1)  # type: ignore[union-attr]
            body = out[k]
            shift = len(pad) - 8
            moved = [
                (" " * shift + ln) if shift >= 0 else ln[-shift:] if ln.startswith(" " * -shift) else ln for ln in body
            ]
            if any(_DECL.match(ln) for ln in body):
                block = [f"{pad}{{  // {names[k]}", *["    " + ln if ln else ln for ln in moved], f"{pad}}}"]
            else:
                block = [f"{pad}// {names[k]}", *moved]
            out[i][j : j + 1] = [*comments[k], *block] if comments[k] else block
            out[k] = []
    return out, dict(where)


def drop_calls(lines: list[str], methods: list[str], gone: set[int]) -> list[str]:
    """`runAll`'s call lines of the inlined paragraphs (dead: an earlier paragraph ended the task)."""
    dead = {f"{methods[k]}();" for k in gone}
    return [ln for ln in lines if ln.strip() not in dead]
