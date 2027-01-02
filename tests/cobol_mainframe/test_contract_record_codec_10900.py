"""#10900: every COMMAREA class can read and write its own bytes (fromRecord / toRecord), as the record classes can.

Before this only the classes a facade converts between were laid out as bytes (#4449, toCommarea / fromCommarea), so the
readable-Java targets of CardDemo, CBSA and GenApp each wrote the layouts out again by hand. Those two names keep their
meaning: the runtime looks them up by reflection, and a class that has them is converted where it was refused before."""

import shutil
import subprocess

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import RepositoryForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge import CicsForge
from gitgalaxy.tools.cobol_to_java.java_target import target_from_dict

SEC = {"field_testing": "open", "tested_on_public": 1, "tested_on_private": 0}
# A field can be called TEXT, REC or FULL: names the generated methods use themselves. 27 bytes, FILLER at 20.
ITEMS = [
    ("TEXT", "X(4)", None, 0, 4),
    ("REC", "9(6)", None, 4, 6),
    ("RATE", "9(2)V99", None, 10, 4),
    ("FULL", "S9(5)V99", "COMP-3", 14, 4),
    ("TALLY", "S9(4)", "COMP", 18, 2),
    ("FILLER", "X(3)", None, 20, 3),
    ("BALANCE", "S9(2)V99", None, 23, 4),
]


def _dto(items=ITEMS, width=27, **java):
    fields = [{"name": n, "pic": pic, "class": "X" if pic and pic[0] == "X" else "9", "usage": u, "offset": o, "bytes": b,
               "occurs": (rest or [None])[0], "file": "P.cbl"} for n, pic, u, o, b, *rest in items]  # fmt: skip
    area = {"record": "WS-AREA", "file": "P.cbl", "basis": "caller_record", "alternatives": [], "sources": [],
            "variable": False, "extended": False, "unexpanded": [], "copybooks": [], "bytes": width, "fields": fields}  # fmt: skip
    program = {
        "program": {"file": "P.cbl", "program_ids": ["P"]},
        "sections": {
            "interface": {**SEC, "facts": {"commarea": area, "commarea_gap": None, "containers": []}},
            "entry_transactions": {
                **SEC,
                "facts": [
                    {"transid": "PPPP", "program": "P", "resolves_to": "P.cbl", "defined_in": "x.csd", "line": 1}
                ],
            },
        },
    }
    target = target_from_dict({"java": java} if java else {})
    return CicsForge({"P": program}, "com.x", target).dto_sources()["PWsArea"], target


def test_a_commarea_class_has_the_record_codec_and_no_conversion():
    java, _ = _dto()
    assert "public static PWsArea fromRecord(byte[] rec, java.nio.charset.Charset text) {" in java
    assert "public byte[] toRecord(java.nio.charset.Charset text) {" in java
    assert "toCommarea" not in java and "fromCommarea" not in java


def test_lombok_hides_the_bytes_it_keeps():
    java, _ = _dto()
    before = java[: java.index("private byte[] sourceBytes;")].rstrip().splitlines()[-4:]
    assert [ln.strip().split("(")[0] for ln in before] == [
        "@lombok.Getter",
        "@lombok.Setter",
        "@lombok.EqualsAndHashCode.Exclude",
        "@lombok.ToString.Exclude",
    ]


@pytest.mark.parametrize(
    ("item", "why"),
    [
        (("RATIO", None, "COMP-1", 27, 4), "RATIO has no PICTURE or width (POINTER / COMP-1 / COMP-2)"),
        (("ROW", "X(2)", None, 27, 4, 2), "ROW is an OCCURS table"),
        (("AGAIN", "X(4)", None, 23, 4), "AGAIN overlaps the item before it (REDEFINES)"),
    ],
)
def test_a_layout_that_cannot_be_laid_out_says_why(item, why):
    java, _ = _dto([*ITEMS, item], 31)
    assert f"// No fromRecord / toRecord: {why}." in java and "fromRecord(byte" not in java


MAIN = """package com.x.dto.contract;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
public class Main {
    static final Charset CS = StandardCharsets.ISO_8859_1;
    static String hex(byte[] b) { return java.util.HexFormat.of().formatHex(b); }
    /** The offsets at which two records differ. */
    static String moved(byte[] a, byte[] b) {
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < a.length; i++) { if (a[i] != b[i]) { s.append(i).append(' '); } }
        return s.toString().trim();
    }
    static byte[] sample() {
        byte[] b = "AB  0000420525....  \\u0001\\u0002\\u0003012}".getBytes(CS);
        b[14] = 0x00; b[15] = 0x12; b[16] = 0x34; b[17] = 0x5D; b[18] = (byte) 0xFF; b[19] = (byte) 0xFE;
        return b;
    }
    public static void main(String[] args) {
__BODY__
    }
}
"""
CLASS_BODY = """
        byte[] b = sample();
        PWsArea a = PWsArea.fromRecord(b, CS);
        System.out.println(a.getText() + "|" + a.getRec() + "|" + a.getRate() + "|" + a.getFull() + "|" + a.getTally() + "|" + a.getBalance());
        System.out.println(moved(b, a.toRecord(CS)).isEmpty() + " " + a.fieldsWithoutNumber());
        a.setRate(new BigDecimal("5.35"));
        System.out.println(moved(b, a.toRecord(CS)));
        byte[] odd = sample();
        for (int i = 4; i < 10; i++) { odd[i] = ' '; }
        odd[17] = 0x51;
        PWsArea o = PWsArea.fromRecord(odd, CS);
        System.out.println(o.getRec() + " " + o.getFull() + " " + o.fieldsWithoutNumber() + " " + moved(odd, o.toRecord(CS)).isEmpty());
        o.setRec(7);
        System.out.println(o.fieldsWithoutNumber() + " " + new String(o.toRecord(CS), 4, 6, CS));
        odd[0] = 'Z';
        System.out.println(o.getText() + " " + (char) o.toRecord(CS)[0]);
        PWsArea cut = PWsArea.fromRecord("AB  000042".getBytes(CS), CS);
        System.out.println(cut.getRec() + " " + cut.getRate() + " " + cut.toRecord(CS).length);
        PWsArea fresh = new PWsArea();
        fresh.setText("N");
        System.out.println(fresh.fieldsWithoutNumber() + " " + hex(fresh.toRecord(CS)));
"""
CLASS_OUT = [
    "AB  |42|5.25|-123.45|-2|-1.20",
    "true []",
    "12",
    "null null [REC, FULL] true",
    "[FULL] 000007",
    "AB   A",
    "42 null 27",
    "[] 4e20202030303030303030303030" + "0000000c" + "0000" + "202020" + "3030307b",
]
RECORD_BODY = """
        byte[] b = sample();
        PWsArea a = PWsArea.fromRecord(b, CS);
        System.out.println(a.text() + "|" + a.rec() + "|" + a.rate() + "|" + a.full() + "|" + a.tally() + "|" + a.balance());
        System.out.println(moved(b, a.toRecord(CS)));
"""
RECORD_OUT = ["AB  |42|5.25|-123.45|-2|-1.20", "20 21 22"]  # a Java record keeps no bytes: FILLER becomes spaces


def _run(tmp_path, java, target, body):
    """The lines `body` prints, compiled with the generated class."""
    files = {
        "entity/vsam/CobolRecords.java": RepositoryForge({}, {}, "com.x", target).records_source(needed=True),
        "dto/contract/PWsArea.java": java,
        "dto/contract/Main.java": MAIN.replace("__BODY__", body),
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text or "", encoding="utf-8")
    out = tmp_path / "classes"
    sources = [str(tmp_path / rel) for rel in files]
    built = subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(out), *sources],  # noqa: S603, S607
                           capture_output=True, text=True, encoding="utf-8", check=False)  # fmt: skip
    assert built.returncode == 0, built.stderr
    cmd = ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "com.x.dto.contract.Main"]
    ran = subprocess.run(cmd, capture_output=True, check=True)  # noqa: S603
    return ran.stdout.decode("utf-8").splitlines()


POINTERS = [
    ("KEY", "X(2)", None, 0, 2),
    ("PCB-1", None, "POINTER", 2, 4),
    ("COUNT", "9(3)", None, 6, 3),
    ("PCB-2", None, "POINTER", 9, 4),
]
POINTER_BODY = """
        byte[] narrow = HexFormatHolder.parse("4b31" + "00000000" + "303037" + "0012abcd");
        byte[] wide = HexFormatHolder.parse("4b31" + "0000000000000000" + "303037" + "000000000012abcd");
        PWsArea a = PWsArea.fromRecord(narrow, CS);
        System.out.println(@KEY@ + " " + @PCB1@ + " " + @COUNT@ + " " + @PCB2@ + " " + moved(narrow, a.toRecord(CS)).isEmpty());
        a = PWsArea.fromRecord(wide, CS, 8);
        System.out.println(@KEY@ + " " + @PCB1@ + " " + @COUNT@ + " " + @PCB2@ + " " + moved(wide, a.toRecord(CS, 8)).isEmpty());
        a = PWsArea.fromRecord("K1".getBytes(CS), CS, 8);
        System.out.println(@PCB1@ + " " + @PCB2@ + " " + a.toRecord(CS, 8).length);
        a = PWsArea.fromRecord(new byte[13], CS);
        System.out.println(hex(a.toRecord(CS, 8)).substring(4));
"""
POINTER_OUT = [
    "K1 null 7 0012ABCD true",
    "K1 null 7 000000000012ABCD true",
    "null null 21",
    "0000000000000000" + "303030" + "0000000000000000",  # read at 4 bytes, written at 8: by value, not the bytes kept
]


def _pointer_body(style):
    """The accessors as `style` names them."""
    body = POINTER_BODY.replace("HexFormatHolder.parse(", "java.util.HexFormat.of().parseHex(")
    for mark, name in {"KEY": "key", "PCB1": "pcb1", "COUNT": "count", "PCB2": "pcb2"}.items():
        call = f"a.{name}()" if style == "record" else f"a.get{name[0].upper()}{name[1:]}()"
        body = body.replace(f"@{mark}@", call)
    return body


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK (javac)")
@pytest.mark.parametrize("style", ["class", "record"])
def test_a_pointer_has_the_width_the_caller_names(tmp_path, style):
    """IBM's POINTER is 4 bytes (LP(32)), a 64-bit compiler's 8: every item after it moves."""
    java, target = _dto(POINTERS, 13, data_classes="plain", dto_style=style)
    assert _run(tmp_path, java, target, _pointer_body(style)) == POINTER_OUT


def test_a_pointer_writes_no_facade_conversion():
    java, _ = _dto(POINTERS, 13)
    assert "toCommarea" not in java


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK (javac)")
@pytest.mark.parametrize(
    ("style", "body", "expected"), [("class", CLASS_BODY, CLASS_OUT), ("record", RECORD_BODY, RECORD_OUT)]
)
def test_the_generated_codec_runs(tmp_path, style, body, expected):
    java, target = _dto(data_classes="plain", dto_style=style)
    assert _run(tmp_path, java, target, body) == expected
