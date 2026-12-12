#!/usr/bin/env python3
"""The COBOL source lines behind a proof's first difference (#10922): `java_cleanup.py prove` prints them.

    locate(sources, difference) -> ["COBOL sets it at CBACT01C.cbl:237 (1300-POPUL-ACCT-RECORD): MOVE ...", ...]

`sources` is [(program file, COPY directories)], the case's main program first; `difference` is
`java_cleanup.first_difference`'s dict. The lines are a STATIC lookup, read with the det translator's own parsers:
the statements that set the differing field (else an enclosing group or redefinition, else its declaration), the
DISPLAY that writes a differing line, the statements that abend, or the `EXEC CICS` statements of the differing event.
They are candidates: which one ran is not traced. A lookup that fails says why and never raises.
"""

from __future__ import annotations

import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # before gitgalaxy: a shared venv may hold another's

SHOWN = 3
TEXT_SHOWN = 100
# the keys of a CICS event that differ (equivalence_cics_compare): the statement that makes the event
EVENT_KEYS = {"map", "transid", "program", "text", "abcode", "queue", "data", "resp", "resp2", "item", "resource",
              "length", "area", "mapset", "millis", "channel", "options", "cursor", "commarea"}  # fmt: skip
PREFIXES = ("commarea.dto.", "commarea.", "screen.", "subfields.")
ABEND_PROGRAMS = {"CEE3ABD", "ILBOABN0"}
CICS_OUTPUTS = ("INTO|SET|RESP|RESP2|ABSTIME|DATE|TIME|YYMMDD|MMDDYY|DDMMYY|YYDDD|YYYYMMDD|MMDDYYYY|DDMMYYYY|"
                "YYYYDDD")  # fmt: skip


class Found(NamedTuple):
    stmt: Any
    paragraph: str
    file: str


class Program(NamedTuple):
    statements: list[Found]
    items: list[Any]  # every data item of the layout, flattened
    errors: list[str]


def _norm(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())


def _walk(body: list[Any]) -> Any:
    for s in body:
        yield s
        yield from _walk(s.body)
        yield from _walk(s.orelse)
        for _, inner in s.whens:
            yield from _walk(inner)
        for inner in s.phrases.values():
            yield from _walk(inner)


def _items(records: list[Any]) -> Any:
    for it in records:
        yield it
        yield from _items(it.children)


def _file_of(lines: list[Any], stmt: Any) -> str:
    """The file a statement is in: its line number is the file's own, so the line must also hold its first word."""
    word = (stmt.text.split() or [""])[0].upper()
    same = [ln for ln in lines if ln.line == stmt.line]
    hit = next((ln for ln in same if word in ln.text.upper()), same[0] if same else lines[0])
    return Path(hit.file).name


def _lines(path: Path, copy_dirs: list[Path]) -> list[Any]:
    """The program with its COPY members expanded. A member two directories hold is the first one's, as SYSLIB order
    decides it (the det port asks the scanned estate; this lookup has none)."""
    from gitgalaxy.tools.cobol_to_java.det import program as det_program
    from gitgalaxy.tools.cobol_to_java.det import source

    try:
        return source.program_lines(path, [*copy_dirs, det_program.C.COPY])
    except source.CopyAmbiguous:
        with tempfile.TemporaryDirectory() as merged:
            for f in (f for d in copy_dirs if d.is_dir() for f in sorted(d.iterdir()) if f.is_file()):
                if not (Path(merged) / f.name).exists():
                    shutil.copyfile(f, Path(merged) / f.name)
            return source.program_lines(path, [Path(merged), det_program.C.COPY])


def read_program(path: Path, copy_dirs: list[Path]) -> Program:
    from gitgalaxy.tools.cobol_to_java.det import layout, source, stmt

    statements: list[Found] = []
    items: list[Any] = []
    errors: list[str] = []
    try:
        lines = _lines(path, copy_dirs)
        units = [u.name for u in source.program_units(lines)] or [None]
    except Exception as e:  # any refusal of the reader: said, never raised
        return Program([], [], [f"{path.name}: {e}"])
    for name in units:
        try:
            unit = source.program_unit(lines, name)
        except Exception as e:
            errors.append(f"{path.name}: {e}")
            continue
        try:
            items += _items(layout.parse(unit))
        except Exception as e:
            errors.append(f"{path.name}: {e}")
        try:
            for p in stmt.parse(unit).paragraphs:
                statements += [Found(s, p.name, _file_of(unit, s)) for s in _walk(p.body)]
        except Exception as e:
            errors.append(f"{path.name}: {e}")
    return Program(statements, items, errors)


def _exec_outputs(text: str) -> list[str]:
    """The data names an EXEC block gives a value to."""
    if re.match(r"(?i)\s*EXEC\s+SQL\b", text):
        into = re.search(r"(?is)\bINTO\b(.*?)(\bFROM\b|\bWHERE\b|\bEND-EXEC\b|$)", text)
        if not into or re.match(r"(?i)\s*EXEC\s+SQL\s+INSERT\b", text):
            return []
        return [m.split(".")[-1] for m in re.findall(r":\s*([\w.-]+)", into.group(1))]
    if re.match(r"(?i)\s*EXEC\s+CICS\s+ASSIGN\b", text):
        return re.findall(r"\(\s*([\w-]+)", text)
    return re.findall(rf"(?i)(?<![\w-])(?:{CICS_OUTPUTS})\s*\(\s*([\w-]+)", text)


def _targets(s: Any) -> list[str]:
    """The names a statement gives a value to."""
    d, k = s.data, s.kind
    refs: list[Any] = []
    if k == "MOVE":
        refs = d.get("to", [])
    elif k in ("COMPUTE", "ARITH"):
        refs = [t[0] for t in [*d.get("targets", []), *d.get("giving", [])]] + [d.get("remainder")]
    elif k == "INITIALIZE":
        refs = d.get("refs", [])
    elif k.startswith("SET"):
        refs = [*d.get("targets", []), *d.get("conds", [])]
    elif k == "STRING":
        refs = [d.get("into"), d.get("pointer")]
    elif k == "UNSTRING":
        refs = [r for into in d.get("intos", []) for r in into] + [d.get("pointer"), d.get("tallying")]
    elif k in ("INSPECT", "ACCEPT"):
        refs = [d.get("target")]
    elif k in ("READ", "RETURN"):
        refs = [d.get("into")]
    elif k in ("WRITE", "REWRITE", "RELEASE") and d.get("from") is not None:
        refs = [d.get("record")]
    elif k == "CALL":
        refs = [op for mode, op in d.get("args", []) if mode == "REFERENCE"] + [d.get("returning")]
    elif k == "EXEC":
        return _exec_outputs(s.text)
    names = [r if isinstance(r, str) else getattr(r, "name", None) for r in refs]
    return [n for n in names if n]


def _writers(program: Program, names: set[str]) -> list[Found]:
    return [f for f in program.statements if names & {_norm(t) for t in _targets(f.stmt)}]


def _source_value(f: Found, value: Any) -> bool:
    """A MOVE of a literal equal to the value the COBOL run holds."""
    lit = getattr(f.stmt.data.get("from"), "value", None) if f.stmt.kind == "MOVE" else None
    if lit is None or value is None:
        return False
    return str(lit).rstrip() == str(value).rstrip()


def _around(program: Program, item: Any) -> list[Any]:
    """The groups that hold an item and the items that share its bytes by REDEFINES, nearest first."""
    out: list[Any] = []
    node = item
    while node is not None:
        shared = [
            x
            for x in program.items
            if x.parent is node.parent
            and x is not node
            and (_norm(x.redefines or "") == _norm(node.name) or _norm(node.redefines or "") == _norm(x.name))
        ]
        out += shared
        node = node.parent
        if node is not None:
            out.append(node)
    return out


def _show(verb: str, f: Found) -> str:
    text = " ".join(f.stmt.text.split())
    if len(text) > TEXT_SHOWN:
        text = text[:TEXT_SHOWN] + " ..."
    where = f" ({f.paragraph})" if f.paragraph != "(MAIN)" else ""
    return f"COBOL {verb} at {f.file}:{f.stmt.line}{where}: {text}"


def _capped(verb: str, found: list[Found]) -> list[str]:
    lines = list(dict.fromkeys(_show(verb, f) for f in found))
    more = len(lines) - SHOWN
    return lines[:SHOWN] + ([f"(+{more} more COBOL statements)"] if more > 0 else [])


def _of_field(programs: list[Program], name: str, names: set[str], value: Any) -> list[str]:
    direct: list[Found] = []
    for p in programs:
        conds = {_norm(c.name) for it in p.items if _norm(it.name) in names for c in it.conditions}
        direct += _writers(p, names | conds)
    if direct:
        return _capped("sets it", sorted(direct, key=lambda f: not _source_value(f, value)))
    for p in programs:
        for item in (it for it in p.items if _norm(it.name) in names):
            for other in _around(p, item):
                if other.name.upper() != "FILLER" and (hit := _writers(p, {_norm(other.name)})):
                    return _capped(f"sets {other.name}, which holds {name},", hit)
    for p in programs:
        for item in p.items:
            if _norm(item.name) in names and item.src_file:
                at = f"{Path(item.src_file).name}:{item.src_line}: {item.level:02d} {item.name}"
                return [f"COBOL declares it at {at} (no statement sets it by name)"]
    return []


def _displays(programs: list[Program], line: str) -> list[str]:
    scored: list[tuple[int, Found]] = []
    for p in programs:
        for f in p.statements:
            if f.stmt.kind != "DISPLAY":
                continue
            lits = [getattr(o, "value", None) for o in f.stmt.data.get("operands", [])]
            size = max((len(v.strip()) for v in lits if isinstance(v, str) and v.strip() in line), default=0)
            if size:
                scored.append((size, f))
    best = max((n for n, _ in scored), default=0)
    return _capped("displays it", [f for n, f in scored if n == best])


def _events(programs: list[Program], kind: str) -> list[str]:
    """The EXEC CICS statements of an event kind (`SEND-MAP`, `RETURN`, `WRITEQ-TS`)."""
    verb, *rest = str(kind).upper().split("-")
    of_verb = [f for p in programs for f in p.statements
               if f.stmt.kind == "EXEC" and re.match(rf"(?i)\s*EXEC\s+CICS\s+{re.escape(verb)}(?![\w-])", f.stmt.text)]  # fmt: skip
    exact = [f for f in of_verb if all(re.search(rf"(?i)(?<![\w-]){re.escape(w)}(?![\w-])", f.stmt.text) for w in rest)]
    return _capped("issues it", exact or of_verb)


def _abends(programs: list[Program]) -> list[str]:
    found = [
        f
        for p in programs
        for f in p.statements
        if (f.stmt.kind == "CALL" and f.stmt.data.get("program") in ABEND_PROGRAMS)
        or (f.stmt.kind == "EXEC" and re.match(r"(?i)\s*EXEC\s+CICS\s+ABEND\b", f.stmt.text))
    ]
    return _capped("abends", found)


def _lookup(programs: list[Program], diff: dict[str, Any]) -> list[str]:
    field, value = str(diff.get("field")), diff.get("cobol")
    if field == "(line)":
        return _displays(programs, str(value)) if value is not None else []
    if field == "ABEND":
        return _abends(programs)
    if field == "(event)":
        return _events(programs, value or diff.get("java") or "")
    if field.startswith("(") or field.upper().startswith("FILLER"):
        return []
    if field in EVENT_KEYS:
        return _events(programs, diff["kind"]) if diff.get("kind") else []
    if field.startswith("containers."):
        return _events(programs, "PUT-CONTAINER")
    name = re.sub(r"\([^)]*\)", "", field)
    screen = name.startswith(("screen.", "subfields."))
    for prefix in PREFIXES:
        name = name.removeprefix(prefix)
    name = name.split(".")[-1]
    names = {_norm(name)}
    if screen:  # a BMS field's symbolic map item is NAMEO
        names.add(_norm(name) + "O")
    return _of_field(programs, name, names, value)


def locate(sources: list[tuple[Path, list[Path]]], diff: dict[str, Any]) -> list[str]:
    """The lines to print under a failed verdict: what was found, or one line that says why nothing was."""
    field = str(diff.get("field"))
    if diff.get("where") == "build" or field.startswith(("(record", "(run", "(events", "(java", "FILLER")):
        return [f"COBOL line: not located (a {field.strip('()')} difference names no one field)"]
    try:
        programs = [read_program(path, dirs) for path, dirs in sources]
        found = _lookup(programs, diff)
    except Exception as e:  # the lookup is help for the reader; it never changes the verdict
        return [f"COBOL line: not located ({type(e).__name__}: {e})"]
    if found:
        return found
    errors = [e for p in programs for e in p.errors]
    return [f"COBOL line: not located ({errors[0][:200] if errors else 'no statement or declaration matches'})"]
