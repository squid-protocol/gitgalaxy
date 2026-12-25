"""#11114: `SET ADDRESS OF record TO ADDRESS OF item` in a batch program (DBB epscsmrd lines 1690 and 3354).

The LINKAGE record views the item's storage from the item on (DetMvs.setAddressOfItem), WORKING-STORAGE or
LOCAL-STORAGE or LINKAGE, whole record or subordinate item, until the next entry point's initialState() undoes it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import test_det_programs as tdp  # noqa: E402
import test_pointer_lane_4771 as lane  # noqa: E402


def _prog(body: list[str], using: str = "") -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. ADDR.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 SRC-REC.", "   05 SRC-A PIC X(4) VALUE 'AAAA'.", "   05 SRC-N PIC 9(4) VALUE 7.",
             "   05 SRC-B PIC X(4) VALUE 'BBBB'.", "01 TBL.", "   05 ELEM PIC X(12) OCCURS 2.",
             "01 G1.", "   05 SUB1.", "      10 DUP PIC X(12) VALUE 'GGGGGGGGGGGG'.",
             "01 G2.", "   05 DUP PIC X(12) VALUE 'HHHHHHHHHHHH'.",
             "LOCAL-STORAGE SECTION.", "01 L-BUF PIC X(12).", "LINKAGE SECTION.", "01 L-VIEW.",
             "   05 V-TXT PIC X(4).", "   05 V-NUM PIC 9(4).", "   05 V-END PIC X(4).", "01 L-PAIR.",
             "   05 P-NUM PIC 9(4).", "   05 P-TXT PIC X(4).", "01 L-OTHER PIC X(12).",
             f"PROCEDURE DIVISION{using}.", *(f"    {s}" for s in body), "    GOBACK."]  # fmt: skip
    return "".join(" " * 7 + ln + "\n" for ln in lines)


_BODY = ["SET ADDRESS OF L-VIEW TO ADDRESS OF SRC-REC", "DISPLAY V-TXT V-NUM V-END", "MOVE 'WXYZ' TO V-TXT",
         "ADD 1 TO V-NUM", "DISPLAY SRC-A SRC-N", "MOVE 'QQQQ' TO SRC-B", "DISPLAY V-END",
         "SET ADDRESS OF L-PAIR TO ADDRESS OF SRC-N", "DISPLAY P-NUM P-TXT", "ADD 1 TO P-NUM", "DISPLAY SRC-N",
         "SET ADDRESS OF L-VIEW TO ADDRESS OF L-BUF", "INITIALIZE L-VIEW", "MOVE 'LOC1' TO V-TXT",
         "DISPLAY '[' L-BUF ']'"]  # fmt: skip
_OUT = "AAAA0007BBBB\nWXYZ0008\nQQQQ\n0008QQQQ\n0009\n[LOC10000    ]\n"


def _translate(src: str):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t11114sa"))
    (tmp / "ADDR.cbl").write_text(src)
    project = tmp / "project"
    (project / "src/main/java/t/service").mkdir(parents=True)
    return P.translate(tmp / "ADDR.cbl", [], "public class AddrService {\n}\n", "t", None, project)


def test_set_address_of_an_item_translates_and_each_entry_undoes_it():
    r = _translate(_prog(_BODY))
    assert r.stats["holes"] == [], r.stats["holes"]
    assert r.java.count("DetMvs.setAddressOfItem(") == 3 and ".unalias();" in r.java


@pytest.mark.parametrize(
    ("body", "using", "why"),
    [
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF ELEM OF TBL (2)"], "", "a table element"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF DUP"], "", "ambiguous"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF DUP OF NOWHERE"], "", "DUP"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF ELEM(2)"], "", "a table element"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF SRC-REC"], " USING L-VIEW", "a USING or RETURNING item"),
        # #11114 (address-of-record): the target must be a LINKAGE 01 record, no burned program names another
        (["SET ADDRESS OF V-TXT TO ADDRESS OF SRC-REC"], "", "a subordinate item is an offset into its record"),
        (["SET ADDRESS OF SRC-REC TO ADDRESS OF L-BUF"], "", "not a LINKAGE 01 record"),
    ],
)
def test_the_forms_left_out_are_refused_by_name(body, using, why):
    holes = _translate(_prog(body, using)).stats["holes"]
    assert len(holes) == 1 and why in holes[0], holes


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.slow(reason="may pay the one-time javac of the cobolrt runtime (#5668)")
@pytest.mark.parametrize("mode", ["bytes", "groups"])
def test_the_record_reads_and_writes_the_item_s_bytes(mode, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    got = tdp._java_run_batch("ADDR", _prog(_BODY), tmp_path, [], mode != "bytes", mode == "groups")
    assert got == _OUT


# qualified sources (OF / IN, several levels, a name two records hold) and sources in LINKAGE: a USING record, a record a
# SET ADDRESS OF placed (its 01 and an item inside it), DBB epscsmrd's `ADDRESS OF item OF DFHCOMMAREA`
_QUALIFIED = ["SET ADDRESS OF L-OTHER TO ADDRESS OF DUP OF SUB1 IN G1", "DISPLAY L-OTHER",
              "SET ADDRESS OF L-OTHER TO ADDRESS OF DUP IN G2", "DISPLAY L-OTHER",
              "SET ADDRESS OF L-OTHER TO ADDRESS OF SRC-REC", "SET ADDRESS OF L-VIEW TO ADDRESS OF L-OTHER",
              "DISPLAY V-TXT V-NUM", "SET ADDRESS OF L-PAIR TO ADDRESS OF V-NUM OF L-VIEW", "DISPLAY P-TXT",
              "MOVE 'ZZZZ' TO P-TXT", "DISPLAY SRC-B"]  # fmt: skip
_QUALIFIED_OUT = "GGGGGGGGGGGG\nHHHHHHHHHHHH\nAAAA0007\nBBBB\nZZZZ\n"


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.slow(reason="may pay the one-time javac of the cobolrt runtime (#5668)")
def test_a_qualified_source_and_a_source_in_linkage(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    assert tdp._java_run_batch("ADDR", _prog(_QUALIFIED), tmp_path, []) == _QUALIFIED_OUT


def test_a_linkage_source_is_guarded_and_a_using_one_is_not():
    guarded = _translate(_prog(["SET ADDRESS OF L-VIEW TO ADDRESS OF P-TXT OF L-PAIR"]))
    assert guarded.stats["holes"] == [] and ".storage().aliased()" in guarded.java
    using = _translate(_prog(["SET ADDRESS OF L-VIEW TO ADDRESS OF P-TXT OF L-PAIR"], " USING L-PAIR"))
    assert using.stats["holes"] == [] and ".aliased()" not in using.java


def test_set_pointer_to_the_address_of_a_qualified_item_parses_with_its_qualifiers():
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import stmt as S

    text = "SET PTR TO ADDRESS OF DUP IN SUB1 OF G1."
    s = S._set(E.Parser(E.tokenize(text)), text, 1)
    assert s.kind == "SET-POINTER" and s.data["of"] == "DUP" and s.data["of_ref"].qualifiers == ["SUB1", "G1"]
    # a qualified pointer (not an ADDRESS OF) stays refused (register X47)
    text = "SET ADDRESS OF L-VIEW TO PTR OF G1."
    h = S._set(E.Parser(E.tokenize(text)), text, 1)
    assert h.kind == "HOLE"


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_a_source_in_a_linkage_record_with_no_address_stops_by_name(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    src = _prog(["SET ADDRESS OF L-VIEW TO ADDRESS OF P-TXT OF L-PAIR", "DISPLAY V-TXT"])
    with pytest.raises(subprocess.CalledProcessError) as e:
        tdp._java_run_batch("ADDR", src, tmp_path, [])
    assert "L-PAIR, which has no address here" in e.value.stderr


def test_the_cics_lane_takes_a_qualified_source_in_both_set_forms(tmp_path):
    source = lane.PROGRAM.replace(
        "SET ADDRESS OF OTHER-MESSAGE TO ADDRESS OF CACHE-MESSAGE.",
        "SET ADDRESS OF OTHER-MESSAGE TO\n               ADDRESS OF ZF-DATA OF ZF-RECORD.",
    ).replace("SET CACHE-ADDRESS TO ADDRESS OF OTHER-MESSAGE.", "SET CACHE-ADDRESS TO ADDRESS OF ZF-DATA IN ZF-RECORD.")
    source = source.replace(
        "       LINKAGE SECTION.",
        "       01  ZF-RECORD.\n           02  ZF-PREFIX      PIC  X(08).\n           02  ZF-DATA        PIC  X(32).\n"
        "       LINKAGE SECTION.",
        1,
    )
    r = lane._translate(tmp_path, source)
    assert r.stats["holes"] == [], r.stats["holes"]
    assert "DetCics.setAddressOfItem(task, " in r.java and "DetCics.setPointerToItem(task, " in r.java


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_a_record_longer_than_the_storage_after_the_item_is_refused_at_run_time(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    src = _prog(["SET ADDRESS OF L-VIEW TO ADDRESS OF SRC-B", "DISPLAY V-TXT"])
    with pytest.raises(subprocess.CalledProcessError) as e:
        tdp._java_run_batch("ADDR", src, tmp_path, [])
    assert "longer than the storage after the item" in e.value.stderr


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker") or tdp._java() is None,
                    reason="needs Docker and a JDK 17 (JAVA_HOME / JDK_17)")  # fmt: skip
def test_the_expected_output_is_gnucobols(tmp_path):
    assert tdp._cobol(_prog(_BODY), tmp_path) == _OUT


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker") or tdp._java() is None,
                    reason="needs Docker and a JDK 17 (JAVA_HOME / JDK_17)")  # fmt: skip
def test_the_qualified_output_is_gnucobols(tmp_path):
    assert tdp._cobol(_prog(_QUALIFIED), tmp_path) == _QUALIFIED_OUT
