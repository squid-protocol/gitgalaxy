"""The TXT2PDF step's PDF writer (cobolrt/job/Txt2pdf.java), read back by readers that share no code with it: the small
one below, which always runs, and pdftotext and Ghostscript where the machine has them. The expected page (80 lines of 100
columns, half-inch margins, Courier 9) is worked out from the defaults in the TXT2PDF user manual, not from the writer.
"""

from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

from javac_server import javac as javac_run  # noqa: E402
from javac_server import jdk_bin  # noqa: E402

SOURCE = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job/Txt2pdf.java"
COMMAND = "%TXT2PDF BROWSE Y IN DD:INDD OUT 'AWS.M2.CARDDEMO.STATEMNT.PS.PDF'"


def fb80(*lines: str) -> list[bytes]:
    return [line.ljust(80).encode("cp037") for line in lines]


def numbered(count: int) -> list[bytes]:
    return fb80(*(f"LINE {i:04d} OF THE STATEMENT" for i in range(1, count + 1)))


LATIN1 = "".join(map(chr, [*range(0x20, 0x7F), *range(0xA0, 0x100)]))
STATEMENT = fb80(
    "*" * 31 + "START OF STATEMENT" + "*" * 31,
    "John Q (Jack) Public \\ Co.",
    "",
    "     Current Balance    :       1,234.56-",
    ")))((( \\( \\\\ \\) \\101 % <</Type /Page>> endstream endobj",
    "",
    "",
    "last",
)
# name -> (charset, records)
DOCUMENTS: dict[str, tuple[str, list[bytes]]] = {
    "statement": ("IBM037", STATEMENT),
    "one-line": ("IBM037", numbered(1)),
    "80-lines": ("IBM037", numbered(80)),
    "81-lines": ("IBM037", numbered(81)),
    "801-lines": ("IBM037", numbered(801)),
    "all-blank": ("IBM037", fb80("", "", "")),
    "blank-last-page": ("IBM037", numbered(80) + fb80("")),
    "column-1-is-text": ("IBM037", fb80("1TOTAL", "0TOTAL", "+TOTAL", "-TOTAL")),
    "latin-1": ("IBM037", fb80(LATIN1[:80], LATIN1[80:160], LATIN1[160:])),
    "euro": ("UTF-8", ["\u20ac 5 \u2013 \u201cok\u201d".encode()]),
    "100-columns": ("US-ASCII", [b"x" * 100, b"y" * 100 + b" " * 33]),
    "zero-length-record": ("US-ASCII", [b"a", b"", b"b"]),
}
REFUSED_DOCUMENTS: dict[str, tuple[str, list[bytes], str]] = {
    "empty": ("IBM037", [], "an empty TXT2PDF input"),
    "long-line": ("US-ASCII", [b"ok", b"x" * 101], "record 2: text past column 100"),
    "form-feed": ("US-ASCII", [b"ab\x0ccd"], "record 1 column 3: the character U+000C"),
    "nul": ("IBM037", [*numbered(80), b"\x00" * 80], "record 81 column 1: the character U+0000"),
    "c1-control": ("ISO-8859-1", [b"\x81"], "record 1 column 1: the character U+0081"),
    "not-winansi": ("UTF-8", ["a\u03a9".encode()], "record 1 column 2: the character U+03A9"),
    "beyond-the-bmp": ("UTF-8", ["\U0001f600".encode()], "record 1 column 1: the character U+1F600"),
    "not-the-charset": ("US-ASCII", [b"\xff"], "record 1: bytes that are not US-ASCII"),
}
COMMANDS = {
    "carddemo": (COMMAND, "DD:INDD|'AWS.M2.CARDDEMO.STATEMNT.PS.PDF'|true"),
    "no-browse": ("TXT2PDF OUT o IN i", "i|o|false"),
    "browse-no": ("txt2pdf in dd:Abc out x browse no ", "dd:Abc|x|false"),
    "quoted": ('%TXT2PDF IN "a b"  OUT "c"', "a b|c|false"),
}
REFUSED_COMMANDS = {
    "other-program": ("%TXT2HTML IN a OUT b", "a command that is not TXT2PDF"),
    "nothing": ("", "a command that is not TXT2PDF"),
    "cc": ("%TXT2PDF IN a OUT b CC YES", "the TXT2PDF keyword CC"),
    "font": ("%TXT2PDF font 10 IN a OUT b", "the TXT2PDF keyword FONT"),
    "ifempty": ("%TXT2PDF IN a OUT b IFEMPTY BLANK", "the TXT2PDF keyword IFEMPTY"),
    "continuation": ("%TXT2PDF IN a + OUT b", "the TXT2PDF keyword +"),
    "browse-maybe": ("%TXT2PDF BROWSE MAYBE IN a OUT b", "TXT2PDF BROWSE MAYBE"),
    "in-twice": ("%TXT2PDF IN a IN b OUT c", "TXT2PDF with IN twice"),
    "no-in": ("%TXT2PDF OUT b", "TXT2PDF without IN"),
    "no-out": ("%TXT2PDF IN a", "TXT2PDF without OUT"),
    "no-argument": ("%TXT2PDF IN a OUT", "TXT2PDF OUT without its argument"),
    "empty-argument": ('%TXT2PDF IN a OUT ""', "TXT2PDF OUT without its argument"),
    "open-quote": ('%TXT2PDF IN "a OUT b', "double quotes do not pair"),
    "quote-then-text": ('%TXT2PDF IN "a"b OUT c', "double quotes do not pair"),
}

DRIVER = r"""
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import p.cobolrt.job.Txt2pdf;

public class Driver {
    public static void main(String[] args) throws Exception {
        for (String line : Files.readAllLines(Path.of(args[0]), StandardCharsets.US_ASCII)) {
            String[] f = line.split(" ");
            List<byte[]> data = new ArrayList<>();
            for (String word : Arrays.asList(f).subList(1, f.length)) {
                data.add(Base64.getDecoder().decode(word.substring(1)));
            }
            try {
                if (f[0].equals("COMMAND")) {
                    Txt2pdf.Options o = Txt2pdf.parse(new String(data.get(0), StandardCharsets.UTF_8));
                    System.out.println("OK " + o.in() + "|" + o.out() + "|" + o.browse());
                } else {
                    byte[] pdf = Txt2pdf.pdf(data, Charset.forName(f[0]));
                    System.out.println("OK " + Base64.getEncoder().encodeToString(pdf));
                }
            } catch (UnsupportedOperationException e) {
                System.out.println("REFUSED " + e.getMessage());
            }
        }
    }
}
"""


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


def spec() -> list[str]:
    def words(*data: bytes) -> str:
        return "".join(" =" + base64.b64encode(d).decode("ascii") for d in data)

    out = [cs + words(*records) for cs, records in DOCUMENTS.values()]
    out += [cs + words(*records) for cs, records, _ in REFUSED_DOCUMENTS.values()]
    return out + ["COMMAND" + words(c.encode()) for c, _ in [*COMMANDS.values(), *REFUSED_COMMANDS.values()]]


NAMES = [
    *(("document", n) for n in [*DOCUMENTS, *REFUSED_DOCUMENTS]),
    *(("command", n) for n in [*COMMANDS, *REFUSED_COMMANDS]),
]


@pytest.fixture(scope="module")
def run_java(tmp_path_factory):
    bin_dir = jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK (JDK_17 / JAVA_HOME)")
    work = tmp_path_factory.mktemp("txt2pdf")
    (work / "Txt2pdf.java").write_text(SOURCE.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), "utf-8")
    (work / "Driver.java").write_text(DRIVER, encoding="utf-8")
    (work / "spec.txt").write_text("\n".join(spec()) + "\n", encoding="ascii")
    javac = [str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes")]
    javac_run([*javac, str(work / "Txt2pdf.java"), str(work / "Driver.java")], check=True)

    def run(*options: str) -> dict[tuple[str, str], str]:
        java = [str(bin_dir / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *options]
        argv = [*java, "-cp", str(work / "classes"), "Driver", str(work / "spec.txt")]
        got = subprocess.run(argv, capture_output=True, encoding="utf-8", check=True).stdout
        return dict(zip(NAMES, got.splitlines(), strict=True))

    return run


@pytest.fixture(scope="module")
def answers(run_java) -> dict[tuple[str, str], str]:
    return run_java()


@pytest.fixture(scope="module")
def pdfs(answers) -> dict[str, bytes]:
    out = {}
    for name in DOCUMENTS:
        status, _, data = answers["document", name].partition(" ")
        assert status == "OK", (name, data)
        out[name] = base64.b64decode(data)
    return out


@pytest.mark.parametrize("name", list(DOCUMENTS))
def test_every_line_is_drawn_in_its_place(name, pdfs):
    assert read(pdfs[name]) == expected(*DOCUMENTS[name])


def test_a_page_holds_80_lines(pdfs):
    counts = {name: [len(page) for page in read(pdf)] for name, pdf in pdfs.items()}
    assert counts["80-lines"] == [80]
    assert counts["81-lines"] == [80, 1]
    assert counts["801-lines"] == [80] * 10 + [1]
    assert counts["blank-last-page"] == [80, 0]


@pytest.mark.parametrize("name", list(REFUSED_DOCUMENTS))
def test_a_document_it_cannot_show_is_refused_by_name(name, answers):
    assert answers["document", name].startswith("REFUSED " + REFUSED_DOCUMENTS[name][2])


@pytest.mark.parametrize("name", list(COMMANDS))
def test_the_command_is_read(name, answers):
    assert answers["command", name] == "OK " + COMMANDS[name][1]


@pytest.mark.parametrize("name", list(REFUSED_COMMANDS))
def test_a_command_it_does_not_cover_is_refused_by_name(name, answers):
    assert answers["command", name].startswith("REFUSED ")
    assert answers["command", name].endswith(REFUSED_COMMANDS[name][1])


def test_the_same_input_gives_the_same_bytes(run_java, answers):
    """Another JVM, whose locale writes its own digits, in another time zone."""
    assert run_java("-Duser.language=ar", "-Duser.country=EG", "-Duser.timezone=Asia/Tokyo") == answers


# name -> (old, new, what the reader says)
DAMAGE = {
    "byte-added": (b"<< /Type /Catalog", b"<<  /Type /Catalog", "startxref does not point at the table"),
    "offset-moved": (b"0000000009 00000 n", b"0000000010 00000 n", "offset 1 does not point at object 1"),
    "page-lost": (b"/Kids [\n4 0 R", b"/Kids [\n6 0 R", "a page the tree does not reach"),
    "wrong-count": (b"/Count 2", b"/Count 3", "Count is not the number of pages"),
    "wrong-length": (b" >>\nstream", b"0>>\nstream", "Length is not the stream's"),
    "not-escaped": (b"(LINE 0001 OF", b"(LINE(0001 OF", "a string not escaped"),
}


@pytest.mark.parametrize("name", list(DAMAGE))
def test_the_reader_notices_a_damaged_file(name, pdfs):
    old, new, why = DAMAGE[name]
    assert old in pdfs["81-lines"]
    with pytest.raises(Broken, match=re.escape(why)):
        read(pdfs["81-lines"].replace(old, new, 1))


def test_the_reader_notices_a_changed_line(pdfs):
    changed = pdfs["81-lines"].replace(b"LINE 0042", b"LINE 0043", 1)
    assert read(changed) != expected(*DOCUMENTS["81-lines"])


def words_of(lines: list[str]) -> list[list[str]]:
    return [line.split() for line in lines if line.split()]


@pytest.mark.parametrize("name", ["statement", "81-lines", "801-lines", "column-1-is-text", "euro", "100-columns"])
def test_pdftotext_reads_the_same_lines(name, pdfs, tmp_path):
    """Its -layout mode keeps the lines and their order, not the exact runs of blanks."""
    tool = shutil.which("pdftotext")
    if tool is None:
        pytest.skip("no pdftotext on this machine")
    (tmp_path / "t.pdf").write_bytes(pdfs[name])
    got = subprocess.run(
        [tool, "-layout", "-enc", "UTF-8", str(tmp_path / "t.pdf"), "-"], capture_output=True, check=True
    )
    assert got.stderr == b""
    pages = got.stdout.decode("utf-8").split("\f")[:-1]
    want = expected(*DOCUMENTS[name])
    assert [words_of(p.split("\n")) for p in pages] == [words_of([text for _, _, text in p]) for p in want]


def ghostscript(tool: str, path: Path) -> tuple[int, str]:
    argv = [tool, "-dBATCH", "-dNOPAUSE", "-dSAFER", "-dPDFSTOPONERROR", "-sDEVICE=nullpage", str(path)]
    got = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return got.returncode, got.stdout


def test_ghostscript_draws_every_page_without_a_warning(pdfs, tmp_path):
    tool = shutil.which("gs")
    if tool is None:
        pytest.skip("no Ghostscript (gs) on this machine")
    path = tmp_path / "t.pdf"
    for name in ("statement", "81-lines", "latin-1", "all-blank"):
        path.write_bytes(pdfs[name])
        rc, log = ghostscript(tool, path)
        pages = len(expected(*DOCUMENTS[name]))
        assert (rc, log.count("\nPage "), "****" in log) == (0, pages, False), log
    path.write_bytes(pdfs["81-lines"].replace(b"0000000009 00000 n", b"0000000010 00000 n"))
    rc, log = ghostscript(tool, path)
    assert rc != 0 or "****" in log, "Ghostscript did not notice a wrong offset: " + log
