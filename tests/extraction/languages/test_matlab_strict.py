"""matlab strict structural-signature coverage.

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
from _timing import assert_cpu_below

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# ==============================================================================
# MATLAB: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #598, part of epic #518)
# ==============================================================================
MATLAB_RULES = LANGUAGE_DEFINITIONS["matlab"]["rules"]

_MATLAB_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if x == 1", "x = 1;"),
    ("args", "function y = foo(x)", "x = 1;"),
    ("structural_boundaries", "classdef Foo", "x = 1;"),
    ("func_start", "function y = foo(x)", "classdef Foo"),
    ("class_start", "classdef Foo", "function y = foo(x)"),
    ("safety", "try", "x = 1;"),
    ("safety_bypasses", "eval('x = 1')", "x = 1;"),
    ("high_risk_execution", "system('ls')", "x = 1;"),
    ("io", "fopen('file.txt')", "x = 1;"),
    ("api", "methods", "methods (Access = private)"),
    ("state_mutation", "x = 5;", "if x == 1"),
    ("dead_code", "% if x == 1", "% just a note"),
    ("doc", "%% SECTION", "% just a note"),
    ("test", "verifyEqual(testCase, x, 5)", "x = 1;"),
    ("concurrency", "parfor i = 1:10", "x = 1;"),
    ("ui_framework", "figure;", "x = 1;"),
    ("closures", "f = @(x) x + 1;", "x = 1;"),
    ("globals", "global x", "x = 1;"),
    ("decorators", "properties (Access = private)", "x = 1;"),
    ("comprehensions", "arrayfun(@(x) x^2, v)", "x = 1;"),
    ("scientific", "svd(A)", "x = 1;"),
    ("reflection_metaprogramming", "feval(@sin, 0)", "x = 1;"),
    ("import", "import mypackage.MyClass", "x = 1;"),
    ("ownership", "% Author: Jane Doe", "% just a note"),
    ("planned_debt", "% TODO: fix this", "% done"),
    ("fragile_debt", "% HACK: workaround", "% clean"),
    ("spec_exposure", "[SPEC-123]", "% just a note"),
    ("ssr_boundaries", "webwindow(url)", "x = 1;"),
    ("events", "notify(obj, 'MyEvent')", "x = 1;"),
    ("pointers", "libpointer('int32Ptr', 5)", "x = 1;"),
    ("memory_alloc", "zeros(3, 3)", "x = 1;"),
    ("telemetry", "logger.info('msg')", "disp('msg')"),
    ("debug_prints", "disp('hello')", "logger.info('msg')"),
    ("explicit_casts", "int8(x)", "x = 1;"),
    ("panics_and_aborts", "error('failed')", "logger.error('failed')"),
    ("thread_sleeps", "pause(5)", "x = 1;"),
    ("bitwise_ops", "bitand(5, 3)", "x = 1;"),
    ("sync_locks", "labBarrier()", "x = 1;"),
    ("immutability_locks", "Constant", "x = 1;"),
    ("cleanup", "fclose(fid)", "x = 1;"),
    ("encapsulation", "Access = private", "Access = public"),
    ("listeners", "addlistener(obj, 'Event', @callback)", "x = 1;"),
    ("test_skip", "assumeTrue(testCase, x)", "x = 1;"),
    ("serialization_parsing", "jsondecode(str)", "x = 1;"),
    ("regex_execution", "regexp(str, 'pat')", "x = 1;"),
    ("time_date_logic", "datetime('now')", "x = 1;"),
    ("ipc_rpc_bridges", "tcpclient('host', 80)", "x = 1;"),
]


@pytest.mark.parametrize("signature,positive,negative", _MATLAB_SIMPLE_CASES)
def test_matlab_signature_positive_and_negative(signature, positive, negative):
    pattern = MATLAB_RULES[signature]
    assert pattern is not None, f"matlab's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"matlab {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"matlab {signature!r} incorrectly matched an excluded case: {negative!r}"


def test_matlab_dependency_capture_extracts_import_path():
    m = MATLAB_RULES["_dependency_capture"].search("import mypackage.MyClass")
    assert m and m.group(1) == "mypackage.MyClass"


def test_matlab_func_start_excludes_control_flow_and_classdef():
    func_start = MATLAB_RULES["func_start"]
    for excluded in ("if (x)", "for i=1:10", "while (x)", "switch (x)", "catch e", "classdef Foo"):
        assert not func_start.search(excluded), f"func_start incorrectly matched {excluded!r}"


def test_matlab_func_start_vertical_output_array_shield():
    """
    MATLAB function declarations put the output array before the name
    (`function [a, b] = foo(x)`), and developers frequently wrap that array
    across multiple physical lines. func_start's documented "vertical
    output array shield" fix upgraded the horizontal-only `[ \\t]*`
    constraints inside the optional output-array matcher to `[ \\t\\n]*` to
    tolerate this.
    """
    func_start = MATLAB_RULES["func_start"]
    for line in (
        "function [a, b] =\nfoo(x)",
        "function [a, b]\n= foo(x)",
        "function\n[a, b] = foo(x)",
        "function [a,\n b] = foo(x)",
        "function [a, b] = foo(x)",
        "function y = foo(x)",
        "function foo(x)",
    ):
        m = func_start.search(line)
        assert m and m.group(1) == "foo", f"func_start failed on {line!r}"


def test_matlab_func_start_comments_and_semicolons():
    """
    func_start's lookahead must tolerate trailing comments (`%`) and
    semicolons (`;`) after the function name when there are no parens.
    """
    func_start = MATLAB_RULES["func_start"]

    for line in (
        "function foo%",
        "function foo % comment",
        "function foo;",
        "function foo ; % comment",
    ):
        m = func_start.search(line)
        assert m and m.group(1) == "foo", f"func_start failed on {line!r}"


def test_matlab_args_vertical_output_array_shield():
    """
    MATLAB function declarations frequently wrap the output array across
    multiple physical lines. `args` must use `[ \\t\\n]` internally to
    safely bridge these gaps without breaking. (Ported from the identical
    fix in `func_start`).
    """
    args = MATLAB_RULES["args"]

    for line in (
        "function [a, b] =\nfoo(x)",
        "function [a, b]\n= foo(x)",
        "function\n[a, b] = foo(x)",
        "function [a,\n b] = foo(x)",
        "function [a, b] = foo(x)",
        "function y = foo(x)",
    ):
        assert args.search(line), f"args failed on {line!r}"

    # Negative cases: shouldn't match if no parameter list is given
    assert not args.search("function foo")
    assert not args.search("function [a] = foo")


def test_matlab_class_start_with_and_without_attributes():
    class_start = MATLAB_RULES["class_start"]
    m = class_start.search("classdef (ConstructOnLoad) MyClass")
    assert m and m.group(1) == "MyClass"

    m2 = class_start.search("classdef MyClass")
    assert m2 and m2.group(1) == "MyClass"


def test_matlab_class_start_newlines_and_comments():
    """
    Ensures class_start handles vertical formatting (`[ \\t\\n]`) and
    trailing comments (`%`) or semicolons (`;`) without failing the lookahead.
    """
    class_start = MATLAB_RULES["class_start"]

    # Vertically wrapped inheritance without `...` (MATLAB allows this in some contexts, or devs try it)
    m1 = class_start.search("classdef \n (Sealed) \n MyClass \n < handle")
    assert m1 and m1.group(1) == "MyClass"

    # No space before comment
    m2 = class_start.search("classdef MyClass% a comment")
    assert m2 and m2.group(1) == "MyClass"

    # No space before semicolon
    m3 = class_start.search("classdef MyClass;")
    assert m3 and m3.group(1) == "MyClass"


def test_matlab_branch_adversarial_boundaries():
    """
    Ensures `branch` keywords require proper boundaries and don't misfire
    on identifiers that contain branch keywords as substrings.
    """
    branch = MATLAB_RULES["branch"]

    # Negative cases
    assert not branch.search("if_var = 1;")
    assert not branch.search("my_if = 1;")
    assert not branch.search("catchME_outside = true;")
    assert not branch.search("try_count = 5;")
    # 2822 corollary 1: try/catch are safety's, not decisions
    assert not branch.search("catch ME")
    assert not branch.search("try")

    # Positive cases
    assert branch.search("if (x)")
    assert branch.search("elseif y")


def test_matlab_structural_boundaries_adversarial():
    """
    Ensures `structural_boundaries` keywords respect word boundaries.
    """
    sb = MATLAB_RULES["structural_boundaries"]

    assert not sb.search("classdef_name = 'foo';")
    assert not sb.search("my_methods = [];")
    assert not sb.search("events_list = {};")
    assert not sb.search("global_var = 1;")

    assert sb.search("events")
    assert sb.search("global x")


def test_matlab_api_leading_boundary_regression():
    """
    Real bug found and fixed: the bare `methods` literal had no trailing
    boundary at all (not even `\\b`), so it matched as a false-positive
    prefix of any identifier merely starting with "methods"
    (`methodsList = getMethods();`).
    """
    old_pattern = re.compile(r"^[ \t]*methods(?:[ \t]*\([ \t]*Access[ \t]*=[ \t]*public[ \t]*\))?", re.M | re.I)
    realistic = "methodsList = getMethods();"
    assert old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    api = MATLAB_RULES["api"]
    assert not api.search(realistic), "methodsList assignment must not be misread as a methods block"
    assert api.search("methods"), "bare methods block (implicit public) must still match"
    assert api.search("methods (Access = public)"), "explicit public methods block must still match"


def test_matlab_api_access_exclusion_semantic_regression():
    """
    Real bug found and fixed (Rule 1, Semantic Intent Over Keyword
    Matching): the Access=public check was an optional *positive* group
    instead of a *negative* exclusion, so it never actually gated
    anything -- `methods (Access = private)` and `methods (Access =
    protected)` both still matched via the bare `methods\\b` alone,
    directly contradicting this rule's own documented purpose ("Methods
    blocks that don't declare private access"). No real MATLAB corpus
    file in language-crucible exercises classdef/methods at all (pure
    legacy script-style repos), so this fix produces zero golden_crucible
    diff -- confirmed via `grep`, not assumed, per the doc's "a zero-diff
    result is not automatically a clean bill of health" rule.
    """
    old_pattern = re.compile(r"^[ \t]*methods\b(?:[ \t]*\([ \t]*Access[ \t]*=[ \t]*public[ \t]*\))?", re.M | re.I)
    for realistic in ("methods (Access = private)", "methods (Access = protected)"):
        assert old_pattern.search(realistic), f"sanity check: bug must reproduce for {realistic!r}"

    api = MATLAB_RULES["api"]
    assert not api.search("methods (Access = private)")
    assert not api.search("methods (Access = protected)")
    # multi-attribute lists, private/protected not necessarily first
    assert not api.search("methods (Static, Access = private)")
    assert not api.search("methods (Access = private, Static)")
    # implicit-public default (Rule 1: implicitly-public languages) must still match
    assert api.search("methods")
    assert api.search("methods (Access = public)")


def test_matlab_state_mutation_nested_index_regression():
    """
    Real bug found and fixed (Rule 11, nested-delimiter coverage): the flat
    `[^)]*`/`[^}]*` classes broke on one level of nested indexing, e.g.
    `data(idx(1)) = value;` -- a common, realistic MATLAB pattern (indexing
    an array by another array/function's result). The truncated inner
    match left a stray closing bracket unconsumed, which broke the
    required trailing `=`, so the WHOLE assignment went undetected -- a
    true false negative (unlike a bare boolean-only rule, where truncation
    still finds *a* match).
    """
    old_pattern = re.compile(
        r"^[ \t]*[a-zA-Z_]\w*(?:\([^)]*\)|\{[^}]*\}|\.[a-zA-Z_]\w*){0,5}[ \t]*=[ \t]*[^=]|\b(?:clear|clearvars)\b",
        re.M,
    )
    realistic = "data(idx(1)) = value;"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    state_mutation = MATLAB_RULES["state_mutation"]
    assert state_mutation.search(realistic)
    assert state_mutation.search("cache{lookup(1)} = value;"), "nested brace-indexing form must also work"
    # non-nested forms that already worked must still work
    assert state_mutation.search("x = 5;")
    assert state_mutation.search("data(1) = value;")
    assert state_mutation.search("s.a.b = 5;")


def test_matlab_spec_exposure_redos_regression():
    """
    Real bug found and fixed: adjacent unbounded quantifiers with
    overlapping character sets (`\\d+` immediately followed by `[^\\]]*`,
    which also matches digits) -- the same ReDoS shape already found and
    fixed independently in embedded_python, css, and tcl earlier in this
    epic. Confirmed via scaling sweep (~4x per doubling before the fix,
    ~2x/linear after bounding both quantifiers).
    """
    old_pattern = re.compile(r"\[(?:[ \t]*SPEC[ \t]*-[ \t]*\d+|spec|audit)[^\]]*\]", re.I)
    assert_redos_immune(MATLAB_RULES["spec_exposure"], "[SPEC-1" + "1" * 100000, timeout_sec=3.0)
    # sanity: old pattern really is the vulnerable shape (adjacent \d+ and [^\]]*)
    assert old_pattern.search("[SPEC-123]")
    assert MATLAB_RULES["spec_exposure"].search("[SPEC-123]")


def test_matlab_ipc_rpc_bridges_missing_multiline_flag_regression():
    """
    Real bug found and fixed (epic recurring bug class #6): the shell-
    escape alternative (`^\\s*!`, MATLAB's native `!cmd` shell escape) had
    no `re.M` flag at all, so `^` anchored to true string start only --
    the escape could only ever fire if `!` were the very first character
    of the entire file, never on any later line where a real shell-escape
    command actually appears in practice (MATLAB scripts virtually never
    open with a bare `!` on line 1).
    """
    old_pattern = re.compile(r"\b(system|dos|unix|tcpclient|tcpserver|parpool|parfor)\b|^\s*!")
    realistic = "function foo()\n    x = 1;\n    !ls -la\nend"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    ipc_rpc_bridges = MATLAB_RULES["ipc_rpc_bridges"]
    assert ipc_rpc_bridges.search(realistic)
    assert ipc_rpc_bridges.search("!ls -la"), "shell escape on the very first line must still match"
    assert ipc_rpc_bridges.search("tcpclient('host', 80)")


def test_matlab_panics_and_aborts_logger_error_false_positive_regression():
    """
    Real bug found and fixed (Rule 3, Annotation & Execution Isolation):
    the bare `error` alternative fired on `logger.error(...)`/
    `log.error(...)` -- a custom logging framework's benign structured-
    logging call (already captured by `telemetry`), not MATLAB's built-in
    `error()` function, which actually throws and halts execution. Fixed
    with a negative lookbehind excluding a preceding dot.
    """
    old_pattern = re.compile(r"\b(?:error|throw|rethrow|MException|throwAsCaller)\b")
    realistic = "logger.error('failed');"
    assert old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    panics_and_aborts = MATLAB_RULES["panics_and_aborts"]
    assert not panics_and_aborts.search(realistic)
    assert not panics_and_aborts.search("log.error('failed')")
    # the real builtin error() call must still match
    assert panics_and_aborts.search("error('failed');")
    assert panics_and_aborts.search("throw(MException('id', 'msg'))")
    assert panics_and_aborts.search("rethrow(ME)")
    # telemetry must still independently capture the logging call
    assert MATLAB_RULES["telemetry"].search(realistic)


def test_matlab_bitwise_ops_vs_closures_no_false_collision():
    """
    Known ambiguity pattern from the issue template (already found in Rust
    `|a| a + 1` and C++ `std::cout <<`). MATLAB's closures use `@(...)`
    syntax and bitwise_ops uses named intrinsic functions (bitand/bitor/
    ...), structurally distinct -- no realistic overlap.
    """
    closures = MATLAB_RULES["closures"]
    bitwise_ops = MATLAB_RULES["bitwise_ops"]

    anon_fn = "f = @(x) x + 1;"
    assert closures.search(anon_fn)
    assert not bitwise_ops.search(anon_fn)

    bit_call = "bitand(5, 3)"
    assert bitwise_ops.search(bit_call)
    assert not closures.search(bit_call)


def test_matlab_explicit_casts_vs_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (already found in C:
    cast syntax overlapping pointer-asterisk repetition). MATLAB's
    explicit_casts uses intrinsic type-conversion function-call syntax
    (int8/typecast/cast/...) and pointers uses `libpointer`/`calllib`/
    `< handle`, structurally distinct -- no realistic overlap.
    """
    explicit_casts = MATLAB_RULES["explicit_casts"]
    pointers = MATLAB_RULES["pointers"]

    cast_call = "int8(x)"
    assert explicit_casts.search(cast_call)
    assert not pointers.search(cast_call)

    ptr_call = "libpointer('int32Ptr', 5)"
    assert pointers.search(ptr_call)
    assert not explicit_casts.search(ptr_call)


def test_matlab_test_vs_regex_execution_no_false_collision():
    """
    Known ambiguity pattern from the issue template (TypeScript's
    `myRegex.test('x')` miscounted as a test-framework call). MATLAB's
    `test` signature is the unittest framework's verify*/assert* family,
    structurally distinct from `regex_execution`'s regexp/regexpi/
    regexprep intrinsics -- no realistic overlap.
    """
    test = MATLAB_RULES["test"]
    regex_execution = MATLAB_RULES["regex_execution"]

    test_call = "verifyEqual(testCase, x, 5)"
    assert test.search(test_call)
    assert not regex_execution.search(test_call)

    regex_call = "regexp(str, 'pat')"
    assert regex_execution.search(regex_call)
    assert not test.search(regex_call)


def test_matlab_structural_keyword_dual_classification_sweep():
    """
    Ambiguity sweep finding: a handful of MATLAB structural keywords
    legitimately fire both `structural_boundaries` (bounding scope) and a
    more specific semantic signature -- both true simultaneously,
    intentional double-classifications (the same pattern seen across many
    languages in this epic for class/function/import-style keywords):
    - `classdef Foo` -> structural_boundaries + class_start
    - `methods (Access = public)` -> structural_boundaries + api + decorators
    - `global x` -> structural_boundaries + globals
    """
    structural_boundaries = MATLAB_RULES["structural_boundaries"]

    classdef_line = "classdef Foo"
    assert structural_boundaries.search(classdef_line)
    assert MATLAB_RULES["class_start"].search(classdef_line)

    methods_line = "methods (Access = public)"
    assert structural_boundaries.search(methods_line)
    assert MATLAB_RULES["api"].search(methods_line)
    assert MATLAB_RULES["decorators"].search(methods_line)

    global_line = "global x"
    assert structural_boundaries.search(global_line)
    assert MATLAB_RULES["globals"].search(global_line)


def test_matlab_resource_action_dual_classification_sweep():
    """
    Ambiguity sweep finding: several MATLAB resource/process actions
    legitimately fire two signatures representing different perspectives
    on the same underlying action -- intentional, not false collisions:
    - `try`/`catch` -> safety only since #2822 (corollary 1: a handler is not
      a decision; the dual with branch was retired)
    - `clear all` -> cleanup only since #2878 (C5: a workspace reset is
      cleanup's release, not a danger site); NOT state_mutation since #2765
      (count contract corollary 4: `clear` is cleanup's token)
    - `fclose(fid)` -> cleanup only since #2841 (C2: releasing a
      resource is cleanup's hit alone; io counts acquisition and transfer)
    - `system(...)` -> high_risk_execution (OS bypass) + ipc_rpc_bridges
      (inter-process bridge)
    - `load(...)` -> io (disk read) + serialization_parsing (deserializing
      structured data)
    - `parpool`/`parfor` -> concurrency (parallel execution) +
      ipc_rpc_bridges (worker-process bridging)
    """
    assert not MATLAB_RULES["branch"].search("try")
    assert MATLAB_RULES["safety"].search("try")

    clear_all = "clear all"
    assert not MATLAB_RULES["high_risk_execution"].search(clear_all)
    assert not MATLAB_RULES["state_mutation"].search(clear_all)
    assert MATLAB_RULES["cleanup"].search(clear_all)

    fclose_call = "fclose(fid)"
    assert not MATLAB_RULES["io"].search(fclose_call)
    assert MATLAB_RULES["cleanup"].search(fclose_call)

    system_call = "system('ls')"
    assert MATLAB_RULES["high_risk_execution"].search(system_call)
    assert MATLAB_RULES["ipc_rpc_bridges"].search(system_call)

    load_call = "load('data.mat')"
    assert MATLAB_RULES["io"].search(load_call)
    assert MATLAB_RULES["serialization_parsing"].search(load_call)

    assert MATLAB_RULES["concurrency"].search("parpool")
    assert MATLAB_RULES["ipc_rpc_bridges"].search("parpool")
    assert MATLAB_RULES["concurrency"].search("parfor i = 1:10")
    assert MATLAB_RULES["ipc_rpc_bridges"].search("parfor i = 1:10")


def test_matlab_api_vs_encapsulation_mutually_exclusive_by_design():
    """
    Following the api Access=private/protected exclusion fix, `api` and
    `encapsulation` are now cleanly complementary on the same Access
    declaration -- a methods block is classified as EITHER public API OR
    encapsulated (private/protected), never both, unlike the other
    intentional overlaps in this rule set.
    """
    assert MATLAB_RULES["api"].search("methods (Access = public)")
    assert not MATLAB_RULES["encapsulation"].search("methods (Access = public)")

    assert not MATLAB_RULES["api"].search("methods (Access = private)")
    assert MATLAB_RULES["encapsulation"].search("Access = private")


def test_matlab_no_block_comment_family_confusion():
    """
    Lexical-family audit: matlab is `line_exclusive` -- it has no native
    multi-line block-comment syntax at the rule level (the real `%{ %}`
    block form is handled by prism.py's family-level delimiter table, not
    by any of these per-language rules). Confirms a stray C-style `/* */`
    sequence doesn't accidentally trigger dead_code or doc.
    """
    stray = "/* not a real matlab comment */"
    assert not MATLAB_RULES["dead_code"].search(stray)
    assert not MATLAB_RULES["doc"].search(stray)


def test_matlab_redos_immunity_sweep():
    """
    ReDoS immunity sweep across matlab's rules with unbounded-looking
    quantifiers, verified via a systematic scaling sweep (n=2000/4000/
    8000/16000/32000) before writing this test -- all rules showed ~2x
    time per doubling (linear) after the spec_exposure fix, not the ~4x
    signature of catastrophic backtracking.
    """
    assert_redos_immune(MATLAB_RULES["func_start"], "function " + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["class_start"], "classdef (" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["args"], "function foo(" + "a," * 50000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["state_mutation"], "data" + "(" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["state_mutation"], "data" + "{" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["memory_alloc"], "zeros(" + "a," * 50000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["closures"], "@(" + "a," * 50000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["decorators"], "methods(" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["api"], "methods (" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["import"], "import " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["_dependency_capture"], "import " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["doc"], "%%" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(MATLAB_RULES["ownership"], "% Author:" + " " * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert MATLAB_RULES["func_start"].search("function y = foo(x)")
    assert MATLAB_RULES["class_start"].search("classdef Foo")
    assert MATLAB_RULES["state_mutation"].search("data(idx(1)) = value;")


# ==============================================================================
# #2654: state_mutation -- MATLAB's return channel is an assignment
# ==============================================================================
# MATLAB has no `return <value>` statement: a result is an assignment to a name
# declared in `function [out] = f(...)`. The bare regex therefore charged every
# function one state_mutation just for returning -- the only language in the
# registry that pays for the statement c/go/java write as `return env;` for
# free. The discriminator is not on the assignment's line but in the enclosing
# function: a name the body never READS back is the return channel; one the
# body works with (`out = out + 1`, `out(i) = x`, `y` in runica.m's ICA loop)
# is genuine state. detector.py's coding_analysis applies the registry-declared
# `matlab_return_channel` scope filter, so these go through the real extractor.


def _matlab_state(code: str) -> int:
    """
    RAW state_mutation hits, straight out of coding_analysis. Deliberately not
    `splice()["equations"]`, whose value has #2546's per-function x3 proximity
    flux applied on top -- that weighting is what turns matlab's four surviving
    rosetta hits into a cell value, and mixing it in here would hide which of
    the two effects a regression came from.
    """
    from gitgalaxy.core.detector import StructuralExtractor

    counts, *_ = StructuralExtractor("matlab", LANGUAGE_DEFINITIONS).coding_analysis([("matlab", code, 0)])
    return counts["state_mutation"]


def test_matlab_scope_filter_is_declared_for_state_mutation():
    assert MATLAB_RULES["_scope_filters"] == {"state_mutation": "matlab_return_channel"}


def test_matlab_return_convention_assignment_is_not_a_mutation():
    """The issue's own example: `out = env;` IS `return env;`."""
    code = "function out = probe_globals(env)\nout = env;\nend\n"
    assert MATLAB_RULES["state_mutation"].search(code), "sanity: the bare regex still matches the binding"
    assert _matlab_state(code) == 0


def test_matlab_branch_exclusive_returns_are_all_return_channel():
    """Three mutually exclusive `out = k` are three `return k`, not three mutations."""
    code = "function out = probe_branch(flag)\nif flag > 0\nout = 1;\nelseif flag < 0\nout = 2;\nelse\nout = 3;\nend\nend\n"
    assert _matlab_state(code) == 0


def test_matlab_output_variable_read_back_is_working_state():
    """runica.m's shape: an output used as the accumulator keeps every hit."""
    accumulate = "function out = total(n)\nout = 0;\nfor i = 1:n\nout = out + i;\nend\nend\n"
    assert _matlab_state(accumulate) == 2
    indexed = "function out = fill(n)\nout = zeros(1, n);\nout(1) = 5;\nend\n"
    assert _matlab_state(indexed) == 2
    passed_along = "function out = wrap(x)\nout = x;\ndisp(out);\nend\n"
    assert _matlab_state(passed_along) == 1


def test_matlab_multiple_outputs_are_judged_independently():
    """parsepluginname's shape: `name` is write-only, `vers` is read back."""
    code = "function [name, vers] = parse(dirName)\nname = dirName;\nvers = '';\nvers(vers == '_') = '.';\nend\n"
    # `name` drops; `vers`'s bare binding AND its indexed write both stay.
    assert _matlab_state(code) == 2


def test_matlab_non_output_locals_still_count():
    code = "function out = probe_debt(level)\nhack_level = level;\nout = hack_level;\nend\n"
    assert _matlab_state(code) == 1


def test_matlab_script_level_and_void_functions_are_untouched():
    """No declared output means nothing to drop; a void function opens its own span."""
    assert _matlab_state("x = 5;\ny = 6;\n") == 2
    # `out` here belongs to the void helper, not to the preceding function.
    code = "function out = f(a)\nout = a;\nend\nfunction helper(b)\nout = b;\nend\n"
    assert _matlab_state(code) == 1


def test_matlab_dropped_binding_line_contributes_nothing_but_a_real_write_survives():
    """
    The return-channel filter drops the `out = a` binding by offset, not by line.
    Since #2765 `clear` is the cleanup rule's token and no longer a state_mutation
    hit, so the dropped line contributes 0 -- and a real write elsewhere in the
    same function still counts.
    """
    assert _matlab_state("function out = f(a)\nout = a; clear scratch\nend\n") == 0
    assert _matlab_state("function out = f(a)\nout = a; clear scratch\ncount = 1;\nend\n") == 1


def test_matlab_return_channel_filter_keeps_counts_and_locations_consistent():
    from gitgalaxy.core.detector import StructuralExtractor

    d = StructuralExtractor("matlab", LANGUAGE_DEFINITIONS)
    code = "function out = f(a)\nout = a;\nend\nfunction out = g(b)\nnote = b;\nout = note;\nend\n"
    counts, _mit, spatial_maps, _parents, locations = d.coding_analysis([("matlab", code, 0)])
    assert counts["state_mutation"] == 1
    assert len(spatial_maps[0]["state_mutation"]) == 1
    assert locations["state_mutation"] == [5]


def test_matlab_unknown_scope_filter_name_is_ignored_not_zeroed():
    import copy

    from gitgalaxy.core.detector import StructuralExtractor

    defs = copy.deepcopy(LANGUAGE_DEFINITIONS)
    defs["matlab"]["rules"]["_scope_filters"] = {"state_mutation": "no-such-filter"}
    code = "function out = f(a)\nout = a;\nend\n"
    counts, *_ = StructuralExtractor("matlab", defs).coding_analysis([("matlab", code, 0)])
    assert counts["state_mutation"] == 1


def test_matlab_return_channel_scan_is_linear_on_pathological_input():
    """The scan is a bounded declaration regex plus per-name passes, not backtracking."""

    from gitgalaxy.core.detector import StructuralExtractor

    d = StructuralExtractor("matlab", LANGUAGE_DEFINITIONS)
    payloads = [
        "function out = f(a)\n" + "out = a;\n" * 20000 + "end\n",
        "function out = f(a)\n" + "out = out + a;\n" * 20000 + "end\n",
        ("function out = f(a)\nout = a;\nend\n" * 5000),
        "function [" + ",".join(f"o{i}" for i in range(40)) + "] = f(a)\n" + "o1 = a;\n" * 5000 + "end\n",
    ]
    for payload in payloads:
        # # CPU time, best of 3 (#4477): ~0.05 s honest, a superlinear scan costs minutes
        assert_cpu_below(
            lambda payload=payload: d.coding_analysis([("matlab", payload, 0)]), 10.0, what="return-channel scan"
        )


def test_matlab_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A MATLAB function file has no visibility syntax; the rule could only see
    a `classdef` methods block, so a corpus of function files measured 0.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = MATLAB_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("function out = probe_globals(env)"), "column-0 function file entry"
    assert api.search("    methods"), "public methods block (kept)"

    # Not declarations -- must not match.
    assert not api.search("        function y = helper(x)"), "indented classdef method"


def test_matlab_calls_out_strict():
    """Epic #3264 Phase 3: Matlab calls_out extraction and ignore tuning."""
    from _strict_harness import assert_redos_immune

    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    matlab = LANGUAGE_DEFINITIONS["matlab"]
    calls_out = matlab["rules"]["calls_out"]

    assert calls_out.groups == 1

    code = """
function test_matlab()
    zeros(10)
    ones(5)
    size(A)
    disp('hello')
    error('err')
    
    probe_branch(1)
    probe_io(1)
    load('data')
    save('data')
    fopen('f')
    system('ls')
    dos('dir')
end
"""
    extractor = StructuralExtractor("matlab", {"matlab": matlab})
    res = extractor.splice(code, "")
    calls = res["functions"][0]["calls_out_to"]

    assert "probe_branch" in calls
    assert "probe_io" in calls
    assert "load" in calls
    assert "save" in calls
    assert "fopen" in calls
    assert "system" in calls
    assert "dos" in calls

    # #3361 (#3327 C2): built-ins are calls, labelled `external` by the resolver.
    assert "zeros" in calls
    assert "ones" in calls
    assert "size" in calls
    assert "disp" in calls
    # `error` raises: a transfer like `throw`, still filtered.
    assert "error" not in calls

    payload = "zeros" + (" " * 10000) + "("
    assert_redos_immune(calls_out, payload)


# #12200: every documented bit call counts; logical operators, set calls and rotates do not.
@pytest.mark.parametrize(
    "src",
    [
        "m = bitand(a, b);",
        "m = bitor(a, b);",
        "m = bitxor(a, b);",
        "m = bitcmp(a, 'uint8');",
        "m = bitshift(a, -2);",
        "m = bitsll(a, 2);",
        "m = bitsrl(a, 2);",
        "m = bitsra(a, 2);",
        "m = bitset(a, 3);",
        "m = bitget(a, 3);",
    ],
)
def test_matlab_bitwise_ops_counts_bit_calls(src):
    assert len(MATLAB_RULES["bitwise_ops"].findall(src)) == 1


@pytest.mark.parametrize(
    "src",
    [
        "ok = a & b;",
        "ok = a || b;",
        "ok = ~a;",
        "y = x ^ 2;",
        "c = union(a, b);",
        "m = bitrol(a, 2);",
        "m = swapbytes(a);",
        "bitsllx(a);",
    ],
)
def test_matlab_bitwise_ops_ignores_non_bit_calls(src):
    assert not MATLAB_RULES["bitwise_ops"].search(src)
