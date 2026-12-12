"""The must-not-change contract of a deterministic port (#10921, epic #10900).

An LLM cleanup of the det Java (#10920) may rewrite freely but must keep what the equivalence cases compare. This
module derives the part of that contract the translator and the COBOL source already state:

- ``entry_points``: the service's public method signatures (``runTask``, ``handleLink``, ``runBatch``, ...);
- ``records``: the LINKAGE records the idiomatic passes made (name, COBOL layout offsets and lengths);
- ``effects``: every external effect in the COBOL source, each with its line: EXEC CICS commands with their options,
  EXEC SQL statements with their host variables, FILE-CONTROL files, and DISPLAY (SYSOUT);
- ``quirks``: byte-exact behaviour the port reproduces on purpose, from a curated file, each with its COBOL line and a
  case that compares it. A quirk whose quoted line no longer matches the source is refused by name;
- ``rulings``: the owner rulings that apply to the program, from a register;
- ``host_variables``: the declaration of each SQL host variable, as the translator resolved it (``det.sql``);
- ``dtos``: the COMMAREA and facade DTOs the service names, with their nested parts, laid out as the translator reads
  them (IBM's offsets; ``det.cics``). A DTO the translator cannot lay out is listed with the reason.

The output is deterministic: the same inputs give the same JSON text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import companions as COMP
from gitgalaxy.tools.cobol_to_java.det.cics import Dto, Generated, parse_exec

SCHEMA_VERSION = 3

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


def curated(quirks: dict, rulings: dict, corpus: str, rel_source: str, source: str) -> tuple[list, list]:
    """The quirks and rulings of one program. `quirks` and `rulings` are the curated files' parsed JSON, `rel_source` the
    program's path inside `corpus`, `source` its COBOL text. Raises ValueError for a quirk whose quoted text is not on
    its line, or that names a ruling the register does not have."""
    register = {r["id"]: r for r in rulings.get("rulings", ())}
    lines = [" ".join(body.split()) for body in _code_text(source)[0].split("\n")]
    found: list[dict[str, Any]] = []
    for q in quirks.get("quirks", ()):
        for site in q["sites"]:
            if (site["corpus"], site["source"]) != (corpus, rel_source):
                continue
            n = site["line"]
            if not 0 < n <= len(lines) or " ".join(site["text"].split()) != lines[n - 1]:
                raise ValueError(f"quirk {q['id']}: {rel_source} line {n} does not read {site['text']!r}")
            unknown = [r for r in q["rulings"] if r not in register]
            if unknown:
                raise ValueError(f"quirk {q['id']}: no such ruling: {', '.join(unknown)}")
            found.append({"id": q["id"], "title": q["title"], "keep": q["keep"], "rulings": q["rulings"],
                          "line": n, "text": site["text"], "case": site["case"], "witness": site["witness"]})  # fmt: skip
    found.sort(key=lambda f: (f["line"], f["id"]))
    return found, [r for r in register.values() if r.get("corpus") in (None, corpus)]


def _dto_entry(d: Dto) -> dict[str, Any]:
    return {
        "dto": d.cls,
        "record_bytes": d.record,
        "occurs_fields_once": d.occurs,
        "properties": [
            {
                "name": x.var,
                "cobol": x.cobol,
                "pic": x.pic,
                "usage": x.usage,
                "offset": x.offset,
                "bytes": x.size,
                "occurs": x.occurs,
            }
            for x in d.leaves
        ],
        "parts": [{"name": var, "dto": part.cls, "offset": off} for var, part, off in d.parts],
    }


def dto_layouts(project: Path, java: str) -> list[dict[str, Any]]:
    """The layouts of every ``dto/contract`` class of the generated `project` that the service text `java` names, nested
    parts included."""
    gen = Generated(project, "")  # (no stub: only its DTO reader is used)
    have = {p.stem for p in gen.java.rglob("dto/contract/*.java")}
    todo = sorted(have & set(re.findall(r"\b[A-Z]\w*", java)))
    out: dict[str, dict[str, Any]] = {}
    while todo:
        cls = todo.pop()
        if cls in out:
            continue
        try:
            d = gen.dto(cls)
        except Exception as e:  # refused by the translator's reader: named, so the cleanup leaves it alone
            out[cls] = {"dto": cls, "refused": str(e)}
            continue
        out[cls] = _dto_entry(d)
        todo += [part.cls for _, part, _ in d.parts]
    return [out[cls] for cls in sorted(out)]


def build_contract(
    service: str,
    java: str,
    source: str,
    source_name: str,
    record_layouts: tuple = (),
    quirks: list | tuple = (),
    rulings: list | tuple = (),
    host_variables: list | tuple = (),
    dtos: list | tuple = (),
) -> dict:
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
        "host_variables": list(host_variables),
        "dtos": list(dtos),
        "quirks": list(quirks),
        "rulings": list(rulings),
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


def _ruling_line(date: str, ruling: str, issue: int | None = None, **entry: Any) -> str:
    """One register entry, its fields named so an entry with a missing one is refused."""
    return f"- `{entry['id']}` ({date}{f', #{issue}' if issue else ''}): {ruling}"


def _host_text(h: dict[str, Any]) -> str:
    if "unresolved" in h:
        return f"not resolved ({h['unresolved']})"
    times = f", OCCURS {h['occurs']}" if h["occurs"] > 1 else ""
    if h["category"] == "VARCHAR":
        return f"VARCHAR, text up to {h['text_bytes']} bytes ({h['bytes']} bytes with its length){times}"
    if h["category"] == "GROUP":
        members = "; ".join(f"`{m['name']}` {_host_text(m)}" for m in h["members"])
        return f"host structure, {h['bytes']} bytes{times}: {members}"
    pic = f"PIC {h['pic']} {h['usage']}" if h.get("pic") else h["usage"]
    return f"{pic}, {h['bytes']} bytes{times}"


def _dto_lines(d: dict[str, Any]) -> list[str]:
    if "refused" in d:
        return [f"- `{d['dto']}`: not laid out ({d['refused']}); keep it as is"]
    record = f"record of {d['record_bytes']} bytes" if d["record_bytes"] else "record length not stated"
    once = "; fields inside an OCCURS group are listed once" if d["occurs_fields_once"] else ""
    out = [f"- `{d['dto']}` ({record}{once})"]
    for x in d["properties"]:
        pic = f"PIC {x['pic']} {x['usage']}" if x["pic"] else x["usage"]
        times = f", {x['occurs']} times" if x["occurs"] > 1 else ""
        out.append(f"  - `{x['name']}` = `{x['cobol']}` {pic} at offset {x['offset']}, {x['bytes']} bytes{times}")
    out += [f"  - `{p['name']}` is `{p['dto']}` at offset {p['offset']}" for p in d["parts"]]
    return out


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
    out += ["", "## SQL host variables", ""]
    for h in contract["host_variables"]:
        indicator = f" (indicator {', '.join(h['indicators'])})" if h["indicators"] else ""
        out.append(f"- `{h['name']}`{indicator}: {_host_text(h)}")
    if not contract["host_variables"]:
        out.append("- none")
    out += ["", "## Facade and COMMAREA DTOs (IBM offsets)", ""]
    for d in contract["dtos"]:
        out += _dto_lines(d)
    if not contract["dtos"]:
        out.append("- none")
    out += ["", "## Byte-exact quirks (reproduced on purpose)", ""]
    for q in contract["quirks"]:
        out.append(f"- line {q['line']}: {q['title']}. `{q['text']}`. {q['keep']} (compared by case `{q['case']}`, "
                   f"`{q['witness']}`)")  # fmt: skip
    if not contract["quirks"]:
        out.append("- none curated")
    out += ["", "## Owner rulings", ""]
    out += [_ruling_line(**r) for r in contract["rulings"]]
    if not contract["rulings"]:
        out.append("- none")
    return "\n".join(out) + "\n"
