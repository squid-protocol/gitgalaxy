"""#11689: under --idiomatic a MOVE into a DISPLAY number from a lifted BigDecimal writes its digits, and one between
unsigned DISPLAY numbers of one shape that may share storage copies them. Every value the PICTURE does not hold, and
every byte that is not a digit, keeps Cobol.move."""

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
    private final Field f_M = Field.zoned(s, 0, 2, 0, false, false, false);
    private final Field f_MM = Field.zoned(s, 2, 2, 0, false, false, false);
    private final Field f_N = Field.zoned(s, 4, 9, 0, false, false, false);
    private final Field f_D = Field.zoned(s, 14, 9, 2, false, false, false);
    private final Field f_S = Field.zoned(s, 24, 12, 2, true, false, false);
    private final Field f_S2 = Field.zoned(s, 36, 12, 2, true, false, false);
    private final Field f_L = Field.zoned(s, 50, 5, 0, true, true, false);
    private final Field f_T = Field.zoned(s, 56, 5, 0, true, false, true);
    private final Field f_W = Field.zoned(s, 62, 19, 0, false, false, false);
    private BigDecimal wsAmt = BigDecimal.ZERO;
"""


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


@pytest.mark.parametrize(
    "receiver, written",
    [
        ("f_N", "moveUnsigned(wsAmt, f_N, 0, 999999999)"),
        ("f_D.at(i)", "moveUnsigned(wsAmt, f_D.at(i), 2, 999999999)"),
        ("f_S", "moveOverpunched(wsAmt, f_S, 2, 999999999999L)"),
        ("Field.zoned(s, 0, 4, 1, true, false, false)", "moveOverpunched(wsAmt, {receiver}, 1, 9999)"),
    ],
)
def test_a_lifted_decimal_writes_its_digits(receiver: str, written: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move(wsAmt, {receiver}, CS);"))
    assert count == 1
    assert f"        {written.format(receiver=receiver)};\n" in out
    assert out.count(f"static void {written.partition('(')[0]}(") == 1


@pytest.mark.parametrize(
    "sender, receiver",
    [("f_M", "f_MM"), ("f_M.at(i)", "f_MM.at(j)"), ("Field.zoned(s, b, 2, 0, false, false, false)", "f_M")],
)
def test_digits_of_one_unsigned_shape_are_copied(sender: str, receiver: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        copyDigits({sender}, {receiver});\n" in out
    assert I._COPY_DIGITS_HELPER in out


@pytest.mark.parametrize(
    "sender, receiver",
    [
        ("f_S", "f_S2"),  # signed: the runtime rewrites the sender's sign
        ("f_M", "f_N"),  # other digits
        ("f_N", "f_D"),  # other scale
        ("f_M.ref(1, Integer.valueOf(2))", "f_MM"),
        ("wsAmt", "f_L"),  # leading sign
        ("wsAmt", "f_T"),  # separate sign
        ("wsAmt", "f_W"),  # more than 18 digits
        ("wsAmt", "f_N.ref(1, Integer.valueOf(2))"),
        ("wsAmt.negate()", "f_N"),  # not a lifted item as it is
    ],
)
def test_other_moves_are_kept(sender: str, receiver: str) -> None:
    out, _ = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert not any(name in out for name in ("copyDigits(", "moveUnsigned(", "moveOverpunched("))


MOVES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Random;

public class Displays {
    static Charset CS;
    static int compared;
__HELPERS__
    // digits, scale, signed
    static final int[][] SHAPES = {{1, 0, 0}, {2, 0, 0}, {9, 0, 0}, {9, 2, 0}, {18, 0, 0}, {18, 4, 0},
            {1, 0, 1}, {4, 1, 1}, {12, 2, 1}, {18, 0, 1}};

    static Field item(Storage s, int at, int[] shape) {
        return Field.zoned(s, at, shape[0], shape[1], shape[2] == 1, false, false);
    }

    static byte[] bytes(Random random, int kind) {
        byte[] b = new byte[64];
        String from = kind % 3 == 0 ? "0123456789" : kind % 3 == 1 ? "0000000009" : "0123456789 A{}J-";
        byte[] digits = from.getBytes(CS);
        for (int i = 0; i < b.length; i++) b[i] = digits[random.nextInt(digits.length)];
        return b;
    }

    static BigDecimal value(Random random, int kind, int[] shape) {
        StringBuilder digits = new StringBuilder("0");
        int length = kind % 4 == 0 ? shape[0] : 1 + random.nextInt(22);
        for (int i = 0; i < length; i++) digits.append(random.nextInt(10));
        int scale = kind % 2 == 0 ? shape[1] : random.nextInt(8) - 2;
        BigDecimal v = new BigDecimal(new java.math.BigInteger(digits.toString()), scale);
        if (kind % 5 == 0) v = BigDecimal.valueOf(random.nextInt(2), shape[1] + 1);  // cut to zero
        return random.nextBoolean() ? v.negate() : v;
    }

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

    static boolean same(String what, byte[] start, Move runtime, Move helper) {
        if (!run(start, runtime).equals(run(start, helper))) {
            System.out.println(CS + " " + what);
            return false;
        }
        compared++;
        return true;
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            Random random = new Random(11689);
            for (int[] shape : SHAPES) {
                long max = 1;
                for (int i = 0; i < shape[0]; i++) max *= 10;
                long top = max - 1;
                for (int n = 0; n < 600; n++) {
                    byte[] start = bytes(random, n);
                    BigDecimal v = value(random, n, shape);
                    String what = "digits " + shape[0] + " scale " + shape[1] + " signed " + shape[2] + " " + v;
                    Move runtime = s -> Cobol.move(v, item(s, 8, shape), CS);
                    Move helper = shape[2] == 1
                            ? s -> moveOverpunched(v, item(s, 8, shape), shape[1], top)
                            : s -> moveUnsigned(v, item(s, 8, shape), shape[1], top);
                    if (!same(what, start, runtime, helper)) return;
                    if (shape[2] == 1) continue;
                    // one storage: apart, overlapping and onto itself
                    for (int to : new int[] {32, 9, 7, 8}) {
                        if (!same("copy to " + to + " " + what, start,
                                s -> Cobol.move(item(s, 8, shape), item(s, to, shape), CS),
                                s -> copyDigits(item(s, 8, shape), item(s, to, shape)))) return;
                    }
                }
            }
        }
        System.out.println("same " + (compared > 30000));
    }
}
"""


def test_the_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    helpers = I._COPY_DIGITS_HELPER + I._MOVE_UNSIGNED_HELPER + I._MOVE_OVERPUNCHED_HELPER
    source = tmp_path / "Displays.java"
    source.write_text(MOVES.replace("__HELPERS__", helpers), encoding="utf-8")
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(source)]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Displays"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same true", res.stdout + res.stderr
