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
    private final Field f_W = Field.alphanumeric(s, 0, 40, false);
    private final Field f_WJ = Field.alphanumeric(s, 0, 40, true);
    private final Field f_Z = Field.zoned(s, 36, 4, 0, false, false, false);
    private final Field f_E = Field.numericEdited(s, 40, 4, "ZZZ9", false);
    private final Field f_X = Field.alphanumericEdited(s, 44, 4, "XXBX");
    private final Field f_SZ = Field.zoned(s, 36, 4, 0, true, false, false);
    private final Field f_DZ = Field.zoned(s, 36, 5, 2, false, false, false);
    private final Field f_P = Field.packed(s, 36, 4, 0, false);
    private final Field f_SL = Field.zoned(s, 36, 4, 0, true, true, true);
    private final Field f_ST = Field.zoned(s, 36, 4, 0, true, false, true);
    private static final BigDecimal D0 = new BigDecimal("0");
    private static final BigDecimal D12 = new BigDecimal("12.5");
    private static final BigDecimal DBIG = new BigDecimal("123456");
    private static final BigDecimal DM1 = new BigDecimal("-1");
    private Field pack_g() {
        f_Z.store(1);
        return f_G;
    }
"""


V4 = "Field.alphanumeric(f_G.storage(), f_G.offset() + 4, 4, false)"
V2 = "Field.alphanumeric(f_G.storage(), f_G.offset() + 0, 2, false)"
V4J = "Field.alphanumeric(f_G.storage(), f_G.offset() + 4, 4, true)"


STRINGS = (
    "    private String v_name;  // V-NAME PIC X(08)\n    private BigDecimal v_num;\n"
    "    private String v_both;\n    private CobolRef<String> v_ref;\n    private void p(long v_both, String v_param) {\n"
    '        String v_local = "x";\n    }\n'
)


def _text(*lines: str) -> str:
    return STRINGS + _java(*lines)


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
        ("Cobol.move(f_A, f_S, CS);", "f_S.putRaw(f_A.raw());"),
        ("Cobol.move(f_T, f_G, CS);", "f_G.putRaw(f_T.raw());"),
        ("Cobol.move(f_A, f_J.ref(1, Integer.valueOf(2)), CS);", "f_J.ref(1, Integer.valueOf(2)).putRaw(f_A.raw());"),
        ("Cobol.move(f_Z, f_A, CS);", "f_A.putRaw(f_Z.raw());"),
        ("Cobol.move(f_Z, f_J, CS);", "f_J.putRaw(f_Z.raw());"),
        ("Cobol.move(f_Z.ref(1, Integer.valueOf(4)), f_A, CS);", "f_A.putRaw(f_Z.ref(1, Integer.valueOf(4)).raw());"),
        ("Cobol.move(f_Z.at(2, 4), f_A, CS);", "f_A.putRaw(f_Z.at(2, 4).raw());"),
        ("Cobol.move(f_E, f_A, CS);", "f_A.putRaw(f_E.raw());"),
        ("Cobol.move(f_X, f_L, CS);", "f_L.putRaw(f_X.raw());"),
        ("Cobol.move(f_SZ, f_G, CS);", "f_G.putRaw(f_SZ.raw());"),
        ("Cobol.move(f_DZ, f_G, CS);", "f_G.putRaw(f_DZ.raw());"),
        ("Cobol.move(f_A, f_Z.ref(1, Integer.valueOf(4)), CS);", "f_Z.ref(1, Integer.valueOf(4)).putRaw(f_A.raw());"),
    ],
)  # fmt: skip
def test_a_copy_of_equal_or_wider_width_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_byte_copy(_java(call)) == (_java(plain), plain.count("putRaw"))


@pytest.mark.parametrize(
    "call, plain",
    [
        ('Cobol.move("ABCD", f_A, CS);', 'f_A.putRaw("ABCD".getBytes(CS));'),
        ('Cobol.move("AB", f_A, CS);', 'f_A.putRaw("AB  ".getBytes(CS));'),
        ('Cobol.move("AB", f_J, CS);', 'f_J.putRaw("  AB".getBytes(CS));'),
        ('Cobol.move("AB", f_G, CS);', 'f_G.putRaw("AB  ".getBytes(CS));'),
        ('Cobol.move("ABCDEF", f_A, CS);', 'f_A.putRaw("ABCD".getBytes(CS));'),
        ('Cobol.move("ABCDEF", f_J, CS);', 'f_J.putRaw("CDEF".getBytes(CS));'),
        (
            'Cobol.move("ABCDEF", f_J.ref(1, Integer.valueOf(2)), CS);',
            'f_J.ref(1, Integer.valueOf(2)).putRaw("AB".getBytes(CS));',
        ),
        ('Cobol.move("", f_O, CS);', 'f_O.putRaw(" ".getBytes(CS));'),
        ('Cobol.move("", f_A, CS);', 'f_A.putRaw(" ".repeat(4).getBytes(CS));'),
        ('Cobol.move("AB", f_W, CS);', 'f_W.putRaw(("AB" + " ".repeat(38)).getBytes(CS));'),
        ('Cobol.move("AB", f_WJ, CS);', 'f_WJ.putRaw((" ".repeat(38) + "AB").getBytes(CS));'),
        (
            'Cobol.move("*", Field.alphanumeric(f_A.storage(), f_A.offset() + 0, 5, false), CS);',
            'Field.alphanumeric(f_A.storage(), f_A.offset() + 0, 5, false).putRaw("*    ".getBytes(CS));',
        ),
        (
            'Cobol.move("XY", Field.alphabetic(s, 0, 4, true), CS);',
            'Field.alphabetic(s, 0, 4, true).putRaw("  XY".getBytes(CS));',
        ),
    ],
)
def test_a_literal_move_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_literal_move(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "sender, receiver, digits",
    [
        ('"5"', "f_Z", "0005"),
        ('"12345"', "f_Z", "2345"),
        ('"0000"', "f_Z", "0000"),
        ('"5"', "f_Z.at(2, 4)", "0005"),
        ('"7"', "f_DZ", "00700"),
        ('"1234"', "f_DZ", "23400"),
        ("D0", "f_Z", "0000"),
        ("D12", "f_Z", "0012"),
        ("D12", "f_DZ", "01250"),
        ("BigDecimal.valueOf(12)", "f_Z", "0012"),
        ("BigDecimal.valueOf(7L)", "f_DZ", "00700"),
        ('"1"', "f_SZ", "000A"),
        ("D0", "f_SZ", "000{"),
        ("D12", "f_SL", "+0012"),
        ("D12", "f_ST", "0012+"),
        ('"1000001"', "Field.zoned(f_G.storage(), f_G.offset() + 4, 10, 0, true, false, false)", "000100000A"),
        ("D12", "Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, true, true, false)", "{012"),
        ("D12", "Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, true, true, true)", "+0012"),
        ("D12", "Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, true)", "0012"),
    ],
)
def test_a_number_from_a_literal_is_put_raw_as_its_digits(sender: str, receiver: str, digits: str) -> None:
    call = f"Cobol.move({sender}, {receiver}, CS);"
    assert I.plain_literal_move(_java(call)) == (_java(f'{receiver}.putRaw("{digits}".getBytes(CS));'), 1)


@pytest.mark.parametrize(
    "call",
    [
        'Cobol.move("", f_Z, CS);',
        'Cobol.move("12A", f_Z, CS);',
        'Cobol.move("-1", f_Z, CS);',
        "Cobol.move(DM1, f_SZ, CS);",  # the runtime records the negative overpunch
        "Cobol.move(BigDecimal.valueOf(-1), f_Z, CS);",
        "Cobol.move(BigDecimal.valueOf(n), f_Z, CS);",
        "Cobol.move(BigDecimal.valueOf(12345), f_Z, CS);",
        "Cobol.move(D0, f_SZ.ref(1, Integer.valueOf(2)), CS);",
        "Cobol.move(D0, Field.binary(s, 0, 4, 0, true, false), CS);",
        "Cobol.move(D0, Field.zoned(s, 0, n, 0, true, false, false), CS);",
        "Cobol.move(DM1, f_Z, CS);",
        "Cobol.move(DBIG, f_Z, CS);",  # the runtime records the truncation
        "Cobol.move(D0, f_P, CS);",
        "Cobol.move(D0, f_A, CS);",
        "Cobol.move(v_num, f_Z, CS);",
        "Cobol.move(f_SZ, f_A, CS);",  # the runtime drops the sign
        "Cobol.move(f_DZ, f_A, CS);",
        "Cobol.move(f_P, f_A, CS);",
        "Cobol.move(f_P, f_G, CS);",
        "Cobol.move(f_Z, f_SZ, CS);",
        "Cobol.move(f_Z, f_WJ, CS);",
    ],
)
def test_a_converting_move_keeps_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_byte_copy(java) == (java, 0)
    assert I.plain_literal_move(java) == (java, 0)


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
        ("Cobol.moveFigurative(Figurative.ZEROS, f_Z, CS);", 'f_Z.putRaw("0".repeat(4).getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.ZEROS, f_DZ, CS);", 'f_DZ.putRaw("0".repeat(5).getBytes(CS));'),
        (
            "Cobol.moveFigurative(Figurative.ZEROS, f_Z.at(2, 4), CS);",
            'f_Z.at(2, 4).putRaw("0".repeat(4).getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, false), CS);",
            'Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, false).putRaw("0".repeat(4).getBytes(CS));',
        ),
        ("Cobol.moveFigurative(Figurative.ZEROS, f_SL, CS);", 'f_SL.putRaw("+0000".getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.ZEROS, f_ST, CS);", 'f_ST.putRaw("0000+".getBytes(CS));'),
        (
            "Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(f_G.storage(), f_G.offset() + 4, 8, 0, true, true, true), CS);",
            'Field.zoned(f_G.storage(), f_G.offset() + 4, 8, 0, true, true, true).putRaw("+00000000".getBytes(CS));',
        ),
        ("Cobol.moveFigurative(Figurative.SPACES, f_Z, CS);", 'f_Z.putRaw(" ".repeat(4).getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.LOW_VALUES, f_SL, CS);", "f_SL.putRaw(new byte[5]);"),
        ("Cobol.moveFigurative(Figurative.ZEROS, f_SZ, CS);", 'f_SZ.putRaw("000{".getBytes(CS));'),
        (
            "Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 0, 4, 0, true, true, false), CS);",
            'Field.zoned(s, 0, 4, 0, true, true, false).putRaw("{000".getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.SPACES, Field.zoned(s, 0, 4, 2, true, false, false), CS);",
            'Field.zoned(s, 0, 4, 2, true, false, false).putRaw(" ".repeat(4).getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.SPACES, Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, false), CS);",
            'Field.zoned(f_G.storage(), f_G.offset() + 4, 4, 0, false, false, false).putRaw(" ".repeat(4).getBytes(CS));',
        ),
    ],
)
def test_a_fill_of_a_display_number_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_figurative_fill(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "call, plain",
    [
        (f"Cobol.moveFigurative(Figurative.SPACES, {V4}, CS);", f'{V4}.putRaw(" ".repeat(4).getBytes(CS));'),
        (f"Cobol.moveFigurative(Figurative.ZEROS, {V2}, CS);", f'{V2}.putRaw("0".repeat(2).getBytes(CS));'),
        (f"Cobol.moveFigurative(Figurative.LOW_VALUES, {V4}, CS);", f"{V4}.putRaw(new byte[4]);"),
        (f"Cobol.moveFigurative(Figurative.SPACES, {V4J}, CS);", f'{V4J}.putRaw(" ".repeat(4).getBytes(CS));'),
        (
            "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f_G.storage(), f_G.offset() + n, 4, false), CS);",
            'Field.alphanumeric(f_G.storage(), f_G.offset() + n, 4, false).putRaw(" ".repeat(4).getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, base + 4, 4, false), CS);",
            'Field.alphanumeric(s, base + 4, 4, false).putRaw(" ".repeat(4).getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.ZEROS, Field.alphanumeric(f_A.storage(), f_A.offset() + 5, 8, false).decimalComma(), CS);",
            'Field.alphanumeric(f_A.storage(), f_A.offset() + 5, 8, false).decimalComma().putRaw("0".repeat(8).getBytes(CS));',
        ),
        (
            "Cobol.moveFigurative(Figurative.LOW_VALUES, Field.group(f_A.storage(), f_A.offset() + 0, 8), CS);",
            "Field.group(f_A.storage(), f_A.offset() + 0, 8).putRaw(new byte[8]);",
        ),
        (
            "Cobol.moveFigurative(Figurative.SPACES, Field.alphabetic(s, 0, 1, false), CS);",
            'Field.alphabetic(s, 0, 1, false).putRaw(" ".getBytes(CS));',
        ),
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
        (f"Cobol.move(f_A, {V2}, CS);", f"{V2}.putRaw(f_A.raw());"),
        (f"Cobol.move(f_A, {V4J}, CS);", f"{V4J}.putRaw(f_A.raw());"),
        (f"Cobol.move({V2}, f_T.ref(1, Integer.valueOf(2)), CS);", f"f_T.ref(1, Integer.valueOf(2)).putRaw({V2}.raw());"),
        (
            "Cobol.move(Field.alphanumeric(s, 0, 4, false), Field.group(s, 8, 4), CS);",
            "Field.group(s, 8, 4).putRaw(Field.alphanumeric(s, 0, 4, false).raw());",
        ),
        (
            "Cobol.move(f_T, Field.alphanumeric(f_A.storage(), f_A.offset() + 0, 4, false), CS);",
            "Field.alphanumeric(f_A.storage(), f_A.offset() + 0, 4, false).putRaw(f_T.raw());",
        ),
    ],
)  # fmt: skip
def test_a_copy_through_an_inline_view_is_put_raw(call: str, plain: str) -> None:
    assert I.plain_byte_copy(_java(call)) == (_java(plain), 1)


@pytest.mark.parametrize(
    "call",
    [
        f"Cobol.move(f_Z.ref(1, Integer.valueOf(n)), {V4J}, CS, order);",
        "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 0, len, false), CS);",
        f"Cobol.move(f_A, {V4}, CS, order);",
    ],
)  # fmt: skip
def test_other_views_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_byte_copy(java) == (java, 0)
    assert I.plain_literal_move(java) == (java, 0)
    assert I.plain_figurative_fill(java) == (java, 0)


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.move(f_S, f_A, CS);", "f_A.putRaw(spacePadded(f_S.raw(), 4));"),
        (f"Cobol.move({V2}, f_A, CS);", f"f_A.putRaw(spacePadded({V2}.raw(), 4));"),
        ("Cobol.move(f_G, f_T, CS);", "f_T.putRaw(spacePadded(f_G.raw(), 12));"),
        ("Cobol.move(f_A.at(1, 4).ref(3, null), f_B, CS);", "f_B.putRaw(spacePadded(f_A.at(1, 4).ref(3, null).raw(), 4));"),
        ("Cobol.move(pack_g(), f_T, CS);", "f_T.putRaw(spacePadded(pack_g().raw(), 12));"),
        ("Cobol.move(f_Z, f_T, CS);", "f_T.putRaw(spacePadded(f_Z.raw(), 12));"),
    ],
)  # fmt: skip
def test_a_shorter_sender_is_put_raw_space_padded(call: str, plain: str) -> None:
    java = f"class S {{\n{_java(call)}}}\n"
    want = f"class S {{\n{_java(plain)}{I._SPACE_PADDED_HELPER}}}\n"
    assert I.plain_byte_copy(java) == (want, 1)


@pytest.mark.parametrize(
    "sender, receiver, width",
    [
        ("f_T.ref(1, Integer.valueOf(n))", "f_A", 4),
        ("f_T.ref(n, null)", "f_G", 4),
        ("f_T.at(2, 4).ref(1, Cobol.num(f_Z, CS).intValue())", "f_T", 12),
        ("f_Z.ref(2, null)", "f_A", 4),
    ],
)
def test_a_runtime_length_sender_is_cut_or_padded(sender: str, receiver: str, width: int) -> None:
    java = f"class S {{\n{_java(f'Cobol.move({sender}, {receiver}, CS);')}}}\n"
    plain = f"{receiver}.putRaw(spacePadded({sender}.raw(), {width}));"
    assert I.plain_byte_copy(java) == (f"class S {{\n{_java(plain)}{I._SPACE_PADDED_HELPER}}}\n", 1)


@pytest.mark.parametrize(
    "sender",
    ["f_A", "f_G", "f_T.ref(n, null)", "Field.group(s, 0, 6)"],
)
def test_a_byte_copy_into_a_runtime_length_is_put_padded(sender: str) -> None:
    receiver = "f_T.ref(1, Integer.valueOf(n))"
    java = f"class S {{\n{_java(f'Cobol.move({sender}, {receiver}, CS);')}}}\n"
    out, count = I.plain_byte_copy(java)
    assert count == 1
    assert f"putPadded({receiver}, {sender}.raw());" in out
    assert out.endswith(f"{I._SPACE_PADDED_HELPER}{I._PUT_PADDED_HELPER}}}\n")


@pytest.mark.parametrize(
    "sender",
    ["v_name", "v_ref.get()", 'CicsTask.formatDate(abstime, "YYYYMMDD", "/")', 'a.getX() == null ? "" : a.getX()'],
)
def test_text_that_reads_no_storage_is_put_raw_into_a_pack_helper(sender: str) -> None:
    java = _text(f"Cobol.move({sender}, pack_g(), CS);")
    assert I.plain_text_move(java) == (_text(f"pack_g().putRaw(Cobol.fixedBytes({sender}, 4, CS));"), 1)


@pytest.mark.parametrize(
    "sender",
    ["Cobol.text(f_B, CS)", "Cobol.fit(Cobol.text(pack_g(), CS), 4)", "DetDli.checkpoint(f_B)",
     "CicsTask.formatDate(Cobol.num(f_Z, CS).longValue(), \"YYYYMMDD\", \"/\")", "v_name.substring(1)"],
)  # fmt: skip
def test_text_that_may_read_storage_keeps_a_pack_helper_on_the_runtime(sender: str) -> None:
    java = _text(f"Cobol.move({sender}, pack_g(), CS);")
    assert I.plain_text_move(java) == (java, 0)


@pytest.mark.parametrize(
    "sender, text",
    [("v_name", "v_name"), ('a == null ? "" : a', '(a == null ? "" : a)')],
)
def test_text_into_a_runtime_length_is_put_padded(sender: str, text: str) -> None:
    receiver = "f_T.ref(n, null)"
    out, count = I.plain_text_move(_text(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"putPadded({receiver}, {text}.getBytes(CS));" in out
    assert out.count("static byte[] spacePadded(") == out.count("static void putPadded(") == 1


def test_the_runtime_length_helpers_are_added_once_across_passes() -> None:
    calls = ["Cobol.move(f_A, f_T.ref(n, null), CS);", "Cobol.move(v_name, f_T.ref(n, null), CS);"]
    java, copies = I.plain_byte_copy(_text(*calls))
    java, texts = I.plain_text_move(java)
    assert (copies, texts) == (1, 1)
    assert java.count("static byte[] spacePadded(") == java.count("static void putPadded(") == 1


def test_a_pack_helper_returning_an_inline_view_has_its_width() -> None:
    helper = (
        "    private Field pack_h() {\n"
        "        Cobol.putText(Field.alphanumeric(s, 0, 8, false), v_name, CS);\n"
        "        return Field.alphanumeric(s, 0, 8, false);\n"
        "    }\n"
    )
    java = _text("Cobol.move(v_name, pack_h(), CS);") + helper
    out, count = I.plain_text_move(java)
    assert count == 1
    assert "pack_h().putRaw(Cobol.fixedBytes(v_name, 8, CS));" in out


def test_each_helper_is_added_once() -> None:
    calls = ["Cobol.move(f_S, f_A, CS);"] * 2 + ["Cobol.moveFigurative(Figurative.HIGH_VALUES, f_A, CS);"] * 2
    java, copies = I.plain_byte_copy(f"class S {{\n{_java(*calls)}}}\n")
    java, fills = I.plain_figurative_fill(java, high_values=True)
    assert (copies, fills) == (2, 2)
    assert java.count("static byte[] spacePadded(") == java.count("static byte[] highValues(") == 1
    assert java.endswith("    }\n}\n")


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.moveFigurative(Figurative.HIGH_VALUES, f_A, CS);", "f_A.putRaw(highValues(4));"),
        (f"Cobol.moveFigurative(Figurative.HIGH_VALUES, {V4}, CS);", f"{V4}.putRaw(highValues(4));"),
        ("Cobol.moveFigurative(Figurative.HIGH_VALUES, f_O, CS);", "f_O.putRaw(highValues(1));"),
        ("Cobol.moveFigurative(Figurative.QUOTES, f_A, CS);", r'f_A.putRaw("\"".repeat(4).getBytes(CS));'),
        ("Cobol.moveFigurative(Figurative.QUOTES, f_O, CS);", r'f_O.putRaw("\"".getBytes(CS));'),
    ],
)  # fmt: skip
def test_a_high_values_or_quotes_fill_is_put_raw(call: str, plain: str) -> None:
    java, count = I.plain_figurative_fill(_java(call), high_values=True)
    assert count == 1
    assert java.removesuffix(I._HIGH_VALUES_HELPER) == _java(plain)


def test_high_values_keeps_the_runtime_under_a_collating_sequence() -> None:
    java = _java("Cobol.moveFigurative(Figurative.HIGH_VALUES, f_A, CS);")
    assert I.plain_figurative_fill(java) == (java, 0)


# Every shape of sender whose own text makes it a String.
STRING_SENDERS = [
    "v_name",
    "v_local",
    "v_param",
    'd.getX() == null ? "" : d.getX()',
    'd.getX().get(0) == null ? "" : d.getX().get(0)',
    'task.termid() == null ? "" : task.termid()',
    "task.transid()",
    "clock.currentDate()",
    "DetCics.currentDate(task.now())",
    "Funcs.currentDate(java.time.LocalDateTime.now())",
    'CicsTask.formatDate(t, "YYMMDD", null)',
    "CicsTask.formatTime(t, null)",
    "Cobol.displayNumber(n, 4, 0, false, CS)",
    "Cobol.moveText(f_B, 4, CS)",
    r'Cobol.hex("\350", CS)',
    "v_ref.get()",
    "Cobol.text(f_B, CS)",
    "Funcs.upperCase(Cobol.text(f_B, CS))",
    "Funcs.trim(v_name)",
    "v_name.substring(1, 3)",
    "Cobol.displayNumber(n, 4, 0, false, CS).substring(2, 4)",
]
# Every shape of receiver that takes the text as bytes, with its width.
RECEIVERS = [
    ("f_A", 4),
    ("f_T", 12),
    ("f_L", None),
    ("f_G", None),
    (V4, 4),
    ("f_T.at(2, 4)", None),
    ("f_T.ref(1, Integer.valueOf(2))", 2),
    ("Field.alphanumeric(s, base + 4, 8, false)", 8),
    ("Field.group(s, 0, 6)", 6),
    ("f_Z.ref(1, Integer.valueOf(2))", 2),  # a reference modification of a numeric item is alphanumeric
    ("f_Z.at(2, 4).ref(3, Integer.valueOf(2))", 2),
    ("f_E.ref(2, Integer.valueOf(3))", 3),
]


@pytest.mark.parametrize("sender", STRING_SENDERS)
@pytest.mark.parametrize("receiver, width", RECEIVERS)
def test_a_string_move_is_put_raw_of_fixed_bytes(sender: str, receiver: str, width: int | None) -> None:
    call = f"Cobol.move({sender}, {receiver}, CS);"
    if width is None:
        width = I._byte_operand(receiver, I._byte_info(_text(call)))[0]
    assert I.plain_text_move(_text(call)) == (_text(f"{receiver}.putRaw(Cobol.fixedBytes({sender}, {width}, CS));"), 1)


@pytest.mark.parametrize("dli", ["DetDli", "com.gitgalaxy.modernized.cobolrt.dli.DetDli"])
@pytest.mark.parametrize("receiver", ["f_A", V4, "Field.group(s, 0, 6)"])
def test_a_dli_status_is_put_raw_into_a_plain_receiver(receiver: str, dli: str) -> None:
    java = _text(f'Cobol.move({dli}.get("GU", 1, f_B), {receiver}, CS);')
    out, count = I.plain_text_move(java)
    assert count == 1
    assert f'putRaw(Cobol.fixedBytes({dli}.get("GU", 1, f_B), ' in out


@pytest.mark.parametrize(
    "call",
    [
        "Cobol.move(v_name, f_J, CS);",  # JUSTIFIED
        f"Cobol.move(v_name, {V4J}, CS);",
        "Cobol.move(v_name, f_Z, CS);",
        "Cobol.move(v_name, f_Z.at(2, 4), CS);",  # still numeric
        "Cobol.move(v_name, f_unknown.ref(1, Integer.valueOf(2)), CS);",
        "Cobol.move(v_name, f_E, CS);",
        "Cobol.move(v_name, f_X, CS);",
        "Cobol.move(DetDli.checkpoint(f_B), f_T.at(2, 4), CS);",  # putRaw would subscript before the call
        "Cobol.move(v_num, f_A, CS);",
        "Cobol.move(v_both, f_A, CS);",  # declared String in one place and long in another
        "Cobol.move(v_unknown, f_A, CS);",
        'Cobol.move(Accept.from(clock.currentDate(), "DATE"), f_A, CS);',  # a Field
        "Cobol.move(v_num.substring(1), f_A, CS);",
        "Cobol.move(other.transid(), f_A, CS);",
        "Cobol.move(Cobol.text(f_B, CS) + v_num, f_A, CS);",
        'Cobol.move(a == null ? "" : b, f_A, CS);',
        'Cobol.move("lit", f_A, CS);',
        "Cobol.move(f_B, f_A, CS);",
        "Cobol.move(v_name, f_A, CS, order);",
        "// Cobol.move(v_name, f_A, CS);",
    ],
)
def test_other_string_moves_keep_the_runtime(call: str) -> None:
    java = _text(call)
    assert I.plain_text_move(java) == (java, 0)


@pytest.mark.parametrize(
    "call",
    [
        'Cobol.move("A\\nB", f_A, CS);',
        'Cobol.move("AB", f_Z, CS);',
        'Cobol.move("AB", f_E, CS);',
        'Cobol.move("AB", f_X, CS);',
        'Cobol.move("AB", pack_g(), CS);',
        'Cobol.move("AB", f_T.ref(1, Integer.valueOf(n)), CS);',  # a literal into a runtime length
        "Cobol.move(v_name, f_A, CS);",
        "Cobol.move(f_A, f_Z, CS);",
        "Cobol.move(f_A, f_X, CS);",
        "Cobol.move(f_A, f_B, CS, order);",
        "Cobol.move(f_A, pack_g(), CS);",
        "Cobol.move(f_Z, f_T.ref(1, Integer.valueOf(n)), CS);",  # a number into a runtime length
        "Cobol.move(pack_g(), f_T.ref(1, Integer.valueOf(n)), CS);",
        "Cobol.move(f_Z, f_WJ, CS);",  # a number of another width into JUSTIFIED
        "Cobol.move(f_E, f_WJ, CS);",  # an edited item of another width into JUSTIFIED
        "Cobol.move(f_A, f_J.ref(1, Integer.valueOf(n)), CS, order);",
        "Cobol.move(pack_g(), f_J, CS, order);",
        "Cobol.move(f_A.ref(1, Integer.valueOf(n)), f_Z, CS);",
        "Cobol.move(pack_g(), f_T.at(Cobol.toInt(f_Z), 4), CS);",
        "Cobol.move(pack_g(), Field.alphanumeric(s, 0, 4, false), CS);",
        "// Cobol.move(f_A, f_B, CS);",
        "Cobol.moveFigurative(Figurative.ZEROS, f_X, CS);",
        "Cobol.moveFigurative(Figurative.SPACES, pack_g(), CS);",
        "Cobol.moveFigurative(Figurative.SPACES, f_T.ref(n, null), CS);",
        "Cobol.moveFigurative(Figurative.ZEROS, Field.hfp(s, 0, false), CS);",
        "Cobol.moveFigurative(Figurative.ZEROS, Field.binary(s, 0, n, 0, true, false), CS);",
        "Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 0, n, 0, false, false, false), CS);",
        "Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(pack_g().storage(), 0, 4, false), CS);",
    ],
)
def test_other_moves_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_byte_copy(java) == (java, 0)
    assert I.plain_literal_move(java) == (java, 0)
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
           MOVE "AB" TO WS-B.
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
        assert res.stats["idiomatic"]["literal_moves"] == 1
        assert res.stats["idiomatic"]["figurative_fills"] == 1
        assert res.stats["idiomatic"]["text_moves"] == 0


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.moveFigurative(Figurative.ZEROS, f_P, CS);", "f_P.putRaw(packedZero(3, 0x0F));"),
        ("Cobol.moveFigurative(Figurative.ZEROS, Field.packed(s, 0, 7, 2, true), CS);",
         "Field.packed(s, 0, 7, 2, true).putRaw(packedZero(4, 0x0C));"),
        ("Cobol.moveFigurative(Figurative.ZEROS, Field.binary(s, 0, 4, 0, true, false), CS);",
         "Field.binary(s, 0, 4, 0, true, false).putRaw(new byte[2]);"),
        ("Cobol.moveFigurative(Figurative.ZEROS, Field.binary(s, 0, 9, 0, false, true).at(2, 4), CS);",
         "Field.binary(s, 0, 9, 0, false, true).at(2, 4).putRaw(new byte[4]);"),
        ("Cobol.moveFigurative(Figurative.ZEROS, Field.binary(s, 0, 18, 0, true, false), CS);",
         "Field.binary(s, 0, 18, 0, true, false).putRaw(new byte[8]);"),
        ("Cobol.moveFigurative(Figurative.LOW_VALUES, f_P, CS);", "f_P.putRaw(new byte[3]);"),
        ("Cobol.moveFigurative(Figurative.SPACES, f_P, CS);", 'f_P.putRaw(" ".repeat(3).getBytes(CS));'),
    ],
)  # fmt: skip
def test_a_fill_of_a_packed_or_binary_item_is_put_raw(call: str, plain: str) -> None:
    out, count = I.plain_figurative_fill(_java(call))
    helper = I._PACKED_ZERO_HELPER if "packedZero" in plain else ""
    assert (out, count) == (_java(plain) + helper, 1)


OWN = (
    "    private final Storage s_A = new Storage(IMAGE_s_A.length);\n"
    "    private final Storage s_B = new Storage(IMAGE_s_B.length);\n"
    "    private final Field a = Field.zoned(s_A, 0, 4, 0, false, false, false);\n"
    "    private final Field b = Field.zoned(s_B, 8, 4, 0, false, false, false);\n"
    "    private final Field signed = Field.zoned(s_B, 0, 4, 0, true, false, false);\n"
    "    private final Field same = Field.zoned(s_A, 4, 4, 0, false, false, false);\n"
    "    private final Field other = Field.zoned(s_L, 0, 4, 0, false, false, false);\n"
)


@pytest.mark.parametrize(
    "call, plain",
    [
        ("Cobol.move(a, b, CS);", "b.putRaw(a.raw());"),
        ("Cobol.move(b.at(2, 4), a, CS);", "a.putRaw(b.at(2, 4).raw());"),
        ("Cobol.move(a, signed, CS);", None),  # another shape converts
        ("Cobol.move(a, same, CS);", None),  # one storage: the runtime rewrites the number
        ("Cobol.move(a, other, CS);", None),  # a storage the class does not create may be the same object
    ],
)
def test_a_copy_between_like_numbers_of_two_storages_is_put_raw(call: str, plain: str | None) -> None:
    java = OWN + f"        {call}\n"
    expected = (java, 0) if plain is None else (OWN + f"        {plain}\n", 1)
    assert I.plain_byte_copy(java) == expected


@pytest.mark.parametrize(
    "sender, receiver, width",
    [
        ("f_T", "f_J", 4),  # longer: cut on the left
        ("f_S", "f_J", 4),  # shorter: padded on the left
        ("f_G", "f_WJ", 40),
        ("f_A.ref(1, Integer.valueOf(n))", "f_J", 4),  # a length known at run time
        ("f_S.at(2, 4)", "f_J", 4),
        (V2, "f_J", 4),
        ("f_T", "Field.alphanumeric(s, 0, 4, true)", 4),
        ("f_T", V4J, 4),
        (V2, V4J, 4),
        ("pack_g()", "f_WJ", 40),
    ],
)
def test_another_width_into_a_justified_item_is_right_justified(sender: str, receiver: str, width: int) -> None:
    out, count = I.plain_byte_copy(_java(f"Cobol.move({sender}, {receiver}, CS);"))
    assert count == 1
    assert f"        {receiver}.putRaw(rightJustified({sender}.raw(), {width}));\n" in out
    assert out.count("static byte[] rightJustified(") == 1


# A service's own storages: the sender of a date format reads one, the pack_ helper writes another.
APART = """\
public class X {
    private final Storage s_A = new Storage(16);
    private final Storage s_B = new Storage(16);
    private final Field zfAbs = Field.packed(s_A, 0, 15, 0, true);
    private final Field zfHere = Field.packed(s_B, 8, 15, 0, true);
    private final Field zfLinked = Field.packed(linkage, 0, 15, 0, true);
    private final Field f_B = Field.alphanumeric(s_B, 0, 4, false);
    private Field pack_d() {
        Cobol.putText(Field.alphanumeric(s_B, 0, 10, false), d, CS);
        return Field.alphanumeric(s_B, 0, 10, false);
    }
"""


def _format(field: str, receiver: str = "pack_d()") -> str:
    call = f'CicsTask.formatDate(Cobol.num({field}, CS).longValue(), "YYYYMMDD", "/")'
    return APART + f"        Cobol.move({call}, {receiver}, CS);\n}}\n"


def test_a_date_of_another_storage_is_put_into_a_packed_receiver() -> None:
    out, count = I.plain_text_move(_format("zfAbs"))
    assert count == 1
    assert 'pack_d().putRaw(Cobol.fixedBytes(CicsTask.formatDate(Cobol.num(zfAbs, CS).longValue(), "YYYYMMDD"' in out


@pytest.mark.parametrize(
    "java",
    [
        _format("zfHere"),  # the storage the helper writes
        _format("zfLinked"),  # a storage the class does not create
        _format("zfUnknown"),
        _format("zfAbs").replace("s_B, 0, 10", "linkage, 0, 10"),  # the helper writes another's storage
        _format("zfAbs").replace("        Cobol.putText", "        s_A.clear();\n        Cobol.putText"),
        _format("zfAbs").replace("Cobol.num(zfAbs, CS).longValue()", "Cobol.num(zfAbs, CS).longValue() + n"),
    ],
)
def test_a_date_that_may_read_what_the_helper_writes_keeps_the_runtime(java: str) -> None:
    assert I.plain_text_move(java) == (java, 0)


HARNESS = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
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

__HELPERS__
    static Field x(Storage s, int off, int len) { return Field.alphanumeric(s, off, len, false); }

    static Field z(Storage s, int off, int digits, int scale, boolean signed) {
        return Field.zoned(s, off, digits, scale, signed, false, false);
    }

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
                for (int n : new int[] {0, 1, 3, 4, 5, 12}) {
                    for (int at : new int[] {0, 2, 8}) {
                        same("runtime sender " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(x(s, 2, 14).ref(1, Integer.valueOf(n)), x(s, at, 4), CS),
                                (s, CS) -> x(s, at, 4).putRaw(
                                        spacePadded(x(s, 2, 14).ref(1, Integer.valueOf(n)).raw(), 4, CS)));
                        same("runtime sender group " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(x(s, 2, 14).ref(1, Integer.valueOf(n)), Field.group(s, at, 4), CS),
                                (s, CS) -> Field.group(s, at, 4).putRaw(
                                        spacePadded(x(s, 2, 14).ref(1, Integer.valueOf(n)).raw(), 4, CS)));
                        same("runtime receiver " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(x(s, 2, 4), x(s, at, 14).ref(1, Integer.valueOf(n)), CS),
                                (s, CS) -> putPadded(x(s, at, 14).ref(1, Integer.valueOf(n)), x(s, 2, 4).raw(), CS));
                        same("runtime group receiver " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(Field.group(s, 2, 4),
                                        Field.group(s, at, 14).ref(1, Integer.valueOf(n)), CS),
                                (s, CS) -> putPadded(Field.group(s, at, 14).ref(1, Integer.valueOf(n)),
                                        Field.group(s, 2, 4).raw(), CS));
                        same("runtime both " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(x(s, 2, 14).ref(1, Integer.valueOf(3)),
                                        x(s, at, 14).ref(2, Integer.valueOf(n)), CS),
                                (s, CS) -> putPadded(x(s, at, 14).ref(2, Integer.valueOf(n)),
                                        x(s, 2, 14).ref(1, Integer.valueOf(3)).raw(), CS));
                        for (String text : new String[] {"", "A", "ABCDEFGH", "ab\u00e9\u20ac"}) {
                            same("runtime text " + text + " " + n + " " + at, start, cs,
                                    (s, CS) -> Cobol.move(text, x(s, at, 14).ref(1, Integer.valueOf(n)), CS),
                                    (s, CS) -> putPadded(x(s, at, 14).ref(1, Integer.valueOf(n)), text.getBytes(CS), CS));
                        }
                    }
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
                same("number zeros", start, cs, (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, z(s, 8, 5, 2, false), CS),
                        (s, CS) -> z(s, 8, 5, 2, false).putRaw("0".repeat(5).getBytes(CS)));
                for (boolean lead : new boolean[] {false, true}) {
                    String zeros = lead ? "+0000" : "0000+";
                    same("separate zeros " + zeros, start, cs,
                            (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 8, 4, 0, true, lead, true), CS),
                            (s, CS) -> Field.zoned(s, 8, 4, 0, true, lead, true).putRaw(zeros.getBytes(CS)));
                    same("unsigned separate zeros " + lead, start, cs,
                            (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 8, 4, 0, false, lead, true), CS),
                            (s, CS) -> Field.zoned(s, 8, 4, 0, false, lead, true).putRaw("0".repeat(4).getBytes(CS)));
                }
                same("number spaces", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.SPACES, Field.zoned(s, 8, 4, 0, true, true, true), CS),
                        (s, CS) -> Field.zoned(s, 8, 4, 0, true, true, true).putRaw(" ".repeat(5).getBytes(CS)));
                same("number low", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.LOW_VALUES, z(s, 8, 4, 0, true), CS),
                        (s, CS) -> z(s, 8, 4, 0, true).putRaw(new byte[4]));
                same("view copy", start, cs, (s, CS) -> Cobol.move(v(s, 0, 4), v(s, 20, 4), CS),
                        (s, CS) -> v(s, 20, 4).putRaw(v(s, 0, 4).raw()));
                for (String text : new String[] {"", "A", "ABCD", "ABCDEFGH", "ab\u00e9\u20ac", "\u00ff\u0100z"}) {
                    same("text " + text, start, cs, (s, CS) -> Cobol.move(text, v(s, 16, 4), CS),
                            (s, CS) -> v(s, 16, 4).putRaw(Cobol.fixedBytes(text, 4, CS)));
                    same("text group " + text, start, cs, (s, CS) -> Cobol.move(text, Field.group(s, 8, 6), CS),
                            (s, CS) -> Field.group(s, 8, 6).putRaw(Cobol.fixedBytes(text, 6, CS)));
                    same("text alphabetic " + text, start, cs,
                            (s, CS) -> Cobol.move(text, Field.alphabetic(s, 8, 6, false), CS),
                            (s, CS) -> Field.alphabetic(s, 8, 6, false).putRaw(Cobol.fixedBytes(text, 6, CS)));
                    same("text subscript " + text, start, cs, (s, CS) -> Cobol.move(text, x(s, 8, 4).at(2, 4), CS),
                            (s, CS) -> x(s, 8, 4).at(2, 4).putRaw(Cobol.fixedBytes(text, 4, CS)));
                    same("text refmod " + text, start, cs,
                            (s, CS) -> Cobol.move(text, x(s, 8, 12).ref(3, Integer.valueOf(5)), CS),
                            (s, CS) -> x(s, 8, 12).ref(3, Integer.valueOf(5)).putRaw(Cobol.fixedBytes(text, 5, CS)));
                    same("text numeric refmod " + text, start, cs,
                            (s, CS) -> Cobol.move(text, Field.zoned(s, 8, 8, 0, false, false, false)
                                    .ref(3, Integer.valueOf(4)), CS),
                            (s, CS) -> Field.zoned(s, 8, 8, 0, false, false, false).ref(3, Integer.valueOf(4))
                                    .putRaw(Cobol.fixedBytes(text, 4, CS)));
                    same("text wide " + text, start, cs, (s, CS) -> Cobol.move(text, x(s, 8, 12), CS),
                            (s, CS) -> x(s, 8, 12).putRaw(Cobol.fixedBytes(text, 12, CS)));
                }
                same("spaces", start, cs, (s, CS) -> Cobol.moveFigurative(Figurative.SPACES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(" ".repeat(4).getBytes(CS)));
                same("zeros", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.group(s, 8, 4), CS),
                        (s, CS) -> Field.group(s, 8, 4).putRaw("0".repeat(4).getBytes(CS)));
                same("low", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.LOW_VALUES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(new byte[4]));
                same("shorter into left-aligned", start, cs,
                        (s, CS) -> Cobol.move(x(s, 0, 4), x(s, 8, 12), CS),
                        (s, CS) -> x(s, 8, 12).putRaw(spacePadded(x(s, 0, 4).raw(), 12, CS)));
                same("shorter group", start, cs,
                        (s, CS) -> Cobol.move(Field.group(s, 0, 2), Field.group(s, 8, 6), CS),
                        (s, CS) -> Field.group(s, 8, 6).putRaw(spacePadded(Field.group(s, 0, 2).raw(), 6, CS)));
                for (int at : new int[] {0, 1, 3}) {
                    same("shorter overlap", start, cs, (s, CS) -> Cobol.move(x(s, 2, 4), x(s, at, 8), CS),
                            (s, CS) -> x(s, at, 8).putRaw(spacePadded(x(s, 2, 4).raw(), 8, CS)));
                }
                same("high", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.HIGH_VALUES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(highValues(4)));
                same("quotes", start, cs,
                        (s, CS) -> Cobol.moveFigurative(Figurative.QUOTES, x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw("\\\"".repeat(4).getBytes(CS)));
                same("wider into left-aligned", start, cs,
                        (s, CS) -> Cobol.move(x(s, 0, 8), x(s, 12, 4), CS),
                        (s, CS) -> x(s, 12, 4).putRaw(x(s, 0, 8).raw()));
                same("wider overlap", start, cs,
                        (s, CS) -> Cobol.move(x(s, 2, 8), x(s, 4, 4), CS),
                        (s, CS) -> x(s, 4, 4).putRaw(x(s, 2, 8).raw()));
                same("lit equal", start, cs,
                        (s, CS) -> Cobol.move("ABCD", x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw("ABCD".getBytes(CS)));
                same("lit short left", start, cs,
                        (s, CS) -> Cobol.move("AB", x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw("AB  ".getBytes(CS)));
                same("lit short right", start, cs,
                        (s, CS) -> Cobol.move("AB", Field.alphanumeric(s, 8, 4, true), CS),
                        (s, CS) -> Field.alphanumeric(s, 8, 4, true).putRaw("  AB".getBytes(CS)));
                same("lit long left", start, cs,
                        (s, CS) -> Cobol.move("ABCDEF", x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw("ABCD".getBytes(CS)));
                same("lit long right", start, cs,
                        (s, CS) -> Cobol.move("ABCDEF", Field.alphanumeric(s, 8, 4, true), CS),
                        (s, CS) -> Field.alphanumeric(s, 8, 4, true).putRaw("CDEF".getBytes(CS)));
                same("lit long into ref of justified", start, cs,
                        (s, CS) -> Cobol.move("ABCDEF", Field.alphanumeric(s, 8, 4, true).ref(1, Integer.valueOf(2)), CS),
                        (s, CS) -> Field.alphanumeric(s, 8, 4, true).ref(1, Integer.valueOf(2)).putRaw("AB".getBytes(CS)));
                same("lit empty", start, cs,
                        (s, CS) -> Cobol.move("", x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(" ".repeat(4).getBytes(CS)));
                same("lit group", start, cs,
                        (s, CS) -> Cobol.move("XY", Field.group(s, 8, 24), CS),
                        (s, CS) -> Field.group(s, 8, 24).putRaw(("XY" + " ".repeat(22)).getBytes(CS)));
                for (String digits : new String[] {"0", "5", "0000", "1234", "123456"}) {
                    String four = ("0000" + digits).substring(digits.length());
                    same("lit number " + digits, start, cs, (s, CS) -> Cobol.move(digits, z(s, 8, 4, 0, false), CS),
                            (s, CS) -> z(s, 8, 4, 0, false).putRaw(four.getBytes(CS)));
                    String scaled = ("000" + digits).substring(digits.length()) + "00";
                    same("lit scaled " + digits, start, cs, (s, CS) -> Cobol.move(digits, z(s, 8, 5, 2, false), CS),
                            (s, CS) -> z(s, 8, 5, 2, false).putRaw(scaled.getBytes(CS)));
                }
                same("constant scaled", start, cs,
                        (s, CS) -> Cobol.move(new BigDecimal("12.567"), z(s, 8, 5, 2, false), CS),
                        (s, CS) -> z(s, 8, 5, 2, false).putRaw("01256".getBytes(CS)));
                same("constant integer", start, cs,
                        (s, CS) -> Cobol.move(new BigDecimal("12.5"), z(s, 8, 4, 0, false), CS),
                        (s, CS) -> z(s, 8, 4, 0, false).putRaw("0012".getBytes(CS)));
                for (boolean lead : new boolean[] {false, true}) {
                    for (boolean separate : new boolean[] {false, true}) {
                        String twelve = separate ? (lead ? "+0012" : "0012+") : (lead ? "{012" : "001B");
                        String nil = separate ? (lead ? "+0000" : "0000+") : (lead ? "{000" : "000{");
                        String scaled = separate ? (lead ? "+01250" : "01250+") : (lead ? "{1250" : "0125{");
                        same("signed literal " + twelve, start, cs,
                                (s, CS) -> Cobol.move("12", Field.zoned(s, 8, 4, 0, true, lead, separate), CS),
                                (s, CS) -> Field.zoned(s, 8, 4, 0, true, lead, separate).putRaw(twelve.getBytes(CS)));
                        same("signed constant " + nil, start, cs,
                                (s, CS) -> Cobol.move(BigDecimal.valueOf(0), Field.zoned(s, 8, 4, 0, true, lead, separate), CS),
                                (s, CS) -> Field.zoned(s, 8, 4, 0, true, lead, separate).putRaw(nil.getBytes(CS)));
                        same("signed scaled " + scaled, start, cs,
                                (s, CS) -> Cobol.move(new BigDecimal("12.5"), Field.zoned(s, 8, 5, 2, true, lead, separate), CS),
                                (s, CS) -> Field.zoned(s, 8, 5, 2, true, lead, separate).putRaw(scaled.getBytes(CS)));
                        same("signed zeros " + nil, start, cs,
                                (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 8, 4, 0, true, lead, separate), CS),
                                (s, CS) -> Field.zoned(s, 8, 4, 0, true, lead, separate).putRaw(nil.getBytes(CS)));
                    }
                }
                for (int digits = 1; digits <= 18; digits++) {
                    for (boolean signed : new boolean[] {false, true}) {
                        int d = digits;
                        int width = digits / 2 + 1;
                        same("packed zeros " + digits + signed, start, cs,
                                (s, CS) -> Cobol.moveFigurative(Figurative.ZEROS, Field.packed(s, 8, d, 0, signed), CS),
                                (s, CS) -> Field.packed(s, 8, d, 0, signed).putRaw(
                                        packedZero(width, signed ? 0x0C : 0x0F)));
                        for (boolean comp5 : new boolean[] {false, true}) {
                            int size = digits <= 4 ? 2 : digits <= 9 ? 4 : 8;
                            same("binary zeros " + digits + signed + comp5, start, cs,
                                    (s, CS) -> Cobol.moveFigurative(
                                            Figurative.ZEROS, Field.binary(s, 8, d, 0, signed, comp5), CS),
                                    (s, CS) -> Field.binary(s, 8, d, 0, signed, comp5).putRaw(new byte[size]));
                        }
                    }
                }
                for (boolean signed : new boolean[] {false, true}) {
                    for (boolean separate : new boolean[] {false, true}) {
                        Storage from = Storage.of(start.clone());
                        Storage a = Storage.of(new byte[SIZE]);
                        Storage b = Storage.of(new byte[SIZE]);
                        Cobol.move(Field.zoned(from, 0, 6, 2, signed, false, separate),
                                Field.zoned(a, 8, 6, 2, signed, false, separate), cs);
                        Field.zoned(b, 8, 6, 2, signed, false, separate)
                                .putRaw(Field.zoned(from, 0, 6, 2, signed, false, separate).raw());
                        if (!Arrays.equals(a.bytes, b.bytes)) {
                            System.out.println("like numbers " + signed + separate + " differ under " + cs);
                            System.exit(1);
                        }
                    }
                }
                same("number into alnum", start, cs, (s, CS) -> Cobol.move(z(s, 0, 4, 0, false), x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(z(s, 0, 4, 0, false).raw()));
                same("number into shorter", start, cs, (s, CS) -> Cobol.move(z(s, 0, 8, 0, false), x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(z(s, 0, 8, 0, false).raw()));
                same("number into wider", start, cs, (s, CS) -> Cobol.move(z(s, 0, 4, 0, false), x(s, 8, 8), CS),
                        (s, CS) -> x(s, 8, 8).putRaw(spacePadded(z(s, 0, 4, 0, false).raw(), 8, CS)));
                same("signed into group", start, cs,
                        (s, CS) -> Cobol.move(z(s, 0, 4, 0, true), Field.group(s, 8, 4), CS),
                        (s, CS) -> Field.group(s, 8, 4).putRaw(z(s, 0, 4, 0, true).raw()));
                same("scaled into group", start, cs,
                        (s, CS) -> Cobol.move(z(s, 0, 5, 2, false), Field.group(s, 8, 8), CS),
                        (s, CS) -> Field.group(s, 8, 8).putRaw(spacePadded(z(s, 0, 5, 2, false).raw(), 8, CS)));
                same("edited into alnum", start, cs,
                        (s, CS) -> Cobol.move(Field.numericEdited(s, 0, 4, "ZZZ9", false), x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(Field.numericEdited(s, 0, 4, "ZZZ9", false).raw()));
                same("alnum edited into alnum", start, cs,
                        (s, CS) -> Cobol.move(Field.alphanumericEdited(s, 0, 4, "XXBX"), x(s, 8, 4), CS),
                        (s, CS) -> x(s, 8, 4).putRaw(Field.alphanumericEdited(s, 0, 4, "XXBX").raw()));
                for (int n : new int[] {0, 1, 3, 4, 5, 12}) {
                    for (int at : new int[] {0, 2, 8}) {
                        same("justified width " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(x(s, 2, 14).ref(1, Integer.valueOf(n)),
                                        Field.alphanumeric(s, at, 4, true), CS),
                                (s, CS) -> Field.alphanumeric(s, at, 4, true).putRaw(
                                        rightJustified(x(s, 2, 14).ref(1, Integer.valueOf(n)).raw(), 4, CS)));
                        same("justified group " + n + " " + at, start, cs,
                                (s, CS) -> Cobol.move(Field.group(s, 2, 14).ref(1, Integer.valueOf(n)),
                                        Field.alphanumeric(s, at, 6, true), CS),
                                (s, CS) -> Field.alphanumeric(s, at, 6, true).putRaw(
                                        rightJustified(Field.group(s, 2, 14).ref(1, Integer.valueOf(n)).raw(), 6, CS)));
                    }
                }
                for (int at : new int[] {0, 4, 8}) {
                    same("justified wider " + at, start, cs,
                            (s, CS) -> Cobol.move(x(s, 2, 12), Field.alphanumeric(s, at, 4, true), CS),
                            (s, CS) -> Field.alphanumeric(s, at, 4, true).putRaw(
                                    rightJustified(x(s, 2, 12).raw(), 4, CS)));
                    same("justified narrower " + at, start, cs,
                            (s, CS) -> Cobol.move(x(s, 2, 2), Field.alphanumeric(s, at, 8, true), CS),
                            (s, CS) -> Field.alphanumeric(s, at, 8, true).putRaw(
                                    rightJustified(x(s, 2, 2).raw(), 8, CS)));
                }
                same("lit right long pad", start, cs,
                        (s, CS) -> Cobol.move("XY", Field.alphanumeric(s, 8, 24, true), CS),
                        (s, CS) -> Field.alphanumeric(s, 8, 24, true).putRaw((" ".repeat(22) + "XY").getBytes(CS)));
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
    padded = I._SPACE_PADDED_HELPER.replace("int width)", "int width, Charset CS)")  # a service's CS is a field
    put = I._PUT_PADDED_HELPER.replace("byte[] sender)", "byte[] sender, Charset CS)")
    put = put.replace("to.length())", "to.length(), CS)")
    right = I._RIGHT_JUSTIFIED_HELPER.replace("int width)", "int width, Charset CS)")
    harness = HARNESS.replace("__HELPERS__", padded + put + right + I._HIGH_VALUES_HELPER + I._PACKED_ZERO_HELPER)
    (tmp_path / "Diff.java").write_text(harness, encoding="utf-8")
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
