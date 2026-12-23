"""#11509: `SET p TO ENTRY 'NAME'` that is not an LE handler registration (register L8, W12, both ASSUMED).

Where only MQCB takes the pointer (MQSACBF: a FUNCTION-POINTER member of its callback descriptor), the SET writes a
non-null stand-in (HIGH-VALUES). Every other shape is refused with the reason of its class,
keeping the `_ENTRY_HOLE` head the refusal map's `procedure-pointer` row matches. MQCB callback delivery stays refused.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gitgalaxy.tools.cobol_to_java.det import gen as G  # noqa: E402


def _gen() -> G.Gen:
    g = G.Gen.__new__(G.Gen)
    g.le_entry_why = {}
    g.le_entries = {}
    g.le_ptr_why = {}
    g.le_proc_ptrs = set()
    g.entry_address_pointers = set()
    return g


@pytest.mark.parametrize("ptr", ["MQS-CBDF-FUNCTION", "WS-PROC-PTR", "CB-ENTRY"])
@pytest.mark.parametrize("target", ["MQSACB3", "OTHER", "X"])
def test_a_non_le_pointer_and_a_foreign_target_name_both_facts(ptr, target):
    why = _gen().entry_refusal_why(ptr, target)
    assert f"{target} is not a program of this source" in why
    assert f"{ptr} is never given to CEEHDLR / CEEHDLU" in why


def test_a_pointer_that_an_le_call_takes_is_not_called_a_non_le_consumer():
    g = _gen()
    g.le_proc_ptrs.add("HANDLER-PTR")
    why = g.entry_refusal_why("HANDLER-PTR", "OTHER")
    assert "is not a program of this source" in why
    assert "non-LE consumer" not in why


def test_set_entry_raises_with_the_hole_head_and_the_class_reason():
    from gitgalaxy.tools.cobol_to_java.det import stmt as S
    from gitgalaxy.tools.cobol_to_java.det.gen import Untranslatable

    g = _gen()
    st = S.Stmt("SETENTRY", 1, "", {"ptr": "MQS-CBDF-FUNCTION", "target": "MQSACB3"})
    with pytest.raises(Untranslatable) as e:
        g.set_entry(st, "")
    msg = str(e.value)
    assert msg.startswith(G.Gen._ENTRY_HOLE)
    assert "non-LE consumer" in msg and "MQSACB3 is not a program of this source" in msg


def test_a_sibling_refusal_reason_is_kept_over_the_class_reason():
    from gitgalaxy.tools.cobol_to_java.det import stmt as S
    from gitgalaxy.tools.cobol_to_java.det.gen import Untranslatable

    g = _gen()
    g.le_entry_why["SIB"] = "the sibling program is refused (x)"
    with pytest.raises(Untranslatable) as e:
        g.set_entry(S.Stmt("SETENTRY", 1, "", {"ptr": "P", "target": "SIB"}), "")
    assert "the sibling program is refused (x)" in str(e.value)


STAND_IN = "Cobol.moveFigurative(Figurative.HIGH_VALUES, "
GROUP = [
    "       01  WS-DESC.",
    "           05  WS-TYPE   PIC S9(9) COMP VALUE 1.",
    "           05  WS-FN     FUNCTION-POINTER.",
]
MQCB = ["           CALL 'MQCB' USING H OP WS-DESC OBJ MD GMO CC RC."]
SET_FN = ["           SET WS-FN TO ENTRY 'CB1'"]


def _translate(tmp_path, data: list[str], body: list[str]):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "PTR.cbl"
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. PTR.", "       DATA DIVISION."]
    words = [f"       01  {n:4} PIC S9(9) COMP VALUE 0." for n in ("H", "OP", "OBJ", "MD", "GMO", "CC", "RC")]
    src.write_text(
        "\n".join(
            [*head, "       WORKING-STORAGE SECTION.", *words, *data, "       PROCEDURE DIVISION.",
             "       0000-MAIN.", *body, "           GOBACK.", ""]
        )
    )  # fmt: skip
    return P.translate(src, [], "public class S {\n}\n", "pkg")


def _entry_holes(res) -> list[str]:
    return [h for h in res.stats["holes"] if "SET TO ENTRY" in h]


@pytest.mark.parametrize(
    "data, body",
    [
        (GROUP, SET_FN + MQCB),
        (GROUP, ["           INITIALIZE WS-DESC"] + SET_FN + MQCB),
        ([x.replace("FUNCTION-POINTER", "USAGE PROCEDURE-POINTER") for x in GROUP], SET_FN + SET_FN + MQCB),
    ],
)
def test_a_pointer_only_mqcb_takes_gets_the_stand_in(tmp_path, data, body):
    res = _translate(tmp_path, data, body)
    assert _entry_holes(res) == []
    assert STAND_IN in res.java


@pytest.mark.parametrize(
    "data, body",
    [
        (GROUP, SET_FN + ["           IF WS-FN = NULL CONTINUE END-IF"]),
        (GROUP, SET_FN + ["           MOVE WS-DESC TO MD"]),
        (GROUP, SET_FN + ["           CALL 'OTHER' USING WS-DESC"]),
        (GROUP, SET_FN + ["           CALL 'MQCB' USING H OP OBJ WS-DESC MD GMO CC RC."]),
        ([GROUP[0].replace("WS-DESC.", "WS-DESC EXTERNAL."), *GROUP[1:]], SET_FN + MQCB),
        ([GROUP[0].replace("WS-DESC.", "WS-DESC GLOBAL."), *GROUP[1:]], SET_FN + MQCB),
        ([*GROUP, "       01  WS-X REDEFINES WS-DESC PIC X(12)."], SET_FN + MQCB),
        ([*GROUP, "       66  WS-R RENAMES WS-FN."], SET_FN + MQCB),
        (["       LINKAGE SECTION.", "       01  WS-FN FUNCTION-POINTER."], SET_FN),
        (["       01  WS-P USAGE POINTER."], ["           SET WS-P TO ENTRY 'CB1'"]),
        (["       01  WS-FN FUNCTION-POINTER."], SET_FN),  # nothing takes it: not the shape #11509 models
        (GROUP, SET_FN),
        (GROUP, ["           INITIALIZE WS-DESC"] + SET_FN),
    ],
)
def test_a_pointer_that_something_could_read_stays_refused(tmp_path, data, body):
    res = _translate(tmp_path, data, body)
    assert _entry_holes(res)
    assert STAND_IN not in res.java


def test_an_entry_address_of_this_program_itself_stays_refused(tmp_path):
    res = _translate(tmp_path, GROUP, ["           SET WS-FN TO ENTRY 'PTR'"] + MQCB)
    assert _entry_holes(res)
