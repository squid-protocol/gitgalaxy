"""proto `variants` (#10905 item 2): each REDEFINES view is its own class under a sealed interface.

The Java run is compared with the same program translated with the switch off (every view byte storage): a view's
encode() keeps the bytes no field names, so both print the same."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_det_programs as tdp  # noqa: E402 -- the det port compiled and run on the standalone runtime

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402

# family REC: REC-B redefines REC-A (X and BIN items, a typed group, a FILLER), REC-C has no typed item;
# family PAIR: a second family of the same program
DATA = [
    "01 REC-A.",
    "   05 A-HEAD.",
    "      10 A-CODE       PIC X(2) VALUE 'AA'.",
    "      10 A-FLAG       PIC X VALUE 'F'.",
    "   05 FILLER          PIC X(3) VALUE '###'.",
    "   05 A-TEXT          PIC X(4) VALUE 'TEXT'.",
    "01 REC-B REDEFINES REC-A.",
    "   05 B-CODE          PIC X(2).",
    "   05 B-COUNT         PIC S9(4) COMP.",
    "   05 FILLER          PIC X(6).",
    "01 REC-C REDEFINES REC-A.",
    "   05 C-NUM           PIC 9(10).",
    "01 PAIR-A.",
    "   05 P-LEFT          PIC X(3) VALUE 'ONE'.",
    "01 PAIR-B REDEFINES PAIR-A.",
    "   05 P-RIGHT         PIC X(3).",
    "01 W-SHOW              PIC 9(4).",
]

PROC = [
    "DISPLAY A-CODE '/' A-TEXT",
    "MOVE 'BB' TO B-CODE",
    "MOVE 7 TO B-COUNT",
    "ADD 1 TO B-COUNT",
    "DISPLAY A-CODE '/' A-TEXT",
    "MOVE B-COUNT TO W-SHOW",
    "DISPLAY W-SHOW",
    "MOVE 'ZZ' TO A-CODE",
    "DISPLAY B-CODE",
    "DISPLAY REC-A",
    "MOVE 'two' TO P-RIGHT",
    "DISPLAY P-LEFT",
    "DISPLAY C-NUM (1:2)",
]


def _translate(tmp_path: Path, data: list[str], proc: list[str]) -> str:
    f = tmp_path / "DEMO.cbl"
    f.write_text(tdp.program("DEMO", data, proc), encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    return P.translate(
        f, [], "public class DemoService {\n}\n", "p", None, project, typed=True, style="structured"
    ).java


@pytest.fixture
def variants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "variants")


@pytest.mark.usefixtures("variants")
def test_each_view_is_a_class_under_its_familys_sealed_interface(tmp_path: Path) -> None:
    java = _translate(tmp_path, DATA, PROC)
    assert "private sealed interface RecAViews permits RecAView, RecBView, RecCView {" in java
    assert "private sealed interface PairAViews permits PairAView, PairBView {" in java
    assert "private final class RecBView implements RecAViews {" in java
    assert re.search(r"private final RecCView recCView = new RecCView\(\);", java)  # no typed item: still permitted
    assert re.search(r"class RecBView .*?long bCount;  // B-COUNT .*?public void decode\(\)", java, re.S)
    assert "recBView.bCount = " in java and "switch (" not in java
    assert not re.search(r"^    private (?:String|long) (?:aCode|bCode|pLeft);", java, re.M)  # not loose fields
    assert "recAView.aCode = " in java  # the VALUE, in initialState


@pytest.mark.usefixtures("variants")
def test_a_local_storage_family_gets_its_views_too(tmp_path: Path) -> None:
    data = ["01 DUMMY PIC X.", "LOCAL-STORAGE SECTION.", "01 L-A.", "   05 L-X PIC X(2).",
            "01 L-B REDEFINES L-A.", "   05 L-Y PIC X(2)."]  # fmt: skip
    java = _translate(tmp_path, data, ["MOVE 'A' TO L-X", "MOVE 'B' TO L-Y", "DISPLAY L-X"])
    assert "private sealed interface LAViews permits LAView, LBView {" in java


@pytest.mark.usefixtures("variants")
def test_a_family_whose_target_no_statement_names_starts_on_its_bytes(tmp_path: Path) -> None:
    data = ["01 T-RAW.", "   05 T-X PIC X(2) VALUE 'hi'.", "01 T-A REDEFINES T-RAW.", "   05 T-Y PIC X(2).",
            "01 T-B REDEFINES T-RAW.", "   05 T-Z PIC X(2)."]  # fmt: skip
    java = _translate(tmp_path, data, ["DISPLAY T-Y", "MOVE 'q' TO T-Z", "DISPLAY T-Y"])
    assert "private sealed interface TRawViews permits TAView, TBView {" in java
    assert "private TRawViews tRawNow;" in java and "tRawNow = tRawView" not in java


def test_without_the_switch_there_are_no_view_types(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    java = _translate(tmp_path, DATA, PROC)
    assert "sealed interface" not in java and "RecAView" not in java


@pytest.mark.slow(reason="javac-compiles and runs the program twice (#5668)")
@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_views_run_as_the_bytes_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = {}
    for label, switch in (("off", ""), ("on", "variants")):
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
        work = tmp_path / label
        work.mkdir()
        src = tdp.program("DEMO", DATA, PROC)
        out[label] = tdp._java_run("DEMO", src, work, typed=True, style="structured")
    assert out["on"] == out["off"]
    assert "##TEXT" in out["on"]  # FILLER bytes no view field names (B-COUNT took the first)
