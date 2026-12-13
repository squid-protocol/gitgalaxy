"""Cross-program taint (#8607): a planted mini-estate (own fixtures) and the CardDemo golden."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cics_taint as ct  # noqa: E402

# Fixed-format COBOL: code in columns 8-72.
COMEN = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PLANTA.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-RESP PIC S9(8) COMP.
       01 MAPAI.
          05 FILLER PIC X(12).
          05 NAMEL PIC S9(4) COMP.
          05 NAMEF PIC X.
          05 NAMEI PIC X(8).
       01 COMM-AREA.
          05 CA-NAME PIC X(8).
          05 CA-OTHER PIC X(8).
       LINKAGE SECTION.
       01 DFHCOMMAREA PIC X(16).
       PROCEDURE DIVISION.
           EXEC CICS RECEIVE MAP('MAPA') MAPSET('MAPS') END-EXEC.
           MOVE NAMEI TO CA-NAME.
           MOVE 'FIXED' TO CA-OTHER.
           EXEC CICS XCTL PROGRAM('PLANTB') COMMAREA(COMM-AREA)
           END-EXEC.
           EXEC CICS XCTL PROGRAM(WS-DYN) COMMAREA(COMM-AREA)
           END-EXEC.
           GOBACK.
"""
SINK = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PLANTB.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 REC.
          05 R-NAME PIC X(8).
          05 R-OTHER PIC X(8).
       LINKAGE SECTION.
       01 DFHCOMMAREA.
          05 IN-NAME PIC X(8).
          05 IN-OTHER PIC X(8).
       PROCEDURE DIVISION.
           MOVE IN-NAME TO R-NAME.
           MOVE IN-OTHER TO R-OTHER.
           EXEC CICS WRITE FILE('F') FROM(REC) RIDFLD(R-NAME)
           END-EXEC.
           GOBACK.
"""
SPEC = {"programs": "cbl", "copybooks": (), "csd": "none.csd", "dir": "."}


def _estate(tmp_path):
    (tmp_path / "cbl").mkdir(exist_ok=True)
    (tmp_path / "cbl" / "PLANTA.cbl").write_text(COMEN)
    (tmp_path / "cbl" / "PLANTB.cbl").write_text(SINK)
    return ct.run(ct.Estate(tmp_path, SPEC), "planted")


def test_planted_flow_crosses_the_xctl_and_carries_only_the_tainted_field(tmp_path):
    rep = _estate(tmp_path)
    assert rep["counts"]["programs_refused"] == 0, rep["programs"]
    hits = [f for f in rep["findings"] if f["class"] == "file_write" and f["source"]["kind"] == "untrusted"]
    assert hits, rep["counts"]
    f = hits[0]
    assert f["cross_program"] and f["source"]["program"] == "PLANTA" and f["sink"]["program"] == "PLANTB"
    assert f["path"][0]["to"] == "PLANTB"
    assert "R-NAME" in f["carried_at_sink"] and "R-OTHER" not in f["carried_at_sink"]
    assert "NAMEI" in f["source"]["fields"]


def test_unresolved_dynamic_target_is_reported_by_name(tmp_path):
    rep = _estate(tmp_path)
    kinds = {u["kind"]: u["detail"] for u in rep["unknowns"]}
    assert "dynamic_target_unbounded" in kinds and "WS-DYN" in kinds["dynamic_target_unbounded"]
    assert rep["counts"]["unknowns_by_kind"]["dynamic_target_unbounded"] >= 1


def test_the_report_is_deterministic(tmp_path):
    assert ct.dump(_estate(tmp_path)) == ct.dump(_estate(tmp_path))


def _carddemo():
    root = ct.corpora_root(None) / ct.ESTATES["carddemo"]["dir"]
    if not (root / "cbl").is_dir():
        pytest.skip("CardDemo corpus not fetched (GITGALAXY_MAINFRAME_CORPORA)")
    return ct.corpora_root(None)


@pytest.mark.slow(reason="analyses all 29 CardDemo programs, ~15 s")
@pytest.mark.skipif(sys.platform == "win32", reason="corpus golden is generated on Linux")
def test_carddemo_matches_the_golden():
    corpora = _carddemo()
    rep = ct.analyse("carddemo", corpora)
    golden = ct.GOLDEN / "carddemo.json"
    assert golden.read_text() == ct.dump(rep), "regenerate: python tests/tools/cics_taint.py run --out " + str(golden)
    assert rep["counts"]["programs_refused"] == 0
    assert rep["counts"]["unknowns"] == len(rep["unknowns"]) > 0  # nothing dropped silently
