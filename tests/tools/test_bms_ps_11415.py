"""#11415 bms-ps-attribute: a SEND MAP's programmed-symbol byte (<f>P) is compared on both sides."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec
import harness_gap_rollup as rollup

REPO = Path(__file__).resolve().parents[2]


def _layout(record):
    """One field's symbolic map: L A C P H O, as BMS orders them under DSATTS=(COLOR,HILIGHT,PS)."""
    kinds = [("L", 0, 2), ("A", 2, 1)] if record == "MI" else [("C", 3, 1), ("P", 4, 1), ("H", 5, 1), ("O", 6, 2)]
    return [{"name": f"MSG{k}", "offset": o, "bytes": n} for k, o, n in kinds]


def _subfields(monkeypatch, data, drop=()):
    monkeypatch.setattr(
        ec, "screen_layout", lambda _corpus, _book, record: [f for f in _layout(record) if f["name"] not in drop]
    )
    monkeypatch.setattr(ec.common, "case_path", lambda corpus, p: corpus / p)
    case = {"screens": {"M": {"copybook": "m.cpy", "input": "MI", "output": "MO"}}}
    return ec.map_subfields(Path("."), case, "M", data, "cp037").get("MSG", {})


@pytest.mark.parametrize(("byte", "want"), [(0x00, None), (0x40, 0x40), (0xF1, 0xF1)])
def test_cobol_side_reads_the_ps_byte(monkeypatch, byte, want):
    data = bytes([0, 0, 0, 0xF2, byte, 0, 0xC1, 0xC1])
    got = _subfields(monkeypatch, data)
    assert got.get("ps") == want
    assert got["color"] == 0xF2


@pytest.mark.parametrize("missing", ["MSGC", "MSGH"])
def test_ps_is_claimed_only_between_colour_and_highlight(monkeypatch, missing):
    """The runtime finds <f>P by that gap, so the COBOL side claims it nowhere else."""
    data = bytes([0, 0, 0, 0xF2, 0x40, 0, 0xC1, 0xC1])
    assert "ps" not in _subfields(monkeypatch, data, drop=(missing,))


def _send(sub):
    return {"event": "SEND-MAP", "map": "M", "screen": {}, "subfields": {"F": sub}, "options": [], "cursor": None}


def test_a_padded_ps_byte_differs_and_low_values_do_not():
    cobol = [_send({"color": 0xF7})]
    padded = ec.cics_compare.compare_events(cobol, [_send({"color": 0xF7, "ps": 0x40})], exact_bytes=True)
    assert "subfields.F" in str(padded["diffs"])
    null = ec.cics_compare.compare_events(cobol, [_send({"color": 0xF7, "ps": 0x00})], exact_bytes=True)
    assert null["equal"]
    assert ec.java_subfields({"F": {"ps": 0xF1}}) == {"F": {"ps": 0xF1}}


def test_the_runtime_and_the_forged_task_carry_ps():
    cobol_to_java = REPO / "gitgalaxy" / "tools" / "cobol_to_java"
    runtime = (cobol_to_java / "det" / "cobolrt" / "cics" / "DetCics.java").read_text(encoding="utf-8")
    forge = (cobol_to_java / "cobol_to_java_transaction_forge.py").read_text(encoding="utf-8")
    assert "sub.ps(name," in runtime and "hilight.offset() - color.offset() == 2" in runtime
    assert "public MapSubfields ps(String field, int value)" in forge


def test_the_rollup_names_the_cause():
    reason = "The mapset declares PS in DSATTS, but the proof compares attribute, colour and highlight only."
    assert rollup.classify(reason) == "bms-ps-attribute"
