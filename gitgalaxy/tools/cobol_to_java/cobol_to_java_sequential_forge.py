"""#10900: a plain record class for each sequential file of the estate.

The class has a typed field per named item of the record and the codec the VSAM entities have (`fromRecord` / `toRecord`),
so a batch program reads rows, not offsets. One class per record layout: programs that share a layout share the class, and a
record an entity already has gets none. A file whose record names fewer than two fields (a report line, a card image) gets
none either: its bytes are text the program builds."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import ClassNames, TraceLog, java_path
from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base
from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import (
    ENTITY_SUBPACKAGE,
    RepositoryForge,
    Store,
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
        body = []
        for f in fields:
            body.append(f"    // {f.cobol}: {f.described}, offset {f.offset}, {f.bytes} bytes")
            body.append(f"    private {f'List<{f.jtype}>' if f.occurs else f.jtype} {f.java};\n")
        store = Store(
            {"organization": "NONINDEXED"}, rec.name, "", rec.record, rec.file, rec.layout, fields, None, [], "", ""
        )
        java = [f"package {package}.{SEQUENTIAL_SUBPACKAGE};\n", f"import {package}.{ENTITY_SUBPACKAGE}.CobolRecords;"]
        if target.lombok:
            java += ["import lombok.Data;", "import lombok.NoArgsConstructor;"]
        java += ["import java.math.BigDecimal;", "import java.util.List;", "", "/**",
                 f" * Record {rec.record} ({rec.file}, {rec.layout.get('bytes')} bytes) of a sequential file:"]  # fmt: skip
        java += [f" * {u['name']} of {u['program']}:{u['line']}." for u in rec.users]
        java += [" * Generated from GitGalaxy's verified skeleton. No table keeps it: a program reads and writes the file's bytes.",
                 " */"]  # fmt: skip
        if target.lombok:
            java += ["@Data", "@NoArgsConstructor"]
        java += [f"public class {rec.name} {{\n", *body]
        if not target.lombok:
            java += _accessors(rec.name, _declared_fields(body))
        return "\n".join([*java, *self.repos._codec(store, stored=False), "}"])
