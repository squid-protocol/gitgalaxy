"""#11114 (register L8, ASSUMED): a CALL to a sibling program that passes fewer USING items than the entry takes.

IBM (Enterprise COBOL for z/OS 6.4 Programming Guide, "Coding the LINKAGE SECTION"): the called program should name as many
items as the CALL passes; the address of a missing one is undefined. DBB epscsmrd.cbl's EPSCSMRI / EPSCSMRO call three
converter exits with one item where the exit names two, and each exit only tests the missing item's address against
NULL. The model: such an item is OMITTED (its address is NULL). Refused by name: a missing item the callee names, a BY
VALUE one, more items than the callee takes.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import test_det_epscsmrd_holes_5106 as h  # noqa: E402
import test_det_programs as tdp  # noqa: E402
import test_det_sibling_by_value_11114 as sv  # noqa: E402

_CALLER = ["WORKING-STORAGE SECTION.", "01 A1 PIC 9(4) COMP VALUE 7.", "01 A2 PIC X VALUE 'K'.", "01 N PIC 9(4).",
           *sv._LE_DATA]  # fmt: skip
_DATA = ["LINKAGE SECTION.", "01 P1 PIC 9(4) COMP.", "01 P2 PIC X.", "01 P3 PIC X."]
_GUARDED = ["IF ADDRESS OF P1 NOT EQUAL NULL", "   ADD 1 TO P1", "END-IF",
            "IF ADDRESS OF P2 NOT EQUAL NULL", "   DISPLAY 'second item passed'", "   MOVE 'Z' TO P2", "ELSE",
            "   DISPLAY 'second item omitted'", "END-IF", "GOBACK."]  # fmt: skip
_USING = " USING P1 P2"
_OUT = "second item omitted\n0008 K\nsecond item passed\n0009 Z\n"


def _progs(call="CALL 'SIB' USING A1", body=None, using=_USING, data=None) -> dict[str, list[str]]:
    main = [*sv._REGISTER, call, "MOVE A1 TO N", "DISPLAY N ' ' A2",
            "CALL 'SIB' USING A1 A2", "MOVE A1 TO N", "DISPLAY N ' ' A2", "STOP RUN."]  # fmt: skip
    return {"HNDL": h._le_program("HNDL", _CALLER, main),
            "SIB": h._le_program("SIB", data or _DATA, body or _GUARDED, using),
            "HAND": h._ptr_handler("HAND", 10)}  # fmt: skip


def _holes(call: str, body: list[str], using: str = _USING, data: list[str] | None = None) -> list[str]:
    return h._translated_program(_progs(call, body, using, data)).stats["holes"]


def test_a_short_call_the_callee_only_tests_translates():
    r = h._translated_program(_progs())
    assert [x.stats["holes"] for x in (r, *r.extra)] == [[], [], []]
    assert "= null;" in r.java


@pytest.mark.parametrize("call", ["CALL 'SIB' USING A1", "CALL 'SIB' USING BY CONTENT A1"])
def test_each_short_form_is_taken(call):
    assert _holes(call, _GUARDED) == []


def test_a_third_item_the_callee_does_not_name_is_omitted_too():
    holes = _holes("CALL 'SIB' USING A1", _GUARDED, " USING P1 P2 P3")
    assert holes == []


@pytest.mark.parametrize(
    ("call", "body", "using"),
    [
        # the callee names the missing item outside a NULL test: IBM leaves it undefined
        ("CALL 'SIB' USING A1", ["MOVE 'Z' TO P2", "GOBACK."], _USING),
        ("CALL 'SIB' USING A1", ["IF ADDRESS OF P2 NOT EQUAL NULL", "END-IF", "MOVE 'Z' TO P2", "GOBACK."], _USING),
        # more items than the callee takes
        ("CALL 'SIB' USING A1 A2 A2", _GUARDED, _USING),
    ],
)
def test_what_the_model_does_not_take_stays_refused_by_name(call, body, using):
    holes = _holes(call, body, using)
    # a sibling that does not fit one CALL takes no service, so the other CALL is refused with it
    assert holes and all("SIB" in x for x in holes) and "takes 2 USING items" in holes[0], holes


def test_a_missing_by_value_item_is_refused():
    holes = _holes("CALL 'SIB' USING A1", _GUARDED, " USING P1 BY VALUE P2")
    assert holes and all("SIB" in x for x in holes), holes


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_port_takes_the_null_branch_for_the_missing_item(tmp_path):
    r = h._translated_program(_progs())
    assert sv.run_port(r, tmp_path) == _OUT


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"),
                    reason="needs Docker (the GnuCOBOL oracle)")  # fmt: skip
def test_gnucobol_passes_a_missing_item_as_null(tmp_path):
    progs = _progs()
    progs["HNDL"] = [x for x in progs["HNDL"] if "CEEHDLR" not in x and "ENTRY" not in x]
    out = tdp._cobol("".join(h._fixed(p) for n, p in progs.items() if n != "HAND"), tmp_path)
    assert out[out.index("second") :] == _OUT, out
