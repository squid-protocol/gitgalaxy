"""csharp strict structural-signature coverage.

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
from _timing import assert_cpu_below  # noqa: E402


# ==============================================================================
# TEST 2: THE C# "IRON WALL" RETURN TYPE SHIELD
# Reference: language_standards.py (Line ~443)
# ==============================================================================
def test_csharp_iron_wall_redos():
    """
    Proves the C# function spawner survives pathologically massive nested return
    types without triggering overlapping whitespace ReDoS.
    """
    cs_func = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]

    # The Pathological String: Deeply nested generics, missing the final brace,
    # packed with spaces that would normally trigger (Space)+ Space+ overlaps.
    poison_cs = "    public static async Task<Dictionary<string, List<Tuple<int, string>>>>\n" * 20 + "    BrokenMethod"

    assert_redos_immune(cs_func, poison_cs)

    # Ensure a valid massive return type still works
    valid_cs = "public async Task<List<string>> FetchData() {"
    matches = list(cs_func.finditer(valid_cs))
    assert len(matches) == 1
    assert matches[0].group(1) == "FetchData"


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE REDOS SWEEP: "BARE IDENTIFIER BEFORE ARROW" FAMILY
# ==============================================================================
# All found by a systematic ReDoS sweep across every language's compiled
# patterns (not just the ones with an existing historical-bug comment):
# an unbounded identifier/word-run quantifier with no preceding \b anchor,
# immediately followed by a required-but-often-absent literal suffix
# (=>, ->, __c.getInstance, etc.). Because the leading character class has
# no boundary anchor, the engine retries the greedy-then-backtrack match at
# EVERY position in a long run of matching characters -- O(n^2) total, not
# exponential, but still a real DoS risk on a single pathologically long
# line (e.g. minified/obfuscated code). All bounded with numeric clamps
# instead of possessive quantifiers (`*+`), since those aren't available
# until Python 3.11 and this package supports 3.9+.


def test_csharp_args_lambda_redos_immunity():
    pattern = LANGUAGE_DEFINITIONS["csharp"]["rules"]["args"]
    assert_redos_immune(pattern, "x" * 40000, timeout_sec=3.0)
    assert pattern.search("x => x + 1")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE SYMBOLIC-\b SWEEP (companion to #585's haskell =~ fix)
# ==============================================================================
# Found by a systematic scan for the same bug shape as haskell's
# regex_execution `=~` fix and javascript/typescript's encapsulation `#`
# fix: a purely-symbolic alternative (no letters/digits/underscore) wrapped
# in a shared \b(...)\b group. \b requires a word/non-word transition, so a
# symbolic alternative flanked by \b can only match with NO surrounding
# whitespace/punctuation at either edge -- never how real code is
# idiomatically formatted (operators and superglobals are almost always
# spaced or preceded by other punctuation, not bare word characters).


def test_csharp_events_plus_minus_equals_operators():
    """
    Regression test: `+=`/`-=` (event subscribe/unsubscribe) were inside the
    shared \\b(...)\\b wrapper, so they could only match with no surrounding
    whitespace (e.g. "x+=y") -- never idiomatic C# like "MyEvent += handler".
    """
    pattern = LANGUAGE_DEFINITIONS["csharp"]["rules"]["events"]
    # ruling 2026-12-29 (#12170): hooking up a handler is listeners' alone.
    assert not pattern.search("MyEvent += handler;")
    assert LANGUAGE_DEFINITIONS["csharp"]["rules"]["listeners"].search("MyEvent += handler;")
    assert pattern.search("public event EventHandler Clicked;")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE SWEEP: LITERAL `()` TRAILING-\b BOUNDARY BUGS
# ==============================================================================
# Found while writing go's time_date_logic test (`time.Now()` never
# matched). Broadened the sweep to check every `\b(...)\b`-wrapped
# alternative ending in a literal empty-parens function call, since `)` is
# non-word and whatever follows a function call (`;`, a newline, another
# `.method()`, end of string) is never a word character -- the shared
# trailing \b can never fire. Affects 8 languages; bundled the same way as
# the earlier ReDoS (#631), symbolic-\b (#637), and @-boundary (#645) sweeps.


def test_csharp_should_and_wait_boundary_regression():
    r = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    assert r["test"].search("result.Should().Be(x);")
    # Ruling 2026-12-11 (#8863): a wait with no time limit is concurrency's, so `task.Wait()` is no sleep (#12170); a timed one is.
    assert not r["thread_sleeps"].search("task.Wait();")
    assert r["thread_sleeps"].search("task.Wait(500);")
    assert not r["thread_sleeps"].search("myWait();"), "thread_sleeps incorrectly matched a substring identifier"


# ==============================================================================
# CSHARP: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #775, part of epic #518)
# ==============================================================================
# NOTE: filed as one of 6 new sub-issues (#773-778) after auditing and
# rejecting the epic's founding premise that C/C++/C#/COBOL/Rust/TypeScript
# already had adequate coverage -- see #518's updated "Why" section. This
# language previously had only four isolated regression tests
# (test_csharp_iron_wall_redos covering func_start's multi-line-generic
# ReDoS, test_csharp_args_lambda_redos_immunity, test_csharp_events_plus_
# minus_equals_operators, and test_csharp_should_and_wait_boundary_
# regression), not the full per-signature template. All four are folded
# into this suite below rather than duplicated.
#
# Separately filed as issue #789 (architectural, not fixed here, matching
# this epic's established pattern of scoping pipeline-level findings
# separately from per-language regex correctness): csharp's `func_start`
# regex intentionally stops at the opening `(` and relies on downstream
# `detector.py` brace-search to find the real function body -- this means
# expression-bodied methods (`=>`, no `{` at all) are never counted as
# functions, and a bare call statement with no enclosing scope (C# 9+
# top-level statements) can be hallucinated as a function. The `func_start`
# regex tests below verify its actual, currently observed `.search()`/
# `.finditer()` behavior (which does correctly anchor on real brace-bodied
# method signatures), not the full pipeline's behavior.
CSHARP_RULES = LANGUAGE_DEFINITIONS["csharp"]["rules"]

_CSHARP_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if (x > 0) {", "int x = 1;"),
    ("args", "public Task<int> Foo(int a, int b) {", "Foo(a, b);"),
    ("structural_boundaries", "return x;", "x = 1;"),
    ("func_start", "public int Foo(int a) {", "if (x) {"),
    ("class_start", "public class Foo {", "int x;"),
    ("safety", "try { f(); } catch (Exception e) { g(); }", "x = 1;"),
    ("safety_bypasses", "var x = obj!.Value;", "var x = obj.Value;"),
    ("high_risk_execution", "Environment.Exit(1);", 'Console.WriteLine("hi");'),
    ("io", "File.ReadAllText(path);", "int x = 1;"),
    ("api", "public void Foo() {}", "private void Foo() {}"),
    ("state_mutation", "myField = 5;", "if (x == 5)"),
    ("dead_code", "// if (x) foo();", "// just a note"),
    ("doc", "/// <summary>Does X</summary>", "// just a note"),
    ("test", "[Fact]\npublic void Foo() {}", "x = 1;"),
    ("concurrency", "await Task.Run(() => f());", "x = 1;"),
    ("ui_framework", "public class Home : ComponentBase {}", "x = 1;"),
    ("closures", "x => x + 1", "int x;"),
    ("globals", "public static readonly int MAX_VALUE = 100;", "int x = 1;"),
    ("decorators", "[Obsolete]\npublic void Foo() {}", "public void Foo() {}"),
    ("generics", "List<Foo> items;", "int x;"),
    ("comprehensions", "items.Where(x => x > 0);", "x = 1;"),
    ("scientific", "Math.Sqrt(x);", "Foo(x);"),
    ("reflection_metaprogramming", 'MethodInfo m = typeof(Foo).GetMethod("Bar");', "x = 1;"),
    ("import", "using System.Collections.Generic;", "int x = 1;"),
    ("ownership", "// Author: Jane Doe", "// just a note"),
    ("planned_debt", "// TODO: fix this", "// done"),
    ("fragile_debt", "// HACK: workaround", "// clean"),
    ("spec_exposure", "[SPEC-123]", "// just a note"),
    ("ssr_boundaries", '@page "/counter"', "x = 1;"),
    ("events", "MyEvent?.Invoke(this, args);", "MyEvent += Handler;"),
    ("dependency_injection", "services.AddScoped<IFoo, Foo>();", "x = 1;"),
    ("macros", "#define FOO", "int x = 1;"),
    ("pointers", "IntPtr ptr = IntPtr.Zero;", "int x = 1;"),
    ("memory_alloc", "Marshal.AllocHGlobal(100);", "x = 1;"),
    ("telemetry", '_logger.LogInformation("started");', "x = 1;"),
    ("debug_prints", 'Console.WriteLine("debug");', "x = 1;"),
    ("explicit_casts", "var x = (int)y;", "int x;"),
    ("panics_and_aborts", 'throw new Exception("bad");', "return 0;"),
    ("thread_sleeps", "Thread.Sleep(1000);", "x = 1;"),
    ("bitwise_ops", "x = a << 2;", "x = a + 2;"),
    ("sync_locks", "lock (obj) { f(); }", "x = 1;"),
    ("immutability_locks", "const int x = 1;", "int x = 1;"),
    ("cleanup", "conn.Dispose();", "conn.Open();"),
    ("encapsulation", "private int x;", "public int x;"),
    ("listeners", "button.Click += OnClick;", "x = 1;"),
    ("test_skip", "[Ignore]\npublic void Foo() {}", "public void Foo() {}"),
    ("serialization_parsing", "JsonSerializer.Deserialize<Foo>(json);", "x = 1;"),
    ("regex_execution", "Regex.IsMatch(input, pattern);", "x = 1;"),
    ("time_date_logic", "DateTime.Now;", "x = 1;"),
    ("ipc_rpc_bridges", 'Process.Start("foo");', "x = 1;"),
]

_CSHARP_SIMPLE_CASES = _CSHARP_SIMPLE_CASES[:-1] + [
    # --- DEEP ADVERSARIAL CASES ---
    # branch:
    # #8862: `not` is a negation, not a runtime choice (branch contract); `and`/`or` patterns are short_circuit
    ("short_circuit", "x is a and b", "not_a_branch"),
    ("branch", "yield\nreturn 1;", "yields"),
    ("branch", "if(true)", "iffy"),
    ("branch", "foreach (var x in xs) {", "catch   (Exception)"),  # 2822 corollary 1
    ("branch", "yield return x;", "goto MyLabel;"),  # 2822 corollary 3
    ("branch", "switch\n(", "switcher"),
    ("branch", "x ? y : z", "public int? Foo"),
    # args:
    (
        "args",
        "public static async Task<Dictionary<string, List<Tuple<int, string>>>>\n    BrokenMethod(int a, string b)",
        "BrokenMethod(a, b);",
    ),
    ("args", "public void Foo(ref int x, out string y, params int[] z)", "Foo(ref x, out y);"),
    ("args", "protected internal static readonly int[,,] Foo(int x)", "Foo(x);"),
    ("args", "[Attribute1, Attribute2(1, 2)]\npublic void Foo(int x)", "Foo(x);"),
    ("args", "(x, y, z) =>", "x = y;"),
    ("args", "async (x, y) =>", "x = y;"),
    ("args", "public Foo() : base()", "new Foo();"),
    ("args", "public Foo(int x) {", "Foo(x);"),
    ("args", "record Person(string Name, int Age);", "new Person();"),
    ("args", "public static Complex operator +(Complex a, Complex b)", "a + b;"),
    ("args", "public static implicit operator int(MyClass x)", "int x = 1;"),
    # func_start:
    ("func_start", "public async Task<List<string>> FetchData() {", "int x = 1;"),
    ("func_start", "[Obsolete]\n[return: MaybeNull]\npublic void Foo()", "int x = 1;"),
    ("func_start", "System.Threading.Tasks.Task<int> Foo()", "int x = 1;"),
    ("func_start", "unsafe void* GetPtr()", "int x = 1;"),
    ("func_start", "protected override void TargetFunc(int x)", "int x = 1;"),
    ("func_start", "static readonly ref readonly int Foo()", "int x = 1;"),
    ("func_start", "public static implicit operator int(MyClass x) {", "int x = 1;"),
    ("func_start", "public static Complex operator +(Complex a, Complex b) {", "public delegate void MyDelegate();"),
    # class_start:
    ("class_start", "public abstract partial class MyClass<T, U> : Base<T>, IMyInterface", "new MyClass();"),
    ("class_start", "internal file record struct MyRecord(int X, int Y) : IPoint;", "new MyRecord();"),
    ("class_start", "[Serializable]\npublic class Foo {", "Foo x;"),
    ("class_start", "class Foo<T> : Base<T> {", "Foo<int> x;"),
    ("class_start", "record struct Foo<T>(T Value) : Base<T>;", "Foo<int> x;"),
    # structural_boundaries:
    ("structural_boundaries", "namespace My.Name.Space;", "My.Name.Space x;"),
    ("structural_boundaries", "public enum Color", "Color.Red;"),
    ("structural_boundaries", "public delegate void MyDelegate();", "MyDelegate x;"),
    ("structural_boundaries", "using System;", "Console.WriteLine();"),
    ("structural_boundaries", "yield return", "yields"),
    ("structural_boundaries", "public init;", "init_x"),
]


@pytest.mark.parametrize("signature,positive,negative", _CSHARP_SIMPLE_CASES)
def test_csharp_signature_positive_and_negative(signature, positive, negative):
    pattern = CSHARP_RULES[signature]
    assert pattern is not None, f"csharp's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"csharp {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"csharp {signature!r} incorrectly matched an excluded case: {negative!r}"


def test_csharp_dependency_capture_extracts_using_targets():
    dep = CSHARP_RULES["_dependency_capture"]
    m = dep.search("using System.Collections.Generic;")
    assert m and m.group(1) == "System.Collections.Generic"

    m2 = dep.search("global using static System.Math;")
    assert m2 and m2.group(1) == "System.Math"


def test_csharp_state_mutation_multiline_regression():
    """
    Real bug found and fixed (Rule 13): `^[ \\t]*(?:this\\.)?\\w+[ \\t]*=`
    requires `re.M` for `^` to anchor per-line -- without it, `^` only
    matches true string-start, so this alternative (the plain `field =
    value;` assignment form, arguably the most common state-mutation shape
    in any real C# file) could only ever fire if the assignment happened
    to be the first line of the entire scanned content.
    """
    old_pattern = re.compile(
        r"\b(set|field)\s*[{;]|volatile|ref\s|out\s|^[ \t]*(?:this\.)?\w+[ \t]*=|(?:\w+\.)?(?:Add|Remove|Clear|Insert|Push|Pop|Update)\s*\("
    )
    realistic = "public class Foo {\n    myField = 5;\n}"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    state_mutation = CSHARP_RULES["state_mutation"]
    assert state_mutation.search(realistic)
    assert state_mutation.search("myField = 5;"), "the already-working first-line form must still work"


def test_csharp_dead_code_block_comment_completeness_regression():
    """
    Real bug found and fixed (Rule 12): only checked `//` line comments,
    entirely missing `/* */` block comments despite csharp being a
    `standard_block` language where both styles are equally idiomatic.
    """
    old_pattern = re.compile(
        r"//[ \t]*(?:public|private|protected|internal|class|void|if|for|foreach|while|return|using)\b"
    )
    assert not old_pattern.search("/* if (x) foo(); */"), "sanity check: bug must reproduce"

    dead_code = CSHARP_RULES["dead_code"]
    assert dead_code.search("/* if (x) foo(); */")
    assert dead_code.search("// if (x) foo();"), "the already-working line-comment form must still work"


def test_csharp_globals_static_field_boundary_regression():
    """
    Real bug found and fixed (Rule 9): the `public static ... = `
    alternative ends in `=` (non-word) but shared a trailing `\\b` with
    word-ending siblings -- only fired when the assignment had zero
    whitespace around `=` (`X=5;`), breaking on the idiomatic spaced form
    (`MAX_VALUE = 100;`) that's the dominant real C# style.
    """
    old_pattern = re.compile(
        r"\b(ConfigurationManager|Environment\.|public\s+static\s+(?:readonly[ \t]+)?[\w<>]+\s+[A-Z_0-9]+[ \t]*=|AsyncLocal)\b|\[ThreadStatic\]"
    )
    realistic = "public static readonly int MAX_VALUE = 100;"
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    globals_rule = CSHARP_RULES["globals"]
    assert globals_rule.search(realistic)
    assert globals_rule.search("public static int X=5;"), "the already-working zero-space form must still work"
    assert globals_rule.search("Environment.MachineName;"), "the already-working Environment. form must still work"


def test_csharp_cleanup_and_listeners_pascal_case_regression():
    """
    Real bug found and fixed (grammar mismatch): `cleanup`'s
    `dispose(`/`close(` and `listeners`' `subscribe`/`on` were entirely
    case-sensitive lowercase, but idiomatic C# always PascalCases public
    members -- `.Dispose()`, `.Close()`, Rx.NET's `.Subscribe(...)`, and
    SignalR's `.On<T>(...)` never matched at all; only a non-idiomatic
    lowercase call would.
    """
    old_cleanup = re.compile(r"\b(dispose|close|free|delete|GC\.Collect|GC\.SuppressFinalize)\b\s*\(")
    assert not old_cleanup.search("conn.Dispose();"), "sanity check: bug must reproduce"
    assert not old_cleanup.search("stream.Close();"), "sanity check: bug must reproduce"

    cleanup = CSHARP_RULES["cleanup"]
    assert cleanup.search("conn.Dispose();")
    assert cleanup.search("stream.Close();")
    assert cleanup.search("GC.Collect();"), "the already-working GC.Collect form must still work"

    old_listeners = re.compile(r"\b(on|addEventListener|subscribe|EventHandler)\b|\+=")
    assert not old_listeners.search("observable.Subscribe(x => f(x));"), "sanity check: bug must reproduce"
    assert not old_listeners.search('hubConnection.On<string>("Msg", h);'), "sanity check: bug must reproduce"

    listeners = CSHARP_RULES["listeners"]
    assert listeners.search("observable.Subscribe(x => f(x));")
    assert listeners.search('hubConnection.On<string>("Msg", h);')
    assert listeners.search("public event EventHandler Clicked;"), (
        "the already-working EventHandler form must still work"
    )


def test_csharp_test_skip_xunit_fact_skip_attribute_regression():
    """
    Real coverage gap found and fixed: xUnit's `[Fact(Skip = "...")]` /
    `[Theory(Skip = "...")]` form -- the dominant real xUnit skip idiom --
    was entirely missing (NUnit/MSTest use a standalone `[Ignore]`
    attribute instead, which was already covered).
    """
    old_pattern = re.compile(r"\[(?:Ignore|Skipped)\]|test\.skip\(|mock\(|stub\(|Substitute\.For")
    assert not old_pattern.search('[Fact(Skip = "not ready")]'), "sanity check: bug must reproduce"

    test_skip = CSHARP_RULES["test_skip"]
    assert test_skip.search('[Fact(Skip = "not ready")]')
    assert test_skip.search('[Theory(Skip = "x")]')
    assert test_skip.search("[Ignore]"), "the already-working NUnit/MSTest form must still work"
    assert not test_skip.search("[Fact]"), "a plain [Fact] with no Skip must not be flagged"


def test_csharp_test_vs_regex_execution_no_false_collision():
    """
    Known ambiguity pattern from the issue template: already found in
    TypeScript (`myRegex.test('x')` miscounted as a test-framework call) --
    checked for the same collision given C#'s `Regex.IsMatch`/`.Match(`
    methods. csharp's `test` rule requires specific attribute markers
    (`[Fact]`, `[Test]`, ...) or `Assert.`/`Mock.`/`Substitute.For`/
    `Should()`, none of which overlap with `Regex.IsMatch`/`Regex.Match`/
    `new Regex` -- confirmed clean, no bug (unlike TypeScript's generic
    `.test(` heuristic, C#'s is attribute/prefix-anchored and specific).
    """
    test_rule = CSHARP_RULES["test"]
    regex_rule = CSHARP_RULES["regex_execution"]

    assert not test_rule.search("Regex.IsMatch(input, pattern);")
    assert regex_rule.search("Regex.IsMatch(input, pattern);")

    assert not test_rule.search("var m = Regex.Match(input, pattern);")
    assert regex_rule.search("var m = Regex.Match(input, pattern);")

    assert not test_rule.search("var re = new Regex(pattern);")
    assert regex_rule.search("var re = new Regex(pattern);")


def test_csharp_func_start_generics_redos_immunity():
    """
    Known ambiguity pattern from the issue template, and this language's
    own pre-existing regression test (test_csharp_iron_wall_redos), folded
    into this suite with a proper scaling sweep (not just the original
    single-timing check): deeply nested generic return types must not
    trigger catastrophic backtracking.
    """
    func_start = CSHARP_RULES["func_start"]

    poison_cs = "    public static async Task<Dictionary<string, List<Tuple<int, string>>>>\n" * 20 + "    BrokenMethod"
    assert_redos_immune(func_start, poison_cs, timeout_sec=3.0)

    valid_cs = "public async Task<List<string>> FetchData() {"
    matches = list(func_start.finditer(valid_cs))
    assert len(matches) == 1
    assert matches[0].group(1) == "FetchData"


def test_csharp_func_start_redos_regression():
    """
    Real ReDoS bug found and fixed (Rule 14): the return-type loop's
    trailing whitespace and the final whitespace before the opening `(`
    are two effectively-adjacent unbounded whitespace quantifiers -- once
    a real method never follows (no `(` anywhere), the engine must retry
    every possible split of the same trailing whitespace run across both
    gaps, O(n^2). Confirmed ~4x/doubling, 1.5s at n=32000 on a bare
    `"int foo" + " "*n` payload before the fix. Bounded both to `{1,200}`/
    `{0,200}`, same fix shape already applied in cpp.
    """
    func_start = CSHARP_RULES["func_start"]
    assert_redos_immune(func_start, "int foo" + " " * 100000, timeout_sec=3.0)
    m = func_start.search("public int Foo() {")
    assert m and m.group(1) == "Foo"


def test_csharp_func_start_regex_unchanged_by_789():
    """
    #789 (expression-bodied members never counted; bare top-level calls
    hallucinated as functions) is fixed entirely in detector.py's
    _slice_by_braces (see test_detector_csharp_* in test_detector.py), NOT
    by adding a terminator requirement to this regex. An earlier attempt
    did add a `{`/`=>`-requiring lookahead here, but that broke the
    pre-existing cross-language "extraction gauntlet"
    (test_function_extraction_strict.py), which deliberately tests
    func_start against bare signature fragments with no terminator visible
    at all -- true for csharp's own fixtures there and for most other
    languages' fixtures too (e.g. typescript's
    `"function TargetFunc<T, U>("`). This test locks in that the regex
    still matches a bare fragment exactly as before, so a future change
    doesn't reintroduce that conflict.
    """
    func_start = CSHARP_RULES["func_start"]
    m = func_start.search("protected override void TargetFunc(int x)")
    assert m and m.group(1) == "TargetFunc", "func_start must still match a bare signature fragment with no terminator"


def test_csharp_args_lambda_redos_immunity_folded():
    """
    Pre-existing regression test (test_csharp_args_lambda_redos_immunity),
    folded into this suite unchanged.
    """
    pattern = CSHARP_RULES["args"]
    assert_redos_immune(pattern, "x" * 40000, timeout_sec=3.0)
    assert pattern.search("x => x + 1")


def test_csharp_events_plus_minus_equals_operators_folded():
    """
    Pre-existing regression test (test_csharp_events_plus_minus_equals_
    operators), folded into this suite unchanged.
    """
    pattern = CSHARP_RULES["events"]
    # ruling 2026-12-29 (#12170): hooking up a handler is listeners' alone.
    assert not pattern.search("MyEvent += handler;")
    assert LANGUAGE_DEFINITIONS["csharp"]["rules"]["listeners"].search("MyEvent += handler;")
    assert pattern.search("public event EventHandler Clicked;")


def test_csharp_should_and_wait_boundary_regression_folded():
    """
    Pre-existing regression test (test_csharp_should_and_wait_boundary_
    regression), folded into this suite unchanged.
    """
    r = CSHARP_RULES
    assert r["test"].search("result.Should().Be(x);")
    # Ruling 2026-12-11 (#8863): a wait with no time limit is concurrency's, so `task.Wait()` is no sleep (#12170); a timed one is.
    assert not r["thread_sleeps"].search("task.Wait();")
    assert r["thread_sleeps"].search("task.Wait(500);")
    assert not r["thread_sleeps"].search("myWait();"), "thread_sleeps incorrectly matched a substring identifier"


def test_csharp_intentional_double_classification_sweep():
    """
    Ambiguity sweep finding: several C# constructs legitimately fire two
    signatures representing different perspectives on the same underlying
    action, or share a literal keyword between two independently-authored
    rule lists -- intentional, not false collisions:
    - `class Foo {` -> class_start + structural_boundaries (`class` is a
      literal keyword in both rules' own lists)
    - `// if (x) foo();` -> dead_code + branch (`if` is a literal keyword
      in both rules' own lists)
    - `public static readonly int MAX = 1;` -> globals + immutability_locks
      (`readonly` is a literal keyword in both rules' own lists)
    - `MyEvent += Handler;` -> events + listeners (`+=` is explicitly
      defined in both rules' own alternatives)
    - `public class Home : ComponentBase {}` -> ui_framework +
      ssr_boundaries (`ComponentBase` is a literal keyword in both rules'
      own lists)
    - `Process.Start("foo");` -> ipc_rpc_bridges + high_risk_execution
      (`Process.Start` is a literal keyword in both rules' own lists)
    - `x = a << 2;` -> bitwise_ops (the shift) + state_mutation (the
      assignment) -- any real shift-and-assign statement naturally fires
      both
    - `JsonSerializer.Deserialize<Foo>(json);` -> generics (the `<Foo>`) +
      serialization_parsing -- any generic-typed serialization call
      naturally fires both
    """
    class_decl = "class Foo {"
    assert CSHARP_RULES["class_start"].search(class_decl)
    assert CSHARP_RULES["structural_boundaries"].search(class_decl)

    dead_if = "// if (x) foo();"
    assert CSHARP_RULES["dead_code"].search(dead_if)
    assert CSHARP_RULES["branch"].search(dead_if)

    readonly_field = "public static readonly int MAX = 1;"
    assert CSHARP_RULES["globals"].search(readonly_field)
    assert CSHARP_RULES["immutability_locks"].search(readonly_field)

    event_sub = "MyEvent += Handler;"
    assert not CSHARP_RULES["events"].search(event_sub)  # ruling 2026-12-29 (#12170)
    assert CSHARP_RULES["listeners"].search(event_sub)

    blazor_component = "public class Home : ComponentBase {}"
    assert CSHARP_RULES["ui_framework"].search(blazor_component)
    assert not CSHARP_RULES["ssr_boundaries"].search(blazor_component)  # ruling 2026-12-29 (#12170): a type name alone

    process_start = 'Process.Start("foo");'
    assert CSHARP_RULES["ipc_rpc_bridges"].search(process_start)
    assert CSHARP_RULES["high_risk_execution"].search(process_start)

    shift_assign = "x = a << 2;"
    assert CSHARP_RULES["bitwise_ops"].search(shift_assign)
    assert CSHARP_RULES["state_mutation"].search(shift_assign)

    generic_deserialize = "JsonSerializer.Deserialize<Foo>(json);"
    assert CSHARP_RULES["generics"].search(generic_deserialize)
    assert CSHARP_RULES["serialization_parsing"].search(generic_deserialize)


def test_csharp_spec_exposure_redos_regression():
    """
    Real bug found and fixed (Rule 14): adjacent unbounded quantifiers with
    overlapping character sets (`\\d+` next to `[^\\]]*`) -- the same ReDoS
    shape already found and fixed independently in embedded_python, css,
    tcl, matlab, scheme, typescript, rust, c, and cpp earlier in this epic
    (the 10th hit).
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

    spec_exposure = CSHARP_RULES["spec_exposure"]
    assert_redos_immune(spec_exposure, "[SPEC-" + " " * 100000, timeout_sec=3.0)
    assert spec_exposure.search("[SPEC-123]")
    assert spec_exposure.search("[audit]")


def test_csharp_redos_immunity_sweep():
    """
    ReDoS immunity sweep across csharp's remaining rules with unbounded-
    looking quantifiers, verified via a systematic scaling sweep
    (n=2000/4000/8000/16000/32000) before writing this test.
    """
    assert_redos_immune(CSHARP_RULES["args"], "int foo(int " + "a," * 16000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["args"], "MyClass(" + "a," * 16000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["func_start"], "[" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["class_start"], "class " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["class_start"], "[" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["memory_alloc"], "ArrayPool<" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["generics"], "<A" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["globals"], "public static " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["_dependency_capture"], "using " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(CSHARP_RULES["import"], "using " + "a" * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert CSHARP_RULES["func_start"].search("public int Foo() {")
    assert CSHARP_RULES["class_start"].search("class Foo {")
    assert CSHARP_RULES["args"].search("x => x + 1")


def test_csharp_args_issue_2051_mechanisms():
    """
    Ensures C# args regex handles tuples and generic method signatures.
    References Issue #2051.
    """
    args_regex = CSHARP_RULES["args"]

    # Mechanism 1: tuple return types
    m1 = args_regex.search(
        "internal (bool IsCandidate, bool IsTaskLike) HasEntryPointSignature(MethodSymbol method, BindingDiagnosticBag bag)\n{\n"
    )
    assert m1 is not None, "Failed to match tuple return type"
    assert m1.group(2) == "(MethodSymbol method, BindingDiagnosticBag bag)"

    m1_generic = args_regex.search(
        "public ValueTask<(bool updated, Solution newSolution)> SetCurrentSolutionAsync(Solution oldSolution)\n{\n"
    )
    assert m1_generic is not None, "Failed to match generic-wrapped tuple return type"
    assert m1_generic.group(2) == "(Solution oldSolution)"

    # Mechanism 2: tuple-typed parameters
    m2 = args_regex.search(
        "public bool Equals((ImmutableArray<byte> ContentHash, int Position) x, (ImmutableArray<byte> ContentHash, int Position) y)\n{\n"
    )
    assert m2 is not None, "Failed to match tuple-typed parameters"
    assert (
        m2.group(2)
        == "((ImmutableArray<byte> ContentHash, int Position) x, (ImmutableArray<byte> ContentHash, int Position) y)"
    )

    # Mechanism 3: generic type parameters on methods
    m3 = args_regex.search(
        "private void OnAnyDocumentTextChanged<TArg>(\n    DocumentId documentId,\n    int something\n)\n{\n"
    )
    assert m3 is not None, "Failed to match generic method definition"
    assert m3.group(2) == "(\n    DocumentId documentId,\n    int something\n)"


def test_csharp_doc_line_marker_swallows_line_regression():
    """
    #2672: family-wide `///` -> `///[^\n]*` line-marker fix (the #2658
    shape). csharp's other alternatives (`///\\s*<summary>`, etc.) already
    require the `///` prefix, so this was never a double-count vector here
    -- confirm no corpus/behavior change: a single `///` doc-comment line
    still counts once, and a run of consecutive `///` lines still counts
    once per line (explicit non-goal, unchanged).
    """
    doc = CSHARP_RULES["doc"]

    one_line = "/// <summary>does a thing</summary>\n"
    assert len(doc.findall(one_line)) == 1, "a single `///` doc-comment line must count once"

    # The count alone doesn't distinguish pre/post-fix here (csharp's more
    # specific alternatives already required the `///` prefix, so it never
    # double-counted) -- the observable change is that the match now spans
    # the whole line instead of stopping at the bare 3-char `///` marker.
    m = doc.search(one_line)
    assert m is not None
    assert m.group() == "/// <summary>does a thing</summary>", (
        f"expected the match to swallow the whole line, got {m.group()!r}"
    )

    three_lines = "/// <summary>\n/// does a thing\n/// </summary>\n"
    assert len(doc.findall(three_lines)) == 3, "three `///` lines still count once per line (explicit non-goal)"


def test_csharp_doc_line_marker_redos_immune_regression():
    """#2672 ReDoS probe: a very long unterminated `///` line must fail closed quickly, not hang."""
    assert_redos_immune(CSHARP_RULES["doc"], "///" + "x" * 200000, timeout_sec=3.0)


def test_csharp_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A bare `public`/`internal` counted the modifier anywhere in the code
    stream, including inside a string literal and a `switch` case.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = CSHARP_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("public static SyntaxTree ParseText("), "public static method"
    assert api.search("public sealed partial class CSharpCompilation : Compilation"), "public class"
    assert api.search("internal (bool ok, int n)? TryGet(SimpleNameSyntax x)"), "tuple return type"
    assert api.search("internal TNode ParseWithStackGuard<TNode>(Func<int> f)"), "generic method name"

    # Not declarations -- must not match.
    assert not api.search('case "public":'), "keyword in a switch case"
    assert not api.search('return "public";'), "keyword in a string literal"

    # ReDoS detonation on a modifier run that never reaches a declaration.
    assert_redos_immune(api, "public " + "static " * 20000 + "@", timeout_sec=3.0)


# #3182: Branch C's "opens a block" lookahead, before and after the linear rewrite.
_BRANCH_C_LOOKAHEAD_OLD = r"(?=[ \t\n]*(?:[^)]|\([^)]*\))*[ \t\n]*\)[ \t\n]*(?:\{|=>))"
_BRANCH_C_LOOKAHEAD_NEW = r"(?=(?:[^()]*\([^)]*\))*[^)]*\)[ \t\n]*(?:\{|=>))"
# #5685: the live lookahead also bars `;`, braces and a bare `(` in the parameter text.
_BRANCH_C_LOOKAHEAD_LIVE = r"(?=(?:[^();{}]*\([^);{}]*\))*[^();{}]*\)[ \t\n]*(?:\{|=>))"


def test_csharp_func_start_blanked_verbatim_string_redos_3182():
    """
    `safe_code` blanks string literals to same-length whitespace, so roslyn's
    `verifier.VerifyIL("...", @"<8KB of IL>")` test calls reach func_start as an
    identifier + `(` followed by a huge whitespace run before any `)`. Branch C's old
    lookahead had three overlapping whitespace consumers there -- ~10s per call site,
    ~90s per roslyn test file (60s worker fuse -> 0 functions). This 6KB payload took
    the old regex ~2.4s; the rewrite handles it in about a millisecond.
    """
    func_start = CSHARP_RULES["func_start"]
    assert _BRANCH_C_LOOKAHEAD_LIVE in func_start.pattern

    blanked_verbatim = (" " * 60 + "\n") * 100
    payload = "            verifier.VerifyIL(" + " " * 80 + ",\n" + blanked_verbatim + ");\n"
    assert_redos_immune(func_start, payload, timeout_sec=1.0)
    assert not func_start.search(payload), "a bare call statement is not a declaration"

    # Branch C still accepts a zero-prefix declaration whose params span blank lines.
    decl = "Foo(" + blanked_verbatim + "int x) {"
    m = func_start.search(decl)
    assert m and m.group(3) == "Foo"


def test_csharp_func_start_branch_c_lookahead_equivalence_3182():
    """
    The rewrite must accept exactly the same strings as the old lookahead (it gates
    Branch C, so any difference is a function gained or lost). Exhaustive over every
    string up to length 6 on the alphabet that drives both patterns.
    """
    import itertools

    old = re.compile(_BRANCH_C_LOOKAHEAD_OLD)
    new = re.compile(_BRANCH_C_LOOKAHEAD_NEW)
    alphabet = "()x {=>\n"
    for n in range(7):
        for chars in itertools.product(alphabet, repeat=n):
            s = "".join(chars)
            assert bool(old.match(s)) == bool(new.match(s)), repr(s)


# ==============================================================================
# #3320: adjacent `[...]` runs at a line start (second func_start backtracking trigger)
# A `[...]` run had three derivations (the attribute shield, single `[`/`]` chars in the
# return-type token class, and the `\[...\]` token), so k adjacent brackets parsed 3^k ways
# whenever no identifier + `(` followed. Roslyn's UserDefinedCompoundAssignmentOperatorsTests.cs
# (stacked `[GetA][Get0][G1][operator]1True` expected-output lines) ran past the 60s worker
# fuse and shipped with 0 functions.
# ==============================================================================
def _csharp_func_names(source: str) -> list[str]:
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]
    return [next(g for g in m.groups() if g) for m in func_start.finditer(source)]


def test_csharp_func_start_stacked_inlinedata_redos_3320():
    """Stacked xunit `[InlineData(...)]` lines cost ~2x per extra line before the fix."""
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]
    payload = "        [InlineData(1, 2)]\n" * 400 + "        public void Real(int a, int b) { }\n"
    assert_redos_immune(func_start, payload, timeout_sec=1.0)
    assert _csharp_func_names(payload) == ["Real"]


def test_csharp_func_start_adjacent_bracket_tokens_redos_3320():
    """The roslyn expected-output shape: ~16x per extra line before the fix (12s at six lines)."""
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]
    payload = "".join(f"[GetA][Get0][G1][operator]{i}True\n" for i in range(400))
    assert_redos_immune(func_start, payload, timeout_sec=1.0)
    assert not func_start.search(payload)
    # same run on a single line, and indented (the runtime/roslyn text-in-a-string shapes)
    assert_redos_immune(func_start, "    " + "[a][b][c][d][e][f][g][h][i][j][k][l][m][n] 1\n" * 50, timeout_sec=1.0)
    assert_redos_immune(func_start, "[a]" * 3000 + " x\n", timeout_sec=1.0)
    # empty rank specifiers (the one bracket shape a token may start with) stay linear too
    assert_redos_immune(func_start, "[] " * 300 + "x\n", timeout_sec=1.0)
    assert_redos_immune(func_start, "int [] [,] [] [,,] " * 100 + "x\n", timeout_sec=1.0)


def test_csharp_func_start_compound_assignment_file_shape_under_fuse_3320():
    """A synthetic UserDefinedCompoundAssignmentOperatorsTests.cs: real methods around a 20k-line
    verbatim expected-output blob of adjacent-bracket lines. It must extract every method well inside
    the 60s worker fuse (it used to exceed it, so the file shipped with 0 functions)."""
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]
    blob = "".join(
        f"[GetA][Get0][G1][operator]{i}True\n[GetA][Get0][G1][operator checked]{i + 1}True\n" for i in range(0, 4000, 2)
    )
    source = (
        "public class C\n{\n"
        "    [Fact]\n    public void Test1(bool fromMetadata)\n    {\n"
        '        const string expectedOutput = @"\n' + blob + '";\n    }\n\n'
        "    [Theory]\n    [InlineData(1, 2)]\n    [InlineData(3, 4)]\n    public static int Test2(int a, int b) => a + b;\n"
        "}\n"
    )
    assert _csharp_func_names(source) == ["Test1", "Test2"]
    assert_cpu_below(lambda: _csharp_func_names(source), 5.0, what="func_start sweep")


@pytest.mark.parametrize(
    "source, expected",
    [
        # a method whose attribute has bracketed arguments (an array initialiser, a collection expression)
        ("    [Array(new int[] { })] void M1(int x) { }\n", ["M1"]),
        ("    [A([B])] void Goo(int x) { }\n", ["Goo"]),
        ("    [A(new[] { 1, 2 })]\n    public void Goo(int x) { }\n", ["Goo"]),
        # attribute stacks up to the shield's cap of five, on one line and across lines
        ("[A][B][C][D][E] public void M(int x) { }\n", ["M"]),
        ("    [A]\n    [B]\n    [C]\n    public async Task<int> M(int x) { }\n", ["M"]),
        # return types that carry their own brackets still reach the name through the token alternative
        ("    public int[] Get(int x) { }\n", ["Get"]),
        ("    public T[,] Grid<T>(int x) { }\n", ["Grid"]),
        ("    public int[][] Jagged(int x) { }\n", ["Jagged"]),
        ("    public List<int[]>[] Nest(int x) { }\n", ["Nest"]),
        ("    public (int, string)[] Pairs(int x) { }\n", ["Pairs"]),
        ("    static string[]? Maybe(int x) { }\n", ["Maybe"]),
        # a rank specifier set off by a space (Mono / older corpora style)
        ("    public override byte [] Invoke (int bla) { }\n", ["Invoke"]),
        ("    public static T [,] method<S> () { }\n", ["method"]),
        # a call whose receiver is indexed must not become a phantom function
        ("            _dictionary[new WeakReference(x)] = y;\n", []),
        ("                [.. items.Select(x => x)];\n", []),
        ("        item[await GetOffsetAsync(GetOffset(ref item))] += 1;\n", []),
        ("        [\n            Edit(SemanticEditKind.Update, c => c),\n        ];\n", []),
    ],
)
def test_csharp_func_start_bracket_ownership_parity_3320(source, expected):
    """Brackets now have one owner each (the line-start shield, or a token's `[...]` suffix); every
    legitimate declaration shape that used to match through the redundant derivations still does."""
    assert _csharp_func_names(source) == expected


def test_csharp_func_start_nested_generic_chain_redos_3320():
    """Same mechanism on `<...>`: `.C0<int>.C1<int>...` (runtime's NestedGenericClasses.cs, 260 levels)
    had `<` as a char and as a group start, so it parsed 2^k ways and timed out the file."""
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]
    chain = "".join(f".MyClass{i}<int>" for i in range(260))
    payload = f"      MyClass{chain}\n\n      Console.WriteLine(1);\n"
    assert_redos_immune(func_start, payload, timeout_sec=1.0)
    assert "M" in _csharp_func_names("public class A\n{\n    static int M(int x) { }\n}\n" + payload)
    # deep (3+ level) nesting still reaches the name through the `<` char alternative
    assert _csharp_func_names("    public List<Foo<Bar<Baz>>> Deep(int x) { }\n") == ["Deep"]


def test_csharp_func_start_nested_generic_types_mix_redos_3321():
    """runtime's NestedGenericTypesMix.cs (alternating `MyStructN<int>.MyClassN+1<int>` chains up to 500 levels,
    34 KB) once hung func_start on both streams (#3321). #3320's one-owner-per-`<` fix cleared it; this pins the
    shapes: one long chain line, many short chain lines, and deep non-chained nesting."""
    func_start = LANGUAGE_DEFINITIONS["csharp"]["rules"]["func_start"]

    def chain(levels):
        return "".join(f"{'MyStruct' if i % 2 == 0 else 'MyClass'}{i}<int>." for i in range(levels))

    method = "public class A\n{\n    static int M(int x) { }\n}\n"
    payloads = [f"      {chain(levels)}Run();\n\n      Console.WriteLine(1);\n" for levels in (60, 260, 500)]
    payloads.append("".join(f"      {chain(30)}Q\n" for _ in range(40)))
    payloads.append("    public " + "A<" * 40 + "int" + ">" * 40 + " y;\n")
    payloads.append("    public " + "A<B<C<" * 20 + "int" + ">>" * 20 + " y;\n")
    for payload in payloads:
        assert_redos_immune(func_start, payload, timeout_sec=1.0)
        assert "M" in _csharp_func_names(method + payload)


def test_csharp_mode_b_slicer_compound_assignment_file_shape_3320():
    """The same synthetic file through the real Mode B slicer (`_slice_by_braces`), not just the regex:
    both methods come back with bounded bodies in seconds. Profiling 135 of roslyn's / runtime's largest
    C# files (80 MB) showed the slicer linear in file size (0.07 s/file self time), so the residual
    `Cartography_Mode_B_Braces` cost of #3320 is match volume, not a super-linear scan."""

    from gitgalaxy.core.detector import StructuralExtractor

    blob = "".join(
        f"[GetA][Get0][G1][operator]{i}True\n[GetA][Get0][G1][operator checked]{i + 1}True\n" for i in range(0, 4000, 2)
    )
    source = (
        "public class C\n{\n"
        "    [Fact]\n    public void Test1(bool fromMetadata)\n    {\n"
        '        const string expectedOutput = @"\n' + blob + '";\n    }\n\n'
        "    [Theory]\n    [InlineData(1, 2)]\n    public static int Test2(int a, int b)\n    {\n        return a + b;\n    }\n"
        "}\n"
    )
    splicer = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    blocks, _ = splicer._slice_by_braces(source, "csharp", rules, 0, {})
    assert len(blocks) == 2
    assert_cpu_below(lambda: splicer._slice_by_braces(source, "csharp", rules, 0, {}), 5.0, what="Mode B slicer")


@pytest.mark.parametrize(
    "line",
    [
        "bodyLineCount += 1;",
        "context.PositionTicks += Math.Max(a, b);",
        "_currentIndex += 1;",
        "currentIndex += attributeNodeCount;",
        "offset += wd.offset;",
        "folderSize += (ulong)file.Length;",
        'name += "x";',
        "CreateMatcher(PinyinMode.On)",
    ],
)
def test_csharp_listeners_ignores_arithmetic_and_enum_on_10752(line):
    """#10752: arithmetic/string `+=` and an enum member `.On` are not handler registrations."""
    assert not CSHARP_RULES["listeners"].search(line)


@pytest.mark.parametrize(
    "line",
    [
        "button.Click += OnClick;",
        "x.PropertyChanged += (s, e) => Refresh();",
        "MyEvent += Handler;",
        "a.B += new FooEventHandler(Bar);",
        "x.Y += delegate { Go(); };",
        'hub.On<string>("Msg", h);',
        "obs.Subscribe(x => f(x));",
    ],
)
def test_csharp_listeners_keeps_real_registrations_10752(line):
    assert CSHARP_RULES["listeners"].search(line)


@pytest.mark.parametrize(
    ("line", "sites"),
    [
        ("PropertyChanged?.Invoke(this, e);", 1),
        ("handler.Invoke(sender, args);", 1),
        ("OnSaved?.Invoke(order);", 1),
        ("Progress.Completed?.Invoke();", 1),
        ("BuildFinished?.Invoke(BuildResult.Success);", 1),
        ("method.Invoke(null, new object[] { });", 0),  # reflection
        ("initializeWorkspace?.Invoke(workspace);", 0),  # a delegate parameter
        ("var x = callback.Invoke(3);", 0),
    ],
)
def test_only_a_raise_is_an_events_invoke_10752(line, sites):
    assert len(CSHARP_RULES["events"].findall(line)) == sites


@pytest.mark.parametrize(
    "code",
    [
        '[DllImport("k.dll")] static extern int F();',
        '[LibraryImport("k.dll")] static partial int F();',
        "namespace System.Reflection.Metadata;",
        "Marshal.FreeHGlobal(p);",
    ],
)
def test_csharp_interop_and_namespace_names_are_not_reflection_11125(code):
    assert not CSHARP_RULES["reflection_metaprogramming"].search(code), code
