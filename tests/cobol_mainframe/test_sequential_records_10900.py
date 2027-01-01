"""#10900: a sequential file's record is generated as a plain class with the codec the VSAM entities have.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, READ statement, INTO phrase): the record is moved to the area as if
by a MOVE, so an area of the record's length says what the FD's bytes are. Each case below is one file of a program."""

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import ClassNames
from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import RepositoryForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_sequential_forge import SequentialForge


def _record(name, *fields, area=None, file="cbl/P.cbl"):
    """`fields`: (name, PICTURE, bytes)."""
    rows, offset = [], 0
    for field, pic, width in fields:
        rows.append(
            {
                "name": field,
                "pic": pic,
                "class": "X" if pic[0] == "X" else "9",
                "usage": None,
                "offset": offset,
                "bytes": width,
                "occurs": None,
            }
        )
        offset += width
    rec = {"record": name, "file": file, "layout": {"bytes": offset, "fields": rows}}
    return {**rec, "area": area} if area else rec


SHORT_FD = _record("IN-REC", ("IN-ID", "X(8)", 8), ("IN-REST", "X(32)", 32))
STOCK = (("STOCK-ID", "X(8)", 8), ("STOCK-VALUE", "S9(7)V99", 9), ("STOCK-NOTE", "X(23)", 23))
LINE_FD = _record("PRINT-REC", ("PRINT-REC", "X(40)", 40))


def _forge(*files, stores=(), taken=()):
    names = ClassNames()
    for t in taken:
        names.claim(t)
    facts = [{"program": p, "name": n, "assign": n, "line": 7, "records": list(r)} for p, n, *r in files]
    estate = {"sections": {"sequential_files": {"facts": facts}, "vsam_stores": {"facts": list(stores)}}}
    programs = {p for p, *_ in files}
    repos = RepositoryForge(estate, {p: {"program": {"file": p}} for p in programs}, "com.x", names=names)
    return SequentialForge(estate, repos, names)


def test_the_one_finer_area_gives_the_class_its_fields_and_a_codec():
    forge = _forge(("cbl/P.cbl", "IN-FILE", SHORT_FD, _record("STOCK-RECORD", *STOCK, area="INTO", file="cpy/S.cpy")))
    ((name, java),) = forge.sources().items()
    assert name == "StockRecord"
    assert "package com.x.entity.sequential;" in java and "import com.x.entity.vsam.CobolRecords;" in java
    assert "private BigDecimal stockValue;" in java
    assert "public static StockRecord fromRecord(byte[] rec" in java and "public byte[] toRecord(" in java
    assert "@Column" not in java and "@Entity" not in java and "VSAM" not in java
    assert "IN-FILE of cbl/P.cbl:7." in java


def test_the_lines_of_a_report_are_not_a_record():
    head = _record("HEAD-LINE", ("H-TITLE", "X(30)", 30), ("H-PAGE", "9(10)", 10), area="FROM")
    body = _record("BODY-LINE", ("B-NAME", "X(20)", 20), ("B-SUM", "9(20)", 20), area="FROM")
    assert _forge(("cbl/P.cbl", "PRINT-FILE", LINE_FD, head, body)).sources() == {}


def test_a_record_of_one_field_gets_no_class():
    assert _forge(("cbl/P.cbl", "PRINT-FILE", LINE_FD)).sources() == {}


def test_every_record_of_a_file_with_several_has_its_class():
    trailer = _record("TRAILER-REC", ("T-ID", "X(8)", 8), ("T-COUNT", "9(32)", 32))
    assert set(_forge(("cbl/P.cbl", "IN-FILE", SHORT_FD, trailer)).sources()) == {"InRec", "TrailerRec"}


def test_programs_that_share_a_layout_share_the_class():
    (record,) = _forge(("cbl/P.cbl", "IN-FILE", SHORT_FD), ("cbl/Q.cbl", "OTHER", SHORT_FD)).records
    assert [u["program"] for u in record.users] == ["cbl/P.cbl", "cbl/Q.cbl"]


def test_a_record_an_entity_has_is_not_generated_again():
    stock = _record("STOCK-RECORD", *STOCK, file="cpy/S.cpy")
    user = {"kind": "batch", "program": "cbl/P.cbl", "name": "MASTER", "via": None, "records": [stock]}
    store = {"dataset": "APP.STOCK", "organization": "INDEXED", "key_offset": 0, "key_length": 8, "record_max": 40,
             "users": [user]}  # fmt: skip
    forge = _forge(("cbl/P.cbl", "IN-FILE", SHORT_FD, {**stock, "area": "INTO"}), stores=[store])
    assert [s.entity for s in forge.repos.stores] == ["StockRecord"] and forge.sources() == {}


@pytest.mark.parametrize(("taken", "name"), [((), "InRec"), (("InRec",), "InFileInRec")])
def test_a_name_another_class_has_is_left_to_it(taken, name):
    assert set(_forge(("cbl/P.cbl", "IN-FILE", SHORT_FD), taken=taken).sources()) == {name}
