"""#11689: under ``--idiomatic`` an ordering against a literal, SPACES, LOW-VALUES, ZEROS or another PIC X item is
``compareUnsigned`` of the bytes, and a literal longer than its item only by spaces is still an ``equals``. So is a comparison with a lifted ``PIC X`` item of one width. (In)equality
with a ``Cobol.hex`` constant of the operand's width is ``Arrays.equals`` of the bytes.
A shorter or longer constant, and an ordering against one, pad the shorter side with spaces."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
from gitgalaxy.tools.cobol_to_java.det import program as P

DECLS = """    private final Field f1_A = Field.alphanumeric(s_A, 0, 4, false);
    private final Field f2_N = Field.zoned(s_N, 0, 4, 0, false, false, false);
    private final Field f3_G = Field.group(s_G, 0, 4);
    private final Field f5_J = Field.alphanumeric(s_J, 0, 4, true);
    private final Field f6_B = Field.alphanumeric(s_B, 0, 1, false);
    private final Field f7_L = Field.alphanumeric(s_L, 0, 10, false);

    private Field pack_f3_G() {
        return f3_G;
    }

"""


def _rewrite(expr: str) -> tuple[str, int]:
    out, count = IDIOM.plain_ordering(f"{DECLS}        if ({expr}) {{\n")
    out = out.split("\n    /**")[0].rstrip("\n") + "\n"  # without the padding helper
    return out.removeprefix(f"{DECLS}        if (").removesuffix(") {\n"), count


@pytest.mark.parametrize("op", ["<", ">", "<=", ">="])
@pytest.mark.parametrize(
    ("operand", "width"),
    [
        ("f1_A", 4),
        ("f2_N", 4),
        ("f3_G", 4),
        ("pack_f3_G()", 4),
        ("f6_B", 1),
        ("f1_A.at(Cobol.num(f2_N, CS).intValue(), 4)", 4),
        ("f1_A.ref(2, Integer.valueOf(2))", 2),
        ("f1_A.ref(3, null)", 2),
        ("f7_L.at(i, 80).ref(j, Integer.valueOf(1))", 1),
    ],
)
def test_ordering_against_a_literal_compares_the_bytes(operand: str, width: int, op: str) -> None:
    text = "1".ljust(width)
    assert _rewrite(f'Cobol.compare({operand}, "1", CS) {op} 0') == (
        f'java.util.Arrays.compareUnsigned({operand}.raw(), "{text}".getBytes(CS)) {op} 0',
        1,
    )


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Cobol.compareFigurative(f1_A, Figurative.SPACES, CS) > 0", '(f1_A.raw(), " ".repeat(4).getBytes(CS)) > 0'),
        ("Cobol.compareFigurative(f6_B, Figurative.SPACES, CS) > 0", '(f6_B.raw(), " ".getBytes(CS)) > 0'),
        ("Cobol.compareFigurative(f3_G, Figurative.LOW_VALUES, CS) > 0", "(f3_G.raw(), new byte[4]) > 0"),
        ("Cobol.compareFigurative(f1_A, Figurative.ZEROS, CS) <= 0", '(f1_A.raw(), "0".repeat(4).getBytes(CS)) <= 0'),
        ("Cobol.compare(f1_A, f5_J, CS) >= 0", "(f1_A.raw(), f5_J.raw()) >= 0"),
        (
            "Cobol.compare(f1_A, f7_L.ref(1, Integer.valueOf(4)), CS) < 0",
            "(f1_A.raw(), f7_L.ref(1, Integer.valueOf(4)).raw()) < 0",
        ),
        ('Cobol.compare(f6_B, "1          ", CS) > 0', '(f6_B.raw(), "1".getBytes(CS)) > 0'),
    ],
)
def test_figurative_item_and_space_tailed_orderings(before: str, after: str) -> None:
    assert _rewrite(before) == (f"java.util.Arrays.compareUnsigned{after}", 1)


@pytest.mark.parametrize(
    "expr",
    [
        'Cobol.compare(f1_A, "A", CS, COLLATING) >= 0',  # collating sequence
        "Cobol.compare(f1_A, f5_J, CS, COLLATING) >= 0",
        "Cobol.compareFigurative(f1_A, Figurative.SPACES, CS, COLLATING) > 0",
        'Cobol.compare(f9_X, "A", CS) > 0',  # no declaration seen
        'Cobol.compare(f1_A.ref(1, Integer.valueOf(n)), "A", CS) > 0',  # variable length
        'Cobol.compare(f1_A, "ABCDE", CS) > 0',  # longer than the item by more than spaces
        "Cobol.compare(f1_A, DC_1, CS) > 0",  # a numeric comparison
        "Cobol.compare(f1_A, f6_B, CS) > 0",  # unequal widths
        "Cobol.compare(f1_A, f3_G, CS) > 0",  # a group, not two PIC X items
        "Cobol.compare(f2_N, f1_A, CS) > 0",  # a number
        "Cobol.compareFigurative(f2_N, Figurative.ZEROS, CS) > 0",  # by value
        "Cobol.compareFigurative(f1_A, Figurative.HIGH_VALUES, CS) < 0",
        "Cobol.compareFigurative(f1_A, Figurative.QUOTES, CS) > 0",
        'Cobol.compare(f1_A, "A", CS) == 0',  # equality belongs to the other passes
    ],
)
def test_everything_else_keeps_the_runtime(expr: str) -> None:
    assert _rewrite(expr) == (expr, 0)


def test_comments_are_kept() -> None:
    comment = f'{DECLS}        // Cobol.compare(f1_A, "A", CS) > 0\n'
    assert IDIOM.plain_ordering(comment) == (comment, 0)


def test_a_literal_longer_only_by_spaces_is_equals() -> None:
    before = f'{DECLS}        if (Cobol.compare(f1_A, "Mr    ", CS) != 0) {{\n'
    after = f'{DECLS}        if (!Cobol.text(f1_A, CS).equals("Mr  ")) {{\n'
    assert IDIOM.plain_literal_equality(before) == (after, 1)


def _equality(expr: str) -> tuple[str, int]:
    out, count = IDIOM.plain_literal_equality(f"{DECLS}        if ({expr}) {{\n")
    out = out.split("\n    /**")[0].rstrip("\n") + "\n"  # without the padding helper
    return out.removeprefix(f"{DECLS}        if (").removesuffix(") {\n"), count


def _hex(data: bytes) -> str:
    return G.Gen.hex_text(data)


@pytest.mark.parametrize(("op", "negation"), [("==", ""), ("!=", "!")])
@pytest.mark.parametrize(
    ("operand", "width"),
    [
        ("f1_A", 4),
        ("f2_N", 4),
        ("pack_f3_G()", 4),
        ("f6_B", 1),
        ("f1_A.at(i, 4)", 4),
        ("f7_L.ref(3, Integer.valueOf(1))", 1),
    ],
)
def test_equality_with_a_hex_constant_compares_the_bytes(operand: str, width: int, op: str, negation: str) -> None:
    constant = _hex(b"\x00\x03\xc9Y"[:width])
    assert _equality(f"Cobol.compare({operand}, {constant}, CS) {op} 0") == (
        f"{negation}java.util.Arrays.equals({operand}.raw(), {constant}.getBytes(CS))",
        1,
    )


# quote, backslash, an octal escape before a digit, control bytes, both ends of the range
@pytest.mark.parametrize("data", [b'"\\"\\', b"\x001\n7", b"\x00\x7f\x80\xff", b"\\000", b"a, )"])
def test_hex_escapes_count_one_byte_each(data: bytes) -> None:
    out, count = _equality(f"Cobol.compare(f1_A, {_hex(data)}, CS) == 0")
    assert (count, out.startswith("java.util.Arrays.equals(f1_A.raw(), ")) == (1, True)


@pytest.mark.parametrize(
    "expr",
    [
        f"Cobol.compare(f9_X, {_hex(b'abcd')}, CS) == 0",  # no declaration seen
        f"Cobol.compare(f1_A, {_hex(b'abcd')}, CS, COLLATING) == 0",
        f"Cobol.compare(f1_A, {_hex(b'abcd')}, CS, COLLATING) > 0",
        f"Cobol.compare(f9_X, {_hex(b'abc')}, CS) > 0",
        f"Cobol.compare(f1_A, {G.Gen.hex_text(b'ab', pad=2)}, CS) == 0",  # not the constant alone
    ],
)
def test_other_hex_comparisons_keep_the_runtime(expr: str) -> None:
    assert _equality(expr) == (expr, 0)
    assert _rewrite(expr) == (expr, 0)


# the constant's bytes, then the two sides of an operand of four bytes: the shorter one padded
HEX_SIDES = [
    (b"abc", "{op}.raw()", '({c} + " ").getBytes(CS)'),
    (b"a", "{op}.raw()", '({c} + " ".repeat(3)).getBytes(CS)'),
    (b"abcd", "{op}.raw()", "{c}.getBytes(CS)"),
    (b"abcde", "spacePadded({op}.raw(), 5)", "{c}.getBytes(CS)"),
    (b"abcd  ", "spacePadded({op}.raw(), 6)", "{c}.getBytes(CS)"),
]
OPERANDS = ["f1_A", "f2_N", "pack_f3_G()", "f1_A.at(i, 4)", "f7_L.ref(7, null)"]


@pytest.mark.parametrize("operand", OPERANDS)
@pytest.mark.parametrize(("data", "left", "right"), HEX_SIDES)
def test_a_hex_constant_of_any_width_compares_padded_bytes(operand: str, data: bytes, left: str, right: str) -> None:
    constant = _hex(data)
    sides = f"{left.format(op=operand)}, {right.format(c=constant)}"
    for op, negation in (("==", ""), ("!=", "!")):
        assert _equality(f"Cobol.compare({operand}, {constant}, CS) {op} 0") == (
            f"{negation}java.util.Arrays.equals({sides})",
            1,
        )
    for op in ("<", ">", "<=", ">="):
        assert _rewrite(f"Cobol.compare({operand}, {constant}, CS) {op} 0") == (
            f"java.util.Arrays.compareUnsigned({sides}) {op} 0",
            1,
        )


@pytest.mark.parametrize(("rewrite", "op"), [(IDIOM.plain_literal_equality, "=="), (IDIOM.plain_ordering, "<")])
def test_the_padding_helper_is_added_once_and_only_when_used(rewrite, op: str) -> None:
    def port(*constants: bytes) -> str:
        tests = "".join(f"        if (Cobol.compare(f1_A, {_hex(c)}, CS) {op} 0) {{\n" for c in constants)
        return f"public class S {{\n{DECLS}{tests}}}\n"

    assert "static byte[] spacePadded(" not in rewrite(port(b"ab", b"abcd"))[0]
    out, count = rewrite(port(b"abcde", b"abcdef"))
    assert (count, out.count("static byte[] spacePadded(")) == (2, 1)


@pytest.mark.parametrize(
    ("data", "item", "constant"),
    [
        (b"abc", "s4_A", '({c} + " ")'),
        (b"abcd", "s4_A", "{c}"),
        (b"abcde", '(s4_A + " ")', "{c}"),
        (b"abcdef", '(s4_A + " ".repeat(2))', "{c}"),
    ],
)
def test_a_lifted_item_and_a_hex_constant_pad_the_shorter_string(data: bytes, item: str, constant: str) -> None:
    c = _hex(data)
    right = constant.format(c=c)
    for op, negation in (("==", ""), ("!=", "!")):
        assert _lifted(f"Cobol.compareText(s4_A, {c}, CS) {op} 0") == (f"{negation}{item}.equals({right})", 1)
    for op in ("<", ">", "<=", ">="):
        assert _lifted(f"Cobol.compareText(s4_A, {c}, CS) {op} 0") == (
            f"java.util.Arrays.compareUnsigned({item}.getBytes(CS), {right}.getBytes(CS)) {op} 0",
            1,
        )


def test_a_case_result_pads_against_a_hex_constant_and_a_trimmed_one_keeps_the_runtime() -> None:
    constant = _hex(b"ab")
    assert _lifted(f"Cobol.compareText(Funcs.upperCase(s4_A), {constant}) == 0") == (
        f'Funcs.upperCase(s4_A).equals(({constant} + " ".repeat(2)))',
        1,
    )
    for expr in (
        f"Cobol.compareText(Funcs.trim(s4_A), {constant}) == 0",
        f"Cobol.compareText(Funcs.upperCase(s4_A), {constant}) > 0",
    ):
        assert _lifted(expr) == (expr, 0)


def test_a_commented_hex_equality_is_kept() -> None:
    comment = f"{DECLS}        // Cobol.compare(f1_A, {_hex(b'abcd')}, CS) == 0\n"
    assert IDIOM.plain_literal_equality(comment) == (comment, 0)


LIFTED = """    private String s4_A;  // WS-A PIC X(4)
    private String s4_B;  // WS-B PIC XXXX
    private String s2_C;  // WS-C PIC X(02)
    private String s4_D;  // WS-D PIC A(4)
    private String s4_E;  // WS-E PIC X(4)
    private BigDecimal s4_E;  // WS-E PIC 9(4)
"""


def _lifted(expr: str) -> tuple[str, int]:
    java = f"{DECLS}{LIFTED}        if ({expr}) {{\n"
    out, count = IDIOM.plain_lifted_compare(java, IDIOM.lifted_text_widths(java))
    return out.removeprefix(f"{DECLS}{LIFTED}        if (").removesuffix(") {\n"), count


def test_a_lifted_item_equals_a_hex_constant_of_its_width() -> None:
    constant = _hex(b"\x00\x03\xc9Y")
    assert _lifted(f"Cobol.compareText(s4_A, {constant}, CS) != 0") == (f"!s4_A.equals({constant})", 1)
    assert _lifted(f"Cobol.compareText(s2_C, {constant}, CS) == 0") == (
        f'(s2_C + " ".repeat(2)).equals({constant})',
        1,
    )
    unknown = f"Cobol.compareText(s9_X, {constant}, CS) == 0"
    assert _lifted(unknown) == (unknown, 0)


def test_only_a_pic_x_string_has_a_width() -> None:
    assert IDIOM.lifted_text_widths(LIFTED) == {"s4_A": 4, "s4_B": 4, "s2_C": 2}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Cobol.compareText(s4_A, s4_B, CS) == 0", "s4_A.equals(s4_B)"),
        ("Cobol.compareText(s4_A, s4_B, CS) != 0", "!s4_A.equals(s4_B)"),
        ('Cobol.compareText(s4_A, "AB    ", CS) != 0', '!s4_A.equals("AB  ")'),
        (
            "Cobol.compareText(s4_A, s4_B, CS) >= 0",
            "java.util.Arrays.compareUnsigned(s4_A.getBytes(CS), s4_B.getBytes(CS)) >= 0",
        ),
        (
            'Cobol.compareText(s4_A, "1", CS) < 0',
            'java.util.Arrays.compareUnsigned(s4_A.getBytes(CS), "1   ".getBytes(CS)) < 0',
        ),
        ("Cobol.compare(f1_A, s4_A, CS) == 0", "Cobol.text(f1_A, CS).equals(s4_A)"),
        ("Cobol.compare(f1_A, s4_A, CS) != 0", "!Cobol.text(f1_A, CS).equals(s4_A)"),
        (
            "Cobol.compare(f7_L.ref(1, Integer.valueOf(4)), s4_A, CS) <= 0",
            "java.util.Arrays.compareUnsigned(f7_L.ref(1, Integer.valueOf(4)).raw(), s4_A.getBytes(CS)) <= 0",
        ),
    ],
)
def test_a_comparison_with_a_lifted_item_is_plain(before: str, after: str) -> None:
    assert _lifted(before) == (after, 1)


@pytest.mark.parametrize(
    "expr",
    [
        "Cobol.compareText(s4_A, s2_C, CS) == 0",  # unequal widths
        'Cobol.compareText(s4_A, "ABCDE", CS) != 0',  # longer by more than spaces
        "Cobol.compareText(s4_A, s4_D, CS) == 0",  # not PIC X
        "Cobol.compareText(s4_A, s4_E, CS) == 0",  # a name with two types
        "Cobol.compareText(s4_A, s9_X, CS) == 0",  # no declaration seen
        "Cobol.compareText(Funcs.reverse(s4_A), s4_B, CS) == 0",  # a function's result
        "Cobol.compareText(s4_A, s4_B, CS, COLLATING) == 0",
        "Cobol.compare(f1_A, s4_A, CS, COLLATING) >= 0",
        "Cobol.compare(f1_A, s2_C, CS) >= 0",  # unequal widths
        "Cobol.compare(f2_N, s4_A, CS) == 0",  # a number
        "Cobol.compare(f3_G, s4_A, CS) == 0",  # a group
    ],
)
def test_other_lifted_comparisons_keep_the_runtime(expr: str) -> None:
    assert _lifted(expr) == (expr, 0)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            "Cobol.compareText(Funcs.upperCase(s4_A), Funcs.upperCase(s4_B)) == 0",
            "Funcs.upperCase(s4_A).equals(Funcs.upperCase(s4_B))",
        ),
        (
            "Cobol.compareText(Funcs.lowerCase(Cobol.text(f1_A, CS)), Funcs.lowerCase(s4_A)) != 0",
            "!Funcs.lowerCase(Cobol.text(f1_A, CS)).equals(Funcs.lowerCase(s4_A))",
        ),
        (
            "Cobol.compareText(Funcs.upperCase(Funcs.trim(s4_A)), Funcs.upperCase(Funcs.trim(s2_C))) == 0",
            "Funcs.upperCase(Funcs.trim(s4_A)).equals(Funcs.upperCase(Funcs.trim(s2_C)))",
        ),
        ('Cobol.compareText(Funcs.trim(s4_A), "Y") == 0', 'Funcs.trim(s4_A).equals("Y")'),
        ('Cobol.compareText(Funcs.upperCase(s4_A), "Y") == 0', 'Funcs.upperCase(s4_A).equals("Y   ")'),
        # one width against a trimmed text, either order
        ("Cobol.compareText(Funcs.trim(s4_A), s4_B, CS) == 0", 'String.format("%-4s", Funcs.trim(s4_A)).equals(s4_B)'),
        (
            "Cobol.compareText(s2_C, Funcs.trim(Cobol.text(f1_A, CS)), CS) == 0",
            's2_C.equals(String.format("%-2s", Funcs.trim(Cobol.text(f1_A, CS))))',
        ),
        (
            "Cobol.compareText(Funcs.trim(s2_C), s4_A, CS) != 0",
            '!String.format("%-4s", Funcs.trim(s2_C)).equals(s4_A)',
        ),
        (
            "Cobol.compareText(Cobol.text(f6_B, CS), Funcs.upperCase(Funcs.trim(s4_A))) != 0",
            '!Cobol.text(f6_B, CS).equals(String.format("%-1s", Funcs.upperCase(Funcs.trim(s4_A))))',
        ),
        (
            "Cobol.compareText(Funcs.trim(s4_A), Cobol.text(pack_f3_G(), CS)) == 0",
            'String.format("%-4s", Funcs.trim(s4_A)).equals(Cobol.text(pack_f3_G(), CS))',
        ),
        (
            "Cobol.compareText(Funcs.lowerCase(s4_A), Funcs.trim(s4_B)) == 0",
            'Funcs.lowerCase(s4_A).equals(String.format("%-4s", Funcs.trim(s4_B)))',
        ),
    ],
)
def test_equality_of_function_results_is_plain(before: str, after: str) -> None:
    assert _lifted(before) == (after, 1)


@pytest.mark.parametrize(
    "expr",
    [
        "Cobol.compareText(Cobol.text(f1_A, CS), Funcs.trimLeading(s4_A)) == 0",  # may end in spaces
        "Cobol.compareText(s9_X, Funcs.trim(s4_A)) == 0",  # no width for the other side
        "Cobol.compareText(Funcs.trim(s4_A), s4_B, CS, COLLATING) == 0",
        "Cobol.compareText(Funcs.upperCase(s4_A), Funcs.upperCase(s2_C)) == 0",  # unequal widths
        "Cobol.compareText(Funcs.trimLeading(s4_A), Funcs.trimLeading(s4_B)) == 0",  # may end in spaces
        'Cobol.compareText(Funcs.trim(s4_A), "Y ") == 0',  # a literal ending in a space
        "Cobol.compareText(Funcs.upperCase(pack_x()), Funcs.upperCase(pack_y())) == 0",  # unknown widths
        "Cobol.compareText(Funcs.reverse(s4_A), Funcs.reverse(s4_B)) == 0",
        "Cobol.compareText(Funcs.upperCase(s4_A), Funcs.upperCase(s4_B)) > 0",  # no ordering site
    ],
)
def test_other_function_results_keep_the_runtime(expr: str) -> None:
    assert _lifted(expr) == (expr, 0)


def test_a_group_helper_has_its_group_width() -> None:
    java = """    private final Field gNew = Field.group(s_WS, 0, 59);
    private final Field gOld = Field.group(s_WS, 59, 59);
    private Field pack_new() {
        return gNew;
    }
    private Field pack_old() {
        return gOld;
    }
        if (Cobol.compareText(Funcs.upperCase(Cobol.text(pack_new(), CS)), Cobol.text(pack_old(), CS)) == 0) {
"""
    out, count = IDIOM.plain_lifted_compare(java, {})
    assert count == 1
    assert "if (Funcs.upperCase(Cobol.text(pack_new(), CS)).equals(Cobol.text(pack_old(), CS))) {" in out


def test_a_comment_keeps_its_lifted_comparison() -> None:
    java = f"{LIFTED}        // Cobol.compareText(s4_A, s4_B, CS) == 0\n"
    assert IDIOM.plain_lifted_compare(java, IDIOM.lifted_text_widths(java)) == (java, 0)


def test_a_promoted_local_keeps_the_width_read_before() -> None:
    java = "        String s4_A = s4_B;\n        if (Cobol.compareText(s4_A, s4_B, CS) == 0) {\n"
    out, count = IDIOM.plain_lifted_compare(java, {"s4_A": 4, "s4_B": 4})
    assert (count, "if (s4_A.equals(s4_B)) {" in out) == (1, True)


COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. ORDERS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-MONTH    PIC X(2) VALUE "01".
       01 WS-LIMIT    PIC X(2) VALUE "12".
       01 WS-OUT      PIC X VALUE SPACE.
       PROCEDURE DIVISION.
       MAIN-PARA.
           IF WS-MONTH > "12" MOVE "1" TO WS-OUT END-IF
           IF WS-MONTH > SPACES MOVE "2" TO WS-OUT END-IF
           IF WS-MONTH < WS-LIMIT MOVE "3" TO WS-OUT END-IF
           IF WS-MONTH(2:1) >= "1" MOVE "4" TO WS-OUT END-IF
           IF WS-MONTH = "12   " MOVE "5" TO WS-OUT END-IF
           GOBACK.
"""


@pytest.mark.parametrize("idiomatic", [False, True])
def test_translation_rewrites_only_in_the_idiomatic_profile(tmp_path: Path, idiomatic: bool) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    source = tmp_path / "ORDERS.cbl"
    source.write_text(COBOL, encoding="utf-8")
    stub = "package com.example.service;\n\npublic class OrdersService {\n}\n"
    res = P.translate(source, [], stub, "com.example", idiomatic=idiomatic)
    assert ("Cobol.compare" in res.java) is not idiomatic
    if idiomatic:
        assert res.stats["idiomatic"]["orderings"] == 4
        assert res.stats["idiomatic"]["literal_equals"] == 1


HARNESS = """import com.example.cobolrt.Cobol;
import com.example.cobolrt.Field;
import com.example.cobolrt.Figurative;
import com.example.cobolrt.Funcs;
import com.example.cobolrt.Storage;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class Diff {
    static Charset CS;
__SPACE_PADDED__
    static void same(int old, int now, String what) {
        if (Integer.signum(old) != Integer.signum(now)) {
            throw new AssertionError(what + ": " + old + " / " + now);
        }
    }

    public static void main(String[] args) {
        for (String name : new String[] {"ISO-8859-1", "IBM037", "IBM1047", "UTF-8"}) {
            Charset cs = Cobol.recordCharset(Charset.forName(name));
            Storage s = new Storage(8);
            Storage t = new Storage(3);
            Field other = Field.alphanumeric(t, 0, 3, false);
            Field[] views = {
                Field.group(s, 0, 3),
                Field.zoned(s, 0, 3, 0, false, false, false),
                Field.zoned(s, 0, 2, 0, true, false, true),
                Field.alphanumeric(s, 0, 8, false).ref(3, 3),
                Field.alphanumeric(s, 0, 8, false).ref(6, null),
                Field.alphanumeric(s, 0, 3, false).at(2, 3),
            };
            for (Field v : views) {
                for (int at = 0; at < s.bytes.length; at++) {
                    for (int b = 0; b < 256; b++) {
                        for (String lit : new String[] {"", "0", "12", "a z", "{}", "0     "}) {
                            String text = (lit + "   ").substring(0, 3);
                            Arrays.fill(s.bytes, (byte) 0);
                            System.arraycopy(text.getBytes(cs), 0, s.bytes, v.offset(), 3);
                            s.bytes[at] = (byte) b;
                            same(Cobol.compare(v, lit, cs), Arrays.compareUnsigned(v.raw(), text.getBytes(cs)),
                                    name + " '" + lit + "' byte " + b + " at " + at);
                        }
                        Arrays.fill(s.bytes, " ".getBytes(cs)[0]);
                        s.bytes[at] = (byte) b;
                        same(Cobol.compareFigurative(v, Figurative.SPACES, cs),
                                Arrays.compareUnsigned(v.raw(), " ".repeat(3).getBytes(cs)), name + " SPACES " + b);
                        same(Cobol.compareFigurative(v, Figurative.LOW_VALUES, cs),
                                Arrays.compareUnsigned(v.raw(), new byte[3]), name + " LOW-VALUES " + b);
                    }
                }
            }
            // a hexadecimal constant: every one-byte change from it (UTF-8 takes only the bytes it decodes)
            for (String latin1 : name.equals("UTF-8") ? new String[] {"\\000\\003Y"}
                    : new String[] {"\\000\\003Y", "\\000\\177\\377"}) {
                String hex = Cobol.hex(latin1, cs);
                for (Field v : views) {
                    for (int at = 0; at < s.bytes.length; at++) {
                        for (int b = 0; b < 256; b++) {
                            Arrays.fill(s.bytes, (byte) 0);
                            System.arraycopy(hex.getBytes(cs), 0, s.bytes, v.offset(), 3);
                            s.bytes[at] = (byte) b;
                            if ((Cobol.compare(v, hex, cs) == 0) != Arrays.equals(v.raw(), hex.getBytes(cs))) {
                                throw new AssertionError(name + " hex byte " + b + " at " + at);
                            }
                        }
                    }
                }
            }
            // a shorter and a longer constant, with a space tail and another one: equality and order
            CS = cs;
            for (String latin1 : new String[] {"", "0", "12", "1  ", "12\\000", "000 ", "000  ", "000A", "\\000\\003Y\\000"}) {
                String hex = Cobol.hex(latin1, cs);
                int size = hex.getBytes(cs).length;
                String shortBy = " ".repeat(Math.max(3 - size, 0));
                for (Field v : views) {
                    for (int at = 0; at < s.bytes.length; at++) {
                        for (int b = 0; b < 256; b++) {
                            Arrays.fill(s.bytes, " ".getBytes(cs)[0]);
                            byte[] start = (hex + shortBy).getBytes(cs);
                            System.arraycopy(start, 0, s.bytes, v.offset(), 3);
                            s.bytes[at] = (byte) b;
                            byte[] left = size > 3 ? spacePadded(v.raw(), size) : v.raw();
                            byte[] right = (hex + shortBy).getBytes(cs);
                            String what = name + " hex '" + latin1 + "' byte " + b + " at " + at;
                            same(Cobol.compare(v, hex, cs), Arrays.compareUnsigned(left, right), what);
                            if ((Cobol.compare(v, hex, cs) == 0) != Arrays.equals(left, right)) {
                                throw new AssertionError("equals " + what);
                            }
                        }
                    }
                }
                // the same for a lifted item of three ASCII characters
                for (String item : new String[] {"   ", "0  ", "000", "001", "12 ", "1  ", "zzz"}) {
                    String padded = item + " ".repeat(Math.max(size - 3, 0));
                    String constant = hex + shortBy;
                    String what = name + " lifted '" + item + "' hex '" + latin1 + "'";
                    same(Cobol.compareText(item, hex, cs),
                            Arrays.compareUnsigned(padded.getBytes(cs), constant.getBytes(cs)), what);
                    if ((Cobol.compareText(item, hex, cs) == 0) != padded.equals(constant)) {
                        throw new AssertionError("equals " + what);
                    }
                }
            }
            // two PIC X items, and ZEROS on one
            Field a = Field.alphanumeric(s, 0, 3, false);
            for (int at = 0; at < 3; at++) {
                for (int x = 0; x < 256; x++) {
                    Arrays.fill(s.bytes, "0".getBytes(cs)[0]);
                    s.bytes[at] = (byte) x;
                    same(Cobol.compareFigurative(a, Figurative.ZEROS, cs),
                            Arrays.compareUnsigned(a.raw(), "0".repeat(3).getBytes(cs)), name + " ZEROS " + x);
                    for (int y = 0; y < 256; y++) {
                        Arrays.fill(t.bytes, "0".getBytes(cs)[0]);
                        t.bytes[at] = (byte) y;
                        same(Cobol.compare(a, other, cs), Arrays.compareUnsigned(a.raw(), other.raw()),
                                name + " items " + x + "," + y);
                    }
                }
            }
            // a lifted item against a field, another item and a literal
            for (int at = 0; at < 3; at++) {
                for (int x = 0; x < 256; x++) {
                    Arrays.fill(s.bytes, "0".getBytes(cs)[0]);
                    String item = Cobol.text(a, cs);
                    s.bytes[at] = (byte) x;
                    String now = Cobol.text(a, cs);
                    same(Cobol.compare(a, item, cs), Arrays.compareUnsigned(a.raw(), item.getBytes(cs)),
                            name + " field/String " + x);
                    same(Cobol.compareText(now, item, cs),
                            Arrays.compareUnsigned(now.getBytes(cs), item.getBytes(cs)), name + " texts " + x);
                    if ((Cobol.compare(a, item, cs) == 0) != Cobol.text(a, cs).equals(item)
                            || (Cobol.compareText(now, item, cs) == 0) != now.equals(item)) {
                        throw new AssertionError(name + " equals " + x);
                    }
                }
            }
            // #11689: function results, over every pair of short texts holding spaces and non-ASCII letters
            List<String> texts = new ArrayList<>(List.of(""));
            for (int i = 0; texts.get(i).length() < 3; i++) {
                for (char c : " aA\u00df\u00b5\u00ff".toCharArray()) {
                    texts.add(texts.get(i) + c);
                }
            }
            for (String x : texts) {
                for (String y : texts) {
                    String tx = Funcs.upperCase(Funcs.trim(x));
                    String ty = Funcs.upperCase(Funcs.trim(y));
                    if ((Cobol.compareText(tx, ty) == 0) != tx.equals(ty)) {
                        throw new AssertionError(name + " trimmed " + x + "|" + y);
                    }
                    // one width against a trimmed text, the longer one included
                    for (String raw : new String[] {y, " " + y + " ", y + "\t", y + y}) {
                        String t2 = Funcs.trim(raw);
                        boolean now = x.equals(String.format("%-" + Math.max(x.length(), 1) + "s", t2));
                        if (!x.isEmpty() && ((Cobol.compareText(x, t2) == 0) != now
                                || (Cobol.compareText(x, t2, cs) == 0) != now)) {
                            throw new AssertionError(name + " width/trimmed " + x + "|" + raw);
                        }
                    }
                    if (x.length() == y.length() && (Cobol.compareText(Funcs.upperCase(x), Funcs.upperCase(y)) == 0)
                            != Funcs.upperCase(x).equals(Funcs.upperCase(y))) {
                        throw new AssertionError(name + " same width " + x + "|" + y);
                    }
                }
            }
        }
        System.out.print("same");
    }
}
"""


def test_the_runtime_orders_the_same_way_for_every_byte(tmp_path: Path) -> None:
    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    rt = tmp_path / "com/example/cobolrt"
    (rt / "standalone").mkdir(parents=True)
    for jf in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (rt / jf.relative_to(P.RUNTIME)).write_text(text, encoding="utf-8")
    harness = HARNESS.replace("__SPACE_PADDED__", IDIOM._SPACE_PADDED_HELPER)
    (tmp_path / "Diff.java").write_text(harness, encoding="utf-8")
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
