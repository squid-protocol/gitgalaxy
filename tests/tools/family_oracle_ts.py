"""Tree-sitter oracles for the keyword-family validity tool (#8863): what a function does, read from a real parser, per language.

`family_oracle.py` scores a scan's family columns against an oracle. Python's is the `ast` module; the languages here use tree-sitter
(`tree_sitter_language_pack`, the `translator` extra). Each language is one `Spec`: which node types are functions, branches, closures and
throws, how to read a function's name and parameters, and which callee names mean print, sleep, regex, clock, file/network I/O or process exit.
Those callee lists are the oracle's own reading of what the family names promise, written here and kept apart from the rules in `standards/`
so the two can disagree. Every list is provisional until the family definitions (#8862) are settled.

Only constructs that mean the same thing in every language are scored: branches, parameters, closures, annotations/attributes/decorators, throws
and exits, bitwise operators in operator position, print, sleep, regex, clock, I/O, and a preceding doc comment. A language gains an oracle by
adding a Spec and running the scan of one real repository through `family_oracle.py`.
"""

from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import Any, NamedTuple

_COMMON_FAMILIES = (
    (
        "struct_branch",
        "branch",
        "decision points: if/else arms, loops, case/default arms, conditional expressions (not && and ||: those are short_circuit's, corollary 0; not catch handlers, goto, return or break: contract corollaries 1 and 3)",
        "branch",
    ),
    (
        "struct_short_circuit",
        "short_circuit",
        "boolean operators whose right operand is evaluated only when the left does not decide: && || and or",
        "short_circuit",
    ),
    ("args", "args", "declared parameters", "args"),
    (
        "struct_closures",
        "closures",
        "anonymous callables: function literals, lambdas, arrow functions, closures",
        "closures",
    ),
    ("struct_decorators", "decorators", "annotations, attributes or decorators on the function", "decorators"),
    ("state_bailout_hits", "bailout", "throw / panic / unreachable marker / process exit", "panics_and_aborts"),
    (
        "bitwise_ops",
        "bitwise",
        "bitwise operators in operator position: << >> ^ & | ~ (and the compound assignments)",
        "bitwise_ops",
    ),
    ("state_print_hits", "print", "ad-hoc debug output to the console", "debug_prints"),
    ("state_halt_hits", "sleep", "sleeps and timed waits", "thread_sleeps"),
    ("arch_regex", "regex", "evaluates or builds a regular expression", "regex_execution"),
    (
        "arch_time",
        "time",
        "instantiates or computes with a clock or calendar value: now/time/date constructors, durations, formatting",
        "time_date_logic",
    ),
    ("arch_io", "io", "opens or reads/writes a file or a network connection", "io"),
    ("is_documented", "doc", "structured documentation directly above (/** */, ///, godoc)", "doc"),
)


class Family(NamedTuple):
    column: str
    oracle: str
    sentence: str
    rule: str


_JS_LANGS = frozenset({"javascript", "typescript"})
# The `test` family (docs/test_rule_contract.md), JavaScript and TypeScript: this oracle's own reading of jest / vitest / mocha /
# jasmine / node:test / playwright / cypress. One site per chain or import line.
_JS_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a `describe` / `it` / `test` declaration (with `.only` / `.skip` / `.each` chains), a "
        "`beforeEach`-style hook (also in `QUnit.module` options or on its `hooks`), `expect`, `assert.x(`, a framework object (jest, vitest, vi, mocha, cy, playwright, QUnit) or a framework "
        "import, one site per chain or import line (not the bare `assert(`: safety's, corollary 1)"
    ),
    "test",
)
_JS_TEST_DECLARATIONS = frozenset({"describe", "it", "test", "xdescribe", "xit", "xtest"})
_JS_TEST_MODIFIERS = frozenset(
    {
        "only",
        "skip",
        "todo",
        "each",
        "concurrent",
        "sequential",
        "shuffle",
        "failing",
        "fails",
        "runIf",
        "skipIf",
        "todoIf",
    }
)
_JS_TEST_HOOKS = frozenset({"beforeEach", "afterEach", "beforeAll", "afterAll"})
_JS_TEST_OBJECTS = frozenset({"jest", "vitest", "vi", "mocha", "cy", "playwright", "QUnit"})
_JS_TEST_MODULES = frozenset(
    {"@jest/globals", "vitest", "mocha", "chai", "sinon", "jasmine", "ava", "tape", "qunit", "node:test", "cypress"}
    | {"jest", "@playwright/test"}
)
_JS_TEST_SCOPES = ("@testing-library/", "vitest/", "chai/")

# The `test` family, Go: the standard `testing` package, testify, gomock, gomega / ginkgo, gotest.tools and gocheck.
_GO_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a function taking `testing.T` / `B` / `F` / `M` / `TB` or a no-argument "
        "`TestX` suite method (one per declaration), a failing, case or fixture call on a testing value (`t.Errorf`, `t.Run`, "
        "`t.Cleanup`), or a call through a testing framework's imported package (`assert.X(`), one site per chain"
    ),
    "test",
)
# A failing assertion, a case declaration (Run, Fuzz, the seed Add) or a fixture. Logging, skipping, Helper, Parallel,
# Name and the timers engage nothing the contract names.
_GO_TEST_CALLS = frozenset(
    {
        "Error",
        "Errorf",
        "Fatal",
        "Fatalf",
        "Fail",
        "FailNow",
        "Run",
        "Fuzz",
        "Add",
        "Cleanup",
        "Setenv",
        "TempDir",
        "Chdir",
    }
)
_GO_TEST_PACKAGES = frozenset(
    {
        "testing",
        "testing/quick",
        "github.com/stretchr/testify/assert",
        "github.com/stretchr/testify/require",
        "github.com/stretchr/testify/mock",
        "github.com/stretchr/testify/suite",
        "github.com/golang/mock/gomock",
        "go.uber.org/mock/gomock",
        "github.com/onsi/gomega",
        "github.com/onsi/ginkgo",
        "github.com/onsi/ginkgo/v2",
        "gotest.tools/assert",
        "gotest.tools/v3/assert",
        "gopkg.in/check.v1",
    }
)

# The `test` family, Java: JUnit 3 / 4 / 5, TestNG, Mockito (PowerMock), AssertJ, Hamcrest, EasyMock and Spring's test support.
_JAVA_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a test, fixture or mock annotation, a JUnit 3 `testX()` method of a `TestCase` "
        "subclass, a framework assertion call, an expectation or stubbing word bound by a framework static import (`verify`, "
        "`when`, `mock`, `fail`), or a call on a framework class, one site per chain (not the `assert` statement: safety's, "
        "corollary 1; not argument matchers)"
    ),
    "test",
)
_JAVA_TEST_PACKAGES = (
    "org.junit.",
    "junit.",
    "org.testng.",
    "org.mockito.",
    "org.powermock.",
    "org.assertj.",
    "org.hamcrest.",
    "org.easymock.",
    "org.springframework.test.",
    "org.springframework.boot.test.",
)
_JAVA_TEST_ANNOTATIONS = frozenset(
    [
        "Test",
        "ParameterizedTest",
        "RepeatedTest",
        "TestFactory",
        "TestTemplate",
        "Before",
        "After",
        "BeforeEach",
        "AfterEach",
        "BeforeClass",
        "AfterClass",
        "BeforeAll",
        "AfterAll",
        "BeforeMethod",
        "AfterMethod",
        "BeforeTest",
        "AfterTest",
        "BeforeSuite",
        "AfterSuite",
        "BeforeGroups",
        "AfterGroups",
        "DataProvider",
        "Rule",
        "ClassRule",
        "Mock",
        "Spy",
        "InjectMocks",
        "Captor",
        "MockBean",
        "SpyBean",
    ]
)
# Names no ordinary identifier matches by accident: a bare call is the framework's unless the file declares or imports its own.
_JAVA_TEST_ASSERTS = frozenset(
    [
        "assertEquals",
        "assertNotEquals",
        "assertEqualsNoOrder",
        "assertTrue",
        "assertFalse",
        "assertNull",
        "assertNotNull",
        "assertSame",
        "assertNotSame",
        "assertArrayEquals",
        "assertIterableEquals",
        "assertLinesMatch",
        "assertThrows",
        "assertThrowsExactly",
        "assertDoesNotThrow",
        "assertTimeout",
        "assertTimeoutPreemptively",
        "assertAll",
        "assertInstanceOf",
        "assertNotInstanceOf",
        "assertThat",
        "assertThatThrownBy",
        "assertThatCode",
        "assertThatObject",
        "assertThatExceptionOfType",
        "assertThatNullPointerException",
        "assertThatIllegalArgumentException",
        "assertThatIllegalStateException",
        "assertThatIOException",
    ]
)
# Everyday words (corollary 3): the framework's only when a static import binds them.
_JAVA_TEST_WORDS = frozenset(
    [
        "fail",
        "verify",
        "verifyNoInteractions",
        "verifyNoMoreInteractions",
        "verifyZeroInteractions",
        "verifyAll",
        "when",
        "given",
        "then",
        "mock",
        "spy",
        "mockStatic",
        "mockConstruction",
        "doReturn",
        "doThrow",
        "doAnswer",
        "doNothing",
        "doCallRealMethod",
        "inOrder",
        "expect",
        "expectLastCall",
        "replay",
        "replayAll",
        "assumeTrue",
        "assumeFalse",
        "assumeThat",
        "assumeNotNull",
    ]
)
_JAVA_TEST_CLASSES = frozenset(
    [
        "Assert",
        "Assertions",
        "Assume",
        "Assumptions",
        "Mockito",
        "BDDMockito",
        "MockitoAnnotations",
        "MockitoJUnit",
        "ArgumentCaptor",
        "EasyMock",
        "PowerMockito",
    ]
)
_JAVA_TEST_MATCHER_CLASSES = frozenset({"ArgumentMatchers", "Matchers", "AdditionalMatchers"})
_JAVA_TEST_MATCHERS = frozenset(
    ["eq", "same", "isNull", "notNull", "times", "never", "atLeast", "atLeastOnce", "atMost", "only", "timeout"]
)


class _JavaTestFile(NamedTuple):
    bound: dict[str, bool]  # an imported simple name (class or static member) -> it is a testing framework's
    static_wildcard: bool  # `import static <framework>.*;`
    wildcard: bool  # `import <framework>.*;`
    declared: frozenset[str]  # the method names the file declares


_RUST_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a test, bench, fixture or mock attribute, a framework macro or call"
        " the file imports or names by its crate (matchers add none; std's assert macros are safety's, 2026-12-28)"
    ),
    "test",
)
# Attribute names (the last path segment, so `#[tokio::test]` is `test`) that declare a test, a case, a fixture or a mock.
_RUST_TEST_ATTRIBUTES = frozenset(
    [
        "test",
        "bench",
        "should_panic",
        "rstest",
        "fixture",
        "case",
        "test_case",
        "wasm_bindgen_test",
        "quickcheck",
        "automock",
    ]
)
# owner ruling 2026-12-28 (#12170, overturning #11123): std's runtime assertion macros, `debug_assert*!` with them, are
# `safety`'s sites (C1), not `test`'s
_RUST_STD_ASSERTS = frozenset(
    {"assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq", "debug_assert_ne"}
)
_RUST_TEST_CRATES = frozenset(
    [
        "tokio_test",
        "serde_test",
        "mockall",
        "proptest",
        "quickcheck",
        "rstest",
        "insta",
        "assert_matches",
        "claims",
        "pretty_assertions",
    ]
)
_RUST_TEST_MATCHER_MODULES = frozenset({"predicate", "predicates", "strategy"})
# What a glob import of one of those crates (`use proptest::prelude::*`) can have brought in.
_RUST_TEST_WORDS = frozenset(
    [
        "assert_ok",
        "assert_err",
        "assert_some",
        "assert_none",
        "assert_pending",
        "assert_ready",
        "assert_ready_eq",
        "assert_ready_ok",
        "assert_ready_err",
        "assert_matches",
        "assert_snapshot",
        "assert_debug_snapshot",
        "assert_json_snapshot",
        "assert_yaml_snapshot",
        "assert_tokens",
        "assert_ser_tokens",
        "assert_de_tokens",
        "assert_ser_tokens_error",
        "assert_de_tokens_error",
        "prop_assert",
        "prop_assert_eq",
        "prop_assert_ne",
        "prop_assume",
        "proptest",
        "quickcheck",
        "mock",
    ]
)


class _RustTestFile(NamedTuple):
    bound: dict[str, bool]  # a `use`d name -> it is a testing framework's (and not a matcher)
    wildcard: bool  # `use <framework>::*;` or `#[macro_use] extern crate <framework>;`
    declared: frozenset[str]  # the functions and macros the file declares


# #11123: the `explicit_casts` contract names a cast expression, a conversion call or a cast keyword. The conversion calls
# are standard-library ones: what Java and C# count (owner Q1, 2026-12-02), Kotlin's `.toX()`, C's and C++'s string-to-number
# and multibyte calls, Rust's conversion traits and `parse`, and the JavaScript set TypeScript shares.
_CAST_FAMILY = (
    "state_cast_hits",
    "cast",
    (
        "explicit type conversion: a cast expression or cast keyword (C-style and named casts, `as`; not `as const`, `satisfies` or "
        "an import rename) or a standard-library conversion call"
    ),
    "explicit_casts",
)
_CAST_LANGS = ("c", "cpp", "java", "rust", "typescript")  # C# and Kotlin add the row in `OracleA`
_CPP_NAMED_CASTS = ("static_cast", "dynamic_cast", "reinterpret_cast", "const_cast", "bit_cast")
_CSHARP_CONVERSION = re.compile(
    r"^(?:(?:global::)?System\.(?:Numerics\.|Net\.)?)?(?:"
    r"Convert\.(?:(?:Try)?(?:To|From)\w+|ChangeType)"
    r"|BitConverter\.(?:To\w+|GetBytes|TryWriteBytes|\w+BitsTo\w+|\w+To\w*Int\d+Bits)"
    r"|(?:sbyte|byte|short|ushort|int|uint|long|ulong|nint|nuint|char|float|double|decimal|bool|SByte|Byte|U?Int(?:16|32|64|128|Ptr)"
    r"|Half|Single|Double|Decimal|Boolean|Char|DateTimeOffset|DateTime|DateOnly|TimeOnly|TimeSpan|Guid|Enum|Version|IPAddress"
    r"|IPEndPoint|BigInteger)\.(?:Try)?Parse(?:Exact)?(?:<.+>)?"
    r"|(?:DateTimeOffset|DateTime|DateOnly|TimeOnly|TimeSpan)\.From\w+"
    r"|Enum\.ToObject"
    r"|(?:char|Char)\.(?:ConvertToUtf32|ConvertFromUtf32|GetNumericValue))$"
    r"|\.Cast<.+>$"
)
_C_CONVERSION = re.compile(
    r"^(?:ato(?:i|l|ll|f)|(?:str|wcs)to(?:l|ll|ul|ull|f|d|ld|imax|umax)|mbstowcs|wcstombs|mbsrtowcs|wcsrtombs|mbrtowc|wcrtomb"
    r"|mbtowc|wctomb|btowc|wctob|mbrtoc(?:16|32)|c(?:16|32)rtomb)$"
)
# C++: C's calls, plain or `std::`, and the ones that are only the library's when written `std::`
_CPP_STD_CONVERSION = re.compile(
    r"^(?:::)?std::(?:sto(?:i|l|ll|ul|ull|f|d|ld)|to_w?string|(?:from|to)_chars|to_integer|to_underlying|as_(?:writable_)?bytes"
    r"|ranges::to)$"
)
# #12203: `std::string(x)` / `std::string{x}`, one argument
_CPP_STRING_TYPE = re.compile(r"^(?:::)?std::(?:w|u8|u16|u32)?string(?:_view)?$")
_JS_CONVERSION = re.compile(r"^(?:Number|String|Boolean|BigInt|Symbol|Array\.from|(?:Number\.)?parse(?:Int|Float))$")
# Rust: `x.into()` / `s.parse()` / `x.to_string()` (no argument), the digit and bit/byte methods, the `T::from..(`
# constructors, `transmute`, the downcasts, and a conversion passed as a function (`.map(String::from)`)
_RUST_NO_ARGUMENT_CONVERSIONS = frozenset(
    "into try_into parse to_string to_string_lossy to_str to_owned to_vec to_path_buf into_string into_vec "
    "into_boxed_slice into_boxed_str cast cast_mut cast_const".split()
)
_RUST_NAMED_CONVERSION = re.compile(r"^(?:transmute(?:_copy)?|downcast(?:_\w+)?)$")
_RUST_TRAIT_CALL = re.compile(r"(?:\b(?:ToString|ToOwned|String|str)|\])>?::(?:to_string|to_owned|to_vec)$")
_RUST_REFERENCE_CONVERSIONS = frozenset(
    {"to_string", "to_owned", "to_vec", "into", "try_into", "from", "try_from", "from_str"}
)
_RUST_METHOD_CONVERSION = re.compile(r"^(?:to_digit|to_bits|to_(?:be|le|ne)_bytes)$")
_RUST_PATH_CONVERSION = re.compile(
    r"^(?:from|try_from|from_str|from_str_radix|from_utf8(?:_lossy)?(?:_unchecked)?(?:_mut)?|from_utf16(?:_lossy)?"
    r"|from_u32(?:_unchecked)?|from_digit|from_(?:be|le|ne)_bytes|from_bits)$"
)
# a macro's arguments are an opaque token tree, so the calls in one are read from its text
_RUST_CONVERSION_IN_MACRO = re.compile(
    r"\.\s*(?:into|try_into|parse|to_string|to_string_lossy|to_str|to_owned|to_vec|to_path_buf|into_string|into_vec"
    r"|into_boxed_slice|into_boxed_str|cast|cast_mut|cast_const)(?:::<[^()\n]{0,80}>)?\s*\(\s*\)"
    r"|\.\s*(?:to_digit|to_bits|to_(?:be|le|ne)_bytes)\s*\("
    r"|(?:\btransmute(?:_copy)?|(?:\.\s*|::)downcast\w{0,30})(?:::<[^()\n]{0,80}>)?\s*\("
    r"|::\s*(?:from|try_from|from_str|from_str_radix|from_utf8\w{0,20}|from_utf16\w{0,8}|from_u32\w{0,10}|from_digit"
    r"|from_(?:be|le|ne)_bytes|from_bits)(?:::<[^()\n]{0,80}>)?\s*\("
)
_KOTLIN_CONVERSION = re.compile(r"\.to(?:Int|Long|Short|Byte|Double|Float|String|Boolean|UInt|ULong|UShort|UByte)$")
_JAVA_CONVERSION = re.compile(
    r"^(?:(?:java\.\w+\.)?(?:[A-Z]\w*\.valueOf|(?:Byte|Short|Integer|Long|Float|Double|Boolean)\.(?:parse\w*|decode)"
    r"|Character\.(?:forDigit|digit|getNumericValue|toChars)"
    r"|(?:Instant|Duration|Period|LocalDate(?:Time)?|LocalTime|ZonedDateTime|OffsetDateTime|OffsetTime|ZoneId|ZoneOffset|Year"
    r"|YearMonth|MonthDay|DayOfWeek|Month)\.(?:parse|of\w*|from)))$"
)
# the value-to-text forms convert their ARGUMENT; the no-argument `Integer.toString()` is an instance call on a variable
_JAVA_TO_TEXT = re.compile(
    r"^(?:Byte|Short|Integer|Long|Float|Double)\.to(?:String|HexString|OctalString|BinaryString|UnsignedString)$"
)


# #11123: the `generics` contract names a type-parameter list on a declaration or an instantiation, in the language's
# bracket syntax. The grammar settles what the text cannot: `<` as an operator, Go's `a[i]` and a built-in `map[K]V` are
# no list. Not read: an empty `<>` (the Java diamond is an open owner question; C++ `template<>` declares no parameter),
# the `<..>` of a cast (`static_cast<T>`, TypeScript `<Foo>y`: explicit_casts' construct), and a bare `where` / `impl
# Trait` / `keyof`, which constrain or derive a type without a bracketed list. One list the grammar files elsewhere: Go's
# `pkg.New[string]()` parses as an index, but a predeclared type name is no index value.
_GENERIC_FAMILY = (
    "struct_generics",
    "generics",
    "a non-empty type-parameter or type-argument list on a declaration or an instantiation (not a cast's `<..>`)",
    "generics",
)
_GENERIC_LANGS = ("cpp", "go", "java", "rust", "typescript")  # C# and Kotlin add the row in `OracleA`
_GENERIC_LISTS = frozenset(
    {
        "type_parameters",
        "type_parameter_list",
        "type_arguments",
        "type_argument_list",
        "template_parameter_list",
        "template_argument_list",
    }
)


_GO_PREDECLARED = frozenset(
    "any bool byte complex64 complex128 error float32 float64 int int8 int16 int32 int64 rune string uint uint8 uint16 "
    "uint32 uint64 uintptr".split()
)


def _go_instantiation_as_index(node) -> bool:
    """A Go `index_expression` (the only grammar here with an `operand` field on one) whose index is a predeclared type."""
    index = node.child_by_field_name("index")
    return (
        node.type == "index_expression"
        and node.child_by_field_name("operand") is not None
        and index is not None
        and _text(index) in _GO_PREDECLARED
    )


def _generic_site(node) -> str | None:
    """The token of the type-parameter / type-argument list `node` is, else None."""
    if _go_instantiation_as_index(node):
        return node.type
    if node.type not in _GENERIC_LISTS or not node.named_child_count:
        return None
    parent = node.parent
    if parent.type == "type_assertion":
        return None
    if parent.type == "template_function" and _text(parent.child_by_field_name("name")) in _CPP_NAMED_CASTS:
        return None
    return node.type


# #11123: the `safety` contract (docs/safety_rule_contract.md): a site that handles or forestalls a runtime failure at the
# value level. Read from the contract and its recorded rulings, not from the language rules. A plain test (`x == null`,
# `typeof`) is no site; Go's error check is. Java leaves out `finally` and try-with-resources (cleanup's, #9783), and raising
# is not handling (C2). Rust `assert!` (and `assert_eq!`, `assert_ne!`, `debug_assert*!`) and Kotlin `assert(` are sites:
# owner ruling 2026-12-28 (#12170) gives the built-in runtime assertion to safety in every language, overturning #11123. The C++ guard types and the C# `required` / `nameof` stay: #2870 closed leaving them in place.
_SAFETY_FAMILY = (
    "def_safety",
    "safety",
    (
        "a guarded region's opener or handler, a runtime assertion or validation call, a fallback or handled-absence form, or an "
        "installed failure handler (not a plain null or type comparison, not a raise)"
    ),
    "safety",
)
_SAFETY_LANGS = ("cpp", "go", "java", "rust", "typescript")  # C# and Kotlin add the row in `OracleA`
_GUARD_REGIONS = {
    "cpp": ("try_statement", "catch_clause"),
    "csharp": ("try_statement", "catch_clause", "finally_clause"),
    "java": ("try_statement", "catch_clause"),
    "kotlin": ("try_expression", "catch_block", "finally_block"),
    "typescript": ("try_statement", "catch_clause", "finally_clause"),
}
_CPP_GUARD_TYPES = re.compile(
    r"^(?:::)?std::(?:unique_ptr|shared_ptr|weak_ptr|optional|expected|span|variant|lock_guard|atomic)\b"
)
_CPP_SAFETY_CALL = re.compile(r"(?:^|\.|->)(?:assert|static_assert|value_or)$")
_JAVA_SAFETY_CALL = re.compile(
    r"^(?:(?:java\.util\.)?Objects\.(?:requireNonNull\w*|check(?:Index|FromToIndex|FromIndexSize))|requireNonNull(?:Else(?:Get)?)?"
    r"|(?:[\w.]+\.)?(?:Preconditions\.check\w+|Validate\.\w+)"
    r"|(?:[\w.]+\.)?Assert\.(?:notNull|isTrue|isNull|hasText|hasLength|notEmpty|state|noNullElements))$"
)
_JAVA_SAFETY_METHODS = frozenset(
    {"orElse", "orElseGet", "getOrDefault", "setDefaultUncaughtExceptionHandler", "setUncaughtExceptionHandler"}
)
_JAVA_VALIDATION = frozenset({"Valid", "Validated", "NotNull", "NonNull", "NotBlank"})
_CSHARP_SAFETY_CALL = re.compile(
    r"^(?:nameof|(?:[\w.]+\.)?(?:ThrowIf\w*|(?:Debug|Trace|Contract)\.(?:Assert|Requires|Ensures)(?:<[\w.]+>)?))$"
)
_CSHARP_VALIDATION = frozenset({"Required", "NotNull", "Authorize"})
_TS_SAFETY_CALL = re.compile(
    r"^(?:assert|(?:console|Debug)\.assert|z\.(?:string|object|parse)|v\.(?:string|parse)|Array\.isArray|Object\.hasOwn|Number\.is\w+)$"
    r"|(?:\.|\?\.)catch$"
)
_KOTLIN_SAFETY_CALL = frozenset(
    {"require", "requireNotNull", "check", "checkNotNull", "assert", "runCatching", "onSuccess", "onFailure"}
)
_RUST_FALLBACKS = ("unwrap_or", "unwrap_or_else", "unwrap_or_default", "ok_or", "ok_or_else", "map_or", "map_or_else")
_RUST_FALLBACK_IN_MACRO = re.compile(r"\.\s*(" + "|".join(_RUST_FALLBACKS) + r")\b")
_GO_ERROR_NAME = re.compile(r"(?:^|\.)\w*(?:err|Err|error|Error)\d*$")


# #11125: the `immutability_locks` contract (docs/immutability_locks_rule_contract.md): an added marker or lock call that
# keeps a binding or value from changing. Read from the contract (C1-C4), not from the language rules. A lock on a class
# hierarchy or on a function's behaviour is no site (C2): Java `final class` / method, C++ `final` / `consteval`, Rust `const fn`.
_FREEZE_FAMILY = (
    "def_freeze_hits",
    "freeze",
    (
        "a modifier, qualifier, restricted constant declaration or runtime lock call that keeps a binding or value from "
        "changing (not the ordinary binding keyword, not a lock on a class or a function)"
    ),
    "immutability_locks",
)
_FREEZE_LANGS = (
    "c",
    "cpp",
    "go",
    "java",
    "javascript",
    "rust",
    "typescript",
)  # C#, Dart, PHP, Ruby, shell, Kotlin and Scala add their own row
_JAVA_LOCK_CALL = re.compile(
    r"(?:^|\.)(?:unmodifiable[A-Z]\w*|toImmutable\w*)$|(?:^|\.)Immutable[A-Z]\w*\.(?:of|copyOf)$"
)
_JAVA_FINAL_NOT_DATA = ("class_declaration", "record_declaration", "method_declaration")


def _freeze_sites(lang: str, node) -> list[str]:
    """The tokens of the immutability locks `node` itself is."""
    t = node.type
    if lang in ("c", "cpp"):
        if t != "type_qualifier":
            return []
        word = _text(node)
        # a `constexpr` function is a promise about behaviour, not a lock on data (C2)
        if word == "constexpr" and node.parent.type == "function_definition":
            return []
        return [word] if word in ("const", "constexpr") else []
    if lang == "go":
        return ["const"] if t == "const_declaration" else []
    if lang == "rust":
        if t == "const_item":
            return ["const"]
        if t == "static_item" and not any(c.type == "mutable_specifier" for c in node.children):
            return ["static"]
    elif lang == "java":
        if t == "modifiers" and node.parent.type not in _JAVA_FINAL_NOT_DATA:
            # the pinned grammar wraps the keyword in a `modifier` node, older ones do not: match the text
            return ["final" for c in node.children if _text(c) == "final"]
        if t == "method_invocation":
            full = _callee(node)
            return [_text(node.child_by_field_name("name"))] if _JAVA_LOCK_CALL.search(full) else []
    elif lang == "typescript":
        found = []
        previous = None
        for child in node.children:
            if child.type == "readonly" and not child.is_named and previous != "-":  # `-readonly` removes the lock
                found.append("readonly")
            previous = child.type
        if t == "as_expression" and any(c.type == "const" for c in node.children):
            found.append("as const")
        if t == "call_expression" and _callee(node) in ("Object.freeze", "Object.seal"):
            found.append(_callee(node))
        return found
    elif lang == "csharp":
        if t == "modifier" and _text(node) in ("const", "readonly"):
            return [_text(node)]
        if t == "accessor_declaration" and any(c.type == "init" for c in node.children):
            return ["init"]
        if t in ("identifier", "generic_name") and re.match(r"Immutable[A-Z]", _text(node)):
            # `generic_name` holds its identifier: count the name once
            return [] if node.parent.type == "generic_name" else [_text(node).split("<")[0]]
    elif lang == "javascript":  # `const` is the ordinary binding (C1): the lock calls are the sites
        if t == "call_expression" and _callee(node) in ("Object.freeze", "Object.seal"):
            return [_callee(node)]
    elif lang == "dart":  # `final` is the ordinary binding (C1): `const` and `@immutable` are the added forms
        if t == "const_builtin":
            return ["const"]
        if t in ("annotation", "marker_annotation") and _text(node) == "@immutable":
            return ["@immutable"]
    elif lang == "php":  # all three are opt-in; `final class` / `final function` lock a hierarchy (C2)
        if t == "const_declaration":
            return ["const"]
        if t == "readonly_modifier":
            return ["readonly"]
        if t == "final_modifier" and node.parent.type in (
            "const_declaration",
            "property_declaration",
            "property_promotion_parameter",
        ):
            return ["final"]
        if t == "function_call_expression" and _text(node.child_by_field_name("function")).lstrip("\\") == "define":
            return ["define"]
    elif (
        lang == "ruby"
    ):  # `.freeze` is the runtime lock call; a local or a method that is merely named so is not one (C3)
        if t == "call" and _text(node.child_by_field_name("method")) == "freeze":
            return ["freeze"]
        parent = node.parent.type if node.parent is not None else ""
        if t == "identifier" and _text(node) == "freeze" and parent in ("body_statement", "block_body"):
            return ["freeze"]
    elif lang == "bash":
        return _sh_freeze_sites(node) if t == "declaration_command" else []
    elif lang == "kotlin":  # `val` is the ordinary binding (C1): `const` and the lock calls are the sites
        if t == "property_modifier" and _text(node) == "const":
            return ["const"]
        if t == "call_expression":
            full = _text(node.named_children[0]) if node.named_children else ""
            return [full] if _JAVA_LOCK_CALL.search(full) else []
    elif lang == "scala":  # `val` is the ordinary binding (C1): `final val` and an `immutable.X` choice are the sites
        if t == "val_definition":
            modifiers = next((c for c in node.children if c.type == "modifiers"), None)
            return ["final"] if modifiers is not None and "final" in _text(modifiers).split() else []
        if t in ("field_expression", "stable_type_identifier"):
            head, _, member = _text(node).rpartition(".")
            return ["immutable."] if head.split(".")[-1] == "immutable" and member[:1].isupper() else []
    return []


def _sh_freeze_sites(node) -> list[str]:
    """`readonly x`, or `local` / `declare` / `typeset` with an `r` flag: one site per command. Not a site: `-f` locks a
    function (C2), `-p` prints, and a command that names nothing only lists."""
    keyword = node.children[0].type
    flags = "".join(_text(c)[1:] for c in node.named_children if c.type == "word" and _text(c).startswith("-"))
    named = any(c.type in ("variable_assignment", "variable_name") for c in node.named_children)
    if not named or set(flags) & {"f", "F", "p"}:
        return []
    return [keyword] if keyword == "readonly" or "r" in flags else []


# #11125: the `pointers` contract (signal_contracts.py): a site that takes, holds or dereferences a raw memory address -- an
# address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax.
# Read from the contract, not from the language rules. No site: a reference (C++ `&r`, Rust `&x` and `*x` on one), an
# integer size type (`size_t`, `ptrdiff_t`), and `->` where it is an arrow of a return type and not a member access.
_POINTER_FAMILY = (
    "state_pointers",
    "pointer",
    (
        "an address-of, a pointer declaration or dereference, a member access through a pointer, or an unsafe pointer or "
        "raw-handle type (not a safe reference, not a size type, not a return-type arrow)"
    ),
    "pointers",
)
_ENCAPSULATION_FAMILY = (
    "def_encapsulation",
    "encapsulation",
    "Declaration-position markers that keep a name out of the public surface (#2766): a non-public modifier, a "
    "`#name` member, a restricted `pub(...)`, a file-scope `static`, a `private:` label, a lowercase Go name",
    "encapsulation",
)
_ENCAPSULATION_LANGS = (
    *("c", "cpp", "csharp", "go", "java", "javascript", "php", "rust", "typescript"),
    *("apex", "dart", "kotlin", "objc", "ruby", "scala", "solidity", "swift"),
)
# the node each grammar wraps a visibility keyword in, and the words in it that are not public (C2)
_MODIFIER_WORDS = {
    "apex": ("modifier", ("private", "protected")),
    "kotlin": ("visibility_modifier", ("private", "protected", "internal")),
    "swift": ("visibility_modifier", ("private", "fileprivate", "internal")),
    "scala": ("access_modifier", ("private", "protected")),
    "solidity": ("visibility", ("private", "internal")),
    "objc": ("visibility_specification", ("@private", "@protected", "@package")),
}
_RUBY_HIDERS = ("private", "protected")
# where a bare `private` is a statement, so a call, and not the read of a value
_RUBY_STATEMENTS = ("program", "body_statement", "then", "else", "block_body", "begin")
_HASH_MEMBERS = ("field_definition", "public_field_definition", "method_definition", "method_signature")


def _file_scope(node) -> bool:
    """Is `node` outside every block and class body? A `static` there has internal linkage; inside a function it is
    storage and inside a class it is a member without an instance (C4)."""
    while node.parent is not None:
        node = node.parent
        if node.type in ("compound_statement", "field_declaration_list"):
            return False
    return True


def _go_unexported_func(fn) -> list[str]:
    """The function's own lowercase name, a visibility choice everywhere but `package main` (#5897). `count` walks
    only the function's children, so the name is read from here."""
    if fn.type not in ("function_declaration", "method_declaration"):
        return []
    name = _text(fn.child_by_field_name("name"))
    if not name[:1].islower():
        return []
    root = fn
    while root.parent is not None:
        root = root.parent
    for c in root.named_children:
        if c.type == "package_clause" and any(_text(p) == "main" for p in c.named_children):
            return []
    return ["lowercase func"]


def _ruby_hider_call(node) -> bool:
    """Is `node` a `private` / `protected` call with no receiver (`private :a`, `private def f`)?"""
    if node is None or node.type != "call" or node.child_by_field_name("receiver") is not None:
        return False
    return _text(node.child_by_field_name("method")) in _RUBY_HIDERS


def _ruby_hidden_def(fn) -> list[str]:
    """`private def f`: the marker wraps the function's own node, which `count` walks from inside."""
    call = fn.parent.parent if fn.parent is not None and fn.parent.type == "argument_list" else None
    return [_text(call.child_by_field_name("method"))] if _ruby_hider_call(call) else []


def _ruby_hider(node) -> list[str]:
    parent = node.parent
    if node.type != "identifier" or parent is None or _text(node) not in _RUBY_HIDERS:
        return []
    bare = parent.type in _RUBY_STATEMENTS
    called = _ruby_hider_call(parent) and parent.child_by_field_name("method").start_byte == node.start_byte
    return [_text(node)] if bare or called else []


def _dart_hidden_declaration(body) -> list[str]:
    """The markers on the signature of `body` (a sibling of it): a `_name` and `@protected`. A local variable
    declares no member (C4), and a use of a `_name` declares nothing (C1)."""
    sig = body.prev_named_sibling
    while sig is not None and "comment" in sig.type:
        sig = sig.prev_named_sibling
    if sig is None or not sig.type.endswith("signature"):
        return []
    inner = sig.named_children[0] if sig.type == "method_signature" else sig
    names = [_text(c) for c in inner.named_children if c.type == "identifier"]
    if inner.type.endswith("constructor_signature"):
        names = names[1:]  # the first is the class's name, declared where the class is
    found = ["_name"] if names and names[-1].startswith("_") else []
    prev = sig.prev_named_sibling
    while prev is not None and (prev.type == "annotation" or "comment" in prev.type):
        if prev.type == "annotation" and _text(prev) == "@protected":
            found.append("@protected")
        prev = prev.prev_named_sibling
    return found


def _encapsulation_sites(lang: str, node) -> list[str]:
    """The non-public markers `node` states (docs/encapsulation_rule_contract.md); a use of a hidden name is none."""
    kind = node.type
    if lang in _MODIFIER_WORDS:
        wrapper, words = _MODIFIER_WORDS[lang]
        if lang == "solidity" and kind == "internal" and node.parent.type == "constructor_definition":
            return ["internal"]  # a constructor's visibility has no wrapper node
        if kind != wrapper:
            return []
        word = _text(node).split("(")[0].split("[")[0]  # swift `private(set)`, scala `private[this]`
        word = word.lower() if lang == "apex" else word
        return [word] if word in words else []
    if lang == "ruby":
        return _ruby_hider(node)
    if lang == "dart":
        return _dart_hidden_declaration(node) if kind == "function_body" else []
    if lang == "java" and kind == "modifiers":
        # newer grammars (language-pack 1.29, CI's pin) wrap the keyword in a `visibility` node; older ones do not
        words = (_text(c) for c in node.children)
        return [w for w in words if w in ("private", "protected")]
    if lang == "csharp" and kind == "modifier":
        return [w for w in (_text(node),) if w in ("private", "protected", "internal", "file")]
    if lang in ("php", "typescript") and kind in ("visibility_modifier", "accessibility_modifier"):
        word = _text(node).split("(")[0]  # PHP 8.4 `private(set)`
        return [word] if word in ("private", "protected") else []
    if lang in ("javascript", "typescript") and kind == "private_property_identifier":
        return ["#member"] if node.parent is not None and node.parent.type in _HASH_MEMBERS else []
    if lang == "rust" and kind == "visibility_modifier":
        return ["pub(...)"] if "(" in _text(node) else []
    if lang == "cpp" and kind == "access_specifier":
        return [w for w in (_text(node),) if w in ("private", "protected")]
    if lang in ("c", "cpp") and kind == "storage_class_specifier":
        return ["static"] if _text(node) == "static" and _file_scope(node) else []
    return []


_POINTER_LANGS = (
    "c",
    "cpp",
    "go",
    "rust",
    "java",
    "kotlin",
    "ruby",
    "lua",
    "php",
    "scala",
)  # C# adds the row in `OracleA`
_C_ADDRESS_TYPES = frozenset({"uintptr_t", "intptr_t"})
_CSHARP_ADDRESS_TYPES = frozenset({"IntPtr", "UIntPtr", "nint", "nuint"})
# a Rust macro's arguments are an opaque token tree, so the raw pointer types in one are read from its text
_RUST_POINTER_IN_MACRO = re.compile(r"\*(?:const|mut)\b|\bNonNull\b")


_FORTRAN_ADDRESS_TYPES = frozenset({"c_ptr", "c_funptr"})
_FORTRAN_ADDRESS_CALLS = frozenset({"c_loc", "c_funloc", "c_f_pointer", "c_f_procpointer"})  # not casts: see the ruling
_NIM_ADDRESS_NAMES = frozenset({"addr", "unsafeAddr", "pointer", "cstring"})  # `ref` is a traced, safe reference
# a name under one of these is being declared (`addr: int`, `proc addr`), not used
_NIM_DECLARING = frozenset({"paramColonEquals", "declColonEquals", "routine"})
_ADA_ADDRESS_ATTRIBUTES = frozenset({"unchecked_access", "unrestricted_access", "address"})  # `'Access`: the token
_SWIFT_POINTER_TYPES = frozenset(
    f"Unsafe{mutable}{raw}{buffer}Pointer"
    for mutable in ("", "Mutable")
    for raw in ("", "Raw")
    for buffer in ("", "Buffer")
) | {"AutoreleasingUnsafeMutablePointer", "OpaquePointer", "CVaListPointer", "Unmanaged"}
_SWIFT_POINTER_MEMBERS = frozenset({"pointee", "baseAddress", "withMemoryRebound", "bindMemory", "assumingMemoryBound"})
# the calls that lend their closure a pointer (not `withUnsafeContinuation` / `withUnsafeCurrentTask`)
_SWIFT_POINTER_CALLS = frozenset(
    f"withUnsafe{mutable}{what}"
    for mutable in ("", "Mutable")
    for what in ("Pointer", "Pointers", "PointerToElements", "PointerToHeader", "Bytes", "BufferPointer")
) | {
    "withUnsafeTemporaryAllocation",
    "withUnsafeFileSystemRepresentation",
    "withCString",
    "withUTF8",
    "withContiguousStorageIfAvailable",
    "withContiguousMutableStorageIfAvailable",
}

# dart:ffi's address types and the calls that take an address; `.ref` / `.value` need the receiver's type, so are not read
_DART_POINTER_NAMES = frozenset({"Pointer", "NativeFunction", "Opaque", "IntPtr", "UintPtr", "nullptr", "addressOf"})
_HASKELL_POINTER_TYPES = frozenset({"Ptr", "ForeignPtr", "FunPtr", "StablePtr", "IntPtr", "WordPtr", "Addr#"})
_HASKELL_POINTER_VARS = frozenset(
    "nullPtr nullFunPtr plusPtr minusPtr advancePtr alignPtr castPtr castFunPtr peekByteOff pokeByteOff peekElemOff "
    "pokeElemOff peekArray pokeArray withForeignPtr unsafeForeignPtrToPtr".split()
)
_HASKELL_FOREIGN_IMPORT = re.compile(rb"(?m)^import\s+(?:qualified\s+)?Foreign\b")
# Ctypes' pointer API; a type descriptor (`Ctypes.int`) is not a pointer
_OCAML_POINTER_NAMES = frozenset(
    "ptr ptr_opt addr allocate allocate_n from_voidp to_voidp null is_null ptr_of_raw_address raw_address_of_ptr "
    "ptr_compare ptr_diff string_from_ptr".split()
)
# names only Ctypes gives a meaning; `ptr`, `addr` or `null` need the module or an `open Ctypes`
_OCAML_OWN_NAMES = frozenset({"from_voidp", "to_voidp", "ptr_of_raw_address", "raw_address_of_ptr"})
_OCAML_OPERATORS = frozenset({"!@", "<-@", "+@", "-@", "|->"})
_OCAML_OPENS_CTYPES = re.compile(rb"\bopen!?\s+Ctypes\b")


# Julia's address types and the calls that take or dereference an address. `Ref` is a safe reference, and
# `unsafe_copyto!` also has an array form that takes no address, so neither is read.
_JULIA_POINTER_TYPES = frozenset({"Ptr", "Cstring", "Cwstring"})
_JULIA_POINTER_CALLS = frozenset(
    "pointer pointer_from_objref unsafe_pointer_to_objref unsafe_load unsafe_store! unsafe_wrap unsafe_string".split()
)
# .NET's raw-handle types, and the `Marshal` methods that read, write or copy through an address. `[ref]` is no pointer
_POWERSHELL_POINTER_TYPES = frozenset({"intptr", "uintptr"})
_POWERSHELL_MARSHAL = re.compile(r"(?:read|write|ptrtostring)\w*|ptrtostructure|structuretoptr|copy")


def _julia_pointer_sites(node) -> list[str]:
    if node.type == "identifier":
        return [_text(node)] if _text(node) in _JULIA_POINTER_TYPES else []
    if node.type not in ("call_expression", "broadcast_call_expression"):
        return []
    called = node.named_children[0]
    if called.type == "field_expression":  # `Base.pointer(x)`
        called = called.named_children[-1]
    return [_text(called)] if _text(called) in _JULIA_POINTER_CALLS else []


def _powershell_pointer_sites(node) -> list[str]:
    if node.type == "type_name":
        name = _text(node).lower().removeprefix("system.")
        return [name] if name in _POWERSHELL_POINTER_TYPES else []
    if node.type != "invokation_expression":
        return []
    called = {c.type: _text(c).lower() for c in node.named_children}
    owner = called.get("type_literal", "").strip("[]").rsplit(".", 1)[-1]
    method = called.get("member_name", "")
    return [method] if owner == "marshal" and _POWERSHELL_MARSHAL.fullmatch(method) else []


def _file_has(node, pattern: re.Pattern[bytes]) -> bool:
    while node.parent is not None:
        node = node.parent
    return pattern.search(node.text) is not None


def _haskell_pointer_sites(node) -> list[str]:
    name, parent = _text(node), node.parent
    if node.type in ("name", "constructor"):
        return [name] if name in _HASKELL_POINTER_TYPES else []
    if node.type != "variable":
        return []
    if parent.type in ("function", "bind", "signature") and parent.child_by_field_name("name") == node:
        return []  # a definition of the name, not a use
    if name in _HASKELL_POINTER_VARS:
        return [name]
    if name not in ("peek", "poke"):  # `W.peek` is a StackSet's, `Foreign.peek` reads memory
        return []
    if parent.type == "qualified":
        return [name] if _text(parent.child_by_field_name("module")).startswith("Foreign") else []
    return [name] if _file_has(node, _HASKELL_FOREIGN_IMPORT) else []


def _ocaml_pointer_sites(node) -> list[str]:
    if node.type.endswith("_operator"):
        return [_text(node)] if _text(node) in _OCAML_OPERATORS else []
    if node.type not in ("value_path", "type_constructor_path"):
        return []
    *path, name = _text(node).split(".")
    if node.type == "type_constructor_path":
        if name not in ("ptr", "ptr_opt"):
            return []
    elif name == "start" and path[-1:] == ["CArray"]:
        return ["CArray.start"]
    elif name not in _OCAML_POINTER_NAMES:
        return []
    if path[:1] == ["Ctypes"] or (not path and name in _OCAML_OWN_NAMES):
        return [name]
    return [name] if not path and _file_has(node, _OCAML_OPENS_CTYPES) else []


# the FFM API's address-holding types (`MemoryLayout` and `ValueLayout.JAVA_INT` describe bytes and hold no address)
_JAVA_ADDRESS_TYPES = frozenset({"MemorySegment", "MemoryAddress", "AddressLayout", "SymbolLookup"})
_JAVA_ADDRESS_LAYOUTS = frozenset({"ADDRESS", "ADDRESS_UNALIGNED", "OfAddress"})
_JAVA_UNSAFE_RECEIVER = re.compile(r"(?:[Uu]nsafe|UNSAFE)(?:\(\))?$")


def _java_pointer_sites(node) -> list[str]:
    t = node.type
    if t in ("identifier", "type_identifier"):
        name = _text(node)
        if name in _JAVA_ADDRESS_TYPES:
            return [name]
        owner = node.parent
        if name in _JAVA_ADDRESS_LAYOUTS and owner.type in ("field_access", "scoped_type_identifier"):
            return [name] if _text(owner).split(".")[-2:-1] == ["ValueLayout"] else []
        return []
    if t != "method_invocation":
        return []
    called, receiver = node.child_by_field_name("name"), node.child_by_field_name("object")
    if receiver is None or _text(called) not in ("getAddress", "putAddress"):
        return []
    return [_text(called)] if _JAVA_UNSAFE_RECEIVER.search(_text(receiver)) else []


# cinterop's address types and the two calls that make one; `CValue` is a struct by value, `alloc` is memory_alloc's
_KOTLIN_POINTER_NAMES = _JAVA_ADDRESS_TYPES | frozenset(
    {"CPointer", "COpaquePointer", "CPointed", "CFunction", "CValuesRef", "CPointerVar", "CPointerVarOf"}
    | {"COpaquePointerVar", "CArrayPointer", "NativePtr", "toCPointer", "staticCFunction"}
)


def _kotlin_pointer_sites(node) -> list[str]:
    if node.type not in ("simple_identifier", "type_identifier"):
        return []
    name, parent = _text(node), node.parent
    if name in _KOTLIN_POINTER_NAMES:
        return [name]
    member = parent.type == "navigation_suffix"
    if name in _JAVA_ADDRESS_LAYOUTS and (member or parent.type == "user_type"):
        owner = parent.parent if member else parent
        return [name] if _text(owner).split(".")[-2:-1] == ["ValueLayout"] else []
    if not member:
        return []
    if name in ("ptr", "pointed"):
        return [name]
    access = parent.parent
    if access.parent.type != "call_expression":
        return []
    if name == "addressOf":
        return [name]
    unsafe = name in ("getAddress", "putAddress") and _JAVA_UNSAFE_RECEIVER.search(_text(access.children[0]))
    return [name] if unsafe else []


_RUBY_POINTER_TYPES = frozenset(
    {"FFI::Pointer", "FFI::AutoPointer", "FFI::Function", "Fiddle::Pointer", "Fiddle::Function", "Fiddle::TYPE_VOIDP"}
)
# the calls whose arguments are a native signature or layout (a `:pointer` elsewhere is just a symbol)
_RUBY_SIGNATURE_CALLS = frozenset({"attach_function", "attach_variable", "callback", "layout", "typedef"})
_RUBY_POINTER_ACCESS = re.compile(r"(?:read|write|get|put)_(?:array_of_)?pointer$")


def _ruby_pointer_sites(node) -> list[str]:
    t = node.type
    if t == "scope_resolution":
        name = _text(node).lstrip(":")
        return [name] if name in _RUBY_POINTER_TYPES else []
    if t == "simple_symbol" and _text(node) == ":pointer":
        holder = node.parent
        if holder.type == "array":  # a signature list
            return [":pointer"]
        if holder.type != "argument_list":
            return []
        method = holder.parent.child_by_field_name("method")
        return [":pointer"] if method is not None and _text(method) in _RUBY_SIGNATURE_CALLS else []
    if t != "call" or node.child_by_field_name("receiver") is None:
        return []
    method = node.child_by_field_name("method")
    name = "" if method is None else _text(method)
    return [name] if _RUBY_POINTER_ACCESS.match(name) else []


# LuaJIT's calls that take, hold or follow an address. `cdef` / `typeof` / `sizeof` describe types.
_LUA_POINTER_CALLS = frozenset({"cast", "new", "string", "copy", "fill", "addressof"})
# PHP's FFI: the static calls, and the two an `$ffi` instance also carries. `FFI::new` is memory_alloc's.
_PHP_FFI_STATIC = frozenset({"cast", "addr", "string", "memcpy", "memset", "memcmp"})
_PHP_FFI_METHODS = frozenset({"cast", "addr"})
_PHP_FFI_OBJECTS = frozenset({"$ffi", "$this->ffi"})


def _lua_pointer_sites(node) -> list[str]:
    if node.type != "dot_index_expression":
        return []
    table, field = node.child_by_field_name("table"), node.child_by_field_name("field")
    held = _text(table).split(".")[-1] == "ffi" and _text(field) in _LUA_POINTER_CALLS
    return [f"ffi.{_text(field)}"] if held else []


def _php_pointer_sites(node) -> list[str]:
    if node.type == "scoped_call_expression":
        owner, names = node.child_by_field_name("scope"), _PHP_FFI_STATIC
        if _text(owner).split("\\")[-1] != "FFI":
            return []
    elif node.type == "member_call_expression":
        owner, names = node.child_by_field_name("object"), _PHP_FFI_METHODS
        if _text(owner) not in _PHP_FFI_OBJECTS:
            return []
    else:
        return []
    name = _text(node.child_by_field_name("name"))
    return [name] if name in names else []


# Scala Native's address types and conversions. `CStruct` is a layout and holds no address; `stackalloc` and `alloc`
# are memory_alloc's. `ptr.` and `!ptr` are read by name: a dereference of any other name needs the value's type.
_SCALA_POINTER_NAMES = frozenset("CString CVoidPtr toPtr fromCString toCString fromCWideString toCWideString".split())
_SCALA_FUNC_POINTER = re.compile(r"CFuncPtr\d{0,2}$")


def _within(node, *types: str) -> bool:
    while node.parent is not None:
        node = node.parent
        if node.type in types:
            return True
    return False


def _scala_pointer_sites(node) -> list[str]:
    t = node.type
    if t == "field_expression":  # `ptr.x`, `a.ptr.x`
        value = node.child_by_field_name("value")
        if value is not None and value.type == "field_expression":
            value = value.child_by_field_name("field")
        return ["ptr."] if value is not None and value.type == "identifier" and _text(value) == "ptr" else []
    if t == "prefix_expression":
        named = node.named_children
        bare = node.children[0].type == "!" and len(named) == 1 and _text(named[0]) == "ptr"
        return ["!ptr"] if bare else []
    if t not in ("identifier", "type_identifier") or _within(node, "import_declaration"):
        return []
    name = _text(node)
    if name == "Ptr":
        after = node.next_sibling
        return ["Ptr"] if after is not None and after.type == "type_arguments" else []
    return [name] if name in _SCALA_POINTER_NAMES or _SCALA_FUNC_POINTER.match(name) else []


# .NET's native-address types, `fixed`, `&&x`, and the `Marshal` calls that take or give an address (PowerShell's list
# plus the delegate and pinned-array ones). `byref` / `inref` / `outref` are managed references.
_FSHARP_POINTER_NAMES = frozenset("nativeptr NativePtr nativeint unativeint voidptr IntPtr UIntPtr".split())
_FSHARP_MARSHAL = re.compile(
    r"(?:^|\.)Marshal\.(Read\w*|Write\w*|PtrToString\w*|PtrToStructure|StructureToPtr|Copy"
    r"|GetFunctionPointerForDelegate|GetDelegateForFunctionPointer|UnsafeAddrOfPinnedArrayElement)$"
)


def _fsharp_pointer_sites(node) -> list[str]:
    t = node.type
    if t == "fixed":
        return ["fixed"]
    if t == "prefix_op":
        return ["&&"] if _text(node) == "&&" else []
    if t in ("long_identifier", "dot_expression"):
        called = _FSHARP_MARSHAL.search("".join(_text(node).split()))
        return [f"Marshal.{called[1]}"] if called else []
    return [_text(node)] if t == "identifier" and _text(node) in _FSHARP_POINTER_NAMES else []


def _crystal_pointer_sites(node) -> list[str]:
    t = node.type
    if t == "pointer_type":  # `T*`; `T**` nests, and is one declaration
        return [] if node.parent.type == "pointer_type" else ["*"]
    if t == "op_call":  # `.as(T*)` parses as a multiplication with no right operand
        operator = node.child_by_field_name("operator") or next(
            (c for c in node.children if c.type == "operator"), None
        )
        last = node.children[-1]
        empty = last.type == "identifier" and not _text(last)
        return ["*"] if empty and operator is not None and set(_text(operator)) == {"*"} else []
    if t == "constant" and _text(node) == "Pointer":
        held = node.parent if node.parent.type == "generic_instance_type" else node
        method = held.next_named_sibling
        return [] if method is not None and _text(method) == "malloc" else ["Pointer"]  # memory_alloc's
    if t == "identifier" and _text(node) in ("pointerof", "to_unsafe"):
        return [_text(node)]
    return []


def _pointer_sites(lang: str, node) -> list[str]:
    """The tokens of the raw-address sites `node` itself is."""
    t = node.type
    operator = node.children[0].type if node.children else ""
    if lang == "java":
        return _java_pointer_sites(node)
    if lang == "kotlin":
        return _kotlin_pointer_sites(node)
    if lang == "ruby":
        return _ruby_pointer_sites(node)
    if lang == "lua":
        return _lua_pointer_sites(node)
    if lang == "php":
        return _php_pointer_sites(node)
    if lang == "scala":
        return _scala_pointer_sites(node)
    if lang == "fsharp":
        return _fsharp_pointer_sites(node)
    if lang == "crystal":
        return _crystal_pointer_sites(node)
    if lang == "julia":
        return _julia_pointer_sites(node)
    if lang == "powershell":
        return _powershell_pointer_sites(node)
    if lang == "r":  # an R value holds an address only as an `externalptr`; `.Call` is a foreign call, not an address
        if t != "identifier" or _text(node) != "externalptr":
            return []
        # `externalptr = ...` names an argument (a `switch` arm over `typeof`), it holds nothing
        label = node.parent.type == "argument" and node.parent.child_by_field_name("name") == node
        return [] if label else ["externalptr"]
    if lang == "haskell":
        return _haskell_pointer_sites(node)
    if lang == "ocaml":
        return _ocaml_pointer_sites(node)
    if lang == "dart":
        leaf = t in ("identifier", "type_identifier") and _text(node) in _DART_POINTER_NAMES
        return [_text(node)] if leaf else []
    if lang == "zig":
        if t == "pointer_type":  # `*T`, `[*]T`, `[*:0]T`, `[*c]T`
            return ["*"]
        if t == "dereference_expression":
            return [".*"]
        if t == "payload":  # `|*x|`, `|a, *b|`: the capture takes the element's address
            return ["*"] * sum(1 for child in node.children if child.type == "*")
        return ["&"] if t == "unary_expression" and operator == "&" else []
    if lang == "ada":
        if t == "access":  # every access definition, and the `'Access` attribute
            return ["access"]
        if t == "attribute_designator":
            name = next((_text(c).lower() for c in node.children if c.type == "identifier"), "")
            return [f"'{name}"] if name in _ADA_ADDRESS_ATTRIBUTES else []
        if t == "identifier" and node.parent.type == "selected_component" and _text(node).lower() == "all":
            return [".all"]
        if t == "selected_component" and "".join(_text(node).split()).lower() == "system.address":
            return ["System.Address"]
        return []
    if lang == "swift":
        if t not in ("simple_identifier", "type_identifier"):
            return []
        name, parent = _text(node), node.parent.type
        if name in _SWIFT_POINTER_TYPES:
            return [name]
        if name in _SWIFT_POINTER_MEMBERS:
            return [name] if parent == "navigation_suffix" else []
        declared = parent in ("function_declaration", "protocol_function_declaration")
        return [name] if name in _SWIFT_POINTER_CALLS and not declared else []
    if lang == "fortran":
        if t in ("type_qualifier", "procedure_attribute") and _text(node).lower() == "pointer":
            return ["pointer"]
        if t == "cray_pointer_declaration":
            return ["pointer"]
        # the `=>` of `select type (y => x)` parses as this node too, and is no pointer
        if t == "pointer_association_statement" and node.parent.type != "selector":
            return ["=>"]
        if t == "derived_type":
            name = next((_text(c).lower() for c in node.named_children if c.type == "type_name"), "")
            return [name] if name in _FORTRAN_ADDRESS_TYPES else []
        if t in ("call_expression", "subroutine_call"):
            name = next((_text(c).lower() for c in node.named_children if c.type == "identifier"), "")
            return [name] if name in _FORTRAN_ADDRESS_CALLS else []
        return []
    if lang == "nim":
        if t == "keyw" and _text(node) == "ptr":
            return ["ptr"]
        if t == "indexSuffix" and len(node.children) == 2:  # the dereference `p[]`
            return ["[]"]
        if t == "ident" and _text(node) in _NIM_ADDRESS_NAMES:
            declared = node.parent.type == "symbol" and node.parent.parent.type in _NIM_DECLARING
            return [] if declared else [_text(node)]
        return []
    if lang in ("c", "cpp"):
        if t in ("pointer_declarator", "abstract_pointer_declarator"):
            return ["*"]
        if t == "pointer_expression":
            return [operator]
        if t == "field_expression":
            return ["->" for c in node.children if c.type == "->"]
        if t in ("primitive_type", "type_identifier") and _text(node) in _C_ADDRESS_TYPES:
            return [_text(node)]
    elif lang == "go":
        if t == "pointer_type" or (t == "unary_expression" and operator in ("&", "*")):
            return ["*" if t == "pointer_type" else operator]
        if t == "type_identifier" and _text(node) == "uintptr":
            return ["uintptr"]
        if t in ("qualified_type", "selector_expression") and _text(node) == "unsafe.Pointer":
            return ["unsafe.Pointer"]
    elif lang == "rust":
        if t == "pointer_type":
            return ["*"]
        if t == "reference_expression" and any(c.type == "raw" for c in node.children):
            return ["&raw"]
        if t in ("identifier", "type_identifier") and _text(node) == "NonNull":
            return ["NonNull"]
        if t in ("scoped_identifier", "scoped_type_identifier") and _text(node) in ("std::ptr", "core::ptr"):
            return [_text(node)]
        if t == "macro_invocation":
            body = next((c for c in node.children if c.type == "token_tree"), None)
            return _RUST_POINTER_IN_MACRO.findall(_text(body)) if body is not None else []
    elif lang == "csharp":
        if t in ("pointer_type", "function_pointer_type"):
            return ["*"]
        if t == "prefix_unary_expression" and operator in ("&", "*"):
            return [operator]
        if t == "member_access_expression":
            if _text(node) == "Unsafe.AsPointer":
                return ["Unsafe.AsPointer"]
            return ["->" for c in node.children if c.type == "->"]
        if t in ("fixed_statement", "stackalloc_expression"):
            return [t.split("_")[0]]
        if t in ("identifier", "predefined_type") and _text(node) in _CSHARP_ADDRESS_TYPES:
            return [_text(node)]
    return []


def _safety_call(node) -> list[str]:
    """The TypeScript validation call `node` is, if any."""
    name = _callee(node).split("<")[0]
    return [name] if _TS_SAFETY_CALL.search(name) else []


def _safety_sites(lang: str, node) -> list[str]:
    """The tokens of the `safety` sites `node` itself is (a Rust macro's opaque arguments can hold several)."""
    t = node.type
    if t in _GUARD_REGIONS.get(lang, ()):
        return [t]
    if lang == "cpp":
        if t in ("static_assert_declaration", "noexcept", "virtual_specifier"):
            return [t]
        if t == "qualified_identifier" and node.parent.type != t and _CPP_GUARD_TYPES.match(_text(node)):
            return ["guard-type"]
        if t == "call_expression" and _CPP_SAFETY_CALL.search(_callee(node).split("<")[0]):
            return [_callee(node).split("<")[0]]
    elif lang == "java":
        if t in ("assert_statement", "instanceof_expression"):
            return [t]
        if t == "method_invocation":
            full = _callee(node)
            method = _text(node.child_by_field_name("name"))
            if _JAVA_SAFETY_CALL.match(full) or (method in _JAVA_SAFETY_METHODS and "." in full):
                return [method]
        if t in ("marker_annotation", "annotation"):
            name = _text(node.child_by_field_name("name")).rsplit(".", 1)[-1]
            return [f"@{name}"] if name in _JAVA_VALIDATION else []
    elif lang == "csharp":
        if t in ("conditional_access_expression", "is_expression", "is_pattern_expression", "as_expression"):
            return [t]
        if t in ("checked_expression", "checked_statement"):
            return [t] if node.children[0].type == "checked" else []
        if t in ("binary_expression", "assignment_expression"):
            op = next((c.type for c in node.children if c.type in ("??", "??=")), None)
            if op:
                return [op]
            left = node.child_by_field_name("left")
            if any(c.type == "+=" or _text(c) == "+=" for c in node.children) and re.search(
                r"(?:UnhandledException|UnobservedTaskException)$", _text(left)
            ):
                return ["failure-handler"]
        if t == "invocation_expression" and _CSHARP_SAFETY_CALL.match(_callee(node)):
            return [_callee(node)]
        if t == "attribute":
            name = _text(node.child_by_field_name("name")).rsplit(".", 1)[-1]
            return [f"[{name}]"] if name in _CSHARP_VALIDATION else []
        if t == "modifier" and _text(node) == "required":
            return ["required"]
    elif lang == "typescript":
        if t in ("optional_chain", "type_predicate", "asserts"):
            # `asserts x is T` is one predicate
            return [] if t == "type_predicate" and node.parent.type == "asserts" else [t]
        if t == "call_expression" and any(c.type == "?." for c in node.children):  # `f?.()`: no `optional_chain` node
            return ["optional-call", *_safety_call(node)]
        if t in ("binary_expression", "augmented_assignment_expression"):
            op = _text(node.child_by_field_name("operator"))
            return [op] if op in ("??", "??=") else []
        if t == "call_expression":
            return _safety_call(node)
    elif lang == "kotlin":
        if t == "elvis_expression":
            return ["?:"]
        if t == "navigation_suffix" and _text(node).startswith("?."):
            return ["?."]
        if t == "as_expression" and any(_text(c) == "as?" for c in node.children):
            return ["as?"]
        if t in ("check_expression", "type_test") and any(_text(c) in ("is", "!is") for c in node.children):
            return ["is"]
        if t == "call_expression" and node.children:
            name = "".join(_text(node.children[0]).split()).rsplit(".", 1)[-1]
            return [name] if name in _KOTLIN_SAFETY_CALL else []
    elif lang == "rust":
        if t == "let_condition":
            return ["if-let"]
        if t == "let_declaration" and node.child_by_field_name("alternative") is not None:
            return ["let-else"]
        if t == "match_arm":
            pattern = node.child_by_field_name("pattern")
            return ["None=>"] if pattern is not None and _text(pattern).split(" if ")[0].strip() == "None" else []
        if t == "call_expression":
            name = _callee(node).split("::<")[0].replace("::", ".").rsplit(".", 1)[-1]
            return [name] if name in _RUST_FALLBACKS or name in ("catch_unwind", "set_hook") else []
        if t == "macro_invocation":
            path = _text(node.child_by_field_name("macro")).split("::")
            body = next((c for c in node.children if c.type == "token_tree"), None)
            inner = _RUST_FALLBACK_IN_MACRO.findall(_text(body)) if body is not None else []
            if path[-1] in _RUST_STD_ASSERTS and (len(path) == 1 or path[0] in ("std", "core")):
                return [f"{path[-1]}!", *inner]
            return inner
    elif lang == "go":
        if t == "binary_expression" and _text(node.child_by_field_name("operator")) in ("==", "!="):
            sides = [node.child_by_field_name("left"), node.child_by_field_name("right")]
            if any(x.type == "nil" for x in sides) and any(_GO_ERROR_NAME.search(_text(x)) for x in sides):
                return ["err-check"]
        if t == "call_expression" and _callee(node) in ("errors.Is", "errors.As", "errors.Join", "recover"):
            return [_callee(node)]
        if t in ("short_var_declaration", "assignment_statement"):
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            if left is None or right is None or left.named_child_count != 2 or right.named_child_count != 1:
                return []
            value = right.named_children[0]
            receive = value.type == "unary_expression" and _text(value.child_by_field_name("operator")) == "<-"
            return ["comma-ok"] if receive or value.type in ("type_assertion_expression", "index_expression") else []
    return []


def _rust_conversion(node) -> str | None:
    """The name of the conversion call a Rust `call_expression` is, else None."""
    fn = node.child_by_field_name("function")
    if fn is not None and fn.type == "generic_function":  # `parse::<u32>`
        fn = fn.child_by_field_name("function")
    if fn is None:
        return None
    if fn.type == "identifier":
        name = _text(fn)
        return name if name.startswith("transmute") and _RUST_NAMED_CONVERSION.match(name) else None
    if fn.type == "field_expression":
        name = _text(fn.child_by_field_name("field"))
        if _RUST_NAMED_CONVERSION.match(name):
            return name
        if name in _RUST_NO_ARGUMENT_CONVERSIONS:
            args = node.child_by_field_name("arguments")
            return name if args is not None and not args.named_child_count else None
        return name if _RUST_METHOD_CONVERSION.match(name) else None
    if fn.type == "scoped_identifier":
        name = _text(fn.child_by_field_name("name"))
        named = _RUST_PATH_CONVERSION.match(name) or _RUST_NAMED_CONVERSION.match(name)
        return name if named or _RUST_TRAIT_CALL.search(_text(fn)) else None
    return None


def _cast_sites(lang: str, node) -> list[str]:
    """The tokens of the explicit conversions `node` itself is (a Rust macro's opaque arguments can hold several)."""
    if lang == "rust" and node.type == "macro_invocation":
        body = next((c for c in node.children if c.type == "token_tree"), None)
        return _RUST_CONVERSION_IN_MACRO.findall(_text(body)) if body is not None else []
    site = _cast_site(lang, node)
    return [site] if site else []


def _cast_site(lang: str, node) -> str | None:
    """The token of the explicit conversion `node` is, else None."""
    t = node.type
    if t in ("cast_expression", "type_cast_expression", "type_assertion"):
        return t
    if lang in ("csharp", "kotlin") and t == "as_expression":
        return "as"
    if lang == "csharp" and t == "invocation_expression":
        name = _callee(node)
        return name if _CSHARP_CONVERSION.search(name) else None
    if lang == "rust" and t == "scoped_identifier" and node.parent is not None and node.parent.type == "arguments":
        name = _text(node.child_by_field_name("name"))
        return name if name in _RUST_REFERENCE_CONVERSIONS else None
    if lang == "cpp" and t in ("call_expression", "compound_literal_expression"):
        head = node.child_by_field_name("function" if t == "call_expression" else "type")
        args = node.child_by_field_name("arguments" if t == "call_expression" else "value")
        if head is not None and _CPP_STRING_TYPE.match("".join(_text(head).split())):
            return "string" if args is not None and args.named_child_count == 1 else None
    if lang == "typescript" and t == "as_expression":
        return None if any(c.type == "const" for c in node.children) else "as"
    if lang == "rust" and t == "call_expression":
        return _rust_conversion(node)
    if lang == "typescript" and t in ("call_expression", "new_expression"):
        name = _callee(node)
        # the built-in `Symbol` cannot be constructed: `new Symbol(..)` is a class of that name
        return name if _JS_CONVERSION.match(name) and not (t == "new_expression" and name == "Symbol") else None
    if lang == "c" and t == "call_expression":
        name = _callee(node)
        return name if _C_CONVERSION.match(name) else None
    if lang == "cpp" and t == "call_expression":
        fn = node.child_by_field_name("function")
        if fn is None:
            return None
        if fn.type == "primitive_type" or fn.type == "sized_type_specifier":
            return "functional-cast"
        full = "".join(_text(fn).split()).split("<")[0]
        if _C_CONVERSION.match(full.removeprefix("::").removeprefix("std::")) or _CPP_STD_CONVERSION.match(full):
            return full
        name = _text(fn).split("<")[0].split("::")[-1].strip()
        # a template call that names itself a cast (`narrow_cast<T>(x)`, `Object::cast_to<T>(p)`) is a conversion call
        return name if "<" in _text(fn) and (name in _CPP_NAMED_CASTS or "cast" in name.lower()) else None
    if lang == "java" and t == "method_invocation":
        obj, name = node.child_by_field_name("object"), node.child_by_field_name("name")
        full = f"{_text(obj)}.{_text(name)}" if obj is not None else _text(name)
        if _JAVA_CONVERSION.match(full):
            return full
        args = node.child_by_field_name("arguments")
        return full if _JAVA_TO_TEXT.match(full) and args is not None and args.named_child_count else None
    if lang == "kotlin" and t == "call_expression":
        callee = node.children[0] if node.children else None
        args = next((c for c in node.children if c.type == "call_suffix"), None)
        hit = _KOTLIN_CONVERSION.search("".join(_text(callee).split()))
        return hit.group(0) if hit and args is not None and "".join(_text(args).split()) == "()" else None
    return None


@dataclass(frozen=True)
class Spec:
    ts_name: str
    exts: tuple[str, ...]
    func_types: frozenset[str]
    closure_types: frozenset[str]
    branch_types: frozenset[str]
    throw_types: frozenset[str]
    call_types: frozenset[str]
    calls: dict[str, tuple[str, ...]] = field(default_factory=dict)  # oracle key -> callee patterns
    regex_node_types: frozenset[str] = frozenset()  # a regex literal is itself an execution site (JavaScript)
    skip_families: frozenset[str] = frozenset()  # columns the language has no oracle for


def _fs(*xs: str) -> frozenset[str]:
    return frozenset(xs)


_JS_CALLS = {
    "print": (
        "console.log",
        "console.info",
        "console.warn",
        "console.error",
        "console.debug",
        "console.table",
        "console.trace",
    ),
    "sleep": ("setTimeout", "setInterval", "setImmediate", "sleep", "delay"),
    "regex": ("RegExp", "test", "exec", "match", "matchAll"),
    "time": (
        "Date.",
        "Date",
        "performance.now",
        "process.hrtime",
        "moment",
        "dayjs",
        "Intl.DateTimeFormat",
        "console.time",
        "console.timeEnd",
    ),
    "io": (
        "fs.",
        "fetch",
        "XMLHttpRequest",
        "http.request",
        "https.request",
        "http.get",
        "https.get",
        "axios.",
        "readFile",
        "writeFile",
        "createReadStream",
        "createWriteStream",
    ),
    "bailout": ("process.exit", "process.abort"),
}

SPECS: dict[str, Spec] = {
    "go": Spec(
        "go",
        (".go",),
        _fs("function_declaration", "method_declaration"),
        _fs("func_literal"),
        _fs("if_statement", "for_statement", "expression_case", "type_case", "communication_case"),
        _fs(),
        _fs("call_expression"),
        {
            "print": ("fmt.Print", "fmt.Printf", "fmt.Println", "println", "print"),
            "sleep": ("time.Sleep", "time.After", "time.Tick", "time.NewTimer", "time.NewTicker"),
            # #9343: `re.MatchString(s)` on a *regexp.Regexp value evaluates the expression too (contract: "a match ... call at its invocation")
            "regex": ("regexp.", "MatchString"),
            # time_date_logic: a clock or calendar value, duration arithmetic, a formatting or timezone call. Timers
            # (time.After / Tick / NewTimer / NewTicker / AfterFunc) are timed waits: thread_sleeps' (#8868)
            "time": (
                "time.Now",
                "time.Since",
                "time.Until",
                "time.Unix",
                "time.UnixMilli",
                "time.UnixMicro",
                "time.Date",
                "time.Parse",
                "time.ParseDuration",
                "time.ParseInLocation",
                "time.Duration",
                "time.LoadLocation",
                "time.FixedZone",
            ),
            "io": (
                "os.Open",
                "os.Create",
                "os.ReadFile",
                "os.WriteFile",
                "os.OpenFile",
                "os.Mkdir",
                "os.MkdirAll",
                "os.Remove",
                "os.RemoveAll",
                "os.ReadDir",
                "os.Stat",
                "ioutil.",
                "bufio.",
                "net.Dial",
                "net.Listen",
                "http.Get",
                "http.Post",
                "filepath.Walk",
                "filepath.WalkDir",
                "io.Copy",
                "io.ReadAll",
                "io.ReadFull",
                "io.WriteString",
            ),
            "bailout": ("panic", "os.Exit", "log.Fatal", "log.Fatalf", "log.Fatalln", "log.Panic", "log.Panicf"),
        },
    ),
    "rust": Spec(
        "rust",
        (".rs",),
        _fs("function_item"),
        _fs("closure_expression"),
        # `try_expression` is the `?` operator: a conditional early return (Ok continues, Err leaves), a runtime choice
        # between paths that desugars to a `match`; branch contract corollary 3 excludes only UNCONDITIONAL transfers (#8868).
        _fs("if_expression", "for_expression", "while_expression", "loop_expression", "match_arm", "try_expression"),
        _fs(),
        _fs("call_expression", "macro_invocation"),
        {
            "print": ("println!", "print!", "eprintln!", "eprint!", "dbg!"),
            "sleep": ("thread::sleep", "std::thread::sleep", "tokio::time::sleep", "time::sleep", "sleep"),
            "regex": ("Regex::new", "RegexSet::new", "RegexBuilder::new", "Regex::"),
            "time": (
                "Instant::",
                "SystemTime::",
                "Utc::",
                "Local::",
                "Duration::",
                "chrono::",
                "DateTime::",
                "NaiveDate::",
            ),
            "io": (
                "File::open",
                "File::create",
                "OpenOptions::new",
                "fs::read",
                "fs::write",
                "fs::read_to_string",
                "fs::create_dir",
                "fs::create_dir_all",
                "fs::remove_file",
                "fs::read_dir",
                "fs::copy",
                # #9340: the contract names a socket or file opened by a named type (the rule counts these type-path calls too)
                "fs::metadata",
                "fs::rename",
                "fs::remove_dir",
                "fs::remove_dir_all",
                "File::",
                "OpenOptions::",
                "TcpStream::",
                "TcpListener::",
                "UdpSocket::",
                "UnixStream::",
                "UnixListener::",
                "UnixDatagram::",
                "io::stdin",
                "io::stdout",
                "stdin",
                "stdout",
            ),
            "bailout": (
                "panic!",
                "unreachable!",
                "todo!",
                "unimplemented!",
                "process::exit",
                "std::process::exit",
                # no bare "exit": `span.exit()` / `guard.exit()` method calls are not a process exit (#8868)
            ),
        },
    ),
    "javascript": Spec(
        "javascript",
        (".js", ".mjs", ".cjs", ".jsx"),
        _fs("function_declaration", "generator_function_declaration", "method_definition"),
        _fs("arrow_function", "function_expression", "generator_function"),
        _fs(
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "switch_case",
            "ternary_expression",
        ),
        _fs("throw_statement"),
        _fs("call_expression", "new_expression"),
        _JS_CALLS,
        regex_node_types=_fs("regex"),
    ),
    "typescript": Spec(
        "typescript",
        (".ts", ".mts", ".cts"),
        _fs("function_declaration", "generator_function_declaration", "method_definition"),
        _fs("arrow_function", "function_expression", "generator_function"),
        _fs(
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "switch_case",
            "ternary_expression",
        ),
        _fs("throw_statement"),
        _fs("call_expression", "new_expression"),
        _JS_CALLS,
        regex_node_types=_fs("regex"),
    ),
    "java": Spec(
        "java",
        (".java",),
        _fs("method_declaration", "constructor_declaration"),
        _fs("lambda_expression"),
        _fs(
            "if_statement",
            "for_statement",
            "enhanced_for_statement",
            "while_statement",
            "do_statement",
            "switch_block_statement_group",
            "switch_rule",
            "ternary_expression",
        ),
        _fs("throw_statement"),
        _fs("method_invocation", "object_creation_expression"),
        {
            "print": (
                "System.out.print",
                "System.out.println",
                "System.out.printf",
                "System.err.print",
                "System.err.println",
                "System.err.printf",
                # #8863: the print contract names a "diagnostic stream ... trace call": a no-argument printStackTrace() writes the
                # trace to System.err for a developer to read, the same as System.err.println.
                "printStackTrace",
            ),
            "sleep": (
                "Thread.sleep",
                "TimeUnit.SECONDS.sleep",
                "TimeUnit.MILLISECONDS.sleep",
                "SECONDS.sleep",
                "MILLISECONDS.sleep",
            ),
            # #9763: `String.replaceAll` / `replaceFirst` / `split` each take a regular expression and evaluate it at the call
            "regex": ("Pattern.compile", "Pattern.matches", "replaceAll", "replaceFirst", "split"),
            "time": (
                "System.currentTimeMillis",
                "System.nanoTime",
                "Instant.",
                "Duration.",
                "LocalDate.",
                "LocalDateTime.",
                "LocalTime.",
                "ZonedDateTime.",
                "OffsetDateTime.",
                "Period.",
                "Clock.",
                "TimeUnit.",
                "ChronoUnit.",
                "DateTimeFormatter.",
                "Date",
                "Calendar.",
                "SimpleDateFormat",
                "DateFormat.",
                "GregorianCalendar",
                "Timestamp",
                "ZoneId.",
                "ZoneOffset.",
                "TimeZone.",
                "OffsetTime.",
                "YearMonth.",
                "MonthDay.",
                "Year.",
            ),
            "io": (
                "Files.",
                "Paths.get",
                "FileReader",
                "FileWriter",
                "FileInputStream",
                "FileOutputStream",
                "BufferedReader",
                "BufferedWriter",
                "Socket",
                "ServerSocket",
                "URL",
                "HttpURLConnection",
                "RandomAccessFile",
            ),
            "bailout": ("System.exit", "Runtime.getRuntime().exit", "Runtime.getRuntime().halt"),
        },
    ),
    "c": Spec(
        "c",
        (".c", ".h"),
        _fs("function_definition"),
        _fs(),
        _fs(
            "if_statement",
            "for_statement",
            "while_statement",
            "do_statement",
            "case_statement",
            "conditional_expression",
        ),
        _fs(),
        _fs("call_expression"),
        {
            "print": (
                "printf",
                "fprintf",
                "puts",
                "putchar",
                "perror",
                "vprintf",
                "vfprintf",
                "fputs",
                "fputc",
                "putc",
            ),
            "sleep": ("sleep", "usleep", "nanosleep", "Sleep", "thrd_sleep"),
            "regex": ("regcomp", "regexec", "regfree", "pcre_compile", "pcre_exec", "pcre2_compile", "pcre2_match"),
            "time": (
                "time",
                "clock",
                "gettimeofday",
                "clock_gettime",
                "localtime",
                "gmtime",
                "strftime",
                "strptime",
                "difftime",
                "mktime",
                "timegm",
                "ctime",
                "asctime",
                "localtime_r",
                "gmtime_r",
            ),
            "io": (
                "fopen",
                "fread",
                "fwrite",
                # no fclose / close: closing a handle is cleanup's (contract), as the C rule says (#8868)
                "open",
                "read",
                "write",
                "socket",
                "send",
                "recv",
                "connect",
                "accept",
                "bind",
                "listen",
                "fgets",
                "fscanf",
                "fseek",
                "mmap",
                # #9334: the contract's "moves data between the program and a system outside its own runtime" also names
                # the stream writers and the libc transfer / file-system calls the C rule counts (#8868)
                "fputs",
                "fputc",
                "getline",
                "getdelim",
                "pread",
                "pwrite",
                "recvfrom",
                "sendto",
                "recvmsg",
                "sendmsg",
                "stat",
                "rename",
            ),
            "bailout": ("exit", "abort", "_exit", "_Exit", "quick_exit"),
        },
        skip_families=_fs("struct_closures"),
    ),
}


_EXTRA_MODULES = (
    "family_oracle_specs_a",
    "family_oracle_specs_b",
    "family_oracle_specs_c",
)  # C#, Kotlin, Swift, Scala; Ruby, PHP, Lua, shell; C++
_extras_loaded = False


# The language pack has renamed grammars between releases; try each name a grammar has been known by.
GRAMMAR_ALIASES: dict[str, tuple[str, ...]] = {
    "c_sharp": ("c_sharp", "csharp"),
    "csharp": ("csharp", "c_sharp"),
    "objc": ("objc", "objective_c", "objectivec"),
    "bash": ("bash", "shell"),
    "cpp": ("cpp", "c_plus_plus"),
}


def get_parser(ts_name: str):
    """A tree-sitter parser for `ts_name`, falling back through the names the pack has used for it (C# is `c_sharp` in one release and `csharp` in another)."""
    import tree_sitter_language_pack

    last: Exception | None = None
    for name in GRAMMAR_ALIASES.get(ts_name, (ts_name,)):
        try:
            return tree_sitter_language_pack.get_parser(name)
        except Exception as exc:
            last = exc
    raise last if last is not None else LookupError(ts_name)


def _load_extras() -> None:
    """Register the oracles that carry their own node maps (family_oracle_specs_a / _b). Idempotent; a missing module is skipped."""
    global _extras_loaded
    if _extras_loaded:
        return
    _extras_loaded = True
    import importlib

    for name in _EXTRA_MODULES:
        try:
            importlib.import_module(name).register()
        except ImportError:
            continue


def languages() -> list[str]:
    _load_extras()
    return sorted(SPECS)


def _text(node) -> str:
    return node.text.decode("utf-8", "surrogateescape") if node is not None else ""


def _inner(d):
    """The declarator one level in: its `declarator` field, or (C++ `reference_declarator`, which has no field) its first named child."""
    nxt = d.child_by_field_name("declarator")
    if nxt is None and d.type == "reference_declarator":
        nxt = next((c for c in d.named_children if "declarator" in c.type or c.type.endswith("identifier")), None)
    return nxt


def _name(spec: Spec, node) -> str:
    if spec.ts_name in ("c", "cpp"):
        d = node.child_by_field_name("declarator")
        while d is not None and d.type in (
            "pointer_declarator",
            "reference_declarator",
            "function_declarator",
            "parenthesized_declarator",
            "attributed_declarator",
        ):
            d = _inner(d)
        return _text(d)
    return _text(node.child_by_field_name("name"))


def _callee(node) -> str:
    """The callee's text with whitespace removed: `fmt.Println`, `println!`, `System.out.println`, `FileReader`."""
    t = node.type
    if t == "method_invocation":
        obj, name = node.child_by_field_name("object"), node.child_by_field_name("name")
        full = f"{_text(obj)}.{_text(name)}" if obj is not None else _text(name)
    elif t == "macro_invocation":
        full = _text(node.child_by_field_name("macro")) + "!"
    elif t == "object_creation_expression":
        full = _text(node.child_by_field_name("type"))
    elif t == "new_expression":
        full = _text(node.child_by_field_name("constructor"))
    else:
        full = _text(node.child_by_field_name("function"))
    return "".join(full.split())


# C stdio writers that take the stream as their first argument (the last, for fputs/fputc/putc's second): output addressed to a
# file or writer is not a debug print (debug_prints contract), so only a console stream counts.
_STREAM_PRINTS = frozenset({"fprintf", "vfprintf", "fputs", "fputc", "putc"})
_CONSOLE_STREAMS = frozenset({"stdout", "stderr"})


def _to_console(call) -> bool:
    """True when a stream-addressed call (`fprintf(stderr, ...)`, `fputs("x", stdout)`) writes to stdout or stderr."""
    args = call.child_by_field_name("arguments")
    if args is None:
        return False
    parts = [c for c in args.children if c.is_named]
    return any(_text(a).strip() in _CONSOLE_STREAMS for a in parts)


_MACRO_PATH_CALL = re.compile(r"([A-Za-z_]\w*(?:::[A-Za-z_]\w*)+)[ \t]*\(")


def _matches(full: str, patterns: tuple[str, ...]) -> str | None:
    """The pattern `full` matches: a prefix ending in `.` or `::`, `Name.` forms, the exact callee, or the last segment of a bare name."""
    last = full.replace("::", ".").split(".")[-1]
    for p in patterns:
        if p.endswith((".", "::")):
            if full.startswith(p) or ("::" + p) in full or ("." + p) in full:
                return p
        elif full == p or full.endswith(("." + p, "::" + p)) or (("." not in p and "::" not in p) and last == p):
            return p
    return None


_JS_REGEX_RECEIVER_METHODS = frozenset({"test", "exec"})
_REGEX_ARG_METHODS = frozenset({"match", "matchAll"})
_JAVA_BARE_REGEX_METHODS = frozenset({"replaceAll", "replaceFirst", "split"})


def _is_regexp_expr(node) -> bool:
    """A regex literal, or `RegExp(...)` / `new RegExp(...)` (#10881)."""
    if node is None:
        return False
    if node.type == "regex":
        return True
    if node.type == "parenthesized_expression":
        return any(_is_regexp_expr(c) for c in node.children if c.is_named)
    if node.type in ("new_expression", "call_expression"):
        callee = node.child_by_field_name("constructor" if node.type == "new_expression" else "function")
        return _text(callee) == "RegExp"
    return False


def _bare_regex_call_ok(spec: Spec, node, hit: str) -> bool:
    """A bare method name (`test`, `match`, `split`) is a regex site only when the receiver or an argument shows a regex (#10881).

    `db.exec(sql)`, `QUnit.test(...)`, `t.match("a", "b")` and `clients.matchAll()` share the names but evaluate no regular expression.
    JavaScript/TypeScript: `.test` / `.exec` need a regex receiver; `.match` / `.matchAll` need a regex argument. Java: `split`,
    `replaceAll`, `replaceFirst` need a string-literal or `Pattern` first argument (`List.replaceAll(lambda)` is not one).
    """
    if spec.ts_name in ("javascript", "typescript"):
        if hit not in _JS_REGEX_RECEIVER_METHODS and hit not in _REGEX_ARG_METHODS:
            return True
        fn = node.child_by_field_name("function")
        if fn is None or fn.type != "member_expression":
            return False  # a bare `test(...)` / `match(...)` call has no receiver
        args = node.child_by_field_name("arguments")
        if hit in _JS_REGEX_RECEIVER_METHODS:
            return _is_regexp_expr(fn.child_by_field_name("object"))
        return args is not None and any(_is_regexp_expr(a) for a in args.children if a.is_named)
    if spec.ts_name == "java" and hit in _JAVA_BARE_REGEX_METHODS:
        args = node.child_by_field_name("arguments")
        first = next((a for a in args.children if a.is_named), None) if args is not None else None
        if first is None:
            return False
        return first.type == "string_literal" or _text(first).startswith("Pattern.")
    return True


def _assigned_name(node) -> tuple[str, list[int]]:
    """`const f = () => {}`, `exports.f = function () {}`, `{ f: () => {} }`: the name a function expression is bound to, and the lines to key it by."""
    p = node.parent
    if p is None:
        return "", []
    if p.type == "variable_declarator":
        name = _text(p.child_by_field_name("name"))
    elif p.type == "assignment_expression":
        name = _text(p.child_by_field_name("left")).split(".")[-1]
    elif p.type == "pair":
        name = _text(p.child_by_field_name("key"))
    elif p.type in ("public_field_definition", "field_definition"):
        name = _text(p.child_by_field_name("name") or p.child_by_field_name("property"))
    else:
        return "", []
    lines = {node.start_point[0] + 1, p.start_point[0] + 1}
    if p.parent is not None:
        lines.add(p.parent.start_point[0] + 1)
    return name, sorted(lines)


def _params(spec: Spec, node) -> int:
    params = node.child_by_field_name("parameters")
    if params is None and spec.ts_name in ("c", "cpp"):
        d = node.child_by_field_name("declarator")
        while d is not None and d.type != "function_declarator":
            d = _inner(d)
        params = d.child_by_field_name("parameters") if d is not None else None
    if params is None:
        return 0
    n = 0
    for c in params.named_children:
        if "comment" in c.type:
            continue
        if spec.ts_name == "go" and c.type in ("parameter_declaration", "variadic_parameter_declaration"):
            n += max(1, len(c.children_by_field_name("name")))
        elif spec.ts_name in ("c", "cpp"):
            if (c.type == "parameter_declaration" and _text(c).strip() != "void") or c.type == "variadic_parameter":
                n += 1
        else:
            n += 1
    return n


def _own_attributes(node) -> list:
    """Rust, pack 1.28: attributes and doc comments are the item's own `attributes` child, no longer its siblings."""
    return [a for c in node.children if c.type == "attributes" for a in c.named_children]


def _decorators(node, go: bool = False) -> list[str]:
    out: list[str] = [_text(a).split("(")[0] for a in _own_attributes(node) if a.type == "attribute_item"]
    for c in node.children:
        if c.type == "modifiers":  # Java: annotations sit inside the modifiers
            out.extend(_text(m).split("(")[0] for m in c.children if m.type in ("marker_annotation", "annotation"))
        elif c.type == "decorator":
            out.append(_text(c).split("(")[0])
        elif c.type == "formal_parameters":  # #8863: a TS parameter decorator (`@Inject() x`) sits inside the parameter
            for p in c.children:
                out.extend(_text(d).split("(")[0] for d in p.children if d.type == "decorator")
                # #9800: a Java parameter's annotation (`put(@NonNull String key)`) sits in the parameter's modifiers
                for m in p.children:
                    if m.type == "modifiers":
                        out.extend(
                            _text(x).split("(")[0] for x in m.children if x.type in ("marker_annotation", "annotation")
                        )
    prev = node.prev_named_sibling
    while prev is not None and (prev.type in ("attribute_item", "decorator") or "comment" in prev.type):
        if prev.type in ("attribute_item", "decorator"):
            out.append(_text(prev).split("(")[0])
        elif go and node.type != "func_literal" and _text(prev).startswith("//go:"):
            out.append(_text(prev).split()[0])  # #8868: a Go pragma line (`//go:noinline`) above the function
        below = prev
        prev = prev.prev_named_sibling
        if go and prev is not None and prev.end_point[0] + 1 < below.start_point[0]:
            break  # a blank line detaches the lines above (a file-level `//go:build` is not the function's)
    if go:
        # #8868: Go's attribute syntax on a declaration is the field tag: a tagged field of a type declared in the function
        stack = list(node.children)
        while stack:
            n = stack.pop()
            if n.type == "field_declaration" and n.child_by_field_name("tag") is not None:
                out.append("struct-tag")
            stack.extend(n.children)
    return out


def _documented(spec: Spec, node) -> bool:
    """A doc comment directly above, in the language's structured style: `/** */` (C, Java, JS, TS), `///` / `//!` / `/** */` (Rust), any comment (Go: godoc)."""
    fn_node = node
    if spec.ts_name == "typescript":
        # #8863: the doc sits above `export function f` / `export const f = () =>`, the wrapper's sibling, not the function's
        while node.parent is not None and node.parent.type in (
            "export_statement",
            "lexical_declaration",
            "variable_declaration",
            "variable_declarator",
            # #8863: the doc sits above the property or field that holds the function (`/** d */ key: (x) => ...`)
            "pair",
            "public_field_definition",
        ):
            node = node.parent
        # #8863: a documented parameter (`constructor(/** the name */ public name: string)`) is structured documentation
        # in the signature the tool reads
        params = next((c for c in fn_node.children if c.type == "formal_parameters"), None)
        if params is not None and any(
            c.type == "comment" and _text(c).lstrip().startswith("/**") for c in params.children
        ):
            return True
    elif spec.ts_name == "javascript":
        # #8868: the same wrappers in the JavaScript grammar (`export default function f`, `const f = () =>`, `key: function () {}`,
        # a class field, and `a.b = function () {}` / `this.f = function () {}`, whose doc sits above the assignment statement)
        while node.parent is not None and (
            node.parent.type
            in (
                "export_statement",
                "lexical_declaration",
                "variable_declaration",
                "variable_declarator",
                "pair",
                "field_definition",
                "expression_statement",
            )
            or (node.parent.type == "assignment_expression" and node.parent.child_by_field_name("right") == node)
        ):
            node = node.parent
    if any("comment" in a.type and _text(a).startswith(("///", "/**")) for a in _own_attributes(node)):
        return True
    prev = node.prev_named_sibling
    while prev is not None and prev.type in ("attribute_item", "decorator"):
        prev = prev.prev_named_sibling
    if prev is None or "comment" not in prev.type or prev.end_point[0] < node.start_point[0] - 1:
        return False
    text = _text(prev).lstrip()
    if spec.ts_name == "go":
        return True
    if spec.ts_name == "rust":
        return text.startswith(("///", "//!", "/**", "/*!"))
    return text.startswith(("/**", "/*!"))


def _is_field(node, parent, name: str) -> bool:
    """`node` is `parent`'s `name` child."""
    return parent is not None and parent.child_by_field_name(name) == node


def _js_test_module(source) -> bool:
    """`source` (a string node) names a testing framework's module."""
    if source is None or source.type != "string":
        return False
    mod = _text(source)[1:-1]
    return mod in _JS_TEST_MODULES or mod.startswith(_JS_TEST_SCOPES)


def _js_qunit_module(node) -> bool:
    """`node` is a `QUnit.module(...)` call, `.only` / `.skip` / `.todo` included."""
    fn = node.child_by_field_name("function") if node.type == "call_expression" else None
    return fn is not None and _text(fn) in {
        "QUnit.module",
        "QUnit.module.only",
        "QUnit.module.skip",
        "QUnit.module.todo",
    }


_JS_FUNCTION_VALUES = frozenset({"function_expression", "function", "arrow_function", "generator_function"})


def _js_qunit_hook_value(node) -> str | None:
    """`node` is the function of a `beforeEach: function () {}` hook: the site sits on the function it declares."""
    pair = node.parent
    if pair is None or pair.type != "pair" or not _is_field(node, pair, "value"):
        return None
    key = pair.child_by_field_name("key")
    return _js_qunit_hook(key) if key.type == "property_identifier" else None


def _js_qunit_hook(node) -> str | None:
    """The hook `node` declares for QUnit: a key in an options object handed to `QUnit.module` (directly or through a
    wrapper call), or `h.beforeEach(...)` where `h` is a parameter of the module's callback."""
    name, parent = _text(node), node.parent
    if name not in _JS_TEST_HOOKS | {"before", "after"}:
        return None
    if (parent.type == "pair" and _is_field(node, parent, "key")) or parent.type == "method_definition":
        cur = parent.parent  # the object literal
        while cur is not None and cur.type in ("object", "arguments", "call_expression"):
            if _js_qunit_module(cur):
                return name
            cur = cur.parent
        return None
    if parent.type != "member_expression" or not _is_field(node, parent, "property"):
        return None
    receiver, call = parent.child_by_field_name("object"), parent.parent
    if receiver.type != "identifier" or call.type != "call_expression" or not _is_field(parent, call, "function"):
        return None
    cur = call.parent
    while cur is not None:
        params = cur.child_by_field_name("parameters") or cur.child_by_field_name("parameter")
        if params is not None and _text(receiver) in {_text(p) for p in (params.named_children or [params])}:
            args = cur.parent
            return name if args.type == "arguments" and _js_qunit_module(args.parent) else None
        cur = cur.parent
    return None


def _js_test_site(node) -> str | None:
    """The `test` token `node` is a site of, else None.

    A chain is counted at its root identifier, so `it.skipIf(c).each(t)("x", fn)` is one site and `re.test(s)` (a property, not a
    root) is none.
    """
    if node.type == "import_statement":
        return "import" if _js_test_module(node.child_by_field_name("source")) else None
    if node.type == "call_expression" and _text(node.child_by_field_name("function")) == "require":
        args = node.child_by_field_name("arguments")
        first = next(iter(args.named_children), None) if args is not None else None
        return "import" if _js_test_module(first) else None
    if node.type in _JS_FUNCTION_VALUES:
        return _js_qunit_hook_value(node)
    if node.type == "property_identifier":
        pair = node.parent
        if pair.type == "pair" and pair.child_by_field_name("value").type in _JS_FUNCTION_VALUES:
            return None  # counted on the function itself
        return _js_qunit_hook(node)
    if node.type != "identifier":
        return None
    name, parent = _text(node), node.parent
    member = parent is not None and parent.type == "member_expression" and _is_field(node, parent, "object")
    called = parent is not None and parent.type == "call_expression" and _is_field(node, parent, "function")
    if name in _JS_TEST_HOOKS:
        return name if called else None
    if name in _JS_TEST_OBJECTS:
        return name if member else None
    if name == "expect":
        return name if called or member else None
    if name == "assert":
        return "assert." if member and _is_field(parent, parent.parent, "function") else None
    if name not in _JS_TEST_DECLARATIONS:
        return None
    cur = node
    while cur.parent is not None:
        p = cur.parent
        if p.type == "call_expression" and _is_field(cur, p, "function"):
            return name  # the declaration's own call, or the call of `.each` / `.skipIf`
        if not (p.type == "member_expression" and _is_field(cur, p, "object")):
            return None
        if _text(p.child_by_field_name("property")) not in _JS_TEST_MODIFIERS:
            return None
        cur = p
    return None


def _go_test_packages(node) -> dict[str, str]:
    """Local name -> import path of the testing-framework packages the file of `node` imports (`testing` always bound)."""
    while node.parent is not None:
        node = node.parent
    out = {"testing": "testing"}
    stack = [c for c in node.children if c.type == "import_declaration"]
    while stack:
        n = stack.pop()
        if n.type != "import_spec":
            stack.extend(n.children)
            continue
        path = _text(n.child_by_field_name("path"))[1:-1]
        if path not in _GO_TEST_PACKAGES:
            continue
        parts = path.split("/")
        default = parts[-2] if re.fullmatch(r"v\d+", parts[-1]) else parts[-1].split(".v")[0]
        out[_text(n.child_by_field_name("name")) or default] = path
    return out


def _go_testing_params(fn, packages: dict[str, str]) -> list[tuple[str, list[str]]]:
    """(testing type, names) of each parameter of `fn` typed `testing.T` / `B` / `F` / `M` / `TB`, pointer or not."""
    params = fn.child_by_field_name("parameters")
    out: list[tuple[str, list[str]]] = []
    for p in params.named_children if params is not None else ():
        typ = p.child_by_field_name("type")
        if typ is not None and typ.type == "pointer_type":
            typ = next(iter(typ.named_children), None)
        if typ is None or typ.type != "qualified_type":
            continue
        kind = _text(typ.child_by_field_name("name"))
        if packages.get(_text(typ.child_by_field_name("package"))) == "testing" and kind in ("T", "B", "F", "M", "TB"):
            out.append((kind, [_text(n) for n in p.children_by_field_name("name")]))
    return out


def _go_test_values(fn, packages: dict[str, str]) -> set[str]:
    """The names `fn` or a literal inside it declares as a testing value (not `M`: `m.Run()` is the declared harness entry)."""
    names: set[str] = set()
    stack = [fn]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type in ("function_declaration", "method_declaration", "func_literal"):
            names.update(n for kind, ns in _go_testing_params(node, packages) if kind != "M" for n in ns)
    return names


def _go_test_declaration(fn, packages: dict[str, str]) -> str | None:
    """The site `fn`'s own signature is: a testing parameter, or a testify suite's `func (s *S) TestX()`."""
    if _go_testing_params(fn, packages):
        return "declaration"
    params = fn.child_by_field_name("parameters")
    if fn.type != "method_declaration" or (params is not None and params.named_children):
        return None
    m = re.match(r"(?:Test|Benchmark|Fuzz)", _text(fn.child_by_field_name("name")))
    if m is None or m.string[m.end() : m.end() + 1].islower():
        return None
    return "suite-method"


def _go_test_call(node, packages: dict[str, str], values: set[str]) -> str | None:
    """The `test` token a call is a site of: a testing value's method or a framework package's function."""
    fn = node.child_by_field_name("function")
    if fn is None or fn.type != "selector_expression":
        return None
    operand = fn.child_by_field_name("operand")
    if operand is None or operand.type != "identifier":
        return None
    name, method = _text(operand), _text(fn.child_by_field_name("field"))
    if name in values:
        return f"t.{method}" if method in _GO_TEST_CALLS else None
    return f"{name}." if name in packages else None


# #12205: time_date_logic on a VALUE. The static callees are in the spec's `time` list; these are calls whose meaning is the receiver's.
_JAVA_TIME_TYPES = frozenset(
    """Instant Duration LocalDate LocalDateTime LocalTime ZonedDateTime OffsetDateTime OffsetTime YearMonth MonthDay Year Period Clock
    ChronoUnit TimeUnit DateTimeFormatter SimpleDateFormat DateFormat Date Calendar GregorianCalendar Timestamp""".split()
)
_JAVA_TIME_ONLY_CALL = re.compile(
    r"(?:plus|minus)(?:Nanos|Millis|Seconds|Minutes|Hours|Days|Weeks|Months|Years)|truncatedTo|isBefore|isAfter"
    r"|at(?:Zone|Offset|StartOfDay)|with(?:(?:Zone|Offset)Same(?:Instant|Local)|DayOf(?:Month|Year)|Month|Year)"
)
_JAVA_TIME_VALUE_CALL = re.compile(
    r"plus|minus|until|multipliedBy|dividedBy|isEqual|format|parse|between|convert|instant|millis|before|after"
    r"|to(?:Nanos|Micros|Millis|Seconds|Minutes|Hours|Days)"
)


def _java_type_leaf(node) -> str:
    return re.sub(r"<.*", "", _text(node), flags=re.S).rsplit(".", 1)[-1].strip()


def _java_time_names(root) -> tuple[frozenset[str], frozenset[str]]:
    """The variables and the methods the file under `root` declares with a clock, date or duration type."""
    values: set[str] = set()
    methods: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        declared = node.child_by_field_name("type")
        if declared is None:
            continue
        leaf = _java_type_leaf(declared)
        if node.type == "method_declaration" and leaf in _JAVA_TIME_TYPES:
            methods.add(_text(node.child_by_field_name("name")))
        elif node.type in ("formal_parameter", "resource") and leaf in _JAVA_TIME_TYPES:
            values.add(_text(node.child_by_field_name("name")))
        elif node.type in ("local_variable_declaration", "field_declaration"):
            for one in node.children_by_field_name("declarator"):
                if leaf in _JAVA_TIME_TYPES or (
                    leaf == "var" and _java_is_time_value(one.child_by_field_name("value"), frozenset(), frozenset())
                ):
                    values.add(_text(one.child_by_field_name("name")))
    return frozenset(values), frozenset(methods)


def _java_is_time_value(node, values: frozenset[str], methods: frozenset[str]) -> bool:
    """Whether the expression `node` is a clock, date or duration value, as far as this file says."""
    if node is None:
        return False
    if node.type == "identifier":
        return _text(node) in values
    if node.type == "field_access":  # `this.ttl`, `ChronoUnit.DAYS`
        owner = _text(node.child_by_field_name("object"))
        return owner in _JAVA_TIME_TYPES or (owner == "this" and _text(node.child_by_field_name("field")) in values)
    if node.type == "parenthesized_expression":
        return any(_java_is_time_value(c, values, methods) for c in node.named_children)
    if node.type == "object_creation_expression":
        return _java_type_leaf(node.child_by_field_name("type")) in _JAVA_TIME_TYPES
    if node.type != "method_invocation":
        return False
    name, owner = _text(node.child_by_field_name("name")), node.child_by_field_name("object")
    if owner is None or _text(owner) == "this":
        return name in methods
    if name == "now" or _JAVA_TIME_ONLY_CALL.fullmatch(name):
        return not name.startswith("is")
    if _text(owner).rsplit(".", 1)[-1] in _JAVA_TIME_TYPES:  # a factory: `Instant.now()`, `Duration.ofDays(1)`
        return name != "between" or _text(owner).endswith(("Duration", "Period"))
    return name in ("plus", "minus", "multipliedBy", "dividedBy", "instant") and _java_is_time_value(
        owner, values, methods
    )


def _java_time_call(node, names: tuple[frozenset[str], frozenset[str]]) -> str | None:
    """The method name when `node` (a `method_invocation`) computes with, formats or converts a time value; None otherwise."""
    name, owner = _text(node.child_by_field_name("name")), node.child_by_field_name("object")
    if owner is None:
        return None
    if _JAVA_TIME_ONLY_CALL.fullmatch(name):
        return name
    return name if _JAVA_TIME_VALUE_CALL.fullmatch(name) and _java_is_time_value(owner, *names) else None


def _java_test_file(root) -> _JavaTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    bound: dict[str, bool] = {}
    static_wildcard = wildcard = False
    declared: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "method_declaration":
            declared.add(_text(node.child_by_field_name("name")))
        if node.type != "import_declaration":
            stack.extend(node.children)
            continue
        path = next((_text(c) for c in node.named_children if c.type in ("scoped_identifier", "identifier")), "")
        static = any(c.type == "static" for c in node.children)
        star = any(c.type == "asterisk" for c in node.children)
        framework = f"{path}.".startswith(_JAVA_TEST_PACKAGES)
        if star:
            static_wildcard |= static and framework
            wildcard |= framework and not static
        elif path:
            bound[path.rsplit(".", 1)[-1]] = framework
    return _JavaTestFile(bound, static_wildcard, wildcard, frozenset(declared))


def _java_test_case_class(node) -> bool:
    """`node` sits in a class that extends a JUnit 3 (or Android) `TestCase`."""
    while node is not None:
        if node.type == "class_declaration":
            parent = node.child_by_field_name("superclass")
            return parent is not None and re.search(r"TestCase2?(?:<.*>)?$", _text(parent)) is not None
        node = node.parent
    return False


def _java_test_annotation(node, file: _JavaTestFile) -> str | None:
    full = _text(node.child_by_field_name("name"))
    name = full.rsplit(".", 1)[-1]
    if name not in _JAVA_TEST_ANNOTATIONS:
        return None
    framework = full.startswith(_JAVA_TEST_PACKAGES) if "." in full else file.bound.get(name, True)
    return f"@{name}" if framework else None


def _java_test_call(node, file: _JavaTestFile) -> str | None:
    """The `test` token a method invocation is a site of. A chain's later calls have a call as their object, so they add none."""
    name, obj = _text(node.child_by_field_name("name")), node.child_by_field_name("object")
    if obj is None:
        bound = file.bound.get(name)
        if bound is False or name in file.declared:
            return None
        if name in _JAVA_TEST_ASSERTS:
            return name
        if name not in _JAVA_TEST_WORDS:
            return None
        inherited = name == "fail" and _java_test_case_class(node)
        return name if bound or file.static_wildcard or inherited else None
    if obj.type not in ("identifier", "field_access"):
        return None
    full = _text(obj)
    owner = full.rsplit(".", 1)[-1]
    if "." in full:
        framework = full.startswith(_JAVA_TEST_PACKAGES)
    else:
        framework = file.bound.get(owner, file.wildcard and owner in _JAVA_TEST_CLASSES)
    matcher = owner in _JAVA_TEST_MATCHER_CLASSES or name in _JAVA_TEST_MATCHERS or name.startswith("any")
    return f"{owner}." if framework and not matcher else None


def _java_test_declaration(fn, file: _JavaTestFile) -> str | None:
    """A JUnit 3 case: an un-annotated no-argument `testX()` of a `TestCase` subclass (an annotated one is its annotation)."""
    if fn.type != "method_declaration" or not re.match(r"test(?![a-z])", _text(fn.child_by_field_name("name"))):
        return None
    params = fn.child_by_field_name("parameters")
    if (params is not None and params.named_children) or not _java_test_case_class(fn):
        return None
    annotations = (m for c in fn.children if c.type == "modifiers" for m in c.named_children if "annotation" in m.type)
    return None if any(_java_test_annotation(m, file) for m in annotations) else "testX()"


def _rust_use_leaves(node, prefix: tuple[str, ...]):
    """`(path segments, the name the `use` binds or None for a glob)` for every leaf of a use tree."""
    t = node.type
    if t == "scoped_use_list":
        path = node.child_by_field_name("path")
        if path is not None:
            prefix += tuple(filter(None, _text(path).split("::")))
        node, t = node.child_by_field_name("list"), "use_list"
    if t == "use_list":
        for child in node.named_children:
            yield from _rust_use_leaves(child, prefix)
    elif t == "use_wildcard":
        yield prefix + tuple(filter(None, _text(node).rstrip("*").split("::"))), None
    elif t == "use_as_clause":
        path = prefix + tuple(filter(None, _text(node.child_by_field_name("path")).split("::")))
        yield path, _text(node.child_by_field_name("alias"))
    elif t in ("identifier", "scoped_identifier", "self", "crate"):
        path = prefix + tuple(filter(None, _text(node).split("::")))
        if len(path) > 1 and path[-1] == "self":
            path = path[:-1]
        yield path, path[-1]


def _rust_test_file(root) -> _RustTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    bound: dict[str, bool] = {}
    wildcard = False
    declared: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in ("function_item", "macro_definition"):
            declared.add(_text(node.child_by_field_name("name")))
        if node.type == "extern_crate_declaration":
            name = _text(node.child_by_field_name("name"))
            # `#[macro_use]` is the declaration's own child in newer packs, its preceding sibling in older ones
            attrs = [c for c in (node.prev_named_sibling, node.child_by_field_name("attributes")) if c is not None]
            wildcard |= name in _RUST_TEST_CRATES and any("macro_use" in _text(a) for a in attrs)
        if node.type != "use_declaration":
            stack.extend(node.children)
            continue
        for path, name in _rust_use_leaves(node.child_by_field_name("argument"), ()):
            framework = bool(path) and path[0] in _RUST_TEST_CRATES
            framework = framework and not _RUST_TEST_MATCHER_MODULES.intersection(path)
            if name is None:
                wildcard |= framework
            else:
                bound[name] = framework
    return _RustTestFile(bound, wildcard, frozenset(declared))


def _rust_cfg_test(tree) -> bool:
    """A `cfg(...)` predicate names `test` outside a `not(...)`."""
    negated = False
    for child in tree.children:
        if child.type == "identifier":
            if _text(child) == "test":
                return True
            negated = _text(child) == "not"
        elif child.type == "token_tree":
            if not negated and _rust_cfg_test(child):
                return True
            negated = False
    return False


def _rust_test_attribute(item) -> str | None:
    """The `test` token an `attribute_item` is a site of. A parameter's marker (`#[case] x: u8`) declares nothing."""
    owner = item.parent
    if owner is not None and owner.type == "attributes":  # the field wrapper newer packs add
        owner = owner.parent
    if owner is not None and owner.type in ("parameter", "parameters"):
        return None
    attr = next((c for c in item.named_children if c.type == "attribute"), None)
    if attr is None or not attr.named_children:
        return None
    name = _text(attr.named_children[0]).rsplit("::", 1)[-1].strip()
    if name == "cfg":
        tree = next((c for c in attr.named_children if c.type == "token_tree"), None)
        return "#[cfg(test)]" if tree is not None and _rust_cfg_test(tree) else None
    return f"#[{name}]" if name in _RUST_TEST_ATTRIBUTES else None


def _rust_test_name(path: list[str], file: _RustTestFile) -> str | None:
    """The framework name a macro or function path `a::b::c` reaches: by its crate, or by what a `use` binds."""
    path = [seg for seg in path if seg]
    if not path or _RUST_TEST_MATCHER_MODULES.intersection(path) or path[-1][:1].isupper():
        return None  # a matcher, or an enum variant (`Token::Str(..)` is data, not a call)
    head = path[0]
    if head in file.bound:
        return path[-1] if file.bound[head] else None
    if len(path) > 1:
        return path[-1] if head in _RUST_TEST_CRATES else None
    if head in file.declared:
        return None
    return head if file.wildcard and head in _RUST_TEST_WORDS else None


def _rust_test_macro(path: list[str], file: _RustTestFile) -> str | None:
    if path[-1] in _RUST_STD_ASSERTS and (len(path) == 1 or path[0] in ("std", "core")):
        return None  # safety's (owner ruling 2026-12-28)
    hit = _rust_test_name(path, file)
    return f"{hit}!" if hit else None


def _rust_test_site(node, file: _RustTestFile) -> str | None:
    t = node.type
    if t == "attribute_item":
        return _rust_test_attribute(node)
    if t == "macro_invocation":
        return _rust_test_macro(_text(node.child_by_field_name("macro")).split("::"), file)
    if t == "call_expression":
        fn = node.child_by_field_name("function")
        if fn is None or fn.type not in ("identifier", "scoped_identifier", "generic_function"):
            return None  # a method call: a chain's later calls add none
        hit = _rust_test_name(re.sub(r"<.*>", "", "".join(_text(fn).split())).split("::"), file)
        return f"{hit}(" if hit else None
    if t == "identifier" and node.parent is not None and node.parent.type == "token_tree":
        # inside another macro's token tree (`select!`) the grammar has only tokens: `name ! (..)`
        bang = node.next_sibling
        if bang is None or bang.type != "!" or bang.next_sibling is None or bang.next_sibling.type != "token_tree":
            return None
        path, prev = [_text(node)], node.prev_sibling
        while prev is not None and prev.type == "::" and prev.prev_sibling is not None:
            path.insert(0, _text(prev.prev_sibling))
            prev = prev.prev_sibling.prev_sibling
        return _rust_test_macro(path, file)
    return None


def _rust_test_declarations(fn, file: _RustTestFile) -> list[str]:
    """The attributes above `fn` that are sites (the grammar's siblings; a newer pack's are children, which the walk reads)."""
    sites: list[str] = []
    prev = fn.prev_named_sibling
    while prev is not None and (prev.type == "attribute_item" or "comment" in prev.type):
        site = _rust_test_site(prev, file)
        if site:
            sites.append(site)
        prev = prev.prev_named_sibling
    return sites


# #11125: the `state_mutation` contract: a statement that writes a new value into state that already exists. A declarator, a
# parameter or destructuring default and a field initializer are declarations, not writes.
_MUTATION_FAMILY = (
    "state_flux",
    "mutation",
    (
        "a re-assignment (plain, compound, `++` / `--`), a `delete`, or an in-place container or structure mutator call "
        "(not a declaration with an initializer, a default value or a field initializer)"
    ),
    "state_mutation",
)
_MUTATION_LANGS = ("c", "cpp", "go", "java", "javascript", "rust", "typescript")
_GO_ATOMIC_WRITE = re.compile(r"atomic\.(?:Add|Store|Swap|CompareAndSwap)\w*\Z")
_RUST_MUTATORS = frozenset(
    "push push_str push_back push_front pop pop_back pop_front insert remove clear extend truncate retain drain append "
    "swap sort sort_by sort_unstable reverse resize fill borrow_mut store fetch_add fetch_sub compare_exchange".split()
)
_JS_MUTATORS = frozenset(
    {
        "push",
        "pop",
        "shift",
        "unshift",
        "splice",
        "sort",
        "reverse",
        "fill",
        "copyWithin",
        "set",
        "add",
        "delete",
        "clear",
        "removeChild",
        "replaceChild",
        "appendChild",
        "insertBefore",
    }
)
_JAVA_MUTATORS = re.compile(
    "(?:set([A-Z]\\w*)?|lazySet|add(All|First|Last|AndGet)?|put(All|IfAbsent)?|remove(First|Last)?|poll(First|Last)?|"
    "offer(First|Last)?|clear|replace|computeIfAbsent|merge|push|pop|compareAndSet|getAnd(Set|Increment|Decrement)|"
    "(increment|decrement)AndGet)\\Z"
)


_CPP_MUTATORS = frozenset(
    "push_back push_front emplace_back emplace_front emplace insert erase clear pop_back pop_front resize assign swap "
    "push pop append".split()
)
_CPP_SWAPS = re.compile(r"(?:^|::)std::(?:mem::)?(?:swap|exchange|replace)(?:<.*>)?\Z")
_CSHARP_MUTATORS = frozenset(
    "Add AddRange AddFirst AddLast TryAdd Remove RemoveAll RemoveAt RemoveFirst RemoveLast TryRemove Clear Insert "
    "InsertRange Push Pop TryPop Enqueue Dequeue TryDequeue Set Update Sort UnionWith ExceptWith IntersectWith".split()
)


def _cpp_call_sites(node) -> list[str]:
    """A container mutator called on a receiver (`.` or `->`), or a `std::` swap / exchange / `mem::replace`."""
    called = node.child_by_field_name("function")
    if called is None:
        return []
    if called.type == "field_expression":
        name = _text(called.child_by_field_name("field"))
        return [name] if name in _CPP_MUTATORS else []
    return ["std"] if _CPP_SWAPS.search(_text(called)) else []


def _csharp_mutation_sites(node) -> list[str]:
    """An assignment (not an object or `with` initializer member), `++` / `--`, a `ref` / `out` argument or a mutator call."""
    t = node.type
    if t == "assignment_expression":
        parent = node.parent
        if parent is not None and parent.type in ("initializer_expression", "with_initializer"):
            return []
        operator = node.child_by_field_name("operator")
        return [_text(operator) or "="]
    if t in ("postfix_unary_expression", "prefix_unary_expression"):
        return ["++"] if any(c.type in ("++", "--") for c in node.children) else []
    if t == "argument":
        by_reference = any(_text(c) in ("ref", "out") for c in node.children)
        # `out var x` declares and `out _` discards: neither writes existing state.
        declares = any(c.type == "declaration_expression" or _text(c) == "_" for c in node.children)
        return ["ref"] if by_reference and not declares else []
    if t == "invocation_expression":
        called = node.child_by_field_name("function")
        if called is not None and called.type == "conditional_access_expression":
            called = next((c for c in called.children if c.type == "member_binding_expression"), None)
        if called is not None and called.type in ("member_access_expression", "member_binding_expression"):
            name = _text(called.child_by_field_name("name")).split("<")[0]
            if name in _CSHARP_MUTATORS:
                return [name]
    return []


def _go_mutation_sites(node) -> list[str]:
    """An assignment (not `:=`, not to blanks alone), `++` / `--`, a channel send, `delete(` or a writing `atomic.` call."""
    t = node.type
    if t == "assignment_statement":
        left = node.child_by_field_name("left")
        if left is not None and all(_text(c) == "_" for c in left.named_children):
            return []
        return [_text(node.child_by_field_name("operator")) or "="]
    if t in ("inc_statement", "dec_statement"):
        return ["++"]
    if t == "send_statement":
        return ["<-"]
    if t == "call_expression":
        name = _text(node.child_by_field_name("function"))
        if name == "delete" or _GO_ATOMIC_WRITE.match(name):
            return [name]
    return []


def _rust_mutation_sites(node) -> list[str]:
    """An assignment, a compound assignment, a container mutator or atomic call, or a `mem::` swap / replace / take."""
    t = node.type
    if t in ("assignment_expression", "compound_assignment_expr"):
        return [_text(node.child_by_field_name("operator")) or "="]
    if t == "call_expression":
        called = node.child_by_field_name("function")
        if called is not None and called.type == "generic_function":
            called = called.child_by_field_name("function")
        if called is not None and called.type == "field_expression":
            name = _text(called.child_by_field_name("field"))
            if name in _RUST_MUTATORS:
                return [name]
        elif re.search(r"(?:^|::)mem::(?:swap|replace|take)\Z", _text(called)):
            return ["mem"]
    return []


def _mutation_sites(lang: str, node) -> list[str]:
    """The token of the write `node` itself is."""
    t = node.type
    if lang == "go":
        return _go_mutation_sites(node)
    if lang == "rust":
        return _rust_mutation_sites(node)
    if lang == "csharp":
        return _csharp_mutation_sites(node)
    if lang == "cpp" and t == "call_expression":
        return _cpp_call_sites(node)
    if t in ("assignment_expression", "augmented_assignment_expression"):
        return [_text(node.child_by_field_name("operator")) or "="]
    if t == "update_expression":
        return ["++"]
    if lang == "java":
        if t == "method_invocation" and node.child_by_field_name("object") is not None:
            name = _text(node.child_by_field_name("name"))
            args = node.child_by_field_name("arguments")
            first = next((a for a in args.children if a.is_named), None) if args is not None else None
            string_replace = name == "replace" and first is not None and first.type.endswith("literal")
            if _JAVA_MUTATORS.match(name) and not string_replace:
                return [name]
    elif t == "unary_expression" and _text(node.child_by_field_name("operator")) == "delete":
        return ["delete"]
    elif t == "call_expression":
        called = node.child_by_field_name("function")
        if called is not None and called.type == "member_expression":
            name = _text(called.child_by_field_name("property"))
            if name in _JS_MUTATORS:
                return [name]
    return []


class TreeSitterOracle:
    def __init__(self, spec: Spec) -> None:
        self.spec = spec
        self.exts = spec.exts
        rows = _COMMON_FAMILIES + ((_JS_TEST_FAMILY,) if spec.ts_name in _JS_LANGS else ())
        rows += (_GO_TEST_FAMILY,) if spec.ts_name == "go" else ()
        rows += (_JAVA_TEST_FAMILY,) if spec.ts_name == "java" else ()
        rows += (_RUST_TEST_FAMILY,) if spec.ts_name == "rust" else ()
        rows += (_CAST_FAMILY,) if spec.ts_name in _CAST_LANGS else ()
        rows += (_GENERIC_FAMILY,) if spec.ts_name in _GENERIC_LANGS else ()
        rows += (_SAFETY_FAMILY,) if spec.ts_name in _SAFETY_LANGS else ()
        rows += (_FREEZE_FAMILY,) if spec.ts_name in _FREEZE_LANGS else ()
        rows += (_ENCAPSULATION_FAMILY,) if spec.ts_name in _ENCAPSULATION_LANGS else ()
        rows += (_POINTER_FAMILY,) if spec.ts_name in _POINTER_LANGS else ()
        rows += (_MUTATION_FAMILY,) if spec.ts_name in _MUTATION_LANGS else ()
        self.families = tuple(Family(*f) for f in rows if f[0] not in spec.skip_families)
        self._parser: Any = None
        self._file: tuple[bytes, Any] | None = None  # the last file's test context, by its bytes

    def _file_context(self, node, read):
        while node.parent is not None:
            node = node.parent
        if self._file is None or self._file[0] != node.text:
            self._file = (node.text, read(node))
        return self._file[1]

    def index(self, text: str) -> dict:
        if self._parser is None:
            self._parser = get_parser(self.spec.ts_name)
        root = self._parser.parse(text.encode("utf-8", "surrogateescape")).root_node
        index: dict = {}
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in self.spec.func_types:
                name = _name(self.spec, node)
                if name:
                    index.setdefault((name, node.start_point[0] + 1), node)
                    nm = node.child_by_field_name("name")
                    if nm is not None:
                        index.setdefault((name, nm.start_point[0] + 1), node)
                    prev = (
                        node.prev_named_sibling
                    )  # a scan may key a decorated function by its first attribute or doc-comment line
                    while prev is not None and (prev.type in ("attribute_item", "decorator") or "comment" in prev.type):
                        index.setdefault((name, prev.start_point[0] + 1), node)
                        prev = prev.prev_named_sibling
                    for own in _own_attributes(node):  # newer packs: those lines are inside the node
                        index.setdefault((name, own.start_point[0] + 1), node)
            elif node.type in self.spec.closure_types and self.spec.ts_name in ("javascript", "typescript"):
                name, lines = _assigned_name(node)
                if not name:
                    nm = node.child_by_field_name("name")  # a named function expression
                    name, lines = _text(nm), [node.start_point[0] + 1]
                for line in lines if name else []:
                    index.setdefault((name, line), node)
            stack.extend(node.children)
        return index

    def count(self, fn) -> tuple[collections.Counter, dict]:
        spec = self.spec
        n: collections.Counter[str] = collections.Counter()
        tokens: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

        def add(key: str, tok: str | None = None) -> None:
            n[key] += 1
            if tok:
                tokens[key][tok] += 1

        go_packages: dict[str, str] = {}
        go_values: set[str] = set()
        if spec.ts_name == "go":
            go_packages = _go_test_packages(fn)
            go_values = _go_test_values(fn, go_packages)
            declared = _go_test_declaration(fn, go_packages)
            if declared:
                add("test", declared)
            for token in _go_unexported_func(fn):
                add("encapsulation", token)
        java_file, java_time = (
            self._file_context(fn, lambda root: (_java_test_file(root), _java_time_names(root)))
            if spec.ts_name == "java"
            else (None, None)
        )
        rust_file = self._file_context(fn, _rust_test_file) if spec.ts_name == "rust" else None
        if rust_file is not None:
            for declared in _rust_test_declarations(fn, rust_file):
                add("test", declared)
        if java_file is not None:
            declared = _java_test_declaration(fn, java_file)
            if declared:
                add("test", declared)
        if spec.ts_name in _JS_LANGS:  # the walk below starts at the children
            declared = _js_qunit_hook_value(fn)
            if declared:
                add("test", declared)

        stack = list(fn.children)
        if spec.ts_name == "cpp" and fn.parent is not None and fn.parent.type == "template_declaration":
            # the function's own parameter list sits on the declaration around the node (its decorator position)
            listed = fn.parent.child_by_field_name("parameters")
            if listed is not None and _generic_site(listed):
                add("generics", listed.type)
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if not node.is_named:  # keyword and operator tokens (the `function` keyword is not a function)
                continue
            t = node.type
            site = _js_test_site(node) if spec.ts_name in _JS_LANGS else None
            if spec.ts_name == "go" and t == "call_expression":
                site = _go_test_call(node, go_packages, go_values)
            elif java_file is not None and t == "method_invocation":
                site = _java_test_call(node, java_file)
            elif java_file is not None and t in ("marker_annotation", "annotation"):
                site = _java_test_annotation(node, java_file)
            elif rust_file is not None:
                site = _rust_test_site(node, rust_file)
            if site:
                add("test", site)
            if spec.ts_name in _CAST_LANGS:
                for token in _cast_sites(spec.ts_name, node):
                    add("cast", token)
            if spec.ts_name in _SAFETY_LANGS:
                for token in _safety_sites(spec.ts_name, node):
                    add("safety", token)
            if spec.ts_name in _FREEZE_LANGS:
                for token in _freeze_sites(spec.ts_name, node):
                    add("freeze", token)
            if spec.ts_name in _MUTATION_LANGS:
                for token in _mutation_sites(spec.ts_name, node):
                    add("mutation", token)
            if spec.ts_name in _POINTER_LANGS:
                for token in _pointer_sites(spec.ts_name, node):
                    add("pointer", token)
            if spec.ts_name in _ENCAPSULATION_LANGS:
                for token in _encapsulation_sites(spec.ts_name, node):
                    add("encapsulation", token)
            if spec.ts_name in _GENERIC_LANGS:
                listed = _generic_site(node)
                if listed:
                    add("generics", listed)
            if t in spec.branch_types:
                add("branch", t)
            elif t in ("binary_expression", "boolean_operator"):
                op = _text(node.child_by_field_name("operator"))
                if op in ("&&", "||", "and", "or"):
                    add("short_circuit", op)
                if op in ("<<", ">>", ">>>", "^", "&^", "&", "|"):
                    add("bitwise", op)
            elif t == "unary_expression" and _text(node.child_by_field_name("operator")) in (
                "~",
                "^",  # Go's unary complement (`^uint32(0)`); no other oracle language has a unary `^`
            ):
                add("bitwise", "~")
            elif "assignment" in t and _text(node.child_by_field_name("operator")) in (
                "<<=",
                ">>=",
                ">>>=",
                "^=",
                "&=",
                "|=",
                "&^=",
            ):
                add("bitwise", _text(node.child_by_field_name("operator")))
            if t in spec.closure_types:
                add("closures")
            if t in spec.throw_types:
                add("bailout", "throw")
            if t in spec.regex_node_types:
                add("regex", "regex-literal")
            if t in spec.call_types:
                full = _callee(node)
                for key, pats in spec.calls.items():
                    hit = _matches(full, pats)
                    if hit and not (key == "print" and hit in _STREAM_PRINTS and not _to_console(node)):
                        if key == "regex" and not _bare_regex_call_ok(spec, node, hit):
                            continue
                        add(key, hit)
                if java_time is not None and t == "method_invocation" and not _matches(full, spec.calls["time"]):
                    computed = _java_time_call(node, java_time)
                    if computed:
                        add("time", computed)
                if t == "macro_invocation" and spec.ts_name == "rust":
                    # #9340: a macro's argument list is an opaque token tree to the grammar, but `assert_ok!(TcpListener::bind(..))`
                    # still opens the socket: read the type-path calls inside it for the I/O family (the contract names the operation)
                    body = next((c for c in node.children if c.type == "token_tree"), None)
                    if body is not None:
                        for m in _MACRO_PATH_CALL.finditer(_text(body)):
                            hit = _matches(m.group(1), spec.calls["io"])
                            if hit:
                                add("io", hit)
        n["args"] = _params(spec, fn)
        deco = _decorators(fn, spec.ts_name == "go")
        if deco:
            n["decorators"] = len(deco)
            for d in deco:
                tokens["decorators"][d] += 1
        n["doc"] = 1 if _documented(spec, fn) else 0
        return n, tokens


_ORACLES: dict[str, TreeSitterOracle] = {}


def get_oracle(lang: str) -> TreeSitterOracle | None:
    _load_extras()
    if lang not in SPECS:
        return None
    if lang not in _ORACLES:
        _ORACLES[lang] = TreeSitterOracle(SPECS[lang])
    return _ORACLES[lang]
