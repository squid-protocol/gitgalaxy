"""#11509: `SET p TO ENTRY 'NAME'` that is not an LE handler registration is refused with the reason of its class.

The input class (register L8, ASSUMED): the target is a program of its own file (not a sibling of this source) and/or
the pointer is an entry address for a non-LE consumer (a PROCEDURE- or FUNCTION-POINTER member of a descriptor group).
The refusal keeps the `_ENTRY_HOLE` head (the refusal map's `procedure-pointer` row matches it) and names both facts.
No burned program calls through such a pointer, so nothing is modelled: this pins the boundary, nothing is asserted
about counts.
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
