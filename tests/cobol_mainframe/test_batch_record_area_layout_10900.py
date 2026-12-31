"""#10900: a file a batch program reads INTO a copybook record is generated with the copybook's fields, not the FD's.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, READ statement, INTO phrase; WRITE statement, FROM phrase): the
record is moved to, or from, the area as if by a MOVE. A batch FD often names only the key and holds the rest as one field;
the area says what the rest is. A real galaxyscope scan of a small estate backs the tests: each program is one situation.
"""

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir
from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import RepositoryForge
from scan_server import scan_to_db

STOCK = """\
       01  STOCK-RECORD.
           05 STOCK-ID         PIC X(8).
           05 STOCK-VALUE      PIC S9(7)V99.
           05 FILLER           PIC X(23).
"""


def _program(name: str, working: str, *body: str, rest: str = "R-REST           PIC X(32).") -> str:
    lines = [
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {name}.",
        "ENVIRONMENT DIVISION.",
        "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.",
        f"    SELECT F ASSIGN TO {name}",
        "        ORGANIZATION IS INDEXED",
        "        ACCESS MODE IS DYNAMIC",
        "        RECORD KEY IS R-ID.",
        "DATA DIVISION.",
        "FILE SECTION.",
        "FD  F.",
        "01  R-REC.",
        "    05 R-ID             PIC X(8).",
        *(f"    05 {f}" for f in rest.split("|")),
        "WORKING-STORAGE SECTION.",
        *working.split("|"),
        "PROCEDURE DIVISION.",
        "000-MAIN.",
        *(f"    {s}" for s in body),
        "    STOP RUN.",
    ]
    return "".join(f"       {ln}\n" for ln in lines)


SHORT = "01  SHORT-AREA.|    05 S-ID             PIC X(8).|    05 S-A              PIC X(4).|    05 S-B              PIC X(4)."
BARE = "01  WS-LINE          PIC X(40)."
UNKEYED = "01  UNKEYED-AREA.|    05 U-A              PIC X(4).|    05 U-B              PIC X(6).|    05 U-C              PIC X(30)."

PROGRAMS = {
    "READINTO": _program("READINTO", "COPY STOCK.", "OPEN INPUT F.", "READ F INTO STOCK-RECORD.", "CLOSE F."),
    "WRITFROM": _program("WRITFROM", "COPY STOCK.", "OPEN OUTPUT F.", "WRITE R-REC FROM STOCK-RECORD.", "CLOSE F."),
    "REWRFROM": _program("REWRFROM", "COPY STOCK.", "OPEN I-O F.", "REWRITE R-REC FROM STOCK-RECORD.", "CLOSE F."),
    "NOAREA": _program("NOAREA", "COPY STOCK.", "OPEN INPUT F.", "READ F.", "CLOSE F."),
    "SHORTER": _program("SHORTER", SHORT, "OPEN INPUT F.", "READ F INTO SHORT-AREA.", "CLOSE F."),
    "PLAIN": _program("PLAIN", BARE, "OPEN INPUT F.", "READ F INTO WS-LINE.", "CLOSE F."),
    "KEYLOST": _program("KEYLOST", UNKEYED, "OPEN INPUT F.", "READ F INTO UNKEYED-AREA.", "CLOSE F."),
}


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    base = tmp_path_factory.mktemp("record_area")
    repo = base / "estate"
    files = {f"cbl/{name}.cbl": text for name, text in PROGRAMS.items()} | {"cpy/STOCK.cpy": STOCK}
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    return load_galaxy_ir(scan_to_db(repo, base / "scan")).vsam_stores()


def _user(stores, program):
    return next(u for s in stores for u in s["users"] if Path(u["program"]).stem == program)


def _chosen(stores, program):
    facts = [s for s in stores if any(Path(u["program"]).stem == program for u in s["users"])]
    files = {u["program"] for s in facts for u in s["users"]}
    estate = {"sections": {"vsam_stores": {"facts": facts}}}
    (store,) = RepositoryForge(estate, {p: {"program": {"file": p}} for p in files}, "p").stores
    return store


@pytest.mark.parametrize(("program", "how"), [("READINTO", "INTO"), ("WRITFROM", "FROM"), ("REWRFROM", "FROM")])
def test_the_area_is_a_record_of_the_file_and_gives_the_entity_its_fields(stores, program, how):
    fd, area = _user(stores, program)["records"]
    assert (fd["record"], fd.get("area")) == ("R-REC", None)
    assert (area["record"], area["area"], Path(area["file"]).name) == ("STOCK-RECORD", how, "STOCK.cpy")
    store = _chosen(stores, program)
    assert store.record == "STOCK-RECORD"
    assert [f.jtype for f in store.fields if f.cobol == "STOCK-VALUE"] == ["BigDecimal"]
    assert store.key.cobol == "STOCK-ID"


@pytest.mark.parametrize("program", ["NOAREA", "SHORTER"])
def test_without_an_area_of_the_records_length_the_fd_is_the_only_record(stores, program):
    assert [r["record"] for r in _user(stores, program)["records"]] == ["R-REC"]
    assert _chosen(stores, program).record == "R-REC"


def test_an_area_that_says_less_than_the_fd_does_not_replace_it(stores):
    assert _chosen(stores, "PLAIN").record == "R-REC"


def test_an_area_in_which_the_key_is_no_field_does_not_replace_the_fd(stores):
    store = _chosen(stores, "KEYLOST")
    assert (store.record, store.key.cobol) == ("R-REC", "R-ID")
