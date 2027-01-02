"""Proto `images` (#12850): a storage's starting bytes in words instead of Base64, as a text pass over the finished Java.

`(" ".repeat(4) + "0".repeat(16)).getBytes(StandardCharsets.ISO_8859_1)` says what `ICAgIDAw...` hides: most records
start as runs of spaces, zero digits and zero bytes, and a few VALUEs. The bytes are the translator's own (ISO 8859-1 is
one character a byte), so nothing else changes: the same constant, the same copy. An image of more than MAX_PARTS runs
and stretches stays as it is: a table of packed numbers reads no better spelled out.

Every expression is read back (:func:`value`) and compared with the bytes it replaces before it is used."""

from __future__ import annotations

import base64
import re

MIN_RUN = 4  # fewer equal bytes are written out
MAX_PARTS = 40
WIDTH = 120
_IMAGE = re.compile(
    r"(?<![^\n])    private static final byte\[\] (IMAGE_\w+) = Base64\.getDecoder\(\)\.decode\(String\.join\(\"\",\s*"
    r"(\"[A-Za-z0-9+/=]*\"(?:,\s*\"[A-Za-z0-9+/=]*\")*)\)\);\n"
)
_REPEAT = ".repeat("
_TAIL = ".getBytes(java.nio.charset.StandardCharsets.ISO_8859_1)"


def _char(b: int) -> str:
    c = chr(b)
    if c in '"\\':
        return "\\" + c
    return c if 0x20 <= b < 0x7F else f"\\{b:03o}"  # (three octal digits: a digit after them is its own character)


def _parts(image: bytes) -> list[str]:
    out: list[str] = []
    loose = ""
    i = 0
    while i < len(image):
        j = i
        while j < len(image) and image[j] == image[i]:
            j += 1
        if j - i >= MIN_RUN:
            if loose:
                out.append(f'"{loose}"')
                loose = ""
            out.append(f'"{_char(image[i])}".repeat({j - i})')
        else:
            loose += _char(image[i]) * (j - i)
        i = j
    return [*out, f'"{loose}"'] if loose else out


def value(expression: str) -> bytes:
    """The bytes a Java expression of this pass stands for, read one character at a time."""
    if expression.startswith("new byte["):
        return bytes(int(expression[len("new byte[") : -1]))
    java = expression.removesuffix(_TAIL)
    out = bytearray()
    i = 0
    while i < len(java):
        if java[i] != '"':  # between two parts: a bracket, a plus, white space
            i += 1
            continue
        part = bytearray()
        i += 1
        while java[i] != '"':
            if java[i] != "\\":
                part.append(ord(java[i]))
                i += 1
            elif java[i + 1] in "0123":
                part.append(int(java[i + 1 : i + 4], 8))
                i += 4
            else:
                part.append(ord(java[i + 1]))
                i += 2
        i += 1
        times = 1
        if java.startswith(_REPEAT, i):
            end = java.index(")", i)
            times = int(java[i + len(_REPEAT) : end])
            i = end + 1
        out += part * times
    return bytes(out)


def expression(image: bytes) -> str | None:
    """Plain Java for the bytes, or None: too many parts to read."""
    if not any(image):
        return f"new byte[{len(image)}]"
    parts = _parts(image)
    if len(parts) > MAX_PARTS:
        return None
    lines = [""]
    for p in parts:
        joined = f"{lines[-1]} + {p}" if lines[-1] else p
        if lines[-1] and len(joined) > WIDTH - 14:
            lines.append(p)
        else:
            lines[-1] = joined
    body = "\n            + ".join(lines)
    java = (body if len(parts) == 1 else f"({body})") + _TAIL
    return java if value(java) == image else None


def apply(java: str) -> tuple[str, int]:
    """The port with its storage images in words, and how many were rewritten."""
    count = 0

    def plain(m: re.Match[str]) -> str:
        nonlocal count
        image = base64.b64decode("".join(re.findall(r'"([^"]*)"', m.group(2))))
        said = expression(image)
        if said is None:
            return m.group(0)
        count += 1
        brk = "\n            " if len(said.split("\n", 1)[0]) + len(m.group(1)) + 36 > WIDTH else " "
        return f"    private static final byte[] {m.group(1)} ={brk}{said};\n"

    java = _IMAGE.sub(plain, java)
    if count and len(re.findall(r"\bBase64\b", java)) == 1:
        java = java.replace("import java.util.Base64;\n", "", 1)
    return java, count
