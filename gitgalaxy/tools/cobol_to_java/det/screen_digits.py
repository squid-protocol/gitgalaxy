"""#10822: which MOVEs of text into an unsigned integer certainly take digits: a class test guarded them, or
digit_flow's own facts show them (FUNCTION CURRENT-DATE, EXEC CICS FORMATTIME, a copy of digits).

A screen field is `PIC X`; a program tests it `IF x NOT NUMERIC`, fails through a flag, and moves it into a `PIC 9` item
only while the flag says all was well. `digit_flow`'s walk is run here with two more kinds of fact:

- after `IF x NOT NUMERIC`, the ELSE path knows x's bytes are digits (`IF x NUMERIC`: the THEN path). The same is read
  through NOT / AND / OR (the ELSE of `x NOT NUMERIC OR y`), and in `EVALUATE TRUE`, where a later WHEN, WHEN OTHER and
  the end with no WHEN taken know that every earlier WHEN was false;
- "while the flag is true, these bytes are digits": a MOVE of a literal outside the 88's values makes it hold for every
  candidate sender, any other write over the flag keeps only what holds anyway, and `IF <88 name>` turns it back into
  plain knowledge on its THEN path.

Nothing is known at the start. A condition proves only what holds on every way of reaching that path. `HANDLE ABEND LABEL` is followed only where the
handler ends the task, so no state comes back from it; every other HANDLE refuses as before.
A `RETURN` / `XCTL` that succeeds does not come back, so right after one with `RESP(x)` the ELSE path of
`IF x NOT = DFHRESP(NORMAL)` is never run.
One MOVE may send to other items beside the unsigned integers: only the numeric ones must receive digits, and no
receiver may overlap the sender.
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


class _Guarded(F._Flow):
    def __init__(
        self,
        proc: Any,
        records: list,
        senders: set[F.Byte],
        flag: tuple[Any, Any] | None,
        mixed: dict[int, list[F.Byte]],
    ) -> None:
        super().__init__(proc, records)
        self.mixed = mixed  # MOVE -> the numeric receivers' bytes, where it also sends to an item that is not one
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
        before = self.proven.get(id(s), True)
        out = super().move(s, state)
        if id(s) in self.mixed:  # a shorter sender leaves spaces in an alphanumeric receiver: no matter
            self.proven[id(s)] = before and all(b in out for b in self.mixed[id(s)])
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
        then = state | self.known(cond, True, state)
        other: F.State = None if dead else state | self.known(cond, False, state)
        return F._meet(self.run(s.body, then), self.run(s.orelse, other))

    def evaluate(self, s: Any, state: frozenset[F.Byte]) -> F.State:
        """EVALUATE TRUE: the WHENs are tried in order, so each one starts where every earlier one was false."""
        rest = state
        out: F.State = None
        other = False
        for at, (conds, body) in enumerate(s.whens):
            if conds is None:
                other = True
                out = F._meet(out, self.run(body, rest))
                continue
            tests = [self.when_condition(objs) for objs in conds]
            entries = [rest | self.known(cond, truth, rest) for cond, truth in tests]
            out = F._meet(out, self.run(body, frozenset.intersection(*entries)))
            # a WHEN with no statements before WHEN OTHER: nothing is claimed of its being false there
            if body or at == len(s.whens) - 1:
                for cond, truth in tests:
                    rest = rest | self.known(cond, not truth, rest)
        return out if other else F._meet(out, rest)

    @staticmethod
    def when_condition(objs: list) -> tuple[Any, bool]:
        """(the condition a WHEN object of EVALUATE TRUE tests, the value that takes the branch); (None, True) for any
        object that says nothing."""
        kind, value, _, negated = objs[0]
        if kind == "COND":
            return value, not negated
        if kind == "VALUE" and isinstance(value, E.Ref):
            return E.CondName(value), not negated
        return None, True

    def known(self, cond: Any, truth: bool, state: frozenset[F.Byte]) -> set[F.Byte]:
        """The bytes `cond` being `truth` shows are digits, beyond what `state` holds."""
        if isinstance(cond, E.Not):
            return self.known(cond.cond, not truth, state)
        if isinstance(cond, (E.And, E.Or)):
            left, right = self.known(cond.left, truth, state), self.known(cond.right, truth, state)
            # a true AND / a false OR settles both sides; otherwise only what either side alone would show
            return left | right if isinstance(cond, E.And) == truth else left & right
        if isinstance(cond, E.ClassCond):
            if cond.kind == "NUMERIC" and truth != cond.negated and isinstance(cond.operand, E.Ref):
                target = self.span(cond.operand)
                if target is not None and target[0].usage == "DISPLAY" and target[0].category == "ALPHANUMERIC":
                    return set(target[1])
        elif (
            truth
            and self.item is not None
            and isinstance(cond, E.CondName)
            and cond.abbrev is None
            and not cond.ref.subscripts
            and cond.ref.name.upper() == self.cond.name.upper()
            and self.resolve(cond.ref) is self.item
        ):
            return {(b[0], b[1] - _IF_FLAG) for b in state if b[1] >= _IF_FLAG}
        return set()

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
        if s.kind == "IF":
            out = self.branch(s, state)
        elif s.kind == "EVALUATE" and s.data.get("subjects") == ["TRUE"] and "ADDRESS" not in words:
            out = self.evaluate(s, _unreturned(state))
        else:
            out = super().statement(s, _unreturned(state), words)
        if out is not None and flagged and s.kind not in _NOT_WRITES:
            out = self.reopened(out)
        return self.closed(out)


def _whole_number(flow: F._Flow, it: Any, size: int) -> bool:
    """An unsigned DISPLAY integer that holds `size` digits without truncation or scaling."""
    return flow.digit_item(it) and not it.scale and not it.p_scaled and it.size >= size


def _text(item: Any, ref: E.Ref) -> bool:
    """Whether a MOVE of `ref` sends it as alphanumeric text: a PIC X item, or a part of a group. A whole group is
    copied byte for byte into the receiver, which a number's store does not do."""
    return item.category == "ALPHANUMERIC" or (item.category == "GROUP" and ref.refmod is not None)


def _tests(s: Any) -> list:
    """The conditions an IF, or an EVALUATE TRUE, branches on."""
    if s.kind == "IF":
        return [s.data.get("cond")]
    if s.kind != "EVALUATE" or s.data.get("subjects") != ["TRUE"]:
        return []
    return [_Guarded.when_condition(objs)[0] for conds, _ in s.whens for objs in conds or []]


def _leaves(cond: Any) -> Any:
    """The simple conditions inside NOT / AND / OR."""
    if isinstance(cond, E.Not):
        yield from _leaves(cond.cond)
    elif isinstance(cond, (E.And, E.Or)):
        yield from _leaves(cond.left)
        yield from _leaves(cond.right)
    else:
        yield cond


def screen_moves(proc: Any, records: list) -> set[int]:
    """The id() of each MOVE of one item into unsigned DISPLAY integers that, on every path reaching it, sends digits.
    Empty when anything makes the program's paths uncertain."""
    stmts = [s for p in proc.paragraphs for s in _statements(p.body)]
    try:
        probe = F._Flow(proc, records)
        wanted: set[int] = set()
        senders: set[F.Byte] = set()
        mixed: dict[int, list[F.Byte]] = {}
        for s in stmts:
            if s.kind != "MOVE" or not isinstance(s.data["from"], E.Ref):
                continue
            source = probe.span(s.data["from"])
            targets = [probe.span(ref) for ref in s.data["to"]]
            if source is None or not _text(source[0], s.data["from"]):
                continue
            size = len(source[1])
            spans = [t for t in targets if t is not None]
            numbers = [t for t in spans if t[0].category == "NUMERIC"]
            if len(spans) != len(targets) or not numbers:
                continue
            if not all(_whole_number(probe, t[0], size) for t in numbers):
                continue
            if len(spans) > 1 and any(set(t[1]) & set(source[1]) for t in spans):
                continue  # an overlapped sender: what a later receiver gets is not the guarded bytes
            wanted.add(id(s))
            senders.update(source[1])
            if len(numbers) != len(spans):
                mixed[id(s)] = [b for t in numbers for b in t[1]]
        if not wanted:
            return set()
        flags: dict[int, tuple[Any, Any] | None] = {0: None}  # no flag: a move inside the guard itself
        for cond in (leaf for s in stmts for c in _tests(s) for leaf in _leaves(c)):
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
            flow = _Guarded(proc, records, senders, flag, mixed)
            flow.walk(0, len(proc.paragraphs), frozenset())  # nothing is digits at the start
            proven |= {key for key, ok in flow.proven.items() if ok}
    except (F._Refuse, RecursionError):
        return set()
    return proven & wanted
