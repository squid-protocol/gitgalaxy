"""#11114: the refusal map's LE rows say what the ASSUMED L8 model covers, and every LE refusal still maps to one row.

The input class: the refusal_map entries that own LE condition handling (le-condition-handling, procedure-pointer,
address-of-record, le-recovery-point), and the refusal texts of the dynamic CALL of each LE condition service. The
rows once said the model was missing; the model is on main (register L8), so a row that says "missing" or "no model"
would send a reader to a hole that is closed. Nothing here asserts a count.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import support_matrix as sm  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dyncall  # noqa: E402

LE_ROWS = ("le-condition-handling", "procedure-pointer", "address-of-record", "le-recovery-point")
STALE = ("are missing", "is missing", "no model", "never alone", "itself refused", "is itself refused")


def _entries() -> dict[str, dict]:
    return {e["id"]: e for e in sm.load_map()["entries"]}


@pytest.mark.parametrize("row", LE_ROWS)
def test_an_le_row_does_not_call_the_modelled_piece_missing(row):
    note = _entries()[row]["note"]
    for phrase in STALE:
        assert phrase not in note, (row, phrase)


@pytest.mark.parametrize("row", LE_ROWS)
def test_an_le_row_is_labelled_assumed_and_names_the_register(row):
    note = _entries()[row]["note"]
    assert "#11114" in note, row
    assert "L8" in note or "ASSUMED" in note, row
    assert "proven" not in note.lower(), row  # evidence levels, never "proven" (policy rule 1)


def test_the_le_condition_row_names_what_is_still_refused():
    note = _entries()["le-condition-handling"]["note"]
    for needle in ("dynamic `CALL id`", "IGZ 272", "ERRCOUNT", "no LE runtime"):
        assert needle in note, needle


def test_the_le_condition_row_models_ceemsg_and_classifies_its_refusal():
    entry = _entries()["le-condition-handling"]
    assert "CEEMSG" in entry["note"] and "CEEMSG and ERRCOUNT" not in entry["note"]
    refusal = "CALL CEEMSG: a message_file other than 2 (the default message file)"
    assert [e["id"] for e in sm.classify(refusal, sm.load_map())] == ["le-condition-handling"]


def test_a_dynamic_call_of_the_three_modelled_from_text_services_is_no_longer_refused():
    """CEEHDLU / CEEMGET / CEEMRCE lower as the literal CALL does (test_le_dynamic_service_call_11114)."""
    for service in ("CEEHDLU", "CEEMGET", "CEEMRCE"):
        assert service not in dyncall.REFUSED_BY_NAME, service


@pytest.mark.parametrize("service", ["CEEHDLR", "CEESGL", "CEE3SRP"])
def test_a_dynamic_call_refusal_is_named_and_maps_to_the_le_row(service):
    text = dyncall.REFUSED_BY_NAME[service]
    assert text.startswith(f"{service}:") and "dynamic CALL" in text, text
    assert "missing" not in text, text  # the literal CALL is modelled: the pieces are not missing
    assert [e["id"] for e in sm.classify(f"CALL {text}", sm.load_map())] == ["le-condition-handling"]


@pytest.mark.parametrize(
    ("text", "row"),
    [
        ("HOLE SET TO ENTRY: procedure / function pointers are modelled only as an LE handler; X (register L8)",
         "procedure-pointer"),
        ("HOLE SET TO ENTRY: procedure / function pointers are not modelled", "procedure-pointer"),
        ("SET-POINTER ADDRESS OF ERROR-RESPONSE: not a LINKAGE 01 record (not modelled)", "address-of-record"),
        ("LE recovery point: SERVICE LABEL x", "le-recovery-point"),
        ("CALL CEEHDLR: the token T is not a 4-byte data item (register L8)", "le-condition-handling"),
    ],
)  # fmt: skip
def test_a_remaining_le_refusal_maps_to_exactly_one_row(text, row):
    assert [e["id"] for e in sm.classify(text, sm.load_map())] == [row]
