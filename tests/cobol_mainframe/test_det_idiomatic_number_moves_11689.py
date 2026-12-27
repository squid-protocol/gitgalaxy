"""#11689: under --idiomatic a DTO's numeric load is moveNumber, and an integer constant into a binary item is
Cobol.putBinary. A DISPLAY or binary integer into a binary item is moveDigits / moveBinary, and a whole number into a
DISPLAY integer is moveWhole / moveSigned, and into an edited item moveEdited (moveAmount with decimals): each keeps Cobol.move for a value the
receiver does not hold as it is."""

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
    private final Field f_Z = Field.zoned(s, 0, 4, 0, false, false, false);
    private final Field f_P = Field.packed(s, 4, 4, 0, true);
    private final Field f_H = Field.binary(s, 8, 4, 0, true, false);
    private final Field f_U = Field.binary(s, 10, 4, 0, false, false);
    private final Field f_D = Field.binary(s, 12, 18, 0, true, false);
    private final Field f_V = Field.binary(s, 20, 4, 2, true, false);
    private final Field f_S = Field.zoned(s, 24, 4, 0, true, false, false);
    private final Field f_W = Field.zoned(s, 28, 9, 0, false, false, false);
    private final Field f_Q = Field.binary(s, 40, 10, 0, false, false);
    private static final BigDecimal D0 = new BigDecimal("0");
    private static final BigDecimal DM1 = new BigDecimal("-1");
    private static final BigDecimal D12 = new BigDecimal("12.5");
    private static final BigDecimal DBIG = new BigDecimal("123456");
    private static final BigDecimal DLONG = new BigDecimal("123456789012");
    private Field pack_g() {
        return f_H;
    }
    private long f_long;  // LIFTED PIC S9(9) BINARY
    private int f_int = 0;
    private final Field f_L = Field.zoned(s, 50, 4, 0, true, true, true);
    private final Field f_T = Field.zoned(s, 56, 4, 0, true, false, true);
    private final Field f_F = Field.zoned(s, 62, 4, 2, false, false, false);
    private final Field f_X = Field.zoned(s, 66, 19, 0, false, false, false);
    private final Field f_R = Field.packed(s, 86, 4, 2, true);
    private final Field f_EP = Field.numericEdited(s, 90, 6, "+99999", false);
    private final Field f_EM = Field.numericEdited(s, 96, 5, "----9", false);
    private final Field f_EZ = Field.numericEdited(s, 101, 2, "Z9", false);
    private final Field f_EB = Field.numericEdited(s, 103, 6, "+99999", true);
    private final Field f_EC = Field.numericEdited(s, 109, 6, "Z,ZZ9", false);
    private final Field f_A = Field.numericEdited(s, 120, 14, "+9999999999.99", false);
    private final Field f_AC = Field.numericEdited(s, 140, 15, "+ZZZ,ZZZ,ZZZ.99", false);
    private final Field f_AT = Field.numericEdited(s, 160, 7, "ZZ9.99-", false);
    private final Field f_AU = Field.numericEdited(s, 170, 8, "Z,ZZ9.99", false);
    private final Field f_AZ = Field.numericEdited(s, 180, 6, "+ZZ.ZZ", false);
    private final Field f_AF = Field.numericEdited(s, 190, 7, "---9.99", false);
    private final Field f_AB = Field.numericEdited(s, 200, 7, "ZZZ9.99", true);
    private final Field f_AG = Field.numericEdited(s, 210, 8, "99,99.99", false);
    private BigDecimal f_dec = BigDecimal.ZERO;  // LIFTED PIC S9(9)V99
"""
IN_H = "Field.binary(s, base + 33, 4, 0, true, false)"


def _java(line: str) -> str:
    return "class C {\n" + DECLS + f"        {line}\n}}\n"


def _load(getter: str) -> str:
    return f"{getter} == null ? BigDecimal.ZERO : new BigDecimal({getter}.toString())"


def _entry(getter: str, index: str) -> str:
    return (
        f"{getter} == null || {getter}.size() <= {index} ? BigDecimal.ZERO : "
        f"new BigDecimal({getter}.get({index}).toString())"
    )


@pytest.mark.parametrize(
    "receiver",
    [
        "f_Z",
        "f_P",
        "f_H",
        "f_Z.at(Cobol.toInt(f_Z))",
        "pack_g()",
        "Field.zoned(s, base + 33, 1, 0, false, false, false)",
        "Field.packed(s, base + 9, 7, 2, true)",
        "Field.alphanumeric(s, base + 169 + i * 8, 8, false)",
    ],
)
def test_a_dto_load_is_the_helper(receiver: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({_load('d.getX()')}, {receiver}, CS);"))
    assert count == 1
    assert f"        moveNumber(d.getX(), {receiver});\n" in out
    assert I._MOVE_NUMBER_HELPER in out
    assert I._MOVE_ENTRY_HELPER not in out


def test_a_table_load_is_the_helper_with_the_occurrence() -> None:
    line = f"for (int i = 0; i < 7; i++) {{ Cobol.move({_entry('d.getX()', 'i')}, {IN_H}, CS); }}"
    out, count = I.plain_number_move(_java(line))
    assert count == 1
    assert f"for (int i = 0; i < 7; i++) {{ moveNumber(d.getX(), i, {IN_H}); }}" in out
    assert I._MOVE_NUMBER_HELPER in out and I._MOVE_ENTRY_HELPER in out
    assert out.endswith("}\n")


@pytest.mark.parametrize(
    "sender, receiver, plain",
    [
        ("DM1", "f_H", "Cobol.putBinary(f_H, -1);"),
        ("DM1", "f_D.at(2)", "Cobol.putBinary(f_D.at(2), -1);"),
        ("D0", "f_U", "Cobol.putBinary(f_U, 0);"),
        ("BigDecimal.valueOf(9999)", "f_U", "Cobol.putBinary(f_U, 9999);"),
        ("DLONG", "f_D", "Cobol.putBinary(f_D, 123456789012L);"),
        ("DM1", IN_H, f"Cobol.putBinary({IN_H}, -1);"),
    ],
)
def test_an_integer_constant_into_binary(sender: str, receiver: str, plain: str) -> None:
    out, count = I.plain_number_move(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        {plain}\n" in out


@pytest.mark.parametrize(
    "call",
    [
        f"Cobol.move({_load('d.getX()').replace('d.getX().toString', 'd.getY().toString')}, f_Z, CS);",
        f"Cobol.move({_entry('d.getX()', 'i').replace('.get(i)', '.get(j)')}, f_Z, CS);",
        "Cobol.move(v == null ? BigDecimal.ONE : new BigDecimal(v.toString()), f_Z, CS);",
        "Cobol.move(DBIG, f_H, CS);",  # past the PICTURE: TRUNC decides
        "Cobol.move(DM1, f_U, CS);",  # the sign is dropped
        "Cobol.move(D0, f_Z, CS);",
        "Cobol.move(D0, pack_g(), CS);",
        "Cobol.move(f_S, f_H, CS);",  # a signed zoned sender
        "Cobol.move(f_Z.ref(1, 2, CS), f_H, CS);",
        "Cobol.move(pack_g(), f_H, CS);",
        "Cobol.move(BigDecimal.valueOf(f_long), f_S, CS);",  # an overpunched sign
        "Cobol.move(BigDecimal.valueOf(f_long), f_F, CS);",  # decimal places
        "Cobol.move(BigDecimal.valueOf(f_long), f_X, CS);",  # past a long
        "Cobol.move(BigDecimal.valueOf(other), f_Z, CS);",  # not a lifted item
        "Cobol.move(BigDecimal.valueOf(FILE.slot()), f_Z, CS);",  # another method
        "Cobol.move(f_S, f_L, CS);",  # into a separate sign
        "Cobol.move(f_S, f_F, CS);",  # other decimal places
        "Cobol.move(f_L, f_S, CS);",  # from a separate sign
        "Cobol.move(f_H, f_T, CS);",  # a trailing sign
        "Cobol.move(f_P, f_L, CS);",  # a packed negative zero keeps its sign
        "Cobol.move(f_V, f_Z, CS);",
        "Cobol.move(f_R, f_Z, CS);",
        "Cobol.move(Field.packed(s, 0, 4, 2, true), f_Z, CS);",
        "Cobol.move(other, f_H, CS);",
        "Cobol.move(BigDecimal.valueOf(f_long), f_EB, CS);",  # BLANK WHEN ZERO
        "Cobol.move(BigDecimal.valueOf(f_long), f_EC, CS);",  # an insertion comma
        "Cobol.move(BigDecimal.valueOf(other), f_EP, CS);",
        f"// Cobol.move({_load('d.getX()')}, f_Z, CS);",
        "Cobol.move(f_R, f_AF, CS);",  # a floating sign
        "Cobol.move(f_R, f_AB, CS);",  # BLANK WHEN ZERO
        "Cobol.move(f_R, f_AG, CS);",  # commas not every three places
        "Cobol.move(f_L, f_A, CS);",  # a separate leading sign
        "Cobol.move(f_T, f_A, CS);",  # a separate trailing sign
        "Cobol.move(other, f_A, CS);",
        "Cobol.move(BigDecimal.valueOf(other), f_A, CS);",
        "Cobol.move(pack_g().toString(), f_A, CS);",
    ],
)
def test_other_moves_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_number_move(java) == (java, 0)


IN_Z = "Field.zoned(s, base + 2, 4, 0, false, false, false)"


@pytest.mark.parametrize(
    "sender, receiver, plain",
    [
        ("f_Z", "f_H", "moveDigits(f_Z, f_H);"),
        ("f_W", "f_D.at(2)", "moveDigits(f_W, f_D.at(2));"),
        ("f_Z.at(i)", "f_U", "moveDigits(f_Z.at(i), f_U);"),
        ("f_W", "f_H", "moveDigits(f_W, f_H, 9999);"),
        (IN_Z, IN_H, f"moveDigits({IN_Z}, {IN_H});"),
        ("f_H", "f_H.at(2)", "moveBinary(f_H, f_H.at(2), -9999, 9999);"),
        ("f_D", "f_U", "moveBinary(f_D, f_U, 0, 9999);"),
        ("f_U", IN_H, f"moveBinary(f_U, {IN_H}, -9999, 9999);"),
        ("f_H", "f_D", "moveBinary(f_H, f_D, -999999999999999999L, 999999999999999999L);"),
    ],
)
def test_an_integer_item_into_binary(sender: str, receiver: str, plain: str) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    helpers = [I._MOVE_DIGITS_HELPER, I._MOVE_NARROW_HELPER, I._MOVE_BINARY_HELPER]
    assert sorted(out.count(h) for h in helpers) == [0, 0, 1]


IN_P = "Field.packed(s, base + 9, 7, 0, true)"


@pytest.mark.parametrize(
    "sender, receiver, plain, helper",
    [
        ("BigDecimal.valueOf(f_long)", "f_Z", "moveWhole(f_long, f_Z, 9999);", I._MOVE_WHOLE_VALUE_HELPER),
        ("BigDecimal.valueOf(f_int)", IN_Z, f"moveWhole(f_int, {IN_Z}, 9999);", I._MOVE_WHOLE_VALUE_HELPER),
        ("BigDecimal.valueOf(f_long)", "f_L", "moveSigned(f_long, f_L, 9999);", I._MOVE_SIGNED_VALUE_HELPER),
        ("f_H", "f_W.at(2)", "moveWhole(f_H, f_W.at(2), 999999999);", I._MOVE_WHOLE_ITEM_HELPER),
        ("f_P", "f_Z", "moveWhole(f_P, f_Z, 9999);", I._MOVE_WHOLE_ITEM_HELPER),
        (IN_P, IN_Z, f"moveWhole({IN_P}, {IN_Z}, 9999);", I._MOVE_WHOLE_ITEM_HELPER),
        (IN_H, "f_L", f"moveSigned({IN_H}, f_L, 9999);", I._MOVE_SIGNED_HELPER),
        ("BigDecimal.valueOf(f_long)", "f_H", "moveBinary(f_long, f_H, -9999, 9999);", I._MOVE_BINARY_VALUE_HELPER),
        ("BigDecimal.valueOf(f_int)", "f_U", "moveBinary(f_int, f_U, 0, 9999);", I._MOVE_BINARY_VALUE_HELPER),
        (
            "java.math.BigDecimal.valueOf(FILE.lastLength())",
            "f_Z",
            "moveWhole(FILE.lastLength(), f_Z, 9999);",
            I._MOVE_WHOLE_VALUE_HELPER,
        ),
        (
            "BigDecimal.valueOf(FILE.lastSlot())",
            "f_H",
            "moveBinary(FILE.lastSlot(), f_H, -9999, 9999);",
            I._MOVE_BINARY_VALUE_HELPER,
        ),
        ("f_S", "f_Z", "moveSignedDigits(f_S, f_Z);", I._MOVE_SIGNED_DIGITS_HELPER),
        ("f_S.at(2)", "f_W", "moveSignedDigits(f_S.at(2), f_W);", I._MOVE_SIGNED_DIGITS_HELPER),
        (
            "f_S",
            "Field.zoned(s, base + 33, 2, 0, true, false, false)",
            "moveSignedDigits(f_S, Field.zoned(s, base + 33, 2, 0, true, false, false));",
            I._MOVE_SIGNED_DIGITS_HELPER,
        ),
    ],
)
def test_a_whole_number_is_written_by_a_helper(sender: str, receiver: str, plain: str, helper: str) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    assert out.count(helper) == 1
    assert I.plain_number_move(out) == (out, 0)


@pytest.mark.parametrize(
    "sender, receiver, plain, helper",
    [
        (
            "BigDecimal.valueOf(f_long)",
            "f_EP",
            'moveEdited(f_long, f_EP, "%+06d", -99999, 99999);',
            I._MOVE_EDITED_VALUE_HELPER,
        ),
        (
            "BigDecimal.valueOf(f_int)",
            "f_EM.at(2)",
            'moveEdited(f_int, f_EM.at(2), "%5d", -9999, 9999);',
            I._MOVE_EDITED_VALUE_HELPER,
        ),
        ("BigDecimal.valueOf(f_long)", "f_EZ", 'moveEdited(f_long, f_EZ, "%2d", 0, 99);', I._MOVE_EDITED_VALUE_HELPER),
        ("f_H", "f_EP", 'moveEdited(f_H, f_EP, "%+06d", -99999, 99999);', I._MOVE_EDITED_ITEM_HELPER),
        (IN_H, "f_EM", f'moveEdited({IN_H}, f_EM, "%5d", -9999, 9999);', I._MOVE_EDITED_ITEM_HELPER),
    ],
)
def test_a_whole_number_into_an_edited_item(sender: str, receiver: str, plain: str, helper: str) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    assert out.count(helper) == 1
    assert I.plain_number_move(out) == (out, 0)


@pytest.mark.parametrize(
    "sender,receiver,plain,helper",
    [
        ("f_dec", "f_A", 'moveAmount(f_dec, f_A, "+0000000000.00");', I._MOVE_AMOUNT_HELPER),
        (
            "BigDecimal.valueOf(f_long)",
            "f_AC",
            'moveAmount(BigDecimal.valueOf(f_long), f_AC, "+###,###,###.00");',
            I._MOVE_AMOUNT_HELPER,
        ),
        ("f_R", "f_AT", 'moveAmount(f_R, f_AT, "##0.00-");', I._MOVE_AMOUNT_ITEM_HELPER),
        ("f_R", "f_AZ", 'moveAmount(f_R, f_AZ, "+##.ZZ");', I._MOVE_AMOUNT_ITEM_HELPER),
        ("f_V", "f_AU.at(2)", 'moveAmount(f_V, f_AU.at(2), "#,##0.00");', I._MOVE_AMOUNT_ITEM_HELPER),
        ("f_H", "f_A", 'moveAmount(f_H, f_A, "+0000000000.00");', I._MOVE_AMOUNT_ITEM_HELPER),
        ("f_S", "f_A", 'moveZonedAmount(f_S, f_A, "+0000000000.00");', I._MOVE_ZONED_AMOUNT_HELPER),
        ("f_F", "f_AT", 'moveUnsignedAmount(f_F, f_AT, "##0.00-");', I._MOVE_UNSIGNED_AMOUNT_HELPER),
    ],
)
def test_a_number_into_an_edited_item_with_decimals(sender: str, receiver: str, plain: str, helper: str) -> None:
    line = f"Cobol.move({sender}, {receiver}, CS);"
    out, count = I.plain_number_move(_java(f"{line}\n        {line}"))
    assert count == 2
    assert f"        {plain}\n        {plain}\n" in out
    assert out.count(helper) == 1
    assert out.count(I._PUT_AMOUNT_HELPER) == 1
    assert I.plain_number_move(out) == (out, 0)


def test_a_table_property_of_strings_is_a_string_sender() -> None:
    java = (
        "class C {\n"
        + DECLS
        + (
            '        Cobol.move(d.getX() == null || d.getX().size() <= i ? "" : d.getX().get(i), '
            "Field.alphanumeric(s, base + i * 8, 8, false), CS);\n}\n"
        )
    )
    out, count = I.plain_text_move(java)
    assert count == 1
    assert "Cobol.fixedBytes(d.getX() == null" in out
    assert not I._null_safe_string('d.getX() == null || d.getX().size() <= i ? "" : d.getX().get(j)')


HARNESS = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Diff {
    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            Charset cs = Charset.forName(name);
            for (int digits = 1; digits <= 18; digits++) {
                long max = 1;
                for (int i = 0; i < digits; i++) max *= 10;
                max -= 1;
                for (boolean signed : new boolean[] {true, false}) {
                    for (boolean nat : new boolean[] {true, false}) {
                        for (long v : new long[] {0, 1, -1, 7, max, -max, max / 3, -(max / 3)}) {
                            if (v < 0 && !signed) continue;
                            Storage a = new Storage(12);
                            Storage b = new Storage(12);
                            Arrays.fill(a.bytes, (byte) 0x5A);
                            Arrays.fill(b.bytes, (byte) 0x5A);
                            Cobol.move(BigDecimal.valueOf(v), Field.binary(a, 2, digits, 0, signed, nat), cs);
                            Cobol.putBinary(Field.binary(b, 2, digits, 0, signed, nat), v);
                            if (!Arrays.equals(a.bytes, b.bytes)) {
                                throw new AssertionError(name + " " + digits + " " + signed + " " + nat + " " + v);
                            }
                        }
                    }
                }
            }
        }
        System.out.println("same");
    }
}
"""


def test_the_runtime_writes_the_same_binary_bytes(tmp_path) -> None:
    assert _run_java(tmp_path, "Diff", HARNESS) == "same"


PROOF = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Moves {
    static Charset CS;
    static int compared;
__HELPERS__
    interface Move {
        void run(Field from, Field to);
    }

    static String outcome(Storage s, Field from, Field to, Move move) {
        String thrown = "";
        try {
            move.run(from, to);
        } catch (RuntimeException e) {
            thrown = e.getClass().getName() + " " + e.getMessage();
        }
        return thrown + Arrays.toString(s.bytes);
    }

    interface Make {
        Field of(Storage s, int at);
    }

    static void same(byte[] sender, Make from, Make to, Move helper, String what) {
        String[] got = new String[2];
        for (int k = 0; k < 2; k++) {
            Storage s = new Storage(48);
            Arrays.fill(s.bytes, (byte) 0x5A);
            System.arraycopy(sender, 0, s.bytes, 0, sender.length);
            Field a = from.of(s, 0);
            Field b = to.of(s, 24);
            got[k] = outcome(s, a, b, k == 0 ? (x, y) -> Cobol.move(x, y, CS) : helper);
        }
        compared++;
        if (!got[0].equals(got[1])) throw new AssertionError(what + " " + got[0] + " != " + got[1]);
    }

    static void digits(String mode) {
        for (int n = 1; n <= 18; n++) {
            for (int m = 1; m <= 18; m++) {
                int sent = n, held = m;
                long most = 1;
                for (int i = 0; i < m; i++) most *= 10;
                long top = most - 1;
                String[] senders = {String.format("%0" + n + "d", Math.min(top, Long.parseLong("9".repeat(n)))),
                        String.format("%0" + n + "d", n > m ? most : 0),
                        "9".repeat(n), "0".repeat(n), "123456789012345678".substring(0, n),
                        " ".repeat(n), "A".repeat(n), "1".repeat(n - 1) + " ", "1".repeat(n - 1) + "J",
                        "\\u0000".repeat(n), "\\u00ff".repeat(n)};
                for (String text : senders) {
                    byte[] bytes = text.getBytes(CS);
                    if (text.startsWith("\\u0000") || text.startsWith("\\u00ff")) {
                        Arrays.fill(bytes, (byte) (text.charAt(0) == 0 ? 0 : 0xFF));
                    }
                    Move plain = (a, b) -> moveDigits(a, b, top);
                    if (n <= m) plain = (a, b) -> moveDigits(a, b);
                    for (int shape = 0; shape < 4; shape++) {
                        boolean signed = shape % 2 == 0, nat = shape / 2 == 0;
                        same(bytes, (s, at) -> Field.zoned(s, at, sent, 0, false, false, false),
                                (s, at) -> Field.binary(s, at, held, 0, signed, nat),
                                plain,
                                mode + " digits " + n + " " + m + " " + signed + " " + nat + " " + text);
                    }
                }
            }
        }
    }

    static void binary(String mode) {
        int[] widths = {1, 2, 4, 5, 8, 9, 10, 18};
        for (int n : widths) {
            for (int m : widths) {
                for (int shape = 0; shape < 16; shape++) {
                    boolean fromSigned = (shape & 1) != 0, fromNat = (shape & 2) != 0;
                    boolean toSigned = (shape & 4) != 0, toNat = (shape & 8) != 0;
                    if (!fromSigned && n > 9) continue;
                    long max = 1;
                    for (int i = 0; i < m; i++) max *= 10;
                    max -= 1;
                    long top = max;
                    for (long v : new long[] {0, 1, -1, 9, 10, max, max + 1, -max, -max - 1, 32767, -32768, 65535,
                            2147483647L, -2147483648L, Long.MAX_VALUE, Long.MIN_VALUE, 0x5A5A5A5A5A5A5A5AL}) {
                        Storage s = new Storage(8);
                        Cobol.putBinary(Field.binary(s, 0, n, 0, fromSigned, fromNat), v);
                        Field from = Field.binary(s, 0, n, 0, fromSigned, fromNat);
                        int w = n;
                        same(Arrays.copyOf(s.bytes, from.length()),
                                (st, at) -> Field.binary(st, at, w, 0, fromSigned, fromNat),
                                (st, at) -> Field.binary(st, at, m, 0, toSigned, toNat),
                                (a, b) -> moveBinary(a, b, toSigned ? -top : 0, top),
                                mode + " binary " + n + " " + m + " " + shape + " " + v);
                    }
                }
            }
        }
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
                        digits(mode);
                        binary(mode);
                    }
                }
            }
        }
        System.out.println("same " + (compared > 100000));
    }
}
"""


def _run_java(tmp_path, name: str, source: str) -> str:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    (tmp_path / f"{name}.java").write_text(source, encoding="utf-8")
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(tmp_path / f"{name}.java")]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), name],
        capture_output=True,
        encoding="utf-8",
    )
    return res.stdout.strip() or res.stderr


def test_the_move_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    helpers = I._MOVE_DIGITS_HELPER + I._MOVE_NARROW_HELPER + I._MOVE_BINARY_HELPER
    assert _run_java(tmp_path, "Moves", PROOF.replace("__HELPERS__", helpers)) == "same true"


WHOLE = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Whole {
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

    static void from(Make from, Make unsigned, Make leading, long top, String what) {
        Storage probe = new Storage(24);
        int width = from.of(probe, 0).length();
        long[] values = {0, 1, -1, 9, 10, top, top + 1, -top, -top - 1, 32767, -32768, 2147483647L, Long.MIN_VALUE};
        for (long v : values) {
            Storage s = new Storage(24);
            Cobol.move(BigDecimal.valueOf(v), from.of(s, 0), CS);
            byte[] bytes = Arrays.copyOf(s.bytes, width);
            same(bytes, from, unsigned, (a, b) -> moveWhole(a, b, top), what + " " + v);
            if (leading != null) same(bytes, from, leading, (a, b) -> moveSigned(a, b, top), what + " signed " + v);
        }
        for (int fill : new int[] {0x00, 0x0A, 0x5A, 0xA0, 0xFF, 0x99}) {
            byte[] bytes = new byte[width];
            Arrays.fill(bytes, (byte) fill);
            same(bytes, from, unsigned, (a, b) -> moveWhole(a, b, top), what + " fill " + fill);
            if (leading != null) same(bytes, from, leading, (a, b) -> moveSigned(a, b, top), what + " sfill " + fill);
        }
    }

    static void values(Make to, Make leading, Make binary, long min, long max, String what) {
        long[] values = {0, 1, -1, max, max + 1, -max, -max - 1, Long.MAX_VALUE, Long.MIN_VALUE};
        for (long v : values) {
            String runtime = outcome(new byte[0], to, to, (a, b) -> Cobol.move(BigDecimal.valueOf(v), b, CS));
            String plain = outcome(new byte[0], to, to, (a, b) -> moveWhole(v, b, max));
            if (!runtime.equals(plain)) throw new AssertionError(what + " value " + v);
            runtime = outcome(new byte[0], binary, binary, (a, b) -> Cobol.move(BigDecimal.valueOf(v), b, CS));
            plain = outcome(new byte[0], binary, binary, (a, b) -> moveBinary(v, b, min, max));
            if (!runtime.equals(plain)) throw new AssertionError(what + " binary " + v);
            runtime = outcome(new byte[0], leading, leading, (a, b) -> Cobol.move(BigDecimal.valueOf(v), b, CS));
            plain = outcome(new byte[0], leading, leading, (a, b) -> moveSigned(v, b, max));
            if (!runtime.equals(plain)) throw new AssertionError(what + " signed value " + v);
        }
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (boolean std : new boolean[] {false, true}) {
                for (boolean pfd : new boolean[] {false, true}) {
                    Cobol.swapTruncBinary(std);
                    Cobol.swapNumprocPfd(pfd);
                    each(name + " " + std + " " + pfd);
                }
            }
        }
        System.out.println("same " + (compared > 100000));
    }

    static void each(String mode) {
        for (int m = 1; m <= 18; m++) {
            int held = m;
            long most = 1;
            for (int i = 0; i < m; i++) most *= 10;
            long top = most - 1;
            Make unsigned = (s, at) -> Field.zoned(s, at, held, 0, false, false, false);
            Make leading = (s, at) -> Field.zoned(s, at, held, 0, true, true, true);
            for (boolean signed : new boolean[] {false, true}) {
                Make binary = (s, at) -> Field.binary(s, at, held, 0, signed, false);
                values(unsigned, leading, binary, signed ? -top : 0, top, mode + " values " + m + " " + signed);
            }
            for (int n : new int[] {1, 4, 5, 9, 10, 15, 18}) {
                for (boolean signed : new boolean[] {false, true}) {
                    String what = mode + " " + n + " " + m + " " + signed;
                    Make packed = (s, at) -> Field.packed(s, at, n, 0, signed);
                    from(packed, unsigned, null, top, "packed " + what);
                    if (!signed && n > 9) continue;
                    for (boolean nat : new boolean[] {false, true}) {
                        Make binary = (s, at) -> Field.binary(s, at, n, 0, signed, nat);
                        from(binary, unsigned, leading, top, "binary " + what + " " + nat);
                    }
                }
            }
        }
    }
}
"""


def test_the_whole_number_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    helpers = I._MOVE_WHOLE_VALUE_HELPER + I._MOVE_WHOLE_ITEM_HELPER
    helpers += I._MOVE_SIGNED_HELPER + I._MOVE_SIGNED_VALUE_HELPER + I._MOVE_BINARY_VALUE_HELPER
    assert _run_java(tmp_path, "Whole", WHOLE.replace("__HELPERS__", helpers)) == "same true"


# ZEROS / a constant zero into a numeric-edited item: the PICTURE and what GnuCOBOL (-std=ibm) writes for zero.
EDITED = [
    ("+99999", "+00000"),
    ("+9999999999.99", "+0000000000.00"),
    ("ZZZZZZZZ9", "        0"),
    ("Z9", " 0"),
    ("----9", "    0"),
    ("++++9.99", "   +0.00"),
    ("+99999999", "+00000000"),
    ("+999999", "+000000"),
    ("+999999999", "+000000000"),
    ("+ZZZ,ZZZ,ZZZ.99", "+           .00"),
    ("+99999999.99", "+00000000.00"),
    ("+9999999.99", "+0000000.00"),
    ("9999.99", "0000.00"),
    ("ZZZZZZZZZ.99-", "         .00 "),
    ("Z,ZZZ,ZZ9.99", "        0.00"),
    ("-ZZZZZZZ9.99", "        0.00"),
    ("ZZZZZZZZZ9", "         0"),
    ("ZZZ,ZZ9.99", "      0.00"),
    ("999999999.99-", "000000000.00 "),
    ("-ZZZZZZZZZ9.99", "          0.00"),
    ("-ZZZZ9.99", "     0.00"),
    ("9(3).99+", "000.00+"),
    ("9,999", "0,000"),
    ("ZZ99-", "  00 "),
    # No 9: IBM blanks the whole item (#12001).
    ("+ZZZ,ZZZ,ZZZ.ZZ", " " * 15),
    ("-ZZZ,ZZZ,ZZZ.ZZ", " " * 15),
    ("ZZZ", "   "),
    ("ZZ.ZZ", "     "),
    ("----", "    "),
]
# A PICTURE symbol the rewrite does not read.
UNREAD = ["+", "$ZZ9", "$$$9", "**9", "99B99", "990",
          "99/99", "9(3)CR", "9(3)DB", "9V99", "--,--9", "-ZZ9-", "-9(3).99+", "+,999", "9.9.9"]  # fmt: skip


def _edited(pic: str, width: int, blank: str = "false") -> str:
    return f'Field.numericEdited(s, 0, {width}, "{pic}", {blank})'


def _edited_java(decl: str, line: str) -> str:
    helper = "    private Field pack_e() {\n        return f_E;\n    }\n"
    return f"class C {{\n    private final Field f_E = {decl};\n{helper}        {line}\n}}\n"


@pytest.mark.parametrize("pic,image", EDITED)
def test_zeros_into_an_edited_item_is_put_raw(pic: str, image: str) -> None:
    java = _edited_java(_edited(pic, len(image)), "Cobol.moveFigurative(Figurative.ZEROS, f_E, CS);")
    out, count = I.plain_figurative_fill(java)
    assert count == 1
    assert f'        f_E.putRaw("{image}".getBytes(CS));\n' in out


@pytest.mark.parametrize(
    "receiver", ["f_E", "f_E.at(Cobol.toInt(f_Z))", "pack_e()", 'Field.numericEdited(s, base + 3, 4, "ZZZ9", false)']
)
@pytest.mark.parametrize(
    "call,rewrite",
    [
        ("Cobol.moveFigurative(Figurative.ZEROS, {}, CS);", I.plain_figurative_fill),
        ("Cobol.move(BigDecimal.valueOf(0), {}, CS);", I.plain_number_move),
    ],
)
def test_each_edited_receiver_and_a_constant_zero(receiver: str, call: str, rewrite) -> None:
    out, count = rewrite(_edited_java(_edited("ZZZ9", 4), call.format(receiver)))
    assert count == 1
    assert f'        {receiver}.putRaw("   0".getBytes(CS));\n' in out


def test_the_other_figuratives_fill_an_edited_item() -> None:
    out, count = I.plain_figurative_fill(
        _edited_java(_edited("ZZ.ZZ", 5), "Cobol.moveFigurative(Figurative.SPACES, f_E, CS);")
    )
    assert count == 1
    assert 'f_E.putRaw(" ".repeat(5).getBytes(CS));' in out


def test_blank_when_zero_is_spaces() -> None:
    java = _edited_java(_edited("9999", 4, "true"), "Cobol.moveFigurative(Figurative.ZEROS, f_E, CS);")
    assert 'f_E.putRaw("    ".getBytes(CS));' in I.plain_figurative_fill(java)[0]


@pytest.mark.parametrize(
    "decl",
    [_edited(pic, len(pic)) for pic in UNREAD]
    + [_edited("ZZZ9", 5), _edited("ZZZ9", 4) + ".decimalComma()", 'Field.alphanumericEdited(s, 0, 4, "XXBX")'],
)
def test_an_unread_edited_item_keeps_the_runtime(decl: str) -> None:
    for call, rewrite in (
        ("Cobol.moveFigurative(Figurative.ZEROS, f_E, CS);", I.plain_figurative_fill),
        ("Cobol.move(BigDecimal.valueOf(0), f_E, CS);", I.plain_number_move),
    ):
        java = _edited_java(decl, call)
        assert rewrite(java) == (java, 0)


def test_a_non_zero_constant_into_an_edited_item_keeps_the_runtime() -> None:
    java = _edited_java(_edited("ZZZ9", 4), "Cobol.move(BigDecimal.valueOf(1), f_E, CS);")
    assert I.plain_number_move(java) == (java, 0)


ZEROES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Zeroes {
    public static void main(String[] args) {
        String[][] cases = {__CASES__};
        int compared = 0;
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            Charset cs = Charset.forName(name);
            for (String[] c : cases) {
                int n = c[1].length();
                boolean blank = c[2].equals("true");
                for (int way = 0; way < 2; way++) {
                    Storage a = new Storage(n + 4);
                    Storage b = new Storage(n + 4);
                    Arrays.fill(a.bytes, (byte) 0x5A);
                    Arrays.fill(b.bytes, (byte) 0x5A);
                    Field x = Field.numericEdited(a, 2, n, c[0], blank);
                    if (way == 0) Cobol.moveFigurative(Figurative.ZEROS, x, cs);
                    else Cobol.move(BigDecimal.valueOf(0), x, cs);
                    Field.numericEdited(b, 2, n, c[0], blank).putRaw(c[1].getBytes(cs));
                    if (!Arrays.equals(a.bytes, b.bytes)) throw new AssertionError(name + " " + c[0] + " " + blank);
                    compared++;
                }
            }
        }
        System.out.println("same " + compared);
    }
}
"""


def _zero_cases() -> list[tuple[str, str, str]]:
    """Every accepted PICTURE of a generated family, with the image the rewrite writes for it."""
    whole = ["9", "99", "Z9", "ZZ99", "Z,ZZ9", "Z,ZZZ", "ZZZZ", "9,999", "", "----9", "++9", "--99", "ZZZ", "ZZ,ZZZ"]
    cases = [(pic, image, "false") for pic, image in EDITED]
    for body in (w + f for w in whole for f in ("", ".9", ".99", ".ZZ")):
        for before, after in (("", ""), ("+", ""), ("-", ""), ("", "+"), ("", "-")):
            pic = before + body + after
            for blank in (False, True):
                if (image := I._edited_zero(pic, blank)) is not None:
                    cases.append((pic, image, str(blank).lower()))
    return cases


def test_the_edited_zero_is_what_the_runtime_writes(tmp_path) -> None:
    cases = _zero_cases()
    assert len(cases) > 150
    rows = ", ".join(f'{{"{pic}", "{image}", "{blank}"}}' for pic, image, blank in cases)
    assert _run_java(tmp_path, "Zeroes", ZEROES.replace("__CASES__", rows)) == f"same {len(cases) * 4}"


# Every PICTURE family ``moveEdited`` takes, at each width it can have: the helper against the runtime.
EDITED_MOVES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

public class Edited {
    static Charset CS;
    static int compared;
__HELPERS__
    interface Move {
        void run(Field from, Field to);
    }

    static String outcome(byte[] sender, int digits, boolean signed, String pic, Move move) {
        Storage s = new Storage(48);
        Arrays.fill(s.bytes, (byte) 0x5A);
        System.arraycopy(sender, 0, s.bytes, 0, sender.length);
        String thrown = "";
        try {
            move.run(Field.binary(s, 0, digits, 0, signed, false),
                    Field.numericEdited(s, 24, pic.length(), pic, false));
        } catch (RuntimeException e) {
            thrown = e.getClass().getName() + " " + e.getMessage();
        }
        return thrown + Arrays.toString(s.bytes);
    }

    static void same(byte[] sender, int digits, boolean signed, String pic, Move helper, String what) {
        String runtime = outcome(sender, digits, signed, pic, (a, b) -> Cobol.move(a, b, CS));
        String plain = outcome(sender, digits, signed, pic, helper);
        compared++;
        if (!runtime.equals(plain)) throw new AssertionError(what + " " + pic + " " + runtime + " != " + plain);
    }

    static void each(String mode, String pic, String format, long min, long max) {
        long[] values = {0, 1, -1, 9, -9, 10, -10, max / 3, -(max / 3), max, max + 1, -max, -max - 1,
                32767, -32768, 2147483647L, -2147483648L, Long.MAX_VALUE, Long.MIN_VALUE};
        for (long v : values) {
            String runtime = outcome(new byte[0], 1, true, pic, (a, b) -> Cobol.move(BigDecimal.valueOf(v), b, CS));
            String plain = outcome(new byte[0], 1, true, pic, (a, b) -> moveEdited(v, b, format, min, max));
            compared++;
            if (!runtime.equals(plain)) throw new AssertionError(mode + " " + pic + " " + v + " " + plain);
        }
        for (int n : new int[] {1, 4, 5, 9, 10, 18}) {
            for (boolean signed : new boolean[] {false, true}) {
                if (!signed && n > 9) continue;
                int width = Field.binary(new Storage(24), 0, n, 0, signed, false).length();
                for (long v : values) {
                    Storage s = new Storage(24);
                    Cobol.putBinary(Field.binary(s, 0, n, 0, signed, false), v);
                    same(Arrays.copyOf(s.bytes, width), n, signed, pic,
                            (a, b) -> moveEdited(a, b, format, min, max), mode + " " + n + " " + v);
                }
                for (int fill : new int[] {0x00, 0x5A, 0x80, 0xFF}) {
                    byte[] bytes = new byte[width];
                    Arrays.fill(bytes, (byte) fill);
                    same(bytes, n, signed, pic, (a, b) -> moveEdited(a, b, format, min, max), mode + " fill " + fill);
                }
            }
        }
    }

    public static void main(String[] args) {
        String[][] cases = {__CASES__};
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (boolean std : new boolean[] {false, true}) {
                Cobol.swapTruncBinary(std);
                for (String[] c : cases) {
                    each(name + " " + std, c[0], c[1], Long.parseLong(c[2]), Long.parseLong(c[3]));
                }
            }
        }
        System.out.println("same " + (compared > 50000));
    }
}
"""


def _edited_move_cases() -> list[tuple[str, str, int, int]]:
    cases = []
    for width in range(2, 19):
        for pic in ("+" + "9" * (width - 1), "-" * (width - 1) + "9", "+" * (width - 1) + "9", "Z" * (width - 1) + "9"):
            if (written := I._edited_format(pic, width, False)) is not None:
                cases.append((pic, *written))
    return cases


def test_the_edited_move_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    cases = _edited_move_cases()
    assert len(cases) == 17 * 4 - 1  # "-9" is a fixed sign, which is left to the runtime
    rows = ", ".join(f'{{"{pic}", "{form}", "{low}", "{high}"}}' for pic, form, low, high in cases)
    source = EDITED_MOVES.replace("__CASES__", rows)
    source = source.replace("__HELPERS__", I._MOVE_EDITED_VALUE_HELPER + I._MOVE_EDITED_ITEM_HELPER)
    assert _run_java(tmp_path, "Edited", source) == "same true"


# Every shape of PICTURE ``moveAmount`` takes against the runtime, from each kind of sender. The sender's bytes are
# compared too: a MOVE may rewrite a DISPLAY sender's sign.
AMOUNT_MOVES = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Random;

public class Amounts {
    static Charset CS;
    static int compared;
__HELPERS__
    interface Move {
        void run(Field from, Field to);
    }

    interface Sender {
        Field at(Storage s);
    }

    static String outcome(byte[] sender, Sender from, String pic, int width, Move move) {
        Storage s = new Storage(80);
        Arrays.fill(s.bytes, (byte) 0x5A);
        System.arraycopy(sender, 0, s.bytes, 0, sender.length);
        String thrown = "";
        try {
            move.run(from.at(s), Field.numericEdited(s, 40, width, pic, false));
        } catch (RuntimeException e) {
            thrown = e.getClass().getName() + " " + e.getMessage();
        }
        return thrown + Arrays.toString(s.bytes);
    }

    static void same(byte[] sender, Sender from, String pic, int width, Move helper, String what) {
        String runtime = outcome(sender, from, pic, width, (a, b) -> Cobol.move(a, b, CS));
        String plain = outcome(sender, from, pic, width, helper);
        compared++;
        if (!runtime.equals(plain)) throw new AssertionError(what + " " + pic + " " + runtime + " != " + plain);
    }

    static byte[] fill(Sender from, BigDecimal value) {
        Storage s = new Storage(80);
        Cobol.move(value, from.at(s), CS);
        return Arrays.copyOf(s.bytes, from.at(s).length());
    }

    static void each(String mode, String pic, int width, String pattern) {
        BigDecimal top = BigDecimal.TEN.pow(12).subtract(new BigDecimal("0.001"));
        java.util.List<BigDecimal> values = new java.util.ArrayList<>();
        for (String v : new String[] {"0", "0.001", "0.01", "0.5", "0.999", "1", "7.25", "10", "99.99", "100",
                "999.99", "1000", "1234.5", "99999.99", "100000", "999999999.99", "1000000000", "9999999999.99",
                "10000000000"}) {
            values.add(new BigDecimal(v));
            values.add(new BigDecimal(v).negate());
        }
        values.add(top);
        values.add(top.negate());
        for (int places = 0; places <= 12; places++) {
            values.add(BigDecimal.TEN.pow(places));
            values.add(BigDecimal.TEN.pow(places).subtract(new BigDecimal("0.01")).negate());
        }
        for (BigDecimal v : values) {
            String runtime = outcome(new byte[0], s -> null, pic, width, (a, b) -> Cobol.move(v, b, CS));
            String plain = outcome(new byte[0], s -> null, pic, width, (a, b) -> moveAmount(v, b, pattern));
            compared++;
            if (!runtime.equals(plain)) throw new AssertionError(mode + " " + pic + " " + v + " " + plain);
        }
        Sender[] items = {
            s -> Field.packed(s, 0, 11, 2, true), s -> Field.packed(s, 0, 5, 0, false),
            s -> Field.binary(s, 0, 9, 2, true, false), s -> Field.binary(s, 0, 18, 0, true, false),
            s -> Field.binary(s, 0, 4, 0, false, false)};
        Sender[] signed = {s -> Field.zoned(s, 0, 11, 2, true, false, false),
            s -> Field.zoned(s, 0, 3, 0, true, false, false)};
        Sender[] unsigned = {s -> Field.zoned(s, 0, 11, 2, false, false, false),
            s -> Field.zoned(s, 0, 3, 3, false, false, false)};
        Random random = new Random(11689);
        for (int kind = 0; kind < 3; kind++) {
            for (Sender from : kind == 0 ? items : kind == 1 ? signed : unsigned) {
                Move helper = kind == 0 ? (a, b) -> moveAmount(a, b, pattern)
                        : kind == 1 ? (a, b) -> moveZonedAmount(a, b, pattern)
                        : (a, b) -> moveUnsignedAmount(a, b, pattern);
                for (BigDecimal v : values) {
                    byte[] bytes = fill(from, v);
                    same(bytes, from, pic, width, helper, mode + " " + kind + " " + v);
                }
                int length = from.at(new Storage(80)).length();
                for (int filler : new int[] {0x00, 0x20, 0x40, 0x5A, 0x80, 0xC0, 0xD0, 0xFF}) {
                    byte[] bytes = new byte[length];
                    Arrays.fill(bytes, (byte) filler);
                    same(bytes, from, pic, width, helper, mode + " " + kind + " fill " + filler);
                }
                for (int n = 0; n < 60; n++) {
                    byte[] bytes = fill(from, new BigDecimal("-12.34"));
                    bytes[random.nextInt(length)] = (byte) random.nextInt(256);
                    bytes[length - 1] = n < 30 ? bytes[length - 1] : (byte) random.nextInt(256);
                    same(bytes, from, pic, width, helper, mode + " " + kind + " dirty " + Arrays.toString(bytes));
                }
                byte[] plainDigits = "00000000123".substring(11 - Math.min(length, 11)).getBytes(CS);
                same(plainDigits, from, pic, width, helper, mode + " " + kind + " plain digits");
            }
        }
    }

    public static void main(String[] args) {
        String[][] cases = {__CASES__};
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (String[] c : cases) {
                each(name, c[0], c[0].length(), c[1]);
            }
        }
        System.out.println("same " + (compared > 50000));
    }
}
"""


def _amount_cases() -> list[tuple[str, str]]:
    cases = []
    for whole in ("9", "99", "Z9", "ZZ", "ZZZ", "ZZ9", "Z,ZZ9", "Z,ZZZ", "9,999", "Z,999", "99,999", "9999999999",
                  "ZZZ,ZZZ,ZZZ", "ZZ,ZZZ,ZZ9"):  # fmt: skip
        for lead, trail in (("", ""), ("+", ""), ("-", ""), ("", "-")):
            for cents in ("", ".9", ".99", ".Z", ".ZZ"):
                pic = lead + whole + cents + trail
                if (pattern := I._amount_pattern(pic, len(pic), False)) is not None:
                    cases.append((pic, pattern))
    return cases


@pytest.mark.parametrize(
    "picture",
    "ZZ.9Z Z9.ZZ ZZ.Z9 Z9.9Z 9V99 --9.99 ++9.99 $9.99 99,99.99 ,999.99 ZZZ 9.99CR +9.99- 9. Z9Z.99 9(25).99".split(),
)
def test_an_amount_picture_outside_the_pattern_is_kept(picture: str) -> None:
    assert I._amount_pattern(picture, len(I._expanded_picture(picture)), False) is None


# Signed DISPLAY into DISPLAY of each shape ``moveSignedDigits`` takes, bytes of sender and receiver compared.
SIGNED_DIGITS = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Random;

public class Signed {
    static Charset CS;
__HELPERS__
    static String outcome(byte[] sender, int digits, int scale, int size, boolean signed, boolean plain) {
        Storage s = new Storage(48);
        Arrays.fill(s.bytes, (byte) 0x5A);
        System.arraycopy(sender, 0, s.bytes, 0, sender.length);
        Field from = Field.zoned(s, 0, digits, scale, true, false, false);
        Field to = Field.zoned(s, 24, size, scale, signed, false, false);
        String thrown = "";
        try {
            if (plain) moveSignedDigits(from, to);
            else Cobol.move(from, to, CS);
        } catch (RuntimeException e) {
            thrown = e.getClass().getName() + " " + e.getMessage();
        }
        return thrown + Arrays.toString(s.bytes);
    }

    public static void main(String[] args) {
        int compared = 0;
        Random random = new Random(11689);
        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {
            CS = Charset.forName(name);
            for (int digits : new int[] {1, 3, 12}) {
                for (int size : new int[] {1, 2, 3, 11, 12, 13}) {
                    for (boolean signed : new boolean[] {false, true}) {
                        for (int n = 0; n < 200; n++) {
                            StringBuilder text = new StringBuilder();
                            for (int i = 1; i < digits; i++) {
                                text.append((char) ('0' + (n % 3 == 0 || i < digits / 2 ? 0 : random.nextInt(10))));
                            }
                            text.append(n % 40 < 20 ? "{ABCDEFGHI}JKLMNOPQR".charAt(n % 20)
                                    : (char) ('0' + n % 10));
                            byte[] bytes = text.toString().getBytes(CS);
                            if (n % 5 == 4) bytes[random.nextInt(bytes.length)] = (byte) random.nextInt(256);
                            int scale = Math.min(1, Math.min(digits, size) - 1);
                            String runtime = outcome(bytes, digits, scale, size, signed, false);
                            String helper = outcome(bytes, digits, scale, size, signed, true);
                            compared++;
                            if (!runtime.equals(helper)) {
                                throw new AssertionError(name + " " + text + " " + size + " " + signed + " " + helper);
                            }
                        }
                    }
                }
            }
        }
        System.out.println("same " + compared);
    }
}
"""


def test_the_signed_digits_helper_writes_what_the_runtime_writes(tmp_path) -> None:
    source = SIGNED_DIGITS.replace("__HELPERS__", I._MOVE_SIGNED_DIGITS_HELPER)
    assert _run_java(tmp_path, "Signed", source) == "same 14400"


def test_the_amount_move_helpers_write_what_the_runtime_writes(tmp_path) -> None:
    cases = _amount_cases()
    assert len(cases) > 14 * 4 * 2
    assert ("ZZ,ZZZ,ZZ9", "##,###,##0") in cases  # an integer edited item
    rows = ", ".join(f'{{"{pic}", "{pattern}"}}' for pic, pattern in cases)
    helpers = (
        I._MOVE_AMOUNT_HELPER
        + I._MOVE_AMOUNT_ITEM_HELPER
        + I._MOVE_ZONED_AMOUNT_HELPER
        + I._MOVE_UNSIGNED_AMOUNT_HELPER
        + I._PUT_AMOUNT_HELPER
    )
    source = AMOUNT_MOVES.replace("__CASES__", rows).replace("__HELPERS__", helpers)
    assert _run_java(tmp_path, "Amounts", source) == "same true"
