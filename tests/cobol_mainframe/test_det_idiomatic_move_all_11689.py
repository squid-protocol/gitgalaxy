"""MOVE ALL literal written as the bytes it fills (#11689), under ``--idiomatic`` only."""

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

# name, the Field factory call, after the storage and offset
ITEMS = {
    "f_U": "zoned(s, 0, 10, 0, false, false, false)",
    "f_U1": "zoned(s, 0, 1, 0, false, false, false)",
    "f_S": "zoned(s, 0, 7, 0, true, false, false)",
    "f_SL": "zoned(s, 0, 7, 0, true, true, false)",
    "f_ST": "zoned(s, 0, 7, 0, true, false, true)",
    "f_SLT": "zoned(s, 0, 7, 0, true, true, true)",
    "f_X": "alphanumeric(s, 0, 10, false)",
    "f_J": "alphanumeric(s, 0, 7, true)",
    "f_A": "alphabetic(s, 0, 5, false)",
    "f_G": "group(s, 0, 20)",
}
KEPT_ITEMS = {
    "f_D": "zoned(s, 0, 7, 2, false, false, false)",
    "f_P": "packed(s, 0, 7, 0, true)",
    "f_B": "binary(s, 0, 4, 0, true, false)",
}
LITERALS = ("9", "0", "12", "1234567890123", " ", "A", "AB-", "*/")


def _declarations() -> str:
    return "".join(f"    private final Field {name} = Field.{call};\n" for name, call in (ITEMS | KEPT_ITEMS).items())


def _rewrite(statement: str) -> str:
    java = f"class C {{\n{_declarations()}    void f() {{\n        {statement}\n    }}\n}}\n"
    out, _ = I.plain_figurative_fill(java)
    return next(line.strip() for line in out.splitlines() if "moveAll(" in line or "putRaw(" in line)


def _applies(name: str, literal: str) -> bool:
    return name in ("f_X", "f_J", "f_A", "f_G") or literal.isdigit()


@pytest.mark.parametrize(
    ("receiver", "literal", "expected"),
    [
        ("f_U", "9", "9999999999"),
        ("f_U", "12", "1212121212"),
        ("f_S", "12", "212121B"),  # ends at the right edge, positive overpunch
        ("f_SL", "12", "B121212"),
        ("f_ST", "12", "2121212+"),
        ("f_SLT", "12", "+2121212"),
        ("f_U1", "1234567890123", "3"),
        ("f_X", "AB-", "AB-AB-AB-A"),  # from the left, cut at the width
        ("f_J", "12", "1212121"),  # JUSTIFIED does not apply
        ("f_A", "A", "AAAAA"),
        ("Field.zoned(s, 0, 4, 0, false, false, false)", "12", "1212"),
        ("Field.group(s, 0, 4)", "12", "1212"),
    ],
)
def test_the_bytes_a_move_all_writes(receiver: str, literal: str, expected: str) -> None:
    statement = f'Cobol.moveAll("{literal}", {receiver}, CS);'
    out = _rewrite(statement)
    assert out == f'{receiver}.putRaw("{expected}".getBytes(CS));'


@pytest.mark.parametrize(
    "statement",
    [
        'Cobol.moveAll("9", f_D, CS);',  # scaled
        'Cobol.moveAll("9", f_P, CS);',
        'Cobol.moveAll("9", f_B, CS);',
        'Cobol.moveAll("A", f_U, CS);',  # not digits
        'Cobol.moveAll("", f_X, CS);',  # the runtime leaves the item
        'Cobol.moveAll("\\"", f_X, CS);',  # an escape
        'Cobol.moveAll("\\u00A3", f_X, CS);',
        'Cobol.moveAll("9", unknown, CS);',
        "Cobol.moveAll(text, f_X, CS);",
    ],
)
def test_other_move_alls_stay_on_the_runtime(statement: str) -> None:
    assert _rewrite(statement) == statement


def test_the_rewrites_write_what_the_runtime_writes(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    checks = []
    for name, call in ITEMS.items():
        for literal in LITERALS:
            if not _applies(name, literal):
                continue
            rewritten = _rewrite(f'Cobol.moveAll("{literal}", {name}, CS);')
            assert rewritten.startswith(f"{name}.putRaw("), rewritten
            put = rewritten.replace(name, "b", 1)
            field = f"Field.{call}"
            checks.append(
                f'        check("{name}", s -> {{ Cobol.moveAll("{literal}", {field}, CS); }}, '
                f"s -> {{ Field b = {field}; {put} }});\n"
            )
    source = tmp_path / "Moves.java"
    source.write_text(
        "import com.example.cobolrt.*;\nimport java.nio.charset.Charset;\nimport java.util.Arrays;\n"
        "import java.util.function.Consumer;\n"
        "public class Moves {\n    static Charset CS;\n    static int failed, compared;\n"
        "    static byte[] run(Consumer<Storage> move) {\n        Storage s = new Storage(32);\n"
        "        Arrays.fill(s.bytes, (byte) 0x5A);\n        move.accept(s);\n        return s.bytes;\n    }\n"
        "    static void check(String what, Consumer<Storage> runtime, Consumer<Storage> rewritten) {\n"
        "        compared++;\n        if (!Arrays.equals(run(runtime), run(rewritten))) {\n"
        '            failed++;\n            System.out.println(CS + " " + what);\n        }\n    }\n'
        "    public static void main(String[] args) {\n"
        '        for (String name : new String[] {"ISO-8859-1", "IBM037"}) {\n'
        "            CS = Charset.forName(name);\n" + "".join(checks) + "        }\n"
        '        System.out.println(failed + " " + compared);\n    }\n}\n',
        encoding="utf-8",
    )
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(source)]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Moves"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == f"0 {2 * len(checks)}", res.stdout + res.stderr
