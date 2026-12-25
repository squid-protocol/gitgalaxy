"""#5859 slice 4: an independent interpreter for the HLASM + EXEC CICS subset the zECS programs use.

It cross-checks det/hlasm.py (the lowering to COBOL). It is written from the z/Architecture Principles of Operation
(SA22-7832) and the HLASM Language Reference (SC26-4940) alone and imports nothing from the lowering: storage is one flat
byte array holding EBCDIC (cp037) data, registers are 32-bit, an address is a number, the condition code is a real
2-bit value. It is a test instrument, not a translator input, so it lives here and not under det/ (the translator
fingerprint, evidence_report.TRANSLATOR_INPUTS, reads det/).

Scope: the instructions of the lowering's subset (B BC BCR BAS L LA ST STH CH CLC CLI MVC OC SR XC BCT IC STCM TR SLL
SLDL) and the EXEC CICS commands ZECS002 and ZECSNC issue, which are recorded as events and answered from the scenario's
facts. Anything else raises `Unsupported`, so a program is interpreted whole or not at all.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

EBCDIC = "cp037"
M32 = 0xFFFFFFFF
WS, EIB, CA, DATA, POOL, CODE = 0x1000, 0x3000, 0x4000, 0x8000, 0xF000, 0x100000
RESP = {"NORMAL": 0, "ERROR": 1, "INVREQ": 16, "LENGERR": 22, "USERIDERR": 69, "NOTAUTH": 70, "DUPREC": 14}
# the EIB fields the programs read, with this interpreter's own offsets (a program that does no arithmetic on the block
# cannot observe them): name -> (offset, length)
EIB_FIELDS = {"EIBTRNID": (0, 4), "EIBCALEN": (4, 2), "EIBRESP": (8, 4), "EIBRESP2": (12, 4), "DFHEICAP": (16, 4)}


class Unsupported(ValueError):
    pass


@dataclass
class Stmt:
    line: int
    label: str
    op: str
    operands: str


@dataclass
class Sym:
    section: str  # WS | CA | EIB | DATA | CODE | ABS
    off: int
    length: int = 1
    dsect: str = ""


@dataclass
class Result:
    events: list[tuple] = field(default_factory=list)
    outcome: str = ""  # RETURN | ABEND:<code>
    commarea: bytes = b""
    regs: list[int] = field(default_factory=list)
    mem: bytearray = field(default_factory=bytearray)
    steps: int = 0


def _scan_fields(text: str) -> tuple[str, str]:
    """The operand field is the text to the first blank outside quotes and parentheses."""
    depth, quoted = 0, False
    for i, ch in enumerate(text):
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
        elif not quoted and depth == 0 and ch in " \t":
            return text[:i], text[i:]
    return text, ""


def parse(text: str) -> list[Stmt]:
    """Fixed-format cards: columns 1-71 are the statement, a mark in column 72 (or a lone one drifted to 73) continues it
    on the next card from column 16."""
    out: list[Stmt] = []
    cards = text.replace("\r", "").split("\n")
    i = 0
    while i < len(cards):
        card, line = cards[i], i + 1
        i += 1
        if not card.strip() or card.startswith("*") or card.startswith(".*"):
            continue
        body = card[:71].rstrip()
        while (len(card) > 71 and card[71] != " ") or (len(card.rstrip()) == 73 and card[71] == " "):
            if i >= len(cards):
                break
            card = cards[i]
            i += 1
            body = body.rstrip() + " " + card[15:71].strip()
        label = body[:8].strip() if body[:1] != " " else ""
        rest = body[len(label) :].lstrip() if label else body.lstrip()
        label = label if label else ""
        if body[:1] != " ":
            parts = body.split(None, 1)
            label, rest = parts[0], parts[1] if len(parts) > 1 else ""
        op, _, tail = rest.partition(" ")
        if op == "EXEC":
            out.append(Stmt(line, label, "EXEC", tail.strip()))
            continue
        operands, _ = _scan_fields(tail.lstrip())
        out.append(Stmt(line, label.upper(), op.upper(), operands))
    return out


def _split_top(text: str) -> list[str]:
    parts, depth, quoted, cur = [], 0, False, ""
    for ch in text:
        if ch == "'":
            quoted = not quoted
        if not quoted and ch == "(":
            depth += 1
        if not quoted and ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def _const_bytes(typ: str, length: int | None, val: str) -> bytes:
    if typ == "C":
        raw = val.replace("''", "'").replace("&&", "&").encode(EBCDIC)
        n = length if length is not None else len(raw)
        return raw[:n].ljust(n, b"\x40")
    if typ == "X":
        digits = val
        n = length if length is not None else (len(digits) + 1) // 2
        digits = digits.zfill(2 * n)[-2 * n :] if length is not None else digits + ("0" * (len(digits) % 2))
        return bytes.fromhex(digits)
    if typ == "H":
        return b"".join((int(v.strip()) & 0xFFFF).to_bytes(2, "big") for v in val.split(","))
    if typ == "F":
        return b"".join((int(v.strip()) & M32).to_bytes(4, "big") for v in val.split(","))
    if typ == "P":
        neg = val.startswith("-")
        digits = val.lstrip("+-")
        n = length if length is not None else (len(digits) + 2) // 2
        return _pack_int(-int(digits) if neg else int(digits), n)[0]
    if typ == "Z":
        neg = val.startswith("-")
        digits = val.lstrip("+-")
        n = length if length is not None else len(digits)
        s = digits.zfill(n)[-n:]
        sign = 0xD if neg else 0xC
        out = bytearray(0xF0 | int(ch) for ch in s)
        out[-1] = (sign << 4) | int(s[-1])
        return bytes(out)
    raise Unsupported(f"DC type {typ}")


def _unpack_packed(raw: bytes) -> int:
    """Decode IBM S/370 packed decimal bytes -> signed Python int, raising Unsupported on S0C7."""
    if not raw:
        raise Unsupported("S0C7 empty packed field")
    sign = raw[-1] & 0x0F
    if sign < 0xA:
        raise Unsupported(f"S0C7 invalid packed sign nibble 0x{sign:X}")
    val = 0
    for i, b in enumerate(raw):
        hi = (b >> 4) & 0x0F
        if hi > 9:
            raise Unsupported(f"S0C7 invalid packed digit 0x{hi:X}")
        val = val * 10 + hi
        if i < len(raw) - 1:
            lo = b & 0x0F
            if lo > 9:
                raise Unsupported(f"S0C7 invalid packed digit 0x{lo:X}")
            val = val * 10 + lo
    return -val if sign in (0xB, 0xD) else val


def _pack_int(val: int, nbytes: int) -> tuple[bytes, bool]:
    """Encode signed Python int into `nbytes` packed decimal bytes -> `(bytes, overflow)`."""
    max_digits = 2 * nbytes - 1
    limit = 10**max_digits
    overflow = abs(val) >= limit
    mag = abs(val) % limit
    # POPS: preferred sign C (+) or D (-); zero without overflow always gets positive sign C
    sign = 0xD if (val < 0 and (mag != 0 or overflow)) else 0xC
    digits = f"{mag:0{max_digits}d}"
    nibbles = [int(ch) for ch in digits] + [sign]
    return bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2)), overflow


_DC = re.compile(r"^(\d*)([CXHFDPZ])(?:L(\d+))?(?:'((?:[^']|'')*)')?$", re.I)
_ALIGN = {"H": 2, "F": 4, "D": 8}
_SIZE = {"H": 2, "F": 4, "D": 8}
_EXT_BRANCH = {
    "BE": 8, "BZ": 8,
    "BNE": 7, "BNZ": 7,
    "BH": 2, "BP": 2,
    "BL": 4, "BM": 4,
    "BNH": 13, "BNP": 13,
    "BNL": 11, "BNM": 11,
    "BO": 1,
    "BNO": 14,
    "NOP": 0,
}  # fmt: skip
_EXT_BRANCH_REG = {"BR": 15, "NOPR": 0}


def _counter_name_ok(name: str) -> bool:
    """IBM (EXEC CICS DEFINE COUNTER / DCOUNTER): A-Z $ @ # first, then also 0-9 and _; no embedded or leading blanks."""
    return bool(name) and all(
        c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ$@#" or (i and c in "0123456789_") for i, c in enumerate(name)
    )


class Machine:
    def __init__(self, source: str):
        self.stmts = parse(source)
        self.mem = bytearray(0x20000)
        self.syms: dict[str, Sym] = {}
        self.equ: dict[str, int] = {}
        self.code: list[Stmt] = []
        self.labels: dict[str, int] = {}
        self.using: dict[str, int] = {}  # DSECT name -> register (fallback)
        self.sect_of: dict[str, str] = {}
        self.adcons: dict[int, list[str]] = {}  # DATA addr -> symbol names (resolved at run time)
        self.vcons: dict[int, str] = {}  # sentinel addr (0x7F000000+i) -> external subprogram name
        self.vcon_by_name: dict[str, int] = {}
        self.pool_next = POOL
        self.pool: dict[tuple, int] = {}
        self._layout()

    def _vcon_addr(self, name: str) -> int:
        key = name.upper()
        if key not in self.vcon_by_name:
            addr = 0x7F000000 + len(self.vcon_by_name) + 1
            self.vcon_by_name[key] = addr
            self.vcons[addr] = key
        return self.vcon_by_name[key]

    # ---- storage layout -------------------------------------------------------------------------------------------
    def _layout(self) -> None:
        sec, loc, max_loc = "", 0, 0
        data_next, data_max = DATA, DATA
        for name, (off, ln) in EIB_FIELDS.items():
            self.syms[name] = Sym("EIB", off, ln)
        for s in self.stmts:
            if s.op == "DSECT":
                sec, loc, max_loc = s.label, 0, 0
                self.sect_of[sec] = "WS" if sec == "DFHEISTG" else "CA"
                continue
            if s.op == "DFHEIENT":
                sec = "*CSECT"
                continue
            if s.op == "ORG":
                op_t = s.operands.strip()
                if not op_t:
                    if sec == "*CSECT":
                        data_next = data_max
                    else:
                        loc = max_loc
                else:
                    d = self._disp(op_t)
                    if not isinstance(d, tuple) or d[0] not in self.syms:
                        raise Unsupported(f"ORG {s.operands}")
                    target_sym = self.syms[d[0]]
                    if sec == "*CSECT":
                        data_next = DATA + target_sym.off + d[1]
                    else:
                        loc = target_sym.off + d[1]
                continue
            if s.op == "EQU":
                m = re.fullmatch(r"\*-([A-Z0-9_]+)", s.operands, re.I)
                if m:
                    self.equ[s.label] = loc - self.syms[m.group(1).upper()].off
                elif s.operands.strip() == "*" and sec == "*CSECT":
                    if s.label:
                        self.labels[s.label] = len(self.code)
                else:
                    self.equ[s.label] = int(s.operands)
                continue
            if s.op in ("DS", "DC"):
                am = re.fullmatch(r"([AV])\(([^()]+)\)", s.operands.strip(), re.I)
                if am and sec == "*CSECT":
                    atyp = am.group(1).upper()
                    data_next = -(-data_next // 4) * 4
                    args = [x.strip().upper() for x in am.group(2).split(",")]
                    if s.label:
                        self.syms[s.label] = Sym("DATA", data_next - DATA, 4 * len(args))
                    if atyp == "V":
                        for nm in args:
                            va = self._vcon_addr(nm)
                            self.mem[data_next : data_next + 4] = va.to_bytes(4, "big")
                            data_next += 4
                    else:
                        self.adcons[data_next] = args
                        data_next += 4 * len(args)
                    data_max = max(data_max, data_next)
                    continue
                m = _DC.match(s.operands)
                if not m:
                    raise Unsupported(f"{s.op} {s.operands}")
                dup, typ, ln, val = m.group(1), m.group(2).upper(), m.group(3), m.group(4)
                n = int(dup) if dup else 1
                unit = (
                    int(ln)
                    if ln
                    else (
                        len(_const_bytes(typ, None, val))
                        if val is not None and s.op == "DC"
                        else (_SIZE[typ] if typ in _SIZE else 1)
                    )
                )
                if typ in _ALIGN and sec != "*CSECT":
                    loc = -(-loc // _ALIGN[typ]) * _ALIGN[typ]
                if sec == "*CSECT":
                    if typ in _ALIGN:
                        data_next = -(-data_next // _ALIGN[typ]) * _ALIGN[typ]
                    if dup == "0":
                        if s.label and typ in _ALIGN:
                            self.labels[s.label] = len(self.code)  # DS 0H: a code label
                        elif s.label:
                            self.syms[s.label] = Sym("DATA", data_next - DATA, unit)  # DC 0CLn: a group header
                        continue
                    blob = (
                        _const_bytes(typ, int(ln) if ln else None, val)
                        if s.op == "DC" and val is not None
                        else b"\0" * unit
                    )
                    blob = blob * n
                    if s.label:
                        self.syms[s.label] = Sym("DATA", data_next - DATA, unit if n == 1 else len(blob))
                    self.mem[data_next : data_next + len(blob)] = blob
                    data_next += len(blob)
                    data_max = max(data_max, data_next)
                    continue
                if dup == "0":
                    if s.label:
                        self.syms[s.label] = Sym(self.sect_of[sec], loc, unit, dsect=sec)
                    continue
                if s.label:
                    self.syms[s.label] = Sym(self.sect_of[sec], loc, unit * n if typ in "CX" else unit, dsect=sec)
                loc += unit * n
                max_loc = max(max_loc, loc)
                continue
            if sec == "*CSECT" and s.op not in ("AMODE", "RMODE", "LTORG", "PRINT", "END", "CSECT"):
                if s.op == "USING":
                    d_name, _, r_name = s.operands.partition(",")
                    r_up = r_name.strip().upper()
                    if r_up in self.equ:
                        self.using[d_name.strip().upper()] = int(self.equ[r_up])
                    elif re.fullmatch(r"R?\d+", r_up):
                        self.using[d_name.strip().upper()] = int(r_up.lstrip("R"))
                if s.label:
                    self.labels[s.label] = len(self.code)
                self.code.append(s)
            elif s.label and sec == "*CSECT":
                self.labels[s.label] = len(self.code)

    # ---- operands -------------------------------------------------------------------------------------------------
    def _disp(self, text: str) -> int | tuple[str, int]:
        """A displacement or symbolic address: a number, an EQU, SYM[+/-n]; the symbol's own address is resolved by `_addr`."""
        text = text.strip()
        m = re.fullmatch(r"([A-Z_][A-Z0-9_]*)\s*([+-]\s*\d+)?", text, re.I)
        if re.fullmatch(r"-?\d+", text):
            return int(text)
        if not m:
            raise Unsupported(f"displacement {text}")
        name = m.group(1).upper()
        add = int(m.group(2).replace(" ", "")) if m.group(2) else 0
        if name in self.equ:
            return self.equ[name] + add
        return (name, add)

    def _base_of(self, sym: Sym, regs: list[int]) -> int:
        fixed = {"WS": WS, "EIB": EIB, "DATA": DATA}.get(sym.section)
        if fixed is not None:
            return fixed
        dsect = sym.dsect or "DFHCA"
        r = self._active_using.get(dsect)
        if r is None:
            r = self.using.get(dsect, self.using.get("DFHCA"))
        if r is None:
            raise Unsupported(f"DSECT {dsect} not addressed")
        return regs[r]

    def _lenattr(self, text: str) -> int:
        d = self._disp(text.split("(")[0])
        if isinstance(d, tuple):
            return self.syms[d[0]].length
        raise Unsupported(f"length of {text}")

    def _ss_len(self, text: str) -> int | None:
        m = re.search(r"\((\d+)[,)]", text)  # D(L,B) or D(L): a bare number in an SS first operand is the length
        return int(m.group(1)) if m else None

    def _address(self, text: str, regs: list[int], ss_first: bool = False) -> int:
        """Resolve an address operand; a literal `=C'..'` goes to the pool."""
        text = text.strip()
        if text.startswith("="):
            return self._literal(text[1:])
        m = re.fullmatch(r"([^()]*)(?:\(([^()]*)\))?", text)
        if not m:
            raise Unsupported(f"operand {text}")
        d = self._disp(m.group(1) or "0")
        if isinstance(d, tuple):
            name, add = d
            if name not in self.syms:
                raise Unsupported(f"symbol {name}")
            sym = self.syms[name]
            total = self._base_of(sym, regs) + sym.off + add
        else:
            total = d
        parts = [p.strip() for p in (m.group(2) or "").split(",")]
        if ss_first and len(parts) == 2:
            parts = parts[1:]  # D(L,B): the first item is a length
        for r in parts:
            if r and not r.isdigit():
                n = self.equ[r.upper()]
                total += regs[n] if n else 0
        return total & 0x7FFFFFFF

    def _literal(self, text: str) -> int:
        vm = re.fullmatch(r"V\(([A-Z][A-Z0-9_]*)\)", text.strip(), re.I)
        if vm:
            va = self._vcon_addr(vm.group(1))
            key = ("V", vm.group(1).upper())
            if key not in self.pool:
                self.pool[key] = self.pool_next
                self.mem[self.pool_next : self.pool_next + 4] = va.to_bytes(4, "big")
                self.pool_next += 8
            return self.pool[key]
        m = re.fullmatch(r"([CXHFPZ])(?:L(\d+))?'((?:[^']|'')*)'", text, re.I)
        if not m:
            raise Unsupported(f"literal ={text}")
        blob = _const_bytes(m.group(1).upper(), int(m.group(2)) if m.group(2) else None, m.group(3))
        key = (text,)
        if key not in self.pool:
            self.pool[key] = self.pool_next
            self.mem[self.pool_next : self.pool_next + len(blob)] = blob
            self.pool_next += len(blob) + 8
        return self.pool[key]

    def _lit_len(self, text: str) -> int:
        m = re.fullmatch(r"=([CXHFPZ])(?:L(\d+))?'((?:[^']|'')*)'", text.strip(), re.I)
        if not m:
            raise Unsupported(f"literal {text}")
        return len(_const_bytes(m.group(1).upper(), int(m.group(2)) if m.group(2) else None, m.group(3)))

    def _imm(self, text: str) -> int:
        text = text.strip()
        m = re.fullmatch(r"([CXB])'((?:[^']|'')*)'", text, re.I)
        if m:
            t, v = m.group(1).upper(), m.group(2)
            return v.replace("''", "'").encode(EBCDIC)[0] if t == "C" else int(v, 16) if t == "X" else int(v, 2)
        d = self._disp(text)
        if isinstance(d, tuple):
            raise Unsupported(f"immediate {text}")
        return d

    def _reg(self, text: str) -> int:
        t = text.strip().upper()
        return (
            int(t[1:]) if re.fullmatch(r"R\d+", t) and t not in self.equ else self.equ[t] if t in self.equ else int(t)
        )

    # ---- execution ------------------------------------------------------------------------------------------------
    def run(self, commarea: bytes, *, facts: dict | None = None, max_steps: int = 200000) -> Result:
        facts = facts or {}
        res = Result(mem=self.mem)
        mem = self.mem
        regs = [0] * 16
        cc = 0
        self._active_using: dict[str, int] = {}
        for ad_addr, syms in self.adcons.items():
            for i, sn in enumerate(syms):
                if sn in self.syms:
                    sym = self.syms[sn]
                    base = {"WS": WS, "EIB": EIB, "DATA": DATA}.get(sym.section, 0)
                    mem[ad_addr + 4 * i : ad_addr + 4 * i + 4] = (base + sym.off).to_bytes(4, "big")
        mem[WS : WS + 0x1000] = (
            bytes([facts.get("fill", 0)]) * 0x1000
        )  # DFHEISTG is not initialised (design doc assumption 2)
        mem[CA : CA + len(commarea)] = commarea
        for name, v in (
            ("EIBTRNID", facts.get("transid", "ZSEC").ljust(4).encode(EBCDIC)),
            ("EIBCALEN", len(commarea).to_bytes(2, "big")),
            ("EIBRESP", bytes(4)),
            ("DFHEICAP", CA.to_bytes(4, "big")),
        ):
            off, ln = EIB_FIELDS[name]
            mem[EIB + off : EIB + off + ln] = v
        regs[10], regs[11], regs[12] = WS, EIB, CODE
        pc = 0

        def rd(a: int, n: int) -> bytes:
            return bytes(mem[a : a + n])

        def wr(a: int, b: bytes) -> None:
            mem[a : a + len(b)] = b

        def fetch_len(sym_text: str) -> int:
            return self._lenattr(sym_text)

        def exec_ss(
            s_op: str, s_ops: list[str], len1_override: int | None = None, len2_override: int | None = None
        ) -> None:
            nonlocal cc
            if s_op == "CLC":
                n = (
                    len1_override
                    if len1_override is not None
                    else (
                        self._ss_len(s_ops[0])
                        or (self._lit_len(s_ops[0]) if s_ops[0].startswith("=") else fetch_len(s_ops[0]))
                    )
                )
                a = rd(self._address(s_ops[0], regs, True), n)
                b = rd(self._address(s_ops[1], regs), n)
                cc = 0 if a == b else 1 if a < b else 2
            elif s_op in ("MVC", "OC", "XC"):
                n = len1_override if len1_override is not None else (self._ss_len(s_ops[0]) or fetch_len(s_ops[0]))
                dst = self._address(s_ops[0], regs, True)
                src = self._address(s_ops[1], regs)
                if s_op == "MVC":
                    for k in range(n):  # byte by byte, left to right: an overlap propagates (POPS)
                        mem[dst + k] = mem[src + k]
                else:
                    acc = 0
                    for k in range(n):
                        mem[dst + k] = (mem[dst + k] | mem[src + k]) if s_op == "OC" else (mem[dst + k] ^ mem[src + k])
                        acc |= mem[dst + k]
                    cc = 0 if acc == 0 else 1
            elif s_op == "TR":
                n = len1_override if len1_override is not None else self._ss_len(s_ops[0])
                if n is None:
                    raise Unsupported("TR without an explicit length")
                a = self._address(s_ops[0], regs, True)
                t = self._address(s_ops[1], regs)
                for k in range(n):
                    mem[a + k] = mem[t + mem[a + k]]
            elif s_op == "TRT":
                n = len1_override if len1_override is not None else (self._ss_len(s_ops[0]) or fetch_len(s_ops[0]))
                a = self._address(s_ops[0], regs, True)
                t = self._address(s_ops[1], regs)
                cc = 0
                for k in range(n):
                    fn = mem[t + mem[a + k]]
                    if fn != 0:
                        regs[1] = (a + k) & 0x7FFFFFFF
                        regs[2] = (regs[2] & 0xFFFFFF00) | fn
                        cc = 2 if k == n - 1 else 1
                        break
            elif s_op == "PACK":
                n1 = len1_override if len1_override is not None else (self._ss_len(s_ops[0]) or fetch_len(s_ops[0]))
                n2 = len2_override if len2_override is not None else (self._ss_len(s_ops[1]) or fetch_len(s_ops[1]))
                a1 = self._address(s_ops[0], regs, True)
                a2 = self._address(s_ops[1], regs, True)
                src_b = rd(a2, n2)
                out_b = bytearray(n1)
                last = src_b[-1]
                out_b[-1] = ((last & 0x0F) << 4) | ((last >> 4) & 0x0F)
                si = n2 - 2
                for di in range(n1 - 2, -1, -1):
                    lo = src_b[si] & 0x0F if si >= 0 else 0
                    si -= 1
                    hi = src_b[si] & 0x0F if si >= 0 else 0
                    si -= 1
                    out_b[di] = (hi << 4) | lo
                wr(a1, bytes(out_b))
            elif s_op == "UNPK":
                n1 = len1_override if len1_override is not None else (self._ss_len(s_ops[0]) or fetch_len(s_ops[0]))
                n2 = len2_override if len2_override is not None else (self._ss_len(s_ops[1]) or fetch_len(s_ops[1]))
                a1 = self._address(s_ops[0], regs, True)
                a2 = self._address(s_ops[1], regs, True)
                src_b = rd(a2, n2)
                out_b = bytearray(b"\xf0" * n1)
                last = src_b[-1]
                out_b[-1] = ((last & 0x0F) << 4) | ((last >> 4) & 0x0F)
                nibbles = []
                for b in src_b[:-1]:
                    nibbles.append((b >> 4) & 0x0F)
                    nibbles.append(b & 0x0F)
                ni = len(nibbles) - 1
                for di in range(n1 - 2, -1, -1):
                    out_b[di] = 0xF0 | (nibbles[ni] if ni >= 0 else 0)
                    ni -= 1
                wr(a1, bytes(out_b))
            else:
                raise Unsupported(f"EX target instruction {s_op}")

        while True:
            if pc >= len(self.code):
                raise Unsupported("fell off the end of the program")
            res.steps += 1
            if res.steps > max_steps:
                raise Unsupported("step limit")
            s = self.code[pc]
            pc += 1
            op, ops = s.op, _split_top(s.operands) if s.op != "EXEC" else []
            if op == "EXEC":
                outcome = self._cics(s.operands, regs, facts, res, mem)
                if outcome:
                    res.outcome = outcome
                    break
                continue
            if op == "USING":
                d_name, r_name = ops[0].strip().upper(), ops[1].strip()
                self._active_using[d_name] = self._reg(r_name)
                continue
            if op == "DROP":
                for r_name in ops:
                    rn = self._reg(r_name)
                    for k_d in [k for k, v in self._active_using.items() if v == rn]:
                        del self._active_using[k_d]
                continue
            if op == "CALL":
                sub = ops[0].strip().upper()
                arg_addrs: list[int] = []
                if len(ops) >= 2 and ops[1].strip().startswith("("):
                    inner = ops[1].strip()[1:-1]
                    for a_txt in _split_top(inner):
                        a_t = a_txt.strip()
                        if not a_t:
                            continue
                        if a_t.startswith("(") and a_t.endswith(")"):
                            arg_addrs.append(regs[self._reg(a_t[1:-1])])
                        else:
                            arg_addrs.append(self._address(a_t, regs))
                fn = (facts.get("calls") or {}).get(sub)
                if fn is None:
                    raise Unsupported(f"CALL {sub} (no handler in facts['calls'])")
                rc = fn(mem, arg_addrs)
                regs[15] = rc & M32
                res.events.append(("CALL", sub, tuple(arg_addrs)))
                continue
            if op in ("B", "BC") or op in _EXT_BRANCH:
                mask = 15 if op == "B" else (_EXT_BRANCH[op] if op in _EXT_BRANCH else self._imm(ops[0]))
                target = ops[-1].strip()
                if mask & (8 >> cc):
                    pc = self.labels[target.upper()]
            elif op == "BCR" or op in _EXT_BRANCH_REG:
                mask = _EXT_BRANCH_REG[op] if op in _EXT_BRANCH_REG else self._imm(ops[0])
                r = self._reg(ops[0] if op in _EXT_BRANCH_REG else ops[1])
                if mask & (8 >> cc) and r != 0:
                    pc = (regs[r] - CODE) // 8
            elif op in ("BAS", "BAL"):
                r = self._reg(ops[0])
                regs[r] = CODE + 8 * pc
                pc = self.labels[ops[1].strip().upper()]
            elif op in ("BALR", "BASR"):
                r1, r2 = self._reg(ops[0]), self._reg(ops[1])
                ret = CODE + 8 * pc
                if r2 != 0 and regs[r2] in self.vcons:
                    sub = self.vcons[regs[r2]]
                    plist_addr = regs[1]
                    arg_addrs = []
                    if plist_addr in self.adcons:
                        for i in range(len(self.adcons[plist_addr])):
                            arg_addrs.append(int.from_bytes(rd(plist_addr + 4 * i, 4), "big") & 0x7FFFFFFF)
                    fn = (facts.get("calls") or {}).get(sub)
                    if fn is None:
                        raise Unsupported(f"CALL {sub} via =V({sub}) (no handler in facts['calls'])")
                    rc = fn(mem, arg_addrs)
                    regs[r1] = ret
                    regs[15] = rc & M32
                    res.events.append(("CALL", sub, tuple(arg_addrs)))
                else:
                    target_pc = (regs[r2] - CODE) // 8 if r2 != 0 else None
                    regs[r1] = ret
                    if target_pc is not None:
                        pc = target_pc
            elif op == "BCT":
                r = self._reg(ops[0])
                regs[r] = (regs[r] - 1) & M32
                if regs[r] != 0:
                    pc = self.labels[ops[1].strip().upper()]
            elif op == "BCTR":
                r1, r2 = self._reg(ops[0]), self._reg(ops[1])
                regs[r1] = (regs[r1] - 1) & M32
                if regs[r1] != 0 and r2 != 0:
                    pc = (regs[r2] - CODE) // 8
            elif op in ("BXH", "BXLE"):
                r1, r3 = self._reg(ops[0]), self._reg(ops[1])
                s1 = regs[r1] - (1 << 32) if regs[r1] & 0x80000000 else regs[r1]
                s3 = regs[r3] - (1 << 32) if regs[r3] & 0x80000000 else regs[r3]
                raw_c = regs[r3 | 1]
                sc = raw_c - (1 << 32) if raw_c & 0x80000000 else raw_c
                sum_u = (s1 + s3) & M32
                regs[r1] = sum_u
                sum_s = sum_u - (1 << 32) if sum_u & 0x80000000 else sum_u
                if (op == "BXH" and sum_s > sc) or (op == "BXLE" and sum_s <= sc):
                    pc = self.labels[ops[2].strip().upper()]
            elif op == "L":
                regs[self._reg(ops[0])] = int.from_bytes(rd(self._address(ops[1], regs), 4), "big")
            elif op == "LH":
                v = int.from_bytes(rd(self._address(ops[1], regs), 2), "big", signed=True)
                regs[self._reg(ops[0])] = v & M32
            elif op in ("LR", "LTR"):
                a, b = self._reg(ops[0]), self._reg(ops[1])
                regs[a] = regs[b]
                if op == "LTR":
                    sv = regs[a] - (1 << 32) if regs[a] & 0x80000000 else regs[a]
                    cc = 0 if sv == 0 else 1 if sv < 0 else 2
            elif op == "LA":
                regs[self._reg(ops[0])] = self._address(ops[1], regs)
            elif op == "ST":
                wr(self._address(ops[1], regs), regs[self._reg(ops[0])].to_bytes(4, "big"))
            elif op == "STH":
                wr(self._address(ops[1], regs), (regs[self._reg(ops[0])] & 0xFFFF).to_bytes(2, "big"))
            elif op in ("CH", "C", "CR"):
                a = regs[self._reg(ops[0])]
                a = a - (1 << 32) if a & 0x80000000 else a
                if op == "CR":
                    raw_b = regs[self._reg(ops[1])]
                    b = raw_b - (1 << 32) if raw_b & 0x80000000 else raw_b
                elif op == "C":
                    b = int.from_bytes(rd(self._address(ops[1], regs), 4), "big", signed=True)
                else:
                    b = int.from_bytes(rd(self._address(ops[1], regs), 2), "big", signed=True)
                cc = 0 if a == b else 1 if a < b else 2
            elif op in ("A", "AR", "AH", "S", "SR", "SH"):
                r = self._reg(ops[0])
                sa = regs[r] - (1 << 32) if regs[r] & 0x80000000 else regs[r]
                if op in ("AR", "SR"):
                    raw_b = regs[self._reg(ops[1])]
                    sb = raw_b - (1 << 32) if raw_b & 0x80000000 else raw_b
                elif op in ("A", "S"):
                    sb = int.from_bytes(rd(self._address(ops[1], regs), 4), "big", signed=True)
                else:
                    sb = int.from_bytes(rd(self._address(ops[1], regs), 2), "big", signed=True)
                d = sa + sb if op in ("A", "AR", "AH") else sa - sb
                cc = 3 if d < -(1 << 31) or d >= (1 << 31) else 0 if d == 0 else 1 if d < 0 else 2
                regs[r] = d & M32
            elif op == "MVI":
                mem[self._address(ops[0], regs)] = self._imm(ops[1]) & 0xFF
            elif op == "TM":
                val = mem[self._address(ops[0], regs)]
                mask = self._imm(ops[1]) & 0xFF
                masked = val & mask
                cc = 0 if (mask == 0 or masked == 0) else 3 if masked == mask else 1
            elif op in ("OI", "NI", "XI"):
                addr = self._address(ops[0], regs)
                imm = self._imm(ops[1]) & 0xFF
                val = (mem[addr] | imm) if op == "OI" else (mem[addr] & imm) if op == "NI" else (mem[addr] ^ imm)
                mem[addr] = val
                cc = 0 if val == 0 else 1
            elif op in ("CLC", "MVC", "OC", "XC", "TR", "TRT", "PACK", "UNPK"):
                exec_ss(op, ops)
            elif op == "CLI":
                a = rd(self._address(ops[0], regs), 1)[0]
                b = self._imm(ops[1])
                cc = 0 if a == b else 1 if a < b else 2
            elif op == "IC":
                r = self._reg(ops[0])
                regs[r] = (regs[r] & 0xFFFFFF00) | mem[self._address(ops[1], regs)]
            elif op == "STCM":
                r, mask = self._reg(ops[0]), self._imm(ops[1])
                a = self._address(ops[2], regs)
                for k in range(4):
                    if mask & (8 >> k):
                        mem[a] = (regs[r] >> (24 - 8 * k)) & 0xFF
                        a += 1
            elif op == "ICM":
                r, mask = self._reg(ops[0]), self._imm(ops[1])
                if mask == 0:
                    cc = 0
                else:
                    a = self._address(ops[2], regs)
                    fetched: list[int] = []
                    val = regs[r]
                    for k in range(4):
                        if mask & (8 >> k):
                            b = mem[a]
                            a += 1
                            fetched.append(b)
                            shift = 24 - 8 * k
                            val = (val & ~(0xFF << shift)) | (b << shift)
                    regs[r] = val & M32
                    cc = 0 if all(b == 0 for b in fetched) else 1 if (fetched[0] & 0x80) else 2
            elif op == "CLM":
                r, mask = self._reg(ops[0]), self._imm(ops[1])
                if mask == 0:
                    cc = 0
                else:
                    a = self._address(ops[2], regs)
                    rbytes = bytes((regs[r] >> (24 - 8 * k)) & 0xFF for k in range(4) if mask & (8 >> k))
                    mbytes = rd(a, len(rbytes))
                    cc = 0 if rbytes == mbytes else 1 if rbytes < mbytes else 2
            elif op == "MVCL":
                e1, e2 = self._reg(ops[0]), self._reg(ops[1])
                if e1 % 2 or e2 % 2:
                    raise Unsupported("S0C6 MVCL odd register")
                a1, l1 = regs[e1] & 0x7FFFFFFF, regs[e1 + 1] & 0xFFFFFF
                a2, l2 = regs[e2] & 0x7FFFFFFF, regs[e2 + 1] & 0xFFFFFF
                pad = (regs[e2 + 1] >> 24) & 0xFF
                k = min(l1, l2)
                if k > 0 and a1 > a2 and a1 < a2 + k:
                    cc = 3
                else:
                    cc = 0 if l1 == l2 else 1 if l1 < l2 else 2
                    for i in range(l1):
                        mem[a1 + i] = mem[a2 + i] if i < l2 else pad
                    if l1 > 0:
                        regs[e1] = (a1 + l1) & 0x7FFFFFFF
                    regs[e1 + 1] = 0
                    if e2 != e1 and k > 0:
                        regs[e2] = (a2 + k) & 0x7FFFFFFF
                        regs[e2 + 1] = (pad << 24) | (l2 - k)
            elif op == "CLCL":
                e1, e2 = self._reg(ops[0]), self._reg(ops[1])
                if e1 % 2 or e2 % 2:
                    raise Unsupported("S0C6 CLCL odd register")
                a1, l1, hi1 = regs[e1] & 0x7FFFFFFF, regs[e1 + 1] & 0xFFFFFF, regs[e1 + 1] & 0xFF000000
                a2, l2, pad = regs[e2] & 0x7FFFFFFF, regs[e2 + 1] & 0xFFFFFF, (regs[e2 + 1] >> 24) & 0xFF
                cc = 0
                adv1, adv2 = l1, l2
                for i in range(max(l1, l2)):
                    b1 = mem[a1 + i] if i < l1 else pad
                    b2 = mem[a2 + i] if i < l2 else pad
                    if b1 != b2:
                        cc = 1 if b1 < b2 else 2
                        adv1, adv2 = min(i, l1), min(i, l2)
                        break
                regs[e1] = (a1 + adv1) & 0x7FFFFFFF
                regs[e1 + 1] = hi1 | (l1 - adv1)
                if e2 != e1:
                    regs[e2] = (a2 + adv2) & 0x7FFFFFFF
                    regs[e2 + 1] = (pad << 24) | (l2 - adv2)
            elif op == "EX":
                r = self._reg(ops[0])
                tgt = self.code[self.labels[ops[1].strip().upper()]]
                if tgt.op == "EX":
                    raise Unsupported("S0C3 EX of EX")
                tops = _split_top(tgt.operands)
                mod = 0 if r == 0 else (regs[r] & 0xFF)
                if tgt.op in ("MVC", "CLC", "OC", "XC", "TR", "TRT"):
                    raw_l = self._ss_len(tops[0])
                    base_code = max((raw_l if raw_l is not None else fetch_len(tops[0])) - 1, 0)
                    exec_ss(tgt.op, tops, len1_override=(base_code | mod) + 1)
                elif tgt.op in ("PACK", "UNPK"):
                    r1 = self._ss_len(tops[0])
                    r2 = self._ss_len(tops[1])
                    b1 = max((r1 if r1 is not None else fetch_len(tops[0])) - 1, 0)
                    b2 = max((r2 if r2 is not None else fetch_len(tops[1])) - 1, 0)
                    eff = ((b1 << 4) | b2) | mod
                    exec_ss(tgt.op, tops, len1_override=((eff >> 4) & 0xF) + 1, len2_override=(eff & 0xF) + 1)
                else:
                    raise Unsupported(f"EX target {tgt.op}")
            elif op == "MH":
                r = self._reg(ops[0])
                sa = regs[r] - (1 << 32) if regs[r] & 0x80000000 else regs[r]
                sb = int.from_bytes(rd(self._address(ops[1], regs), 2), "big", signed=True)
                regs[r] = (sa * sb) & M32
            elif op in ("M", "MR"):
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported(f"S0C6 {op} odd register")
                sa = regs[r + 1] - (1 << 32) if regs[r + 1] & 0x80000000 else regs[r + 1]
                if op == "MR":
                    raw_b = regs[self._reg(ops[1])]
                    sb = raw_b - (1 << 32) if raw_b & 0x80000000 else raw_b
                else:
                    sb = int.from_bytes(rd(self._address(ops[1], regs), 4), "big", signed=True)
                prod = (sa * sb) & ((1 << 64) - 1)
                regs[r], regs[r + 1] = prod >> 32, prod & M32
            elif op in ("D", "DR"):
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported(f"S0C6 {op} odd register")
                s_hi = regs[r] - (1 << 32) if regs[r] & 0x80000000 else regs[r]
                dividend = (s_hi << 32) | regs[r + 1]
                if op == "DR":
                    raw_b = regs[self._reg(ops[1])]
                    divisor = raw_b - (1 << 32) if raw_b & 0x80000000 else raw_b
                else:
                    divisor = int.from_bytes(rd(self._address(ops[1], regs), 4), "big", signed=True)
                if divisor == 0:
                    raise Unsupported(f"S0C9 {op} divide by zero")
                q_mag = abs(dividend) // abs(divisor)
                q = -q_mag if (dividend < 0) ^ (divisor < 0) else q_mag
                if q < -(1 << 31) or q >= (1 << 31):
                    raise Unsupported(f"S0C9 {op} quotient overflow ({q})")
                rem = dividend - q * divisor
                regs[r], regs[r + 1] = rem & M32, q & M32
            elif op in ("N", "NR", "O", "OR", "X", "XR"):
                r = self._reg(ops[0])
                if op in ("NR", "OR", "XR"):
                    b = regs[self._reg(ops[1])]
                else:
                    b = int.from_bytes(rd(self._address(ops[1], regs), 4), "big")
                if op in ("N", "NR"):
                    regs[r] = (regs[r] & b) & M32
                elif op in ("O", "OR"):
                    regs[r] = (regs[r] | b) & M32
                else:
                    regs[r] = (regs[r] ^ b) & M32
                cc = 0 if regs[r] == 0 else 1
            elif op == "SLL":
                r = self._reg(ops[0])
                regs[r] = (regs[r] << (self._shift(ops[1], regs))) & M32
            elif op == "SRL":
                r = self._reg(ops[0])
                regs[r] = (regs[r] >> self._shift(ops[1], regs)) & M32
            elif op == "SRA":
                r = self._reg(ops[0])
                sa = regs[r] - (1 << 32) if regs[r] & 0x80000000 else regs[r]
                val = sa >> self._shift(ops[1], regs)
                regs[r] = val & M32
                cc = 0 if val == 0 else 1 if val < 0 else 2
            elif op == "SLA":
                r = self._reg(ops[0])
                k = self._shift(ops[1], regs)
                sign = (regs[r] >> 31) & 1
                mag = regs[r] & 0x7FFFFFFF
                ovf = False
                for _ in range(k):
                    if ((mag >> 30) & 1) != sign:
                        ovf = True
                    mag = (mag << 1) & 0x7FFFFFFF
                regs[r] = (sign << 31) | mag
                sv = regs[r] - (1 << 32) if sign else regs[r]
                cc = 3 if ovf else 0 if sv == 0 else 1 if sv < 0 else 2
            elif op == "SLDL":
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported("SLDL on an odd register")
                pair = (regs[r] << 32) | regs[r + 1]
                pair = (pair << self._shift(ops[1], regs)) & ((1 << 64) - 1)
                regs[r], regs[r + 1] = pair >> 32, pair & M32
            elif op == "SRDL":
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported("S0C6 SRDL odd register")
                pair = ((regs[r] << 32) | regs[r + 1]) >> self._shift(ops[1], regs)
                regs[r], regs[r + 1] = (pair >> 32) & M32, pair & M32
            elif op == "SRDA":
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported("S0C6 SRDA odd register")
                s_hi = regs[r] - (1 << 32) if regs[r] & 0x80000000 else regs[r]
                val64 = ((s_hi << 32) | regs[r + 1]) >> self._shift(ops[1], regs)
                regs[r], regs[r + 1] = (val64 >> 32) & M32, val64 & M32
                cc = 0 if val64 == 0 else 1 if val64 < 0 else 2
            elif op == "SLDA":
                r = self._reg(ops[0])
                if r % 2:
                    raise Unsupported("S0C6 SLDA odd register")
                k = self._shift(ops[1], regs)
                sign = (regs[r] >> 31) & 1
                mag = ((regs[r] & 0x7FFFFFFF) << 32) | regs[r + 1]
                ovf = False
                for _ in range(k):
                    if ((mag >> 62) & 1) != sign:
                        ovf = True
                    mag = (mag << 1) & ((1 << 63) - 1)
                u64 = (sign << 63) | mag
                regs[r], regs[r + 1] = (u64 >> 32) & M32, u64 & M32
                s64 = u64 - (1 << 64) if sign else u64
                cc = 3 if ovf else 0 if s64 == 0 else 1 if s64 < 0 else 2
            elif op in ("ZAP", "AP", "SP", "CP", "MP", "DP"):
                n1 = self._ss_len(ops[0]) or fetch_len(ops[0])
                n2 = self._ss_len(ops[1]) or (self._lit_len(ops[1]) if ops[1].startswith("=") else fetch_len(ops[1]))
                a1 = self._address(ops[0], regs, True)
                a2 = self._address(ops[1], regs, True)
                v2 = _unpack_packed(rd(a2, n2))
                if op == "ZAP":
                    raw, ovf = _pack_int(v2, n1)
                    wr(a1, raw)
                    cc = 3 if ovf else 0 if v2 == 0 else 1 if v2 < 0 else 2
                elif op in ("AP", "SP"):
                    v1 = _unpack_packed(rd(a1, n1))
                    val = v1 + v2 if op == "AP" else v1 - v2
                    raw, ovf = _pack_int(val, n1)
                    wr(a1, raw)
                    cc = 3 if ovf else 0 if val == 0 else 1 if val < 0 else 2
                elif op == "CP":
                    v1 = _unpack_packed(rd(a1, n1))
                    cc = 0 if v1 == v2 else 1 if v1 < v2 else 2
                elif op == "MP":
                    if not (1 <= n2 <= 8 and n2 < n1):
                        raise Unsupported(f"S0C6 MP lengths {n1},{n2}")
                    raw1 = rd(a1, n1)
                    if any(raw1[:n2]):
                        raise Unsupported("S0C7 MP missing leading zero bytes")
                    v1 = _unpack_packed(raw1)
                    raw, _ = _pack_int(v1 * v2, n1)
                    wr(a1, raw)
                else:  # DP
                    if not (1 <= n2 <= 8 and n2 < n1):
                        raise Unsupported(f"S0C6 DP lengths {n1},{n2}")
                    v1 = _unpack_packed(rd(a1, n1))
                    if v2 == 0:
                        raise Unsupported("S0CB DP divide by zero")
                    q_mag = abs(v1) // abs(v2)
                    q = -q_mag if (v1 < 0) ^ (v2 < 0) else q_mag
                    r = v1 - q * v2
                    q_bytes, q_ovf = _pack_int(q, n1 - n2)
                    if q_ovf:
                        raise Unsupported("S0CB DP quotient overflow")
                    r_bytes, _ = _pack_int(r, n2)
                    wr(a1, q_bytes + r_bytes)
            elif op == "CVB":
                v = _unpack_packed(rd(self._address(ops[1], regs), 8))
                if v < -(1 << 31) or v >= (1 << 31):
                    raise Unsupported(f"S0C9 CVB overflow ({v})")
                regs[self._reg(ops[0])] = v & M32
            elif op == "CVD":
                raw_r = regs[self._reg(ops[0])]
                sv = raw_r - (1 << 32) if raw_r & 0x80000000 else raw_r
                wr(self._address(ops[1], regs), _pack_int(sv, 8)[0])
            else:
                raise Unsupported(f"instruction {op} at line {s.line}")
        res.commarea = bytes(mem[CA : CA + len(commarea)])
        res.regs = regs
        return res

    def _shift(self, text: str, regs: list[int]) -> int:
        m = re.fullmatch(r"([^()]*)\(([^(),]+)\)", text.strip())
        if m and m.group(2).strip().isdigit():
            d = self._disp(m.group(1) or "0")
            base = int(m.group(2).strip())
            if isinstance(d, int):
                return (d + (regs[base] if base else 0)) & 0x3F
        return self._address(text, regs) & 0x3F  # the second-operand address, low six bits (POPS)

    # ---- EXEC CICS ------------------------------------------------------------------------------------------------
    def _opts(self, text: str) -> tuple[str, dict[str, str]]:
        body = text.replace("CICS", "", 1).strip()
        head = re.match(r"([A-Z]+(?:\s+[A-Z]+)?)", body)
        cmd = head.group(1) if head else ""
        two = {"WRITEQ TD", "WRITE OPERATOR", "DEFINE DCOUNTER"}
        if cmd.split()[0] in ("WRITEQ", "WRITE", "DEFINE") and cmd in two:
            rest = body[len(cmd) :]
        else:
            cmd = cmd.split()[0]
            rest = body[len(cmd) :]
        opts: dict[str, str] = {}
        if cmd == "DEFINE DCOUNTER":  # the command's own name operand: DEFINE DCOUNTER(name)
            opts["DCOUNTER"] = ""
        for m in re.finditer(r"([A-Z0-9]+)\s*\(((?:[^()']|'[^']*')*)\)", rest):
            opts[m.group(1)] = m.group(2).strip()
        for w in re.findall(r"\b([A-Z]+)\b(?!\s*\()", re.sub(r"\([^)]*\)", "", rest)):
            opts.setdefault(w, "")
        if cmd == "DEFINE DCOUNTER":
            opts["DCOUNTER"] = re.match(r"\s*\(([^)]*)\)", rest).group(1).strip()
        return cmd, opts

    def _operand_bytes(self, arg: str, regs: list[int], mem: bytearray, length: int | None = None) -> bytes:
        a = self._address(arg, regs)
        n = length if length is not None else self._lenattr(arg)
        return bytes(mem[a : a + n])

    def _cics(self, text: str, regs: list[int], facts: dict, res: Result, mem: bytearray) -> str:
        cmd, o = self._opts(text)
        resp_off = EIB + EIB_FIELDS["EIBRESP"][0]

        def setresp(v: int) -> None:
            mem[resp_off : resp_off + 4] = v.to_bytes(4, "big")

        if cmd == "RETURN":
            res.events.append(("RETURN",))
            return "RETURN"
        if cmd == "ABEND":
            arg = o["ABCODE"]
            code = arg.strip("'") if arg.startswith("'") else self._operand_bytes(arg, regs, mem, 4).decode(EBCDIC)
            res.events.append(("ABEND", code))
            return f"ABEND:{code}"
        if cmd == "ASKTIME":
            a = self._address(o["ABSTIME"], regs)
            mem[a : a + 8] = (0).to_bytes(8, "big")
        elif cmd == "FORMATTIME":
            clock = facts.get("clock", "2026/10/01 10:30:15")
            d, t = clock.split(" ")
            a = self._address(o["YYYYMMDD"], regs)
            mem[a : a + 10] = d.encode(EBCDIC)
            a = self._address(o["TIME"], regs)
            mem[a : a + 8] = t.encode(EBCDIC)
        elif cmd == "WRITEQ TD":
            n = (
                int.from_bytes(self._operand_bytes(o["LENGTH"], regs, mem), "big")
                if not o["LENGTH"].isdigit()
                else int(o["LENGTH"])
            )
            res.events.append(("WRITEQ TD", o["QUEUE"].strip("'"), self._operand_bytes(o["FROM"], regs, mem, n)))
        elif cmd == "WRITE OPERATOR":
            n = int.from_bytes(self._operand_bytes(o["TEXTLENGTH"], regs, mem), "big")
            nroutes = int.from_bytes(self._operand_bytes(o["NUMROUTES"], regs, mem), "big")
            codes = self._operand_bytes(o["ROUTECODES"], regs, mem, nroutes)
            res.events.append(("WRITE OPERATOR", self._operand_bytes(o["TEXT"], regs, mem, n), codes, nroutes))
        elif cmd == "VERIFY":
            uid = self._operand_bytes(o["USERID"], regs, mem, 8)
            pw = self._operand_bytes(o["PASSWORD"], regs, mem, 8)
            verdict = (facts.get("verify") or {}).get(uid.hex().upper(), "NORMAL")
            res.events.append(("VERIFY", uid, pw))
            setresp(RESP[verdict])
        elif cmd == "ASSIGN":
            for k, v in (
                ("APPLID", facts.get("applid", "ZECSAPPL")),
                ("SYSID", facts.get("sysid", "ZECS")),
                ("STARTCODE", facts.get("startcode", "TD")),
            ):
                if k in o:
                    b = v.encode(EBCDIC)
                    a = self._address(o[k], regs)
                    mem[a : a + len(b)] = b
        elif cmd == "RECEIVE":
            data = facts.get("terminal", b"")
            a = self._address(o["INTO"], regs)
            n = self._lenattr(o["INTO"])
            mem[a : a + min(n, len(data))] = data[:n]  # the bytes beyond the input are left as they were
        elif cmd == "DEFINE DCOUNTER":
            name = self._operand_bytes(o["DCOUNTER"], regs, mem, 16)
            exists = name in (facts.get("counters") or ())
            bad = not _counter_name_ok(name.decode(EBCDIC).rstrip(" "))
            dw = [
                int.from_bytes(self._operand_bytes(o[k], regs, mem, 8), "big") for k in ("VALUE", "MINIMUM", "MAXIMUM")
            ]
            res.events.append(("DEFINE DCOUNTER", name, *dw, not (bad or exists)))
            if bad or exists:  # IBM: INVREQ, RESP2 404 for a name outside the rules, 202 for a counter already defined
                setresp(RESP["INVREQ"])
                mem[EIB + EIB_FIELDS["EIBRESP2"][0] :][:4] = (404 if bad else 202).to_bytes(4, "big")
            else:
                setresp(0)
        elif cmd == "START":
            res.events.append(
                (
                    "START",
                    self._operand_bytes(o["TRANSID"], regs, mem, 4),
                    self._operand_bytes(o["FROM"], regs, mem, int(o["LENGTH"])),
                )
            )
        elif cmd == "SEND":
            n = int.from_bytes(self._operand_bytes(o["LENGTH"], regs, mem), "big")
            res.events.append(("SEND", self._operand_bytes(o["FROM"], regs, mem, n)))
        else:
            raise Unsupported(f"EXEC CICS {cmd}")
        return ""


def run(source: str, commarea: bytes, **facts) -> Result:
    return Machine(source).run(commarea, facts=facts)
