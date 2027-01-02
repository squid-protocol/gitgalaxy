"""Proto `carry` (#10900): INITIALIZE of a group by assignment of its typed items, and where that would be wrong.

A typed item of another layout over the same bytes (GenApp's and Health's request areas: one PIC X area, redefined once
per request) kept its old value through the INITIALIZE, and the next pack wrote it back over the blanks."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P

PLAIN = ["       01 AREA-1.", "          05 A-ID PIC X(6).", "          05 A-NUM PIC 9(4)."]
OVERLAID = [*PLAIN, "          05 A-SPEC PIC X(20).", "          05 A-CUST REDEFINES A-SPEC.",
            "             10 C-NAME PIC X(10).", "             10 C-CITY PIC X(10)."]  # fmt: skip
BESIDE = ["       01 AREA-1.", "          05 A-CUST.", "             10 C-NAME PIC X(10).",
          "             10 C-CITY PIC X(10).", "          05 A-POL REDEFINES A-CUST.",
          "             10 P-KIND PIC X(4).", "             10 P-DATE PIC X(16)."]  # fmt: skip


@pytest.fixture(autouse=True)
def _in_place(monkeypatch: pytest.MonkeyPatch) -> None:
    """The INITIALIZE's own lines, at its place: `initcalls` (#12841) moves them into a method as they are."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-initcalls")


def _java(tmp_path: Path, data: list[str], target: str, items: list[str]) -> tuple[str, str]:
    uses = [f"           MOVE 'AB' TO {i}.\n           DISPLAY {i}.\n" for i in items]
    (tmp_path / "INI.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. INI.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n" + "\n".join(data) + "\n       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        + "".join(uses) + f"           INITIALIZE {target}.\n           DISPLAY AREA-1.\n           GOBACK.\n",
        encoding="utf-8")  # fmt: skip
    (tmp_path / "project").mkdir()
    java = P.translate(tmp_path / "INI.cbl", [], "public class IniService {\n}\n", "com.x", None,
                       tmp_path / "project", style="structured", typed=True, groups=True).java  # fmt: skip
    return java, java[java.index(f"// INITIALIZE {target}") :].split("// DISPLAY", 1)[0]


def test_a_group_with_one_layout_is_set_by_assignment(tmp_path: Path) -> None:
    _, init = _java(tmp_path, PLAIN, "AREA-1", ["A-ID"])
    assert 'aId = "      ";' in init
    assert "pack_" not in init


@pytest.mark.parametrize("data, target, items", [
    (OVERLAID, "AREA-1", ["A-ID", "C-NAME", "C-CITY"]),  # the typed items are in the layout inside the group
    (BESIDE, "A-CUST", ["C-NAME", "P-KIND", "P-DATE"]),  # ... in the layout beside it
    (BESIDE, "A-POL", ["C-NAME", "P-KIND", "P-DATE"]),
])  # fmt: skip
def test_typed_items_of_another_layout_are_read_again(
    tmp_path: Path, data: list[str], target: str, items: list[str]
) -> None:
    java, init = _java(tmp_path, data, target, items)
    typed = re.findall(r"^    private String (\w+);", java, re.M)
    assert typed or target != "AREA-1"  # (layouts beside each other stay bytes today: nothing to go stale)
    assert "unpack_" in init or not typed, init
