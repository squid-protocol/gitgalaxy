"""#5106: DBB MortgageApplication epscsmrd's holes are refused by name and each maps to exactly one refusal_map entry.

The input class: LE condition handler registration (CEEHDLR static and dynamic CALL; a dynamic CEEHDLU is lowered, #11114), SET ... TO ENTRY,
ADDRESS OF a record with no storage of its own, GETMAIN without INITIMG, and the sibling-program CALL (still the generic
refusal: #4447 / #4404). A handler call is never a silent no-op: it translates to a Hole that names the service.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import support_matrix as sm  # noqa: E402

PKG = "t"


def _program(*stmts: str) -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. HNDL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 ROUTINE PROCEDURE-POINTER.", "01 TOKEN POINTER.", "01 FC PIC X(12).", "01 TOK PIC X(4).", "01 CND PIC X(12).", "01 PGM PIC X(8) VALUE 'CEEHDLR'.",
             "PROCEDURE DIVISION.", "MAIN-PARA.", *(f"    {s}" for s in stmts), "    STOP RUN."]  # fmt: skip
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _holes(src: str) -> list[str]:
    pytest.importorskip("tree_sitter_language_pack")
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t5106"))
    (tmp / "HNDL.cbl").write_text(src)
    project = tmp / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    return P.translate(tmp / "HNDL.cbl", [], "public class HndlService {\n}\n", PKG, None, project).stats["holes"]


@pytest.mark.parametrize("stmt", ["CALL PGM USING ROUTINE TOKEN FC", "CALL PGM USING ROUTINE FC"])
def test_a_dynamic_handler_call_through_a_written_item_is_refused_by_name(stmt):
    """#11114: an item something else writes (here a MOVE) may hold any name, so the CALL stays dynamic and refused."""
    holes = _holes(_program("MOVE 'CEEHDLR' TO PGM", stmt))
    assert len(holes) == 1 and "CEEHDLR:" in holes[0] and "not modelled" in holes[0], holes
    assert all(w in holes[0] for w in ("SET TO ENTRY", "NUMVAL guard", "literal CALL")), holes
    assert [e["id"] for e in sm.classify(holes[0].split(": ", 1)[1], sm.load_map())] == ["le-condition-handling"]


@pytest.mark.parametrize("service", ["CEE3SRP", "CEESGL"])
def test_a_dynamic_call_through_a_written_item_of_the_other_services_is_refused_by_name(service):
    src = _program(f"MOVE '{service}' TO PGM", "CALL PGM USING FC TOKEN").replace(
        "VALUE 'CEEHDLR'", f"VALUE '{service}'"
    )
    holes = _holes(src)
    assert len(holes) == 1 and f"{service}:" in holes[0] and "not modelled" in holes[0], holes
    assert [e["id"] for e in sm.classify(holes[0].split(": ", 1)[1], sm.load_map())] == ["le-condition-handling"]


def test_set_to_entry_of_no_handler_program_stays_a_named_hole():
    holes = _holes(_program("SET ROUTINE TO ENTRY 'EPSCSMRF'"))
    assert len(holes) == 1 and "SET TO ENTRY" in holes[0] and "EPSCSMRF" in holes[0], holes
    assert [e["id"] for e in sm.classify(holes[0].split(": ", 1)[1], sm.load_map())] == ["procedure-pointer"]


# #11114 (register L8, ASSUMED): a handler program of this source, SET TO ENTRY and registered, signalled, unregistered
_HANDLER = "01 A PIC X(12).|01 B PIC X(4).|01 C PIC S9(9) COMP-5.|01 D PIC X(12)."
_LE = ("SET ROUTINE TO ENTRY 'SIB'", "CALL 'CEEHDLR' USING ROUTINE TOK FC", "CALL 'CEESGL' USING CND OMITTED FC",
       "CALL 'CEEHDLU' USING ROUTINE FC")  # fmt: skip


def test_a_handler_registration_and_a_signal_translate_onto_the_le_model():
    r = _translated(_with_sibling(_LE, _HANDLER, " USING A B C D", "MOVE 10 TO C."))
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], (r.stats["holes"], r.extra[0].stats["holes"])
    for want in ("Ceecond.task().hdlr(", "Ceecond.task().sgl(", "Ceecond.task().hdlu(", "Ceecond.enter()",
                 "Ceecond.leave(", "Ceecond.handler(this::", "sibService.getObject().handleCall("):  # fmt: skip
        assert want in r.java, want


@pytest.mark.parametrize("usage", ["COMP-5", "COMP", "COMP-4", "BINARY", "COMPUTATIONAL", "COMPUTATIONAL-4"])
def test_a_handler_result_code_of_any_4_byte_binary_usage_is_accepted(usage):
    r = _translated(_with_sibling(_LE, _HANDLER.replace("COMP-5", usage), " USING A B C D", "MOVE 10 TO C."))
    assert r.stats["holes"] == [], r.stats["holes"]
    big = "false" if usage == "COMP-5" and "ZOS_COMP5=true" not in r.extra[0].stats["profile_fingerprint"] else "true"
    assert f"Ceecond.handler(this::leHandlerSibCall, {big})" in r.java


@pytest.mark.parametrize("result", ["PIC S9(9)", "PIC S9(7) COMP-3", "PIC S9(4) BINARY", "PIC X(4)"])
def test_a_handler_result_code_that_is_no_4_byte_binary_item_is_refused(result):
    linkage = _HANDLER.replace("PIC S9(9) COMP-5", result)
    assert _translated(_with_sibling(_LE, linkage, " USING A B C D")).stats["holes"]


@pytest.mark.parametrize(
    ("stmts", "linkage", "fragment"),
    [
        (("SET ROUTINE TO ENTRY 'SIB'", "CALL 'CEEHDLR' USING ROUTINE TOKEN FC"), _HANDLER, "token TOKEN is not"),
        (("CALL 'CEESGL' USING CND TOK FC",), _HANDLER, "q_data"),
        (("CALL 'CEEHDLU' USING ROUTINE FC RETURNING FC",), _HANDLER, "RETURNING"),
        (_LE, _HANDLER.replace("PIC S9(9) COMP-5", "PIC S9(7) COMP-3"), "result code is"),  # 4 bytes, not binary
        (_LE, "01 A PIC X(12).|01 B POINTER.|01 C PIC S9(9) COMP-5.|01 D PIC X(12).", "LE handler"),
        ((*_LE, "SET ROUTINE TO NULL"), _HANDLER, "used outside SET TO ENTRY"),
    ],
)
def test_what_the_le_model_does_not_cover_stays_refused_by_name(stmts, linkage, fragment):
    holes = _translated(_with_sibling(stmts, linkage, " USING A B C D")).stats["holes"]
    assert holes, stmts
    if fragment is not None:
        assert any(fragment in h for h in holes), holes


def _two_programs(*stmts: str, sibling: str = "SIB", nested: bool = False) -> str:
    """HNDL CALLing `sibling`, a program of the same source (batch-compiled after it, or nested in it)."""
    own = _program(*stmts).splitlines()
    sib = [
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {sibling}.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        "01 W PIC X.",
        "PROCEDURE DIVISION.",
        "    GOBACK.",
        f"END PROGRAM {sibling}.",
    ]
    sib = [" " * 7 + ln for ln in sib]
    tail = [" " * 7 + "END PROGRAM HNDL."]
    return "\n".join([*own[:-1], *sib, own[-1], *tail] if nested else [*own, *tail, *sib]) + "\n"


@pytest.mark.parametrize(
    "stmt",
    [
        "CALL 'SIB' USING FC",
        "CALL 'SIB' USING FC OMITTED",
        "CALL 'SIB' USING FC RETURNING FC",
        "CALL PGM USING FC",
    ],
)
@pytest.mark.parametrize("nested", [False, True])
def test_a_call_to_a_sibling_program_is_refused_by_name_not_as_an_unknown_program(stmt, nested):
    src = _two_programs(stmt, nested=nested).replace("VALUE 'CEEHDLR'", "VALUE 'SIB'")
    holes = _holes(src)
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes
    assert [e["id"] for e in sm.classify(holes[0].split(": ", 1)[1], sm.load_map())] == ["multi-program-call"]


def test_a_call_to_a_program_of_no_source_is_still_the_generic_refusal():
    holes = _holes(_two_programs("CALL 'ELSEWHR' USING FC"))
    assert len(holes) == 1 and "sibling" not in holes[0] and "CALL ELSEWHR" in holes[0], holes


def test_a_one_program_source_has_no_sibling():
    holes = _holes(_program("CALL 'SIB' USING FC"))
    assert len(holes) == 1 and "sibling" not in holes[0], holes


def test_the_siblings_translate_on_their_own_and_do_not_see_the_caller():
    pytest.importorskip("tree_sitter_language_pack")
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t5106s"))
    (tmp / "HNDL.cbl").write_text(_two_programs("CALL 'SIB' USING FC"))
    project = tmp / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    r = P.translate(tmp / "HNDL.cbl", [], "public class SibService {\n}\n", PKG, None, project, unit="SIB")
    assert r.stats["holes"] == []  # SIB calls nothing: its own sibling set is HNDL, never a hole


@pytest.mark.parametrize(
    ("text", "owner"),
    [
        ("CALL CALL CEEHDLR", "le-condition-handling"),  # the committed report's text before the named refusal
        ("CALL CEEHDLU: unregistering an LE user condition handler is not modelled (x)", "le-condition-handling"),
        ("CALL CALL EPSCSMRI", "multi-program-call"),
        ("HOLE SET TO ENTRY: procedure / function pointers are not modelled", "procedure-pointer"),
        ("SET-POINTER ADDRESS OF ERROR-RESPONSE: not a LINKAGE 01 record (not modelled)", "address-of-record"),
        ("SET-ADDRESS ADDRESS OF ZF-DATA: a subordinate item is an offset into its record, not a LINKAGE 01 record "
         "(needs a Storage window; not modelled)", "address-of-record"),
        ("EXEC EXEC CICS: GETMAIN without INITIMG: IBM gives acquired storage no default contents", "getmain-initimg"),
        ("EXEC EXEC CICS: EXEC CICS SOAPFAULT CREATE not modelled (web services (SOAP / WS-Addressing) are not "
         "modelled)", "soap"),
        ("EXEC EXEC CICS: EXEC CICS GETMAIN not modelled", "getmain-freemain"),
    ],
)  # fmt: skip
def test_each_epscsmrd_hole_text_maps_to_exactly_one_entry(text, owner):
    assert [e["id"] for e in sm.classify(text, sm.load_map())] == [owner]


def test_every_new_entry_has_an_owner():
    entries = {e["id"]: e for e in sm.load_map()["entries"]}
    for key in ("address-of-record", "getmain-initimg", "le-condition-handling"):
        assert entries[key].get("issue"), key


def _with_sibling(call: str | tuple, linkage: str = "", using: str = "", body: str = "GOBACK.") -> str:
    """HNDL running `call` (or each of a tuple), then a batch-compiled sibling SIB with the given LINKAGE items, USING
    and body."""
    own = _program(*((call,) if isinstance(call, str) else call)).splitlines()
    sib = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. SIB.", "DATA DIVISION.", "WORKING-STORAGE SECTION.", "01 W PIC X."]
    if linkage:
        sib += ["LINKAGE SECTION.", *linkage.split("|")]
    sib += [f"PROCEDURE DIVISION{using}.", f"    {body}", "END PROGRAM SIB."]
    return "\n".join([*own, " " * 7 + "END PROGRAM HNDL.", *(" " * 7 + ln for ln in sib)]) + "\n"


def _translated(src: str):
    pytest.importorskip("tree_sitter_language_pack")
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t5106x"))
    (tmp / "HNDL.cbl").write_text(src)
    project = tmp / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    return P.translate(tmp / "HNDL.cbl", [], "public class HndlService {\n}\n", PKG, None, project)


@pytest.mark.parametrize(
    ("call", "linkage", "using", "params"),
    [
        ("CALL 'SIB'", "", "", 0),
        ("CALL 'SIB' USING FC", "01 L PIC X(8).", " USING L", 1),
        ("CALL 'SIB' USING FC FC", "01 L PIC X(8).|01 M PIC X(4).", " USING L M", 2),
        ("CALL PGM USING FC", "01 L PIC X(8).", " USING L", 1),
    ],
)
def test_a_call_to_a_sibling_program_resolves_to_a_service_of_its_own(call, linkage, using, params):
    src = _with_sibling(call, linkage, using)
    if call.startswith("CALL PGM"):
        src = src.replace("VALUE 'CEEHDLR'", "VALUE 'SIB'")
    r = _translated(src)
    assert r.stats["holes"] == [], r.stats["holes"]
    assert [x.service for x in r.extra] == ["SibService"]
    sib = r.extra[0]
    assert f"public int handleCall({', '.join(f'CobolRef<byte[]> arg{k + 1}' for k in range(params))})" in sib.java
    assert "private final ObjectProvider<SibService> sibService" in r.java
    assert "sibService.getObject().handleCall(" in r.java
    assert r.stats["callees"] == ["SIB"]


@pytest.mark.parametrize(
    ("linkage", "using"),
    [
        ("01 L PIC X(8).", " USING BY VALUE L"),
        ("01 L PIC X(8).", " USING BY CONTENT L"),
        ("01 L PIC X(8).", " USING L RETURNING L"),  # RETURNING takes a number
        ("01 L PIC X(8).|01 R PIC 9(11).", " USING L RETURNING R"),  # more than the entry's int
        ("01 L PIC X(8).|01 R PIC 9(4)V9.", " USING L RETURNING R"),  # not a whole number
        ("01 L.|   05 A USAGE INDEX.", " USING L"),  # (#11114: a fixed OCCURS, POINTER or REDEFINES is bytes)
        ("01 L.|   05 A COMP-2.", " USING L"),
        ("01 L PIC X(40).", " USING L"),  # longer than the caller's FC: it would read past FC's end
    ],
)
def test_a_sibling_whose_entry_is_not_a_plain_record_stays_refused_by_name(linkage, using):
    holes = _translated(_with_sibling("CALL 'SIB' USING FC", linkage, using)).stats["holes"]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


@pytest.mark.parametrize(
    ("linkage", "using", "sizes"),
    [
        ("01 L.|   05 A PIC X(4).|   05 B PIC 9(4) COMP.|   05 C PIC S9(5) COMP-3.", " USING L", 1),  # a group
        ("01 L PIC 9(4) COMP.", " USING L", 1),  # a number: its bytes, never its text
        ("01 L PIC X(12).", " USING L", 1),
    ],
)
def test_a_group_or_a_number_crosses_as_its_bytes(linkage, using, sizes):
    r = _translated(_with_sibling("CALL 'SIB' USING FC", linkage, using))
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == []
    assert "CobolRef<byte[]> arg1" in r.extra[0].java and ".storage().bytes" in r.extra[0].java
    assert "CobolRef<byte[]> " in r.java and "Arrays.copyOfRange(" in r.java and "System.arraycopy(" in r.java


def test_an_omitted_item_the_sibling_never_names_is_a_null_reference():
    src = _with_sibling("CALL 'SIB' USING FC OMITTED", "01 L PIC X(8).|01 M PIC X(4).", " USING L M")
    src = src.replace("    GOBACK.\n       END PROGRAM SIB", "    MOVE 'A' TO L.\n       END PROGRAM SIB")
    r = _translated(src)
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], (r.stats["holes"], r.extra[0].stats["holes"])
    assert "= null;" in r.java and "if (arg2 != null)" in r.extra[0].java


def test_an_omitted_item_the_sibling_names_stays_refused():
    # IBM leaves a reference to an omitted parameter undefined (S0C4): it is refused, not run on invented storage
    src = _with_sibling("CALL 'SIB' USING FC OMITTED", "01 L PIC X(8).|01 M PIC X(4).", " USING L M", "MOVE 'A' TO M.")
    holes = _translated(src).stats["holes"]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def test_returning_is_the_sibling_s_item_not_return_code():
    src = _with_sibling("CALL 'SIB' USING FC RETURNING RC9", "01 L PIC X(8).|01 R PIC S9(9) COMP.",
                        " USING L RETURNING R", "MOVE 7 TO R.")  # fmt: skip
    src = src.replace("01 FC PIC X(12).", "01 FC PIC X(12).\n       01 RC9 PIC S9(9) COMP.")
    r = _translated(src)
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == []
    store = re.search(r"Cobol\.store\((\w+), BigDecimal\.valueOf\(rc\d+\)", r.java)
    plain = _translated(_with_sibling("CALL 'SIB' USING FC", "01 L PIC X(8).", " USING L"))
    assert store and store.group(1) != re.search(r"Cobol\.store\((\w+), BigDecimal\.valueOf\(rc", plain.java).group(1)
    assert "return Cobol.num(" in r.extra[0].java


@pytest.mark.parametrize(
    ("call", "using"),
    [
        ("CALL 'SIB' USING FC RETURNING FC", " USING L"),  # a RETURNING the sibling has none for
        ("CALL 'SIB' USING FC", " USING L RETURNING R"),  # a sibling that returns an item, a CALL that takes none
    ],
)
def test_returning_must_match_on_both_sides(call, using):
    holes = _translated(_with_sibling(call, "01 L PIC X(8).|01 R PIC S9(9) COMP.", using)).stats["holes"]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def test_a_cics_caller_resolves_its_sibling_and_a_cics_sibling_does_not():
    cics = _with_sibling("CALL 'SIB' USING FC", "01 L PIC X(8).", " USING L")
    cics = cics.replace("    STOP RUN.", "    EXEC CICS RETURN END-EXEC.")
    r = _translated(cics)
    assert [x.service for x in r.extra] == ["SibService"] and "sibService.getObject().handleCall(" in r.java
    sib = _with_sibling("CALL 'SIB' USING FC", "01 L PIC X(8).", " USING L", "EXEC CICS RETURN END-EXEC.")
    holes = _translated(sib).stats["holes"]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def test_a_call_passing_another_number_of_items_than_the_sibling_takes_stays_refused():
    r = _translated(_with_sibling("CALL 'SIB' USING FC FC", "01 L PIC X(8).", " USING L"))
    assert r.extra == [] and len(r.stats["holes"]) == 1 and "sibling program" in r.stats["holes"][0]


def test_a_sibling_calling_back_into_the_caller_is_refused_not_looped():
    r = _translated(_with_sibling("CALL 'SIB'", body="CALL 'HNDL'."))
    assert [x.service for x in r.extra] == ["SibService"]  # HNDL -> SIB resolves ...
    holes = r.extra[0].stats["holes"]
    assert len(holes) == 1 and "HNDL: a sibling program of this source" in holes[0], holes  # ... SIB -> HNDL does not


def test_a_sibling_hole_is_reported_on_the_sibling_not_lost():
    r = _translated(_with_sibling("CALL 'SIB'", body="CALL 'DSNTIAR' USING W W."))
    assert r.stats["holes"] == []
    assert len(r.extra[0].stats["holes"]) == 1 and "DSNTIAR" in r.extra[0].stats["holes"][0]


def _writebacks(r) -> int:
    """The copies a CALL writes back into the caller's item (BY REFERENCE only)."""
    return len(re.findall(r"System\.arraycopy\(arg\d+\.get\(\)", r.java))


@pytest.mark.parametrize("linkage", ["01 L PIC X(8).", "01 L.|   05 A PIC X(4).|   05 B PIC 9(4) COMP."])
def test_by_content_hands_the_sibling_a_copy_that_is_never_written_back(linkage):
    by_content = _translated(_with_sibling("CALL 'SIB' USING BY CONTENT FC", linkage, " USING L", "MOVE 'A' TO L."))
    by_ref = _translated(_with_sibling("CALL 'SIB' USING BY REFERENCE FC", linkage, " USING L", "MOVE 'A' TO L."))
    for r in (by_content, by_ref):
        assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], r.stats["holes"]
        assert "Arrays.copyOfRange(" in r.java
    assert _writebacks(by_ref) == 1 and _writebacks(by_content) == 0


def test_by_content_and_by_reference_mix_and_omitted_keeps_its_rule():
    src = _with_sibling("CALL 'SIB' USING BY CONTENT FC BY REFERENCE FC OMITTED", "01 L PIC X(8).|01 M PIC X(8).|01 N PIC X.",
                        " USING L M N")  # fmt: skip
    r = _translated(src)
    assert r.stats["holes"] == [] and _writebacks(r) == 1 and "= null;" in r.java


@pytest.mark.parametrize("arg", ["'ABCDEFGH'", "12345678", "FC(1:4)"])
def test_by_content_of_a_literal_or_a_reference_modified_item_stays_refused(arg):
    holes = _translated(_with_sibling(f"CALL 'SIB' USING BY CONTENT {arg}", "01 L PIC X(4).", " USING L")).stats[
        "holes"
    ]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def test_by_content_to_an_estate_program_is_still_refused():
    holes = _translated(_program("CALL 'ELSEWHR' USING BY CONTENT FC")).stats["holes"]
    assert len(holes) == 1 and "CALL ELSEWHR" in holes[0], holes


# DBB epscsmrd's EPSCSMRX: `IF ADDRESS OF item NOT EQUAL NULL` guards each write to a USING item, and the caller passes
# OMITTED for two of them. IBM sets the address of an OMITTED item to NULL, so the test is the only reference allowed.
_OMIT_LINKAGE = "01 L PIC X(8).|01 M PIC X(4)."


@pytest.mark.parametrize(
    "body, passed",
    [
        ("IF ADDRESS OF M NOT EQUAL NULL MOVE 'A' TO M END-IF GOBACK.", True),
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO M END-IF GOBACK.", True),
        ("IF ADDRESS OF M IS NOT EQUAL TO NULL MOVE 'A' TO M END-IF GOBACK.", True),
        ("IF ADDRESS OF M NOT = NULL IF L = 'X' MOVE 'A' TO M END-IF END-IF GOBACK.", True),
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO M ELSE MOVE 'B' TO L END-IF GOBACK.", True),
        ("IF ADDRESS OF M = NULL MOVE 'B' TO L END-IF GOBACK.", True),
        # a reference the test does not guard: still undefined on IBM, so refused
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO L ELSE MOVE 'A' TO M END-IF GOBACK.", False),
        ("IF ADDRESS OF M = NULL MOVE 'A' TO M END-IF GOBACK.", False),
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO M END-IF MOVE 'A' TO M GOBACK.", False),
        ("IF ADDRESS OF M NOT = NULL OR L = 'X' MOVE 'A' TO M END-IF GOBACK.", False),
        ("IF ADDRESS OF L NOT = NULL MOVE 'A' TO M END-IF GOBACK.", False),
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO M. MOVE 'A' TO M. GOBACK.", False),
    ],
)
def test_an_omitted_item_is_named_only_by_its_address_test_and_the_branch_it_guards(body, passed):
    body = re.sub(r" (?=(?:IF|MOVE|ELSE|END-IF|GOBACK)\b)", "\n       ", body)  # one statement a line, as source is
    src = _with_sibling("CALL 'SIB' USING FC OMITTED", _OMIT_LINKAGE, " USING L M", body)
    r = _translated(src)
    if passed:
        assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], (r.stats["holes"], r.extra[0].stats["holes"])
        assert (
            "present[1]" in r.extra[0].java
            and "present = new boolean[] {arg1 != null, arg2 != null}" in r.extra[0].java
        )
    else:
        assert len(r.stats["holes"]) == 1 and "SIB: a sibling program of this source" in r.stats["holes"][0]


def test_a_sibling_that_tests_an_item_the_caller_passes_keeps_the_ordinary_entry():
    # nothing tests an address: no `present` field, so a sibling without the idiom is byte-for-byte what it was
    r = _translated(_with_sibling("CALL 'SIB' USING FC", "01 L PIC X(8).", " USING L"))
    assert "present" not in r.extra[0].java


def test_address_of_outside_a_sibling_s_using_items_is_still_refused_by_name():
    holes = _translated(_program("IF ADDRESS OF FC NOT EQUAL NULL MOVE 'A' TO FC END-IF")).stats["holes"]
    assert any("condition: ADDRESS OF" in h for h in holes), holes


# DBB epscsmrd's handler program EPSCSMRF, reduced: LE calls it with the condition token, the registered TOKEN pointer,
# a RESULT code and a NEW-CONDITION, and it reads the condition's message text with CEEMGET (a stand-in, L8).
_HANDLER_HEAD = [
    "IDENTIFICATION DIVISION.", "PROGRAM-ID. HNDL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.", "01 MSG-PART PIC X(80).",
    "01 MSG-PTR PIC S9(9) COMP.", "01 FC PIC X(12).", "LINKAGE SECTION.", "01 TOKEN POINTER.",
    "01 RESULT PIC S9(9) BINARY.", "   88 RESUME VALUE 10.", "01 CURRENT-CONDITION PIC X(12).", "01 NEW-CONDITION PIC X(12).",
    "01 ERROR-RESPONSE.", "   05 ERROR-OCCURRED PIC X.", "PROCEDURE DIVISION USING CURRENT-CONDITION TOKEN RESULT NEW-CONDITION.",
    "MAIN-PARA.",
]  # fmt: skip


def _handler(*stmts: str) -> str:
    lines = [*_HANDLER_HEAD, *(f"    {s}" for s in stmts), "    GOBACK."]
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _ids(holes: list[str]) -> list[list[str]]:
    return [[e["id"] for e in sm.classify(h.split(": ", 1)[1] if ": " in h else h, sm.load_map())] for h in holes]


def test_the_handler_s_resume_result_translates_and_owns_no_hole():
    assert _holes(_handler("MOVE 'Y' TO ERROR-OCCURRED", "SET RESUME TO TRUE")) == []


def test_the_handler_program_s_shape_translates_whole():
    holes = _holes(
        _handler(
            "SET ADDRESS OF ERROR-RESPONSE TO TOKEN",
            "CALL 'CEEMGET' USING CURRENT-CONDITION MSG-PART MSG-PTR FC",
            "MOVE 'Y' TO ERROR-OCCURRED",
            "SET RESUME TO TRUE",
        )
    )
    assert holes == [], holes


@pytest.mark.parametrize("service", ["CEESGL"])  # CEE3SRP / CEEMRCE: test_le_resume_cursor_11114
def test_every_condition_service_a_handler_calls_is_a_named_refusal(service):
    holes = _holes(_handler(f"CALL '{service}' USING CURRENT-CONDITION FC"))
    assert len(holes) == 1 and f"{service}:" in holes[0] and "not modelled" in holes[0], holes
    assert _ids(holes) == [["le-condition-handling"]], holes


@pytest.mark.parametrize("call", ["CALL 'SIB' USING FC", "CALL PGM USING FC"])
def test_a_sibling_refused_for_its_own_reason_maps_to_the_entry_owning_that_reason(call):
    src = _with_sibling(call, "01 L PIC X(8).|01 N PIC N(4).", " USING L")
    if call.startswith("CALL PGM"):
        src = src.replace("VALUE 'CEEHDLR'", "VALUE 'SIB'")
    holes = _translated(src).stats["holes"]
    assert len(holes) == 1 and "SIB: no service of its own, its translation is refused: " in holes[0], holes
    assert "a sibling program of this source" not in holes[0]
    assert [e["id"] for e in sm.classify(holes[0].split(": ", 1)[1], sm.load_map())] == ["national-text"]


@pytest.mark.parametrize(
    ("text", "owner"),
    [
        ("CALL EPSCSMRI: no service of its own, its translation is refused: epscsmrd.cbl:1266: the PICTURE N (a "
         "national / DBCS item) is not modelled (national / DBCS data, #4664)", "national-text"),
        ("CALL EPSCSMRY: no service of its own, its translation is refused: LE recovery point: SERVICE LABEL "
         "(line 3332): the resume point after CEE3SRP, not BLL addressing: not modelled", "le-recovery-point"),
        ("CALL EPSCSMRX: a sibling program of this source (translated on its own)", "multi-program-call"),
        ("CALL CALL EPSCSMRX", "multi-program-call"),
    ],
)  # fmt: skip
def test_a_refused_sibling_call_text_maps_to_exactly_one_entry(text, owner):
    assert [e["id"] for e in sm.classify(text, sm.load_map())] == [owner]


@pytest.mark.slow(reason="#11114: translates epscsmrd and every sibling program of its source")
def test_the_real_epscsmrd_resolves_every_sibling_call():
    """DBB epscsmrd.cbl itself (the only burned multi-program source): every CALL of a sibling program of the source
    reaches a service of its own (#11114; a sibling may still hold holes of its own)."""
    import os

    pytest.importorskip("tree_sitter_language_pack")
    root = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    src = root / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    project = Path(tempfile.mkdtemp(prefix="t5106r")) / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    holes = P.translate(src, [], "public class EpscsmrdService {\n}\n", PKG, None, project).stats["holes"]
    # #11114 (register X86): EPSCSMRI's one PIC N item is modelled, so every sibling has a service of its own
    assert not [h for h in holes if "no service of its own" in h or "a sibling program of this source" in h], holes


def _real_epscsmrd(unit: str | None = None) -> list[str]:
    """The holes of DBB epscsmrd.cbl translated as `unit` (None: the main program EPSCSMRD)."""
    import os

    pytest.importorskip("tree_sitter_language_pack")
    root = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    src = root / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    project = Path(tempfile.mkdtemp(prefix="t5106u")) / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    r = P.translate(
        src, [], "public class EpscsmrdService {\n}\n", PKG, None, project, **({"unit": unit} if unit else {})
    )
    return r.stats["holes"]


@pytest.mark.slow(reason="#11114: translates epscsmrd and every sibling program of its source")
def test_the_real_epscsmrd_registration_translates_on_the_batch_lane():
    """The main program: SET TO ENTRY (line 304), SET TOKEN TO ADDRESS OF a LOCAL-STORAGE record (305), CEEHDLR with
    that POINTER (306) and CEEHDLU (310) translate onto the L8 model (#11114, ASSUMED)."""
    holes = _real_epscsmrd()
    assert not [h for h in holes if re.search(r"CEEHDL[RU]|SET TO ENTRY|SET-POINTER", h)], holes


def test_the_real_epscsmrd_handler_program_translates_whole():
    """EPSCSMRF translated as its own unit: CEEMGET at lines 406 and 422 (#11114, a stand-in message, ASSUMED), SET
    ADDRESS OF ... TO TOKEN and SET RESUME TO TRUE all translate. CEE3SRP / CEENCOD (EPSCSMRI, EPSCSMRO) are in other
    units."""
    assert _real_epscsmrd("EPSCSMRF") == []


@pytest.mark.slow(reason="#11114: translates epscsmrd and every sibling program of its source")
def test_the_real_epscsmrd_soapfault_hole_is_owned_by_soap_only():
    """The CICS lane (a stub with `runTask(CicsTask)`, as the forge's has) on DBB epscsmrd.cbl: SEND-SOAP-FAULT's
    `EXEC CICS SOAPFAULT CREATE CLIENT FAULTSTRING ...` (line 276) is now modelled (register X84, ASSUMED, #6492),
    so epscsmrd has no SOAPFAULT hole."""
    import os

    pytest.importorskip("tree_sitter_language_pack")
    root = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    src = root / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    project = Path(tempfile.mkdtemp(prefix="t5106s")) / "project"
    vsam = project / "src/main/java/com/x/entity/vsam"
    vsam.mkdir(parents=True)
    (vsam / "CobolRecords.java").write_text("package com.x.entity.vsam; public class CobolRecords {}\n")
    stub = (
        "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class EpscsmrdService {\n"
        "    public void runTask(CicsTask task) {}\n}\n"
    )
    holes = P.translate(src, [], stub, "com.x", {}, project).stats["holes"]
    soap = [h for h in holes if "SOAPFAULT" in h]
    assert soap == [], holes
    # #11114: ... and the handler registration (304-306) and CEEHDLU (310) translate in this, its real, lane
    assert not [h for h in holes if re.search(r"CEEHDL[RU]|SET TO ENTRY|SET-POINTER|ADDRESS OF", h)], holes


# ---- #8062 (register L8): CEENCOD is a library stand-in (le/Ceencod.java, le/ceencod.c) and is no longer refused -----
_NCOD_ITEMS = (
    "SEV PIC S9(4) BINARY",
    "MSGNO PIC S9(4) BINARY",
    "KASE PIC S9(4) BINARY",
    "SEV2 PIC S9(4) BINARY",
    "CNTRL PIC S9(4) BINARY",
    "FACID PIC X(3)",
    "ISINFO PIC S9(9) BINARY",
    "NEW-CONDITION PIC X(12)",
    "FC PIC X(12)",
)


def _ncod(replaced: dict[str, str] | None = None, call: tuple[str, ...] = ()):
    """The CEENCOD program, with the declaration of each item named in `replaced` swapped for the text given."""
    decls = [(replaced or {}).get(d.split()[0], f"01 {d}.") for d in _NCOD_ITEMS]
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. HNDL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 WS-PGM PIC X(8).", *decls, "PROCEDURE DIVISION.", "MAIN-PARA.", *(call or ("    CALL 'CEENCOD'",)),
             "        USING SEV MSGNO KASE SEV2 CNTRL FACID", "        ISINFO NEW-CONDITION FC",
             "    STOP RUN."]  # fmt: skip
    return _translated("\n".join(" " * 7 + ln for ln in lines) + "\n")


@pytest.mark.parametrize("usage", ["BINARY", "COMP", "COMP-4", "COMPUTATIONAL"])
def test_ceencod_translates_to_the_library_stand_in_and_owns_no_hole(usage):
    res = _ncod({"MSGNO": f"01 MSGNO PIC S9(4) {usage}."})
    assert res.stats["holes"] == []
    assert "cobolrt.le.Ceencod.call(" in res.java and ", CS);" in res.java


# the stand-ins read bytes big-endian, so an argument held in the oracle's own order would read byte-swapped
@pytest.mark.parametrize("name", ["SEV", "MSGNO", "KASE", "SEV2", "CNTRL", "ISINFO"])
@pytest.mark.parametrize(
    "decl",
    [
        "01 {n} PIC S9({d}) COMP-5.",
        "01 {n} PIC 9({d}) COMP-5.",
        "01 {n} COMP-5. 05 PART PIC S9({d}).",
        "01 {n} USAGE INDEX.",
        "01 {n}. 05 PART USAGE INDEX.",
        "01 {n} BINARY-SHORT.",
    ],
)
def test_a_ceencod_binary_argument_in_native_order_is_refused_by_name(name, decl):
    holes = _ncod({name: decl.format(n=name, d=9 if name == "ISINFO" else 4)}).stats["holes"]
    assert len(holes) == 1 and f"CALL CEENCOD: {name} holds " in holes[0], holes
    assert _ids(holes) == [["le-condition-handling"]]


@pytest.mark.parametrize(
    "replaced",
    [
        {"NEW-CONDITION": "01 NEW-CONDITION COMP-5. 05 PART PIC S9(9)."},
        {"MSGNO": "01 NATIVE PIC S9(4) COMP-5.\n       01 MSGNO REDEFINES NATIVE PIC S9(4) BINARY."},
        {"MSGNO": "01 MSGNO. 05 PART PIC S9(4) COMP-5."},
    ],
)
def test_ceencod_refuses_native_bytes_reached_through_a_token_group_or_overlay(replaced):
    holes = _ncod(replaced).stats["holes"]
    assert len(holes) == 1 and "COMP-5" in holes[0], holes


def test_a_dynamic_call_to_ceencod_refuses_a_native_order_argument_too():
    call = ("    MOVE 'CEENCOD' TO WS-PGM", "    CALL WS-PGM")
    assert _ncod(call=call).stats["holes"] == []
    holes = _ncod({"MSGNO": "01 MSGNO PIC S9(4) COMP-5."}, call).stats["holes"]
    assert any("CALL CEENCOD: MSGNO holds " in h for h in holes), holes


def _le_programs(usage: str = "COMP-5", last: int = 21) -> dict[str, list[str]]:
    """#11114: HNDL registers HAND (RESUME, 10) and PERCO (PERCOLATE, 20) and signals a user condition: unhandled, the
    duplicate registration, LIFO dispatch through both, CEEHDLU twice and the percolation after it, then PREV (`last`,
    21: to the frame before) registered over PERCO. `usage` is the handlers' result_code."""

    def prog(name, ws, proc, using=""):
        return ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}.", "DATA DIVISION.", *ws, f"PROCEDURE DIVISION{using}.",
                *(f"    {s}" for x in proc for s in x.split("\n")), f"END PROGRAM {name}."]  # fmt: skip

    def handler(name, rc):
        ws = ["WORKING-STORAGE SECTION.", "01 H-SEV PIC 9(4).", "LINKAGE SECTION.", "01 A.", "   05 A-SEV PIC 9(4) COMP.",
              "   05 FILLER PIC X(10).", "01 B PIC X(4).", f"01 C PIC S9(9) {usage}.", "01 D PIC X(12)."]  # fmt: skip
        body = ["MOVE A-SEV TO H-SEV", f"DISPLAY '{name} tok=' B ' sev=' H-SEV", f"MOVE {rc} TO C", "GOBACK."]
        return prog(name, ws, body, " USING A B C D")

    def show(t):
        return f"MOVE FC-SEV TO W-SEV\nMOVE FC-MSG TO W-MSG\nDISPLAY '{t} ' W-SEV ',' W-MSG"

    sgl = "CALL 'CEESGL' USING CND OMITTED FC"
    ws = ["WORKING-STORAGE SECTION.", "01 ROUTINE PROCEDURE-POINTER.", "01 PERC PROCEDURE-POINTER.",
          "01 PREVIOUS PROCEDURE-POINTER.", "01 TOK PIC X(4) VALUE 'ABCD'.", "01 FC.", "   05 FC-SEV PIC 9(4) COMP.", "   05 FC-MSG PIC 9(4) COMP.",
          "   05 FILLER PIC X(8).", "01 CND PIC X(12).", "01 W-SEV PIC 9(4).", "01 W-MSG PIC 9(4)."]  # fmt: skip
    body = ["MOVE LOW-VALUES TO CND", "MOVE X'03' TO CND(2:1)", "MOVE X'1B' TO CND(5:1)", "MOVE 'USR' TO CND(6:3)",
            sgl, show("unhandled"), "SET ROUTINE TO ENTRY 'HAND'", "CALL 'CEEHDLR' USING ROUTINE TOK FC", show("reg"),
            "CALL 'CEEHDLR' USING ROUTINE TOK FC", show("dup"), sgl, show("resumed"),
            "SET PERC TO ENTRY 'PERCO'", "CALL 'CEEHDLR' USING PERC OMITTED FC", show("reg2"), sgl, show("lifo"),
            "CALL 'CEEHDLU' USING ROUTINE FC", show("unreg"), "CALL 'CEEHDLU' USING ROUTINE FC", show("unreg2"),
            sgl, show("percolated"), "SET PREVIOUS TO ENTRY 'PREV'",
            "CALL 'CEEHDLR' USING PREVIOUS OMITTED FC", sgl, show("previous"), "STOP RUN."]  # fmt: skip
    handlers = {"HAND": handler("HAND", 10), "PERCO": handler("PERCO", 20), "PREV": handler("PREV", last)}
    return {"HNDL": prog("HNDL", ws, body), **handlers}


def _fixed(lines: list[str]) -> str:
    return "".join(" " * 7 + ln + "\n" for ln in lines)


@pytest.mark.slow(
    reason="#11114: GnuCOBOL with the L8 C model in docker, then four det ports compiled and run on a JDK"
)
@pytest.mark.parametrize(
    ("usage", "zos_comp5", "last"),
    [
        ("COMP-5", False, 21),  # the handler's COMP-5 result little-endian, and as z/OS holds it
        ("COMP-5", None, 21),
        ("BINARY", False, 21),  # big-endian whatever the COMP-5 order
        ("BINARY", None, 21),
        ("BINARY", None, 99),  # no code of Table 40: both refuse it with the same text
    ],
)
def test_the_det_port_dispatches_le_conditions_as_the_l8_model_does_on_the_oracle(usage, zos_comp5, last):
    """Register L8 (ASSUMED, IBM's text): the det port's Ceecond against GnuCOBOL linked with ceecond.c / ggframes.c on
    the same three programs: every feedback code and every handler run, in order."""
    import os
    import shutil
    import subprocess

    pytest.importorskip("tree_sitter_language_pack")
    import test_det_programs as tdp

    jdk = tdp._java()
    if jdk is None or not shutil.which("docker"):
        pytest.skip("needs a JDK 17 and docker")
    if subprocess.run(["docker", "image", "inspect", tdp.IMAGE], capture_output=True, check=False).returncode:  # noqa: S603, S607
        pytest.skip("needs the oracle image")
    from javac_server import javac
    from gitgalaxy.tools.cobol_to_java.det import program as P

    progs = _le_programs(usage, last)
    work = Path(tempfile.mkdtemp(prefix="t11114"))
    c = work / "c"
    c.mkdir()
    for n in ("ceecond.c", "ggframes.c"):
        shutil.copy(ROOT / "tests/equivalence/le_conditions" / n, c / n)
    for n, p in progs.items():
        (c / f"{n.lower()}.cbl").write_text(_fixed(p))
    (c / "run.sh").write_text(
        "cobc -x -std=ibm -o p hndl.cbl hand.cbl perco.cbl prev.cbl ceecond.c ggframes.c -ldl && ./p\n"
    )
    uid = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else "0:0"
    run = subprocess.run(["docker", "run", "--rm", "--user", uid, "-v", f"{c}:/work", "-w", "/work", tdp.IMAGE, "sh",  # noqa: S607
                          "/work/run.sh"], capture_output=True, text=True, check=False)  # fmt: skip
    status = 0 if last == 21 else 98
    assert run.returncode == status, run.stdout + run.stderr
    oracle = run.stdout
    assert "dup 0001,0256" in oracle and "percolated 0000,0201" in oracle, oracle  # the model, not a no-op
    refusal = f"handler result_code {last} (only 10, 20, 21, 30, 31 and 32 are)"
    assert oracle.endswith("previous 0000,0201\n") if last == 21 else refusal in run.stderr, oracle + run.stderr

    j = work / "j"
    j.mkdir()
    (j / "HNDL.cbl").write_text("".join(_fixed(p) for p in progs.values()))
    project = j / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    r = P.translate(j / "HNDL.cbl", [], "public class HndlService {\n}\n", PKG, None, project, zos_comp5=zos_comp5)
    assert r.stats["holes"] == [] and all(x.stats["holes"] == [] for x in r.extra)
    # COMP-5 is big-endian under the default (z/OS) order only; BINARY always
    order = "true" if usage == "BINARY" or zos_comp5 is None else "false"
    assert f"Ceecond.handler(this::leHandlerHandCall, {order})" in r.java

    def plain(s: str) -> str:
        return s.replace("import org.springframework.stereotype.Service;\n", "").replace("@Service\n", "")

    src = j / "java"
    files = {f"{PKG}/service/{x.service}.java": plain(x.java) for x in (r, *r.extra)}
    files |= {
        f"{PKG}/{k}": v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/cics/")
    }
    files["org/springframework/beans/factory/ObjectProvider.java"] = (
        "package org.springframework.beans.factory;\npublic interface ObjectProvider<T> { T getObject(); }\n"
    )
    files.setdefault(f"{PKG}/call/CobolRef.java", (
        f"package {PKG}.call;\npublic final class CobolRef<T> {{ private T v; public CobolRef(T v) {{ this.v = v; }}"
        " public static <T> CobolRef<T> of(T v) { return new CobolRef<>(v); } public T get() { return v; }"
        " public void set(T v) { this.v = v; } }\n"
    ))  # fmt: skip
    files[f"{PKG}/entity/vsam/CobolRecords.java"] = (
        f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{ public static java.nio.charset.Charset charset()"
        " { return java.nio.charset.StandardCharsets.ISO_8859_1; } }\n"
    )
    files["Main.java"] = (
        f"public class Main {{ public static void main(String[] a) {{ new {PKG}.service.HndlService("
        f"() -> new {PKG}.service.HandService(), () -> new {PKG}.service.PercoService(), () -> new {PKG}.service.PrevService()).runProgram(); }} }}\n"
    )
    for rel, text in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    javac([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(j / "classes"),
           *sorted(str(f) for f in src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(j / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip
    err = out.stderr.decode("utf-8", "backslashreplace")
    assert (out.returncode == 0) == (last == 21), err
    assert last == 21 or refusal in err, err
    assert out.stdout.decode("utf-8") == oracle


# -- #11114 (register L8, ASSUMED): a POINTER item as CEEHDLR's token, in a batch unit --------------------------
# The class: an LE condition token that is an address. `SET p TO ADDRESS OF x`, p registered with a handler, and the
# handler's `SET ADDRESS OF record TO token` (DBB epscsmrd's shape).


def _translated_program(progs: dict[str, list[str]], stub: str = "public class HndlService {\n}\n"):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t11114p"))
    (tmp / "HNDL.cbl").write_text("".join(_fixed(p) for p in progs.values()))
    project = tmp / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    return P.translate(tmp / "HNDL.cbl", [], stub, PKG, None, project)


def _le_program(name: str, data: list[str], body: list[str], using: str = "") -> list[str]:
    return ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}.", "DATA DIVISION.", *data,
            f"PROCEDURE DIVISION{using}.", *(f"    {s}" for s in body), f"END PROGRAM {name}."]  # fmt: skip


def _ptr_handler(name: str, code: int, token: str = "01 B POINTER.") -> list[str]:
    data = ["LINKAGE SECTION.", "01 A PIC X(12).", token, "01 C PIC S9(9) BINARY.", "01 D PIC X(12).",
            "01 R.", "   05 R-TXT PIC X(8)."]  # fmt: skip
    body = ["SET ADDRESS OF R TO B", f"DISPLAY '{name} saw=' R-TXT", f"MOVE 'BY{name}' TO R-TXT",
            f"MOVE {code} TO C", "GOBACK."]  # fmt: skip
    return _le_program(name, data, body, " USING A B C D")


_PTR_DATA = ["WORKING-STORAGE SECTION.", "01 ROUTINE PROCEDURE-POINTER.", "01 PERC PROCEDURE-POINTER.",
         "01 TOKEN POINTER.", "01 TOKEN2 POINTER.", "01 ERR-A.", "   05 A-TXT PIC X(8).", "   05 A-REST PIC X(4).",
         "01 GRP.", "   05 G-HEAD PIC X(3).", "   05 ERR-B PIC X(8).", "01 TBL.", "   05 ELEM PIC X(8) OCCURS 3.",
         "01 FC PIC X(12).", "01 CND PIC X(12).", "LOCAL-STORAGE SECTION.", "01 LOC-ERR.", "   05 L-TXT PIC X(8)."]  # fmt: skip
_PTR_SIGNAL = "CALL 'CEESGL' USING CND OMITTED FC"
_PTR_SHOW = "DISPLAY A-TXT '|' A-REST '|' GRP"


def _programs(body: list[str], **handlers: list[str]) -> dict[str, list[str]]:
    return {"HNDL": _le_program("HNDL", _PTR_DATA, body), **(handlers or {"HAND": _ptr_handler("HAND", 10)})}


_PTR_REGISTER = ["SET ROUTINE TO ENTRY 'HAND'", "CALL 'CEEHDLR' USING ROUTINE TOKEN FC"]


def test_a_pointer_token_translates_to_handles_and_owns_no_hole():
    r = _translated_program(_programs(["SET TOKEN TO ADDRESS OF ERR-A", *_PTR_REGISTER, _PTR_SIGNAL, "STOP RUN."]))
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], (r.stats["holes"], r.extra[0].stats["holes"])
    assert "DetMvs.addressOf(" in r.java and "Ceecond.task().hdlrAddress(" in r.java
    assert "DetMvs.setAddress(" in r.extra[0].java and ".unalias();" in r.extra[0].java


@pytest.mark.parametrize(
    ("body", "token", "fragment"),
    [
        (_PTR_REGISTER, "01 B PIC X(4).", "token TOKEN is not what the LE handler HAND takes"),
        (["SET ROUTINE TO ENTRY 'HAND'", "CALL 'CEEHDLR' USING ROUTINE ERR-B FC"], "01 B POINTER.", "takes (a POINTER"),
        (["SET TOKEN TO ADDRESS OF ELEM", *_PTR_REGISTER], "01 B POINTER.", "a table element"),
        ([*_PTR_REGISTER, "CALL 'CEESGL' USING CND OMITTED TOKEN"], "01 B POINTER.", "feedback code TOKEN"),
        ([*_PTR_REGISTER, "CALL 'CEESGL' USING TOKEN OMITTED FC"], "01 B POINTER.", "condition token TOKEN"),
    ],
)
def test_what_a_pointer_token_does_not_cover_stays_refused_by_name(body, token, fragment):
    progs = _programs([*body, "STOP RUN."], HAND=_ptr_handler("HAND", 10, token))
    holes = _translated_program(progs).stats["holes"]
    assert any(fragment in h for h in holes), holes


_CICS_STUB = "public class HndlService {\n    public void runTask(CicsTask task) {}\n}\n"


@pytest.mark.parametrize(
    "item", ["ERR-A", "ERR-B", "LOC-ERR"], ids=["record", "subordinate", "local-storage"]
)  # fmt: skip
def test_a_cics_unit_s_pointer_token_is_an_le_handle_too(item):
    body = [f"SET TOKEN TO ADDRESS OF {item}", *_PTR_REGISTER, _PTR_SIGNAL, "EXEC CICS RETURN END-EXEC."]
    r = _translated_program(_programs(body), stub=_CICS_STUB)
    assert r.stats["holes"] == [] and r.extra[0].stats["holes"] == [], (r.stats["holes"], r.extra[0].stats["holes"])
    assert "DetMvs.addressOf(" in r.java and "Ceecond.task().hdlrAddress(" in r.java
    assert "DetCics.setPointer" not in r.java and "Ceecond.enter()" in r.java


@pytest.mark.parametrize(
    "other",
    ["SET ADDRESS OF R TO TOKEN", "EXEC CICS FREEMAIN DATAPOINTER(TOKEN) END-EXEC", "SET TOKEN2 TO TOKEN"],
)
def test_a_cics_token_pointer_used_elsewhere_is_refused_by_name(other):
    data = [*_PTR_DATA[: _PTR_DATA.index("LOCAL-STORAGE SECTION.")], "LINKAGE SECTION.", "01 R PIC X(8)."]
    body = ["SET TOKEN TO ADDRESS OF ERR-A", *_PTR_REGISTER, other, "EXEC CICS RETURN END-EXEC."]
    progs = {"HNDL": _le_program("HNDL", data, body), "HAND": _ptr_handler("HAND", 10)}
    holes = _translated_program(progs, stub=_CICS_STUB).stats["holes"]
    assert any("also used outside SET TO ADDRESS OF and CEEHDLR" in h for h in holes), holes


_HANDLES = """import t.cobolrt.DetMvs;
import t.cobolrt.Field;
import t.cobolrt.Storage;
import t.cobolrt.le.Ceecond;
import java.nio.charset.StandardCharsets;

public class Main {
    static final Storage ITEM = new Storage(8), PTR = new Storage(8), REC = new Storage(8);

    static String read() {
        REC.unalias();
        try {
            DetMvs.setAddress(Field.group(REC, 0, 8), Field.group(PTR, 0, 8), StandardCharsets.ISO_8859_1);
            return "read " + REC.bytes[REC.base];
        } catch (UnsupportedOperationException e) {
            return "refused " + e.getMessage();
        }
    }

    public static void main(String[] args) throws Exception {
        ITEM.bytes[0] = 7;
        Object outer = Ceecond.enter();
        DetMvs.addressOf(Field.group(PTR, 0, 8), Field.group(ITEM, 0, 8));
        Object inner = Ceecond.enter();
        Ceecond.leave(inner);
        System.out.println(read());
        Thread other = new Thread(() -> System.out.println(read()));
        other.start();
        other.join();
        Ceecond.leave(outer);
        System.out.println(read());
        Ceecond.enter();
        DetMvs.addressOf(Field.group(REC, 0, 8), Field.group(ITEM, 0, 8));
        System.out.println(read());
    }
}
"""


@pytest.mark.slow(reason="#11114: compiles the det runtime and runs it on a JDK")
def test_a_pointer_token_s_handle_lasts_as_long_as_the_outermost_le_frame():
    import test_det_programs as tdp

    jdk = tdp._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    from javac_server import javac
    from gitgalaxy.tools.cobol_to_java.det import program as P

    work = Path(tempfile.mkdtemp(prefix="t11114h"))
    files = {f"{PKG}/{k}": v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/cics/")}
    files["Main.java"] = _HANDLES
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text, encoding="utf-8")
    javac([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
           *sorted(str(f) for f in work.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(work / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip
    assert out.returncode == 0, out.stderr.decode("utf-8", "backslashreplace")
    inside, elsewhere, after, *_ = out.stdout.decode("utf-8").splitlines()
    assert inside == "read 7", inside
    assert elsewhere.startswith("refused a pointer to no item"), elsewhere
    assert after.startswith("refused a pointer to no item"), after


def test_a_batch_unit_that_registers_no_handler_still_refuses_set_pointer():
    r = _translated_program({"HNDL": _le_program("HNDL", _PTR_DATA, ["SET TOKEN TO ADDRESS OF ERR-A", "CALL 'X' USING TOKEN",
                                                      "STOP RUN."])})  # fmt: skip
    assert any("SET ADDRESS OF (pointers)" in h for h in r.stats["holes"]), r.stats["holes"]


# two registrations with their own tokens (a whole 01 record; a subordinate item): PERCO runs first and percolates
_PTR_BODY = [
    "MOVE LOW-VALUES TO CND", "MOVE X'03' TO CND(2:1)", "MOVE X'1B' TO CND(5:1)", "MOVE 'USR' TO CND(6:3)",
    "MOVE 'ALPHA' TO A-TXT", "MOVE 'zzzz' TO A-REST", "MOVE '<<<' TO G-HEAD", "MOVE 'BRAVO' TO ERR-B",
    "SET TOKEN TO ADDRESS OF ERR-A", "SET TOKEN2 TO ADDRESS OF ERR-B", *_PTR_REGISTER, _PTR_SIGNAL, _PTR_SHOW,
    "SET PERC TO ENTRY 'PERCO'", "CALL 'CEEHDLR' USING PERC TOKEN2 FC", "MOVE 'CHARLIE' TO ERR-B", _PTR_SIGNAL, _PTR_SHOW,
    "MOVE 'DELTA' TO L-TXT", "SET TOKEN2 TO ADDRESS OF LOC-ERR", "CALL 'CEEHDLR' USING PERC TOKEN2 FC", _PTR_SIGNAL,
    "DISPLAY L-TXT", "STOP RUN.",
]  # fmt: skip


@pytest.mark.slow(reason="#11114: GnuCOBOL with the L8 C model in docker, then the det port compiled and run on a JDK")
def test_the_handler_reaches_the_caller_s_storage_as_on_the_oracle():
    import test_det_programs as tdp

    jdk = tdp._java()
    if jdk is None or not shutil.which("docker"):
        pytest.skip("needs a JDK 17 and docker")
    if subprocess.run(["docker", "image", "inspect", tdp.IMAGE], capture_output=True, check=False).returncode:  # noqa: S603, S607
        pytest.skip("needs the oracle image")
    from javac_server import javac
    from gitgalaxy.tools.cobol_to_java.det import program as P

    progs = _programs(_PTR_BODY, HAND=_ptr_handler("HAND", 10), PERCO=_ptr_handler("PERCO", 20))
    work = Path(tempfile.mkdtemp(prefix="t11114o"))
    c = work / "c"
    c.mkdir()
    for n in ("ceecond.c", "ggframes.c"):
        shutil.copy(ROOT / "tests/equivalence/le_conditions" / n, c / n)
    for n, p in progs.items():
        (c / f"{n.lower()}.cbl").write_text(_fixed(p))
    (c / "run.sh").write_text("cobc -x -std=ibm -o p hndl.cbl hand.cbl perco.cbl ceecond.c ggframes.c -ldl && ./p\n")
    uid = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else "0:0"
    run = subprocess.run(["docker", "run", "--rm", "--user", uid, "-v", f"{c}:/work", "-w", "/work", tdp.IMAGE, "sh",  # noqa: S607
                          "/work/run.sh"], capture_output=True, text=True, check=False)  # fmt: skip
    assert run.returncode == 0, run.stdout + run.stderr
    oracle = run.stdout
    assert "PERCO saw=DELTA" in oracle, oracle  # LOCAL-STORAGE, where DBB epscsmrd keeps its record
    assert "HAND saw=ALPHA" in oracle and "PERCO saw=CHARLIE" in oracle and "BYHAND" in oracle, oracle

    r = _translated_program(progs)
    assert r.stats["holes"] == [] and all(x.stats["holes"] == [] for x in r.extra)

    def plain(s: str) -> str:
        return s.replace("import org.springframework.stereotype.Service;\n", "").replace("@Service\n", "")

    j = work / "java"
    files = {f"{PKG}/service/{x.service}.java": plain(x.java) for x in (r, *r.extra)}
    files |= {
        f"{PKG}/{k}": v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/cics/")
    }
    files["org/springframework/beans/factory/ObjectProvider.java"] = (
        "package org.springframework.beans.factory;\npublic interface ObjectProvider<T> { T getObject(); }\n"
    )
    files.setdefault(f"{PKG}/call/CobolRef.java", (
        f"package {PKG}.call;\npublic final class CobolRef<T> {{ private T v; public CobolRef(T v) {{ this.v = v; }}"
        " public static <T> CobolRef<T> of(T v) { return new CobolRef<>(v); } public T get() { return v; }"
        " public void set(T v) { this.v = v; } }\n"
    ))  # fmt: skip
    files[f"{PKG}/entity/vsam/CobolRecords.java"] = (
        f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{ public static java.nio.charset.Charset charset()"
        " { return java.nio.charset.StandardCharsets.ISO_8859_1; } }\n"
    )
    args = ", ".join(f"() -> new {PKG}.service.{x.service}()" for x in r.extra)
    files["Main.java"] = (
        f"public class Main {{ public static void main(String[] a) {{ new {PKG}.service.HndlService({args})"
        ".runProgram(); } }\n"
    )
    for rel, text in files.items():
        (j / rel).parent.mkdir(parents=True, exist_ok=True)
        (j / rel).write_text(text, encoding="utf-8")
    javac([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
           *sorted(str(f) for f in j.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(work / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip
    assert out.returncode == 0, out.stderr.decode("utf-8", "backslashreplace")
    assert out.stdout.decode("utf-8") == oracle


# ---- #11114 (register X86, ASSUMED): one PIC N USAGE NATIONAL item, MOVE SPACE / XML-NTEXT, DISPLAY-OF -------------
def _national(entries: str, *stmts: str):
    src = _program(*stmts).replace("01 ROUTINE PROCEDURE-POINTER.", entries.replace("|", "\n" + " " * 7))
    return _translated(src)


@pytest.mark.parametrize(
    "entry", ["01 N PIC N USAGE NATIONAL.", "77 N PIC N(1) NATIONAL.", "01 N PICTURE IS N USAGE IS NATIONAL."]
)
def test_the_one_character_national_item_is_read_by_the_three_statements(entry):
    r = _national(
        entry,
        "MOVE SPACE TO N",
        "MOVE XML-NTEXT TO N",
        "MOVE FUNCTION DISPLAY-OF (N) TO TOK",
        "IF FUNCTION LENGTH (XML-NTEXT)",
        "    < FUNCTION LENGTH (FUNCTION DISPLAY-OF (N))",
        "    CONTINUE",
        "END-IF",
    )
    assert r.stats["holes"] == [], r.stats["holes"]
    assert r.java.count("Funcs.nationalSpaces(") == 2
    assert r.java.count("Funcs.displayOf(") == 2


@pytest.mark.parametrize(
    "stmt",
    [
        "MOVE TOK TO N",
        "MOVE N TO TOK",
        "MOVE ZERO TO N",
        "DISPLAY N",
        "IF N = SPACE CONTINUE END-IF",
        "INITIALIZE N",
        "MOVE FUNCTION DISPLAY-OF (N, 1208) TO TOK",
        "MOVE N (1:1) TO TOK",
    ],
)
def test_every_other_reference_to_the_national_item_is_a_named_hole(stmt):
    holes = _national("01 N PIC N USAGE NATIONAL.", stmt).stats["holes"]
    assert len(holes) == 1 and ("national" in holes[0] or "DISPLAY-OF" in holes[0]), holes


@pytest.mark.parametrize(
    "entries",
    [
        "01 N PIC N.",
        "01 N PIC N(4) USAGE NATIONAL.",
        "01 N PIC X(4) USAGE NATIONAL.",
        "01 N PIC G USAGE NATIONAL.",
        "01 N PIC N USAGE NATIONAL VALUE SPACE.",
        "01 G.|    05 N PIC N USAGE NATIONAL.",
        "01 N PIC N USAGE NATIONAL.|01 R REDEFINES N PIC XX.",
        "01 T PIC XX.|01 N REDEFINES T PIC N USAGE NATIONAL.",
        "01 N PIC N USAGE NATIONAL.|    88 BLANK-N VALUE SPACE.",
    ],
)
def test_every_other_national_declaration_refuses_the_program_by_name(entries):
    from gitgalaxy.tools.cobol_to_java.det.layout import LayoutError

    with pytest.raises(LayoutError, match=r"(?i)national"):
        _national(entries, "CONTINUE")


def test_the_runtime_writes_national_spaces_and_reads_them_in_the_record_charset(tmp_path):
    from javac_server import javac

    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    if not home or not (Path(home) / "bin/javac").is_file():
        pytest.skip("no JDK_17 or JAVA_HOME")
    pkg = tmp_path / "t" / "cobolrt"
    pkg.mkdir(parents=True)
    for f in (ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt").glob("*.java"):
        (pkg / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "t"), encoding="utf-8")
    driver = tmp_path / "Driver.java"
    driver.write_text(
        """import java.nio.charset.StandardCharsets;
import t.cobolrt.*;

public class Driver {
    public static void main(String[] args) {
        Storage st = new Storage(2);
        Field n = Field.group(st, 0, 2);
        n.putRaw(Funcs.nationalSpaces(n.length()));
        System.out.println("RAW=" + n.raw()[0] + "," + n.raw()[1]);
        System.out.println("SPACE=[" + Funcs.displayOf(n.raw(), StandardCharsets.US_ASCII) + "]");
        n.putRaw(new byte[] {0, 'A'});
        System.out.println("A=[" + Funcs.displayOf(n.raw(), StandardCharsets.US_ASCII) + "]");
        n.putRaw(new byte[] {0x65, (byte) 0xE5});
        try {
            Funcs.displayOf(n.raw(), StandardCharsets.US_ASCII);
        } catch (RuntimeException e) {
            System.out.println("WIDE=" + e.getClass().getSimpleName());
        }
    }
}
""",
        encoding="utf-8",
    )
    java = [str(f) for f in [*sorted(pkg.glob("*.java")), driver]]
    javac([str(Path(home) / "bin/javac"), "-encoding", "UTF-8", *java], cwd=tmp_path, check=True)
    out = subprocess.run(
        [str(Path(home) / "bin/java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path),
         "Driver"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.splitlines()  # fmt: skip
    assert out == ["RAW=0,32", "SPACE=[ ]", "A=[A]", "WIDE=UnsupportedOperationException"]


def test_a_huge_uniform_storage_image_is_built_not_spelled_out():
    from gitgalaxy.tools.cobol_to_java.det import program as P

    huge = base64.b64encode(b"\x40" * (P.UNIFORM_IMAGE_FROM + 8)).decode("ascii")
    decl = P._image_decl("s_X", huge)
    assert f"String.valueOf((char) 0x40).repeat({P.UNIFORM_IMAGE_FROM + 8})" in decl and len(decl) < 300
    # a small image, or a long one of more than one byte, stays the literal it was
    for img in (b"\x40" * 64, b"\x00" + b"\x40" * P.UNIFORM_IMAGE_FROM):
        decl = P._image_decl("s_X", base64.b64encode(img).decode("ascii"))
        assert "Base64.getDecoder().decode(" in decl and ".repeat(" not in decl


# ---- #11114 (register L8, ASSUMED): a dynamic `CALL id` of CEEHDLU / CEEMGET / CEEMRCE lowers as the literal CALL does.
# det/dyncall.py resolves the names the item can hold and Gen.dynamic_call re-dispatches each as a literal CALL, so the
# three services whose lowering reads nothing of the CALL's text take the literal path. CEEHDLR (NUMVAL guard, token
# kind and SET TO ENTRY handler are read from a literal CALL's text), CEESGL and CEE3SRP (det/bll.py rewrites the
# literal CALL and its SERVICE LABEL) stay refused by name (the tests above).

_REGISTER = ("SET ROUTINE TO ENTRY 'SIB'", "CALL 'CEEHDLR' USING ROUTINE TOK FC")


def _java(stmts: tuple[str, ...], service: str, dynamic: bool):
    """The unit running `stmts`, the CALL of `service` literal or through PGM (VALUE `service`)."""
    call = "CALL PGM USING ROUTINE FC" if dynamic else f"CALL '{service}' USING ROUTINE FC"
    src = _with_sibling((*stmts, call), _HANDLER, " USING A B C D", "MOVE 10 TO C.")
    return _translated(src.replace("VALUE 'CEEHDLR'", f"VALUE '{service}'"))


def test_a_dynamic_ceehdlu_unregisters_as_the_literal_one_does():
    lit, dyn = (_java(_REGISTER, "CEEHDLU", d) for d in (False, True))
    assert dyn.stats["holes"] == [] and lit.stats["holes"] == [], (dyn.stats["holes"], lit.stats["holes"])
    assert dyn.java.count("Ceecond.task().hdlu(") == lit.java.count("Ceecond.task().hdlu(") == 1
    assert dyn.java.count("Ceecond.task().hdlr(") == 1  # the literal registration is read as before


def test_a_dynamic_ceehdlu_alone_leaves_its_routine_a_pointer_that_nothing_registered():
    r = _java(("SET ROUTINE TO ENTRY 'SIB'",), "CEEHDLU", True)
    assert r.stats["holes"] == [] and "Ceecond.task().hdlu(" in r.java


@pytest.mark.parametrize("stmt", ["CALL PGM USING ROUTINE FC", "CALL PGM USING ROUTINE FC RETURNING FC"])
def test_a_dynamic_ceehdlu_keeps_the_literal_forms_refusals(stmt):
    src = _with_sibling(("SET ROUTINE TO ENTRY 'SIB'", stmt), _HANDLER, " USING A B C D").replace(
        "VALUE 'CEEHDLR'", "VALUE 'CEEHDLU'"
    )
    holes = _translated(src).stats["holes"]
    assert bool(holes) == ("RETURNING" in stmt), holes
    if holes:
        assert any("RETURNING" in h for h in holes), holes


def test_a_value_table_of_two_services_switches_on_the_item():
    src = _with_sibling(
        ("MOVE 'CEEMRCE' TO PGM", "CALL PGM USING TOK FC", "MOVE 'CEEHDLU' TO PGM", "CALL PGM USING ROUTINE FC"),
        _HANDLER,
        " USING A B C D",
    )
    r = _translated(src)
    # each CALL has its own reaching MOVE, so each is the one name: no switch, two literal lowerings
    assert r.stats["holes"] == [], r.stats["holes"]
    assert "Ceecond.task().mrce(" in r.java and "Ceecond.task().hdlu(" in r.java


def test_a_dynamic_ceemget_lowers_as_the_literal_one_does():
    from test_le_ceemget_11114 import _mget

    lit = _mget("CALL 'CEEMGET' USING CND MSG-PART MSG-PTR FC")
    dyn = _mget("MOVE 'CEEMGET' TO WS-PGM\n           CALL WS-PGM USING CND MSG-PART MSG-PTR FC")
    assert lit.stats["holes"] == [] and dyn.stats["holes"] == [], (lit.stats["holes"], dyn.stats["holes"])
    assert dyn.java.count("cobolrt.le.Ceecond.mget(") == lit.java.count("cobolrt.le.Ceecond.mget(") == 1


# ---- #11114 (register L8, ASSUMED): a CEEHDLR / CEESGL / CEE3SRP named by an item whose only value is that name is the
# literal CALL (det/bll.alias_calls rewrites it before the lowerings that read a literal CALL's text).


def _alias_java(call: str, service: str, extra: tuple[str, ...] = (), data: str = "VALUE '{s}'"):
    src = _with_sibling((*extra, call), _HANDLER, " USING A B C D").replace("VALUE 'CEEHDLR'", data.format(s=service))
    return _translated(src)


@pytest.mark.parametrize("service", ["CEEHDLR", "CEESGL", "CEE3SRP"])
def test_an_item_holding_only_the_service_name_lowers_as_the_literal_call_does(service):
    pgm_call = "CALL PGM USING ROUTINE TOK FC" if service == "CEEHDLR" else "CALL PGM USING TOK TOK FC"
    lit_call = pgm_call.replace("PGM", f"'{service}'")
    extra = ("SET ROUTINE TO ENTRY 'SIB'",)
    dyn, lit = (_alias_java(c, service, extra) for c in (pgm_call, lit_call))
    assert dyn.stats["holes"] == lit.stats["holes"], (dyn.stats["holes"], lit.stats["holes"])
    assert dyn.java == lit.java or dyn.stats["holes"], "the alias CALL lowers as the literal one"


def test_an_alias_ceehdlr_registers_with_its_handler():
    r = _alias_java("CALL PGM USING ROUTINE TOK FC", "CEEHDLR", ("SET ROUTINE TO ENTRY 'SIB'",))
    assert r.stats["holes"] == [] and r.java.count("Ceecond.task().hdlr(") == 1


def test_an_item_with_a_second_mention_other_than_call_stays_dynamic():
    from gitgalaxy.tools.cobol_to_java.det import bll
    from gitgalaxy.tools.cobol_to_java.det.source import Line

    def rows(*body: str) -> list:
        head = ["PROGRAM-ID. HNDL.", "01 PGM PIC X(8) VALUE 'CEEHDLR'.", "PROCEDURE DIVISION."]
        return [Line(t, "HNDL.cbl", n) for n, t in enumerate([*head, *body], 1)]

    assert bll.alias_calls(rows("CALL PGM USING A.", "STOP RUN."))[3].text == "CALL 'CEEHDLR' USING A."
    for body in (("CALL PGM USING A.", "DISPLAY PGM."), ("CALL PGM USING A.", "CANCEL PGM."), ("DISPLAY PGM.",)):
        assert bll.alias_calls(rows(*body)) == rows(*body)
    # a literal that merely contains the text is not a CALL
    assert bll.alias_calls(rows("CALL PGM USING A.", "DISPLAY 'CALL PGM'."))[4].text == "DISPLAY 'CALL PGM'."
    # a value that is no alias service, a table, a group child, a too-short picture
    for decl in ("01 PGM PIC X(8) VALUE 'CEEHDLU'.", "01 PGM PIC X(8) OCCURS 2 VALUE 'CEEHDLR'.",
                 "05 PGM PIC X(8) VALUE 'CEEHDLR'.", "01 PGM PIC X(4) VALUE 'CEEHDLR'."):  # fmt: skip
        r = rows("CALL PGM USING A.")
        r[1] = Line(decl, "HNDL.cbl", 2)
        assert bll.alias_calls(r)[3].text == "CALL PGM USING A.", decl


def test_an_alias_picture_size_with_leading_zeros_is_read_and_a_long_run_of_them_is_not():
    """#11114: a `0*(\\d+)` size made the declaration regex quadratic on a long run of zeros (redos_recheck); a size over 9 digits is not read."""
    from gitgalaxy.tools.cobol_to_java.det import bll
    from gitgalaxy.tools.cobol_to_java.det.source import Line

    def run(zeros: int) -> str:
        decl = "01 PGM PIC X(" + "0" * zeros + "8) VALUE 'CEEHDLR'."
        rows = [
            Line(t, "H.cbl", n) for n, t in enumerate(["PROGRAM-ID. H.", decl, "PROCEDURE DIVISION.", "CALL PGM."], 1)
        ]
        return bll.alias_calls(rows)[3].text

    assert run(2) == "CALL 'CEEHDLR'."
    assert run(60000) == "CALL PGM."  # too long a size to be read: stays dynamic, and does not crash
