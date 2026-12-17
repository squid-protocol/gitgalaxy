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


def _translate(tmp_path: Path, data: list[str], proc: list[str], stub: str = "") -> str:
    f = tmp_path / "DEMO.cbl"
    f.write_text(tdp.program("DEMO", data, proc), encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    return P.translate(
        f, [], "public class DemoService {\n" + stub + "}\n", "p", None, project, typed=True, style="structured"
    ).java


@pytest.fixture
def variants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "variants")


def _released(java: str) -> int:
    return len(re.findall(r"^\s+release\w+\(\);", java, re.M))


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
def test_a_local_storage_family_of_an_entered_program_stays_bytes(tmp_path: Path) -> None:
    data = ["01 DUMMY PIC X.", "LOCAL-STORAGE SECTION.", "01 L-A.", "   05 L-X PIC X(2).",
            "01 L-B REDEFINES L-A.", "   05 L-Y PIC X(2)."]  # fmt: skip
    stub = "    public int handleCall(byte[] a) { return 0; }\n"  # a CALL sets LOCAL-STORAGE afresh (#11114)
    java = _translate(tmp_path, data, ["MOVE 'A' TO L-X", "MOVE 'B' TO L-Y", "DISPLAY L-X"], stub)
    assert "sealed interface" not in java
    assert not re.search(r"^    private String (?:lX|lY);", java, re.M)  # overlaid: neither view is a loose field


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


# proto `variants` item 4 (#10905): zoned / packed items of a view are typed, decoded at the view boundary (#10822).
# N-B's numbers lie over N-A's text and the other way round
NUMS = [
    "01 N-A.",
    "   05 A-TEXT          PIC X(20) VALUE 'ABCDEFGHIJKLMNOPQRST'.",
    "01 N-B REDEFINES N-A.",
    "   05 B-ZONE          PIC S9(4).",
    "   05 B-PACK          PIC S9(5)V99 COMP-3.",
    "   05 B-UNS           PIC 9(3).",
    "   05 B-SEP           PIC S9(3) SIGN LEADING SEPARATE.",
    "   05 FILLER          PIC X(5).",
    "01 W-N                 PIC S9(7)V99.",
    "01 W-SHOW              PIC -(7)9.99.",
]
NUMBERS = ("bZone", "bPack", "bUns", "bSep")
SET = ["MOVE 12 TO B-ZONE", "MOVE -3.5 TO B-PACK", "MOVE 7 TO B-UNS", "MOVE -8 TO B-SEP"]
SHOW = "DISPLAY B-ZONE ' ' B-PACK ' ' B-UNS ' ' B-SEP"
USES = [
    *SET,
    "DISPLAY N-A",  # the group: bytes
    "ADD 1 TO B-ZONE",
    "COMPUTE W-N = B-ZONE * 2 + B-PACK + B-SEP",
    "MOVE W-N TO W-SHOW",
    "DISPLAY W-SHOW",
    "IF B-UNS > 6 DISPLAY 'BIG' END-IF",
    SHOW,
    "MOVE 'zzzz' TO A-TEXT (1:4)",  # over B-ZONE's bytes: the other view
    "DISPLAY A-TEXT",
    "MOVE 5 TO B-UNS",
    SHOW.replace("B-ZONE ' ' ", ""),  # B-ZONE's bytes hold no number: never used, kept
    "DISPLAY N-A",
    "MOVE '000' TO A-TEXT (1:3)",
    "MOVE '5' TO A-TEXT (4:1)",  # B-ZONE: a sign that is not the preferred one, then only read
    "IF B-ZONE > 0 DISPLAY 'POS' END-IF",
    "DISPLAY A-TEXT",  # kept: decoding and reading never write the bytes again
    "DISPLAY 'DONE'",
]


@pytest.mark.usefixtures("variants")
def test_zoned_and_packed_items_are_typed_and_decoded_at_the_view_boundary(tmp_path: Path) -> None:
    java = _translate(tmp_path, NUMS, USES)
    for name in NUMBERS:
        assert f"BigDecimal {name};" in java and f"BigDecimal {name}_read;" in java
        assert re.search(rf"{name}_read = Cobol\.decoded\(Field\.\w+\(Storage\.of\(", java)  # from a copy
        assert re.search(rf"if \({name} != {name}_read\) \{{\s+Cobol\.store\(", java)  # only a set number
    assert re.search(r"recBView|nBView\.bZone = Cobol\.zoned\(", java)
    assert "nBView.bZoneValue()" in java  # a value use: the data exception for bytes that are no number
    assert "Cobol.displayText(nBView.bZoneField(), CS)" in java  # DISPLAY keeps the view
    assert "releaseNA();\n        nBView" not in java and "switchNB" not in java


@pytest.mark.usefixtures("variants")
def test_displaying_a_binary_item_of_a_view_keeps_the_view(tmp_path: Path) -> None:
    data = ["01 B-A.", "   05 B-TEXT PIC X(4).", "01 B-B REDEFINES B-A.", "   05 B-BIN PIC S9(4) COMP.",
            "   05 B-X PIC X(2)."]  # fmt: skip
    java = _translate(tmp_path, data, ["MOVE 'AB' TO B-TEXT", "MOVE 1 TO B-BIN", "DISPLAY B-BIN", "DISPLAY B-TEXT"])
    assert "long bBin;" in java and "Cobol.displayText(bBView.bBinField(), CS)" in java
    assert _released(java) == 0


@pytest.mark.usefixtures("variants")
def test_a_number_over_another_views_typed_item_switches_the_view(tmp_path: Path) -> None:
    java = _translate(tmp_path, NUMS, ["MOVE 'AB' TO A-TEXT", "MOVE 1 TO B-ZONE", "DISPLAY A-TEXT"])
    assert "asNB();" in java and "asNA();" in java
    assert _released(java) == 0


@pytest.mark.parametrize(
    "use",
    [
        "MOVE B-ZONE TO A-TEXT",  # a number's value into the other view's text in one statement
        "DISPLAY A-TEXT ' ' B-ZONE",
        "PERFORM UNTIL B-ZONE > 3 ADD 1 TO B-ZONE END-PERFORM",  # a loop's condition
    ],
)
@pytest.mark.usefixtures("variants")
def test_a_use_the_view_cannot_serve_puts_the_number_back_to_bytes(tmp_path: Path, use: str) -> None:
    java = _translate(tmp_path, NUMS, ["MOVE 0 TO B-ZONE", "MOVE 'AB' TO A-TEXT", "MOVE 1 TO B-UNS", use])
    assert "BigDecimal bZone;" not in java
    assert "BigDecimal bUns;" in java  # the others stay typed


@pytest.mark.usefixtures("variants")
def test_a_value_clause_leaves_the_bytes_the_image_wrote(tmp_path: Path) -> None:
    data = ["01 V-A.", "   05 V-NUM PIC S9(3) VALUE 5.", "01 V-B REDEFINES V-A.", "   05 V-TEXT PIC X(3)."]
    java = _translate(tmp_path, data, ["ADD 1 TO V-NUM", "DISPLAY V-TEXT"])
    assert re.search(r'vAView\.vNum = vAView\.vNum_read = new BigDecimal\("5', java)


def test_without_the_switch_the_numbers_stay_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    java = _translate(tmp_path, NUMS, USES)
    assert "Cobol.decoded" not in java and "nBView" not in java


@pytest.mark.slow(reason="javac-compiles and runs the program twice (#5668)")
@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_typed_numbers_run_as_the_bytes_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = {}
    for label, switch in (("off", ""), ("on", "variants")):
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
        work = tmp_path / label
        work.mkdir()
        out[label] = tdp._java_run("DEMO", tdp.program("DEMO", NUMS, USES), work, typed=True, style="structured")
    assert out["on"] == out["off"]
    assert "POS" in out["on"] and "\n0005" in out["on"] and "DONE" in out["on"]


# proto `variants` item 2 (#10905): a view no statement writes is a record, decoded whole. R-B is only read (but
# for its VALUE-less bytes, which R-A's statements write); R-C is written by ADD, R-D by a MOVE to its group
READS = [
    "01 R-A.",
    "   05 A-TEXT          PIC X(12) VALUE 'ABCDEFGHIJKL'.",
    "01 R-B REDEFINES R-A.",
    "   05 B-TEXT          PIC X(2).",
    "   05 B-BIN           PIC S9(4) COMP.",
    "   05 B-PACK          PIC S9(3) COMP-3.",
    "   05 B-ZONE          PIC 9(3).",
    "01 R-C REDEFINES R-A.",
    "   05 C-ZONE          PIC 9(3).",
    "01 R-D REDEFINES R-A.",
    "   05 D-GROUP.",
    "      10 D-ONE        PIC X.",
    "      10 D-TWO        PIC X.",
]
READING = [
    "DISPLAY B-TEXT ' ' B-BIN",
    "DISPLAY B-BIN",
    "MOVE '1234' TO A-TEXT (1:4)",  # away from R-B and back: decoded again
    "MOVE X'012C' TO A-TEXT (5:2)",
    "MOVE '042' TO A-TEXT (7:3)",
    "DISPLAY B-TEXT ' ' B-PACK ' ' B-ZONE",
    "DISPLAY B-ZONE",
    "IF B-ZONE > 40 DISPLAY 'BIG' END-IF",
    "MOVE '007' TO A-TEXT (1:3)",
    "ADD 1 TO C-ZONE",
    "DISPLAY C-ZONE",
    "MOVE 'xy' TO D-GROUP",
    "DISPLAY D-ONE D-TWO ' ' A-TEXT",
    "DISPLAY B-TEXT",
]


def _is_record(java: str, view: str) -> bool:
    return f"private record {view}View(" in java and f"private {view}View {view[0].lower()}{view[1:]}View;" in java


@pytest.mark.usefixtures("variants")
def test_a_view_no_statement_writes_is_a_record(tmp_path: Path) -> None:
    java = _translate(tmp_path, READS, READING)
    assert _is_record(java, "RB")
    for written in ("RC", "RD"):
        assert f"private final class {written}View implements RAViews {{" in java
    assert "rBView = decodeRBView();" in java and "rBView.decode()" not in java
    assert "rBView.bText()" in java and "rBView.bZoneValue()" in java  # accessors, a number checked on use
    assert re.search(r"BigDecimal bZoneValue\(\) \{\s+return new BigDecimal\(Cobol\.valid\(bZone, ", java)
    assert "bZone_read" not in java and "cZone_read" in java  # only a class remembers what decode() left
    assert "bZoneField" not in java and "bPackField" not in java  # DISPLAY of a record reads its bytes
    state = java.split("private void initialState() {")[1].split("\n    }\n")[0]
    assert state.rstrip().endswith("rBView = decodeRBView();") and "rBView.b" not in state


@pytest.mark.usefixtures("variants")
def test_a_record_target_is_current_once_it_is_decoded(tmp_path: Path) -> None:
    java = _translate(tmp_path, DATA, ["DISPLAY P-LEFT", "MOVE 'two' TO P-RIGHT", "DISPLAY P-LEFT"])
    assert _is_record(java, "PairA")
    assert "pairAView = decodePairAView();\n        pairANow = pairAView;\n" in java


@pytest.mark.slow(reason="javac-compiles and runs the program twice (#5668)")
@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_record_views_run_as_the_bytes_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = {}
    for label, switch in (("off", ""), ("on", "variants")):
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
        work = tmp_path / label
        work.mkdir()
        out[label] = tdp._java_run("DEMO", tdp.program("DEMO", READS, READING), work, typed=True, style="structured")
    assert out["on"] == out["off"]
    assert "12 01B 042\n042\nBIG\n008\n" in out["on"]
