"""#10900: a plain record class for each sequential file of the estate.

The class has a typed field per named item of the record and the codec the VSAM entities have (`fromRecord` / `toRecord`),
so a batch program reads rows, not offsets. One class per record layout: programs that share a layout share the class, and a
record an entity already has gets none. A file whose record names fewer than two fields (a report line, a card image) gets
none either: its bytes are text the program builds.

A table is a `List`: of values for an item that OCCURS, of a nested row class for a group that OCCURS."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import ClassNames, TraceLog, java_identifier, java_path
from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base
from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import (
    ENTITY_SUBPACKAGE,
    Field,
    RepositoryForge,
    Store,
    _codec_get,
    _codec_kind,
    _codec_put,
    _detail,
    _signature,
)
from gitgalaxy.tools.cobol_to_java.cobol_to_java_spring_forge import _accessors, _declared_fields

SEQUENTIAL_SUBPACKAGE = "entity.sequential"


@dataclass
class SequentialRecord:
    name: str  # the Java class
    record: str
    file: str
    layout: dict
    users: list[dict] = field(default_factory=list)  # the sequential_files facts that use it


@dataclass
class Member:
    java: str
    offset: int  # from the start of the row it is in
    item: Field | None = None  # a scalar, or the element of an item that OCCURS
    rows: Rows | None = None  # a group that OCCURS
    times: int = 0  # 0: not a table
    stride: int = 0


class Rows:
    """The members of a record, or of one row of a group that OCCURS: declarations, and the codec over `rec` from `at`."""

    def __init__(self, cls: str, fields: list[Field], tables: list[list[dict]], start: int, dbcs: str | None,
                 outer: frozenset[str] = frozenset()) -> None:  # fmt: skip
        self.top = not outer
        self.cls, self.dbcs, self.members = cls, dbcs, list[Member]()
        outer |= {cls}
        taken = {f.java for f in fields}
        at = 0
        while at < len(fields):
            f = fields[at]
            if not tables[at]:
                one = replace(f, bytes=f.bytes // f.occurs, occurs=None) if f.occurs else f
                self.members.append(Member(f.java, f.offset - start, one, None, f.occurs or 0, one.bytes))
                at += 1
                continue
            table, end = tables[at][0], at
            while end < len(fields) and tables[end][:1] == [table]:
                end += 1
            filler = (table["name"] or "FILLER").upper() == "FILLER"
            base = "rows" if filler else java_identifier(table["name"])
            java = base
            while java in taken:
                java += "Rows"
            taken.add(java)
            name = "Row" if filler else java_class_base(table["name"])
            while name in outer:
                name += "Row"
            outer |= {name}
            row = Rows(name, fields[at:end], [t[1:] for t in tables[at:end]], table["offset"], dbcs, outer)
            self.members.append(Member(java, table["offset"] - start, None, row, table["times"], table["stride"]))
            at = end

    def declared(self) -> list[str]:
        out = []
        for m in self.members:
            if m.rows:
                out += [f"    // {m.rows.cls} OCCURS {m.times} TIMES, {m.stride} bytes each, from offset {m.offset}",
                        f"    private List<{m.rows.cls}> {m.java} = new ArrayList<>();\n"]  # fmt: skip
            elif m.item and m.times:
                what = f"{m.item.cobol}: {m.item.described} OCCURS {m.times} TIMES, {m.stride} bytes each"
                out += [f"    // {what}, from offset {m.offset}",
                        f"    private List<{m.item.jtype}> {m.java} = new ArrayList<>();\n"]  # fmt: skip
            elif m.item:
                out += [f"    // {m.item.cobol}: {m.item.described}, offset {m.offset}, {m.item.bytes} bytes",
                        f"    private {m.item.jtype} {m.java};\n"]  # fmt: skip
        return out

    def _place(self, m: Member) -> str:
        """Where `m` starts: its offset in the record, or in the row that starts `at`."""
        return str(m.offset) if self.top else f"at + {m.offset}" if m.offset else "at"

    def _read(self, into: str) -> list[str]:
        out = []
        for m in self.members:
            place = self._place(m)
            if not m.times and m.item:
                out.append(
                    f"        {into}.{m.java} = {_at(_codec_get(replace(m.item, offset=_MARK), self.dbcs), place)};"
                )
                continue
            place = f"{place} + i * {m.stride}"
            value = (f"{m.rows.cls}.read(rec, {place}, text)" if m.rows
                     else _at(_codec_get(replace(m.item, offset=_MARK), self.dbcs), place) if m.item else "")  # fmt: skip
            out += [
                f"        for (int i = 0; i < {m.times}; i++) {{",
                f"            {into}.{m.java}.add({value});",
                "        }",
            ]
        return out

    def _write(self) -> list[str]:
        """Each value whose bytes in `read` say otherwise. A list shorter than its table ends in empty rows."""
        out = []
        for m in self.members:
            place, pad, value = self._place(m), "        ", f"this.{m.java}"
            if m.times:
                out += [f"        if (this.{m.java}.size() > {m.times}) {{",
                        f'            throw new IllegalArgumentException("{m.java} holds {m.times}, not " + this.{m.java}.size());',
                        "        }", f"        for (int i = 0; i < {m.times}; i++) {{"]  # fmt: skip
                place, pad = f"{place} + i * {m.stride}", "            "
                kind = m.rows.cls if m.rows else m.item.jtype if m.item else ""
                out.append(
                    f"{pad}{kind} value = i < this.{m.java}.size() ? this.{m.java}.get(i) : {f'new {kind}()' if m.rows else 'null'};"
                )
                value = "value"
            if m.rows:
                out.append(f"{pad}value.write(rec, read, {place}, text);")
            elif m.item:
                item = replace(m.item, offset=_MARK)
                was = _at(_codec_get(item, self.dbcs, "read"), place)
                out += [f"{pad}if (read == null || !java.util.Objects.equals({value}, {was})) {{",
                        f"{pad}    {_at(_codec_put(item, value, self.dbcs), place)};", f"{pad}}}"]  # fmt: skip
            if m.times:
                out.append("        }")
        return out

    def _row_classes(self, lombok: bool) -> list[str]:
        out: list[str] = []
        for row in (m.rows for m in self.members if m.rows):
            declared = row.declared()
            inner = [*declared, *([] if lombok else _accessors(row.cls, _declared_fields(declared))),
                     f"    static {row.cls} read(byte[] rec, int at, java.nio.charset.Charset text) {{",
                     f"        {row.cls} r = new {row.cls}();", *row._read("r"), "        return r;", "    }", "",
                     "    void write(byte[] rec, byte[] read, int at, java.nio.charset.Charset text) {", *row._write(), "    }",
                     *row._row_classes(lombok)]  # fmt: skip
            out += ["", f"    /** One row of {row.cls}. */", *(["    @Data", "    @NoArgsConstructor"] if lombok else []),
                    f"    public static class {row.cls} {{", *(f"    {ln}" if ln else "" for ln in inner), "    }"]  # fmt: skip
        return out

    def record_codec(self, width: int, lombok: bool) -> list[str]:
        raw = "fileRecord"
        while raw in {m.java for m in self.members}:
            raw += "X"
        hidden = ["    @lombok.Getter(lombok.AccessLevel.NONE)", "    @lombok.Setter(lombok.AccessLevel.NONE)",
                  "    @lombok.EqualsAndHashCode.Exclude", "    @lombok.ToString.Exclude"] if lombok else []  # fmt: skip
        return [
            "",
            "    /** The bytes this record was read from: a value left unchanged is written back as they were. */",
            *hidden,
            f"    private byte[] {raw};",
            "",
            f"    /** This record from its fixed-width form ({width} bytes), every table with all its rows. */",
            f"    public static {self.cls} fromRecord(byte[] bytes, java.nio.charset.Charset text) {{",
            f"        byte[] rec = CobolRecords.blank({width}, text);",
            f"        System.arraycopy(bytes, 0, rec, 0, Math.min(bytes.length, {width}));",
            f"        {self.cls} r = new {self.cls}();",
            *self._read("r"),
            f"        r.{raw} = rec;",
            "        return r;",
            "    }",
            "",
            "    /** The fixed-width record. A table with fewer rows than it holds ends in empty ones; more is an error. */",
            "    public byte[] toRecord(java.nio.charset.Charset text) {",
            f"        byte[] read = {raw};",
            f"        byte[] rec = read != null ? read.clone() : CobolRecords.blank({width}, text);",
            *self._write(),
            "        return rec;",
            "    }",
            *self._row_classes(lombok),
        ]


_MARK = -1  # a codec call's offset, replaced by the row's own


def _at(call: str, place: str) -> str:
    return call.replace(f", {_MARK}, ", f", {place}, ", 1)


def chosen_records(records: list[dict]) -> list[dict]:
    """The records a file's classes come from: its FD's, or the one area that describes the FD's only record more finely.
    Several such areas are the several lines of a report, and none of them is the file's record."""
    fds = [r for r in records if not r.get("area")]
    if len(fds) != 1:
        return fds
    finer = {_signature(r["layout"]): r for r in reversed(records)
             if r.get("area") and _detail(r["layout"]) > _detail(fds[0]["layout"])}  # fmt: skip
    return list(finer.values()) if len(finer) == 1 else fds


class SequentialForge:
    def __init__(self, estate: dict, repos: RepositoryForge, names: ClassNames, trace: TraceLog | None = None) -> None:
        self.repos, self.trace = repos, trace
        section: dict[str, Any] = (estate.get("sections") or {}).get("sequential_files") or {}
        entities = {_signature(st.layout) for st in repos.stores}
        plans: dict[tuple, SequentialRecord] = {}
        for raw in section.get("facts", []):
            if raw["program"] not in repos.key_of:
                continue
            for rec in chosen_records(raw["records"]):
                signature = _signature(rec["layout"])
                if _detail(rec["layout"])[0] < 2 or signature in entities:
                    continue
                if signature not in plans:
                    base = java_class_base(rec["record"])
                    name = base if base not in names else java_class_base(raw["name"]) + base
                    while name in names:
                        name += "X"
                    names.claim(name)
                    plans[signature] = SequentialRecord(name, rec["record"], rec["file"], rec["layout"])
                plans[signature].users.append(raw)
        self.records = list(plans.values())

    def sources(self) -> dict[str, str]:
        return {r.name: self._source(r) for r in self.records}

    def _source(self, rec: SequentialRecord) -> str:
        package, target = self.repos.package, self.repos.target
        if self.trace:
            facts = [{"source": f"{u['program']}:{u['line']}", "section": "sequential_files",
                      "ledger_field": "file control"} for u in rec.users]  # fmt: skip
            self.trace.record(
                java_path(package, SEQUENTIAL_SUBPACKAGE, rec.name), "Class", "sequential-record", facts, []
            )
        fields = self.repos._fields(rec.layout)
        tables = [f.get("tables", []) for f in rec.layout["fields"] if (f.get("name") or "FILLER").upper() != "FILLER"]
        if any(tables) or any(f.occurs for f in fields):
            rows = Rows(rec.name, fields, tables, 0, getattr(target.data, "dbcs_code_page", None))
            body = rows.declared()
            if rec.layout.get("variable"):
                codec = ["", "    // No record codec: its length varies (OCCURS DEPENDING ON)."]
            elif any(not _codec_kind(f) for f in fields):
                codec = ["", "    // No record codec: an item with no PICTURE is not encoded by it."]
            else:
                codec = rows.record_codec(rec.layout["bytes"], target.lombok)
        else:
            body, codec = [], None
            for f in fields:
                body.append(f"    // {f.cobol}: {f.described}, offset {f.offset}, {f.bytes} bytes")
                body.append(f"    private {f.jtype} {f.java};\n")
        store = Store(
            {"organization": "NONINDEXED"}, rec.name, "", rec.record, rec.file, rec.layout, fields, None, [], "", ""
        )
        java = [f"package {package}.{SEQUENTIAL_SUBPACKAGE};\n", f"import {package}.{ENTITY_SUBPACKAGE}.CobolRecords;"]
        if target.lombok:
            java += ["import lombok.Data;", "import lombok.NoArgsConstructor;"]
        java += ["import java.math.BigDecimal;", "import java.util.ArrayList;", "import java.util.List;", "", "/**",
                 f" * Record {rec.record} ({rec.file}, {rec.layout.get('bytes')} bytes) of a sequential file:"]  # fmt: skip
        java += [f" * {u['name']} of {u['program']}:{u['line']}." for u in rec.users]
        java += [" * Generated from GitGalaxy's verified skeleton. No table keeps it: a program reads and writes the file's bytes.",
                 " */"]  # fmt: skip
        if target.lombok:
            java += ["@Data", "@NoArgsConstructor"]
        java += [f"public class {rec.name} {{\n", *body]
        if not target.lombok:
            java += _accessors(rec.name, _declared_fields(body))
        return "\n".join([*java, *(self.repos._codec(store, stored=False) if codec is None else codec), "}"])
