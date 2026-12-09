#!/usr/bin/env python3
"""Cross-program taint over a burned CICS estate (#8607, step 2 of the CICS cross-program SAST milestone).

    python tests/tools/cics_taint.py run [--estate carddemo] [--corpora DIR] [--out FILE]
    python tests/tools/cics_taint.py check [--estate carddemo] [--corpora DIR]     # the golden gate

Follows each source the step-1 model (gitgalaxy/standards/cics_security.py) names to the sinks it reaches, across
XCTL / LINK / RETURN TRANSID boundaries, byte by byte through the data layout (the det translator's copybook
expansion and storage layout): MOVE, STRING, UNSTRING, COMPUTE / ADD / SUBTRACT / MULTIPLY / DIVIDE and the
COMMAREA's bytes. Every finding names the source, the sink, the program path and the fields carried at each hop.

What it does NOT do is stated in the output's `limits` and counted in `unknowns`, by name: a path the model cannot
resolve is reported, never dropped. This makes NO detection claim (step 3 measures one). Deterministic: no clock, no
randomness, sorted output.

Approximations (each one over-approximates, so a finding may be a false positive; none hides a flow it models):
  flow-insensitive within a program: a tainted byte stays tainted (no kill by MOVE SPACES, no branch sense);
  a table or reference-modified item is its whole extent; an unqualified name is every item that carries it;
  a sanitizer is not applied: `numeric_tested` lists tainted fields the program tests IS NUMERIC (step 1's narrow
  sanitizer), and the finding stays.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))

from gitgalaxy.core.source_text import decode_bytes  # noqa: E402
from gitgalaxy.standards import cics_security as model  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import layout, source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.cics import COPY as SHIPPED_COPY  # noqa: E402

GOLDEN = REPO / "tests" / "cobol_mainframe" / "cics_taint_golden"
ESTATES = {
    "carddemo": {
        "dir": "aws-mainframe-modernization-carddemo/app",
        "programs": "cbl",
        "copybooks": ("cpy", "cpy-bms"),
        "csd": "csd/CARDDEMO.CSD",
    },
}
# CardDemo first (owner: ONE burned estate): its COMMAREA is one shared copybook (COCOM01Y) passed by XCTL and
# RETURN TRANSID through a pseudo-conversational menu chain, and it has BMS maps for every screen. GenApp LINKs
# with per-program COMMAREA layouts: the next slice.

LIMITS = (
    "flow-insensitive within a program (no kill, no branch sense); tables and reference modification are whole extents",
    "a callee's changes to a COMMAREA are not carried back to its LINK caller",
    "second-order flow through files, queues, containers, START / RETRIEVE and static CALL ... USING is not followed",
    "a tainted subscript selecting among fixed table entries is reported as an unknown, not a finding",
    "EXEC SQL host variables are not modelled",
    "step 1's sanitizers are reported (`numeric_tested`), not applied",
)
STOP = frozenset(
    "MOVE STRING UNSTRING COMPUTE ADD SUBTRACT MULTIPLY DIVIDE EXEC IF ELSE END-IF EVALUATE WHEN END-EVALUATE PERFORM "
    "END-PERFORM SET INITIALIZE INSPECT CALL GO GOBACK STOP DISPLAY READ WRITE OPEN CLOSE ACCEPT CONTINUE EXIT NEXT "
    "END-STRING END-UNSTRING END-COMPUTE END-ADD END-SUBTRACT END-MULTIPLY END-DIVIDE END-CALL ON NOT AT INVALID "
    "RETURN REWRITE DELETE SEARCH SORT MERGE RELEASE CANCEL ALTER ENTRY".split()
)
KEYWORDS = STOP | frozenset(
    "TO INTO FROM BY GIVING DELIMITED SIZE POINTER TALLYING OF IN CORRESPONDING CORR ROUNDED REMAINDER USING "
    "ZERO ZEROS ZEROES SPACE SPACES HIGH-VALUE HIGH-VALUES LOW-VALUE LOW-VALUES QUOTE QUOTES ALL TRUE FALSE "
    "WITH OVERFLOW SIZE ERROR OTHER THEN AND OR".split()
)
TOKEN = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|[A-Za-z0-9][A-Za-z0-9_-]*|[().:,]|[=+*/<>-]+""")
NUMBER = re.compile(r"^[+-]?[0-9][0-9.]*$")
LITERAL = re.compile(r"^(['\"])(.*)\1$", re.S)


@dataclass(frozen=True)
class Tok:
    text: str
    pos: int


@dataclass(frozen=True)
class Operand:
    name: str
    quals: tuple[str, ...]
    subs: tuple[str, ...]


@dataclass
class Stmt:
    verb: str  # MOVE | STRING | UNSTRING | ARITH | EXEC | CALL
    toks: list[str]
    line: tuple[str, int]  # (file, line)


@dataclass
class Prog:
    name: str
    stmts: list[Stmt]
    items: dict[str, list[layout.Item]]
    canon: dict[str, str]  # 01 record -> the record whose storage it shares (REDEFINES)
    text: str


def _is_literal(t: str) -> bool:
    return bool(LITERAL.match(t)) or bool(NUMBER.match(t))


def _word(t: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9]", t)) and not _is_literal(t) and t.upper() not in KEYWORDS


# ---- reading a program ------------------------------------------------------------------------------------------
def read_program(path: Path, dirs: list[Path]) -> Prog:
    lines = source.program_lines(path, dirs)
    recs = layout.parse(lines)
    start = next((i for i, ln in enumerate(lines) if re.match(r"\s*PROCEDURE\s+DIVISION", ln.text, re.I)), len(lines))
    body = lines[start:]
    offsets, parts, at = [], [], 0
    for ln in body:
        offsets.append(at)
        parts.append(ln.text)
        at += len(ln.text) + 1
    text = "\n".join(parts)
    toks = [Tok(m.group(0), m.start()) for m in TOKEN.finditer(text)]

    def where(tok: Tok) -> tuple[str, int]:
        ln = body[max(bisect.bisect_right(offsets, tok.pos) - 1, 0)]
        return (Path(ln.file).name, ln.line)

    stmts: list[Stmt] = []
    i = 0
    while i < len(toks):
        verb = toks[i].text.upper()
        if verb in ("EXEC", "MOVE", "STRING", "UNSTRING", "COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "CALL"):
            j = i + 1
            if verb == "EXEC":
                while j < len(toks) and toks[j].text.upper() != "END-EXEC":
                    j += 1
            else:
                depth = 0
                while j < len(toks):
                    t = toks[j].text
                    depth += (t == "(") - (t == ")")
                    if depth <= 0 and t.upper() in STOP and t.upper() not in ("ON", "NOT", "AT"):
                        break
                    j += 1
            kind = "ARITH" if verb in ("COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE") else verb
            stmts.append(Stmt(kind, [t.text for t in toks[i + 1 : j]], where(toks[i])))
            i = j
        else:
            i += 1
    items: dict[str, list[layout.Item]] = defaultdict(list)
    canon: dict[str, str] = {}

    def add(it: layout.Item) -> None:
        if it.name.upper() != "FILLER" and it.level not in (66, 88):
            items[it.name.upper()].append(it)
        for c in it.children:
            add(c)

    for r in recs:
        add(r)
        canon[r.name.upper()] = (r.redefines or r.name).upper()
    for k in list(canon):  # follow a REDEFINES chain to its root storage
        seen = set()
        while canon[k] != k and canon[k] in canon and canon[k] not in seen:
            seen.add(k)
            k2 = canon[k]
            canon[k] = canon[k2] if canon[k2] != k2 else k2
            if canon[k] == k2:
                break
    return Prog(path.stem.upper(), stmts, dict(items), canon, text)


def operand(toks: list[str], i: int) -> tuple[Operand | None, int]:
    """One data-name operand at toks[i] with its `OF` qualifiers, subscripts and reference modification."""
    if i >= len(toks) or not _word(toks[i]):
        return None, i + 1
    name, quals, subs = toks[i].upper(), [], []
    i += 1
    while i + 1 < len(toks) and toks[i].upper() in ("OF", "IN") and _word(toks[i + 1]):
        quals.append(toks[i + 1].upper())
        i += 2
    if i < len(toks) and toks[i] == "(":
        depth, j, refmod = 0, i, False
        while j < len(toks):
            depth += (toks[j] == "(") - (toks[j] == ")")
            refmod = refmod or (toks[j] == ":" and depth == 1)
            if depth == 0:
                break
            j += 1
        if not refmod:
            subs = [t.upper() for t in toks[i + 1 : j] if _word(t)]
        i = j + 1
        while i < len(toks) and toks[i] == "(":  # `NAME(SUB)(1:5)`
            depth, j = 0, i
            while j < len(toks):
                depth += (toks[j] == "(") - (toks[j] == ")")
                if depth == 0:
                    break
                j += 1
            i = j + 1
    return Operand(name, tuple(quals), tuple(subs)), i


def operands(toks: list[str]) -> list[Operand]:
    out, i = [], 0
    while i < len(toks):
        op, nxt = operand(toks, i)
        if op:
            out.append(op)
        i = max(nxt, i + 1)
    return out


# ---- taint over a program's storage -----------------------------------------------------------------------------
Origin = tuple  # (kind, program, command, line, field)


class Store:
    """record -> byte offset -> the set of origins that reached it. One Store per program run."""

    def __init__(self, prog: Prog):
        self.prog = prog
        self.bytes: dict[str, dict[int, frozenset]] = defaultdict(dict)

    def items(self, op: Operand) -> list[layout.Item]:
        found = self.prog.items.get(op.name, [])
        if op.quals:
            found = [it for it in found if all(_has_ancestor(it, q) for q in op.quals)]
        return found

    def extent(self, it: layout.Item) -> tuple[str, int, int]:
        rec = it.record or it
        return (self.prog.canon.get(rec.name.upper(), rec.name.upper()), it.offset, it.size * max(it.occurs, 1))

    def origins(self, op: Operand) -> frozenset:
        out: set = set()
        for it in self.items(op):
            rec, off, ln = self.extent(it)
            row = self.bytes.get(rec, {})
            for b in range(off, off + ln):
                out |= row.get(b, frozenset())
        return frozenset(out)

    def put(self, op: Operand, origins: frozenset) -> bool:
        changed = False
        for it in self.items(op):
            rec, off, ln = self.extent(it)
            row = self.bytes[rec]
            for b in range(off, off + ln):
                cur = row.get(b, frozenset())
                if not origins <= cur:
                    row[b] = cur | origins
                    changed = True
        return changed

    def move(self, src: Operand, dst: Operand) -> bool:
        changed = False
        for s in self.items(src):
            for d in self.items(dst):
                if s.pic is not None and d.pic is not None:  # elementary -> elementary: field semantics
                    o = self.origins(src)
                    if o:
                        changed |= self.put(dst, o)
                    continue
                srec, soff, sln = self.extent(s)
                drec, doff, dln = self.extent(d)
                if d.pic is not None:
                    o = frozenset().union(
                        *(self.bytes.get(srec, {}).get(b, frozenset()) for b in range(soff, soff + sln))
                    )
                    if o:
                        changed |= self.put(dst, o)
                    continue
                row = self.bytes[drec]
                for b, o in list(self.bytes.get(srec, {}).items()):
                    if soff <= b < soff + sln and b - soff < dln:
                        cur = row.get(doff + b - soff, frozenset())
                        if not o <= cur:
                            row[doff + b - soff] = cur | o
                            changed = True
        return changed

    def fields(self, op: Operand, origin: Origin | None = None) -> list[str]:
        """The elementary names under `op` holding taint (of `origin`, when given)."""
        out: set[str] = set()

        def walk(it: layout.Item) -> None:
            rec, off, ln = self.extent(it)
            row = self.bytes.get(rec, {})
            if not it.children:
                if any((origin in row[b]) if origin else row[b] for b in range(off, off + ln) if b in row):
                    out.add(it.name.upper())
            for c in it.children:
                walk(c)

        for it in self.items(op):
            walk(it)
        return sorted(out)


def _has_ancestor(it: layout.Item, name: str) -> bool:
    p = it.parent
    while p is not None:
        if p.name.upper() == name:
            return True
        p = p.parent
    return False


def exec_parts(toks: list[str]) -> tuple[str, str, dict[str, list[str]]]:
    """`EXEC <CICS|SQL> body`: (api, canonical verb, option -> the tokens inside its parentheses)."""
    api = toks[0].upper() if toks else ""
    body = toks[1:]
    opts: dict[str, list[str]] = {}
    i = 0
    while i < len(body):
        if i + 1 < len(body) and body[i + 1] == "(" and re.match(r"^[A-Za-z]", body[i]):
            depth, j = 0, i + 1
            while j < len(body):
                depth += (body[j] == "(") - (body[j] == ")")
                if depth == 0:
                    break
                j += 1
            opts.setdefault(body[i].upper(), body[i + 2 : j])
            i = j + 1
        else:
            i += 1
    kind = "exec_cics" if api == "CICS" else "exec_sql"
    head = " ".join(t for t in body[:4] if t not in "()")
    return api, model.canonical_verb(kind, head if kind == "exec_cics" else " ".join(body[:3])), opts


def lit(toks: list[str]) -> str | None:
    if len(toks) == 1 and (m := LITERAL.match(toks[0])):
        return m.group(2).strip().upper()
    return None


# ---- the estate -------------------------------------------------------------------------------------------------
class Estate:
    def __init__(self, root: Path, spec: dict):
        self.root = root
        dirs = [root / d for d in spec["copybooks"]] + [SHIPPED_COPY]
        self.progs: dict[str, Prog] = {}
        self.refused: dict[str, str] = {}
        for p in sorted((root / spec["programs"]).glob("*.cbl")):
            try:
                self.progs[p.stem.upper()] = read_program(p, dirs)
            except (source.CopyNotFound, source.NotCobol, source.MacroLevelCics, layout.LayoutError, ValueError) as e:
                self.refused[p.stem.upper()] = f"{type(e).__name__}: {str(e).splitlines()[0][:100]}"
        self.trans = self._csd(root / spec["csd"])
        self.literal_moves: dict[str, set[str]] = defaultdict(set)
        self.other_writes: dict[str, set[str]] = defaultdict(set)
        for pr in self.progs.values():
            for st in pr.stmts:
                if st.verb == "MOVE" and "TO" in [t.upper() for t in st.toks]:
                    k = [t.upper() for t in st.toks].index("TO")
                    src_toks, dst = st.toks[:k], operands(st.toks[k + 1 :])
                    lv = lit(src_toks)
                    for d in dst:
                        if lv is not None:
                            self.literal_moves[d.name].add(lv)
                        elif src_toks and src_toks[0].upper() not in ("SPACE", "SPACES", "ZERO", "ZEROS", "LOW-VALUES"):
                            self.other_writes[d.name].add(src_toks[0].upper())
                elif st.verb == "STRING" and "INTO" in [t.upper() for t in st.toks]:
                    k = [t.upper() for t in st.toks].index("INTO")
                    for d in operands(st.toks[k + 1 :])[:1]:
                        self.other_writes[d.name].add("STRING")

    @staticmethod
    def _csd(path: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        if path.is_file():
            for m in re.finditer(
                r"DEFINE\s+TRANSACTION\((\w+)\)[^D]*?PROGRAM\((\w+)\)", decode_bytes(path.read_bytes())
            ):
                out[m.group(1).upper()] = m.group(2).upper()
        return out

    def literals_of(self, pr: Prog, op: Operand) -> tuple[set[str], list[str]]:
        """What `op` can hold: VALUE clauses (also the aligned entries of a table a REDEFINES lays over VALUEs) plus
        every literal MOVEd to that name anywhere in the estate; and what else writes it (not bounded by literals)."""
        vals: set[str] = set(self.literal_moves.get(op.name, ()))
        for it in pr.items.get(op.name, []):
            for kind, v in it.values:
                if kind == "lit":
                    vals.add(str(v).strip().upper())
            t = it.parent
            while t is not None and t.occurs <= 1:
                t = t.parent
            if t is not None:
                rec = pr.canon.get((it.record or it).name.upper())
                for other in pr.items.values():
                    for o in other:
                        if (
                            o is not it
                            and pr.canon.get((o.record or o).name.upper()) == rec
                            and o.size == it.size
                            and o.values
                            and o.offset >= t.offset
                            and (o.offset - t.offset) % t.size == (it.offset - t.offset)
                            and o.offset < t.offset + t.size * t.occurs
                        ):
                            vals |= {str(v).strip().upper() for k, v in o.values if k == "lit"}
        return vals, sorted(self.other_writes.get(op.name, ()))


def run(estate: Estate, name: str) -> dict:
    progs = estate.progs
    entry: dict[str, dict[int, frozenset]] = {p: {} for p in progs}
    reach: dict[tuple[str, Origin], tuple] = {}  # (program, origin) -> hops that brought it in
    edges: dict[tuple, dict] = {}
    unknowns: dict[tuple, dict] = {}
    findings: dict[tuple, dict] = {}

    def unknown(kind: str, prog: str, st: Stmt, detail: str) -> None:
        unknowns.setdefault(
            (kind, prog, st.line, detail),
            {"kind": kind, "program": prog, "at": f"{st.line[0]}:{st.line[1]}", "detail": detail},
        )

    for _ in range(12):  # the fixed point; a pass that changes nothing ends it
        changed = False
        for pname in sorted(progs):
            pr = progs[pname]
            store = Store(pr)
            for d_off, o in entry[pname].items():  # the COMMAREA this program was entered with
                if "DFHCOMMAREA" in pr.items:
                    rec = store.extent(pr.items["DFHCOMMAREA"][0])[0]
                    store.bytes[rec][d_off] = o
            for st in pr.stmts:  # seed every source first: flow below reads them
                if st.verb == "EXEC" and st.toks[:1] and st.toks[0].upper() == "CICS":
                    _, verb, opts = exec_parts(st.toks)
                    _cics(estate, store, st, pname, verb, opts, entry, reach, edges, unknown, findings, "seed")
            for _pass in range(8):
                grew = False
                for st in pr.stmts:
                    grew |= _flow(store, st, pr, pname)
                if not grew:
                    break
            for st in pr.stmts:
                if st.verb == "CALL":
                    unknown("static_call_not_followed", pname, st, st.toks[0].strip("'\"").upper() if st.toks else "?")
                if st.verb != "EXEC":
                    continue
                api, verb, opts = exec_parts(st.toks)
                if api == "SQL":
                    unknown("exec_sql_not_modelled", pname, st, verb)
                    continue
                if api != "CICS":
                    continue
                changed |= _cics(estate, store, st, pname, verb, opts, entry, reach, edges, unknown, findings, "sink")
        if not changed:
            break
    return _report(name, estate, edges, unknowns, findings)


def _flow(store: Store, st: Stmt, pr: Prog, pname: str) -> bool:
    toks, up = st.toks, [t.upper() for t in st.toks]
    changed = False
    if st.verb == "MOVE" and "TO" in up:
        k = up.index("TO")
        rest = [t for t in toks[:k] if t.upper() not in ("CORRESPONDING", "CORR")]
        src, _ = operand(rest, 0)
        if src:
            for d in operands(toks[k + 1 :]):
                changed |= store.move(src, d)
    elif st.verb == "STRING" and "INTO" in up:
        k = up.index("INTO")
        srcs, i = [], 0
        while i < k:
            if up[i] == "DELIMITED":
                i += 3 if up[i + 1 : i + 2] == ["BY"] else 2
                continue
            op, nxt = operand(toks[:k], i)
            if op:
                srcs.append(op)
            i = max(nxt, i + 1)
        o = frozenset().union(*(store.origins(s) for s in srcs)) if srcs else frozenset()
        dst = operands(toks[k + 1 :])[:1]
        if o and dst:
            changed |= store.put(dst[0], o)
    elif st.verb == "UNSTRING" and "INTO" in up:
        k = up.index("INTO")
        src = operands(toks[:k])[:1]
        o = store.origins(src[0]) if src else frozenset()
        if o:
            for d in operands(toks[k + 1 :]):
                changed |= store.put(d, o)
    elif st.verb == "ARITH":
        sink_at = next((i for i, t in enumerate(up) if t in ("GIVING", "=")), None)
        if sink_at is None:
            sink_at = next((i for i, t in enumerate(up) if t in ("TO", "FROM", "INTO", "BY")), None)
        if sink_at is not None:
            srcs = operands(toks[:sink_at]) + (operands(toks[sink_at + 1 :]) if up[sink_at] in ("=",) else [])
            tgt = operands(toks[sink_at + 1 :]) if up[sink_at] != "=" else operands(toks[:sink_at])
            if up[sink_at] == "=":
                srcs = operands(toks[sink_at + 1 :])
            o = frozenset().union(*(store.origins(s) for s in srcs)) if srcs else frozenset()
            if up[sink_at] != "GIVING" and up[sink_at] != "=":
                o = o | frozenset().union(*(store.origins(t) for t in tgt)) if tgt else o
            if o:
                for d in tgt:
                    changed |= store.put(d, o)
        elif up[:1] and up[0] != "":
            pass
    return changed


def _hops(reach: dict, pname: str, origin: Origin) -> tuple:
    if origin[1] == pname:
        return ()
    return reach.get((pname, origin), ())


def _cics(estate, store, st, pname, verb, opts, entry, reach, edges, unknown, findings, phase) -> bool:
    changed = False
    pr = store.prog
    ents = model.entries_for("exec_cics", verb)

    def op_of(opt: str) -> Operand | None:
        v = opts.get(opt)
        return operand(v, 0)[0] if v else None

    for e in ents:
        if (e.role in ("source", "protected_read")) != (phase == "seed"):
            continue
        if e.role in ("source", "protected_read"):
            kind = "untrusted" if e.role == "source" else "protected"
            implicit = verb == "RECEIVE MAP" and not any(o in opts for o in e.operands)
            for opt in ("MAP",) if implicit else e.operands:
                if opt not in ("INTO", "SET", "MAP"):
                    continue
                op = op_of(opt)
                if implicit:  # no INTO: the map's symbolic input record, `<map>I`
                    mapname = lit(opts.get("MAP", []))
                    op = Operand(mapname + "I", (), ()) if mapname else None
                if op is None:
                    continue
                if opt == "SET":
                    unknown("source_storage_not_modelled", pname, st, f"{verb} SET({op.name})")
                    continue
                for it in store.items(op):
                    leaves = _leaves(it)
                    for lf in leaves:
                        if verb == "RECEIVE MAP" and not (lf.name.upper().endswith("I") and lf.size > 0):
                            continue
                        o = (kind, pname, verb, st.line[1], lf.name.upper())
                        changed |= _put_item(store, lf, frozenset({o}))
        elif e.role == "sink":
            for opt in e.operands:
                op = op_of(opt)
                if op is None:
                    continue
                need = "protected" if e.sink_class == "disclosure" else "untrusted"
                hit = {o for o in store.origins(op) if o[0] == need}
                if e.sink_class == "control_transfer" and opt in ("PROGRAM", "TRANSID") and not hit:
                    idx = [s for s in op.subs if any(o[0] == "untrusted" for o in store.origins(Operand(s, (), ())))]
                    if idx:
                        unknown(
                            "tainted_index_selects_target",
                            pname,
                            st,
                            f"{verb} {opt}({op.name}) subscript {','.join(idx)}",
                        )
                for o in sorted(hit):
                    key = (e.sink_class, o[:3] + (o[3],), pname, verb, st.line, opt)
                    f = findings.setdefault(
                        key,
                        {
                            "class": e.sink_class,
                            "source": {
                                "kind": o[0],
                                "program": o[1],
                                "command": o[2],
                                "at": f"{o[1]}:{o[3]}",
                                "fields": set(),
                            },
                            "sink": {
                                "program": pname,
                                "command": verb,
                                "operand": f"{opt}({op.name})",
                                "at": f"{st.line[0]}:{st.line[1]}",
                            },
                            "path": [],
                            "carried_at_sink": set(),
                            "numeric_tested": set(),
                        },
                    )
                    f["source"]["fields"].add(o[4])
                    f["carried_at_sink"] |= set(store.fields(op, o))
                    f["path"] = [dict(h) for h in _hops(reach, pname, o)]
                    for fld in f["carried_at_sink"]:
                        if re.search(rf"\b{re.escape(fld)}\s+IS\s+(NOT\s+)?NUMERIC", pr.text, re.I):
                            f["numeric_tested"].add(fld)
        if e.role == "conduit" and verb in ("LINK", "XCTL", "RETURN"):
            changed |= _conduit(estate, store, st, pname, verb, opts, entry, reach, edges, unknown)
        elif e.role == "conduit" and verb not in ("LINK", "XCTL", "RETURN"):
            unknown("conduit_not_followed", pname, st, verb)
    return changed


def _anc(it):
    out, p = [], it.parent
    while p is not None:
        out.append(p)
        p = p.parent
    return out


def _leaves(it):
    return [it] if not it.children else [x for c in it.children for x in _leaves(c)]


def _put_item(store: Store, it: layout.Item, origins: frozenset) -> bool:
    rec, off, ln = store.extent(it)
    row, changed = store.bytes[rec], False
    for b in range(off, off + ln):
        cur = row.get(b, frozenset())
        if not origins <= cur:
            row[b] = cur | origins
            changed = True
    return changed


def _conduit(estate, store, st, pname, verb, opts, entry, reach, edges, unknown) -> bool:
    pr, changed = store.prog, False
    ca = operand(opts["COMMAREA"], 0)[0] if "COMMAREA" in opts else None
    targets: list[tuple[str, str]] = []  # (program, how resolved)
    if verb == "RETURN" and "TRANSID" not in opts:
        return False  # returns to its caller: nothing is entered
    key = "TRANSID" if verb == "RETURN" else "PROGRAM"
    toks = opts.get(key, [])
    lv = lit(toks)
    names: list[tuple[str, str]] = []
    if lv is not None:
        names = [(lv, "literal")]
    else:
        op = operand(toks, 0)[0]
        if op is None:
            unknown("target_not_modelled", pname, st, f"{verb} {key}({' '.join(toks)})")
            return False
        vals, other = estate.literals_of(pr, op)
        if not vals:
            unknown("dynamic_target_unbounded", pname, st, f"{verb} {key}({op.name})")
            return False
        names = [(v, "bounded-by-name") for v in sorted(vals)]
        if other:
            unknown(
                "dynamic_target_also_written",
                pname,
                st,
                f"{verb} {key}({op.name}) also written from {','.join(other[:4])}",
            )
    for n, how in names:
        if key == "TRANSID":
            prog = estate.trans.get(n)
            if prog is None:
                unknown("transid_not_in_csd", pname, st, f"{verb} TRANSID({n})")
                continue
            targets.append((prog, f"csd:{n}"))
        else:
            if n in estate.progs:
                targets.append((n, how))
            elif n in estate.refused:
                unknown("target_program_refused", pname, st, f"{verb} {n}: {estate.refused[n]}")
            else:
                unknown("target_not_in_estate", pname, st, f"{verb} {n}")
    for callee, how in targets:
        e = edges.setdefault(
            (pname, callee, verb, st.line),
            {
                "from": pname,
                "to": callee,
                "via": verb,
                "at": f"{st.line[0]}:{st.line[1]}",
                "resolved": how,
                "commarea": ca.name if ca else None,
                "fields": set(),
            },
        )
        if ca is None:
            continue
        for it in store.items(ca):
            rec, off, ln = store.extent(it)
            for b in range(off, off + ln):
                for o in store.bytes.get(rec, {}).get(b, ()):
                    cur = entry[callee].get(b - off, frozenset())
                    if o not in cur:
                        entry[callee][b - off] = cur | {o}
                        changed = True
                    hops = _hops(reach, pname, o) + (
                        tuple(
                            sorted(
                                {
                                    "program": pname,
                                    "via": f"{verb} {st.line[0]}:{st.line[1]}",
                                    "to": callee,
                                    "fields": tuple(store.fields(ca, o)),
                                }.items()
                            )
                        ),
                    )
                    if (callee, o) not in reach or len(hops) < len(reach[(callee, o)]):
                        reach[(callee, o)] = hops
                        changed = True
        e["fields"] |= set(store.fields(ca))
    return changed


def _report(name: str, estate: Estate, edges, unknowns, findings) -> dict:
    fl = []
    for key in sorted(findings, key=lambda k: json.dumps(k, default=str)):
        f = findings[key]
        fl.append(
            {
                **f,
                "source": {**f["source"], "fields": sorted(f["source"]["fields"])},
                "carried_at_sink": sorted(f["carried_at_sink"]),
                "numeric_tested": sorted(f["numeric_tested"]),
                "cross_program": bool(f["path"]),
            }
        )
    el = [{**e, "fields": sorted(e["fields"])} for _, e in sorted(edges.items(), key=lambda kv: str(kv[0]))]
    ul = [u for _, u in sorted(unknowns.items(), key=lambda kv: str(kv[0]))]
    by_class: dict[str, int] = defaultdict(int)
    for f in fl:
        by_class[f["class"]] += 1
    by_unknown: dict[str, int] = defaultdict(int)
    for u in ul:
        by_unknown[u["kind"]] += 1
    return {
        "model_version": model.MODEL_VERSION,
        "estate": name,
        "programs": {"analysed": sorted(estate.progs), "refused": dict(sorted(estate.refused.items()))},
        "limits": list(LIMITS),
        "edges": el,
        "findings": fl,
        "unknowns": ul,
        "counts": {
            "programs_analysed": len(estate.progs),
            "programs_refused": len(estate.refused),
            "edges": len(el),
            "findings": len(fl),
            "findings_cross_program": sum(1 for f in fl if f["cross_program"]),
            "findings_by_class": dict(sorted(by_class.items())),
            "unknowns": len(ul),
            "unknowns_by_kind": dict(sorted(by_unknown.items())),
        },
    }


def analyse(estate_name: str, corpora: Path) -> dict:
    spec = ESTATES[estate_name]
    return run(Estate(corpora / spec["dir"], spec), estate_name)


def corpora_root(arg: str | None) -> Path:
    import os

    return Path(arg or os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or REPO / ".mainframe_corpora")


def dump(rep: dict) -> str:
    return json.dumps(rep, indent=1, sort_keys=True, default=list) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["run", "check"])
    ap.add_argument("--estate", default="carddemo", choices=sorted(ESTATES))
    ap.add_argument("--corpora")
    ap.add_argument("--out", help="run: write the report here (default: print the counts)")
    a = ap.parse_args(argv)
    rep = analyse(a.estate, corpora_root(a.corpora))
    golden = GOLDEN / f"{a.estate}.json"
    if a.cmd == "check":
        if not golden.is_file() or golden.read_text() != dump(rep):
            print(f"DIFFERS from {golden.relative_to(REPO)}; regenerate with: run --out {golden.relative_to(REPO)}")
            return 1
        print("same as the golden")
        return 0
    if a.out:
        Path(a.out).write_text(dump(rep))
    print(json.dumps(rep["counts"], indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
