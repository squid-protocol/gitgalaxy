"""#10909 slice 1, proto `idioms`: CardDemo's 9910-DISPLAY-IO-STATUS paragraph becomes one formatting method.

The text pass matches the finished paragraph exactly; these tests pin what it takes, what it removes, and the
method's behaviour against the COBOL's (the harness proves the programs end to end)."""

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
