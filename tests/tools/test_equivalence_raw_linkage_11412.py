"""#11412: a `hex:<hex>` parm is the program's LINKAGE record itself, with no halfword length (MQSATMC takes MQTMC2,
732 bytes, from a trigger monitor; a z/OS PARM is at most 100). The COBOL driver passes the bytes as they are; the det
port copies them to the record when the record is too big to be a PARM, and writes a PARM as before otherwise.

MQSACB2 / MQSACB3 (a callback consumer the queue manager enters with five USING records) take `hex:<a>|<b>|...`, one image
per record in USING order; an MQ case may state `connected` (the task is entered on its registrar's connection)."""

from __future__ import annotations

import re
from pathlib import Path

import equivalence
import equivalence_mq
import pytest

IMAGE = bytes(range(256)) * 2 + b"\x40" * 220  # 732 bytes


def test_a_hex_parm_is_the_record_whole_in_16_byte_pieces():
    lines = equivalence.raw_linkage_lines("hex:" + IMAGE.hex().upper())
    assert lines[0] == "01  JCL-PARM."
    got = b"".join(bytes.fromhex(re.search(r"X'([0-9A-F]+)'", ln).group(1)) for ln in lines[1:])
    assert got == IMAGE
    assert len(lines) == 1 + 46 and all(
        re.fullmatch(r"    05 PIC X\(\d+\) VALUE X'[0-9A-F]+'\.", ln) for ln in lines[1:]
    )


@pytest.mark.parametrize("bad", ["hex:", "hex:ABC", "hex:ZZ", "hex:41 42"])
def test_a_malformed_hex_parm_is_refused(bad):
    with pytest.raises(SystemExit):
        equivalence.raw_linkage_lines(bad)


def test_the_driver_passes_a_hex_parm_without_a_length_and_a_text_parm_as_before():
    raw = equivalence.cobol_driver("MQSATMC", "hex:" + "41" * 40)
    assert "PARM-LEN" not in raw and "USING JCL-PARM" in raw
    text = equivalence.cobol_driver("PROG", "ABC")
    assert "PARM-LEN PIC S9(4) COMP VALUE 3" in text and "X'" not in text
    assert "USING" not in equivalence.cobol_driver("PROG", None)


def _runbatch(tmp_path, size, stem="P"):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / f"{stem}.cbl"
    src.write_text(
        f"       IDENTIFICATION DIVISION.\n       PROGRAM-ID. {stem}.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n       01  W PIC X.\n       LINKAGE SECTION.\n"
        f"       01  LK PIC X({size}).\n       PROCEDURE DIVISION USING LK.\n       0000-MAIN.\n"
        "           MOVE 'A' TO W\n           GOBACK.\n",
        encoding="ascii",
    )
    res = P.translate(src, [], "public class S {\n}\n", "pkg")
    return res.java


@pytest.mark.parametrize(
    "stem, size, raw", [("P", 10, False), ("P", 732, False), ("mqsatmc", 732, True), ("MQSATMC", 10, True)]
)
def test_only_a_listed_program_takes_the_raw_image(tmp_path, stem, size, raw):
    java = _runbatch(tmp_path, size, stem)
    assert "parmText.length >> 8" in java  # a PARM is still written the same way
    assert ('startsWith("hex:")' in java) is raw


def test_several_images_are_several_driver_records_passed_in_order():
    parm = "hex:" + "|".join(["00000001", "41" * 20, "F0" * 3])
    assert equivalence.raw_linkage_images(parm) == ["00000001", "41" * 20, "F0" * 3]
    lines = equivalence.raw_linkage_lines(parm)
    assert [ln for ln in lines if ln.startswith("01")] == ["01  JCL-PARM.", "01  JCL-PARM-2.", "01  JCL-PARM-3."]
    src = equivalence.cobol_driver("MQSACB2", parm)
    call = src[src.index("CALL") :]
    assert re.findall(r"JCL-PARM(?:-\d)?", call) == ["JCL-PARM", "JCL-PARM-2", "JCL-PARM-3"]
    assert all(len(ln.rstrip()) <= 72 for ln in src.splitlines())  # the fixed-form source area


@pytest.mark.parametrize("bad", ["hex:41|", "hex:|41", "hex:41||42", "hex:41|4"])
def test_an_empty_or_odd_image_among_several_is_refused(bad):
    with pytest.raises(SystemExit):
        equivalence.raw_linkage_images(bad)


def test_a_listed_program_copies_each_image_to_its_using_record(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "MQSACB2.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. MQSACB2.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n       01  W PIC X.\n       LINKAGE SECTION.\n"
        "       01  LK-A PIC S9(9) COMP.\n       01  LK-B PIC X(8).\n"
        "       PROCEDURE DIVISION USING LK-A LK-B.\n       0000-MAIN.\n           MOVE 'A' TO W\n           GOBACK.\n",
        encoding="ascii",
    )
    java = P.translate(src, [], "public class S {\n}\n", "pkg").java
    assert 'parm.substring(4).split("[|]")' in java
    assert "rawRecs.length > 0" in java and "rawRecs.length > 1" in java and "rawRecs.length > 2" not in java
    assert "parmText.length >> 8" in java  # a PARM is still written the same way


def test_an_mq_case_may_state_it_is_connected_in_batch_mode_only():
    st = {"qmgr": "QM01", "mode": "batch", "connected": True, "queues": {"Q.A": {}}}
    lines = equivalence_mq.cfg(st, "ascii").splitlines()
    assert lines[:3] == ["QMGR QM01 37", "MODE BATCH", "CONNECTED"]
    assert "CONNECTED" not in equivalence_mq.cfg({**st, "connected": False}, "ascii")
    with pytest.raises(ValueError):
        equivalence_mq.cfg({**st, "mode": "cics"}, "ascii")


def test_both_models_read_a_connected_line_the_same_way():
    root = Path(__file__).resolve().parents[2]
    c = (root / "tests/equivalence/mq/ggmq.c").read_text()
    j = (root / "gitgalaxy/tools/cobol_to_java/det/cobolrt/mq/QueueManager.java").read_text()
    assert 'strncmp(line, "CONNECTED"' in c and "active_hconn = hconn_seq = 1" in c
    assert 'w[0].equals("CONNECTED")' in j and "activeHconn = 1;" in j and "hconnSeq = 1;" in j
