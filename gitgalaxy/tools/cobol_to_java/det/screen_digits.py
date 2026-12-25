"""#10822: which MOVEs into an unsigned integer certainly take digits, because a class test guarded them.

A screen field is `PIC X`; a program tests it `IF x NOT NUMERIC`, fails through a flag, and moves it into a `PIC 9` item
only while the flag says all was well. `digit_flow`'s walk is run here with two more kinds of fact:

- after `IF x NOT NUMERIC`, the ELSE path knows x's bytes are digits (`IF x NUMERIC`: the THEN path);
- "while the flag is true, these bytes are digits": a MOVE of a literal outside the 88's values makes it hold for every
  candidate sender, any other write over the flag keeps only what holds anyway, and `IF <88 name>` turns it back into
  plain knowledge on its THEN path.

Nothing is known at the start. A compound condition proves nothing. `HANDLE ABEND LABEL` is followed only where the
handler ends the task, so no state comes back from it; every other HANDLE refuses as before.
A `RETURN` / `XCTL` that succeeds does not come back, so right after one with `RESP(x)` the ELSE path of
`IF x NOT = DFHRESP(NORMAL)` is never run.
A conditional fact is held as the byte's offset shifted by `_IF_FLAG`, so whatever forgets a record drops both."""

from __future__ import annotations

from typing import Any

from gitgalaxy.tools.cobol_to_java.det import digit_flow as F
from gitgalaxy.tools.cobol_to_java.det import expr as E

_IF_FLAG = 1 << 40  # an offset no record reaches
_NOT_WRITES = frozenset({"MOVE", "IF", "EVALUATE", "PERFORM", "CONTINUE", "DISPLAY", "EXIT", "GOTO"})


def _held(byte: F.Byte) -> F.Byte:
    return byte[0], byte[1] + _IF_FLAG


def _unreturned(state: frozenset[F.Byte]) -> frozenset[F.Byte]:
    """`state` without the marks of a RETURN / XCTL just passed: another statement has run."""
    return frozenset(b for b in state if not isinstance(b[0], tuple))


def _statements(stmts: list) -> Any:
    for s in stmts:
        yield s
        for body in (s.body, s.orelse, *[b for _, b in s.whens], *s.phrases.values()):
            yield from _statements(body)


def _numeric_test(cond: Any) -> tuple[E.Ref, bool] | None:
    """(the operand, whether the condition being true means it is numeric) of a lone NUMERIC class test."""
    negated = False
    while isinstance(cond, E.Not):
        cond, negated = cond.cond, not negated
    if not isinstance(cond, E.ClassCond) or cond.kind != "NUMERIC" or not isinstance(cond.operand, E.Ref):
        return None
    return cond.operand, negated == cond.negated


class _Guarded(F._Flow):
    def __init__(self, proc: Any, records: list, senders: set[F.Byte], flag: tuple[Any, Any] | None) -> None:
        super().__init__(proc, records)
        self.senders = senders  # the bytes a conditional fact is worth holding for
        self.item: Any
        self.cond: Any  # its 88 name
        self.item, self.cond = flag if flag else (None, None)
        self.flag_bytes = set(self.bytes_of(self.item)) if flag else set()

    def extent(self, it: Any) -> set[F.Byte]:
        real = super().extent(it)
        return real | {_held(b) for b in real}

    # ---- the facts ---------------------------------------------------------------------------------------------
    @staticmethod
    def plain(state: frozenset[F.Byte]) -> frozenset[F.Byte]:
        return frozenset(b for b in state if b[1] < _IF_FLAG)

    def closed(self, state: F.State) -> F.State:
        """What is digits anyway is digits while the flag is true."""
        if state is None or self.item is None:
            return state
        return state | {_held(b) for b in self.plain(state) & self.senders}

    def reopened(self, state: frozenset[F.Byte]) -> frozenset[F.Byte]:
        """The flag may now be true: only what holds anyway."""
        kept = self.plain(state)
        return kept | {_held(b) for b in kept & self.senders}

    def clears(self, sender: Any) -> bool:
        text = getattr(getattr(sender, "value", None), "spelling", getattr(sender, "value", None))
        if not isinstance(sender, E.Lit) or not isinstance(text, str):
            return False
        values = [value for kind, value in (v[:2] for v in self.cond.values) if kind == "lit"]
        if len(values) != len(self.cond.values):
            return False  # a figurative or a range: not compared
        size = self.item.size
        return all(str(getattr(v, "spelling", v)).ljust(size) != text[:size].ljust(size) for v in values)

    # ---- statements --------------------------------------------------------------------------------------------
    def move(self, s: Any, state: frozenset[F.Byte]) -> frozenset[F.Byte]:
        out = super().move(s, state)
        cleared = opened = False
        for ref in s.data["to"]:
            target = self.span(ref)
            if target is not None:
                out = out - {_held(b) for b in target[1]}
            if self.item is None:
                continue
            it = self.resolve(ref)
            if it is self.item and target is not None and ref.refmod is None and self.clears(s.data["from"]):
                cleared = True
            elif it is None or self.extent(it) & self.flag_bytes:
                opened = True
        if opened:
            out = self.reopened(out)
        elif cleared:
            out = out | {_held(b) for b in self.senders}
        return out

    def branch(self, s: Any, state: frozenset[F.Byte]) -> F.State:
        cond = s.data.get("cond")
        dead = self.never_normal(cond, state)
        state = _unreturned(state)
        then: F.State = state
        other: F.State = None if dead else state
        tested = _numeric_test(cond)
        if tested is not None:
            target = self.span(tested[0])
            if target is not None and target[0].usage == "DISPLAY" and target[0].category == "ALPHANUMERIC":
                if tested[1]:
                    then = state | set(target[1])
                else:
                    other = None if dead else state | set(target[1])
        elif (
            self.item is not None
            and isinstance(cond, E.CondName)
            and cond.abbrev is None
            and not cond.ref.subscripts
            and cond.ref.name.upper() == self.cond.name.upper()
            and self.resolve(cond.ref) is self.item
        ):
            then = state | {(b[0], b[1] - _IF_FLAG) for b in state if b[1] >= _IF_FLAG}
        return F._meet(self.run(s.body, then), self.run(s.orelse, other))

    def never_normal(self, cond: Any, state: frozenset[F.Byte]) -> bool:
        """`x NOT = DFHRESP(NORMAL)` where x is the RESP of a RETURN / XCTL that has just come back: always true."""
        rel = cond.cond if isinstance(cond, E.Not) else None
        if not isinstance(rel, E.Rel) or rel.op != "=" or not isinstance(rel.left, E.Ref):
            return False
        if not isinstance(rel.right, E.Lit) or rel.right.value != 0:
            return False
        item = self.resolve(rel.left)
        return item is not None and (("RESP", id(item)), 0) in state

    def cics(self, s: Any, words: list[str], state: frozenset[F.Byte]) -> F.State:
        from gitgalaxy.tools.cobol_to_java.det.cics import CicsError, _arg, parse_exec

        try:
            verb, opts = parse_exec(s.text)
        except CicsError:
            raise F._Refuse from None
        if verb == ["HANDLE", "ABEND"] and set(opts) == {"CANCEL"}:
            return state
        if verb == ["HANDLE", "ABEND"] and set(opts) == {"LABEL"}:
            self.handler(str(opts["LABEL"]).strip().upper())
            return state
        if verb[:1] == ["RECEIVE"] and "INTO" not in opts:
            return frozenset()  # RECEIVE MAP writes the map's own record, unnamed
        out = super().cics(s, words, state)
        if out is not None and verb in (["RETURN"], ["XCTL"]) and "RESP" in opts:
            name, *qualifiers = [w.strip() for w in _arg(opts["RESP"]).upper().split(" OF ")]
            item = self.resolve(E.Ref(name, qualifiers))
            if item is not None:
                mark: Any = (("RESP", id(item)), 0)  # not a byte: only `never_normal` reads it
                out = out | {mark}
        return out

    def handler(self, label: str) -> None:
        """Walk the abend label's range from nothing known; refuse unless it ends the task by itself."""
        if self.perform_range(label, label, frozenset()) is not None:
            raise F._Refuse

    def statement(self, s: Any, state: frozenset[F.Byte], words: list[str]) -> F.State:
        flagged = self.item is not None and any(
            self.base(it) is self.base(self.item) for word in words for it in self.items.get(word, [])
        )
        if s.kind == "PERFORM" and s.data.get("varying") is not None and flagged:
            raise F._Refuse
        out = self.branch(s, state) if s.kind == "IF" else super().statement(s, _unreturned(state), words)
        if out is not None and flagged and s.kind not in _NOT_WRITES:
            out = self.reopened(out)
        return self.closed(out)


def _whole_number(flow: F._Flow, it: Any, size: int) -> bool:
    """An unsigned DISPLAY integer that holds `size` digits without truncation or scaling."""
    return flow.digit_item(it) and not it.scale and not it.p_scaled and it.size >= size


def screen_moves(proc: Any, records: list) -> set[int]:
    """The id() of each MOVE of one item into an unsigned DISPLAY integer that, on every path reaching it, sends digits.
    Empty when anything makes the program's paths uncertain."""
    stmts = [s for p in proc.paragraphs for s in _statements(p.body)]
    try:
        probe = F._Flow(proc, records)
        wanted: set[int] = set()
        senders: set[F.Byte] = set()
        for s in stmts:
            if s.kind != "MOVE" or not isinstance(s.data["from"], E.Ref):
                continue
            source = probe.span(s.data["from"])
            targets = [probe.span(ref) for ref in s.data["to"]]
            if source is None or source[0].category != "ALPHANUMERIC":
                continue
            size = len(source[1])
            if all(t is not None and _whole_number(probe, t[0], size) for t in targets):
                wanted.add(id(s))
                senders.update(source[1])
        if not wanted:
            return set()
        flags: dict[int, tuple[Any, Any] | None] = {0: None}  # no flag: a move inside the guard itself
        for s in stmts:
            cond = s.data.get("cond") if s.kind == "IF" else None
            if not isinstance(cond, E.CondName):
                continue
            item = probe.resolve(cond.ref)
            if item is None or item.section not in F._LOCAL or id(probe.base(item)) in probe.variable:
                continue
            for c in item.conditions:
                if c.name.upper() == cond.ref.name.upper():
                    flags[id(c)] = (item, c)
        proven: set[int] = set()
        for flag in flags.values():
            flow = _Guarded(proc, records, senders, flag)
            flow.walk(0, len(proc.paragraphs), frozenset())  # nothing is digits at the start
            proven |= {key for key, ok in flow.proven.items() if ok}
    except (F._Refuse, RecursionError):
        return set()
    return proven & wanted
