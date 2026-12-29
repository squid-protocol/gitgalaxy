"""
Ada/SPARK strict structural-signature coverage (issue #76, epic #75). See
gitgalaxy/standards/how_to_add_a_language.md's Strict Testing & Crucible
Verification Framework for the methodology -- this is a separate adversarial
pass against the signatures registered in language_standards.py, not a
continuation of the generation work itself.
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _ada_unit_ends
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._lazy_re import is_pattern  # #3914: rules compile lazily

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

_TESTS_DIR = str(Path(__file__).resolve().parents[2])
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from _timing import assert_cpu_below, assert_scales_linearly  # noqa: E402 # type: ignore

ADA = LANGUAGE_DEFINITIONS["ada"]
ADA_RULES = ADA["rules"]

# ==============================================================================
# TEST 1: PER-SIGNATURE POSITIVE/NEGATIVE COVERAGE
# One entry per non-None rule key, using realistic Ada/SPARK snippets.
# ==============================================================================
_ADA_SIMPLE_CASES = [
    ("branch", "if X > 0 then", "X := 5;"),
    ("short_circuit", "X := A and then B;", "X := 5;"),  # two-word short-circuit form (#8862)
    ("args", "procedure Foo (X : Integer) is", "X := 5;"),
    ("structural_boundaries", "begin", "X := 5;"),
    ("structural_boundaries", "package Foo is", "X := 5;"),
    ("func_start", "procedure Foo is", "procedure Foo is abstract;"),
    ("class_start", "type Foo is tagged record", "type Foo is range 1 .. 10;"),
    ("safety", "exception", "X := 5;"),
    ("safety", "type Celsius is range -273 .. 1000;", "X := 5;"),  # #76's own "type ... is range" ask
    ("safety", "pragma Assert (X > 0);", "pragma Pack;"),  # scoped safety-pragma vocabulary, not bare "pragma"
    ("safety_bypasses", "Unchecked_Conversion", "X := 5;"),
    ("high_risk_execution", "OS_Exit (1);", "X := 5;"),
    ("io", 'Ada.Text_IO.Open (F, In_File, "data.txt");', "X := 5;"),
    ("api", "package Foo is", "package body Foo is"),
    ("state_mutation", "X := 5;", "X = 5"),
    ("dead_code", "-- if X > 0 then", "-- just a note"),
    ("doc", "-- @param X the input value", "-- just a note"),
    ("test", 'AUnit.Assertions.Assert (X = 5, "msg");', "X := 5;"),
    ("concurrency", "task Foo is", "X := 5;"),
    ("globals", "with Global => (Input => X);", "X := 5;"),
    ("decorators", "with Pre => X > 0", "with Ada.Text_IO;"),
    ("decorators", "with Refined_Global => null", "with Ada.Text_IO;"),  # SPARK refinement aspect
    ("decorators", "pragma SPARK_Mode (On);", "X := 5;"),  # pragma form, distinct from `with SPARK_Mode`
    ("generics", "generic", "X := 5;"),
    ("generics", "package Stacks is new Generic_Stack (Integer);", "type Dog is new Animal with record"),
    ("comprehensions", "for all X in 1 .. 10 => X > 0", "X := 5;"),
    ("scientific", "Ada.Numerics.Elementary_Functions", "X := 5;"),
    ("reflection_metaprogramming", "Obj'Class", "X := 5;"),
    ("import", "with Ada.Text_IO;", "with Pre => X > 0;"),
    ("ownership", "-- Author: Jane Doe", "-- just a note"),
    ("planned_debt", "-- TODO: fix this", "-- done"),
    ("fragile_debt", "-- HACK: workaround", "-- clean"),
    ("hardcoded_secrets", 'Password : constant String := "hunter2xyz123";', "X := 5;"),
    ("spec_exposure", "[SPEC-123]", "-- just a note"),
    ("events", "accept Foo do", "X := 5;"),
    ("macros", "#if DEBUG", "X := 5;"),
    ("pointers", "Foo'Access", "X := 5;"),
    ("pointers", "type Ptr is access Integer;", "X := 5;"),
    ("memory_alloc", "X := new Integer;", "X := 5;"),
    ("inline_asm", 'System.Machine_Code.Asm ("nop");', "X := 5;"),
    ("telemetry", 'GNATCOLL.Traces.Trace (Handle, "msg");', "X := 5;"),
    ("debug_prints", 'Put_Line ("hello");', "X := 5;"),
    ("explicit_casts", "Integer'(X)", "X := 5;"),
    ("panics_and_aborts", "raise Constraint_Error;", "X := 5;"),
    ("panics_and_aborts", "abort Worker_Task;", "X := 5;"),
    ("thread_sleeps", "delay 1.0;", "X := 5;"),
    ("bitwise_ops", "Shift_Left (X, 2)", "X := 5;"),
    ("bitwise_ops", "X := A xor B;", "X := 5;"),
    ("sync_locks", "protected Foo is", "X := 5;"),
    ("immutability_locks", "X : constant Integer := 5;", "X : Integer := 5;"),
    ("cleanup", "Ada.Unchecked_Deallocation", "X := 5;"),
    ("cleanup", "Finalize (Obj);", "X := 5;"),
    ("encapsulation", "private", "X := 5;"),
    ("listeners", "entry Foo;", "X := 5;"),
    ("test_skip", "-- SKIP: flaky on hardware-in-the-loop rig", "-- just a note"),
    ("serialization_parsing", "GNATCOLL.JSON.Create", "X := 5;"),
    ("regex_execution", "GNAT.Regpat.Match (Pattern, Data)", "X := 5;"),
    ("time_date_logic", "Ada.Calendar.Clock", "X := 5;"),
    ("ipc_rpc_bridges", "pragma Remote_Call_Interface;", "X := 5;"),
]


@pytest.mark.parametrize("signature,positive,negative", _ADA_SIMPLE_CASES)
def test_ada_signature_positive_and_negative(signature, positive, negative):
    pattern = ADA_RULES[signature]
    assert pattern is not None, f"ada's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"ada {signature!r} failed to match its own documented positive case: {positive!r}"
    if negative is not None:
        assert not pattern.search(negative), f"ada {signature!r} incorrectly matched an excluded case: {negative!r}"


# ==============================================================================
# TEST 2: SCHEMA COMPLETENESS (Rule 4 / how_to_add_a_language.md Step 4 item 9)
# Every baseline key from the OUTPUT SCHEMA must be present -- either a real
# pattern or an explicit None -- never silently absent.
# ==============================================================================
_BASELINE_KEYS = [
    "calls_out",  # Epic #3264
    "_calls_out_ignore",
    "_calls_out_rewrite",
    "branch", "short_circuit", "args", "structural_boundaries", "func_start", "class_start",
    "safety", "safety_bypasses", "high_risk_execution", "io", "api",
    "state_mutation", "dead_code", "doc", "test",
    "concurrency", "ui_framework", "closures", "globals", "decorators",
    "generics", "comprehensions", "scientific", "reflection_metaprogramming",
    "import", "_dependency_capture", "ownership",
    "planned_debt", "fragile_debt", "hardcoded_secrets", "spec_exposure",
    "ssr_boundaries", "events", "dependency_injection",
    "macros", "pointers", "memory_alloc", "inline_asm",
    "telemetry", "debug_prints", "explicit_casts", "panics_and_aborts",
    "thread_sleeps", "bitwise_ops", "sync_locks", "immutability_locks",
    "cleanup", "encapsulation", "listeners", "test_skip",
    "serialization_parsing", "regex_execution", "time_date_logic", "ipc_rpc_bridges",
    "auth_middleware",
    "system_config_mutation",
]  # fmt: skip

_EXPECTED_NONE_KEYS = {
    "ui_framework",
    "closures",
    "ssr_boundaries",
    "dependency_injection",
    "auth_middleware",
    "system_config_mutation",
}


def test_ada_schema_completeness():
    missing = set(_BASELINE_KEYS) - set(ADA_RULES.keys())
    assert not missing, f"ada rules dict is missing baseline keys entirely (not even None): {missing}"
    # _declaration_capture (#3641): the library unit a file declares, which a `with` names.
    # _calls_out_pre_shield (#10128): hides attribute ticks from the call shield.
    # _calls_out_file_pass (#10713): array elements, conversions and package aliases, read with the whole file.
    helpers = {"_line_gates", "_declaration_capture", "_calls_out_pre_shield", "_calls_out_file_pass"}
    extra = set(ADA_RULES.keys()) - set(_BASELINE_KEYS) - helpers
    assert not extra, f"ada rules dict has unexpected keys not in the baseline schema: {extra}"


def test_ada_none_keys_are_genuinely_inapplicable_not_accidental():
    """
    Strict Feature Parity (Rule 4): every None key should be an intentional
    "this doesn't exist in Ada" call, not an accidental gap. Cross-checked
    against the rationale comments left in the dict itself.
    """
    actual_none = {k for k, v in ADA_RULES.items() if v is None}
    assert actual_none == _EXPECTED_NONE_KEYS, f"unexpected set of None keys: {actual_none ^ _EXPECTED_NONE_KEYS}"


def test_ada_spark_refinement_aspects_register_as_decorators_not_silently_invisible():
    """
    Coverage gap found and fixed before merging #1140: the "& SPARK" half of
    #76's title wasn't fully honored -- the aspect-mark vocabulary shared by
    decorators/import/_dependency_capture only covered the foundational
    SPARK contract aspects (Pre/Post/Global/Depends/SPARK_Mode), not the
    data-flow *refinement* aspects (Abstract_State/Initializes/
    Refined_Global/Refined_Post/Refined_State/Refined_Depends) used to
    formally model a package's private state for the prover -- common in
    real SPARK code. These didn't misfire as false imports (the `=>` breaks
    import's required trailing-`;` grammar shape either way), they were
    just invisible to every signature. Also covers the `pragma SPARK_Mode
    (On);` form, structurally distinct from the `with SPARK_Mode => On`
    aspect form -- both are real and common.
    """
    decorators = ADA_RULES["decorators"]
    import_rule = ADA_RULES["import"]

    for aspect in (
        "Abstract_State",
        "Initializes",
        "Refined_Global",
        "Refined_Post",
        "Refined_State",
        "Refined_Depends",
    ):
        payload = f"with {aspect} => null"
        assert decorators.search(payload), f"decorators failed to recognize SPARK refinement aspect: {aspect!r}"
        assert not import_rule.search(payload + ";"), f"import incorrectly matched refinement aspect: {aspect!r}"

    assert decorators.search("pragma SPARK_Mode (On);"), "decorators must recognize the pragma form of SPARK_Mode"
    assert decorators.search("pragma SPARK_Mode (Off);")


# ==============================================================================
# TEST 3: LEXICAL-FAMILY SANITY CHECK (Step 4 item 8)
# Ada has no block-comment form; confirm Prism.split_streams() actually
# strips `--` comments and leaves real code (including string literals that
# themselves contain `--`) intact, using the real engine end-to-end rather
# than trusting the family label alone.
# ==============================================================================
def test_ada_lexical_family_is_correctly_wired_not_just_labeled():
    """
    Regression guard for a real pipeline-level bug this addition avoided:
    epic #75/#76 both label Ada's family "hybrid_dash", but that name was
    never registered anywhere in gitgalaxy_config.py's
    LEXICAL_FAMILY_HEURISTICS or prism.py's family-dispatch logic. Using it
    verbatim would have silently produced a family with NO delimiters wired
    up at all -- Prism's generic stripper falls through with an empty
    pattern and returns the text completely unstripped, corrupting every
    downstream signature count with comment noise. Registered
    "line_exclusive_dash" instead (single `--` delimiter, no block form)
    and wired it into prism.py's _compile_regex_matrix -- this test proves
    the wiring actually works end-to-end, not just that the config key
    exists.
    """
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS as LANG_DEFS

    assert ADA["lexical_family"] == "line_exclusive_dash"
    assert "line_exclusive_dash" in LEXICAL_FAMILY_HEURISTICS["lexical_families"]
    assert LEXICAL_FAMILY_HEURISTICS["lexical_families"]["line_exclusive_dash"]["delimiters"] == ["--"]

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANG_DEFS)
    sample = (
        "with Ada.Text_IO; use Ada.Text_IO;\n\n"
        "procedure Demo is\n"
        "begin\n"
        "   --  A header comment describing the call below\n"
        '   Put_Line ("Use -- for comments in Ada");  -- trailing comment\n'
        "end Demo;\n"
    )
    result = prism.split_streams(sample, "ada")

    assert "A header comment describing the call below" in result["comment_stream"]
    assert "trailing comment" in result["comment_stream"]
    # the real comment lines must be gone from the code stream...
    assert "A header comment describing the call below" not in result["code_stream"]
    # ...but a string literal that merely *contains* "--" must survive intact.
    assert 'Put_Line ("Use -- for comments in Ada");' in result["code_stream"]
    assert "with Ada.Text_IO; use Ada.Text_IO;" in result["code_stream"]


def test_ada_line_exclusive_dash_does_not_leak_into_shared_line_exclusive_family():
    """
    The new family must be additive, not a mutation of the pre-existing
    shared "line_exclusive" family several other languages (Perl, Assembly,
    ...) already depend on -- confirms `--` was never added to that shared
    delimiter list (which would silently truncate any of those languages'
    real code containing a literal `--`, e.g. Perl's `$x--;`).
    """
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    shared = LEXICAL_FAMILY_HEURISTICS["lexical_families"]["line_exclusive"]["delimiters"]
    assert "--" not in shared, "`--` leaked into the shared line_exclusive delimiter list"


# ==============================================================================
# TEST 4: SYMBOLIC-BOUNDARY AUDIT (Rule 9/10)
# Ada attributes are written as IDENTIFIER'ATTRIBUTE (a leading apostrophe,
# a non-word character) -- confirm the realistic attached form matches, not
# just an artificially spaced-out synthetic string.
# ==============================================================================
def test_ada_attribute_forms_match_realistic_attached_syntax():
    reflection = ADA_RULES["reflection_metaprogramming"]
    pointers = ADA_RULES["pointers"]
    explicit_casts = ADA_RULES["explicit_casts"]

    assert reflection.search("Some_Object'Class"), "'Class attribute must match directly attached to its prefix"
    assert reflection.search("Some_Type'Tag"), "'Tag attribute must match directly attached to its prefix"
    assert pointers.search("Handler'Access"), "'Access attribute must match directly attached to its prefix"
    assert pointers.search("Handler'Unchecked_Access")
    assert explicit_casts.search("Integer'(Compute (X))"), "qualified expression must match attached, no space"


# ==============================================================================
# TEST 5: NESTED-DELIMITER AUDIT (Rule 11)
# func_start/args allow one level of nested parens in default expressions.
# ==============================================================================
def test_ada_func_start_and_args_handle_one_level_of_nested_parens():
    func_start = ADA_RULES["func_start"]
    args = ADA_RULES["args"]

    nested = "procedure Foo (X : Integer := Compute (A, (B + C))) is"
    m = func_start.search(nested)
    assert m and m.group(1) == "Foo", "func_start choked on a one-level-nested default expression"

    m2 = args.search(nested)
    assert m2 and "X" in m2.group(1), "args choked on a one-level-nested default expression"


# ==============================================================================
# TEST 6: RE.M COMPLETENESS AUDIT (Rule 13)
# Every rule using a literal `^` outside a character class must set re.M.
# ==============================================================================
def test_ada_caret_anchored_rules_all_set_multiline_flag():
    caret_using_keys = []
    for key, pattern in ADA_RULES.items():
        if pattern is None or key.startswith("_"):
            continue
        # Excludes `^` immediately after `[` (negated-class opener, e.g.
        # `[^()]` in args/func_start's nested-paren capture) -- that's not a
        # line-start anchor, it's the negation operator inside a bracket
        # expression, and Rule 13 only concerns the former.
        if is_pattern(pattern) and re.search(r"(?<!\\)(?<!\[)\^", pattern.pattern):
            caret_using_keys.append(key)

    assert caret_using_keys, (
        "expected at least one ^-anchored rule (import/ownership/macros) -- audit is a no-op otherwise"
    )
    for key in caret_using_keys:
        assert ADA_RULES[key].flags & re.M, f"ada {key!r} uses ^ but doesn't set re.M -- can only match the first line"


# ==============================================================================
# TEST 7: AMBIGUITY SWEEP (Rule 6 category)
# Documents genuine, intentional double-classifications (same design already
# established for COBOL's EXEC CICS ENQ/DELAY dual-mapping) and confirms the
# deliberately-avoided false collisions actually stay separated.
# ==============================================================================
def test_ada_intentional_double_classification_sweep():
    task_decl = "task Worker is"
    assert ADA_RULES["concurrency"].search(task_decl)

    protected_decl = "protected Guard is"
    assert ADA_RULES["concurrency"].search(protected_decl)
    assert ADA_RULES["sync_locks"].search(protected_decl)

    delay_stmt = "delay 1.0;"
    assert ADA_RULES["concurrency"].search(delay_stmt)
    assert ADA_RULES["thread_sleeps"].search(delay_stmt)

    accept_stmt = "accept Foo do"
    assert ADA_RULES["concurrency"].search(accept_stmt)
    assert ADA_RULES["events"].search(accept_stmt)

    entry_decl = "entry Foo;"
    assert ADA_RULES["concurrency"].search(entry_decl)
    assert ADA_RULES["listeners"].search(entry_decl)

    unchecked_dealloc = "procedure Free is new Ada.Unchecked_Deallocation (Object => T, Name => T_Ptr);"
    assert ADA_RULES["cleanup"].search(unchecked_dealloc)
    assert ADA_RULES["generics"].search(unchecked_dealloc), (
        "generic instantiation form should also register as generics"
    )

    range_type = "type Celsius is range -273 .. 1000;"
    assert ADA_RULES["safety"].search(range_type)
    assert ADA_RULES["class_start"] and not ADA_RULES["class_start"].search(range_type), (
        "a plain range type is not a tagged type -- must not double up on class_start"
    )


def test_ada_generics_instantiation_does_not_collide_with_tagged_type_derivation():
    """
    Both generic instantiation (`package X is new Y (...)`) and tagged-type
    derivation (`type Dog is new Animal with ...`) share the two words
    "is new", but are structurally different constructs. generics is scoped
    to `package|procedure|function NAME is new` specifically so it does NOT
    fire on a tagged-type derivation, and class_start's tagged-type pattern
    does NOT fire on a generic instantiation.
    """
    instantiation = "package Integer_Stack is new Stacks (Integer);"
    derivation = "type Dog is new Animal with record"

    assert ADA_RULES["generics"].search(instantiation)
    assert not ADA_RULES["generics"].search(derivation), "generics incorrectly fired on tagged-type derivation"

    assert ADA_RULES["class_start"].search(derivation)
    assert not ADA_RULES["class_start"].search(instantiation), "class_start incorrectly fired on generic instantiation"


@pytest.mark.parametrize(
    "decl",
    [
        "type Root (<>) is tagged private;",
        "type Root (N : Natural) is tagged record",
        "type State (Name_Len : Natural) is new Dependency (Name_Len) with record",
        "type State\n  (Name_Len : Natural)\n  is new Dependency (Name_Len)\n  with record",
        "type Shape is interface;",
        "type Shape is limited interface;",
        "type Both is task interface;",
        "type Circle is new Root and Shape with record",
        "type Circle is new Root and Shape and Other with private;",
    ],
)
def test_ada_class_start_discriminant_and_interface_forms(decl):
    """#11125: a discriminant part and an interface type are tagged-type declarations the oracle reads."""
    assert ADA_RULES["class_start"].search(decl), decl


@pytest.mark.parametrize(
    "decl",
    [
        "type Buffer (N : Natural) is record",  # untagged discriminated record
        "type Buffer (N : Natural) is private;",
        "type Idx is range 1 .. 10;",
        "package P is new Gen (Integer);",
        "function F is new Gen (Integer);",
        "-- type Foo is a tagged note",
        "type Color is (Red, Green);",
        "X : Interface_Count := 0;",
    ],
)
def test_ada_class_start_discriminant_and_interface_decoys(decl):
    """An untagged discriminated record, a plain private type, an instantiation and an identifier are not tagged types."""
    assert not ADA_RULES["class_start"].search(decl), decl


def test_ada_class_start_discriminant_is_redos_immune():
    for payload in (
        "type Foo (" + "A" * 200000,
        "type Foo is new Bar (" + "(" * 50000,
        "type Foo is new " + "A and " * 50000,
    ):
        assert_redos_immune(ADA_RULES["class_start"], payload, timeout_sec=3.0)


def test_ada_explicit_casts_vs_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (already found in C:
    cast syntax overlapping pointer-asterisk repetition). Ada's
    explicit_casts uses the qualified-expression `Type'(Expr)` form and
    pointers uses access-type/`'Access` syntax -- structurally distinct.
    """
    explicit_casts = ADA_RULES["explicit_casts"]
    pointers = ADA_RULES["pointers"]

    qualified = "Integer'(X)"
    assert explicit_casts.search(qualified)
    assert not pointers.search(qualified)

    access_attr = "Handler'Access"
    assert pointers.search(access_attr)
    assert not explicit_casts.search(access_attr)


def test_ada_import_and_decorators_share_exclusion_vocabulary_without_collision():
    """
    import/_dependency_capture and decorators are two sides of the same
    lexical fork (both start with the `with` keyword) -- confirm they
    partition realistically, not just that each individually passes its own
    simple case.
    """
    plain_import = "with Ada.Text_IO;"
    aspect_clause = "with Pre => X > 0"

    assert ADA_RULES["import"].search(plain_import)
    assert not ADA_RULES["decorators"].search(plain_import)

    assert ADA_RULES["decorators"].search(aspect_clause)
    assert not ADA_RULES["import"].search(aspect_clause)


# ==============================================================================
# TEST 8: REDOS ADVERSARIAL SWEEP (Rule 5/14), scaling-verified
# ==============================================================================
def test_ada_redos_immunity_sweep():
    assert_redos_immune(ADA_RULES["func_start"], "procedure Foo (" + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["func_start"], "procedure Foo with " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["class_start"], "type Foo is new " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["args"], "procedure Foo (" + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["import"], "with " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["_dependency_capture"], "with " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["decorators"], "with " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(
        ADA_RULES["hardcoded_secrets"], "password : constant String := " + "A" * 200000, timeout_sec=3.0
    )
    assert_redos_immune(ADA_RULES["macros"], "#if " + "A" * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["ownership"], "-- Author:" + " " * 200000, timeout_sec=3.0)
    assert_redos_immune(ADA_RULES["dead_code"], "--" + " " * 200000, timeout_sec=3.0)

    # sanity: everything still matches its real positive case after the sweep
    assert ADA_RULES["func_start"].search("procedure Foo is")
    assert ADA_RULES["class_start"].search("type Foo is tagged record")
    assert ADA_RULES["import"].search("with Ada.Text_IO;")


def test_ada_func_start_stays_linear_on_a_long_with_aspect_run():
    """
    Bounds the one genuinely payload-shaped quantifier in func_start: the
    `with`-aspect segment between the profile and "is".

    #2901: this was a geometric-scaling ratio (`timings[-1] < timings[0] *
    8 + 0.05` over n=2000/4000/8000) built from single unrepeated
    `perf_counter()` samples -- the same wall-clock-ratio-on-a-shared-runner
    shape as the two asserts #2901 reports flaking on macOS.

    Measured while replacing it (2026-09-09): every sample was
    sub-millisecond, so the additive 0.05 floor was deciding the result,
    not the ratio. And the ratio had little to detect here -- the aspect
    segment is LAZY and this payload has a single start position, so even
    with the bound removed entirely (`[^;{}]{0,300}?` -> `[^;{}]*?`) the
    pattern still scales linearly: 0.0002s / 0.0004s / 0.0007s / 0.0014s at
    n=2000/4000/8000/16000. So this site has no reachable quadratic
    regression for a ratio to catch.

    What is left worth pinning is a plain ceiling on the cost of a long
    aspect run, which an absolute bound on a much larger payload states
    directly and deterministically.
    """
    func_start = ADA_RULES["func_start"]
    assert_redos_immune(func_start, "procedure Foo with " + "A" * 200000, timeout_sec=3.0)

    # the bounded segment must not have cost the rule its real positive case
    assert func_start.search("procedure Foo is")


# ==============================================================================
# #2692: A TYPED PARAMETER IS ONE ARGUMENT, NOT THREE
# ==============================================================================
def test_ada_typed_parameter_counts_as_one_argument():
    """
    detector.py's comma-free fallback whitespace-split `Env : Integer` into
    ["Env", ":", "Integer"], so every ada probe function measured args = 3
    against one planted parameter. Ada separates parameters with SEMICOLONS,
    so the two-parameter form scored six.
    """
    from gitgalaxy.core.detector import StructuralExtractor

    count = StructuralExtractor._count_space_separated_args
    assert count("Env : Integer") == 1
    assert count("X : Integer; Y : Integer") == 2
    assert count("X, Y : Integer") == 1, "one shared-type segment, commas handled upstream"


def test_ada_argument_fallback_does_not_regress_space_separated_languages():
    """
    The fallback exists for Lisp/Scheme/shell, whose parameters really are
    space-separated -- and Scheme identifiers may legally contain a bare colon
    (`foo:bar`), which must NOT read as a type annotation.
    """
    from gitgalaxy.core.detector import StructuralExtractor

    count = StructuralExtractor._count_space_separated_args
    assert count("arg1 arg2") == 2
    assert count("a b c") == 3
    assert count("foo:bar baz:qux") == 2
    assert count("") == 0
    assert count("self") == 1


def test_ada_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A subprogram declared at column 0 is a library-level compilation unit,
    visible to anything that `with`s it; the old rule could only see a package
    spec, which lives in a separate `.ads` file.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = ADA_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("procedure Probe_Globals (Env : Integer) is"), "library-level procedure"
    assert api.search("function Compute (X : Integer) return Integer is"), "library-level function"
    assert api.search("package Foo is"), "package spec (kept)"

    # Not declarations -- must not match.
    assert not api.search("   procedure Helper (X : Integer) is"), "nested (body-local) procedure"
    assert not api.search("package body Foo is"), "package body"


def test_ada_calls_out_strict():
    """Epic #3264 Phase 3: Ada calls_out extraction and ignore tuning."""
    from _strict_harness import assert_redos_immune
    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    ada = LANGUAGE_DEFINITIONS["ada"]
    calls_out = ada["rules"]["calls_out"]

    assert calls_out.groups == 1

    code = """
procedure test_ada is
begin
    pragma Volatile (Region);
    pragma Suppress (All_Checks);
    delay(10);
    raise(Error);
    
    Probe_Branch(1);
    Probe_Io(1);
    Ada.Text_IO.Open (File);
    Read(1);
end test_ada;
"""
    extractor = StructuralExtractor("ada", {"ada": ada})
    res = extractor.splice(code, "")
    calls = res["functions"][0]["calls_out_to"]

    assert "Probe_Branch" in calls
    assert "Probe_Io" in calls
    assert "Open" in calls
    assert "Read" in calls

    assert "Volatile" not in calls
    assert "Suppress" not in calls
    assert "delay" not in calls
    assert "raise" not in calls

    payload = "pragma" + (" " * 10000) + "("
    assert_redos_immune(calls_out, payload)


# ==============================================================================
# #10128: parameterless procedure and entry call statements (`Report;`, `Set.Clear;`)
# ==============================================================================
def _unit_calls(body: str) -> dict:
    code = "procedure P is\nbegin\n" + body + "\nend P;\n"
    functions = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}["P"]


@pytest.mark.parametrize(
    "body",
    [
        "Run;",
        "X := 1;  Run;",
        "<<Again>> Run;",
        "if A then Run; end if;",
        "if A then null; elsif B then Run; end if;",
        "if A then null; else Run; end if;",
        "for I in R loop Run; end loop;",
        "Outer : loop Run; end loop Outer;",
        "begin Run; end;",
        "accept Go do Run; end Go;",
        "select Run; or delay 1.0; end select;",
        "case K is when A | B => Run; when others => null; end case;",
        "case K is when T'Pos (A) .. 9 => Run; end case;",
        "null;\nexception\n   when E : others => Run;",
        "-- a note\n   Run\n   ;",
        "Y := T'Image (1) & '(' & ';';\n   Run;",
    ],
)
def test_ada_bare_call_statement_is_a_call_in_every_statement_position(body):
    assert "Run" in _unit_calls(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body",
    [
        "Y := A and then Run;",
        "Y := A or else Run;",
        "Y := A or Run;",
        "Y := Run;",
        "return Run;",
        "raise Run;",
        "abort Run;",
        "requeue Run;",
        "goto Run;",
        "exit Run;",
        "delay Run;",
        "pragma Pure; use Run;",
        "declare X : Run; begin null; end;",
        "declare X : constant Pkg.Run; begin null; end;",
        "declare procedure Run; begin null; end;",
        "declare type T is new Run; begin null; end;",
        "loop null; end loop Run;",
        "Run.all;",
        "X := (Convention => Run);",
        "declare procedure Q with Convention => Run; begin null; end;",
        "X := (case K is when A => 1) with Check => Run;",
        'Put ("; Run;");',
        "null; -- then Run;",
        # #10128: a name that starts with an applied one, where no statement starts or no `;` follows it
        "Y := F (X).Run;",
        "return F (X).Run;",
        "raise F (X).Run;",
        "exit when F (X).Run;",
        "delay F (X).Run;",
        "F (X).Run := 1;",
        "Y := A and then F (X).Run;",
        "Y := A or else F (X).Run;",
        "declare G : F (X).Run; begin null; end;",
        "declare procedure Q renames F (X).Run; begin null; end;",
        "declare type T is new F (X).Run; begin null; end;",
        "declare procedure Q with Pre => F (X).Run; begin null; end;",
        "P ((if C then F (X).Run));",
        "P (if C then A else F (X).Run);",
        "F (X).Run.all;",
        'Put ("F (X).Run;");',
        "null; -- F (X).Run;",
    ],
)
def test_ada_look_alike_of_a_bare_call_adds_no_edge(body):
    assert "Run" not in _unit_calls(body)["calls_out_to"]


# #10128: a name selected from an applied result is a call statement too (RM 5.1: no other statement is only a
# name). `Table (I).Run;` was once listed as a look-alike; it calls the entry or procedure `Run`.
@pytest.mark.parametrize(
    "body",
    [
        "Table (I).Run;",
        "F (X).Run;",
        "Pkg.F (X).A.Run;",
        'T.Header ("a").Header ("b)").Run;',
        "F (G (X), (Y)) (1).Run;",
        "X.all (I).Run;",
        "F (X).all.Run;",
        "T'Class (O).Run;",
        "Load_All (From   => Dir,\n             Strict => True).Run;",
        "Pkg.Flags\n     (Dir)\n     .Run;",
        "X := 1;  F (X).Run;",
        "<<Again>> F (X).Run;",
        "if A then F (X).Run; end if;",
        "if A then null; else F (X).Run; end if;",
        "for I in R loop F (I).Run; end loop;",
        "begin F (X).Run; end;",
        "case K is when A (1) | B => F (X).Run; when others => null; end case;",
    ],
)
def test_ada_call_selected_from_an_applied_result_is_a_call(body):
    assert "Run" in _unit_calls(body)["calls_out_to"]


def test_ada_reserved_statements_are_not_calls():
    assert _unit_calls("null; return; select accept Go; or terminate; end select;")["calls_out_to"] == []


def test_ada_dotted_bare_call_keeps_its_receiver():
    unit = _unit_calls("Cached_Set.Clear; Ada.Text_IO.New_Line;")
    assert unit["calls_out_to"] == ["Clear", "New_Line"]
    assert unit["calls_out_qualifiers"] == {"Clear": ["Cached_Set"], "New_Line": ["Ada.Text_IO"]}


def test_ada_bare_call_in_a_nested_unit_belongs_to_that_unit():
    code = "procedure P is\n   procedure Inner is\n   begin\n      In_Inner;\n   end Inner;\nbegin\n   Inner;\nend P;\n"
    functions = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    calls = {f["name"]: f["calls_out_to"] for f in functions}
    assert calls == {"Inner": ["In_Inner"], "P": ["Inner"]}


def test_ada_bare_call_rewrite_keeps_length_and_stays_linear():
    rewrite = ADA_RULES["_calls_out_rewrite"]
    text = "begin Run; when A => Go; X : T (1); pragma P (X); S (1 .. 2); T'Class (O); end;\n"
    assert len(rewrite(text)) == len(text)
    units = ("A;\n", "when => A;\n", "x" + " " * 200 + "\n;", "A.B.C.D.", ": A.B ", "pragma ", "type A is new ")
    units += ("subtype ", "A (1 ", ": constant " + " " * 200, "'Class ")
    # #10128: the walk back over applied names
    for unit in units + (").A;", "A (1).B;\n", "A (1).B ", "((((", ")).A", ").A" + " " * 200):
        assert_scales_linearly(
            lambda n, u=unit: rewrite(u * (n // len(u))), 50_000, 200_000, repeats=3, what=repr(unit)
        )


@pytest.mark.parametrize(
    "body",
    [
        # pragma names
        "pragma Run (This);",
        'PRAGMA\n      Run (On, "x");',
        # the subtype mark of an object or component declaration
        "declare G : Run (Kind); begin null; end;",
        "declare G : Pkg.Run (1); begin null; end;",
        "declare G : constant Run (1 .. 8) := Other; begin null; end;",
        "declare G : aliased Run\n      (Kind); begin null; end;",
        "declare G : aliased constant not null Run (Kind) := Other; begin null; end;",
        "declare type R is record F : Run (1 .. N); end record; begin null; end;",
        "declare G : Run'Class (Kind); begin null; end;",
        # type and subtype declarations
        "declare type Run (N, M : Positive) is record null; end record; begin null; end;",
        "declare type T is new Run (Kind); begin null; end;",
        "declare type T is abstract new Pkg.Run (Kind) with private; begin null; end;",
        "declare subtype T is Run (Kind); begin null; end;",
        "declare subtype Run (K : Integer) is T; begin null; end;",
        # slices and index constraints
        "Y := Run (1 .. 4);",
        "Y := R.Run (Lo .. Lo + 7);",
        "Y := R.Run (1 .. Other'Length);",
        "declare type A is array (1 .. 2) of Run (1 .. N); begin null; end;",
    ],
)
def test_ada_a_parenthesis_that_applies_nothing_adds_no_edge_10128(body):
    calls = _unit_calls(body)["calls_out_to"]
    assert "Run" not in calls


@pytest.mark.parametrize(
    "body",
    [
        "Y := Run (1);",
        "G : declare begin Run (1); end G;",
        "declare G : T := Run (1); begin null; end;",
        "declare G : constant := Run (1); begin null; end;",
        "declare G : T renames Run (1); begin null; end;",
        "declare G : Guard (Run (Base)); begin null; end;",
        "declare type T is new Base (Run (1)); begin null; end;",
        "pragma Assert (Run (X));",
        "Y := (Run (A) .. 9);",
        "Check (Run (A));",
        "Y := T'Image (Run (1));",
        "Run (X in 1 .. 9);",
        "Run (for all I in 1 .. 9 => I > 0);",
        "Run ((1 .. 3 => 0));",
        "Run (1, A (2 .. 3));",
        "for I in 1 .. Run (X) loop null; end loop;",
        # `T'Class (X)` converts to `T`'s class-wide type: it reads `T`
        "Y := Run'Class (Object);",
        "Y := Pkg.Run'CLASS (Object).Name;",
    ],
)
def test_ada_a_call_beside_a_non_call_keeps_its_edge_10128(body):
    calls = _unit_calls(body)["calls_out_to"]
    assert "Run" in calls
    assert "Class" not in calls and "CLASS" not in calls


@pytest.mark.parametrize("word", ["procedure", "function", "Range", "record", "array", "of", "ALL"])
def test_ada_a_reserved_word_before_a_parenthesis_is_no_call_10128(word):
    assert _unit_calls(f"declare X : access {word} (A : T); begin Y := Z'{word} (1); end;")["calls_out_to"] == []


@pytest.mark.parametrize(
    "expression_function",
    [
        "function Wrap (S : String) return String\n   is (Quote (S));",
        "function Wrap return Integer is (Value) with Inline;",
        "function Wrap (C : Character) return Boolean is (C = '(' or else C = ')' or else Name (\";\") = \"is (\");",
        'overriding function Wrap (S : String) return String is (String\'(Quote (S)) & ";");',
    ],
)
def test_an_expression_function_ends_at_its_semicolon_10128(expression_function):
    source = (
        "procedure Outer is\n   "
        + expression_function
        + "\n   X : Integer := 0;\nbegin\n   After_It;\n   Server.Stop;\nend Outer;\n"
    )
    out = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code_stream=source, comment_stream="")
    units = {f["name"]: f for f in out["functions"]}
    assert {"After_It", "Stop"} <= set(units["Outer"]["calls_out_to"])
    assert not {"After_It", "Stop"} & set(units["Wrap"]["calls_out_to"])


# #10128: an attribute or qualification tick is no character literal (the shield used to pair two of them)
@pytest.mark.parametrize(
    "body",
    [
        "Y := A'First + Run (1) + B'Last;",
        "if S'Length > 0 and then Run (S) = T'First then null; end if;",
        "Y := T'(Run (1)) & U'Image;",
        "H := Ptr.all'Access; Y := Run (1); N := T'Size;",
        "N := \"ab\"'Length + Run (1) + T'Size;",
        "C := '('; Y := Run (1); D := ')';",
        "C := ';'; Y := Run (1); D := '\"'; E := '-';",
        "C := '''; Y := Run (1); D := '\\';",
        "-- it's T'First here\n   Y := Run (1);",
        'S := "it\'s"; Y := Run (1);',
        "case C is when 'a' => Y := Run (1); when others => null; end case;",
    ],
)
def test_ada_a_tick_hides_no_call_10128(body):
    assert "Run" in _unit_calls(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body",
    [
        "N := Run'Length; S := Item (A'First .. A'Last);",
        "S := \"Run (1)\"; C := 'a';",
        "C := 'a'; -- Run (1) isn't here",
        # an array indexed or sliced by its own bounds is no call
        "if Run (Run'First) = '*' then null; end if;",
        "C := Run (Run'Last - 1);",
        "S := Run (Run 'Range);",
        "C := This.Run (This.Run'Length);",
        "C := run (RUN'first);",
    ],
)
def test_ada_a_tick_adds_no_edge_10128(body):
    calls = {c.lower() for c in _unit_calls(body)["calls_out_to"]}
    assert not calls & {"run", "item"}


@pytest.mark.parametrize("body", ["C := Run (Other'First);", "C := Run (Run_It'First);", "C := X.Run (Run'First);"])
def test_ada_another_arrays_bound_is_an_argument_10128(body):
    assert "Run" in _unit_calls(body)["calls_out_to"]


def test_ada_pre_shield_keeps_length_and_stays_linear_10128():
    pre_shield = ADA_RULES["_calls_out_pre_shield"]
    source = "Y := T'(A'First) & '''; -- isn't\nS := \"it's\" & '\\';\n"
    assert len(pre_shield(source)) == len(source)
    for unit in ("A'First + ", "'a' & ", "a.", "x" + " " * 20 + "'"):
        assert_scales_linearly(lambda n, u=unit: pre_shield(u * n), 4_000, 32_000)
    rewrite = ADA_RULES["_calls_out_rewrite"]
    for unit in ("A.", "A (", "A (A'"):
        assert_scales_linearly(lambda n, u=unit: rewrite(u * n), 4_000, 32_000)


# #10128: Ada's own literal forms. `""""` is a one-character string, not a triple quote; no backslash escape.
@pytest.mark.parametrize(
    "body",
    [
        'Q := """"; Run (1); R := """";',
        'Q := """" & Name & """";\n   Run (1);\n   R := """";',
        'S := "say ""x"" now"; Run (1); T := "";',
        'S := "a\\"; Run (1); T := "b";',
        "C := '\"'; Run (1); D := '\"';",
        "C := '''; Run (1); D := ''';",
        'N := T\'Image (X) & """" & S\'Last; Run (1);',
        'N := "ab"\'Length; Run (1);',
        'S := "/*"; Run (1); T := "*/";',
        'S := "`"; Run (1); T := "`";',
        "S := \"'''\"; Run (1); T := \"'''\";",
        'S := "unterminated;\n   Run (1);\n   T := "x";',
    ],
)
def test_ada_a_literal_hides_no_call_10128(body):
    assert "Run" in _unit_calls(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body",
    [
        'S := "Run (1)";',
        'S := """Run (1)""";',
        'S := """" & "Run (1)" & """";',
        'S := """"; -- Run (1)',
        'S := "-- x"; T := "Run (1)";',
    ],
)
def test_ada_a_name_inside_a_literal_adds_no_edge_10128(body):
    assert "Run" not in _unit_calls(body)["calls_out_to"]


def _units(source: str) -> list[tuple[str, list[str]]]:
    out = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code_stream=source, comment_stream="")
    return sorted((f["name"], sorted(f["calls_out_to"])) for f in out["functions"])


def _body(name: str, call: str, declarations: str = "", closing: str | None = None) -> str:
    end = closing if closing is not None else f"end {name};"
    return f"procedure {name} is\n{declarations}begin\n   {call};\n{end}\n"


# #10128: a nested subprogram with its parent's name keeps its own `end`; the parent keeps the lines after it
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (_body("Go", "Outer_Call", _body("Go", "Inner_Call")), [["Inner_Call"], ["Outer_Call"]]),
        (_body("Go", "Outer_Call", _body("GO", "Inner_Call")), [["Inner_Call"], ["Outer_Call"]]),
        (_body("Go", "Outer_Call", _body("Go", "Inner_Call"), "end Pkg.Go;"), [["Inner_Call"], ["Outer_Call"]]),
        (_body("Go", "Outer_Call", _body("Go", "Mid_Call", _body("Go", "Deep_Call"))),
         [["Deep_Call"], ["Mid_Call"], ["Outer_Call"]]),
        (_body("Go", "First_Call") + _body("Go", "Second_Call"), [["First_Call"], ["Second_Call"]]),
        (_body("Go", "Outer_Call", "function Go return T is (Value (1));\n"), [["Outer_Call"], ["Value"]]),
        (_body("Go", "Outer_Call", "procedure Go is separate;\n"), [[], ["Outer_Call"]]),
    ],
)  # fmt: skip
def test_ada_a_nested_unit_with_its_parents_name_10128(source, expected):
    units = _units(source)
    found = [calls for _, calls in units]
    for calls in expected:
        if calls:
            assert calls in found, units
    assert sum("Outer_Call" in calls for calls in found) <= 1, units


@pytest.mark.parametrize("formal", ["with procedure Go is <>;", "with procedure Go is Default_Go;"])
def test_ada_a_formal_subprogram_takes_no_end_10128(formal):
    source = "generic\n   " + formal + "\n" + _body("Go", "Real_Call")
    assert ["Real_Call"] in [calls for _, calls in _units(source)]


def test_ada_unit_ends_stay_linear_10128():
    def nested(n: int) -> None:
        text = "procedure Go is begin\n" * n + "end Go;\n" * n
        _ada_unit_ends(text, list(ADA_RULES["func_start"].finditer(text)))

    # #10251: the small case is 50+ ms of CPU, so a loaded runner cannot skew the denominator
    assert_scales_linearly(nested, 16_000, 64_000)


# #10128: subprogram headers. A body with any return form or an operator name is its own unit, so its calls
# are its own and not its parent's.
@pytest.mark.parametrize(
    ("header", "name"),
    [
        ("function Make (X : T) return access T", "Make"),
        ("function Make (X : T) return access all T", "Make"),
        ("function Make (X : T) return access constant T", "Make"),
        ("function Make (X : T) return not null access Pkg.T", "Make"),
        ("function Make (X : T) return not null Pkg.T", "Make"),
        ("function Make (X : T) return T'Class", "Make"),
        ("function Make (X : T) return Pkg.T'Base", "Make"),
        ("function Make return access T'Class", "Make"),
    ]
    + [
        (f'function "{op}" (L, R : T) return Boolean', f'"{op}"')
        for op in ("=", "/=", "<", "<=", ">", ">=", "+", "-", "&", "*", "/", "**")
        + ("and", "or", "xor", "mod", "rem", "abs", "not", "AND")
    ],
)
@pytest.mark.parametrize("form", ["body", "expression"])
def test_ada_every_header_form_is_a_unit_that_keeps_its_calls_10128(header, name, form):
    if form == "body":
        declaration = f"{header} is\nbegin\n   return Inner_Call (X);\nend {name};\n"
    else:
        declaration = f"{header} is (Inner_Call (X));\n"
    source = _body("Outer", "Outer_Call", declaration)
    assert _units(source) == sorted([("Outer", ["Outer_Call"]), (name, ["Inner_Call"])])


# #10128: an operator is applied infix, so no mention of its quoted name is no evidence that it is dead
def test_ada_an_operator_function_is_not_reported_unreferenced_10128():
    source = _body("Outer", "Helper", 'function "<" (L, R : T) return Boolean is (L.Key < R.Key);\n')
    out = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code_stream=source, comment_stream="")
    assert {f["name"]: f.get("usage_status", 0) for f in out["functions"]}['"<"'] == 0


# #10128: a header with no body declares a name, and `accept` names the entry it accepts: neither is a call
@pytest.mark.parametrize(
    "declaration",
    [
        "procedure Decl (X : Integer);",
        "function Decl (X : Integer) return Integer;",
        "function Decl (S : String) return String renames Other.Thing;",
        "procedure Decl (X : Integer) is null;",
        "procedure Decl (X : Integer) is abstract;",
        "overriding procedure Decl (X : Integer);",
        "function Decl (X : Integer) return Integer with Import;",
        "procedure Pkg.Decl (X : Integer);",
        "entry Decl (X : Integer);",
        "entry Decl (Positive) (X : Integer);",
        "generic\n   with procedure Decl (X : Integer);\npackage G is end G;",
        'function "<" (L, R : T) return Boolean;',
        "function Decl (X : Integer) return access T;",
        "function Decl (X : Integer) return T'Class;",
    ],
)
def test_ada_a_declaration_adds_no_edge_10128(declaration):
    assert _units(_body("Outer", "Real_Call (1)", declaration + "\n")) == [("Outer", ["Real_Call"])]


@pytest.mark.parametrize(
    "body", ["accept Decl (X : Integer) do Real_Call; end Decl;", "accept Decl (1) (X : T) do Real_Call; end;"]
)
def test_ada_accept_names_no_callee_10128(body):
    assert _unit_calls(body)["calls_out_to"] == ["Real_Call"]


# #10128: what stays a call beside those headers
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (_body("Outer", "Go (1)", "procedure Decl (X : Integer := Default_Of (1));\n"), ["Default_Of", "Go"]),
        (_body("Outer", "Go (1)", "Name : constant String := Image_Of (1);\n"), ["Go", "Image_Of"]),
        (_body("Outer", "Go (new_Thing (1))"), ["Go", "new_Thing"]),
        (_body("Outer", "Table.all (Index_Of (1)) := 0"), ["Index_Of"]),
    ],
)
def test_ada_calls_beside_declarations_stay_10128(source, expected):
    assert _units(source) == [("Outer", expected)]


def test_ada_header_patterns_stay_linear_10128():
    func_start = LANGUAGE_DEFINITIONS["ada"]["rules"]["func_start"]
    for payload in (
        "function F return " + "not null " * 20000,
        "function F return access " + "a." * 40000,
        "function " * 20000,
        'function "' * 20000,
        "function\tf\twith\t" + "\t" * 20000 + "*",
        "function f with " + " " * 20000 + "*",
    ):
        assert_cpu_below(lambda p=payload: list(func_start.finditer(p)), 2.0, what="ada func_start")


# #10128: a bodiless spec with an aspect clause is no unit; its `is` is the tail of a word (`This`), not the keyword
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "package P is\n   function F (This : in out T) return Boolean\n      with Pre => This.Ok or else Bad;\n"
            "   --  doc\nend P;\n",
            [],
        ),
        ("function F (X : T) return Boolean with Inline is\nbegin\n   return G (X);\nend F;\n", [("F", ["G"])]),
        ("function F return Boolean with Pre => X is\nbegin\n   return G (1);\nend F;\n", [("F", ["G"])]),
    ],
)
def test_ada_a_spec_with_an_aspect_clause_is_no_unit_10128(source, expected):
    assert _units(source) == expected


def test_ada_unit_ends_of_a_same_name_sequence_stay_linear_10251():
    def sequence(n: int) -> None:
        text = "procedure Go is begin null; end Go;\n" * n
        _ada_unit_ends(text, list(ADA_RULES["func_start"].finditer(text)))

    assert_scales_linearly(sequence, 16_000, 64_000)


def _reference_unit_ends(text: str) -> list[int | None]:
    """The claim rule written plainly: innermost header first, each takes the first unclaimed `end <same name>;` after it."""
    headers = [(m.end(m.lastindex), m.group(m.lastindex).casefold()) for m in ADA_RULES["func_start"].finditer(text)]
    ends = [(m.start(), m.end(), m.group(1).casefold()) for m in re.finditer(r"\bend[ \t]+([A-Za-z_]\w*)[ \t]*;", text)]
    claimed: set[int] = set()
    out: list[int | None] = [None] * len(headers)
    for i in range(len(headers) - 1, -1, -1):
        after, name = headers[i]
        for k, (start, stop, end_name) in enumerate(ends):
            if end_name == name and start >= after and k not in claimed:
                claimed.add(k)
                out[i] = stop
                break
    return out


@pytest.mark.parametrize("seed", range(30))
def test_ada_unit_ends_match_the_plain_claim_rule_10251(seed):
    import random

    rng = random.Random(seed)
    names = ["Go", "Stop", "Wait"]

    def block(depth: int) -> str:
        name = rng.choice(names)
        inner = "".join(block(depth + 1) for _ in range(rng.randint(0, 2))) if depth < 3 else ""
        return f"procedure {name} is\n{inner}begin\n   null;\nend {name};\n"

    text = "".join(block(0) for _ in range(rng.randint(1, 4)))
    got = _ada_unit_ends(text, list(ADA_RULES["func_start"].finditer(text)))
    assert got == _reference_unit_ends(text)


@pytest.mark.parametrize(
    "decl",
    [
        # alire-toml_index.adb: the object is named like the callee in its own discriminant constraint
        "Enter : Directories.Guard (Directories.Enter (Directories.Parent (File_Name))) with Unreferenced;",
        "Enter : Guard (Enter (Parent (File_Name)));",
        "Enter : Directories.Guard\n        (Directories.Enter (File_Name)) with Unreferenced;",
        "G : Directories.Guard (Directories.Enter (File_Name));",
    ],
)
def test_ada_a_call_in_a_discriminant_constraint_is_an_edge_whatever_the_object_is_called_10128(decl):
    # ledger `object_declaration<non_empty_declarative_part` was judged "GitGalaxy wrong"; on re-read the
    # `Enter` the engine reports is the real call in the constraint, not the object's name
    calls = _unit_calls(f"declare {decl} begin null; end;")["calls_out_to"]
    assert "Enter" in calls
    assert "Guard" not in calls


def test_ada_an_object_name_with_a_constraint_but_no_inner_call_is_no_edge_10128():
    calls = _unit_calls("declare Enter : Directories.Guard (1 .. 4); begin null; end;")["calls_out_to"]
    assert "Enter" not in calls and "Guard" not in calls
