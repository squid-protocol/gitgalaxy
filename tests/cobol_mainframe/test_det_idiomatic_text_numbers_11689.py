"""#11689: under --idiomatic a MOVE of text into a numeric or numeric-edited item is moveNumeral: a text of digits only
is that whole number, and every other byte keeps Cobol.move. A binary receiver is one too. Its item sender is alphanumeric, a group or a reference
modification; its other sender is a Java String."""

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
    private final Field f_X = Field.alphanumeric(s, 0, 4, false);
    private final Field f_G = Field.group(s, 4, 8);
    private final Field f_N = Field.zoned(s, 12, 4, 0, false, false, false);
    private final Field f_Z = Field.zoned(s, 20, 9, 0, false, false, false);
    private final Field f_S = Field.zoned(s, 30, 4, 2, true, false, false);
    private final Field f_P = Field.packed(s, 40, 7, 2, true);
    private final Field f_H = Field.binary(s, 44, 4, 0, true, false);
    private final Field f_E = Field.numericEdited(s, 50, 9, "ZZZZZZZZ9", false);
    private final Field f_A = Field.numericEdited(s, 60, 14, "+9999999999.99", false);
    private final Field f_Y = Field.alphanumeric(s, 80, 9, false);
    private final Field f_W = Field.binary(s, 90, 8, 0, false, false);
    private final Field f_D = Field.binary(s, 94, 9, 2, true, false);
    private String f_text = "";
"""


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


@pytest.mark.parametrize(
    "receiver",
    [
        "f_Z",
        "f_S",
        "f_P",
        "f_E",
        "f_A",
        "f_Z.at(i)",
        "Field.packed(s, 0, 5, 0, false)",
        "f_H",  # a signed binary integer
        "f_W",  # unsigned, COBSWAIT's PIC 9(8) COMP
        "f_D",  # scaled
        "f_H.at(i)",
        "Field.binary(s, 0, 18, 0, false, false)",
        "Field.binary(s, 0, 9, 0, false, true)",
    ],
)
@pytest.mark.parametrize(
    "sender",
    [
        "f_X",
        "f_G",
        "f_X.ref(1, Integer.valueOf(2))",
        "f_X.ref(2, n)",
        "Field.alphanumeric(s, base + 2, 6, false)",
        "f_N.ref(2, Integer.valueOf(3))",
    ],
)
def test_an_item_of_text_is_move_numeral(sender: str, receiver: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        moveNumeral({sender}, {receiver});\n" in out
    assert I._MOVE_NUMERAL_HELPER in out
    assert I._MOVE_NUMERAL_TEXT_HELPER not in out


@pytest.mark.parametrize("receiver", ["f_Z", "f_P", "f_E", "f_H", "f_W", "f_D"])
def test_a_string_is_move_numeral(receiver: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move(f_text, {receiver}, CS);"))
    assert count == 1
    assert f"        moveNumeral(f_text, {receiver});\n" in out
    assert I._MOVE_NUMERAL_TEXT_HELPER in out
    assert I._MOVE_NUMERAL_HELPER not in out


def test_a_part_of_a_typed_item_is_a_string() -> None:
    sender = "Cobol.partText(f_text, 1, 4)"
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, f_H, CS);"))
    assert count == 1
    assert f"        moveNumeral({sender}, f_H);\n" in out


@pytest.mark.parametrize(
    ("view", "numeric"),
    [
        ("Field.zoned(s, 0, 6, 0, false, false, false)", True),
        ("Field.alphanumeric(s, 0, 6, false)", False),
    ],
)
def test_a_pack_helper_of_a_number_takes_a_string(view: str, numeric: bool) -> None:
    helper = f"    private Field pack_t() {{\n        return {view};\n    }}\n"
    java = _java("Cobol.move(f_text, pack_t(), CS);").replace(
        "    private String f_text", helper + "    private String f_text"
    )
    assert helper in java
    out, count = I.plain_number_move(java)
    assert count == int(numeric)
    assert ("        moveNumeral(f_text, pack_t());\n" in out) is numeric


@pytest.mark.parametrize(
    "call",
    [
        "Cobol.move(f_X, f_Y, CS);",  # text into text
        "Cobol.move(f_A, f_Z, CS);",  # a numeric-edited sender is de-edited
        "Cobol.move(f_P, f_H, CS);",  # a packed sender is a number
        "Cobol.move(f_A, f_H, CS);",
        "Cobol.move(other, f_Z, CS);",  # not a known item
        "Cobol.move(f_X, other, CS);",
        "Cobol.move(f_N, f_Z, CS);",  # a number is read as it is
    ],
)
def test_other_senders_and_receivers_keep_the_runtime(call: str) -> None:
    java = _java(call)
    out, _ = I.plain_number_move(java)
    assert "moveNumeral(" not in out


@pytest.mark.parametrize(
    "picture, pattern",
    [("ZZZZZZZZ9", "########0"), ("9999", "0000"), ("ZZ,ZZ9", "##,##0"), ("+99999", "+00000"), ("ZZ9-", "##0-")],
)
def test_an_integer_edited_picture_has_a_pattern(picture: str, pattern: str) -> None:
    assert I._amount_pattern(picture, len(picture), False) == pattern


@pytest.mark.parametrize("picture", ["ZZZ", "Z,ZZZ", "+ZZZ", "---9", "99,99"])
def test_an_integer_edited_picture_outside_the_pattern_is_kept(picture: str) -> None:
    assert I._amount_pattern(picture, len(picture), False) is None


MOVES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.List;
import java.util.Random;
import java.util.function.Function;

public class Texts {
    static Charset CS;
    static int compared;
__HELPERS__
    static final List<Function<Storage, Field>> RECEIVERS = List.of(
            s -> Field.zoned(s, 64, 1, 0, false, false, false),
            s -> Field.zoned(s, 64, 4, 0, false, false, false),
            s -> Field.zoned(s, 64, 18, 0, false, false, false),
            s -> Field.zoned(s, 64, 4, 2, false, false, false),
            s -> Field.zoned(s, 64, 4, 4, true, false, false),
            s -> Field.zoned(s, 64, 9, 0, true, false, false),
            s -> Field.zoned(s, 64, 9, 0, true, true, false),
            s -> Field.zoned(s, 64, 9, 2, true, true, true),
            s -> Field.zoned(s, 64, 9, 2, true, false, true),
            s -> Field.packed(s, 64, 1, 0, false),
            s -> Field.packed(s, 64, 4, 0, true),
            s -> Field.packed(s, 64, 7, 2, true),
            s -> Field.packed(s, 64, 8, 3, false),
            s -> Field.packed(s, 64, 18, 0, true),
            s -> Field.binary(s, 64, 1, 0, false, false),
            s -> Field.binary(s, 64, 4, 0, true, false),
            s -> Field.binary(s, 64, 8, 0, false, false),
            s -> Field.binary(s, 64, 9, 2, true, false),
            s -> Field.binary(s, 64, 10, 0, true, false),
            s -> Field.binary(s, 64, 18, 0, true, false),
            s -> Field.binary(s, 64, 18, 0, false, false),
            s -> Field.binary(s, 64, 4, 0, true, true),
            s -> Field.binary(s, 64, 9, 0, false, true),
            s -> Field.numericEdited(s, 64, 9, "ZZZZZZZZ9", false),
            s -> Field.numericEdited(s, 64, 14, "+9999999999.99", false),
            s -> Field.numericEdited(s, 64, 10, "+999999999", false),
            s -> Field.numericEdited(s, 64, 7, "9999.99", false),
            s -> Field.numericEdited(s, 64, 6, "ZZ,ZZ9", false),
            s -> Field.numericEdited(s, 64, 6, "ZZ9.99", true),
            s -> Field.numericEdited(s, 64, 8, "$$,$$9.99", false),
            s -> Field.numericEdited(s, 64, 6, "---9CR", false),
            s -> Field.numericEdited(s, 64, 4, "ZZZZ", false));

    static final List<Function<Storage, Field>> SENDERS = List.of(
            s -> Field.alphanumeric(s, 0, 1, false),
            s -> Field.alphanumeric(s, 0, 4, false),
            s -> Field.alphanumeric(s, 0, 9, true),
            s -> Field.group(s, 0, 8),
            s -> Field.group(s, 0, 18),
            s -> Field.alphabetic(s, 0, 6, false),
            s -> Field.alphanumeric(s, 0, 40, false),
            s -> Field.zoned(s, 0, 9, 2, true, false, false).ref(2, Integer.valueOf(5)),
            s -> Field.alphanumeric(s, 66, 6, false));  // overlaps the receiver

    static byte[] bytes(Random random, int kind, int length) {
        String digits = "0123456789";
        String dirty = digits + digits + " .,+-$*/ABZx";
        byte[] out = new byte[length];
        for (int i = 0; i < length; i++) {
            String from = kind < 3 ? digits : dirty;
            out[i] = String.valueOf(from.charAt(random.nextInt(from.length()))).getBytes(CS)[0];
        }
        if (kind == 0) Arrays.fill(out, "0".getBytes(CS)[0]);
        if (kind == 1) Arrays.fill(out, "9".getBytes(CS)[0]);
        if (kind == 4) Arrays.fill(out, " ".getBytes(CS)[0]);
        if (kind == 5) Arrays.fill(out, (byte) 0x00);
        if (kind == 6) Arrays.fill(out, (byte) 0xFF);
        if (kind == 7) Arrays.fill(out, 0, length / 2, " ".getBytes(CS)[0]);
        if (kind > 40) random.nextBytes(out);
        return out;
    }

    static String run(byte[] start, Function<Storage, Field> from, Function<Storage, Field> to, int how) {
        Storage s = new Storage(128);
        System.arraycopy(start, 0, s.bytes, 0, start.length);
        try {
            Field source = from.apply(s);
            Field target = to.apply(s);
            String text = new String(source.raw(), CS);
            if (how == 0) Cobol.move(source, target, CS);
            else if (how == 1) moveNumeral(source, target);
            else if (how == 2) Cobol.move(text, target, CS);
            else moveNumeral(text, target);
        } catch (RuntimeException e) {
            return e.getClass().getName() + " " + e.getMessage();
        }
        return Arrays.toString(s.bytes);
    }

    public static void main(String[] args) {
        for (int mode = 0; mode < 6; mode++) {
            String name = mode % 2 == 0 ? "ISO-8859-1" : "IBM037";
            CS = Charset.forName(name);
            Cobol.swapTruncBinary(mode / 2 == 1);  // TRUNC(STD), TRUNC(BIN), TRUNC(OPT)
            Cobol.swapTruncOpt(mode / 2 == 2);
            Random random = new Random(11689);
            for (int r = 0; r < RECEIVERS.size(); r++) {
                for (int f = 0; f < SENDERS.size(); f++) {
                    for (int n = 0; n < 120; n++) {
                        byte[] start = bytes(random, n % 50, 80);
                        for (int how = 0; how < 4; how += 2) {
                            String runtime = run(start, SENDERS.get(f), RECEIVERS.get(r), how);
                            String helper = run(start, SENDERS.get(f), RECEIVERS.get(r), how + 1);
                            if (!runtime.equals(helper)) {
                                System.out.println(name + " receiver " + r + " sender " + f + " n " + n + " how " + how);
                                return;
                            }
                            compared++;
                        }
                    }
                }
            }
        }
        System.out.println("same " + (compared > 90000));
    }
}
"""


def test_move_numeral_writes_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    helpers = I._MOVE_NUMERAL_HELPER + I._MOVE_NUMERAL_TEXT_HELPER
    source = tmp_path / "Texts.java"
    source.write_text(MOVES.replace("__HELPERS__", helpers), encoding="utf-8")
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(source)]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Texts"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same true", res.stdout + res.stderr
