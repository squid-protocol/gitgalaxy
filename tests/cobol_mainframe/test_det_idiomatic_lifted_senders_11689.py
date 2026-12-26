"""#11689: under --idiomatic a lifted number is still one as a local or a parameter (moveAmount and its siblings), and a
MOVE of bytes into a lifted PIC X item (Cobol.moveText) is Cobol.text, cut or padded by Cobol.fit where the widths
differ. A sender the runtime converts keeps moveText."""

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
    private final Field f_X = Field.alphanumeric(s, 0, 8, false);
    private final Field f_J = Field.alphanumeric(s, 8, 8, true);
    private final Field f_A = Field.alphabetic(s, 16, 4, false);
    private final Field f_G = Field.group(s, 20, 12);
    private final Field f_U = Field.zoned(s, 32, 9, 0, false, false, false);
    private final Field f_S = Field.zoned(s, 41, 4, 0, true, false, false);
    private final Field f_F = Field.zoned(s, 45, 4, 2, false, false, false);
    private final Field f_P = Field.packed(s, 49, 7, 0, true);
    private final Field f_B = Field.binary(s, 53, 4, 0, true, false);
    private final Field f_E = Field.numericEdited(s, 55, 8, "Z,ZZ9.99", false);
    private final Field f_T = Field.numericEdited(s, 70, 13, "ZZZZZZZZZ.99-", false);
    private final Field f_D = Field.zoned(s, 90, 9, 2, true, false, false);
    private Field pack_g() {
        return f_G;
    }
"""


def _java(body: str) -> str:
    return "class C {\n" + DECLS + body + "}\n"


def _method(head: str, *lines: str) -> str:
    return _java(f"    private void p({head}) {{\n" + "".join(f"        {line}\n" for line in lines) + "    }\n")


def _rewritten(java: str) -> str:
    return I.plain_number_move(java)[0]


@pytest.mark.parametrize(
    "java, call",
    [
        (_method("", "BigDecimal v = one();", "Cobol.move(v, f_T, CS);"), "moveAmount(v, f_T, "),
        (_method("BigDecimal v", "Cobol.move(v, f_T, CS);"), "moveAmount(v, f_T, "),
        (_method("BigDecimal v", "Cobol.move(v, f_D, CS);"), "moveOverpunched(v, f_D, "),
        (_java("    private BigDecimal v;\n    void q() { Cobol.move(v, f_T, CS); }\n"), "moveAmount(v, f_T, "),
        (_method("long n", "Cobol.move(BigDecimal.valueOf(n), f_U, CS);"), "moveWhole(n, f_U, "),
        (_method("", "int n = 3;", "Cobol.move(BigDecimal.valueOf(n), f_B, CS);"), "moveBinary(n, f_B, "),
        (_method("long a, long n", "Cobol.move(BigDecimal.valueOf(n), f_T, CS);"), "moveAmount(BigDecimal.valueOf(n)"),
    ],
)
def test_a_lifted_local_or_parameter_is_a_typed_sender(java: str, call: str) -> None:
    out = _rewritten(java)
    assert call.split("(")[0] + "(" in out
    assert "        Cobol.move(v, f_" not in out and "        Cobol.move(BigDecimal.valueOf(n), f_" not in out


@pytest.mark.parametrize(
    "java",
    [
        _method("BigDecimal v", "Cobol.move(v, f_T, CS);") + "class D { String v; }\n",
        _method("Object n", "Cobol.move(BigDecimal.valueOf(n), f_B, CS);") + "class D { long n; }\n",
        _method("", "Cobol.move(v, f_T, CS);"),
    ],
)
def test_a_name_without_one_number_type_is_kept(java: str) -> None:
    assert I.plain_number_move(java) == (java, 0)


@pytest.mark.parametrize(
    "sender, width, out",
    [
        ("f_X", 8, "Cobol.text(f_X, CS)"),
        ("f_J", 8, "Cobol.text(f_J, CS)"),
        ("f_X", 3, "Cobol.fit(Cobol.text(f_X, CS), 3)"),
        ("f_X", 20, "Cobol.fit(Cobol.text(f_X, CS), 20)"),
        ("f_A", 4, "Cobol.text(f_A, CS)"),
        ("f_G", 12, "Cobol.text(f_G, CS)"),
        ("pack_g()", 12, "Cobol.text(pack_g(), CS)"),
        ("f_X.at(Cobol.toInt(f_B), 8)", 8, "Cobol.text(f_X.at(Cobol.toInt(f_B), 8), CS)"),
        ("f_X.ref(2, Integer.valueOf(3))", 3, "Cobol.text(f_X.ref(2, Integer.valueOf(3)), CS)"),
        ("f_P.ref(1, Integer.valueOf(2))", 4, "Cobol.fit(Cobol.text(f_P.ref(1, Integer.valueOf(2)), CS), 4)"),
        ("f_X.ref(Cobol.toInt(f_B), null)", 8, "Cobol.fit(Cobol.text(f_X.ref(Cobol.toInt(f_B), null), CS), 8)"),
        ("f_U", 9, "Cobol.text(f_U, CS)"),
        ("f_U.at(1, 9)", 20, "Cobol.fit(Cobol.text(f_U.at(1, 9), CS), 20)"),
        ("Field.group(s, base + 4, 6)", 6, "Cobol.text(Field.group(s, base + 4, 6), CS)"),
    ],
)
def test_bytes_into_a_lifted_text_are_read_as_they_are(sender: str, width: int, out: str) -> None:
    java = _method("", f"t = Cobol.moveText({sender}, {width}, CS);")
    assert I.plain_text_take(java) == (java.replace(f"Cobol.moveText({sender}, {width}, CS)", out), 1)


def test_a_load_inside_another_call_is_rewritten_and_a_literal_is_passed_over() -> None:
    java = _method("", 'use("Cobol.moveText(f_X, 8, CS)", Cobol.moveText(f_X, 8, CS));  // Cobol.moveText(f_X, 8, CS)')
    out, count = I.plain_text_take(java)
    assert count == 1
    assert 'use("Cobol.moveText(f_X, 8, CS)", Cobol.text(f_X, CS));  // Cobol.moveText(f_X, 8, CS)' in out


@pytest.mark.parametrize(
    "line",
    [
        "t = Cobol.moveText(f_S, 4, CS);",
        "t = Cobol.moveText(f_F, 4, CS);",
        "t = Cobol.moveText(f_P, 7, CS);",
        "t = Cobol.moveText(f_B, 4, CS);",
        "t = Cobol.moveText(f_E, 8, CS);",
        "t = Cobol.moveText(f_S.at(1, 4), 4, CS);",
        'd = Cobol.moveText(Accept.from(now(), "TIME"), 8, CS);',
        "t = Cobol.moveText(unknown, 8, CS);",
        "t = Cobol.moveText(f_X, width, CS);",
        "t = Cobol.moveTextInto(t, f_X, 1, 2, CS);",
        "// t = Cobol.moveText(f_X, 8, CS);",
        "* t = Cobol.moveText(f_X, 8, CS)",
    ],
)
def test_a_converted_or_unknown_sender_keeps_the_runtime(line: str) -> None:
    java = _method("", line)
    assert I.plain_text_take(java) == (java, 0)


@pytest.mark.parametrize("charset", ["ISO-8859-1", "IBM037"])
def test_the_text_is_what_move_text_returns(charset: str, tmp_path: Path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    senders = ["x", "j", "g", "u", "u.at(1, 9)", "x.ref(2, Integer.valueOf(3))", "p.ref(1, Integer.valueOf(3))"]
    checks = "".join(
        f"        for (int n : new int[] {{1, 3, 4, 8, 9, 12, 20}})\n"
        f"            same(Cobol.moveText({f}, n, cs), Cobol.fit(Cobol.text({f}, cs), n));\n"
        for f in senders
    )
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    main = tmp_path / "Main.java"
    main.write_text(
        "import com.example.cobolrt.*;\nimport java.nio.charset.Charset;\nimport java.util.Random;\n"
        "public class Main {\n"
        "    static void same(String a, String b) { if (!a.equals(b)) throw new AssertionError(a + '|' + b); }\n"
        "    public static void main(String[] args) {\n"
        f'        Charset cs = Charset.forName("{charset}");\n'
        "        Random random = new Random(1);\n"
        "        Storage s = new Storage(64);\n"
        "        Field x = Field.alphanumeric(s, 0, 8, false), j = Field.alphanumeric(s, 8, 8, true);\n"
        "        Field g = Field.group(s, 0, 12), p = Field.packed(s, 20, 7, 0, true);\n"
        "        Field u = Field.zoned(s, 30, 9, 0, false, false, false);\n"
        '        byte[] digits = "0123456789".getBytes(cs), spaces = " A{".getBytes(cs);\n'
        "        for (int i = 0; i < 3000; i++) {\n"
        "            for (int k = 0; k < 64; k++) s.bytes[k] = i % 3 == 0 ? (byte) random.nextInt(256)\n"
        "                    : i % 3 == 1 ? digits[random.nextInt(10)] : spaces[random.nextInt(3)];\n"
        f"{checks}"
        "        }\n"
        "    }\n}\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(main)]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    run = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Main"],
        capture_output=True,
        encoding="utf-8",
        timeout=300,
        check=False,
    )
    assert run.returncode == 0, run.stderr[-2000:]
