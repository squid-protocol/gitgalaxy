"""#11689: under --idiomatic a numeric-edited item of 9's (a fixed plus and a point allowed) into a number is
moveDeedited: text of the PICTURE's shape is the number it shows. Other bytes, minus zero and every other PICTURE keep
Cobol.move."""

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
    private final Field f_A = Field.numericEdited(s, 0, 14, "+9999999999.99", false);
    private final Field f_B = Field.numericEdited(s, 14, 7, "9999.99", false);
    private final Field f_C = Field.numericEdited(s, 21, 6, "+9(5)", false);
    private final Field f_Z = Field.zoned(s, 30, 12, 2, true, false, false);
    private final Field f_P = Field.packed(s, 42, 12, 2, true);
    private final Field f_H = Field.binary(s, 50, 9, 0, true, false);
    private final Field f_E = Field.numericEdited(s, 54, 14, "+9999999999.99", false);
    private final Field f_M = Field.numericEdited(s, 70, 8, "-9999.99", false);
    private final Field f_Y = Field.numericEdited(s, 78, 7, "ZZZ9.99", false);
    private final Field f_F = Field.numericEdited(s, 85, 6, "++++99", false);
    private final Field f_R = Field.numericEdited(s, 91, 8, "9,999.99", false);
    private final Field f_X = Field.alphanumeric(s, 100, 14, false);
    private final Field f_G = Field.group(s, 114, 14);
    private final Field f_D = Field.hfp(s, 130, true);
    private Field pack_a() {
        return f_A;
    }
"""
INLINE = 'Field.numericEdited(s, base + i * 7, 7, "9999.99", false)'
WIDE = "[+-][0-9]{10}\\\\.[0-9]{2}"
SHORT = "[0-9]{4}\\\\.[0-9]{2}"


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


@pytest.mark.parametrize(
    "sender, receiver, shape",
    [
        ("f_A", "f_Z", WIDE),
        ("f_A", "f_P", WIDE),
        ("f_A", "f_H", WIDE),
        ("f_A", "f_E", WIDE),
        ("pack_a()", "f_P.at(i)", WIDE),
        ("f_B", "f_B", SHORT),
        ("f_B.at(i)", "Field.zoned(s, base, 6, 2, false, false, false)", SHORT),
        (INLINE, "Field.packed(s, base, 9, 2, true)", SHORT),
        ("f_C", "f_Z", "[+-][0-9]{5}"),
        ("f_Y", "f_Z", " {0,3}[0-9]+\\\\.[0-9]{2}"),
    ],
)
def test_the_move_is_the_helper(sender: str, receiver: str, shape: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f'        moveDeedited({sender}, {receiver}, "{shape}");\n' in out
    assert out.count(I._MOVE_DEEDITED_HELPER) == 1


@pytest.mark.parametrize(
    "sender, receiver",
    [
        ("f_M", "f_Z"),  # a minus
        ("f_F", "f_Z"),  # a floating sign
        ("f_R", "f_Z"),  # an insertion comma
        ("f_A.ref(1, Integer.valueOf(3))", "f_Z"),
        ("f_A", "f_X"),  # text takes the bytes
        ("f_A", "f_G"),
        ("f_A", "f_D"),  # floating point
        ("f_A", "f_Z.ref(1, Integer.valueOf(3))"),
    ],
)
def test_other_moves_are_not_deedited(sender: str, receiver: str) -> None:
    out, _ = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert "moveDeedited" not in out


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

    interface Item {
        Field at(Storage s, int off);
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

    // the PICTURE's shape with random digits (zero often), either sign; now and then one byte spoilt
    static byte[] bytes(Random random, String pic, int n) {
        byte[] b = new byte[64];
        random.nextBytes(b);
        StringBuilder text = new StringBuilder();
        for (char c : pic.toCharArray()) {
            if (c == '+') text.append(random.nextBoolean() ? '+' : '-');
            else if (c == '9') text.append(n % 4 == 0 ? '0' : (char) ('0' + random.nextInt(10)));
            else text.append(c);
        }
        if (n % 5 == 0) text.setCharAt(random.nextInt(text.length()), " -+.,*CRZA9".charAt(random.nextInt(11)));
        byte[] shown = text.toString().getBytes(CS);
        if (n % 17 != 0) System.arraycopy(shown, 0, b, 0, shown.length);
        return b;
    }

    public static void main(String[] args) {
        String[] pics = {"+9999999999.99", "9999.99", "+99999", "+9", "99999999999999999999"};
        String[] shapes = {"[+-][0-9]{10}\\\\.[0-9]{2}", "[0-9]{4}\\\\.[0-9]{2}", "[+-][0-9]{5}", "[+-][0-9]{1}",
                "[0-9]{20}"};
        Item[] receivers = {
            (s, o) -> Field.zoned(s, o, 12, 2, true, false, false),
            (s, o) -> Field.zoned(s, o, 3, 1, false, false, false),
            (s, o) -> Field.zoned(s, o, 9, 0, true, true, true),
            (s, o) -> Field.packed(s, o, 12, 2, true),
            (s, o) -> Field.packed(s, o, 5, 0, false),
            (s, o) -> Field.binary(s, o, 9, 0, true, false),
            (s, o) -> Field.binary(s, o, 4, 2, false, false),
            (s, o) -> Field.binary(s, o, 18, 0, true, true),
            (s, o) -> Field.numericEdited(s, o, 14, "+9999999999.99", false),
            (s, o) -> Field.numericEdited(s, o, 7, "9999.99", false),
            (s, o) -> Field.numericEdited(s, o, 8, "ZZZ9.99-", true),
        };
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (boolean std : new boolean[] {false, true}) {
                for (boolean opt : new boolean[] {false, true}) {
                    for (boolean pfd : new boolean[] {false, true}) {
                        Cobol.swapTruncBinary(std);
                        Cobol.swapTruncOpt(opt);
                        Cobol.swapNumprocPfd(pfd);
                        Random random = new Random(11689);
                        for (int p = 0; p < pics.length; p++) {
                            String pic = pics[p], shape = shapes[p];
                            int width = pic.length();
                            for (int r = 0; r < receivers.length; r++) {
                                Item item = receivers[r];
                                for (int to : new int[] {32, 0, 3}) {
                                    for (int n = 0; n < 60; n++) {
                                        byte[] start = bytes(random, pic, n);
                                        Item from = (s, o) -> Field.numericEdited(s, o, width, pic, false);
                                        String runtime = run(start,
                                                s -> Cobol.move(from.at(s, 0), item.at(s, to), CS));
                                        String helper = run(start,
                                                s -> moveDeedited(from.at(s, 0), item.at(s, to), shape));
                                        if (!runtime.equals(helper)) {
                                            System.out.println(name + " " + pic + " " + r + " " + to + " "
                                                    + new String(start, 0, width, CS) + " " + std + opt + pfd);
                                            return;
                                        }
                                        compared++;
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        System.out.println("same " + (compared > 100000));
    }
}
"""


def test_the_helper_writes_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    source = tmp_path / "Moves.java"
    source.write_text(MOVES.replace("__HELPERS__", I._MOVE_DEEDITED_HELPER), encoding="utf-8")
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
