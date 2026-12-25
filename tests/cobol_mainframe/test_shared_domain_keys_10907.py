"""A group used as a record key (RIDFLD, RECORD KEY) is a record of its own, nested in a copybook or not (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


# the key is a group nested in the record
CUSTOMER = _cobol(
    "03 CUSTOMER-RECORD.",
    "   05 CUSTOMER-EYE      PIC X(4).",
    "   05 CUSTOMER-KEY.",
    "      07 CUSTOMER-SORTCODE PIC 9(6).",
    "      07 CUSTOMER-NUMBER   PIC 9(10).",
    "   05 CUSTOMER-NAME     PIC X(60).",
)


def _cics(storage: list[str], *code: str) -> str:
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


def _seed(tmp_path: Path, program: str) -> tuple[dict, dict]:
    files = {"cpy/CUSTOMER.cpy": CUSTOMER, "cbl/P0.cbl": program}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    plan, glossary = SD.seed(tmp_path)
    assert not plan["unreadable"]
    return plan, glossary


def _keys(plan: dict) -> dict[str, str]:
    return {
        x["cobol"]: x.get("record", "") for a in plan["adapters"] for op in a["operations"] for x in op.get("keys", [])
    }


def _record(plan: dict, name: str) -> dict:
    (found,) = [r for r in plan["records"] if r["java"] == name]
    return found


def _read(key: str) -> list[str]:
    # one option a line: text past column 72 is cut
    return ["EXEC CICS READ FILE('CUST')", "     INTO(WS-CUST)", f"     RIDFLD({key})", "END-EXEC"]


def test_a_nested_copybook_key_group_is_a_record_the_parent_references(tmp_path):
    plan, glossary = _seed(tmp_path, _cics(["01 WS-CUST.", "COPY CUSTOMER."], *_read("CUSTOMER-KEY")))
    assert _keys(plan) == {"CUSTOMER-KEY": "CustomerKey"}
    assert [f["cobol"] for f in _record(plan, "CustomerKey")["fields"]] == ["CUSTOMER-SORTCODE", "CUSTOMER-NUMBER"]
    (field,) = [f for f in _record(plan, "Customer")["fields"] if f["cobol"] == "CUSTOMER-KEY"]
    assert (field["type"], field["offset"], "fields" in field) == ("CustomerKey", 4, False)
    assert glossary["names"]["cpy/CUSTOMER.cpy/CUSTOMER-KEY"]["java"] == "CustomerKey"


def test_a_nested_group_no_program_keys_by_stays_inline(tmp_path):
    plan, _ = _seed(
        tmp_path,
        _cics(["01 WS-CUST.", "COPY CUSTOMER."], "EXEC CICS WRITE FILE('CUST') FROM(WS-CUST) END-EXEC"),
    )
    assert [r["java"] for r in plan["records"]] == ["Customer"]
    assert _keys(plan) == {}
    assert all("keys" not in op for a in plan["adapters"] for op in a["operations"])


def test_a_program_declared_key_group_is_a_record(tmp_path):
    storage = [
        "01 WS-CUST PIC X(80).",
        "01 WS-KEY-AREA.",
        "03 WS-KEY.",
        "   05 WS-SORT PIC 9(6).",
        "   05 WS-NUMBER PIC 9(10).",
    ]
    plan, glossary = _seed(tmp_path, _cics(storage, *_read("WS-KEY")))
    (key,) = _keys(plan).values()
    assert [f["cobol"] for f in _record(plan, key)["fields"]] == ["WS-SORT", "WS-NUMBER"]
    # its path is also its parent's field: the class is filed apart, so neither name takes the other
    assert glossary["names"]["cbl/P0.cbl/WS-KEY-AREA/WS-KEY#key"]["kind"] == "class"


def test_an_elementary_key_has_no_class(tmp_path):
    storage = ["01 WS-CUST PIC X(80).", "01 WS-ID PIC 9(10)."]
    plan, _ = _seed(tmp_path, _cics(storage, *_read("WS-ID")))
    assert _keys(plan) == {"WS-ID": ""}


@pytest.mark.parametrize(
    "verb, keys",
    [
        pytest.param("READ CUST-FILE", {"FD-KEY"}, id="read-by-record-key"),
        pytest.param("READ CUST-FILE NEXT RECORD", set(), id="read-next-has-none"),
        pytest.param("START CUST-FILE KEY IS >= FD-ALT", {"FD-ALT"}, id="start-names-its-key"),
    ],
)
def test_a_native_indexed_file_is_keyed_by_its_record_key(tmp_path, verb, keys):
    program = _cobol(
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. P0.",
        "ENVIRONMENT DIVISION.",
        "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.",
        "    SELECT CUST-FILE ASSIGN TO CUSTDD",
        "        ORGANIZATION IS INDEXED",
        "        ACCESS IS DYNAMIC",
        "        RECORD KEY IS FD-KEY",
        "        ALTERNATE RECORD KEY IS FD-ALT.",
        "DATA DIVISION.",
        "FILE SECTION.",
        "FD CUST-FILE.",
        "01 FD-REC.",
        "   05 FD-KEY.",
        "      07 FD-SORT PIC 9(6).",
        "      07 FD-NUM  PIC 9(10).",
        "   05 FD-ALT.",
        "      07 FD-BRANCH PIC 9(4).",
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        "    OPEN INPUT CUST-FILE.",
        f"    {verb}.",
        "    GOBACK.",
    )
    plan, _ = _seed(tmp_path, program)
    found = _keys(plan)
    assert set(found) == keys
    assert all(found.values())
