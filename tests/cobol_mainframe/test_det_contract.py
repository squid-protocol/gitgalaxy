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
    res = SimpleNamespace(service="Demo", java=JAVA, record_layouts=())
    det_port.write_contract(tmp_path / "port", res, src, "no-such-corpus", "DEMO.cbl")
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
        ("sqlrc-overwrites-message", r"MOVE\s+SQLCODE\s+TO\s+EM-SQLRC"),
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
