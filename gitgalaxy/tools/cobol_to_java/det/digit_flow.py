"""#10822: which MOVEs of a LINKed program certainly leave digits in every byte they write.

A forward must-analysis of "these bytes are digits", from the program's first statement and through its PERFORMs. A
byte is one of a WORKING-STORAGE or LOCAL-STORAGE record (a REDEFINES view is the same bytes). CICS gives each LINK a
fresh copy of that storage, so an unsigned DISPLAY integer with a digit VALUE starts as digits and nothing else does.

- a MOVE copies the sender's digits byte for byte (an unsigned DISPLAY integer receiver of an all-digit sender is all
  digits); a digit literal or ZERO writes digits; COMPUTE, ADD, SUBTRACT, MULTIPLY and DIVIDE leave their unsigned
  DISPLAY integer receivers digits (with SIZE ERROR: only one that already was);
- STRING DELIMITED BY SIZE, with no POINTER and no ON OVERFLOW, writes digit senders from the receiver's first byte on
  and leaves the rest as it was;
- FUNCTION CURRENT-DATE returns digits in every position but the 17th, the sign of the offset from Greenwich (IBM's
  21 characters), and so does a reference modification of it;
- EXEC CICS FORMATTIME writes digits at the offsets of each date and time text (IBM's formats);
- paths meet by intersection, loops run to a fixed point, RETURN / GOBACK / STOP RUN / ABEND end a path;
- a GO TO one later paragraph of the range being performed (or of the program's own fall-through) takes its state
  there;
- every other write forgets the items it names; any other EXEC CICS forgets each record it names; a CALL, a file verb
  and any other statement forget everything.

Any other GO TO (backward, out of the range, DEPENDING ON), ALTER, HANDLE, NEXT SENTENCE, SQL WHENEVER, a recursive
PERFORM or a statement the parser left as a hole prove nothing at all. A record holding a variable table is never known."""

from __future__ import annotations

from typing import Any

from gitgalaxy.tools.cobol_to_java.det import expr as E

Byte = tuple[int, int]  # (id of the record holding the storage, offset in it)
State = frozenset[Byte] | None  # the bytes that are digits; None: no path reaches here

_NOTHING: frozenset[Byte] = frozenset()
_CURRENT_DATE = tuple(i != 16 for i in range(21))  # which of FUNCTION CURRENT-DATE's characters are digits
_LOCAL = ("WORKING-STORAGE", "LOCAL-STORAGE")
# statements that write only what they name (bounded by the item)
_WRITES_NAMED = frozenset({"SET", "SET-BY", "SET-NULL", "INITIALIZE", "STRING", "UNSTRING", "INSPECT", "ACCEPT"})
_ENDS_TASK = frozenset({"RETURN", "XCTL", "ABEND"})
# Language Environment callable services: each sets only its own parameters
_LE_DATE_SERVICES = frozenset({"CEEDAYS", "CEELOCT"})
_RBA = frozenset({"RBA", "XRBA"})  # a WRITE that returns the record's address in RIDFLD


def receivers(s: Any) -> list[E.Ref]:
    """The items an arithmetic statement stores its result (or REMAINDER) in."""
    if s.kind not in ("COMPUTE", "ARITH"):
        return []
    pairs = [*(s.data.get("targets") or []), *(s.data.get("giving") or [])]
    remainder = s.data.get("remainder")
    return [ref for ref, _ in pairs] + ([] if remainder is None else [remainder])


class _Refuse(Exception):
    pass


def _meet(a: State, b: State) -> State:
    if a is None:
        return b
    return a if b is None else a & b


class _Flow:
    def __init__(self, proc: Any, records: list) -> None:
        self.paragraphs = proc.paragraphs
        self.items: dict[str, list[Any]] = {}
        self.roots = {r.name.upper(): r for r in records}
        self.proven: dict[int, bool] = {}
        self.stack: set[tuple[int, int]] = set()
        # the walk in progress: its paragraph, the end of its range, and the state each GO TO carries to a paragraph
        self.frame: tuple[int, int, dict[int, State]] = (0, 0, {})
        self.variable: set[int] = set()  # records holding a variable table: their offsets move, so nothing is known
        start: set[Byte] = set()
        for root in records:
            for it in root.walk():
                if it.depending:
                    self.variable.add(id(self.base(it)))
                self.items.setdefault(it.name.upper(), []).append(it)
                for cond in it.conditions:
                    self.items.setdefault(cond.name.upper(), []).append(it)
                if it.section in _LOCAL and self.digit_item(it) and len(it.values) == 1:
                    kind, value = it.values[0][:2]
                    spelling = getattr(value, "spelling", value)
                    if value == "ZEROS" if kind == "fig" else str(spelling).isdigit():
                        start.update(self.bytes_of(it))
        self.start = frozenset(b for b in start if b[0] not in self.variable)

    # ---- storage -----------------------------------------------------------------------------------------------
    @staticmethod
    def digit_item(it: Any) -> bool:
        if it.category != "NUMERIC" or it.usage != "DISPLAY" or it.signed or it.children or it.blank_when_zero:
            return False
        while it is not None:
            if it.occurs > 1:
                return False
            it = it.parent
        return True

    def base(self, it: Any) -> Any:
        top = it
        while top.parent is not None:
            top = top.parent
        seen = set()
        while top.redefines and top.name not in seen:
            seen.add(top.name)
            top = self.roots.get(top.redefines.upper(), top)
        return top

    def bytes_of(self, it: Any) -> list[Byte]:
        """One occurrence's bytes."""
        key = id(self.base(it))
        return [(key, at) for at in range(it.offset, it.offset + it.size)]

    def extent(self, it: Any) -> set[Byte]:
        """Every byte a write of `it` under any subscript or reference modification may touch: its whole table, or
        its whole record where a variable table moves offsets."""
        if id(self.base(it)) in self.variable:
            it = it.record or it
        a = it
        while a is not None:
            if a.occurs > 1:
                it = a
            a = a.parent
        key = id(self.base(it))
        return {(key, at) for at in range(it.offset, it.offset + it.size * it.occurs)}

    def resolve(self, ref: E.Ref) -> Any:
        found = []
        for it in self.items.get(ref.name.upper(), []):
            over, a = [], it.parent
            while a is not None:
                over.append(a.name.upper())
                a = a.parent
            if all(q.upper() in over for q in ref.qualifiers):
                found.append(it)
        return found[0] if len(found) == 1 else None

    def span(self, ref: E.Ref) -> tuple[Any, list[Byte]] | None:
        """(item, the bytes `ref` names), or None when they are not fixed."""
        it = self.resolve(ref)
        if it is None or ref.subscripts or it.name.upper() != ref.name.upper() or id(self.base(it)) in self.variable:
            return None
        a = it
        while a is not None:
            if a.occurs > 1:
                return None
            a = a.parent
        own = self.bytes_of(it)
        if ref.refmod is None:
            return it, own
        start, length = (self.integer(x) if x is not None else None for x in ref.refmod)
        if start is None or (ref.refmod[1] is not None and length is None):
            return None
        length = len(own) - start + 1 if length is None else length
        if start < 1 or length < 1 or start - 1 + length > len(own):
            return None
        return it, own[start - 1 : start - 1 + length]

    @staticmethod
    def integer(x: Any) -> int | None:
        spelling = getattr(getattr(x, "value", None), "spelling", None)
        return int(spelling) if isinstance(spelling, str) and spelling.isdigit() else None

    def forget(self, state: frozenset[Byte], words: list[str]) -> frozenset[Byte]:
        gone: set[Byte] = set()
        for word in words:
            for it in self.items.get(word, []):
                gone |= self.extent(it)
        return state - gone

    def forget_records(self, state: frozenset[Byte], words: list[str]) -> frozenset[Byte]:
        """Nothing is known of any record `words` names."""
        named = {id(self.base(it)) for word in words for it in self.items.get(word, [])}
        return frozenset(b for b in state if b[0] not in named)

    # ---- statements --------------------------------------------------------------------------------------------
    @staticmethod
    def written(kind: str, words: list[str]) -> list[str]:
        """The words naming what the statement writes: STRING / UNSTRING from INTO on, arithmetic from GIVING on;
        every word where neither is there to say."""
        mark = {"STRING": "INTO", "UNSTRING": "INTO", "ARITH": "GIVING"}.get(kind)
        return words[words.index(mark) :] if mark in words else words

    def move(self, s: Any, state: frozenset[Byte]) -> frozenset[Byte]:
        sender = s.data["from"]
        out = state
        written: list[Byte] = []
        for ref in s.data["to"]:
            target = self.span(ref)
            if target is None:
                # a name this walk does not know (RENAMES, a special register) may lie over anything
                out = self.forget(out, [ref.name.upper()]) if self.resolve(ref) else _NOTHING
                self.proven[id(s)] = False
                continue
            it, own = target
            digits = self.moved(sender, it, ref, len(own), state)
            out = (out - set(own)) | {b for b, d in zip(own, digits, strict=True) if d}
            if it.usage == "DISPLAY":  # a binary or packed receiver has no digit bytes to prove
                written += own
        self.proven[id(s)] = self.proven.get(id(s), True) and bool(written) and all(b in out for b in written)
        return out

    def moved(self, sender: Any, it: Any, ref: E.Ref, size: int, state: frozenset[Byte]) -> list[bool]:
        """Which of the receiver's `size` bytes a MOVE of `sender` leaves digits."""
        none = [False] * size
        if it.justified or it.blank_when_zero or it.usage != "DISPLAY":
            return none
        if it.category not in ("NUMERIC", "ALPHANUMERIC", "GROUP"):
            return none
        number = it.category == "NUMERIC" and ref.refmod is None
        if number and it.signed:
            return none
        if isinstance(sender, E.Fig):
            return [sender.kind == "ZEROS"] * size
        if isinstance(sender, E.Lit):
            text = getattr(sender.value, "spelling", sender.value)
            if not isinstance(text, str) or not text.isdigit():
                return none
            return [True] * size if number else [i < len(text) for i in range(size)]
        if isinstance(sender, E.Func):
            date = self.current_date(sender)
            if not date:
                return none
            return [all(date)] * size if number else (date + none)[:size]
        if not isinstance(sender, E.Ref):
            return none
        source = self.span(sender)
        if source is None:
            return none
        item, own = source
        if item.section not in _LOCAL:
            return none
        if number and item.category == "NUMERIC" and item.usage in ("BINARY", "COMP-5") and sender.refmod is None:
            return [True] * size  # a binary integer is always a number: its digits
        if item.usage != "DISPLAY":
            return none
        known = [b in state for b in own]
        if number and item.category != "GROUP":  # a numeric move: aligned, zero filled
            return [all(known)] * size
        if item.category == "NUMERIC" and sender.refmod is None and (item.signed or item.scale):
            return none
        return (known + none)[:size]  # a byte copy, space padded

    def current_date(self, sender: E.Func) -> list[bool]:
        """Which characters of `sender` are digits, when it is CURRENT-DATE or a fixed part of it; else []."""
        if sender.name != "CURRENT-DATE":
            return []
        if not sender.args:
            return list(_CURRENT_DATE)
        if len(sender.args) != 1 or not isinstance(sender.args[0], tuple) or sender.args[0][0] != "REFMOD":
            return []
        first, last = sender.args[0][1]
        start = self.integer(first)
        length = None if last is None else self.integer(last)
        if start is None or (last is not None and length is None):
            return []
        length = len(_CURRENT_DATE) - start + 1 if length is None else length
        if start < 1 or length < 1 or start - 1 + length > len(_CURRENT_DATE):
            return []
        return list(_CURRENT_DATE[start - 1 : start - 1 + length])

    def arithmetic(self, s: Any, state: frozenset[Byte], words: list[str]) -> frozenset[Byte]:
        refs = receivers(s)
        if any(self.resolve(ref) is None for ref in refs):
            return _NOTHING  # a name this walk does not know may lie over anything
        # ADD / SUBTRACT / ... without GIVING: every item named is forgotten, so an operand too
        out = self.forget(
            state, [ref.name.upper() for ref in refs] if s.kind == "COMPUTE" else self.written(s.kind, words)
        )
        for ref in refs:
            target = self.span(ref)
            if target and ref.refmod is None and self.digit_item(target[0]):
                out = out | set(target[1])
        return out

    def cics(self, s: Any, words: list[str], state: frozenset[Byte]) -> State:
        from gitgalaxy.tools.cobol_to_java.det.cics import DATE_FORMS, CicsError, _arg, parse_exec
        from gitgalaxy.tools.cobol_to_java.det.cics_system import _digit_text
        from gitgalaxy.tools.cobol_to_java.det.link_readonly import _words

        try:
            verb, opts = parse_exec(s.text)
        except CicsError:
            raise _Refuse from None
        first = verb[0] if verb else ""
        if first in ("HANDLE", "IGNORE"):
            raise _Refuse
        handled = bool(opts.keys() & {"RESP", "RESP2", "NOHANDLE"})
        if first in _ENDS_TASK and not handled:
            return None
        if first != "FORMATTIME":  # it writes its operands' storage alone: forget each named record, overruns included
            # a file WRITE / REWRITE reads FROM and RIDFLD (an RBA's RIDFLD is returned): it sets only its answers
            if first in ("WRITE", "REWRITE") and opts.keys() & {"FILE", "DATASET"} and not opts.keys() & _RBA:
                words = [w for k in ("RESP", "RESP2") for w in _words(opts.get(k) or "")]
            return self.forget_records(state, words)
        out = self.forget(state, words)
        for form in (*DATE_FORMS, "TIME"):
            if form not in opts:
                continue
            option = "TIMESEP" if form == "TIME" else "DATESEP"
            if opts.get(option):  # a separator of the program's own: its length is not proven
                continue
            bare = '":"' if form == "TIME" else '"/"'
            text = _digit_text("HHMMSS" if form == "TIME" else form, bare if option in opts else '""')
            name, *qualifiers = [w.strip() for w in _arg(opts[form]).upper().split(" OF ")]
            target = self.span(E.Ref(name, qualifiers))
            if text is None or target is None:
                continue
            out = out | {b for i, b in enumerate(target[1]) if i in text[1]}
        return state & out if handled else out  # INVREQ writes nothing

    def string(self, s: Any, state: frozenset[Byte], words: list[str]) -> frozenset[Byte]:
        """STRING from the first byte of a plain item, all of it digits: those bytes are digits, the rest unmoved."""
        d, own, total = s.data, None, 0
        ref = d["into"]
        if d["pointer"] is None and ref.refmod is None:
            target = self.span(ref)
            if target is not None and target[0].usage == "DISPLAY" and not target[0].justified:
                own = target[1]
        for sources, delim in d["parts"]:
            for sender in sources:
                size = self.digits_sent(sender, state) if delim is None else None
                if size is None:
                    own = None
                else:
                    total += size
        self.proven[id(s)] = self.proven.get(id(s), True) and own is not None
        if own is None:
            return self.forget(state, self.written(s.kind, words))
        return state | set(own[:total])

    def digits_sent(self, sender: Any, state: frozenset[Byte]) -> int | None:
        """How many bytes STRING takes from `sender` by SIZE, when every one is a digit; else None."""
        if isinstance(sender, E.Lit):
            text = getattr(sender.value, "spelling", sender.value)
            return len(text) if isinstance(text, str) and text.isdigit() else None
        if not isinstance(sender, E.Ref):
            return None
        source = self.span(sender)
        if source is None:
            return None
        it, own = source
        if it.section not in _LOCAL or it.usage != "DISPLAY" or it.signed or not all(b in state for b in own):
            return None
        return len(own)

    def statement(self, s: Any, state: frozenset[Byte], words: list[str]) -> State:
        kind = s.kind
        if "ADDRESS" in words:  # a pointer to storage lets another program write it unnamed
            raise _Refuse
        if kind == "EXIT" and s.data.get("what") not in (None, [], ["PROGRAM"]):
            raise _Refuse  # EXIT PARAGRAPH / PERFORM leaves statements unrun
        if kind == "MOVE":
            return self.move(s, state)
        if kind == "IF":
            return _meet(self.run(s.body, state), self.run(s.orelse, state))
        if kind == "EVALUATE":
            out: State = state
            for _, body in s.whens:
                out = _meet(out, self.run(body, state))
            return out
        if kind == "PERFORM":
            return self.perform(s, state, words)
        if kind in ("GOBACK", "STOP") or (kind == "EXIT" and s.data.get("what") == ["PROGRAM"]):
            return None
        if kind in ("CONTINUE", "DISPLAY", "EXIT"):
            return state
        if s.whens or s.body or s.orelse:
            raise _Refuse
        out = state
        if kind in ("COMPUTE", "ARITH"):
            out = self.arithmetic(s, state, words)
        elif kind == "STRING" and not s.phrases:
            out = self.string(s, state, words)
        elif kind in _WRITES_NAMED:
            out = self.forget(state, self.written(kind, words))
        elif kind == "CALL" and s.data.get("dynamic") is None and s.data["program"] in _LE_DATE_SERVICES:
            out = self.forget_records(state, words)
        elif words[:2] == ["EXEC", "CICS"]:
            after = self.cics(s, words, state)
            if after is None:
                return None
            out = after
        elif words[:2] == ["EXEC", "SQL"]:
            from gitgalaxy.tools.cobol_to_java.det.link_readonly import _sql_written

            if "WHENEVER" in words:
                raise _Refuse
            written = _sql_written(words)
            out = (
                _NOTHING if written is None else self.forget(state, [words[i] for i in written] + ["SQLCA", "SQLCODE"])
            )
        elif kind == "GOTO":
            self.goto(s, state)
            return None
        elif kind in ("ALTER", "HOLE", "NEXT-SENTENCE"):
            raise _Refuse
        else:
            out = _NOTHING
        if s.phrases:
            after = self.forget(out, self.written(kind, words))
            out = state & out  # SIZE ERROR leaves a COMPUTE's target as it was
            for body in s.phrases.values():
                ran = self.run(body, out & after)
                out = out if ran is None else out & ran
        return out

    def perform(self, s: Any, state: frozenset[Byte], words: list[str]) -> State:
        d = s.data
        loop = any(d.get(k) is not None for k in ("times", "until", "varying"))
        if d.get("varying") is not None:
            state = self.forget(state, words)

        def once(at: frozenset[Byte]) -> State:
            if d.get("target") is None:
                return self.run(s.body, at)
            return self.perform_range(d["target"], d.get("thru") or d["target"], at)

        if not loop:
            return once(state)
        while True:
            after = once(state)
            if d.get("varying") is not None and after is not None:
                after = self.forget(after, words)
            narrowed = state if after is None else state & after
            if narrowed == state:
                return state
            state = narrowed

    def indexes(self, name: str) -> list[int]:
        found = [i for i, p in enumerate(self.paragraphs) if (p.section or "").upper() == name]
        found = found or [i for i, p in enumerate(self.paragraphs) if p.name.upper() == name]
        if not found:
            raise _Refuse
        return found

    def perform_range(self, target: str, thru: str, state: frozenset[Byte]) -> State:
        span = (self.indexes(target)[0], self.indexes(thru)[-1])
        if span in self.stack or span[1] < span[0]:
            raise _Refuse
        self.stack.add(span)
        out = self.walk(span[0], span[1] + 1, state)
        self.stack.discard(span)
        return out

    def walk(self, start: int, stop: int, state: State) -> State:
        """The state after the paragraphs [start, stop), fallen through in order and joined by their forward GO TOs."""
        outer = self.frame
        jumps: dict[int, State] = {}
        for at in range(start, stop):
            state = _meet(state, jumps.pop(at, None))
            self.frame = (at, stop, jumps)
            state = self.run(self.paragraphs[at].body, state)
        self.frame = outer
        return state

    def goto(self, s: Any, state: frozenset[Byte]) -> None:
        """Carry `state` to the target of a plain GO TO to a later paragraph of this walk; anything else is refused."""
        targets = s.data["targets"]
        if s.data.get("depending") is not None or len(targets) != 1:
            raise _Refuse
        found = self.indexes(targets[0])
        if len(found) > 1 and (self.paragraphs[found[0]].section or "").upper() != targets[0]:
            raise _Refuse  # a paragraph name two sections share
        at, stop, jumps = self.frame
        if not at < found[0] < stop:
            raise _Refuse
        jumps[found[0]] = _meet(jumps.get(found[0]), state)

    def run(self, stmts: list, state: State) -> State:
        from gitgalaxy.tools.cobol_to_java.det.link_readonly import _words

        for s in stmts:
            if state is None:
                return None
            state = self.statement(s, state, _words(s.text))
        return state


def digit_moves(proc: Any, records: list) -> set[int]:
    """The id() of each MOVE or STRING statement of `proc` that, on every path reaching it, leaves digits in every
    byte of its DISPLAY receivers. Empty when anything makes the program's paths uncertain."""
    try:
        flow = _Flow(proc, records)
        flow.walk(0, len(proc.paragraphs), flow.start)
    except (_Refuse, RecursionError):
        return set()
    return {key for key, ok in flow.proven.items() if ok}
