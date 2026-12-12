"""#10921: the must-not-change contract of a det port (entry points, records, external effects with their lines,
curated byte-exact quirks and owner rulings)."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitgalaxy.core.source_text import read_source
from gitgalaxy.tools.cobol_to_java.det import contract as K

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))

CASES = TESTS / "equivalence"
QUIRKS = json.loads((CASES / "contract" / "quirks.json").read_text(encoding="utf-8"))
RULINGS = json.loads((CASES / "contract" / "rulings.json").read_text(encoding="utf-8"))
SITES = [(q["id"], s) for q in QUIRKS["quirks"] for s in q["sites"]]

CICS = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
      * EXEC CICS ABEND ABCODE('NOPE') END-EXEC.
       PROCEDURE DIVISION.
           EXEC CICS LINK PROGRAM('SUBPGM')
                COMMAREA(WS-AREA) LENGTH(100)
           END-EXEC.
           EXEC CICS READ FILE('ACCTFIL') INTO(WS-REC)
                RIDFLD(WS-KEY) UPDATE RESP(WS-RESP)
           END-EXEC.
           EXEC CICS WRITEQ TS QUEUE('QQ') FROM(WS-MSG) END-EXEC.
           EXEC CICS ABEND ABCODE('ABCD') END-EXEC.
"""

SQL = """\
       PROCEDURE DIVISION.
           EXEC SQL SELECT NAME INTO :WS-NAME
                FROM CUSTOMER WHERE ID = :WS-ID END-EXEC.
           EXEC SQL INSERT INTO T VALUES (:WS-ID, :WS-ID) END-EXEC.
"""

BATCH = """\
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ACCT-FILE ASSIGN TO ACCTFILE
               ORGANIZATION IS INDEXED
               ACCESS MODE IS SEQUENTIAL.
           SELECT OUT-FILE ASSIGN TO OUTFILE.
       PROCEDURE DIVISION.
           DISPLAY 'START OF EXECUTION'.
           DISPLAY 'ACCOUNT: ' ACCT-ID.
"""

JAVA = """\
public class Demo {
    public Demo() {
    }
    public void runTask() {
    }
    public Resp handleLink(Req request) {
    }
    public static void main(String[] a) {
    }
}
"""


def _by_kind(effects, kind):
    return [e for e in effects if e["kind"] == kind]


def test_cics_commands_keep_verb_options_and_line() -> None:
    eff = K.source_effects(CICS)
    assert [e["verb"] for e in eff] == ["LINK", "READ", "WRITEQ TS", "ABEND"]  # the commented ABEND is no effect
    link, read, wq, abend = eff
    assert link["line"] == 5 and link["options"]["PROGRAM"] == "'SUBPGM'" and link["options"]["LENGTH"] == "100"
    assert link["compared"] == ["PROGRAM", "LENGTH", "COMMAREA"]
    assert read["options"]["UPDATE"] is None and "RESP" in read["compared"]
    assert wq["options"]["QUEUE"] == "'QQ'"
    assert abend["line"] == 12 and abend["options"] == {"ABCODE": "'ABCD'"}


def test_sql_statement_kind_and_host_variables() -> None:
    sel, ins = K.source_effects(SQL)
    assert (sel["kind"], sel["statement"], sel["line"]) == ("sql", "SELECT", 2)
    assert sel["host_variables"] == ["WS-NAME", "WS-ID"]
    assert ins["statement"] == "INSERT" and ins["host_variables"] == ["WS-ID"]


def test_batch_files_and_sysout() -> None:
    eff = K.source_effects(BATCH)
    files = _by_kind(eff, "file")
    assert [(f["select"], f["assign"], f["organization"]) for f in files] == [
        ("ACCT-FILE", "ACCTFILE", "INDEXED"),
        ("OUT-FILE", "OUTFILE", "SEQUENTIAL"),
    ]
    assert [s["operand"] for s in _by_kind(eff, "sysout")] == ["'START OF EXECUTION'", "'ACCOUNT: ' ACCT-ID"]


def test_a_name_containing_display_is_no_sysout() -> None:
    src = "           PERFORM 1100-DISPLAY-ACCT-RECORD\n           PERFORM 9910-DISPLAY-IO-STATUS\n"
    assert K.source_effects(src) == []


def test_a_program_with_no_effects_has_empty_lists() -> None:
    assert K.source_effects("       PROCEDURE DIVISION.\n           GOBACK.\n") == []
    c = K.build_contract("Demo", "class Demo {}", "", "x.cbl")
    assert c["entry_points"] == [] and c["effects"] == [] and c["records"] == []
    assert "- none" in K.render_markdown(c)


def test_contract_entry_points_json_and_markdown_are_deterministic() -> None:
    layout = SimpleNamespace(type_name="Dfhcommarea", cobol_name="DFHCOMMAREA", section="LINKAGE", length=10,
                             fields=(SimpleNamespace(name="id", kind="text", offset=0, length=10),))  # fmt: skip
    c = K.build_contract("Demo", JAVA, CICS, "demo.cbl", (layout,))
    assert c["entry_points"] == ["void runTask()", "Resp handleLink(Req request)"]
    assert c["records"][0]["fields"] == [{"name": "id", "kind": "text", "offset": 0, "length": 10}]
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, CICS, "demo.cbl", (layout,)))
    assert json.loads(K.to_json(c))["schema_version"] == K.SCHEMA_VERSION
    md = K.render_markdown(c)
    assert "`Resp handleLink(Req request)`" in md
    assert "line 5: CICS `LINK` " in md and "PROGRAM('SUBPGM')" in md


def test_write_contract_writes_both_files(tmp_path: Path) -> None:
    import det_port

    src = tmp_path / "DEMO.cbl"
    src.write_text(CICS, encoding="utf-8")
    res = SimpleNamespace(service="Demo", java=JAVA, record_layouts=(), sql_hosts=())
    det_port.write_contract(tmp_path / "port", res, src, "no-such-corpus", "DEMO.cbl", tmp_path)
    assert json.loads((tmp_path / "port/contract/Demo.json").read_text(encoding="utf-8"))["source"] == "DEMO.cbl"
    assert (
        (tmp_path / "port/contract" / ("Demo." + "m" + "d"))
        .read_text(encoding="utf-8")
        .startswith("# Must-not-change contract")
    )


QUIRK = {
    "id": "q1",
    "title": "a quirk",
    "keep": "keep it",
    "rulings": ["r1"],
    "sites": [{"corpus": "c", "source": "a.cbl", "line": 1, "text": "MOVE 1 TO X.", "case": "k", "witness": "main"}],
}
REGISTER = {
    "rulings": [
        {"id": "r1", "issue": 7, "date": "2026-01-01", "ruling": "kept", "corpus": "c"},
        {"id": "r2", "issue": None, "date": "2026-01-02", "ruling": "everywhere"},
        {"id": "r3", "issue": None, "date": "2026-01-03", "ruling": "elsewhere", "corpus": "other"},
    ]
}
LINE = "           MOVE  1 TO X.\n"


def test_curated_selects_by_corpus_and_source_and_renders_both_sections() -> None:
    found, rulings = K.curated({"quirks": [QUIRK]}, REGISTER, "c", "a.cbl", LINE)
    assert [(q["id"], q["line"], q["case"]) for q in found] == [("q1", 1, "k")]
    assert [r["id"] for r in rulings] == ["r1", "r2"]
    c = K.build_contract("Demo", JAVA, LINE, "a.cbl", quirks=found, rulings=rulings)
    assert json.loads(K.to_json(c))["quirks"] == found
    md = K.render_markdown(c)
    assert "- line 1: a quirk. `MOVE 1 TO X.`. keep it (compared by case `k`, `main`)" in md
    assert "- `r1` (2026-01-01, #7): kept" in md and "- `r2` (2026-01-02): everywhere" in md
    assert K.curated({"quirks": [QUIRK]}, REGISTER, "c", "b.cbl", LINE)[0] == []
    assert "- none curated" in K.render_markdown(K.build_contract("Demo", JAVA, LINE, "b.cbl"))


@pytest.mark.parametrize(
    "source, rulings, message",
    [
        ("           MOVE 2 TO X.\n", REGISTER, "does not read"),
        ("      *MOVE 1 TO X.\n           GOBACK.\n", REGISTER, "line 1 does not read"),
        ("", REGISTER, "does not read"),
        (LINE, {"rulings": []}, "no such ruling: r1"),
    ],
)
def test_curated_refuses_a_stale_line_or_an_unknown_ruling(source: str, rulings: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        K.curated({"quirks": [QUIRK]}, rulings, "c", "a.cbl", source)


def test_every_curated_site_names_a_case_that_translates_it_and_a_witness() -> None:
    register = {r["id"] for r in RULINGS["rulings"]}
    for q in QUIRKS["quirks"]:
        assert set(q["rulings"]) <= register, q["id"]
    for quirk, site in SITES:
        case = json.loads((CASES / site["case"] / "case.json").read_text(encoding="utf-8"))
        sources = [case["program_source"]] + [p["program_source"] for p in case.get("programs", [])]
        where = f"{quirk} {site['source']}"
        assert case["corpus"] == site["corpus"] and site["source"] in sources, where
        witnesses = (
            {"main"} | {s["name"] for s in case.get("scenarios", [])} | {f["name"] for f in case.get("faults", [])}
        )
        assert site["witness"] in witnesses, where


def _corpus(name: str) -> Path:
    root = os.environ.get("GITGALAXY_MAINFRAME_CORPORA")
    if not root or not (Path(root) / name).is_dir():
        pytest.skip(f"the pinned corpus {name} is not fetched")
    return Path(root) / name


@pytest.mark.parametrize("corpus", sorted({s["corpus"] for _, s in SITES}))
def test_every_quoted_line_is_in_the_pinned_corpus(corpus: str) -> None:
    root = _corpus(corpus)
    for source in sorted({s["source"] for _, s in SITES if s["corpus"] == corpus}):
        K.curated(QUIRKS, RULINGS, corpus, source, read_source(root / source).text)  # raises on a stale line


@pytest.mark.parametrize(
    "quirk, shape",
    [
        ("abstime-s9-8-truncation", r"ABS(?:-)?TIME\s+PIC\s+S9\(8\)\s+COMP"),
        ("sqlrc-in-message-tail", r"MOVE\s+SQLCODE\s+TO\s+EM-SQLRC"),
    ],
)
def test_class_sweep_every_genapp_program_with_the_shape_is_curated(quirk: str, shape: str) -> None:
    root = _corpus("cics-genapp")
    have = {
        p.relative_to(root).as_posix()
        for p in (root / "base" / "src").glob("*.cbl")
        if re.search(shape, K._code_text(read_source(p).text)[0], re.I)
    }
    listed = {s["source"] for i, s in SITES if i == quirk} | set(QUIRKS["exempt"])
    assert have and have - listed == set()


HOSTS = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-NAME PIC X(20).
       01 WS-AMT PIC S9(7)V99.
       01 WS-BIN PIC S9(4) COMP.
       01 WS-PACK PIC S9(9) COMP-3.
       01 WS-NAME-IND PIC S9(4) COMP.
       01 WS-TEXT.
          49 WS-TEXT-LEN PIC S9(4) COMP.
          49 WS-TEXT-DATA PIC X(100).
       01 WS-ROW.
          05 WS-ID PIC 9(8).
          05 FILLER PIC X(2).
          05 WS-CODE PIC X(3).
       01 WS-OTHER.
          05 WS-CODE PIC X(5).
       01 WS-LIST.
          05 WS-ITEM PIC X(4) OCCURS 3 TIMES.
"""

STATEMENTS = """\
       EXEC SQL SELECT A, B INTO :WS-NAME:WS-NAME-IND, :WS-TEXT
           FROM T WHERE X = ':NOT-A-HOST' AND Y = :WS-AMT END-EXEC.
       EXEC SQL DECLARE C1 CURSOR FOR SELECT * FROM T
           WHERE K = :WS-BIN OR P = :WS-PACK END-EXEC.
       EXEC SQL INSERT INTO T VALUES (:WS-ROW, :WS-CODE OF WS-OTHER,
           :WS-ITEM, :WS-GONE) END-EXEC.
"""


def test_sql_host_variables_keep_their_declared_widths() -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import gen as G
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det.source import Line
    from gitgalaxy.tools.cobol_to_java.det.sql import Sql

    records = L.parse([Line(text, "DEMO.cbl", n) for n, text in enumerate((r[7:] for r in HOSTS.splitlines()), 1)])
    items: dict = {}
    for rec in records:
        for it in rec.walk():
            items.setdefault(it.name, []).append(it)

    def resolve(ref):
        return G.Gen.resolve(SimpleNamespace(items=items), ref)

    got = {h["name"]: h for h in Sql(SimpleNamespace(resolve=resolve), "DEMO", None, STATEMENTS).host_layouts()}
    assert sorted(got) == ["WS-AMT", "WS-BIN", "WS-CODE OF WS-OTHER", "WS-GONE", "WS-ITEM", "WS-NAME", "WS-PACK",
                           "WS-ROW", "WS-TEXT"]  # fmt: skip
    assert got["WS-NAME"]["bytes"] == 20 and got["WS-NAME"]["indicators"] == ["WS-NAME-IND"]
    amt = got["WS-AMT"]
    assert (amt["bytes"], amt["digits"], amt["scale"], amt["signed"]) == (9, 9, 2, True)
    assert (got["WS-BIN"]["usage"], got["WS-BIN"]["bytes"]) == ("BINARY", 2)
    assert (got["WS-PACK"]["usage"], got["WS-PACK"]["bytes"]) == ("PACKED", 5)
    assert (got["WS-TEXT"]["category"], got["WS-TEXT"]["text_bytes"], got["WS-TEXT"]["bytes"]) == ("VARCHAR", 100, 102)
    assert [(m["name"], m["bytes"]) for m in got["WS-ROW"]["members"]] == [("WS-ID", 8), ("WS-CODE", 3)]
    assert got["WS-CODE OF WS-OTHER"]["bytes"] == 5
    assert (got["WS-ITEM"]["occurs"], got["WS-ITEM"]["bytes"]) == (3, 4)
    assert "WS-GONE" in got["WS-GONE"]["unresolved"]
    md = K.render_markdown(K.build_contract("Demo", JAVA, "", "x.cbl", host_variables=list(got.values())))
    assert "- `WS-NAME` (indicator WS-NAME-IND): PIC X(20) DISPLAY, 20 bytes" in md
    assert "- `WS-TEXT`: VARCHAR, text up to 100 bytes (102 bytes with its length)" in md
    assert "host structure, 13 bytes: `WS-ID` PIC 9(8) DISPLAY, 8 bytes" in md
    assert "- `WS-GONE`: not resolved (" in md
    assert Sql(SimpleNamespace(resolve=resolve), "DEMO", None, "       GOBACK.").host_layouts() == []


def _dto(root: Path, name: str, body: str) -> None:
    path = root / "src/main/java/app/dto/contract" / f"{name}.java"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_dto_layouts_follow_the_service_into_nested_parts(tmp_path: Path) -> None:
    _dto(
        tmp_path,
        "Req",
        """// COBOL record REQ (copy), 34 bytes
public class Req {
    // REQ-ID: PIC 9(8), offset 0, 8 bytes
    private String id;
    // REQ-TAB: PIC X(4), offset 8, 12 bytes
    // OCCURS 3 TIMES
    private List<String> tab;
    // REQ-PCB: POINTER, offset 20, 4 bytes
    private String pcb;
    // offset 24, 10 bytes -> REQ-SUB
    private Sub sub;
}
""",
    )
    _dto(tmp_path, "Sub", "public class Sub {\n    // SUB-AMT: PIC S9(9) COMP-3, offset 0, 5 bytes\n"
         "    private BigDecimal amt;\n}\n")  # fmt: skip
    _dto(tmp_path, "Resp", "public class Resp {\n    // RESP-F: PIC X, offset 0, 1 bytes\n    private Double f;\n}\n")
    _dto(tmp_path, "Unused", "public class Unused {\n}\n")
    got = K.dto_layouts(tmp_path, JAVA)
    assert [d["dto"] for d in got] == ["Req", "Resp", "Sub"]
    req, resp, sub = got
    assert req["record_bytes"] == 34 and req["parts"] == [{"name": "sub", "dto": "Sub", "offset": 24}]
    assert [(x["cobol"], x["offset"], x["bytes"], x["occurs"]) for x in req["properties"]] == [
        ("REQ-ID", 0, 8, 1),
        ("REQ-TAB", 8, 4, 3),
        ("REQ-PCB", 20, 4, 1),
    ]
    assert "cannot convert" in resp["refused"]
    assert sub["properties"][0]["usage"] == "COMP-3" and sub["record_bytes"] is None
    c = K.build_contract("Demo", JAVA, "", "x.cbl", dtos=got)
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, "", "x.cbl", dtos=K.dto_layouts(tmp_path, JAVA)))
    md = K.render_markdown(c)
    assert "  - `tab` = `REQ-TAB` PIC X(4) DISPLAY at offset 8, 4 bytes, 3 times" in md
    assert "  - `sub` is `Sub` at offset 24" in md
    assert "- `Resp`: not laid out (" in md
    assert K.dto_layouts(tmp_path, "public class Demo {}") == []
