"""#10909, proto `idioms`: CardDemo's DISPLAY-IO-STATUS paragraph, its flag-encoded status check and its read loop.

The text passes match the finished Java exactly; these tests pin what they take, what they remove, and the behaviour
of the new form against the old one (the harness proves the programs end to end)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import house_idioms as H
from gitgalaxy.tools.cobol_to_java.det import idiomatic

PARAGRAPH = """    /** 9910-DISPLAY-IO-STATUS. */
    private void p9910DisplayIoStatus() {
        // IF IO-STATUS NOT NUMERIC OR IO-STAT1 = '9'
        if ((!(Cobol.isNumeric(pack_ioStatus(), CS)) || ioStat1.equals("9"))) {
            // MOVE IO-STAT1 TO IO-STATUS-04(1:1)
            Cobol.move(ioStat1, ioStatus04.ref(1, Integer.valueOf(1)), CS);
            // MOVE 0 TO TWO-BYTES-BINARY
            pack_twoBytesAlpha();
            Cobol.move(D0, twoBytesBinary, CS);
            unpack_twoBytesAlpha();
            // MOVE IO-STAT2 TO TWO-BYTES-RIGHT
            twoBytesRight = ioStat2;
            // MOVE TWO-BYTES-BINARY TO IO-STATUS-0403
            pack_twoBytesAlpha();
            Cobol.move(twoBytesBinary, ioStatus0403, CS);
            // DISPLAY 'FILE STATUS IS: NNNN' IO-STATUS-04
            Sysout.display("FILE STATUS IS: NNNN", Cobol.displayText(ioStatus04, CS));
        } else {
            // MOVE '0000' TO IO-STATUS-04
            Cobol.move("0000", ioStatus04, CS);
            // MOVE IO-STATUS TO IO-STATUS-04(3:2)
            pack_ioStatus();
            Cobol.move(ioStatus, ioStatus04.ref(3, Integer.valueOf(2)), CS);
            // DISPLAY 'FILE STATUS IS: NNNN' IO-STATUS-04
            Sysout.display("FILE STATUS IS: NNNN", Cobol.displayText(ioStatus04, CS));
        }
        // EXIT
    }
"""

CLASS = """public class DemoService {
    private static final byte[] IMAGE_s_IO_STATUS = Base64.getDecoder().decode(String.join("",
            "ICA="));
    private static final byte[] IMAGE_s_TWO_BYTES_BINARY = Base64.getDecoder().decode(String.join("",
            "AAA="));
    private static final byte[] IMAGE_s_IO_STATUS_04 = Base64.getDecoder().decode(String.join("",
            "MDAwMA=="));
    private final Storage s_IO_STATUS = new Storage(IMAGE_s_IO_STATUS.length);
    private final Storage s_TWO_BYTES_BINARY = new Storage(IMAGE_s_TWO_BYTES_BINARY.length);
    private final Storage s_IO_STATUS_04 = new Storage(IMAGE_s_IO_STATUS_04.length);
    private final Field ioStatus = Field.group(s_IO_STATUS, 0, 2);
    private final Field twoBytesBinary = Field.binary(s_TWO_BYTES_BINARY, 0, 4, 0, false, false);
    private final Field twoBytesAlpha = Field.group(s_TWO_BYTES_BINARY, 0, 2);
    private final Field ioStatus04 = Field.group(s_IO_STATUS_04, 0, 4);
    private final Field ioStatus0401 = Field.zoned(s_IO_STATUS_04, 0, 1, 0, false, false, false);
    private final Field ioStatus0403 = Field.zoned(s_IO_STATUS_04, 1, 3, 0, false, false, false);
    private String ioStat1;  // IO-STAT1 PIC X
    private String ioStat2;  // IO-STAT2 PIC X
    private String twoBytesLeft;  // TWO-BYTES-LEFT PIC X
    private String twoBytesRight;  // TWO-BYTES-RIGHT PIC X

    /** IO-STATUS's bytes, its typed fields written into them first. */
    private Field pack_ioStatus() {
        Cobol.putText(Field.alphanumeric(s_IO_STATUS, 0, 1, false), ioStat1, CS);
        return ioStatus;
    }

    /** TWO-BYTES-ALPHA's bytes, its typed fields written into them first. */
    private Field pack_twoBytesAlpha() {
        Cobol.putText(Field.alphanumeric(s_TWO_BYTES_BINARY, 0, 1, false), twoBytesLeft, CS);
        return twoBytesAlpha;
    }

    /** TWO-BYTES-ALPHA's typed fields, read back from its bytes (after a statement wrote them). */
    private void unpack_twoBytesAlpha() {
        twoBytesLeft = Cobol.text(Field.alphanumeric(s_TWO_BYTES_BINARY, 0, 1, false), CS);
    }

    private void initialState() {
        System.arraycopy(IMAGE_s_IO_STATUS, 0, s_IO_STATUS.bytes, 0, IMAGE_s_IO_STATUS.length);
        System.arraycopy(IMAGE_s_TWO_BYTES_BINARY, 0, s_TWO_BYTES_BINARY.bytes, 0, IMAGE_s_TWO_BYTES_BINARY.length);
        System.arraycopy(IMAGE_s_IO_STATUS_04, 0, s_IO_STATUS_04.bytes, 0, IMAGE_s_IO_STATUS_04.length);
        ioStat1 = " ";
        twoBytesLeft = "\\000";
        twoBytesRight = "\\000";
    }

@PARA@
}
"""


def _java(paragraph: str = PARAGRAPH, extra: str = "") -> str:
    return CLASS.replace("@PARA@", paragraph + extra)


def test_paragraph_becomes_one_call_and_helper() -> None:
    out, n = H.file_status_display(_java())
    assert n == 1
    assert 'Sysout.display("FILE STATUS IS: NNNN", fileStatusNnnn(pack_ioStatus().raw()));' in out
    assert out.count("private static String fileStatusNnnn(byte[] status)") == 1
    assert "pack_ioStatus" in out and "IMAGE_s_IO_STATUS = " in out  # IO-STATUS itself stays


def test_helper_items_go_with_it() -> None:
    out, _ = H.file_status_display(_java())
    for gone in ("twoBytes", "TWO_BYTES", "ioStatus04", "IO_STATUS_04", "ioStatus0401", "ioStatus0403"):
        assert gone not in out, gone


def test_another_use_of_a_helper_item_keeps_the_program_as_translated() -> None:
    other = "    private void other() {\n        // MOVE 1 TO TWO-BYTES-BINARY\n        Cobol.move(D1, twoBytesBinary, CS);\n    }\n"
    java = _java(extra=other)
    assert H.file_status_display(java) == (java, 0)


@pytest.mark.parametrize(
    "old,new",
    [
        (
            '"FILE STATUS IS: NNNN", Cobol.displayText(ioStatus04, CS));\n        } else',
            '"FILE STATUS: NNNN", Cobol.displayText(ioStatus04, CS));\n        } else',
        ),
        ('ioStat1.equals("9")', 'ioStat1.equals("8")'),
        ('Cobol.move("0000", ioStatus04, CS)', 'Cobol.move("0001", ioStatus04, CS)'),
        ("twoBytesRight = ioStat2;", "twoBytesRight = ioStat1;"),
        (
            "Cobol.move(ioStatus, ioStatus04.ref(3, Integer.valueOf(2)), CS)",
            "Cobol.move(ioStatus, ioStatus04.ref(2, Integer.valueOf(2)), CS)",
        ),
    ],
)
def test_one_differing_statement_is_not_the_idiom(old: str, new: str) -> None:
    assert old in PARAGRAPH
    java = _java(PARAGRAPH.replace(old, new, 1))
    assert H.file_status_display(java) == (java, 0)


def test_not_the_idiom_at_all() -> None:
    java = "public class A {\n    private void p() {\n    }\n}\n"
    assert H.file_status_display(java) == (java, 0)


def _expected(text: str, second: int) -> str:
    """The COBOL's answer, from its statements (`text`: the two status bytes decoded in the record charset): IO-STATUS
    NOT NUMERIC OR IO-STAT1 = '9' keeps the first byte and MOVEs the TWO-BYTES-BINARY halfword (high byte 0, low byte
    IO-STAT2, read big-endian) to a PIC 999; any other status is '00' and its two bytes."""
    if not all("0" <= c <= "9" for c in text) or text[0] == "9":
        return text[0] + f"{second % 1000:03d}"
    return "00" + text


MAIN = """import java.nio.charset.Charset;
public class Main {
    private static final Charset CS = Charset.forName("@CS@");
@HELPER@
    private static String codes(String s) {
        StringBuilder b = new StringBuilder();
        for (char c : s.toCharArray()) b.append(b.length() == 0 ? "" : ",").append((int) c);
        return b.toString();
    }

    public static void main(String[] a) {
        for (int x = 0; x < 256; x++) {
            for (int y = 0; y < 256; y++) {
                byte[] st = {(byte) x, (byte) y};
                System.out.println(y + " " + codes(new String(st, CS)) + " " + codes(fileStatusNnnn(st)));
            }
        }
    }
}
"""


def _chars(codes: str) -> str:
    return "".join(chr(int(c)) for c in codes.split(","))


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
@pytest.mark.parametrize("charset", ["ISO-8859-1", "IBM037"])
def test_the_helper_matches_the_cobol_for_every_status(tmp_path: Path, charset: str) -> None:
    src = tmp_path / "Main.java"
    src.write_text(MAIN.replace("@CS@", charset).replace("@HELPER@", H.HELPER), encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    lines = run.stdout.decode().splitlines()
    assert len(lines) == 65536
    for line in lines:
        second, text, got = line.split(" ")
        assert _chars(got) == _expected(_chars(text), int(second)), line


# --- the status check and the read loop --------------------------------------------------------------------------

OPEN = """    /** 0000-OPEN. */
    private void p0000Open() {
        // MOVE 8 TO APPL-RESULT
        applResult = 8L;
        // OPEN INPUT IN-FILE
        port("open");
        // IF IN-STATUS = '00'
        if (Cobol.compare(st, "00", CS) == 0) {
            // MOVE 0 TO APPL-RESULT
            applResult = 0L;
        } else {
            // MOVE 12 TO APPL-RESULT
            applResult = 12L;
        }
        // IF APPL-AOK
        if (isApplAok()) {
            // CONTINUE
        } else {
            // DISPLAY 'ERROR OPENING'
            log("ERROR OPENING " + st);
        }
    }
"""

READ = """    /** 1000-GET-NEXT. */
    private void p1000GetNext() {
        // READ IN-FILE
        port("read");
        // IF IN-STATUS = '00'
        if (Cobol.compare(st, "00", CS) == 0) {
            // MOVE 0 TO APPL-RESULT
            applResult = 0L;
        } else {
            // ELSE IF IN-STATUS = '10'
            if (Cobol.compare(st, "10", CS) == 0) {
                // MOVE 16 TO APPL-RESULT
                applResult = 16L;
            } else {
                // MOVE 12 TO APPL-RESULT
                applResult = 12L;
            }
        }
        // IF APPL-AOK
        if (isApplAok()) {
            // CONTINUE
        } else {
            // ELSE IF APPL-EOF
            if (isApplEof()) {
                // MOVE 'Y' TO END-OF-FILE
                endOfFile = "Y";
            } else {
                // DISPLAY 'ERROR READING'
                log("ERROR READING " + st);
            }
        }
    }
"""

EVALUATE = """    /** 0550-DATE-READ. */
    private void p0550DateRead() {
        port("date");
        // EVALUATE IN-STATUS
        if ((Cobol.compare(st, "00", CS) == 0)) {
            // MOVE 0 TO APPL-RESULT
            applResult = 0L;
        } else if ((Cobol.compare(st, "10", CS) == 0)) {
            // MOVE 16 TO APPL-RESULT
            applResult = 16L;
        } else if (true) {
            // MOVE 12 TO APPL-RESULT
            applResult = 12L;
        }
        // IF APPL-AOK
        if (isApplAok()) {
            // DISPLAY 'Reporting'
            log("Reporting");
        } else {
            if (isApplEof()) {
                endOfFile = "Y";
            } else {
                log("ERROR DATE " + st);
            }
        }
    }
"""

CLOSE = """    /** 9000-CLOSE. */
    private void p9000Close() {
        // ADD 8 TO ZERO GIVING APPL-RESULT
        BigDecimal v3 = D8.add(BigDecimal.ZERO);
        applResult = Cobol.binary(v3, 9, true, false, CS);
        port("close");
        // IF IN-STATUS = '00'
        if (Cobol.compare(st, "00", CS) == 0) {
            // SUBTRACT APPL-RESULT FROM APPL-RESULT
            BigDecimal t5 = BigDecimal.valueOf(applResult);
            applResult = Cobol.binary(BigDecimal.valueOf(applResult).subtract(t5), 9, true, false, CS);
        } else {
            // ADD 12 TO ZERO GIVING APPL-RESULT
            BigDecimal v7 = D12.add(BigDecimal.ZERO);
            applResult = Cobol.binary(v7, 9, true, false, CS);
        }
        // IF APPL-AOK
        if (isApplAok()) {
            // CONTINUE
        } else {
            log("ERROR CLOSING " + st);
        }
    }
"""

LOOP = """    private void main() {
        p0000Open();
        // PERFORM UNTIL END-OF-FILE = 'Y'
        while (!(endOfFile.equals("Y"))) {
            // IF END-OF-FILE = 'N'
            if (endOfFile.equals("N")) {
                // PERFORM 1000-GET-NEXT
                p1000GetNext();
                // IF END-OF-FILE = 'N'
                if (endOfFile.equals("N")) {
                    log("RECORD");
                }
            }
        }
        p9000Close();
    }
"""

PROGRAM = """public class Demo {
    private static final Object CS = null;
    private static final BigDecimal D8 = new BigDecimal("8");
    private static final BigDecimal D12 = new BigDecimal("12");
    private String st = "00";
    private String endOfFile = "N";
    private long applResult;  // APPL-RESULT PIC S9(9) BINARY
    private final Deque<String> statuses = new ArrayDeque<>();
    private final StringBuilder trace = new StringBuilder();

    private void initialState() {
        endOfFile = "N";
        applResult = 0L;
    }

    private void log(String s) {
        trace.append(s).append(';');
    }

    private void port(String verb) {
        st = statuses.isEmpty() ? "10" : statuses.pop();
        log(verb);
    }

@PARAS@
    /** 88 APPL-AOK of APPL-RESULT. */
    private boolean isApplAok() { return applResult == 0L; }

    /** 88 APPL-EOF of APPL-RESULT. */
    private boolean isApplEof() { return applResult == 16L; }

}
"""


def _program(*paragraphs: str) -> str:
    return PROGRAM.replace("@PARAS@", "\n".join(paragraphs or (LOOP, OPEN, READ, EVALUATE, CLOSE)))


def test_status_checks_test_the_status_and_drop_the_flag() -> None:
    out, n = H.status_checks(_program())
    assert n == 4
    for gone in ("applResult", "isApplAok", "isApplEof", "APPL-RESULT PIC", "v3", "t5", "v7"):
        assert gone not in out, gone
    assert "if (Cobol.compare(st, \"00\", CS) != 0) {\n            // DISPLAY 'ERROR OPENING'" in out
    assert "if (Cobol.compare(st, \"10\", CS) == 0) {\n            // MOVE 'Y' TO END-OF-FILE" in out
    assert '} else if (Cobol.compare(st, "00", CS) != 0) {' in out  # a read with nothing to do on success
    assert "if ((Cobol.compare(st, \"00\", CS) == 0)) {\n            // DISPLAY 'Reporting'" in out
    assert '} else if ((Cobol.compare(st, "10", CS) == 0)) {' in out


@pytest.mark.parametrize(
    "old,new",
    [
        ("applResult = 12L;", "applResult = 4L;"),
        ("applResult = 16L;", "applResult = 8L;"),
        ('Cobol.compare(st, "10", CS)', 'Cobol.compare(endOfFile, "10", CS)'),
        ('Cobol.compare(st, "10", CS)', 'Cobol.compare(st, "00", CS)'),
        ("        // IF APPL-AOK\n", "        log(st);\n"),  # a statement between the two IFs
        ('log("ERROR CLOSING " + st);', 'log("APPL " + applResult);'),  # another reader of the flag
    ],
)
def test_anything_else_keeps_the_whole_program(old: str, new: str) -> None:
    java = _program()
    assert old in java
    java = java.replace(old, new, 1)
    assert H.status_checks(java) == (java, 0)


def test_a_success_branch_performing_a_flag_writer_keeps_the_program() -> None:
    java = _program(OPEN, READ.replace("applResult = 0L;\n", "applResult = 0L;\n            p0000Open();\n", 1))
    assert H.status_checks(java) == (java, 0)


def test_the_guard_of_a_literal_flag_loop_goes() -> None:
    out, n = H.read_loops(_program())
    assert n == 1
    loop = """        while (!(endOfFile.equals("Y"))) {
            // IF END-OF-FILE = 'N'
            // PERFORM 1000-GET-NEXT
            p1000GetNext();"""
    assert loop in out
    assert out.count('if (endOfFile.equals("N")) {') == 1  # the one after the read stays


@pytest.mark.parametrize(
    "old,new",
    [
        ('endOfFile = "Y";', "endOfFile = st;"),
        ("                    log(\"RECORD\");\n                }\n            }\n",
         "                    log(\"RECORD\");\n                }\n            } else {\n                log(st);\n            }\n"),
    ],
)  # fmt: skip
def test_a_loop_guard_that_may_fail_stays(old: str, new: str) -> None:
    java = _program()
    assert old in java
    java = java.replace(old, new, 1)
    assert H.read_loops(java) == (java, 0)


RUNNER = """import java.math.BigDecimal;
import java.util.*;
public class Main {
    static class Cobol {
        static int compare(String a, String b, Object cs) { return a.compareTo(b); }
        static long binary(BigDecimal v, int d, boolean s, boolean t, Object cs) { return v.longValue(); }
    }
@CLASSES@
    public static void main(String[] a) {
        String[] codes = {"00", "10", "23", "35", "9A"};
        for (String open : codes)
            for (String read : codes)
                for (String date : codes)
                    for (String close : codes) {
                        List<String> in = List.of(open, read, "00", date, close);
                        A before = new A();
                        B after = new B();
                        before.statuses.addAll(in);
                        after.statuses.addAll(in);
                        before.main();
                        before.p0550DateRead();
                        after.main();
                        after.p0550DateRead();
                        if (!before.trace.toString().equals(after.trace.toString()))
                            throw new AssertionError(in + " " + before.trace + " / " + after.trace);
                    }
        System.out.println("same");
    }
}
"""


def test_apply_takes_both_forms() -> None:
    out, n = H.apply(_program())
    assert n == 5
    assert "applResult" not in out


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_new_form_does_what_the_old_one_did(tmp_path: Path) -> None:
    old = _program()
    classes = [
        j.replace("public class Demo", f"static class {name}") for name, j in (("A", old), ("B", H.apply(old)[0]))
    ]
    src = tmp_path / "Main.java"
    src.write_text(RUNNER.replace("@CLASSES@", "\n".join(classes)), encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode().strip() == "same"


# --- the file-error tail -----------------------------------------------------------------------------------------


def _site(source: str, *, pack: str = "", z: bool = False, message: str = "ERROR") -> str:
    """One paragraph ending in the tail, as the structured translator writes it."""
    show, abend = ("zShow", "zAbend") if z else ("p9910Show", "p9999Abend")
    names = ("Z-DISPLAY-IO-STATUS", "Z-ABEND-PROGRAM") if z else ("9910-DISPLAY-IO-STATUS", "9999-ABEND-PROGRAM")
    packed = f"            pack_{pack}();\n" if pack else ""
    return f"""        if (failed) {{
            // DISPLAY '{message}'
            log("{message}");
            // MOVE X-STATUS TO IO-STATUS
            pack_ioStatus();
{packed}            Cobol.move({source}, ioStatus, CS);
            unpack_ioStatus();
            // PERFORM {names[0]}
            {show}();
            // PERFORM {names[1]}
            {abend}();
        }}
"""


SITES = (
    _site("inStatus", pack="inStatus"),
    _site("outStatus", message="OTHER"),
    _site('"23"', message="INVALID"),
)


def _tails(sites: tuple[str, ...] = SITES, *, z: bool = False) -> str:
    show, abend = ("zShow", "zAbend") if z else ("p9910Show", "p9999Abend")
    paragraphs = "".join(f"    void p{k}(boolean failed) {{\n{s}    }}\n\n" for k, s in enumerate(sites))
    return f"""public class Demo {{
    private final Field ioStatus = Field.group(s_IO, 0, 2);
    private final Field inStatus = Field.group(s_IN, 0, 2);
    private final Field outStatus = Field.alphanumeric(s_OUT, 0, 2, false);
    private final StringBuilder trace = new StringBuilder();

    private void log(String s) {{
        trace.append(s).append(';');
    }}

    private Field pack_ioStatus() {{
        return ioStatus;
    }}

    private Field pack_inStatus() {{
        inStatus.putRaw(typedIn.getBytes(CS));
        return inStatus;
    }}

    private void unpack_ioStatus() {{
        typedIo = new String(ioStatus.raw(), CS);
    }}

{paragraphs}    private void {show}() {{
        // DISPLAY 'FILE STATUS IS: NNNN' for IO-STATUS (idiom: file status as four digits)
        Sysout.display("FILE STATUS IS: NNNN", fileStatusNnnn(pack_ioStatus().raw()));
    }}

{H.HELPER}
    private void {abend}() {{
        log("ABENDING " + typedIo);
        if (true) throw CobolAbend.user(999, "CEE3ABD");
    }}
}}
"""


@pytest.mark.parametrize("z", [False, True])
def test_each_tail_becomes_one_call_and_the_message_stays(z: bool) -> None:
    sites = tuple(s.replace("p9910Show", "zShow").replace("p9999Abend", "zAbend") for s in SITES) if z else SITES
    if z:
        sites = tuple(s.replace("9910-", "Z-").replace("9999-", "Z-") for s in sites)
    out, n = H.file_error_tails(_tails(sites, z=z))
    assert n == 3
    for call in ("pack_inStatus()", "outStatus", '"23"'):
        assert f"            abendWithFileStatus({call});\n" in out
    for kind in ("Field", "String"):
        assert out.count(f"private void abendWithFileStatus({kind} shownStatus) {{") == 1
    assert out.count("Cobol.move(") == 2  # the helpers'
    for kept in ('log("OTHER");', "// MOVE X-STATUS TO IO-STATUS", "// PERFORM "):
        assert kept in out


@pytest.mark.parametrize(
    "old,new",
    [
        ("p9910Show();\n            // PERFORM", 'p9910Show();\n            log("x");\n            // PERFORM'),
        ('        if (true) throw CobolAbend.user(999, "CEE3ABD");\n', ""),  # an abend that returns
        ("Field.alphanumeric(s_OUT,", "Field.alphanumeric(s_IO,"),  # a source on IO-STATUS's storage
        ("private final Field outStatus", "private Field outStatus"),  # storage unknown
        ("Field pack_inStatus()", "void pack_inStatus()"),
        ("private void log(", "private void abendWithFileStatus("),  # the name is taken
        ("String s) {", "String shownStatus) {"),  # so is the parameter's
        ("fileStatusNnnn(pack_ioStatus().raw())", "pack_ioStatus().raw()"),  # not the rewritten display paragraph
    ],
)
def test_a_tail_that_is_not_safe_keeps_the_program(old: str, new: str) -> None:
    java = _tails()
    assert old in java
    java = java.replace(old, new)
    assert H.file_error_tails(java) == (java, 0)


def test_one_tail_or_two_abend_paragraphs_are_not_the_idiom() -> None:
    for sites in (SITES[:1], (SITES[0], SITES[1].replace("p9999Abend", "otherAbend"))):
        java = _tails(sites)
        assert H.file_error_tails(java) == (java, 0)


STUBS = """import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
public class Main {
    static final Charset CS = StandardCharsets.ISO_8859_1;
    static final byte[] s_IO = new byte[2], s_IN = new byte[2], s_OUT = new byte[2];
    static String typedIn, typedIo;
    static final StringBuilder shown = new StringBuilder();
    static class Field {
        final byte[] b;
        Field(byte[] b) { this.b = b; }
        static Field group(byte[] s, int o, int l) { return new Field(s); }
        static Field alphanumeric(byte[] s, int o, int l, boolean j) { return new Field(s); }
        byte[] raw() { return b.clone(); }
        void putRaw(byte[] v) { System.arraycopy(v, 0, b, 0, b.length); }
    }
    static class Cobol {
        static void move(Field from, Field to, Charset cs) { to.putRaw(from.raw()); }
        static void move(String literal, Field to, Charset cs) { to.putRaw(literal.getBytes(cs)); }
    }
    static class Sysout {
        static void display(Object a, Object b) { shown.append(a).append(b).append(';'); }
    }
    static class CobolAbend extends RuntimeException {
        static CobolAbend user(int code, String by) { return new CobolAbend(); }
    }
@CLASSES@
    static String run(Runnable paragraph, StringBuilder trace) {
        shown.setLength(0);
        trace.setLength(0);
        String end = "returned";
        try {
            paragraph.run();
        } catch (CobolAbend e) {
            end = "abend";
        }
        return end + " " + trace + " " + shown + " " + new String(s_IO, CS);
    }

    public static void main(String[] args) {
        for (String code : new String[] {"00", "23", "35", "9A"}) {
            for (int p = 0; p < 3; p++) {
                for (boolean failed : new boolean[] {false, true}) {
                    A a = new A();
                    B b = new B();
                    typedIn = code;
                    Field.group(s_OUT, 0, 2).putRaw(code.getBytes(CS));
                    Runnable[] old = {() -> a.p0(failed), () -> a.p1(failed), () -> a.p2(failed)};
                    Runnable[] now = {() -> b.p0(failed), () -> b.p1(failed), () -> b.p2(failed)};
                    String before = run(old[p], a.trace);
                    String after = run(now[p], b.trace);
                    if (!before.equals(after)) throw new AssertionError(code + p + " " + before + " / " + after);
                }
            }
        }
        System.out.println("same");
    }
}
"""


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_tail_call_does_what_the_tail_did(tmp_path: Path) -> None:
    old = _tails()
    new = H.file_error_tails(old)[0]
    classes = [j.replace("public class Demo", f"static class {n}") for n, j in (("A", old), ("B", new))]
    src = tmp_path / "Main.java"
    src.write_text(STUBS.replace("@CLASSES@", "\n".join(classes)), encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode().strip() == "same"


# --- the incident report -----------------------------------------------------------------------------------------


def _link(pad: str, record: str, port: str, n: int, program: str = "'ERRQ'") -> str:
    """One LINK of a program without HANDLE, as the structured translator writes it."""
    name = record.upper()
    lines = f"""// EXEC CICS LINK PROGRAM({program}) COMMAREA({name}) LENGTH(LENGTH OF {name}) END-EXEC
pack_{record}();
try {{
    String lr{n} = ports.{port}();
    String exit{n} = task.abendExit();
    if (exit{n} != null) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");
    if (task.ended()) throw abended();
    Cobol.store(eibresp, BigDecimal.valueOf(DetCics.resp(lr{n})), false, CS);
    Cobol.store(eibresp2, BigDecimal.valueOf(task.transferResp2()), false, CS);
    if (DetCics.resp(lr{n}) != 0) {{
        int to = condition(DetCics.condition(DetCics.resp(lr{n})));
        if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");
    }}
}} finally {{
    unpack_{record}();
}}"""
    return "".join(f"{pad}{line}\n" for line in lines.split("\n"))


def _report(*, program: str = "'ERRQ'", head: str = "bad file", text: str = "text", area: str = "area") -> str:
    ports = "".join(
        f"""        public String send{k}() {{
            log.append("send{k} " + {record}Item + ';');
            if (fails == {k}) throw new CobolAbend();
            return reply;
        }}
"""
        for k, record in ((1, text), (2, area), (3, area))
    )
    units = "".join(
        f"""    private void pack_{r}() {{
        log.append("pack {r};");
    }}

    private void unpack_{r}() {{
        log.append("unpack {r};");
    }}

"""
        for r in (text, area)
    )
    return f"""public class Demo {{
    final StringBuilder log = new StringBuilder();
    final Task task = new Task();
    final Ports ports = new Ports();
    Object eibresp = "eibresp", eibresp2 = "eibresp2";
    int length, fails;
    String reply = "0", {text}Item = "t", {area}Item = "a";

    class Ports {{
{ports}    }}

    private RuntimeException abended() {{
        return new CobolAbend();
    }}

    private int condition(String name) {{
        log.append("condition " + name + ';');
        return -1;
    }}

{units}    void report() {{
        // MOVE '{head}' TO TEXT
        log.append("{head};");
{_link("        ", text, "send1", 7, program)}        if (length > 0) {{
            if (length < 91) {{
{_link("                ", area, "send2", 11, program)}            }} else {{
{_link("                ", area, "send3", 15, program)}            }}
        }}
        // EXIT
    }}
}}
"""


@pytest.mark.parametrize(
    "names",
    [{}, {"head": "bad row", "text": "message", "area": "caller", "program": "ERRPGM"}],
    ids=["literal", "data-name"],
)
def test_the_report_links_become_one_method(names: dict[str, str]) -> None:
    out, n = H.incident_reports(_report(**names))
    text, area = names.get("text", "text"), names.get("area", "area")
    assert n == 3
    assert f"        linkErrorQueue(() -> ports.send1(), () -> unpack_{text}());\n" in out
    for port in ("send2", "send3"):
        assert f"                linkErrorQueue(() -> ports.{port}(), () -> unpack_{area}());\n" in out
    assert out.count("task.abendExit()") == 1  # the helper's
    assert out.count(f"        pack_{text}();\n") == 1 and out.count("// EXEC CICS LINK") == 3
    assert H.incident_reports(out) == (out, 0)


@pytest.mark.parametrize(
    "old,new",
    [
        ("DetCics.resp(lr11) != 0", "DetCics.resp(lr11) > 0"),  # one block differs
        ('if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");', "go(to);"),
        ("} finally {\n                    unpack_area();", "} finally {\n                    unpack_text();"),
        ("LINK PROGRAM('ERRQ') COMMAREA(AREA)", "LINK PROGRAM('OTHER') COMMAREA(AREA)"),
        ("} else {", "}\n            if (length > 90) {"),  # not the two arms of one IF
        ("int length, fails;", "int length, fails, linkErrorQueue;"),  # the name is taken
    ],
)
def test_another_shape_keeps_the_program(old: str, new: str) -> None:
    java = _report()
    assert old in java
    java = java.replace(old, new, 1)
    assert H.incident_reports(java) == (java, 0)


def test_two_links_or_two_report_paragraphs_are_not_the_idiom() -> None:
    java = _report()
    two = java.replace(_link("                ", "area", "send3", 15), "")
    body = java[java.index("    void report() {") : java.rindex("}\n")]
    twice = java.replace(body, body + body.replace("void report()", "void again()"))
    for other in (two, twice):
        assert other != java
        assert H.incident_reports(other) == (other, 0)


REPORT_RUNNER = """import java.math.BigDecimal;
public class Main {
    static final Object CS = null;
    static class CobolAbend extends RuntimeException {}
    static class Task {
        String exit;
        boolean ended;
        String abendExit() { return exit; }
        boolean ended() { return ended; }
        int transferResp2() { return 3; }
    }
    static class DetCics {
        static int resp(String reply) { return Integer.parseInt(reply); }
        static String condition(int resp) { return "R" + resp; }
    }
    static class Cobol {
        static StringBuilder log;
        static void store(Object item, BigDecimal value, boolean rounded, Object cs) {
            log.append(item + "=" + value + ';');
        }
    }
@CLASSES@
    public static void main(String[] args) {
        for (int length : new int[] {0, 50, 91})
            for (String reply : new String[] {"0", "27"})
                for (int end = 0; end < 3; end++)
                    for (int fails = 0; fails <= 3; fails++) {
                        A a = new A();
                        B b = new B();
                        a.length = b.length = length;
                        a.reply = b.reply = reply;
                        a.fails = b.fails = fails;
                        a.task.ended = b.task.ended = end == 1;
                        a.task.exit = b.task.exit = end == 2 ? "x" : null;
                        String before = run(a::report, a.log);
                        String after = run(b::report, b.log);
                        if (!before.equals(after)) throw new AssertionError(before + " / " + after);
                    }
        System.out.println("same");
    }

    static String run(Runnable paragraph, StringBuilder log) {
        Cobol.log = log;
        String end = "returned";
        try {
            paragraph.run();
        } catch (RuntimeException e) {
            end = e.getClass().getName() + " " + e.getMessage();
        }
        return end + " " + log;
    }
}
"""


def test_the_leaf_pass_still_sees_the_write_back() -> None:
    """`--idiomatic` must not take the paragraph for a leaf: the write-back and a port can write the items it reads."""
    java = _report().replace("    void report() {\n", "    private void report() {\n        log.append(stamp);\n")
    java = java.replace("public class Demo {\n", "public class Demo {\n    private String stamp;\n")
    java += "    private void run() {\n        report();\n    }\n"
    java = java.replace("private void pack_", "private Field pack_")  # as translated: not a leaf's callee
    out, n = H.incident_reports(java)
    assert n == 3
    _, changes = idiomatic.parameterize_leaf_methods(out)
    assert "report" not in [c["method"] for c in changes]


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_report_method_does_what_the_links_did(tmp_path: Path) -> None:
    old = _report()
    new = H.incident_reports(old)[0]
    classes = [j.replace("public class Demo", f"static class {n}") for n, j in (("A", old), ("B", new))]
    src = tmp_path / "Main.java"
    src.write_text(REPORT_RUNNER.replace("@CLASSES@", "\n".join(classes)), encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode().strip() == "same"


# --- the checked LINK --------------------------------------------------------------------------------------------


def _bare(pad: str, port: str, n: int) -> str:
    """A LINK whose commarea is the program's own: no record to pack, so no `try`."""
    lines = f"""// EXEC CICS LINK PROGRAM('NEXT') COMMAREA(DFHCOMMAREA) LENGTH(32500) END-EXEC
String lr{n} = ports.{port}();
String exit{n} = task.abendExit();
if (exit{n} != null) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");
if (task.ended()) throw abended();
Cobol.store(eibresp, BigDecimal.valueOf(DetCics.resp(lr{n})), false, CS);
Cobol.store(eibresp2, BigDecimal.valueOf(task.transferResp2()), false, CS);
if (DetCics.resp(lr{n}) != 0) {{
    int to = condition(DetCics.condition(DetCics.resp(lr{n})));
    if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");
}}"""
    return "".join(f"{pad}{line}\n" for line in lines.split("\n"))


def _sites(*sites: str) -> str:
    """`_report()`'s class with `report()` made of these LINK sites."""
    java = _report()
    head, body = "    void report() {\n", "".join(sites)
    return f"{java[: java.index(head)]}{head}{body}    }}\n}}\n"


BARE = (_bare("        ", "send1", 4), _bare("        ", "send2", 8))
TRIED = (_link("        ", "text", "send1", 7), _link("        ", "area", "send2", 11))


@pytest.mark.parametrize("sites", [BARE, TRIED, (BARE[0], TRIED[1])], ids=["bare", "try", "mixed"])
def test_the_checks_after_a_link_become_one_method(sites: tuple[str, str]) -> None:
    java = _sites(*sites)
    out, n = H.checked_links(java)
    assert n == 2
    for port in ("send1", "send2"):
        assert f"linkReturned(ports.{port}());\n" in out
    assert out.count("task.abendExit()") == 1 and "    private void linkReturned(String reply) {\n" in out
    assert out.count("unpack_area();") == java.count("unpack_area();")  # the write-back stays at its site
    assert H.checked_links(out) == (out, 0)


def test_the_report_method_and_one_more_link_share_the_checks() -> None:
    java = _report().replace("        // EXIT\n", _bare("        ", "send1", 19) + "        // EXIT\n")
    out, n = H.apply(java)
    assert n == 5  # three report LINKs, then the helper's checks and the other site's
    assert "        linkReturned(link.get());\n" in out and "        linkReturned(ports.send1());\n" in out
    assert out.count("task.abendExit()") == 1


@pytest.mark.parametrize(
    "old,new",
    [
        ("DetCics.resp(lr8) != 0", "DetCics.resp(lr8) > 0"),
        ('if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");', "go(to);"),
        ("if (task.ended()) throw abended();", "if (task.ended()) return;"),
        ("LINK PROGRAM('NEXT')", "XCTL PROGRAM('NEXT')"),
        ("        // EXEC", "        log.append(lr4);\n        // EXEC"),  # inside the first site's method, after it
        ("int length, fails;", "int length, fails, linkReturned;"),
    ],
)
def test_another_link_keeps_the_program(old: str, new: str) -> None:
    """One of the two sites refused (or the name taken) leaves fewer than two, so nothing changes."""
    java = _sites(*BARE)
    at = java.index(old, java.index(BARE[0]) + len(BARE[0])) if old == "        // EXEC" else java.index(old)
    other = java[:at] + new + java[at + len(old) :]
    assert other != java
    assert H.checked_links(other) == (other, 0)


@pytest.mark.parametrize("name", ["lr4", "exit4"])
def test_a_site_whose_variables_are_read_later_stays(name: str) -> None:
    java = _sites(*BARE, _bare("        ", "send3", 12), f"        log.append({name});\n")
    out, n = H.checked_links(java)
    assert n == 2
    assert f"String lr4 = ports.send1();" in out and "linkReturned(ports.send3());" in out


def test_one_link_stays_as_translated() -> None:
    java = _sites(BARE[0])
    assert H.checked_links(java) == (java, 0)


def test_the_leaf_pass_changes_the_same_methods() -> None:
    java = _sites(*TRIED).replace("    void report() {", "    private void report() {")
    java = java.replace("private void pack_", "private Field pack_")
    _, before = idiomatic.parameterize_leaf_methods(java)
    _, after = idiomatic.parameterize_leaf_methods(H.checked_links(java)[0])
    assert after == before


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_checks_method_does_what_the_links_did(tmp_path: Path) -> None:
    """A reply ok or not, a task ended or abended, a port that throws: with and without the write-back."""
    old = _sites(BARE[0], TRIED[1], _bare("        ", "send3", 12))
    new, n = H.checked_links(old)
    assert n == 3
    classes = [j.replace("public class Demo", f"static class {c}") for c, j in (("A", old), ("B", new))]
    src = tmp_path / "Main.java"
    src.write_text(REPORT_RUNNER.replace("@CLASSES@", "\n".join(classes)), encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode().strip() == "same"


# --- the known routine -------------------------------------------------------------------------------------------

LE = "com.gitgalaxy.modernized.cobolrt.le"


def _dates(rec: str = "dateRec", t: str = "inType", i: str = "inDate", o: str = "outType", d: str = "outDate") -> str:
    """A CODATECN-shaped record and its call, as the typed translator writes them."""
    items = [(t, 0, 1), (i, 1, 20), (o, 21, 1), (d, 22, 20), ("errorMsg", 42, 38)]
    puts = "".join(
        f"        Cobol.putText(Field.alphanumeric(s_DATE_REC, {at}, {n}, false), {name}, CS);\n"
        for name, at, n in items
    )
    gets = "".join(
        f"        {name} = Cobol.text(Field.alphanumeric(s_DATE_REC, {at}, {n}, false), CS);\n" for name, at, n in items
    )
    return f"""public class Demo {{
    private final Storage s_DATE_REC = new Storage(IMAGE_s_DATE_REC.length);
    private final Field {rec} = Field.group(s_DATE_REC, 0, 80);
    private final Field dateRecX = Field.group(s_DATE_REC, 0, 80);

    /** DATE-REC's bytes, its typed fields written into them first. */
    private Field pack_{rec}() {{
{puts}        return {rec};
    }}

    /** DATE-REC's typed fields, read back from its bytes (after a statement wrote them). */
    private void unpack_{rec}() {{
{gets}    }}

    private void initialState() {{
        System.arraycopy(IMAGE_s_DATE_REC, 0, s_DATE_REC.bytes, 0, IMAGE_s_DATE_REC.length);
    }}

    private void convert() {{
        // MOVE '2' TO CODATECN-TYPE
        {t} = "2";
        // MOVE '2' TO CODATECN-OUTTYPE
        {o} = "2";
        // CALL 'COBDATFT' USING CODATECN-REC
        pack_{rec}();
        {LE}.Cobdatft.call({rec});
        unpack_{rec}();
        // EXIT
    }}
}}
"""


@pytest.mark.parametrize("names", [{}, {"rec": "cnvt", "t": "a", "i": "b", "o": "c", "d": "e"}])
def test_the_date_call_becomes_one_helper(names: dict[str, str]) -> None:
    out, n = H.apply(_dates(**names))
    rec, i, d = names.get("rec", "dateRec"), names.get("i", "inDate"), names.get("d", "outDate")
    assert n == 1
    assert f"        {d} = compactDate({i}, {d});\n" in out
    assert H.DATE_HELPER in out
    assert "Cobdatft.call" not in out and f"pack_{rec}" not in out and f"unpack_{rec}" not in out


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('inType = "2";', 'inType = "1";'),
        ('outType = "2";', "outType = wanted;"),
        ('        outType = "2";\n', '        outType = "2";\n        inType = other;\n'),
        ('        inType = "2";\n', ""),
        ("s_DATE_REC, 22, 20, false), outDate", "s_DATE_REC, 23, 20, false), outDate"),
        ("        // EXIT\n", "        Sysout.display(dateRec);\n"),
        ("        // EXIT\n", "        Sysout.display(dateRecX);\n"),
        ("        // EXIT\n", "        pack_dateRec();\n"),
        ("        // EXIT\n", "        Sysout.display(new String(s_DATE_REC.bytes, CS));\n"),
        ("        // EXIT\n", "        compactDate();\n"),
        ("        unpack_dateRec();\n        // EXIT", "        // EXIT"),
    ],
)
def test_another_date_call_stays(old: str, new: str) -> None:
    java = _dates().replace(old, new, 1)
    assert java != _dates()
    assert H.known_routines(java) == (java, 0)


def test_an_untyped_date_call_stays() -> None:
    java = f"    private final Field rec = Field.group(s_REC, 0, 80);\n        {LE}.Cobdatft.call(rec);\n"
    assert H.known_routines(java) == (java, 0)


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_the_date_helper_does_what_the_routine_did(tmp_path: Path) -> None:
    """Against the runtime's own Cobdatft, over every single-byte character. ISO-8859-1 only: the routine compares
    the type bytes with ASCII literals, so it refuses every call on an EBCDIC record."""
    runtime = Path(H.__file__).parent / "cobolrt" / "le" / "Cobdatft.java"
    routine = runtime.read_text(encoding="utf-8")
    routine = routine[routine.index("public final class") :].replace("public final class", "final class")
    main = (
        """import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Random;

class Storage {
    final byte[] bytes = new byte[80];
}

class Field {
    final Storage s = new Storage();
    Storage storage() { return s; }
    int offset() { return 0; }
}

"""
        + routine
        + """
public class Main {
"""
        + H.DATE_HELPER
        + """

    public static void main(String[] a) {
        Charset cs = Charset.forName("ISO-8859-1");
        Random random = new Random(1);
        for (int n = 0; n < 5000; n++) {
            byte[] bytes = new byte[40];
            random.nextBytes(bytes);
            String in = new String(bytes, 0, 20, cs);
            String out = new String(bytes, 20, 20, cs);
            Field rec = new Field();
            byte[] b = rec.storage().bytes;
            b[0] = "2".getBytes(cs)[0];
            b[21] = b[0];
            System.arraycopy(bytes, 0, b, 1, 20);
            System.arraycopy(bytes, 20, b, 22, 20);
            Cobdatft.call(rec);
            byte[] want = Arrays.copyOfRange(b, 22, 42);
            if (!Arrays.equals(want, compactDate(in, out).getBytes(cs)))
                throw new AssertionError(n);
        }
        System.out.println("same");
    }
}
"""
    )
    src = tmp_path / "Main.java"
    src.write_text(main, encoding="utf-8")
    cls = tmp_path / "cls"
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(cls), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(cls), "Main"],
        check=True,
        capture_output=True,
    )
    assert run.stdout.decode().strip() == "same"
