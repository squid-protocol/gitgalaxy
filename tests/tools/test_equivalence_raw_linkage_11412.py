"""#11412: a `hex:<hex>` parm is the program's LINKAGE record itself, with no halfword length (MQSATMC takes MQTMC2,
732 bytes, from a trigger monitor; a z/OS PARM is at most 100). The COBOL driver passes the bytes as they are; the det
port copies them to the record when the record is too big to be a PARM, and writes a PARM as before otherwise."""

from __future__ import annotations

import re

import equivalence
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
