"""CALL MVSWAIT (#5106, CardDemo's COBSWAIT): the det translator's LIBRARY entry and the routine's two models."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LE = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt" / "le" / "Mvswait.java"
TWIN = ROOT / "tests" / "equivalence" / "le" / "mvswait.c"


def test_mvswait_is_a_one_argument_runtime_library_call():
    from gitgalaxy.tools.cobol_to_java.det import gen as G

    assert G.LIBRARY["MVSWAIT"] == ("__PACKAGE__.cobolrt.le.Mvswait.call", 1)
    assert "MVSWAIT" not in G.LIBRARY_CLOCK and "MVSWAIT" not in G.LIBRARY_CHARSET


def test_the_java_model_returns_at_once_and_touches_no_storage():
    text = LE.read_text(encoding="utf-8")
    assert "oracle_assumptions.md A1" in text and "[rule RT-LE-MVSWAIT]" in text
    body = text[text.index("public static void call") :]
    assert "Thread.sleep" not in text and "storage()" not in body  # not slept, nothing written to the caller
    assert "length() < FULLWORD" in body and "UnsupportedOperationException" in body  # a short argument is refused


def test_the_c_twin_is_the_entry_the_oracle_links_and_returns_zero():
    text = TWIN.read_text(encoding="utf-8")
    body = text[text.index("int MVSWAIT(") :]
    assert re.search(r"return 0;\s*\}\s*$", body)  # R15 = 0, and nothing is written to the caller
    assert "delay[0] =" not in body and "*delay =" not in body


def test_both_twins_record_the_wait_value_as_a_compared_output():
    """#11193: the argument is a side channel the equivalence run compares, so a mutant of the wait value is seen."""
    c = TWIN.read_text(encoding="utf-8")
    j = LE.read_text(encoding="utf-8")
    assert "GGC_MVSWAIT_OUT" in c and '"%02X%02X%02X%02X\\n"' in c
    assert "gitgalaxy.mvswait.out" in j and "StandardOpenOption.APPEND" in j
    for harness, key in (("equivalence.py", "GGC_MVSWAIT_OUT"), ("equivalence_java.py", "gitgalaxy.mvswait.out")):
        text = (ROOT / "tests" / "tools" / harness).read_text(encoding="utf-8")
        assert key in text and 'MVSWAIT"] =' in text


def test_the_rule_is_registered():
    import json

    rules = json.loads((ROOT / "docs" / "language_status" / "cobolrt_rules.json").read_text(encoding="utf-8"))
    rows = [r for r in (rules["rules"] if isinstance(rules, dict) else rules) if r["id"] == "RT-LE-MVSWAIT"]
    assert len(rows) == 1 and rows[0]["site"] == "le/Mvswait.java:call" and rows[0]["register"] == ["A1"]
