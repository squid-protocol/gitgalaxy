"""#10912: under the idiomatic profile, (in)equality of a PIC X item with a literal or a figurative constant is the text's `equals`."""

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


@pytest.mark.parametrize(
    "expr",
    [
        'Cobol.compare(f2_N, "0001", CS) == 0',  # numeric
        'Cobol.compare(f3_G, "ABCD", CS) == 0',  # group
        'Cobol.compare(f4_E, "   1", CS) == 0',  # numeric-edited
        'Cobol.compare(f9_X, "ABCD", CS) == 0',  # no declaration seen
        'Cobol.compare(f1_A.at(1), "A", CS) == 0',
        'Cobol.compare(f1_A.ref(1, 2), "A", CS) == 0',
        'Cobol.compare(f1_A, "ABCDE", CS) == 0',  # longer than the item
        'Cobol.compare(f1_A, "A\\u0000", CS) == 0',  # an escape
        'Cobol.compare(f1_A, "é", CS) == 0',  # not ASCII
        'Cobol.compare(f1_A, "A", CS, COLL) == 0',  # collating sequence
        'Cobol.compare(f1_A, "A", CS) > 0',
        'Cobol.compare(f1_A, "A", CS) <= 0',
        "Cobol.compare(f1_A, f5_J, CS) == 0",
    ],
)
def test_everything_else_keeps_the_runtime(expr: str) -> None:
    body = f"        if ({expr}) {{"
    assert _rewrite(body) == (body, 0)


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
        "(f3_G, Figurative.SPACES, CS) == 0",  # group
        "(f4_E, Figurative.SPACES, CS) == 0",  # numeric-edited
        "(f1_A.at(1), Figurative.SPACES, CS) == 0",
        "(f1_A.ref(1, 2), Figurative.SPACES, CS) == 0",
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


COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. LITEQ.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-CODE     PIC X(4) VALUE "AB".
          88 CODE-OK  VALUE "OK".
       01 WS-OUT      PIC X VALUE SPACE.
       PROCEDURE DIVISION.
       MAIN-PARA.
           IF WS-CODE = "AB" MOVE "1" TO WS-OUT END-IF
           IF CODE-OK MOVE "2" TO WS-OUT END-IF
           IF WS-CODE = SPACES MOVE "3" TO WS-OUT END-IF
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
        assert res.stats["idiomatic"]["literal_equals"] == 2  # the IF and the 88-level condition-name
        assert res.stats["idiomatic"]["figurative_equals"] == 1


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
