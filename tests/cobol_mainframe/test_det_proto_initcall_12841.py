"""Proto `initcall` (#12841): a long INITIALIZE of a record is one call of a private method holding its statements.

The statements are the ones written inline without the switch; the packs and unpacks of a synced group stay in the
paragraph, around the call."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

# REC-1: five elementary items, a FILLER and a REDEFINES; a table; SMALL-1: two items
DATA = [
    "       01 REC-1.",
    "          05 R-A PIC X(6).",
    "          05 R-B PIC 9(4).",
    "          05 FILLER PIC X(3) VALUE 'FIL'.",
    "          05 R-C PIC S9(5) COMP-3.",
    "          05 R-D PIC S9(4) COMP.",
    "          05 R-E PIC X(8).",
    "          05 R-E2 REDEFINES R-E PIC 9(8).",
    "          05 R-T OCCURS 2 TIMES.",
    "             10 T-X PIC X(2).",
    "       01 SMALL-1.",
    "          05 S-A PIC X.",
    "          05 S-B PIC X.",
]
MARKS = ("\x00", "INITCALL", "INITDONE")


def _translate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    body: list[str],
    *,
    switch: str = "initcall",
    style: str = "structured",
    data: list[str] = DATA,
) -> str:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    work = tmp_path / f"{switch}.{style}"
    (work / "project").mkdir(parents=True)
    (work / "INI.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. INI.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n" + "\n".join(data) + "\n       PROCEDURE DIVISION.\n"
        + "\n".join(body) + "\n",
        encoding="utf-8")  # fmt: skip
    java = P.translate(work / "INI.cbl", [], "public class IniService {\n}\n", "com.x", None,
                       work / "project", style=style, typed=True, groups=True).java  # fmt: skip
    assert not any(m in java for m in MARKS)
    return java


def _method(java: str, name: str) -> list[str]:
    found = re.search(rf"^    private void {name}\(\) \{{\n(.*?)^    \}}$", java, re.M | re.S)
    assert found, f"no method {name}\n{java}"
    return [ln.strip() for ln in found.group(1).splitlines()]


def _main(*lines: str) -> list[str]:
    return ["       MAIN-PARA.", *(f"           {x}" for x in lines), "           GOBACK."]


def test_a_long_record_is_one_call_of_the_same_statements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = _main("INITIALIZE REC-1.", "DISPLAY REC-1.")
    java = _translate(tmp_path, monkeypatch, body)
    inline = _translate(tmp_path, monkeypatch, body, switch="-initcall")
    helper = _method(java, "initializeRec1")
    assert "initializeRec1" not in inline
    written = [x.strip() for x in inline.split("// INITIALIZE REC-1", 1)[1].split("// DISPLAY", 1)[0].splitlines()]
    written = [x for x in written[1:] if x and not x.startswith(("pack_", "unpack_"))]
    assert helper == written  # FILLER and the REDEFINES are left as they are, the table's two elements are set
    paragraph = java.split("// INITIALIZE REC-1", 1)[1].split("// DISPLAY", 1)[0]
    assert "initializeRec1();" in paragraph
    assert not [x for x in helper if x.startswith(("pack_", "unpack_"))]


def test_a_synced_group_keeps_its_packs_around_the_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = [*DATA[:9], "          05 R-F PIC X(4).", "          05 R-G REDEFINES R-F PIC X(4)."]
    body = _main("MOVE 'AB' TO R-A.", "MOVE 1 TO R-B.", "DISPLAY REC-1.", "INITIALIZE REC-1.", "DISPLAY R-A R-B.")
    java = _translate(tmp_path, monkeypatch, body, data=data)
    inline = _translate(tmp_path, monkeypatch, body, switch="-initcall", data=data)
    if "initializeRec1();" not in java:
        pytest.fail(java)

    def around(text: str) -> list[str]:
        part = text.split("// INITIALIZE REC-1", 1)[1].split("// DISPLAY", 1)[0]
        return [x.strip() for x in part.splitlines() if x.strip().startswith(("pack_", "unpack_"))]

    assert around(java) == around(inline)


def test_two_initializes_of_a_record_share_one_method(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, monkeypatch, _main("INITIALIZE REC-1.", "DISPLAY REC-1.", "INITIALIZE REC-1 SMALL-1."))
    assert java.count("initializeRec1();") == 2
    assert java.count("private void initializeRec1") == 1
    assert "initializeSmall1" not in java  # two statements: not worth a method


def test_a_paragraph_of_the_same_name_keeps_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = [
        "       MAIN-PARA.",
        "           PERFORM INITIALIZE-REC-1.",
        "           PERFORM INITIALIZE-REC-1.",
        "           GOBACK.",
        "       INITIALIZE-REC-1.",
        "           INITIALIZE REC-1.",
        "           DISPLAY REC-1.",
    ]
    java = _translate(tmp_path, monkeypatch, body)
    assert "initializeRec12();" in _method(java, "initializeRec1")
    assert len(_method(java, "initializeRec12")) >= 5


@pytest.mark.parametrize(
    "statement",
    ["INITIALIZE SMALL-1.", "INITIALIZE REC-1 REPLACING ALPHANUMERIC DATA BY 'Z'.", "INITIALIZE R-T (1)."],
)
def test_what_stays_in_the_paragraph(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statement: str) -> None:
    java = _translate(tmp_path, monkeypatch, _main(statement, "DISPLAY REC-1 SMALL-1."))
    assert "private void initialize" not in java


def test_the_dispatch_style_never_builds_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, monkeypatch, _main("INITIALIZE REC-1.", "DISPLAY REC-1."), style="dispatch")
    assert "private void initialize" not in java
    assert "initcall" in P.STRUCTURED_ONLY


def test_it_is_on_by_default_in_the_structured_style(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, monkeypatch, _main("INITIALIZE REC-1.", "DISPLAY REC-1."), switch="")
    assert "initializeRec1();" in java
