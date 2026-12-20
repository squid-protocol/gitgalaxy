"""#10912: under --idiomatic a MOVE that is a plain byte copy or byte fill is Field.putRaw."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
from gitgalaxy.tools.cobol_to_java.det import program as P

DECLS = """\
    private final Field f_A = Field.alphanumeric(s, 0, 4, false);
    private final Field f_B = Field.alphanumeric(s, 4, 4, false);
    private final Field f_J = Field.alphanumeric(s, 8, 4, true);
    private final Field f_L = Field.alphabetic(s, 12, 4, false);
    private final Field f_G = Field.group(s, 16, 4);
    private final Field f_S = Field.alphanumeric(s, 20, 2, false);
    private final Field f_T = Field.alphanumeric(s, 22, 12, false);
    private final Field f_O = Field.alphanumeric(s, 34, 1, false);
    private final Field f_Z = Field.zoned(s, 36, 4, 0, false, false, false);
    private final Field f_E = Field.numericEdited(s, 40, 4, "ZZZ9", false);
    private final Field f_X = Field.alphanumericEdited(s, 44, 4, "XXBX");
    private Field pack_g() {
        f_Z.store(1);
        return f_G;
    }
"""


V4 = "Field.alphanumeric(f_G.storage(), f_G.offset() + 4, 4, false)"
V2 = "Field.alphanumeric(f_G.storage(), f_G.offset() + 0, 2, false)"
V4J = "Field.alphanumeric(f_G.storage(), f_G.offset() + 4, 4, true)"


def _java(*lines: str) -> str:
    return DECLS + "".join(f"        {line}\n" for line in lines)


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.move(f_A, f_B, CS);", "f_B.putRaw(f_A.raw());"),
        ("Cobol.move(f_J, f_L, CS);", "f_L.putRaw(f_J.raw());"),
        ("Cobol.move(f_G, f_J, CS);", "f_J.putRaw(f_G.raw());"),
        ("Cobol.move(f_A, f_G, CS);", "f_G.putRaw(f_A.raw());"),
        ("Cobol.move(f_A, f_T.at(Cobol.toInt(f_Z), 4).ref(1, Integer.valueOf(4)), CS);",
         "f_T.at(Cobol.toInt(f_Z), 4).ref(1, Integer.valueOf(4)).putRaw(f_A.raw());"),
        ("Cobol.move(f_T.ref(9, null), f_A, CS);", "f_A.putRaw(f_T.ref(9, null).raw());"),
        ("Cobol.move(pack_g(), f_A, CS);", "f_A.putRaw(pack_g().raw());"),
        ("Cobol.move(f_A, f_B, CS); Cobol.move(f_B, f_J, CS);", "f_B.putRaw(f_A.raw()); f_J.putRaw(f_B.raw());"),
    ],
)  # fmt: skip
def test_a_copy_of_equal_width_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_byte_copy(_java(call)) == (_java(plain), plain.count("putRaw"))


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.moveFigurative(Figurative.SPACES, f_A, CS);", 'f_A.putRaw(" ".repeat(4).getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.ZEROS, f_G, CS);", 'f_G.putRaw("0".repeat(4).getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.LOW_VALUES, f_L, CS);", "f_L.putRaw(new byte[4]);"),
        ("Cobol.moveFigurative(Figurative.SPACES, f_O, CS);", 'f_O.putRaw(" ".getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.LOW_VALUES, f_T.at(2, 4), CS);", "f_T.at(2, 4).putRaw(new byte[12]);"),
    ],
)
def test_a_fill_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_figurative_fill(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "call, plain",
    [
        (f"Cobol.moveFigurative(Figurative.SPACES, {V4}, CS);", f'{V4}.putRaw(" ".repeat(4).getBytes(CS));'),
        (f"Cobol.moveFigurative(Figurative.ZEROS, {V2}, CS);", f'{V2}.putRaw("0".repeat(2).getBytes(CS));'),
        (f"Cobol.moveFigurative(Figurative.LOW_VALUES, {V4}, CS);", f"{V4}.putRaw(new byte[4]);"),
    ],
)
def test_a_fill_of_an_inline_view_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_figurative_fill(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "call, plain",
    [
        (f"Cobol.move(f_A, {V4}, CS);", f"{V4}.putRaw(f_A.raw());"),
        (f"Cobol.move({V4}, f_B, CS);", f"f_B.putRaw({V4}.raw());"),
        (f"Cobol.move({V4}, {V4}, CS);", f"{V4}.putRaw({V4}.raw());"),
        (f"Cobol.move({V2}, f_T.ref(1, Integer.valueOf(2)), CS);", f"f_T.ref(1, Integer.valueOf(2)).putRaw({V2}.raw());"),
    ],
)  # fmt: skip
def test_a_copy_through_an_inline_view_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_byte_copy(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "call",
    [
        f"Cobol.move(f_A, {V2}, CS);",
        f"Cobol.move({V2}, f_A, CS);",
        f"Cobol.move(f_A, {V4J}, CS);",
        f"Cobol.moveFigurative(Figurative.SPACES, {V4J}, CS);",
        f"Cobol.moveFigurative(Figurative.HIGH_VALUES, {V4}, CS);",
        "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f_G.storage(), f_G.offset() + n, 4, false), CS);",
        "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, base + 4, 4, false), CS);",
        "Cobol.moveFigurative(Figurative.SPACES, Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, false), CS);",
        f"Cobol.move(f_A, {V4}, CS, order);",
    ],
)  # fmt: skip
def test_other_views_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_byte_copy(java) == (java, 0)
    assert I.plain_figurative_fill(java) == (java, 0)


@pytest.mark.parametrize(
    "call",
    [
        "Cobol.move(f_A, f_S, CS);",
        "Cobol.move(f_S, f_A, CS);",
        'Cobol.move("ABCD", f_A, CS);',
        "Cobol.move(v_name, f_A, CS);",
        "Cobol.move(f_Z, f_A, CS);",
        "Cobol.move(f_A, f_Z, CS);",
        "Cobol.move(f_Z.ref(1, Integer.valueOf(4)), f_A, CS);",
        "Cobol.move(f_E, f_A, CS);",
        "Cobol.move(f_A, f_X, CS);",
        "Cobol.move(f_A, f_B, CS, order);",
        "Cobol.move(f_A, f_T.ref(1, Integer.valueOf(n)), CS);",
        "Cobol.move(f_A, pack_g(), CS);",
        "Cobol.move(pack_g(), f_T.at(Cobol.toInt(f_Z), 4), CS);",
        "// Cobol.move(f_A, f_B, CS);",
        "Cobol.moveFigurative(Figurative.HIGH_VALUES, f_A, CS);",
        "Cobol.moveFigurative(Figurative.QUOTES, f_A, CS);",
        "Cobol.moveFigurative(Figurative.SPACES, f_Z, CS);",
        "Cobol.moveFigurative(Figurative.ZEROS, f_X, CS);",
        "Cobol.moveFigurative(Figurative.SPACES, pack_g(), CS);",
        "Cobol.moveFigurative(Figurative.SPACES, f_T.ref(n, null), CS);",
    ],
)
def test_other_moves_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_byte_copy(java) == (java, 0)
    assert I.plain_figurative_fill(java) == (java, 0)


@pytest.mark.parametrize("idiomatic", [False, True])
def test_translate_rewrites_only_under_idiomatic(tmp_path, idiomatic: bool) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    source = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MOVES.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A PIC X(4).
       01 WS-B PIC X(4).
       PROCEDURE DIVISION.
           MOVE WS-A TO WS-B.
           MOVE SPACES TO WS-A.
           GOBACK.
"""
    stub = "package com.example.service;\n\npublic class MovesService {\n}\n"
    program = tmp_path / "MOVES.cbl"
    program.write_text(source, encoding="utf-8")
    res = P.translate(program, [], stub, "com.example", idiomatic=idiomatic)
    assert ("putRaw" in res.java) is idiomatic
    if idiomatic:
        assert res.stats["idiomatic"]["byte_copies"] == 1
        assert res.stats["idiomatic"]["figurative_fills"] == 1


HARNESS = """\
import com.example.cobolrt.*;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Diff {
    static final int SIZE = 48;

    interface Move { void run(Storage s, Charset CS); }

    static void same(String name, byte[] start, Charset cs, Move runtime, Move plain) {
        Storage a = Storage.of(start.clone());
        Storage b = Storage.of(start.clone());
        runtime.run(a, cs);
        plain.run(b, cs);
        if (!Arrays.equals(a.bytes, b.bytes)) {
            System.out.println(name + " differs under " + cs);
            System.exit(1);
        }
    }

    static Field x(Storage s, int off, int len) { return Field.alphanumeric(s, off, len, false); }

    static Field v(Storage s, int off, int len) {
        Field g = Field.group(s, 8, 32);
        return Field.alphanumeric(g.storage(), g.offset() + off, len, false);
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            for (int v = 0; v < 256; v++) {
                byte[] start = new byte[SIZE];
                for (int i = 0; i < SIZE; i++) start[i] = (byte) (v + i);
                same("alnum", start, cs, (s, CS) -> Cobol.move(x(s, 0, 4), x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(x(s, 0, 4).raw()));
                same("justified", start, cs,
                        (s, CS) -> Cobol.move(x(s, 0, 4), Field.alphanumeric(s, 8, 4, true), CS),
                        (s, CS) -> Field.alphanumeric(s, 8, 4, true).putRaw(x(s, 0, 4).raw()));
                same("group", start, cs,
                        (s, CS) -> Cobol.move(Field.group(s, 0, 4), Field.alphabetic(s, 8, 4, false), CS),
                        (s, CS) -> Field.alphabetic(s, 8, 4, false).putRaw(Field.group(s, 0, 4).raw()));
                same("into group", start, cs, (s, CS) -> Cobol.move(x(s, 0, 4), Field.group(s, 8, 4), CS),
                        (s, CS) -> Field.group(s, 8, 4).putRaw(x(s, 0, 4).raw()));
                for (int at : new int[] {1, 2, 3}) {
                    same("overlap", start, cs, (s, CS) -> Cobol.move(x(s, 2, 8), x(s, at, 8), CS),
                            (s, CS) -> x(s, at, 8).putRaw(x(s, 2, 8).raw()));
                }
                same("views", start, cs,
                        (s, CS) -> Cobol.move(x(s, 0, 4).at(2, 4), x(s, 16, 12).ref(3, Integer.valueOf(4)), CS),
                        (s, CS) -> x(s, 16, 12).ref(3, Integer.valueOf(4)).putRaw(x(s, 0, 4).at(2, 4).raw()));
                same("view fill", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.SPACES, v(s, 16, 4), CS),
                        (s, CS) -> v(s, 16, 4).putRaw(" ".repeat(4).getBytes(CS)));
                same("view zeros", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, v(s, 17, 2), CS),
                        (s, CS) -> v(s, 17, 2).putRaw("0".repeat(2).getBytes(CS)));
                same("view copy", start, cs, (s, CS) -> Cobol.move(v(s, 0, 4), v(s, 20, 4), CS),
                        (s, CS) -> v(s, 20, 4).putRaw(v(s, 0, 4).raw()));
                same("spaces", start, cs, (s, CS) -> Cobol.moveFigurative(Figurative.SPACES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(" ".repeat(4).getBytes(CS)));
                same("zeros", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.group(s, 8, 4), CS),
                        (s, CS) -> Field.group(s, 8, 4).putRaw("0".repeat(4).getBytes(CS)));
                same("low", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.LOW_VALUES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(new byte[4]));
            }
        }
        System.out.println("same");
    }
}
"""


def test_the_runtime_writes_the_same_bytes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for source in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = source.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / source.name).write_text(text, encoding="utf-8")
    (tmp_path / "Diff.java").write_text(HARNESS, encoding="utf-8")
    out = tmp_path / "out"
    subprocess.run(
        [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(tmp_path / "Diff.java")],
        check=True,
        capture_output=True,
    )
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Diff"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same", res.stdout + res.stderr
