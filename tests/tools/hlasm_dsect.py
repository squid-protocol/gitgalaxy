# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#4510: HLASM DSECT layout reader for the equivalence harness (HLASM Language Reference SC26-4940).

Parses `DSECT` storage definitions (`DS` / `DC`, `EQU *`, `COPY`) into the same elementary field layout list that
`equivalence_common.layout_fields` returns for COBOL copybooks:

    [{"name": ..., "offset": ..., "bytes": ..., "pic": ..., "usage": ..., "sign_separate": ..., "hlasm_type": ...}]

Boundary alignment and implicit lengths follow SC26-4940 ("DS / DC instructions"):
* `H`, `Y`, `S`: halfword (2-byte aligned, 2 bytes);
* `F`, `A`, `V`, `E`: fullword (4-byte aligned, 4 bytes);
* `D`, `FD`, `AD`: doubleword (8-byte aligned, 8 bytes); `L`: 8-byte aligned, 16 bytes;
* `C`, `X`, `B`, `P`, `Z`: byte-aligned (1 byte default, or nominal length);
* an explicit length modifier (`Ln`) suppresses boundary alignment (SC26-4940);
* duplication factor `0` (`0F`, `0H`, `0D`, `0CLn`) aligns (when no `Ln`) and advances the location counter by 0;
  `0CLn` / `0XLn` marks a group span over the fields that follow.

Faithful or refused, never guessed: `ORG` overlays, symbolic length/duplication expressions (`CL(N)`), bit lengths
(`L.n`), and unknown data types raise `LayoutError` by name so shifted offsets are never returned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gitgalaxy.core.source_text import read_source

HLASM_SUFFIXES = frozenset({".asm", ".hlasm", ".mac", ".s"})

_SECTION_OPS = frozenset({"DSECT", "CSECT", "RSECT", "START", "COM", "DFHEIENT", "END"})
_IGNORED_OPS = frozenset(
    {"AMODE", "RMODE", "PRINT", "EJECT", "SPACE", "TITLE", "LTORG", "DROP", "USING", "PUSH", "POP", "ENTRY", "EXTRN"}
)

# SC26-4940 Table "Summary of constants": type -> (implicit_align, implicit_length)
_TYPE_INFO: dict[str, tuple[int, int]] = {
    "C": (1, 1),
    "X": (1, 1),
    "B": (1, 1),
    "P": (1, 1),
    "Z": (1, 1),
    "H": (2, 2),
    "Y": (2, 2),
    "S": (2, 2),
    "F": (4, 4),
    "A": (4, 4),
    "V": (4, 4),
    "E": (4, 4),
    "D": (8, 8),
    "FD": (8, 8),
    "AD": (8, 8),
    "L": (8, 16),
}

_COPY_EXTS = ("", ".mac", ".MAC", ".cpy", ".CPY", ".asm", ".ASM", ".hlasm", ".HLASM", ".inc", ".INC")
_DSECT_HEADER = re.compile(r"^[A-Za-z@#$][A-Za-z0-9@#$_]*\s+DSECT\b", re.MULTILINE | re.IGNORECASE)
_OPERAND = re.compile(
    r"^(?P<dup>\d*)(?P<typ>FD|AD|[CXBPHZFAYVEDLS])"
    r"(?:L(?P<len>\d+))?"
    r"(?:'(?P<quoted>(?:[^']|'')*)'|\((?P<paren>[^()]*)\))?$",
    re.IGNORECASE,
)


@dataclass
class _Stmt:
    line: int
    label: str
    op: str
    operands: str


def is_hlasm_file(path: Path) -> bool:
    """True when `path` is an HLASM source/macro by extension or declares a `DSECT`."""
    if path.suffix.lower() in HLASM_SUFFIXES:
        return True
    if not path.is_file():
        return False
    return bool(_DSECT_HEADER.search(read_source(path).text))


def _is_comment(line: str) -> bool:
    return line.startswith("*") or line.startswith(".*")


def _continues(line: str) -> bool:
    body = line.rstrip("\r")
    if len(body) > 71 and body[71] != " ":
        return True
    return len(body.rstrip()) == 73 and body[71] == " "


def _split_operand_field(text: str) -> str:
    """Operand field up to the first blank outside quotes and parentheses (remarks follow it)."""
    quoted, depth = False, 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            if quoted and i + 1 < len(text) and text[i + 1] == "'":
                i += 2
                continue
            quoted = not quoted
        elif not quoted:
            if ch == "(":
                depth += 1
            elif ch == ")" and depth > 0:
                depth -= 1
            elif ch in " \t" and depth == 0:
                return text[:i]
        i += 1
    return text


def _split_top_commas(text: str) -> list[str]:
    """Split comma-separated DS/DC sub-operands outside single quotes and parentheses."""
    parts: list[str] = []
    buf: list[str] = []
    quoted, depth = False, 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            buf.append(ch)
            if quoted and i + 1 < len(text) and text[i + 1] == "'":
                buf.append(text[i + 1])
                i += 2
                continue
            quoted = not quoted
        elif not quoted:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")" and depth > 0:
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _parse_statements(text: str) -> list[_Stmt]:
    """Fixed-format HLASM cards -> comment-free statements with column-72 continuations joined."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[_Stmt] = []
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or _is_comment(raw):
            i += 1
            continue
        start, body = i + 1, raw[:71]
        while _continues(lines[i]) and i + 1 < len(lines):
            i += 1
            body = body.rstrip() + lines[i][15:71].rstrip()
        i += 1
        label = "" if body[:1] in (" ", "\t") else body.split()[0]
        rest = body[len(label) :].lstrip()
        if not rest:
            continue
        op, _, tail = rest.partition(" ")
        op = op.upper()
        operands = _split_operand_field(tail.lstrip())
        out.append(_Stmt(start, label.upper(), op, operands))
    return out


def _find_copy_member(name: str, dirs: list[Path]) -> Path | None:
    target = name.strip().strip("'\"")
    low = target.lower()
    for d in dirs:
        if not d.is_dir():
            continue
        for ext in _COPY_EXTS:
            cand = d / f"{target}{ext}"
            if cand.is_file():
                return cand
        for p in sorted(d.iterdir()):
            if p.is_file() and (p.name.lower() == low or p.stem.lower() == low):
                return p
    return None


def _expand_statements(path: Path, dirs: list[Path], unresolved: list[tuple[int, str]], depth: int = 0) -> list[_Stmt]:
    """Parse `path` and expand `COPY member` directives in place."""
    from equivalence_common import LayoutError

    if depth > 16:
        raise LayoutError(f"{path.name}: COPY recursion exceeds 16 levels")
    out: list[_Stmt] = []
    for st in _parse_statements(read_source(path).text):
        if st.op == "COPY":
            member = st.operands.strip().upper()
            found = _find_copy_member(member, dirs) if member else None
            if found is None:
                unresolved.append((len(out), member or "<empty>"))
            else:
                out.extend(_expand_statements(found, dirs, unresolved, depth + 1))
        else:
            out.append(st)
    return out


def _nominal_length(typ: str, quoted: str | None, paren: str | None) -> tuple[int, int]:
    """Return `(element_bytes, nominal_count)` for a DS/DC nominal value when no explicit `Ln` is given."""
    if quoted is None and paren is None:
        return _TYPE_INFO[typ][1], 1
    if paren is not None:
        items = [x for x in paren.split(",") if x.strip()]
        return _TYPE_INFO[typ][1], max(len(items), 1)
    assert quoted is not None
    if typ == "C":
        unescaped = quoted.replace("''", "'").replace("&&", "&")
        return max(len(unescaped), 1), 1
    if typ == "X":
        items = [re.sub(r"\s+", "", x) for x in quoted.split(",")]
        lens = [(len(x) + 1) // 2 for x in items if x]
        return (max(lens) if lens else 1), max(len(items), 1)
    if typ == "B":
        items = [re.sub(r"\s+", "", x) for x in quoted.split(",")]
        lens = [(len(x) + 7) // 8 for x in items if x]
        return (max(lens) if lens else 1), max(len(items), 1)
    if typ == "P":
        items = [x.strip() for x in quoted.split(",")]
        digits = [len(re.sub(r"[^0-9]", "", x)) for x in items if x]
        lens = [(d + 2) // 2 for d in digits]
        return (max(lens) if lens else 1), max(len(items), 1)
    if typ == "Z":
        items = [x.strip() for x in quoted.split(",")]
        digits = [len(re.sub(r"[^0-9]", "", x)) for x in items if x]
        return (max(digits) if digits else 1), max(len(items), 1)
    items = [x for x in quoted.split(",") if x.strip()]
    return _TYPE_INFO[typ][1], max(len(items), 1)


def _field_type_spec(typ: str, nbytes: int) -> tuple[str | None, str]:
    """Map an HLASM storage type and byte width to `(pic, usage)` for `equivalence_common` / `equivalence_inputs`."""
    if typ in ("H", "F", "FD"):
        if nbytes == 2:
            return "S9(4)", "COMP-5"
        if nbytes == 4:
            return "S9(9)", "COMP-5"
        if nbytes == 8:
            return "S9(18)", "COMP-5"
        return f"X({nbytes})", "DISPLAY"
    if typ == "P":
        return f"S9({max(2 * nbytes - 1, 1)})", "COMP-3"
    if typ == "Z":
        return f"S9({max(nbytes, 1)})", "DISPLAY"
    if typ in ("A", "V", "AD") and nbytes in (4, 8):
        return None, "POINTER"
    return f"X({nbytes})", "DISPLAY"


def _parse_operand(raw: str, source: str, line: int) -> tuple[int, str, int, bool, int]:
    """Parse one DS/DC sub-operand -> `(dup, typ, elem_bytes, has_explicit_len, nominal_count)`."""
    from equivalence_common import LayoutError

    if re.search(r"L\.", raw, re.IGNORECASE):
        raise LayoutError(f"{source}:{line}: bit-length modifier in {raw!r} is not supported")
    if re.search(r"L\(", raw, re.IGNORECASE) or raw.startswith("("):
        raise LayoutError(f"{source}:{line}: symbolic length or duplication in {raw!r} is not supported")
    m = _OPERAND.match(raw)
    if not m:
        raise LayoutError(f"{source}:{line}: unsupported HLASM DS/DC operand {raw!r}")
    dup = int(m.group("dup")) if m.group("dup") else 1
    typ = m.group("typ").upper()
    has_len = m.group("len") is not None
    if has_len:
        elem_bytes = int(m.group("len"))
        if elem_bytes <= 0:
            raise LayoutError(f"{source}:{line}: non-positive length modifier in {raw!r}")
        _, nom_count = _nominal_length(typ, m.group("quoted"), m.group("paren"))
    else:
        elem_bytes, nom_count = _nominal_length(typ, m.group("quoted"), m.group("paren"))
    return dup, typ, elem_bytes, has_len, nom_count


def _layout_dsect_body(
    body: list[_Stmt], source: str, occurrences: bool
) -> tuple[list[dict[str, Any]], dict[str, tuple[int, int]], set[str]]:
    """Lay out the statements inside one DSECT.

    Returns `(fields, groups, start_aliases)` where:
    * `fields` is the list of elementary field dicts starting at offset 0;
    * `groups` maps a `0CLn`/`0XLn` group label -> `(offset, byte_length)`;
    * `start_aliases` holds labels defined by `LABEL EQU *` at offset 0.
    """
    from equivalence_common import LayoutError

    fields: list[dict[str, Any]] = []
    groups: dict[str, tuple[int, int]] = {}
    start_aliases: set[str] = set()
    off = 0

    for st in body:
        if st.op == "ORG":
            raise LayoutError(f"{source}:{st.line}: ORG overlay in DSECT is not supported")
        if st.op in _IGNORED_OPS:
            continue
        if st.op == "EQU":
            if st.label and st.operands.strip() == "*" and off == 0:
                start_aliases.add(st.label)
            continue
        if st.op not in ("DS", "DC"):
            continue
        if not st.operands:
            raise LayoutError(f"{source}:{st.line}: {st.op} with no operand")

        sub_ops = _split_top_commas(st.operands)
        for idx, raw in enumerate(sub_ops):
            dup, typ, elem_bytes, has_len, nom_count = _parse_operand(raw, source, st.line)
            align = 1 if has_len else _TYPE_INFO[typ][0]
            if align > 1 and off % align:
                pad = align - (off % align)
                fields.append(
                    {
                        "name": "FILLER",
                        "offset": off,
                        "bytes": pad,
                        "pic": f"X({pad})",
                        "usage": "DISPLAY",
                        "sign_separate": False,
                        "hlasm_type": "PAD",
                    }
                )
                off += pad

            name = st.label if (idx == 0 and st.label) else "FILLER"
            if dup == 0:
                if name != "FILLER" and has_len and typ in ("C", "X", "B"):
                    groups[name] = (off, elem_bytes)
                continue

            total_elems = dup * nom_count
            pic, usage = _field_type_spec(typ, elem_bytes)
            if total_elems == 1:
                fields.append(
                    {
                        "name": name,
                        "offset": off,
                        "bytes": elem_bytes,
                        "pic": pic,
                        "usage": usage,
                        "sign_separate": False,
                        "hlasm_type": typ,
                    }
                )
                off += elem_bytes
            elif not occurrences and typ in ("C", "X", "B"):
                span = total_elems * elem_bytes
                fields.append(
                    {
                        "name": name,
                        "offset": off,
                        "bytes": span,
                        "pic": f"X({span})",
                        "usage": "DISPLAY",
                        "sign_separate": False,
                        "hlasm_type": typ,
                    }
                )
                off += span
            else:
                for k in range(1, total_elems + 1):
                    entry: dict[str, Any] = {
                        "name": "FILLER" if name == "FILLER" else f"{name}({k})",
                        "offset": off,
                        "bytes": elem_bytes,
                        "pic": pic,
                        "usage": usage,
                        "sign_separate": False,
                        "hlasm_type": typ,
                    }
                    if name != "FILLER":
                        entry["base"] = name
                        entry["subscripts"] = [k]
                    fields.append(entry)
                    off += elem_bytes

    return fields, groups, start_aliases


def layout_fields(
    corpus: Path,
    copybook: str,
    record: str | None = None,
    copy_dirs: list[Path] | None = None,
    occurrences: bool = False,
) -> list[dict[str, Any]]:
    """Elementary fields of an HLASM DSECT (or `0CLn`/`0XLn` group / `EQU *` alias inside one)."""
    from equivalence_common import LayoutError

    path = corpus / copybook
    dirs = copy_dirs if copy_dirs is not None else [path.parent, corpus]
    unresolved: list[tuple[int, str]] = []
    stmts = _expand_statements(path, dirs, unresolved)

    # Split statements into named DSECT ranges: (name, start_idx, end_idx)
    dsects: list[tuple[str, int, int]] = []
    cur_name: str | None = None
    cur_start = 0
    for idx, st in enumerate(stmts):
        if st.op in _SECTION_OPS:
            if cur_name is not None:
                dsects.append((cur_name, cur_start, idx))
                cur_name = None
            if st.op == "DSECT" and st.label:
                cur_name = st.label
                cur_start = idx + 1
    if cur_name is not None:
        dsects.append((cur_name, cur_start, len(stmts)))

    if not dsects:
        raise LayoutError(f"{copybook}: no DSECT found")

    target = record.upper() if record else None

    def check_unresolved(lo: int, hi: int, name: str) -> None:
        missing = [m for at, m in unresolved if lo <= at <= hi]
        if missing:
            raise LayoutError(
                f"{copybook}: COPY {', '.join(missing)} inside DSECT {name} resolves nowhere in "
                f"{', '.join(str(d) for d in dirs)}, so every field after it would shift"
            )

    # First pass: direct DSECT name match (or first DSECT when record is None)
    if target is None:
        name, lo, hi = dsects[0]
        check_unresolved(lo, hi, name)
        fields, _, _ = _layout_dsect_body(stmts[lo:hi], copybook, occurrences)
        if not fields:
            raise LayoutError(f"{copybook}: DSECT {name} declares no storage fields")
        return fields

    for name, lo, hi in dsects:
        if name == target:
            check_unresolved(lo, hi, name)
            fields, _, _ = _layout_dsect_body(stmts[lo:hi], copybook, occurrences)
            if not fields:
                raise LayoutError(f"{copybook}: DSECT {name} declares no storage fields")
            return fields

    # Second pass: match an `EQU *` start alias (e.g. COREC in COCDATFT.mac) or a `0CLn`/`0XLn` group
    for name, lo, hi in dsects:
        check_unresolved(lo, hi, name)
        fields, groups, aliases = _layout_dsect_body(stmts[lo:hi], copybook, occurrences)
        if target in aliases:
            if not fields:
                raise LayoutError(f"{copybook}: DSECT {name} declares no storage fields")
            return fields
        if target in groups:
            g_off, g_len = groups[target]
            g_end = g_off + g_len
            sub = [
                {**f, "offset": f["offset"] - g_off}
                for f in fields
                if f["offset"] >= g_off and f["offset"] + f["bytes"] <= g_end
            ]
            covered = sum(f["bytes"] for f in sub)
            if not sub or covered != g_len:
                raise LayoutError(
                    f"{copybook}: group {target} (0CL{g_len}) in DSECT {name} is covered by {covered} bytes, not {g_len}"
                )
            return sub

    raise LayoutError(f"{copybook}: no DSECT or group {record}")


def dsect_limit(
    corpus: Path, copybook: str, record: str | None = None, copy_dirs: list[Path] | None = None
) -> tuple[str, str]:
    """#4493 (`harness_report.record_limit`): classify why a DSECT layout cannot be generated, or `('', '')`."""
    from equivalence_common import LayoutError

    try:
        layout_fields(corpus, copybook, record, copy_dirs)
    except LayoutError as e:
        msg = str(e)
        if "ORG overlay" in msg:
            return "org overlay", record or copybook
        if "resolves nowhere" in msg or "COPY recursion" in msg:
            return "unresolved copy", ""
        if "no DSECT" in msg or "declares no storage" in msg:
            return "no layout", ""
        return "hlasm layout", msg
    return "", ""
