"""L8 register text and the soap refusal note follow the shipped model (#11114), and the harness link it records:
the oracle links ceecond.c + ggframes.c exactly for a source that statically CALLs CEEHDLR / CEEHDLU / CEESGL."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_common as common  # noqa: E402
import evidence  # noqa: E402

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
        "oracle harness",
        "oracle:le-conditions",
        "EPSCSMRI",
    ):
        assert needle in text, needle


def test_soap_refusal_note_knows_the_model():
    rmap = json.loads((REG / "refusal_map.json").read_text(encoding="utf-8"))
    soap = next(e for e in rmap["entries"] if e["id"] == "soap")
    assert "#11071" in soap["note"]
    assert "X84" in soap["note"]
    assert "no model (WEB" not in soap["note"]


@pytest.mark.parametrize("service", ["CEEHDLR", "CEEHDLU", "CEESGL", "ceehdlr"])
@pytest.mark.parametrize("quote", ["'", '"'])
def test_a_static_call_of_each_service_links_the_condition_model(service, quote):
    src = f"       CALL {quote}{service}{quote} USING ROUTINE TOKEN FC."
    assert [m.name for m in common.le_condition_models("x", src)] == ["ceecond.c", "ggframes.c"]
    assert all(m.is_file() for m in common.le_condition_models(src))


@pytest.mark.parametrize(
    "src",
    [
        "       CALL 'CEEDAYS' USING A B C.",  # an LE model of the other directory, not this one
        "       CALL PGM USING ROUTINE TOKEN FC.",  # dynamic: refused by name, not linked
        "       MOVE 'CEEHDLR' TO PGM.",
        "       CALL 'CEEHDLRX' USING A.",
        "",
    ],
)
def test_nothing_else_gets_the_frame_interposer(src):
    assert common.le_condition_models(src) == []
    assert common.le_condition_models() == []


def test_the_condition_model_is_its_own_evidence_component():
    comp = next(c for c in evidence.COMPONENTS if c.name == "oracle:le-conditions")
    assert comp.paths == ("tests/equivalence/le_conditions/**",)
    uses = lambda text: comp.uses(evidence.Use("batch", False, port_text=lambda: text))  # noqa: E731
    assert uses("Ceecond.task().hdlr(a, b);")
    assert not uses("Cobol.move(a, b);")
    assert "tests/equivalence/le_conditions/**" in evidence.ORACLE
