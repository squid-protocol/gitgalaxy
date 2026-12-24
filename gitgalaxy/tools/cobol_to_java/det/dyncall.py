"""#4736: CALL identifier -- the program names the identifier can hold when the CALL runs, from the source alone.

IBM Enterprise COBOL, CALL statement: with a data item as the program, "the program-name is the content of
identifier-1" and the program is found when the CALL runs (a dynamic call); a name that finds no program is the
CALL's exception condition (ON EXCEPTION, else the run unit ends). The port dispatches over the names the item can
hold and refuses by name when it cannot know them:

  1. A MOVE of a literal (or of an item whose content is known) earlier in the same paragraph, on the CALL's own path,
     with nothing between it and the CALL that can change the item -- the one value that reaches the CALL; else
  2. an item with a VALUE clause whose every other write in the program is such a MOVE: the VALUE and each MOVEd
     value (the VALUE table of DBB epscsmrt: `MOVE CALLED-PROGRAM-NAME(1) TO WS-CALLED-PROGRAM`).

A "known" source is a literal, or an alphanumeric item that nothing in the program writes (or overlaps through a
REDEFINES or a group) whose VALUE clauses (through a REDEFINES table too) fix the bytes, subscripted by literals only.
Anything else -- a READ INTO, a STRING, a group MOVE, the item passed to a CALL, a MOVE from COMMAREA data, a
computed subscript, an item with no VALUE, a CALL inside a loop that rewrites the item -- is named in the refusal.

#11688: the same reading names what the PROGRAM(data-name) of an EXEC CICS LINK / XCTL, and the TRANSID(data-name)
of a RETURN / START / RUN, holds, for the det contract only (`resolved`): the translator does not dispatch over them
here. For the contract alone, a table element as the name (a menu: `XCTL PROGRAM(OPT-PGMNAME(WS-OPTION))`) is every
name the constant table holds: each element the subscript can reach, where nothing writes the table. An element no
VALUE clause touches (a spare slot of a table longer than its data) holds no name."""

from __future__ import annotations

import itertools
import re
from decimal import Decimal

import gitgalaxy.tools.cobol_to_java.det.expr as E
import gitgalaxy.tools.cobol_to_java.det.layout as L
import gitgalaxy.tools.cobol_to_java.det.stmt as S
from gitgalaxy.tools.cobol_to_java.det.cics_common import LIBRARY, CicsError, _extents, _occurs_chain, parse_exec

_WORD = re.compile(r"[A-Z0-9][A-Z0-9-]*")
# a program name the port matches: IBM's PGMNAME(COMPAT) names are at most 8 characters, uppercase (PGMNAME(MIXED) /
# LONGUPPER names are not modelled)
_NAME = re.compile(r"[A-Z0-9@#$]{1,8}")
# IBM CICS TS command reference: PROGRAM(name) of these commands is input only, as is TRANSID(name) of RETURN, START
# and RUN. ASSIGN PROGRAM sets it, and INQUIRE PROGRAM does in its browse form (NEXT): both stay writers.
_PROGRAM_IS_INPUT = (("LINK",), ("XCTL",), ("LOAD",), ("RELEASE",), ("HANDLE", "ABEND"))
_TRANSID_IS_INPUT = ("RETURN", "START", "RUN")
# a direct INQUIRE PROGRAM(name) reads the name; with any other option than these it is not claimed to
_INQUIRE_BY_NAME = {"PROGRAM", "NOHANDLE", "RESP", "RESP2"}
# the option that names what an effect of the contract runs
_NAMED_BY = {"LINK": "PROGRAM", "XCTL": "PROGRAM", **dict.fromkeys(_TRANSID_IS_INPUT, "TRANSID")}
# statements that write no data item of their own (their nested statements are walked on their own)
_READ_ONLY = {"DISPLAY", "GOTO", "CONTINUE", "EXIT", "GOBACK", "STOP", "NEXT-SENTENCE", "IF", "EVALUATE"}
# IBM's Db2 SQLCA formatter: the text is Db2's message catalogue (register Q5); DSNTIAC, its CICS interface,
# is the stand-in det/cobolrt/le/Dsntiac.java (#5858) and no longer refused; ZUIDSTCK (zECS's store-clock wrapper) is
# the stand-in Zuidstck.java (#5945, X47)
REFUSED_BY_NAME = {
    "DSNTIAR": "DSNTIAR: Db2's message text is not modelled (register Q5)",
    # #5106, #11114: IBM LE CEEHDLR / CEEHDLU register and unregister a user condition handler that LE calls, with the
    # condition token, when a condition is raised in the enclosing stack frame (DBB epscsmrd:
    # REGISTER-EXCEPTION-HANDLER). A LITERAL `CALL 'CEEHDLR'` is modelled (SET TO ENTRY, LE's dispatch of a raised
    # condition to the handler stack and the handler's RESUME / PERCOLATE result: ASSUMED, register L8); what is
    # refused here is a CALL whose program name is a data item, which the port cannot tie to a registration. A
    # registration that never runs its handler would hide the handler's effect, so it is refused, never a silent
    # no-op and never a CEE000 the port invented.
    # (#11114: an item holding only that name, VALUE once and no other mention, is no dynamic CALL: det/bll.alias_calls
    # rewrites its CALLs to the literal before this is reached; what is refused here is any other item.)
    # the three LE services whose lowering needs the CALL's own text (det/bll.py rewrites a literal CALL 'CEE3SRP' with
    # its SERVICE LABEL and a literal CALL 'CEESGL' with the jump after it, and guards FUNCTION NUMVAL in a unit with a
    # literal CALL 'CEEHDLR'; program._le_token_pointers reads the token of a literal CEEHDLR): a dynamic CALL of one
    # would skip those, so it is refused. CEEHDLU, CEEMGET, CEEMSG and CEEMRCE read nothing of the sort: a dynamic CALL of one
    # is lowered as the literal one is (#11114, ASSUMED, register L8).
    "CEEHDLR": "CEEHDLR: registering an LE user condition handler is not modelled from a dynamic CALL (only a "
    "literal CALL 'CEEHDLR' is: the NUMVAL guard, the token's kind and the handler's SET TO ENTRY are read from the "
    "text of a literal CALL; ASSUMED, register L8)",
    "CEESGL": "CEESGL: signalling an LE condition is not modelled from a dynamic CALL (only a literal one is: the "
    "jump after it to a SERVICE LABEL is made from the text of a literal CALL; ASSUMED, register L8)",
    "CEE3SRP": "CEE3SRP: setting an LE resume point is not modelled from a dynamic CALL (only a literal one is: its "
    "SERVICE LABEL is made from the text of a literal CALL; ASSUMED, register L8)",
}

# the services a dynamic CALL reaches that no estate program or library routine stands behind: CEE3ABD and CEECMI, and
# the LE condition services lowered as a literal CALL is (#11114, ASSUMED, register L8)
_SERVICES = ("CEE3ABD", "CEECMI", "CEEHDLU", "CEEMGET", "CEEMRCE", "CEEMSG")


class Unknown(Exception):
    """The value cannot be known statically (the reason names where)."""


def _name_of(ref: E.Ref) -> str:
    return ref.name + ("".join(f" OF {q}" for q in ref.qualifiers) if ref.qualifiers else "")


def _flow(gen) -> dict:
    """id(statement) -> (its statement list, its index, the statement holding the list or None)."""
    if getattr(gen, "_dyn_flow", None) is None:
        out: dict = {}

        def lists(st):
            yield st.body
            yield st.orelse
            for _, b in st.whens:
                yield b
            yield from st.phrases.values()

        def visit(stmts, parent):
            for i, st in enumerate(stmts):
                out[id(st)] = (stmts, i, parent)
                for sub in lists(st):
                    visit(sub, st)

        for para in gen.p.proc.paragraphs:
            visit(para.body, None)
        gen._dyn_flow = out
    return gen._dyn_flow


def _overlap_names(gen, it: L.Item) -> set[str]:
    """The names of every item sharing a byte with `it` (a group over it, a REDEFINES, a table holding it), the 88s
    on them (SET cond TO TRUE writes the item), in any record laid over the same storage."""
    root = gen.root_of.get(id(it.record))
    _, full, _ = _extents(it)
    near: list[L.Item] = []
    for lst in gen.items.values():
        for o in lst:
            if gen.root_of.get(id(o.record)) != root:
                continue
            _, f2, _ = _extents(o)
            if f2[0] < full[1] and full[0] < f2[1]:
                near.append(o)
    names = {o.name for o in near}
    ids = {id(o) for o in near}
    for lst in gen.conds.values():
        names |= {c.name for c in lst if c.parent is not None and id(c.parent) in ids}
    names.discard("FILLER")
    return names


def _exec_cics(text: str) -> tuple[list[str], dict[str, str | None]] | None:
    """The verb words and options of an EXEC CICS statement; None for any other EXEC, or one that cannot be read."""
    if [w.upper() for w in text.split(None, 2)[:2]] != ["EXEC", "CICS"]:  # no regex: \s*..\s+ backtracks (ReDoS)
        return None
    try:
        return parse_exec(text)
    except CicsError:
        return None


def _input_only(verb: list[str], opts: dict[str, str | None]) -> set[str]:
    """The options of an EXEC CICS command whose data item the command only reads."""
    out = set()
    by_name = verb[:1] == ["INQUIRE"] and next(iter(opts), None) == "PROGRAM" and set(opts) <= _INQUIRE_BY_NAME
    if by_name or any(tuple(verb[: len(v)]) == v for v in _PROGRAM_IS_INPUT):
        out.add("PROGRAM")
    if verb and verb[0] in _TRANSID_IS_INPUT:
        out.add("TRANSID")
    return out


def _exec_text(st: S.Stmt) -> str:
    """The text of an EXEC statement that may name an item it writes."""
    read = _exec_cics(st.text)
    inputs = _input_only(*read) if read is not None else set()
    if read is None or not inputs:
        return st.text
    return " ".join(arg for opt, arg in read[1].items() if opt not in inputs and arg)


def _may_write(st: S.Stmt, names: set[str]) -> bool:
    k = st.kind
    if k in _READ_ONLY:
        return False
    if k == "PERFORM":
        v = st.data.get("varying")
        return v is not None and v[0].name in names
    if k == "MOVE":
        return any(t.name in names for t in st.data["to"])
    if k == "STRING":  # IBM: only INTO and POINTER are written; the sending items and delimiters are read
        return any(r is not None and r.name in names for r in (st.data["into"], st.data["pointer"]))
    if k == "CALL":  # the program-name is read; every USING / RETURNING item may be changed by the callee
        tail = re.split(r"\bUSING\b|\bRETURNING\b", st.text.upper(), maxsplit=1)
        return len(tail) > 1 and bool(set(_WORD.findall(tail[1])) & names)
    text = _exec_text(st) if k == "EXEC" else st.text
    return bool(set(_WORD.findall(text.upper())) & names)


def _closure(gen, stmts, seen: set[int]):
    """Every statement under `stmts`, and under each paragraph a PERFORM among them runs."""
    paras = gen.p.proc.paragraphs
    for st in S.walk(stmts):
        yield st
        d = st.data
        if st.kind == "PERFORM" and d.get("target") in gen.para_index:
            t = d["target"]
            i = gen.para_index[t]
            if paras[i].section == t and d["thru"] is None:
                rng = [j for j, p in enumerate(paras) if p.section == t]
            else:
                rng = list(range(i, gen.para_index.get(d["thru"] or t, i) + 1))
            for j in rng:
                if j not in seen:
                    seen.add(j)
                    yield from _closure(gen, paras[j].body, seen)


def _valued(rec: L.Item) -> bytearray:
    """The bytes of a record a VALUE clause fixes (layout._fill, which bytes it takes from a VALUE, not a default)."""
    if rec.level == 1 and rec.redefines and rec.record is not None and rec.record is not rec:
        return _valued(rec.record)
    mask = bytearray(rec.size * rec.occurs)

    def fill(it: L.Item, shift: int, under: bool) -> None:
        for k in range(it.occurs):
            base = it.offset + shift + k * it.size
            here = under or bool(it.redefines)
            if it.children and it.pic is None:
                if it.values and not here:
                    mask[base : base + it.size] = b"\x01" * it.size
                    continue
                for c in it.children:
                    fill(c, shift + k * it.size, here)
                continue
            if here and it is not it.record:
                continue
            if it.values:
                mask[base : base + it.size] = b"\x01" * it.size

    fill(rec, 0, False)
    return mask


def _const_int(e) -> int | None:
    v = e.value if isinstance(e, E.Lit) else None
    return int(v) if isinstance(v, Decimal) and v == v.to_integral_value() else None


def _plain_text_item(gen, ref: E.Ref, role: str) -> L.Item:
    it = gen.resolve(ref)
    if ref.refmod is not None:
        raise Unknown(f"{role} {ref.name}: reference-modified")
    if it.category != "ALPHANUMERIC" or it.usage != "DISPLAY" or it.children or it.justified:
        raise Unknown(f"{role} {ref.name}: not an elementary alphanumeric item")
    return it


def _element(ref: E.Ref, it: L.Item) -> tuple[int, int]:
    """The byte range of the element a literal-subscripted reference names, within the item's record."""

    chain = _occurs_chain(it)
    if len(chain) != len(ref.subscripts):
        raise Unknown(f"{ref.name}: {len(ref.subscripts)} subscripts for {len(chain)} OCCURS levels")
    off = it.offset
    for lvl, sub in zip(chain, ref.subscripts, strict=True):
        n = _const_int(sub)
        if n is None or lvl.depending:
            raise Unknown(f"{ref.name}: a subscript that is not a literal")
        if not 1 <= n <= lvl.occurs:
            raise Unknown(f"{ref.name}({n}): outside the table")
        off += (n - 1) * lvl.size
    return off, off + it.size


def _elements(ref: E.Ref, it: L.Item) -> list[tuple[int, int]]:
    """The byte ranges of every element a subscripted reference can name: all the occurrences of a level whose
    subscript is computed, the one a literal names."""
    chain = _occurs_chain(it)
    if len(chain) != len(ref.subscripts):
        raise Unknown(f"{ref.name}: {len(ref.subscripts)} subscripts for {len(chain)} OCCURS levels")
    steps = []
    for lvl, sub in zip(chain, ref.subscripts, strict=True):
        n = _const_int(sub)
        if lvl.depending:
            raise Unknown(f"{ref.name}: an OCCURS DEPENDING ON table")
        if n is not None and not 1 <= n <= lvl.occurs:
            raise Unknown(f"{ref.name}({n}): outside the table")
        steps.append([k * lvl.size for k in (range(lvl.occurs) if n is None else (n - 1,))])
    return [(it.offset + sum(at), it.offset + sum(at) + it.size) for at in itertools.product(*steps)]


def _fit(text: str, size: int) -> str:
    """An alphanumeric MOVE into an item of `size` bytes: cut on the right, padded with blanks."""
    return text[:size].ljust(size)


def _source_values(gen, src, dst: L.Item, seen: tuple, why: str) -> set[str]:
    """The contents (dst.size characters) a MOVE of `src` leaves in `dst`."""
    if isinstance(src, E.Lit) and isinstance(src.value, str):
        return {_fit(src.value, dst.size)}
    if isinstance(src, E.Ref):
        it = _plain_text_item(gen, src, "MOVE source")
        if it is dst:
            raise Unknown(f"{why}: MOVE of the item to itself")
        return {_fit(v, dst.size) for v in _item_values(gen, src, it, seen)}
    raise Unknown(f"{why}: the MOVE source is not an alphanumeric literal or item")


def _item_values(gen, ref: E.Ref, it: L.Item, seen: tuple, table: bool = False) -> set[str]:
    """Every content an elementary alphanumeric item can hold, in the characters of its bytes: its VALUE-fixed bytes
    and each MOVE into it of a known value. Anything else that may write it (or a byte of it) is an Unknown.
    `table`: a computed subscript reads every element it can name, and nothing may write the table."""
    if id(it) in seen:
        return set()  # a cycle of MOVEs: the values it adds are the ones already collected
    seen = (*seen, id(it))
    # IBM: LOCAL-STORAGE is allocated, and its VALUE clauses applied, on each invocation
    if it.section not in ("WORKING-STORAGE", "LOCAL-STORAGE"):
        raise Unknown(f"{ref.name}: not in WORKING- or LOCAL-STORAGE, so its initial content is not the program's")
    if not ref.subscripts:
        ranges = [(it.offset, it.offset + it.size)]
    else:
        ranges = _elements(ref, it) if table else [_element(ref, it)]
    rec = it.record
    if rec is None:
        raise Unknown(f"{ref.name}: no record")
    mask = _valued(rec)
    image = L.image(rec)
    values = set()
    for lo, hi in ranges:
        fixed = sum(mask[lo:hi])
        if len(ranges) > 1 and not fixed:
            continue  # a spare slot: no VALUE clause gives it a name
        if fixed != hi - lo:
            raise Unknown(f"{ref.name}: no VALUE clause fixes its initial content")
        values.add(image[lo:hi].decode("latin-1"))
    if not values:
        raise Unknown(f"{ref.name}: no VALUE clause fixes its initial content")
    names = _overlap_names(gen, it)
    for para in gen.p.proc.paragraphs:
        for st in S.walk(para.body):
            if not _may_write(st, names):
                continue
            if st.kind == "MOVE" and len(st.data["to"]) == 1:
                tgt = st.data["to"][0]
                if not tgt.subscripts and tgt.refmod is None and not ref.subscripts and it.occurs == 1:
                    try:
                        same = gen.resolve(tgt) is it
                    except Exception:
                        same = False
                    if same:
                        values |= _source_values(gen, st.data["from"], it, seen, f"line {st.line}")
                        continue
            raise Unknown(f"{ref.name}: {st.kind} at line {st.line} may change it")
    return values


def _reaching(gen, s: S.Stmt, ref: E.Ref, it: L.Item) -> set[str] | None:
    """The one content a MOVE earlier on the CALL's own path leaves in the item, or None when none is found before
    the paragraph's start (or a loop is crossed). A statement between that may change the item is an Unknown."""
    names = _overlap_names(gen, it)
    flow = _flow(gen)
    here = flow.get(id(s))
    if here is None:
        return None
    seen_paras: set[int] = set()
    while here is not None:
        stmts, i, parent = here
        for j in range(i - 1, -1, -1):
            st = stmts[j]
            if st.kind == "MOVE" and len(st.data["to"]) == 1 and st.data["to"][0].name == ref.name:
                tgt = st.data["to"][0]
                if not tgt.subscripts and tgt.refmod is None and gen.resolve(tgt) is it:
                    return _source_values(gen, st.data["from"], it, (id(it),), f"line {st.line}")
            for sub in _closure(gen, [st], seen_paras):
                if _may_write(sub, names):
                    raise Unknown(f"{ref.name}: {sub.kind} at line {sub.line} may change it before the CALL")
        if parent is None:
            return None
        if parent.kind == "PERFORM" and (
            parent.data.get("until") or parent.data.get("varying") or parent.data.get("times")
        ):
            return None  # a loop: the body's later statements reach the CALL again
        here = flow.get(id(parent))
    return None


def sibling_refusal(name: str, why: str | None = None) -> str:
    """#5106 (#4447, #4404): why a CALL to another program of the same source is refused. Each program of a multi-program
    source is translated on its own as the service of its own class; no service is made for a sibling, so there is
    nothing for the CALL to reach, and the CALL's shape (OMITTED, RETURNING, a group item) is not read before that."""
    if why:  # the sibling is refused for its own reason: that reason is the hole, so it maps to its owner
        return f"{name}: no service of its own, its translation is refused: {why}"
    return (f"{name}: a sibling program of this source (translated on its own, no service of its own is made for it, "
            "so a CALL cannot reach it)")  # fmt: skip


def values(gen, s: S.Stmt, ref: E.Ref | None = None, tables: bool = False) -> list[str]:
    """The program names (blanks trimmed) the CALL's identifier can hold; Unknown (its reason) when not known.
    `ref` is the identifier of a statement that is no CALL (an EXEC CICS command). `tables`: a table element is every
    name the constant table holds (the contract's reading; the translator's dispatch refuses it)."""
    ref = ref or s.data["dynamic"]
    it = _plain_text_item(gen, ref, "CALL")
    if ref.subscripts or it.occurs > 1 or any(a.occurs > 1 for a in _ancestors(it)):
        if not (tables and ref.subscripts):
            raise Unknown(f"{ref.name}: a table element as the program name")
        return sorted({c.rstrip(" ") for c in _item_values(gen, ref, it, (), table=True)})
    first = None
    try:
        contents = _reaching(gen, s, ref, it)
    except Unknown as e:
        contents, first = None, str(e)  # something between the last MOVE and the CALL may change it
    if contents is None:
        try:
            contents = _item_values(gen, ref, it, ())  # every write of the item is looked at
        except Unknown as e:
            raise Unknown(f"{first}; {e}" if first else str(e)) from e
    return sorted({c.rstrip(" ") for c in contents})


def _ancestors(it: L.Item):
    a = it.parent
    while a is not None:
        yield a
        a = a.parent


def targets(gen, s: S.Stmt) -> list[str]:
    """`values`, each checked to be a program the port can call: an unknown value, a name no estate service or
    library routine answers to, or one the port does not match (blank, mixed case, over 8 characters) is refused by name."""
    from gitgalaxy.standards.mq import CALLS as MQ_CALLS
    from gitgalaxy.tools.cobol_to_java.det.cics_common import Untranslatable

    ref = s.data["dynamic"]
    try:
        names = values(gen, s)
    except Unknown as e:
        raise Untranslatable(f"{_name_of(ref)}: the program name is not statically known ({e})") from e
    except Untranslatable as e:
        raise Untranslatable(f"{_name_of(ref)}: {e}") from e
    for n in names:
        if n in REFUSED_BY_NAME:
            raise Untranslatable(REFUSED_BY_NAME[n])
        if not n:
            raise Untranslatable(f"{_name_of(ref)}: a blank program name can reach the CALL")
        if not _NAME.fullmatch(n):
            raise Untranslatable(
                f"{n!r}: not a program name the port matches (uppercase, 8 characters at most: PGMNAME(COMPAT))"
            )
        if n in gen.siblings and n not in gen.callees:  # #5106
            raise Untranslatable(sibling_refusal(n, gen.sibling_why.get(n)))
        if n not in _SERVICES and n not in gen.callees and n not in LIBRARY and n not in MQ_CALLS:  # (#4892: MQI)
            raise Untranslatable(f"{n}: no program of that name with a CALL entry in the estate")
    return names


def _named_ref(s: S.Stmt) -> E.Ref | None:
    """The data item an EXEC CICS LINK / XCTL takes its PROGRAM from, or a RETURN / START / RUN its TRANSID; None for
    a literal or a reference-modified operand (nothing is claimed for those)."""
    read = _exec_cics(s.text)
    if read is None or not read[0] or read[0][0] not in _NAMED_BY:
        return None
    operand = (read[1].get(_NAMED_BY[read[0][0]]) or "").upper()
    if not operand or operand[0] in "'\"":
        return None
    try:
        p = E.Parser(E.tokenize(operand))
        ref = p.ref()
    except E.ExprError:
        return None
    return ref if p.done() and ref.refmod is None else None


def resolved(gen) -> tuple[tuple[int, str, tuple[str, ...]], ...]:
    """(line, identifier, names) of each dynamic CALL, EXEC CICS LINK / XCTL PROGRAM(data-name) and RETURN / START /
    RUN TRANSID(data-name) whose names `values` knows, for the contract (#11688); the identifier without subscripts. `values`, not `targets`: a name the port cannot call is still what the
    item holds. Two statements on one identifier and line number (two COPY members) are one key: their names are
    joined, and neither is listed if one is unknown."""
    from gitgalaxy.tools.cobol_to_java.det.cics_common import Untranslatable

    found: dict[tuple[int, str], set[str] | None] = {}
    for para in gen.p.proc.paragraphs:
        for s in S.walk(para.body):
            ref = None
            if s.kind == "CALL" and s.data.get("dynamic") is not None:
                key = (s.line, _name_of(s.data["dynamic"]))
            elif s.kind == "EXEC" and (ref := _named_ref(s)) is not None:
                key = (s.line, _name_of(ref))
            else:
                continue
            try:
                names = set(values(gen, s, ref, tables=True))
            except (Unknown, Untranslatable):
                found[key] = None
                continue
            earlier = found.get(key, set())
            found[key] = None if earlier is None else earlier | names
    return tuple((line, name, tuple(sorted(n))) for (line, name), n in found.items() if n is not None)
