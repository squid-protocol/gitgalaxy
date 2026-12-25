"""#11992: declarative mainframe vendor catalog, completeness_report vendor breakdown,
gitgalaxy assess product reporting / generated-code flags / redaction, estate-first rule,
agreement with existing system name lists, and mainframe ingestion checklist coverage.

Authored fixtures only.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core import job_flow
from gitgalaxy.standards import vendor_catalog as VC
from gitgalaxy.tools.cobol_to_cobol import completeness_report as CR
from gitgalaxy.tools.cobol_to_cobol import galaxy_ir as GIR
from gitgalaxy.tools.readiness import assess as AS
from gitgalaxy.tools.readiness import schema as SC

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO / "tests" / "tools"))
import gap_prevalence as GP  # noqa: E402
from scan_server import scan_to_db  # noqa: E402


def _cobol_calling(prog_id: str, target: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        f"       PROGRAM-ID. {prog_id}.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-ARG               PIC X(8) VALUE SPACES.\n"
        "       PROCEDURE DIVISION.\n"
        f"           CALL '{target}' USING WS-ARG.\n"
        "           GOBACK.\n"
    )


def _cobol_leaf(prog_id: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        f"       PROGRAM-ID. {prog_id}.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-OK                PIC X(2) VALUE 'OK'.\n"
        "       PROCEDURE DIVISION.\n"
        "           GOBACK.\n"
    )


RUNALL_JCL = """\
//RUNALL   JOB (1),'VENDOR'
//S1       EXEC PGM=DMBATCH
//S2       EXEC PGM=DGADBATC
//S3       EXEC PGM=FILEAID
//S4       EXEC PGM=EZTPA00
//S5       EXEC PGM=PGMADA
"""


# ---------------------------------------------------------------------------
# 1. Catalog invariants and agreement with existing name lists
# ---------------------------------------------------------------------------


def test_every_catalog_entry_has_a_verified_source_and_valid_schema() -> None:
    assert VC.VENDOR_ENTRIES and VC.SYSTEM_ENTRIES
    for entry in VC.ALL_ENTRIES:
        assert entry.pattern and entry.pattern == entry.pattern.upper()
        assert entry.match in ("exact", "prefix")
        assert entry.applies_to and set(entry.applies_to) <= set(VC.APPLIES_TO)
        assert entry.product and entry.purpose
        assert entry.sources, f"{entry.pattern} ({entry.product}) is missing a source URL"
        for url in entry.sources:
            assert url.startswith("https://"), f"invalid source URL {url!r} on {entry.pattern}"
        if entry.tier == "vendor":
            assert entry.action in VC.ACTIONS, f"unexpected vendor action {entry.action!r}"
        else:
            assert entry.action == VC.SYSTEM_ACTION
        if entry.generated_code:
            assert entry.model_note, f"generated_code entry {entry.pattern} must carry a model_note"


def test_vendor_lookup_respects_context_and_prefix_rules() -> None:
    assert VC.lookup_vendor("ADABAS", "CALL") is not None
    assert VC.lookup_vendor("ADABAS", "EXEC PGM=") is None
    assert VC.lookup_vendor("DBNTRY", "CALL") is not None
    assert VC.lookup_vendor("TIRDATE", "CALL") is not None
    assert VC.lookup_vendor("TIRDATE", "CALL").product == "CA Gen"  # type: ignore[union-attr]
    assert VC.lookup_vendor("TIR", "CALL") is None  # prefix requires trailing characters
    assert VC.lookup_vendor("DMBATCH", "EXEC PGM=") is not None
    assert VC.lookup_vendor("DMBATCH", "CALL") is None
    assert VC.lookup_vendor("DGADBATC", "EXEC PGM=") is not None
    assert VC.lookup_vendor("EZTPA00", "EXEC PGM=") is not None
    assert VC.lookup_vendor("FILEAID", "EXEC PGM=") is not None
    assert VC.lookup_vendor("TAXCALC", "CALL") is None
    assert VC.lookup_vendor("CEELOCT", "CALL") is None  # IBM LE system runtime, not a third-party vendor


def test_existing_name_lists_agree_with_catalog() -> None:
    assert GIR._SYSTEM_PROGRAM.pattern == VC.system_program_regex().pattern
    assert GIR._SYSTEM_COPYBOOK.pattern == VC.system_copybook_regex().pattern
    assert job_flow._UTILITIES == VC.JCL_UTILITIES
    assert GP._COPYBOOK_FAMILIES == VC.COPYBOOK_FAMILIES
    # No third-party vendor clue collides with IBM system program names.
    for entry in VC.VENDOR_ENTRIES:
        sample = entry.pattern + "X" if entry.match == "prefix" else entry.pattern
        assert not GIR._SYSTEM_PROGRAM.match(sample), f"vendor entry {sample} shadowed by _SYSTEM_PROGRAM"
    # Spot-check canonical members of each existing list.
    for sys_prog in ("CEELOCT", "IEFBR14", "IDCAMS", "SORT", "SYNCSORT", "DFHCSDUP", "CBLTDLI"):
        assert GIR._SYSTEM_PROGRAM.match(sys_prog)
    for sys_cpy in ("DFHAID", "SQLCA", "CMQV", "CEEIGZCT"):
        assert GIR._SYSTEM_COPYBOOK.match(sys_cpy)
    for util in ("SORT", "ICETOOL", "IEFBR14", "ADRDSSU", "DSNUTILB", "SDSF"):
        assert util in job_flow._UTILITIES
    assert GP.copybook_family("missing copybook HWTJCONS") == "missing copybook: z/OS client web toolkit product"


# ---------------------------------------------------------------------------
# 2. Authored five-program + one-job estate (issue #11992's exact scenario)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def vendor_estate(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, GIR.GalaxyIR]:
    base = tmp_path_factory.mktemp("vendor_estate_11992")
    repo = base / "estate"
    files = {
        "cbl/PGMADA.cbl": _cobol_calling("PGMADA", "ADABAS"),
        "cbl/PGMDBN.cbl": _cobol_calling("PGMDBN", "DBNTRY"),
        "cbl/PGMGEN.cbl": _cobol_calling("PGMGEN", "TIRDATE"),
        "cbl/PGMTAX.cbl": _cobol_calling("PGMTAX", "TAXCALC"),
        "cbl/PGMLEE.cbl": _cobol_calling("PGMLEE", "CEELOCT"),
        "jcl/RUNALL.jcl": RUNALL_JCL,
    }
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    ir = GIR.load_galaxy_ir(scan_to_db(repo, base / "scan"))
    return repo, ir


def test_completeness_separates_vendor_products_from_missing_programs(
    vendor_estate: tuple[Path, GIR.GalaxyIR],
) -> None:
    _, ir = vendor_estate
    report = ir.completeness()
    calls = report["channels"]["program calls"]
    # PGMADA resolves (1); CEELOCT is IBM LE system (1); 7 calls/steps are vendor products; only TAXCALC is missing (1).
    assert calls["resolved"] == 1
    assert calls["system"] == 1
    assert calls["vendor"] == 7
    assert calls["gaps"]["missing program"] == 1
    assert calls["total"] == 2
    assert calls["ratio"] == 0.5

    by_product = {vp["product"]: vp for vp in report["vendor_products"]}
    assert set(by_product) == {"Adabas", "Datacom/DB", "CA Gen", "Connect:Direct", "Easytrieve", "File-AID"}
    assert by_product["Connect:Direct"]["count"] == 2
    assert {s["target"] for s in by_product["Connect:Direct"]["call_sites"]} == {"DMBATCH", "DGADBATC"}
    assert by_product["Adabas"]["call_sites"][0]["file"] == "cbl/PGMADA.cbl"
    assert by_product["Datacom/DB"]["call_sites"][0]["file"] == "cbl/PGMDBN.cbl"
    assert by_product["CA Gen"]["generated_code"] is True
    assert "Gen model" in by_product["CA Gen"]["model_note"]
    assert by_product["Easytrieve"]["action"] == "stub"
    assert by_product["File-AID"]["action"] == "retire"

    # Only TAXCALC is reported as a missing application program.
    inputs = {m["input"]: m for m in report["missing_inputs"]}
    missing_progs = inputs["application programs (source or load-module list)"]
    assert missing_progs["count"] == 1
    assert len(missing_progs["examples"]) == 1 and missing_progs["examples"][0].startswith("TAXCALC ")

    md = CR.render_markdown(report, "vendor-estate")
    assert "## Vendor products" in md
    assert "**Adabas**" in md and "`ADABAS (cbl/PGMADA.cbl:" in md
    assert "**Connect:Direct**" in md and "`DMBATCH (jcl/RUNALL.jcl:" in md and "`DGADBATC (jcl/RUNALL.jcl:" in md
    assert "**CA Gen**" in md and "Gen model" in md
    missing_section = md.split("## Missing inputs", 1)[1]
    assert "TAXCALC" in missing_section
    for vendor_sym in ("ADABAS", "DBNTRY", "TIRDATE", "DMBATCH", "DGADBATC", "FILEAID", "EZTPA00"):
        assert vendor_sym not in missing_section


def test_assess_reports_vendor_products_flags_generated_keeps_holes_and_redacts_cleanly(
    vendor_estate: tuple[Path, GIR.GalaxyIR], tmp_path: Path
) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.readiness import dryrun, inventory

    repo, _ = vendor_estate
    db_dir = tmp_path / "inv"
    db_dir.mkdir()
    db_paths: list[Path] = []

    def scan(target: Path, out_dir: Path) -> Path:
        db = scan_to_db(target, out_dir)
        db_paths.append(db)
        return db

    inv = inventory.scan_estate(repo, db_dir, scan=scan, estate_opt=None)
    progs = [repo / rel for rel in sorted(inv["eras"]["programs"])]
    outcomes = dryrun.dry_run(repo, inventory.copy_dirs(repo), None, progs, scan_db=db_paths[-1])

    plain = SC.project(inv, redact_key=None, tool_version="2.14.0", translation=outcomes)
    redacted = SC.project(inv, redact_key=b"vendor-redact-key-11992", tool_version="2.14.0", translation=outcomes)
    assert SC.validate(plain) == []
    assert SC.validate(redacted) == []

    # 1. Vendor products are named from the closed catalog with programs/jobs counted.
    vp = plain["vendor_products"]
    assert set(vp) == {"Adabas", "Datacom/DB", "CA Gen", "Connect:Direct", "Easytrieve", "File-AID"}
    assert vp["Adabas"]["programs"] == ["cbl/PGMADA.cbl"]
    assert vp["Datacom/DB"]["programs"] == ["cbl/PGMDBN.cbl"]
    assert vp["CA Gen"]["programs"] == ["cbl/PGMGEN.cbl"]
    assert vp["CA Gen"]["generated_code"] is True
    assert vp["Connect:Direct"]["jobs"] == 1 and vp["Connect:Direct"]["count"] == 2
    assert vp["Easytrieve"]["jobs"] == 1 and vp["File-AID"]["jobs"] == 1

    # 2. A vendor call is STILL a translation hole — never counted as whole.
    rows = {r["name"]: r for r in plain["programs"]}
    for prog_rel in ("cbl/PGMADA.cbl", "cbl/PGMDBN.cbl", "cbl/PGMGEN.cbl", "cbl/PGMTAX.cbl"):
        assert rows[prog_rel]["translation"] == "holes"
        assert rows[prog_rel]["holes"] >= 1
    assert plain["totals"]["translation"]["whole"] == 0

    # Ranked rules name the vendor products (closed list) while TAXCALC stays generic CALL.
    ranked_rules = {r["rule"] for r in plain["rules"]["ranked"]}
    assert "CALL: vendor product (Adabas)" in ranked_rules
    assert "CALL: vendor product (Datacom/DB)" in ranked_rules
    assert "CALL: vendor product (CA Gen)" in ranked_rules
    assert "CALL" in ranked_rules  # TAXCALC
    assert "TAXCALC" not in json.dumps(plain["rules"])

    # 3. Generated program is flagged with a note to ask for the model; others are not.
    assert rows["cbl/PGMGEN.cbl"]["generated_by"] == "CA Gen"
    assert "Gen model" in rows["cbl/PGMGEN.cbl"]["model_note"]
    for other_rel in ("cbl/PGMADA.cbl", "cbl/PGMDBN.cbl", "cbl/PGMTAX.cbl", "cbl/PGMLEE.cbl"):
        assert "generated_by" not in rows[other_rel]
        assert "model_note" not in rows[other_rel]

    # 4. Under --redact, closed product names remain and ZERO customer identifiers leak.
    red_text = json.dumps(redacted)
    assert set(redacted["vendor_products"]) == set(vp)
    for label in redacted["vendor_products"]["Adabas"]["programs"]:
        assert re.match(r"^P-[0-9a-f]{12}$", label)
    gen_rows = [r for r in redacted["programs"] if r.get("generated_by") == "CA Gen"]
    assert len(gen_rows) == 1 and "Gen model" in gen_rows[0]["model_note"]
    for secret in ("PGMADA", "PGMDBN", "PGMGEN", "PGMTAX", "PGMLEE", "TAXCALC", "RUNALL"):
        assert secret not in red_text

    # 5. Markdown summary shows "N program(s) call Product" and the Gen model note, without leaking names.
    md = AS.render_markdown(redacted)
    assert "## Vendor Products" in md
    assert "1 program calls Adabas" in md
    assert "1 program calls Datacom/DB" in md
    assert "1 program calls CA Gen" in md
    assert "1 job runs Connect:Direct" in md
    assert "Gen model" in md
    for secret in ("PGMADA", "PGMDBN", "PGMGEN", "PGMTAX", "PGMLEE", "TAXCALC", "RUNALL"):
        assert secret not in md


def test_assess_markdown_pluralises_program_counts() -> None:
    report = {
        "schema": SC.SCHEMA,
        "tool_version": "2.14.0",
        "redacted": True,
        "totals": {"programs": 42, "parsed": 42, "unparsed": 0},
        "eras": {"by_era": {"2": 42}, "tells": {}},
        "vendor_products": {
            "Adabas": {
                "count": 42,
                "programs": [f"P-{i:012x}" for i in range(42)],
                "jobs": 0,
                "purpose": "Adabas database",
                "action": "replace",
            }
        },
    }
    md = AS.render_markdown(report)
    assert "42 programs call Adabas" in md


def test_assess_cli_end_to_end_redacted_summary(vendor_estate: tuple[Path, GIR.GalaxyIR], tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    repo, _ = vendor_estate
    out_json = tmp_path / "assess.json"
    out_md = tmp_path / "assess.md"
    env = dict(os.environ, PYTHONPATH=str(REPO), GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER")
    res = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys; from gitgalaxy.tools.readiness.assess import main; raise SystemExit(main(sys.argv[1:]))",
            str(repo),
            "--redact",
            "--out",
            str(out_json),
            "--summary-md",
            str(out_md),
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    assert res.returncode == 0, res.stderr
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert SC.validate(report) == []
    assert "Adabas" in report["vendor_products"] and "CA Gen" in report["vendor_products"]
    md = out_md.read_text(encoding="utf-8")
    assert "1 program calls Adabas" in md and "PGMADA" not in md and "TAXCALC" not in md


# ---------------------------------------------------------------------------
# 3. Estate-first rule: an authored estate program with a vendor-looking name
# ---------------------------------------------------------------------------


def test_estate_first_rule_overrides_vendor_catalog(tmp_path: Path) -> None:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.readiness import dryrun, inventory

    repo = tmp_path / "estate_first"
    (repo / "cbl").mkdir(parents=True)
    # Site authored its own TIRDATE and ADABAS programs in the estate.
    (repo / "cbl" / "TIRDATE.cbl").write_text(_cobol_leaf("TIRDATE"), encoding="utf-8")
    (repo / "cbl" / "ADABAS.cbl").write_text(_cobol_leaf("ADABAS"), encoding="utf-8")
    (repo / "cbl" / "CALLER.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. CALLER.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-ARG               PIC X(8) VALUE SPACES.\n"
        "       PROCEDURE DIVISION.\n"
        "           CALL 'TIRDATE' USING WS-ARG.\n"
        "           CALL 'ADABAS' USING WS-ARG.\n"
        "           GOBACK.\n",
        encoding="utf-8",
    )

    db_dir = tmp_path / "scan"
    db_dir.mkdir()
    db = scan_to_db(repo, db_dir)
    ir = GIR.load_galaxy_ir(db)

    # completeness_report: both calls resolve to the estate's own members; zero vendor hits.
    comp = ir.completeness()
    calls = comp["channels"]["program calls"]
    assert calls["resolved"] == 2
    assert calls["vendor"] == 0
    assert calls["gaps"]["missing program"] == 0
    assert comp["vendor_products"] == []

    # assess: no vendor_products, no generated_by flag, no vendor product gap class in rules.
    inv_dir = tmp_path / "inv"
    inv_dir.mkdir()
    inv = inventory.scan_estate(repo, inv_dir, scan=lambda t, o: scan_to_db(t, o), estate_opt=None)
    assert "vendor_products" not in inv
    progs = [repo / rel for rel in sorted(inv["eras"]["programs"])]
    outcomes = dryrun.dry_run(repo, inventory.copy_dirs(repo), None, progs, scan_db=db)
    report = SC.project(inv, translation=outcomes)
    assert SC.validate(report) == []
    assert "vendor_products" not in report
    caller_row = next(r for r in report["programs"] if r["name"] == "cbl/CALLER.cbl")
    assert "generated_by" not in caller_row and "model_note" not in caller_row
    for entry in report["rules"]["ranked"]:
        assert "vendor product" not in entry["rule"]


# ---------------------------------------------------------------------------
# 4. Schema validation rejects tampered vendor fields / off-catalog names
# ---------------------------------------------------------------------------


def test_schema_validate_rejects_off_catalog_vendor_names_and_notes() -> None:
    inv = {
        "eras": {
            "programs": {"cbl/A.cbl": {"era": 2, "earliest": 2, "mixed": False, "tells": []}},
            "summary": {"programs": 1, "by_era": {"2": 1}, "mixed": 0, "tells": {}},
        },
        "unparsed_programs": [],
        "vendor_products": {
            "CA Gen": {"count": 1, "programs": ["cbl/A.cbl"], "jobs": 0},
            "SECRET_INHOUSE_PRODUCT": {"count": 5, "programs": ["cbl/A.cbl"], "jobs": 0},
        },
    }
    report = SC.project(inv, translation={})
    # Off-catalog product is dropped by project().
    assert set(report["vendor_products"]) == {"CA Gen"}
    assert SC.validate(report) == []

    # Tampering with product name, model_note, generated_by, or vendor rule fails validate().
    bad1 = json.loads(json.dumps(report))
    bad1["vendor_products"]["SECRET_PRODUCT"] = bad1["vendor_products"]["CA Gen"]
    assert any("closed catalog" in p for p in SC.validate(bad1))

    bad2 = json.loads(json.dumps(report))
    bad2["programs"][0]["model_note"] = "SECRET LEAKED NOTE"
    assert any("model_note" in p for p in SC.validate(bad2))

    bad3 = json.loads(json.dumps(report))
    bad3["programs"][0]["generated_by"] = "NotAGenerator"
    assert any("generated_by" in p for p in SC.validate(bad3))

    bad4 = json.loads(json.dumps(report))
    bad4["rules"] = {
        "classes": 1,
        "ranked": [
            {"rule": "CALL: vendor product (SECRET)", "only": 1, "one_away": 0, "touched": 1, "only_by_era": {"2": 1}}
        ],
    }
    assert any("closed gap class" in p for p in SC.validate(bad4))


# ---------------------------------------------------------------------------
# 5. Documentation checklist asks for vendor products, versions, and rights
# ---------------------------------------------------------------------------


def test_mainframe_ingestion_checklist_asks_for_vendor_products_versions_and_rights() -> None:
    text = (REPO / "docs" / "mainframe_ingestion_checklist.md").read_text(encoding="utf-8").lower()
    assert "vendor product" in text
    assert "version" in text
    assert "right" in text and "packaged" in text
    assert "adabas system files" in text
