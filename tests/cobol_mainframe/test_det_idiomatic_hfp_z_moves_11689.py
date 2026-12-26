"""#11689: under --idiomatic a floating-point item into a fixed-point one, and a constant into a floating-point one, is
Cobol.store; a numeric-edited item of leading Z's and 9's into a number is moveDeedited. Each writes the bytes the
runtime's MOVE writes."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from javac_server import javac as javac_run

DECLS = """\
    private final Field f_F = Field.hfp(s, 0, false);
    private final Field f_D = Field.hfp(s, 8, true);
    private final Field f_Z = Field.zoned(s, 16, 14, 0, false, false, false);
    private final Field f_S = Field.zoned(s, 30, 12, 2, true, false, false);
    private final Field f_P = Field.packed(s, 42, 9, 2, true);
    private final Field f_B = Field.binary(s, 48, 9, 3, true, false);
    private final Field f_E = Field.numericEdited(s, 56, 10, "ZZZZZZZZZ9", false);
    private final Field f_M = Field.numericEdited(s, 66, 7, "ZZZ9.99", false);
    private final Field f_C = Field.numericEdited(s, 74, 5, "+ZZZ9", false);
    private final Field f_A = Field.numericEdited(s, 80, 4, "99ZZ", false);
    private final Field f_X = Field.alphanumeric(s, 84, 10, false);
"""
INLINE = "Field.packed(s, base + i * 8, 7, 1, true)"
ZERO = '    private static final BigDecimal D0 = new BigDecimal("0");\n'
E_SHAPE = " {0,9}[0-9]+"
M_SHAPE = " {0,3}[0-9]+\\\\.[0-9]{2}"


def _java(line: str) -> str:
    head = "import com.example.cobolrt.Cobol;\nimport com.example.cobolrt.Funcs;\n"
    return head + "class C {\n" + ZERO + DECLS + f"        {line}\n}}\n"


@pytest.mark.parametrize(
    "sender, receiver, written",
    [
        ("f_D", "f_Z", "Cobol.store(f_Z, Hfp.toFixed(Cobol.num(f_D, CS), 0, 18), false, CS)"),
        ("f_F", "f_S", "Cobol.store(f_S, Hfp.toFixed(Cobol.num(f_F, CS), 2, 9), false, CS)"),
        ("f_F.at(i)", "f_P.at(i)", "Cobol.store(f_P.at(i), Hfp.toFixed(Cobol.num(f_F.at(i), CS), 2, 9), false, CS)"),
        ("f_D", "f_B", "Cobol.store(f_B, Hfp.toFixed(Cobol.num(f_D, CS), 3, 18), false, CS)"),
        ("f_D", INLINE, f"Cobol.store({INLINE}, Hfp.toFixed(Cobol.num(f_D, CS), 1, 18), false, CS)"),
        ("D0", "f_D", "Cobol.store(f_D, D0, false, CS)"),
        ("BigDecimal.valueOf(7L)", "f_F", "Cobol.store(f_F, BigDecimal.valueOf(7L), false, CS)"),
        ("f_E", "f_Z", f'moveDeedited(f_E, f_Z, "{E_SHAPE}")'),
        ("f_M", "f_P", f'moveDeedited(f_M, f_P, "{M_SHAPE}")'),
    ],
)
def test_the_move_is_rewritten(sender: str, receiver: str, written: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        {written};\n" in out
    assert ("import com.example.cobolrt.Hfp;\n" in out) == ("Hfp.toFixed" in written)


@pytest.mark.parametrize(
    "sender, receiver",
    [
        ("f_D", "f_E"),  # an edited receiver
        ("f_D", "f_F"),  # floating point into floating point
        ("f_D", "f_X"),
        ("f_Z", "f_D"),  # a data item into floating point reads its bytes
        ("f_C", "f_Z"),  # a sign with Z's
        ("f_A", "f_Z"),  # Z's after 9's
    ],
)
def test_other_moves_keep_the_runtime(sender: str, receiver: str) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(line))
    assert count == 0
    assert f"        {line}\n" in out


MOVES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Random;

public class Moves {
    static Charset CS;
    static int compared;
__HELPERS__
    interface Move {
        void run(Storage s);
    }

    static String run(byte[] start, Move move) {
        Storage s = new Storage(start.length);
        System.arraycopy(start, 0, s.bytes, 0, start.length);
        try {
            move.run(s);
        } catch (RuntimeException e) {
            return e.getClass().getName() + " " + e.getMessage();
        }
        return Arrays.toString(s.bytes);
    }

    static boolean same(String what, byte[] start, Move runtime, Move rewritten) {
        String expected = run(start, runtime), actual = run(start, rewritten);
        if (!expected.equals(actual)) {
            System.out.println(CS + " " + what + " " + Arrays.toString(start) + " " + expected + " " + actual);
            return false;
        }
        compared++;
        return true;
    }

    // any bytes; a value of an ordinary size; or one half way between two receiver digits
    static byte[] floating(Random random, int n) {
        byte[] b = new byte[64];
        random.nextBytes(b);
        if (n % 3 == 1) {
            b[0] = (byte) ((b[0] & 0x80) | (0x3C + random.nextInt(20)));
        } else if (n % 3 == 2) {
            Arrays.fill(b, 0, 8, (byte) 0);
            b[0] = (byte) ((random.nextInt(2) << 7) | 0x41);
            b[1] = (byte) (random.nextInt(16) << 4 | new int[] {0, 2, 8, 10}[random.nextInt(4)]);
        }
        return b;
    }

    static boolean floats(Random random) {
        for (boolean wide : new boolean[] {false, true}) {
            int significant = wide ? 18 : 9;
            for (int digits : new int[] {1, 9, 12, 18}) {
                for (int scale : new int[] {0, 1, 2}) {
                    if (scale > digits) continue;
                    for (boolean signed : new boolean[] {false, true}) {
                        for (int n = 0; n < 150; n++) {
                            byte[] start = floating(random, n);
                            String what = wide + " " + digits + " " + scale + " " + signed;
                            if (!same("zoned " + what, start,
                                    s -> Cobol.move(Field.hfp(s, 0, wide),
                                            Field.zoned(s, 32, digits, scale, signed, false, false), CS),
                                    s -> Cobol.store(Field.zoned(s, 32, digits, scale, signed, false, false),
                                            Hfp.toFixed(Cobol.num(Field.hfp(s, 0, wide), CS), scale, significant),
                                            false, CS))) return false;
                            if (!same("packed " + what, start,
                                    s -> Cobol.move(Field.hfp(s, 0, wide),
                                            Field.packed(s, 32, digits, scale, signed), CS),
                                    s -> Cobol.store(Field.packed(s, 32, digits, scale, signed),
                                            Hfp.toFixed(Cobol.num(Field.hfp(s, 0, wide), CS), scale, significant),
                                            false, CS))) return false;
                            if (!same("binary " + what, start,
                                    s -> Cobol.move(Field.hfp(s, 0, wide),
                                            Field.binary(s, 32, digits, scale, signed, false), CS),
                                    s -> Cobol.store(Field.binary(s, 32, digits, scale, signed, false),
                                            Hfp.toFixed(Cobol.num(Field.hfp(s, 0, wide), CS), scale, significant),
                                            false, CS))) return false;
                        }
                    }
                }
            }
        }
        return true;
    }

    static boolean constants() {
        for (String value : new String[] {"0", "1", "-7", "100", "999999999", "-12345678901234567", "1234567890123"}) {
            for (boolean wide : new boolean[] {false, true}) {
                BigDecimal c = new BigDecimal(value);
                if (!same("constant " + value + " " + wide, new byte[64],
                        s -> Cobol.move(c, Field.hfp(s, 0, wide), CS),
                        s -> Cobol.store(Field.hfp(s, 0, wide), c, false, CS))) return false;
            }
        }
        return true;
    }

    // blanks then digits, the item's own form; or with one byte spoilt; or all blank
    static byte[] edited(Random random, int n, int zs, int width, int point) {
        byte[] b = new byte[64];
        random.nextBytes(b);
        StringBuilder text = new StringBuilder();
        int blanks = n % 5 == 0 ? zs : random.nextInt(zs + 1);
        for (int i = 0; i < width; i++) {
            if (i == point) text.append('.');
            else if (i < blanks) text.append(' ');
            else text.append(n % 7 == 0 ? '0' : (char) ('0' + random.nextInt(10)));
        }
        if (n % 4 == 1) text.setCharAt(random.nextInt(width), " -+.,x0".charAt(random.nextInt(7)));
        if (n % 11 == 3) text = new StringBuilder(" ".repeat(width));
        byte[] raw = text.toString().getBytes(CS);
        System.arraycopy(raw, 0, b, 0, raw.length);
        return b;
    }

    static boolean zees(Random random, String picture, int zs, int point, String shape) {
        int width = picture.length();
        for (int digits : new int[] {1, 4, 9, 12}) {
            for (int scale : new int[] {0, 2}) {
                if (scale > digits) continue;
                for (int n = 0; n < 300; n++) {
                    byte[] start = edited(random, n, zs, width, point);
                    String what = picture + " " + digits + " " + scale;
                    if (!same("zoned " + what, start,
                            s -> Cobol.move(Field.numericEdited(s, 0, width, picture, false),
                                    Field.zoned(s, 32, digits, scale, true, false, false), CS),
                            s -> moveDeedited(Field.numericEdited(s, 0, width, picture, false),
                                    Field.zoned(s, 32, digits, scale, true, false, false), shape))) return false;
                    if (!same("packed " + what, start,
                            s -> Cobol.move(Field.numericEdited(s, 0, width, picture, false),
                                    Field.packed(s, 32, digits, scale, false), CS),
                            s -> moveDeedited(Field.numericEdited(s, 0, width, picture, false),
                                    Field.packed(s, 32, digits, scale, false), shape))) return false;
                }
            }
        }
        return true;
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            Random random = new Random(11689);
            if (!floats(random) || !constants()
                    || !zees(random, "ZZZZZZZZZ9", 9, -1, "__E__")
                    || !zees(random, "ZZZ9.99", 3, 4, "__M__")) return;
        }
        System.out.println("same " + (compared > 30000));
    }
}
"""


def test_the_rewrites_write_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    moves = MOVES.replace("__HELPERS__", I._MOVE_DEEDITED_HELPER)
    moves = moves.replace("__E__", E_SHAPE).replace("__M__", M_SHAPE)
    source = tmp_path / "Moves.java"
    source.write_text(moves, encoding="utf-8")
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(source)]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Moves"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same true", res.stdout + res.stderr
