"""#10822: a condition that only reads characters of a typed item (a reference modification compared, a NUMERIC /
ALPHABETIC test, a text item compared with a numeric literal, a number compared with text) is made from the item's
value, so the item stays typed. A comparand that needs the item's bytes (a sign byte, a table element, a number
compared with a nonnumeric literal) translates as before."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

PKG = "com.example"

STUB = "package com.example.service;\npublic class DemoService {\n    public void run() {}\n}\n"


def _translate(tmp_path: Path, statements: list[str], typed: bool = True) -> tuple[set[str], str]:
    """(the typed items, the Java) of a program that runs `statements`."""
    body = "".join(f"           {s}\n" for s in statements)
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "DEMO.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-D                 PIC X(10) VALUE '2024-03-15'.\n"
        "       01 WS-E                 PIC X(4) VALUE '2024'.\n"
        "       01 WS-B                 PIC X(4) VALUE SPACES.\n"
        "       01 WS-LOW               PIC X(3) VALUE LOW-VALUES.\n"
        "       01 WS-W                 PIC X(6) VALUE 'ab CD '.\n"
        "       01 WS-N                 PIC 9(5) VALUE 307.\n"
        "       01 WS-S                 PIC S9(5) VALUE -41.\n"
        "       01 WS-I                 PIC 9(2) VALUE 6.\n"
        "       01 WS-L                 PIC 9(2) VALUE 2.\n"
        "       01 WS-GRP.\n          05 WS-BYTES          PIC X(4) VALUE '2024'.\n"
        "       01 WS-TAB.\n          05 WS-ROW            PIC X(4) OCCURS 2 VALUE 'ROWS'.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        f"           DISPLAY WS-GRP\n{body}"
        "           GOBACK.\n",
        encoding="utf-8",
    )
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, PKG, {}, tmp_path / "proj", style="structured",
                      typed=typed, groups=typed)  # fmt: skip
    assert not res.stats.get("holes"), res.stats["holes"]
    return set(res.stats.get("lift_reasons", {})), res.java


def _if(condition: str, mark: str = "Y") -> str:
    return f"IF {condition}\n               DISPLAY '{mark}' ELSE DISPLAY 'n' END-IF"


@pytest.mark.parametrize(
    "condition",
    [
        "WS-D(1:4) = '2024'",
        "'2024' = WS-D(1:4)",
        "WS-D(6:2) NOT = '3'",
        "WS-D(1:4) >= '20241'",
        "WS-D(1:4) < WS-E",
        "WS-E > WS-D(1:4)",
        "WS-D(1:4) <= WS-D(6:4)",
        "WS-D(1:4) = WS-BYTES",
        "WS-D(5:1) = SPACES",
        "WS-D(5:1) = LOW-VALUES",
        "WS-D(5:1) > ZEROS",
        "WS-D(5:1) < HIGH-VALUES",
        "WS-D(5:2) = ALL '-0'",
        "WS-D(WS-I:WS-L) = '03'",
        "WS-D(WS-I:WS-L) = SPACES",
        "WS-D(WS-I:WS-L) = ZEROS",
        "WS-D(WS-I:) > WS-E",
        "WS-N(3:3) = '307'",
        "WS-S(1:4) = '0004'",
        "WS-D(1:4) IS NUMERIC",
        "WS-D(WS-I:WS-L) IS NOT NUMERIC",
        "WS-E IS NUMERIC",
        "WS-B IS NUMERIC",
        "WS-LOW IS NUMERIC",
        "WS-W IS ALPHABETIC",
        "WS-W(1:2) IS ALPHABETIC-LOWER",
        "WS-W(4:3) IS ALPHABETIC-UPPER",
        "WS-W IS NOT ALPHABETIC-UPPER",
        "WS-B IS ALPHABETIC",
        "WS-LOW IS ALPHABETIC",
    ],
)
def test_a_condition_on_typed_characters_keeps_the_item_typed(tmp_path: Path, condition: str) -> None:
    typed, _ = _translate(tmp_path, [_if(condition)])
    assert {"WS-D", "WS-E", "WS-B", "WS-LOW", "WS-W", "WS-N", "WS-S"} <= typed


@pytest.mark.parametrize(
    ("condition", "item"),
    [
        ("WS-N = '00307'", "WS-N"),
        ("WS-S(4:2) = '41'", "WS-S"),
        ("WS-ROW(1)(1:2) = 'RO'", "WS-ROW"),
    ],
    ids=["number-and-literal", "sign-byte", "subscripted"],
)
def test_a_comparand_that_needs_the_bytes_keeps_the_item_bytes(tmp_path: Path, condition: str, item: str) -> None:
    typed, _ = _translate(tmp_path, [_if(condition)])
    assert item not in typed


@pytest.mark.parametrize(
    "condition",
    [
        "FUNCTION TRIM(WS-D(1:4)) = '2024'",
        "FUNCTION TRIM(WS-W(1:3) LEADING) = 'ab'",
        "FUNCTION TRIM(WS-W(WS-I:) TRAILING) = 'CD'",
        "FUNCTION UPPER-CASE(WS-W(1:WS-L)) = 'AB'",
        "FUNCTION LOWER-CASE(WS-W(4:2)) = 'cd'",
        "FUNCTION REVERSE(WS-D(WS-I:WS-L)) = '30'",
        "FUNCTION LENGTH(FUNCTION TRIM(WS-W(1:WS-I))) = 0",
        "FUNCTION LENGTH(WS-D(WS-I:WS-L)) = 2",
        "FUNCTION NUMVAL(WS-D(1:4)) > 2000",
        "FUNCTION NUMVAL(WS-N(3:WS-L)) = 30",
    ],
)
def test_a_function_of_typed_characters_keeps_the_item_typed(tmp_path: Path, condition: str) -> None:
    typed, _ = _translate(tmp_path, [_if(condition)])
    assert {"WS-D", "WS-W", "WS-N", "WS-I", "WS-L"} <= typed


@pytest.mark.parametrize(
    "statement",
    [
        "MOVE FUNCTION UPPER-CASE(WS-W(1:WS-L)) TO WS-BYTES",
        "DISPLAY FUNCTION REVERSE(WS-D(1:4))",
        "STRING FUNCTION TRIM(WS-W(1:WS-I))\n               DELIMITED BY SIZE INTO WS-BYTES",
    ],
    ids=["move", "display", "string"],
)
def test_a_function_of_typed_characters_in_a_statement_keeps_the_item_typed(tmp_path: Path, statement: str) -> None:
    typed, _ = _translate(tmp_path, [statement])
    assert {"WS-D", "WS-W"} <= typed


def test_an_edit_of_a_part_then_its_trimmed_length_keeps_the_item_typed(tmp_path: Path) -> None:
    """CardDemo's alphanumeric edit: test the part, INSPECT CONVERTING it, then ask if anything is left."""
    typed, _ = _translate(
        tmp_path,
        [
            _if("WS-W(1:WS-I) = LOW-VALUES OR\n               FUNCTION LENGTH(FUNCTION TRIM(WS-W(1:WS-I))) = 0"),
            "INSPECT WS-W(1:WS-I) CONVERTING 'abCD' TO '    '",
            _if("FUNCTION LENGTH(FUNCTION TRIM(WS-W(1:WS-I))) = 0"),
        ],
    )
    assert {"WS-W", "WS-I"} <= typed


@pytest.mark.parametrize(
    ("condition", "item"),
    [("FUNCTION TRIM(WS-S(4:2)) = '41'", "WS-S"), ("FUNCTION TRIM(WS-ROW(1)(1:2)) = 'RO'", "WS-ROW")],
    ids=["sign-byte", "subscripted"],
)
def test_a_function_of_a_part_that_needs_the_bytes_keeps_the_item_bytes(
    tmp_path: Path, condition: str, item: str
) -> None:
    typed, _ = _translate(tmp_path, [_if(condition)])
    assert item not in typed


# a text item against a numeric literal, and a typed number against text: compared as characters (IBM, "Comparison of
# numeric and alphanumeric operands")
CHARACTER_RELATIONS = [
    "WS-E = 2024",
    "WS-E = 0",
    "WS-E > 00001",
    "WS-E NOT = 20240",
    "WS-B = 0",
    "WS-E = SPACES OR 0 OR LOW-VALUES",
    "WS-D(1:4) = 2024",
    "0 < WS-D(WS-I:WS-L)",
    "WS-N > WS-E",
    "WS-E < WS-N",
    "WS-N >= WS-BYTES",
    "WS-N = WS-D(1:4)",
    "WS-D(1:4) = WS-N",
    "WS-S > WS-E",
    "WS-E NOT > WS-S",
    "WS-N = WS-GRP",
    "WS-I > WS-W",
    "WS-N = WS-D(WS-I:WS-L)",
]


@pytest.mark.parametrize("condition", CHARACTER_RELATIONS)
def test_a_character_relation_keeps_both_items_typed(tmp_path: Path, condition: str) -> None:
    typed, _ = _translate(tmp_path, [_if(condition)])
    assert {"WS-D", "WS-E", "WS-B", "WS-W", "WS-N", "WS-S", "WS-I"} <= typed


@pytest.mark.parametrize(
    "statement",
    [
        "EVALUATE TRUE WHEN WS-E = 0 DISPLAY 'Y'\n               WHEN OTHER DISPLAY 'n' END-EVALUATE",
        "EVALUATE WS-E WHEN 0 DISPLAY 'Y'\n               WHEN 1 THRU 9999 DISPLAY 'r' END-EVALUATE",
        "EVALUATE WS-N WHEN WS-E DISPLAY 'Y'\n               WHEN OTHER DISPLAY 'n' END-EVALUATE",
        "PERFORM UNTIL WS-N > WS-E MOVE 9999 TO WS-N END-PERFORM",
    ],
    ids=["true", "value", "number-subject", "until"],
)
def test_a_character_relation_in_evaluate_and_until_keeps_the_items_typed(tmp_path: Path, statement: str) -> None:
    typed, _ = _translate(tmp_path, [statement])
    assert {"WS-E", "WS-N"} <= typed


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def _output(tmp_path: Path, statements: list[str], typed: bool) -> str:
    """Compile the port and return what it displays."""
    _, java = _translate(tmp_path, statements, typed)
    files = {
        "entity/vsam/CobolRecords.java": f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{\n"
        "    public static java.nio.charset.Charset charset() {\n"
        "        return java.nio.charset.StandardCharsets.ISO_8859_1;\n    }\n}\n",
        "service/DemoService.java": java.replace("import org.springframework.stereotype.Service;\n", "").replace(
            "@Service\n", ""
        ),
        "service/Main.java": f"package {PKG}.service;\npublic class Main {{\n    public static void main(String[] a) {{\n"
        f"        new DemoService().runProgram();\n    }}\n}}\n",
        **{
            k: v
            for k, v in P.runtime_files(PKG, batch=False).items()
            if not k.startswith(("cobolrt/sql/", "cobolrt/cics/", "cics/"))
        },
    }
    src = tmp_path / "java"
    for rel, text in files.items():
        (src / PKG.replace(".", "/") / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / PKG.replace(".", "/") / rel).write_text(text, encoding="utf-8")
    jdk = _jdk()
    classes = tmp_path / "classes"
    built = subprocess.run(  # noqa: S603
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), *map(str, src.rglob("*.java"))],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr
    return subprocess.run(  # noqa: S603
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{PKG}.service.Main"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_typed_port_decides_as_the_byte_port_does(tmp_path: Path) -> None:
    conditions = [
        f"{left} {op} {right}"
        for left, right in (
            ("WS-D(1:4)", "'2024'"),
            ("WS-D(1:4)", "'2'"),
            ("WS-D(1:4)", "'20240'"),
            ("WS-D(1:4)", "WS-E"),
            ("WS-D(6:2)", "SPACES"),
            ("WS-D(6:2)", "ZEROS"),
            ("WS-D(WS-I:WS-L)", "'03'"),
            ("WS-D(WS-I:WS-L)", "LOW-VALUES"),
            ("WS-D(WS-I:)", "HIGH-VALUES"),
            ("WS-N(3:3)", "WS-D(1:3)"),
            ("WS-BYTES", "WS-D(1:4)"),
        )
        for op in ("=", "NOT =", "<", ">", "<=", ">=")
    ] + [
        f"{item} IS {kind}"
        for item in ("WS-D", "WS-E", "WS-B", "WS-LOW", "WS-W", "WS-W(1:2)", "WS-W(4:2)", "WS-D(WS-I:WS-L)", "WS-S(1:3)")
        for kind in ("NUMERIC", "NOT NUMERIC", "ALPHABETIC", "ALPHABETIC-UPPER", "ALPHABETIC-LOWER")
    ]
    statements = [_if(c) for c in conditions]
    typed = _output(tmp_path / "typed", statements, True)
    assert typed == _output(tmp_path / "bytes", statements, False)
    assert typed.count("Y\n") and typed.count("n\n")


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_typed_port_compares_characters_as_the_byte_port_does(tmp_path: Path) -> None:
    pairs = [("WS-E", v) for v in ("0", "2024", "02024", "20240", "3")]
    pairs += [("WS-B", "0"), ("WS-LOW", "0"), ("WS-D(1:4)", "2024"), ("WS-D(6:2)", "3")]
    pairs += [("WS-N", v) for v in ("WS-E", "WS-B", "WS-LOW", "WS-BYTES", "WS-D(1:4)", "WS-GRP", "WS-W")]
    pairs += [("WS-S", "WS-E"), ("WS-E", "WS-S"), ("WS-I", "WS-E"), ("WS-E", "WS-N"), ("WS-D(1:5)", "WS-N")]
    conditions = [f"{a} {op} {b}" for a, b in pairs for op in ("=", "NOT =", "<", ">", "<=", ">=")]
    conditions += CHARACTER_RELATIONS
    statements = [_if(c) for c in conditions]
    typed = _output(tmp_path / "typed", statements, True)
    assert typed == _output(tmp_path / "bytes", statements, False)
    assert typed.count("Y\n") and typed.count("n\n")


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_typed_port_reads_a_part_as_the_byte_port_does(tmp_path: Path) -> None:
    parts = ("WS-D(1:4)", "WS-D(WS-I:WS-L)", "WS-W(1:WS-I)", "WS-W(WS-I:)", "WS-N(3:3)", "WS-S(1:4)")
    functions = ("FUNCTION TRIM({})", "FUNCTION TRIM({} LEADING)", "FUNCTION UPPER-CASE({})",
                 "FUNCTION LOWER-CASE({})", "FUNCTION REVERSE({})")  # fmt: skip
    statements = [f"DISPLAY '[' {f.format(p)} ']'" for p in parts for f in functions]
    statements += [_if(f"FUNCTION LENGTH(FUNCTION TRIM({p})) = 0") for p in parts]
    statements += [_if(f"FUNCTION NUMVAL({p}) > 100") for p in ("WS-E(1:4)", "WS-N(3:3)", "WS-S(1:4)")]
    statements += [
        "INSPECT WS-W(1:WS-I) CONVERTING 'abCD' TO '    '",
        _if("FUNCTION LENGTH(FUNCTION TRIM(WS-W(1:WS-I))) = 0"),
    ]
    typed = _output(tmp_path / "typed", statements, True)
    assert typed == _output(tmp_path / "bytes", statements, False)
    assert typed.count("Y\n") and typed.count("n\n")
