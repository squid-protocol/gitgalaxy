# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#4510: unit tests for the MVS 3.8J (`IFOX00` + `IEWL`) batch HLASM runner (`tests/tools/box/mvs38j/hlasm.py`)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))
sys.path.insert(0, str(ROOT / "tests" / "tools" / "box" / "mvs38j"))

import equivalence_common as common  # noqa: E402
import hlasm as mvs_hlasm  # noqa: E402

CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))


def _fake_mvs_log(job: str, calls: list[tuple[int, bytes]]) -> str:
    """Build a realistic MVS 3.8J JES2 printer log with GGHLOUT hex lines for `calls`."""
    lines = [
        f" IEF403I {job} - STARTED - TIME=12.00.01",
        f" IEF142I {job} MACS - STEP WAS EXECUTED - COND CODE 0000",
        f" IEF142I {job} ASM - STEP WAS EXECUTED - COND CODE 0000",
        f" IEF142I {job} DRV - STEP WAS EXECUTED - COND CODE 0000",
        f" IEF142I {job} LKED - STEP WAS EXECUTED - COND CODE 0000",
    ]
    for idx, (rc, rec) in enumerate(calls):
        rc_hex = rc.to_bytes(4, "big", signed=True).hex().upper()
        for off in range(0, len(rec), mvs_hlasm.CHUNK_BYTES):
            chunk = rec[off : off + mvs_hlasm.CHUNK_BYTES].hex().upper()
            lines.append(f" GGHLOUT {idx:04X} {off:04X} {rc_hex} {chunk}")
    lines += [
        f" IEF142I {job} GO - STEP WAS EXECUTED - COND CODE 0000",
        f" $HASP395 {job}  ENDED",
    ]
    return "\n".join(lines) + "\n"


def _cobdatft_model(ebcdic_in: bytes) -> tuple[bytes, int]:
    """Reference model of CardDemo COBDATFT.asm on an 80-byte cp037 COCDATFT record."""
    text = ebcdic_in.decode("cp037")
    in_type, inp, out_type, out_dt, err = text[0:1], text[1:21], text[21:22], text[22:42], text[42:80]
    if in_type == "1" and inp[4:5] != "-" and out_type != "2":
        out_dt = f"{inp[0:4]}-{inp[4:6]}-{inp[6:8]}".ljust(20)
    elif in_type == "2" and out_type != "1":
        out_dt = f"{inp[0:4]}{inp[5:7]}{inp[8:10]}".ljust(20)
    else:
        err = "INVALID INPUT".ljust(38)
    return (in_type + inp + out_type + out_dt + err).encode("cp037"), 0


# ---- Era-compatibility checks (MVS 3.8J S/370 vs z/OS #4050) ---------------------------------------------------------
def test_era_guard_refuses_cics_sql_amode31_and_post_s370_opcodes():
    with pytest.raises(mvs_hlasm.Mvs38jUnsupported, match="CICS does not exist in MVS 3.8J"):
        mvs_hlasm.check_s370_compatible("P DFHEIENT CODEREG=(R12)\n EXEC CICS RETURN\n", "cics.asm")
    with pytest.raises(mvs_hlasm.Mvs38jUnsupported, match="SQL does not exist in MVS 3.8J"):
        mvs_hlasm.check_s370_compatible("P CSECT\n EXEC SQL SELECT 1\n", "sql.asm")
    with pytest.raises(mvs_hlasm.Mvs38jUnsupported, match="24-bit S/370"):
        mvs_hlasm.check_s370_compatible("P CSECT\nP AMODE 31\n BR 14\n", "am31.asm")
    with pytest.raises(mvs_hlasm.Mvs38jUnsupported, match="opcode BAS is post-S/370"):
        mvs_hlasm.check_s370_compatible("P CSECT\n BAS 14,SUB\n", "bas.asm")


@pytest.mark.skipif(not (CORPORA / "zecs" / "Source" / "ZECSNC.asm").is_file(), reason="zecs corpus not fetched")
def test_zecs_cics_assembler_programs_are_refused_for_mvs38j():
    for name in ("ZECSNC.asm", "ZECS002.asm"):
        src = (CORPORA / "zecs" / "Source" / name).read_text(encoding="latin-1")
        with pytest.raises(mvs_hlasm.Mvs38jUnsupported, match="#4050"):
            mvs_hlasm.check_s370_compatible(src, name)


# ---- Real CardDemo COBDATFT.asm + COCDATFT.mac end-to-end deck, parse, and field-by-field diff -----------------------
@pytest.mark.skipif(
    not (CORPORA / "aws-mainframe-modernization-carddemo" / "app" / "asm" / "COBDATFT.asm").is_file(),
    reason="carddemo corpus not fetched",
)
def test_carddemo_cobdatft_deck_parse_and_field_by_field_compare():
    cd = CORPORA / "aws-mainframe-modernization-carddemo"
    asm_path = cd / "app" / "asm" / "COBDATFT.asm"
    mac_dir = cd / "app" / "maclib"

    fields, reclen, call_inputs = mvs_hlasm.generate_dsect_call_inputs(
        cd,
        "app/maclib/COCDATFT.mac",
        "COCDATFT",
        copy_dirs=[mac_dir],
        count=4,
        seed=4510,
        field_rules={
            "COINTYPE": {"values": ["1", "2", "9", "1"]},
            "COINPDT": {"values": ["20261224", "2026-12-24", "BAD", "2026-01-01"]},
            "COOUTYPE": {"values": ["1", "2", "1", "1"]},
            "COOUTDT": {"values": [""]},
            "COERMSG": {"values": [""]},
        },
    )
    assert reclen == 80
    assert len(call_inputs) == 4

    deck = mvs_hlasm.build_hlasm_deck(asm_path, call_inputs, reclen, copy_dirs=[mac_dir], job="CDDATFT")
    cards = deck.splitlines()
    assert cards[0].startswith("//CDDATFT  JOB ")
    assert all(len(c) <= 80 for c in cards)
    assert "./ ADD NAME=COCDATFT" in cards
    assert "//ASM      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'" in cards
    assert "//DRV      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'" in cards
    # IFOX00 writes its object deck to SYSGO: with SYSLIN the assembly ends RC 16 (IFO256, no SYSGO DD)
    assert sum(c.startswith("//SYSGO ") for c in cards) == 2
    assert "//LKED     EXEC PGM=IEWL,PARM='LIST,XREF,LET',COND=(4,LT)" in cards
    assert "         L     15,=V(COBDATFT)" in cards
    assert any(c.startswith("GGOUT    DCB") and len(c) == 72 and c[71] == "X" for c in cards)

    # Simulate MVS 3.8J EBCDIC execution -> parse JES2 log -> compare field by field against Latin-1 port
    mvs_outputs = [_cobdatft_model(rec) for rec in call_inputs]
    log_text = _fake_mvs_log("CDDATFT", [(rc, out) for out, rc in mvs_outputs])
    parsed = mvs_hlasm.parse_hlasm_output(log_text, "CDDATFT")
    assert parsed["ok"] and parsed["provenance"] == "mvs38j-run"
    assert len(parsed["calls"]) == 4

    latin1_port = [(out.decode("cp037").encode("latin-1"), rc) for out, rc in mvs_outputs]
    cmp_ok = mvs_hlasm.compare_mvs_vs_port(parsed["calls"], latin1_port, fields, reclen, port_encoding="latin-1")
    assert cmp_ok["equal"] and cmp_ok["records_equal"] == 4 and cmp_ok["diffs"] == [] and cmp_ok["rc_diffs"] == []

    # Mutate COOUTDT in call 1 and R15 in call 2 -> exact field and RC diffs reported
    bad_port = list(latin1_port)
    rec0 = bytearray(bad_port[0][0])
    rec0[22:32] = b"9999-99-99"
    bad_port[0] = (bytes(rec0), 0)
    bad_port[1] = (bad_port[1][0], 8)
    cmp_bad = mvs_hlasm.compare_mvs_vs_port(parsed["calls"], bad_port, fields, reclen, port_encoding="latin-1")
    assert not cmp_bad["equal"]
    assert cmp_bad["diffs"][0]["record"] == 1
    assert cmp_bad["diffs"][0]["fields"][0]["field"] == "COOUTDT"
    assert cmp_bad["rc_diffs"] == [{"call": 2, "mvs_rc": 0, "port_rc": 8}]


# ---- Log parser failure modes & CLI dry-run / parse ------------------------------------------------------------------
def test_parse_hlasm_output_catches_asm_failure_abend_jcl_error_and_missing_chunk():
    asm_err = " IEF403I T1 - STARTED\n IEF142I T1 ASM - STEP WAS EXECUTED - COND CODE 0008\n $HASP395 T1 ENDED\n"
    r1 = mvs_hlasm.parse_hlasm_output(asm_err, "T1")
    assert not r1["ok"] and "ASM failed with COND CODE 0008" in r1["error"]

    abend_log = " IEF403I T2 - STARTED\n IEF450I T2 GO - ABEND S0C7 U0000\n $HASP395 T2 ENDED\n"
    r2 = mvs_hlasm.parse_hlasm_output(abend_log, "T2")
    assert not r2["ok"] and "S0C7" in r2["error"]

    jcl_err = " IEF452I T3 - JOB NOT RUN - JCL ERROR\n"
    r3 = mvs_hlasm.parse_hlasm_output(jcl_err, "T3")
    assert not r3["ok"] and "JCL error" in r3["error"]

    gap_log = (
        " IEF403I T4 - STARTED\n"
        " GGHLOUT 0000 0010 00000000 C1C2\n"
        " IEF142I T4 GO - STEP WAS EXECUTED - COND CODE 0000\n"
        " $HASP395 T4 ENDED\n"
    )
    r4 = mvs_hlasm.parse_hlasm_output(gap_log, "T4")
    assert not r4["ok"] and "missing chunk" in r4["error"]


def test_cli_deck_and_parse_commands(tmp_path: Path, capsys):
    (tmp_path / "rec.mac").write_text("MYREC    DSECT\nF_TXT    DS    CL4\nF_NUM    DS    H\n", encoding="ascii")
    (tmp_path / "sub.asm").write_text(
        "MYSUB    CSECT\n         SR    15,15\n         BR    14\n         END\n", encoding="ascii"
    )
    deck_out = tmp_path / "out.jcl"
    rc = mvs_hlasm.main(
        [
            "deck",
            str(tmp_path / "sub.asm"),
            "--dsect",
            str(tmp_path / "rec.mac"),
            "--count",
            "2",
            "--out",
            str(deck_out),
        ]
    )
    assert rc == 0
    assert "//ASM      EXEC PGM=IFOX00" in deck_out.read_text(encoding="ascii")

    fields = common.layout_fields(tmp_path, "rec.mac", "MYREC")
    rec = "TEST".encode("cp037") + (42).to_bytes(2, "big", signed=True)
    prt = tmp_path / "prt.txt"
    prt.write_text(_fake_mvs_log("GGHLASM", [(0, rec)]), encoding="ascii")
    rc2 = mvs_hlasm.main(["parse", str(prt), "--job", "GGHLASM", "--dsect", str(tmp_path / "rec.mac")])
    assert rc2 == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["calls"][0]["fields"] == {"F_TXT": "TEST", "F_NUM": "42"}
    assert len(fields) == 2
