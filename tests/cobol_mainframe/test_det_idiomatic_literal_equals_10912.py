"""#10912: under the idiomatic profile, (in)equality of an item of fixed width with a literal, or of an item with a
figurative constant, is a test of its text, and of two PIC X items of one width `Arrays.equals` on their bytes."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
from gitgalaxy.tools.cobol_to_java.det import program as P

DECLS = """    private final Field f1_A = Field.alphanumeric(s_A, 0, 4, false);
    private final Field f2_N = Field.zoned(s_N, 0, 4, 0, false, false, false);
    private final Field f3_G = Field.group(s_G, 0, 4);
    private final Field f4_E = Field.numericEdited(s_E, 0, 4, "ZZZ9", false);
    private final Field f5_J = Field.alphanumeric(f3_G.storage(), 0, 4, true);
"""


def _rewrite(body: str) -> tuple[str, int]:
    java, count = IDIOM.plain_literal_equality(DECLS + body + "\n")
    return java[len(DECLS) :].rstrip("\n"), count


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('Cobol.compare(f1_A, "ABCD", CS) == 0', 'Cobol.text(f1_A, CS).equals("ABCD")'),
        ('Cobol.compare(f1_A, "ABCD", CS) != 0', '!Cobol.text(f1_A, CS).equals("ABCD")'),
        ('Cobol.compare(f1_A, "Mr", CS) == 0', 'Cobol.text(f1_A, CS).equals("Mr  ")'),
        ('Cobol.compare(f1_A, "", CS) == 0', 'Cobol.text(f1_A, CS).equals("    ")'),
        ('!(Cobol.compare(f5_J, "(a)", CS) == 0)', '!(Cobol.text(f5_J, CS).equals("(a) "))'),
    ],
)
def test_equality_with_a_literal_is_equals(before: str, after: str) -> None:
    assert _rewrite(f"        if ({before}) {{") == (f"        if ({after}) {{", 1)


def test_every_comparison_on_a_line_is_rewritten() -> None:
    body = '        return Cobol.compare(f1_A, "A", CS) == 0 || Cobol.compare(f1_A, "B", CS) == 0;'
    out, count = _rewrite(body)
    assert count == 2 and "Cobol.compare" not in out


SIZED = """    private final Field f7_S = Field.zoned(s_S, 0, 3, 0, true, false, true);
    private final Field f8_O = Field.zoned(s_O, 0, 3, 0, true, false, false);

    /** G's typed fields, packed into its bytes. */
    private Field pack_f3_G() {
        Cobol.putText(Field.alphanumeric(s_G, 0, 4, false), a, CS);
        return f3_G;
    }

"""


@pytest.mark.parametrize(
    ("operand", "width"),
    [
        ("f2_N", 4),  # zoned number
        ("f7_S", 4),  # zoned, its separate sign a byte of its own
        ("f8_O", 3),  # zoned, its sign overpunched
        ("f3_G", 4),  # group
        ("f4_E", 4),  # numeric-edited
        ("pack_f3_G()", 4),  # a group helper of --groups
        ("f1_A.at(Cobol.num(f2_N, CS).intValue(), 4)", 4),
        ("f3_G.at(1, 8).at(f(a, b), 4)", 4),
        ("f1_A.ref(2, Integer.valueOf(2))", 2),
        ("f1_A.ref(Cobol.num(f2_N, CS).intValue(), Integer.valueOf(3))", 3),
        ("f1_A.ref(3, null)", 2),
        ("f3_G.at(i, 45).ref(1, Integer.valueOf(5))", 5),
    ],
)
@pytest.mark.parametrize(("test", "bang"), [("==", ""), ("!=", "!")])
def test_equality_of_any_operand_of_fixed_width_with_a_literal_is_equals(
    operand: str, width: int, test: str, bang: str
) -> None:
    before = f'{DECLS}{SIZED}        if (Cobol.compare({operand}, "A", CS) {test} 0) {{\n'
    after = f'{DECLS}{SIZED}        if ({bang}Cobol.text({operand}, CS).equals("{"A".ljust(width)}")) {{\n'
    assert IDIOM.plain_literal_equality(before) == (after, 1)


@pytest.mark.parametrize(
    "expr",
    [
        'Cobol.compare(f9_X, "ABCD", CS) == 0',  # no declaration seen
        'Cobol.compare(pack_f9_X(), "ABCD", CS) == 0',  # no helper seen
        'Cobol.compare(f1_A.at(1), "A", CS) == 0',  # not a subscript as generated
        'Cobol.compare(f1_A.ref(1, 2), "A", CS) == 0',  # length not the generated constant
        'Cobol.compare(f1_A.ref(1, Integer.valueOf(Cobol.num(f2_N, CS).intValue())), "A", CS) == 0',
        'Cobol.compare(f1_A.ref(Cobol.num(f2_N, CS).intValue(), null), "A", CS) == 0',  # to the end from where?
        'Cobol.compare(f1_A.ref(1, Integer.valueOf(0)), "", CS) == 0',  # no bytes
        'Cobol.compare(f1_A.ref(1, Integer.valueOf(2)), "ABC", CS) == 0',  # longer than the part
        'Cobol.compare(f1_A.raw(), "A", CS) == 0',  # not a view
        'Cobol.compare(f1_A, "ABCDE", CS) == 0',  # longer than the item
        'Cobol.compare(f1_A, "A\\u0000", CS) == 0',  # an escape
        'Cobol.compare(f1_A, "\u00e9", CS) == 0',  # not ASCII
        "Cobol.compare(f2_N, DC_1, CS) == 0",  # a numeric comparison is by value
        'Cobol.compare(f3_G, "A", CS, COLL) == 0',  # collating sequence
        'Cobol.compare(f3_G, "A", CS) > 0',
        'Cobol.compare(f3_G, "A", CS) <= 0',
    ],
)
def test_everything_else_keeps_the_runtime(expr: str) -> None:
    body = f"        if ({expr}) {{"
    assert _rewrite(body) == (body, 0)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Cobol.compare(f1_A, f5_J, CS) == 0", "java.util.Arrays.equals(f1_A.raw(), f5_J.raw())"),
        ("Cobol.compare(f5_J, f1_A, CS) != 0", "!java.util.Arrays.equals(f5_J.raw(), f1_A.raw())"),
        ("!(Cobol.compare(f1_A, f5_J, CS) == 0)", "!(java.util.Arrays.equals(f1_A.raw(), f5_J.raw()))"),
    ],
)
def test_equality_of_two_items_of_one_width_compares_their_bytes(before: str, after: str) -> None:
    java, count = IDIOM.plain_field_equality(f"{DECLS}        if ({before}) {{\n")
    assert (java, count) == (f"{DECLS}        if ({after}) {{\n", 1)


@pytest.mark.parametrize(
    "expr",
    [
        "Cobol.compare(f1_A, f6_F, CS) == 0",  # unequal width
        "Cobol.compare(f1_A, f2_N, CS) == 0",  # numeric
        "Cobol.compare(f3_G, f1_A, CS) == 0",  # group
        "Cobol.compare(f1_A, f4_E, CS) == 0",  # numeric-edited
        "Cobol.compare(f1_A, f9_X, CS) == 0",  # no declaration seen (a lifted String, a constant)
        "Cobol.compare(f9_X, f1_A, CS) == 0",
        "Cobol.compare(f1_A.at(1), f5_J, CS) == 0",
        "Cobol.compare(f1_A, f5_J.ref(1, 4), CS) == 0",
        "Cobol.compare(f1_A, f5_J, CS, COLL) == 0",
        "Cobol.compare(f1_A, f5_J, CS) > 0",
        "Cobol.compare(f1_A, f5_J, CS) <= 0",
        "Cobol.compareText(f1_A, f5_J, CS) == 0",  # lifted Strings
        "// Cobol.compare(f1_A, f5_J, CS) == 0",
    ],
)
def test_other_pairs_keep_the_runtime(expr: str) -> None:
    java = f"{DECLS}        {expr}\n"
    assert IDIOM.plain_field_equality(java) == (java, 0)


def test_a_comment_is_not_rewritten() -> None:
    body = '        // Cobol.compare(f1_A, "A", CS) == 0'
    assert _rewrite(body) == (body, 0)


def _rewrite_figurative(expr: str) -> tuple[str, int]:
    java, count = IDIOM.plain_figurative_equality(DECLS + expr + "\n")
    return java[len(DECLS) :].rstrip("\n"), count


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("(f1_A, Figurative.SPACES, CS) == 0", 'Cobol.text(f1_A, CS).equals(" ".repeat(4))'),
        ("(f1_A, Figurative.SPACES, CS) != 0", '!Cobol.text(f1_A, CS).equals(" ".repeat(4))'),
        ("(f1_A, Figurative.LOW_VALUES, CS) == 0", 'Cobol.text(f1_A, CS).equals("\\0".repeat(4))'),
        ("(f5_J, Figurative.ZEROS, CS) == 0", 'Cobol.text(f5_J, CS).equals("0".repeat(4))'),
        ("(f6_C, Figurative.SPACES, CS) == 0", 'Cobol.text(f6_C, CS).equals(" ")'),
    ],
)
def test_equality_with_a_figurative_is_equals(before: str, after: str) -> None:
    one = "    private final Field f6_C = Field.alphanumeric(s_C, 0, 1, false);\n"
    java, count = IDIOM.plain_figurative_equality(DECLS + one + f"        if (Cobol.compareFigurative{before}) {{\n")
    assert java.endswith(f"        if ({after}) {{\n") and count == 1


@pytest.mark.parametrize(
    "expr",
    [
        "(f2_N, Figurative.ZEROS, CS) == 0",  # numeric
        "(f3_G, Figurative.ZEROS, CS) == 0",  # group
        "(f1_A.ref(1, 2), Figurative.ZEROS, CS) == 0",
        "(f1_A.ref(1, 2), Figurative.HIGH_VALUES, CS) == 0",
        "(f1_A.ref(1, 2), Figurative.SPACES, CS) > 0",
        "(f1_A.ref(1, 2), Figurative.SPACES, CS, COLL) == 0",
        "(f1_A, Figurative.HIGH_VALUES, CS) == 0",  # X'FF' decodes by code page
        "(f1_A, Figurative.QUOTES, CS) == 0",
        "(f1_A, Figurative.SPACES, CS, COLL) == 0",
        "(f1_A, Figurative.SPACES, CS) > 0",
        "(f1_A, Figurative.LOW_VALUES, CS) <= 0",
    ],
)
def test_other_figurative_comparisons_keep_the_runtime(expr: str) -> None:
    body = f"        if (Cobol.compareFigurative{expr}) {{"
    assert _rewrite_figurative(body) == (body, 0)


@pytest.mark.parametrize(
    "operand",
    [
        "f3_G",  # group
        "f2_N",  # zoned number
        "f4_E",  # numeric-edited
        "pack_f3_G()",  # a group helper of --groups
        "f1_A.at(1, 2)",  # subscript
        "f1_A.ref(1, null)",
        "f1_A.ref(Cobol.num(f2_N, CS).intValue(), Integer.valueOf(1))",  # nested calls and commas
    ],
)
@pytest.mark.parametrize(("figure", "char"), [("SPACES", " "), ("LOW_VALUES", "\\0")])
@pytest.mark.parametrize(("test", "bang"), [("==", ""), ("!=", "!")])
def test_equality_of_any_operand_with_spaces_or_low_values_matches_its_text(
    operand: str, figure: str, char: str, test: str, bang: str
) -> None:
    before = f"        if (Cobol.compareFigurative({operand}, Figurative.{figure}, CS) {test} 0) {{"
    after = f'        if ({bang}Cobol.text({operand}, CS).matches("{char}*")) {{'
    assert _rewrite_figurative(before) == (after, 1)


def test_every_figurative_comparison_on_a_line_is_judged() -> None:
    before = (
        "if (Cobol.compareFigurative(f3_G, Figurative.SPACES, CS) > 0 || "
        "Cobol.compareFigurative(f1_A.at(1, 2), Figurative.LOW_VALUES, CS) == 0 || "
        "Cobol.compareFigurative(f1_A, Figurative.SPACES, CS) != 0) {"
    )
    after = (
        "if (Cobol.compareFigurative(f3_G, Figurative.SPACES, CS) > 0 || "
        'Cobol.text(f1_A.at(1, 2), CS).matches("\\0*") || !Cobol.text(f1_A, CS).equals(" ".repeat(4))) {'
    )
    assert _rewrite_figurative(before) == (after, 2)


@pytest.mark.parametrize("line", ["// ", "     * "])
def test_a_commented_figurative_comparison_is_kept(line: str) -> None:
    body = f"{line}Cobol.compareFigurative(f3_G, Figurative.SPACES, CS) == 0"
    assert _rewrite_figurative(body) == (body, 0)


COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. LITEQ.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-CODE     PIC X(4) VALUE "AB".
          88 CODE-OK  VALUE "OK".
       01 WS-OUT      PIC X VALUE SPACE.
       01 WS-GROUP.
          05 WS-LEFT  PIC X(4).
          05 WS-RIGHT PIC X(4).
       PROCEDURE DIVISION.
       MAIN-PARA.
           IF WS-CODE = "AB" MOVE "1" TO WS-OUT END-IF
           IF CODE-OK MOVE "2" TO WS-OUT END-IF
           IF WS-CODE = SPACES MOVE "3" TO WS-OUT END-IF
           IF WS-LEFT NOT = WS-RIGHT MOVE "4" TO WS-OUT END-IF
           IF WS-GROUP = LOW-VALUES MOVE "5" TO WS-OUT END-IF
           IF WS-CODE(2:2) NOT = SPACES MOVE "6" TO WS-OUT END-IF
           IF WS-GROUP = "ABCD" MOVE "7" TO WS-OUT END-IF
           IF WS-CODE(2:2) = "B" MOVE "8" TO WS-OUT END-IF
           GOBACK.
"""


@pytest.mark.parametrize("idiomatic", [False, True])
def test_translation_rewrites_only_in_the_idiomatic_profile(tmp_path: Path, idiomatic: bool) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    source = tmp_path / "LITEQ.cbl"
    source.write_text(COBOL, encoding="utf-8")
    stub = "package com.example.service;\n\npublic class LiteqService {\n}\n"
    res = P.translate(source, [], stub, "com.example", idiomatic=idiomatic)
    assert ("Cobol.compare(" in res.java) is not idiomatic
    assert ("Cobol.compareFigurative(" in res.java) is not idiomatic
    if idiomatic:
        assert res.stats["idiomatic"]["literal_equals"] == 4  # the IF, the 88-level condition-name, the group, the part
        assert res.stats["idiomatic"]["figurative_equals"] == 3  # the item, the group, the reference modification
        assert res.stats["idiomatic"]["field_equals"] == 1
        assert "!(java.util.Arrays.equals(" in res.java


HARNESS = """import com.example.cobolrt.Cobol;
import com.example.cobolrt.Field;
import com.example.cobolrt.Figurative;
import com.example.cobolrt.Storage;
import java.nio.charset.Charset;

public class Diff {
    public static void main(String[] args) {
        String[] literals = {"", "A", "AB", "a ", "0[]", "~^|", "!$#"};
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            Storage s = new Storage(3);
            Field f = Field.alphanumeric(s, 0, 3, false);
            for (String lit : literals) {
                String padded = (lit + "   ").substring(0, 3);
                byte[] base = padded.getBytes(cs);
                for (int at = 0; at < 3; at++) {
                    for (int b = 0; b < 256; b++) {
                        System.arraycopy(base, 0, s.bytes, 0, 3);
                        s.bytes[at] = (byte) b;
                        boolean old = Cobol.compare(f, lit, cs) == 0;
                        if (old != Cobol.text(f, cs).equals(padded)) {
                            throw new AssertionError(name + " '" + lit + "' byte " + b + " at " + at);
                        }
                    }
                }
            }
            for (Figurative fig : new Figurative[] {Figurative.SPACES, Figurative.ZEROS, Figurative.LOW_VALUES}) {
                String ch = fig == Figurative.SPACES ? " " : fig == Figurative.ZEROS ? "0" : "\\0";
                byte[] base = ch.repeat(3).getBytes(cs);
                for (int at = 0; at < 3; at++) {
                    for (int b = 0; b < 256; b++) {
                        System.arraycopy(base, 0, s.bytes, 0, 3);
                        s.bytes[at] = (byte) b;
                        boolean old = Cobol.compareFigurative(f, fig, cs) == 0;
                        if (old != Cobol.text(f, cs).equals(ch.repeat(3))) {
                            throw new AssertionError(name + " " + fig + " byte " + b + " at " + at);
                        }
                    }
                }
            }
        }
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            // two items in their own storages, then two overlapping views of one storage
            for (boolean shared : new boolean[] {false, true}) {
                Storage sa = new Storage(4);
                Storage sb = shared ? sa : new Storage(4);
                Field a = Field.alphanumeric(sa, 0, 3, false);
                Field b = Field.alphanumeric(sb, shared ? 1 : 0, 3, true);
                for (int at = 0; at < 3; at++) {
                    for (int x = 0; x < 256; x++) {
                        for (int y = 0; y < 256; y++) {
                            java.util.Arrays.fill(sa.bytes, (byte) 'A');
                            java.util.Arrays.fill(sb.bytes, (byte) 'A');
                            sa.bytes[at] = (byte) x;
                            sb.bytes[at + (shared ? 1 : 0)] = (byte) y;
                            boolean old = Cobol.compare(a, b, cs) == 0;
                            if (old != java.util.Arrays.equals(a.raw(), b.raw())) {
                                throw new AssertionError(name + " bytes " + x + "," + y + " at " + at + " " + shared);
                            }
                        }
                    }
                }
            }
        }
        // any view against SPACES and LOW-VALUES: the runtime reads its bytes whatever it is
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            Storage s = new Storage(8);
            Field[] views = {
                Field.group(s, 0, 3),
                Field.zoned(s, 0, 3, 0, false, false, false),
                Field.alphanumeric(s, 0, 8, false).ref(3, 3),
                Field.alphanumeric(s, 0, 3, false).at(2, 3),
                Field.alphanumeric(s, 0, 8, false).ref(3, 0),
            };
            for (Field v : views) {
                for (Figurative fig : new Figurative[] {Figurative.SPACES, Figurative.LOW_VALUES}) {
                    String regex = fig == Figurative.SPACES ? " *" : "\\0*";
                    byte fill = (fig == Figurative.SPACES ? " " : "\\0").getBytes(cs)[0];
                    for (int at = 0; at < s.bytes.length; at++) {
                        for (int b = 0; b < 256; b++) {
                            java.util.Arrays.fill(s.bytes, fill);
                            s.bytes[at] = (byte) b;
                            boolean old = Cobol.compareFigurative(v, fig, cs) == 0;
                            if (old != Cobol.text(v, cs).matches(regex)) {
                                throw new AssertionError(name + " " + fig + " byte " + b + " at " + at);
                            }
                        }
                    }
                }
            }
        }
        // any view of fixed width against a literal no longer than it
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            Storage s = new Storage(8);
            Field[] views = {
                Field.group(s, 0, 3),
                Field.zoned(s, 0, 3, 0, false, false, false),
                Field.zoned(s, 0, 2, 0, true, false, true),
                Field.zoned(s, 0, 3, 1, true, false, false),
                Field.alphanumeric(s, 0, 8, false).ref(3, 3),
                Field.alphanumeric(s, 0, 8, false).ref(6, null),
                Field.alphanumeric(s, 0, 3, false).at(2, 3),
            };
            for (Field v : views) {
                for (String lit : new String[] {"", "0", "00", "ISA", "{}"}) {
                    String padded = (lit + "   ").substring(0, 3);
                    for (int at = 0; at < s.bytes.length; at++) {
                        for (int b = 0; b < 256; b++) {
                            java.util.Arrays.fill(s.bytes, (byte) 0);
                            byte[] want = padded.getBytes(cs);
                            System.arraycopy(want, 0, s.bytes, v.offset(), 3);
                            s.bytes[at] = (byte) b;
                            boolean old = Cobol.compare(v, lit, cs) == 0;
                            if (v.length() != 3 || old != Cobol.text(v, cs).equals(padded)) {
                                throw new AssertionError(name + " '" + lit + "' byte " + b + " at " + at);
                            }
                        }
                    }
                }
            }
        }
        // why the bytes and not the texts: UTF-8 reads X'80' and X'81' alike
        Charset utf8 = Cobol.recordCharset(Charset.forName("UTF-8"));
        Storage p = new Storage(1);
        Storage q = new Storage(1);
        p.bytes[0] = (byte) 0x80;
        q.bytes[0] = (byte) 0x81;
        Field a = Field.alphanumeric(p, 0, 1, false);
        Field b = Field.alphanumeric(q, 0, 1, false);
        if (Cobol.compare(a, b, utf8) == 0 || !Cobol.text(a, utf8).equals(Cobol.text(b, utf8))) {
            throw new AssertionError("UTF-8 text equality");
        }
        System.out.print("same");
    }
}
"""


def test_the_runtime_agrees_for_every_byte(tmp_path: Path) -> None:
    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    rt = tmp_path / "com/example/cobolrt"
    (rt / "standalone").mkdir(parents=True)
    for jf in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (rt / jf.relative_to(P.RUNTIME)).write_text(text, encoding="utf-8")
    (tmp_path / "Diff.java").write_text(HARNESS, encoding="utf-8")
    built = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(tmp_path / "out"), "-sourcepath", str(tmp_path),
         str(tmp_path / "Diff.java")],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "out"), "Diff"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert run.stdout == "same", run.stderr
