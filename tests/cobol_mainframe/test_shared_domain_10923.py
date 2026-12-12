"""The shared domain plan and glossary seeded from an estate's copybooks (#10923)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    """Fixed-format text: a line starting with a level or a division header goes in area A / B."""
    return "".join(f"       {line}\n" for line in lines)


def _program(name: str, *storage: str) -> str:
    return _cobol(
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {name}.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *storage,
        "PROCEDURE DIVISION.",
        "    GOBACK.",
    )


def _estate(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


CUSTOMER = _cobol(
    "01 CUSTOMER-RECORD.",
    "   05 CUST-ID          PIC 9(6).",
    "   05 CUST-STATUS      PIC X.",
    "      88 CUST-ACTIVE   VALUE 'A'.",
    "      88 CUST-CLOSED   VALUE 'C' 'X'.",
    "   05 FILLER           PIC X(3).",
    "   05 CUST-PHONE       PIC X(10) OCCURS 2.",
    "   05 CUST-DATE        PIC 9(8).",
    "   05 CUST-DATE-PARTS REDEFINES CUST-DATE.",
    "      10 CUST-YEAR     PIC 9(4).",
    "      10 CUST-REST     PIC 9(4).",
    "   05 CUST-CLASS       PIC X.",
)


def _records(plan: dict) -> dict[str, dict]:
    return {r["java"]: r for r in plan["records"]}


def _fields(record: dict) -> dict[str, dict]:
    return {f["cobol"]: f for f in record["fields"]}


def test_a_record_two_programs_copy_is_one_shared_class(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/CUSTOMER.cpy": CUSTOMER,
            "cpy/ALONE.cpy": _cobol("01 ALONE-AREA.", "   05 ALONE-X PIC X."),
            "cbl/A.cbl": _program("A", "COPY CUSTOMER.", "COPY ALONE."),
            "cbl/B.cbl": _program("B", "COPY CUSTOMER."),
        },
    )
    plan, glossary = SD.seed(estate)
    records = _records(plan)
    customer = records["Customer"]
    assert customer["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert customer["shared"] and not customer["conflict"]
    assert customer["package"] == "domain.customer"
    assert not records["AloneArea"]["shared"]
    fields = _fields(customer)
    assert fields["CUST-ID"]["java"] == "id"
    assert fields["CUST-CLASS"]["java"] == "classValue"  # `class` is a Java word
    assert "java" not in fields["FILLER"]
    assert fields["CUST-PHONE"]["occurs"] == 2
    enum = fields["CUST-STATUS"]["enum"]
    assert enum["java"] == "CustomerStatus"
    assert [(c["java"], c["values"]) for c in enum["constants"]] == [("ACTIVE", ["'A'"]), ("CLOSED", ["'C'", "'X'"])]
    variant = records["DateParts"]  # the REDEFINES is a record of its own, referenced by the field
    assert variant["redefines"] == "CUST-DATE"
    assert fields["CUST-DATE-PARTS"]["record"] == variant["id"]
    assert fields["CUST-DATE-PARTS"]["type"] == "DateParts"
    assert glossary["names"]["cpy/CUSTOMER.cpy/CUSTOMER-RECORD/CUST-ID"]["java"] == "id"
    assert plan["unreadable"] == []


def test_replacing_renames_stay_one_record_and_a_changed_layout_is_a_conflict(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/PART.cpy": _cobol("01 :P:-PART.", "   05 :P:-CODE PIC X(4)."),
            "cbl/A.cbl": _program(
                "A", "COPY PART REPLACING ==:P:== BY ==IN==.", "COPY PART REPLACING ==:P:== BY ==OUT==."
            ),
            "cbl/B.cbl": _program("B", "COPY PART REPLACING ==:P:== BY ==IN==."),
            "cbl/C.cbl": _program("C", "COPY PART REPLACING ==:P:== BY ==IN== ==X(4)== BY ==X(8)==."),
        },
    )
    plan, _ = SD.seed(estate)
    first, second = plan["records"]
    assert first["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert first["aliases"] == ["OUT-PART"]
    assert first["fields"][0]["aliases"] == ["OUT-CODE"]
    assert second["programs"] == ["cbl/C.cbl"]
    assert first["conflict"] and second["conflict"]
    assert first["java"] != second["java"]
    assert (first["size"], second["size"]) == (4, 8)


def test_items_a_program_adds_after_the_copy_are_not_part_of_the_record(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/COMM.cpy": _cobol("01 SHARED-COMMAREA.", "   05 COMM-USER PIC X(8)."),
            "cbl/A.cbl": _program("A", "COPY COMM.", "   05 A-OWN PIC X(100)."),
            "cbl/B.cbl": _program("B", "COPY COMM."),
        },
    )
    plan, _ = SD.seed(estate)
    (record,) = plan["records"]
    assert [f["cobol"] for f in record["fields"]] == ["COMM-USER"]
    assert record["size"] == 8 and record["shared"] and not record["conflict"]


def test_nested_copy_loose_items_and_screen_maps(tmp_path):
    bms = "".join(
        [
            "MENU     DFHMSD TYPE=&SYSPARM,LANG=COBOL,MODE=INOUT\n",
            "MENUM    DFHMDI SIZE=(24,80)\n",
            "OPT      DFHMDF POS=(1,1),LENGTH=1\n",
            "         DFHMSD TYPE=FINAL\n",
        ]
    )
    estate = _estate(
        tmp_path,
        {
            "cpy/OUTER.cpy": _cobol("01 ORDER-AREA.", "   05 ORDER-SHIP.", "      COPY ADDR."),
            "cpy/ADDR.cpy": _cobol("10 ADDR-BLOCK.", "   15 ADDR-CITY PIC X(10)."),
            "cpy/CODES.cpy": _cobol("01 SORT-CODE PIC 9(6).", "01 BANK-NAME PIC X(8)."),
            "maps/MENU.bms": bms,
            "cbl/A.cbl": _program("A", "COPY OUTER.", "COPY CODES.", "COPY MENU.", "COPY DFHAID."),
        },
    )
    plan, _ = SD.seed(estate)
    assert plan["unreadable"] == []
    assert plan["screen_maps"] == ["MENU"]
    assert sorted({r["copybook"] for r in plan["records"]}) == ["cpy/ADDR.cpy", "cpy/CODES.cpy", "cpy/OUTER.cpy"]
    records = _records(plan)
    ship = records["OrderArea"]["fields"][0]
    assert ship["fields"][0]["type"] == "AddrBlock"
    assert [(f["cobol"], f["size"]) for f in records["Codes"]["fields"]] == [("SORT-CODE", 6), ("BANK-NAME", 8)]


def test_colliding_names_and_unreadable_programs_are_kept_apart_and_listed(tmp_path):
    record = _cobol(
        "01 CUSTOMER-RECORD.", "   05 CUST-ID PIC 9(6).", "   05 CUSTID  PIC 9(6).", "   05 CUST-I-D PIC 9."
    )
    estate = _estate(
        tmp_path,
        {
            "one/CUST.cpy": record,
            "two/CUSTB.cpy": record,
            "cbl/A.cbl": _program("A", "COPY CUST."),
            "cbl/B.cbl": _program("B", "COPY CUSTB."),
            "cbl/BROKEN.cbl": _program("BROKEN", "COPY NOSUCH."),
        },
    )
    plan, _ = SD.seed(estate)
    assert sorted(r["java"] for r in plan["records"]) == ["Customer", "Customer2"]
    javas = [f["java"] for f in plan["records"][0]["fields"]]
    assert len(set(javas)) == len(javas)
    (broken,) = plan["unreadable"]
    assert broken["program"] == "cbl/BROKEN.cbl" and "NOSUCH" in broken["reason"]


def test_a_reviewed_name_wins_and_a_rerun_is_identical(tmp_path):
    estate = _estate(
        tmp_path / "estate",
        {
            "cpy/CUSTOMER.cpy": CUSTOMER,
            "cbl/A.cbl": _program("A", "COPY CUSTOMER."),
        },
    )
    out, again = tmp_path / "out", tmp_path / "again"
    assert SD.main([str(estate), "--out", str(out)]) == 0
    assert SD.main([str(estate), "--out", str(again)]) == 0
    for name in ("domain_plan.json", "glossary.json"):
        assert (out / name).read_bytes() == (again / name).read_bytes()
    glossary = json.loads((out / "glossary.json").read_text(encoding="utf-8"))
    names = glossary["names"]
    names["cpy/CUSTOMER.cpy/CUSTOMER-RECORD"].update({"java": "Client", "status": "reviewed"})
    # a reviewed field name is reserved: the field that would have taken it moves aside
    names["cpy/CUSTOMER.cpy/CUSTOMER-RECORD/CUST-DATE"].update({"java": "id", "status": "reviewed"})
    names["cpy/GONE.cpy/OLD"] = {"java": "Old", "kind": "class", "status": "reviewed"}
    del names["cpy/CUSTOMER.cpy/CUSTOMER-RECORD/CUST-ID"]
    plan, updated = SD.seed(estate, previous=glossary)
    customer = _records(plan)["Client"]
    assert _fields(customer)["CUST-DATE"]["java"] == "id"
    assert _fields(customer)["CUST-ID"]["java"] == "id2"
    assert updated["names"]["cpy/CUSTOMER.cpy/CUSTOMER-RECORD"]["status"] == "reviewed"
    assert updated["names"]["cpy/GONE.cpy/OLD"]["java"] == "Old"


def test_the_prompt_section_names_a_cases_records_and_only_those(tmp_path):
    other = _cobol("       01  ORDER-RECORD.", "           05 ORDER-ID PIC 9(4).")
    root = _estate(
        tmp_path,
        {
            "cpy/CUSTREC.cpy": CUSTOMER,
            "cpy/ORDREC.cpy": other,
            "cbl/AAA.cbl": _program("AAA", "       COPY CUSTREC."),
            "cbl/BBB.cbl": _program("BBB", "       COPY CUSTREC."),
            "cbl/CCC.cbl": _program("CCC", "       COPY ORDREC."),
        },
    )
    plan, _ = SD.seed(root)
    text = SD.prompt_section(plan, ["cbl/AAA.cbl"], {"Customer": ["/w/Customer.java"]})
    assert "### `Customer` (`domain.custrec`)" in text
    assert "Also used by `cbl/BBB.cbl`." in text and "Order" not in text
    assert "**Already written:** `/w/Customer.java`" in text
    assert "`CUST-ID` -> `id` (PIC 999999)" in text and "FILLER" not in text
    assert "enum `" in text and "'C' / 'X'" in text
    assert "OCCURS 2" in text and "OCCURS 1" not in text
    assert "redefines `CUST-DATE`" in text
    assert "Only this case uses it." in SD.prompt_section(plan, ["cbl/CCC.cbl"])
    assert "No record of an estate copybook" in SD.prompt_section(plan, ["cbl/NONE.cbl"])


def test_the_prompt_section_names_an_unreadable_program_and_a_layout_conflict():
    record = {"java": "Customer", "package": "domain.customer", "cobol": "CUSTOMER-RECORD", "copybook": "C.cpy",
              "size": None, "aliases": [], "programs": ["a.cbl"], "shared": False, "conflict": True, "fields": []}  # fmt: skip
    plan = {"records": [record], "unreadable": [{"program": "b.cbl", "reason": "Refused: no"}]}
    text = SD.prompt_section(plan, ["a.cbl", "b.cbl"])
    assert "**Not in the plan:** `b.cbl` could not be read (Refused: no)." in text
    assert "do not merge" in text
