# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#4510: HLASM equivalence harness support -- DSECT layout parsing (SC26-4940), layout-driven input generation
(#3804), field-by-field output comparison, and #4493 harness_report integration."""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_cics as ec  # noqa: E402
import equivalence_common as common  # noqa: E402
import equivalence_inputs as inputs  # noqa: E402
import harness_report  # noqa: E402
import hlasm_dsect  # noqa: E402

CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))


# ---- SC26-4940 DSECT alignment, types, duplication, COPY, refusals ---------------------------------------------------
def test_dsect_alignment_and_explicit_length_suppression(tmp_path: Path):
    """Per SC26-4940: H/F/D align to 2/4/8 when no Ln is coded; an explicit Ln suppresses alignment."""
    (tmp_path / "rec.asm").write_text(
        "\n".join(
            [
                "* Sample DSECT testing boundary alignment",
                "MYREC    DSECT",
                "FLAG     DS    CL1",
                "HALF     DS    H            aligns to 2 (1-byte pad)",
                "FULL     DS    F            aligns to 4 (already at 4)",
                "UNAL     DS    CL1          offset 8",
                "UNAL_F   DS    FL4          explicit L4: no alignment -> offset 9",
                "DBL      DS    D            aligns to 8 (pad 3 bytes -> offset 16)",
                "PACKED   DS    PL4          offset 24, 4 bytes COMP-3",
                "ZONED    DS    ZL5          offset 28, 5 bytes DISPLAY numeric",
                "PTR      DS    A            aligns to 4 (pad 3 bytes -> offset 36)",
                "REC_LEN  EQU   *-MYREC",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    fields = common.layout_fields(tmp_path, "rec.asm", "MYREC")
    by_name = {f["name"]: f for f in fields if f["name"] != "FILLER"}
    assert by_name["FLAG"]["offset"] == 0 and by_name["FLAG"]["bytes"] == 1
    assert by_name["HALF"]["offset"] == 2 and by_name["HALF"]["pic"] == "S9(4)" and by_name["HALF"]["usage"] == "COMP-5"
    assert by_name["FULL"]["offset"] == 4 and by_name["FULL"]["pic"] == "S9(9)" and by_name["FULL"]["usage"] == "COMP-5"
    assert by_name["UNAL"]["offset"] == 8 and by_name["UNAL"]["bytes"] == 1
    assert (
        by_name["UNAL_F"]["offset"] == 9 and by_name["UNAL_F"]["bytes"] == 4 and by_name["UNAL_F"]["usage"] == "COMP-5"
    )
    assert by_name["DBL"]["offset"] == 16 and by_name["DBL"]["bytes"] == 8
    assert (
        by_name["PACKED"]["offset"] == 24
        and by_name["PACKED"]["pic"] == "S9(7)"
        and by_name["PACKED"]["usage"] == "COMP-3"
    )
    assert (
        by_name["ZONED"]["offset"] == 28
        and by_name["ZONED"]["pic"] == "S9(5)"
        and by_name["ZONED"]["usage"] == "DISPLAY"
    )
    assert by_name["PTR"]["offset"] == 36 and by_name["PTR"]["bytes"] == 4 and by_name["PTR"]["usage"] == "POINTER"
    # Contiguous coverage (explicit alignment pads are emitted as FILLER)
    assert sum(f["bytes"] for f in fields) == 40
    assert max(f["offset"] + f["bytes"] for f in fields) == 40


def test_dsect_duplication_groups_multioperand_and_continuation(tmp_path: Path):
    """0CLn groups, nCLm / nF duplication, multi-operand DS, and column-72 continuations."""
    cont_line = "HDR      DS    CL2," + " " * 52 + "X"
    assert len(cont_line) == 72
    (tmp_path / "dup.hlasm").write_text(
        "\n".join(
            [
                "TESTDS   DSECT",
                cont_line,
                "               H,PL3        continued from col 16",
                "GRP      DS    0CL6",
                "G_A      DS    CL2",
                "G_B      DS    CL4",
                "TAGS     DS    3CL2",
                "COUNTS   DS    2F",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    collapsed = common.layout_fields(tmp_path, "dup.hlasm", "TESTDS", occurrences=False)
    expanded = common.layout_fields(tmp_path, "dup.hlasm", "TESTDS", occurrences=True)

    # Collapsed: TAGS is one 6-byte PIC X(6); COUNTS is 2 fullword occurrences (each 4 bytes)
    tags_c = next(f for f in collapsed if f["name"] == "TAGS")
    assert tags_c["bytes"] == 6 and tags_c["pic"] == "X(6)"
    assert [f["name"] for f in expanded if f.get("base") == "TAGS"] == ["TAGS(1)", "TAGS(2)", "TAGS(3)"]
    assert [f["name"] for f in expanded if f.get("base") == "COUNTS"] == ["COUNTS(1)", "COUNTS(2)"]
    assert all(f["bytes"] == 4 and f["usage"] == "COMP-5" for f in expanded if f.get("base") == "COUNTS")

    # Group selection rebases offsets to 0 and checks coverage
    grp = common.layout_fields(tmp_path, "dup.hlasm", "GRP")
    assert [(f["name"], f["offset"], f["bytes"]) for f in grp] == [("G_A", 0, 2), ("G_B", 2, 4)]


def test_dsect_copy_expansion_and_refusals(tmp_path: Path):
    """COPY expands inside DSECT; unresolved COPY inside DSECT, ORG overlays, and symbolic lengths are refused."""
    macs = tmp_path / "maclib"
    macs.mkdir()
    (macs / "PART.mac").write_text("P_ID     DS    CL4\nP_AMT    DS    PL4\n", encoding="ascii")
    (tmp_path / "ok.asm").write_text(
        "OUTER    DSECT\n         COPY  NOPE\nINNER    DSECT\n         COPY  PART\nTAIL     DS    CL2\n",
        encoding="ascii",
    )
    fields = common.layout_fields(tmp_path, "ok.asm", "INNER", copy_dirs=[macs])
    assert [(f["name"], f["offset"], f["bytes"]) for f in fields] == [
        ("P_ID", 0, 4),
        ("P_AMT", 4, 4),
        ("TAIL", 8, 2),
    ]
    # Unresolved COPY inside OUTER raises LayoutError
    with pytest.raises(common.LayoutError, match="NOPE.*resolves nowhere"):
        common.layout_fields(tmp_path, "ok.asm", "OUTER", copy_dirs=[macs])

    # ORG overlay refused by name
    (tmp_path / "org.asm").write_text(
        "OVL      DSECT\nA        DS    CL8\n         ORG   A\nB        DS    2F\n", encoding="ascii"
    )
    with pytest.raises(common.LayoutError, match="ORG overlay"):
        common.layout_fields(tmp_path, "org.asm", "OVL")

    # Symbolic length and bit length refused by name
    (tmp_path / "sym.asm").write_text("S        DSECT\nX        DS    CL(MYLEN)\n", encoding="ascii")
    with pytest.raises(common.LayoutError, match="symbolic length"):
        common.layout_fields(tmp_path, "sym.asm", "S")

    (tmp_path / "bit.asm").write_text("B        DSECT\nX        DS    BL.4\n", encoding="ascii")
    with pytest.raises(common.LayoutError, match="bit-length"):
        common.layout_fields(tmp_path, "bit.asm", "B")


# ---- Real burned corpus DSECTs ---------------------------------------------------------------------------------------
@pytest.mark.skipif(not (CORPORA / "zecs" / "Source" / "ZECSNC.asm").is_file(), reason="zecs corpus not fetched")
def test_real_zecs_dsects_match_ibm_offsets():
    zecs = CORPORA / "zecs"
    ca_nc = common.layout_fields(zecs, "Source/ZECSNC.asm", "DFHCA")
    assert [(f["name"], f["offset"], f["bytes"]) for f in ca_nc] == [
        ("CA_RC", 0, 2),
        ("FILLER", 2, 2),
        ("CA_TRAN", 4, 4),
    ]
    ca_02 = common.layout_fields(zecs, "Source/ZECS002.asm", "DFHCA")
    assert [(f["name"], f["offset"], f["bytes"]) for f in ca_02] == [
        ("CA_RC", 0, 2),
        ("FILLER", 2, 2),
        ("CA_USER", 4, 8),
        ("CA_PASS", 12, 8),
        ("CA_ENC", 20, 24),
        ("FILLER", 44, 4),
        ("CA_DEC", 48, 18),
    ]
    # ZECS002 DFHEISTG has a 2-byte alignment pad between TD_LEN (H at 44..46) and DS 0F / TD_DATA (0CL68 at 48..116)
    stg = common.layout_fields(zecs, "Source/ZECS002.asm", "DFHEISTG")
    td_date = next(f for f in stg if f["name"] == "TD_DATE")
    assert td_date["offset"] == 48
    td_group = common.layout_fields(zecs, "Source/ZECS002.asm", "TD_DATA")
    assert sum(f["bytes"] for f in td_group) == 68
    assert td_group[0]["name"] == "TD_DATE" and td_group[0]["offset"] == 0


@pytest.mark.skipif(
    not (CORPORA / "aws-mainframe-modernization-carddemo" / "app" / "maclib" / "COCDATFT.mac").is_file(),
    reason="carddemo corpus not fetched",
)
def test_real_carddemo_cobdatft_dsect_and_equ_alias():
    cd = CORPORA / "aws-mainframe-modernization-carddemo"
    by_dsect = common.layout_fields(cd, "app/maclib/COCDATFT.mac", "COCDATFT")
    by_alias = common.layout_fields(cd, "app/maclib/COCDATFT.mac", "COREC")
    by_first = common.layout_fields(cd, "app/maclib/COCDATFT.mac", None)
    assert by_dsect == by_alias == by_first
    assert [(f["name"], f["offset"], f["bytes"]) for f in by_dsect] == [
        ("COINTYPE", 0, 1),
        ("COINPDT", 1, 20),
        ("COOUTYPE", 21, 1),
        ("COOUTDT", 22, 20),
        ("COERMSG", 42, 38),
    ]
    assert sum(f["bytes"] for f in by_dsect) == 80


# ---- Layout-driven generation (#3804) and field-by-field diff from a DSECT -------------------------------------------
def test_dsect_dataset_generation_and_field_by_field_diff(tmp_path: Path):
    """generate_inputs generates valid fixed-width records from a DSECT; diff_records compares field by field."""
    (tmp_path / "acct.asm").write_text(
        "\n".join(
            [
                "ACCTREC  DSECT",
                "ACCT_ID  DS    CL8",
                "ACCT_CNT DS    H",
                "         DS    0F",
                "ACCT_BAL DS    PL5",
                "ACCT_TAG DS    CL3",
                "ACCT_PTR DS    A",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    fields = common.layout_fields(tmp_path, "acct.asm", "ACCTREC")
    reclen = max(f["offset"] + f["bytes"] for f in fields)
    assert reclen == 24
    case = {
        "datasets": {
            "INFILE": {
                "input": "@generate",
                "organization": "sequential",
                "reclen": reclen,
                "generate": {
                    "copybook": "acct.asm",
                    "record": "ACCTREC",
                    "records": 6,
                    "seed": 4510,
                    "fields": {"ACCT_TAG": {"values": ["USD", "EUR"]}},
                },
            }
        }
    }
    raw = inputs.generate_inputs(case, tmp_path)["INFILE"]
    assert len(raw) == 6 * reclen
    same = common.diff_records(raw, raw, reclen, fields)
    assert same["equal"] == 6 and same["diffs"] == []

    # Mutate ACCT_CNT (halfword at offset 8..10) in record 2 -> diff names ACCT_CNT explicitly
    mutated = bytearray(raw)
    mutated[reclen + 8 : reclen + 10] = (999).to_bytes(2, "big", signed=True)
    diff = common.diff_records(raw, bytes(mutated), reclen, fields)
    assert diff["equal"] == 5
    assert diff["diffs"][0]["record"] == 2
    assert diff["diffs"][0]["fields"][0]["field"] == "ACCT_CNT"
    assert diff["diffs"][0]["fields"][0]["java"] == "999"


def test_dsect_cics_scenario_generate_and_caller_bytes_field_diff(tmp_path: Path):
    """@dsect in scenario_generate generates DSECT COMMAREAs; areas_as_bytes encodes them; caller_bytes_diff names fields."""
    (tmp_path / "prog.asm").write_text(
        "DFHCA    DSECT\nCA_RC    DS    CL2\n         DS    CL2\nCA_TRAN  DS    CL4\n",
        encoding="ascii",
    )
    case = {
        "kind": "cics",
        "program": "PROG",
        "program_source": "prog.asm",
        "linked": True,
        "commarea": {"segments": [{"copybook": "prog.asm", "record": "DFHCA"}], "layout_only": True},
        "datasets": {},
        "scenarios": [],
        "scenario_generate": {
            "seed": 4510,
            "count": 4,
            "prefix": "dsect",
            "startcode": "S",
            "commarea": {"@dsect": {}, "CA_RC": "00", "CA_TRAN": {"values": ["ZC01", "ZC02"]}},
        },
    }
    prepared = inputs.prepare_cics_case(case, tmp_path, [])
    assert len(prepared["scenarios"]) == 4
    assert prepared["scenarios"][0]["startcode"] == "S"
    assert prepared["scenarios"][0]["commarea"] == {"CA_RC": "00", "CA_TRAN": "ZC01"}
    assert prepared["scenarios"][1]["commarea"] == {"CA_RC": "00", "CA_TRAN": "ZC02"}

    encoded = ec.areas_as_bytes(prepared, tmp_path)
    assert all("commarea_hex" in sc and "commarea" not in sc for sc in encoded["scenarios"])
    assert bytes.fromhex(encoded["scenarios"][0]["commarea_hex"]) == b"00  ZC01"

    # Field-by-field diff when COBOL and Java end COMMAREA bytes differ
    ca_fields = ec.commarea_fields(tmp_path, case, occurrences=True)
    cobol_dir = tmp_path / "cobol_out"
    cobol_dir.mkdir()
    (cobol_dir / "commarea.out").write_bytes(b"00  ZC01")
    java_events = [{"event": "COMMAREA", "area": base64.b64encode(b"08  ZC01").decode("ascii")}]
    diff = ec.caller_bytes_diff(encoded["scenarios"][0], cobol_dir, java_events, case, ca_fields)
    assert diff is not None
    assert diff["fields"] == [{"field": "CA_RC", "cobol": "00", "java": "08"}]


# ---- #4493 harness_report integration for HLASM DSECTs ---------------------------------------------------------------
def test_harness_report_handles_hlasm_dsect_limits_and_inputs(tmp_path: Path):
    """harness_report.record_limit classifies DSECT layouts cleanly without tripping COBOL regexes."""
    estate = tmp_path / "demo"
    estate.mkdir()
    (estate / "good.asm").write_text("REC      DSECT\nF1       DS    CL4\nF2       DS    H\n", encoding="ascii")
    (estate / "org.asm").write_text(
        "REC      DSECT\nF1       DS    CL4\n         ORG   F1\nF2       DS    F\n", encoding="ascii"
    )
    (estate / "miss.asm").write_text("REC      DSECT\n         COPY  GONE\nF1       DS    CL4\n", encoding="ascii")

    def mk(cpy: str) -> dict:
        return {
            "corpus": "demo",
            "datasets": {"IN": {"input": "@generate", "generate": {"copybook": cpy, "record": "REC"}}},
        }

    assert harness_report.record_limit([tmp_path], mk("good.asm"), "IN") == ("", "")
    cause, sym = harness_report.record_limit([tmp_path], mk("org.asm"), "IN")
    assert cause == "org overlay" and sym == "REC" and cause in harness_report.FIX_LAYOUT
    assert harness_report.record_limit([tmp_path], mk("miss.asm"), "IN") == ("unresolved copy", "")

    assert hlasm_dsect.is_hlasm_file(estate / "good.asm")
