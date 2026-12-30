"""#12200: the COBOL, Db2 SQL and REXX `bitwise_ops` forms (none of the three relies on bitwise symbols), and the
lookalikes beside them. A call to a bit library routine (CEESI*, CBL_*, UTL_RAW) is no site: operator position only
(owner ruling 2026-12-28, #12170).

Each form runs through the real pipeline inside a minimal program. A count of 0 is a lookalike the rule must leave alone.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

WRAP = {
    "cobol": ("       IDENTIFICATION DIVISION.\n       PROCEDURE DIVISION.\n           ", "\n"),
    "db2_sql": ("", "\n"),
    "rexx": ("/* REXX */\n", "\n"),
}

CASES = [
    ("cobol", 0, "05 B-AND PIC X."),
    ("cobol", 0, "MOVE B-OR TO WS-X."),
    ("cobol", 0, "MOVE WS-X TO B-XOR."),
    ("cobol", 0, "MOVE B-AND(1:2) TO WS-X."),
    ("cobol", 0, "IF B-OR = 1 CONTINUE END-IF."),
    ("cobol", 1, "COMPUTE WS-C = WS-A B-SHIFT-L 2."),
    ("cobol", 2, "COMPUTE WS-C = WS-A B-AND (B-NOT WS-B)."),
    ("cobol", 0, 'CALL "CBL_NOT" USING WS-A BY VALUE 4.'),
    ("cobol", 0, "CALL 'CEESITST' USING WS-A WS-B FC WS-R."),
    ("cobol", 0, 'CALL "CBL_EXIT_PROC" USING WS-A.'),
    ("cobol", 0, 'DISPLAY "USE B-AND HERE".'),
    ("cobol", 0, "MOVE FUNCTION BIT-OF(WS-A) TO WS-B."),
    ("db2_sql", 1, "SET X = BITANDNOT(A, B);"),
    ("db2_sql", 0, "SET X = SYSIBMADM.UTL_RAW.BIT_AND(A, B);"),
    ("db2_sql", 0, "SET X = UTL_RAW.CAST_TO_RAW(A);"),
    ("db2_sql", 0, "SET X = A || B;"),
    ("rexx", 1, "call bitand a, b"),
    ("rexx", 1, "call bitxor(a, b)"),
    ("rexx", 1, "x = BitTst(mask, 3)"),
    ("rexx", 0, "call bitcheck a"),
    ("rexx", 0, "x = bitcomp(a, b)"),
    ("rexx", 0, "x = my.bitset(3)"),
    ("rexx", 0, "say 'call bitor now'"),
]


@pytest.mark.parametrize("lang,expected,code", CASES)
def test_bitwise_form(lang: str, expected: int, code: str) -> None:
    head, tail = WRAP[lang]
    source = head + code + tail
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=source
    )
    found = res["equations"].get("bitwise_ops", 0)
    assert found == expected, f"{found} hits, expected {expected}: {code}"
