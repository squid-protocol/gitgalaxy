"""What the PDF of a TXT2PDF step shows, read back without any code of the writer (cobolrt/job/Txt2pdf.java): a small strict
reader of the files that writer makes, the Ghostscript check, and `expected`, the page the TXT2PDF user manual's defaults
give the same records (80 lines of 100 columns, half-inch margins, Courier 9)."""

from __future__ import annotations

import re
import subprocess  # noqa: S404 -- Ghostscript, a fixed argv
from pathlib import Path


class Broken(Exception):
    """The file is not the PDF it says it is."""


def need(ok: object, why: str) -> None:
    if not ok:
        raise Broken(why)


def find(pattern: bytes, data: bytes, why: str) -> re.Match[bytes]:
    m = re.search(pattern, data, re.S)
    if m is None:
        raise Broken(why)
    return m


def objects(pdf: bytes) -> dict[int, bytes]:
    """Each object's body, reached only through startxref and the cross-reference table's offsets."""
    need(pdf.startswith(b"%PDF-1.4\n"), "no PDF 1.4 header")
    start = int(find(rb"startxref\n(\d+)\n%%EOF\n\Z", pdf, "no startxref at the end")[1])
    head = re.compile(rb"xref\n0 (\d+)\n").match(pdf, start)
    if head is None:
        raise Broken("startxref does not point at the table")
    size = int(head[1])
    entries = [pdf[head.end() + 20 * i : head.end() + 20 * (i + 1)] for i in range(size)]
    need(entries[0] == b"0000000000 65535 f \n", "the table's first entry")
    trailer = find(rb"\Atrailer\n<<(.*?)>>", pdf[head.end() + 20 * size :], "no trailer after the table")[1]
    need(int(find(rb"/Size (\d+)", trailer, "no Size")[1]) == size, "Size is not the table's")
    out = {}
    for n, entry in enumerate(entries[1:], 1):
        need(re.fullmatch(rb"\d{10} 00000 n \n", entry), f"the table's entry {n}")
        at = int(entry[:10])
        need(pdf.startswith(b"%d 0 obj\n" % n, at), f"offset {n} does not point at object {n}")
        out[n] = pdf[at + len(b"%d 0 obj\n" % n) : pdf.index(b"\nendobj\n", at)]
    need(len(re.findall(rb"(?m)^\d+ 0 obj$", pdf)) == len(out), "an object the table does not list")
    out[0] = trailer
    return out


def reference(body: bytes, key: bytes) -> int:
    return int(find(rb"/" + key + rb" (\d+) 0 R", body, f"no {key.decode()} reference")[1])


def drawn(content: bytes) -> list[tuple[int, int, str]]:
    """(x, y, text) of each string a page's operators show, T* and ' both going down by the leading."""
    need(content.startswith(b"BT\n/F1 9 Tf\n") and content.endswith(b"\nET"), "not one text object in 9 point")
    out: list[tuple[int, int, str]] = []
    x = y = leading = 0
    for op in content[len(b"BT\n/F1 9 Tf\n") : -len(b"\nET")].split(b"\n"):
        if m := re.fullmatch(rb"(\d+) TL", op):
            leading = int(m[1])
        elif m := re.fullmatch(rb"(\d+) (\d+) Td", op):
            x, y = x + int(m[1]), y + int(m[2])
        elif op == b"T*":
            y -= leading
        elif m := re.fullmatch(rb"\(((?:[^()\\]|\\[()\\]|\\[0-3][0-7]{2})*)\) '", op):
            y -= leading
            raw = re.sub(rb"\\([0-7]{3}|.)", lambda e: bytes([int(e[1], 8)]) if len(e[1]) == 3 else e[1], m[1])
            out.append((x, y, raw.decode("cp1252")))
        else:
            raise Broken(f"an operator that is not the writer's, or a string not escaped: {op!r}")
    return out


def read(pdf: bytes) -> list[list[tuple[int, int, str]]]:
    """What each page draws, the pages reached from the trailer's catalog."""
    objs = objects(pdf)
    tree_id = reference(objs[reference(objs[0], b"Root")], b"Pages")
    tree = objs[tree_id]
    need(b"/MediaBox [0 0 612 792]" in tree, "not letter paper, portrait")
    font = objs[reference(tree, b"F1")]
    need(b"/BaseFont /Courier /Encoding /WinAnsiEncoding" in font, "not Courier in WinAnsiEncoding")
    kids = [int(k) for k in re.findall(rb"(\d+) 0 R", find(rb"/Kids \[(.*?)\]", tree, "no Kids")[1])]
    need(int(find(rb"/Count (\d+)", tree, "no Count")[1]) == len(kids), "Count is not the number of pages")
    need(len(set(kids)) == sum(b"/Type /Page " in o for o in objs.values()), "a page the tree does not reach")
    pages = []
    for kid in kids:
        need(b"/Type /Page " in objs[kid] and reference(objs[kid], b"Parent") == tree_id, "a kid that is not a page")
        content = objs[reference(objs[kid], b"Contents")]
        m = find(rb"\A<< /Length (\d+) ?>>\nstream\n(.*)\nendstream\Z", content, "no stream")
        need(int(m[1]) == len(m[2]), "Length is not the stream's")
        pages.append(drawn(m[2]))
    return pages


def expected(charset: str, records: list[bytes]) -> list[list[tuple[int, int, str]]]:
    """One page per 80 records; the first baseline is 10.5 inches less a line (1/8 inch) up; blank lines draw nothing."""
    lines = [r.decode(charset).rstrip(" ") for r in records]
    return [
        [(36, 747 - 9 * i, text) for i, text in enumerate(lines[at : at + 80]) if text]
        for at in range(0, len(lines), 80)
    ]


def words_of(lines: list[str]) -> list[list[str]]:
    return [line.split() for line in lines if line.split()]


def ghostscript(tool: str, path: Path) -> tuple[int, str]:
    argv = [tool, "-dBATCH", "-dNOPAUSE", "-dSAFER", "-dPDFSTOPONERROR", "-sDEVICE=nullpage", str(path)]
    got = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return got.returncode, got.stdout
