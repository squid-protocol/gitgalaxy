"""cobol strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore


# ==============================================================================
# TEST 5: COBOL GHOST SATELLITE HALLUCINATIONS
# Reference: language_standards.py (Line ~2470)
# ==============================================================================
def test_cobol_ghost_satellite_prevention():
    """
    Proves that heavily indented SQL queries or data divisions are explicitly
    blocked from being hallucinated as executable paragraphs.
    """
    cobol_func = LANGUAGE_DEFINITIONS["cobol"]["rules"]["func_start"]

    # 1. The SQL Ghost (Indented table column with a period)
    sql_ghost = "           POLICY.CUSTOMERNUMBER."
    assert len(list(cobol_func.finditer(sql_ghost))) == 0, "Hallucinated an SQL column as a paragraph!"

    # 2. The Data Ghost (01 Level)
    data_ghost = "       01  WS-POLICY-RECORD."
    assert len(list(cobol_func.finditer(data_ghost))) == 0, "Hallucinated a Data Division struct as a paragraph!"

    # 3. The Valid Paragraph
    valid_para = "       100-PROCESS-RECORDS SECTION."
    matches = list(cobol_func.finditer(valid_para))
    assert len(matches) == 1
    assert matches[0].group(1) == "100-PROCESS-RECORDS"


# ==============================================================================
# COBOL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #776, part of epic #518)
# ==============================================================================
# NOTE: filed as one of 6 new sub-issues (#773-778) after auditing and
# rejecting the epic's founding premise that C/C++/C#/COBOL/Rust/TypeScript
# already had adequate coverage -- see #518's updated "Why" section. This
# language previously had only one isolated regression test
# (test_cobol_ghost_satellite_prevention, covering func_start false-positive
# prevention against SQL columns and data-division structs), not the full
# per-signature template.
COBOL_RULES = LANGUAGE_DEFINITIONS["cobol"]["rules"]

_COBOL_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "IF X > 0", "MOVE X TO Y."),
    ("args", "USING BY REFERENCE WS-INPUT", "MOVE X TO Y."),
    ("structural_boundaries", "PROCEDURE DIVISION.", "MOVE X TO Y."),
    ("func_start", "       100-PROCESS-RECORDS SECTION.", "       01  WS-POLICY-RECORD."),
    ("class_start", "       PROGRAM-ID. MYPROG.", "       100-PROCESS-RECORDS SECTION."),
    # #2869 contract: C2, END-* scope terminators are structure's, not safety's
    ("safety", "VALIDATE REC.", "END-IF"),
    ("safety_bypasses", "GO TO PARA-X", "MOVE X TO Y."),
    ("high_risk_execution", "STOP RUN.", "MOVE X TO Y."),
    ("io", "READ CUSTOMER-FILE", "MOVE X TO Y."),
    ("api", "LINKAGE SECTION.", "MOVE X TO Y."),
    ("state_mutation", "MOVE X TO Y.", "IF X > 0"),
    ("dead_code", "      * MOVE X TO Y.", "      * just a note"),
    ("doc", "       DATE-WRITTEN. 2026-01-01.", "      * just a note"),
    ("test", "ASSERT X = Y", "MOVE X TO Y."),
    # Owner rulings 2026-12-29: ENQ / DEQ are sync_locks' alone, FREE is cleanup's alone, STRING is no interchange format.
    ("concurrency", "EXEC CICS WAIT EVENT(X) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("ui_framework", "SCREEN SECTION.", "MOVE X TO Y."),
    # #2805: item-level GLOBAL/EXTERNAL/COMMON are the real shared-state surface;
    # the WORKING-STORAGE SECTION region header (now the negative) is program-
    # private static storage and no longer counts as globals.
    ("globals", "01 WS-SHARED PIC 9 GLOBAL.", "WORKING-STORAGE SECTION."),
    ("decorators", "      >>DEFINE VAR", "MOVE X TO Y."),
    ("generics", "CLASS-ID. FOO USING BAR", "MOVE X TO Y."),
    ("scientific", "FUNCTION SQRT(X)", "MOVE X TO Y."),
    ("reflection_metaprogramming", "05 WS-ALT REDEFINES WS-ORIG.", "MOVE X TO Y."),
    # #2485/#2484: the CICS surface. Negatives are the nearest non-CICS
    # neighbour so a positive cannot pass by matching the bare verb alone.
    ("io", "EXEC CICS WRITEQ TS QUEUE('Q') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS READQ TS QUEUE('Q') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS DELETEQ TS QUEUE('Q') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("panics_and_aborts", "EXEC CICS ABEND ABCODE('X999') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety_bypasses", "EXEC CICS IGNORE CONDITION NOTOPEN END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("ipc_rpc_bridges", "EXEC CICS PUT CONTAINER('C') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("ipc_rpc_bridges", "EXEC CICS GET CONTAINER('C') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("import", "       COPY CUSTREC.", "MOVE X TO Y."),
    ("ownership", "       AUTHOR. Jane Doe.", "      * just a note"),
    ("planned_debt", "      * TODO: fix this", "      * done"),
    ("fragile_debt", "      * HACK: workaround", "      * clean"),
    ("spec_exposure", "[SPEC-123]", "      * just a note"),
    ("ssr_boundaries", "EXEC CICS WEB SEND END-EXEC", "MOVE X TO Y."),
    ("events", "CALL 'MQPUT' USING X.", "MOVE X TO Y."),
    ("macros", "      DEFINE VAR-NAME.", "MOVE X TO Y."),
    ("pointers", "01 WS-PTR USAGE POINTER.", "MOVE X TO Y."),
    ("memory_alloc", "ALLOCATE WS-BUFFER.", "MOVE X TO Y."),
    ("telemetry", "EXEC CICS WRITEQ TD END-EXEC", "MOVE X TO Y."),
    ("debug_prints", "DISPLAY X.", "MOVE X TO Y."),
    ("explicit_casts", "05 WS-ALT REDEFINES WS-ORIG.", "MOVE X TO Y."),
    # Owner ruling 2026-12-25: GOBACK and STOP RUN are normal ends, not aborts.
    ("panics_and_aborts", "EXIT PROGRAM.", "GOBACK."),
    ("panics_and_aborts", "CALL 'ILBOABN0' USING WS-CODE.", "STOP RUN."),
    ("thread_sleeps", "EXEC CICS DELAY END-EXEC", "MOVE X TO Y."),
    ("bitwise_ops", "FUNCTION BIT-AND(X, Y)", "MOVE X TO Y."),
    ("sync_locks", "EXEC CICS ENQ END-EXEC", "MOVE X TO Y."),
    ("immutability_locks", "01 WS-X CONSTANT AS 5.", "MOVE X TO Y."),
    ("cleanup", "CLOSE CUSTOMER-FILE.", "MOVE X TO Y."),
    (
        "encapsulation",
        "METHOD-ID. GET-BALANCE PRIVATE.",
        "LOCAL-STORAGE SECTION.",
    ),  # 2766: memory section is not visibility
    ("listeners", "EXEC CICS RECEIVE END-EXEC", "MOVE X TO Y."),
    ("test_skip", "IGNORE.", "MOVE X TO Y."),
    ("serialization_parsing", "JSON GENERATE A FROM B.", "STRING A B INTO C."),
    ("time_date_logic", "ACCEPT WS-DATE FROM DATE.", "MOVE X TO Y."),
    ("ipc_rpc_bridges", "CALL 'MQPUT' USING X.", "CALL 'SUBPROG' USING X."),
    # --- DEEP ADVERSARIAL CASES ---
    # args: multiline parsing and commas
    ("args", "USING \n BY REFERENCE WS-A \n BY CONTENT WS-B", "MOVE X TO Y."),
    ("args", "RETURNING \n WS-STATUS", "MOVE X TO Y."),
    ("args", "USING WS-A, WS-B, WS-C", "MOVE X TO Y."),
    ("args", "USING \n WS-A \n WS-B \n WS-C", "MOVE X TO Y."),
    ("args", "USING BY VALUE WS-A", "MOVE X TO Y."),
    # branch: edge cases, multi-word, line-wrapped
    ("branch", "DEPENDING \n ON", "MOVE X TO Y."),
    ("branch", "ON \n SIZE ERROR", "MOVE X TO Y."),
    ("branch", "INVALID \n KEY", "MOVE X TO Y."),
    ("branch", "AT \n END", "MOVE X TO Y."),
    ("branch", "NOT AT END", None),
    # func_start: reserved words shouldn't match, edge margins
    ("func_start", "       MY-FUNC SECTION 12.", "       DIVISION."),
    ("func_start", "       1234-VALID-PARA.", "       SECTION."),
    ("func_start", "       SOME-PARA.", "       PROCEDURE DIVISION."),
    ("func_start", "000100 VALID-FUNC-WITH-MARGIN.", "000100 WORKING-STORAGE SECTION."),
    ("func_start", "      -VALID-WITH-DASH.", "      *COMMENT-SHOULD-NOT-MATCH."),
    # #4031: a paragraph may be named END-...; only the reserved END- words are scope terminators
    ("func_start", "       END-PROGRAM.", "           END-IF."),
    ("func_start", "       END-IPROC1.", "           END-PERFORM."),
    ("func_start", "       End-Program.", "           END-EXEC."),
    # class_start: trailing clauses, optional names
    ("class_start", "       PROGRAM-ID. MYPROG IS INITIAL.", "       100-PROCESS-RECORDS SECTION."),
    ("class_start", "       CLASS-ID. FOO INHERITS BASE.", "       01 WS-DATA."),
    ("class_start", "000100 PROGRAM-ID. P1.", "       PROCEDURE DIVISION."),
    # structural_boundaries:
    ("structural_boundaries", "PROCEDURE DIVISION", "MOVE X TO Y."),
    ("structural_boundaries", "XML PARSE", "MOVE X TO Y."),
    ("structural_boundaries", "JSON GENERATE", "MOVE X TO Y."),
    ("structural_boundaries", "STOP RUN", "MOVE X TO Y."),
    ("structural_boundaries", "EXIT PROGRAM", "MOVE X TO Y."),
    # --- #2990: CICS Async API, browse, unit-of-work, SQL/DLI, intrinsics ---
    ("concurrency", "EXEC CICS RUN TRANSID('T') CHILD(X) END-EXEC", "EXEC CICS SEND MAP('M') END-EXEC"),
    ("concurrency", "EXEC CICS FETCH CHILD(X) END-EXEC", "EXEC CICS SEND MAP('M') END-EXEC"),
    ("concurrency", "EXEC CICS FETCH ANY(X) END-EXEC", "EXEC CICS SEND MAP('M') END-EXEC"),
    ("ipc_rpc_bridges", "EXEC CICS RUN TRANSID('T') END-EXEC", "EXEC CICS SEND MAP('M') END-EXEC"),
    ("io", "EXEC CICS STARTBR FILE('F') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS READNEXT FILE('F') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS ENDBR FILE('F') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("cleanup", "EXEC CICS ENDBR FILE('F') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS DEFINE COUNTER('C') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC CICS DELETE COUNTER('C') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("cleanup", "EXEC CICS DELETE COUNTER('C') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "EXEC DLI GU USING PCB(1)", "MOVE X TO Y."),
    ("io", "CALL 'CBLTDLI' USING GU-FUNC.", "MOVE X TO Y."),
    ("safety", "EXEC CICS HANDLE ABEND LABEL(ERR-PARA) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety", "EXEC CICS PUSH HANDLE END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety", "EXEC CICS SYNCPOINT ROLLBACK END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety", "EXEC SQL COMMIT END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety", "EXEC DLI CHKP END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety", "IF WS-RESP NOT = DFHRESP(NORMAL)", "MOVE X TO Y."),
    ("safety", "IF SQLCODE NOT = 0", "MOVE X TO Y."),
    ("safety", "EVALUATE SQLCODE", "MOVE X TO Y."),
    ("branch", "IF SQLCODE NOT = 0", "MOVE X TO Y."),
    ("safety_bypasses", "EXEC CICS READ FILE('F') NOHANDLE END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("safety_bypasses", "EXEC SQL WHENEVER SQLERROR CONTINUE END-EXEC", "MOVE X TO Y."),
    ("high_risk_execution", "EXEC SQL EXECUTE IMMEDIATE :WS-SQL END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("high_risk_execution", "EXEC SQL PREPARE STMT FROM :WS-SQL END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("events", "EXEC CICS SIGNAL EVENT('E') END-EXEC", "EXEC CICS HANDLE CONDITION ERROR(X) END-EXEC"),
    ("ui_framework", "EXEC CICS SEND TEXT FROM(WS-MSG) END-EXEC", "EXEC CICS WEB SEND END-EXEC"),
    ("ui_framework", "EXEC CICS SEND CONTROL CURSOR END-EXEC", "EXEC CICS WEB SEND END-EXEC"),
    ("listeners", "EXEC CICS HANDLE AID PF3(EXIT-PARA) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("time_date_logic", "EXEC CICS ASKTIME ABSTIME(WS-TIME) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("time_date_logic", "FUNCTION INTEGER-OF-DATE(WS-DATE)", "MOVE X TO Y."),
    ("scientific", "FUNCTION MEAN(WS-TABLE)", "MOVE X TO Y."),
    ("scientific", "FUNCTION STANDARD-DEVIATION(WS-TABLE)", "MOVE X TO Y."),
    ("explicit_casts", "FUNCTION NUMVAL-C(WS-FIELD)", "MOVE X TO Y."),
    ("explicit_casts", "EXEC CICS BIF DEEDIT FIELD(WS-FIELD) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("panics_and_aborts", "CALL 'CEE3ABD' USING WS-CODE.", "MOVE X TO Y."),
    ("debug_prints", "EXHIBIT NAMED WS-FIELD.", "MOVE X TO Y."),
    ("debug_prints", "RESET TRACE.", "MOVE X TO Y."),
    # READY TRACE stays `test`'s (the stated #2852 contract's positive case, unchanged).
    ("test", "READY TRACE.", "MOVE X TO Y."),
    ("telemetry", "EXEC CICS WRITE JOURNALNAME('J') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("telemetry", "EXEC CICS DUMP TRANSACTION('D') END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("pointers", "EXEC CICS ADDRESS SET(WS-PTR) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("thread_sleeps", "EXEC CICS SUSPEND END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("concurrency", "EXEC CICS SUSPEND END-EXEC", "EXEC CICS SEND MAP('M') END-EXEC"),
    ("serialization_parsing", "EXEC CICS TRANSFORM DATATOXML END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("ssr_boundaries", "EXEC CICS WEB OPEN END-EXEC", "MOVE X TO Y."),
    ("ssr_boundaries", "EXEC CICS DOCUMENT CREATE(D) END-EXEC", "MOVE X TO Y."),
    ("memory_alloc", "EXEC CICS GETMAIN64 SET(WS-PTR) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    # negative controls: verbs that must NOT move
    ("memory_alloc", "EXEC CICS GETMAIN SET(P) END-EXEC", "FREE WS-BUFFER."),
    ("cleanup", "EXEC CICS FREE CHILD(X) END-EXEC", "EXEC CICS ENQ END-EXEC"),
    ("io", "START CUST-FILE.", "EXEC CICS START TRANSID('T') END-EXEC"),
    # real-corpus regression (cics-genapp lgwebst5.cbl): TWO spaces between CICS and
    # START defeats a fixed-width lookbehind alone -- the TRANSID/AFTER lookahead is
    # the guard that actually holds regardless of spacing.
    ("io", "START CUST-FILE.", "EXEC CICS  START Transid('SSST') After Minutes(1) END-EXEC"),
]


@pytest.mark.parametrize("signature,positive,negative", _COBOL_SIMPLE_CASES)
def test_cobol_signature_positive_and_negative(signature, positive, negative):
    pattern = COBOL_RULES[signature]
    assert pattern is not None, f"cobol's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"cobol {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"cobol {signature!r} incorrectly matched an excluded case: {negative!r}"


def test_cobol_import_key_completeness_regression():
    """
    Real bug found and fixed (Strict Feature Parity, Rule 4): the `import`
    key was missing entirely from cobol's rules dict (not even explicitly
    `None`), despite COBOL clearly having a real dependency-inclusion
    mechanism (COPY/INCLUDE copybooks) -- confirmed by `_dependency_capture`
    already correctly extracting these same targets. A silently absent key
    is a schema-completeness gap, not an intentional None.
    """
    assert "import" in COBOL_RULES
    assert COBOL_RULES["import"] is not None
    assert COBOL_RULES["import"].search("       COPY CUSTREC.")
    assert COBOL_RULES["import"].search("       INCLUDE CUSTREC.")
    assert not COBOL_RULES["import"].search("       MOVE X TO Y.")


def test_cobol_dependency_capture_extracts_copy_and_include_targets():
    dep = COBOL_RULES["_dependency_capture"]
    m = dep.search("       COPY CUSTREC.")
    assert m and m.group(1) == "CUSTREC"

    m2 = dep.search("       INCLUDE ORDERREC.")
    assert m2 and m2.group(1) == "ORDERREC"


@pytest.mark.parametrize(
    "line",
    [
        "++INCLUDE CUSTREC",
        "       ++INCLUDE CUSTREC.",
        "000100 ++INCLUDE CUSTREC" + " " * 49 + "00000100",
        "-INC CUSTREC",
        "       -INC CUSTREC.",
        "000100 -INC CUSTREC",
        "\t-INC CUSTREC",
    ],
)
def test_cobol_library_directives_load_their_member(line):
    """#10726: CA Panvalet's `++INCLUDE` and CA Librarian's `-INC` stand in for COPY."""
    assert len(COBOL_RULES["import"].findall(line + "\n")) == 1
    assert COBOL_RULES["_dependency_capture"].findall(line + "\n") == ["CUSTREC"]


@pytest.mark.parametrize(
    "text",
    [
        "      * ++INCLUDE CUSTREC",
        "      *-INC CUSTREC",
        "      -INC CUSTREC",  # `-` in column 7 is a continuation line
        "           MOVE X-INC TO Y.",
        "-INC\n       MOVE 1 TO X.",
        "++INCLUDE\n       MOVE 1 TO X.",
    ],
)
def test_cobol_text_that_is_no_library_directive_loads_nothing(text):
    assert not COBOL_RULES["import"].search(text)
    assert not COBOL_RULES["_dependency_capture"].search(text)


def test_cobol_func_start_ghost_hallucination_prevention():
    """
    Known ambiguity pattern from the issue template (already found in
    COBOL itself: heavily indented SQL columns and 01-level data-division
    structs hallucinated as executable paragraphs) -- already covered by
    an existing standalone regression test (`test_cobol_ghost_satellite_
    prevention`); confirmed it's absorbed into this full per-signature
    suite too.
    """
    func_start = COBOL_RULES["func_start"]
    assert not func_start.search("           POLICY.CUSTOMERNUMBER."), "hallucinated an SQL column as a paragraph"
    assert not func_start.search("       01  WS-POLICY-RECORD."), "hallucinated a Data Division struct as a paragraph"
    m = func_start.search("       100-PROCESS-RECORDS SECTION.")
    assert m and m.group(1) == "100-PROCESS-RECORDS"


def test_cobol_class_start_and_ownership_capture():
    cs = COBOL_RULES["class_start"]
    m = cs.search("       PROGRAM-ID. MYPROG.")
    assert m and m.group(1) == "MYPROG"

    own = COBOL_RULES["ownership"]
    m2 = own.search("       AUTHOR. Jane Doe.")
    assert m2 and m2.group(1).strip().rstrip(".") == "Jane Doe"


def test_cobol_events_quoted_mqput_boundary_regression():
    """
    Real bug found and fixed: the `CALL 'MQPUT'`/`CALL 'MQGET'` alternative
    shared a trailing `\\b` with the word-ending EXEC CICS alternative, but
    ends in a literal `'` (non-word) -- `\\b` right after can only fire if
    the next char is a word character, never true for the realistic form
    (`CALL 'MQPUT' USING queue-name.`, whitespace after the closing quote).
    """
    old_pattern = re.compile(r"\b(?:EXEC\s+CICS\s+(?:SIGNAL|HANDLE\s+CONDITION)|CALL\s+'(?:MQPUT|MQGET)')\b", re.I)
    realistic = "CALL 'MQPUT' USING queue-name."
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    events = COBOL_RULES["events"]
    assert events.search(realistic)
    assert events.search("EXEC CICS SIGNAL EVENT(x) END-EXEC"), "the already-working EXEC CICS form must still work"
    assert events.search("CALL 'MQGET' USING queue-name.")


def test_cobol_ipc_rpc_bridges_call_whitespace_boundary_regression():
    """
    Real bug found and fixed: `CALL\\s+` shared a trailing `\\b` with
    word-ending siblings, but ends in whitespace (non-word) -- broke on
    the dominant realistic call form, a quoted program-name literal
    (`CALL 'SUBPROGRAM' USING ...`), where a quote (non-word) follows the
    consumed whitespace. Only the less-common unquoted data-name form
    (`CALL WS-PROGRAM-NAME`) happened to work.
    """
    old_pattern = re.compile(r"\b(CALL\s+|EXEC\s+CICS\s+(?:LINK|XCTL|START|RETURN)|EXEC\s+SQL)\b", re.I)
    realistic = "CALL 'SUBPROGRAM' USING x."
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    ipc = COBOL_RULES["ipc_rpc_bridges"]
    # owner ruling 2026-12-29 (#12170): a local CALL and ordinary SQL cross no process boundary; an MQ call does
    assert not ipc.search(realistic)
    assert not ipc.search("CALL WS-PROGRAM-NAME USING x.")
    assert ipc.search("CALL 'MQPUT' USING x.")
    assert ipc.search("EXEC CICS LINK PROGRAM('X') END-EXEC")
    assert not ipc.search("EXEC SQL SELECT 1 END-EXEC")
    assert ipc.search("EXEC SQL CONNECT TO DB2B END-EXEC")


def test_cobol_time_date_logic_severe_redos_regression():
    """
    Real bug found and fixed: `\\s+.*\\s+FROM` has three adjacent
    quantifiers whose character sets overlap (`.` matches whitespace too),
    so the engine could partition the space between the receiving-
    identifier and the two `\\s+`s in exponentially many ways before
    finding `FROM` -- confirmed 9+ seconds at just n=2000 (far worse than
    the typical ~4x/doubling shape most ReDoS findings in this epic show).
    Real COBOL syntax only ever has a single identifier there; replaced
    the unbounded `.*` with a real identifier character class.
    """
    assert_redos_immune(COBOL_RULES["time_date_logic"], "ACCEPT " + " " * 100000, timeout_sec=3.0)
    assert COBOL_RULES["time_date_logic"].search("ACCEPT WS-DATE FROM DATE.")
    assert COBOL_RULES["time_date_logic"].search("ACCEPT WS-TIME FROM TIME.")
    assert COBOL_RULES["time_date_logic"].search("MOVE FUNCTION CURRENT-DATE TO WS-DATE.")


def test_cobol_explicit_casts_vs_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (already found in C:
    cast syntax overlapping pointer-asterisk repetition). COBOL's
    explicit_casts uses the REDEFINES clause (memory reinterpretation) and
    pointers uses the POINTER/ADDRESS OF keywords, structurally distinct
    -- no realistic overlap.
    """
    explicit_casts = COBOL_RULES["explicit_casts"]
    pointers = COBOL_RULES["pointers"]

    redefines = "05 WS-ALT REDEFINES WS-ORIG."
    assert explicit_casts.search(redefines)
    assert not pointers.search(redefines)

    ptr_decl = "01 WS-PTR USAGE POINTER."
    assert pointers.search(ptr_decl)
    assert not explicit_casts.search(ptr_decl)


def test_cobol_intentional_double_classification_sweep():
    """
    Ambiguity sweep finding: several COBOL constructs legitimately fire
    two signatures representing different perspectives on the same
    underlying action -- intentional, not false collisions:
    - `REDEFINES` -> explicit_casts (memory reinterpretation) +
      reflection_metaprogramming (memory aliasing)
    - `EXEC CICS DELAY` -> concurrency (async primitive) + thread_sleeps
      (blocking wait)
    - `CALL 'MQGET'` -> events (pub/sub action) + listeners (bare MQGET
      substring, waiting to receive)
    - `STOP RUN` -> high_risk_execution + structural_boundaries (not
      panics_and_aborts: owner ruling 2026-12-25)
    Owner rulings 2026-12-29 ended three former duals: ENQ is sync_locks' alone,
    FREE cleanup's, STRING state_mutation's.
    - `EXEC CICS`/`EXEC SQL` (any) -> reflection_metaprogramming's own
      bare catch-all alternative deliberately overlaps with every other
      CICS/SQL-specific signature (io, concurrency, events, memory_alloc,
      telemetry, sync_locks, listeners, ssr_boundaries, thread_sleeps,
      ipc_rpc_bridges, ui_framework) -- a broad "this touches CICS/SQL"
      signal layered on top of the specific ones, not a bug.
    """
    redefines = "05 WS-ALT REDEFINES WS-ORIG."
    assert COBOL_RULES["explicit_casts"].search(redefines)
    assert COBOL_RULES["reflection_metaprogramming"].search(redefines)

    delay = "EXEC CICS DELAY END-EXEC"
    assert COBOL_RULES["concurrency"].search(delay)
    assert COBOL_RULES["thread_sleeps"].search(delay)

    enq = "EXEC CICS ENQ END-EXEC"
    assert not COBOL_RULES["concurrency"].search(enq)
    assert COBOL_RULES["sync_locks"].search(enq)

    mqget = "CALL 'MQGET' USING queue-name."
    assert COBOL_RULES["events"].search(mqget)
    assert COBOL_RULES["listeners"].search(mqget)

    free_call = "FREE WS-BUFFER."
    assert COBOL_RULES["cleanup"].search(free_call)
    assert not COBOL_RULES["memory_alloc"].search(free_call)

    stop_run = "STOP RUN."
    assert COBOL_RULES["high_risk_execution"].search(stop_run)
    assert not COBOL_RULES["panics_and_aborts"].search(stop_run)
    assert COBOL_RULES["structural_boundaries"].search(stop_run)

    string_stmt = "STRING A B INTO C."
    assert not COBOL_RULES["serialization_parsing"].search(string_stmt)
    assert COBOL_RULES["state_mutation"].search(string_stmt)

    # #2485: a transient-data write is a real io boundary AND the CICS
    # journalling idiom -- the same dual as sqlite's `.read` (import + io).
    writeq_td = "EXEC CICS WRITEQ TD QUEUE('CSMT') END-EXEC"
    assert COBOL_RULES["io"].search(writeq_td)
    assert COBOL_RULES["telemetry"].search(writeq_td)

    # #2484: PUT CONTAINER writes state that outlives the program AND hands it
    # to another one, so it is a mutation and a bridge. GET CONTAINER is the
    # asymmetry that proves the split is deliberate: a bridge, never a mutation.
    put_container = "EXEC CICS PUT CONTAINER('C') CHANNEL('CH') END-EXEC"
    assert COBOL_RULES["state_mutation"].search(put_container)
    assert COBOL_RULES["ipc_rpc_bridges"].search(put_container)
    get_container = "EXEC CICS GET CONTAINER('C') CHANNEL('CH') END-EXEC"
    assert COBOL_RULES["ipc_rpc_bridges"].search(get_container)
    assert not COBOL_RULES["state_mutation"].search(get_container), (
        "GET CONTAINER reads a container; it mutates nothing"
    )

    for other_signal, text in [
        ("io", "EXEC CICS READ FILE(X) END-EXEC"),
        ("concurrency", "EXEC CICS WAIT EVENT(X) END-EXEC"),
        ("telemetry", "EXEC CICS WRITEQ TD END-EXEC"),
    ]:
        assert COBOL_RULES[other_signal].search(text)
        assert COBOL_RULES["reflection_metaprogramming"].search(text), (
            f"reflection_metaprogramming's bare EXEC CICS catch-all should also fire on {text!r}"
        )

    # #2990: five more deliberate duals surfaced by the CICS verb-coverage census.
    run_transid = "EXEC CICS RUN TRANSID('T') END-EXEC"
    assert COBOL_RULES["concurrency"].search(run_transid)
    assert COBOL_RULES["ipc_rpc_bridges"].search(run_transid)

    if_sqlcode = "IF SQLCODE NOT = 0"
    assert COBOL_RULES["branch"].search(if_sqlcode)
    assert COBOL_RULES["safety"].search(if_sqlcode)

    delete_counter = "EXEC CICS DELETE COUNTER('C') END-EXEC"
    assert COBOL_RULES["io"].search(delete_counter)
    assert COBOL_RULES["cleanup"].search(delete_counter)

    endbr = "EXEC CICS ENDBR FILE('F') END-EXEC"
    assert COBOL_RULES["io"].search(endbr)
    assert COBOL_RULES["cleanup"].search(endbr)

    suspend = "EXEC CICS SUSPEND END-EXEC"
    assert COBOL_RULES["concurrency"].search(suspend)
    assert COBOL_RULES["thread_sleeps"].search(suspend)

    # #2990 asymmetry: FREE CHILD moved OUT of memory_alloc and INTO cleanup
    # (a token release, not storage) -- the opposite pairing of FREE/memory_alloc above.
    free_child = "EXEC CICS FREE CHILD(X) END-EXEC"
    assert not COBOL_RULES["memory_alloc"].search(free_child), "FREE CHILD releases a token, not storage"
    assert COBOL_RULES["cleanup"].search(free_child)


def test_cobol_cics_queue_verbs_need_their_own_alternative_2485():
    """#2485: the `Q` suffix is why the queue lifecycle recorded nothing.

    `io`'s CICS arm was `EXEC\\s+CICS\\s+(?:READ|WRITE|REWRITE|DELETE)` closed
    by `\\b`. Engine rule 9: `\\b` needs a word/non-word transition, and in
    `READQ` the character after `READ` is `Q` -- a word character -- so the
    boundary never fires and the whole alternative fails. Adding the queue
    verbs as their OWN alternative (with the mandatory TS/TD qualifier) is the
    fix; extending the existing one to `READ(?:Q)?` would have matched
    `EXEC CICS READQ` with no queue type, which is not a valid CICS command.

    Guards both halves: the queue verbs match, and a bare `EXEC CICS READQ`
    with no TS/TD qualifier still does not.
    """
    for verb in ("READQ", "WRITEQ", "DELETEQ"):
        for qtype in ("TS", "TD"):
            text = f"EXEC CICS {verb} {qtype} QUEUE('Q') END-EXEC"
            assert COBOL_RULES["io"].search(text), f"{verb} {qtype} should record io"
        assert not COBOL_RULES["io"].search(f"EXEC CICS {verb} QUEUE('Q') END-EXEC"), (
            f"EXEC CICS {verb} without a TS/TD qualifier is not a valid CICS command"
        )

    # The file-control verbs must be unchanged by the new alternative.
    assert COBOL_RULES["io"].search("EXEC CICS READ DATASET('FILE') END-EXEC")
    assert COBOL_RULES["io"].search("EXEC CICS REWRITE DATASET('FILE') END-EXEC")


def test_cobol_cics_abend_is_an_abort_and_high_risk_2485():
    """#2485 routed `EXEC CICS ABEND` to `panics_and_aborts` only. Owner ruling 2026-12-29 (#12170) overturns that:
    `high_risk_execution`'s contract names what ends the process, and lists this form. `STOP RUN` is high-risk but no
    abort (owner ruling 2026-12-25: a normal end).
    """
    abend = "EXEC CICS ABEND ABCODE('X999') END-EXEC"
    assert COBOL_RULES["panics_and_aborts"].search(abend)
    assert COBOL_RULES["high_risk_execution"].search(abend)

    assert not COBOL_RULES["panics_and_aborts"].search("STOP RUN.")
    assert COBOL_RULES["high_risk_execution"].search("STOP RUN.")


def test_cobol_high_risk_execution_cancel_option_vs_verb_2990():
    """#2990: the bare CANCEL token used to fire on the CICS ABEND/HANDLE ABEND
    "CANCEL" option and on `EXEC CICS CANCEL REQID(...)` (interval control,
    concurrency's) -- 31% of the crucible's ABEND blocks read as a high-risk
    execution for terminating abnormally, not for unloading a program. The
    real COBOL CANCEL verb always takes a program-name operand.
    """
    # the ABEND itself counts once since 2026-12-29; its CANCEL option still adds nothing
    assert len(COBOL_RULES["high_risk_execution"].findall("EXEC CICS ABEND ABCODE('X999') CANCEL END-EXEC")) == 1
    assert not COBOL_RULES["high_risk_execution"].search("EXEC CICS HANDLE ABEND CANCEL\n           END-EXEC")
    assert not COBOL_RULES["high_risk_execution"].search("EXEC CICS CANCEL REQID('REQ1') END-EXEC")
    assert COBOL_RULES["concurrency"].search("EXEC CICS CANCEL REQID('REQ1') END-EXEC")
    assert COBOL_RULES["high_risk_execution"].search("CANCEL 'SUBPROG'.")
    assert COBOL_RULES["high_risk_execution"].search("CANCEL WS-PROGRAM-NAME.")


def test_cobol_func_start_excludes_reserved_verbs_and_headers():
    """
    Ambiguity sweep finding: func_start's own negative lookahead already
    structurally excludes every reserved COBOL verb/division header that
    a crude token-overlap sweep flagged as "shared" with other signatures
    (CALL, MOVE, COMPUTE, PERFORM, CLOSE, DELETE, OPEN, READ, REWRITE,
    WRITE, EXIT, GOBACK, STOP, DISPLAY, DIVISION, SECTION headers) -- these
    are false alarms from the sweep picking up func_start's own exclusion
    list text, not a real double-match risk.

    #2538 extends this same list: CEE3DMP/CEEMOUT/CEEDUMP (the `telemetry`
    rule's LE runtime diagnostic service names) share the same "bare
    token + period" shape as a paragraph header when indented into Area B,
    with nothing in the old shield to exclude them.
    """
    func_start = COBOL_RULES["func_start"]
    for reserved in (
        "       CALL 'X'.",
        "       MOVE A TO B.",
        "       PERFORM PARA-X.",
        "       DISPLAY A.",
        "       PROCEDURE DIVISION.",
        "       STOP RUN.",
        "       GOBACK.",
        "            CEE3DMP.",
        "            CEEMOUT.",
        "            CEEDUMP.",
    ):
        assert not func_start.search(reserved), f"func_start incorrectly matched reserved line {reserved!r}"


def test_cobol_redos_immunity_sweep():
    """
    ReDoS immunity sweep across cobol's remaining rules with unbounded-
    looking quantifiers, verified via a systematic scaling sweep
    (n=2000/4000/8000/16000) before writing this test.
    """
    assert_redos_immune(COBOL_RULES["args"], "USING " + "A," * 50000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["func_start"], "PARA-NAME" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["func_start"], "      " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["class_start"], "PROGRAM-ID. " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["decorators"], ">> " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["macros"], "DEFINE " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["_dependency_capture"], "COPY " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["import"], "COPY " + "A" * 100000, timeout_sec=3.0)
    for rule in ("import", "_dependency_capture"):
        assert_redos_immune(COBOL_RULES[rule], "      " + " " * 100000, timeout_sec=3.0)
        assert_redos_immune(COBOL_RULES[rule], "-INC" + " " * 100000, timeout_sec=3.0)
        assert_redos_immune(COBOL_RULES[rule], "++INCLUDE" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["doc"], "AUTHOR." + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["ownership"], "AUTHOR. " + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["generics"], "CLASS-ID. FOO USING " + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["dead_code"], "      *" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["events"], "CALL '" + "A" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["ipc_rpc_bridges"], "CALL " + " " * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert COBOL_RULES["func_start"].search("       100-PROCESS-RECORDS SECTION.")
    assert COBOL_RULES["class_start"].search("       PROGRAM-ID. MYPROG.")
    assert COBOL_RULES["time_date_logic"].search("ACCEPT WS-DATE FROM DATE.")


def test_cobol_debt_rules_ignore_hyphenated_identifiers_regression():
    """#2537: cobol's debt rules (the shared GLOBAL patterns) counted debt
    keywords embedded inside hyphenated identifiers -- the #1096 control
    corpus's `77 HACK-LEVEL PIC 9.` data item recorded fragile_debt from
    plain code and the `PROBE-TODO.` paragraph name recorded planned_debt.
    Real `* HACK:` / `* TODO:` comment markers must keep counting."""
    fragile = COBOL_RULES["fragile_debt"]
    planned = COBOL_RULES["planned_debt"]

    corpus_shaped = (
        "      * Keyword Rosetta control shell: cobol / c\n"
        "       77 HACK-LEVEL PIC 9.\n"
        "       PROBE-DEBT.\n"
        "      * HACK: shortcut kept deliberately for the rosetta corpus\n"
        "           DISPLAY HACK-LEVEL.\n"
        "       PROBE-TODO.\n"
        "      * TODO: fill in the probe body later\n"
        "           DISPLAY 'PLANNED'.\n"
    )
    assert len(fragile.findall(corpus_shaped)) == 1, "fragile_debt must count ONLY the * HACK: comment"
    assert len(planned.findall(corpus_shaped)) == 1, "planned_debt must count ONLY the * TODO: comment"

    # Realistic mainframe identifier shapes from #2537's report.
    for text in ("MOVE 1 TO BUG-COUNT.", "05 WS-FIX-FLAG PIC X.", "ADD 1 TO HACK-TOTAL."):
        assert not fragile.search(text), f"fragile_debt matched inside identifier: {text!r}"


def test_cobol_doc_excludes_author_regression():
    """
    #2672/#2661 step 2 (the #2659 shape): `AUTHOR.` was claimed by both
    `doc` and `ownership`, so an IDENTIFICATION DIVISION with an AUTHOR
    paragraph double-counted a single piece of metadata. `ownership`
    already captures the author's name, so `doc` must no longer match
    the AUTHOR paragraph at all -- only `ownership` should.
    """
    doc = COBOL_RULES["doc"]
    ownership = COBOL_RULES["ownership"]

    header = "       AUTHOR. Jane Doe."
    assert not doc.search(header), "doc must no longer claim the AUTHOR paragraph (ownership owns it exclusively)"
    assert ownership.search(header), "ownership must still capture the AUTHOR paragraph"

    # The other doc header fields, and the inline `*>` tags, are unaffected.
    assert doc.search("       DATE-WRITTEN. 2026-01-01.")
    assert doc.search("       DATE-COMPILED. 2026-01-02.")
    assert doc.search("       REMARKS. Some remark.")
    assert doc.search("       INSTALLATION. Site X.")
    assert doc.search("      *> @return something")
    # #2882 C4: the inline `*> @author` tag is ownership's too -- doc counts the block, never the author tag.
    assert not doc.search("      *> @author Joe")
    assert ownership.search("      *> @author Joe")


def test_cobol_doc_planted_construct_counts_once_regression():
    """
    #2672: the rosetta corpus plants exactly one `doc` construct per
    language post-Batch A; cobol's planted shape is a DATE-WRITTEN header
    plus one inline `*> @return` tag, which must count once each (2 total
    for the two distinct constructs), not collapse or inflate further.
    """
    doc = COBOL_RULES["doc"]
    corpus_shaped = "       IDENTIFICATION DIVISION.\n       DATE-WRITTEN. 2026-01-01.\n      *> @return something\n"
    assert len(doc.findall(corpus_shaped)) == 2

    assert_redos_immune(doc, "      *> @author" + " " * 200000, timeout_sec=3.0)


def test_cobol_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    `CALL`/`INVOKE` are call sites, not declarations, and swept up
    `END-CALL` as well (108 crucible matches on their own).

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = COBOL_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("       ENTRY 'SUBPROG'."), "secondary entry point"
    assert api.search("       LINKAGE SECTION."), "linkage section"

    # Not declarations -- must not match.
    assert not api.search("           END-CALL."), "END-CALL scope terminator"
    assert not api.search("           CALL 'CEE3ABD'."), "CALL is a call site"


# ==============================================================================
# #2804: args counts declared PARAMETERS, not USING/RETURNING clauses.
# ==============================================================================
@pytest.mark.parametrize(
    "clause,expected_operands",
    [
        # comma-SPACE separated -- the dominant real formatting. Before #2804
        # the regex captured only `WS-A,` and the whole list read as 1 operand.
        ("PROCEDURE DIVISION USING WS-A, WS-B, WS-C.", 3),
        # space separated (no commas) -- already captured, still 3.
        ("PROCEDURE DIVISION USING WS-A WS-B WS-C.", 3),
        # comma, no space.
        ("PROCEDURE DIVISION USING WS-A,WS-B,WS-C.", 3),
        # leading-comma continuation across lines (how carddemo wraps its
        # USING lists) -- crosses newlines because operands are comma-joined.
        ("CALL 'SUB' USING WS-A\n    , WS-B\n    , WS-C", 3),
        # over-capture guard (carddemo CSUTLDPY.cpy): a comma-continued list
        # with NO closing period, followed by a blank line and an IF verb,
        # must stop at the last operand and NOT swallow `IF WS-SEVERITY-N`.
        ("USING WS-A\n    , WS-B\n    , WS-C\n\n    IF WS-SEVERITY-N = 0", 3),
        # fixed-format col-73 guard (NIST CCVS IC2014.2.cbl): a space-
        # separated list with no terminating period must not bridge the wide
        # gap to the columns-73-80 program identifier (`IC2014`) and count it.
        ("CALL ID1 USING DN1 DN2 DN3 DN4" + " " * 31 + "IC2014", 4),
        # BY REFERENCE/CONTENT/VALUE are passing-mode phrases, not operands.
        ("CALL 'SUB' USING BY REFERENCE WS-A BY CONTENT WS-B.", 2),
        ("CALL 'SUB' USING BY VALUE WS-A.", 1),
        # single operand.
        ("PROCEDURE DIVISION USING ARGV-BLOCK.", 1),
        # USING + RETURNING is two clauses -> two matches -> 1 param + 1 return.
        ("PROCEDURE DIVISION USING WS-A, WS-B RETURNING WS-R.", 3),
    ],
)
def test_cobol_args_counts_operands_not_clauses(clause, expected_operands):
    """The file-level `args` signal must count the DECLARED PARAMETERS a
    USING/RETURNING list contains, not the number of clauses. The regex
    captures the whole operand list per clause (#2804 regex fix) and
    `_count_cobol_using_operands` turns each capture into an operand count,
    dropping the BY REFERENCE/CONTENT/VALUE passing-mode phrase words."""
    from gitgalaxy.core.detector import StructuralExtractor

    counter = StructuralExtractor.__new__(StructuralExtractor)
    args_pattern = COBOL_RULES["args"]
    total = sum(
        counter._count_cobol_using_operands(m.group(1) if m.lastindex else m.group(0))
        for m in args_pattern.finditer(clause)
    )
    assert total == expected_operands, f"{clause!r}: expected {expected_operands} operands, got {total}"


def test_cobol_args_regex_is_redos_immune():
    """The widened inter-operand separator (`[\\s,]*`, #2804) keeps the two
    character classes disjoint and the repetition `{0,20}`-bounded, so no
    overlapping-quantifier ambiguity is introduced."""
    assert_redos_immune(COBOL_RULES["args"], "USING " + "WS-A, " * 40)


def test_cobol_2990_redos_immunity_sweep():
    """ReDoS scaling check for every alternation #2990 widened."""
    assert_redos_immune(COBOL_RULES["concurrency"], "EXEC CICS " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["io"], "EXEC CICS " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["safety"], "EXEC CICS " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["safety"], "DFHRESP(" + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["safety_bypasses"], "GO TO " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["high_risk_execution"], "CANCEL " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["ui_framework"], "EXEC CICS SEND " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["ssr_boundaries"], "EXEC CICS WEB " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["ssr_boundaries"], "EXEC CICS DOCUMENT " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["time_date_logic"], "FUNCTION " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["scientific"], "FUNCTION " + "X" * 100000, timeout_sec=3.0)
    assert_redos_immune(COBOL_RULES["telemetry"], "EXEC CICS " + "X" * 100000, timeout_sec=3.0)

    # sanity: real positives still match after the sweep
    assert COBOL_RULES["concurrency"].search("EXEC CICS RUN TRANSID('T') END-EXEC")
    assert COBOL_RULES["safety"].search("DFHRESP(NORMAL)")
    assert COBOL_RULES["high_risk_execution"].search("CANCEL 'SUBPROG'.")


def test_cobol_calls_out_strict():
    """
    Epic #3264: Asserts that COBOL extracts targets from PERFORM/CALL (GO TO: #3362),
    not from the generic name() parenthesis fallback which falsely captured
    intrinsics and array subscripts.
    """
    cobol = LANGUAGE_DEFINITIONS["cobol"]
    calls_out = cobol["rules"]["calls_out"]

    # 1. Signature Tests (Positive matches)
    assert calls_out.findall("PERFORM 310-CRUNCH-LOOP") == ["310-CRUNCH-LOOP"]
    assert calls_out.findall("CALL 'SUBPROG' USING ARGV") == ["SUBPROG"]
    assert calls_out.findall('CALL "SUBPROG"') == ["SUBPROG"]
    assert calls_out.findall("INVOKE WS-ACCT 'debit' USING X") == ["debit"]  # owner ruling 2026-12-29
    # #3362: GO TO is a transfer, not a call (contract C4) -- it has its own rule.
    assert calls_out.findall("GO TO ERROR-ROUTINE") == []
    transfers = cobol["rules"]["_transfers_out"]
    assert transfers("GO TO ERROR-ROUTINE") == ["ERROR-ROUTINE"]  # a line scanner (#10731)
    assert transfers("WHENEVER SQLERROR GO TO ERR-PARA") == []

    # 2. Negative Tests (Issue #3202)
    assert calls_out.findall("WS-TAB(I)") == []  # no subscript captured
    assert calls_out.findall("FUNCTION CURRENT-DATE()") == []  # no intrinsics

    # 3. ReDoS Scale Testing
    # Verify the pattern is O(n) linear against adversarial repetition
    payload = "PERFORM " + ("A-" * 10000)
    assert_redos_immune(calls_out, payload)
