"""#11689: under --idiomatic a DTO's numeric load is moveNumber, and an integer constant into a binary item is
Cobol.putBinary."""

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
    private static final BigDecimal D0 = new BigDecimal("0");
    private static final BigDecimal DM1 = new BigDecimal("-1");
    private static final BigDecimal D12 = new BigDecimal("12.5");
    private static final BigDecimal DBIG = new BigDecimal("123456");
    private static final BigDecimal DLONG = new BigDecimal("123456789012");
    private Field pack_g() {
        return f_H;
    }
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
        "Cobol.move(D12, f_H, CS);",
        "Cobol.move(DBIG, f_H, CS);",  # past the PICTURE: TRUNC decides
        "Cobol.move(DM1, f_U, CS);",  # the sign is dropped
        "Cobol.move(D0, f_V, CS);",  # decimal places
        "Cobol.move(D0, Field.binary(s, 0, 4, 2, true, false), CS);",
        "Cobol.move(D0, f_P, CS);",
        "Cobol.move(D0, f_Z, CS);",
        "Cobol.move(D0, pack_g(), CS);",
        "Cobol.move(f_Z, f_H, CS);",
        f"// Cobol.move({_load('d.getX()')}, f_Z, CS);",
    ],
)
def test_other_moves_keep_the_runtime(call: str) -> None:
    java = _java(call)
    assert I.plain_number_move(java) == (java, 0)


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
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(tmp_path / "Diff.java")]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Diff"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == "same", res.stdout + res.stderr
