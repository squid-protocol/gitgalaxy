"""Sibling CALLs and LE condition-handler entries of a det port (#5106, #11114), out of `det/program.py` (#7444).

A CALL to another program of the same source (a sibling PROGRAM-ID) is translated here into that program's own
service, behind the contract its USING items allow (`_sibling_service`, `_fits`), and `SET p TO ENTRY` / CEEHDLR
take a handler-shaped sibling as an LE condition handler (register L8, ASSUMED). `wire_callees` is the part of
`program._translate` that wires every CALLed service, the stub's and the estate's as well as the siblings'.

`program.py` imports every name back, so `program._fits` and the rest still resolve; `_sibling_service` reads
`translate` from the host when it runs (a test that patches `program.translate` reaches the sibling's translation)."""

from __future__ import annotations

import contextlib
import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import bll as B
from gitgalaxy.tools.cobol_to_java.det import dyncall
from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.source import program_unit

_SIBLING_CHAIN: list[str] = []  # the sibling units being translated, outermost first (a CALL cycle is refused)


def _targets(gen: G.Gen, call: S.Stmt) -> set[str]:
    """The programs a CALL can reach: its literal, or the names its identifier can hold (det.dyncall)."""
    if call.data.get("dynamic") is None:
        return {call.data["program"]} if call.data["program"] else set()
    with contextlib.suppress(dyncall.Unknown, G.Untranslatable):
        return {n for n in dyncall.values(gen, call) if n}
    return set()


@dataclass
class _Contract:
    """#5106: what a sibling's CALL entry takes: one `CobolRef<byte[]>` per USING item (the item's bytes: a group, a
    number and a text item alike; #11114: a BY VALUE item's are copied in and never back), its size, whether its body names it (an OMITTED item that is named
    is undefined behaviour on IBM), and whether it returns its RETURNING item (a number) as the entry's result."""

    res: Any  # a program.Result (not imported: program imports this module)
    sizes: list[int]
    named: list[bool]
    returns: bool
    shapes: list[str] = field(default_factory=list)  # #11114: each USING item's usage ("GROUP" for a group)
    modes: list[str] = field(default_factory=list)  # #11114: each USING item's "REFERENCE" or "VALUE"
    pointers: list[list[int]] = field(default_factory=list)  # #11114: the byte offsets of each item's POINTERs


def _null_test(tok: list[str], i: int) -> tuple[int, bool] | None:
    """#5106: the `ADDRESS OF item [IS] [NOT] EQUAL [TO] / = / <> NULL` at token `i`: (the index after it, whether it is the
    not-null form), or None where the tokens are not that relation."""
    if tok[i : i + 2] != ["ADDRESS", "OF"] or i + 2 >= len(tok):
        return None
    j = i + 3
    if tok[j : j + 1] == ["IS"]:
        j += 1
    neg = tok[j : j + 1] == ["NOT"]
    j += neg
    if tok[j : j + 1] in (["="], ["EQUAL"], ["EQUALS"], ["<>"]):
        neg ^= tok[j] == "<>"
        j += 1
        j += tok[j : j + 1] == ["TO"]
        if tok[j : j + 1] in (["NULL"], ["NULLS"]):
            return j + 1, neg
    return None


def _names_item(body: str, name: str) -> bool:
    """#5106: whether a sibling's body names the item other than as a test of its address: the only references an OMITTED
    item allows are `ADDRESS OF item = / NOT = NULL` and what sits inside the branch such an IF guards (the THEN of the
    not-null test, the ELSE of the null test; #11114). A period, an unrelated IF or the end of an enclosing statement
    is not guarded. IBM leaves any other reference to an OMITTED item undefined."""
    tok = re.findall(r"[A-Za-z0-9_-]+|[^\sA-Za-z0-9_-]+", re.sub(r"'[^']*'|\"[^\"]*\"", " ", body).upper())
    # one per open IF: [THEN is guarded, ELSE is guarded, past its ELSE, the statements opened inside it]
    frames: list[list] = []
    i = 0
    while i < len(tok):
        t = tok[i]
        if t == "ADDRESS":
            hit = _null_test(tok, i)
            if hit is not None and tok[i + 2] == name:
                i = hit[0]
                continue
        elif t == "IF":
            then = other = False
            hit = _null_test(tok, i + 1)
            if hit is not None and tok[i + 3] == name and tok[hit[0] : hit[0] + 1] not in (["AND"], ["OR"]):
                then, other, i = hit[1], not hit[1], hit[0] - 1
            frames.append([then, other, False, []])
        elif t == "ELSE":
            while frames and frames[-1][2]:  # ELSE binds to the innermost IF that has none yet
                frames.pop()
            if frames:
                frames[-1][2] = True
        elif t == "END-IF" and frames:
            frames.pop()
        elif t == ".":
            frames.clear()
        elif t in ("WHEN", "END-PERFORM", "END-EVALUATE", "END-SEARCH"):
            for f in frames:  # may end an IF that has no END-IF (an out-of-line PERFORM looks like an inline one)
                f[0] = f[1] = False
        elif t.startswith("END-"):
            for f in reversed(frames):
                if t[4:] in f[3]:
                    f[3].remove(t[4:])
                    break
                f[0] = f[1] = False  # the statement around this IF ends here
        elif t == name and not any(f[1] if f[2] else f[0] for f in frames):
            return True
        elif frames:
            frames[-1][3].append(t)
        i += 1
    return False


def _using_modes(header: str) -> list[str] | None:
    """#11114: each parameter's mode in a PROCEDURE DIVISION USING phrase (BY REFERENCE until BY VALUE says otherwise,
    either applying to what follows it); None for BY CONTENT, which is no parameter's mode."""
    modes: list[str] = []
    mode = "REFERENCE"
    for word in re.findall(r"[A-Z0-9][\w-]*", header.upper()):
        if word == "RETURNING":
            break
        if word == "CONTENT":
            return None
        if word in ("REFERENCE", "VALUE"):
            mode = word
        elif word not in ("USING", "BY"):
            modes.append(mode)
    return modes


def _by_value_item(item: Any) -> bool:
    """#11114: whether the entry takes this item BY VALUE: an elementary whole-number binary item, a POINTER or one byte
    of text (IBM LR, CALL: a group is never passed BY VALUE)."""
    if item.children or item.occurs != 1:
        return False
    if item.usage in ("BINARY", "COMP-5"):
        return item.symbols() <= {"9", "S"}
    return item.usage == "POINTER" or (item.category == "ALPHANUMERIC" and item.size == 1)


def _pointer_offsets(item: Any) -> list[int]:
    """#11114: where each POINTER of a USING record starts, every occurrence of the tables above it counted."""
    found: set[int] = set()

    def walk(it: Any, shift: int) -> None:
        for k in range(it.occurs):
            at = shift + k * it.size
            if it.usage == "POINTER" and not it.children:
                found.add(it.offset + at)
            for child in it.children:
                walk(child, at)

    walk(item, 0)
    return sorted(found)


def _sibling_service(sib: str, source_lines: list, program: Path, copy_dirs: list[Path], package: str,
                     estate: dict[str, str] | None, project: Path | None, style: str, typed: bool, groups: bool,
                     options: list[str] | None, strict_copy: bool, own: str,
                     layouts: Any = None) -> _Contract | str | None:  # fmt: skip
    """#5106: the service of a sibling program (a PROGRAM-ID of the same source), None where the CALL stays refused
    by name, or the reason the unit's own translation is refused (the CALL then names it). The forge makes no stub for it (D049), so the stub is made here: `<Name>Service` with the CALL entry
    `handleCall(CobolRef<byte[]> ...)`, one parameter per USING item. Only items whose bytes are the whole contract
    are taken: BY REFERENCE (the default), a record of fixed size that REDEFINES no other, with no OCCURS DEPENDING ON,
    INDEX or float (a fixed OCCURS, a POINTER and a REDEFINES inside it are bytes like the rest);
    #11114: BY VALUE, the items of _by_value_item; a unit that CALLs back into the chain, or one that is itself a CICS program is left refused.
    RETURNING takes a whole-number item of at most 9 digits (the entry's int result is that item, not RETURN-CODE)."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    host = importlib.import_module(
        "gitgalaxy.tools.cobol_to_java.det.program"
    )  # late-bound: a patched `translate` is reached
    COMP5_AUTO, translate = host.COMP5_AUTO, host.translate

    lines = program_unit(source_lines, sib)
    text = " ".join(ln.text for ln in lines)
    header = re.search(r"\bPROCEDURE\s+DIVISION\b([^.]*)\.", text, re.I)
    modes = _using_modes(header.group(1)) if header else None
    if (header is None or modes is None or sib in _SIBLING_CHAIN
            or re.search(r"\bEXEC\s+CICS\b", text, re.I)):  # fmt: skip
        return None
    try:
        lowered = B.lower(lines, str(program))
        records = L.parse(lowered)
        if layouts is not None:
            layouts.apply(records, lowered)
        proc = S.parse(lines)
    except Exception as e:  # (the unit's own refusal: the CALL names it)
        return str(e)
    linkage = {r.name: r for r in records if r.section == "LINKAGE" and r.level == 1}
    items = [linkage.get(u) for u in proc.using]
    if len(modes) != len(items):
        return None
    for k, i in enumerate(items):
        if modes[k] == "VALUE":
            if i is None or i.redefines or not _by_value_item(i):
                return None
            continue
        if (
            i is None
            or i.redefines
            or i.occurs != 1
            or any(d.depending or d.usage in ("INDEX", "COMP-1", "COMP-2") for d in i.walk())
        ):
            return None
    ret = linkage.get(proc.returning) if proc.returning else None
    if proc.returning and (ret is None or ret.children or ret.category != "NUMERIC" or ret.occurs != 1
                           or ret.symbols() - set("9S") or ret.digits > 9):  # fmt: skip
        return None
    body = text[header.end() :]
    named = [_names_item(body, i.name.upper()) for i in items if i]
    cls = java_class_base(sib) + "Service"
    stub = (f"public class {cls} {{\n    public int handleCall("
            + ", ".join(f"CobolRef<byte[]> a{k}" for k in range(len(items))) + ") {\n        return 0;\n    }\n}\n")  # fmt: skip
    seeded = not _SIBLING_CHAIN
    if seeded:
        _SIBLING_CHAIN.append(
            own
        )  # (the program being translated is the chain's first: a call back into it is refused)
    _SIBLING_CHAIN.append(sib)
    try:
        res = translate(program, copy_dirs, stub, package, estate, project, style, typed, groups, options, sib,
                        strict_copy, layouts, None if COMP5_AUTO.get() else L.COMP5_BIG.get())  # fmt: skip
    except Exception as e:
        return str(e)
    finally:
        del _SIBLING_CHAIN[-2 if seeded else -1 :]
    shapes = [("GROUP" if i.children else i.usage) for i in items if i]
    pointers = [_pointer_offsets(i) for i in items if i]
    return _Contract(res, [i.size for i in items if i], named, ret is not None, shapes, modes, pointers)


# #11114: an LE condition handler's four parameters as ceecond.c passes them: the 12-byte condition token, the 4-byte
# token CEEHDLR copied, the result code (a 4-byte binary: BINARY / COMP / COMP-4, always big-endian, or COMP-5, which the
# port holds in the oracle's order under the CEE* retry, zos_comp5_refusal) and the 12-byte new condition
_LE_HANDLER_SIZES = [12, 4, 4, 12]
_PROC_POINTER = re.compile(
    r"(?i)(?<![\w-])\d\d?\s+([A-Z0-9][\w-]*)\s+(?:USAGE\s+(?:IS\s+)?)?PROCEDURE-POINTER(?![\w-])"
)


def _le_handler_why(c: _Contract) -> str | None:
    """#11114: why a sibling cannot be an LE condition handler SET TO ENTRY (register L8), or None."""
    if "VALUE" in c.modes:
        return "its USING items are BY VALUE, not as LE passes a handler its items"
    pointer = c.shapes[1:2] == ["POINTER"]  # the token handed to CEEHDLR may be an address
    sizes = [12, 8, 4, 12] if pointer else _LE_HANDLER_SIZES
    if c.returns or c.sizes != sizes:
        return "its USING items are not an LE handler's (12, 4 or a POINTER, 4 and 12 bytes, no RETURNING)"
    if c.shapes[2] not in ("BINARY", "COMP-5"):
        return f"its result code is {c.shapes[2]}, not a 4-byte binary item (BINARY, COMP, COMP-4 or COMP-5)"
    return None


def _le_pointers(gen: G.Gen, lines: list, proc) -> None:
    """#11114: the PROCEDURE-POINTER items, each refused (gen.le_ptr_why) when the procedure names it anywhere but as
    the target of SET TO ENTRY or the routine of CEEHDLR / CEEHDLU: its slot holds a handler, never bytes."""
    text = " ".join(ln.text for ln in lines)
    head = re.search(r"(?i)\bPROCEDURE\s+DIVISION\b", text)
    if head is None:
        return
    body = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text[head.end() :])
    stmts = [s for p in proc.paragraphs for s in S.walk(p.body)]
    for name in {m.group(1).upper() for m in _PROC_POINTER.finditer(text[: head.start()])}:
        uses = len(re.findall(rf"(?i)(?<![\w-]){re.escape(name)}(?![\w-])", body))
        known = sum(s.kind == "SETENTRY" and s.data["ptr"] == name for s in stmts)
        known += sum(
            s.kind == "CALL"
            and bool(_targets(gen, s))
            and _targets(gen, s) <= {"CEEHDLR", "CEEHDLU"}  # #11114: a dynamic CALL that can only hold CEEHDLU too
            and bool(s.data["args"])
            and isinstance(s.data["args"][0][1], E.Ref)
            and s.data["args"][0][1].name == name
            for s in stmts
        )
        if uses != known:
            gen.le_ptr_why[name] = (
                f"PROCEDURE-POINTER {name} is used outside SET TO ENTRY and CEEHDLR / CEEHDLU (its bytes are not modelled)"
            )
        else:
            gen.le_proc_ptrs.add(name)


def _le_token_pointers(gen: G.Gen, lines: list, proc) -> None:
    """#11114 (register L8): the items CEEHDLR takes as a token (gen.le_token_ptrs, a POINTER one holds an LE handle).
    In a CICS unit the value says why not: the item is also named outside SET TO ADDRESS OF and CEEHDLR, where the
    handle would reach the CICS pointer lane, which cannot read it."""
    text = " ".join(ln.text for ln in lines)
    head = re.search(r"(?i)\bPROCEDURE\s+DIVISION\b", text)
    if head is None:
        return
    body = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text[head.end() :])
    stmts = [s for p in proc.paragraphs for s in S.walk(p.body)]
    tokens = [
        s.data["args"][1][1].name
        for s in stmts
        if s.kind == "CALL" and s.data.get("program") == "CEEHDLR" and len(s.data.get("args", ())) > 1
        and isinstance(s.data["args"][1][1], E.Ref)
    ]  # fmt: skip
    for name in set(tokens):
        uses = len(re.findall(rf"(?i)(?<![\w-]){re.escape(name)}(?![\w-])", body))
        known = tokens.count(name) + sum(s.kind == "SET-POINTER" and s.data["target"] == name for s in stmts)
        gen.le_token_ptrs[name] = (
            f"the token {name} is a POINTER also used outside SET TO ADDRESS OF and CEEHDLR (an LE handle is no CICS "
            "address)"
            if gen.cics is not None and uses != known
            else None
        )


def _fits(records: list, call: S.Stmt, c: _Contract, anchors: frozenset[str] = frozenset()) -> bool:
    """#5106: whether this CALL passes what the sibling's entry takes: as many items, each BY REFERENCE or BY CONTENT (a
    copy) to a REFERENCE parameter and BY VALUE to a VALUE one (#11114), a BY VALUE item of the parameter's usage and
    length; a table element at a subscript must be elementary and of the parameter's length. Otherwise a whole data
    item at least as long as the sibling's (a shorter one would be read past its end; a longer one is exact, the
    sibling sees its prefix; #11114: a LINKAGE 01 record in `anchors`, re-addressed by SET ADDRESS OF, only names where
    the data starts, so the sibling's length is passed from there and checked at run time), OMITTED only where the sibling never names the item, and RETURNING a whole-number item
    exactly when the sibling returns one."""
    args = call.data["args"]
    if len(args) > len(c.sizes):
        return False
    # #11114 (L8, ASSUMED): a CALL that passes fewer items than the entry takes leaves the trailing ones OMITTED
    # (IBM: undefined; the entry's address of them is NULL), only for REFERENCE items it never names but to test
    if any(c.named[k] or c.modes[k] == "VALUE" for k in range(len(args), len(c.sizes))):
        return False
    for k, (mode, a) in enumerate(args):
        if a is None:
            if c.named[k]:
                return False
            continue
        by_value = c.modes[k] == "VALUE"
        if (mode == "VALUE") != by_value or not isinstance(a, E.Ref) or a.refmod:
            return False
        it = next((x for r in records for x in r.walk() if x.name == a.name), None)
        if it is None or it.redefines or (not a.subscripts and it.occurs != 1):
            return False
        if a.subscripts and (it.children or it.size != c.sizes[k]):
            return False
        if by_value:
            text = c.shapes[k] == "DISPLAY"
            same = it.category == "ALPHANUMERIC" if text else it.usage == c.shapes[k]
            if it.children or it.size != c.sizes[k] or not same:
                return False
            continue
        anchor = a.name in anchors and it.section == "LINKAGE" and it.level == 1
        if it.size < c.sizes[k] and not anchor:
            return False
    ret = call.data.get("returning")
    if (ret is not None) != c.returns:
        return False
    if ret is not None:
        it = next((x for r in records for x in r.walk() if x.name == ret.name), None)
        return it is not None and not (ret.subscripts or ret.refmod) and it.category == "NUMERIC" and not it.children
    return True


def wire_callees(
    *,
    gen: G.Gen,
    proc: S.Procedure,
    records: list,
    lines: list,
    source_lines: list,
    stub: str,
    program: Path,
    copy_dirs: list[Path],
    package: str,
    estate: dict[str, str] | None,
    project: Path | None,
    style: str,
    typed: bool,
    groups: bool,
    options: list[str] | None,
    strict_copy: bool,
    own_name: str,
    siblings: set[str],
    layouts: Any,
) -> tuple[list, list[str], list[Any], set[str], list]:
    """The services this program CALLs, set on `gen` (callees, their types, sizes and modes; the LE handler entries):
    the stub's providers, an estate service for a CALL the stub does not wire, and each sibling of this source,
    translated here. Returns (providers, inferred notes, the siblings' Results, the siblings wired, the CALLs)."""
    # programs this one CALLs that have a service: the stub's ObjectProvider<XService> ... .handleCall(
    providers = []
    inferred: list[str] = []

    def callee_types(cls: str) -> list[str]:
        """The CALLed service's handleCall parameter types, from the estate (a contract DTO for a group item)."""
        svc = next(project.glob(f"src/main/java/**/service/{cls}Service.java"), None) if project is not None else None
        hc = re.search(r"public int handleCall\(([^)]*)\)", svc.read_text(encoding="utf-8")) if svc else None
        return [x.strip().rsplit(" ", 1)[0] for x in hc.group(1).split(",") if x.strip()] if hc else []

    for m in re.finditer(r"private final ObjectProvider<(\w+)Service> (\w+);", stub):
        if re.search(rf"\b{m.group(2)}\.getObject\(\)\.handleCall\(", stub):
            gen.callees[m.group(1).upper()] = m.group(2)
            gen.callee_types[m.group(1).upper()] = callee_types(m.group(1))
            providers.append((f"ObjectProvider<{m.group(1)}Service>", m.group(2)))
    # a CALLed program the stub does not wire (the CALL sits in a procedure copybook): its service in the estate,
    # when it has the CALL entry
    calls = [s for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "CALL"]
    called = {
        n for s in calls for n in _targets(gen, s)
    }  # (#4736: a CALL identifier's names; else refused at the statement)
    if project is not None:
        for prog_name in sorted(called - set(gen.callees)):
            from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

            cls = java_class_base(prog_name)
            svc = next(project.glob(f"src/main/java/**/service/{cls}Service.java"), None)
            if svc is not None and "public int handleCall(" in svc.read_text(encoding="utf-8"):
                field = cls[0].lower() + cls[1:] + "Service"
                gen.callees[prog_name] = field
                gen.callee_types[prog_name] = callee_types(cls)
                providers.append((f"ObjectProvider<{cls}Service>", field))
                inferred.append(f"CALL {prog_name} -> {cls}Service.handleCall: the estate's service for it")
    # #5106: a CALLed program of this same source: its own service, translated here from a stub the forge never made
    siblings_out: list[Any] = []
    sib_done: set[str] = set()
    # #11114: SET p TO ENTRY 'NAME' takes a handler-shaped sibling as an LE condition handler (register L8, ASSUMED)
    entries = {s.data["target"] for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "SETENTRY"}
    _le_pointers(gen, lines, proc)
    _le_token_pointers(gen, lines, proc)
    gen.le_labelled = sum((s.data.get("program") or "").startswith("GGCLESRP") for p in proc.paragraphs
                          for s in S.walk(p.body) if s.kind == "CALL")  # fmt: skip
    gen.le_registers = any(s.data.get("program") == "CEEHDLR" for p in proc.paragraphs for s in S.walk(p.body)
                           if s.kind == "CALL")  # fmt: skip
    for s in (s for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "SETENTRY"):
        gen.le_setentry.setdefault(s.data["ptr"], set()).add(s.data["target"])
    if siblings:
        for sib in sorted(((called | entries) & siblings) - set(gen.callees)):
            done = _sibling_service(sib, source_lines, program, copy_dirs, package, estate, project, style, typed,
                                    groups, options, strict_copy, own_name, layouts)  # fmt: skip
            if done is None or isinstance(done, str):
                if done:
                    gen.sibling_why[sib] = done
                if sib in entries:
                    gen.le_entry_why[sib] = (
                        f"the sibling program is refused ({done})" if done
                        else "the sibling program's USING items are not ones the entry takes (OCCURS DEPENDING ON, a float ...)"
                    )  # fmt: skip
                continue  # (refused at the CALL, by name)
            if sib in entries:
                why = _le_handler_why(done)
                if why:
                    gen.le_entry_why[sib] = f"the sibling program {sib}: {why}"
                    if sib not in called:
                        continue
            res = done.res
            gen.sibling_counts[sib] = len(done.sizes)
            anchors = frozenset(s.data["record"].upper() for p in proc.paragraphs for s in S.walk(p.body)
                                if s.kind == "SET-ADDRESS")  # fmt: skip
            if not all(_fits(records, c, done, anchors) for c in calls if sib in _targets(gen, c)):
                continue  # a CALL that does not pass the sibling's contract: refused at the CALL, by name
            # #11114: a record with POINTERs crosses as a copy, checked against DetMvs's handles: a CICS task's pointers
            # are not those, so its CALL stays refused
            by_ref = any(p and m == "REFERENCE" for p, m in zip(done.pointers, done.modes, strict=True))
            if gen.cics is not None and sib not in entries and by_ref and any(sib in _targets(gen, c) for c in calls):
                continue
            fld = res.service[0].lower() + res.service[1:]
            gen.callees[sib] = fld
            gen.callee_types[sib] = ["CobolRef<byte[]>"] * len(done.sizes)
            gen.callee_returns[sib] = done.returns
            gen.callee_sizes[sib] = done.sizes
            gen.callee_modes[sib] = done.modes
            gen.callee_pointers[sib] = done.pointers
            gen.anchor_records = anchors
            if sib in entries and sib not in gen.le_entry_why:
                gen.le_entries[sib] = fld
                if done.shapes[1] == "POINTER":
                    gen.le_entry_pointer.add(sib)
                if done.shapes[2] == "BINARY" or "ZOS_COMP5=true" in res.stats.get("profile_fingerprint", ""):
                    gen.le_entry_big.add(sib)  # its result_code is held big-endian, as LE reads it on z/OS
            providers.append((f"ObjectProvider<{res.service}>", fld))
            siblings_out += [res, *res.extra]
            sib_done.add(sib)
            res.extra = []
            inferred.append(f"CALL {sib} -> {res.service}.handleCall: the sibling program of this source")
    return providers, inferred, siblings_out, sib_done, calls
