"""A program's own group that an I/O verb takes as one area is a record, with no copybook or with several (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


HEADER = _cobol("03 MSG-HEADER.", "   05 MSG-ID   PIC X(8).", "   05 MSG-LEN  PIC 9(4).")
TRAILER = _cobol("03 MSG-CODE  PIC 9(4).", "03 MSG-TEXT  PIC X(40).")
ERROR = ["01 ERROR-MSG.", "   03 ERR-DATE PIC X(8).", "   03 ERR-TEXT PIC X(40)."]


def _cics(program: str, storage: list[str], area: str) -> str:
    return _cobol(
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {program}.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *storage,
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        "    EXEC CICS WRITEQ TD QUEUE('CSMT')",
        f"         FROM({area})",
        "    END-EXEC",
        "    GOBACK.",
    )


def _seed(tmp_path: Path, *programs: tuple[list[str], str], previous: dict | None = None) -> tuple[dict, dict]:
    files = {"cpy/HEADER.cpy": HEADER, "cpy/TRAILER.cpy": TRAILER}
    files.update({f"cbl/P{i}.cbl": _cics(f"P{i}", *p) for i, p in enumerate(programs)})
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    plan, glossary = SD.seed(tmp_path, previous=previous)
    assert not plan["unreadable"]
    return plan, glossary


def _areas(plan: dict) -> list[str]:
    return [x.get("record", "") for a in plan["adapters"] for op in a["operations"] for x in op["areas"]]


def _fields(plan: dict, name: str) -> list[str]:
    (found,) = [r for r in plan["records"] if r["java"] == name]
    return [f["cobol"] for f in found["fields"]]


@pytest.mark.parametrize(
    "storage",
    [
        pytest.param(ERROR, id="level-01"),
        pytest.param(["01 WS-ALL.", "   02 ERROR-MSG.", *(f"  {x}" for x in ERROR[1:])], id="nested"),
    ],
)
def test_one_program_s_area_is_a_record(tmp_path, storage):
    plan, _ = _seed(tmp_path, (storage, "ERROR-MSG"))
    assert _areas(plan) == ["ErrorMsg"]
    assert _fields(plan, "ErrorMsg") == ["ERR-DATE", "ERR-TEXT"]


def test_a_line_of_literals_is_no_record(tmp_path):
    storage = ["01 ST-LINE.", "   05 FILLER PIC X(20) VALUE ALL '-'."]
    plan, _ = _seed(tmp_path, (storage, "ST-LINE"))
    assert plan["records"] == []
    assert _areas(plan) == [""]


def test_one_named_item_merges_across_the_programs_that_send_it(tmp_path):
    storage = ["01 ERROR-MSG.", "   03 FILLER PIC X(8) VALUE 'ERROR: '.", "   03 ERR-TEXT PIC X(40)."]
    plan, _ = _seed(tmp_path, (storage, "ERROR-MSG"), (storage, "ERROR-MSG"))
    assert [r["java"] for r in plan["records"]] == ["ErrorMsg"]
    assert set(_areas(plan)) == {"ErrorMsg"}


def test_a_wrapper_of_several_members_is_a_record_that_references_them(tmp_path):
    storage = ["01 W-MESSAGE.", "COPY HEADER.", "COPY TRAILER."]
    plan, _ = _seed(tmp_path, (storage, "W-MESSAGE"))
    (area,) = _areas(plan)
    assert area == "WMessage"
    assert _fields(plan, area) == ["MSG-HEADER", "TRAILER"]  # a member with no group of its own has its name


@pytest.mark.parametrize(
    "storage",
    [
        pytest.param(["01 W-MESSAGE.", "03 W-OWN PIC X.", "COPY HEADER."], id="own-item-beside-a-copy"),
        pytest.param(["01 W-MESSAGE.", "03 W-ROW OCCURS 2.", "COPY TRAILER."], id="own-group-around-a-copy"),
    ],
)
def test_a_wrapper_that_is_not_only_members_stays_untyped(tmp_path, storage):
    plan, _ = _seed(tmp_path, (storage, "W-MESSAGE"))
    assert _areas(plan) == [""]


def test_a_computed_name_does_not_shadow_a_jdk_class(tmp_path):
    storage = ["01 WS-ERROR.", "   03 ERR-CODE PIC 9(4).", "   03 ERR-TEXT PIC X(40)."]
    plan, _ = _seed(tmp_path, (storage, "WS-ERROR"))
    assert [r["java"] for r in plan["records"]] == ["ErrorRecord"]


def test_a_nested_group_of_an_area_keeps_its_class_and_its_field_name_on_a_reseed(tmp_path):
    storage = [
        "01 WS-PARMS.",
        "   03 WS-ORIGIN.",
        "      05 MSG-ID   PIC X(8).",
        "      05 MSG-LEN  PIC 9(4).",
        "   03 WS-NAME PIC X(8).",
        "01 WS-MSG.",
        "COPY HEADER.",
    ]
    programs = [(storage, "WS-PARMS")] * 2
    plan, glossary = _seed(tmp_path, *programs)
    again, _ = _seed(tmp_path, *programs, previous=glossary)
    assert again["records"] == plan["records"]
    assert glossary["names"]["cbl/P0.cbl/WS-PARMS/WS-ORIGIN"]["kind"] == "field"
    assert glossary["names"]["cbl/P0.cbl/WS-PARMS/WS-ORIGIN#io"]["kind"] == "class"


def test_an_earlier_class_name_at_a_group_s_path_does_not_name_its_field(tmp_path):
    storage = ["01 WS-PARMS.", "   03 WS-ORIGIN.", "      05 WS-SORT PIC 9(6).", "   03 WS-NAME PIC X(8)."]
    previous = {"names": {"cbl/P0.cbl/WS-PARMS/WS-ORIGIN": {"java": "OriginKey", "kind": "class", "status": "seeded"}}}
    plan, _ = _seed(tmp_path, (storage, "WS-PARMS"), previous=previous)
    (area,) = plan["records"]
    assert [f["java"] for f in area["fields"]] == ["origin", "name"]
