"""#11689: under --idiomatic a binary integer into text is moveDigitsText, a packed integer into a binary item is
moveBinary, and a wide unsigned binary integer into an unsigned DISPLAY integer is moveWhole. Every value the PICTURE
does not hold keeps Cobol.move."""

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
    private final Field f_B = Field.binary(s, 0, 9, 0, true, false);
    private final Field f_Q = Field.binary(s, 4, 16, 0, false, false);
    private final Field f_V = Field.binary(s, 12, 4, 2, true, false);
    private final Field f_P = Field.packed(s, 16, 7, 0, true);
    private final Field f_R = Field.packed(s, 20, 5, 2, true);
    private final Field f_H = Field.binary(s, 24, 15, 0, true, false);
    private final Field f_X = Field.alphanumeric(s, 32, 10, false);
    private final Field f_J = Field.alphanumeric(s, 42, 10, true);
    private final Field f_G = Field.group(s, 52, 10);
    private final Field f_A = Field.alphabetic(s, 62, 10, false);
    private final Field f_Z = Field.zoned(s, 72, 10, 0, false, false, false);
    private final Field f_S = Field.zoned(s, 82, 10, 0, true, true, true);
    private Field pack_x() {
        return f_X;
    }
"""
INLINE = "Field.alphanumeric(s, base + 169 + i * 8, 8, false)"


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


@pytest.mark.parametrize(
    "sender, receiver, written, helper",
    [
        ("f_B", "f_X", "moveDigitsText(f_B, f_X, 999999999)", I._MOVE_DIGITS_TEXT_HELPER),
        ("f_B", "f_X.at(i)", "moveDigitsText(f_B, f_X.at(i), 999999999)", I._MOVE_DIGITS_TEXT_HELPER),
        ("f_B.at(i)", INLINE, f"moveDigitsText(f_B.at(i), {INLINE}, 999999999)", I._MOVE_DIGITS_TEXT_HELPER),
        ("f_P", "f_H", "moveBinary(f_P, f_H, -999999999999999L, 999999999999999L)", I._MOVE_BINARY_HELPER),
        ("f_Q", "f_Z", "moveWhole(f_Q, f_Z, 9999999999L)", I._MOVE_WHOLE_ITEM_HELPER),
    ],
)
def test_the_move_is_the_helper(sender: str, receiver: str, written: str, helper: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        {written};\n" in out
    assert out.count(helper) == 1


@pytest.mark.parametrize(
    "sender, receiver",
    [
        ("f_B", "f_J"),  # JUSTIFIED
        ("f_B", "f_G"),  # a group takes the bytes
        ("f_B", "f_A"),  # alphabetic
        ("f_B", "pack_x()"),
        ("f_B", "f_X.ref(1, Integer.valueOf(2))"),
        ("f_Q", "f_X"),  # an unsigned doubleword does not fit a long
        ("f_V", "f_X"),  # scaled binary
        ("f_P", "f_X"),  # packed into text
        ("f_R", "f_H"),  # scaled packed
        ("f_Q", "f_S"),  # a signed receiver could read a wrapped value as negative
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

    static boolean same(String what, byte[] start, Move runtime, Move helper) {
        if (!run(start, runtime).equals(run(start, helper))) {
            System.out.println(CS + " " + what);
            return false;
        }
        compared++;
        return true;
    }

    static long top(int digits) {
        long max = 1;
        for (int i = 0; i < digits; i++) max *= 10;
        return max - 1;
    }

    // any bytes; packed digit and sign nibbles; or a small or boundary value as the sender's bytes
    static byte[] bytes(Random random, int kind, int digits) {
        byte[] b = new byte[64];
        random.nextBytes(b);
        if (kind % 4 == 1) {
            for (int i = 0; i < b.length; i++) b[i] = (byte) (random.nextInt(10) << 4 | random.nextInt(10));
            for (int i = 0; i < 16; i++) if (random.nextInt(4) == 0) b[i] = (byte) (b[i] & 0xF0 | 10 + random.nextInt(6));
        } else if (kind % 4 >= 2) {
            long max = top(digits);
            long[] values = {0, 1, -1, 9, 10, max, -max, max + 1, -max - 1, random.nextInt(), random.nextLong(),
                    Long.MIN_VALUE, Long.MAX_VALUE};
            long v = values[random.nextInt(values.length)];
            int len = kind % 4 == 2 ? (digits <= 4 ? 2 : digits <= 9 ? 4 : 8) : 8;
            for (int i = 0; i < len; i++) b[i] = (byte) (v >>> (8 * (len - 1 - i)));
        }
        return b;
    }

    static boolean text(Random random, String mode) {
        for (int digits : new int[] {1, 4, 5, 9, 10, 18}) {
            for (boolean signed : new boolean[] {false, true}) {
                if (!signed && digits > 9) continue;
                for (boolean nat : new boolean[] {false, true}) {
                    for (int width : new int[] {1, 3, 9, 10, 18, 25}) {
                        for (int to : new int[] {32, 0, 2}) {
                            for (int n = 0; n < 40; n++) {
                                if (!same(mode + " text " + digits + " " + signed + " " + nat + " " + width + " " + to,
                                        bytes(random, n, digits),
                                        s -> Cobol.move(Field.binary(s, 0, digits, 0, signed, nat),
                                                Field.alphanumeric(s, to, width, false), CS),
                                        s -> moveDigitsText(Field.binary(s, 0, digits, 0, signed, nat),
                                                Field.alphanumeric(s, to, width, false), top(digits)))) return false;
                            }
                        }
                    }
                }
            }
        }
        return true;
    }

    static boolean packed(Random random, String mode) {
        for (int digits : new int[] {1, 2, 7, 9, 15, 18}) {
            for (boolean signed : new boolean[] {false, true}) {
                for (int m : new int[] {1, 4, 9, 15, 18}) {
                    for (int shape = 0; shape < 4; shape++) {
                        boolean toSigned = (shape & 1) != 0, nat = (shape & 2) != 0;
                        long high = top(m), low = toSigned ? -high : 0;
                        for (int to : new int[] {32, 0, 2}) {
                            for (int n = 0; n < 40; n++) {
                                if (!same(mode + " packed " + digits + " " + signed + " " + m + " " + shape + " " + to,
                                        bytes(random, n % 2, digits),
                                        s -> Cobol.move(Field.packed(s, 0, digits, 0, signed),
                                                Field.binary(s, to, m, 0, toSigned, nat), CS),
                                        s -> moveBinary(Field.packed(s, 0, digits, 0, signed),
                                                Field.binary(s, to, m, 0, toSigned, nat), low, high))) return false;
                            }
                        }
                    }
                }
            }
        }
        return true;
    }

    static boolean whole(Random random, String mode) {
        for (int digits : new int[] {10, 16, 18}) {
            for (boolean nat : new boolean[] {false, true}) {
                for (int m : new int[] {1, 8, 10, 16, 18}) {
                    for (int to : new int[] {32, 0, 2}) {
                        for (int n = 0; n < 80; n++) {
                            if (!same(mode + " whole " + digits + " " + nat + " " + m + " " + to,
                                    bytes(random, n, digits),
                                    s -> Cobol.move(Field.binary(s, 0, digits, 0, false, nat),
                                            Field.zoned(s, to, m, 0, false, false, false), CS),
                                    s -> moveWhole(Field.binary(s, 0, digits, 0, false, nat),
                                            Field.zoned(s, to, m, 0, false, false, false), top(m)))) return false;
                        }
                    }
                }
            }
        }
        return true;
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (boolean std : new boolean[] {false, true}) {
                for (boolean opt : new boolean[] {false, true}) {
                    for (boolean pfd : new boolean[] {false, true}) {
                        Cobol.swapTruncBinary(std);
                        Cobol.swapTruncOpt(opt);
                        Cobol.swapNumprocPfd(pfd);
                        String mode = name + " " + std + " " + opt + " " + pfd;
                        Random random = new Random(11689);
                        if (!text(random, mode) || !packed(random, mode) || !whole(random, mode)) return;
                    }
                }
            }
        }
        System.out.println("same " + (compared > 300000));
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
    helpers = I._MOVE_DIGITS_TEXT_HELPER + I._MOVE_BINARY_HELPER + I._MOVE_WHOLE_ITEM_HELPER
    source = tmp_path / "Moves.java"
    source.write_text(MOVES.replace("__HELPERS__", helpers), encoding="utf-8")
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
