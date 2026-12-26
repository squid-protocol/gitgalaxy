"""#11689: under ``--idiomatic`` a number MOVEd into a packed or binary item is written by a helper, and the helper
leaves the bytes (the sender's too) the runtime's ``Cobol.move`` leaves."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parent))
from javac_server import javac as javac_run

DECLS = """\
    private final Field f_Z = Field.zoned(s, 0, 11, 0, false, false, false);
    private final Field f_S = Field.zoned(s, 11, 12, 2, true, false, false);
    private final Field f_L = Field.zoned(s, 23, 4, 0, true, true, false);
    private final Field f_T = Field.zoned(s, 27, 4, 0, true, false, true);
    private final Field f_P = Field.packed(s, 32, 11, 0, true);
    private final Field f_Q = Field.packed(s, 38, 12, 2, true);
    private final Field f_B = Field.binary(s, 45, 4, 0, true, false);
    private final Field f_V = Field.binary(s, 47, 5, 3, true, false);
    private final Field f_W = Field.binary(s, 51, 16, 0, false, false);
    private BigDecimal f_dec = BigDecimal.ZERO;  // LIFTED PIC S9(9)V99
    private long f_long;  // LIFTED PIC S9(9) BINARY
    private static final BigDecimal D0 = new BigDecimal("0");
"""


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


INLINE_P = "Field.packed(s, base + 3, 7, 0, true)"
INLINE_S = "Field.zoned(s, base + 2, 4, 0, true, false, false)"


@pytest.mark.parametrize(
    "sender, receiver, plain, helpers",
    [
        ("f_dec", "f_Q", "movePacked(f_dec, f_Q);", ["movePacked"]),
        ("f_dec", "f_P.at(2, 19)", "movePacked(f_dec, f_P.at(2, 19));", ["movePacked"]),
        (
            "BigDecimal.valueOf(f_long)",
            INLINE_P,
            f"movePacked(BigDecimal.valueOf(f_long), {INLINE_P});",
            ["movePacked"],
        ),
        ("D0", "f_P", "movePacked(D0, f_P);", ["movePacked"]),
        ("BigDecimal.valueOf(5)", "f_Q", "movePacked(BigDecimal.valueOf(5), f_Q);", ["movePacked"]),
        ("f_Z", "f_P", "moveDigitsPacked(f_Z, f_P);", ["moveDigitsPacked", "movePacked"]),
        ("f_Z.at(i)", INLINE_P, f"moveDigitsPacked(f_Z.at(i), {INLINE_P});", ["moveDigitsPacked", "movePacked"]),
        ("f_S", "f_Q", "moveOverpunchedPacked(f_S, f_Q);", ["moveOverpunchedPacked", "movePacked"]),
        (INLINE_S, "f_P", f"moveOverpunchedPacked({INLINE_S}, f_P);", ["moveOverpunchedPacked", "movePacked"]),
    ],
)
def test_a_number_into_a_packed_item(sender: str, receiver: str, plain: str, helpers: list[str]) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    for helper in helpers:
        assert out.count(f"private static void {helper}(") == 1
    again = I.plain_number_move(out)[0]
    assert again.count("private static void movePacked(") == 1


@pytest.mark.parametrize(
    "sender, receiver, plain, helpers",
    [
        ("f_P", "f_Q", "movePacked(f_P, f_Q);", ["static void movePacked(Field", "static void movePacked(BigDecimal"]),
        (
            "f_B",
            "f_P.at(2, 19)",
            "movePacked(f_B, f_P.at(2, 19));",
            ["static void movePacked(Field", "static void movePacked(BigDecimal"],
        ),
        ("f_dec", "f_V", "moveBinary(f_dec, f_V);", ["static void moveBinary(BigDecimal"]),
        ("f_dec", "f_B", "moveBinary(f_dec, f_B);", ["static void moveBinary(BigDecimal"]),
        ("D0", "f_V", "moveBinary(D0, f_V);", ["static void moveBinary(BigDecimal"]),
        (
            "BigDecimal.valueOf(f_long)",
            "f_V",
            "moveBinary(BigDecimal.valueOf(f_long), f_V);",
            ["static void moveBinary(BigDecimal"],
        ),
        ("f_V", "f_V.at(2)", "moveBinary(f_V, f_V.at(2));", ["static void moveBinary(Field"]),
        ("f_B", "f_V", "moveBinary(f_B, f_V);", ["static void moveBinary(Field"]),
        ("f_Q", "f_B", "moveBinary(f_Q, f_B);", ["static void moveBinary(Field"]),
        ("f_W", "f_B", "moveBinary(f_W, f_B);", ["static void moveBinary(Field"]),
        ("f_Z", "f_V", "moveDigitsBinary(f_Z, f_V);", ["static void moveDigitsBinary(Field"]),
    ],
)
def test_a_number_from_an_item_or_into_a_binary_one(sender: str, receiver: str, plain: str, helpers: list[str]) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    for helper in helpers:
        assert out.count(f"private {helper}") == 1
    again = I.plain_number_move(out)[0]
    assert again.count("private static void") == out.count("private static void")


def test_the_two_binary_item_helpers_live_together() -> None:
    calls = "Cobol.move(f_B, f_V, CS);\n        Cobol.move(f_B, f_B, CS);"
    out, count = I.plain_number_move(_java(calls))
    assert count == 2
    assert out.count("private static void moveBinary(Field from, Field to)") == 1
    assert out.count("private static void moveBinary(Field from, Field to, long min, long max)") == 1


@pytest.mark.parametrize(
    "call",
    [
        "Cobol.move(f_L, f_P, CS);",  # a leading overpunched sign
        "Cobol.move(f_T, f_P, CS);",  # a separate sign
        "Cobol.move(f_S, f_V, CS);",  # a signed DISPLAY sender into binary
        "Cobol.move(f_Z.ref(1, 2, CS), f_V, CS);",
        "Cobol.move(other, f_P, CS);",
        "Cobol.move(other, f_V, CS);",
        "Cobol.move(BigDecimal.valueOf(other), f_P, CS);",
        "// Cobol.move(f_Z, f_P, CS);",
    ],
)
def test_other_moves_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_number_move(java) == (java, 0)


PROOF = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Packed {
    static Charset CS;
    static int compared;
__HELPERS__
    interface Make {
        Field of(Storage s, int at);
    }

    interface Move {
        void run(Field from, Field to);
    }

    static String outcome(byte[] sender, Make from, Make to, Move move) {
        Storage s = new Storage(48);
        Arrays.fill(s.bytes, (byte) 0x5A);
        System.arraycopy(sender, 0, s.bytes, 0, sender.length);
        String thrown = "";
        try {
            move.run(from.of(s, 0), to.of(s, 24));
        } catch (RuntimeException e) {
            thrown = e.getClass().getName() + " " + e.getMessage();
        }
        return thrown + Arrays.toString(s.bytes);
    }

    static void same(byte[] sender, Make from, Make to, Move helper, String what) {
        String runtime = outcome(sender, from, to, (a, b) -> Cobol.move(a, b, CS));
        String plain = outcome(sender, from, to, helper);
        compared++;
        if (!runtime.equals(plain)) throw new AssertionError(what + " " + runtime + " != " + plain);
    }

    static final int[][] SHAPES = {{1, 0}, {2, 0}, {3, 0}, {4, 2}, {7, 0}, {11, 0}, {11, 2}, {12, 2}, {15, 0},
            {17, 2}, {18, 0}, {19, 4}};

    static void items(String mode) {
        for (int[] a : SHAPES) {
            int n = a[0], sc = a[1];
            if (n > 18) continue;
            String digits = "987654321098765432".substring(0, n);
            String zeros = "0".repeat(n);
            String head = digits.substring(0, n - 1);
            java.util.List<String> texts = new java.util.ArrayList<>(java.util.List.of(digits, zeros,
                    "9".repeat(n), " ".repeat(n), "A".repeat(n), "\\u0000".repeat(n)));
            for (char last : "{}ABIJKRSZ0159 !-+".toCharArray()) {
                texts.add(head + last);
                texts.add("0".repeat(n - 1) + last);
                texts.add(" ".repeat(n - 1) + last);
            }
            for (int[] b : SHAPES) {
                for (String text : texts) {
                    byte[] bytes = text.getBytes(CS);
                    for (boolean to : new boolean[] {false, true}) {
                        Make held = (s, at) -> Field.packed(s, at, b[0], b[1], to);
                        String what = mode + " " + n + "," + sc + " " + b[0] + "," + b[1] + " " + to + " " + text;
                        same(bytes, (s, at) -> Field.zoned(s, at, n, sc, false, false, false), held,
                                (x, y) -> moveDigitsPacked(x, y), "unsigned " + what);
                        same(bytes, (s, at) -> Field.zoned(s, at, n, sc, true, false, false), held,
                                (x, y) -> moveOverpunchedPacked(x, y), "signed " + what);
                        Make wide = (s, at) -> Field.binary(s, at, b[0], b[1], to, false);
                        same(bytes, (s, at) -> Field.zoned(s, at, n, sc, false, false, false), wide,
                                (x, y) -> moveDigitsBinary(x, y), "binary " + what);
                    }
                }
            }
        }
    }

    static void binaries(String mode) {
        String[] numbers = {"0", "1", "-1", "0.001", "-0.001", "9.999", "-12.5", "99", "100", "-100", "32767",
                "32768", "-32769", "65536", "99999", "-100000", "2147483648", "99999999999", "999999999999999999",
                "-999999999999999999", "18446744073709551615", "-12345678901234567890.12345", "1E+3"};
        for (String number : numbers) {
            BigDecimal v = new BigDecimal(number);
            for (int[] b : SHAPES) {
                if (b[0] > 18) continue;
                for (int flags = 0; flags < 4; flags++) {
                    boolean signed = (flags & 1) != 0;
                    boolean nat = (flags & 2) != 0;
                    Make to = (s, at) -> Field.binary(s, at, b[0], b[1], signed, nat);
                    String what = mode + " " + number + " " + b[0] + "," + b[1] + " " + signed + " " + nat;
                    same(new byte[0], to, to, (x, y) -> moveBinary(v, y), v, "value " + what);
                    for (int[] a : SHAPES) {
                        if (a[0] > 18) continue;
                        for (boolean minus : new boolean[] {false, true}) {
                            Storage held = new Storage(16);
                            Field source = Field.binary(held, 0, a[0], a[1], minus, false);
                            try {
                                Cobol.move(v, source, CS);
                            } catch (RuntimeException e) {
                                continue;
                            }
                            Make from = (s, at) -> Field.binary(s, at, a[0], a[1], minus, false);
                            same(Arrays.copyOf(held.bytes, source.length()), from, to,
                                    (x, y) -> moveBinary(x, y), "binary " + a[0] + "," + a[1] + " " + what);
                        }
                    }
                }
            }
        }
        for (int[] a : SHAPES) {
            if (a[0] > 18) continue;
            int size = a[0] / 2 + 1;
            for (int[] digits : new int[][] {{0, 0x0C}, {0, 0x0D}, {0, 0x0F}, {0, 0x0A}, {0x12, 0x3C},
                    {0x12, 0x3D}, {0x99, 0x9B}, {0x99, 0x9F}, {0xAB, 0xCD}, {0x40, 0x40}}) {
                byte[] bytes = new byte[size];
                Arrays.fill(bytes, (byte) digits[0]);
                bytes[size - 1] = (byte) digits[1];
                for (int[] b : SHAPES) {
                    for (int flags = 0; flags < 4; flags++) {
                        boolean minus = (flags & 1) != 0;
                        boolean signed = (flags & 2) != 0;
                        Make from = (s, at) -> Field.packed(s, at, a[0], a[1], minus);
                        String what = mode + " packed " + a[0] + "," + a[1] + " " + Arrays.toString(bytes) + " "
                                + b[0] + "," + b[1] + " " + minus + " " + signed;
                        same(bytes, from, (s, at) -> Field.packed(s, at, b[0], b[1], signed),
                                (x, y) -> movePacked(x, y), what);
                        if (b[0] <= 18) {
                            same(bytes, from, (s, at) -> Field.binary(s, at, b[0], b[1], signed, false),
                                    (x, y) -> moveBinary(x, y), "into binary " + what);
                        }
                    }
                }
            }
        }
    }

    static void same(byte[] sender, Make from, Make to, Move helper, BigDecimal value, String what) {
        String runtime = outcome(sender, from, to, (a, b) -> Cobol.move(value, b, CS));
        String plain = outcome(sender, from, to, helper);
        compared++;
        if (!runtime.equals(plain)) throw new AssertionError(what + " " + runtime + " != " + plain);
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (boolean pfd : new boolean[] {false, true}) {
                Cobol.swapNumprocPfd(pfd);
                items(name + " " + pfd);
                valuesAgainstTheRuntime(name + " " + pfd);
                for (int trunc = 0; trunc < 3; trunc++) {
                    Cobol.swapTruncBinary(trunc != 1);
                    Cobol.swapTruncOpt(trunc == 2);
                    binaries(name + " pfd=" + pfd + " trunc=" + trunc);
                }
                Cobol.swapTruncBinary(true);
                Cobol.swapTruncOpt(false);
            }
        }
        System.out.println("same " + (compared > 50000));
    }
__VALUES__}
"""

VALUES = """\
    static void valuesAgainstTheRuntime(String mode) {
        String[] numbers = {"0", "1", "-1", "0.001", "-0.001", "-0.00", "9.999", "-12.5", "99", "100", "-100",
                "12345.67", "99999999999", "-100000000000.5", "999999999999999999", "1000000000000000000",
                "-12345678901234567890.12345", "1E+3"};
        for (String number : numbers) {
            BigDecimal v = new BigDecimal(number);
            for (int[] b : SHAPES) {
                for (boolean signed : new boolean[] {false, true}) {
                    Storage runtime = new Storage(16);
                    Storage plain = new Storage(16);
                    Cobol.move(v, Field.packed(runtime, 2, b[0], b[1], signed), CS);
                    movePacked(v, Field.packed(plain, 2, b[0], b[1], signed));
                    compared++;
                    if (!Arrays.equals(runtime.bytes, plain.bytes)) {
                        throw new AssertionError(mode + " " + number + " " + b[0] + "," + b[1] + " " + signed + " "
                                + Arrays.toString(runtime.bytes) + " != " + Arrays.toString(plain.bytes));
                    }
                }
            }
        }
    }
"""


def test_the_packed_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    helpers = I._MOVE_PACKED_HELPER + I._MOVE_DIGITS_PACKED_HELPER + I._MOVE_OVERPUNCHED_PACKED_HELPER
    helpers += I._MOVE_PACKED_ITEM_HELPER + I._MOVE_BINARY_NUMBER_HELPER + I._MOVE_BINARY_ITEM_HELPER
    helpers += I._MOVE_DIGITS_BINARY_HELPER
    source = tmp_path / "Packed.java"
    source.write_text(PROOF.replace("__HELPERS__", helpers).replace("__VALUES__", VALUES), encoding="utf-8")
    out = tmp_path / "out"
    built = javac_run(
        [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(source)],
        capture_output=True,
        encoding="utf-8",
    )
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Packed"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same true", res.stderr
