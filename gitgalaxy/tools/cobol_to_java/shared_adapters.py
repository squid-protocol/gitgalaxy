"""One adapter interface per external resource an estate's programs use, for the shared domain plan (#10923).

The translator's ports give every program its own interfaces, so `ACCTDAT` would get a different adapter in each.
This reads each program's statements for the files (SELECT ... ASSIGN), CICS files, TS / TD queues, Db2 tables,
programs (LINK / XCTL) and BMS maps (SEND MAP / RECEIVE MAP) they work on. Like the rest of the plan it is advice to the cleanup passes: no translation changes.

A resource a command names with a data item is taken from the item's VALUE only when nothing in the program writes
the item, its group or what redefines them; otherwise it is listed as unnamed, never guessed.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterator
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import cics as C
from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import source as S
from gitgalaxy.tools.cobol_to_java.det import stmt as T
from gitgalaxy.tools.cobol_to_java.det.gen import camel
from gitgalaxy.tools.cobol_to_java.det.ports import sql_name
from gitgalaxy.tools.cobol_to_java.det.program import file_control

PACKAGE = "domain.adapter"
# kind -> (the class name's suffix, what the plan calls the resource)
KINDS = {
    "file": ("File", "file (ASSIGN name)"),
    "cics-file": ("File", "CICS file"),
    "ts-queue": ("Queue", "CICS temporary storage queue"),
    "td-queue": ("Queue", "CICS transient data queue"),
    "table": ("Table", "Db2 table"),
    "program": ("Program", "CICS program"),
    "bms-map": ("Screen", "BMS map (MAPSET.MAP)"),
}
_FILE_COMMANDS = ("READ", "WRITE", "REWRITE", "DELETE", "STARTBR", "READNEXT", "READPREV", "RESETBR", "ENDBR", "UNLOCK")
_QUEUE_COMMANDS = ("WRITEQ", "READQ", "DELETEQ")
_PROGRAM_COMMANDS = ("LINK", "XCTL")
# the symbolic map area a map command uses when it names none: verb -> (the option naming one, the map name's suffix)
_MAP_AREAS = {"SEND": ("FROM", "O"), "RECEIVE": ("INTO", "I")}
# options whose argument a command only reads (a resource's name, or the data it sends)
_READ_ONLY = ("FILE", "DATASET", "QUEUE", "QNAME", "PROGRAM", "MAP", "MAPSET", "TRANSID", "FROM")
# statement kind -> the parts of it that receive data (None: any reference in it may)
_RECEIVES: dict[str, tuple[str, ...] | None] = {
    "MOVE": ("to",), "COMPUTE": ("targets",), "ARITH": ("targets", "giving", "remainder"), "INITIALIZE": ("refs",),
    "STRING": ("into", "pointer"), "UNSTRING": ("intos", "pointer"), "ACCEPT": ("target",), "READ": ("into",),
    "RETURN": ("into",), "INSPECT": None, "PERFORM": None, "SEARCH": None, "SET-TRUE": None, "SET-TO": None,
    "SET-BY": None, "SET-NULL": None, "SET-ADDRESS": None, "SET-POINTER": None,
}  # fmt: skip
_WORD = re.compile(r"[A-Z0-9][A-Z0-9-]*", re.I)
_QUOTED = re.compile(r"^(['\"])(.*)\1$", re.S)
_DATA_NAME = re.compile(r"^([A-Z0-9-]+)(?:\s+(?:OF|IN)\s+[A-Z0-9-]+)*$", re.I)
# one keyword per pattern, joined in code: a lazy span between two keywords is quadratic or worse on unclosed text
_SQL_EDGE = re.compile(r"\bEXEC\s+SQL\b|\bEND-EXEC\b", re.I)
_DECLARE = re.compile(r"\A\s*DECLARE\s+([A-Z0-9_$#@-]+)\s", re.I)
_CURSOR_WORD = re.compile(r"\bCURSOR\b", re.I)
_FOR_WORD = re.compile(r"\bFOR\b", re.I)
_EXEC_CICS = re.compile(r"\A\s*EXEC\s+CICS\b", re.I)
_EXEC_SQL = re.compile(r"\A\s*EXEC\s+SQL\b", re.I)
_EXEC_DLI = re.compile(r"\A\s*EXEC\s+DLI\b", re.I)
_DLI_AREA = re.compile(r"\b(?:INTO|FROM)\s*\(([^()]*)\)", re.I)
# the CICS options naming a block of data the command takes or gives
_CICS_AREAS = ("INTO", "FROM", "COMMAREA")
# IBM's DL/I calls: (function, PCB or AIB, I/O area, SSA ...)
_DLI_CALLS = ("CBLTDLI", "AIBTDLI")
_HOST = re.compile(r":\s*([A-Z0-9][A-Z0-9-]*)", re.I)


def _refs(value: Any) -> list[str]:
    """Every data name referenced anywhere inside a statement's part."""
    if isinstance(value, E.Ref):
        return [value.name.upper(), *_refs(value.subscripts)]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        return [n for v in value for n in _refs(v)]
    if dataclasses.is_dataclass(value):
        return [n for f in dataclasses.fields(value) for n in _refs(getattr(value, f.name))]
    return []


def _written(statements: list) -> set[str]:
    """The names some statement may write (a statement the translator does not model may write any it names)."""
    out: set[str] = set()
    for s in statements:
        if s.kind == "EXEC":
            if _EXEC_CICS.match(s.text):
                try:
                    opts = C.parse_exec(s.text)[1]
                except C.CicsError:
                    out.update(w.upper() for w in _WORD.findall(s.text))
                    continue
                for option, arg in opts.items():
                    if arg and option not in _READ_ONLY:
                        out.update(w.upper() for w in _WORD.findall(arg))
            else:
                out.update(h.upper() for h in _HOST.findall(s.text))
        elif s.kind == "HOLE":
            if not s.text.upper().startswith("DELETE "):
                out.update(w.upper() for w in _WORD.findall(s.text))
        elif s.kind == "CALL":
            out.update(_refs([a for mode, a in s.data.get("args") or [] if mode not in ("CONTENT", "VALUE")]))
            out.update(_refs(s.data.get("returning")))
        elif s.kind in _RECEIVES:
            keys = _RECEIVES[s.kind]
            out.update(_refs(s.data if keys is None else [s.data.get(k) for k in keys]))
    return out


def _passed(statement: Any) -> list[str]:
    """The data names a statement passes as one I/O area: any CICS command's INTO, FROM and COMMAREA, EXEC DLI's INTO
    and FROM, and the I/O area of a DL/I call. A map command's area is its symbolic map, shipped with the map; a PCB
    and an SSA are no areas."""
    texts: list[str] = []
    if statement.kind == "EXEC" and _EXEC_CICS.match(statement.text):
        try:
            words, opts = C.parse_exec(statement.text)
        except C.CicsError:
            return []
        if not words or (words[0] in _MAP_AREAS and opts.get("MAP")):
            return []
        texts = [opts.get(option) or "" for option in _CICS_AREAS]
    elif statement.kind == "EXEC" and _EXEC_DLI.match(statement.text):
        texts = _DLI_AREA.findall(statement.text)
    elif statement.kind == "CALL" and statement.data.get("program") in _DLI_CALLS:
        area = [a for _, a in statement.data.get("args") or []][2:3]
        return [a.name.upper() for a in area if isinstance(a, E.Ref)]
    return [m.group(1).upper() for text in texts if (m := _DATA_NAME.match(text.strip()))]


class _Program:
    """One program's data, to say what a resource name stands for and which record an area is."""

    def __init__(self, records: list, statements: list) -> None:
        self.records = records
        self.items: dict[str, list] = {}
        self.owner: dict[str, str] = {}  # condition name -> its item
        for record in records:
            for item in record.walk():
                self.items.setdefault(item.name.upper(), []).append(item)
                for condition in item.conditions:
                    self.owner[condition.name.upper()] = item.name.upper()
        written = _written(statements)
        self.written = written | {self.owner[n] for n in written if n in self.owner}

    def _overlaid(self, item: Any) -> set[str]:
        """The names whose writing changes `item`: itself, its groups, its parts, and what redefines any of them."""
        names = {i.name.upper() for i in item.walk()}
        node = item
        while node is not None:
            names.add(node.name.upper())
            beside = node.parent.children if node.parent is not None else self.records
            for other in beside:
                if (other.redefines or "").upper() == node.name.upper() or (
                    node.redefines or ""
                ).upper() == other.name.upper():
                    names.update(i.name.upper() for i in other.walk())
            node = node.parent
        return names

    def group(self, name: str) -> Any:
        """The one group item `name`, when it can be a record of its own: else None."""
        found = self.items.get(name) or []
        it = found[0] if len(found) == 1 else None
        if it is None or not it.children or it.conditions or (it.occurs or 1) > 1 or it.occurs_min is not None:
            return None
        return it

    def constant(self, name: str) -> str | None:
        """The one value the item `name` always holds, else None."""
        found = self.items.get(name.upper()) or []
        if len(found) != 1 or found[0].children or len(found[0].values) != 1:
            return None
        value = found[0].values[0]
        if value[0] != "lit" or self._overlaid(found[0]) & self.written:
            return None
        return str(value[1]).rstrip() or None

    def map_use(self, words: list[str], opts: dict) -> tuple[str | None, str, tuple[str, ...]]:
        """(MAPSET.MAP or None, what it is or what could not be read, its area) of a SEND MAP / RECEIVE MAP."""
        option, suffix = _MAP_AREAS[words[0]]
        named = opts.get("MAP") or ""
        mapset = opts.get("MAPSET") or named  # IBM: MAPSET defaults to the map's name
        name, group = self.resource(named), self.resource(mapset)
        explicit = _DATA_NAME.match((opts.get(option) or "").strip())
        if explicit:
            areas: tuple[str, ...] = (explicit.group(1).upper(),)
        else:  # IBM's default, the symbolic map, when the program declares it and the command sends data
            default = f"{name}{suffix}".upper() if name else ""
            sends = option not in opts and "MAPONLY" not in opts
            areas = (default,) if sends and default in self.items else ()
        if name and group:
            return f"{group}.{name}", "", areas
        return None, " ".join((mapset if name else named).split()).upper(), areas

    def resource(self, argument: str) -> str | None:
        """The resource a command's argument names: a literal, or a data item that only ever holds one."""
        text = argument.strip()
        literal = _QUOTED.match(text)
        if literal:
            return literal.group(2).rstrip() or None
        name = _DATA_NAME.match(text)
        return self.constant(name.group(1)) if name else None


def _sql_blocks(text: str) -> Iterator[str]:
    """What lies between each EXEC SQL and the next END-EXEC."""
    start = None
    for edge in _SQL_EDGE.finditer(text):
        if edge.group(0).upper() != "END-EXEC":
            start = edge.end() if start is None else start
        elif start is not None:
            yield text[start : edge.start()]
            start = None


def _cursor(block: str) -> tuple[str, str] | None:
    """(cursor name, its query) when `block` is a DECLARE ... CURSOR ... FOR."""
    head = _DECLARE.match(block)
    if not head:
        return None
    rest = block[head.end() :]
    cursor = _CURSOR_WORD.search(rest)
    if not cursor or "'" in rest[: cursor.start()] or '"' in rest[: cursor.start()]:
        return None
    query = _FOR_WORD.search(rest, cursor.end())
    return (head.group(1).upper(), rest[query.end() :]) if query else None


def _cursor_tables(lines: list) -> dict[str, str]:
    out: dict[str, str] = {}
    for block in _sql_blocks("\n".join(ln.text for ln in lines)):
        found = _cursor(block)
        if found:
            table = sql_name("SELECT " + found[1].replace("SELECT", " ", 1))[1]
            if table:
                out[found[0]] = table
    return out


def scan(lines: list[S.Line], records: list[L.Item]) -> dict:
    """What one program (its expanded `lines` and `records`) does to external resources: `uses` as
    (kind, resource, verb, areas), `unnamed` as (command, data name or argument), `keys` as (kind, resource or None,
    verb, key name) from RIDFLD and RECORD KEY, `key_groups`: key name -> its item, where the key is a group, and
    `area_groups`: the same for the areas, those of a command that is no adapter's operation too (`_passed`)."""
    statements = [s for p in T.parse(lines).paragraphs for s in T.walk(p.body)]
    program = _Program(records, statements)
    files = {f["select"]: f for f in file_control(lines)}
    selects = {name: f["assign"] for name, f in files.items()}
    cursors = _cursor_tables(lines)
    uses: list[tuple[str, str, str, tuple[str, ...]]] = []
    unnamed: list[tuple[str, str]] = []
    keys: list[tuple[str, str | None, str, str]] = []

    def keyed(kind: str, resource: str | None, verb: str, argument: str) -> None:
        name = _DATA_NAME.match(argument.strip())
        if name:
            keys.append((kind, resource, verb, name.group(1).upper()))

    def fd_records(select: str) -> list[str]:
        return [r.name.upper() for r in records if r.section == "FILE" and (r.fd or "").upper() == select]

    def native(select: str, verb: str, areas: tuple[str, ...] = (), key: Any = None) -> None:
        if select not in selects:  # a sort file, or a name no SELECT declares
            return
        assign = selects[select]
        resource = program.constant(assign) if assign in program.items else assign
        if resource:
            uses.append(("file", resource, verb, areas))
        else:
            unnamed.append((f"{verb} {select}", assign))
        if verb in ("READ", "START", "DELETE"):  # by key: the phrase's, else the RECORD KEY (RELATIVE KEY is no record)
            named = [key.name] if key else [" ".join(files[select]["record_key"] or [])]
            if files[select]["organization"] == "INDEXED":
                keyed("file", resource, verb, named[0])

    def of_record(ref: Any) -> str | None:
        for item in program.items.get(ref.name.upper()) or []:
            if item.section == "FILE" and item.fd:
                return str(item.fd).upper()
        return None

    for s in statements:
        d = s.data
        if s.kind == "OPEN":
            for _, name in d["files"]:
                native(name, "OPEN")
        elif s.kind == "CLOSE":
            for name in d["files"]:
                native(name, "CLOSE")
        elif s.kind == "READ":
            into = (d["into"].name.upper(),) if d.get("into") else tuple(fd_records(d["file"]))
            native(d["file"], "READ NEXT" if d.get("next") else "READ", into, d.get("key"))
        elif s.kind in ("WRITE", "REWRITE"):
            select = of_record(d["record"])
            source = d.get("from")
            area = source.name if isinstance(source, E.Ref) else d["record"].name
            if select:
                native(select, s.kind, (area.upper(),))
        elif s.kind == "START":
            native(d["file"], "START", key=d.get("key"))
        elif s.kind == "DELETE":
            native(d["file"], "DELETE")
        elif s.kind == "HOLE" and s.text.upper().startswith("DELETE "):
            native(s.text.split()[1].rstrip(".").upper(), "DELETE")
        elif s.kind == "EXEC" and _EXEC_CICS.match(s.text):
            try:
                words, opts = C.parse_exec(s.text)
            except C.CicsError:
                unnamed.append(("EXEC CICS", "a command that could not be read"))
                continue
            if not words:
                continue
            option: str | None
            if words[0] in _MAP_AREAS and opts.get("MAP"):
                verb = f"{words[0]} MAP"
                resource, missing, areas = program.map_use(words, opts)
                if resource:
                    uses.append(("bms-map", resource, verb, areas))
                else:
                    unnamed.append((verb, missing))
                continue
            if words[0] in _FILE_COMMANDS:
                option, kind = next((o for o in ("FILE", "DATASET") if o in opts), None), "cics-file"
                verb = "READ UPDATE" if words[0] == "READ" and "UPDATE" in opts else words[0]
            elif words[0] in _QUEUE_COMMANDS:
                option = next((o for o in ("QUEUE", "QNAME") if o in opts), None)
                kind = "td-queue" if C.command_key(words, opts).endswith(" TD") else "ts-queue"
                verb = words[0]
            elif words[0] in _PROGRAM_COMMANDS:
                option, kind, verb = "PROGRAM", "program", words[0]
            else:
                continue
            argument = opts.get(option) if option else None
            if not argument:
                continue
            resource = program.resource(argument)
            if kind == "cics-file":
                keyed(kind, resource, verb, opts.get("RIDFLD") or "")
            areas = tuple(
                m.group(1).upper() for k in _CICS_AREAS if (m := _DATA_NAME.match((opts.get(k) or "").strip()))
            )
            if resource:
                uses.append((kind, resource, verb, areas))
            else:
                unnamed.append((f"{verb} {option}", " ".join(argument.split()).upper()))
        elif s.kind == "EXEC" and _EXEC_SQL.match(s.text):
            verb, target = sql_name(s.text)
            if verb in ("OPEN", "FETCH", "CLOSE"):
                table = cursors.get(target or "")
                if not table:
                    unnamed.append((f"SQL {verb}", target or "a cursor"))
            elif verb in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                table = None if target == "SYSDUMMY1" else target
            else:
                continue
            if table:
                uses.append(("table", table, verb, tuple(h.upper() for h in _HOST.findall(s.text))))
    groups = {name: it for *_, name in keys if (it := program.group(name)) is not None}
    # a map's areas are its symbolic map, shipped with it
    named = {area for kind, _, _, areas in uses if kind != "bms-map" for area in areas}
    named.update(name for s in statements for name in _passed(s))
    whole = {name: it for name in sorted(named) if (it := program.group(name)) is not None}
    return {"uses": uses, "unnamed": unnamed, "keys": keys, "key_groups": groups, "area_groups": whole}


def _named(found: set[tuple[str, str]]) -> list[dict]:
    return [{"cobol": c} | ({"record": r} if r else {}) for c, r in sorted(found)]


def plan_adapters(
    scans: dict[str, dict],
    records: list[dict],
    name_class: Callable[[str, str, str], str],
    units: dict[tuple[str, str], str] | None = None,
) -> list[dict]:
    """The adapters of the programs' `scans`. An area that is a record of the plan carries its class.
    `name_class(id, resource, suffix)` gives the adapter's Java name. `units`: (program, group name) -> the class of a
    program's group that wraps one record, or of a key or area group."""
    classes: dict[tuple[str, str], str] = {}
    for r in records:
        for program in r["programs"]:
            for cobol in (r["cobol"], *r["aliases"]):
                classes.setdefault((program, cobol), r["java"])
    for place, java in (units or {}).items():
        classes.setdefault(place, java)  # a record's own name wins
    found: dict[tuple[str, str], dict[str, dict]] = {}
    for program, result in scans.items():
        for kind, resource, verb, areas in result["uses"]:
            op = found.setdefault((kind, resource), {}).setdefault(
                verb, {"programs": set(), "areas": set(), "keys": set()}
            )
            op["programs"].add(program)
            for name in (k for *use, k in result["keys"] if use == [kind, resource, verb]):
                record = classes.get((program, name)) if name in result["key_groups"] else None
                op["keys"].add((name, record or ""))
            for area in areas:
                record = classes.get((program, area))
                if record or kind != "table":  # a column's host variable is no area
                    op["areas"].add((area, record or ""))
    adapters = []
    for (kind, resource), ops in sorted(found.items()):
        key = f"{kind}#{resource}"
        operations: list[dict[str, Any]] = [
            {"java": camel(verb.replace(" ", "-")), "verb": verb, "programs": sorted(op["programs"]),
             "areas": _named(op["areas"])} | ({"keys": _named(op["keys"])} if op["keys"] else {})
            for verb, op in sorted(ops.items())
        ]  # fmt: skip
        programs = sorted({p for op in operations for p in op["programs"]})
        # a mapset holding the one map of its own name is named once
        label = ".".join(dict.fromkeys(resource.split("."))) if kind == "bms-map" else resource
        adapters.append({"id": key, "kind": kind, "resource": resource,
                         "java": name_class(key, label, KINDS[kind][0]), "package": PACKAGE,
                         "operations": operations, "programs": programs, "shared": len(programs) > 1})  # fmt: skip
    return adapters
