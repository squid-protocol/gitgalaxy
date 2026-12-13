"""Companion Java artifacts for deterministic COBOL ports: a Port interface and typed record codecs.

Given a translated service (`Result`), emits beside it in the same package:
- ``<Service>Port.java``: a ``public interface`` declaring the service's public entry points, which the service
  ``implements``. When the idiomatic passes made a Java record of the program's LINKAGE DFHCOMMAREA
  (``<Service>Records``) and the service has the byte-carrying ``handleLink(Dto request, byte[] area)``, the Port also
  declares a typed entry: ``default <Service>Records.Dfhcommarea link(<Service>Records.Dfhcommarea commarea)``,
  which encodes the record to the COMMAREA's bytes, LINKs, and decodes what the program left there. The service
  body is never changed: only its ``implements`` clause.
- ``RecordCodec.java``: one generic interface, ``RecordCodec<T>`` (``T decode(byte[])`` / ``byte[] encode(T)``), the
  same text for every service of the package.
- ``<Service>Codec.java``: the ``RecordCodec`` implementations of the records the Port's typed entries take, each
  field read and written at its COBOL offset through ``CobolRecords`` (text, zoned, packed, binary). Emitted only
  when a typed entry needs one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from gitgalaxy.tools.cobol_to_java.det import layout as L


@dataclass(frozen=True)
class CompanionFile:
    """One generated companion Java source file."""

    name: str  # Java type name (file stem)
    kind: str  # "port" | "codec" | "codec-api"
    java: str


@dataclass(frozen=True)
class FieldLayout:
    """One record component: where its bytes are and how they encode (CobolRecords' text / zoned / packed / binary)."""

    name: str  # the record component
    jtype: str  # String | long | BigDecimal
    kind: str  # text | zoned | zoned-separate | packed | binary
    offset: int
    length: int  # bytes
    digits: int
    scale: int
    signed: bool
    leading: bool  # a SIGN LEADING SEPARATE item


@dataclass(frozen=True)
class RecordLayout:
    """A Java record of `<Service>Records` with the COBOL layout a codec reads and writes it by."""

    type_name: str  # the record's simple name in <Service>Records
    cobol_name: str
    section: str
    length: int
    fields: tuple[FieldLayout, ...]


def _field_kind(it: L.Item, jtype: str) -> str | None:
    """CobolRecords' codec for the item, or None when it has none the record's component type takes."""
    if it.p_scaled or it.symbols() & set("NGU"):  # a P scaling position; national / DBCS text
        return None
    if jtype == "String":
        return "text" if it.usage == "DISPLAY" and it.category != "NUMERIC" else None
    if it.category != "NUMERIC":
        return None
    if it.usage == "DISPLAY":
        return "zoned-separate" if it.sign_separate else "zoned"
    if it.usage == "PACKED":
        return "packed"
    if it.usage == "BINARY":  # (COMP-5's byte order is the program's profile: no codec of its own)
        return "binary"
    return None


def record_layout(type_name: str, rec: L.Item, components: tuple[tuple[str, str, L.Item], ...]) -> RecordLayout | None:
    """The layout of a record view (idiomatic.record_views), or None when a component has no CobolRecords codec."""
    fields: list[FieldLayout] = []
    for name, jtype, it in components:
        kind = _field_kind(it, jtype)
        if kind is None:
            return None
        fields.append(
            FieldLayout(name, jtype, kind, it.offset, it.size, it.digits, it.scale, it.signed, it.sign_leading)
        )
    return RecordLayout(type_name, rec.name, rec.section, rec.size, tuple(fields))


def _public_entry_signatures(service: str, java: str) -> list[str]:
    """Extract public non-static method headers from a translated service class (linear-time, no regex)."""
    sigs: list[str] = []
    ctor_prefix = f"    public {service}("
    for line in java.splitlines():
        if not line.startswith("    public ") or not line.endswith("{"):
            continue
        if line.startswith(("    public static ", "    public class ", "    public final class ", ctor_prefix)):
            continue
        open_p = line.find("(")
        close_p = line.rfind(")")
        if open_p < 0 or close_p <= open_p:
            continue
        sig = line[len("    public ") : close_p + 1].strip()
        if sig:
            sigs.append(sig)
    return sigs


def _referenced_imports(java: str, text: str) -> list[str]:
    """Return import lines from `java` whose simple type name appears in `text`."""
    out: list[str] = []
    for line in java.splitlines():
        if not line.startswith("import ") or not line.endswith(";"):
            continue
        fqn = line[len("import ") : -1].strip()
        if fqn.startswith("static "):
            continue
        simple = fqn.rsplit(".", 1)[-1]
        # a wildcard import may hold any type the signatures name (the generated COMMAREA DTOs come in through
        # `dto.contract.*`): carry it over
        if simple == "*" or (simple and simple in text):
            out.append(line)
    return out


_BYTE_LINK = re.compile(r"^    public (\w+) handleLink\((\w+) request, byte\[\] area\) \{$", re.M)


def link_entry(java: str, layouts: tuple[RecordLayout, ...]) -> tuple[str, RecordLayout] | None:
    """(the contract DTO type, the DFHCOMMAREA record) of a typed LINK entry: the service's byte-carrying handleLink
    and a codec-ready Java record of its LINKAGE DFHCOMMAREA; None when either is missing."""
    m = _BYTE_LINK.search(java)
    rec = next((r for r in layouts if r.section == "LINKAGE" and r.cobol_name == "DFHCOMMAREA"), None)
    if m is None or rec is None:
        return None
    return m.group(2), rec


def _constant(rec: RecordLayout) -> str:
    """The Codec's constant for a record: DFHCOMMAREA, LS-DATE -> LS_DATE."""
    return re.sub(r"\W", "_", rec.cobol_name.upper().replace("-", "_"))


def build_port_interface(
    service: str, package: str, java: str, layouts: tuple[RecordLayout, ...] = ()
) -> tuple[CompanionFile, str]:
    """Build `<Service>Port.java` and return `(companion, updated_service_java)` implementing it."""
    port_name = f"{service}Port"
    sigs = _public_entry_signatures(service, java)
    body_text = "\n".join(sigs)
    imports = _referenced_imports(java, body_text)
    lines = [
        f"package {package}.service;",
        "",
        *imports,
        *([""] if imports else []),
        f"/** Public entry-point contract for {{@link {service}}}. */",
        f"public interface {port_name} {{",
        "",
    ]
    for sig in sigs:
        lines.append(f"    {sig};")
        lines.append("")
    link = link_entry(java, layouts)
    if link is not None:
        dto, rec = link
        typ = f"{service}Records.{rec.type_name}"
        codec = f"{service}Codec.{_constant(rec)}"
        lines += [
            "    /**",
            "     * LINKs to the program with {@code commarea} as its DFHCOMMAREA and returns the record the program left",
            f"     * there: {{@link #handleLink({dto}, byte[])}} over the record's bytes, encoded and decoded by",
            f"     * {{@link {service}Codec#{_constant(rec)}}}. The COMMAREA's bytes no record field names go in as spaces.",
            "     */",
            f"    default {typ} link({typ} commarea) {{",
            f"        byte[] area = {codec}.encode(commarea);",
            f"        handleLink(new {dto}(), area);",
            f"        return {codec}.decode(area);",
            "    }",
            "",
        ]
    lines.append("}")
    lines.append("")

    # `implements` follows any `extends` clause: a det service is `class X extends DetProgram` (#10799)
    m = re.search(rf"public class {re.escape(service)}((?:\s+extends\s+[\w.<>]+)?)(\s+implements\s+)?", java)
    if m is None or port_name in java[m.start() : java.find("{", m.start())]:
        updated_java = java
    elif m.group(2):  # already implements something: join the list
        updated_java = java[: m.end()] + f"{port_name}, " + java[m.end() :]
    else:
        updated_java = java[: m.end(1)] + f" implements {port_name}" + java[m.end(1) :]
    return CompanionFile(name=port_name, kind="port", java="\n".join(lines)), updated_java


def build_record_codec_api(package: str) -> CompanionFile:
    """Build `RecordCodec.java`: the generic codec interface every `<Service>Codec` implements (one per package)."""
    java = "\n".join(
        [
            f"package {package}.service;",
            "",
            "/**",
            " * A fixed-length COBOL record's bytes and a typed Java value, both ways: {@link #decode} reads each field",
            " * the value names at its offset, {@link #encode} writes them over a blank record.",
            " *",
            " * @param <T> the record's Java type",
            " */",
            "public interface RecordCodec<T> {",
            "",
            "    /** The record's length in bytes. */",
            "    int length();",
            "",
            "    /** The value the first {@link #length()} of {@code bytes} hold. */",
            "    T decode(byte[] bytes);",
            "",
            "    /** The {@link #length()} bytes holding {@code value}: the bytes no field names are spaces. */",
            "    byte[] encode(T value);",
            "",
            "    /** {@code bytes}, when they fill a record of {@code length} bytes. */",
            "    static byte[] requireLength(byte[] bytes, int length) {",
            "        if (bytes.length < length) {",
            '            throw new IllegalArgumentException(bytes.length + " bytes do not fill a " + length + "-byte record");',
            "        }",
            "        return bytes;",
            "    }",
            "}",
            "",
        ]
    )
    return CompanionFile(name="RecordCodec", kind="codec-api", java=java)


def _decode_expr(f: FieldLayout) -> str:
    at = f"rec, {f.offset}, {f.length}"
    if f.kind == "text":
        return f"CobolRecords.text({at}, text)"
    if f.kind == "zoned":
        dec = f"CobolRecords.zoned({at}, {f.scale}, text)"
    elif f.kind == "zoned-separate":
        dec = f"CobolRecords.zonedSeparate({at}, {f.scale}, {'true' if f.leading else 'false'}, text)"
    elif f.kind == "packed":
        dec = f"CobolRecords.packed({at}, {f.scale})"
    else:
        dec = f"CobolRecords.binary({at}, {f.scale}, {'true' if f.signed else 'false'})"
    return f"{dec}.longValue()" if f.jtype == "long" else dec


def _encode_lines(f: FieldLayout, ind: str) -> list[str]:
    get = f"value.{f.name}()"
    sign = "true" if f.signed else "false"
    if f.kind == "text":
        return [f"{ind}CobolRecords.putText(rec, {f.offset}, {f.length}, {get}, text);"]
    if f.jtype == "long":  # a binary integer: never null
        return [f"{ind}CobolRecords.putBinary(rec, {f.offset}, {f.length}, 0, {sign}, BigDecimal.valueOf({get}));"]
    if f.kind == "zoned":
        put = f"CobolRecords.putZoned(rec, {f.offset}, {f.digits}, {f.scale}, {sign}, {get}, text);"
    elif f.kind == "zoned-separate":
        lead = "true" if f.leading else "false"
        put = f"CobolRecords.putZonedSeparate(rec, {f.offset}, {f.digits}, {f.scale}, {lead}, {get}, text);"
    elif f.kind == "packed":
        put = f"CobolRecords.putPacked(rec, {f.offset}, {f.length}, {f.scale}, {sign}, {get});"
    else:
        put = f"CobolRecords.putBinary(rec, {f.offset}, {f.length}, {f.scale}, {sign}, {get});"
    # a number the record leaves null (bytes that were no number) stays spaces, as CobolRecords' DTOs do
    return [f"{ind}if ({get} != null) {{", f"{ind}    {put}", f"{ind}}}"]


def build_codec_class(service: str, package: str, layouts: tuple[RecordLayout, ...]) -> CompanionFile | None:
    """Build `<Service>Codec.java`: a `RecordCodec` for each record of `layouts` (None when there is none)."""
    if not layouts:
        return None
    codec_name = f"{service}Codec"
    records = f"{service}Records"
    body: list[str] = []
    consts: list[str] = []
    for rec in layouts:
        typ = f"{records}.{rec.type_name}"
        impl = f"{rec.type_name}Codec"
        consts += [
            f"    /** COBOL 01 {rec.cobol_name} ({rec.section}): {rec.length} bytes. */",
            f"    public static final RecordCodec<{typ}> {_constant(rec)} = new {impl}();",
            "",
        ]
        args = [f"                {_decode_expr(f)}" for f in rec.fields]
        body += [
            f"    private static final class {impl} implements RecordCodec<{typ}> {{",
            "",
            f"        private static final int LENGTH = {rec.length};",
            "",
            "        @Override",
            "        public int length() {",
            "            return LENGTH;",
            "        }",
            "",
            "        @Override",
            f"        public {typ} decode(byte[] bytes) {{",
            "            byte[] rec = RecordCodec.requireLength(bytes, LENGTH);",
            "            Charset text = CobolRecords.charset();",
            f"            return new {typ}(",
            ",\n".join(args) + ");",
            "        }",
            "",
            "        @Override",
            f"        public byte[] encode({typ} value) {{",
            "            Charset text = CobolRecords.charset();",
            "            byte[] rec = CobolRecords.blank(LENGTH, text);",
            *(line for f in rec.fields for line in _encode_lines(f, "            ")),
            "            return rec;",
            "        }",
            "    }",
            "",
        ]
    needs_bd = any(f.jtype == "long" for rec in layouts for f in rec.fields)
    java = "\n".join(
        [
            f"package {package}.service;",
            "",
            f"import {package}.entity.vsam.CobolRecords;",
            *(["import java.math.BigDecimal;"] if needs_bd else []),
            "import java.nio.charset.Charset;",
            "",
            f"/** The byte codecs of the {{@link {records}}} that {{@link {service}Port}}'s typed entries take. */",
            f"public final class {codec_name} {{",
            "",
            *consts,
            f"    private {codec_name}() {{}}",
            "",
            *body,
            "}",
            "",
        ]
    )
    return CompanionFile(name=codec_name, kind="codec", java=java)
