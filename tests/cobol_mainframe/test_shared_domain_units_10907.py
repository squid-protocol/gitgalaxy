"""A program's group that only wraps a copybook is that copybook's record where it is read or written (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


def _program(storage: list[str], *code: str) -> str:
    return _cobol(
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. P0.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *storage,
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        *(f"    {c}" for c in code),
        "    GOBACK.",
    )


# one group of its own
CUSTOMER = _cobol(
    "03 CUSTOMER-RECORD.",
    "   05 CUSTOMER-NUMBER PIC 9(6).",
    "   05 CUSTOMER-NAME   PIC X(20).",
)
# no one group: an item and two groups side by side
COMMAREA = _cobol(
    "03 CA-REQUEST-ID    PIC X(6).",
    "03 CA-CUSTOMER.",
    "   05 CA-NAME       PIC X(20).",
    "03 CA-POLICY REDEFINES CA-CUSTOMER.",
    "   05 CA-NUMBER     PIC 9(10).",
    "   05 FILLER        PIC X(10).",
)
TWO_GROUPS = _cobol(
    "03 TG-HEAD.",
    "   05 TG-CODE  PIC XX.",
    "03 TG-BODY.",
    "   05 TG-TEXT  PIC X(8).",
)


def _plan(tmp_path: Path, storage: list[str], *code: str) -> dict:
    files = {
        "cpy/CUSTOMER.cpy": CUSTOMER,
        "cpy/COMMAREA.cpy": COMMAREA,
        "cpy/TWOGRP.cpy": TWO_GROUPS,
        "cbl/P0.cbl": _program(storage, *code),
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    plan, _ = SD.seed(tmp_path)
    assert not plan["unreadable"]
    return plan


def _areas(plan: dict) -> dict[str, str]:
    return {x["cobol"]: x.get("record", "") for a in plan["adapters"] for op in a["operations"] for x in op["areas"]}


def _link(area: str) -> str:
    return f"EXEC CICS LINK PROGRAM('SUB1') COMMAREA({area}) END-EXEC"


def test_a_group_wrapping_one_copybook_group_is_its_record(tmp_path):
    plan = _plan(
        tmp_path,
        ["01 WS-CUST-DATA.", "COPY CUSTOMER."],
        "EXEC CICS READ FILE('CUST') INTO(WS-CUST-DATA) END-EXEC",
    )
    assert _areas(plan) == {"WS-CUST-DATA": "Customer"}


def test_a_headerless_member_is_one_record_with_its_groups(tmp_path):
    plan = _plan(tmp_path, ["01 COMM-AREA.", "COPY COMMAREA."], _link("COMM-AREA"))
    assert _areas(plan) == {"COMM-AREA": "Commarea"}
    (rec,) = [r for r in plan["records"] if r["java"] == "Commarea"]
    fields = {f["cobol"]: f for f in rec["fields"]}
    assert list(fields) == ["CA-REQUEST-ID", "CA-CUSTOMER", "CA-POLICY"]
    assert (fields["CA-CUSTOMER"]["type"], fields["CA-CUSTOMER"]["offset"]) == ("CaCustomer", 6)
    assert fields["CA-POLICY"]["redefines"] == "CA-CUSTOMER"
    # the groups stay records of their own, and the item keeps the name it had without them
    assert {"CaCustomer", "CaPolicy"} <= {r["java"] for r in plan["records"] if r["copybook"] == "cpy/COMMAREA.cpy"}
    assert fields["CA-REQUEST-ID"]["java"] == "caRequestId"


def test_a_member_of_groups_only_is_one_record(tmp_path):
    plan = _plan(tmp_path, ["01 WS-AREA.", "COPY TWOGRP."], _link("WS-AREA"))
    assert _areas(plan) == {"WS-AREA": "Twogrp"}


@pytest.mark.parametrize(
    "storage",
    [
        pytest.param(["01 WS-AREA.", "COPY CUSTOMER.", "03 WS-EXTRA PIC X."], id="an-item-beside-the-copy"),
        pytest.param(["01 WS-AREA.", "COPY CUSTOMER.", "COPY TWOGRP."], id="two-members"),
        pytest.param(["01 WS-TOP.", "02 WS-AREA OCCURS 5.", "COPY CUSTOMER."], id="a-table"),
        pytest.param(
            ["01 A-GROUP.", "02 WS-AREA.", "COPY CUSTOMER.", "01 B-GROUP.", "02 WS-AREA.", "COPY TWOGRP."],
            id="one-name-two-records",
        ),
    ],
)
def test_an_area_that_is_not_one_record_stays_untyped(tmp_path, storage):
    plan = _plan(tmp_path, storage, _link("WS-AREA"))
    assert _areas(plan) == {"WS-AREA": ""}
