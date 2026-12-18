"""c strict structural-signature coverage.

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
# TEST 1: THE C/C++ K&R AMBIGUITY TRAP
# Reference: language_standards.py (Line ~1365)
# ==============================================================================
def test_c_knr_ambiguity_trap():
    """
    Proves the C/C++ function spawner does not spiral into a 32,768-permutation
    death loop when encountering the MS-DOS BEGIN macro or massive parameter gaps.
    """
    c_func = LANGUAGE_DEFINITIONS["c"]["rules"]["func_start"]

    # The Pathological String: 100 parameters, no semicolon, ending in an invalid token.
    # Without the negative lookahead and {0,150} bounds, this will freeze the CPU.
    poison_knr = "int legacy_func(a, b, c) \n" + "    int a; int b; int c;\n" * 50 + "    INVALID_MACRO"

    assert_redos_immune(c_func, poison_knr, timeout_sec=3.0)

    # Ensure it still correctly matches the MS-DOS BEGIN edge case
    valid_knr = "int legacy_func(a) \n    int a; \n BEGIN \n"
    matches = list(c_func.finditer(valid_knr))
    assert len(matches) == 1
    assert matches[0].group(1) == "legacy_func"


# ==============================================================================
# TEST 4: AMBIGUITY OVERLAP AVOIDANCE (Pointers)
# Reference: language_standards.py (Line ~1430 & 1523)
# ==============================================================================
def test_c_pointer_ambiguity_overlap():
    r"""
    Proves that O(1) alternation `(?:\s*[*&]+\s*|\s+)` successfully prevents
    exponential evaluation on massive strings of pointer asterisks.
    """
    c_api = LANGUAGE_DEFINITIONS["c"]["rules"]["api"]
    c_cast = LANGUAGE_DEFINITIONS["c"]["rules"]["explicit_casts"]

    # The Pathological String: An unclosed cast with absurd pointer depth
    poison_cast = "( int " + "* " * 200 + ") "
    poison_api = "extern int " + "* " * 200 + " var"

    assert_redos_immune(c_cast, poison_cast)
    assert_redos_immune(c_api, poison_api)


# ==============================================================================
# C: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #773, part of epic #518)
# ==============================================================================
# NOTE: filed as one of 6 new sub-issues (#773-778) after auditing and
# rejecting the epic's founding premise that C/C++/C#/COBOL/Rust/TypeScript
# already had adequate coverage -- see #518's updated "Why" section. This
# language previously had only two isolated regression tests
# (test_c_knr_ambiguity_trap covering func_start's K&R ReDoS trap, and
# test_c_pointer_ambiguity_overlap covering api/explicit_casts pointer-depth
# ReDoS), not the full per-signature template. Both are folded into this
# suite below rather than duplicated.
C_RULES = LANGUAGE_DEFINITIONS["c"]["rules"]

_C_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    # --- DEEP CASES FOR branch ---
    ("branch", "if(x) {", "ifdef FOO"),
    ("branch", "} else if (", "form_data = 1;"),
    ("branch", "case 1:", "case_name"),
    ("short_circuit", "x && y", "x & y"),
    ("branch", "a ? b : c", "int a = 1;"),
    # --- DEEP CASES FOR args ---
    ("args", "void myfunc(int (*cb)(int))", "foo(a, b);"),
    ("args", "foo(const struct foo *f)", "return (int)x;"),
    ("args", "foo(void)", "if (int a = 0)"),
    ("args", "func\n(\nint a)", "while (int x = 1)"),
    ("args", "int my_func(unsigned long int * x)", "sizeof(int)"),
    ("args", "macro_like(enum x y)", "typeof(int)"),
    ("args", "void func(char buf[10])", "_Alignof(int)"),
    # --- DEEP CASES FOR func_start ---
    ("func_start", "int main(int argc, char **argv) {", "if (x) {"),
    ("func_start", "static inline void * my_func(void) {", "int a = 1;"),
    ("func_start", "__attribute__((always_inline)) void func() {", "int foo(int a);"),
    ("func_start", "struct my_struct * get_struct(void) \n {", "void (*foo)(int a) {"),
    ("func_start", "int \n myfunc(void) \n {", "for (int i=0; i<10; i++) {"),
    ("func_start", "int old_style(a, b) int a; int b; {", "MACRO(x)\\nint x;"),
    ("func_start", "void _Generic_func() {", "return (x) {"),
    # --- DEEP CASES FOR class_start ---
    ("class_start", "struct Point {", "int x;"),
    ("class_start", "typedef struct {", "structing foo;"),
    ("class_start", "enum foo {", "instruction"),
    ("class_start", "union bar {", "unionize"),
    ("class_start", "  typedef union bar {", "reunion"),
    # --- DEEP CASES FOR structural_boundaries ---
    ("structural_boundaries", "return x;", "return_val = 1;"),
    ("structural_boundaries", "struct foo", "structured_data"),
    ("structural_boundaries", "_BitInt(32)", "voidable"),
    ("structural_boundaries", "alignas(16)", "true_story"),
    ("structural_boundaries", "typedef int my_int;", "enum_name"),
    # Original simple cases (remaining):
    ("safety", "assert(x > 0);", "x = 1;"),
    ("safety_bypasses", "strcpy(dst, src);", "memcpy(dst, src, n);"),
    ("high_risk_execution", 'system("ls");', 'printf("hi");'),
    ("io", 'fopen("file", "r");', "malloc(10);"),
    ("api", "extern int foo(void);", "static int foo(void);"),
    ("state_mutation", "x = 5;", "if (x == 5)"),
    ("dead_code", "// if (x) foo();", "// just a note"),
    ("doc", "/** @brief does X */", "// just a note"),
    ("test", "TEST(Foo, Bar) {", "x = 1;"),
    ("concurrency", "pthread_create(&t, NULL, f, NULL);", "x = 1;"),
    ("ui_framework", "GtkWidget *w;", "x = 1;"),
    ("globals", "int global_var = 5;", "if (x == 1)"),
    ("decorators", "[[nodiscard]] int foo();", "int foo();"),
    ("generics", "_Generic(x, int: 1, float: 2);", "int x;"),
    ("scientific", "sqrt(x);", "foo(x);"),
    ("reflection_metaprogramming", "#define MAX(a,b) ((a)>(b)?(a):(b))", "#define MAX 100"),
    ("import", "#include <stdio.h>", "#define FOO 1"),
    ("ownership", "// Author: Jane Doe", "// just a note"),
    ("planned_debt", "// TODO: fix this", "// done"),
    ("fragile_debt", "// HACK: workaround", "// clean"),
    ("spec_exposure", "[SPEC-123]", "// just a note"),
    ("ssr_boundaries", "FCGI_Accept();", "x = 1;"),
    ("events", "epoll_wait(fd, events, 10, -1);", "x = 1;"),
    ("dependency_injection", "plugin_register(&p);", "struct foo_ops ops;"),
    ("macros", "#define FOO 1", "int x = 1;"),
    ("pointers", "int *p = &x;", "int x = 1;"),
    ("memory_alloc", "malloc(10);", "x = 1;"),
    ("inline_asm", 'asm("nop");', "x = 1;"),
    ("telemetry", 'syslog(LOG_INFO, "msg");', "x = 1;"),
    ("debug_prints", 'printf("hi");', 'syslog(LOG_INFO, "x");'),
    ("explicit_casts", "y = (int)x;", "int x;"),
    ("panics_and_aborts", "abort();", "return 0;"),
    ("thread_sleeps", "sleep(5);", "x = 1;"),
    ("bitwise_ops", "x = a << 2;", "x = a + 2;"),
    ("sync_locks", "pthread_mutex_lock(&m);", "x = 1;"),
    ("immutability_locks", "const int x = 1;", "int x = 1;"),
    ("cleanup", "fclose(f);", 'fopen(f, "r");'),
    ("encapsulation", "static int helper(void) {", "int helper(void) {"),
    ("listeners", "signal(SIGINT, handler);", "x = 1;"),
    ("test_skip", "mock();", "test_run();"),
    ("serialization_parsing", "cJSON_Parse(str);", "x = 1;"),
    ("regex_execution", "regcomp(&re, pattern, 0);", "x = 1;"),
    ("time_date_logic", "time_t t = time(NULL);", "x = 1;"),
    ("time_date_logic", "now = time(NULL);", "now = obj.time(x);"),
    ("time_date_logic", "d = difftime(a, b);", "n = ptr->time(x);"),
    ("time_date_logic", "c = clock();", "r = runtime(x) + uptime(y);"),
    ("ipc_rpc_bridges", "pipe(fds);", "x = 1;"),
]


@pytest.mark.parametrize("signature,positive,negative", _C_SIMPLE_CASES)
def test_c_signature_positive_and_negative(signature, positive, negative):
    pattern = C_RULES[signature]
    assert pattern is not None, f"c's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"c {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"c {signature!r} incorrectly matched an excluded case: {negative!r}"


def test_c_dependency_capture_extracts_include_targets():
    dep = C_RULES["_dependency_capture"]
    m = dep.search('#include "myheader.h"')
    assert m and m.group(1) == "myheader.h"

    m2 = dep.search("#include <stdio.h>")
    assert m2 and m2.group(1) == "stdio.h"

    m3 = dep.search("#embed <data.bin>")
    assert m3 and m3.group(1) == "data.bin"


def test_c_api_declspec_and_attribute_boundary_regression():
    """
    Real bug found and fixed (Rule 9): `__declspec(dllexport)` and
    `__attribute__((visibility("default")))` both end in `)` (non-word) but
    shared a trailing `\\b` with word-ending `extern` -- `\\b` right after
    can only fire if the next char is a word character, never true for the
    realistic form (whitespace/newline before the return type follows).
    """
    old_pattern = re.compile(
        r'\b(extern|__declspec\(dllexport\)|__attribute__\(\(visibility\("default"\)\)\))\b|'
        r"^[ \t]*(?!static\b)[a-zA-Z_]\w*(?:\s*[*&]+\s*|\s+)[a-zA-Z_]\w*(?:\[[^\]]*\])?\s*=?|"
        r"^[ \t]*[a-zA-Z_]\w*(?:\s*[*&]+\s*|\s+)[a-zA-Z_]\w*\s*\([^)]*\)\s*;",
        re.M,
    )
    realistic = "__declspec(dllexport) void foo();"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    api = C_RULES["api"]
    assert api.search(realistic)
    assert api.search("extern int x;"), "the already-working extern form must still work"
    assert api.search('__attribute__((visibility("default"))) void foo();')


def test_c_scientific_cblas_prefix_boundary_regression():
    """
    Real bug found and fixed (Rule 9): `cblas_` ends in `_` (a word char)
    and was clearly intended as a prefix match for any BLAS routine
    (cblas_dgemm, cblas_sgemm, ...), but shared a trailing `\\b` with
    word-ending siblings -- real usage always continues with more word
    characters right after, so the boundary could never fire (both sides
    word chars).
    """
    old_pattern = re.compile(
        r"\b(math\.h|tgmath\.h|complex\.h|cblas_|dgemm|sin|cos|tan|exp|log|sqrt|complex|I|_Float\d+|__m\d+)\b"
    )
    realistic = "cblas_dgemm(args);"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    scientific = C_RULES["scientific"]
    assert scientific.search(realistic)
    assert scientific.search("dgemm(args);"), "the already-working bare dgemm form must still work"


def test_c_test_skip_empty_call_boundary_regression():
    """
    Real bug found and fixed (Rule 10): `mock\\(`/`fake\\(` end in a literal
    `(` but shared a trailing `\\b` with word-ending siblings -- broke on
    the truly-empty-argument call form (`mock()`), where the next char
    after `(` is `)`, not a word char.
    """
    old_pattern = re.compile(r"\b(IGNORE_TEST|test\.skip|mock\(|fake\()\b")
    realistic = "mock();"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    test_skip = C_RULES["test_skip"]
    assert test_skip.search(realistic)
    assert test_skip.search("fake();")
    assert test_skip.search("IGNORE_TEST(foo)"), "the already-working IGNORE_TEST form must still work"


def test_c_spec_exposure_redos_regression():
    """
    Real bug found and fixed (Rule 14): adjacent unbounded quantifiers with
    overlapping character sets (`\\d+` next to `[^\\]]*`) -- the same ReDoS
    shape already found and fixed independently in embedded_python, css,
    tcl, matlab, scheme, typescript, and rust earlier in this epic (the 8th
    language with this exact shape). Bounded both quantifiers.
    """
    # #2901: a scale-relative check on the PRE-FIX pattern
    #     r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)[^\]]*\]", re.I
    # used to run here, asserting it scaled ~quadratically (ratio > 2.2)
    # over a payload doubling. Removed: it timed a regex this repo no
    # longer ships, and the ratio between two sub-100ms samples is inside
    # the scheduling noise of a shared CI runner -- this family of asserts
    # went red on macOS for PRs that touched none of it. The shipped
    # pattern's immunity is asserted below as an ABSOLUTE bound inside an
    # isolated process, which is deterministic.

    spec_exposure = C_RULES["spec_exposure"]
    assert_redos_immune(spec_exposure, "[SPEC-" + " " * 100000, timeout_sec=3.0)
    assert spec_exposure.search("[SPEC-123]")
    assert spec_exposure.search("[audit]")


def test_c_explicit_casts_vs_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template: C-style cast syntax
    (e.g. `(int*)`) can overlap with pointer-asterisk repetition. Verified
    no false collision -- a bare cast without a pointer declaration doesn't
    also fire `pointers`, and a line with both a real pointer declaration
    and a cast legitimately fires both (intentional dual classification,
    not a bug).
    """
    explicit_casts = C_RULES["explicit_casts"]
    pointers = C_RULES["pointers"]

    bare_cast = "double val = (double)x;"
    assert explicit_casts.search(bare_cast)
    assert not pointers.search(bare_cast)

    cast_and_ptr = "int *y = (int*)malloc(10);"
    assert explicit_casts.search(cast_and_ptr)
    assert pointers.search(cast_and_ptr), "a real pointer declaration alongside a cast should still fire pointers"


@pytest.mark.parametrize(
    "declarator",
    [
        "void abort(void) __attribute__((noreturn));",
        "extern int f(void) __THROW;",
        "extern int f (int) __attribute__((x));",
    ],
)
def test_c_function_declarator_before_attribute_is_not_a_cast(declarator):
    """#9433: a parameter list `f(void) __attribute__(...)` is a declarator, not a cast."""
    assert not C_RULES["explicit_casts"].search(declarator)


@pytest.mark.parametrize(
    "cast",
    ["return (int) x;", "else (int) y;", "do (void) g();", "case (int) z:", "x = (int) y;"],
)
def test_c_cast_after_expression_keyword_still_counts(cast):
    """#9433: the declarator guard keeps the keywords that take an expression, so a cast after them still fires."""
    assert C_RULES["explicit_casts"].search(cast)


def test_c_func_start_vs_macros_no_false_collision():
    """
    Known ambiguity pattern from the issue template (already found in C++:
    a multi-line #define spiral hallucinating a function match). Unlike
    C++'s func_start (which allows a bare constructor-style identifier
    with no preceding return type, and so can hallucinate a match by
    skipping the macro run to reach a later bare `myFunc() {`), C's
    func_start always requires an explicit return-type token immediately
    before the identifier -- so a dangling return type followed by a long
    run of #define lines can never bridge across them to a hallucinated
    match; it correctly finds nothing at all.
    """
    func_start = C_RULES["func_start"]
    macros = C_RULES["macros"]

    poison = "int\n" + "#define FOO 1\n" * 1000 + "myFunc() {"
    assert_redos_immune(func_start, poison, timeout_sec=3.0)
    matches = list(func_start.finditer(poison))
    assert len(matches) == 0, "C's func_start requires a return type -- a bare 'myFunc() {' must never match"
    assert macros.search("#define FOO 1")

    # A real return type immediately preceding the identifier still matches.
    valid = "int myFunc() {"
    matches2 = list(func_start.finditer(valid))
    assert len(matches2) == 1
    assert matches2[0].group(1) == "myFunc"


def test_c_intentional_double_classification_sweep():
    """
    Ambiguity sweep finding: several C constructs legitimately fire two
    signatures representing different perspectives on the same underlying
    action -- intentional, not false collisions:
    - `free(p)` -> cleanup only (#10763: a deallocator is not an allocation request)
    - `mmap(...)` -> memory_alloc + ipc_rpc_bridges (mmap is both a raw
      allocation and a common shared-memory/IPC primitive)
    - `socket(...)` -> io + ipc_rpc_bridges
    - `fork()` -> high_risk_execution (process-killing context switch) +
      ipc_rpc_bridges (process creation for IPC)
    - `close(fd)` -> io + cleanup
    - `alloca(10)` -> safety_bypasses (unchecked stack allocation) +
      memory_alloc
    - `pthread_mutex_lock(&m)` -> concurrency + sync_locks (both explicitly
      define this as their own primitive)
    - `restrict`/`alignas(...)` -> structural_boundaries (own keyword list)
      + immutability_locks (own keyword list) -- both rules intentionally
      claim these qualifiers
    - `goto end;` -> reflection_metaprogramming only: an unconditional
      transfer is not a decision (#2822 corollary 3, the #2545 return shape)
    - `struct foo_ops ops;` -> neither (#10697: an ops table is not IoC; #11122: a type use is not a declaration)
    """
    free_call = "free(p);"
    assert C_RULES["cleanup"].search(free_call)
    assert not C_RULES["memory_alloc"].search(free_call)

    mmap_call = "mmap(NULL, len, PROT_READ, 0, fd, 0);"
    assert C_RULES["memory_alloc"].search(mmap_call)
    assert C_RULES["ipc_rpc_bridges"].search(mmap_call)

    socket_call = "socket(AF_INET, SOCK_STREAM, 0);"
    assert C_RULES["io"].search(socket_call)
    assert C_RULES["ipc_rpc_bridges"].search(socket_call)

    fork_call = "fork();"
    assert C_RULES["high_risk_execution"].search(fork_call)
    assert C_RULES["ipc_rpc_bridges"].search(fork_call)

    close_call = "close(fd);"
    # #2841 contract C2: releasing a resource is cleanup's hit alone.
    assert not C_RULES["io"].search(close_call)
    assert C_RULES["cleanup"].search(close_call)

    alloca_call = "alloca(10);"
    assert C_RULES["safety_bypasses"].search(alloca_call)
    assert C_RULES["memory_alloc"].search(alloca_call)

    mutex_call = "pthread_mutex_lock(&m);"
    assert C_RULES["concurrency"].search(mutex_call)
    assert C_RULES["sync_locks"].search(mutex_call)

    assert C_RULES["structural_boundaries"].search("restrict")
    assert C_RULES["immutability_locks"].search("restrict")
    assert C_RULES["structural_boundaries"].search("alignas(16)")
    assert C_RULES["immutability_locks"].search("alignas(16)")

    goto_stmt = "goto end;"
    assert not C_RULES["branch"].search(goto_stmt)
    assert C_RULES["reflection_metaprogramming"].search(goto_stmt)

    ops_struct = "struct foo_ops ops;"
    assert not C_RULES["class_start"].search(ops_struct)
    assert not C_RULES["dependency_injection"].search(ops_struct)


def test_c_class_start_counts_declarations_not_type_uses_11122():
    """class_start contract C1: the declaration of a named type opens a body; a use of the type does not."""
    rule = C_RULES["class_start"]
    for decl in (
        "struct Point {",
        "struct Point\n{",
        "typedef struct {",
        "typedef struct\n{",
        "typedef struct node {",
        "union u {",
        "enum color {",
        "typedef enum {",
        "struct __attribute__((packed)) hdr {",
        "struct EXPORT_API widget {",
    ):
        assert rule.search(decl), decl
    for use in (
        "struct foo_ops ops;",
        "struct node *next;",
        "typedef struct node Node;",
        "struct node *make_node(void) {",
        "static struct config cfg = {",
        "static struct config cfgs[] = {",
        "int f(struct node *n) {",
        "enum color c;",
        "  struct stat st;",
        "union u v, w;",
        "    union {",
        "enum {",
        "\tstruct {",
    ):
        assert not rule.search(use), use
    assert rule.search("struct Point {").group(1) == "Point"
    assert rule.search("typedef struct {").group(1) is None
    assert len(rule.findall("struct a {\n  struct b *p;\n};\nstruct b {\n};\n")) == 2


def test_c_knr_ambiguity_trap_2():
    """
    Proves the C function spawner does not spiral into a permutation death
    loop when encountering the MS-DOS BEGIN macro or massive parameter
    gaps. Pre-existing regression test, folded into this suite unchanged.
    """
    c_func = C_RULES["func_start"]

    poison_knr = "int legacy_func(a, b, c) \n" + "    int a; int b; int c;\n" * 50 + "    INVALID_MACRO"
    assert_redos_immune(c_func, poison_knr, timeout_sec=3.0)

    valid_knr = "int legacy_func(a) \n    int a; \n BEGIN \n"
    matches = list(c_func.finditer(valid_knr))
    assert len(matches) == 1
    assert matches[0].group(1) == "legacy_func"


def test_c_pointer_ambiguity_overlap_2():
    r"""
    Proves that O(1) alternation `(?:\s*[*&]+\s*|\s+)` successfully prevents
    exponential evaluation on massive strings of pointer asterisks.
    Pre-existing regression test, folded into this suite unchanged.
    """
    c_api = C_RULES["api"]
    c_cast = C_RULES["explicit_casts"]

    poison_cast = "( int " + "* " * 200 + ") "
    poison_api = "extern int " + "* " * 200 + " var"

    assert_redos_immune(c_cast, poison_cast)
    assert_redos_immune(c_api, poison_api)


def test_c_redos_immunity_sweep():
    """
    ReDoS immunity sweep across c's remaining rules with unbounded-looking
    quantifiers, verified via a systematic scaling sweep (n=2000/4000/8000/
    16000/32000) before writing this test.
    """
    assert_redos_immune(C_RULES["args"], "int foo(" + "int a," * 6000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["args"], "int foo(int (*cb)(" + "a," * 16000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["func_start"], "int foo" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["func_start"], "__attribute__((" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["class_start"], "struct " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["decorators"], "[[" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["generics"], "_Generic(" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["explicit_casts"], "(int" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["explicit_casts"], "(unsigned" + " int" * 30000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["explicit_casts"], "(unsigned" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["_dependency_capture"], "#include <" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["import"], "#include <" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["inline_asm"], "asm" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["globals"], "a" * 100000 + " = 1;", timeout_sec=3.0)
    assert_redos_immune(C_RULES["pointers"], "&" + "a" * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert C_RULES["func_start"].search("int foo(int a) {")
    assert C_RULES["class_start"].search("struct Point {")
    assert C_RULES["explicit_casts"].search("y = (int)x;")


def test_c_cast_recall_and_include_next_9469():
    """#9469: multi-word / typedef / digit / paren-operand casts count; a declarator still does not; `#include_next` imports."""
    cast = C_RULES["explicit_casts"]
    for src in ("(unsigned char)c", "(size_t)c", "(uint8_t)c", "(long long)c", "(int)3", "(int)(x)"):
        assert cast.search(f"y = {src};"), src
    for src in ("int f(unsigned char)(x);", "n = sizeof(size_t)(x);", "int g(long long);"):
        assert not cast.search(src), src
    assert C_RULES["import"].search("#include_next <stdio.h>")
    assert C_RULES["_dependency_capture"].search("#include_next <stdio.h>").group(1) == "stdio.h"


def test_c_doc_block_and_line_marker_count_once_regression():
    """
    #2672: `/\\*\\*`/`///` and the Doxygen tags (`@param`, `\\param`, ...)
    were independent alternatives, so one Doxygen comment counted doc
    proportional to its tag density -- the #2658 shape. Off-corpus only
    (the rosetta corpus plants one of {marker, tag} for c, so this does not
    move the corpus). Block form pairs into a single bounded (0,15000
    chars) non-greedy span; the line-marker form (`///`) now swallows the
    rest of its line so a tag on the same line as the marker is one hit.
    """
    doc = C_RULES["doc"]

    block = "/**\n * @brief do it\n * @param x in\n * @return out\n */\n"
    assert len(doc.findall(block)) == 1, "a single Doxygen block must count once, not once per tag"

    one_line = "/// @param x in\n"
    assert len(doc.findall(one_line)) == 1, "a single `///` line with a tag must count once, not twice"

    two_blocks = "/**\n * @brief one\n */\nvoid f();\n/**\n * @brief two\n */\n"
    assert len(doc.findall(two_blocks)) == 2, "two separate Doxygen blocks must still count as 2"


def test_c_doc_bare_tag_outside_block_still_counts_regression():
    """#2672: a Doxygen tag outside any doc comment must still count."""
    doc = C_RULES["doc"]
    assert doc.search(r"\param leftover outside any doc block")
    assert doc.search("@brief leftover outside any doc block")


def test_c_doc_block_redos_immune_regression():
    """#2672 ReDoS probes: unterminated `/**` and a very long unterminated `///` line must fail closed quickly."""
    assert_redos_immune(C_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)
    assert_redos_immune(C_RULES["doc"], "///" + "x" * 200000, timeout_sec=3.0)


def test_c_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    The declaration-shaped alternatives allowed indentation, so body-local
    declarations and two-word statements counted: 7534 of the crucible corpus's
    8675 matches were not file-scope declarations at all.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = C_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("int main(int argc, char **argv)"), "file-scope definition"
    assert api.search("PyObject *\nfoo(void)"), "K&R two-line return type"
    assert api.search("void write_rtf_header(NXStream *s);"), "file-scope prototype"
    assert api.search("extern int errno;"), "extern declaration (kept)"

    # Not declarations -- must not match.
    assert not api.search("    return NULL;"), "indented return statement"
    assert not api.search("return NULL;"), "column-0 return statement"
    assert not api.search("\tgoto error;"), "indented goto"
    assert not api.search("    PyObject *value;"), "body-local declaration"
    assert not api.search("static int helper(void)"), "static definition"

    # ReDoS detonation on an unterminated declaration-shaped run.
    assert_redos_immune(api, "a" * 40000 + " " + "*" * 40000, timeout_sec=3.0)


def test_c_api_variable_declarations_are_globals_not_api_2907():
    """
    #2907 (api contract, one owner per token): the column-0 declaration shape
    matched every file-scope VARIABLE -- `int shared_region = 1;` in the
    rosetta corpus read api 5 for three functions, and 101 of the crucible's
    1141 c hits were `PyTypeObject PyDict_Type = {`, `FILE *out;`, Doom's
    `boolean nomonsters;` block and the like. The contract gives those to
    `globals` (#2858); `api` is a declaration that publishes a *function or
    type*. The shape is now a function declarator (type words, name, `(`,
    with the paren allowed on the next line) plus `typedef` / `struct X {`.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = C_RULES["api"]

    # File-scope variables -- globals' hit, never api's.
    assert not api.search("int shared_region = 1;"), "the rosetta globals plant"
    assert not api.search("PyTypeObject PyDict_Type = {"), "cpython type object instance"
    assert not api.search("FILE *out;"), "pointer variable declaration"
    assert not api.search("char\t\twadfile[1024];"), "array variable"
    assert not api.search("const binaryfunc _PyEval_BinaryOps[] = {"), "const array definition"
    assert not api.search("struct lemon *lemp;"), "struct-typed variable"
    assert not api.search("struct lemon;"), "forward declaration of an incomplete type"
    assert not api.search("static MP_DEFINE_CONST_FUN_OBJ_0(machine_idle_obj, machine_idle);"), (
        "static macro invocation -- the old bare-prototype alternative never excluded static"
    )

    # Function declarators -- still api's, in every layout the crucible uses.
    assert api.search("int probe_globals(int env) {"), "one-line definition"
    assert api.search("unsigned int foo(void)"), "multi-word return type"
    assert api.search("struct lemon *Lemon_new(void)"), "struct-pointer return type"
    assert api.search("PyObject *\nfoo(void)"), "K&R two-line return type"
    assert api.search("void\nI_Tactile\n( int on,\n  int off )"), "Doom: name and paren on separate lines"
    assert api.search("fixed_t\nFixedMul\n( fixed_t a,"), "Doom: typedef'd return type"
    assert api.search("void write_rtf_header(NXStream *s);"), "prototype"

    # Type declarations -- still api's.
    assert api.search("typedef struct {"), "anonymous typedef struct"
    assert api.search("typedef enum"), "typedef enum head"
    assert api.search("struct config {"), "named struct definition"
    assert api.search("extern int errno;"), "extern declaration (kept)"

    # Body-local and statement lines stay out (the #2730 guard).
    assert not api.search("    PyObject *value;"), "body-local declaration"
    assert not api.search("return foo(x);"), "column-0 return calling a function"
    assert not api.search("static int helper(void)"), "static definition"

    # ReDoS: bounded {1,4} type-word repetition on an unterminated run.
    assert_redos_immune(api, "a " * 40000 + "b", timeout_sec=3.0)
    assert_redos_immune(api, "a" * 40000 + " " + "*" * 40000, timeout_sec=3.0)


def test_c_doc_excludes_ascii_star_banners():
    """ASCII star-banner box borders (`/*****...*****/`, `/*** section ***/`)
    and `////` rule dividers must not match C's `doc` rule as if they were
    Doxygen `/** ... */` or `///` documentation blocks."""
    doc = C_RULES["doc"]

    assert doc.search("/** @brief Valid Doxygen block */")
    assert doc.search("/**\n * Multi-line Doxygen comment.\n */")
    assert doc.search("/// Single-line Doxygen comment")
    assert doc.search("/* @param x bare Doxygen tag inside normal comment */")

    assert not doc.search("/******************************************************************************/")
    assert not doc.search("/*** dict_keys ***/")
    assert not doc.search('/********** From the file "build.h" ************************************/')
    assert not doc.search("////////////////////////////////////////////////////////////////////////////////")


@pytest.mark.parametrize(
    "call",
    [
        "fgets(buf, n, fp);",
        "fputs(s, fp);",
        "c = fgetc(fp);",
        "fputc(c, fp);",
        "getline(&line, &cap, fp);",
        "getdelim(&line, &cap, ',', fp);",
        "p = mmap(0, n, PROT_READ, MAP_SHARED, fd, 0);",
        "pread(fd, buf, n, off);",
        "pwrite(fd, buf, n, off);",
        "recvfrom(s, buf, n, 0, a, &l);",
        "sendto(s, buf, n, 0, a, l);",
        "recvmsg(s, &m, 0);",
        "sendmsg(s, &m, 0);",
    ],
)
def test_c_io_counts_libc_transfer_calls_8868(call):
    assert C_RULES["io"].search(call), call


@pytest.mark.parametrize(
    "text",
    [
        "x.fgets(a);",
        "p->mmap(a);",
        "myfgets(buf);",
        "fgetsx(buf);",
        "int mmap_size = 4;",
        "// fgets is not called here",
        "#include <sys/mman.h>",
        "close(fd);",
        "fclose(fp);",
    ],
)
def test_c_io_ignores_look_alikes_and_cleanup_8868(text):
    assert not C_RULES["io"].search(text), text


@pytest.mark.parametrize(
    "text",
    [
        "void (*callback)(int);",
        "int run(fn_t handler);",
        "handler(x);",
        "callback(ctx);",
        "h = handler;",
        "s.callback = fn;",
        "ops->handler(ev);",
    ],
)
def test_c_listeners_bare_identifier_is_not_a_registration_9604(text):
    assert not C_RULES["listeners"].search(text), text


@pytest.mark.parametrize(
    "text",
    ["signal(SIGINT, handler);", "sigaction(SIGTERM, &callback, NULL);", "on_event(handler);"],
)
def test_c_listeners_registration_counts_once_9604(text):
    assert len(C_RULES["listeners"].findall(text)) == 1, text
