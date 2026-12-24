# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
# #3495: command-level EXEC CICS in HLASM.
#
# The CICS command walkers (cics_resources, cics_tasks, uow_handlers and the
# LINK/XCTL/TRANSID call-site reader) bound a command at END-EXEC (COBOL) or `;`
# (PL/I). An assembler command has neither: it is one assembler statement,
# continued by a non-blank column 72 and resuming at column 16. `cics_stream`
# rewrites a source into the COBOL shape the walkers already read, so each fact
# is extracted by the same code for every host language:
#   - comment lines (`*` / `.*` in column 1) are blanked;
#   - a statement is continued by a non-blank column 72 (or a lone mark drifted
#     into column 73 -- see `_continues`);
#   - columns 72-80 (continuation mark + sequence field) are blanked;
#   - the last line of every `EXEC CICS` statement gets ` END-EXEC` appended.
# No line is added or removed, so every walker's line numbers are the source's.
#
# `dc_values` is the assembler's VALUE map: `NAME DC C'text'` / `CLn'text'`
# defines the constant an operand such as `ABCODE(AB_001)` names.
# ==============================================================================
import re

from gitgalaxy.core.hlasm_statements import (
    CONTINUATION_COL,
    is_comment,
    is_continued,
    read_statements,
)

_EXEC_CICS_OPS = re.compile(r"^CICS(?:[ \t]|$)", re.I)
_DC_CHAR = re.compile(r"^C(?:L[0-9]{1,3})?'([^']*)'", re.I)
# An HLASM symbol: a letter or @#$_ first, then up to 62 more of those or digits.
_DC_NAME = re.compile(r"^[A-Z@#$_][A-Z0-9@#$_]{0,62}$", re.I)


def _is_comment(line: str) -> bool:
    return is_comment(line)


def _continues(line: str) -> bool:
    return is_continued(line, allow_col73_drift=True)


def cics_stream(code_stream: str) -> str:
    """The source with comments and columns 72-80 blanked and each EXEC CICS
    statement closed by END-EXEC on its last line (line-aligned)."""
    if "CICS" not in code_stream.upper():
        return code_stream
    stmts = read_statements(code_stream, allow_col73_drift=True, col1_15="exec_keep")
    exec_cics_ends = {st.end_line for st in stmts if st.op == "EXEC" and _EXEC_CICS_OPS.match(st.operands)}
    stmt_lines = {ln for st in stmts for ln in range(st.line, st.end_line + 1)}
    out: list[str] = []
    for ln, raw in enumerate(code_stream.split("\n"), 1):
        cr = "\r" if raw.endswith("\r") else ""
        if ln not in stmt_lines and (not raw[:CONTINUATION_COL].strip() or is_comment(raw)):
            out.append(" " * len(raw.rstrip("\r")) + cr)
            continue
        # A continuation resumes at column 16, but real source drifts a column
        # (zECS ZECS002.asm puts `NOHANDLE` in column 15), so columns 1-15 are kept.
        kept = raw.rstrip("\r")[:CONTINUATION_COL]
        if ln in exec_cics_ends:
            kept += " END-EXEC"
        out.append(kept + cr)
    return "\n".join(out)


def dc_values(code_stream: str) -> dict[str, str]:
    """`NAME DC C'text'` (or `CLn'text'`) -> {NAME: text}: the constants a CICS
    operand can name. The first definition of a name wins."""
    values: dict[str, str] = {}
    for st in read_statements(code_stream, allow_col73_drift=True, col1_15="exec_keep"):
        if st.op != "DC" or not st.label or not _DC_NAME.match(st.label):
            continue
        char = _DC_CHAR.match(st.operands)
        # A CICS name is blank-padded to its field (`CL8'ZECS003 '`); the pad is not the name.
        if char and char.group(1).strip():
            values.setdefault(st.label.upper(), char.group(1).strip())
    return values
