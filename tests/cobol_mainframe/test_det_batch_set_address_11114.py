"""#11114: `SET ADDRESS OF record TO ADDRESS OF item` in a batch program (DBB epscsmrd line 3354).

The LINKAGE record views the item's storage from the item on (DetMvs.setAddressOfItem), WORKING-STORAGE or
LOCAL-STORAGE, whole record or subordinate item, until the next entry point's initialState() undoes it.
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


def _prog(body: list[str], using: str = "") -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. ADDR.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 SRC-REC.", "   05 SRC-A PIC X(4) VALUE 'AAAA'.", "   05 SRC-N PIC 9(4) VALUE 7.",
             "   05 SRC-B PIC X(4) VALUE 'BBBB'.", "01 TBL.", "   05 ELEM PIC X(12) OCCURS 2.",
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
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF L-OTHER"], "", "L-OTHER is a LINKAGE item"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF ELEM(2)"], "", "a table element"),
        (["SET ADDRESS OF L-VIEW TO ADDRESS OF SRC-REC"], " USING L-VIEW", "a USING or RETURNING item"),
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
