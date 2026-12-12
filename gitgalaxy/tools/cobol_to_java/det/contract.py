"""The must-not-change contract of a deterministic port (#10921, epic #10900).

An LLM cleanup of the det Java (#10920) may rewrite freely but must keep what the equivalence cases compare. This
module derives the part of that contract the translator and the COBOL source already state:

- ``entry_points``: the service's public method signatures (``runTask``, ``handleLink``, ``runBatch``, ...);
- ``records``: the LINKAGE records the idiomatic passes made (name, COBOL layout offsets and lengths);
- ``effects``: every external effect in the COBOL source, each with its line: EXEC CICS commands with their options,
  EXEC SQL statements with their host variables, FILE-CONTROL files, and DISPLAY (SYSOUT).

Not yet here (remaining slices of #10921): byte-exact quirks with their COBOL line, owner rulings, SQL host-variable
widths. The output is deterministic: the same inputs give the same JSON text.
"""

from __future__ import annotations

import json
import re
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import companions as COMP
from gitgalaxy.tools.cobol_to_java.det.cics import parse_exec

SCHEMA_VERSION = 1

# CICS options whose value the equivalence cases compare (what is sent, where, and under which condition code)
CICS_KEY_OPTIONS = ("PROGRAM", "TRANSID", "LENGTH", "COMMAREA", "FILE", "DATASET", "RIDFLD", "FROM", "INTO",
                    "QUEUE", "QNAME", "ITEM", "ABCODE", "CHANNEL", "CONTAINER", "MAP", "MAPSET", "RESP")  # fmt: skip

_EXEC = re.compile(r"\bEXEC\s+(CICS|SQL)\b(.*?)\bEND-EXEC\b", re.I | re.S)
_SELECT = re.compile(
    r"(?<![A-Z0-9-])SELECT\s+(?:OPTIONAL\s+)?([A-Z0-9-]+)\s+ASSIGN\s+(?:TO\s+)?(\S+?)\s*(?:\.|\s)", re.I
)
_ORG = re.compile(r"\bORGANIZATION\s+(?:IS\s+)?([A-Z-]+)", re.I)
_DISPLAY = re.compile(r"(?<![A-Z0-9-])DISPLAY(?![A-Z0-9-])(.*)", re.I)
_HOST = re.compile(r":([A-Za-z][A-Za-z0-9-]*)")


def _code_text(source: str) -> tuple[str, list[int]]:
    """Fixed-format source as one text of columns 8-72 (comment lines blank), with the offset of each line start, so a
    match position maps back to its source line."""
    out: list[str] = []
    starts: list[int] = []
    pos = 0
    for raw in source.splitlines():
        indicator = raw[6:7]
        body = "" if indicator in ("*", "/") else raw[7:72]
        body = body.split("*>")[0]
        starts.append(pos)
        out.append(body)
        pos += len(body) + 1
    return "\n".join(out), starts


def _line_of(starts: list[int], pos: int) -> int:
    lo, hi = 0, len(starts)
    while lo < hi - 1:
        mid = (lo + hi) // 2
        if starts[mid] <= pos:
            lo = mid
        else:
            hi = mid
    return lo + 1


def _cics_effect(line: int, body: str) -> dict[str, Any]:
    text = "EXEC CICS " + " ".join(body.split()) + " END-EXEC"
    try:
        words, opts = parse_exec(text)
    except Exception as e:  # an unreadable command is still an effect the cleanup must not lose
        return {"kind": "cics", "line": line, "verb": None, "unparsed": f"{type(e).__name__}", "text": text}
    return {
        "kind": "cics",
        "line": line,
        "verb": " ".join(words),
        "options": {k: opts[k] for k in sorted(opts)},
        "compared": [k for k in CICS_KEY_OPTIONS if k in opts],
    }


def _sql_effect(line: int, body: str) -> dict[str, Any]:
    stmt = " ".join(body.split())
    words = stmt.split()
    return {
        "kind": "sql",
        "line": line,
        "statement": words[0].upper() if words else "",
        "text": stmt,
        "host_variables": list(dict.fromkeys(_HOST.findall(stmt))),
    }


def source_effects(source: str) -> list[dict[str, Any]]:
    """Every external effect in a COBOL source text, in source order."""
    text, starts = _code_text(source)
    effects: list[dict[str, Any]] = []
    masked = list(text)
    for m in _EXEC.finditer(text):
        line = _line_of(starts, m.start())
        body = m.group(2)
        effects.append(_cics_effect(line, body) if m.group(1).upper() == "CICS" else _sql_effect(line, body))
        for i in range(m.start(), m.end()):  # no DISPLAY / SELECT inside an EXEC block is a COBOL statement
            if masked[i] != "\n":
                masked[i] = " "
    rest = "".join(masked)
    for m in _SELECT.finditer(rest):
        org = _ORG.search(rest[m.end() : m.end() + 400].split(" SELECT ")[0])
        effects.append({"kind": "file", "line": _line_of(starts, m.start()), "select": m.group(1).upper(),
                        "assign": m.group(2).strip("'\".").upper(),
                        "organization": org.group(1).upper() if org else "SEQUENTIAL"})  # fmt: skip
    for m in _DISPLAY.finditer(rest):
        operand = " ".join(m.group(1).split()).rstrip(".")
        effects.append({"kind": "sysout", "line": _line_of(starts, m.start()), "operand": operand[:120]})
    effects.sort(key=lambda e: (e["line"], e["kind"]))
    return effects


def build_contract(service: str, java: str, source: str, source_name: str, record_layouts: tuple = ()) -> dict:
    """The contract of one translated program: `java` is its service class text, `source` its COBOL text."""
    records = [
        {
            "type": r.type_name,
            "cobol": r.cobol_name,
            "section": r.section,
            "length": r.length,
            "fields": [{"name": f.name, "kind": f.kind, "offset": f.offset, "length": f.length} for f in r.fields],
        }
        for r in record_layouts
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "service": service,
        "source": source_name,
        "entry_points": COMP._public_entry_signatures(service, java),
        "records": records,
        "effects": source_effects(source),
    }


def to_json(contract: dict) -> str:
    return json.dumps(contract, indent=2, sort_keys=True) + "\n"


def _effect_line(e: dict[str, Any]) -> str:
    where = f"line {e['line']}"
    if e["kind"] == "cics":
        if e.get("verb") is None:
            return f"- {where}: CICS (unparsed, keep as is): `{e['text']}`"
        opts = ", ".join(f"{k}({e['options'][k]})" if e["options"][k] is not None else k for k in e["options"])
        return f"- {where}: CICS `{e['verb']}` {opts}".rstrip()
    if e["kind"] == "sql":
        hv = ", ".join(e["host_variables"]) or "none"
        return f"- {where}: SQL {e['statement']}: `{e['text']}` (host variables: {hv})"
    if e["kind"] == "file":
        return f"- {where}: file `{e['select']}` assigned to `{e['assign']}`, {e['organization']}"
    return f"- {where}: SYSOUT `DISPLAY {e['operand']}`"


def render_markdown(contract: dict) -> str:
    """A short summary a cleanup brief can include."""
    out = [
        f"# Must-not-change contract: {contract['service']}",
        "",
        (
            f"Source: `{contract['source']}`. A cleanup keeps every item below exactly; the machine-readable form "
            f"is `{contract['service']}.json`."
        ),
        "",
        "## Public entry points",
        "",
    ]
    out += [f"- `{s}`" for s in contract["entry_points"]] or ["- none"]
    out += ["", "## Records (COBOL layout)", ""]
    for r in contract["records"]:
        out.append(f"- `{r['type']}` = COBOL `{r['cobol']}` ({r['section']}), {r['length']} bytes, "
                   f"{len(r['fields'])} fields")  # fmt: skip
    if not contract["records"]:
        out.append("- none")
    out += ["", "## External effects (compared by the equivalence cases)", ""]
    out += [_effect_line(e) for e in contract["effects"]] or ["- none"]
    return "\n".join(out) + "\n"
