"""One shared adapter interface per external resource an estate's programs use (#10923)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD


def _cobol(*lines: str) -> str:
    return "".join(f"       {line}\n" for line in lines)


def _program(
    name: str, storage: tuple[str, ...], body: tuple[str, ...], files: tuple[tuple[str, str], ...] = ()
) -> str:
    """`files`: (SELECT name, ASSIGN name), each with one record `<SELECT>-REC`."""
    head = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}."]
    data = ["DATA DIVISION."]
    if files:
        head += ["ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.", "FILE-CONTROL."]
        head += [f"    SELECT {select} ASSIGN TO {assign}." for select, assign in files]
        data += ["FILE SECTION."]
        for select, _ in files:
            data += [f"FD {select}.", f"01 {select}-REC PIC X(20)."]
    return _cobol(*head, *data, "WORKING-STORAGE SECTION.", *storage, "PROCEDURE DIVISION.", *body, "    GOBACK.")


def _estate(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _adapters(plan: dict) -> dict[str, dict]:
    return {a["id"]: a for a in plan["adapters"]}


def _verbs(adapter: dict) -> list[str]:
    return [op["verb"] for op in adapter["operations"]]


ACCOUNT = _cobol("01 ACCOUNT-RECORD.", "   05 ACCT-ID   PIC 9(6).", "   05 ACCT-NAME PIC X(14).")


def test_one_native_file_under_two_select_names_is_one_adapter(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cbl/A.cbl": _program(
                "A", (), ("    OPEN INPUT IN-FILE.", "    READ IN-FILE.", "    CLOSE IN-FILE."), (("IN-FILE", "ACCTS"),)
            ),
            "cbl/B.cbl": _program(
                "B",
                (),
                ("    OPEN I-O AC-FILE.", "    WRITE AC-FILE-REC.", "    DELETE AC-FILE RECORD."),
                (("AC-FILE", "ACCTS"),),
            ),
            "cbl/C.cbl": _program("C", (), ("    OPEN INPUT IN-FILE.",), (("IN-FILE", "OTHER"),)),
        },
    )
    plan, _ = SD.seed(estate)
    shared = _adapters(plan)["file#ACCTS"]
    assert shared["java"] == "AcctsFile" and shared["package"] == "domain.adapter" and shared["shared"]
    assert shared["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert _verbs(shared) == ["CLOSE", "DELETE", "OPEN", "READ", "WRITE"]
    assert not _adapters(plan)["file#OTHER"]["shared"]
    assert "AcctsFile" in plan["packages"]["domain.adapter"]


def test_a_cics_file_named_by_a_literal_or_a_constant_item_is_one_adapter(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/ACCOUNT.cpy": ACCOUNT,
            "cbl/A.cbl": _program(
                "A",
                ("COPY ACCOUNT.",),
                ("    EXEC CICS READ FILE('ACCTDAT ') INTO(ACCOUNT-RECORD)", "         RIDFLD(ACCT-ID) END-EXEC."),
            ),
            "cbl/B.cbl": _program(
                "B",
                ("01 WS-NAME PIC X(8) VALUE 'ACCTDAT'.", "COPY ACCOUNT."),
                (
                    "    EXEC CICS READ UPDATE DATASET(WS-NAME) INTO(ACCOUNT-RECORD)",
                    "         RIDFLD(ACCT-ID) END-EXEC.",
                    "    EXEC CICS REWRITE DATASET(WS-NAME)",
                    "         FROM(ACCOUNT-RECORD) END-EXEC.",
                ),
            ),
        },
    )
    plan, _ = SD.seed(estate)
    adapter = _adapters(plan)["cics-file#ACCTDAT"]
    assert adapter["java"] == "AcctdatFile"
    assert adapter["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert _verbs(adapter) == ["READ", "READ UPDATE", "REWRITE"]
    assert [op["java"] for op in adapter["operations"]] == ["read", "readUpdate", "rewrite"]
    assert adapter["operations"][0]["areas"] == [{"cobol": "ACCOUNT-RECORD", "record": "Account"}]
    assert plan["adapters_unnamed"] == []


@pytest.mark.parametrize(
    "storage, body",
    [
        (("01 WS-NAME PIC X(8) VALUE 'ACCTDAT'.", "01 WS-OTHER PIC X(8)."), ("    MOVE WS-OTHER TO WS-NAME.",)),
        (("01 WS-GROUP.", "   05 WS-NAME PIC X(8) VALUE 'ACCTDAT'."), ("    MOVE SPACES TO WS-GROUP.",)),
        (("01 WS-NAME PIC X(8) VALUE 'ACCTDAT'.",), ("    INITIALIZE WS-NAME.",)),
        (("01 WS-NAME PIC X(8).",), ()),
    ],
    ids=["moved-to", "group-moved-to", "initialized", "no-value"],
)
def test_a_name_the_program_may_change_is_never_guessed(tmp_path, storage, body):
    read = "    EXEC CICS READ FILE(WS-NAME) INTO(WS-AREA) END-EXEC."
    estate = _estate(tmp_path, {"cbl/A.cbl": _program("A", (*storage, "01 WS-AREA PIC X."), (*body, read))})
    plan, _ = SD.seed(estate)
    assert plan["adapters"] == []
    assert plan["adapters_unnamed"] == [{"program": "cbl/A.cbl", "command": "READ FILE", "names": "WS-NAME"}]


def test_queues_and_tables_are_shared_and_cursors_follow_their_table(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cbl/A.cbl": _program(
                "A",
                (
                    "01 WS-ID PIC S9(9) COMP.",
                    "01 WS-TEXT PIC X(8) VALUE 'EXEC CIC'.",
                    "    EXEC SQL DECLARE C1 CURSOR FOR",
                    "        SELECT ID FROM BANK.ACCOUNT",
                    "    END-EXEC.",
                ),
                (
                    "    EXEC SQL OPEN C1 END-EXEC.",
                    "    EXEC SQL FETCH C1 INTO :WS-ID END-EXEC.",
                    "    EXEC CICS WRITEQ TS QUEUE('AUDIT') FROM(WS-ID) END-EXEC.",
                    "    EXEC CICS WRITEQ TD QUEUE('AUDIT') FROM(WS-ID) END-EXEC.",
                    "    DISPLAY \"EXEC CICS READ FILE('NOPE')\".",
                ),
            ),
            "cbl/B.cbl": _program(
                "B",
                ("01 WS-ID PIC S9(9) COMP.",),
                (
                    "    EXEC SQL SELECT ID INTO :WS-ID FROM ACCOUNT END-EXEC.",
                    "    EXEC SQL UPDATE ACCOUNT SET ID = :WS-ID END-EXEC.",
                    "    EXEC SQL SELECT 1 INTO :WS-ID FROM SYSIBM.SYSDUMMY1 END-EXEC.",
                    "    EXEC CICS READQ TS QUEUE('AUDIT') INTO(WS-ID) END-EXEC.",
                ),
            ),
        },
    )
    plan, _ = SD.seed(estate)
    adapters = _adapters(plan)
    assert sorted(adapters) == ["table#ACCOUNT", "td-queue#AUDIT", "ts-queue#AUDIT"]
    table = adapters["table#ACCOUNT"]
    assert table["java"] == "AccountTable" and table["shared"]
    assert _verbs(table) == ["FETCH", "OPEN", "SELECT", "UPDATE"]
    assert adapters["ts-queue#AUDIT"]["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert {adapters["ts-queue#AUDIT"]["java"], adapters["td-queue#AUDIT"]["java"]} == {"AuditQueue", "AuditQueue2"}


def test_reviewed_names_win_and_record_names_do_not_move(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/AFILE.cpy": _cobol("01 ACCTS-FILE.", "   05 A-ID PIC 9(6)."),
            "cbl/A.cbl": _program("A", ("COPY AFILE.",), ("    OPEN INPUT F.",), (("F", "ACCTS"),)),
        },
    )
    plan, glossary = SD.seed(estate)
    assert [r["java"] for r in plan["records"]] == ["AcctsFile"]
    assert _adapters(plan)["file#ACCTS"]["java"] == "AcctsFile2"
    again, _ = SD.seed(estate, previous=glossary)
    assert again["adapters"] == plan["adapters"] and again["records"] == plan["records"]
    glossary["names"]["adapter:file#ACCTS"].update(java="AccountStore", status="reviewed")
    reviewed, _ = SD.seed(estate, previous=glossary)
    assert _adapters(reviewed)["file#ACCTS"]["java"] == "AccountStore"


def test_the_prompt_section_shows_only_the_case_programs_adapters(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cbl/A.cbl": _program("A", (), ("    OPEN INPUT F.",), (("F", "ACCTS"),)),
            "cbl/B.cbl": _program("B", (), ("    CLOSE F.",), (("F", "ACCTS"),)),
            "cbl/C.cbl": _program("C", (), ("    OPEN INPUT F.",), (("F", "OTHER"),)),
        },
    )
    plan, _ = SD.seed(estate)
    text = SD.prompt_section(plan, ["cbl/A.cbl"], {"AcctsFile": ["domain/adapter/AcctsFile.java"]})
    assert "### `AcctsFile` (`domain.adapter`)" in text and "Also used by `cbl/B.cbl`." in text
    assert "- `open`: `OPEN`\n" in text and "- `close`: `CLOSE` (other programs only)" in text
    assert "**Already written:** `domain/adapter/AcctsFile.java`" in text
    assert "OtherFile" not in text


def test_a_program_whose_resources_cannot_be_read_is_listed(tmp_path, monkeypatch):
    def refuse(_lines, _records):
        raise ValueError("no procedure")

    monkeypatch.setattr(SD.A, "scan", refuse)
    estate = _estate(tmp_path, {"cbl/A.cbl": _program("A", ("01 WS-X PIC X.",), ())})
    plan, _ = SD.seed(estate)
    assert plan["adapters_unread"] == [{"program": "cbl/A.cbl", "reason": "ValueError: no procedure"}]
    assert "**Resources not read:** `cbl/A.cbl`" in SD.prompt_section(plan, ["cbl/A.cbl"])


def test_link_and_xctl_to_one_program_are_one_adapter_with_its_commarea(tmp_path):
    estate = _estate(
        tmp_path,
        {
            "cpy/ACCOUNT.cpy": ACCOUNT,
            "cbl/A.cbl": _program(
                "A",
                ("COPY ACCOUNT.",),
                ("    EXEC CICS LINK PROGRAM('ACCTSRV ') COMMAREA(ACCOUNT-RECORD)", "         END-EXEC."),
            ),
            "cbl/B.cbl": _program(
                "B",
                ("01 WS-PGM PIC X(8) VALUE 'ACCTSRV'.",),
                ("    EXEC CICS XCTL PROGRAM(WS-PGM) END-EXEC.",),
            ),
            "cbl/C.cbl": _program("C", (), ("    EXEC CICS LINK PROGRAM('OTHER') CHANNEL('C1') END-EXEC.",)),
        },
    )
    plan, _ = SD.seed(estate)
    adapter = _adapters(plan)["program#ACCTSRV"]
    assert adapter["java"] == "AcctsrvProgram" and adapter["shared"]
    assert _verbs(adapter) == ["LINK", "XCTL"]
    assert adapter["operations"][0]["areas"] == [{"cobol": "ACCOUNT-RECORD", "record": "Account"}]
    assert adapter["operations"][1]["areas"] == []
    assert _adapters(plan)["program#OTHER"]["operations"][0]["areas"] == []
    assert plan["adapters_unnamed"] == []
    assert "CICS program `ACCTSRV`." in SD.prompt_section(plan, ["cbl/A.cbl"])


def test_maps_are_one_adapter_per_mapset_and_map_with_their_symbolic_areas(tmp_path):
    symbolic = ("01 MENUI PIC X(8).", "01 MENUO PIC X(8).", "01 WS-AREA PIC X(8).")
    estate = _estate(
        tmp_path,
        {
            "cbl/A.cbl": _program(
                "A",
                symbolic,
                (
                    "    EXEC CICS SEND MAP('MENU') MAPSET('BANKSET') END-EXEC.",
                    "    EXEC CICS RECEIVE MAP('MENU') MAPSET('BANKSET') END-EXEC.",
                ),
            ),
            "cbl/B.cbl": _program(
                "B",
                (*symbolic, "01 WS-SET PIC X(7) VALUE 'BANKSET'."),
                (
                    "    EXEC CICS SEND MAP ('MENU') MAPSET(WS-SET)",
                    "         FROM(WS-AREA) END-EXEC.",
                    "    EXEC CICS RECEIVE MAP('MENU') MAPSET(WS-SET)",
                    "         INTO(WS-AREA) END-EXEC.",
                ),
            ),
            "cbl/C.cbl": _program(
                "C",
                symbolic,
                (
                    "    EXEC CICS SEND MAP('MENU') MAPONLY END-EXEC.",
                    "    EXEC CICS SEND MAP('MENU') MAPSET('OTHSET') MAPONLY END-EXEC.",
                    "    EXEC CICS SEND MAP('BARE') END-EXEC.",
                    "    EXEC CICS SEND TEXT FROM(WS-AREA) END-EXEC.",
                    "    EXEC CICS SEND CONTROL ERASE END-EXEC.",
                ),
            ),
        },
    )
    plan, _ = SD.seed(estate)
    adapters = _adapters(plan)
    assert sorted(adapters) == ["bms-map#BANKSET.MENU", "bms-map#BARE.BARE", "bms-map#MENU.MENU",
                                "bms-map#OTHSET.MENU"]  # fmt: skip
    shared = adapters["bms-map#BANKSET.MENU"]
    assert shared["java"] == "BanksetMenuScreen" and shared["programs"] == ["cbl/A.cbl", "cbl/B.cbl"]
    assert _verbs(shared) == ["RECEIVE MAP", "SEND MAP"]
    assert [op["java"] for op in shared["operations"]] == ["receiveMap", "sendMap"]
    assert [[a["cobol"] for a in op["areas"]] for op in shared["operations"]] == [
        ["MENUI", "WS-AREA"],
        ["MENUO", "WS-AREA"],
    ]
    assert adapters["bms-map#MENU.MENU"]["java"] == "MenuScreen"
    assert adapters["bms-map#MENU.MENU"]["operations"][0]["areas"] == []  # MAPONLY sends no data
    assert adapters["bms-map#BARE.BARE"]["operations"][0]["areas"] == []  # no BAREO declared
    assert plan["adapters_unnamed"] == []


@pytest.mark.parametrize(
    "command, what, names",
    [
        ("LINK PROGRAM(WS-NAME)", "LINK PROGRAM", "WS-NAME"),
        ("XCTL PROGRAM(WS-NAME)", "XCTL PROGRAM", "WS-NAME"),
        ("SEND MAP(WS-NAME) MAPSET('BANKSET')", "SEND MAP", "WS-NAME"),
        ("SEND MAP(WS-NAME)", "SEND MAP", "WS-NAME"),
        ("RECEIVE MAP('MENU') MAPSET(WS-NAME)", "RECEIVE MAP", "WS-NAME"),
    ],
    ids=["link", "xctl", "map", "map-without-mapset", "mapset"],
)
def test_a_program_or_map_named_at_run_time_is_never_guessed(tmp_path, command, what, names):
    body = ("    MOVE WS-OTHER TO WS-NAME.", f"    EXEC CICS {command} END-EXEC.")
    storage = ("01 WS-NAME PIC X(8) VALUE 'MENU'.", "01 WS-OTHER PIC X(8).")
    estate = _estate(tmp_path, {"cbl/A.cbl": _program("A", storage, body)})
    plan, _ = SD.seed(estate)
    assert plan["adapters"] == []
    assert plan["adapters_unnamed"] == [{"program": "cbl/A.cbl", "command": what, "names": names}]
