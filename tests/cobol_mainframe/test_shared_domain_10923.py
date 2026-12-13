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
            # another layout of the same record name: two classes
            "two/CUSTB.cpy": record.replace("PIC 9(6).", "PIC 9(8).", 1),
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


# ---- one class for the same layout declared in different copybooks (slice 3) ----


def _two(tmp_path, one, two, **more):
    """An estate where program A copies copybook ONE and program B copies copybook TWO."""
    return _estate(
        tmp_path,
        {
            "cpy/ONE.cpy": _cobol(*one),
            "cpy/TWO.cpy": _cobol(*two),
            "cbl/A.cbl": _program("A", "COPY ONE."),
            "cbl/B.cbl": _program("B", "COPY TWO."),
            **more,
        },
    )


def _record_of(prefix, last="NAME", pic="X(10)", extra=""):
    return (f"01 {prefix}-REC.", f"   05 {prefix}-ID PIC 9(6){extra}.", f"   05 {prefix}-{last} PIC {pic}.")


def test_the_same_layout_in_two_copybooks_is_one_class(tmp_path):
    estate = _two(tmp_path, _record_of("TRAN"), _record_of("DALY"))
    plan, glossary = SD.seed(estate)
    (record,) = plan["records"]
    assert (record["java"], record["copybook"], record["programs"]) == (
        "Tran",
        "cpy/ONE.cpy",
        ["cbl/A.cbl", "cbl/B.cbl"],
    )
    assert record["merged"] == [
        {"id": "cpy/TWO.cpy#1#1", "copybook": "cpy/TWO.cpy", "cobol": "DALY-REC", "programs": ["cbl/B.cbl"]}
    ]
    assert record["aliases"] == ["DALY-REC"] and record["shared"] and plan["near_matches"] == []
    assert _fields(record)["TRAN-ID"]["aliases"] == ["DALY-ID"]
    # each declaration keeps its own keys, with the one name
    names = glossary["names"]
    assert names["cpy/TWO.cpy/DALY-REC"]["java"] == "Tran"
    assert names["cpy/ONE.cpy/TRAN-REC/TRAN-NAME"]["java"] == names["cpy/TWO.cpy/DALY-REC/DALY-NAME"]["java"] == "name"
    assert SD.seed(estate, previous=glossary) == (plan, glossary)


def test_hyphenation_alone_does_not_keep_records_apart_and_01_less_copybooks_merge(tmp_path):
    fields = ("05 CUST-ID PIC 9(6).", "05 CUST-DOB-YYYYMMDD PIC X(10).")
    dashed = ("05 CUST-ID PIC 9(6).", "05 CUST-DOB-YYYY-MM-DD PIC X(10).")
    estate = _two(tmp_path, ("01 CUSTOMER-RECORD.", *fields), ("01 CUSTOMER-RECORD.", *dashed))
    plan, _ = SD.seed(estate)
    assert [r["java"] for r in plan["records"]] == ["Customer"]
    bare = _two(tmp_path / "bare", fields, dashed, **{
        "cbl/A.cbl": _program("A", "01 AREA-A.", "COPY ONE."),
        "cbl/B.cbl": _program("B", "01 AREA-B.", "COPY TWO."),
    })  # fmt: skip
    assert len(SD.seed(bare)[0]["records"]) == 1


def test_one_dates_parts_match_however_they_are_spelled(tmp_path):
    def date(name, day, month, year):
        return (f"01 {name}.", f"   05 {day} PIC 99.", f"   05 {month} PIC 99.", f"   05 {year} PIC 9999.")

    estate = _estate(
        tmp_path,
        {
            "cpy/ACC.cpy": _cobol(
                *date("OPENED", "OPENED-DAY", "OPENED-MONTH", "OPENED-YEAR"),
                *date("STATED", "STATED-DAY", "STATED-MONTH", "STATED-YEAR"),
            ),
            "cpy/INQ.cpy": _cobol(*date("DOB", "DOB-DD", "DOB-MM", "DOB-YYYY")),
            "cpy/YMD.cpy": _cobol(*date("REV", "REV-YY", "REV-MM", "REV-DD")),
            "cbl/A.cbl": _program("A", "COPY ACC."),
            "cbl/B.cbl": _program("B", "COPY INQ.", "COPY YMD."),
        },
    )
    plan, glossary = SD.seed(estate)
    records = {r["java"]: r for r in plan["records"]}
    assert sorted(records) == ["DateDmy", "Rev"]
    date_class = records["DateDmy"]
    assert date_class["package"] == "domain.common" and len(date_class["merged"]) == 2
    assert [f["java"] for f in date_class["fields"]] == ["day", "month", "year"]
    assert glossary["names"]["cpy/INQ.cpy/DOB/DOB-MM"]["java"] == "month"
    assert glossary["names"]["cpy/ACC.cpy/STATED"]["java"] == "DateDmy"
    # the other order is another class
    assert "merged" not in records["Rev"]


@pytest.mark.parametrize(
    ("other", "reason"),
    [
        (_record_of("B", pic="X(12)"), "same names, different layout"),
        (_record_of("B", extra=" COMP-3"), "same names, different layout"),
        (_record_of("B", pic="X(5) OCCURS 2"), "same names, different layout"),
        (_record_of("B", last="CODE"), "same layout, names differ: NAME / CODE"),
        ((*_record_of("B"), "      88 B-VIP VALUE 'V'."), "88 values differ"),
    ],
)
def test_a_near_match_is_reported_and_not_merged(tmp_path, other, reason):
    plan, _ = SD.seed(_two(tmp_path, _record_of("A"), other))
    assert [r["java"] for r in plan["records"]] == ["A", "B"]
    assert not any("merged" in r for r in plan["records"])
    assert plan["near_matches"] == [{"records": ["A", "B"], "reason": reason}]
    text = SD.prompt_section(plan, ["cbl/A.cbl"])
    assert f"Looks like `B` but is a separate class: {reason}." in text


def test_what_is_not_the_same_record_is_left_alone(tmp_path):
    unrelated = ("01 B-REC.", "   05 B-CODE PIC 9(6).", "   05 B-CITY PIC X(10).")
    plan, _ = SD.seed(_two(tmp_path / "unrelated", _record_of("A"), unrelated))
    assert len(plan["records"]) == 2 and plan["near_matches"] == []
    # one named item is no evidence
    plan, _ = SD.seed(_two(tmp_path / "one", ("01 A-REC.", "   05 A-ID PIC 9."), ("01 B-REC.", "   05 B-ID PIC 9.")))
    assert len(plan["records"]) == 2
    # one copybook's own groups are its author's business
    both = (*_record_of("A"), *_record_of("B"))
    plan, _ = SD.seed(
        _estate(tmp_path / "own", {"cpy/ONE.cpy": _cobol(*both), "cbl/A.cbl": _program("A", "COPY ONE.")})
    )
    assert len(plan["records"]) == 2 and plan["near_matches"] == []
    # a record in layout conflict is not merged with anything
    conflict = _two(tmp_path / "conflict", ("01 K-REC.", "   05 K-ID PIC :W:.", "   05 K-NAME PIC X."), (
        "01 J-REC.", "   05 J-ID PIC 9(6).", "   05 J-NAME PIC X."
    ), **{
        "cbl/A.cbl": _program("A", "COPY ONE REPLACING ==:W:== BY ==9(6)==."),
        "cbl/C.cbl": _program("C", "COPY ONE REPLACING ==:W:== BY ==9(8)==."),
    })  # fmt: skip
    plan, _ = SD.seed(conflict)
    assert len(plan["records"]) == 3 and not any("merged" in r for r in plan["records"])


def test_a_nested_record_is_compared_by_what_it_holds(tmp_path):
    def outer(name, pic):
        return (
            f"01 {name}-REC.",
            f"   05 {name}-ID PIC 9(6).",
            f"   05 {name}-ADDR.",
            f"      10 {name}-STREET PIC {pic}.",
            f"      10 {name}-TOWN PIC X(4).",
        )

    plan, _ = SD.seed(_two(tmp_path / "same", outer("A", "X(8)"), outer("B", "X(8)")))
    assert len([r for r in plan["records"] if r["copybook"] == "cpy/ONE.cpy"]) == len(plan["records"])
    ids = {r["id"] for r in plan["records"]}
    assert all(f["record"] in ids for r in plan["records"] for f in r["fields"] if f.get("record"))
    plan, _ = SD.seed(_two(tmp_path / "differ", outer("A", "X(8)"), outer("B", "X(9)")))
    assert not any("merged" in r for r in plan["records"])


def test_reviewed_names_decide_and_an_old_numbered_seed_is_replaced(tmp_path):
    estate = _two(tmp_path, _record_of("CUST"), _record_of("CUST"))
    old = {
        "cpy/ONE.cpy/CUST-REC": {"java": "Cust", "kind": "class", "status": "seeded"},
        "cpy/TWO.cpy/CUST-REC": {"java": "Cust2", "kind": "class", "status": "seeded"},
    }
    plan, glossary = SD.seed(estate, previous={"names": old})
    assert [r["java"] for r in plan["records"]] == ["Cust"]
    assert glossary["names"]["cpy/TWO.cpy/CUST-REC"]["java"] == "Cust"

    old["cpy/TWO.cpy/CUST-REC"] = {"java": "Client", "kind": "class", "status": "reviewed"}
    plan, glossary = SD.seed(estate, previous={"names": old})
    assert [r["java"] for r in plan["records"]] == ["Client"]
    assert glossary["names"]["cpy/ONE.cpy/CUST-REC"]["java"] == "Client"

    old["cpy/ONE.cpy/CUST-REC"] = {"java": "Payer", "kind": "class", "status": "reviewed"}
    plan, _ = SD.seed(estate, previous={"names": old})
    assert [r["java"] for r in plan["records"]] == ["Payer", "Client"]
    assert plan["near_matches"] == [{"records": ["Payer", "Client"], "reason": "reviewed names differ"}]


def test_the_prompt_names_the_other_copybooks_of_a_merged_class(tmp_path):
    plan, _ = SD.seed(_two(tmp_path, _record_of("TRAN"), _record_of("DALY")))
    text = SD.prompt_section(plan, ["cbl/B.cbl"])
    assert "### `Tran` (`domain.one`)" in text
    assert "One class for the same layout in `cpy/TWO.cpy` too." in text


# ---- groups a program declares itself (slice 4) ----

HEADER = ("01 WS-HEADER.", "   05 WS-EYE PIC X(4).", "   05 WS-TERM PIC X(4).")


def _programs(tmp_path, one, two, **files):
    """An estate of two programs declaring ONE and TWO in their own text."""
    return _estate(tmp_path, {"cbl/A.cbl": _program("A", *one), "cbl/B.cbl": _program("B", *two), **files})


def test_a_group_two_programs_declare_is_one_class_and_private_storage_is_not_listed(tmp_path):
    private = ("01 A-WORK.", "   05 A-ONE PIC X.", "   05 A-TWO PIC X.")
    estate = _programs(tmp_path, (*HEADER, *private), HEADER)
    plan, glossary = SD.seed(estate)
    (record,) = plan["records"]
    assert (record["java"], record["package"], record["declared"]) == ("Header", "domain.common", "program")
    assert (record["copybook"], record["programs"], record["shared"]) == ("cbl/A.cbl", ["cbl/A.cbl", "cbl/B.cbl"], True)
    assert record["merged"] == [
        {
            "id": record["merged"][0]["id"],
            "copybook": "cbl/B.cbl",
            "cobol": "WS-HEADER",
            "programs": ["cbl/B.cbl"],
            "declared": "program",
        }
    ]
    assert record["size"] == 8
    assert glossary["names"]["cbl/B.cbl/WS-HEADER"]["java"] == "Header"
    assert not any("A-WORK" in key for key in glossary["names"])
    assert SD.seed(estate, previous=glossary) == (plan, glossary)
    text = SD.prompt_section(plan, ["cbl/B.cbl"])
    assert "declared in program `cbl/A.cbl` itself, not a copybook, 8 bytes." in text
    assert "Also declared by hand in `cbl/B.cbl`." in text and "One class for the same layout" not in text


@pytest.mark.parametrize(
    "storage",
    [
        ("01 ONE-ITEM.", "   05 ONLY-ONE PIC X."),
        ("01 FILLER.", "   05 F-ONE PIC X.", "   05 F-TWO PIC X."),
        # a nested group is shared only as a hand copy of a copybook record
        (
            "01 {p}-OUTER.",
            "   05 {p}-OWN PIC X({n}).",
            "   05 SUB-KEY.",
            "      10 SUB-A PIC X.",
            "      10 SUB-B PIC X.",
        ),
    ],
)
def test_what_is_not_a_record_of_the_estate_stays_out(tmp_path, storage):
    one = tuple(line.format(p="A", n=1) for line in storage)
    two = tuple(line.format(p="B", n=2) for line in storage)
    plan, glossary = SD.seed(_programs(tmp_path, one, two))
    assert plan["records"] == [] and plan["near_matches"] == [] and glossary["names"] == {}


def test_a_group_holding_a_copy_is_left_to_its_copybook(tmp_path):
    storage = ("01 WS-WRAP.", "   05 WRAP-OWN PIC X.", "   COPY PART.")
    part = _cobol("05 PART-AREA.", "   10 PART-A PIC X.", "   10 PART-B PIC X.")
    plan, _ = SD.seed(_programs(tmp_path, storage, storage, **{"cpy/PART.cpy": part}))
    assert [r["cobol"] for r in plan["records"]] == ["PART-AREA"]


@pytest.mark.parametrize("nested", [False, True])
def test_a_hand_copy_of_a_copybook_record_joins_its_class(tmp_path, nested):
    by_hand = ("05 HAND-ID PIC 9(6).", "05 HAND-NAME PIC X(10).")
    storage = (
        (
            "01 WS-OUTER.",
            "   05 WS-OWN PIC X.",
            "   05 HAND-REC.",
            *(f"      {line.replace('05', '10')}" for line in by_hand),
        )
        if nested
        else ("01 HAND-REC.", *(f"   {line}" for line in by_hand))
    )
    estate = _estate(
        tmp_path,
        {
            "cpy/ONE.cpy": _cobol(*_record_of("CUST")),
            "cbl/A.cbl": _program("A", "COPY ONE."),
            "cbl/B.cbl": _program("B", *storage),
        },
    )
    plan, glossary = SD.seed(estate)
    (record,) = plan["records"]
    assert (record["java"], record["copybook"], record["package"]) == ("Cust", "cpy/ONE.cpy", "domain.one")
    assert "declared" not in record and record["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    key = "cbl/B.cbl/" + ("WS-OUTER/" if nested else "") + "HAND-REC"
    assert glossary["names"][key]["java"] == "Cust"
    assert glossary["names"][key + "/HAND-NAME"]["java"] == "name"
    assert _fields(record)["CUST-ID"]["aliases"] == ["HAND-ID"]
    assert SD.seed(estate, previous=glossary) == (plan, glossary)


@pytest.mark.parametrize(
    ("other", "reason"),
    [
        (_record_of("B", pic="X(12)"), "same names, different layout"),
        (_record_of("B", last="CODE"), "same layout, names differ: NAME / CODE"),
        ((*_record_of("B"), "   88 B-VIP VALUE 'V'."), "88 values differ"),
    ],
)
def test_program_groups_that_only_look_alike_are_not_one_class(tmp_path, other, reason):
    # two shared classes, so both are in the plan and the near match is reported
    first = _record_of("A")
    estate = _programs(
        tmp_path, first, other, **{"cbl/C.cbl": _program("C", *first), "cbl/D.cbl": _program("D", *other)}
    )
    plan, _ = SD.seed(estate)
    assert [r["programs"] for r in plan["records"]] == [["cbl/A.cbl", "cbl/C.cbl"], ["cbl/B.cbl", "cbl/D.cbl"]]
    assert plan["near_matches"] == [{"records": ["A", "B"], "reason": reason}]


def test_a_hand_written_date_and_redefines_leave_no_dangling_reference(tmp_path):
    def storage(p):
        return (
            f"01 {p}-DATE.",
            f"   05 {p}-DD PIC 99.",
            f"   05 {p}-MM PIC 99.",
            f"   05 {p}-YYYY PIC 9999.",
            "01 WS-KEY.",
            "   05 KEY-TEXT PIC X(4).",
            "   05 KEY-PARTS REDEFINES KEY-TEXT.",
            "      10 KEY-HI PIC XX.",
            "      10 KEY-LO PIC XX.",
        )

    estate = _programs(tmp_path, storage("A"), storage("B"))
    plan, glossary = SD.seed(estate)
    records = _records(plan)
    assert sorted(records) == ["DateDmy", "Key"]
    parts = _fields(records["Key"])["KEY-PARTS"]
    assert "record" not in parts and [f["cobol"] for f in parts["fields"]] == ["KEY-HI", "KEY-LO"]
    assert records["Key"]["size"] == 4
    assert SD.seed(estate, previous=glossary) == (plan, glossary)


def test_a_reviewed_name_wins_on_a_program_group(tmp_path):
    estate = _programs(tmp_path, HEADER, HEADER)
    reviewed = {"cbl/B.cbl/WS-HEADER": {"java": "ScreenHeader", "kind": "class", "status": "reviewed"}}
    plan, glossary = SD.seed(estate, previous={"names": reviewed})
    assert [r["java"] for r in plan["records"]] == ["ScreenHeader"]
    assert glossary["names"]["cbl/A.cbl/WS-HEADER"]["java"] == "ScreenHeader"


def test_a_date_with_separators_still_merges(tmp_path):
    def storage(p):
        parts = (f"   05 {p}-DD PIC 99.", "   05 FILLER PIC X.", f"   05 {p}-MM PIC 99.", "   05 FILLER PIC X.")
        return (f"01 {p}-DATE.", *parts, f"   05 {p}-YYYY PIC 9999.")

    plan, _ = SD.seed(_programs(tmp_path, storage("A"), storage("B")))
    (record,) = plan["records"]
    assert record["java"] == "DateDmy"
    assert [f.get("java") for f in record["fields"]] == ["day", None, "month", None, "year"]
