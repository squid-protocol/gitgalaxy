"""Idiomatic Java post-translation passes for deterministic COBOL ports.

Four semantics-preserving passes that make generated Java read and classify like native Java:
1. Prune calls to empty SECTION/EXIT paragraphs; each keeps its method (#8488) (implemented in ``det/program.py`` + ``det/gen.py``).
2. ``promote_single_paragraph_locals``: promote lifted instance fields used exclusively in one
   paragraph (written unconditionally before first read) to Java local variables.
3. ``apply_exit_route``: rewrite ``cobolrt`` arithmetic/string calls to plain Java operators when
   ``RuleTelemetry`` (#4716) proves 0 quirk hits across the governing rules.
4. ``parameterize_leaf_methods`` & ``build_record_dtos``: pass read-only lifted fields as explicit
   parameters to leaf helper methods, and emit Java 17 ``record`` DTOs for ``01`` storage groups.
5. ``plain_literal_equality`` (#10912): an alphanumeric item compared for (in)equality with a literal is
   the item's text ``equals`` the literal padded to the item's width; with a ``Cobol.hex`` constant
   (#11689), ``java.util.Arrays.equals`` of the bytes, the shorter side space-padded.
6. ``plain_figurative_equality`` (#10912): the same for SPACES, ZEROS and LOW-VALUES, the character repeated to the
   item's width.
7. ``plain_byte_copy`` (#10912, #11689): a MOVE the runtime does as a byte copy (from a byte or edited item or an
   unsigned integer number into a byte item; from any DISPLAY number into a group), of equal width or into a
   left-aligned receiver, is ``putRaw`` of the sender's bytes (a shorter sender's space-padded by the ``spacePadded``
   helper the pass adds). A reference modification whose length is only known at run time is cut or padded by that
   helper as a sender, and by ``putPadded`` as a receiver. So is a MOVE between DISPLAY numbers of one shape held in
   two storages.
8. ``plain_literal_move`` (#10912, #11689): a MOVE of a printable ASCII literal into an alphanumeric, alphabetic or
   group item is ``putRaw`` of the padded/truncated literal's bytes; of digits or a non-negative number into a DISPLAY
   number, ``putRaw`` of its zero-filled digits with a positive sign (separate or overpunched).
9. ``plain_figurative_fill`` (#10912, #11689): a MOVE of SPACES, ZEROS, LOW-VALUES or QUOTES into such an item is
   ``putRaw`` of that byte, repeated to its width; HIGH-VALUES too (X'FF') in a program with no PROGRAM COLLATING
   SEQUENCE. A DISPLAY number takes it too (ZEROS with the positive sign, separate or overpunched). A packed or
   binary item takes a fill as well: ZEROS writes the number zero (all-zero binary; packed digits with the sign
   nibble, the ``packedZero`` helper), another figurative fills its bytes.
10. ``plain_text_move`` (#10912, #11689): a MOVE of a Java ``String`` into an alphanumeric, alphabetic or group item or
    inline view is ``putRaw`` of ``Cobol.fixedBytes`` (the text encoded, cut and space-padded to the item's width); into
    a runtime-length reference modification, ``putPadded`` of its bytes.
    ``plain_number_move`` is the numeric side: a DTO's numeric property loads through ``moveNumber``, and an integer
    constant into a binary item is ``Cobol.putBinary``.
    The other way, ``plain_text_take`` (#11689): a MOVE of an item's bytes into a lifted ``PIC X`` ``String`` is
    ``Cobol.text`` of the sender, cut or padded by ``Cobol.fit`` where the widths differ.
11. ``plain_ordering`` (#11689): an ordering of an item against a literal, SPACES, LOW-VALUES, ZEROS or another PIC X
    item of its width, or a ``Cobol.hex`` constant of any width, is ``java.util.Arrays.compareUnsigned`` of the bytes;
    a collating sequence keeps the runtime.
12. ``plain_lifted_compare`` (#11689): a comparison with a lifted ``PIC X`` ``String`` item, both sides of one width:
    ``equals`` for (in)equality, ``compareUnsigned`` of the bytes for an ordering. (In)equality of two ``UPPER-CASE`` /
    ``LOWER-CASE`` / ``TRIM`` results is ``equals`` too, where both have one width or both are trimmed; one width against
    a trimmed text is ``equals`` of ``String.format`` padding the trimmed one to that width. A side of a fixed width is
    compared with a ``Cobol.hex`` constant as text, the shorter one space-padded (an ordering: a lifted item only).
13. ``build_status_enums`` (#10907, proto ``enums``): a ``<Service>Statuses`` companion with an ``enum`` per item that two or
    more plain-literal 88s name the states of.
"""

from __future__ import annotations

import decimal
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import layout as L


@dataclass
class _MethodSpan:
    name: str
    header_idx: int  # 0-based line index of method declaration
    end_idx: int  # 0-based inclusive line index of closing '}'
    is_private_void_zero_arg: bool


def _is_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_" or ch == "$"


def _strip_comments_and_strings(line: str) -> str:
    """Replace string/char literals and // line comments with spaces for safe identifier scanning."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == "/" and i + 1 < n and line[i + 1] == "/":
            break
        if c in ('"', "'"):
            quote = c
            out.append(" ")
            i += 1
            while i < n:
                if line[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if line[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _contains_ident(code: str, ident: str) -> bool:
    """Return True if `ident` appears as a standalone Java identifier (not after `.`) in `code`."""
    start = 0
    n = len(code)
    m = len(ident)
    while True:
        idx = code.find(ident, start)
        if idx < 0:
            return False
        before = code[idx - 1] if idx > 0 else " "
        after = code[idx + m] if idx + m < n else " "
        if not _is_ident_char(before) and before != "." and not _is_ident_char(after):
            return True
        start = idx + m


def _is_assignment_to(stripped_code: str, ident: str) -> bool:
    """True if `stripped_code` writes to `ident` (=, +=, -=, *=, /=, ++, --)."""
    if not _contains_ident(stripped_code, ident):
        return False
    start = 0
    n = len(stripped_code)
    m = len(ident)
    while True:
        idx = stripped_code.find(ident, start)
        if idx < 0:
            return False
        before = stripped_code[idx - 1] if idx > 0 else " "
        after_idx = idx + m
        after = stripped_code[after_idx] if after_idx < n else " "
        if not _is_ident_char(before) and before != "." and not _is_ident_char(after):
            rest = stripped_code[after_idx:].lstrip()
            if rest.startswith(("++", "--", "+=", "-=", "*=", "/=", "%=")):
                return True
            if rest.startswith("=") and not rest.startswith("=="):
                return True
            prev = stripped_code[:idx].rstrip()
            if prev.endswith(("++", "--")):
                return True
        start = after_idx


def _scan_methods(lines: list[str]) -> list[_MethodSpan]:
    """Linear-time scan of top-level class methods in a generated Java service."""
    spans: list[_MethodSpan] = []
    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i]
        if ln.startswith(("    public ", "    private ", "    protected ")) and ln.endswith("{") and "(" in ln:
            open_p = ln.find("(")
            close_p = ln.rfind(")")
            if close_p > open_p:
                prefix = ln[:open_p].strip()
                parts = prefix.split()
                name = parts[-1] if parts else ""
                is_pv0 = ln.startswith("    private void ") and ln[open_p + 1 : close_p].strip() == ""
                depth = ln.count("{") - ln.count("}")
                j = i
                while depth > 0 and j + 1 < n:
                    j += 1
                    depth += lines[j].count("{") - lines[j].count("}")
                spans.append(_MethodSpan(name=name, header_idx=i, end_idx=j, is_private_void_zero_arg=is_pv0))
                i = j + 1
                continue
        i += 1
    return spans


def _lifted_field_decls(lines: list[str]) -> dict[str, tuple[str, int]]:
    """Map lifted field name -> (java_type, line_index) for `private (String|long|BigDecimal) <name>;`."""
    decls: dict[str, tuple[str, int]] = {}
    for idx, ln in enumerate(lines):
        for jtype in ("String", "long", "BigDecimal"):
            prefix = f"    private {jtype} "
            if ln.startswith(prefix):
                rest = ln[len(prefix) :]
                semi = rest.find(";")
                if semi > 0:
                    name = rest[:semi].strip()
                    if name and all(_is_ident_char(c) for c in name):
                        decls[name] = (jtype, idx)
                break
    return decls


def promote_single_paragraph_locals(java: str) -> tuple[str, list[str]]:
    """Promote lifted instance fields used exclusively in one private paragraph (def-before-use) to local vars."""
    lines = java.splitlines()
    decls = _lifted_field_decls(lines)
    if not decls:
        return java, []
    methods = _scan_methods(lines)
    # Build per-method stripped code lines for fast identifier search
    method_codes: list[list[str]] = [
        [_strip_comments_and_strings(lines[k]) for k in range(m.header_idx + 1, m.end_idx)] for m in methods
    ]

    remove_lines: set[int] = set()
    replace_lines: dict[int, str] = {}
    promoted: list[str] = []

    init_method = next((m for m in methods if m.name == "initialState"), None)
    # Every line of the class, comment- and string-stripped: a field read by a member `_scan_methods` does not span
    # (a one-line 88-level helper `private boolean isX() { return f.equals("Y"); }`, #10812) must stay a field.
    all_codes = [_strip_comments_and_strings(ln) for ln in lines]
    reserved_methods = {
        "initialState",
        "runProgram",
        "handleCall",
        "runBatch",
        "runTask",
        "handleTransaction",
        "handleLink",
    }

    for fname, (jtype, decl_idx) in decls.items():
        users: list[int] = []
        for mi, m in enumerate(methods):
            if m.name == "initialState":
                continue
            if any(_contains_ident(c, fname) for c in method_codes[mi]):
                users.append(mi)
        if len(users) != 1:
            continue
        mi = users[0]
        m = methods[mi]
        init_span = range(init_method.header_idx, init_method.end_idx + 1) if init_method is not None else range(0)
        if any(
            _contains_ident(code, fname)
            for idx, code in enumerate(all_codes)
            if idx != decl_idx and not (m.header_idx < idx < m.end_idx) and idx not in init_span
        ):
            continue
        if m.name in reserved_methods or m.name.startswith(("pack_", "unpack_")) or not m.is_private_void_zero_arg:
            continue
        # Check first reference inside `m` is an unconditional top-level assignment `        fname = rhs;`
        first_ref_offset: int | None = None
        for off, code in enumerate(method_codes[mi]):
            if _contains_ident(code, fname):
                first_ref_offset = off
                break
        if first_ref_offset is None:
            continue
        raw_line = lines[m.header_idx + 1 + first_ref_offset]
        stripped_code = method_codes[mi][first_ref_offset]
        assign_prefix = f"        {fname} = "
        if not raw_line.startswith(assign_prefix):
            continue
        # Ensure rhs does not read `fname` itself
        rhs_code = stripped_code[stripped_code.find("=") + 1 :]
        if _contains_ident(rhs_code, fname):
            continue
        # Promote!
        remove_lines.add(decl_idx)
        if init_method is not None:
            for k in range(init_method.header_idx + 1, init_method.end_idx):
                if lines[k].startswith(f"        {fname} = "):
                    remove_lines.add(k)
        replace_lines[m.header_idx + 1 + first_ref_offset] = (
            f"        {jtype} {fname} = {raw_line[len(assign_prefix) :]}"
        )
        promoted.append(fname)

    if not promoted:
        return java, []
    out_lines = [replace_lines.get(idx, ln) for idx, ln in enumerate(lines) if idx not in remove_lines]
    return "\n".join(out_lines) + ("\n" if java.endswith("\n") else ""), sorted(promoted)


_PORT_CALL = re.compile(r"\b\w*[pP]orts\.")


def _adapter_code(lines: list[str]) -> list[str]:
    """The comment- and string-stripped lines of the port adapters (det/ports.py's inner classes)."""
    code: list[str] = []
    inside = False
    for ln in lines:
        if ln.startswith("    private final class ") and "Adapter implements " in ln:
            inside = True
        elif ln == "    }":
            inside = False
        elif inside:
            code.append(_strip_comments_and_strings(ln))
    return code


def parameterize_leaf_methods(java: str, *, max_params: int = 4) -> tuple[str, list[dict[str, Any]]]:
    """Pass read-only lifted fields as explicit parameters to leaf `private void` methods."""
    lines = java.splitlines()
    decls = _lifted_field_decls(lines)
    if not decls:
        return java, []
    methods = _scan_methods(lines)
    pv0_names = {m.name for m in methods if m.is_private_void_zero_arg and m.name != "initialState"}
    method_codes: list[list[str]] = [
        [_strip_comments_and_strings(lines[k]) for k in range(m.header_idx + 1, m.end_idx)] for m in methods
    ]

    # Count call sites of each pv0 method across the class: every line, so a call inside a one-line member that
    # `_scan_methods` does not span is rewritten with the others (#10812's sibling)
    call_sites: dict[str, list[int]] = {name: [] for name in pv0_names}
    for ln_idx, ln in enumerate(lines):
        stripped = _strip_comments_and_strings(ln).strip()
        for target in pv0_names:
            if f"{target}();" in stripped:
                call_sites[target].append(ln_idx)

    ported = _adapter_code(lines)  # #10906: a port's adapter assigns fields its caller's body never does
    # ... also through the methods it calls: a FORMATTIME adapter ends in `unpack_wsDate()`, which is what assigns
    # `wsDate`. Without these lines a method reading the field was given its stale value as a parameter (GenApp
    # LGUCUS01 WRITE-ERROR-MESSAGE moved blanks to EM-DATE / EM-TIME).
    by_name: dict[str, list[str]] = {}
    for mi, m in enumerate(methods):
        by_name.setdefault(m.name, []).extend(method_codes[mi])
    seen: set[str] = set()
    frontier = list(ported)
    while frontier:
        called = {n for code in frontier for n in re.findall(r"\b(\w+)\(", code)} & by_name.keys() - seen
        seen |= called
        frontier = [c for n in sorted(called) for c in by_name[n]]
        ported = ported + frontier
    changes: list[dict[str, Any]] = []
    header_edits: dict[int, str] = {}
    call_edits: dict[int, list[tuple[str, str]]] = {}

    for mi, m in enumerate(methods):
        if m.name not in pv0_names or not call_sites[m.name]:
            continue
        # Leaf check: `m` must not call any other `private void` method of this class
        calls_other_pv0 = False
        for code in method_codes[mi]:
            for other in pv0_names:
                if f"{other}(" in code:
                    calls_other_pv0 = True
                    break
            if calls_other_pv0:
                break
        if calls_other_pv0:
            continue
        # Find lifted fields that are read in `m` and NEVER assigned in `m`
        calls_port = any(_PORT_CALL.search(c) for c in method_codes[mi])
        params: list[tuple[str, str]] = []
        for fname, (jtype, _) in decls.items():
            if not any(_contains_ident(c, fname) for c in method_codes[mi]):
                continue
            if any(_is_assignment_to(c, fname) for c in method_codes[mi]):
                continue
            if calls_port and any(_is_assignment_to(c, fname) for c in ported):
                continue
            params.append((jtype, fname))
            if len(params) >= max_params:
                break
        if not params:
            continue
        sig_params = ", ".join(f"{t} {n}" for t, n in params)
        arg_list = ", ".join(n for _, n in params)
        header_edits[m.header_idx] = lines[m.header_idx].replace(f"{m.name}()", f"{m.name}({sig_params})", 1)
        for ln_idx in call_sites[m.name]:
            call_edits.setdefault(ln_idx, []).append((f"{m.name}()", f"{m.name}({arg_list})"))
        changes.append({"method": m.name, "params": [n for _, n in params], "call_sites": len(call_sites[m.name])})

    if not changes:
        return java, []
    out_lines: list[str] = []
    for idx, ln in enumerate(lines):
        if idx in header_edits:
            ln = header_edits[idx]
        if idx in call_edits:
            for old, new in call_edits[idx]:
                ln = ln.replace(old, new)
        out_lines.append(ln)
    return "\n".join(out_lines) + ("\n" if java.endswith("\n") else ""), changes


def _split_top_level_args(s: str) -> list[str] | None:
    """Split a balanced argument list by top-level commas; returns None if unbalanced."""
    args: list[str] = []
    depth = 0
    in_str: str | None = None
    start = 0
    i = 0
    while i < len(s):
        c = s[i]
        if in_str is not None:
            if c == "\\" and i + 1 < len(s):
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in ('"', "'"):
            in_str = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth < 0:
                return None
        elif c == "," and depth == 0:
            args.append(s[start:i].strip())
            start = i + 1
        i += 1
    if depth != 0 or in_str is not None:
        return None
    tail = s[start:].strip()
    if tail:
        args.append(tail)
    return args


def _dc_literals(lines: list[str]) -> dict[str, str]:
    """Map `DC_*` field names to `new BigDecimal("...")` from `private final Cobol.Dc <name> = new Cobol.Dc("...");`."""
    out: dict[str, str] = {}
    prefix = "    private final Cobol.Dc "
    marker = " = new Cobol.Dc("
    for ln in lines:
        if not ln.startswith(prefix):
            continue
        m_idx = ln.find(marker)
        if m_idx < 0:
            continue
        name = ln[len(prefix) : m_idx].strip()
        lit_start = m_idx + len(marker)
        lit_end = ln.find(");", lit_start)
        if name and lit_end > lit_start:
            out[name] = f"new BigDecimal({ln[lit_start:lit_end]})"
    return out


def _past_closing_paren(line: str, start: int) -> int | None:
    """The index just past the ``)`` that closes a call whose arguments begin at ``start``; None if the line has none."""
    depth = 1
    in_str: str | None = None
    j = start
    while j < len(line) and depth > 0:
        c = line[j]
        if in_str is not None:
            if c == "\\" and j + 1 < len(line):
                j += 2
                continue
            if c == in_str:
                in_str = None
            j += 1
            continue
        if c in ('"', "'"):
            in_str = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        j += 1
    return j if depth == 0 else None


def _rewrite_binary_call(line: str, call_prefix: str, java_method: str, dc_lits: dict[str, str]) -> tuple[str, bool]:
    """Rewrite `Cobol.add(a, b)` -> `(a).add(b)` using linear-time balanced-paren scanning."""
    pos = 0
    changed = False
    while True:
        idx = line.find(call_prefix, pos)
        if idx < 0:
            return line, changed
        arg_start = idx + len(call_prefix)
        j = _past_closing_paren(line, arg_start)
        if j is None:
            return line, changed
        args = _split_top_level_args(line[arg_start : j - 1])
        if args is not None and len(args) == 2:
            a0 = dc_lits.get(args[0], args[0])
            a1 = dc_lits.get(args[1], args[1])
            if a0.startswith("DC_") or a1.startswith("DC_"):
                pos = j
                continue
            repl = f"({a0}).{java_method}({a1})"
            line = line[:idx] + repl + line[j:]
            pos = idx + len(repl)
            changed = True
        else:
            pos = j


def apply_exit_route(java: str, telemetry_counts: dict[str, int]) -> tuple[str, list[dict[str, Any]]]:
    """Rewrite proven-clean `cobolrt` calls to plain Java based on #4716 `RuleTelemetry` counts."""
    arith_gate = (
        "RT-NUM-TRUNC-BINARY",
        "RT-NUM-NONDIGIT-ARITHMETIC",
        "RT-CBL-ZERO-DIVISOR-NAN",
        "RT-CBL-DECIMAL-CONSTANT-SCALE",
    )
    arith_safe = all(int(telemetry_counts.get(r, 0)) == 0 for r in arith_gate)
    if not arith_safe:
        return java, []

    lines = java.splitlines()
    dc_lits = _dc_literals(lines)
    out_lines: list[str] = []
    rewrites: list[dict[str, Any]] = []
    ops = (("Cobol.add(", "add"), ("Cobol.subtract(", "subtract"), ("Cobol.multiply(", "multiply"))
    for lineno, raw in enumerate(lines, start=1):
        cur = raw
        if not cur.lstrip().startswith("//"):
            for prefix, jmethod in ops:
                while prefix in cur:
                    nxt, ok = _rewrite_binary_call(cur, prefix, jmethod, dc_lits)
                    if not ok:
                        break
                    cur = nxt
        if cur != raw:
            rewrites.append(
                {"line": lineno, "rule_gate": list(arith_gate), "before": raw.strip(), "after": cur.strip()}
            )
        out_lines.append(cur)
    return "\n".join(out_lines) + ("\n" if java.endswith("\n") else ""), rewrites


# A field declaration whose width is fixed: an elementary alphanumeric item (never a group, numeric or edited one).
_ALNUM_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.alphanumeric\([\w.]+(?:\(\))?, \d+, (\d+), (?:true|false)\);"
)
# Declarations whose byte width is fixed, for a comparison that reads only bytes: the items with a length argument, and
# a zoned number (its digits, plus one for a separate sign). A group helper of --groups returns one of them.
_SIZED_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.(?:group|alphanumeric|alphabetic|numericEdited|alphanumericEdited)"
    r"\([\w.]+(?:\(\))?, \d+, (\d+)(?:, .*)?\);"
)
# The items a MOVE treats as plain bytes: never a number, nor an edited item.
_BYTE_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.(?:group|alphanumeric|alphabetic)"
    r"\([\w.]+(?:\(\))?, \d+, (\d+)(?:, (true|false))?\)(?:\.decimalComma\(\))?;"
)
_INLINE_BYTE_VIEWS = (
    ("Field.group(", 3, False),
    ("Field.alphanumeric(", 4, True),
    ("Field.alphabetic(", 4, True),
)
_ZONED_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.zoned\([\w.]+(?:\(\))?, \d+, (\d+), (\d+), "
    r"(true|false), (true|false), (true|false)\);"
)
# A numeric literal the translator declares as a constant, negative ones aside: its integer and fraction digits.
_OWN_STORAGE = re.compile(r"^    private final Storage (\w+) = new Storage\(", re.MULTILINE)
# ``_ZONED_DECL`` with the storage name kept.
_ZONED_ITEM = re.compile(
    r"^    private final Field (\w+) = Field\.zoned\((\w+), \d+, (\d+), (\d+), (true|false), (true|false), "
    r"(true|false)\);"
)
_NUMBER_CONSTANT = re.compile(r'^    private static final BigDecimal (\w+) = new BigDecimal\("(\d+)(?:\.(\d+))?"\);')
_VALUE_OF = re.compile(r"BigDecimal\.valueOf\((0|[1-9]\d*)L?\)")
# The overpunched sign byte of a positive digit, the same characters in every record charset (Codec.POSITIVE).
_POSITIVE_OVERPUNCH = "{ABCDEFGHI"
_PACK_HELPER = re.compile(
    r"^    private Field (pack_\w+)\(\) \{\n(?:        (?!return ).*\n)*        return (\w+);", re.MULTILINE
)
# The same helper where it returns an inline view of its group's bytes rather than a declared item.
_PACK_VIEW_HELPER = re.compile(
    r"^    private Field (pack_\w+)\(\) \{\n(?:        (?!return ).*\n)*        return (Field\.[^;\n]+);", re.MULTILINE
)
_OPERAND_BASE = re.compile(r"pack_\w+\(\)|\w+")
# A declared item of any category.
_FIELD_DECL = re.compile(r"^    private final Field (\w+) = Field\.\w+\(", re.MULTILINE)
# An inline view of a group's storage (#10912): a fixed-width, not JUSTIFIED alphanumeric item at a constant offset.
_INLINE_VIEW = re.compile(r"Field\.alphanumeric\((\w+)\.storage\(\), \1\.offset\(\) \+ \d+, (\d+), false\)")
_CONSTANT_LENGTH = re.compile(r"Integer\.valueOf\((\d+)\)")
# The literal: printable ASCII with no quote or backslash, so it needs no Java escape and every single-byte record
# charset encodes it.
_PLAIN_LITERAL = re.compile(r'"([ !#-\[\]-~]*)"')
# A hexadecimal literal as ``gen.jstr`` writes it: one byte per printable character, ``\\"``, ``\\\\`` or octal escape.
_HEX_BYTE = r'\\[0-3][0-7]{2}|\\["\\]|[ !#-\[\]-~]'
_HEX_LITERAL = re.compile(rf'Cobol\.hex\("((?:{_HEX_BYTE})*)", CS\)')
_EQUALS_ZERO = re.compile(r" ([=!])= 0\b")
_ORDERS_ZERO = re.compile(r" ([<>]=?) 0\b")


def _rewrite_zero_tests(
    java: str,
    call: str,
    plain: Callable[[list[str]], str | None],
    zero_test: re.Pattern[str] = _EQUALS_ZERO,
    texts: bool = False,
) -> tuple[str, int]:
    """Replace each ``call(a, b, CS) == 0`` (or ``!= 0``) with ``plain([a, b, CS])``, negated for ``!=``, wherever
    ``plain`` returns a text. With ``zero_test=_ORDERS_ZERO`` the tests taken are the orderings instead, and each keeps
    its operator and ``0``. Comment lines and other argument counts (a collating sequence) are kept. ``texts`` also
    takes the two-argument ``call(a, b)``: ``compareText`` of two texts, which has no charset."""
    count = 0
    out: list[str] = []
    for line in java.splitlines():
        pos = 0 if not line.lstrip().startswith(("//", "*", "/*")) else len(line)
        while (idx := line.find(call, pos)) >= 0:
            start = idx + len(call)
            pos = start
            end = _past_closing_paren(line, start)
            if end is None:
                break
            args = _split_top_level_args(line[start : end - 1])
            test = zero_test.match(line, end)
            if args is None or test is None or not ((len(args) == 3 and args[2] == "CS") or (texts and len(args) == 2)):
                continue
            repl = plain(args)
            if repl is None:
                continue
            if zero_test is _ORDERS_ZERO:
                repl = f"{repl}{test[0]}"
            elif test[1] == "!":
                repl = f"!{repl}"
            line = line[:idx] + repl + line[test.end() :]
            pos = idx + len(repl)
            count += 1
        out.append(line)
    return "\n".join(out) + ("\n" if java.endswith("\n") else ""), count


def _byte_widths(java: str) -> dict[str, int]:
    """The byte width of each declared item, zoned numbers included, and of each ``pack_x()`` group helper, by the
    operand that names it."""
    widths: dict[str, int] = {}
    for line in java.splitlines():
        if m := _SIZED_DECL.match(line):
            widths[m[1]] = int(m[2])
        elif m := _ZONED_DECL.match(line):
            widths[m[1]] = int(m[2]) + (m[4] == "true" and m[6] == "true")
    for m in _PACK_HELPER.finditer(java):
        if m[2] in widths:
            widths[f"{m[1]}()"] = widths[m[2]]
    return widths


def _operand_width(operand: str, widths: dict[str, int]) -> int | None:
    """The bytes a comparand holds, or None where the text does not fix it. A subscript (``.at``) keeps the item's
    width; a reference modification (``.ref``) has its constant length, or runs from a constant start to the end."""
    if view := _INLINE_VIEW.match(operand):
        width, pos = int(view[2]), view.end()
    else:
        base = _OPERAND_BASE.match(operand)
        if base is None or base[0] not in widths:
            return None
        width, pos = widths[base[0]], base.end()
    while pos < len(operand):
        is_ref = operand.startswith(".ref(", pos)
        if not is_ref and not operand.startswith(".at(", pos):
            return None
        start = operand.index("(", pos) + 1
        end = _past_closing_paren(operand, start)
        args = None if end is None else _split_top_level_args(operand[start : end - 1])
        if end is None or args is None or len(args) != 2:
            return None
        if is_ref:
            if length := _CONSTANT_LENGTH.fullmatch(args[1]):
                width = int(length[1])
            elif args[1] == "null" and args[0].isdigit():
                width -= int(args[0]) - 1
            else:
                return None
        pos = end
    return width


def _fitted_literal(literal: str, width: int) -> str | None:
    """The literal at exactly ``width`` characters, as the runtime's space padding makes it compare with an operand of
    that width; None where it is longer by anything but spaces."""
    if literal[width:].strip(" "):
        return None
    return literal[:width].ljust(width)


def _hex_width(expr: str) -> int | None:
    """The bytes of ``expr`` where the whole of it is a ``Cobol.hex`` constant, else None."""
    m = _HEX_LITERAL.fullmatch(expr)
    return None if m is None else len(re.findall(_HEX_BYTE, m[1]))


def _space_padded_text(expr: str, short: int) -> str:
    """The ``String`` ``expr`` with ``short`` more spaces; ``expr`` itself where it is not short."""
    if short <= 0:
        return expr
    spaces = '" "' if short == 1 else f'" ".repeat({short})'
    return f"({expr} + {spaces})"


def _hex_sides(operand: str, width: int | None, constant: str) -> tuple[str, str] | None:
    """The two byte arrays the runtime compares for an operand of ``width`` bytes and a ``Cobol.hex`` constant: the
    shorter side padded with the record charset's spaces (#11689). None where ``constant`` is not one or the width is
    unknown. A longer constant pads the operand by the ``spacePadded`` helper, which the caller adds."""
    size = _hex_width(constant)
    if size is None or width is None or width < 1:
        return None
    left = f"spacePadded({operand}.raw(), {size})" if size > width else f"{operand}.raw()"
    return left, f"{_space_padded_text(constant, width - size)}.getBytes(CS)"


def plain_literal_equality(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.compare(operand, "lit", CS) == 0`` (or ``!= 0``) to ``Cobol.text(operand, CS).equals("lit   ")``.

    Against a nonnumeric literal the runtime reads the operand's bytes whatever the item is (a group, a zoned number, a
    subscript, a reference modification), pads the shorter side with spaces and compares. Where the operand's width is
    fixed and the literal no longer than it (or longer only by spaces), that is equality of its text with the literal at
    that width (a printable ASCII text decodes only from those bytes). A subscript outside the storage, which IBM leaves undefined, could stop at an
    early mismatch in the runtime and throws here. Exact from the code alone, so it needs no rule telemetry. Anything
    else (an unknown width, a longer non-space tail, a numeric literal, a collating sequence) is kept.

    A ``Cobol.hex`` constant (an LE condition token, say) is ``java.util.Arrays.equals`` of the bytes (#11689): not
    ``Cobol.text``, which under UTF-8 reads different invalid bytes as one U+FFFD. The shorter side is space-padded, so
    a longer constant's tail is compared, never dropped."""
    widths = _byte_widths(java)
    padded = False

    def plain(args: list[str]) -> str | None:
        nonlocal padded
        literal = _PLAIN_LITERAL.fullmatch(args[1])
        width = _operand_width(args[0], widths)
        if sides := _hex_sides(args[0], width, args[1]):
            padded = padded or sides[0].startswith("spacePadded(")
            return f"java.util.Arrays.equals({sides[0]}, {sides[1]})"
        if literal is None or width is None or width < 1 or (text := _fitted_literal(literal[1], width)) is None:
            return None
        return f'Cobol.text({args[0]}, CS).equals("{text}")'

    java, count = _rewrite_zero_tests(java, "Cobol.compare(", plain)
    return (_add_space_padded(java) if padded else java), count


# The figurative constants whose character the record charset decodes the same way in every code page the runtime
# takes: the space, the digit zero and X'00'. HIGH-VALUES (X'FF') and QUOTES are kept.
_FIGURATIVE_CHARS = {"SPACES": " ", "ZEROS": "0", "LOW_VALUES": "\\0"}


def plain_figurative_equality(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.compareFigurative(operand, Figurative.SPACES, CS) == 0`` (or ``!= 0``; also LOW_VALUES, and
    ZEROS on a PIC X item) to an equality of the operand's text.

    A figurative constant is its character repeated to the operand's length. A fixed-width alphanumeric item named
    directly gives ``Cobol.text(item, CS).equals(" ".repeat(width))``. For SPACES and LOW_VALUES the runtime compares
    the raw bytes whatever the operand is (a group, a subscript, a reference modification, a zoned number), so any
    other operand, evaluated once as before, gives ``Cobol.text(operand, CS).matches(" *")``. ZEROS on such an
    operand is kept (a numeric item compares as a number), as are HIGH-VALUES, QUOTES, an ordering and a collating
    sequence. A reference modification of negative length, which IBM leaves undefined, compared equal in the runtime
    and throws here. Exact from the code alone, so it needs no rule telemetry."""
    widths = {m[1]: int(m[2]) for m in map(_ALNUM_DECL.match, java.splitlines()) if m}

    def plain(args: list[str]) -> str | None:
        operand = args[0]
        char = _FIGURATIVE_CHARS.get(args[1].removeprefix("Figurative."))
        if char is None:
            return None
        if operand in widths:
            value = f'"{char}"' if widths[operand] == 1 else f'"{char}".repeat({widths[operand]})'
            return f"Cobol.text({operand}, CS).equals({value})"
        if char == "0":
            return None
        return f'Cobol.text({operand}, CS).matches("{char}*")'

    return _rewrite_zero_tests(java, "Cobol.compareFigurative(", plain)


def plain_ordering(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.compare(operand, "lit", CS) > 0`` (any of ``< > <= >=``) to
    ``java.util.Arrays.compareUnsigned(operand.raw(), "lit".getBytes(CS)) > 0``, likewise against SPACES, LOW_VALUES,
    ZEROS on a PIC X item, another PIC X item, or a ``Cobol.hex`` constant (the shorter side space-padded, as in
    ``plain_literal_equality``).

    A nonnumeric comparison is of unsigned bytes in the record charset's order, the shorter side space-padded, so with
    both sides at one width it is ``compareUnsigned`` in every code page (``String.compareTo`` would order EBCDIC data
    as Unicode). The operand's width has to be fixed; two items are both PIC X (a subscript or a constant reference
    modification included) of one width. Anything else (an unknown width, a numeric literal, HIGH-VALUES, QUOTES, a
    collating sequence) is kept. A subscript outside the storage behaves as in ``plain_literal_equality``."""
    widths = _byte_widths(java)
    texts = {m[1]: int(m[2]) for m in map(_ALNUM_DECL.match, java.splitlines()) if m}
    padded = False

    def compared(operand: str, other: str) -> str:
        return f"java.util.Arrays.compareUnsigned({operand}.raw(), {other})"

    def literal_or_item(args: list[str]) -> str | None:
        nonlocal padded
        if sides := _hex_sides(args[0], _operand_width(args[0], widths), args[1]):
            padded = padded or sides[0].startswith("spacePadded(")
            return f"java.util.Arrays.compareUnsigned({sides[0]}, {sides[1]})"
        if literal := _PLAIN_LITERAL.fullmatch(args[1]):
            width = _operand_width(args[0], widths)
            if width is None or width < 1 or (text := _fitted_literal(literal[1], width)) is None:
                return None
            return compared(args[0], f'"{text}".getBytes(CS)')
        width = _operand_width(args[0], texts)
        if width is None or width < 1 or width != _operand_width(args[1], texts):
            return None
        return compared(args[0], f"{args[1]}.raw()")

    def figurative(args: list[str]) -> str | None:
        operand, name = args[0], args[1].removeprefix("Figurative.")
        char = _FIGURATIVE_CHARS.get(name)
        width = _operand_width(operand, widths)
        if char is None or width is None or width < 1 or (char == "0" and operand not in texts):
            return None
        if name == "LOW_VALUES":
            return compared(operand, f"new byte[{width}]")
        value = f'"{char}"' if width == 1 else f'"{char}".repeat({width})'
        return compared(operand, f"{value}.getBytes(CS)")

    java, items = _rewrite_zero_tests(java, "Cobol.compare(", literal_or_item, _ORDERS_ZERO)
    java, figures = _rewrite_zero_tests(java, "Cobol.compareFigurative(", figurative, _ORDERS_ZERO)
    return (_add_space_padded(java) if padded else java), items + figures


_LIFTED_TEXT_DECL = re.compile(r"^    private String (\w+);  // [\w-]+ PIC ((?:X(?:\(\d+\))?)+)$", re.MULTILINE)
_PIC_X = re.compile(r"X(?:\((\d+)\))?")


def lifted_text_widths(java: str) -> dict[str, int]:
    """The characters of each lifted ``PIC X`` item, from its field's declaration comment. Read before the passes that
    turn a field into a local, which drops the comment. A name also declared as another type is left out."""
    strings = _string_names(java)
    return {
        m[1]: sum(int(n or 1) for n in _PIC_X.findall(m[2]))
        for m in _LIFTED_TEXT_DECL.finditer(java)
        if m[1] in strings
    }


_CASE_CALLS = ("Funcs.upperCase(", "Funcs.lowerCase(")  # the argument's length (#11689)
_TRIM_CALLS = ("Funcs.trim(",)  # never ends in a space


def _whole_call(expr: str, calls: tuple[str, ...]) -> str | None:
    """The arguments of ``expr`` where the whole of it is one of ``calls``, else None."""
    for call in calls:
        if expr.startswith(call) and _past_closing_paren(expr, len(call)) == len(expr):
            return expr[len(call) : -1]
    return None


def plain_lifted_compare(java: str, lifted: dict[str, int]) -> tuple[str, int]:
    """Rewrite a comparison with a lifted ``String`` item: ``Cobol.compareText(a, b, CS)`` (``b`` another item or a
    literal) and ``Cobol.compare(field, b, CS)`` (``field`` a ``PIC X`` item), each with ``== 0``, ``!= 0`` or an
    ordering. A lifted item always holds exactly its width (``Cobol.putText``) and a record charset has one byte per
    character, so with both sides at one width nothing is padded: (in)equality is ``equals`` and an ordering is
    ``compareUnsigned`` of the bytes. Unequal or unknown widths and a collating sequence are kept.

    (In)equality also takes a side that is a function's result (the translator then calls ``compareText(a, b)``): ``UPPER-CASE`` / ``LOWER-CASE`` keep their argument's
    length (of a lifted item, or ``Cobol.text`` of a ``PIC X`` item, a group or its ``pack_x()``), and two ``TRIM`` results (a case change around them or
    not) end in no space, so padding the shorter one never makes them equal. Against a fixed width, the trimmed result is
    padded to it by ``String.format``, which keeps a longer one whole: it ends in no space, so it is unequal both
    ways.

    A ``Cobol.hex`` constant of another width pads the shorter ``String`` with spaces (not ``spacePadded``, which would
    cut a longer operand), in (in)equality and in an ordering of a lifted item."""
    texts = {m[1]: int(m[2]) for m in map(_ALNUM_DECL.match, java.splitlines()) if m}

    sized = {name: width for name, (width, _) in _byte_info(java).items()}

    def item(name: str, other: str) -> str | None:
        if (width := lifted.get(name)) is None:
            return None
        if literal := _PLAIN_LITERAL.fullmatch(other):
            fitted = _fitted_literal(literal[1], width)
            return None if fitted is None else f'"{fitted}"'
        return other if lifted.get(other) == width else None

    def field(operand: str, name: str) -> bool:
        width = _operand_width(operand, texts)
        return width is not None and width == lifted.get(name)

    def length(expr: str) -> int | str | None:
        """The characters ``expr`` always has, ``"trimmed"`` for a text ending in no space, or None (unknown)."""
        if (inner := _whole_call(expr, _CASE_CALLS)) is not None:
            return length(inner)
        if _whole_call(expr, _TRIM_CALLS) is not None:
            return "trimmed"
        if (inner := _whole_call(expr, ("Cobol.text(",))) is not None:
            args = _split_top_level_args(inner)
            return _operand_width(args[0], sized) if args and args[1:] == ["CS"] else None
        return lifted.get(expr)

    def item_equality(args: list[str]) -> str | None:
        a, b = args[0], args[1]
        if (width := length(a)) is None:
            return None
        if (size := _hex_width(b)) is not None:
            if isinstance(width, str):
                return None
            return f"{_space_padded_text(a, size - width)}.equals({_space_padded_text(b, width - size)})"
        if literal := _PLAIN_LITERAL.fullmatch(b):
            if isinstance(width, str):
                return None if literal[1].endswith(" ") else f"{a}.equals({b})"
            fitted = _fitted_literal(literal[1], width)
            return None if fitted is None else f'{a}.equals("{fitted}")'
        other = length(b)
        if isinstance(width, int) and other == "trimmed":
            return f'{a}.equals(String.format("%-{width}s", {b}))'
        if width == "trimmed" and isinstance(other, int):
            return f'String.format("%-{other}s", {a}).equals({b})'  # the order of evaluation is kept
        return f"{a}.equals({b})" if other == width else None

    def item_ordering(args: list[str]) -> str | None:
        a, b = args[0], args[1]
        if (width := lifted.get(a)) is not None and (size := _hex_width(b)) is not None:
            left, right = _space_padded_text(a, size - width), _space_padded_text(b, width - size)
            return f"java.util.Arrays.compareUnsigned({left}.getBytes(CS), {right}.getBytes(CS))"
        other = item(args[0], args[1])
        if other is None:
            return None
        return f"java.util.Arrays.compareUnsigned({args[0]}.getBytes(CS), {other}.getBytes(CS))"

    def field_equality(args: list[str]) -> str | None:
        return f"Cobol.text({args[0]}, CS).equals({args[1]})" if field(*args[:2]) else None

    def field_ordering(args: list[str]) -> str | None:
        if not field(*args[:2]):
            return None
        return f"java.util.Arrays.compareUnsigned({args[0]}.raw(), {args[1]}.getBytes(CS))"

    count = 0
    for call, plain, zero_test in (
        ("Cobol.compareText(", item_equality, _EQUALS_ZERO),
        ("Cobol.compareText(", item_ordering, _ORDERS_ZERO),
        ("Cobol.compare(", field_equality, _EQUALS_ZERO),
        ("Cobol.compare(", field_ordering, _ORDERS_ZERO),
    ):
        java, n = _rewrite_zero_tests(java, call, plain, zero_test, texts=plain is item_equality)
        count += n
    return java, count


def _rewrite_statements(java: str, call: str, plain: Callable[[list[str]], str | None]) -> tuple[str, int]:
    """Replace each statement ``call(a, b, CS);`` with ``plain([a, b, CS]);`` wherever ``plain`` returns a text.
    Comment lines and other argument counts are kept."""
    count = 0
    out: list[str] = []
    for line in java.splitlines():
        pos = 0 if not line.lstrip().startswith(("//", "*", "/*")) else len(line)
        while (idx := line.find(call, pos)) >= 0:
            start = idx + len(call)
            pos = start
            end = _past_closing_paren(line, start)
            if end is None:
                break
            args = _split_top_level_args(line[start : end - 1])
            if args is None or len(args) != 3 or args[2] != "CS" or not line.startswith(";", end):
                continue
            repl = plain(args)
            if repl is None:
                continue
            line = line[:idx] + repl + line[end:]
            pos = idx + len(repl)
            count += 1
        out.append(line)
    return "\n".join(out) + ("\n" if java.endswith("\n") else ""), count


def _byte_info(java: str) -> dict[str, tuple[int, bool]]:
    """``(byte width, justified_right)`` for each declared alphanumeric, alphabetic or group item, and each ``pack_x()``
    helper that returns one."""
    info: dict[str, tuple[int, bool]] = {}
    for line in java.splitlines():
        if m := _BYTE_DECL.match(line):
            info[m[1]] = (int(m[2]), m[3] == "true")
    for m in _PACK_HELPER.finditer(java):
        if m[2] in info:
            info[f"{m[1]}()"] = info[m[2]]
    for m in _PACK_VIEW_HELPER.finditer(java):
        if (view := _inline_byte_view(m[2])) and view[2] == len(m[2]):
            info[f"{m[1]}()"] = view[:2]
    return info


def _inline_byte_view(operand: str) -> tuple[int, bool, int] | None:
    """Parse an inline ``Field.group/alphanumeric/alphabetic(...)`` view (with optional ``.decimalComma()``) at the
    start of ``operand``, returning ``(width, justified_right, end_pos)`` or None."""
    for prefix, arity, has_just in _INLINE_BYTE_VIEWS:
        if not operand.startswith(prefix):
            continue
        start = len(prefix)
        end = _past_closing_paren(operand, start)
        args = None if end is None else _split_top_level_args(operand[start : end - 1])
        if end is None or args is None or len(args) != arity or not args[2].isdigit():
            return None
        if has_just:
            if args[3] not in ("true", "false"):
                return None
            just = args[3] == "true"
        else:
            just = False
        if operand.startswith(".decimalComma()", end):
            end += len(".decimalComma()")
        return int(args[2]), just, end
    return None


def _byte_operand(operand: str, info: dict[str, tuple[int, bool]], runtime: bool = False) -> tuple[int, bool] | None:
    """``(width, justified_right)`` for a byte operand (declared item, ``pack_x()`` helper, or inline ``Field`` view),
    with optional ``.at(...)`` and ``.ref(...)`` suffixes. ``.ref(...)`` always produces a non-justified alphanumeric
    view. A ``.ref`` whose length is only known at run time gives None, or a negative width with ``runtime``."""
    if inline := _inline_byte_view(operand):
        width, just, pos = inline
    else:
        base = _OPERAND_BASE.match(operand)
        if base is None or base[0] not in info:
            return None
        width, just = info[base[0]]
        pos = base.end()
    while pos < len(operand):
        is_ref = operand.startswith(".ref(", pos)
        if not is_ref and not operand.startswith(".at(", pos):
            return None
        start = operand.index("(", pos) + 1
        end = _past_closing_paren(operand, start)
        args = None if end is None else _split_top_level_args(operand[start : end - 1])
        if end is None or args is None or len(args) != 2:
            return None
        if is_ref:
            just = False
            if length := _CONSTANT_LENGTH.fullmatch(args[1]):
                width = int(length[1])
            elif args[1] == "null" and args[0].isdigit():
                width -= int(args[0]) - 1
            elif runtime:
                width = -1
            else:
                return None
        pos = end
    return width, just


def _receiver_byte(receiver: str, sender: str, info: dict[str, tuple[int, bool]]) -> tuple[int, bool] | None:
    """The receiver's fixed width and JUSTIFIED flag, where ``receiver.putRaw(...)`` may stand for the MOVE.
    ``putRaw`` evaluates the receiver first and the runtime call the sender first, so a ``pack_x()`` helper (it writes
    bytes) is kept as a receiver, and as a sender unless the receiver is a bare name."""
    if "pack_" in receiver or ("pack_" in sender and not receiver.isidentifier()):
        return None
    spec = _byte_operand(receiver, info)
    return spec if spec is not None and spec[0] > 0 else None


def _runtime_receiver(receiver: str, sender: str, info: dict[str, tuple[int, bool]]) -> bool:
    """True where ``receiver`` is a reference modification whose length is only known at run time, and neither side is a
    ``pack_x()`` helper: the receiver is computed before the sender."""
    if "pack_" in receiver or "pack_" in sender:
        return False
    spec = _byte_operand(receiver, info, runtime=True)
    return spec is not None and spec[0] < 0


_SPACE_PADDED_HELPER = """
    /** A shorter MOVE sender or comparand's bytes, space-padded to the other side's width. */
    private static byte[] spacePadded(byte[] sender, int width) {
        byte[] out = " ".repeat(width).getBytes(CS);
        System.arraycopy(sender, 0, out, 0, Math.min(sender.length, width));
        return out;
    }
"""
_PUT_PADDED_HELPER = """
    /** A MOVE into a length known at run time: the sender's bytes, cut or space-padded to it. */
    private static void putPadded(Field to, byte[] sender) {
        to.putRaw(spacePadded(sender, to.length()));
    }
"""
_RIGHT_JUSTIFIED_HELPER = """
    /** A MOVE into a JUSTIFIED item: the sender's bytes against the right edge, space-padded or cut on the left. */
    private static byte[] rightJustified(byte[] sender, int width) {
        byte[] out = " ".repeat(width).getBytes(CS);
        int n = Math.min(sender.length, width);
        System.arraycopy(sender, sender.length - n, out, width - n, n);
        return out;
    }
"""
_HIGH_VALUES_HELPER = """
    /** HIGH-VALUES: X'FF' to the receiver's width, in every code page. */
    private static byte[] highValues(int width) {
        byte[] out = new byte[width];
        java.util.Arrays.fill(out, (byte) 0xFF);
        return out;
    }
"""
_PACKED_ZERO_HELPER = """
    /** A packed-decimal zero of `width` bytes: zero digits, then the sign nibble (C signed, F unsigned). */
    private static byte[] packedZero(int width, int sign) {
        byte[] out = new byte[width];
        out[width - 1] = (byte) sign;
        return out;
    }
"""
# A declared packed or binary item: its kind, then the factory's arguments after the storage and offset.
_PACKED_BINARY_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.(packed|binary)\([\w.]+(?:\(\))?, \d+, (\d+), \d+, (true|false)"
    r"(?:, (?:true|false))?\);"
)


def _add_helper(java: str, helper: str) -> str:
    """``java`` with ``helper`` as the last member of its class."""
    end = java.rfind("\n}")
    return java + helper if end < 0 else java[: end + 1] + helper + java[end + 1 :]


def _add_space_padded(java: str) -> str:
    return java if "static byte[] spacePadded(" in java else _add_helper(java, _SPACE_PADDED_HELPER)


def _add_put_padded(java: str) -> str:
    return java if "static void putPadded(" in java else _add_helper(java, _PUT_PADDED_HELPER)


def _ref_info(java: str) -> dict[str, tuple[int, bool]]:
    """``_byte_info`` plus every other declared item at width 0: only a constant-length ``.ref(...)`` of one, which is
    alphanumeric whatever its base is, gives a width."""
    return dict.fromkeys(_FIELD_DECL.findall(java), (0, False)) | _byte_info(java)


def _digit_items(java: str) -> dict[str, tuple[int, int]]:
    """``(digits, scale)`` of each declared unsigned DISPLAY number with no P scaling: its bytes are its digits."""
    items: dict[str, tuple[int, int]] = {}
    for m in map(_ZONED_DECL.match, java.splitlines()):
        if m and m[4] == "false" and m[6] == "false" and int(m[3]) <= int(m[2]):
            items[m[1]] = (int(m[2]), int(m[3]))
    return items


def _own_zoned_copy(java: str) -> set[tuple[str, str]]:
    """``(sender, receiver)`` pairs of declared DISPLAY numbers of one shape in two of the class's own storages
    (``private final Storage s = new Storage(...)``, so two objects): the runtime copies such bytes as they are."""
    own = set(_OWN_STORAGE.findall(java))
    items = {
        m[1]: (m[2], m.group(3, 4, 5, 6, 7)) for m in map(_ZONED_ITEM.match, java.splitlines()) if m and m[2] in own
    }
    return {(a, b) for a, (sa, x) in items.items() for b, (sb, y) in items.items() if sa != sb and x == y}


def plain_byte_copy(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.move(a, b, CS);`` to ``b.putRaw(a.raw());`` where the runtime copies ``a``'s bytes as they are
    into ``b``, both have a fixed width, and either the widths match or ``b`` is left-aligned. A shorter sender becomes
    ``spacePadded(a.raw(), width)``.

    A reference modification whose length is only known at run time is taken on either side: as ``a`` into a fixed
    ``b`` it is ``spacePadded`` (cut or padded); as ``b`` it takes ``putPadded(b, a.raw())``.

    A JUSTIFIED ``b`` takes a byte sender (not a number or an edited item) of another or run-time width as
    ``rightJustified(a.raw(), width)``: the runtime copies it against the right edge.

    ``b`` is alphanumeric, alphabetic or group (declared or inline, subscripted), or a constant-length reference
    modification of any item. ``a`` is one of those too, an edited item, or an unsigned integer DISPLAY number (its
    text is its digit bytes); into a group (not reference-modified), which takes any sender's bytes, also a signed or
    scaled DISPLAY number.

    Also two declared DISPLAY numbers of one shape (digits, scale, sign and its place) in two of the class's own
    storages: the runtime copies those bytes without reading them (RT-CBL-MOVE-SAME-ZONED-SHAPE).

    ``putRaw`` of the sender, padded or justified as the runtime does it, writes those bytes. ``raw()`` copies first,
    so overlapping operands behave as before. A subscript outside the storage, which IBM leaves undefined, may throw
    without the runtime's part copy (as may a negative reference-modification length). Exact from the code alone, so it needs no rule
    telemetry. Anything else (a literal, a signed or scaled number into an alphanumeric item, a packed or binary item,
    a number or edited item of another width into a JUSTIFIED receiver, a number into a runtime length, unknown widths)
    is kept."""
    info = _ref_info(java)
    lines = java.splitlines()
    groups = {m[1] for m in map(_SIZED_DECL.match, lines) if m and " = Field.group(" in m[0]}
    sized = {m[1]: int(m[2]) for m in map(_SIZED_DECL.match, lines) if m}
    digit_text = sized | {name: digits for name, (digits, scale) in _digit_items(java).items() if scale == 0}
    any_bytes = sized | _byte_widths(java)
    zoned, zoned_copies = _zoned_items(java), _own_zoned_copy(java)
    padded = put_padded = justified = False

    def plain(args: list[str]) -> str | None:
        nonlocal padded, put_padded, justified
        sender, receiver = args[0], args[1]
        s_base, r_base = _OPERAND_BASE.match(sender), _OPERAND_BASE.match(receiver)
        own_copy = s_base and r_base and (s_base[0], r_base[0]) in zoned_copies
        if own_copy and _zoned_receiver(sender, zoned) and _zoned_receiver(receiver, zoned):  # only ``.at(...)`` after
            return f"{receiver}.putRaw({sender}.raw())"
        r_spec = _receiver_byte(receiver, sender, info)
        s_spec = _byte_operand(sender, info, runtime=True)
        if r_spec is None:
            # Width 0 is an item that is not bytes (a number by name): kept.
            if s_spec is None or not s_spec[0] or not _runtime_receiver(receiver, sender, info):
                return None
            put_padded = True
            return f"putPadded({receiver}, {sender}.raw())"
        r_width, r_just = r_spec
        if s_spec and s_spec[0] < 0:
            if r_just:
                justified = True
                return f"{receiver}.putRaw(rightJustified({sender}.raw(), {r_width}))"
            padded = True
            return f"{receiver}.putRaw(spacePadded({sender}.raw(), {r_width}))"
        s_width = s_spec[0] if s_spec else 0
        if s_width <= 0 and ".ref(" not in sender and "pack_" not in sender:
            base = _OPERAND_BASE.match(receiver)
            to_group = ".ref(" not in receiver and (
                receiver.startswith("Field.group(") or (base is not None and base[0] in groups)
            )
            s_width = _operand_width(sender, any_bytes if to_group else digit_text) or 0
        if s_width <= 0:
            return None
        if r_just and s_width != r_width:
            if not (s_spec and s_spec[0] > 0):
                return None
            justified = True
            return f"{receiver}.putRaw(rightJustified({sender}.raw(), {r_width}))"
        if s_width < r_width:
            padded = True
            return f"{receiver}.putRaw(spacePadded({sender}.raw(), {r_width}))"
        return f"{receiver}.putRaw({sender}.raw())"

    java, count = _rewrite_statements(java, "Cobol.move(", plain)
    if padded or put_padded:
        java = _add_space_padded(java)
    if put_padded:
        java = _add_put_padded(java)
    if justified and "static byte[] rightJustified(" not in java:
        java = _add_helper(java, _RIGHT_JUSTIFIED_HELPER)
    return java, count


# A literal or a comment (passed over), or the start of a typed receiver's load.
_TEXT_TAKE = re.compile(r'"(?:[^"\\]|\\.)*"?|//.*|/\*(?:.*?\*/|.*)|(?P<call>Cobol\.moveText\()')


def plain_text_take(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.moveText(a, n, CS)``, a MOVE into a lifted ``PIC X(n)`` item, to ``Cobol.text(a, CS)`` where
    ``a`` is n bytes wide and ``Cobol.fit(Cobol.text(a, CS), n)`` where it is wider, narrower or a reference
    modification whose length is only known at run time.

    ``a`` is alphanumeric, alphabetic or group (declared, inline or ``pack_x()``, subscripted), a reference modification
    of any item, or an unsigned integer DISPLAY number. The runtime moves those bytes into a scratch alphanumeric item,
    cut or space-padded, and decodes it; a record charset has one byte per character. A signed, scaled, packed, binary
    or edited sender, a call that returns a ``Field`` and an unknown width are kept."""
    info = _ref_info(java)
    digits = {name: size for name, (size, scale) in _digit_items(java).items() if scale == 0}

    def plain(args: list[str]) -> str | None:
        sender, width = args[0], int(args[1])
        spec = _byte_operand(sender, info, runtime=True)
        size = spec[0] if spec else 0
        if not size:
            size = _operand_width(sender, digits) or 0
        if not size:
            return None
        text = f"Cobol.text({sender}, CS)"
        return text if size == width else f"Cobol.fit({text}, {width})"

    count = 0
    out: list[str] = []
    for line in java.splitlines():
        pos = 0 if not line.lstrip().startswith(("*", "/*")) else len(line)
        while m := _TEXT_TAKE.search(line, pos):
            pos = m.end()
            if not m["call"]:
                continue
            end = _past_closing_paren(line, pos)
            args = None if end is None else _split_top_level_args(line[pos : end - 1])
            if args is None or len(args) != 3 or not args[1].isdigit() or args[2] != "CS":
                continue
            if repl := plain(args):
                line = line[: m.start()] + repl + line[end:]
                pos = m.start() + len(repl)
                count += 1
        out.append(line)
    return "\n".join(out) + ("\n" if java.endswith("\n") else ""), count


def _zoned_digits(sender: str, constants: dict[str, tuple[str, str]], digits: int, scale: int) -> str | None:
    """The digits the runtime writes when it moves ``sender`` (an all-digit string literal, a numeric constant or a
    ``BigDecimal.valueOf`` of an integer) into a DISPLAY number of ``digits`` with ``scale`` decimals, or None where the move is left to the runtime."""
    size = digits - scale
    if literal := _PLAIN_LITERAL.fullmatch(sender):
        if not literal[1].isdigit():
            return None
        # Read as an integer: aligned on the decimal point, high-order digits cut.
        return (literal[1][-size:] if size else "").zfill(size) + "0" * scale
    if integer := _VALUE_OF.fullmatch(sender):
        whole, fraction = integer[1], ""
    elif sender in constants:
        whole, fraction = constants[sender]
    else:
        return None
    whole = whole.lstrip("0")
    if len(whole) > size:  # the runtime records that it cut high-order digits
        return None
    return whole.zfill(size) + fraction[:scale].ljust(scale, "0")


def _zoned_items(java: str) -> dict[str, tuple[int, int, bool, bool, bool]]:
    """``(digits, scale, signed, sign_leading, sign_separate)`` of each declared DISPLAY number."""
    return {
        m[1]: (int(m[2]), int(m[3]), m[4] == "true", m[5] == "true", m[6] == "true")
        for m in map(_ZONED_DECL.match, java.splitlines())
        if m
    }


def _positive_zoned(digits: str, signed: bool, leading: bool, separate: bool) -> str:
    """The bytes, as text, of a non-negative value's ``digits`` in a DISPLAY number: what the runtime writes."""
    if not signed:
        return digits
    if separate:
        return "+" + digits if leading else digits + "+"
    at = 0 if leading else len(digits) - 1
    return digits[:at] + _POSITIVE_OVERPUNCH[int(digits[at])] + digits[at + 1 :]


def _padded_literal_expr(lit: str, width: int, just_right: bool) -> str:
    """A Java String expression of exact length ``width`` for moving printable ASCII ``lit`` into a byte receiver."""
    if len(lit) >= width:
        return f'"{lit[-width:] if just_right else lit[:width]}"'
    pad = width - len(lit)
    if not lit:
        return '" "' if width == 1 else f'" ".repeat({width})'
    if pad <= 16:
        return f'"{lit.rjust(width) if just_right else lit.ljust(width)}"'
    if just_right:
        return f'(" ".repeat({pad}) + "{lit}")'
    return f'("{lit}" + " ".repeat({pad}))'


def plain_literal_move(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.move("lit", b, CS);`` to ``b.putRaw(...getBytes(CS));`` where ``"lit"`` is printable ASCII and
    ``b`` is an alphanumeric, alphabetic or group operand of fixed width (declared or inline, with optional ``.at``), or
    a constant-length ``.ref`` of any item. A DISPLAY number ``b`` (declared or inline, optional ``.at``) takes the same
    rewrite for an all-digit literal, or for a non-negative numeric constant or ``BigDecimal.valueOf`` integer that fits
    its integer digits. A signed one gets the positive sign the runtime writes.

    Into bytes the runtime writes the literal padded with spaces or truncated to ``b``'s width (right-aligned for
    JUSTIFIED RIGHT). Into a number it aligns on the decimal point, fills with zeros and cuts a constant's extra
    decimals. Every printable ASCII character encodes identically under every single-byte record charset and UTF-8.
    Exact from the code alone, so it needs no rule telemetry. P-scaled or edited receivers, a negative or too-large
    number (the runtime counts its sign and truncation rules), non-ASCII / escaped literals and unknown widths are
    kept."""
    info = _ref_info(java)
    numbers = _zoned_items(java)
    constants = {m[1]: (m[2], m[3] or "") for m in map(_NUMBER_CONSTANT.match, java.splitlines()) if m}

    def plain(args: list[str]) -> str | None:
        sender, receiver = args[0], args[1]
        literal = _PLAIN_LITERAL.fullmatch(sender)
        spec = _receiver_byte(receiver, "", info)
        if spec is not None:
            if literal is None:
                return None
            width, just_right = spec
            return f"{receiver}.putRaw({_padded_literal_expr(literal[1], width, just_right)}.getBytes(CS))"
        number = _zoned_receiver(receiver, numbers)
        if number is None or number[1] > number[0]:
            return None
        digits, scale, signed, leading, separate = number
        text = _zoned_digits(sender, constants, digits, scale)
        if text is None:
            return None
        return f'{receiver}.putRaw("{_positive_zoned(text, signed, leading, separate)}".getBytes(CS))'

    return _rewrite_statements(java, "Cobol.move(", plain)


def _zoned_receiver(
    receiver: str, declared: dict[str, tuple[int, int, bool, bool, bool]]
) -> tuple[int, int, bool, bool, bool] | None:
    """``(digits, scale, signed, sign_leading, sign_separate)`` of a DISPLAY number, declared or inline, with optional
    ``.at(...)``; None for anything else."""
    if receiver.startswith("Field.zoned("):
        start = len("Field.zoned(")
        end = _past_closing_paren(receiver, start)
        args = None if end is None else _split_top_level_args(receiver[start : end - 1])
        if end is None or args is None or len(args) != 7 or not args[2].isdigit() or not args[3].isdigit():
            return None
        if any(flag not in ("true", "false") for flag in args[4:]):
            return None
        signed, leading, separate = (flag == "true" for flag in args[4:])
        spec, pos = (int(args[2]), int(args[3]), signed, leading, separate), end
    else:
        base = _OPERAND_BASE.match(receiver)
        if base is None or base[0] not in declared:
            return None
        spec, pos = declared[base[0]], base.end()
    while pos < len(receiver):
        end = _past_closing_paren(receiver, pos + len(".at(")) if receiver.startswith(".at(", pos) else None
        if end is None:
            return None
        pos = end
    return spec


def _packed_binary_receiver(receiver: str, declared: dict[str, tuple[str, int, bool]]) -> tuple[str, int, bool] | None:
    """``(kind, digits, signed)`` of a packed or binary item, declared or inline, with optional ``.at(...)``; None for
    anything else."""
    if receiver.startswith(("Field.packed(", "Field.binary(")):
        start = len("Field.packed(")
        end = _past_closing_paren(receiver, start)
        args = None if end is None else _split_top_level_args(receiver[start : end - 1])
        kind = receiver[len("Field.") : start - 1]
        if end is None or args is None or len(args) != (5 if kind == "packed" else 6):
            return None
        if not args[2].isdigit() or args[4] not in ("true", "false"):
            return None
        spec, pos = (kind, int(args[2]), args[4] == "true"), end
    else:
        base = _OPERAND_BASE.match(receiver)
        if base is None or base[0] not in declared:
            return None
        spec, pos = declared[base[0]], base.end()
    while pos < len(receiver):
        end = _past_closing_paren(receiver, pos + len(".at(")) if receiver.startswith(".at(", pos) else None
        if end is None:
            return None
        pos = end
    return spec


_EDITED_DECL = re.compile(
    r"^    private final Field (\w+) = (Field\.numericEdited\([\w.]+(?:\(\))?, \d+, .*\));$", re.MULTILINE
)
# The PICTURE shapes whose zero is written here: a floating sign, or a fixed sign either side of Z's and 9's.
# Both anchored (an unanchored search would retry every start), and the digit part of the fixed one is required, so
# its two signs are never adjacent. ``_edited_zero`` has answered a PICTURE with no ``9`` before either is tried.
_EDITED_FLOATING = re.compile(r"^(\+{2,}|-{2,})(9+(?:\.9+)?)")
_EDITED_FIXED = re.compile(r"^([+-]?)((?:Z[Z,]*)?)(9[9,]*(?:\.9+)?|\.9+)([+-]?)")


# The PICTURE shapes ``String.format`` writes whole: a fixed plus before 9's, and a floating sign or Z's before one 9.


def _expanded_picture(picture: str) -> str:
    """``picture`` in capitals with each ``X(n)`` written out."""
    return re.sub(r"(.)\((\d+)\)", lambda m: m[1] * int(m[2]), picture.upper())


def _edited_format(picture: str, width: int, blank_when_zero: bool) -> tuple[str, int, int] | None:
    """``(format, min, max)``: ``String.format(format, v)`` is what a MOVE of a whole ``v`` in ``min``..``max`` writes
    into the numeric-edited ``picture``; None to keep the runtime."""
    pic = _expanded_picture(picture)
    if blank_when_zero or len(pic) != width or not 1 < width <= 18:
        return None
    rest = width - 1
    high = 10**rest - 1
    if pic == "+" + "9" * rest:
        return f"%+0{width}d", -high, high
    if width > 2 and pic in ("+" * rest + "9", "-" * rest + "9"):
        return f"%{'+' if pic[0] == '+' else ''}{width}d", -high, high
    if pic == "Z" * rest + "9":
        return f"%{width}d", 0, 10**width - 1  # a negative value loses its sign: the runtime
    return None


def _amount_pattern(picture: str, width: int, blank_when_zero: bool) -> str | None:
    """The DecimalFormat pattern that writes what a MOVE puts into the numeric-edited ``picture``: 9's and Z's, with
    insertion commas every three places, optionally a point and 9's, and a fixed leading plus or minus or a trailing
    minus. Z's after the point, with Z's in every other digit place, stay ``.ZZ`` in the pattern: ``putAmount`` reads
    them as 9's and blanks the whole item for zero. None to keep the runtime: other Z's after the point, a floating
    sign, BLANK WHEN ZERO, other symbols, or no point and no 9 (zero blanks the whole item)."""
    pic = _expanded_picture(picture)
    if blank_when_zero or len(pic) != width or not 2 < width <= 24:
        return None
    lead = pic[0] if pic[0] in "+-" and pic[1] != pic[0] else ""
    trail = "-" if not lead and pic[-1] == "-" else ""
    whole, point, cents = pic[len(lead) : len(pic) - len(trail)].partition(".")
    blank = bool(cents) and cents == "Z" * len(cents) and set(whole) <= {"Z", ","}
    if (point and (not cents or not (blank or cents == "9" * len(cents)))) or (not point and "9" not in whole):
        return None
    grouped = "," in whole
    if (
        not whole
        or whole[0] == ","
        or any((char == ",") != (grouped and place % 4 == 3) for place, char in enumerate(whole[::-1]))
    ):
        return None
    places = whole.replace(",", "")
    if places != "Z" * places.count("Z") + "9" * places.count("9"):
        return None
    fraction = point and "." + ("Z" if blank else "0") * len(cents)
    return lead + whole.replace("Z", "#").replace("9", "0") + fraction + trail


def _edited_zero(picture: str, blank_when_zero: bool) -> str | None:
    """What a MOVE of zero writes into a numeric-edited item of ``picture`` (only ``9 Z + - , .``), or None to keep the
    runtime. A PICTURE of Z's or a floating sign and no ``9`` is blanked whole (#12001)."""
    pic = _expanded_picture(picture)
    if not re.fullmatch(r"[9Z+\-,.]+", pic):
        return None
    if blank_when_zero or ("9" not in pic and re.search(r"Z|\+\+|--", pic)):
        return " " * len(pic)
    if "9" not in pic:
        return None
    if m := _EDITED_FLOATING.fullmatch(pic):
        symbol = "+" if m[1][0] == "+" else " "
        return " " * (len(m[1]) - 1) + symbol + m[2].replace("9", "0")
    m = _EDITED_FIXED.fullmatch(pic)
    if m is None or (m[1] and m[4]):
        return None
    before, after = ("+" if sign == "+" else " " * len(sign) for sign in (m[1], m[4]))
    return before + " " * len(m[2]) + m[3].replace("9", "0") + after


def _edited_receiver(receiver: str, declared: dict[str, str]) -> tuple[int, str, bool] | None:
    """``(width, picture, blank_when_zero)`` of a numeric-edited item, declared, inline or a ``pack_x()`` helper's, with
    optional ``.at(...)``; None for anything else, a DECIMAL-POINT IS COMMA item included."""
    if receiver.startswith("Field.numericEdited("):
        expr, pos = receiver, _past_closing_paren(receiver, len("Field.numericEdited("))
    else:
        base = _OPERAND_BASE.match(receiver)
        if base is None or base[0] not in declared:
            return None
        expr, pos = declared[base[0]], base.end()
    end = _past_closing_paren(expr, len("Field.numericEdited("))
    args = None if end is None else _split_top_level_args(expr[len("Field.numericEdited(") : end - 1])
    if pos is None or args is None or len(args) != 5 or (expr is not receiver and end != len(expr)):
        return None
    if not args[2].isdigit() or args[4] not in ("true", "false") or not re.fullmatch(r'"[^"\\]*"', args[3]):
        return None
    while pos < len(receiver):
        end = _past_closing_paren(receiver, pos + len(".at(")) if receiver.startswith(".at(", pos) else None
        if end is None:
            return None
        pos = end
    return int(args[2]), args[3][1:-1], args[4] == "true"


# A declared COMP-1 / COMP-2 item; the flag is true for the long (COMP-2) format.
_HFP_DECL = re.compile(r"^    private final Field (\w+) = Field\.hfp\([\w.]+(?:\(\))?, \d+, (true|false)\);")


def _hfp_items(java: str) -> dict[str, bool]:
    """Whether each declared floating-point item is long."""
    return {m[1]: m[2] == "true" for m in map(_HFP_DECL.match, java.splitlines()) if m}


def _hfp_receiver(operand: str, declared: dict[str, bool]) -> bool | None:
    """Whether a COMP-1 / COMP-2 item, declared or inline, with optional ``.at(...)``, is long; None for anything else."""
    if operand.startswith("Field.hfp("):
        start = len("Field.hfp(")
        end = _past_closing_paren(operand, start)
        args = None if end is None else _split_top_level_args(operand[start : end - 1])
        if end is None or args is None or len(args) != 3 or args[2] not in ("true", "false"):
            return None
        long, pos = args[2] == "true", end
    else:
        base = _OPERAND_BASE.match(operand)
        if base is None or base[0] not in declared:
            return None
        long, pos = declared[base[0]], base.end()
    while pos < len(operand):
        end = _past_closing_paren(operand, pos + len(".at(")) if operand.startswith(".at(", pos) else None
        if end is None:
            return None
        pos = end
    return long


# A declared packed or binary item's decimal places.
_PACKED_BINARY_SCALE = re.compile(
    r"^    private final Field (\w+) = Field\.(?:packed|binary)\([\w.]+(?:\(\))?, \d+, \d+, (\d+), "
)


def _fixed_scale(
    receiver: str,
    zoned: dict[str, tuple[int, int, bool, bool, bool]],
    numeric: dict[str, tuple[str, int, bool]],
    scales: dict[str, int],
) -> int | None:
    """The decimal places of a DISPLAY, packed or binary number; None for anything else."""
    if (display := _zoned_receiver(receiver, zoned)) is not None:
        return display[1]
    if _packed_binary_receiver(receiver, numeric) is None:
        return None
    if receiver.startswith(("Field.packed(", "Field.binary(")):
        start = len("Field.packed(")
        end = _past_closing_paren(receiver, start)
        args = None if end is None else _split_top_level_args(receiver[start : end - 1])
        return int(args[3]) if args is not None and args[3].isdigit() else None
    base = _OPERAND_BASE.match(receiver)
    return None if base is None else scales.get(base[0])


def _add_hfp_import(java: str) -> str:
    """``java`` importing the floating-point runtime, where a rewrite is its first use."""
    if "cobolrt.Hfp;" in java:
        return java
    return re.sub(r"(?m)^import ([\w.]+)\.cobolrt\.Cobol;\n", r"\g<0>import \1.cobolrt.Hfp;\n", java, count=1)


def _deedit_shape(sender: str, declared: dict[str, str]) -> str | None:
    """The Java regex of the text a numeric-edited ``sender`` of 9's (a point allowed, and either a fixed leading plus
    or leading Z's) holds when its bytes are the number it shows, or None for any other sender or PICTURE."""
    spec = _edited_receiver(sender, declared)
    if spec is None:
        return None
    pic = _expanded_picture(spec[1])
    m = re.fullmatch(r"\A(\+?|Z*)(9+)(?:\.(9+))?", pic)
    if m is None or len(pic) != spec[0]:
        return None
    point = f"\\\\.[0-9]{{{len(m[3])}}}" if m[3] else ""
    if m[1].startswith("Z"):
        return f" {{0,{len(m[1])}}}[0-9]+" + point
    return ("[+-]" if m[1] else "") + f"[0-9]{{{len(m[2])}}}" + point


def _edited_items(java: str) -> dict[str, str]:
    """The ``Field.numericEdited(...)`` expression behind each declared item and ``pack_x()`` helper."""
    items = {m[1]: m[2] for m in _EDITED_DECL.finditer(java)}
    for m in _PACK_HELPER.finditer(java):
        if m[2] in items:
            items[f"{m[1]}()"] = items[m[2]]
    for m in _PACK_VIEW_HELPER.finditer(java):
        if m[2].startswith("Field.numericEdited("):
            items[f"{m[1]}()"] = m[2]
    return items


def _edited_zero_put(receiver: str, declared: dict[str, str]) -> str | None:
    """The plain write of a MOVE of zero into a numeric-edited ``receiver``, or None."""
    spec = _edited_receiver(receiver, declared)
    image = None if spec is None else _edited_zero(spec[1], spec[2])
    if spec is None or image is None or len(image) != spec[0]:
        return None
    return f'{receiver}.putRaw("{image}".getBytes(CS))'


# `g == null ? BigDecimal.ZERO : new BigDecimal(g.toString())`: how a DTO's numeric property is loaded.
_NULL_ZERO_JOIN = " == null ? BigDecimal.ZERO : new BigDecimal("
_LIST_ZERO_JOIN = " ? BigDecimal.ZERO : new BigDecimal("
_MOVE_NUMBER_HELPER = """
    /** A numeric property into storage; an absent one is zero. */
    private static void moveNumber(Object value, Field to) {
        Cobol.move(value == null ? BigDecimal.ZERO : new BigDecimal(value.toString()), to, CS);
    }
"""
_MOVE_ENTRY_HELPER = """
    /** A table property's occurrence `i` into storage; an absent list or entry is zero. */
    private static void moveNumber(java.util.List<?> values, int i, Field to) {
        moveNumber(values == null || values.size() <= i ? null : values.get(i), to);
    }
"""
_MOVE_DIGITS_HELPER = """
    /** An unsigned DISPLAY integer into a binary item that holds its digits; other bytes take the MOVE's own rule. */
    private static void moveDigits(Field from, Field to) {
        String digits = new String(from.raw(), CS);
        if (digits.matches("[0-9]+")) Cobol.putBinary(to, Long.parseLong(digits));
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_NARROW_HELPER = """
    /** An unsigned DISPLAY integer of more digits than the binary receiver; past `max` the MOVE's rule applies. */
    private static void moveDigits(Field from, Field to, long max) {
        String digits = new String(from.raw(), CS);
        if (digits.matches("[0-9]+") && Long.parseLong(digits) <= max) Cobol.putBinary(to, Long.parseLong(digits));
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_BINARY_HELPER = """
    /** A binary or packed integer into a binary one; outside `min`..`max`, its PICTURE, the MOVE's rule applies. */
    private static void moveBinary(Field from, Field to, long min, long max) {
        long value = Cobol.num(from, CS).longValue();
        if (value >= min && value <= max) Cobol.putBinary(to, value);
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_DIGITS_TEXT_HELPER = """
    /** A binary integer into text: its PICTURE's digits, unsigned; past `max` the MOVE's rule applies. */
    private static void moveDigitsText(Field from, Field to, long max) {
        long value = Cobol.num(from, CS).longValue();
        if (value >= -max && value <= max) {
            String text = Long.toString(max + 1 + Math.abs(value)).substring(1) + " ".repeat(to.length());
            to.putRaw(text.substring(0, to.length()).getBytes(CS));
        } else Cobol.move(from, to, CS);
    }
"""
_MOVE_PACKED_HELPER = """
    /** A number into a packed item: its digits, the extra decimals cut, then the sign nibble. A value past the
     *  PICTURE takes the MOVE's rule. */
    private static void movePacked(BigDecimal value, Field to) {
        String digits = value.setScale(to.scale(), java.math.RoundingMode.DOWN).unscaledValue().abs().toString();
        if (digits.length() > to.digits()) {
            Cobol.move(value, to, CS);
            return;
        }
        String sign = !to.isSigned() ? "F" : value.signum() < 0 ? "D" : "C";
        String zeros = "0".repeat(2 * to.length() - 1 - digits.length());
        to.putRaw(java.util.HexFormat.of().parseHex(zeros + digits + sign));
    }
"""
_MOVE_DIGITS_PACKED_HELPER = """
    /** An unsigned DISPLAY number into a packed item; other bytes take the MOVE's own rule. */
    private static void moveDigitsPacked(Field from, Field to) {
        String digits = new String(from.raw(), CS);
        if (digits.matches("[0-9]+")) movePacked(new BigDecimal(digits).movePointLeft(from.scale()), to);
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_OVERPUNCHED_PACKED_HELPER = """
    /** A signed DISPLAY number with a trailing overpunched sign into a packed item. Other bytes, minus zero and a
     *  sign not overpunched take the MOVE's own rule, which also rewrites the sender's sign. */
    private static void moveOverpunchedPacked(Field from, Field to) {
        String text = new String(from.raw(), CS);
        if (!text.matches("[0-9]*[{A-R]")) {
            Cobol.move(from, to, CS);
            return;
        }
        char last = text.charAt(text.length() - 1);
        boolean negative = last >= 'J' && last <= 'R';
        int digit = last == '{' ? 0 : last - (negative ? 'J' : 'A') + 1;
        BigDecimal value = new BigDecimal(text.substring(0, text.length() - 1) + digit).movePointLeft(from.scale());
        movePacked(negative ? value.negate() : value, to);
    }
"""
_MOVE_PACKED_ITEM_HELPER = """
    /** A packed or binary number into a packed item. A zero takes the MOVE's own rule, which keeps a minus zero. */
    private static void movePacked(Field from, Field to) {
        BigDecimal value = Cobol.num(from, CS);
        if (value.signum() == 0) Cobol.move(from, to, CS);
        else movePacked(value, to);
    }
"""
_MOVE_BINARY_NUMBER_HELPER = """
    /** A number into a binary item: the extra decimals cut, then its bytes. One past the PICTURE, and a negative one
     *  into an unsigned item, take the MOVE's rule. */
    private static void moveBinary(BigDecimal value, Field to) {
        java.math.BigInteger number = value.setScale(to.scale(), java.math.RoundingMode.DOWN).unscaledValue();
        boolean fits = number.abs().toString().length() <= to.digits() && (to.isSigned() || number.signum() >= 0);
        if (fits) Cobol.putBinary(to, number.longValue());
        else Cobol.move(value, to, CS);
    }
"""
_MOVE_BINARY_ITEM_HELPER = """
    /** A packed or binary number into a binary item, as `moveBinary` of its value. */
    private static void moveBinary(Field from, Field to) {
        moveBinary(Cobol.num(from, CS), to);
    }
"""
_MOVE_DIGITS_BINARY_HELPER = """
    /** An unsigned DISPLAY number into a binary item; other bytes take the MOVE's own rule. */
    private static void moveDigitsBinary(Field from, Field to) {
        String digits = new String(from.raw(), CS);
        if (digits.matches("[0-9]+")) moveBinary(new BigDecimal(digits).movePointLeft(from.scale()), to);
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_WHOLE_VALUE_HELPER = """
    /** A whole number into an unsigned DISPLAY integer that holds 0..`max`; another value takes the MOVE's rule. */
    private static void moveWhole(long value, Field to, long max) {
        if (value >= 0 && value <= max) to.putRaw(Long.toString(max + 1 + value).substring(1).getBytes(CS));
        else Cobol.move(BigDecimal.valueOf(value), to, CS);
    }
"""
_MOVE_WHOLE_ITEM_HELPER = """
    /** A binary or packed integer into an unsigned DISPLAY integer that holds 0..`max`; else the MOVE's rule. */
    private static void moveWhole(Field from, Field to, long max) {
        long value = Cobol.num(from, CS).longValue();
        if (value >= 0 && value <= max) to.putRaw(Long.toString(max + 1 + value).substring(1).getBytes(CS));
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_SIGNED_HELPER = """
    /** A binary integer into a DISPLAY integer with a leading separate sign that holds -`max`..`max`. */
    private static void moveSigned(Field from, Field to, long max) {
        long value = Cobol.num(from, CS).longValue();
        if (value >= -max && value <= max) {
            String sign = value < 0 ? "-" : "+";
            to.putRaw((sign + Long.toString(max + 1 + Math.abs(value)).substring(1)).getBytes(CS));
        } else Cobol.move(from, to, CS);
    }
"""
_MOVE_SIGNED_VALUE_HELPER = """
    /** A whole number into a DISPLAY integer with a leading separate sign that holds -`max`..`max`. */
    private static void moveSigned(long value, Field to, long max) {
        if (value >= -max && value <= max) {
            String sign = value < 0 ? "-" : "+";
            to.putRaw((sign + Long.toString(max + 1 + Math.abs(value)).substring(1)).getBytes(CS));
        } else Cobol.move(BigDecimal.valueOf(value), to, CS);
    }
"""
_MOVE_BINARY_VALUE_HELPER = """
    /** A whole number into a binary item; a value outside `min`..`max`, its PICTURE, takes the MOVE's rule. */
    private static void moveBinary(long value, Field to, long min, long max) {
        if (value >= min && value <= max) Cobol.putBinary(to, value);
        else Cobol.move(BigDecimal.valueOf(value), to, CS);
    }
"""
_MOVE_EDITED_VALUE_HELPER = """
    /** A whole number into an edited item: `format` writes its PICTURE for `min`..`max`; else the MOVE's rule. */
    private static void moveEdited(long value, Field to, String format, long min, long max) {
        if (value >= min && value <= max) to.putRaw(String.format(java.util.Locale.ROOT, format, value).getBytes(CS));
        else Cobol.move(BigDecimal.valueOf(value), to, CS);
    }
"""
_MOVE_EDITED_ITEM_HELPER = """
    /** A binary integer into an edited item: `format` writes its PICTURE for `min`..`max`; else the MOVE's rule. */
    private static void moveEdited(Field from, Field to, String format, long min, long max) {
        long value = Cobol.num(from, CS).longValue();
        if (value >= min && value <= max) to.putRaw(String.format(java.util.Locale.ROOT, format, value).getBytes(CS));
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_AMOUNT_HELPER = """
    /** A number into an edited item; `picture` is its PICTURE as a DecimalFormat pattern (`+#,###.00`, `0.00-`). A
     *  number too wide for it takes the MOVE's rule. */
    private static void moveAmount(BigDecimal value, Field to, String picture) {
        if (!putAmount(value, to, picture)) Cobol.move(value, to, CS);
    }
"""
_MOVE_AMOUNT_ITEM_HELPER = """
    /** A packed or binary number into an edited item, as `moveAmount` of its value. */
    private static void moveAmount(Field from, Field to, String picture) {
        if (!putAmount(Cobol.num(from, CS), to, picture)) Cobol.move(from, to, CS);
    }
"""
_MOVE_ZONED_AMOUNT_HELPER = """
    /** A signed DISPLAY number, its sign over the last digit, into an edited item; other bytes take the MOVE's rule
     *  (non-digits, and a plain last digit, which the MOVE rewrites in the sender). */
    private static void moveZonedAmount(Field from, Field to, String picture) {
        boolean signed = new String(from.raw(), CS).matches("[0-9]*[{}A-R]");
        if (!signed || !putAmount(Cobol.num(from, CS), to, picture)) Cobol.move(from, to, CS);
    }
"""
_MOVE_UNSIGNED_AMOUNT_HELPER = """
    /** An unsigned DISPLAY number into an edited item; other bytes take the MOVE's own rule. */
    private static void moveUnsignedAmount(Field from, Field to, String picture) {
        boolean digits = new String(from.raw(), CS).matches("[0-9]+");
        if (!digits || !putAmount(Cobol.num(from, CS), to, picture)) Cobol.move(from, to, CS);
    }
"""
_PUT_AMOUNT_HELPER = """
    /** Writes `value` as `picture` edits it, the decimals past the picture's cut off; false when it does not fit. */
    private static boolean putAmount(BigDecimal value, Field to, String picture) {
        boolean leading = picture.charAt(0) == '+' || picture.charAt(0) == '-';
        boolean trailing = picture.endsWith("-");
        boolean blankZero = picture.contains(".Z"); // Z's after the point: zero is all spaces
        java.text.DecimalFormat format = new java.text.DecimalFormat(
                picture.substring(leading ? 1 : 0, picture.length() - (trailing ? 1 : 0)).replace('Z', '0'),
                java.text.DecimalFormatSymbols.getInstance(java.util.Locale.ROOT));
        BigDecimal cut = value.setScale(format.getMaximumFractionDigits(), java.math.RoundingMode.DOWN);
        if (blankZero && cut.signum() == 0) {
            to.putRaw(" ".repeat(to.length()).getBytes(CS));
            return true;
        }
        String digits = format.format(cut.abs());
        int width = to.length() - (leading || trailing ? 1 : 0);
        if (digits.length() > width) return false;
        String text = " ".repeat(width - digits.length()) + digits;
        String sign = cut.signum() < 0 ? "-" : picture.charAt(0) == '+' ? "+" : " ";
        if (leading) text = sign + text;
        if (trailing) text = text + sign;
        to.putRaw(text.getBytes(CS));
        return true;
    }
"""
_MOVE_NUMERAL_HELPER = """
    /** Text of digits only is that whole number to a numeric or edited item; other bytes take the MOVE's own rule. */
    private static void moveNumeral(Field from, Field to) {
        String text = new String(from.raw(), CS);
        if (text.matches("[0-9]+")) Cobol.move(new BigDecimal(text), to, CS);
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_NUMERAL_TEXT_HELPER = """
    /** As `moveNumeral` of an item, for text already read into a String. */
    private static void moveNumeral(String text, Field to) {
        if (text.matches("[0-9]+")) Cobol.move(new BigDecimal(text), to, CS);
        else Cobol.move(text, to, CS);
    }
"""
_MOVE_DEEDITED_HELPER = """
    /** A numeric-edited item as the number it shows; other bytes, and minus zero, take the MOVE's own de-editing. */
    private static void moveDeedited(Field from, Field to, String shape) {
        String text = new String(from.raw(), CS);
        if (text.matches(shape) && !text.matches("-[0.]+")) Cobol.move(new BigDecimal(text.trim()), to, CS);
        else Cobol.move(from, to, CS);
    }
"""
_COPY_DIGITS_HELPER = """
    /** Digits into an unsigned DISPLAY number of the same shape; other bytes take the MOVE's own rule. */
    private static void copyDigits(Field from, Field to) {
        byte[] bytes = from.raw();
        if (new String(bytes, CS).matches("[0-9]+")) to.putRaw(bytes);
        else Cobol.move(from, to, CS);
    }
"""
_MOVE_SIGNED_DIGITS_HELPER = """
    /** A signed DISPLAY number (trailing overpunch) into one of as many decimals; minus zero, a value the receiver
     * does not hold and other bytes take the MOVE's own rule. */
    private static void moveSignedDigits(Field from, Field to) {
        String text = new String(from.raw(), CS);
        if (text.matches("[0-9]*[{}A-R]") && !text.matches("0*}")) {
            int last = "{ABCDEFGHI}JKLMNOPQR".indexOf(text.charAt(text.length() - 1));
            String digits = text.substring(0, text.length() - 1) + last % 10;
            int over = digits.length() - to.digits();
            if (over <= 0 || digits.substring(0, over).matches("0+")) {
                digits = over > 0 ? digits.substring(over) : "0".repeat(-over) + digits;
                if (to.isSigned()) {
                    int end = digits.length() - 1;
                    String overpunch = last < 10 ? "{ABCDEFGHI" : "}JKLMNOPQR";
                    digits = digits.substring(0, end) + overpunch.charAt(last % 10);
                }
                to.putRaw(digits.getBytes(CS));
                return;
            }
        }
        Cobol.move(from, to, CS);
    }
"""
_MOVE_UNSIGNED_HELPER = """
    /** A number into an unsigned DISPLAY item, the extra decimals cut; a negative or larger one takes the MOVE's. */
    private static void moveUnsigned(BigDecimal value, Field to, int decimals, long max) {
        java.math.BigInteger cut = value.setScale(decimals, java.math.RoundingMode.DOWN).unscaledValue();
        if (value.signum() < 0 || cut.bitLength() > 62 || cut.longValue() > max) Cobol.move(value, to, CS);
        else to.putRaw(Long.toString(max + 1 + cut.longValue()).substring(1).getBytes(CS));
    }
"""
_MOVE_OVERPUNCHED_HELPER = """
    /** A number into a signed DISPLAY item (trailing overpunch), the extra decimals cut; a larger one takes the MOVE's. */
    private static void moveOverpunched(BigDecimal value, Field to, int decimals, long max) {
        java.math.BigInteger cut = value.setScale(decimals, java.math.RoundingMode.DOWN).unscaledValue().abs();
        if (cut.bitLength() > 62 || cut.longValue() > max) {
            Cobol.move(value, to, CS);
            return;
        }
        String digits = Long.toString(max + 1 + cut.longValue()).substring(1);
        int last = digits.length() - 1;
        String overpunch = value.signum() < 0 ? "}JKLMNOPQR" : "{ABCDEFGHI";
        to.putRaw((digits.substring(0, last) + overpunch.charAt(digits.charAt(last) - '0')).getBytes(CS));
    }
"""
# A move that wraps a Java whole number in a BigDecimal.
_VALUE_OF_NAME = re.compile(r"(?:java\.math\.)?BigDecimal\.valueOf\(([A-Za-z_]\w*(?:\.(?:lastSlot|lastLength)\(\))?)\)")
# A declared packed item with no decimal places: its digits and whether it is signed.
_INTEGER_PACKED_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.packed\([\w.]+(?:\(\))?, \d+, (\d+), 0, (true|false)\);"
)
_INTEGER_CONSTANT = re.compile(r'^    private static final BigDecimal (\w+) = new BigDecimal\("(-?\d+)"\);')
_INTEGER_VALUE_OF = re.compile(r"BigDecimal\.valueOf\((0|-?[1-9]\d*)L?\)")
# A declared binary item with no decimal places: its digits and whether it is signed.
_INTEGER_BINARY_DECL = re.compile(
    r"^    private final Field (\w+) = Field\.binary\([\w.]+(?:\(\))?, \d+, (\d+), 0, (true|false), (?:true|false)\);"
)


def _null_zero_load(sender: str) -> tuple[str, str | None] | None:
    """``(g, i)`` of a null-safe numeric load of ``g`` (``i`` is None) or of its occurrence ``g.get(i)``."""
    head, sep, tail = sender.partition(_NULL_ZERO_JOIN)
    if sep:
        return (head, None) if _is_getter_chain(head) and tail == f"{head}.toString())" else None
    head, sep, tail = sender.partition(_LIST_ZERO_JOIN)
    entry = _table_entry(head) if sep else None
    if entry is None or tail != f"{entry[0]}.get({entry[1]}).toString())":
        return None
    return entry


def _integer_binary_receiver(receiver: str, declared: dict[str, tuple[str, int, bool]]) -> tuple[int, bool] | None:
    """``(digits, signed)`` of a binary item with no decimal places, declared or inline, with optional ``.at(...)``."""
    if receiver.startswith("Field.binary("):
        end = _past_closing_paren(receiver, len("Field.binary("))
        args = None if end is None else _split_top_level_args(receiver[len("Field.binary(") : end - 1])
        if args is None or len(args) != 6 or args[3] != "0":
            return None
    spec = _packed_binary_receiver(receiver, declared)
    return None if spec is None or spec[0] != "binary" else (spec[1], spec[2])


def _integer_packed_item(operand: str, declared: dict[str, tuple[str, int, bool]]) -> int | None:
    """The digits of a packed item with no decimal places, declared or inline, with optional ``.at(...)``."""
    if operand.startswith("Field.packed("):
        end = _past_closing_paren(operand, len("Field.packed("))
        args = None if end is None else _split_top_level_args(operand[len("Field.packed(") : end - 1])
        if args is None or len(args) != 5 or args[3] != "0":
            return None
    spec = _packed_binary_receiver(operand, declared)
    return None if spec is None or spec[0] != "packed" else spec[1]


def _is_plain_text_item(operand: str, declared: set[str]) -> bool:
    """True for an elementary alphanumeric item that is not JUSTIFIED, declared or inline, with optional ``.at(...)``."""
    if operand.startswith("Field.alphanumeric("):
        pos = _past_closing_paren(operand, len("Field.alphanumeric("))
        args = None if pos is None else _split_top_level_args(operand[len("Field.alphanumeric(") : pos - 1])
        if pos is None or args is None or len(args) != 4 or args[3] != "false":
            return False
    else:
        base = _OPERAND_BASE.match(operand)
        if base is None or base[0] not in declared:
            return False
        pos = base.end()
    while pos < len(operand):
        if not operand.startswith(".at(", pos):
            return False
        end = _past_closing_paren(operand, pos + len(".at("))
        if end is None:
            return False
        pos = end
    return True


def _long_literal(value: int) -> str:
    return f"{value}" if -(2**31) <= value < 2**31 else f"{value}L"


def plain_number_move(java: str) -> tuple[str, int]:
    """Rewrite the numeric moves whose bytes the code alone fixes (#11689).

    A DTO's numeric property, ``Cobol.move(g == null ? BigDecimal.ZERO : new BigDecimal(g.toString()), b, CS);`` (or a
    table's occurrence ``g.get(i)``), becomes ``moveNumber(g, b);`` (``moveNumber(g, i, b)``): the emitted helper is the
    same test and the same ``Cobol.move``, so any receiver takes it.

    An integer constant into a binary item with no decimal places, declared or inline, becomes
    ``Cobol.putBinary(b, n)``: the runtime writes the value's low bytes when it fits the PICTURE's digits. A value past
    the digits (TRUNC decides) and a negative one into an unsigned item (the sign is dropped) are kept.

    A data item into such a binary item takes a helper that stores the value as it is when the receiver's PICTURE
    holds it and calls ``Cobol.move`` otherwise: ``moveDigits(a, b)`` for an unsigned DISPLAY integer (non-digits take
    the runtime's rule; ``moveDigits(a, b, max)`` when ``a`` has more digits than ``b``), ``moveBinary(a, b, min, max)`` for a binary integer (TRUNC decides
    past the PICTURE; an unsigned item drops the sign), a packed integer sender too. An unsigned doubleword sender
    is kept: it does not fit a long.

    A binary integer into an elementary alphanumeric item that is not JUSTIFIED is ``moveDigitsText(a, b, max)``: the
    PICTURE's digits without the sign, cut or space-padded to the width; a magnitude past the PICTURE calls
    ``Cobol.move``. Kept: group (a byte copy), alphabetic, JUSTIFIED, edited and ``.ref`` receivers.

    A whole number into a DISPLAY integer of up to 18 digits writes its digits when the PICTURE holds the value:
    ``moveWhole(a, b, max)`` into an unsigned one, and ``moveSigned(a, b, max)`` into a signed one with a leading
    separate sign. ``a`` is a lifted ``long`` / ``int`` item (the ``BigDecimal.valueOf`` goes) or a binary integer
    (unsigned receivers also take a packed one, and an unsigned binary one of 10 to 18 digits, whose wrapped value
    reads negative and falls back). A file's ``lastSlot()`` / ``lastLength()`` is taken as a lifted ``int`` is. A lifted item into a binary one is ``moveBinary(a, b, min, max)``.
    Other values call ``Cobol.move``. Kept: receivers with decimal places, scaling, an overpunched or trailing sign,
    and a packed sender into a signed item (its negative zero keeps the sign).

    A lifted item or a binary integer into a numeric-edited item of a fixed plus and 9's (``+99999``), a floating sign
    and one 9 (``----9``) or Z's and one 9 (``Z9``) is ``moveEdited(a, b, "%+06d", min, max)``; other values call
    ``Cobol.move``. Other PICTUREs, BLANK WHEN ZERO and a packed or DISPLAY sender are kept.

    Into an edited item of 9's and Z's with a fixed sign (``+9999999999.99``, ``+ZZZ,ZZZ,ZZZ.99``, ``-ZZZZ9.99``,
    ``ZZ9.99-``, ``ZZ,ZZ9``) a number is ``moveAmount(a, b, "+#,###.00")``: a lifted ``BigDecimal`` or ``long``, or a packed or binary item. A
    signed DISPLAY item with a trailing overpunched sign is ``moveZonedAmount(a, b, ...)``, an unsigned one
    ``moveUnsignedAmount``. A number the PICTURE does not hold calls ``Cobol.move``. Z's after the point are taken when
    every digit place is a Z (zero blanks the item). Kept: other Z's after the point, floating
    signs, BLANK WHEN ZERO, a separate or leading sign on a DISPLAY sender.

    Text into a DISPLAY, packed, binary or edited item is ``moveNumeral(a, b)``: ``a`` is alphanumeric, alphabetic or
    group (or a reference modification of any item), or a Java ``String``. Text of digits only is that whole number to
    the runtime, whatever the receiver's sign and scale; any other text calls ``Cobol.move``. The item may be a
    ``pack_x()`` helper that returns an inline view of a number.

    A lifted ``BigDecimal`` into a DISPLAY number of up to 18 digits writes its digits, the extra decimals cut:
    ``moveUnsigned(a, b, decimals, max)`` into an unsigned one, ``moveOverpunched(a, b, decimals, max)`` into a signed
    one with a trailing overpunched sign. A value the PICTURE does not hold, and a negative one into an unsigned item,
    calls ``Cobol.move``. An unsigned DISPLAY number into one of the same shape that is not a plain byte copy (the two
    may share storage) is ``copyDigits(a, b)``; non-digits call ``Cobol.move``. A signed DISPLAY number with a trailing
    overpunched sign into an unsigned one, or one signed the same way, of as many decimals is
    ``moveSignedDigits(a, b)``; minus zero, a plain last digit (the MOVE rewrites the sender), non-digits and a value
    the receiver does not hold call ``Cobol.move``. Kept: a separate or leading sign.

    A numeric-edited item of 9's (a point allowed, and either a fixed plus or leading Z's: ``+9999999999.99``,
    ``ZZZ9``) into a DISPLAY, packed, binary or edited number is ``moveDeedited(a, b, shape)``: text of that shape is
    the number it shows. Other bytes and minus zero call ``Cobol.move``. Kept: a minus, Z's with a sign or after the
    point, floating signs, CR / DB and insertion characters, ``.ref`` senders.

    A COMP-1 / COMP-2 item into a DISPLAY, packed or binary number is
    ``Cobol.store(b, Hfp.toFixed(Cobol.num(a, CS), scale, 9 or 18), false, CS)``: the MOVE rounds the value to the
    receiver's decimal places within 9 (short) or 18 (long) significant digits, then writes it. An integer constant into
    a COMP-1 / COMP-2 item is ``Cobol.store(b, c, false, CS)``. Kept: a floating-point item into an edited or
    floating-point one, and a data item into a floating-point one.

    A number into a packed item writes its digits and sign nibble: ``movePacked(a, b)`` for a lifted ``BigDecimal``,
    ``long``, ``int``, an integer constant, or a packed or binary item (a zero from an item calls ``Cobol.move``: a
    minus zero keeps its sign), ``moveDigitsPacked`` / ``moveOverpunchedPacked`` for an unsigned / trailing-overpunched
    DISPLAY item. A value the PICTURE does not hold, and other bytes, call ``Cobol.move``. Kept: leading-signed or
    separate-signed senders.

    A number into a binary item the integer rules above do not take (decimal places, a fraction, an unsigned
    doubleword) is ``moveBinary(a, b)`` for a lifted number, a constant, or a packed or binary item, and
    ``moveDigitsBinary(a, b)`` for an unsigned DISPLAY one. A value past the PICTURE (TRUNC decides), a negative one
    into an unsigned item and non-digits call ``Cobol.move``. Kept: signed DISPLAY senders.

    A constant zero into a numeric-edited item becomes ``b.putRaw(...)`` of what the PICTURE makes of zero."""
    edited = _edited_items(java)
    views, strings = _ref_info(java), _string_names(java)
    packs = {f"{name}()": view for name, view in _PACK_VIEW_HELPER.findall(java)}
    constants = {m[1]: int(m[2]) for m in map(_INTEGER_CONSTANT.match, java.splitlines()) if m}
    declared = {
        m[1]: ("binary", int(m[2]), m[3] == "true") for m in map(_INTEGER_BINARY_DECL.match, java.splitlines()) if m
    }
    numbers = _zoned_items(java)
    packed = {
        m[1]: ("packed", int(m[2]), m[3] == "true") for m in map(_INTEGER_PACKED_DECL.match, java.splitlines()) if m
    }
    # A lifted item stays one as a local or a parameter; a name also declared as another type is left out.
    types = _declared_types(java)
    lifted = {name for name, kinds in types.items() if kinds <= {"long", "int"}}
    texts = {
        m[1]
        for m in map(_BYTE_DECL.match, java.splitlines())
        if m and m[3] == "false" and f"private final Field {m[1]} = Field.alphanumeric(" in m[0]
    }
    amounts = {name for name, kinds in types.items() if kinds == {"BigDecimal"}}
    numeric = {  # the packed and binary items, any scale
        m[1]: (m[2], int(m[3]), m[4] == "true") for m in map(_PACKED_BINARY_DECL.match, java.splitlines()) if m
    }
    floats = _hfp_items(java)
    scales = {m[1]: int(m[2]) for m in map(_PACKED_BINARY_SCALE.match, java.splitlines()) if m}
    whole: set[str] = set()  # the number helpers the rewrites call
    scalar = table = digits = narrow = binary = False

    def display(sender: str, receiver: str, name: str | None) -> str | None:
        to = _zoned_receiver(receiver, numbers)
        if to is None or to[1] != 0 or not 0 < to[0] <= 18:
            return None
        _, _, signed, leading, separate = to
        if signed and not (leading and separate):
            return None
        top = _long_literal(10 ** to[0] - 1)
        if name is not None:
            whole.add(_MOVE_SIGNED_VALUE_HELPER if signed else _MOVE_WHOLE_VALUE_HELPER)
            return f"{'moveSigned' if signed else 'moveWhole'}({name}, {receiver}, {top})"
        source = _integer_binary_receiver(sender, declared)
        if source is None:
            size = None if signed else _integer_packed_item(sender, packed)
            if size is None or size > 18:
                return None
        elif source[0] > 18 or (signed and not source[1] and source[0] > 9):
            return None
        whole.add(_MOVE_SIGNED_HELPER if signed else _MOVE_WHOLE_ITEM_HELPER)
        return f"{'moveSigned' if signed else 'moveWhole'}({sender}, {receiver}, {top})"

    def zoned_digits(sender: str, receiver: str) -> str | None:
        to = _zoned_receiver(receiver, numbers)
        if to is None or to[1] > to[0] or not 0 < to[0] <= 18:
            return None
        size, scale, signed, leading, separate = to
        if sender in amounts:
            if signed and (leading or separate):
                return None
            call, helper = "moveUnsigned", _MOVE_UNSIGNED_HELPER
            if signed:
                call, helper = "moveOverpunched", _MOVE_OVERPUNCHED_HELPER
            whole.add(helper)
            return f"{call}({sender}, {receiver}, {scale}, {_long_literal(10**size - 1)})"
        source = _zoned_receiver(sender, numbers)
        if not signed and source == to:
            whole.add(_COPY_DIGITS_HELPER)
            return f"copyDigits({sender}, {receiver})"
        if source is None or not source[2] or any(source[3:]) or source[1] != scale or leading or separate:
            return None
        whole.add(_MOVE_SIGNED_DIGITS_HELPER)
        return f"moveSignedDigits({sender}, {receiver})"

    def picture(sender: str, receiver: str, name: str | None) -> str | None:
        spec = _edited_receiver(receiver, edited)
        written = None if spec is None else _edited_format(spec[1], spec[0], spec[2])
        if written is None:
            return None
        if name is None:
            source = _integer_binary_receiver(sender, declared)
            if source is None or source[0] > 18 or (not source[1] and source[0] > 9):
                return None
        form, low, high = written
        whole.add(_MOVE_EDITED_VALUE_HELPER if name is not None else _MOVE_EDITED_ITEM_HELPER)
        return f'moveEdited({name or sender}, {receiver}, "{form}", {_long_literal(low)}, {_long_literal(high)})'

    def amount(sender: str, receiver: str, name: str | None) -> str | None:
        spec = _edited_receiver(receiver, edited)
        pattern = None if spec is None else _amount_pattern(spec[1], spec[0], spec[2])
        if pattern is None:
            return None
        zoned = _zoned_receiver(sender, numbers)
        if name is not None or sender in amounts:
            call, helper = "moveAmount", _MOVE_AMOUNT_HELPER
        elif zoned is not None:
            if zoned[3] or zoned[4]:
                return None
            call, helper = "moveUnsignedAmount", _MOVE_UNSIGNED_AMOUNT_HELPER
            if zoned[2]:
                call, helper = "moveZonedAmount", _MOVE_ZONED_AMOUNT_HELPER
        elif _packed_binary_receiver(sender, numeric) is not None:
            call, helper = "moveAmount", _MOVE_AMOUNT_ITEM_HELPER
        else:
            return None
        whole.update((helper, _PUT_AMOUNT_HELPER))
        return f'{call}({sender}, {receiver}, "{pattern}")'

    def numeral(sender: str, receiver: str) -> str | None:
        into = packs.get(receiver, receiver)
        if (
            _packed_binary_receiver(into, numeric) is None
            and _zoned_receiver(into, numbers) is None
            and _edited_receiver(into, edited) is None
        ):
            return None
        view = _byte_operand(sender, views, runtime=True)
        if view is not None and view[0] != 0:  # width 0: a number read as it is, not as text
            whole.add(_MOVE_NUMERAL_HELPER)
        elif _is_string(sender, strings):
            whole.add(_MOVE_NUMERAL_TEXT_HELPER)
        else:
            return None
        return f"moveNumeral({sender}, {receiver})"

    def characters(sender: str, receiver: str) -> str | None:
        source = _integer_binary_receiver(sender, declared)
        if source is None or source[0] > 18 or (not source[1] and source[0] > 9):
            return None
        if not _is_plain_text_item(receiver, texts):
            return None
        whole.add(_MOVE_DIGITS_TEXT_HELPER)
        return f"moveDigitsText({sender}, {receiver}, {_long_literal(10 ** source[0] - 1)})"

    def deedited(sender: str, receiver: str) -> str | None:
        shape = _deedit_shape(sender, edited)
        if shape is None or (
            _zoned_receiver(receiver, numbers) is None
            and _packed_binary_receiver(receiver, numeric) is None
            and _edited_receiver(receiver, edited) is None
        ):
            return None
        whole.add(_MOVE_DEEDITED_HELPER)
        return f'moveDeedited({sender}, {receiver}, "{shape}")'

    def number_item(sender: str, receiver: str, name: str | None) -> str | None:
        spec = _packed_binary_receiver(receiver, numeric)
        if spec is None or spec[1] > 18:
            return None
        to_packed = spec[0] == "packed"
        if name is not None or sender in amounts:
            whole.add(_MOVE_PACKED_HELPER if to_packed else _MOVE_BINARY_NUMBER_HELPER)
            return f"{'movePacked' if to_packed else 'moveBinary'}({sender}, {receiver})"
        if _packed_binary_receiver(sender, numeric) is not None:
            if to_packed:
                whole.update((_MOVE_PACKED_HELPER, _MOVE_PACKED_ITEM_HELPER))
                return f"movePacked({sender}, {receiver})"
            whole.update((_MOVE_BINARY_NUMBER_HELPER, _MOVE_BINARY_ITEM_HELPER))
            return f"moveBinary({sender}, {receiver})"
        zoned = _zoned_receiver(sender, numbers)
        if zoned is None or (zoned[2] and (not to_packed or zoned[3] or zoned[4])):
            return None  # a signed DISPLAY sender is written into a packed item only, its sign trailing
        call, helpers = "moveDigitsPacked", (_MOVE_PACKED_HELPER, _MOVE_DIGITS_PACKED_HELPER)
        if not to_packed:
            call, helpers = "moveDigitsBinary", (_MOVE_BINARY_NUMBER_HELPER, _MOVE_DIGITS_BINARY_HELPER)
        elif zoned[2]:
            call, helpers = "moveOverpunchedPacked", (_MOVE_PACKED_HELPER, _MOVE_OVERPUNCHED_PACKED_HELPER)
        whole.update(helpers)
        return f"{call}({sender}, {receiver})"

    def item(sender: str, receiver: str) -> str | None:
        nonlocal digits, narrow, binary
        if (long := _hfp_receiver(sender, floats)) is not None:
            scale = _fixed_scale(receiver, numbers, numeric, scales)
            if scale is None:
                return None
            fixed = f"Hfp.toFixed(Cobol.num({sender}, CS), {scale}, {18 if long else 9})"
            return f"Cobol.store({receiver}, {fixed}, false, CS)"
        if (written := deedited(sender, receiver)) is not None:
            return written
        wrapped = _VALUE_OF_NAME.fullmatch(sender)
        # A lifted item, or a file's int result (``lastSlot()`` / ``lastLength()``).
        name = wrapped[1] if wrapped and (wrapped[1] in lifted or wrapped[1].endswith("()")) else None
        to = _integer_binary_receiver(receiver, declared)
        if to is None:
            written = display(sender, receiver, name) or zoned_digits(sender, receiver)
            written = written or picture(sender, receiver, name)
            written = written or amount(sender, receiver, name) or numeral(sender, receiver)
            return written or characters(sender, receiver) or number_item(sender, receiver, name)
        if to[0] > 18:
            return None
        high = 10 ** to[0] - 1
        low = -high if to[1] else 0
        if name is not None:
            whole.add(_MOVE_BINARY_VALUE_HELPER)
            return f"moveBinary({name}, {receiver}, {_long_literal(low)}, {_long_literal(high)})"
        zoned = _zoned_receiver(sender, numbers)
        if zoned is not None:
            if zoned[1] != 0 or zoned[2] or zoned[0] > 18:
                return number_item(sender, receiver, name)
            if zoned[0] > to[0]:
                narrow = True
                return f"moveDigits({sender}, {receiver}, {_long_literal(10 ** to[0] - 1)})"
            digits = True
            return f"moveDigits({sender}, {receiver})"
        source = _integer_binary_receiver(sender, declared)
        if source is None:
            size = _integer_packed_item(sender, packed)
            if size is None or size > 18:
                return numeral(sender, receiver) or number_item(sender, receiver, name)
        elif not source[1] and source[0] > 9:
            return number_item(sender, receiver, name)
        binary = True
        return f"moveBinary({sender}, {receiver}, {_long_literal(low)}, {_long_literal(high)})"

    def plain(args: list[str]) -> str | None:
        nonlocal scalar, table
        sender, receiver = args[0], args[1]
        load = _null_zero_load(sender)
        if load is not None:
            scalar = True
            if load[1] is None:
                return f"moveNumber({load[0]}, {receiver})"
            table = True
            return f"moveNumber({load[0]}, {load[1]}, {receiver})"
        literal = _INTEGER_VALUE_OF.fullmatch(sender)
        value = int(literal[1]) if literal else constants.get(sender)
        if value is None:
            return item(sender, receiver)
        if _hfp_receiver(receiver, floats) is not None:
            return f"Cobol.store({receiver}, {sender}, false, CS)"
        if value == 0 and (put := _edited_zero_put(receiver, edited)) is not None:
            return put
        spec = _integer_binary_receiver(receiver, declared)
        if spec is None:  # a packed item, or a binary one with decimal places
            to = _packed_binary_receiver(receiver, numeric)
            if to is None or to[1] > 18:
                return None
            whole.add(_MOVE_PACKED_HELPER if to[0] == "packed" else _MOVE_BINARY_NUMBER_HELPER)
            return f"{'movePacked' if to[0] == 'packed' else 'moveBinary'}({sender}, {receiver})"
        if not (-(10 ** spec[0]) if spec[1] else -1) < value < 10 ** spec[0]:
            return None
        return f"Cobol.putBinary({receiver}, {_long_literal(value)})"

    java, count = _rewrite_statements(java, "Cobol.move(", plain)
    if "Hfp.toFixed(" in java:
        java = _add_hfp_import(java)
    if scalar and "static void moveNumber(Object " not in java:
        java = _add_helper(java, _MOVE_NUMBER_HELPER)
    if table and "static void moveNumber(java.util.List<?> " not in java:
        java = _add_helper(java, _MOVE_ENTRY_HELPER)
    if digits and "static void moveDigits(Field from, Field to) " not in java:
        java = _add_helper(java, _MOVE_DIGITS_HELPER)
    if narrow and "static void moveDigits(Field from, Field to, long max)" not in java:
        java = _add_helper(java, _MOVE_NARROW_HELPER)
    if binary and "static void moveBinary(Field from, Field to, long" not in java:
        java = _add_helper(java, _MOVE_BINARY_HELPER)
    for helper in (
        _MOVE_WHOLE_VALUE_HELPER,
        _MOVE_WHOLE_ITEM_HELPER,
        _MOVE_SIGNED_HELPER,
        _MOVE_SIGNED_VALUE_HELPER,
        _COPY_DIGITS_HELPER,
        _MOVE_SIGNED_DIGITS_HELPER,
        _MOVE_UNSIGNED_HELPER,
        _MOVE_OVERPUNCHED_HELPER,
        _MOVE_BINARY_VALUE_HELPER,
        _MOVE_EDITED_VALUE_HELPER,
        _MOVE_EDITED_ITEM_HELPER,
        _MOVE_AMOUNT_HELPER,
        _MOVE_AMOUNT_ITEM_HELPER,
        _MOVE_ZONED_AMOUNT_HELPER,
        _MOVE_UNSIGNED_AMOUNT_HELPER,
        _PUT_AMOUNT_HELPER,
        _MOVE_NUMERAL_HELPER,
        _MOVE_NUMERAL_TEXT_HELPER,
        _MOVE_DIGITS_TEXT_HELPER,
        _MOVE_DEEDITED_HELPER,
        _MOVE_PACKED_HELPER,
        _MOVE_DIGITS_PACKED_HELPER,
        _MOVE_OVERPUNCHED_PACKED_HELPER,
        _MOVE_PACKED_ITEM_HELPER,
        _MOVE_BINARY_NUMBER_HELPER,
        _MOVE_BINARY_ITEM_HELPER,
        _MOVE_DIGITS_BINARY_HELPER,
    ):
        signature = helper.partition("private ")[2].partition(" to, ")[0]
        if helper in whole and signature not in java:
            java = _add_helper(java, helper)
    return java, count


def plain_figurative_fill(java: str, *, high_values: bool = False) -> tuple[str, int]:
    """Rewrite ``Cobol.moveFigurative(Figurative.SPACES, b, CS);`` (also ZEROS, LOW_VALUES and QUOTES) to
    ``b.putRaw(...)`` of that byte repeated to the width, where ``b`` is an alphanumeric, alphabetic or group operand of
    fixed width (declared or inline): the runtime fills such a receiver with the byte. HIGH-VALUES is X'FF' in every
    code page and is rewritten only with ``high_values``, which the caller sets for a program with no PROGRAM COLLATING
    SEQUENCE (under one, HIGH-VALUE is the sequence's highest character).

    A DISPLAY number (#11689) takes the other figuratives the same way, over its digits and any separate sign. ZEROS
    into one is its digits as ``0`` with the positive sign (``+`` before or after, or ``{`` overpunched): what the
    runtime writes for a positive zero.

    A packed or binary item (#11689), declared or inline, takes any figurative over its bytes (``digits / 2 + 1`` packed;
    2, 4 or 8 binary). ZEROS into binary is all zero bytes; into packed, ``packedZero`` writes the zero digits and the
    sign nibble.

    A numeric-edited item (#11689) is filled with the byte too, except that ZEROS is edited: ``_edited_zero`` gives the
    text for the PICTUREs it reads (``+99999`` is ``+00000``). Another PICTURE, a COMP-1 / COMP-2 receiver (the runtime
    converts) and every other receiver are kept.

    ``Cobol.moveAll("lit", b, CS);`` (MOVE ALL literal) is rewritten the same way for a plain printable ASCII literal.
    Into bytes of fixed width the runtime repeats it from the left and cuts at the width. Into a DISPLAY integer an
    all-digit literal is repeated so that it ends at the right edge (ALL "12" into ``9(5)`` is ``21212``), with the
    positive sign if signed. A scaled, edited, packed or binary receiver, another literal into a number and an empty
    literal are kept."""
    info = _byte_info(java)
    zoned = _zoned_items(java)
    converted = {
        m[1]: (m[2], int(m[3]), m[4] == "true") for m in map(_PACKED_BINARY_DECL.match, java.splitlines()) if m
    }
    edited = _edited_items(java)
    filled_high = packed = False

    def plain(args: list[str]) -> str | None:
        nonlocal filled_high, packed
        name = args[0].removeprefix("Figurative.")
        char = '\\"' if name == "QUOTES" else _FIGURATIVE_CHARS.get(name)
        if char is None and not (high_values and name == "HIGH_VALUES"):
            return None
        spec = _receiver_byte(args[1], "", info)
        if spec is not None:
            width = spec[0]
        elif number := _zoned_receiver(args[1], zoned):
            digits, _, signed, leading, separate = number
            separate = separate and signed  # Field.zoned gives an unsigned item no sign byte
            width = digits + separate
            if name == "ZEROS" and signed:
                zeros = _positive_zoned("0" * digits, signed, leading, separate)
                return f'{args[1]}.putRaw("{zeros}".getBytes(CS))'
        elif stored := _packed_binary_receiver(args[1], converted):
            kind, digits, signed = stored
            binary = 2 if digits <= 4 else 4 if digits <= 9 else 8
            width = digits // 2 + 1 if kind == "packed" else binary
            if name == "ZEROS":
                if kind == "binary":
                    return f"{args[1]}.putRaw(new byte[{width}])"
                packed = True
                return f"{args[1]}.putRaw(packedZero({width}, {'0x0C' if signed else '0x0F'}))"
        elif shown := _edited_receiver(args[1], edited):
            width = shown[0]
            if name == "ZEROS":
                return _edited_zero_put(args[1], edited)
        else:
            return None
        if char is None:
            filled_high = True
            return f"{args[1]}.putRaw(highValues({width}))"
        if char == "\\0":
            return f"{args[1]}.putRaw(new byte[{width}])"
        value = f'"{char}"' if width == 1 else f'"{char}".repeat({width})'
        return f"{args[1]}.putRaw({value}.getBytes(CS))"

    def plain_all(args: list[str]) -> str | None:
        literal = _PLAIN_LITERAL.fullmatch(args[0])
        if literal is None or not literal[1]:
            return None
        text = literal[1]
        spec = _receiver_byte(args[1], "", info)
        if spec is not None:
            width = spec[0]
            value = (text * width)[:width]
        elif (number := _zoned_receiver(args[1], zoned)) and not number[1] and re.fullmatch("[0-9]+", text):
            digits, _, signed, leading, separate = number
            value = _positive_zoned((text * digits)[-digits:], signed, leading, separate and signed)
        else:
            return None
        return f'{args[1]}.putRaw("{value}".getBytes(CS))'

    java, count = _rewrite_statements(java, "Cobol.moveFigurative(", plain)
    java, filled_all = _rewrite_statements(java, "Cobol.moveAll(", plain_all)
    count += filled_all
    if packed:
        java = _add_helper(java, _PACKED_ZERO_HELPER)
    return (_add_helper(java, _HIGH_VALUES_HELPER) if filled_high else java), count


# A declaration ``Type name`` (field, local or parameter), read on a line with its comments and literals blanked.
_DECLARED = re.compile(
    r"(?<![\w.])(String|long|int|boolean|double|char|byte\[\]|var|[A-Z]\w*(?:<[\w, ]*>)?(?:\[\])?)\s+(\w+)\s*(?=[=;,):])"
)
# The calls the translator emits that return a ``String``, by the text they start with.
_STRING_CALLS = (
    "Cobol.displayNumber(",
    "Cobol.fit(",
    "Cobol.hex(",
    "Cobol.moveText(",
    "Cobol.partText(",
    "Cobol.text(",
    "Funcs.upperCase(",
    "Funcs.lowerCase(",
    "Funcs.reverse(",
    "Funcs.trim(",
    "Funcs.displayOf(",
    "Funcs.currentDate(",
    "DetCics.currentDate(",
    "clock.currentDate(",
    "CicsTask.formatDate(",
    "CicsTask.formatTime(",
    "task.transid(",
)
# The ``String`` calls that also write storage or move a PCB: the receiver must not be computed from either.
_DLI_STRING_CALLS = (
    "DetDli.get(",
    "DetDli.execIsrt(",
    "DetDli.execChange(",
    "DetDli.checkpoint(",
    "DetDli.schedule(",
    "DetDli.terminate(",
)
# `x == null ? "" : x`: the other branch is "", so Java takes a `Cobol.move` of it only where x is a String.
_NULL_SAFE_JOIN = ' == null ? "" : '
_LIST_SAFE_JOIN = ' ? "" : '  # after a `_table_entry` test


def _declared_types(java: str) -> dict[str, set[str]]:
    """Every type ``java`` declares each name with: a field, a local or a parameter."""
    types: dict[str, set[str]] = {}
    for line in java.splitlines():
        if not line.lstrip().startswith(("*", "/*")):
            for kind, name in _DECLARED.findall(_strip_comments_and_strings(line)):
                types.setdefault(name, set()).add(kind)
    return types


def _string_names(java: str) -> set[str]:
    """The expressions that read a ``String`` by name: each name every declaration in ``java`` types ``String``, and
    ``x.get()`` for each ``x`` declared only ``CobolRef<String>``. A name also declared as something else is left out:
    the text does not say which one a sender reads."""
    types = _declared_types(java)
    refs = {f"{name}.get()" for name, kinds in types.items() if kinds == {"CobolRef<String>"}}
    return refs | {name for name, kinds in types.items() if kinds == {"String"}}


def _null_safe_string(sender: str) -> bool:
    """True for ``g == null ? "" : g`` with ``g`` a name or a chain of getters (``d.getX()``, ``d.getX().get(0)``),
    or a table's ``g == null || g.size() <= i ? "" : g.get(i)``; split on the fixed text, not a backreference regex
    (ReDoS recheck)."""
    head, sep, tail = sender.partition(_NULL_SAFE_JOIN)
    if sep:
        return head == tail and _is_getter_chain(head)
    head, sep, tail = sender.partition(_LIST_SAFE_JOIN)
    entry = _table_entry(head) if sep else None
    return entry is not None and tail == f"{entry[0]}.get({entry[1]})"


def _is_getter_chain(text: str) -> bool:
    """True for a name or a chain of calls on one: ``x``, ``d.getX()``, ``d.getX().get(0)``."""
    if not text or text[0] == ".":
        return False
    return text.replace(".", "").replace("_", "").replace("(", "").replace(")", "").isalnum()


def _table_entry(test: str) -> tuple[str, str] | None:
    """``(g, i)`` of ``g == null || g.size() <= i``, the absent-or-short-list test of a DTO table load."""
    head, sep, rest = test.partition(" == null || ")
    size = f"{head}.size() <= "
    if not sep or not rest.startswith(size) or not _is_getter_chain(head):
        return None
    index = rest[len(size) :]
    return (head, index) if index.isalnum() else None


def _is_call(expr: str, prefixes: tuple[str, ...]) -> bool:
    """True where ``expr`` is one whole call of a method in ``prefixes``, package-qualified or not."""
    package, sep, call = expr.partition(".DetDli.")
    if sep and package.replace(".", "").isalnum():
        expr = f"DetDli.{call}"
    return any(expr.startswith(p) and _past_closing_paren(expr, len(p)) == len(expr) for p in prefixes)


def _is_string(expr: str, names: set[str]) -> bool:
    """True where the text of ``expr`` fixes its Java type as ``String``."""
    if expr in names or _null_safe_string(expr) or _is_call(expr, _STRING_CALLS + _DLI_STRING_CALLS):
        return True
    base, sep, args = expr.rpartition(".substring(")
    return bool(sep) and _past_closing_paren(args, 0) == len(args) and _is_string(base, names)


_CS_ARGUMENT = re.compile(r"\bCS\b")


def _reads_no_storage(expr: str, names: set[str]) -> bool:
    """True where the ``String`` ``expr`` cannot read a record's bytes: a name, a null-safe getter, or a CICS date or
    time format none of whose arguments takes the record charset."""
    if "pack_" in expr or "DetDli." in expr or ".raw(" in expr or _CS_ARGUMENT.search(expr):
        return False
    return expr in names or _null_safe_string(expr) or _is_call(expr, ("CicsTask.formatDate(", "CicsTask.formatTime("))


# A CICS date or time format of one declared number: nothing else in it reads storage.
_FORMAT_OF_ITEM = re.compile(r'CicsTask\.format(?:Date|Time)\(Cobol\.num\((\w+), CS\)\.longValue\(\)(?:, "[^"\\]*")*\)')
_VIEW_STORAGE = re.compile(r"\bField\.\w+\((\w+)")


def _reads_other_storage(sender: str, helper: str, java: str) -> bool:
    """True where ``sender`` is a CICS date or time format of a number in a storage of the class's own
    (``new Storage(...)``) that the ``pack_x()`` method ``helper`` does not write, so running the helper first leaves
    the text as it was."""
    read = _FORMAT_OF_ITEM.fullmatch(sender)
    body = re.search(rf"^    private Field {helper}\(\) \{{\n((?:        .*\n)*)    \}}", java, re.MULTILINE)
    if read is None or body is None or "pack_" in body[1]:
        return False
    if any(_contains_ident(body[1], name) for name in _FIELD_DECL.findall(java)):
        return False
    own = set(_OWN_STORAGE.findall(java))
    written = set(_VIEW_STORAGE.findall(body[1]))
    homes = dict(re.findall(r"^    private final Field (\w+) = Field\.\w+\((\w+),", java, re.MULTILINE))
    home = homes.get(read[1])
    if home is None or home not in own - written or _contains_ident(body[1], home):
        return False
    return bool(written) and written <= own


def plain_text_move(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.move(text, b, CS);`` to ``b.putRaw(Cobol.fixedBytes(text, W, CS));`` where ``text`` is a
    ``String`` by its own text (a ``String`` field, local or parameter, a runtime call that returns one, its
    ``substring``, or a null-safe getter) and ``b`` is an alphanumeric, alphabetic or group operand of fixed width W,
    declared or inline, subscripted or reference-modified with a constant length. A reference modification is
    alphanumeric whatever its base item is, so one of a numeric item qualifies too.

    The runtime encodes the characters in the record charset, cuts at the item's width and pads with spaces; that is
    ``fixedBytes``. A DL/I call is moved only into a receiver with no subscript or reference modification, which
    ``putRaw`` would compute before the call ran. A JUSTIFIED, edited or numeric receiver, and a sender whose type the
    text does not fix (a ``BigDecimal``, a ``Field``), are kept.

    A reference modification whose length is only known at run time takes ``putPadded(b, text.getBytes(CS))``. A bare
    ``pack_x()`` receiver writes its bytes before ``putRaw`` evaluates the text, so it is rewritten only for a ``text``
    that reads no storage (``_reads_no_storage``) or only other storage (``_reads_other_storage``)."""
    info = _ref_info(java)
    names = _string_names(java)
    put_padded = False

    def plain(args: list[str]) -> str | None:
        nonlocal put_padded
        sender, receiver = args[0], args[1]
        if not _is_string(sender, names):
            return None
        if "DetDli." in sender and (".at(" in receiver or ".ref(" in receiver):
            return None
        if receiver.startswith("pack_") and receiver.endswith("()") and receiver[:-2].isidentifier():
            apart = _reads_no_storage(sender, names) or _reads_other_storage(sender, receiver[:-2], java)
            spec = _byte_operand(receiver, info) if apart else None
        else:
            spec = _receiver_byte(receiver, sender, info)
            if spec is None and _runtime_receiver(receiver, sender, info):
                put_padded = True
                text = f"({sender})" if _null_safe_string(sender) else sender
                return f"putPadded({receiver}, {text}.getBytes(CS))"
        if spec is None or spec[0] <= 0 or spec[1]:
            return None
        return f"{receiver}.putRaw(Cobol.fixedBytes({sender}, {spec[0]}, CS))"

    java, count = _rewrite_statements(java, "Cobol.move(", plain)
    if put_padded:
        java = _add_put_padded(_add_space_padded(java))
    return java, count


# Two items by name: `CS)` right after the second, so no PROGRAM COLLATING SEQUENCE argument.
_FIELD_EQ = re.compile(r"\bCobol\.compare\((\w+), (\w+), CS\) ([=!])= 0\b")


def plain_field_equality(java: str) -> tuple[str, int]:
    """Rewrite ``Cobol.compare(a, b, CS) == 0`` (or ``!= 0``) to ``java.util.Arrays.equals(a.raw(), b.raw())``.

    For two alphanumeric items of one fixed width the runtime compares exactly their bytes, with no padding. Bytes,
    not ``Cobol.text(...).equals``: a UTF-8 record charset reads different invalid bytes as the same U+FFFD. Anything
    else (another item category, unequal widths, a subscript or reference modification, an ordering) is kept."""
    lines = java.splitlines()
    widths = {m[1]: int(m[2]) for m in map(_ALNUM_DECL.match, lines) if m}
    count = 0

    def plain(m: re.Match[str]) -> str:
        nonlocal count
        a, b, op = m[1], m[2], m[3]
        if a not in widths or widths[a] != widths.get(b):
            return m[0]
        count += 1
        return f"{'!' if op == '!' else ''}java.util.Arrays.equals({a}.raw(), {b}.raw())"

    out = [ln if ln.lstrip().startswith(("//", "*", "/*")) else _FIELD_EQ.sub(plain, ln) for ln in lines]
    return "\n".join(out) + ("\n" if java.endswith("\n") else ""), count


def _java_record_type(it: L.Item) -> str:
    if it.category == "NUMERIC" and it.usage in ("BINARY", "COMP-5") and it.scale == 0 and (it.signed or it.size < 8):
        return "long"
    if it.category == "NUMERIC":
        return "BigDecimal"
    return "String"


def _pascal(name: str) -> str:
    parts = [p for p in name.replace("_", "-").split("-") if p]
    return "".join(p[:1].upper() + p[1:].lower() for p in parts) or "Record"


@dataclass(frozen=True)
class RecordView:
    """One `01` group as a Java record: its type name and, in order, each component's (name, Java type, item)."""

    rec: L.Item
    type_name: str
    components: tuple[tuple[str, str, L.Item], ...]


def _under_repeat_or_redefines(it: L.Item) -> bool:
    """Whether the item or a group above it (below its 01) REDEFINES or repeats (OCCURS, a DEPENDING ON table)."""
    cur: L.Item | None = it
    while cur is not None and cur.parent is not None:
        if cur.redefines or cur.occurs != 1 or cur.depending:
            return True
        cur = cur.parent
    return False


def record_views(records: list[L.Item]) -> list[RecordView]:
    """The `01` groups `build_record_dtos` makes Java records of: WORKING / LOCAL-STORAGE groups, and LINKAGE groups
    (a COMMAREA, a CALL's USING items). A LINKAGE record names only the fields with one place in its bytes -- none under
    a REDEFINES or an OCCURS -- so it is a view a codec can write as well as read (companions.build_codec_class). One
    with an OCCURS DEPENDING ON table names the fields ahead of the table alone (layout.variable_from): the bytes past
    them may move, so the view is not the whole record and gets no codec (program.py)."""
    views: list[RecordView] = []
    seen_types: set[str] = set()
    for rec in records:
        if rec.section not in ("WORKING-STORAGE", "LOCAL-STORAGE", "LINKAGE"):
            continue
        if rec.redefines or rec.name in ("DFHAID", "DFHBMSCA", "DFHEIBLK", "DIB", "FILLER"):
            continue
        if not rec.children:
            continue
        linkage = rec.section == "LINKAGE"
        if linkage and rec.occurs != 1:
            continue
        start = L.variable_from([rec]) if linkage else None
        elems = [
            it
            for it in rec.walk()
            if not it.children
            and it.pic
            and it.name != "FILLER"
            and not it.redefines
            and it.occurs <= 1
            and not (linkage and _under_repeat_or_redefines(it))
            and (start is None or it.offset + it.size <= start)
        ]
        if not elems or len(elems) > 30:
            continue
        type_name = G.legal_ident(_pascal(rec.name), "R")  # #10813: 01 50702-MESSAGE -> R50702Message
        if type_name in seen_types:
            continue
        seen_types.add(type_name)
        comp_seen: set[str] = set()
        comps: list[tuple[str, str, L.Item]] = []
        for it in elems:
            cname = G.legal_ident(G.camel(it.name), "f")
            if cname in comp_seen or cname in G.JAVA_RESERVED:
                k = 2
                while f"{cname}{k}" in comp_seen:
                    k += 1
                cname = f"{cname}{k}"
            comp_seen.add(cname)
            comps.append((cname, _java_record_type(it), it))
        views.append(RecordView(rec, type_name, tuple(comps)))
    return views


def build_record_dtos(service: str, package: str, records: list[L.Item]) -> tuple[str, str] | None:
    """Emit `<Service>Records.java` containing Java 17 `record` DTOs for the `01` groups of `record_views`."""
    record_decls: list[str] = []
    needs_bd = False
    for view in record_views(records):
        needs_bd = needs_bd or any(jtype == "BigDecimal" for _, jtype, _ in view.components)
        comps = ", ".join(f"{jtype} {cname}" for cname, jtype, _ in view.components)
        record_decls.append(f"    /** COBOL 01 {view.rec.name} ({view.rec.section}). */")
        record_decls.append(f"    public record {view.type_name}({comps}) {{}}")
        record_decls.append("")
    if not record_decls:
        return None
    cls_name = f"{service}Records"
    lines = [
        f"package {package}.service;",
        "",
        *(["import java.math.BigDecimal;", ""] if needs_bd else []),
        f"/** Java 17 record DTOs for COBOL 01-level storage groups in {{@link {service}}}. */",
        f"public final class {cls_name} {{",
        "",
        f"    private {cls_name}() {{}}",
        "",
        *record_decls,
        "}",
        "",
    ]
    return cls_name, "\n".join(lines)


@dataclass(frozen=True)
class StatusView:
    """One status item as a Java enum (#10907): its type name, whether it is a number, and each constant as
    (constant name, its 88, the literal texts the 88 tests for)."""

    item: L.Item
    type_name: str
    numeric: bool
    constants: tuple[tuple[str, L.Item, tuple[str, ...]], ...]


def _status_values(cn: L.Item, numeric: bool, width: int) -> tuple[str, ...] | None:
    """The plain literals of an 88, or None when it is anything else (a range, a figurative, a hex literal, a WHEN SET
    TO FALSE, a literal the item cannot hold): such an item is not an enum."""
    if cn.false_values or not cn.values:
        return None
    out: list[str] = []
    for v in cn.values:
        if not (isinstance(v, tuple) and len(v) == 2 and v[0] in ("lit", "num")):
            return None
        kind, raw = v
        if numeric:
            if kind != "num" or not isinstance(raw, (decimal.Decimal, int)):
                return None  # a quoted literal on a number is a text compare the enum does not model
            text = format(decimal.Decimal(raw), "f")
        elif kind != "lit" or not isinstance(raw, str) or len(raw) > width:
            return None
        else:
            text = raw
        out.append(text)
    return tuple(out)


def status_views(records: list[L.Item]) -> list[StatusView]:
    """The elementary items `build_status_enums` makes enums of: a named WORKING / LOCAL-STORAGE / LINKAGE item (an
    alphanumeric or a number) that is not repeated or redefined, with two or more 88s, every one a plain literal list
    that does not overlap another's. One 88 alone is a flag, not a set of states: it keeps its boolean method."""
    views: list[StatusView] = []
    seen_types: set[str] = set()
    for rec in records:
        if rec.section not in ("WORKING-STORAGE", "LOCAL-STORAGE", "LINKAGE") or rec.redefines:
            continue
        if rec.name in ("DFHAID", "DFHBMSCA", "DFHEIBLK", "DIB"):
            continue
        for it in rec.walk():
            if it.name == "FILLER" or len(it.conditions) < 2 or it.children or not it.pic or it.redefines:
                continue
            if it.occurs != 1 or it.depending or _under_repeat_or_redefines(it):
                continue
            if it.category not in ("NUMERIC", "ALPHANUMERIC") or it.usage not in ("DISPLAY", "BINARY", "PACKED"):
                continue
            numeric = it.category == "NUMERIC"
            vals = [_status_values(cn, numeric, it.size) for cn in it.conditions]
            if any(v is None for v in vals):
                continue
            keys = [decimal.Decimal(t) if numeric else t.ljust(it.size) for v in vals if v for t in v]
            if len(set(keys)) != len(keys):  # two 88s (or one twice) name the same state
                continue
            type_name = G.legal_ident(_pascal(it.name), "S")
            if type_name in seen_types:
                continue
            seen_types.add(type_name)
            names = _drop_common_words([cn.name for cn in it.conditions])
            if len({_const(n) for n in names}) != len(names):
                continue
            consts = tuple((_const(n), cn, v) for n, cn, v in zip(names, it.conditions, vals, strict=True) if v)
            views.append(StatusView(it, type_name, numeric, consts))
    return views


def _drop_common_words(names: list[str]) -> list[str]:
    """The 88 names without the leading words they all share (ACCT-ACTIVE, ACCT-CLOSED -> ACTIVE, CLOSED), when every
    name keeps at least one word."""
    words = [n.split("-") for n in names]
    k = 0
    while all(len(w) > k + 1 for w in words) and len({w[k] for w in words}) == 1:
        k += 1
    return ["-".join(w[k:]) for w in words]


def _const(name: str) -> str:
    """ACCT-ACTIVE -> ACCT_ACTIVE; a leading digit gets an underscore; a Java keyword is not a constant name."""
    base = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").upper() or "S"
    return f"_{base}" if base[:1].isdigit() else base


def _jstr(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build_status_enums(service: str, package: str, records: list[L.Item]) -> tuple[str, str] | None:
    """Emit `<Service>Statuses.java`: a Java `enum` per `status_views` item, one constant per 88 with the literals it
    tests for. A companion only: the port keeps its `isX()` methods, so the proof is the det port's own."""
    decls: list[str] = []
    for view in status_views(records):
        it = view.item
        decls += [f"    /** COBOL {it.name} ({it.section}): {len(view.constants)} states, one per 88. */"]
        decls += [f"    public enum {view.type_name} {{"]
        for k, (cname, cn, vals) in enumerate(view.constants):
            end = ";" if k == len(view.constants) - 1 else ","
            args = ", ".join(_jstr(v) for v in vals)
            decls += [f"        /** 88 {cn.name}. */", f"        {cname}({args}){end}"]
        decls += [
            "",
            "        private final String[] codes;",
            "",
            f"        {view.type_name}(String... codes) {{",
            "            this.codes = codes;",
            "        }",
            "",
        ]
        if view.numeric:
            decls += [
                "        /** Whether the item's value is one of this state's numbers (as the 88 compares). */",
                "        public boolean matches(BigDecimal value) {",
                "            for (String code : codes) {",
                "                if (value.compareTo(new BigDecimal(code)) == 0) {",
                "                    return true;",
                "                }",
                "            }",
                "            return false;",
                "        }",
                "",
                "        /** The state of a value, or empty when no 88 names it. */",
                f"        public static Optional<{view.type_name}> of(BigDecimal value) {{",
            ]
        else:
            decls += [
                f"        /** Whether the item's text (space-padded to its {it.size} bytes) is one of this state's values. */",
                "        public boolean matches(String text) {",
                f'            String padded = String.format("%-{it.size}s", text);',
                "            for (String code : codes) {",
                f'                if (padded.equals(String.format("%-{it.size}s", code))) {{',
                "                    return true;",
                "                }",
                "            }",
                "            return false;",
                "        }",
                "",
                "        /** The state of a text, or empty when no 88 names it. */",
                f"        public static Optional<{view.type_name}> of(String text) {{",
            ]
        decls += [
            f"            for ({view.type_name} s : values()) {{",
            "                if (s.matches(value)) {" if view.numeric else "                if (s.matches(text)) {",
            "                    return Optional.of(s);",
            "                }",
            "            }",
            "            return Optional.empty();",
            "        }",
            "    }",
            "",
        ]
    if not decls:
        return None
    cls_name = f"{service}Statuses"
    needs_bd = any(v.numeric for v in status_views(records))
    lines = [
        f"package {package}.service;",
        "",
        *(["import java.math.BigDecimal;"] if needs_bd else []),
        "import java.util.Optional;",
        "",
        f"/** Java 17 enums for the COBOL status items of {{@link {service}}}: one constant per 88-level condition name. */",
        f"public final class {cls_name} {{",
        "",
        f"    private {cls_name}() {{}}",
        "",
        *decls,
        "}",
        "",
    ]
    return cls_name, "\n".join(lines)


def plain_call_sites(java: str, lifted: dict[str, int], high_values: bool) -> tuple[str, dict[str, int]]:
    """The ``cobolrt`` call-site rewrites (passes 5-12) in their order, each exact from the code alone: the Java and
    the count per pass. ``lifted`` is ``lifted_text_widths`` of the Java while it still has its PIC comments;
    ``high_values`` says the program has no PROGRAM COLLATING SEQUENCE. No structural pass, no companion file."""
    stats: dict[str, int] = {}
    java, stats["literal_equals"] = plain_literal_equality(java)
    java, stats["field_equals"] = plain_field_equality(java)
    java, stats["figurative_equals"] = plain_figurative_equality(java)
    java, stats["orderings"] = plain_ordering(java)
    java, stats["lifted_compares"] = plain_lifted_compare(java, lifted)
    java, stats["byte_copies"] = plain_byte_copy(java)
    java, stats["text_takes"] = plain_text_take(java)
    java, stats["literal_moves"] = plain_literal_move(java)
    java, stats["figurative_fills"] = plain_figurative_fill(java, high_values=high_values)
    java, stats["text_moves"] = plain_text_move(java)
    java, stats["number_moves"] = plain_number_move(java)
    return java, stats
