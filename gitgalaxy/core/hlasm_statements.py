# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11944: shared HLASM fixed-format statement reader for product code.

Implements the statement-framing rules of IBM High Level Assembler Language Reference (SC26-4940,
Chapter 2 "Coding and structure") and CICS TS Application Programming Guide ("Translating assembler
programs") in one place so the five product readers agree on comments, continuations, sequence
columns, and label/opcode/operand splitting:

- `gitgalaxy/core/hlasm_cics.py`
- `gitgalaxy/core/cics_macro_level.py`
- `gitgalaxy/core/bms_screen_fields.py`
- `gitgalaxy/tools/cobol_to_java/det/hlasm.py`
- `gitgalaxy/tools/cobol_to_java/det/contract.py`

Test oracles and miners under `tests/tools/` intentionally remain independent.

Key SC26-4940 rules settled here:
1. Columns 1-71 carry statement text; column 72 (0-based index 71) is the continuation indicator;
   columns 73-80 are the identification-sequence field and are never part of the statement.
2. Comment lines start with `*` (ordinary comment) or `.*` (macro comment) in column 1; blank
   cards (all blanks in columns 1-71, even when sequence numbers occupy 73-80) are ignored.
3. A tab in column 72 is whitespace, not a continuation indicator. When `allow_col73_drift=True`,
   a lone non-blank mark drifted into column 73 (column 72 blank, nothing after column 73) also
   continues the statement (observed on zECS `EXEC CICS WRITEQ TD ... X` lines; sequence fields
   in 73-80 are wider and do not match).
4. For standard HLASM statements (non-`EXEC`), operands end at the first blank outside single
   quotes (doubled `''` escapes stay inside the literal); everything after is remarks. Across a
   continuation line:
   - inside an open quoted literal, columns 16-71 append directly (mid-word literal splits);
   - an operand reaching column 71 without a blank appends columns 16-71 directly;
   - an operand ending in a comma before remarks resumes from `line[15:71].lstrip(" \\t")`;
   - otherwise the continuation line carries only further remarks and is skipped.
5. For `EXEC` embedded statements (`EXEC CICS`, `EXEC SQL`, `EXEC DLI`), operands are multi-word
   clauses joined with a single space. The CICS translator (`DFHEAP1$`) reads continuation text
   even when it drifts before column 16 (e.g. zECS `ZECS002.asm:165` `NOHANDLE` at column 15).
   Callers choose their columns-1-15 continuation policy via `col1_15`:
   - `"col16"`: always slice continuations from column 16 (strict BMS / SC26-4940);
   - `"exec_keep"`: keep columns 1-15 on `EXEC` continuations; slice column 16 on non-`EXEC`;
   - `"raise_non_exec"`: keep columns 1-15 on `EXEC` continuations; raise `ContinuationError`
     on non-`EXEC` continuation text before column 16 (e.g. `det/hlasm.py` refuses silently
     dropping misaligned cards like CardDemo `MVSWAIT.asm:26`);
   - `"raise"`: raise `ContinuationError` on any continuation text before column 16.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

CONTINUATION_COL = 71  # 0-based index of column 72
RESUME_COL = 15  # 0-based index of column 16
MAX_CONTINUATIONS = 200  # DoS / malformed-file cap on one statement's continuation lines

Col1_15Policy = Literal["col16", "exec_keep", "raise_non_exec", "raise"]


class ContinuationError(ValueError):
    """A continuation line carried non-blank text in columns 1-15 under a strict `col1_15` policy."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(message)
        self.line = line


@dataclass(frozen=True)
class Statement:
    """One logical HLASM statement with its 1-based physical line span."""

    line: int
    end_line: int
    label: str
    op: str
    operands: str


def is_comment(line: str) -> bool:
    """True for an ordinary (`*`) or macro (`.*`) comment card in column 1 (SC26-4940)."""
    return line.startswith("*") or line.startswith(".*")


def is_continued(line: str, *, allow_col73_drift: bool = False) -> bool:
    """True when column 72 is non-blank (excluding tabs), or -- when `allow_col73_drift` is set --
    when a lone continuation mark drifted one column right into column 73 with nothing after it."""
    body = line.rstrip("\r")
    if len(body) > CONTINUATION_COL and body[CONTINUATION_COL] not in " \t":
        return True
    if allow_col73_drift:
        return len(body.rstrip(" \t")) == 73 and body[CONTINUATION_COL] in " \t"
    return False


def _scan_operands(segment: str, text: list[str], state: dict[str, bool]) -> bool:
    """Append `segment`'s operand characters to `text`, stopping at the first blank outside single
    quotes (doubled `''` stays inside the literal). Returns True when remarks began on this line."""
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if state["quote"]:
            text.append(ch)
            if ch == "'":
                if i + 1 < n and segment[i + 1] == "'":
                    text.append("'")
                    i += 2
                    continue
                state["quote"] = False
        elif ch in " \t":
            return True
        else:
            text.append(ch)
            if ch == "'":
                state["quote"] = True
        i += 1
    return False


def _split_first_token(text: str) -> tuple[str, str]:
    """Split `text` (non-leading-blank) into `(token, tail_after_first_blank)`."""
    for idx, ch in enumerate(text):
        if ch in " \t":
            return text[:idx], text[idx:]
    return text, ""


def read_statements(
    source: str | Sequence[str],
    *,
    allow_col73_drift: bool = False,
    col1_15: Col1_15Policy = "col16",
    max_continuations: int = MAX_CONTINUATIONS,
) -> list[Statement]:
    """Parse fixed-format HLASM source lines into logical `Statement` records."""
    raw_lines = source.split("\n") if isinstance(source, str) else list(source)
    out: list[Statement] = []
    i = 0
    total = len(raw_lines)
    while i < total:
        cur = raw_lines[i].rstrip("\r")
        start_line = i + 1
        i += 1
        body = cur[:CONTINUATION_COL]
        if not body.strip() or is_comment(cur):
            continue

        if body[0] in " \t":
            label, rest = "", body.lstrip(" \t")
        else:
            label, tail = _split_first_token(body)
            rest = tail.lstrip(" \t")

        if not rest:
            # Label-only card: still consume any continuation cards so they do not leak as statements.
            hops = 0
            while is_continued(cur, allow_col73_drift=allow_col73_drift) and i < total and hops < max_continuations:
                cur = raw_lines[i].rstrip("\r")
                i += 1
                hops += 1
            continue

        op_raw, after_op = _split_first_token(rest)
        op = op_raw.upper()
        first_seg = after_op.lstrip(" \t")

        if op == "EXEC":
            parts: list[str] = [first_seg.rstrip()] if first_seg.strip() else []
            hops = 0
            while is_continued(cur, allow_col73_drift=allow_col73_drift) and i < total and hops < max_continuations:
                nxt = raw_lines[i].rstrip("\r")
                nxt_line = i + 1
                i += 1
                hops += 1
                cur = nxt
                lead = nxt[:RESUME_COL]
                if col1_15 == "raise" and lead.strip():
                    raise ContinuationError(nxt_line, f"line {nxt_line}: continuation text before column 16")
                if col1_15 in ("exec_keep", "raise_non_exec") and lead.strip():
                    seg = nxt[:CONTINUATION_COL].strip()
                else:
                    seg = nxt[RESUME_COL:CONTINUATION_COL].strip()
                if seg:
                    parts.append(seg)
            out.append(Statement(start_line, i, label, op, " ".join(parts)))
            continue

        buf: list[str] = []
        state = {"quote": False}
        ended = _scan_operands(first_seg, buf, state)
        hops = 0
        while is_continued(cur, allow_col73_drift=allow_col73_drift) and i < total and hops < max_continuations:
            nxt = raw_lines[i].rstrip("\r")
            nxt_line = i + 1
            i += 1
            hops += 1
            cur = nxt
            lead = nxt[:RESUME_COL]
            if col1_15 in ("raise", "raise_non_exec") and lead.strip():
                raise ContinuationError(nxt_line, f"line {nxt_line}: continuation text before column 16")
            cont = nxt[RESUME_COL:CONTINUATION_COL]
            if state["quote"] or not ended:
                ended = _scan_operands(cont, buf, state)
            elif buf and buf[-1] == ",":
                ended = _scan_operands(cont.lstrip(" \t"), buf, state)
        out.append(Statement(start_line, i, label, op, "".join(buf)))
    return out
