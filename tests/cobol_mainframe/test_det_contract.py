"""#10921: the must-not-change contract of a det port (entry points, records, external effects with their lines,
curated byte-exact quirks and owner rulings)."""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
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
DERIVED_SQL_FAULT = re.compile(r"(?P<base>.+?)--sql-[a-z0-9]+-\d+")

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
    assert [e["kind"] for e in K.source_effects("       PROCEDURE DIVISION.\n           CONTINUE.\n")] == ["end"]
    assert K.source_effects("       WORKING-STORAGE SECTION.\n       01 A PIC X.\n") == []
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
    res = SimpleNamespace(service="Demo", java=JAVA, record_layouts=(), sql_hosts=(), file_layouts=(), source_lines=(),
                          program_id="DEMO", outside_lines=frozenset(), dynamic_calls=())  # fmt: skip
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
        witnesses = {"main"} | {w["name"] for kind in ("scenarios", "faults", "calls") for w in case.get(kind, [])}
        # a derived SQL fault is named after the declared scenario it runs: <scenario>--sql-<program>-<line>
        derived = DERIVED_SQL_FAULT.fullmatch(site["witness"])
        assert (derived["base"] if derived else site["witness"]) in witnesses, where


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


CBSA = "cics-banking-sample-application-cbsa"
#: the third operand of STRING HH ':' MM ':' MM: the minutes again where the seconds belong
ABEND_TIME = re.compile(r"GRP-MM\s+DELIMITED BY SIZE,\s+':'\s+DELIMITED BY SIZE,\s+(?=WS-TIME-NOW-GRP-MM\b)")


def test_class_sweep_every_cbsa_abend_time_is_curated_or_exempt() -> None:
    root = _corpus(CBSA)
    have = set()
    for path in (root / "src" / "base" / "cobol_src").glob("*.cbl"):
        code = K._code_text(read_source(path).text)[0]
        name = path.relative_to(root).as_posix()
        have |= {f"{name}:{code.count(chr(10), 0, m.end()) + 1}" for m in ABEND_TIME.finditer(code)}
    sites = {f"{s['source']}:{s['line']}" for i, s in SITES if i == "cbsa-abend-time-minutes-twice"}
    assert sites and sites <= have
    assert have - sites - set(QUIRKS["exempt"]) == set()


CARDDEMO = "aws-mainframe-modernization-carddemo"
#: DISPLAY of a whole record: the sweep wants each program that has two of them for one record
RECORD_DISPLAY = re.compile(r"(?<![A-Z0-9-])DISPLAY\s+([A-Z0-9-]+-RECORD)(?![A-Z0-9-])", re.I)


def test_class_sweep_every_carddemo_record_displayed_twice_is_curated() -> None:
    root = _corpus(CARDDEMO)
    have = set()
    for path in root.rglob("*.cbl"):
        names = [n.upper() for n in RECORD_DISPLAY.findall(K._code_text(read_source(path).text)[0])]
        if len(names) != len(set(names)):
            have.add(path.relative_to(root).as_posix())
    listed = {s["source"] for i, s in SITES if i == "record-displayed-twice"}
    assert have and have == listed


def test_class_sweep_every_carddemo_one_digit_page_counter_is_curated() -> None:
    root = _corpus(CARDDEMO)
    have = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*.cbl")
        if re.search(r"SCREEN-NUM\s+PIC\s+9\(1\)", K._code_text(read_source(p).text)[0], re.I)
    }
    listed = {s["source"] for i, s in SITES if i == "one-digit-page-counter-wraps"}
    assert have and have == listed


@pytest.mark.parametrize(
    "quirk, suffix, shape",
    [
        ("query-parameter-name-ignored", ".cbl", r"UNSTRING\s+WEB-QUERYSTRING"),
        ("wto-bypass-never-taken", ".asm", r"\bBC\s+B'0000'"),
    ],
)
def test_class_sweep_every_zecs_site_with_the_shape_is_curated(quirk: str, suffix: str, shape: str) -> None:
    root = _corpus("zecs")
    have = [
        p.relative_to(root).as_posix()
        for p in sorted(root.rglob(f"*{suffix}"))
        for _ in re.finditer(shape, K._code_text(read_source(p).text)[0], re.I)
    ]
    # one curated site per occurrence: a site quotes the statement's first distinct line, not the matched one
    assert have and have == sorted(s["source"] for i, s in SITES if i == quirk)


def test_every_abend_time_witness_runs_on_a_clock_that_shows_the_quirk() -> None:
    # HH:MM:MM and HH:MM:SS read the same when the pinned minutes equal the seconds
    for case in {s["case"] for i, s in SITES if i == "cbsa-abend-time-minutes-twice"}:
        clock = json.loads((CASES / case / "case.json").read_text(encoding="utf-8"))["clock"]
        minutes, seconds = clock.split()[1].split(".")[0].split(":")[1:]
        assert minutes != seconds, case


def test_every_exemption_names_a_real_line_with_a_reason_and_is_not_also_curated() -> None:
    root = _corpus(CBSA)
    sites = {f"{s['source']}:{s['line']}" for _, s in SITES}
    assert QUIRKS["exempt"]
    for key, reason in QUIRKS["exempt"].items():
        source, _, line = key.rpartition(":")
        assert reason.strip() and key not in sites, key
        assert read_source(root / source).text.split("\n")[int(line) - 1][6:72].strip(), key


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


FILE_DATA = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       DATA DIVISION.
       FILE SECTION.
       FD  ACCT-FILE.
       01  ACCT-REC.
           05 ACCT-ID          PIC 9(11).
           05 ACCT-BAL         PIC S9(10)V99 COMP-3.
           05 ACCT-SEQ         PIC S9(4) COMP.
           05 ACCT-TAB         OCCURS 3 TIMES.
              10 ACCT-CODE     PIC X(2).
           05 ACCT-DATE        PIC X(8).
           05 ACCT-DATE-R      REDEFINES ACCT-DATE PIC 9(8).
           05 FILLER           PIC X(5).
           88 ACCT-NONE        VALUE SPACES.
       FD  OUT-FILE
           RECORD IS VARYING FROM 1 TO 20 DEPENDING ON WS-LEN.
       01  OUT-SHORT           PIC X(10).
       01  OUT-LONG            PIC X(20).
       SD  SORT-FILE.
       01  SORT-REC            PIC X(30).
"""


def _file(select: str, organization: str = "SEQUENTIAL", **more: object) -> object:
    from gitgalaxy.tools.cobol_to_java.det import gen as G

    f = G.FileDef(select, select.replace("-FILE", "DD"), organization, "SEQUENTIAL", None, None, fd=select)
    for k, v in more.items():
        setattr(f, k, v)
    return f


def test_file_layouts_list_every_byte_of_every_01() -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det.source import Line

    records = L.parse([Line(t, "DEMO.cbl", n) for n, t in enumerate((r[7:] for r in FILE_DATA.splitlines()), 1)])
    varying = {"min": 1, "max": 20, "depending": "WS-LEN"}
    files = {
        f.select: f
        for f in (
            _file("ACCT-FILE", "INDEXED", record_key="ACCT-ID"),
            _file("OUT-FILE", "LINE", varying=varying),
            _file("SORT-FILE", why="a sort file (SD)"),
            _file("GONE-FILE", why="no FD record"),
        )
    }
    acct, out, sort, gone = K.file_layouts(files, records)
    assert (acct["dd"], acct["organization"], acct["record_key"]) == ("ACCTDD", "INDEXED", "ACCT-ID")
    (rec,) = acct["records"]
    got = {x["name"]: x for x in rec["fields"]}
    assert rec["bytes"] == 39 and "ACCT-NONE" not in got
    assert (got["ACCT-BAL"]["offset"], got["ACCT-BAL"]["bytes"], got["ACCT-BAL"]["usage"]) == (11, 7, "PACKED")
    assert (got["ACCT-BAL"]["digits"], got["ACCT-BAL"]["scale"], got["ACCT-BAL"]["signed"]) == (12, 2, True)
    assert (got["ACCT-SEQ"]["offset"], got["ACCT-SEQ"]["bytes"]) == (18, 2)
    assert (got["ACCT-TAB"]["occurs"], got["ACCT-CODE"]["offset"]) == (3, 20)
    assert got["ACCT-DATE-R"]["redefines"] == "ACCT-DATE" and got["ACCT-DATE-R"]["offset"] == 26
    assert (got["FILLER"]["offset"], got["FILLER"]["bytes"]) == (34, 5)
    assert out["varying"] == varying and [(r["name"], r["bytes"]) for r in out["records"]] == [
        ("OUT-SHORT", 10),
        ("OUT-LONG", 20),
    ]
    assert sort["records"][0]["bytes"] == 30
    assert gone["records"] == [] and gone["note"] == "no FD record"
    md = K.render_markdown(K.build_contract("Demo", JAVA, "", "x.cbl", files=[acct, out, gone]))
    assert "- `ACCT-FILE` (DD `ACCTDD`, INDEXED, SEQUENTIAL, key `ACCT-ID`)" in md
    assert "    - `ACCT-BAL` PIC S9(10)V99 PACKED at offset 11, 7 bytes" in md
    assert "`ACCT-DATE-R` PIC 9(8) DISPLAY at offset 26, 8 bytes, redefines `ACCT-DATE`" in md
    assert "variable 1 to 20 bytes depending on `WS-LEN`" in md
    assert "- `GONE-FILE` (DD `GONEDD`, SEQUENTIAL, SEQUENTIAL) (note: no FD record)" in md


def test_entity_layouts_read_the_classes_the_forge_writes(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java import cobol_to_java_repository_forge as R

    key = [R.Field("T-TYPE", "tType", "String", 0, 2, "X(2)", None), R.Field("T-CD", "tCd", "Integer", 2, 4, "9(4)", None)]  # fmt: skip
    amt = R.Field("T-AMT", "tAmt", "java.math.BigDecimal", 6, 6, "S9(9)V99", None, usage="COMP-3")
    tab = R.Field("T-TAB", "tTab", "String", 12, 3, "X(3)", 2)
    layout = {"bytes": 18}
    st = R.Store({"organization": "INDEXED", "name": "TCAT"}, "Tcat", "tcat", "T-REC", "T.cpy", layout,
                 [*key, amt, tab], None, list(key), "TcatKey", "group key T-KEY")  # fmt: skip
    forge = R.RepositoryForge({}, {}, "com.acme")
    base = tmp_path / "src/main/java/com/acme/entity/vsam"
    base.mkdir(parents=True)
    (base / "Tcat.java").write_text(forge.entity_source(st), encoding="utf-8")
    (base / "TcatKey.java").write_text(forge.key_source(st), encoding="utf-8")
    (base / "Other.java").write_text("@Entity\npublic class Other {}\n", encoding="utf-8")
    got = K.entity_layouts(tmp_path, "class S { Tcat t; }")
    assert [e["entity"] for e in got] == ["Tcat", "TcatKey"]
    rec, k = got
    assert (rec["record"], rec["record_bytes"]) == ("T-REC", 18) and "refused" not in rec and "refused" not in k
    assert [(x["cobol"], x["property"], x["offset"], x["bytes"]) for x in rec["fields"]] == [
        ("T-AMT", "tAmt", 6, 6),
        ("T-TAB", "tTab", 12, 3),
    ]
    assert rec["fields"][0]["pic"] == "PIC S9(9)V99 COMP-3"
    assert [(x["cobol"], x["offset"], x["bytes"]) for x in k["fields"]] == [("T-TYPE", 0, 2), ("T-CD", 2, 4)]
    md = K.render_markdown(K.build_contract("Demo", JAVA, "", "x.cbl", entities=got))
    assert "- `Tcat` (record `T-REC`, 18 bytes)" in md and "- `TcatKey` (key class)" in md


def test_an_unreadable_entity_field_is_listed_not_dropped(tmp_path: Path) -> None:
    base = tmp_path / "src/main/java/a/entity/vsam"
    base.mkdir(parents=True)
    (base / "Bad.java").write_text(
        "@Entity\npublic class Bad {\n    // A: PIC X, offset None, None bytes\n    private String a;\n"
        "    // B: PIC X, offset 1, 1 bytes\n}\n",
        encoding="utf-8",
    )
    (got,) = K.entity_layouts(tmp_path, "Bad b;")
    assert got["fields"] == [] and len(got["refused"]) == 2
    assert "not read, keep as is" in "\n".join(K._entity_lines(got))


def test_screen_layouts_read_the_view_models_the_forge_writes(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java import cobol_to_java_screen_forge as F
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import ClassNames
    from gitgalaxy.tools.cobol_to_java.java_target import JavaTarget

    def bms(name: str | None, line: int, **more: object) -> dict:
        return {"name": name, "pos_line": line, "pos_column": 5, "length": 8, **more}

    label = bms(None, 1, initial='Amount, "net" (,) \\ :')
    amt = bms("AMT", 2, attrb="UNPROT,NUM,BRT", attributes="JUSTIFY=(RIGHT,ZERO)")
    pwd = bms("PWD", 3, attrb="UNPROT,DRK", initial='a", "b')
    row = bms("ROW", 4, occurs=3)
    forge = F.ScreenForge({}, "com.acme", JavaTarget(), ClassNames())
    base = tmp_path / "src/main/java/com/acme/dto/screen"
    base.mkdir(parents=True)
    for cls, name in (("OneScreen", "ONE"), ("TwoScreen", "TWO")):
        screen = F.Screen("SETA", name, "SETA.bms", cls, [label, amt, pwd, row],
                          [F.ScreenProp(amt, "amt", 1), F.ScreenProp(pwd, "pwd", 1), F.ScreenProp(row, "row", 3)])  # fmt: skip
        (base / f"{cls}.java").write_text(forge.view_model_source(screen), encoding="utf-8")
    (base / "ScreenField.java").write_text("public record ScreenField(String name) {}\n", encoding="utf-8")
    got = K.screen_layouts(tmp_path, "OneScreen a; TwoScreen b; ScreenField c;")
    assert [(s["screen"], s["mapset"], s["map"]) for s in got] == [
        ("OneScreen", "SETA", "ONE"),
        ("TwoScreen", "SETA", "TWO"),
    ]
    one = got[0]
    assert one["unnamed_literals"] == 1 and "refused" not in one
    a, p, r = one["fields"]
    assert (a["property"], a["input"], a["numeric"], a["bright"], a["justify"]) == (
        "amt",
        True,
        True,
        True,
        "RIGHT,ZERO",
    )
    assert (p["dark"], p["initial"], p["line"], p["column"], p["length"]) == (True, 'a", "b', 3, 5, 8)
    assert (r["property"], r["occurs"], r["input"]) == ("row", 3, False)
    md = K.render_markdown(K.build_contract("Demo", JAVA, "", "x.cbl", screens=got))
    assert "- `amt` = `AMT` at (2,5), 8 bytes; input, numeric, bright, justify RIGHT,ZERO" in md
    assert K.screen_layouts(tmp_path, "nothing") == []


def test_a_contract_without_files_entities_or_screens_says_none() -> None:
    c = K.build_contract("Demo", JAVA, "", "x.cbl")
    assert c["files"] == c["entities"] == c["screens"] == []
    md = K.render_markdown(c)
    for title in ("File records (every byte of each 01)", "VSAM entities", "BMS screens"):
        assert f"## {title}\n\n- none" in md


# #10921 slice 5: effects inside copybooks. The contract reads the translator's expanded lines.

HEAD = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A PIC X(10).
"""


def _expanded(tmp_path: Path, program: str, members: dict[str, str]) -> list[dict]:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det.source import program_lines

    src = tmp_path / "DEMO.cbl"
    src.write_text(program, encoding="utf-8")
    for name, text in members.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return K.expanded_effects(program_lines(src, []), str(src))


def _where(effects: list[dict]) -> list[tuple]:
    return [(e["kind"], e.get("copybook"), e["line"]) for e in effects]


def test_copy_brings_cics_sql_and_display_in_program_order(tmp_path: Path) -> None:
    program = (
        HEAD
        + """\
       PROCEDURE DIVISION.
           DISPLAY 'FIRST'.
           COPY PROCS.
           EXEC CICS RETURN END-EXEC.
"""
    )
    member = """\
      * EXEC CICS ABEND END-EXEC.
           EXEC CICS WRITEQ TS QUEUE('QQ') FROM(WS-A) END-EXEC.
           EXEC SQL DELETE FROM T WHERE A = :WS-A END-EXEC.
           DISPLAY 'IN MEMBER'.
"""
    effects = _expanded(tmp_path, program, {"PROCS.cpy": member})
    assert _where(effects) == [
        ("sysout", None, 7),
        ("cics", "PROCS.cpy", 2),
        ("sql", "PROCS.cpy", 3),
        ("sysout", "PROCS.cpy", 4),
        ("cics", None, 9),
    ]
    assert effects[2]["host_variables"] == ["WS-A"]


@pytest.mark.parametrize(
    "include",
    [
        "           EXEC SQL INCLUDE SQLPROC END-EXEC.\n",
        "           EXEC SQL\n               INCLUDE SQLPROC\n           END-EXEC.\n",
    ],
    ids=["one-line", "split"],
)
def test_sql_include_of_procedure_code(tmp_path: Path, include: str) -> None:
    member = "           EXEC SQL COMMIT END-EXEC.\n"
    effects = _expanded(tmp_path, HEAD + "       PROCEDURE DIVISION.\n" + include, {"SQLPROC.cpy": member})
    assert [(e["statement"], e["copybook"], e["line"]) for e in effects] == [("COMMIT", "SQLPROC.cpy", 1)]


def test_nested_replacing_and_twice(tmp_path: Path) -> None:
    program = (
        HEAD
        + """\
       PROCEDURE DIVISION.
           COPY OUTER REPLACING ==QNAME== BY =='ONE'==.
           COPY OUTER REPLACING ==QNAME== BY =='TWO'==.
"""
    )
    members = {
        "OUTER.cpy": "           COPY INNER.\n           EXEC CICS DELETEQ TS QUEUE(QNAME) END-EXEC.\n",
        "INNER.cpy": "           DISPLAY 'INNER'.\n",
    }
    effects = _expanded(tmp_path, program, members)
    assert _where(effects) == [("sysout", "INNER.cpy", 1), ("cics", "OUTER.cpy", 2)] * 2 + [("end", "OUTER.cpy", 2)]
    assert [e["options"]["QUEUE"] for e in effects if e["kind"] == "cics"] == ["'ONE'", "'TWO'"]


def test_file_control_from_a_copybook(tmp_path: Path) -> None:
    program = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           COPY SELECTS.
       PROCEDURE DIVISION.
           CONTINUE.
"""
    member = "           SELECT IN-FILE ASSIGN TO INFILE\n               ORGANIZATION IS INDEXED.\n"
    effect, tail = _expanded(tmp_path, program, {"SELECTS.cpy": member})
    assert tail["kind"] == "end" and tail["implicit"]
    assert (effect["select"], effect["organization"], effect["copybook"], effect["line"]) == (
        "IN-FILE",
        "INDEXED",
        "SELECTS.cpy",
        1,
    )


def test_a_table_declaration_and_a_literal_are_no_effect() -> None:
    src = """\
           EXEC SQL DECLARE CARD.T TABLE (A CHAR(1) NOT NULL) END-EXEC.
           EXEC SQL DECLARE C1 CURSOR FOR SELECT A FROM T END-EXEC.
           MOVE 'No more pages to display' TO WS-MSG.
           DISPLAY 'DO NOT DISPLAY ME'.
"""
    effects = K.source_effects(src)
    assert [(e["kind"], e.get("statement"), e.get("operand")) for e in effects] == [
        ("sql", "DECLARE", None),
        ("sysout", None, "'DO NOT DISPLAY ME'"),
    ]


def test_build_contract_and_markdown_name_the_copybook(tmp_path: Path) -> None:
    lines = [SimpleNamespace(text="    EXEC CICS RETURN END-EXEC.", file="x/PROCS.cpy", line=4)]
    c = K.build_contract("Demo", JAVA, "", "demo.cbl", source_lines=lines, program="x/demo.cbl")
    assert "line 4 of `PROCS.cpy`: CICS `RETURN`" in K.render_markdown(c)
    # with no expanded lines (an Assembler source) the source text is read as written
    asm = "         EXEC CICS RETURN\n"
    raw = K.build_contract("Demo", JAVA, asm, "demo.asm")
    assert raw["effects"] == K.source_effects(asm, cobol=False) != []


def test_cotrtlic_lists_the_sql_of_its_procedure_copybook() -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import cics as C
    from gitgalaxy.tools.cobol_to_java.det.source import program_lines

    corpus = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ".mainframe_corpora"))
    app = corpus / "aws-mainframe-modernization-carddemo" / "app"
    program = app / "app-transaction-type-db2" / "cbl" / "COTRTLIC.cbl"
    if not program.is_file():
        pytest.skip("the CardDemo corpus is not fetched")
    dirs = [program.parent.parent / d for d in ("cpy", "cpy-bms", "dcl")]
    lines = program_lines(program, [*dirs, app / "cpy", app / "cpy-bms", C.COPY])
    effects = K.expanded_effects(lines, str(program))
    member = [e for e in effects if e.get("copybook") == "CSDB2RPY.cpy" and e["kind"] in ("sql", "call")]
    assert [(e["kind"], e["line"]) for e in member] == [("sql", 23), ("call", 57)]
    assert member[1]["identifier"] == "LIT-DSNTIAC"


def _calls_of(code: str) -> list[dict]:
    src = "".join(f"           {line}\n" for line in code.splitlines())
    return [e for e in K.source_effects(src) if e["kind"] == "call"]


def _args(effect: dict) -> list[tuple[str, str]]:
    return [(a["by"], a["item"]) for a in effect["using"]]


def test_call_static_and_dynamic_targets() -> None:
    a, b, c = _calls_of("CALL 'SUB1'.\nCALL \"SUB2\"\n    USING WS-A.\nCALL WS-PGM OF WS-TAB (WS-I) USING WS-A.")
    assert (a["line"], a["program"], a["using"], a["returning"]) == (1, "SUB1", [], None) and "conditions" not in a
    assert b["program"] == "SUB2" and _args(b) == [("REFERENCE", "WS-A")]
    assert c["line"] == 4 and c["identifier"] == "WS-PGM OF WS-TAB(WS-I)" and "program" not in c


def test_call_by_modes_persist_and_operands_keep_their_qualifiers() -> None:
    (e,) = _calls_of(
        "CALL 'S' USING WS-A, BY CONTENT LENGTH OF WS-B 'LIT CALL X'\n"
        "    BY VALUE 4 WS-C IN WS-D(1 : 2)\n"
        "    BY REFERENCE ADDRESS OF WS-E OMITTED\n"
        "    RETURNING WS-RC."
    )
    assert _args(e) == [
        ("REFERENCE", "WS-A"),
        ("CONTENT", "LENGTH OF WS-B"),
        ("CONTENT", "'LIT CALL X'"),
        ("VALUE", "4"),
        ("VALUE", "WS-C IN WS-D(1 : 2)"),
        ("REFERENCE", "ADDRESS OF WS-E"),
        ("REFERENCE", "OMITTED"),
    ]
    assert e["returning"] == "WS-RC"


@pytest.mark.parametrize(
    "tail, phrase",
    [
        ("ON EXCEPTION MOVE 1 TO X END-CALL.", "ON EXCEPTION"),
        ("EXCEPTION MOVE 1 TO X.", "ON EXCEPTION"),
        ("ON OVERFLOW MOVE 1 TO X.", "ON OVERFLOW"),
        ("NOT ON EXCEPTION MOVE 1 TO X END-CALL.", "NOT ON EXCEPTION"),
        ("END-CALL.", None),
        ("NOT AT END MOVE 1 TO X.", None),
        ("ON SIZE ERROR MOVE 1 TO X.", None),
        ("ELSE MOVE 1 TO X.", None),
        ("MOVE 1 TO X.", None),
    ],
)
def test_call_argument_list_ends_and_names_its_condition_phrase(tail: str, phrase: str | None) -> None:
    (e,) = _calls_of(f"CALL 'S' USING WS-A\n    {tail}")
    assert _args(e) == [("REFERENCE", "WS-A")] and e.get("conditions") == ([phrase] if phrase else None)


def test_call_in_a_comment_literal_or_data_name_is_no_call() -> None:
    src = (
        "      * CALL 'NO1'.\n"
        "           DISPLAY 'CALL NO2' END-CALL-X 9000-CALL-SUB.  *> CALL 'NO3'\n"
        "           DISPLAY 'A LONG LITERAL THAT GOES ON\n"
        "      -    'CALL NO4'.\n"
        "           DISPLAY 'A' CALL 'YES' USING X'00' N'CALL NO5'.\n"
    )
    eff = K.source_effects(src)
    (call,) = [e for e in eff if e["kind"] == "call"]
    assert call["program"] == "YES" and _args(call) == [("REFERENCE", "X'00'"), ("REFERENCE", "N'CALL NO5'")]
    assert [e["kind"] for e in eff if e["line"] == 5] == ["sysout", "call"]  # text order on one line


def test_assembler_source_lists_its_call_macro_and_keeps_its_commands() -> None:
    src = "         CALL  SUBPGM,(A,B)\n         EXEC CICS RETURN END-EXEC\n"
    assert [e["kind"] for e in K.build_contract("Demo", JAVA, src, "X.ASM")["effects"]] == ["call", "cics"]
    assert [e["kind"] for e in K.build_contract("Demo", JAVA, src, "x.cbl")["effects"]] == ["call", "cics"]


def test_exec_dli_is_an_effect_and_both_kinds_render() -> None:
    src = (
        "           EXEC DLI GU USING PCB(1) SEGMENT(ROOT)\n"
        "               INTO(WS-SEG) END-EXEC.\n"
        "           CALL 'CBLTDLI' USING FUNC-GN BY CONTENT WS-A RETURNING WS-RC\n"
        "               ON EXCEPTION CONTINUE END-CALL.\n"
        "           CALL WS-PGM.\n"
    )
    dli = K.source_effects(src)[0]
    assert (dli["kind"], dli["verb"], dli["line"]) == ("dli", "GU", 1)
    c = K.build_contract("Demo", JAVA, src, "x.cbl")
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, src, "x.cbl"))
    md = K.render_markdown(c)
    assert "- line 1: DLI GU: `GU USING PCB(1) SEGMENT(ROOT) INTO(WS-SEG)`" in md
    assert (
        "- line 3: CALL `'CBLTDLI'` USING BY REFERENCE `FUNC-GN`, BY CONTENT `WS-A`, RETURNING `WS-RC`, "
        "with ON EXCEPTION" in md
    )
    assert "- line 5: CALL dynamic, the program named in `WS-PGM` USING nothing" in md


def test_call_from_a_member_keeps_its_line_and_member() -> None:
    from gitgalaxy.tools.cobol_to_java.det.source import Line

    lines = [Line("    PERFORM P.", "DEMO.cbl", 9), Line("    CALL 'SUB' USING A.", "lib/CALLS.cpy", 3)]
    (e,) = K.expanded_effects(lines, "DEMO.cbl")
    assert (e["program"], e["line"], e["copybook"]) == ("SUB", 3, "CALLS.cpy")


def test_calls_of_a_pinned_program_are_listed() -> None:
    root = _corpus("aws-mainframe-modernization-carddemo")
    path = root / "app/app-authorization-ims-db2-mq/cbl/PAUDBUNL.CBL"
    calls = [e for e in K.source_effects(read_source(path).text) if e["kind"] == "call"]
    assert [e["program"] for e in calls] == ["CBLTDLI", "CBLTDLI"]  # "GNP CALL FAILED" is a literal
    assert [a["item"] for a in calls[0]["using"]][0] == "FUNC-GN"


def _statements_of(body: str, kind: str) -> list[dict]:
    src = "       PROCEDURE DIVISION.\n" + "".join(f"           {line}\n" for line in body.split("\n"))
    return [e for e in K.source_effects(src) if e["kind"] == kind]


@pytest.mark.parametrize(
    "statement, target, source",
    [
        ("ACCEPT WS-A.", "WS-A", None),
        ("ACCEPT WS-A FROM SYSIN.", "WS-A", "SYSIN"),
        ("accept ws-a from console.", "ws-a", "CONSOLE"),
        ("ACCEPT WS-A FROM SYSIPT END-ACCEPT.", "WS-A", "SYSIPT"),
        ("ACCEPT WS-A FROM DATE.", "WS-A", "DATE"),
        ("ACCEPT WS-A FROM DATE YYYYMMDD.", "WS-A", "DATE YYYYMMDD"),
        ("ACCEPT WS-A FROM DAY.", "WS-A", "DAY"),
        ("ACCEPT WS-A FROM DAY YYYYDDD.", "WS-A", "DAY YYYYDDD"),
        ("ACCEPT WS-A FROM DAY-OF-WEEK.", "WS-A", "DAY-OF-WEEK"),
        ("ACCEPT WS-A FROM TIME", "WS-A", "TIME"),
        ("ACCEPT WS-A\n    FROM\n    TIME.", "WS-A", "TIME"),
        ("ACCEPT WS-A OF WS-B (WS-I) (1:4) FROM SYSIN.", "WS-A OF WS-B(WS-I)(1:4)", "SYSIN"),
        ("ACCEPT WS-A MOVE 1 TO X.", "WS-A", None),
    ],
)
def test_accept_names_its_item_and_source(statement: str, target: str, source: str | None) -> None:
    (e,) = _statements_of(statement, "accept")
    assert (e["target"], e["from"], e["line"]) == (target, source, 2)


@pytest.mark.parametrize(
    "statement, named",
    [
        ("CANCEL 'SUB1'.", ["SUB1"]),
        ('CANCEL "SUB1"', ["SUB1"]),
        ("CANCEL WS-PGM.", ["=WS-PGM"]),
        ("CANCEL WS-PGM OF WS-TAB (WS-I).", ["=WS-PGM OF WS-TAB(WS-I)"]),
        ("CANCEL 'A' WS-B, 'C'.", ["A", "=WS-B", "C"]),
        ("CANCEL 'A' MOVE 1 TO X.", ["A"]),
        ("IF X = 1 CANCEL 'A' ELSE CANCEL 'B' END-IF.", ["A", "B"]),
        ("CANCEL 'A'\n    EXEC CICS RETURN END-EXEC.", ["A"]),
    ],
)
def test_cancel_lists_every_program_named(statement: str, named: list[str]) -> None:
    effects = _statements_of(statement, "cancel")
    assert [e["program"] if "program" in e else "=" + e["identifier"] for e in effects] == named


def test_every_current_date_function_is_a_clock_read() -> None:
    body = (
        "MOVE FUNCTION CURRENT-DATE TO WS-A.\n"
        "MOVE function current-date(1:4) TO WS-B.\n"
        "DISPLAY FUNCTION CURRENT-DATE FUNCTION CURRENT-DATE.\n"
        "MOVE CURRENT-DATE TO WS-C.\n"
        "MOVE FUNCTION UPPER-CASE(FUNCTION\n    CURRENT-DATE) TO WS-D."
    )
    assert [e["line"] for e in _statements_of(body, "clock")] == [2, 3, 4, 4, 6]


def test_accept_cancel_and_clock_words_that_are_no_statement() -> None:
    src = (
        "       IDENTIFICATION DIVISION.\n"
        "       REMARKS. WE ACCEPT AND CANCEL ORDERS.\n"
        "       PROCEDURE DIVISION.\n"
        "      * ACCEPT NO1. CANCEL NO2.\n"
        "           DISPLAY 'ACCEPT NO3 CANCEL NO4 FUNCTION CURRENT-DATE'.  *> ACCEPT NO5\n"
        "           PERFORM 100-ACCEPT-ORDER.\n"
        "           PERFORM 200-CANCEL.\n"
        "           EXEC CICS HANDLE ABEND CANCEL END-EXEC.\n"
        "           EXEC CICS CANCEL REQID('R') END-EXEC.\n"
    )
    assert [e["kind"] for e in K.source_effects(src)] == ["sysout", "cics", "cics", "end"]
    asm = "         ACCEPT WS-A\n         CANCEL SUBPGM\n         MVC   A,FUNCTION CURRENT-DATE\n"
    got = K.build_contract("Demo", JAVA, asm, "X.ASM")["effects"]  # no COBOL statement: operations not recognised
    assert [(e["kind"], e["unparsed"], e["undefined"]) for e in got] == [
        ("macro", "ACCEPT WS-A", True),
        ("macro", "CANCEL SUBPGM", True),
    ]


def test_input_effects_from_a_member_keep_order_and_render(tmp_path: Path) -> None:
    program = (
        HEAD
        + """\
       PROCEDURE DIVISION.
           ACCEPT WS-A FROM SYSIN.
           COPY PROCS.
           MOVE FUNCTION CURRENT-DATE TO WS-A.
"""
    )
    member = "           CANCEL 'SUB' WS-P.\n           ACCEPT WS-A.\n"
    effects = _expanded(tmp_path, program, {"PROCS.cpy": member})
    assert _where(effects) == [
        ("accept", None, 7),
        ("cancel", "PROCS.cpy", 1),
        ("cancel", "PROCS.cpy", 1),
        ("accept", "PROCS.cpy", 2),
        ("clock", None, 9),
        ("end", None, 9),
    ]
    md = K.render_markdown({**K.build_contract("Demo", JAVA, "", "x.cbl"), "effects": effects})
    assert "- line 7: input `ACCEPT WS-A FROM SYSIN`" in md
    assert "- line 1 of `PROCS.cpy`: CANCEL `'SUB'` (its next CALL starts it in its initial state)" in md
    assert "CANCEL the program named in `WS-P`" in md
    assert "- line 2 of `PROCS.cpy`: input `ACCEPT WS-A`" in md
    assert "- line 9: reads the run's clock (`FUNCTION CURRENT-DATE`)" in md


def test_accepts_of_a_pinned_program_are_listed() -> None:
    root = _corpus("aws-mainframe-modernization-carddemo")
    path = root / "app/app-authorization-ims-db2-mq/cbl/CBPAUP0C.cbl"
    accepts = [e for e in K.source_effects(read_source(path).text) if e["kind"] == "accept"]
    assert [(e["target"], e["from"]) for e in accepts] == [
        ("CURRENT-DATE", "DATE"),
        ("CURRENT-YYDDD", "DAY"),
        ("PRM-INFO", "SYSIN"),
    ]


# the file verbs, SORT / MERGE, how the program ends and RETURN-CODE
BATCH_VERBS = ("open", "close", "read", "write", "rewrite", "delete", "start", "release", "return", "sort", "merge",
               "end", "operator", "return_code")  # fmt: skip


def _verbs(body: str) -> list[dict]:
    src = "       PROCEDURE DIVISION.\n" + "".join(f"           {line}\n" for line in body.split("\n"))
    return [
        {k: v for k, v in e.items() if k != "line"}
        for e in K.source_effects(src)
        if e["kind"] in BATCH_VERBS and not e.get("implicit")
    ]


@pytest.mark.parametrize(
    "body, effects",
    [
        (
            "OPEN INPUT IN-A IN-B\n     OUTPUT OUT-A WITH NO REWIND I-O MAST EXTEND LOG-F.",
            [
                {"kind": "open", "file": "IN-A", "mode": "INPUT"},
                {"kind": "open", "file": "IN-B", "mode": "INPUT"},
                {"kind": "open", "file": "OUT-A", "mode": "OUTPUT"},
                {"kind": "open", "file": "MAST", "mode": "I-O"},
                {"kind": "open", "file": "LOG-F", "mode": "EXTEND"},
            ],
        ),
        ("CLOSE IN-A WITH LOCK, IN-B.", [{"kind": "close", "file": "IN-A"}, {"kind": "close", "file": "IN-B"}]),
        ("READ IN-A.", [{"kind": "read", "file": "IN-A"}]),
        (
            "READ IN-A NEXT RECORD INTO WS-REC (1:8) AT END CONTINUE END-READ.",
            [{"kind": "read", "file": "IN-A", "direction": "NEXT", "into": "WS-REC(1:8)", "conditions": ["AT END"]}],
        ),
        (
            "READ MAST INTO WS-REC KEY IS K-ID OF MAST-REC\n    INVALID KEY CONTINUE END-READ.",
            [
                {
                    "kind": "read",
                    "file": "MAST",
                    "into": "WS-REC",
                    "key": "K-ID OF MAST-REC",
                    "conditions": ["INVALID KEY"],
                }
            ],
        ),
        ("READ IN-A END CONTINUE END-READ.", [{"kind": "read", "file": "IN-A", "conditions": ["AT END"]}]),
        ("WRITE OUT-REC.", [{"kind": "write", "record": "OUT-REC"}]),
        (
            "WRITE PRT-REC FROM WS-LINE AFTER ADVANCING 2 LINES\n    AT END-OF-PAGE CONTINUE END-WRITE.",
            [
                {
                    "kind": "write",
                    "record": "PRT-REC",
                    "from": "WS-LINE",
                    "advancing": "AFTER ADVANCING 2 LINES",
                    "conditions": ["AT END-OF-PAGE"],
                }
            ],
        ),
        ("REWRITE MAST-REC FROM WS-REC.", [{"kind": "rewrite", "record": "MAST-REC", "from": "WS-REC"}]),
        (
            "DELETE MAST RECORD INVALID KEY CONTINUE END-DELETE.",
            [{"kind": "delete", "file": "MAST", "conditions": ["INVALID KEY"]}],
        ),
        (
            "START MAST KEY IS NOT LESS THAN K-ID\n    INVALID KEY CONTINUE END-START.",
            [
                {
                    "kind": "start",
                    "file": "MAST",
                    "relation": "NOT LESS THAN",
                    "key": "K-ID",
                    "conditions": ["INVALID KEY"],
                }
            ],
        ),
        ("START MAST KEY >= K-ID.", [{"kind": "start", "file": "MAST", "relation": ">=", "key": "K-ID"}]),
        ("RELEASE S-REC FROM IN-REC.", [{"kind": "release", "record": "S-REC", "from": "IN-REC"}]),
        (
            "RETURN SORT-F INTO WS-REC AT END CONTINUE END-RETURN.",
            [{"kind": "return", "file": "SORT-F", "into": "WS-REC", "conditions": ["AT END"]}],
        ),
        ("GOBACK.", [{"kind": "end", "verb": "GOBACK"}]),
        ("STOP RUN RETURNING WS-RC.", [{"kind": "end", "verb": "STOP RUN", "returning": "WS-RC"}]),
        ("EXIT PROGRAM.", [{"kind": "end", "verb": "EXIT PROGRAM"}]),
        ("STOP 'MOUNT TAPE'.", [{"kind": "operator", "literal": "'MOUNT TAPE'"}]),
        ("EXIT.\nEXIT PERFORM.\nEXIT PARAGRAPH.\nEXIT SECTION.", []),
    ],
)
def test_batch_verb_forms(body: str, effects: list) -> None:
    assert _verbs(body) == effects


@pytest.mark.parametrize(
    "body, texts",
    [
        ("MOVE 16 TO RETURN-CODE.", ["MOVE 16 TO RETURN-CODE"]),
        ("COMPUTE RETURN-CODE = WS-A + 4.", ["COMPUTE RETURN-CODE = WS-A + 4"]),
        ("ADD 4 TO RETURN-CODE\nDISPLAY 'X'.", ["ADD 4 TO RETURN-CODE"]),
        ("IF RETURN-CODE NOT = 0\n    CONTINUE\nEND-IF.", ["IF RETURN-CODE NOT = 0"]),
        ("EVALUATE RETURN-CODE\n  WHEN 4 CONTINUE\nEND-EVALUATE.", ["EVALUATE RETURN-CODE"]),
        ("IF WS-A = 1 MOVE RETURN-CODE TO WS-B ELSE CONTINUE.", ["MOVE RETURN-CODE TO WS-B"]),
        ("ADD RETURN-CODE TO RETURN-CODE.", ["ADD RETURN-CODE TO RETURN-CODE"]),
        ("MOVE 1 TO CA-RETURN-CODE\nMOVE 'RETURN-CODE' TO WS-A.", []),
    ],
)
def test_statements_that_name_return_code(body: str, texts: list) -> None:
    assert [e["text"] for e in _verbs(body) if e["kind"] == "return_code"] == texts


def test_sort_and_merge_keep_their_keys_files_and_procedures() -> None:
    sort, merge = _verbs(
        "SORT SORT-F ON ASCENDING KEY K-ID K-DATE\n"
        "    ON DESCENDING KEY K-AMT\n"
        "    WITH DUPLICATES IN ORDER\n"
        "    INPUT PROCEDURE IS 100-IN THRU 199-EXIT\n"
        "    GIVING OUT-F.\n"
        "MERGE SORT-F ON ASCENDING KEY K-ID USING IN-A IN-B\n"
        "    OUTPUT PROCEDURE 200-OUT."
    )
    assert sort["keys"] == [
        {"key": "K-ID", "ascending": True},
        {"key": "K-DATE", "ascending": True},
        {"key": "K-AMT", "ascending": False},
    ]
    assert (sort["file"], sort["duplicates"], sort["giving"]) == ("SORT-F", True, ["OUT-F"])
    assert sort["input_procedure"] == ["100-IN", "199-EXIT"]
    assert (merge["using"], merge["output_procedure"]) == (["IN-A", "IN-B"], ["200-OUT"])


def test_a_table_sort_is_no_effect_and_an_unreadable_sort_is_kept() -> None:
    assert _verbs("SORT WS-ENTRY ON ASCENDING KEY WS-KEY.") == []
    (e,) = _verbs("SORT SORT-F ON ASCENDING KEY K-ID USING IN-A.")  # no GIVING or OUTPUT PROCEDURE
    assert e["kind"] == "sort" and e["unparsed"] and e["text"].endswith("USING IN-A")


@pytest.mark.parametrize(
    "body",
    [
        "*> OPEN INPUT IN-A\nDISPLAY 'CLOSE IN-A, GOBACK'.",
        "PERFORM 9000-START\nPERFORM 9100-READ\nPERFORM 9999-GOBACK.",
        "EXEC SQL DELETE FROM T WHERE ID = :WS-ID END-EXEC\nEXEC SQL OPEN C1 END-EXEC.",
        "EXEC CICS READ FILE('F') INTO(WS-R) END-EXEC\nEXEC CICS RETURN END-EXEC.",
    ],
)
def test_words_that_are_no_file_verb(body: str) -> None:
    assert _verbs(body.replace("*> ", "      *> ")) == []


def test_an_assembler_source_has_no_cobol_file_verb() -> None:
    src = "         OPEN  (INDD,INPUT)\n         CLOSE (INDD)\n"
    assert {e["kind"] for e in K.source_effects(src, cobol=False)} == {"open", "close"}
    assert all(e["assembler"] for e in K.source_effects(src, cobol=False))  # the macro, not the COBOL verb


def test_batch_verbs_in_a_copybook_keep_the_member_and_line(tmp_path: Path) -> None:
    program = HEAD + "       PROCEDURE DIVISION.\n           COPY IOPARA.\n"
    member = "           OPEN INPUT IN-A.\n           MOVE 8 TO RETURN-CODE.\n           GOBACK.\n"
    effects = _expanded(tmp_path, program, {"IOPARA.cpy": member})
    assert _where(effects) == [("open", "IOPARA.cpy", 1), ("return_code", "IOPARA.cpy", 2), ("end", "IOPARA.cpy", 3)]


def test_batch_verbs_render_and_are_deterministic() -> None:
    src = (
        "       PROCEDURE DIVISION.\n"
        "           OPEN INPUT IN-A.\n"
        "           READ IN-A INTO WS-R.\n"
        "           START MAST KEY = K-ID.\n"
        "           WRITE PRT-REC AFTER ADVANCING PAGE.\n"
        "           SORT S ON ASCENDING KEY K USING IN-A GIVING OUT-F.\n"
        "           MOVE 4 TO RETURN-CODE.\n"
        "           STOP 'WAIT'.\n"
        "           STOP RUN.\n"
    )
    c = K.build_contract("Demo", "class Demo {}", src, "x.cbl")
    md = K.render_markdown(c)
    for text in (
        "OPEN INPUT `IN-A`",
        "READ `IN-A` INTO `WS-R`",
        "START `MAST` KEY = `K-ID`",
        "WRITE `PRT-REC` AFTER ADVANCING PAGE",
        "SORT `S` on ascending `K`, USING `IN-A`, GIVING `OUT-F`",
        "RETURN-CODE `MOVE 4 TO RETURN-CODE`",
        "operator message `STOP 'WAIT'`",
        "the program ends here (`STOP RUN`)",
    ):
        assert text in md
    assert "SYSOUT" not in md.split("## Effects")[-1]
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", "class Demo {}", src, "x.cbl"))


def test_pinned_carddemo_batch_program_is_listed_exactly() -> None:
    source = read_source(next(_corpus(CARDDEMO).rglob("CBACT02C.cbl"))).text
    got = [(e["kind"], e["line"], e.get("file")) for e in K.source_effects(source) if e["kind"] in BATCH_VERBS]
    assert got == [
        ("end", 87, None),
        ("read", 93, "CARDFILE-FILE"),
        ("open", 120, "CARDFILE-FILE"),
        ("close", 138, "CARDFILE-FILE"),
        ("end", 174, None),
    ]


def test_class_sweep_every_carddemo_batch_verb_the_translator_parses_is_listed() -> None:
    """Verb for verb against the translator's own parse (copybooks expanded) of every program with no EXEC CICS."""
    pytest.importorskip("tree_sitter")
    from gitgalaxy.tools.cobol_to_java.det import source as SRC
    from gitgalaxy.tools.cobol_to_java.det import stmt as S

    def walk(st):
        yield st
        for block in (st.body, st.orelse, *[w[1] for w in st.whens], *st.phrases.values()):
            for x in block:
                yield from walk(x)

    root = _corpus(CARDDEMO)
    dirs = sorted(p for p in root.rglob("cpy*") if p.is_dir())
    verbs = {"OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "DELETE", "START", "RELEASE", "RETURN", "SORT", "MERGE"}
    listed = {v.lower() for v in verbs} | {"end"}
    checked = 0
    for path in sorted(root.rglob("*.[cC][bB][lL]")):
        text = read_source(path).text
        if "EXEC CICS" in text:
            continue
        try:
            proc = S.parse(SRC.program_lines(path, dirs))
        except Exception:  # noqa: S112 -- a program the translator refuses has no parse to compare with
            continue
        want: Counter = Counter()
        for st in (x for p in proc.paragraphs for s in p.body for x in walk(s)):
            if st.kind in ("OPEN", "CLOSE"):
                want[st.kind.lower()] += len(st.data["files"])
            elif st.kind in verbs:
                want[st.kind.lower()] += 1
            elif st.kind == "GOBACK" or (st.kind in ("STOP", "EXIT") and re.search("RUN|PROGRAM", st.text.upper())):
                want["end"] += 1
        got = Counter(e["kind"] for e in K.source_effects(text) if e["kind"] in listed and not e.get("implicit"))
        assert got == want, path.name
        checked += 1
    assert checked >= 15


@pytest.mark.parametrize(
    "body, conditions",
    [
        ("READ A AT END CONTINUE NOT AT END CONTINUE END-READ.", ["AT END", "NOT AT END"]),
        ("READ A NEXT RECORD END CONTINUE NOT END CONTINUE.", ["AT END", "NOT AT END"]),
        ("READ A INVALID CONTINUE NOT INVALID KEY CONTINUE END-READ.", ["INVALID KEY", "NOT INVALID KEY"]),
        ("WRITE R AFTER 1 EOP CONTINUE NOT AT EOP CONTINUE END-WRITE.", ["AT END-OF-PAGE", "NOT AT END-OF-PAGE"]),
        ("REWRITE R INVALID KEY CONTINUE.", ["INVALID KEY"]),
        (
            "READ A\n  AT END\n    READ B AT END CONTINUE END-READ\n  NOT AT END CONTINUE\nEND-READ.",
            ["AT END", "NOT AT END"],
        ),
        ("READ A AT END IF X = 1 PERFORM P END-IF NOT AT END CONTINUE END-READ.", ["AT END", "NOT AT END"]),
        ("READ A\nMOVE 1 TO X.", []),
        ("READ A END-READ\nIF X NOT = 1 CONTINUE END-IF.", []),
        ("READ A INTO W\nPERFORM P1 UNTIL EOF.\nREAD B AT END CONTINUE.", []),
        ("IF Y READ A ELSE READ B AT END CONTINUE END-IF.", []),
    ],
)
def test_file_verb_condition_phrases(body: str, conditions: list) -> None:
    first = _verbs(body)[0]
    assert first.get("conditions", []) == conditions


def test_a_nested_statements_phrases_are_its_own() -> None:
    nested = _verbs("READ A AT END READ B AT END CONTINUE END-READ END-READ.")
    assert [(e["file"], e["conditions"]) for e in nested] == [("A", ["AT END"]), ("B", ["AT END"])]
    unterminated = _verbs("READ A AT END READ B NOT AT END CONTINUE END-READ.")
    assert [(e["file"], e["conditions"]) for e in unterminated] == [("A", ["AT END"]), ("B", ["NOT AT END"])]


def test_phrases_of_a_period_scoped_statement_stop_at_the_period() -> None:
    effects = _verbs("READ A AT END CONTINUE.\nREAD B.")
    assert [e.get("conditions") for e in effects] == [["AT END"], None]


@pytest.mark.parametrize(
    "select, status",
    [
        ("SELECT F ASSIGN TO D FILE STATUS IS ST.", ["ST"]),
        ("SELECT F ASSIGN TO D FILE STATUS ST.", ["ST"]),
        ("SELECT F ASSIGN TO D ORGANIZATION IS INDEXED\n  RECORD KEY IS K FILE STATUS IS ST VS.", ["ST", "VS"]),
        ("SELECT F ASSIGN TO D FILE STATUS IS ST ACCESS MODE IS DYNAMIC.", ["ST"]),
        ("SELECT F ASSIGN TO D\n  FILE STATUS IS ST\n  .\nSELECT G ASSIGN TO E.", ["ST"]),
        ("SELECT F ASSIGN TO D.\nSELECT G ASSIGN TO E FILE STATUS IS ST.", None),
    ],
)
def test_select_lists_its_file_status_items(select: str, status: list | None) -> None:
    src = "       FILE-CONTROL.\n" + "".join(f"           {x}\n" for x in select.split("\n"))
    first = [e for e in K.source_effects(src) if e["kind"] == "file"][0]
    assert first.get("file_status") == status


def test_conditions_and_status_render_and_are_deterministic() -> None:
    src = (
        "       FILE-CONTROL.\n           SELECT F ASSIGN TO D FILE STATUS IS ST.\n"
        "       PROCEDURE DIVISION.\n           READ F AT END CONTINUE NOT AT END CONTINUE END-READ.\n"
    )
    effects = K.source_effects(src)
    assert effects == K.source_effects(src)
    lines = [K._effect_line(e) for e in effects]
    assert "FILE STATUS `ST`" in lines[0]
    assert lines[1].endswith("READ `F` (handles AT END, NOT AT END)")


def test_every_carddemo_condition_phrase_in_source_is_listed() -> None:
    """Program by program: the phrases the contract lists are the AT END / INVALID KEY headers the source spells."""
    checked = 0
    for path in sorted(_corpus(CARDDEMO).rglob("*.[cC][bB][lL]")):
        text = read_source(path).text
        if re.search(r"(?<![A-Z0-9-])SEARCH(?![A-Z0-9-])", text.upper()):
            continue  # a table SEARCH's AT END is no file phrase
        listed = sum(len(e.get("conditions", [])) for e in K.source_effects(text))
        spelled = len(re.findall(r"(?<![A-Z0-9-])(?:AT\s+END|INVALID\s+KEY)(?![A-Z0-9-])", text.upper()))
        assert listed == spelled, path.name
        checked += listed
    assert checked > 0


def _implicit(src: str) -> list[dict]:
    return [e for e in K.source_effects(src) if e.get("implicit")]


@pytest.mark.parametrize(
    ("last", "implicit"),
    [
        ("DISPLAY 'DONE'.", True),
        ("PERFORM 100-X.", True),
        ("CONTINUE.", True),
        ("GOBACK.", False),
        ("STOP RUN.", False),
        ("EXIT PROGRAM.", False),
        ("EXEC CICS RETURN END-EXEC.", False),
        ("EXEC CICS XCTL PROGRAM('P') END-EXEC.", False),
        ("EXEC CICS ABEND ABCODE('A') END-EXEC.", False),
        ("EXEC CICS SEND TEXT FROM(A) END-EXEC.", True),
    ],
)
def test_implicit_end_only_when_control_can_fall_off_the_end(last: str, implicit: bool) -> None:
    src = f"       PROCEDURE DIVISION.\n           DISPLAY 'A'.\n           {last}\n"
    got = _implicit(src)
    assert bool(got) is implicit
    if implicit:
        (e,) = got
        assert e["kind"] == "end" and e["verb"] == "END OF PROCEDURE DIVISION" and e["line"] == 3


def test_implicit_end_none_without_a_procedure_division_and_renders() -> None:
    assert _implicit("       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n       01 A PIC X.\n") == []
    src = "       PROCEDURE DIVISION.\n           DISPLAY 'A'.\n"
    c = K.build_contract("Demo", "class Demo {}", src, "x.cbl")
    assert "control falls off the end of the PROCEDURE DIVISION" in K.render_markdown(c)
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", "class Demo {}", src, "x.cbl"))


def test_class_sweep_every_carddemo_program_end_is_listed_once() -> None:
    """Each program lists one program-end effect at its last statement unless that statement already ends the run."""
    checked = 0
    for path in sorted(_corpus(CARDDEMO).rglob("*.[cC][bB][lL]")):
        text = read_source(path).text
        ends = [e for e in K.source_effects(text) if e["kind"] == "end"]
        assert len([e for e in ends if e.get("implicit")]) <= 1, path.name
        if "EXEC CICS" not in text:
            assert ends, path.name  # a batch program ends by an explicit verb or by falling off its end
        checked += 1
    assert checked >= 15


def _cont(text: str) -> str:
    return text.ljust(71) + "X\n"  # a non-blank column 72 continues the statement on the next line


ASM_SAMPLE = (
    """\
ASAM1    CSECT
         OPEN  (FILEOUT,OUTPUT,FILEIN)  OPEN DDNAMES
         GET   FILEIN,INREC           READ INPUT RECORD
         PUT   FILEOUT,OUTREC
* GET IN A COMMENT,NOTHING
         CLOSE (FILEOUT,,FILEIN)
         CLOSE FILEIN,MF=(E,LIST)
"""
    + _cont("FILEOUT  DCB   DSORG=PS,RECFM=FB,MACRF=(PM),DDNAME=OUTDD,")
    + """               SYNAD=BADOUT
FILEIN   DCB   DSORG=PS,MACRF=(GM),DDNAME=INDD,EODAD=READIEOF
"""
)


def _asm(src: str) -> list[dict]:
    return [{k: v for k, v in e.items() if k not in ("line", "assembler")} for e in K.source_effects(src, cobol=False)]


def test_assembler_file_macros_are_listed_per_dcb_with_the_dcb_exits() -> None:
    assert _asm(ASM_SAMPLE) == [
        {
            "kind": "open",
            "file": "FILEOUT",
            "mode": "OUTPUT",
            "ddname": "OUTDD",
            "dsorg": "PS",
            "recfm": "FB",
            "macrf": "(PM)",
            "synad": "BADOUT",
        },
        {
            "kind": "open",
            "file": "FILEIN",
            "mode": "INPUT",
            "ddname": "INDD",
            "dsorg": "PS",
            "macrf": "(GM)",
            "eodad": "READIEOF",
        },
        {
            "kind": "get",
            "file": "FILEIN",
            "record": "INREC",
            "ddname": "INDD",
            "dsorg": "PS",
            "macrf": "(GM)",
            "eodad": "READIEOF",
        },
        {
            "kind": "put",
            "file": "FILEOUT",
            "record": "OUTREC",
            "ddname": "OUTDD",
            "dsorg": "PS",
            "recfm": "FB",
            "macrf": "(PM)",
            "synad": "BADOUT",
        },
        {
            "kind": "close",
            "file": "FILEOUT",
            "ddname": "OUTDD",
            "dsorg": "PS",
            "recfm": "FB",
            "macrf": "(PM)",
            "synad": "BADOUT",
        },
        {"kind": "close", "file": "FILEIN", "ddname": "INDD", "dsorg": "PS", "macrf": "(GM)", "eodad": "READIEOF"},
        {"kind": "close", "unparsed": "CLOSE FILEIN,MF=(E,LIST)"},
    ]
    assert [e["line"] for e in K.source_effects(ASM_SAMPLE, cobol=False)][:4] == [2, 2, 3, 4]


def test_assembler_macros_that_are_no_file_macro() -> None:
    src = (
        "OPENX    DS    0H\n         MVC   GETAREA,=C'PUT X'\nGET      EQU   *\n         GETMAIN R,LV=100\n* PUT A,B\n"
    )
    assert _asm(src) == []


def test_assembler_macro_continuation_and_locate_mode() -> None:
    src = _cont("         OPEN  (IN1,(INPUT),OUT1,(OUTPUT),") + " " * 15 + "IN2)\n"
    src += "         GET   IN1\n         PUT   (R2),(R3)\n"
    got = _asm(src)
    assert [(e["kind"], e.get("file"), e.get("mode"), e.get("record")) for e in got] == [
        ("open", "IN1", "INPUT", None),
        ("open", "OUT1", "OUTPUT", None),
        ("open", "IN2", "INPUT", None),
        ("get", "IN1", None, None),
        ("put", "(R2)", None, "(R3)"),
    ]


def test_assembler_file_macros_render_and_are_deterministic() -> None:
    c = K.build_contract("Demo", JAVA, ASM_SAMPLE, "X.ASM")
    assert c["schema_version"] == 21
    md = K.render_markdown(c)
    assert (
        "- line 2: Assembler OPEN `FILEOUT` OUTPUT (DCB: DDNAME `OUTDD`, DSORG `PS`, RECFM `FB`, MACRF `(PM)`, SYNAD `BADOUT`)"
        in md
    )
    assert (
        "- line 3: Assembler GET `FILEIN` record `INREC` (DCB: DDNAME `INDD`, DSORG `PS`, MACRF `(GM)`, EODAD `READIEOF`)"
        in md
    )
    assert "Assembler CLOSE (unparsed, keep as is): `CLOSE FILEIN,MF=(E,LIST)`" in md
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, ASM_SAMPLE, "X.ASM"))
    assert [e["kind"] for e in K.build_contract("Demo", JAVA, ASM_SAMPLE, "x.cbl")["effects"]] != []


def test_pinned_zopeneditor_asam1_is_listed_exactly() -> None:
    root = _corpus("zopeneditor-sample")
    got = [
        (e["kind"], e["line"], e.get("file"))
        for e in K.source_effects(read_source(root / "ASM/ASAM1.asm").text, cobol=False)
        if e["kind"] in ("open", "close", "get", "put")
    ]
    assert got == [
        ("open", 98, "FILEOUT"),
        ("open", 101, "FILEIN"),
        ("close", 117, "FILEOUT"),
        ("close", 118, "FILEIN"),
        ("get", 127, "FILEIN"),
        ("put", 139, "FILEOUT"),
    ]


@pytest.mark.parametrize("opcode", sorted(K._ASM_SERVICE_MACROS))
def test_every_system_service_macro_is_listed_with_its_operands(opcode: str) -> None:
    got = _asm(f"         {opcode:<8}A,B    a remark\n")
    assert [(e["kind"], e["operands"]) for e in got] == [(opcode.lower(), "A,B")]


@pytest.mark.parametrize(
    ("statement", "named"),
    [
        ("CALL  SUB1,(A,B),VL", {"program": "SUB1"}),
        ("CALL  (15),(A)", {"identifier": "(15)"}),
        ("LINK  EP=SUB2,PARAM=(X)", {"program": "SUB2"}),
        ("LINK  EPLOC=PGMNAME", {"identifier": "PGMNAME"}),
        ("XCTL  (2,12),DE=(R5)", {"identifier": "(R5)"}),
        ("LOAD  EP='SUB3'", {"program": "SUB3"}),
        ("ATTACH EP=TASK1,ECB=E", {"program": "TASK1"}),
        ("DELETE EP=SUB3", {"program": "SUB3"}),
        ("XCTL  SF=(E,LIST)", {}),
    ],
)
def test_program_macros_name_their_program(statement: str, named: dict) -> None:
    (got,) = _asm(f"         {statement}\n")
    assert {k: v for k, v in got.items() if k in ("program", "identifier")} == named


def test_look_alikes_are_no_macro_and_the_execute_form_is_kept_whole() -> None:
    src = (
        "CALL     DS    0H\n"
        "         MVC   MSG,=C'WTO X'\n"
        "* CALL SUB1\n"
        ".* STIMER WAIT\n"
        "TIME     DS    F\n"
        "         GETMAIN R,LV=100\n"
    )
    assert _asm(src) == []
    assert _asm("         LOAD1 X\n") == [{"kind": "macro", "unparsed": "LOAD1 X", "undefined": True}]
    assert _asm("         WTO   MF=(E,LIST)\n") == [{"kind": "wto", "unparsed": "WTO MF=(E,LIST)"}]


def _maclib(tmp_path: Path, **members: str) -> list[Path]:
    for name, body in members.items():
        (tmp_path / f"{name}.mac").write_text(body, encoding="utf-8")
    return [tmp_path]


def _asm_listed(src: str, dirs: list | tuple = ()) -> list[tuple]:
    return [
        (e["line"], e["kind"], e.get("operands", e.get("unparsed", e.get("file"))), e.get("member"))
        for e in K.source_effects(src, cobol=False, macro_dirs=dirs)
    ]


def test_a_user_macro_is_expanded_with_its_parameters_on_the_invoking_line(tmp_path: Path) -> None:
    dirs = _maclib(
        tmp_path,
        waitit="* header\n         MACRO\n&L       WAITIT &B,&ID=00,&T=\n&L       STIMER WAIT,BINTVL=&B\n"
        "         WTO   'W&ID.X&T'\n         INNER &B\n         MEND\n",
        inner="         MACRO\n         INNER &A\n         CALL  &A\n         MEND\n",
    )
    src = "         CSECT\nHERE     WAITIT TEN,ID=42\n         WAITIT TWO\n"
    assert _asm_listed(src, dirs) == [
        (2, "stimer", "WAIT,BINTVL=TEN", "waitit.mac"),
        (2, "wto", "'W42X'", "waitit.mac"),
        (2, "call", "TEN", "inner.mac"),
        (3, "stimer", "WAIT,BINTVL=TWO", "waitit.mac"),
        (3, "wto", "'W00X'", "waitit.mac"),
        (3, "call", "TWO", "inner.mac"),
    ]
    assert _asm_listed(src) == [  # no library: the macro is named, not dropped
        (2, "macro", "WAITIT TEN,ID=42", None),
        (3, "macro", "WAITIT TWO", None),
    ]


def test_copy_members_are_read_and_a_missing_or_recursive_one_is_kept(tmp_path: Path) -> None:
    dirs = _maclib(
        tmp_path,
        io="         COPY  DCBS\n         PUT   OUTF,REC\n",
        dcbs="OUTF     DCB   DDNAME=OUTDD\n         EXEC CICS RETURN END-EXEC\n",
        again="         COPY  AGAIN\n",
    )
    src = "         COPY  IO\n         COPY  NOTHERE\n         COPY  AGAIN\n"
    assert _asm_listed(src, dirs) == [
        (1, "cics", None, "dcbs.mac"),
        (1, "put", "OUTF", "io.mac"),
        (2, "copy", "COPY NOTHERE", None),
        (3, "copy", "COPY AGAIN", "again.mac"),
    ]
    assert K.source_effects(src, cobol=False, macro_dirs=dirs)[1]["ddname"] == "OUTDD"


def test_a_definition_in_the_source_counts_only_where_invoked() -> None:
    define = "         MACRO\n         SAY   &M\n         WTO   &M\n         EXEC CICS RETURN END-EXEC\n         MEND\n"
    assert _asm_listed(define) == []
    got = _asm_listed(define + "         SAY   'HI'\n")
    assert [(line, kind, text) for line, kind, text, _ in got] == [(6, "wto", "'HI'"), (6, "cics", None)]


@pytest.mark.parametrize(
    "body",
    [
        "         AIF   ('&A' EQ '').X\n         WTO   &A\n.X       ANOP\n",
        "         &OTHER 'X'\n",
        "         SELF  &A\n         WTO   &A\n",
    ],
)
def test_a_macro_that_cannot_be_expanded_is_kept_whole(tmp_path: Path, body: str) -> None:
    dirs = _maclib(tmp_path, self=f"         MACRO\n         SELF  &A\n{body}         MEND\n")
    got = _asm_listed("         SELF  WTO\n", dirs)
    assert (1, "macro", "SELF WTO", "self.mac") in got
    assert all(line == 1 for line, *_ in got)


def test_conditional_assembly_with_no_effect_lists_nothing(tmp_path: Path) -> None:
    body = "         MACRO\n         PAD\n         AIF   (1 EQ 1).X\n         DS    F\n.X       ANOP\n         MEND\n"
    assert _asm_listed("         PAD\n", _maclib(tmp_path, pad=body)) == []


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("         ESTAE RECOVER\n", [(1, "macro", "ESTAE RECOVER", None)]),
        ("         &OP   A\n", [(1, "macro", "&OP A", None)]),
        ("         AIF   (&X EQ 1).SKIP\n", [(1, "conditional_assembly", "AIF (&X", None)]),
        ("         AGO   .SKIP\n", [(1, "conditional_assembly", "AGO .SKIP", None)]),
        (
            "         AGO   .S\n         WTO   'A'\n.S       ANOP\n",
            [(1, "conditional_assembly", "AGO .S", None), (2, "wto", "'A'", None)],
        ),
    ],
)
def test_what_the_reader_cannot_interpret_is_named(src: str, expected: list) -> None:
    assert _asm_listed(src) == expected


def test_an_unknown_operation_in_a_copy_member_or_a_macro_body_is_named(tmp_path: Path) -> None:
    dirs = _maclib(
        tmp_path,
        part="         NOSUCH A\n         AGO   .X\n",
        wrap="         MACRO\n         WRAP\n         OTHER B\n         MEND\n",
    )
    assert _asm_listed("         COPY  PART\n         WRAP\n", dirs) == [
        (1, "macro", "NOSUCH A", "part.mac"),
        (1, "conditional_assembly", "AGO .X", "part.mac"),
        (2, "macro", "OTHER B", "wrap.mac"),
    ]


def test_instructions_directives_and_storage_macros_are_not_reported() -> None:
    ops = (
        "USING LR STM LM MVC CLC CLI BE BNER JZ JLNE BRNZ BRC AP ZAP EDMK PACK TRT BCT BAS LA ICM SLL SR EX DC DS "
        "DSECT CSECT LTORG EJECT PRINT MNOTE SETC GBLA ANOP DFHEIENT DFHEISTG DFHEIEND DCB DCBE GETMAIN FREEMAIN "
        "SAVE END"
    ).split()
    assert _asm("".join(f"         {op:<9}A,B\n" for op in ops)) == []


def test_not_recognised_and_conditional_assembly_render() -> None:
    c = K.build_contract("Demo", JAVA, "         ESTAE R\n         AGO   .X\n", "X.asm")
    md = K.render_markdown(c)
    assert "- line 1: Assembler operation not recognised (a macro not given" in md
    assert "- line 2: Assembler conditional assembly, not evaluated" in md


_DCBS = "IN1      DCB   DDNAME=A,MACRF=GL\nIN2      DCB   DDNAME=B,MACRF=GM\n"


@pytest.mark.parametrize(
    "setup",
    [
        "         LA    2,IN1\n",
        "R2       EQU   2\n         LAY   R2,IN1\n",
        "LOOP     LA    2,IN1\n",
        "         LA    2,IN1\nLOOP     DS    0H\n",
        "         LA    2,IN2\n         LA    2,IN1\n",
        "         LA    2,IN1\n         L     3,SAVE\n         LM    4,6,SAVE\n         ST    2,SAVE\n",
        "         LA    2,IN1\n         GET   IN2,REC\n         CLI   REC,0\n         BE    DONE\n",
    ],
)
def test_a_register_dcb_operand_is_resolved_by_the_la_that_reaches_it(setup: str) -> None:
    (got,) = [e for e in _asm(_DCBS + setup + "         GET   (2),REC\n") if e.get("file") == "(2)"]
    assert (got["dcb"], got["ddname"]) == ("IN1", "A") and "candidates" not in got


@pytest.mark.parametrize(
    ("setup", "candidates"),
    [
        ("         LA    2,IN1\nLOOP     DS    0H\nX        DC    A(LOOP)\n", ["IN1"]),
        ("         LA    2,IN1\n         B     ON\n", ["IN1"]),
        ("         LA    2,IN1\n         EXEC  CICS GETMAIN SET(2) LENGTH(8)\n", ["IN1"]),
        ("         LA    2,IN1\n         MVCL  2,4\n", ["IN1"]),
        ("         LA    2,IN1\n         NOSUCH\n", ["IN1"]),
        ("         LA    2,IN1\n         BE    *+8\n", ["IN1"]),
        ("         LA    2,IN1\n         L     RX,SAVE\n", ["IN1"]),
        ("         LA    2,IN1\n         L     2,SAVE\n", None),
        ("         LA    2,AREA\n", None),
        ("         LA    2,IN1\n         LM    14,12,12(13)\n", None),
        ("         LA    2,IN1\n         BAS   2,SUB\n", None),
        ("", None),
    ],
)
def test_a_register_the_walk_cannot_follow_is_left_unresolved(setup: str, candidates: list | None) -> None:
    (got,) = [e for e in _asm(_DCBS + setup + "         GET   (2),REC\n") if e["kind"] == "get"]
    assert got["file"] == "(2)" and got.get("candidates") == candidates and "dcb" not in got and "ddname" not in got


def _register_gets(src: str) -> list[str | None]:
    """The DCB of each GET / PUT through register 2, in source order."""
    dcbs = _DCBS.replace("MACRF=GL", "MACRF=GL,EODAD=DONE")
    return [e.get("dcb") for e in _asm(dcbs + src) if e.get("file") == "(2)" and e["kind"] in ("get", "put")]


@pytest.mark.parametrize(
    "body",
    [
        # a label nothing branches to, and a labelled file macro
        "         LA    2,IN1\nNEXT     GET   (2),REC\n",
        # a read loop: the back edge agrees with the way in
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         CLI   REC,0\n         BNE   LOOP\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         B     LOOP\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         BCT   3,LOOP\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         JNE   LOOP\n         BR    14\n",
        # forward paths that load the same DCB
        (
            "         CLI   REC,0\n         BE    ELSE\n         LA    2,IN1\n         B     JOIN\n"
            "ELSE     LA    2,IN1\nJOIN     GET   (2),REC\n"
        ),
        # a copy of the register that holds the DCB
        "         LA    3,IN1\n         LR    2,3\n         GET   (2),REC\n",
        "         LA    3,IN1\n         B     ON\nON       LTR   2,3\n         GET   (2),REC\n",
        # a subroutine whose callers agree
        (
            "         LA    2,IN1\n         BAS   14,SUB\n         LA    2,IN1\n         BAL   14,SUB\n"
            "         BR    14\nSUB      GET   (2),REC\n         BR    14\n"
        ),
        # dead code and data after a branch do not reach the label
        "         LA    2,IN1\n         B     ON\n         LA    2,IN2\nW        DS    F\nON       GET   (2),REC\n",
    ],
)
def test_a_register_value_is_followed_across_labels_and_branches(body: str) -> None:
    assert _register_gets(body) == ["IN1"]


@pytest.mark.parametrize(
    "body",
    [
        # paths disagree, or one of them leaves the register unknown
        (
            "         CLI   REC,0\n         BE    ELSE\n         LA    2,IN1\n         B     JOIN\n"
            "ELSE     LA    2,IN2\nJOIN     GET   (2),REC\n"
        ),
        "         CLI   REC,0\n         BE    JOIN\n         LA    2,IN1\nJOIN     GET   (2),REC\n",
        # the loop body clobbers the register, calls out, or counts in it
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         L     2,SAVE\n         B     LOOP\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         CALL  SUB\n         B     LOOP\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         BCT   2,LOOP\n",
        # a label control can reach by its address
        "         LA    2,IN1\nDONE     GET   (2),REC\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         LA    8,LOOP\n         BR    8\n",
        "         ENTRY LOOP\n         LA    2,IN1\nLOOP     GET   (2),REC\n",
        # a branch whose target is not one label
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         B     4(14)\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         B     TABLE(15)\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\nAGAIN    EQU   LOOP\n         B     AGAIN\n",
        "         LA    2,IN1\nLOOP     GET   (2),REC\n         B     OUTSIDE\n",
        # where a call returns, nothing is known
        "         LA    2,IN1\n         BAS   14,SUB\n         GET   (2),REC\nSUB      BR    14\n",
        # only dead code, or a caller that disagrees
        "         LA    2,IN1\n         B     ON\n         GET   (2),REC\nON       BR    14\n",
        (
            "         LA    2,IN1\n         BAS   14,SUB\n         LA    2,IN2\n         BAS   14,SUB\n"
            "         BR    14\nSUB      GET   (2),REC\n         BR    14\n"
        ),
    ],
)
def test_a_register_whose_paths_disagree_or_cannot_be_traced_is_left_unresolved(body: str) -> None:
    assert _register_gets(body) == [None]


@pytest.mark.parametrize(
    "macro", ["GET   IN1", "PUT   IN1,REC", "OPEN  (IN1)", "CLOSE (IN1)", "WTO   'X'", "WTL   'X'"]
)
@pytest.mark.parametrize("register", [0, 1, 14, 15])
def test_a_file_or_message_macro_drops_the_registers_it_changes(macro: str, register: int) -> None:
    # after GET, register 1 holds the record's address, not the DCB loaded before it
    src = f"         LA    {register},IN1\n         {macro}\n         LR    3,{register}\n         PUT   (3),REC\n"
    (got,) = [e for e in _asm(_DCBS + src) if e.get("file") == "(3)"]
    assert "dcb" not in got
    kept = src.replace(f"LA    {register},", "LA    2,").replace(f"LR    3,{register}", "LR    3,2")
    (got,) = [e for e in _asm(_DCBS + kept) if e.get("file") == "(3)"]
    assert got["dcb"] == "IN1"


def test_the_location_counter_as_an_address_stops_the_register_walk() -> None:
    assert _register_gets("         LA    8,*\n         LA    2,IN1\n         GET   (2),REC\n") == [None]


def test_open_and_close_follow_their_register_across_a_loop() -> None:
    src = _DCBS + "         LA    2,IN1\n         OPEN  ((2))\nLOOP     GET   (2)\n         BNE   LOOP\n"
    got = [(e["kind"], e.get("dcb")) for e in _asm(src + "         CLOSE ((2))\n") if e.get("file") == "(2)"]
    assert got == [("open", "IN1"), ("get", "IN1"), ("close", "IN1")]


def test_open_and_close_name_the_dcb_their_register_holds() -> None:
    src = _DCBS + "         LA    2,IN1\n         LA    3,IN2\n         OPEN  ((2),INPUT,(3))\n         CLOSE ((2))\n"
    got = [(e["kind"], e["file"], e.get("dcb")) for e in _asm(src) if e["kind"] in ("open", "close")]
    assert got == [("open", "(2)", "IN1"), ("open", "(3)", "IN2"), ("close", "(2)", "IN1")]


def test_locate_mode_says_where_the_record_is() -> None:
    got = _asm(_DCBS + "         GET   IN1\n         GET   IN2,REC\n         LA    3,IN1\n         GET   (3)\n")
    assert [e.get("locate") for e in got] == [True, None, True]
    md = K.render_markdown(
        K.build_contract("Demo", JAVA, _DCBS + "         LA    3,IN1\n         GET   (3)\n", "a.asm")
    )
    assert "(locate mode: register 1 has the record's address) (the register holds DCB `IN1`)" in md
    md = K.render_markdown(
        K.build_contract(
            "Demo", JAVA, _DCBS + "         LA    3,IN1\nX        GET   (3)\n         DC    A(X)\n", "a.asm"
        )
    )
    assert "(the register is loaded with `IN1`; check other callers)" in md


def test_pinned_carddemo_assembler_reads_its_macro_libraries() -> None:
    app = _corpus("aws-mainframe-modernization-carddemo") / "app"
    dirs = [app / "asm", app / "maclib"]
    listed = _asm_listed(read_source(app / "asm/MVSWAIT.asm").text, dirs)
    got = [e for e in listed if e[1] not in ("end", "return_code")]
    assert [(kind, text, member) for _, kind, text, member in got] == [("stimer", "WAIT,BINTVL=BINLBL", "ASMWAIT.mac")]
    text = read_source(app / "asm/MVSWAIT.asm").text.splitlines()
    assert text[got[0][0] - 1].split()[0] == "ASMWAIT"
    text = read_source(app / "asm/COBDATFT.asm").text
    assert [k for _, k, *_ in _asm_listed(text, dirs) if k not in ("end", "return_code")] == []
    assert [e for e in _asm_listed(text) if e[1] == "copy"] == [
        (e, "copy", "COPY COCDATFT", None)
        for e, line in enumerate(read_source(app / "asm/COBDATFT.asm").text.splitlines(), 1)
        if line.split()[:2] == ["COPY", "COCDATFT"]
    ]


def test_assembler_service_macros_render_and_are_deterministic(tmp_path: Path) -> None:
    dirs = _maclib(tmp_path, say="         MACRO\n         SAY\n         WTO   'HI'\n         MEND\n")
    src = "         CALL  SUB1,(A)\n         LINK  EPLOC=N\n         SAY\n         COPY  GONE\n"
    c = K.build_contract("Demo", JAVA, src, "X.asm", macro_dirs=dirs)
    md = K.render_markdown(c)
    assert "- line 1: Assembler CALL of program `SUB1`: `SUB1,(A)`" in md
    assert "- line 2: Assembler LINK of the program taken from `N`: `EPLOC=N`" in md
    assert "- line 3 (from `say.mac`): Assembler WTO: `'HI'`" in md
    assert "- line 4: Assembler COPY (unparsed, keep as is): `COPY GONE`" in md
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, src, "X.asm", macro_dirs=dirs))


def test_assembler_exec_statements_need_no_end_exec() -> None:
    src = (
        "         EXEC CICS ASSIGN APPLID(APPLID) NOHANDLE\n"
        "* EXEC CICS ABEND\n"
        + _cont("         EXEC CICS VERIFY USERID(USERID) PASSWORD(PASSWORD)")
        + "              NOHANDLE\n"
        + "         EXEC CICS RETURN\n"
    )
    got = K.source_effects(src, cobol=False)
    assert [(e["line"], e["kind"], e["verb"], sorted(e["options"])) for e in got] == [
        (1, "cics", "ASSIGN", ["APPLID", "NOHANDLE"]),
        (3, "cics", "VERIFY", ["NOHANDLE", "PASSWORD", "USERID"]),
        (5, "cics", "RETURN", []),
    ]


@pytest.mark.parametrize("name", ["ZECS002.asm", "ZECSNC.asm"])
def test_pinned_zecs_assembler_lists_every_exec_cics(name: str) -> None:
    text = read_source(_corpus("zecs") / "Source" / name).text
    written = [n for n, ln in enumerate(text.splitlines(), 1) if not ln.startswith(("*", ".*")) and "EXEC CICS" in ln]
    got = K.source_effects(text, cobol=False)
    assert [e["line"] for e in got if e["kind"] == "cics"] == written
    assert all(e["verb"] for e in got if e["kind"] == "cics")


def _ends(src: str) -> list[tuple]:
    return [
        (e["line"], e["text"], e.get("conditional", False), e.get("internal", False))
        for e in K.source_effects(src, cobol=False)
        if e["kind"] == "end"
    ]


def _r15(src: str) -> list[str]:
    return [e["text"] for e in K.source_effects(src, cobol=False) if e["kind"] == "return_code"]


def test_every_dcb_attribute_is_listed_as_written_and_none_is_invented() -> None:
    src = (
        _cont("F1       DCB   DDNAME=D1,DSORG=PS,RECFM=VBA,LRECL=137,BLKSIZE=27998,")
        + _cont("               MACRF=(GM,PL),EODAD=E1,SYNAD=S1,")
        + "               EXLST=X1,BUFNO=5,LRECLX=9\n"
        + "F2       DCB   BUFNO=2\n"
        + "         OPEN  (F1,,F2)\n"
    )
    assert _asm(src) == [
        {
            "kind": "open",
            "file": "F1",
            "mode": "INPUT",
            "ddname": "D1",
            "dsorg": "PS",
            "recfm": "VBA",
            "lrecl": "137",
            "blksize": "27998",
            "macrf": "(GM,PL)",
            "eodad": "E1",
            "synad": "S1",
            "exlst": "X1",
        },  # fmt: skip
        {"kind": "open", "file": "F2", "mode": "INPUT"},
    ]
    md = K.render_markdown(K.build_contract("Demo", JAVA, src, "X.asm"))
    assert "RECFM `VBA`, LRECL `137`, BLKSIZE `27998`, MACRF `(GM,PL)`" in md


def test_the_dcbe_takes_precedence_and_a_missing_one_is_named() -> None:
    src = (
        "F1       DCB   DDNAME=D1,BLKSIZE=80,EODAD=OLD,SYNAD=KEPT,DCBE=X1\n"
        "X1       DCBE  BLKSIZE=0,EODAD=NEW,RMODE31=BUFF\n"
        "F2       DCB   DDNAME=D2,EODAD=E2,DCBE=GONE\n"
        "         CLOSE (F1,,F2)\n"
    )
    assert _asm(src) == [
        {"kind": "close", "file": "F1", "ddname": "D1", "blksize": "0", "eodad": "NEW", "synad": "KEPT"},
        {"kind": "close", "file": "F2", "ddname": "D2", "eodad": "E2", "dcbe": "GONE"},
    ]


@pytest.mark.parametrize(
    ("statement", "conditional"),
    [
        ("BR    14", False),
        ("BR    R14", False),
        ("BR    RET", False),
        ("BCR   15,14", False),
        ("BCR   B'1111',R14", False),
        ("BCR   X'F',14", False),
        ("BCR   8,14", True),
        ("BZR   R14", True),
        ("BNER  14", True),
        ("BSM   0,14", False),
        ("RETURN (14,12),RC=0", False),
        ("DFHEIRET RCREG=15", False),
    ],
)
def test_every_return_form_is_a_program_end(statement: str, conditional: bool) -> None:
    got = _ends(f"RET      EQU   14\n         {statement}\n")
    assert got == [(2, " ".join(statement.split()), conditional, False)]


@pytest.mark.parametrize(
    "statement",
    [
        "BR    1",
        "BR    R10",
        "BCR   0,14",
        "BSM   14,15",
        "B     RETURN",
        "BALR  14,15",
        "BR    NOWHERE",
        "BCR   15,R1",
    ],
)
def test_a_branch_that_is_no_return_ends_nothing(statement: str) -> None:
    assert _ends(f"         {statement}\n") == []
    assert _r15(f"         SR    15,15\n         {statement}\n") == []


def test_a_return_is_marked_when_the_source_calls_its_own_labels_through_14() -> None:
    src = "         BAS   R14,SUB\n         RETURN\nSUB      BR    R14\n"
    assert _ends(src) == [(2, "RETURN", False, False), (3, "BR R14", False, True)]
    md = K.render_markdown(K.build_contract("Demo", JAVA, src, "X.asm"))
    assert "Assembler program end `BR R14` (may be an internal subroutine's return)" in md
    assert "Assembler program end `RETURN`\n" in md
    assert _ends("         BAS   R10,SUB\n         BR    14\n") == [(2, "BR 14", False, False)]


def test_every_instruction_that_sets_register_15_is_listed() -> None:
    writes = ["SR    15,15", "LA    R15,8", "LH    RC,CODE", "LM    14,12,12(13)", "LM    R15,R1,AREA",
              "LM    R2,R15,AREA", "M     14,=F'2'", "DR    R14,R3", "SLDL  14,4", "L     X'F',SAVE"]  # fmt: skip
    others = ["ST    15,SAVE", "C     15,=F'0'", "CR    15,15", "LTR   R15,R15", "LR    15,15", "BALR  14,15",
              "LM    R0,R2,AREA", "LM    R2,R12,AREA", "M     2,=F'2'", "LA    14,8", "MVC   15(4,1),X"]  # fmt: skip
    src = "RC       EQU   15\n" + "".join(f"         {s}\n" for s in writes + others)
    assert _r15(src) == []  # no return: register 15 is nobody's return code
    assert _r15(src + "         BR    14\n") == [" ".join(s.split()) for s in writes]
    md = K.render_markdown(K.build_contract("Demo", JAVA, src + "         BR 14\n", "X.asm"))
    assert "Assembler sets register 15, where the return code is left: `SR 15,15`" in md


@pytest.mark.parametrize(
    ("app", "program", "listed"),
    [
        (CARDDEMO, "app/asm/COBDATFT.asm", [(60, "return_code"), (61, "return_code"), (62, "end")]),
        (CARDDEMO, "app/asm/MVSWAIT.asm", [(24, "return_code"), (27, "end")]),
        ("zecs", "Source/ZECS002.asm", [(239, "end"), (249, "end"), (259, "end"), (308, "end")]),
        ("zecs", "Source/ZECSNC.asm", [(232, "end")]),
    ],
)
def test_pinned_burned_assembler_ends_are_listed_exactly(app: str, program: str, listed: list) -> None:
    root = _corpus(app)
    dirs = [root / "app/asm", root / "app/maclib"] if app == CARDDEMO else []
    got = K.source_effects(read_source(root / program).text, cobol=False, macro_dirs=dirs)
    assert [(e["line"], e["kind"]) for e in got if e["kind"] in ("end", "return_code")] == listed
    assert [e.get("internal", False) for e in got if e["kind"] == "end"] == [app == "zecs"] * sum(
        kind == "end" for _, kind in listed
    )


@pytest.mark.parametrize(
    "body, conditions",
    [
        (
            "ON EXCEPTION CONTINUE NOT ON EXCEPTION CONTINUE END-CALL.",
            ["ON EXCEPTION", "NOT ON EXCEPTION"],
        ),
        ("NOT EXCEPTION CONTINUE EXCEPTION CONTINUE.", ["NOT ON EXCEPTION", "ON EXCEPTION"]),
        ("OVERFLOW CONTINUE NOT ON OVERFLOW CONTINUE.", ["ON OVERFLOW", "NOT ON OVERFLOW"]),
        (
            "ON EXCEPTION CALL 'B' ON EXCEPTION CONTINUE END-CALL\n    NOT ON EXCEPTION CONTINUE END-CALL.",
            ["ON EXCEPTION", "NOT ON EXCEPTION"],
        ),
        # STRING takes OVERFLOW only, so the NOT ON EXCEPTION after it is the CALL's
        (
            "ON EXCEPTION STRING WS-A DELIMITED BY SIZE INTO WS-B\n    NOT ON EXCEPTION CONTINUE.",
            ["ON EXCEPTION", "NOT ON EXCEPTION"],
        ),
        # DISPLAY takes no phrase in IBM's COBOL
        ("ON EXCEPTION DISPLAY 'X' NOT ON EXCEPTION CONTINUE.", ["ON EXCEPTION", "NOT ON EXCEPTION"]),
        # an END-IF closes the CALL nested inside it
        (
            "ON EXCEPTION IF A CALL 'B' END-IF\n    NOT ON EXCEPTION CONTINUE END-CALL.",
            ["ON EXCEPTION", "NOT ON EXCEPTION"],
        ),
        ("ON EXCEPTION CALL 'B' NOT ON EXCEPTION CONTINUE.", ["ON EXCEPTION"]),
        ("END-CALL ADD 1 TO X ON SIZE ERROR CONTINUE.", None),
    ],
)
def test_call_keeps_every_condition_phrase_of_its_own(body: str, conditions: list | None) -> None:
    e = _calls_of(f"CALL 'S'\n    {body}")[0]
    assert e.get("conditions") == conditions


def test_a_call_in_an_if_stops_at_its_end_if() -> None:
    e = _calls_of("IF A CALL 'S' ON OVERFLOW CONTINUE END-IF\n    CALL 'T' ON EXCEPTION CONTINUE.")[0]
    assert e["conditions"] == ["ON OVERFLOW"]


def test_dynamic_call_and_cancel_list_the_names_the_source_gives() -> None:
    src = "".join(
        f"       {line}\n"
        for line in (
            "DATA DIVISION.",
            "WORKING-STORAGE SECTION.",
            " 01 WS-PGM PIC X(8) VALUE 'ALPHA'.",
            " 01 WS-SRC PIC X(8) VALUE 'GAMMA'.",
            " 01 WS-NONE PIC X(8).",
            "PROCEDURE DIVISION.",
            "    MOVE 'BETA' TO WS-PGM.",
            "    MOVE WS-SRC TO WS-PGM.",
            "    CALL WS-PGM.",
            "    CANCEL WS-PGM.",
            "    CALL WS-NONE.",
            "    CALL WS-PGM (1).",
            "    CALL WS-PGM OF WS-G.",
        )
    )
    effects = K.source_effects(src)
    got = [e.get("candidates") for e in effects if e["kind"] in ("call", "cancel")]
    assert got == [["ALPHA", "BETA", "GAMMA"], ["ALPHA", "BETA", "GAMMA"], None, None, None]
    md = K.render_markdown(K.build_contract("Demo", JAVA, src, "x.cbl"))
    assert md.count("others possible: `ALPHA`, `BETA`, `GAMMA`") == 2


def test_dynamic_call_reads_a_value_from_a_copybook() -> None:
    from gitgalaxy.tools.cobol_to_java.det.source import Line

    lines = [
        Line(" 01 LIT-PGM PIC X(8) VALUE 'DSNTIAC'.", "lib/W.cpy", 1),
        Line(" PROCEDURE DIVISION.", "DEMO.cbl", 2),
        Line("     CALL LIT-PGM.", "DEMO.cbl", 3),
    ]
    (e,) = [e for e in K.expanded_effects(lines, "DEMO.cbl") if e["kind"] == "call"]
    assert e["candidates"] == ["DSNTIAC"]


def _translated(
    tmp: Path, data: list[str], proc: list[str], copies: dict[str, str] | None = None, kind: str = "call"
) -> list[dict]:
    """The CALL (or `kind`) effects of the contract of a translated program (no estate: none of the names has a callee)."""
    pytest.importorskip("tree_sitter_language_pack")
    from test_det_programs import program

    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp / "DEMO.cbl"
    src.write_text(program("DEMO", data, proc), encoding="utf-8")
    for name, text in (copies or {}).items():
        (tmp / name).write_text(text, encoding="utf-8")
    res = P.translate(src, [tmp], "public class DemoService {\n}\n", "demo", None, tmp / "project")
    c = K.build_contract(res.service, res.java, src.read_text(encoding="utf-8"), "DEMO.cbl",
                         source_lines=res.source_lines, program=str(src), dynamic_calls=res.dynamic_calls)  # fmt: skip
    return [e for e in c["effects"] if e["kind"] == kind]


_TABLE = [
    "01 TBL.",
    "   05 FILLER PIC X(8) VALUE 'CALLEEA'.",
    "   05 FILLER PIC X(8) VALUE 'CALLEEB'.",
    "01 TBL-R REDEFINES TBL.",
    "   05 T-NAME PIC X(8) OCCURS 2 TIMES.",
    "01 PGM PIC X(8).",
]


@pytest.mark.parametrize(
    "data, proc, names",
    [
        (["01 PGM PIC X(8) VALUE 'ALPHA'."], ["CALL PGM"], ["ALPHA"]),
        (["01 PGM PIC X(8)."], ["MOVE 'BETA' TO PGM", "CALL PGM"], ["BETA"]),
        (_TABLE, ["MOVE T-NAME(2) TO PGM", "CALL PGM"], ["CALLEEB"]),
        (["01 PGM PIC X(8) VALUE 'ALPHA'.", "01 X PIC 9."],
         ["IF X = 1", "    MOVE 'BETA' TO PGM", "END-IF", "CALL PGM"], ["ALPHA", "BETA"]),  # fmt: skip
        (["01 G.", "   05 PGM PIC X(8) VALUE 'ALPHA'."], ["CALL PGM IN G"], ["ALPHA"]),
        (["01 PGM PIC X(8) VALUE 'ALPHA'."], ["CALL PGM ON EXCEPTION CONTINUE END-CALL"], ["ALPHA"]),
    ],
    ids=["value", "move", "value-table", "two-values", "qualified", "on-exception"],
)  # fmt: skip
def test_a_dynamic_call_lists_every_name_the_item_holds(
    tmp_path: Path, data: list[str], proc: list[str], names: list[str]
) -> None:
    (e,) = _translated(tmp_path, data, proc)
    assert e["targets"] == names and "candidates" not in e
    listed = ", ".join(f"`'{n}'`" for n in names)
    assert f"(the names it can hold when the CALL runs: {listed})" in K._effect_line(e)


@pytest.mark.parametrize(
    "data, proc",
    [
        (["01 PGM PIC X(8) VALUE 'ALPHA'.", "01 X PIC X(8)."], ["MOVE X TO PGM", "CALL PGM"]),
        (["01 PGM PIC X(8) VALUE 'ALPHA'."], ["STRING 'BE' 'TA' DELIMITED BY SIZE INTO PGM", "CALL PGM"]),
        (["01 PGM PIC X(8) VALUE 'ALPHA'."], ["CALL 'SETNAME' USING PGM", "CALL PGM"]),
        (_TABLE + ["01 I PIC 9."], ["MOVE T-NAME(I) TO PGM", "CALL PGM"]),
    ],
    ids=["unknown-move", "string", "passed-to-call", "computed-subscript"],
)
def test_a_dynamic_call_of_an_unknown_item_claims_no_targets(tmp_path: Path, data: list[str], proc: list[str]) -> None:
    assert not any("targets" in e for e in _translated(tmp_path, data, proc))


def test_a_dynamic_call_from_a_copybook_has_targets_on_the_member_s_line(tmp_path: Path) -> None:
    member = "       CALL-IT.\n           CALL PGM.\n"
    (e,) = _translated(
        tmp_path, ["01 PGM PIC X(8) VALUE 'ALPHA'."], ["PERFORM CALL-IT", "GOBACK.", "COPY CALLIT."],
        {"CALLIT.cpy": member},
    )  # fmt: skip
    assert (e["copybook"], e["line"], e["targets"]) == ("CALLIT.cpy", 2, ["ALPHA"])


def test_two_calls_on_one_line_number_claim_nothing_if_one_is_unknown() -> None:
    from types import SimpleNamespace as NS

    from gitgalaxy.tools.cobol_to_java.det import dyncall as DYN

    pytest.importorskip("tree_sitter_language_pack")

    def call(name: str):
        return DYN.S.Stmt("CALL", 7, f"CALL {name}", data={"dynamic": DYN.E.Ref(name)})

    gen = NS(p=NS(proc=NS(paragraphs=[NS(body=[call("PGM"), call("PGM")])])))
    answers = iter([["A"], DYN.Unknown("no")])

    def values(_gen, _s, _ref=None, tables=False):
        got = next(answers)
        if isinstance(got, Exception):
            raise got
        return got

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(DYN, "values", values)
        assert DYN.resolved(gen) == ()
        answers = iter([["A"], ["B"]])
        assert DYN.resolved(gen) == ((7, "PGM", ("A", "B")),)


def test_the_value_table_call_of_dbb_epscsmrt_names_its_program(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    app = _corpus("dbb-mortgage-application") / "zBuilder/MortgageApplication"
    src = app / "cobol/epscsmrt.cbl"
    stub = "public class EpscsmrtService {\n}\n"
    res = P.translate(src, [app / "copybook", app / "cobol"], stub, "demo", None, tmp_path / "project")
    assert [(line, names) for line, _, names in res.dynamic_calls] == [(48, ("EPSMPMT",))]


def _linked(tmp: Path, data: list[str], proc: list[str], copies: dict[str, str] | None = None) -> list[dict]:
    """The CICS LINK / XCTL effects of the translated program's contract."""
    effects = _translated(tmp, data, proc, copies, kind="cics")
    return [e for e in effects if e["verb"] in ("LINK", "XCTL")]


_PGM = ["01 PGM PIC X(8) VALUE 'ALPHA'."]
_LINK = "EXEC CICS LINK PROGRAM(PGM) END-EXEC"


@pytest.mark.parametrize(
    "data, proc, names",
    [
        (_PGM, [_LINK], [["ALPHA"]]),
        (["01 W PIC X.", "LOCAL-STORAGE SECTION.", "01 PGM PIC X(8) VALUE 'ALPHA'."], [_LINK], [["ALPHA"]]),
        (_PGM, ["EXEC CICS XCTL PROGRAM(PGM) END-EXEC"], [["ALPHA"]]),
        (["01 PGM PIC X(8)."], ["MOVE 'BETA' TO PGM", _LINK], [["BETA"]]),
        (_TABLE, ["MOVE T-NAME(2) TO PGM", _LINK], [["CALLEEB"]]),
        (["01 G.", "   05 PGM PIC X(8) VALUE 'ALPHA'."], ["EXEC CICS LINK PROGRAM(PGM OF G) END-EXEC"], [["ALPHA"]]),
        (_PGM, ["exec cics link Program ( pgm ) end-exec"], [["ALPHA"]]),
        (_PGM + ["01 C PIC X(10).", "01 R PIC S9(8) COMP."],
         ["EXEC CICS LINK", "    PROGRAM(PGM)", "    COMMAREA(C) RESP(R)", "END-EXEC"], [["ALPHA"]]),  # fmt: skip
        (_PGM, [_LINK, "EXEC CICS XCTL PROGRAM(PGM) END-EXEC", _LINK], [["ALPHA"]] * 3),
        (_PGM, ["EXEC CICS LOAD PROGRAM(PGM) END-EXEC", "EXEC CICS HANDLE ABEND PROGRAM(PGM) END-EXEC", _LINK],
         [["ALPHA"]]),  # fmt: skip
    ],
    ids=["link", "local-storage", "xctl", "move", "value-table", "qualified", "spacing", "multi-line", "repeated", "load-handle"],
)  # fmt: skip
def test_a_cics_program_data_name_lists_every_name(
    tmp_path: Path, data: list[str], proc: list[str], names: list[list[str]]
) -> None:
    got = _linked(tmp_path, data, proc)
    assert [e.get("targets") for e in got] == names
    assert all("candidates" not in e for e in got)


@pytest.mark.parametrize(
    "data, proc",
    [
        (["01 G.", "   05 PGM PIC X(8) VALUE 'ALPHA'.", "01 H PIC X(8)."], ["MOVE H TO G", _LINK]),
        (["01 G.", "   05 PGM PIC X(8) VALUE 'ALPHA'."], ["EXEC CICS LINK PROGRAM(PGM) COMMAREA(G) END-EXEC"] * 2),
        (_PGM, ["EXEC CICS ASSIGN PROGRAM(PGM) END-EXEC", _LINK]),
        (_PGM, ["EXEC CICS INQUIRE PROGRAM(PGM) NEXT END-EXEC", _LINK]),
        (_PGM, ["EXEC CICS LINK PROGRAM(PGM(1:4)) END-EXEC"]),
        (["01 X PIC X."], ["EXEC CICS LINK PROGRAM(NOWHERE) END-EXEC"]),
    ],
    ids=["group-move", "commarea-holds-it", "assign", "inquire-next", "refmod", "undeclared"],
)
def test_a_cics_program_data_name_claims_no_targets_when_unknown(
    tmp_path: Path, data: list[str], proc: list[str]
) -> None:
    got = _linked(tmp_path, data, proc)
    assert got and all("targets" not in e for e in got)


def test_a_literal_cics_program_adds_no_keys(tmp_path: Path) -> None:
    (e,) = _linked(tmp_path, _PGM, ["EXEC CICS LINK PROGRAM('OTHER') END-EXEC"])
    assert "targets" not in e and "candidates" not in e


def test_a_cics_program_value_from_a_copybook_is_a_target(tmp_path: Path) -> None:
    (e,) = _linked(tmp_path, ["COPY W."], [_LINK], {"W.cpy": "       01 PGM PIC X(8) VALUE 'ALPHA'.\n"})
    assert e["targets"] == ["ALPHA"]


def test_an_unresolved_cics_program_lists_candidates_and_both_render() -> None:
    src = "".join(
        f"       {line}\n"
        for line in (
            "PROCEDURE DIVISION.",
            "    MOVE 'ALPHA' TO PGM.",
            "    EXEC CICS LINK PROGRAM(PGM) END-EXEC.",
            "    EXEC CICS XCTL PROGRAM(PGM) END-EXEC.",
            "    EXEC CICS LINK PROGRAM('BETA') END-EXEC.",
        )
    )
    c = K.build_contract("Demo", JAVA, src, "x.cbl")
    assert [e.get("candidates") for e in c["effects"] if e["kind"] == "cics"] == [["ALPHA"], ["ALPHA"], None]
    md = K.render_markdown(c)
    assert md.count("others possible: `ALPHA`") == 2
    c["effects"] = K._add_targets(c["effects"], ((3, "PGM", ("ALPHA",)),))
    assert "(the names it can hold when the command runs: `'ALPHA'`)" in K.render_markdown(c)


def test_a_call_after_a_link_of_the_same_item_still_resolves(tmp_path: Path) -> None:
    (e,) = _translated(tmp_path, _PGM, [_LINK, "CALL PGM"])
    assert e["targets"] == ["ALPHA"]


@pytest.mark.parametrize(
    "corpus, source, copies, item, names",
    [
        ("cics-banking-sample-application-cbsa", "src/base/cobol_src/INQCUST.cbl", "src/base/cobol_copy",
         "WS-ABEND-PGM", ("ABNDPROC",)),  # fmt: skip
        ("cics-genapp", "base/src/lgupdb01.cbl", "base/src", "LGUPVS01", ("LGUPVS01",)),
    ],
    ids=["cbsa", "genapp"],
)  # fmt: skip
def test_the_links_of_the_burned_estates_name_their_programs(
    tmp_path: Path, corpus: str, source: str, copies: str, item: str, names: tuple
) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    root = _corpus(corpus)
    stub = "public class DemoService {\n}\n"
    res = P.translate(root / source, [root / copies], stub, "demo", None, tmp_path / "project")
    got = {(name, n) for _, name, n in res.dynamic_calls}
    assert (item, names) in got


@pytest.mark.parametrize(
    "repository, clocks",
    [
        ("FUNCTION ALL INTRINSIC.", 2),
        ("FUNCTION UPPER-CASE CURRENT-DATE INTRINSIC.", 2),
        ("FUNCTION UPPER-CASE INTRINSIC.", 1),
        ("CLASS C AS 'x'.", 1),
    ],
)
def test_current_date_without_function_needs_the_repository(repository: str, clocks: int) -> None:
    src = "".join(
        f"       {line}\n"
        for line in (
            "ENVIRONMENT DIVISION.",
            "CONFIGURATION SECTION.",
            "REPOSITORY.",
            f"    {repository}",
            "PROCEDURE DIVISION.",
            "    MOVE CURRENT-DATE TO WS-A.",
            "    MOVE FUNCTION CURRENT-DATE TO WS-B.",
        )
    )
    assert len([e for e in K.source_effects(src) if e["kind"] == "clock"]) == clocks


# ---- several programs in one source: one contract each --------------------------------------------------------------

PKG = "com.example.sib"


def _program(name: str, body: list[str], data: list[str] = [], inner: list[str] = []) -> list[str]:  # noqa: B006
    """One program in area A / B columns; `inner` are whole programs nested in it."""
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}."]
    if data:
        lines += ["DATA DIVISION.", "WORKING-STORAGE SECTION.", *data]
    return [*lines, "PROCEDURE DIVISION.", *(f"    {s}" for s in body), *inner, f"END PROGRAM {name}."]


def _contracts(tmp_path: Path, lines: list[str], members: dict[str, list[str]] = {}):  # noqa: B006
    """(translation Result, {PROGRAM-ID: contract}) of a source translated as the forge does, written as det_port does."""
    pytest.importorskip("tree_sitter_language_pack")
    import det_port

    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "MAINP.cbl"
    for path, text in ((src, lines), *((tmp_path / n, t) for n, t in members.items())):
        path.write_text("".join(f"{'':7}{ln}\n" for ln in text), encoding="utf-8")
    project = tmp_path / "project"
    (project / "src/main/java" / PKG.replace(".", "/") / "service").mkdir(parents=True)
    r = P.translate(src, [tmp_path], "public class MainpService {\n}\n", PKG, None, project, typed=True)
    out = {}
    for x in (r, *r.extra):
        if not x.stats.get("companion"):
            det_port.write_contract(tmp_path / "port", x, src, "c", "MAINP.cbl", project, [tmp_path])
            out[x.program_id] = json.loads((tmp_path / f"port/contract/{x.service}.json").read_text(encoding="utf-8"))
    return r, out


def _said(contract: dict) -> list[tuple]:
    return [(e["kind"], e.get("values") or e.get("program") or e.get("identifier")) for e in contract["effects"]
            if e["kind"] in ("sysout", "call")]  # fmt: skip


def _texts(contract: dict) -> str:
    return json.dumps(contract["effects"])


def test_a_called_sibling_and_its_caller_each_keep_their_own_effects(tmp_path: Path) -> None:
    main = _program("MAINP", ["DISPLAY 'FROM-MAIN'.", "MOVE 'SUBONE' TO WS-T.", "CALL WS-T.",
                              "CALL 'SUBTWO'.", "STOP RUN."], ["01 WS-T PIC X(8) VALUE 'SUBTWO'."])  # fmt: skip
    one = _program("SUBONE", ["DISPLAY 'FROM-ONE'.", "GOBACK."])
    two = _program("SUBTWO", ["DISPLAY 'FROM-TWO'.", "CALL 'SUBONE'.", "GOBACK."])  # a sibling CALLs a sibling
    r, got = _contracts(tmp_path, [*main, *one, *two])
    assert set(got) == {"MAINP", "SUBONE", "SUBTWO"} and r.program_id == "MAINP"
    for name, own in (("MAINP", "FROM-MAIN"), ("SUBONE", "FROM-ONE"), ("SUBTWO", "FROM-TWO")):
        said = {t for t in ("FROM-MAIN", "FROM-ONE", "FROM-TWO") if t in _texts(got[name])}
        assert said == {own}, (name, _said(got[name]))
        assert got[name]["program"] == name
        assert f"program `{name}`" in K.render_markdown(got[name])
    calls = {name: [e for e in c["effects"] if e["kind"] == "call"] for name, c in got.items()}
    assert [len(calls[n]) for n in ("MAINP", "SUBONE", "SUBTWO")] == [2, 0, 1]
    assert any(e.get("targets") == ["SUBONE"] for e in calls["MAINP"]) and not any(
        "targets" in e for e in calls["SUBTWO"]
    )
    written = sorted(p.name for p in (tmp_path / "port/contract").iterdir())
    assert len(written) == 6  # one .json and one .md per program, none for a companion file


def test_a_nested_program_and_a_copied_statement_stay_with_their_program(tmp_path: Path) -> None:
    inner = _program("INNERP", ["COPY SAYIT.", "GOBACK."])
    outer = _program("MAINP", ["DISPLAY 'FROM-MAIN'.", "CALL 'INNERP'.", "STOP RUN."], inner=inner)
    _r, got = _contracts(tmp_path, outer, {"SAYIT.cpy": ["    DISPLAY 'FROM-COPY'."]})
    assert "FROM-COPY" not in _texts(got["MAINP"]) and "FROM-MAIN" not in _texts(got["INNERP"])
    copied = [e for e in got["INNERP"]["effects"] if e.get("copybook")]
    assert [(e["kind"], e["copybook"]) for e in copied] == [("sysout", "SAYIT.cpy")]


def test_a_quirk_goes_only_to_the_program_that_holds_its_line() -> None:
    found = [{"id": "q", "title": "t", "keep": "k", "rulings": [], "line": 3, "text": "x", "case": "c", "witness": "w"}]
    assert K.build_contract("A", JAVA, "", "a.cbl", quirks=found, outside=frozenset({3}))["quirks"] == []
    assert K.build_contract("A", JAVA, "", "a.cbl", quirks=found, outside=frozenset({4}))["quirks"] == found


def test_a_one_program_source_has_no_outside_lines(tmp_path: Path) -> None:
    r, got = _contracts(tmp_path, _program("MAINP", ["DISPLAY 'FROM-MAIN'.", "STOP RUN."]))
    assert r.outside_lines == frozenset() and set(got) == {"MAINP"} and "FROM-MAIN" in _texts(got["MAINP"])


# a menu: three slots, two of them named by the VALUE data, the third spare
_MENU = [
    "01 MENU-DATA.",
    "   05 FILLER PIC X(10) VALUE 'A'.",
    "   05 FILLER PIC X(8) VALUE 'ALPHA'.",
    "   05 FILLER PIC X(10) VALUE 'B'.",
    "   05 FILLER PIC X(8) VALUE 'BETA'.",
    "01 MENU-R REDEFINES MENU-DATA.",
    "   05 OPT OCCURS 3 TIMES.",
    "      10 OPT-NAME PIC X(10).",
    "      10 OPT-PGM  PIC X(8).",
    "01 I PIC 9.",
    "01 LINE-OUT PIC X(40).",
]
_XCTL = "EXEC CICS XCTL PROGRAM(OPT-PGM(I)) END-EXEC"


@pytest.mark.parametrize(
    "proc, names",
    [
        ([_XCTL], ["ALPHA", "BETA"]),
        (["EXEC CICS LINK PROGRAM(OPT-PGM OF OPT (I)) END-EXEC"], ["ALPHA", "BETA"]),
        (["EXEC CICS XCTL PROGRAM(OPT-PGM(2)) END-EXEC"], ["BETA"]),
        (["STRING OPT-NAME(I) OPT-PGM(I) DELIMITED BY SIZE INTO LINE-OUT", _XCTL], ["ALPHA", "BETA"]),
        (["EXEC CICS INQUIRE PROGRAM(OPT-PGM(I)) NOHANDLE END-EXEC", _XCTL], ["ALPHA", "BETA"]),
    ],
    ids=["computed", "qualified", "literal", "string-source", "inquire-by-name"],
)
def test_a_table_element_program_lists_every_name_of_the_table(
    tmp_path: Path, proc: list[str], names: list[str]
) -> None:
    (e,) = _linked(tmp_path, _MENU, proc)
    assert e["targets"] == names and "candidates" not in e


@pytest.mark.parametrize(
    "proc",
    [
        ["MOVE 'GAMMA' TO OPT-PGM(3)", _XCTL],
        ["MOVE LINE-OUT TO MENU-DATA", _XCTL],
        ["STRING LINE-OUT DELIMITED BY SIZE INTO OPT-PGM(I)", _XCTL],
        ["STRING LINE-OUT DELIMITED BY SIZE INTO LINE-OUT WITH POINTER I", "ACCEPT OPT-NAME(I)", _XCTL],
        ["EXEC CICS INQUIRE PROGRAM(OPT-PGM(I)) NEXT END-EXEC", _XCTL],
        ["EXEC CICS INQUIRE TRANSACTION(LINE-OUT) PROGRAM(OPT-PGM(I)) END-EXEC", _XCTL],
        ["EXEC CICS XCTL PROGRAM(OPT-PGM(3)) END-EXEC"],
        ["EXEC CICS XCTL PROGRAM(OPT-PGM(4)) END-EXEC"],
        ["EXEC CICS XCTL PROGRAM(OPT-PGM(I)(1:4)) END-EXEC"],
    ],
    ids=[
        "move-element",
        "group-move",
        "string-into",
        "accept-sibling-column",
        "inquire-next",
        "inquire-transaction",
        "literal-spare-slot",
        "outside",
        "refmod",
    ],
)
def test_a_table_element_program_claims_no_targets_when_unknown(tmp_path: Path, proc: list[str]) -> None:
    got = _linked(tmp_path, _MENU, proc)
    assert got and all("targets" not in e for e in got)


@pytest.mark.parametrize(
    "data, names",
    [
        (["01 T.", "   05 E PIC X(8) OCCURS 2 TIMES VALUE 'ALPHA'.", "01 I PIC 9."], ["ALPHA"]),
        (
            ["01 T.", "   05 FILLER PIC X(16) VALUE 'AAAAAAAABBBBBBBB'.", "01 R REDEFINES T.",
             "   05 G OCCURS 2 TIMES.", "      10 E PIC X(4) OCCURS 2 TIMES.", "01 I PIC 9."],
            ["AAAA", "BBBB"],
        ),
        (["01 T.", "   05 E PIC X(8) OCCURS 2 TIMES.", "01 I PIC 9."], None),
        (["01 T.", "   05 FILLER PIC X(12) VALUE 'ALPHA'.", "01 R REDEFINES T.", "   05 E PIC X(8) OCCURS 2 TIMES.",
          "01 I PIC 9."], None),  # fmt: skip
        (["01 I PIC 9.", "01 T.", "   05 E PIC X(8) OCCURS 1 TO 2 TIMES", "      DEPENDING ON I VALUE 'ALPHA'."], None),
    ],
    ids=["occurs-value", "two-levels", "no-value", "partly-fixed-element", "depending-on"],
)  # fmt: skip
def test_a_table_is_read_only_where_its_values_fix_every_name(
    tmp_path: Path, data: list[str], names: list[str] | None
) -> None:
    subs = "I, I" if any("10 E" in d for d in data) else "I"
    (e,) = _linked(tmp_path, data, [f"EXEC CICS XCTL PROGRAM(E({subs})) END-EXEC"])
    assert e.get("targets") == names


def test_a_dynamic_call_of_a_table_element_lists_the_table(tmp_path: Path) -> None:
    (e,) = _translated(tmp_path, _MENU, ["CALL OPT-PGM(I)"])
    assert e["targets"] == ["ALPHA", "BETA"]


def _transids(tmp: Path, data: list[str], proc: list[str]) -> list[dict]:
    effects = _translated(tmp, data, proc, kind="cics")
    return [e for e in effects if e["verb"].split()[0] in ("RETURN", "START", "RUN")]


_TRAN = ["01 TRN PIC X(4) VALUE 'CM00'.", "01 H PIC X(4).", "01 CHILD PIC X(16)."]


@pytest.mark.parametrize(
    "proc, targets",
    [
        (["EXEC CICS RETURN TRANSID(TRN) END-EXEC"], [["CM00"]]),
        (["MOVE 'CA00' TO TRN", "EXEC CICS START TRANSID(TRN) END-EXEC"], [["CA00"]]),
        (["EXEC CICS RUN TRANSID(TRN) CHILD(CHILD) END-EXEC"], [["CM00"]]),
        (["EXEC CICS START TRANSID(TRN) END-EXEC", "EXEC CICS RETURN TRANSID(TRN) END-EXEC"], [["CM00"]] * 2),
        (["MOVE H TO TRN", "EXEC CICS RETURN TRANSID(TRN) END-EXEC"], [None]),
        (["EXEC CICS RETURN TRANSID('CM00') END-EXEC"], [None]),
    ],
    ids=["return", "start-move", "run", "repeated", "unknown", "literal"],
)
def test_a_cics_transid_data_name_lists_every_name(tmp_path: Path, proc: list[str], targets: list) -> None:
    assert [e.get("targets") for e in _transids(tmp_path, _TRAN, proc)] == targets


@pytest.mark.parametrize("program_name, count", [("COMEN01C", 11), ("COADM01C", 6)])
def test_the_carddemo_menus_name_every_program_of_their_table(tmp_path: Path, program_name: str, count: int) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    app = _corpus("aws-mainframe-modernization-carddemo") / "app"
    src = app / f"cbl/{program_name}.cbl"
    stub = f"public class {program_name.title()}Service {{\n}}\n"
    res = P.translate(src, [app / "cpy", app / "cpy-bms", app / "cbl"], stub, "demo", None, tmp_path / "project")
    menus = [names for _, name, names in res.dynamic_calls if name.endswith("-OPT-PGMNAME")]
    assert menus and all(len(names) == count for names in menus)


def test_the_translator_s_dispatch_still_refuses_a_table_element() -> None:
    from types import SimpleNamespace as NS

    from gitgalaxy.tools.cobol_to_java.det import dyncall as DYN

    pytest.importorskip("tree_sitter_language_pack")
    ref = DYN.E.Ref("E", subscripts=[DYN.E.Ref("I")])
    item = NS(category="ALPHANUMERIC", usage="DISPLAY", children=[], justified=False, occurs=3, parent=None)
    stmt = DYN.S.Stmt("CALL", 1, "CALL E(I)", data={"dynamic": ref})
    with pytest.raises(DYN.Unknown, match="a table element"):
        DYN.values(NS(resolve=lambda _: item), stmt)
