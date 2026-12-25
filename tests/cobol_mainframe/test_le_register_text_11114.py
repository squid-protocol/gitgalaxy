"""L8 register text and the soap refusal note follow the shipped model (#11114), and the harness link it records:
the oracle links ceecond.c + ggframes.c exactly for a source that statically CALLs CEEHDLR / CEEHDLU / CEESGL."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_cics  # noqa: E402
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


@pytest.mark.parametrize(
    "service",
    ["CEEHDLR", "CEEHDLU", "CEESGL", "ceehdlr", "CEEMGET", "CEEMRCE", "CEEMSG", "CEECMI", "CEE3SRP", "ceemsg"],
)
@pytest.mark.parametrize("quote", ["'", '"'])
def test_a_static_call_of_each_service_links_the_condition_model(service, quote):
    src = f"       CALL {quote}{service}{quote} USING ROUTINE TOKEN FC."
    assert [m.name for m in common.le_condition_models("x", src)] == ["ceecond.c", "ggframes.c"]
    assert all(m.is_file() for m in common.le_condition_models(src))


@pytest.mark.parametrize("service", ["CEEHDLU", "CEEMGET", "CEEMRCE", "ceemget", "CEEMSG"])
@pytest.mark.parametrize("verb", ["VALUE", "VALUE IS", "MOVE"])
def test_a_dynamic_call_of_a_lowered_service_links_the_condition_model(service, verb):
    src = f"       01 PGM PIC X(8) {verb} '{service}'."
    assert [m.name for m in common.le_condition_models(src)] == ["ceecond.c", "ggframes.c"]


@pytest.mark.parametrize("service", ["CEEHDLR", "CEESGL", "ceehdlr", "ceesgl"])
@pytest.mark.parametrize("verb", ["VALUE", "VALUE IS"])
def test_an_alias_item_of_ceehdlr_or_ceesgl_links_the_condition_model(service, verb):
    src = f"       01 PGM PIC X(8) {verb} '{service}'."
    assert [m.name for m in common.le_condition_models(src)] == ["ceecond.c", "ggframes.c"]


@pytest.mark.parametrize(
    "src",
    [
        "       CALL 'CEEDAYS' USING A B C.",  # an LE model of the other directory, not this one
        "       CALL PGM USING ROUTINE TOKEN FC.",  # dynamic: refused by name, not linked
        "       MOVE 'CEEHDLR' TO PGM.",  # a dynamic CEEHDLR / CEESGL / CEE3SRP is refused, so not linked
        "       MOVE 'CEESGL' TO PGM.",
        "       01 PGM PIC X(8) VALUE 'CEE3SRP'.",
        "       MOVE 'CEE3SRP' TO PGM.",
        "       CALL 'CEEHDLRX' USING A.",
        "       CALL 'CEEMSGX' USING A.",
        "",
    ],
)
def test_nothing_else_gets_the_frame_interposer(src):
    assert common.le_condition_models(src) == []
    assert common.le_condition_models() == []


def test_l8_register_records_the_oracle_link_for_an_alias_item():
    text = (REG / "register" / "L8.md").read_text(encoding="utf-8")
    assert "_LE_CONDITION_ALIAS" in text


def test_the_condition_model_is_its_own_evidence_component():
    comp = next(c for c in evidence.COMPONENTS if c.name == "oracle:le-conditions")
    assert comp.paths == ("tests/equivalence/le_conditions/**",)
    uses = lambda text, kind="batch": comp.uses(evidence.Use(kind, False, port_text=lambda: text))  # noqa: E731
    assert uses("Ceecond.task().hdlr(a, b);")
    assert not uses("Cobol.move(a, b);")
    assert uses("Cobol.move(a, b);", "call")  # the kind that holds it while no committed port names Ceecond
    assert "tests/equivalence/le_conditions/**" in evidence.ORACLE


class _Staged(Exception):
    """The runner reached its Docker step: run.sh is written."""


def _cobol_program(name, body):
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}.", "PROCEDURE DIVISION.", *body]
    return "".join(f"       {line}\n" for line in lines)


@pytest.mark.parametrize("call, linked", [("CALL 'CEEHDLR' USING A B C.", True), ("CONTINUE.", False)])
def test_the_cics_runner_links_the_model_for_a_subprogram_only_handler(tmp_path, monkeypatch, call, linked):
    (tmp_path / "main.cbl").write_text(_cobol_program("MAINPGM", ["CALL 'SUBPGM'.", "GOBACK."]), encoding="ascii")
    (tmp_path / "subpgm.cbl").write_text(_cobol_program("SUBPGM", [call, "GOBACK."]), encoding="ascii")
    case = {"program": "MAINPGM", "program_source": "main.cbl", "subprograms": ["subpgm.cbl"],
            "datasets": {}, "commarea": None, "scenarios": []}  # fmt: skip

    def stop(work, *args, **kwargs):
        raise _Staged

    monkeypatch.setattr(common, "run_cobol_step", stop)
    with pytest.raises(_Staged):
        equivalence_cics.run_cobol_cics(case, tmp_path, tmp_path / "work", [])
    script = (tmp_path / "work" / "run.sh").read_text(encoding="ascii")
    for needle in ("src/ceecond.c", "src/ggframes.c", common.LE_CONDITION_LIBS + "\n"):
        assert (needle in script.split("gcc -shared")[0]) is linked, needle
