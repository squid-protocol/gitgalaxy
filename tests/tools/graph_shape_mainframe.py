"""Graph-shape extractor for JCL (#10722), the first mainframe language read without a tree-sitter grammar.

The shape miner (graph_shape_miner.py) reads every other language through a grammar; the language pack has none for
JCL. So this extractor is lexical, written from IBM's documented syntax (z/OS MVS JCL Reference), and imports no engine
code: a shape count must never come from the reader it is used to judge. COBOL's extractor is cobol_shapes in
graph_shape_miner.py; PL/I, HLASM and REXX (#10722 phase 2) belong here.

    call:exec-pgm      EXEC PGM=name; +symbolic (PGM=&SYM) +backref (PGM=*.step.dd) +in-proc
    call:exec-proc     EXEC name / EXEC PROC=name; +in-proc
    call:tso-run       RUN PROGRAM(name) in the SYSTSIN data of a TSO batch step (IKJEFT01/1A/1B)
    import:include     INCLUDE MEMBER=name
    import:jcllib      JCLLIB ORDER=(library,...)

A shape key is structure only, never a name. Families name what the edge is, for the coverage pages.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class _Shape(NamedTuple):  # the same fields as graph_shape_miner.Shape (that module builds its Shape from these)
    key: str
    family: str
    line: int


def _key(kind: str, head: str, features: set[str]) -> str:
    return "+".join([f"{kind}:{head}", *sorted(features)])


# ------------------------------------------------------------------------------------------------ JCL

_TSO_BATCH = frozenset({"IKJEFT01", "IKJEFT1A", "IKJEFT1B"})
_JCL_STATEMENT = re.compile(r"^//(\S*)\s+(\S+)(?:\s+(.*))?$")
_RUN_PROGRAM = re.compile(r"\bRUN\s+PROGRAM\s*\(\s*([A-Za-z@#$][\w@#$]*)\s*\)", re.I)


def _jcl_statements(source: bytes) -> list[tuple[int, str, str, str, list[str]]]:
    """(line, name, operation, operands, the in-stream data lines that follow) for each JCL statement. `//*` is a
    comment; a statement continues on the next `//` line when its operand field ends in a comma (the continuation's
    operands start in columns 4-16). Columns 73-80 are the sequence field. In-stream data (`DD *`, `DD DATA`) runs to
    `/*`, to its `DLM=` delimiter, or to the next `//` statement."""
    lines = source.decode("utf-8", "replace").splitlines()
    statements: list[tuple[int, str, str, str, list[str]]] = []
    i = 0
    while i < len(lines):
        raw = lines[i][:72]
        if not raw.startswith("//") or raw.startswith("//*"):
            i += 1
            continue
        m = _JCL_STATEMENT.match(raw.rstrip())
        if not m:
            i += 1
            continue
        name, op, operands = m.group(1), m.group(2).upper(), _jcl_operands(m.group(3) or "")
        start = i + 1
        while (
            operands.endswith(",")
            and i + 1 < len(lines)
            and lines[i + 1].startswith("//")
            and not lines[i + 1].startswith("//*")
        ):
            i += 1
            operands += _jcl_operands(lines[i][2:72].strip())
        data: list[str] = []
        if op == "DD" and re.match(r"(\*|DATA)(,|$)", operands, re.I):
            delim = re.search(r"DLM=(\S\S)", operands, re.I)
            end = delim.group(1) if delim else "/*"
            while (
                i + 1 < len(lines) and not lines[i + 1].startswith(end) and (delim or not lines[i + 1].startswith("//"))
            ):
                i += 1
                data.append(lines[i])
        statements.append((start, name, op, operands, data))
        i += 1
    return statements


def _jcl_operands(field: str) -> str:
    """The operand field without its trailing comment: the first blank outside apostrophes ends it."""
    quote = False
    for j, ch in enumerate(field):
        if ch == "'":
            quote = not quote
        elif ch == " " and not quote:
            return field[:j]
    return field


def jcl_shapes(source: bytes) -> list[_Shape]:
    shapes: list[_Shape] = []
    in_proc = False
    tso = False
    for line, _name, op, operands, data in _jcl_statements(source):
        if op == "PROC":
            in_proc = True
        elif op == "PEND":
            in_proc = False
        elif op == "EXEC":
            first = operands.split(",", 1)[0]
            features = {"in-proc"} if in_proc else set()
            tso = False
            if first.upper().startswith("PGM="):
                program = first[4:]
                if program.startswith("&"):
                    features.add("symbolic")
                elif program.startswith("*."):
                    features.add("backref")
                tso = program.upper() in _TSO_BATCH
                shapes.append(_Shape(_key("call", "exec-pgm", features), "job-step", line))
            elif first:
                shapes.append(_Shape(_key("call", "exec-proc", features), "job-step", line))
        elif op == "DD" and data and tso and _name.upper() == "SYSTSIN":
            for offset, text in enumerate(data, 1):
                if _RUN_PROGRAM.search(text):
                    shapes.append(_Shape(_key("call", "tso-run", set()), "job-step", line + offset))
        elif op == "INCLUDE" and re.match(r"MEMBER=", operands, re.I):
            shapes.append(_Shape(_key("import", "include", set()), "job-include", line))
        elif op == "JCLLIB" and re.match(r"ORDER=", operands, re.I):
            shapes.append(_Shape(_key("import", "jcllib", set()), "job-include", line))
    return shapes


JCL_SUFFIXES = (".jcl", ".prc", ".proc", ".JCL", ".PRC", ".PROC")
