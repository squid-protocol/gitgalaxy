"""#10909, proto `idioms`: CardDemo's DISPLAY-IO-STATUS paragraph, its flag-encoded status check and its read loop.

The text passes match the finished Java exactly; these tests pin what they take, what they remove, and the behaviour
of the new form against the old one (the harness proves the programs end to end)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import house_idioms as H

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
