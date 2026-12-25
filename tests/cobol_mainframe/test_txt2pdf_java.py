"""The TXT2PDF step's PDF writer (cobolrt/job/Txt2pdf.java), read back by readers that share no code with it: the small
one of tests/tools/txt2pdf_reader.py, which always runs, and pdftotext and Ghostscript where the machine has
them. The expected page (80 lines of 100 columns, half-inch margins, Courier 9) is worked out from the defaults in the TXT2PDF
user manual, not from the writer.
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
from txt2pdf_reader import Broken, expected, ghostscript, read, words_of  # noqa: E402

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
