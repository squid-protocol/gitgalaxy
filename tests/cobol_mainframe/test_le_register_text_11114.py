"""L8 register text and the soap refusal note follow the shipped model (#11114)."""

import json
from pathlib import Path

REG = Path(__file__).resolve().parents[2] / "docs" / "language_status"


def test_l8_register_records_det_link_assumptions_and_refusals():
    text = (REG / "register" / "L8.md").read_text(encoding="utf-8")
    for needle in (
        "Det port link",
        "(7) the frame identity",
        "(8) the result_code a handler sets",
        "COMP-5",
        "a dynamic `CALL id`",
        "SET TO ENTRY",
        "not into the harness",
        "EPSCSMRI",
    ):
        assert needle in text, needle


def test_soap_refusal_note_knows_the_model():
    rmap = json.loads((REG / "refusal_map.json").read_text(encoding="utf-8"))
    soap = next(e for e in rmap["entries"] if e["id"] == "soap")
    assert "#11071" in soap["note"]
    assert "X84" in soap["note"]
    assert "no model (WEB" not in soap["note"]
