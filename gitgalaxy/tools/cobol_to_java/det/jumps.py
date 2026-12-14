"""The structured style's jumps: which GO TOs, HANDLE labels and PERFORM shapes a port can emit as plain methods
called in order (a return, a skip, a path that ends the task, a Leave out of a nested PERFORM, a loop head), and the
plan the generator takes for them (JumpPlan). `jump_plan` returns None where the program keeps the dispatcher.

Moved out of program.py unchanged (#7444): a jumps slice edits this file, not the translator's driver. program.py
imports every name back, so `program.structurable` and the rest still resolve."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from gitgalaxy.tools.cobol_to_java.det import leaves as LV
from gitgalaxy.tools.cobol_to_java.det import loops as LP
from gitgalaxy.tools.cobol_to_java.det import stmt as S


def performs_cyclically(proc: S.Procedure) -> bool:
    """Whether a paragraph can PERFORM itself, through any chain of PERFORMs (a recursive PERFORM: C20). Such a port
    can recurse without end, so its dispatcher stops at the depth GnuCOBOL's stack check does (PerformDepthExceeded)."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    edges: list[set[int]] = []
    for p in proc.paragraphs:
        out: set[int] = set()
        for s in S.walk(p.body):
            t = s.data.get("target") if s.kind == "PERFORM" else None
            if t not in index:
                continue
            thru = s.data.get("thru") or t
            if thru not in index:
                continue
            if proc.paragraphs[index[t]].section == t and s.data.get("thru") is None:
                out.update(i for i, q in enumerate(proc.paragraphs) if q.section == t)
            else:
                out.update(range(index[t], index[thru] + 1))
        edges.append(out)
    state = [0] * len(edges)  # 0 new, 1 on the stack, 2 done

    def cyclic(i: int) -> bool:
        state[i] = 1
        for j in edges[i]:
            if state[j] == 1 or (state[j] == 0 and cyclic(j)):
                return True
        state[i] = 2
        return False

    return any(state[i] == 0 and cyclic(i) for i in range(len(edges)))


def cycle_blocker(proc: S.Procedure) -> bool:
    """Whether a program whose PERFORMs can recurse keeps the dispatcher: it also has a GO TO, an ALTER or a HANDLE.
    Their structured forms are tail calls and catches, which are not shown to stop at the dispatcher's depth (C20)."""
    return any(
        s.kind in ("GOTO", "ALTER")
        or (s.kind == "HOLE" and re.match(r"(?i)\s*ALTER\b", s.text))
        or (s.kind == "EXEC" and re.search(r"(?is)\bHANDLE\b", s.text))
        for p in proc.paragraphs
        for s in S.walk(p.body)
    )


def range_exit_reentry(proc: S.Procedure) -> bool:
    """Whether an active PERFORM's last paragraph can be passed inside a PERFORM nested in it: the range of one
    PERFORM holds another range's end (not as its own end), and is itself PERFORMed from within that other range.
    Control falling off there ends the outer PERFORM, abandoning the inner (the dispatcher's PerformExit); methods
    cannot."""
    ranges = sorted(set(perform_ranges(proc)))
    inner = [set(perform_ranges(proc, p)) for p in proc.paragraphs]  # the ranges each paragraph PERFORMs

    def reached(a: int, b: int) -> set[tuple[int, int]]:
        """Every range PERFORMed while a..b is active."""
        out: set[tuple[int, int]] = set()
        todo = list(range(a, b + 1))
        while todo:
            for r in inner[todo.pop()] - out:
                out.add(r)
                todo.extend(range(r[0], r[1] + 1))
        return out

    return any(a1 <= b2 < b1 for a2, b2 in ranges for a1, b1 in reached(a2, b2))


def _terminal_goto_targets(proc: S.Procedure) -> set[str]:
    """Paragraphs whose final top-level statement unconditionally ends the program (GOBACK / STOP RUN / EXIT PROGRAM)."""
    out: set[str] = set()
    for p in proc.paragraphs:
        if p.section == p.name or not p.body:
            continue
        last = p.body[-1]
        if last.kind in ("GOBACK", "STOP") or (
            last.kind == "EXIT" and (last.data.get("what") or [])[:1] == ["PROGRAM"]
        ):
            out.add(p.name)
    for k, p in enumerate(proc.paragraphs[:-1]):  # a GO TO a SECTION's name enters its first paragraph (#10902)
        nxt = proc.paragraphs[k + 1]
        if p.section == p.name and not p.body and nxt.section == p.name and nxt.name in out:
            out.add(p.name)
    return out


def perform_ranges(proc: S.Procedure, source: S.Paragraph | None = None) -> list[tuple[int, int]]:
    """Every PERFORM's paragraph range (first, last), a SECTION's being its paragraphs; `source`: only the ones that
    paragraph states."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    out: list[tuple[int, int]] = []
    for p in proc.paragraphs if source is None else [source]:
        for s in S.walk(p.body):
            t = s.data.get("target") if s.kind == "PERFORM" else None
            if t not in index:
                continue
            thru = s.data.get("thru") or t
            if thru not in index:
                continue
            if proc.paragraphs[index[t]].section == t and s.data.get("thru") is None:
                members = [i for i, q in enumerate(proc.paragraphs) if q.section == t]
                out.append((min(members), max(members)))
            else:
                out.append((index[t], index[thru]))
    return out


def _empty_para(p) -> bool:
    return all(s.kind in ("EXIT", "CONTINUE") and not (s.data.get("what") or []) for s in p.body)


def exit_gotos(proc: S.Procedure, ranges: list[tuple[int, int]]) -> set[tuple[int, int]]:
    """jumps (the structured default): the GO TOs that are a return from their paragraph -- (from, to) where `to` follows `from` with
    only empty paragraphs between, and every PERFORM range holding `from` reaches `to` (so no PERFORM ends between
    them: control goes on at `to` either way)."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    out: set[tuple[int, int]] = set()
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind != "GOTO":
                continue
            t = s.data.get("targets") or []
            if (s.data.get("depending") is None and len(t) != 1) or s.data.get("altered"):
                continue  # (altered: another of its targets returns, and the next paragraph must not run then)
            for name in t:  # a GO TO DEPENDING returns per target the same way (#10904)
                j = index.get(name, -1)
                if j <= i or not all(_empty_para(proc.paragraphs[k]) for k in range(i + 1, j)):
                    continue
                if all(b >= j for a, b in ranges if a <= i <= b):
                    out.add((i, j))
    return out


def skip_gotos(proc: S.Procedure, ranges: list[tuple[int, int]], returns: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """jumps (the structured default): forward GO TOs past paragraphs that run otherwise -- (from, to), `to` after `from`, where every
    PERFORM range holding `from` reaches `to` (CardDemo's `PERFORM X THRU X-EXIT` with a GO TO X-EXIT in X). Each
    sequence of paragraph calls holding `from` skips to `to` (a labelled block: Gen.sequence)."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    out: set[tuple[int, int]] = set()
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind != "GOTO" or s.data.get("depending") is not None or len(s.data.get("targets") or []) != 1:
                continue
            j = index.get(s.data["targets"][0], -1)
            if j > i and (i, j) not in returns and all(b >= j for a, b in ranges if a <= i <= b):
                out.add((i, j))
    return out


def skips_nest(skips: set[tuple[int, int]], spans: list[tuple[int, int]]) -> bool:
    """Whether, in every sequence `spans` of paragraph calls, the skips' blocks (from the first paragraph skipping to
    a target up to that target) nest, and each target is in the sequence."""
    for a, b in spans:
        firsts: dict[int, int] = {}
        for s, t in skips:
            if a <= s <= b:
                if t > b:
                    return False
                firsts[t] = min(firsts.get(t, s), s)
        blocks = sorted(((s, t) for t, s in firsts.items()), key=lambda x: (x[0], -x[1]))
        for k, (_s1, t1) in enumerate(blocks):
            for s2, t2 in blocks[k + 1 :]:
                if s2 < t1 < t2:
                    return False
    return True


_TASK_ENDS = re.compile(r"(?is)^\s*EXEC\s+CICS\s+(RETURN|XCTL|ABEND)\b")
_NO_RAISE = re.compile(r"(?is)\b(RESP|NOHANDLE)\b")  # a RETURN / XCTL that fails goes on (cics_program: rr[0] != 0)


def _next_names(proc: S.Procedure, k: int) -> set[str]:
    """The names a GO TO from paragraph k reaches by falling through (the next paragraph, past empty ones): such a GO TO is a
    return in the structured style, so it is not itself an end of the path -- the path goes on into that paragraph (#10904)."""
    out: set[str] = set()
    if LP.is_altered(proc.paragraphs[k].body):
        return out  # no return into the next paragraph (exit_gotos)
    for q in proc.paragraphs[k + 1 :]:
        out.add(q.name)
        if q.body:
            break
    return out


def ending_paths(
    proc: S.Procedure, ranges: list[tuple[int, int]], consts: dict[str, str], head: str | None = None
) -> dict[int, int]:
    """jumps (the structured default): each paragraph whose fall-through surely ends the task or program, with the last paragraph it
    runs -- the path passes no PERFORM range's end (control could go back to a PERFORMer), and a GO TO into another
    such path counts as an end (a fixpoint: LGTEST's NO-DATA -> ERROR-OUT -> ENDIT-STARTIT)."""
    terminal = _terminal_goto_targets(proc) | ({head} if head else set())  # a loop head (det/loops.py): back to it
    ends = {b for _, b in ranges}
    n = len(proc.paragraphs)
    out: dict[int, int] = {}
    while True:  # each pass from scratch, so a path is the shortest once its GO TOs count (names only grow)
        names = terminal | {proc.paragraphs[j].name for j in out}
        new: dict[int, int] = {}
        for j in range(n):
            k = j
            while k < n and not _ends(proc.paragraphs[k].body, names - _next_names(proc, k), consts):
                k = n if k in ends else k + 1
            if k < n:
                new[j] = k
        if new == out:
            return out
        out = new


def ending_gotos(proc: S.Procedure, paths: dict[int, int], returns: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """jumps (the structured default): the GO TOs (from, to) into a path that ends the task (ending_paths), not already a return: the
    GO TO calls the path's paragraphs and returns (control never comes back)."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    out: set[tuple[int, int]] = set()
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind != "GOTO" or (s.data.get("depending") is None and len(s.data.get("targets") or []) != 1):
                continue
            for name in s.data.get("targets") or []:  # each target of a GO TO DEPENDING too (#10904)
                j = index.get(name, -1)
                if j in paths and (i, j) not in returns:
                    out.add((i, j))
    return out


def _lists(stmts: list):
    """Each statement with the list it is in and its place there, nested lists too."""
    for k, s in enumerate(stmts):
        yield stmts, k, s
        for sub in (s.body, s.orelse, *(b for _, b in s.whens), *s.phrases.values()):
            yield from _lists(sub)


def constant_flags(proc: S.Procedure, records: list) -> dict[str, str]:
    """jumps (the structured default): the one-character flags that hold their VALUE wherever control goes on -- a standalone
    `01 F PIC X VALUE 'c'` that nothing redefines, read only by IF / EVALUATE / DISPLAY / a MOVE's source, and set to
    another literal only where the rest of its statement list surely ends the task (CBSA's WS-STORM-DRAIN)."""
    redefined = {it.redefines for r in records for it in r.walk() if it.redefines}
    out: dict[str, str] = {}
    for r in records:
        if r.parent is not None or r.children or r.name in redefined or r.redefines or r.level == 88:
            continue
        if (r.pic or "").upper() not in ("X", "X(1)") or len(r.values) != 1 or r.values[0][0] != "lit":
            continue
        out[r.name] = r.values[0][1]
    if not out:
        return out
    for p in proc.paragraphs:
        for lst, k, s in _lists(p.body):
            for name in [n for n in out if re.search(rf"(?i)(?<![\w-]){re.escape(n)}(?![\w-])", s.text)]:
                if s.kind in ("IF", "EVALUATE", "DISPLAY"):
                    continue
                if s.kind == "MOVE":
                    to = [x.name for x in s.data.get("to") or []]
                    if name not in to:
                        continue
                    lit = getattr(s.data.get("from"), "value", None)
                    # (only the task ending counts: a CALLed program's GOBACK keeps its WORKING-STORAGE for the next CALL)
                    if (
                        to == [name]
                        and isinstance(lit, str)
                        and (lit == out[name] or _ends(lst[k + 1 :], set(), task_only=True))
                    ):
                        continue
                out.pop(name)
    return out


def _decided(cond, consts: dict[str, str]) -> bool | None:
    """An IF condition `F = 'c'` on a constant flag: its value, else None."""
    if consts and type(cond).__name__ == "Rel" and cond.op == "=":
        for a, b in ((cond.left, cond.right), (cond.right, cond.left)):
            name, lit = getattr(a, "name", None), getattr(b, "value", None)
            if (
                name in consts
                and isinstance(lit, str)
                and not getattr(a, "subscripts", None)
                and not getattr(a, "refmod", None)
            ):
                return consts[name] == lit
    return None


def _ends(stmts: list, terminal: set[str], consts: dict[str, str] | None = None, task_only: bool = False) -> bool:
    """Whether every path through `stmts` ends the task or program (RETURN / XCTL / ABEND, GOBACK, STOP RUN, EXIT
    PROGRAM, a GO TO a paragraph that ends in one); `consts` decide an IF on a constant flag; `task_only`: only
    the task's end (EXEC CICS RETURN / XCTL / ABEND) counts."""
    for s in stmts:
        if s.kind == "IF":
            d = _decided(s.data.get("cond"), consts or {})
            if d is not None and _ends(s.body if d else s.orelse, terminal, consts, task_only):
                return True
        if not task_only and (
            s.kind in ("GOBACK", "STOP") or (s.kind == "EXIT" and (s.data.get("what") or [])[:1] == ["PROGRAM"])
        ):
            return True
        if s.kind == "EXEC" and _TASK_ENDS.match(s.text) and not _NO_RAISE.search(s.text):
            return True
        if s.kind == "GOTO" and s.data.get("depending") is None and (s.data.get("targets") or [None])[0] in terminal:
            return True
        if s.kind == "GOTO" and s.data.get("altered") and all(n in terminal for n in s.data["targets"]):
            return True
        if (
            s.kind == "IF"
            and s.orelse
            and _ends(s.body, terminal, consts, task_only)
            and _ends(s.orelse, terminal, consts, task_only)
        ):
            return True
        if (
            s.kind == "EVALUATE"
            and any(c is None for c, _ in s.whens)
            and all(_ends(b, terminal, consts, task_only) for _, b in s.whens)
        ):
            return True
    return False


_HANDLE_LABELS = re.compile(r"(?is)^\s*EXEC\s+CICS\s+HANDLE\s+(ABEND|CONDITION|AID)\b(.*?)(END-EXEC|$)")
_PUSH_POP = re.compile(r"(?is)^\s*EXEC\s+CICS\s+(PUSH|POP)\s+HANDLE\b")


def handle_exits(proc: S.Procedure, ranges: list[tuple[int, int]], records: list) -> dict[int, int] | None:
    """jumps (the structured default): the HANDLE ABEND / CONDITION / AID labels (PUSH / POP HANDLE carry none), each with the last paragraph its fall-through runs before
    the task surely ends -- None when a label's path might instead reach the end of a PERFORM (control would go back
    into the PERFORMer, which a jump to the top cannot model) or the program has another HANDLE."""
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    terminal = _terminal_goto_targets(proc)
    consts = constant_flags(proc, records)
    ends = {b for _, b in ranges}
    labels: set[int] = set()
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind != "EXEC" or not re.search(r"(?is)\bHANDLE\b", s.text):
                continue
            if _PUSH_POP.match(s.text):
                continue  # no label: the saved state is the program's own (pushed / aids)
            m = _HANDLE_LABELS.match(s.text)
            if not m:
                return None
            if m.group(1).upper() == "ABEND":
                names = re.findall(r"(?i)\bLABEL\s*\(\s*([A-Z0-9-]+)\s*\)", m.group(2))
            else:
                names = re.findall(r"(?i)\b[A-Z0-9]+\s*\(\s*([A-Z0-9-]+)\s*\)", m.group(2))
            for n in names:
                if n.upper() not in index:
                    return None
                labels.add(index[n.upper()])

    def ends_here(body: list) -> bool:
        """The body ends the task on every path, directly or by an unconditional PERFORM of a paragraph that does
        (its first paragraph, the one every run starts in: the rest of a THRU range is not assumed)."""
        if _ends(body, terminal, consts):
            return True
        for s in body:
            d = s.data
            if (
                s.kind == "PERFORM"
                and d.get("target") in index
                and not (d.get("times") or d.get("until") or d.get("varying") or s.body)
                and _ends(proc.paragraphs[index[d["target"]]].body, terminal, consts)
            ):
                return True
        return False

    out: dict[int, int] = {}
    for start in sorted(labels):
        k = start
        while k < len(proc.paragraphs):
            if ends_here(proc.paragraphs[k].body):
                break
            if k in ends:
                return None
            k += 1
        out[start] = min(k, len(proc.paragraphs) - 1)
    return out


@dataclass
class JumpPlan:
    """How the structured style emits a program's jumps (Gen takes each field)."""

    exit_gotos: set[tuple[int, int]]
    handle_exits: dict[int, int]
    ending_paths: dict[int, int]
    skips: set[tuple[int, int]]
    leaves: set[tuple[int, int]]
    leave_ranges: dict[tuple[int, int], set[int]]
    head: int | None = None  # det/loops.py: the loop head, and its arms that return
    arms: set[int] = field(default_factory=set)
    again: set[int] = field(default_factory=set)  # paragraphs whose body is a loop (the head; a GO TO itself)
    alter_targets: dict[int, list[str]] = field(default_factory=dict)
    guarded: bool = False  # a recursive PERFORM: each PERFORM is counted, to stop where the dispatcher does (C20)


def structurable(proc: S.Procedure, records: list | None = None) -> bool:
    """Whether paragraphs (and SECTIONs) can be plain methods called in order (jump_plan)."""
    return jump_plan(proc, records) is not None


def jump_plan(proc: S.Procedure, records: list | None = None) -> JumpPlan | None:
    """The structured style's jumps, or None (the dispatcher). Plain forms (_plan): no non-terminal GO TO (a GO TO
    DEPENDING only when every target returns, ends the task or is terminal), no SQL WHENEVER ... GO TO, no EXIT
    SECTION, and no PERFORM that can end an outer active range (range_exit_reentry). A cyclic PERFORM is taken with
    the C20 depth guard (JumpPlan.guarded) only in a program with none of GO TO / ALTER / HANDLE (cycle_blocker). Terminal GO TOs to paragraphs ending in GOBACK / STOP RUN /
    EXIT PROGRAM are emitted as direct tail calls. Also taken: GO TOs that are a return (exit_gotos) and HANDLE labels
    whose path ends the task (handle_exits). Only then, ALTER, a paragraph's GO TO itself and a loop head
    (det/loops.py)."""
    cyclic = performs_cyclically(proc)
    if range_exit_reentry(proc) or (cyclic and cycle_blocker(proc)):
        return None
    records = records or []
    plain = _plan(proc, records)
    if plain is not None:
        plain.guarded = cyclic
        return plain
    altered = LP.alter_targets(proc)
    if altered is None:
        return None
    view = LP.lowered(proc, altered)
    selfs = LP.self_gotos(view)
    for head in (None, *LP.head_candidates(view)):
        if head is None and not (altered or selfs):
            continue
        found = _plan(view, records, head, selfs, lowered=True)
        if found is not None:
            found.alter_targets = altered
            return found
    return None


def _plan(
    proc: S.Procedure,
    records: list,
    head: int | None = None,
    selfs: set[tuple[int, int]] | None = None,
    lowered: bool = False,
) -> JumpPlan | None:
    selfs = selfs or set()
    name = None if head is None else proc.paragraphs[head].name
    terminal = _terminal_goto_targets(proc)
    ranges = perform_ranges(proc)
    returns = exit_gotos(proc, ranges)
    paths = ending_paths(proc, ranges, constant_flags(proc, records), name)
    endings = ending_gotos(proc, paths, returns) - selfs
    skips = skip_gotos(proc, ranges, returns | endings)
    exits = handle_exits(proc, ranges, records)
    if skips:
        spans = [
            *ranges,
            (0, len(proc.paragraphs) - 1),
            *(exits or {}).items(),
            *((j, paths[j]) for _, j in endings),
        ]
        if not skips_nest(skips, spans):
            return None
    execs = " ".join(s.text for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "EXEC")
    if re.search(r"(?is)\bHANDLE\b", execs) and exits is None:
        return None
    arms: set[int] = set()
    back: set[tuple[int, int]] = set()  # GO TOs to the loop head
    if head is not None:
        names = terminal | {proc.paragraphs[j].name for j in (*paths, head)}
        found = LP.loop_arms(
            proc, head, paths, ranges, set(exits or {}), returns, lambda m: _ends(proc.paragraphs[m].body, names)
        )
        if found is None:
            return None
        arms = found
        back = {(i, head) for i in range(len(proc.paragraphs))}
    if lowered and (LP.recurses(endings, paths, head) or LP.cut_short(returns, endings, paths)):
        return None
    leaves, leave_ranges = LV.leave_gotos(
        proc,
        returns | skips | endings | selfs | back,
        terminal,
        set(exits or {}),
        lambda b: _ends(b, terminal),
    )  # #10902
    index = {p.name: i for i, p in enumerate(proc.paragraphs)}
    for i, p in enumerate(proc.paragraphs):
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                t = s.data.get("targets") or []
                if (
                    s.data.get("depending") is not None
                ):  # #10904: a switch whose every case returns, ends the task or tail-calls
                    if t and all((i, index.get(n, -1)) in returns | endings or n in terminal for n in t):
                        continue
                    return None
                if len(t) == 1 and (i, index.get(t[0], -1)) in returns | skips | endings | leaves | selfs | back:
                    continue
                if len(t) != 1 or t[0] not in terminal:
                    return None
                continue
            if s.kind in ("EXIT", "HOLE") and re.match(r"(?i)^\s*EXIT\s+SECTION\b", s.text):
                return None
            if s.kind == "EXEC" and re.search(r"(?is)\bWHENEVER\b.*\bGO\s*TO\b", s.text):
                return None
            if not lowered and (s.kind == "ALTER" or (s.kind == "HOLE" and re.match(r"(?i)\s*ALTER\b", s.text))):
                return None
    again = {i for i, _ in selfs} | ({head} if head is not None else set())
    paths = {j: k for j, k in paths.items() if any(t == j for _, t in endings)}
    return JumpPlan(returns, exits or {}, paths, skips, leaves, leave_ranges, head, arms, again)


def _empty_structured_paras(proc: S.Procedure) -> set[int]:
    """Indices of empty SECTION headers / EXIT-only paragraphs, pure no-ops in structured mode: no call is emitted to
    them, but each keeps its method and Javadoc (#8488)."""
    goto_targets: set[str] = set()
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind == "GOTO":
                goto_targets.update(s.data.get("targets") or [])
    pruned: set[int] = set()
    for i, p in enumerate(proc.paragraphs):
        if p.name in goto_targets:
            continue
        if all(s.kind in ("EXIT", "CONTINUE") and not (s.data.get("what") or []) for s in p.body):
            pruned.add(i)
    return pruned
