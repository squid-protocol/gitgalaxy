# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
The `safety` contract (#2869, docs/safety_rule_contract.md), held across
every edited corpus language in one place.

    A site that handles or forestalls a runtime failure at the value level --
    a guarded region's opener or its typed handler, a runtime assertion or
    validation call, a fallback or handled-absence form, an installed
    failure handler or watchdog, or a hardening instruction -- in a form an
    ordinary identifier, type annotation or constructor cannot match.

The per-language strict suites keep their one positive/negative pair per
signal; this module pins the contract's corollaries -- exactly the shapes the
audit found the old rules disagreeing on:

  C1 value-level, not declaration-level: a type name, constructor or
     annotation is invisible (haskell's `Just x`, rust's `Option<T>`,
     scala's `Option[Int]`, python's `TypeGuard`/`@override`, java's
     `Optional<T>`); the runtime call, guarded arm or handled-absence form
     is the shape that counts.
  C2 raising is not handling: `errors.New`, lua's `error(`, kotlin's
     `error(`, haskell's `throw`, livecode's `throw` -- all raise a failure,
     none handle or forestall one.
  C3 one verified owner: a token that also belongs to another signal's
     contract is that signal's alone unless the ledger names a genuine dual
     -- haskell's `finally`/`bracket`/`onException` are cleanup's, lua's
     `<close>`/`<toclose>` are cleanup's, go's `sync.*` is concurrency's,
     cobol's `ON ERROR`/`AT END`/`INVALID KEY` stay branch's.
  C4 structure and reflection are not safety: cobol's `END-*` closers,
     assembly's frame/alignment mechanics, shell's quoted-expansion form,
     python's bare `getattr` (reflection_metaprogramming's) are dropped.
  C5 the ambiguity anchor: an everyday word fires only in its runtime-guard
     form -- shell's `${VAR:-fallback}` behind the fallback operator (a
     bare `"${VAR}"` is ordinary quoting), objective-c's bare `nil` is every
     null literal so only the ARC/assertion vocabulary stays, kotlin's bare
     `fold` is an ordinary fold.
  C6 deliberate duals are kept, not retired: scala's `Try` (immutability_locks
     dual, #2772), rust's `if let` (branch dual, pre-existing), go's
     `errors.Is` (encapsulation dual, #2766), dockerfile's `HEALTHCHECK`
     (func_start dual, #2856).

Each language lists (positives, negatives). A positive must match at least
once; a negative must not match at all. `COUNTS` pins one-site-one-hit
shapes. `DUALS` pins the tokens that fire a different signal, never safety.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune  # type: ignore


def _rule(lang, signal="safety"):
    return LANGUAGE_DEFINITIONS[lang]["rules"][signal]


# lang -> (positives, negatives)
CASES = {
    # --- C1: value-level, not declaration-level -----------------------------------
    "python": (
        [
            "try:",
            "assert x > 0",
            "isinstance(x, int)",
            "except ValueError:",
            "issubclass(C, Base)",
            "hasattr(obj, 'x')",
            "class M(BaseModel):",
        ],
        [
            "except:",
            "except Exception:",
            "except BaseException:",
            "getattr(obj, 'x')",
            "@dataclass",
            "x: TypeGuard[int]",
            "@override",
        ],
    ),
    "embedded_python": (
        [
            "try:",
            "assert x",
            "isinstance(x, int)",
            "except ValueError:",
            "machine.WDT()",
            "alloc_emergency_exception_buf()",
        ],
        ["except:", "except Exception:", "getattr(obj, 'x')"],
    ),
    "haskell": (
        ["try (evaluate x)", "catch handler onErr", "fromMaybe 0 y", "Nothing ->", "mask $ \\restore -> restore act"],
        [
            "Just x -> x",
            "Right y",
            "bracket open close use",
            "onException act handler",
            "probeSafety :: Maybe Int -> Either Int Int",
        ],
    ),
    "rust": (
        ["if let Some(x) = y {", "while let Some(x) = it.next() {", "let x = y.unwrap_or(0);", "None => {"],
        ["match x {", "Some(x) => x,", "let x: Option<i32> = None;", "fn f() -> Result<T, E> {"],
    ),
    "scala": (
        ["require(x > 0)", "assert(x > 0)", "assume(x > 0)", "Try(risky())", "Try {"],
        ["val x: Option[Int] = None", "sealed trait X", "Some(x)", "x | Null"],
    ),
    "java": (
        [
            "try {",
            "catch (Exception e) {",
            "assert x > 0;",
            "Objects.requireNonNull(x)",
            "instanceof String",
            "@Valid",
            "@NotNull",
            "Optional.ofNullable(x).orElse(y)",  # #9777
            "Preconditions.checkNotNull(x)",  # #9779
            "Thread.setDefaultUncaughtExceptionHandler(h)",  # #9781
        ],
        # #9783 (owner ruling): `finally` and a try-with-resources `try (` are teardown, cleanup's
        ["Optional<String> x", "@Immutable", "@Transactional", "finally {", "try (var r = open()) {"],
    ),
    "c": (
        ["assert(x);", "if (setjmp(env)) {", "explicit_bzero(k, n);"],
        ["void abort(void);", "int memcpy_s(void *d, size_t n);", "longjmp(env, 1);"],
    ),
    "cpp": (
        ["try {", "noexcept", "r = std::clamp(v, lo, hi);"],
        ["throw std::invalid_argument(m);", "CHECK(x == 1);"],
    ),
    "ruby": (
        ["rescue IOError => e", "a&.b"],
        ["raise ArgumentError, 'x'", "def validate(x)"],
    ),
    "php": (
        ["try {", "$a ?? $b", "isset($a)"],
        ["throw $e;", "$o->is_array($a)"],
    ),
    # --- C2: raising is not handling -----------------------------------------------
    "go": (
        ["err != nil", "errors.Is(err, target)", "errors.Join(e1, e2)", "recover()"],
        ['errors.New("x")', "sync.WaitGroup", "sync.Once", "context.Context"],
    ),
    "lua": (
        ["pcall(f, x)", "xpcall(f, handler)", "assert(x)"],
        ['error("x")', "type(x)", "getmetatable(x)", "pairs(t)", "ipairs(t)", "<const>", "<close>"],
    ),
    "kotlin": (
        [
            "require(x > 0)",
            "requireNotNull(x)",
            "check(x)",
            "checkNotNull(x)",
            "x is String",
            "x !is String",
            "runCatching { f() }",
            "result.onSuccess { }",
            "result.onFailure { }",
            "as?",
        ],
        ['error("x")', "sealed class X", "val r: Result<Int>", "list.fold(0) { acc, x -> acc + x }"],
    ),
    "livecode": (
        [
            "try",
            "catch tError",
            "finally",
            "lock screen",
            "lock messages",
            "lock errordialogs",
            "assert pValue",
            "strict compilation",
            "is a",
            "is strictly",
        ],
        ["throw x"],
    ),
    # --- C4: structure and reflection are not safety --------------------------------
    "cobol": (
        ["VALIDATE REC-A.", "CHECK REC-B.", "DECLARATIVES."],
        ["END-IF", "END-PERFORM", "END-EVALUATE", "PARA-VALIDATE.", "VALIDATE-X"],
    ),
    "assembly": (
        ["endbr64", "paciasp", "autiasp", "bti", "retab"],
        ["enter", "leave", ".align", ".p2align", "stp x29, x30"],
    ),
    "groovy": (
        ["try {", "catch (Exception e) {", "finally {", "assert x > 0", "instanceof String", "@Valid", "@NotNull"],
        ["Optional<String> x", "@Immutable"],
    ),
    # --- C5: the ambiguity anchor ----------------------------------------------------
    "shell": (
        ["set -e", "set -eu", "trap cleanup EXIT", "command -v gcc", "${HOME:-/root}"],
        ['"${HOME}"', '"$@"', '"$*"'],
    ),
    "objective-c": (
        [
            "@try {",
            "@catch (NSException *e) {",
            "@finally {",
            "__weak id x",
            "__strong id x",
            "__auto_type x",
            'NSAssert(x, @"y")',
            "NSParameterAssert(x)",
        ],
        ["nil", "Nil", "NSError *err"],
    ),
    # --- conformant anchors -----------------------------------------------------------
    "zig": (
        ["errdefer unlock();"],
        ["unreachable;", "@intCast(x)"],
    ),
    "swift": (
        ["precondition(value > 0)"],
        ["default:", "let x = 5"],
    ),
}

# (lang, text, expected hits): one guarded site is one hit; the canonical
# dual-form site (an assertion whose argument is itself a runtime type
# check) is two.
COUNTS = [
    ("python", "assert isinstance(v, int)", 2),
    ("embedded_python", "except:", 0),
    ("embedded_python", "except ValueError:", 1),
    ("haskell", "probeSafety :: Maybe Int -> Either Int Int", 0),
    ("haskell", "x = fromMaybe 0 y", 1),
    ("typescript", "try {\n} catch {\n}", 2),
    ("cobol", "END-IF", 0),
    ("cobol", "VALIDATE REC-A.", 1),
    ("shell", '"${HOME}"', 0),
    ("shell", "${HOME:-/root}", 1),
    ("rust", "match x {", 0),
    ("rust", "None => {", 1),
]

# (lang, text, dual_signal): a token the #2869 audit verified belongs to
# another signal alone -- it must never fire safety.
DUALS = [
    ("haskell", "hClose `finally` conn", "cleanup"),
    ("livecode", "throw x", "panics_and_aborts"),
    ("go", "sync.WaitGroup", None),
    ("scala", "val x: Option[Int]", None),
]

PAYLOADS = [
    "try " * 20000,
    "except" + " " * 50000 + "Exception",
    "except " * 20000,
    "assert " * 20000,
    "None => " * 20000,
    "unwrap_or_else " * 20000,
    "fromMaybe " * 20000,
    "Nothing" + " " * 50000 + "->",
    "err != nil " * 20000,
    "require(" * 20000,
    "Try" + " " * 50000 + "(",
    "DECLARATIVES" * 20000,
    "VALIDATE-" * 20000,
    "set -" + "e" * 50000,
    "trap " + "x" * 100000 + " EXIT",
    "${" + "a" * 30000 + ":-" + "b" * 30000 + "}",
    "endbr64 " * 20000,
    "__weak " * 20000,
    "instanceof " * 20000,
    "runCatching " * 20000,
    "lock screen " * 20000,
    "Err(" + "(" * 40000,
    "Err(a) if " + "x " * 40000,
    "Err(" + "a(b) " * 20000,
    ".checked_" + "a" * 100000,
    "math " + " " * 50000 + ".",
    ".TryParse<" + "a" * 100000,
    "UnhandledException" + " " * 100000,
    "pcall(" * 20000,
    "mprotect(" + "a " * 40000,
    "Integer(" + "(a)" * 20000,
    "Integer(" * 20000,
    "validates_" + "a" * 100000,
    "?." * 40000,
    "guard" + " " * 100000,
    "set_exception_handler" + " " * 100000,
    ".getOrNull" + " " * 100000,
    "std::clamp" + " " * 100000,
    "g_assert" * 20000,
]


@pytest.mark.parametrize("lang", sorted(CASES))
def test_safety_contract_positive_and_negative(lang):
    rule = _rule(lang)
    positives, negatives = CASES[lang]
    for text in positives:
        assert rule.search(text), f"{lang}: contract positive did not match: {text!r}"
    for text in negatives:
        hits = [m.group(0) for m in rule.finditer(text)]
        assert not hits, f"{lang}: contract negative matched {hits!r} in {text!r}"


@pytest.mark.parametrize("lang,text,expected", COUNTS)
def test_safety_one_site_is_one_hit(lang, text, expected):
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert len(hits) == expected, f"{lang}: expected {expected} hits, got {hits!r}"


@pytest.mark.parametrize("lang,text,dual_signal", DUALS)
def test_safety_deliberate_duals_never_fire_safety(lang, text, dual_signal):
    """C3: a token verified to belong to another signal's contract must
    never fire safety, whether or not that other signal is itself pinned
    here (mass conserved, the fortran-COMMON shape read in reverse)."""
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert not hits, f"{lang}: safety fired on the verified {dual_signal or 'other-owner'} dual {text!r}: {hits!r}"
    if dual_signal is not None:
        assert _rule(lang, dual_signal).search(text), f"{lang}: expected {dual_signal!r} to own {text!r}"


# #12186 (keyword depth V4): each form is exactly one hit; each lookalike is none.
_JS_FORMS_12186 = [
    "x.safeParse(a)",
    "await x.safeParseAsync(a)",
    "isNaN(x)",
    "if (isFinite(n)) {",
    "!isNaN(Number(v))",
    "o.hasOwnProperty(k)",
    "Object.prototype.hasOwnProperty.call(o, k)",
    "hasOwnProperty.call(o, k)",
    "window.onerror = report",
    "self.onunhandledrejection = (e) => {",
    "window.addEventListener('error', h)",
    'addEventListener("unhandledrejection", h)',
]
_JS_LOOKALIKES_12186 = [
    "isNaN(x) {",
    "function isNaN(value) {",
    "math.isNaN(x)",
    "img.onerror = reject",
    "window.onerror = null",
    "window.onerror === fn",
    "el.addEventListener('error', h)",
    "socket.on('error', h)",
    "hasOwnProperty(key) {",
    "const isNaNValue = 1",
]
_FORMS_12186: dict[str, list[str]] = {
    "javascript": _JS_FORMS_12186,
    "typescript": _JS_FORMS_12186,
    "python": [
        "math.isfinite(x)",
        "cmath.isnan(z)",
        "isinf(x)",
        "sys.excepthook = h",
        "threading.excepthook = h",
        "sys.unraisablehook = h",
        "loop.set_exception_handler(h)",
        "sys.setrecursionlimit(9)",
        "M.model_validate(d)",
        "M.model_validate_json(s)",
    ],
    "embedded_python": [
        "math.isnan(x)",
        "loop.set_exception_handler(h)",
    ],
    "java": [
        "f.exceptionally(e -> 0)",
        "f\n  .exceptionallyCompose(e -> g)",
        "opt.orElseThrow(() -> new X())",
        "opt.orElseThrow(X::new)",
        "Math.addExact(a, b)",
        "StrictMath.toIntExact(a)",
        "Double.isNaN(d)",
        "s.filter(Double::isFinite)",
    ],
    "go": [
        "math.IsNaN(x)",
        "math.IsInf(x, 0)",
        "r.Body = http.MaxBytesReader(w, r.Body, 1)",
        "io.LimitReader(r, 9)",
        "cmp.Or(a, b)",
        "cmp.Or[string](a, b)",
    ],
    "rust": [
        "    Err(e) => log(e),",
        "Err(Error::Io(ref e)) if e.kind() == K => x",
        "Err(_) | Ok(0) => y",
        "Some(Err(e)) => z",
        "r.inspect_err(|e| l(e))",
        "a.checked_add(b)",
        "u64::saturating_sub(a, b)",
        "u32::try_from(n)",
        "x.try_into()?",
        "xs.map(u8::try_from).collect()",
        "v.is_finite()",
        "x.is_nan()",
    ],
    "csharp": [
        "int.TryParse(s, out var n)",
        "d.TryGetValue(k, out v)",
        "x.GetValueOrDefault(0)",
        "var a = items?[0];",
        "double.IsNaN(d)",
        "AppDomain.CurrentDomain.UnhandledException += H;",
        "TaskScheduler.UnobservedTaskException += H;",
    ],
    "c": [
        "if (setjmp(env) != 0) {",
        "if (sigsetjmp(env, 1)) {",
        "if (__builtin_add_overflow(a, b, &r))",
        "__builtin_umull_overflow(a, b, &r);",
        "__builtin_sub_overflow_p(a, b, r)",
        "explicit_bzero(k, n);",
        "memset_s(k, n, 0, n);",
        "SecureZeroMemory(k, n);",
        "OPENSSL_cleanse(k, n);",
        "sodium_memzero(k, n);",
        "rc = memcpy_s(d, n, s, m);",
        "memmove_s(d, n, s, m);",
        "strcpy_s(d, n, s);",
        "strncpy_s(d, n, s, m);",
        "strcat_s(d, n, s);",
        "sprintf_s(d, n, f);",
        "strlcpy(d, s, n);",
        "strlcat(d, s, n);",
        "set_constraint_handler_s(h);",
        "g_return_if_fail(p);",
        "g_return_val_if_fail(p, -1);",
        "g_assert_cmpint(a, ==, b);",
        "BUG_ON(!p);",
        "BUILD_BUG_ON(sizeof(x) > 8);",
        "if (WARN_ON_ONCE(!p))",
        "if (IS_ERR(p))",
        "if (IS_ERR_OR_NULL(p))",
        "if (isnan(x))",
        "return isinf(x);",
        "ok = isfinite(x);",
        "mprotect(page, size, PROT_NONE);",
    ],
    "cpp": [
        "std::clamp(v, lo, hi)",
        "std::ranges::clamp(v, lo, hi)",
        "if (std::in_range<uint16_t>(p))",
        "auto* t = dynamic_cast<Tls*>(b);",
        "std::dynamic_pointer_cast<Tls>(b)",
        "std::get_if<Err>(&r)",
        "std::holds_alternative<int>(v)",
        "std::from_chars(b, e, n)",
        "std::set_terminate(h);",
        "std::set_new_handler(h);",
        "v.at(i)",
        "p->at(key)",
        "o.has_value()",
        "ABSL_CHECK(id > 0);",
        "ABSL_DCHECK_EQ(a, b);",
        "DCHECK(p);",
        "DCHECK_GT(a, b);",
        "BOOST_ASSERT(p);",
        "BOOST_STATIC_ASSERT(v);",
        "Expects(i < n);",
        "Ensures(r);",
        "std::isnan(x)",
        "explicit_bzero(k, n);",
    ],
    "ruby": [
        "h.dig(:a, :b)",
        "if defined?(x)",
        "x.nan?",
        "x.finite?",
        "x.infinite?",
        "record.valid?",
        "record.invalid?",
        "record.validate!",
        "v.clamp(1, 10)",
        "v.clamp 1..10",
        "u.try(:name)",
        "u.try!(:name)",
        "Integer(raw, exception: false)",
        "Float(s.fetch_value(1), exception: false)",
        "validates :name, presence: true",
        "validate :window_open",
        "validates_presence_of :name",
    ],
    "php": [
        "filter_var($e, FILTER_VALIDATE_EMAIL)",
        "filter_input_array(INPUT_POST, $a)",
        "set_exception_handler($h);",
        "set_error_handler($h);",
        "sodium_memzero($k);",
        "array_key_exists('a', $b)",
        "json_validate($s)",
        "json_last_error() !== 0",
        "preg_last_error_msg()",
        "ctype_digit($s)",
        "\\\\is_array($a)",
        "is_nan($x)",
        "is_string($x)",
        "is_subclass_of($o, A::class)",
    ],
    "kotlin": [
        "v.coerceIn(1, 10)",
        "v.coerceAtLeast(0)",
        "v.coerceAtMost(9)",
        "q.getOrNull(i)",
        "xs.firstOrNull { it > 0 }",
        "xs.maxByOrNull { it }",
        "s.toIntOrNull()",
        "s.toBigDecimalOrNull()",
        "d.awaitOrNull()",
        "m.getOrElse(k) { 0 }",
        "r.getOrDefault(0)",
        "m.getOrPut(k) { v }",
        "s.orEmpty()",
        "s.ifEmpty { d }",
        "s.ifBlank { d }",
        "r.recover { 0 }",
        "r.recoverCatching { 0 }",
        "x.isNaN()",
        "x.isFinite()",
        "Thread.setDefaultUncaughtExceptionHandler(h)",
        "t.uncaughtExceptionHandler = h",
        "val h = CoroutineExceptionHandler { _, e -> log(e) }",
    ],
    "swift": [
        "order.address?.street",
        "items?[0]",
        "a.addingReportingOverflow(b)",
        "a.subtractingReportingOverflow(b)",
        "a.multipliedReportingOverflow(by: b)",
        "a.dividedReportingOverflow(by: b)",
        "x.isNaN",
        "x.isFinite",
        "NSSetUncaughtExceptionHandler { e in f(e) }",
    ],
}
_LOOKALIKES_12186: dict[str, list[str]] = {
    "javascript": _JS_LOOKALIKES_12186,
    "typescript": [*_JS_LOOKALIKES_12186, "  isFinite(x): boolean {"],
    "python": [
        "np.isnan(x)",
        "def isfinite(x):",
        "def setrecursionlimit(n):",
        "if sys.excepthook == h:",
        "def model_validate(self):",
    ],
    "embedded_python": [
        "def isnan(x):",
    ],
    "java": [
        "opt.orElseThrow()",
        "opt.orElseThrow( )",
        "Math.max(a, b)",
        "Double.parseDouble(s)",
    ],
    "go": [
        "func IsNaN(f float64) bool",
        "io.Reader",
    ],
    "rust": [
        "return Err(e);",
        "Err(Error::new(1))",
        "fn try_from(v: u8) -> Self",
        "fn checked_add(self) {}",
        "impl TryFrom<u8> for X {",
        "Ok(v) => Err(v),",
    ],
    "csharp": [
        "int?[] a;",
        "public static bool TryParse(string s)",
        "var n = new string?[5];",
        "int? x = 1;",
    ],
    "c": [
        "int isnan(double x);",
        "void explicit_bzero(void *p, size_t n);",
        "ctx.isnan(x)",
        "o->memcpy_s(d)",
        "mprotect(page, size, PROT_READ | PROT_EXEC);",
        "g_assert_not_reached;",
        "setjmp_count++;",
    ],
    "cpp": [
        "CHECK_SPACE(8);",
        "v.clamp(lo, hi)",
        "int clamp(int v);",
        "map.at()",
        "static_cast<int>(x)",
        "CHECK(x);",
        "REQUIRE(x);",
        "void set_terminate(handler h);",
        "mock.Expects(once);",
        "bool has_value() const;",
    ],
    "ruby": [
        "return @x if defined?(@x)",
        "defined? @x",
        "def dig(*keys)",
        "def valid?(x)",
        "def validate(record)",
        "Integer(raw)",
        "x.integer?",
        "try do_it",
        "self.validate = true",
        "Timeout.timeout(5) { x }",
    ],
    "php": [
        "function is_string($x)",
        "$v->filter_var($a)",
        "Foo::is_array($a)",
        "$is_array = 1;",
        "class_exists($c)",
        "method_exists($o, 'm')",
        "set_time_limit(30);",
        "$my_is_int($x)",
    ],
    "kotlin": [
        "fun findOrNull(k: Key): V?",
        "withTimeoutOrNull(5) { x }",
        "class H : CoroutineExceptionHandler {",
        "val h: CoroutineExceptionHandler",
        "fun coerceIn(a: Int)",
    ],
    "swift": [
        "guard count > 0 else { return }",
        "let t = Foo?.self",
        "var a: Int? = nil",
        "let n = Optional<Int>.none",
        "f(guard: true)",
        "obj.guard(x)",
    ],
}


@pytest.mark.parametrize("lang,text", [(lang, t) for lang, forms in _FORMS_12186.items() for t in forms])
def test_safety_common_forms_are_one_hit_12186(lang, text):
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert len(hits) == 1, f"{lang}: expected one hit in {text!r}, got {hits!r}"


@pytest.mark.parametrize("lang,text", [(lang, t) for lang, forms in _LOOKALIKES_12186.items() for t in forms])
def test_safety_lookalikes_stay_out_12186(lang, text):
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert not hits, f"{lang}: safety matched {hits!r} in {text!r}"


def test_safety_markdown_has_no_rule():
    """C4/absence: markdown has no runtime-guard morphology; the rule stays
    unset, not an empty pattern."""
    assert LANGUAGE_DEFINITIONS["markdown"]["rules"].get("safety") is None


@pytest.mark.parametrize("lang", sorted(CASES))
def test_safety_contract_rules_are_redos_immune(lang):
    rule = _rule(lang)
    for payload in PAYLOADS:
        assert_redos_immune(rule, payload, timeout_sec=3.0)
