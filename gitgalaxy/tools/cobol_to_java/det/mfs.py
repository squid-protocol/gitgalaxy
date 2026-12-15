"""#4893 (register I8): IBM IMS MFS (Message Format Service) MID/MOD parser and LLZZ screen-buffer mapper.

Parses IBM MFS source macros (FMT / DFLD / FMTEND and MSG TYPE=INPUT|OUTPUT / SEG / MFLD / MSGEND) and maps between
screen field dictionaries ({dfld_name: text}) and IMS LLZZ message segments (used in tm.in / tm.out for DetDli and
ggdli.c). Follows IBM IMS 15.4 *Application Programming* ("Message Format Service").
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field


@dataclass
class Dfld:
    name: str
    row: int = 0
    col: int = 0
    lth: int = 0
    literal: str | None = None


@dataclass
class Mfld:
    dfld: str | None = None
    literal: str | None = None
    lth: int = 0
    just: str = "L"  # 'L' or 'R'
    fill: int = 0x20  # space default
    attr: bool = False  # ATTR=YES reserves 2 attribute bytes before data


@dataclass
class MsgDef:
    name: str
    msg_type: str  # 'INPUT' (MID) or 'OUTPUT' (MOD)
    sor: str = ""
    nxt: str = ""
    fill: int = 0x20
    segments: list[list[Mfld]] = field(default_factory=list)


@dataclass
class MfsUnit:
    formats: dict[str, dict[str, Dfld]] = field(default_factory=dict)
    mids: dict[str, MsgDef] = field(default_factory=dict)
    mods: dict[str, MsgDef] = field(default_factory=dict)


def _unfold(source: str) -> list[tuple[str, str, str]]:
    """Unfold IBM assembler/MFS 80-column continuation lines into (label, op, operands) tuples."""
    logical: list[str] = []
    buf = ""
    for raw in source.splitlines():
        if not raw.strip() or raw.startswith("*"):
            continue
        cont = len(raw) >= 72 and raw[71] != " "
        chunk = raw[:71]
        if buf:
            buf += chunk[15:].lstrip() if len(chunk) > 15 else chunk.lstrip()
        else:
            buf = chunk
        if not cont:
            logical.append(buf)
            buf = ""
    if buf:
        logical.append(buf)
    out: list[tuple[str, str, str]] = []
    for line in logical:
        m = re.match(r"^([A-Za-z0-9@#$]{1,8})?[ \t]+([A-Za-z]+)(?:[ \t]+(\S.*)?)?$", line)
        if m:
            out.append(((m.group(1) or "").upper(), m.group(2).upper(), (m.group(3) or "").strip()))
    return out


def _split_top(text: str) -> list[str]:
    """Split comma-separated macro operands at parenthesis/quote depth 0."""
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_q = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            in_q = not in_q
            cur.append(ch)
        elif not in_q and ch == "(":
            depth += 1
            cur.append(ch)
        elif not in_q and ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif not in_q and depth == 0 and ch == ",":
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    if cur:
        parts.append("".join(cur).strip())
    return [p for p in parts if p]


def _parse_fill(val: str, default: int = 0x20) -> int:
    v = val.strip().upper()
    if v in ("NULL", "PT"):
        return 0x00
    if v == "NONE":
        return default
    m = re.fullmatch(r"C'(.)'", val.strip(), re.I)
    if m:
        return ord(m.group(1))
    m = re.fullmatch(r"X'([0-9A-F]{2})'", v)
    if m:
        return int(m.group(1), 16)
    return default


def _kv(operands: str) -> tuple[list[str], dict[str, str]]:
    pos: list[str] = []
    kw: dict[str, str] = {}
    for tok in _split_top(operands):
        if "=" in tok and not tok.startswith(("'", "(")):
            k, v = tok.split("=", 1)
            kw[k.strip().upper()] = v.strip()
        else:
            pos.append(tok)
    return pos, kw


def parse(source: str) -> MfsUnit:
    """Parse an IBM MFS source deck containing FMT/DFLD and MSG/SEG/MFLD definitions."""
    unit = MfsUnit()
    cur_fmt: dict[str, Dfld] | None = None
    cur_msg: MsgDef | None = None
    cur_seg: list[Mfld] | None = None

    for label, op, operands in _unfold(source):
        if op == "FMT":
            cur_fmt = {}
            if label:
                unit.formats[label] = cur_fmt
        elif op == "FMTEND":
            cur_fmt = None
        elif op == "DFLD" and cur_fmt is not None:
            pos, kw = _kv(operands)
            dfld_lit = (
                pos[0][1:-1].replace("''", "'") if pos and pos[0].startswith("'") and pos[0].endswith("'") else None
            )
            row, col = 0, 0
            if "POS" in kw:
                pm = re.findall(r"\d+", kw["POS"])
                if len(pm) >= 2:
                    row, col = int(pm[0]), int(pm[1])
            lth = (
                int(kw["LTH"])
                if "LTH" in kw and kw["LTH"].isdigit()
                else (len(dfld_lit) if dfld_lit is not None else 0)
            )
            if label:
                cur_fmt[label] = Dfld(name=label, row=row, col=col, lth=lth, literal=dfld_lit)
        elif op == "MSG":
            _, kw = _kv(operands)
            mtype = kw.get("TYPE", "INPUT").upper()
            sor = re.sub(r"[()]", "", kw.get("SOR", "")).split(",")[0].strip().upper()
            nxt = kw.get("NXT", "").strip().upper()
            fill = _parse_fill(kw.get("FILL", ""), 0x20)
            cur_msg = MsgDef(name=label, msg_type=mtype, sor=sor, nxt=nxt, fill=fill)
            cur_seg = None
            if mtype == "INPUT":
                unit.mids[label] = cur_msg
            else:
                unit.mods[label] = cur_msg
        elif op == "SEG" and cur_msg is not None:
            cur_seg = []
            cur_msg.segments.append(cur_seg)
        elif op == "MFLD" and cur_msg is not None:
            if cur_seg is None:
                cur_seg = []
                cur_msg.segments.append(cur_seg)
            pos, kw = _kv(operands)
            dfld: str | None = None
            mfld_lit: str | None = None
            if pos:
                first = pos[0]
                if first.startswith("'") and first.endswith("'"):
                    mfld_lit = first[1:-1].replace("''", "'")
                elif first.startswith("(") and first.endswith(")"):
                    inner = _split_top(first[1:-1])
                    if inner:
                        dfld = inner[0].upper()
                    if len(inner) >= 2 and inner[1].startswith("'") and inner[1].endswith("'"):
                        mfld_lit = inner[1][1:-1].replace("''", "'")
                else:
                    dfld = first.upper()
            lth = int(kw["LTH"]) if "LTH" in kw and kw["LTH"].isdigit() else 0
            if lth == 0 and dfld and cur_msg.sor in unit.formats and dfld in unit.formats[cur_msg.sor]:
                lth = unit.formats[cur_msg.sor][dfld].lth
            if lth == 0 and mfld_lit is not None:
                lth = len(mfld_lit)
            just = kw.get("JUST", "L").upper()[:1]
            fill = _parse_fill(kw.get("FILL", ""), cur_msg.fill)
            attr = kw.get("ATTR", "NO").upper() == "YES"
            cur_seg.append(Mfld(dfld=dfld, literal=mfld_lit, lth=lth, just=just, fill=fill, attr=attr))
        elif op == "MSGEND":
            cur_msg = None
            cur_seg = None
    return unit


def format_input(unit: MfsUnit, mid_name: str, fields: dict[str, str], *, encoding: str = "latin-1") -> list[bytes]:
    """Build IMS LLZZ message segments for a MID from a screen-field dict ({dfld: text})."""
    mid = unit.mids[mid_name.upper()]
    norm = {k.upper(): v for k, v in fields.items()}
    segments: list[bytes] = []
    for seg in mid.segments:
        body = bytearray()
        for mf in seg:
            raw_text = norm.get(mf.dfld, mf.literal or "") if mf.dfld else (mf.literal or "")
            raw = raw_text.encode(encoding)
            if mf.lth > 0:
                if len(raw) > mf.lth:
                    raw = raw[: mf.lth]
                pad = bytes([mf.fill]) * (mf.lth - len(raw))
                raw = (pad + raw) if mf.just == "R" else (raw + pad)
            body.extend(raw)
        segments.append(struct.pack(">HH", 4 + len(body), 0) + bytes(body))
    return segments


def parse_output(unit: MfsUnit, mod_name: str, segments: list[bytes], *, encoding: str = "latin-1") -> dict[str, str]:
    """Decode IMS LLZZ output segments for a MOD into a screen-field dict ({dfld: text})."""
    mod = unit.mods[mod_name.upper()]
    result: dict[str, str] = {}
    for seg_def, seg_bytes in zip(mod.segments, segments, strict=False):
        if len(seg_bytes) < 4:
            continue
        ll = struct.unpack(">H", seg_bytes[:2])[0]
        payload = seg_bytes[4 : min(ll, len(seg_bytes))]
        off = 0
        for mf in seg_def:
            if mf.attr:
                off += 2  # skip 2-byte dynamic 3270 attribute prefix
            chunk = payload[off : off + mf.lth]
            off += mf.lth
            if mf.dfld:
                result[mf.dfld] = chunk.decode(encoding).rstrip("\x00 ")
    return result
