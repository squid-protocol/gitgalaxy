"""#10900: a sequential file's record is generated as a plain class with the codec the VSAM entities have.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, READ statement, INTO phrase): the record is moved to the area as if
by a MOVE, so an area of the record's length says what the FD's bytes are. Each case below is one file of a program."""

import os
import subprocess
from pathlib import Path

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


# ---- tables: a real scan of one program, and the generated classes run ---------------------------------------------
TABLES = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. TABS.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TAB-FILE ASSIGN TO TABDD.
           SELECT VAR-FILE ASSIGN TO VARDD.
       DATA DIVISION.
       FILE SECTION.
       FD  TAB-FILE.
       01  TAB-REC.
           05 TEXT             PIC X(4).
           05 REC              PIC X(2).
           05 MONTHS           PIC S9(3)V99 OCCURS 3 TIMES.
           05 REGION OCCURS 2 TIMES.
              10 REGION-NAME   PIC X(3).
              10 SHOP OCCURS 2 TIMES.
                 15 SALES      PIC S9(5)V99 COMP-3.
                 15 STAFF      PIC 9(2).
           05 TAIL             PIC X(1).
       FD  VAR-FILE.
       01  VAR-REC.
           05 VAR-COUNT        PIC 9(2).
           05 VAR-ITEM         PIC X(5) OCCURS 1 TO 9 TIMES
                               DEPENDING ON VAR-COUNT.
       PROCEDURE DIVISION.
       000-MAIN.
           OPEN INPUT TAB-FILE.
           READ TAB-FILE.
           CLOSE TAB-FILE.
           STOP RUN.
"""

DRIVER = """\
import com.x.entity.sequential.TabRec;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.TreeSet;

public class Driver {
    public static void main(String[] a) {
        var cs = StandardCharsets.ISO_8859_1;
        TabRec r = new TabRec();
        r.setText("ABCD");
        r.setRec("XY");
        r.setMonths(List.of(new BigDecimal("1.25"), new BigDecimal("-2.50")));
        for (int i = 1; i <= 2; i++) {
            TabRec.Region region = new TabRec.Region();
            region.setRegionName("R" + i);
            for (int j = 1; j <= 2; j++) {
                TabRec.Region.Shop shop = new TabRec.Region.Shop();
                shop.setSales(new BigDecimal(i * 100 + j + ".75"));
                shop.setStaff(i * 10 + j);
                region.getShop().add(shop);
            }
            r.getRegion().add(region);
        }
        byte[] first = r.toRecord(cs);
        TabRec back = TabRec.fromRecord(first, cs);
        System.out.println(first.length + " " + back.getText() + back.getRec() + " " + back.getMonths());
        for (TabRec.Region region : back.getRegion()) {
            for (TabRec.Region.Shop shop : region.getShop()) {
                System.out.println(region.getRegionName().trim() + " " + shop.getSales() + " " + shop.getStaff());
            }
        }
        back.getRegion().get(1).getShop().get(0).setStaff(99);
        byte[] second = back.toRecord(cs);
        var moved = new TreeSet<Integer>();
        for (int i = 0; i < first.length; i++) {
            if (first[i] != second[i]) {
                moved.add(i);
            }
        }
        System.out.println("moved " + moved);
        back.getRegion().add(new TabRec.Region());
        try {
            back.toRecord(cs);
        } catch (IllegalArgumentException e) {
            System.out.println(e.getMessage());
        }
    }
}
"""


@pytest.fixture(scope="module")
def table_forge(tmp_path_factory):
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir
    from gitgalaxy.tools.cobol_to_java.java_target import JavaTarget
    from scan_server import scan_to_db

    base = tmp_path_factory.mktemp("tables")
    (base / "estate" / "cbl").mkdir(parents=True)
    (base / "estate" / "cbl" / "TABS.cbl").write_text(TABLES, encoding="utf-8")
    facts = load_galaxy_ir(scan_to_db(base / "estate", base / "scan")).sequential_files()
    estate = {"sections": {"sequential_files": {"facts": facts}}}
    target = JavaTarget()
    target.java.data_classes = "plain"  # no Lombok: javac alone compiles it
    repos = RepositoryForge(estate, {"T": {"program": {"file": facts[0]["program"]}}}, "com.x", target)
    return SequentialForge(estate, repos, ClassNames())


def _javac() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def test_the_facts_name_the_groups_that_repeat_a_field(table_forge):
    (tab, _) = table_forge.records
    tables = {f["name"]: [(t["name"], t["offset"], t["stride"], t["times"]) for t in f.get("tables", [])]
              for f in tab.layout["fields"]}  # fmt: skip
    assert tab.layout["bytes"] == 52
    assert tables["TEXT"] == tables["MONTHS"] == tables["TAIL"] == []
    assert tables["REGION-NAME"] == [("REGION", 21, 15, 2)]
    assert tables["STAFF"] == [("REGION", 21, 15, 2), ("SHOP", 24, 6, 2)]


def test_a_table_is_a_list_and_a_group_that_occurs_a_list_of_rows(table_forge):
    java = table_forge.sources()["TabRec"]
    assert "private List<BigDecimal> months" in java and "private List<Region> region" in java
    assert "public static class Region {" in java and "private List<Shop> shop" in java


def test_a_record_of_varying_length_has_its_fields_and_says_why_it_has_no_codec(table_forge):
    java = table_forge.sources()["VarRec"]
    assert "private List<String> varItem" in java and "fromRecord" not in java
    assert "OCCURS DEPENDING ON" in java


@pytest.mark.skipif(_javac() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_each_row_is_read_from_and_written_to_its_own_bytes(table_forge, tmp_path):
    files = {f"com/x/entity/sequential/{n}.java": j for n, j in table_forge.sources().items()}
    files["com/x/entity/vsam/CobolRecords.java"] = table_forge.repos.records_source(needed=True)
    files["Driver.java"] = DRIVER
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    sources = [str(tmp_path / rel) for rel in files]
    done = subprocess.run([_javac() / "javac", "-encoding", "UTF-8", "-d", str(tmp_path / "out"), *sources],
                          capture_output=True, text=True, encoding="utf-8")  # fmt: skip
    assert done.returncode == 0, done.stderr
    ran = subprocess.run([_javac() / "java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",
                          str(tmp_path / "out"), "Driver"], capture_output=True, text=True, encoding="utf-8")  # fmt: skip
    assert ran.stdout.splitlines() == [
        "52 ABCDXY [1.25, -2.50, 0.00]",  # the month the list left out is an empty one
        "R1 101.75 11",
        "R1 102.75 12",
        "R2 201.75 21",
        "R2 202.75 22",
        "moved [43, 44]",  # the second region's first shop, and no other row
        "region holds 2, not 3",
    ], ran.stderr
