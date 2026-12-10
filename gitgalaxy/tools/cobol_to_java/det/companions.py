"""Companion Java artifacts for deterministic COBOL ports: Port interface and Record Codec.

Given a translated service (`Result`), emits two idiomatic Java companion files in the same package:
- ``<Service>Port.java``: a clean ``public interface`` declaring the service's public entry points
  (separating API contracts from COBOL-derived implementations — ``Interface Declarations`` archetype).
- ``<Service>Codec.java``: a ``public final class`` of static COBOL-to-Java type conversion helpers
  over ``Field`` / ``Charset`` / ``BigDecimal`` / ``String`` (``Type Conversions`` archetype).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CompanionFile:
    """One generated companion Java source file."""

    name: str  # Java type name (file stem)
    kind: str  # "port" | "codec"
    java: str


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


def build_port_interface(service: str, package: str, java: str) -> tuple[CompanionFile, str]:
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


def build_codec_class(service: str, package: str) -> CompanionFile:
    """Build `<Service>Codec.java` containing static COBOL-to-Java type conversion helpers."""
    codec_name = f"{service}Codec"
    java = "\n".join(
        [
            f"package {package}.service;",
            "",
            f"import {package}.cobolrt.Cobol;",
            f"import {package}.cobolrt.Field;",
            "import java.math.BigDecimal;",
            "import java.nio.charset.Charset;",
            "",
            f"/** Static COBOL-to-Java field conversion helpers for {{@link {service}}}. */",
            f"public final class {codec_name} {{",
            "",
            f"    private {codec_name}() {{}}",
            "",
            "    /** Decode a COBOL alphanumeric/alphabetic field to a Java String. */",
            "    public static String decodeString(Field field, Charset cs) {",
            "        return Cobol.text(field, cs);",
            "    }",
            "",
            "    /** Decode a COBOL alphanumeric field to a right-trimmed Java String. */",
            "    public static String decodeTrimmedString(Field field, Charset cs) {",
            "        return trimTrailingSpaces(Cobol.text(field, cs));",
            "    }",
            "",
            "    /** Encode a Java String into a COBOL alphanumeric/alphabetic field (space-padded). */",
            "    public static void encodeString(String value, Field target, Charset cs) {",
            '        Cobol.move(value == null ? "" : value, target, cs);',
            "    }",
            "",
            "    /** Decode a COBOL numeric field (zoned, packed, or binary) to a BigDecimal. */",
            "    public static BigDecimal decodeDecimal(Field field, Charset cs) {",
            "        return Cobol.num(field, cs);",
            "    }",
            "",
            "    /** Encode a BigDecimal into a COBOL numeric field without rounding. */",
            "    public static void encodeDecimal(BigDecimal value, Field target, Charset cs) {",
            "        Cobol.store(target, value == null ? BigDecimal.ZERO : value, false, cs);",
            "    }",
            "",
            "    /** Decode an unscaled COBOL numeric field to a primitive Java long. */",
            "    public static long decodeLong(Field field, Charset cs) {",
            "        return Cobol.num(field, cs).longValue();",
            "    }",
            "",
            "    /** Encode a primitive Java long into a COBOL numeric field. */",
            "    public static void encodeLong(long value, Field target, Charset cs) {",
            "        Cobol.store(target, BigDecimal.valueOf(value), false, cs);",
            "    }",
            "",
            "    /** Copy a fixed-width byte slice out of a COBOL field. */",
            "    public static byte[] decodeBytes(Field field) {",
            "        return field.raw();",
            "    }",
            "",
            "    /** Copy raw bytes into a COBOL field, truncating or zero-padding to field length. */",
            "    public static void encodeBytes(byte[] src, Field target) {",
            "        int len = target.length();",
            "        byte[] buf = new byte[len];",
            "        if (src != null && src.length > 0) {",
            "            System.arraycopy(src, 0, buf, 0, Math.min(src.length, len));",
            "        }",
            "        target.putRaw(buf);",
            "    }",
            "",
            "    /** Right-pad or truncate a Java String to a fixed COBOL character width. */",
            "    public static String padRight(String value, int width) {",
            '        String s = value == null ? "" : value;',
            "        if (s.length() >= width) {",
            "            return s.substring(0, width);",
            "        }",
            "        StringBuilder sb = new StringBuilder(width);",
            "        sb.append(s);",
            "        for (int i = s.length(); i < width; i++) {",
            "            sb.append(' ');",
            "        }",
            "        return sb.toString();",
            "    }",
            "",
            "    /** Strip trailing ASCII spaces from a decoded COBOL string. */",
            "    public static String trimTrailingSpaces(String value) {",
            '        if (value == null || value.isEmpty()) return "";',
            "        int end = value.length();",
            "        while (end > 0 && value.charAt(end - 1) == ' ') {",
            "            end--;",
            "        }",
            "        return value.substring(0, end);",
            "    }",
            "}",
            "",
        ]
    )
    return CompanionFile(name=codec_name, kind="codec", java=java)
