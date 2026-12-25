"""#11988: standing tests through `gitgalaxy assess` for copybook plumbing parity with the engine,
tree-sitter-language-pack version bounds, duplicate handling (byte-identical vs differing),
Panvalet/Librarian includes, EBCDIC --source-encoding & UndeclaredEbcdicRefused, PDS filenames,
body-judged extension fallback, and IEBUPDTE `./ ADD NAME=` unload files.

Authored fixtures only.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import source as SRC
from gitgalaxy.tools.readiness import inventory as INV
from gitgalaxy.tools.readiness import schema as SC

REPO = Path(__file__).resolve().parents[2]


def _run_assess(estate: Path, out_json: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PYTHONPATH=str(REPO), GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER")
    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys; from gitgalaxy.tools.readiness.assess import main; raise SystemExit(main(sys.argv[1:]))",
            str(estate),
            "--out",
            str(out_json),
            *extra,
        ],
        capture_output=True,
        text=True,
        env=env,
    )


def _write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _cobol_copy(prog_id: str, copy_stmt: str, field_name: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        f"       PROGRAM-ID. {prog_id}.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"{copy_stmt}\n"
        "       PROCEDURE DIVISION.\n"
        f"           MOVE 'OK' TO {field_name}.\n"
        "           GOBACK.\n"
    )


def _copybook(rec: str, field: str, size: int = 8) -> str:
    return f"       01  {rec}.\n           05  {field} PIC X({size}).\n"


# ---------------------------------------------------------------------------
# 1. Packaging bounds & shared extension list
# ---------------------------------------------------------------------------


def test_pyproject_bounds_tree_sitter_language_pack_below_v2_in_all_extras() -> None:
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    for extra in ("translator", "solver", "tri-comparison"):
        reqs = extras[extra]
        ts = [r for r in reqs if r.startswith("tree-sitter-language-pack")]
        assert len(ts) == 1, f"{extra} missing tree-sitter-language-pack"
        assert "<2" in ts[0], f"{extra} requirement {ts[0]!r} must bound below 2.x"


def test_check_assess_install_asserts_whole_translation_when_translator_installed() -> None:
    text = (REPO / "scripts" / "check_assess_install.py").read_text(encoding="utf-8")
    assert 'tr.get("whole"' in text and 'tr.get("refused"' in text


def test_inventory_shares_copy_extensions_with_det_source() -> None:
    assert INV.COPY_EXTS == frozenset(e.lower() for e in SRC.COPY_EXTS)
    for ext in (".dcl", ".lib", ".cobcpy", ".cobcopy", ".cpb"):
        assert ext in INV.COPY_EXTS


# ---------------------------------------------------------------------------
# 2. Dry run receives engine COPY resolution (.dcl-only, .inc, JCL SYSLIB)
# ---------------------------------------------------------------------------


@pytest.mark.slow(reason="#11988: runs gitgalaxy assess end-to-end on authored copybook estates")
def test_assess_engine_copies_dcl_inc_and_jcl_syslib_translate_whole(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    estate = tmp_path / "estate_engine"
    # 1. Folder holding ONLY a .dcl file
    _write(estate, "dclonly/DCLREC.dcl", _copybook("DCL-REC", "DCL-ID"))
    _write(estate, "cbl/PGMDCL.cbl", _cobol_copy("PGMDCL", "       COPY DCLREC.", "DCL-ID"))

    # 2. .inc copybook
    _write(estate, "incdir/INCREC.inc", _copybook("INC-REC", "INC-ID"))
    _write(estate, "cbl/PGMINC.cbl", _cobol_copy("PGMINC", "       COPY INCREC.", "INC-ID"))

    # 3. Same member in two libraries, order given by compile JCL SYSLIB (LIB1 before LIB2)
    _write(estate, "LIB1/SYSREC.cpy", _copybook("SYS-REC", "SYS-FIRST", 8))
    _write(estate, "LIB2/SYSREC.cpy", _copybook("SYS-REC", "SYS-SECOND", 12))
    _write(estate, "cbl/PGMSYS.cbl", _cobol_copy("PGMSYS", "       COPY SYSREC.", "SYS-FIRST"))
    _write(
        estate,
        "jcl/COMP.jcl",
        "//COMPJOB  JOB (1),'BUILD'\n"
        "//COB      EXEC PGM=IGYCRCTL\n"
        "//SYSLIB   DD DSN=APP.LIB1,DISP=SHR\n"
        "//         DD DSN=APP.LIB2,DISP=SHR\n"
        "//SYSIN    DD DSN=APP.CBL(PGMSYS),DISP=SHR\n",
    )

    out = tmp_path / "report.json"
    res = _run_assess(estate, out)
    assert res.returncode == 0, res.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert SC.validate(report) == []
    assert report["copybook_gaps"] == []
    assert "copybook_ambiguities" not in report
    rows = {r["name"]: r for r in report["programs"]}
    for name in ("cbl/PGMDCL.cbl", "cbl/PGMINC.cbl", "cbl/PGMSYS.cbl"):
        assert rows[name]["status"] == "parsed"
        assert rows[name]["translation"] == "whole", rows[name]


# ---------------------------------------------------------------------------
# 3. Duplicate copybooks: byte-identical resolve; differing are ambiguous
# ---------------------------------------------------------------------------


@pytest.mark.slow(reason="#11988: runs gitgalaxy assess end-to-end on duplicate copybook estates")
def test_assess_byte_identical_copies_resolve_and_differing_are_ambiguous_not_missing(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    estate = tmp_path / "estate_dups"
    # Byte-identical copies in two sibling folders with no SYSLIB declaration
    same_body = _copybook("SAME-REC", "SAME-FLD", 8)
    _write(estate, "dira/SAMECPY.cpy", same_body)
    _write(estate, "dirb/SAMECPY.cpy", same_body)
    _write(estate, "cbl/PGMSAME.cbl", _cobol_copy("PGMSAME", "       COPY SAMECPY.", "SAME-FLD"))

    # Differing copies in two sibling folders with no SYSLIB declaration
    _write(estate, "dira/DIFFCPY.cpy", _copybook("DIFF-REC", "DIFF-A", 8))
    _write(estate, "dirb/DIFFCPY.cpy", _copybook("DIFF-REC", "DIFF-B", 16))
    _write(estate, "cbl/PGMDIFF.cbl", _cobol_copy("PGMDIFF", "       COPY DIFFCPY.", "DIFF-A"))

    # Plain report
    out_plain = tmp_path / "plain.json"
    res = _run_assess(estate, out_plain)
    assert res.returncode == 0, res.stderr
    plain = json.loads(out_plain.read_text(encoding="utf-8"))
    assert SC.validate(plain) == []
    assert plain["copybook_gaps"] == []  # DIFFCPY must NOT be reported as missing!

    rows = {r["name"]: r for r in plain["programs"]}
    assert rows["cbl/PGMSAME.cbl"]["status"] == "parsed"
    assert rows["cbl/PGMSAME.cbl"]["translation"] == "whole"
    assert rows["cbl/PGMDIFF.cbl"]["status"] == "unparsed"
    assert rows["cbl/PGMDIFF.cbl"]["reason"] == "ambiguous copybook"
    assert rows["cbl/PGMDIFF.cbl"]["copybook"] == "DIFFCPY"

    amb = plain["copybook_ambiguities"]
    assert len(amb) == 1
    assert amb[0]["name"] == "DIFFCPY"
    assert amb[0]["programs"] == ["cbl/PGMDIFF.cbl"]
    assert amb[0]["candidates"] == ["dira/DIFFCPY.cpy", "dirb/DIFFCPY.cpy"]

    # Redacted report: candidate paths and names must become C- labels with zero leakage
    out_red = tmp_path / "redacted.json"
    res_r = _run_assess(estate, out_red, "--redact")
    assert res_r.returncode == 0, res_r.stderr
    red_text = out_red.read_text(encoding="utf-8")
    red = json.loads(red_text)
    assert SC.validate(red) == []
    assert len(red["copybook_ambiguities"]) == 1
    assert re.match(r"^C-[0-9a-f]{12}$", red["copybook_ambiguities"][0]["name"])
    assert len(red["copybook_ambiguities"][0]["candidates"]) == 2
    assert all(re.match(r"^C-[0-9a-f]{12}$", c) for c in red["copybook_ambiguities"][0]["candidates"])
    for secret in ("PGMSAME", "PGMDIFF", "SAMECPY", "DIFFCPY", "dira", "dirb"):
        assert secret not in red_text


# ---------------------------------------------------------------------------
# 4a. Panvalet (++INCLUDE), Librarian (-INC), PDS filenames, extensions, IEBUPDTE
# ---------------------------------------------------------------------------


@pytest.mark.slow(reason="#11988: runs gitgalaxy assess end-to-end on all new copybook shapes")
def test_assess_panvalet_librarian_pds_extensions_and_iebupdte_translate_whole(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    estate = tmp_path / "estate_shapes"

    # Panvalet ++INCLUDE (col 1) and Librarian -INC (col 1 & col 8)
    _write(estate, "cpy/PANREC.cpy", _copybook("PAN-REC", "PAN-FLD"))
    _write(estate, "cpy/LIBREC.cpy", _copybook("LIB-REC", "LIB-FLD"))
    _write(estate, "cbl/PGMPAN.cbl", _cobol_copy("PGMPAN", "++INCLUDE PANREC", "PAN-FLD"))
    _write(estate, "cbl/PGMLIB.cbl", _cobol_copy("PGMLIB", "-INC LIBREC", "LIB-FLD"))

    # PDS filenames: PAYR.COPYLIB(PDSPAR) and PAYR.COPYLIB.PDSDOT
    _write(estate, "pds/PAYR.COPYLIB(PDSPAR)", _copybook("PDSPAR-REC", "PDSPAR-FLD"))
    _write(estate, "pds/PAYR.COPYLIB.PDSDOT", _copybook("PDSDOT-REC", "PDSDOT-FLD"))
    _write(estate, "cbl/PGMPDS1.cbl", _cobol_copy("PGMPDS1", "       COPY PDSPAR.", "PDSPAR-FLD"))
    _write(estate, "cbl/PGMPDS2.cbl", _cobol_copy("PGMPDS2", "       COPY PDSDOT.", "PDSDOT-FLD"))

    # Non-standard extensions via body-judged fallback (.txt, .cbk, .cpybk, .copybook, .mbr)
    ext_cases = [
        ("EXTTXT", ".txt"),
        ("EXTCBK", ".cbk"),
        ("EXTCPB", ".cpybk"),
        ("EXTCPK", ".copybook"),
        ("EXTMBR", ".mbr"),
    ]
    for member, ext in ext_cases:
        _write(estate, f"misc/{member}{ext}", _copybook(f"{member}-REC", f"{member}-FLD"))
        _write(estate, f"cbl/P{member}.cbl", _cobol_copy(f"P{member}", f"       COPY {member}.", f"{member}-FLD"))

    # Plain English prose .txt MUST NOT be accepted as a COBOL copybook
    _write(estate, "misc/PROSECPY.txt", "This is a plain README note describing payroll runs.\nNothing COBOL here.\n")
    _write(estate, "cbl/PGMPROSE.cbl", _cobol_copy("PGMPROSE", "       COPY PROSECPY.", "WS-X"))

    # IEBUPDTE `./ ADD NAME=` unload file holding two members
    _write(
        estate,
        "unload/ALLMEMS.pds",
        "./ ADD NAME=UNLMEM1,LIST=ALL\n"
        + _copybook("UNL1-REC", "UNL1-FLD")
        + "./ ADD NAME=UNLMEM2\n"
        + _copybook("UNL2-REC", "UNL2-FLD")
        + "./ ENDUP\n",
    )
    _write(
        estate,
        "cbl/PGMUNL.cbl",
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. PGMUNL.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       COPY UNLMEM1.\n"
        "       COPY UNLMEM2.\n"
        "       PROCEDURE DIVISION.\n"
        "           MOVE 'A' TO UNL1-FLD.\n"
        "           MOVE 'B' TO UNL2-FLD.\n"
        "           GOBACK.\n",
    )

    out = tmp_path / "shapes.json"
    out_md = tmp_path / "shapes.md"
    res = _run_assess(estate, out, "--summary-md", str(out_md))
    assert res.returncode == 0, res.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert SC.validate(report) == []

    rows = {r["name"]: r for r in report["programs"]}
    expected_whole = [
        "cbl/PGMPAN.cbl",
        "cbl/PGMLIB.cbl",
        "cbl/PGMPDS1.cbl",
        "cbl/PGMPDS2.cbl",
        "cbl/PGMUNL.cbl",
        *(f"cbl/P{m}.cbl" for m, _ in ext_cases),
    ]
    for name in expected_whole:
        assert rows[name]["status"] == "parsed", (name, rows[name])
        assert rows[name]["translation"] == "whole", (name, rows[name])

    # Prose .txt was rejected by body check -> stays missing copybook
    assert rows["cbl/PGMPROSE.cbl"]["status"] == "unparsed"
    assert rows["cbl/PGMPROSE.cbl"]["reason"] == "missing copybook"
    assert [g["name"] for g in report["copybook_gaps"]] == ["PROSECPY"]

    # Guesses reported for all 5 extension fallbacks and both IEBUPDTE unload members
    guesses = {(g["name"], g["kind"], g.get("extension")) for g in report["copybook_guesses"]}
    for member, ext in ext_cases:
        assert (member, "extension", ext) in guesses
    assert ("UNLMEM1", "iebupdte", None) in guesses
    assert ("UNLMEM2", "iebupdte", None) in guesses
    assert "Guessed copybooks" in out_md.read_text(encoding="utf-8")

    # Verify --redact passes schema.validate and leaks nothing
    out_red = tmp_path / "shapes_red.json"
    res_r = _run_assess(estate, out_red, "--redact")
    assert res_r.returncode == 0, res_r.stderr
    red_text = out_red.read_text(encoding="utf-8")
    assert SC.validate(json.loads(red_text)) == []
    for secret in ("PGMPAN", "PGMLIB", "EXTTXT", "UNLMEM1", "PROSECPY"):
        assert secret not in red_text


# ---------------------------------------------------------------------------
# 4b. EBCDIC members: refused by name without --source-encoding, whole with it
# ---------------------------------------------------------------------------


@pytest.mark.slow(reason="#11988: runs gitgalaxy assess on EBCDIC estate with and without --source-encoding")
def test_assess_ebcdic_refused_by_name_without_flag_and_whole_with_source_encoding(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    estate = tmp_path / "estate_ebcdic"
    (estate / "cbl").mkdir(parents=True)
    (estate / "cpy").mkdir(parents=True)

    cpy_text = _copybook("EBCDIC-REC", "EBCDIC-FLD", 8)
    prog_text = _cobol_copy("PGMEBC", "       COPY EBCMEM.", "EBCDIC-FLD")
    # Encode as EBCDIC cp037 with z/OS NEL (0x15) line endings
    (estate / "cpy" / "EBCMEM.cpy").write_bytes(cpy_text.replace("\n", "\x85").encode("cp037"))
    (estate / "cbl" / "PGMEBC.cbl").write_bytes(prog_text.replace("\n", "\x85").encode("cp037"))

    # Without --source-encoding: refused by name (UndeclaredEbcdicRefused), NOT LayoutError or missing copybook
    out_no_flag = tmp_path / "ebcdic_no_flag.json"
    md_no_flag = tmp_path / "ebcdic_no_flag.md"
    res1 = _run_assess(estate, out_no_flag, "--summary-md", str(md_no_flag))
    assert res1.returncode == 0, res1.stderr
    r1 = json.loads(out_no_flag.read_text(encoding="utf-8"))
    assert SC.validate(r1) == []
    assert r1["programs"][0]["status"] == "unparsed"
    assert r1["programs"][0]["reason"] == "UndeclaredEbcdicRefused"
    assert "--source-encoding" in md_no_flag.read_text(encoding="utf-8")

    # With --source-encoding cp037: translates whole!
    out_with_flag = tmp_path / "ebcdic_cp037.json"
    res2 = _run_assess(estate, out_with_flag, "--source-encoding", "cp037")
    assert res2.returncode == 0, res2.stderr
    r2 = json.loads(out_with_flag.read_text(encoding="utf-8"))
    assert SC.validate(r2) == []
    assert r2["programs"][0]["status"] == "parsed"
    assert r2["programs"][0]["translation"] == "whole"

    # Invalid --source-encoding exits 2
    bad_res = _run_assess(estate, tmp_path / "bad.json", "--source-encoding", "no-such-codec-999")
    assert bad_res.returncode == 2
