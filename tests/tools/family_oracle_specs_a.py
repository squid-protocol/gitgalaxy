"""Tree-sitter oracle specs for C#, Kotlin, Swift and Scala (keyword-family validity tool, #8863).

Usage:  import specs_A; specs_A.register()   # adds the four languages to family_oracle_ts.SPECS / get_oracle
The base TreeSitterOracle.count hardcodes `binary_expression` + `operator`, Java-style name lookup and Java/Rust decorator
and doc rules, so these languages use OracleA, which reads the same Spec plus the SpecA extension fields.

Callee lists are the oracle's own reading of the contracts in gitgalaxy/standards/signal_contracts.py.
Pattern syntax (see _match): "name" = bare call only; "A.b" = the exact dotted callee or a dotted suffix of it;
"A." = any call whose dotted path starts with A (at a segment boundary); "*.m" = method m on any receiver.
"""

from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import NamedTuple

import family_oracle_specs_c as focs
import family_oracle_ts as fots
from family_oracle_ts import Spec, TreeSitterOracle, _fs, _text


@dataclass(frozen=True)
class SpecA(Spec):
    lang: str = ""  # our key: csharp / kotlin / swift / scala
    # nodes carrying an operator token: (node types, field names the operator may sit in)
    binary_types: frozenset[str] = frozenset()
    op_fields: tuple[str, ...] = ("operator", "op")
    bit_ops: frozenset[str] = frozenset()  # operator-position bitwise tokens
    compound_bit_ops: frozenset[str] = frozenset()  # <<= >>= ^= &= |=
    branch_ops: frozenset[str] = (
        frozenset()
    )  # value-selection operators that open a choice (`??`: not named by short_circuit's contract)
    short_ops: frozenset[str] = (
        frozenset()
    )  # boolean operators whose right operand may be skipped (short_circuit, branch corollary 0)
    unary_types: frozenset[str] = frozenset()  # prefix operator nodes, `~` is the complement
    doc_prefixes: tuple[str, ...] = ("/**",)
    attr_types: frozenset[str] = frozenset()  # node types that are one annotation / attribute each
    duration_units: frozenset[str] = frozenset()  # `5.seconds` style duration literals (Kotlin, Scala)
    bit_idents: frozenset[str] = frozenset()  # Kotlin infix functions that are bitwise
    bailout_idents: frozenset[str] = frozenset()  # bare identifiers that are an unreachable marker (Scala `???`)
    skip_in: dict = field(default_factory=dict)  # branch node type -> ancestor type that disqualifies it


# --------------------------------------------------------------------------------------------------------------------
# callee lists
# --------------------------------------------------------------------------------------------------------------------
_CS_CALLS = {
    # Console / Debug are the ad-hoc channels; Trace and ILogger are listeners/telemetry, so left out.
    "print": (
        "Console.WriteLine",  # stdout line
        "Console.Write",  # stdout
        "Console.Error.WriteLine",  # stderr line
        "Console.Error.Write",  # stderr
        "Console.Out.WriteLine",  # explicit stdout writer property of Console
        "Console.Out.Write",
        "Debug.WriteLine",  # System.Diagnostics.Debug: debug-only output
        "Debug.Write",
        "Debug.Print",
    ),
    "sleep": (
        "Thread.Sleep",  # System.Threading.Thread.Sleep
        "Task.Delay",  # System.Threading.Tasks.Task.Delay: timed async wait
    ),
    "regex": (
        "Regex.",  # static System.Text.RegularExpressions.Regex.IsMatch/Match/Replace/Split/Escape
        "Regex",  # `new Regex(...)` constructor
        "*.IsMatch",  # Regex instance method (name is Regex specific in the BCL)
        "*.EnumerateMatches",  # Regex instance method (.NET 7)
    ),
    "time": (
        "DateTime.",  # DateTime.Now/UtcNow/Parse/...
        "DateTime",  # new DateTime(...)
        "DateTimeOffset.",  # BCL calendar type
        "DateTimeOffset",
        "DateOnly.",  # BCL (.NET 6)
        "DateOnly",
        "TimeOnly.",
        "TimeOnly",
        "TimeSpan.",  # durations: FromSeconds, Parse, Zero ...
        "TimeSpan",  # new TimeSpan(...)
        "TimeZoneInfo.",  # timezone calls
        "Stopwatch.",  # System.Diagnostics clock reads
        "Stopwatch",
        "Environment.TickCount",  # clock read
        "Environment.TickCount64",
        "Calendar.",
    ),
    "io": (
        "File.",  # System.IO.File static API
        "Directory.",  # System.IO.Directory static API
        "FileStream",  # new FileStream
        "StreamReader",  # new StreamReader(path|stream)
        "StreamWriter",
        "BinaryReader",
        "BinaryWriter",
        "FileInfo",  # file metadata object: filesystem facing
        "DirectoryInfo",
        "HttpClient",  # new HttpClient
        "*.GetAsync",  # HttpClient verbs
        "*.PostAsync",
        "*.PutAsync",
        "*.DeleteAsync",
        "*.SendAsync",
        "*.GetStreamAsync",
        "*.GetStringAsync",
        "*.GetByteArrayAsync",
        "TcpClient",  # System.Net.Sockets
        "TcpListener",
        "UdpClient",
        "Socket",
        "WebRequest.Create",
        "Console.ReadLine",  # stdin
        "Console.Read",
        "Console.OpenStandardInput",
        "Console.OpenStandardOutput",
        "*.ReadAsync",  # Stream methods
        "*.WriteAsync",
        "*.CopyToAsync",
    ),
    "bailout": ("Environment.Exit", "Environment.FailFast"),  # process-exit calls; `throw` is a node type
}

_KT_CALLS = {
    "print": (
        "println",  # kotlin.io.println
        "print",  # kotlin.io.print
        "System.out.println",  # java console
        "System.out.print",
        "System.err.println",
        "System.err.print",
    ),
    "sleep": (
        "Thread.sleep",  # java.lang.Thread
        "*.sleep",  # TimeUnit.SECONDS.sleep(1) and friends
        "delay",  # kotlinx.coroutines.delay (not stdlib, but the ecosystem's sleep)
        "LockSupport.parkNanos",  # timed wait
        "LockSupport.parkUntil",
    ),
    "regex": (
        "Regex",  # kotlin.text.Regex constructor
        "Regex.",  # Regex.escape / fromLiteral
        "*.toRegex",  # String.toRegex()
        "*.matchEntire",  # Regex members
        "*.containsMatchIn",
        "Pattern.compile",  # java.util.regex
        "Pattern.matches",
        "Pattern.quote",
        "*.matcher",  # Pattern.matcher
    ),
    "time": (
        "System.currentTimeMillis",  # clock reads
        "System.nanoTime",
        "measureTimeMillis",  # kotlin.system
        "measureNanoTime",
        "measureTime",  # kotlin.time
        "Clock.",  # kotlin.time / java.time clocks
        "Instant.",
        "Duration.",
        "LocalDate.",
        "LocalDateTime.",
        "LocalTime.",
        "ZonedDateTime.",
        "OffsetDateTime.",
        "Period.",
        "ChronoUnit.",
        "DateTimeFormatter.",
        "*.toNanos",  # duration conversion on TimeUnit / Duration (a bare TimeUnit.SECONDS constant is not time logic)
        "*.toMillis",
        "*.toSeconds",
        "*.toMinutes",
        "TimeSource.",
        "Calendar.",
        "Date",  # java.util.Date()
        "SimpleDateFormat",
        "TimeZone.",
        "ZoneId.",
        "*.toDuration",  # kotlin.time.Duration conversion
    ),
    "io": (
        "File",  # java.io.File(...): the filesystem handle
        "*.readText",  # kotlin.io.File extensions
        "*.readBytes",
        "*.readLines",
        "*.writeText",
        "*.writeBytes",
        "*.appendText",
        "*.appendBytes",
        "*.useLines",
        "*.bufferedReader",
        "*.bufferedWriter",
        "*.inputStream",
        "*.outputStream",
        "*.listFiles",
        "*.openConnection",  # java.net.URL
        "*.openStream",
        "Files.",  # java.nio.file
        "FileInputStream",
        "FileOutputStream",
        "FileReader",
        "FileWriter",
        "RandomAccessFile",
        "Socket",
        "ServerSocket",
        "URL",
        "HttpURLConnection",
        "readLine",  # stdin
        "readln",
        "readlnOrNull",
    ),
    "bailout": (
        "TODO",  # kotlin.TODO(): throws NotImplementedError, an unreachable marker
        "error",  # kotlin.error(): throws IllegalStateException
        "exitProcess",  # kotlin.system.exitProcess
        "System.exit",
        "Runtime.getRuntime().exit",
        "Runtime.getRuntime().halt",
    ),
}

_SW_CALLS = {
    "print": (
        "print",  # Swift.print
        "debugPrint",  # Swift.debugPrint
        "dump",  # Swift.dump
    ),
    "sleep": (
        "sleep",  # Glibc/Darwin
        "usleep",
        "nanosleep",
        "*.sleep",  # Thread.sleep, Task.sleep, ContinuousClock.sleep
        "*.asyncAfter",  # DispatchQueue.asyncAfter: timed deferral
        "Timer.scheduledTimer",  # Foundation timeout-driven deferral
        "*.usleep",
    ),
    "regex": (
        "NSRegularExpression",  # Foundation
        "Regex",  # Swift 5.7 Regex(...)
        "*.firstMatch",  # NSRegularExpression.firstMatch(in:...)
        "*.numberOfMatches",
        "*.stringByReplacingMatches",
        "*.wholeMatch",  # Swift Regex methods
        "*.prefixMatch",
    ),
    "time": (
        "Date",  # Foundation Date(); Date.init
        "Date.",
        "DispatchTime.",  # clock reads
        "DispatchWallTime.",
        "DispatchTimeInterval.",
        "ContinuousClock",  # Swift 5.7 clocks
        "SuspendingClock",
        "Duration.",
        "Calendar.",
        "Calendar",
        "DateComponents",
        "DateFormatter",
        "ISO8601DateFormatter",
        "DateInterval",
        "TimeZone.",
        "TimeZone",
        "CFAbsoluteTimeGetCurrent",
        "time",  # Glibc time()
        "clock_gettime",
        "gettimeofday",
        "mach_absolute_time",
        "*.timeIntervalSinceNow",  # Date arithmetic
        "*.timeIntervalSince1970",
        "*.timeIntervalSince",
        "*.addingTimeInterval",
    ),
    "io": (
        "FileManager.",  # Foundation: FileManager.default.*
        "FileHandle",
        "FileHandle.",
        "URLSession",
        "URLSession.",
        "InputStream",
        "OutputStream",
        "readLine",  # stdin
        "fopen",  # Glibc stdio
        "fread",
        "fwrite",
        "fclose",
        "fgets",
        "*.contentsOfDirectory",
        "*.createFile",
        "*.dataTask",
        "*.downloadTask",
        "*.uploadTask",
    ),
    "bailout": (
        "fatalError",  # Swift.fatalError
        "preconditionFailure",  # Swift.preconditionFailure
        "exit",  # Glibc exit
        "abort",
        "_exit",
    ),
}

_SC_CALLS = {
    "print": (
        "println",  # Predef.println
        "print",
        "printf",
        "Console.println",  # scala.Console
        "Console.print",
        "Console.printf",
        "Console.err.println",
        "Console.err.print",
        "System.out.println",
        "System.out.print",
        "System.err.println",
        "System.err.print",
    ),
    "sleep": (
        "Thread.sleep",  # java.lang.Thread
        "*.sleep",  # TimeUnit.X.sleep, IO.sleep
        "Await.result",  # scala.concurrent: blocks with a timeout
        "Await.ready",
        "LockSupport.parkNanos",
    ),
    "regex": (
        "Regex",  # scala.util.matching.Regex
        "*.findFirstIn",  # Regex methods
        "*.findAllIn",
        "*.findFirstMatchIn",
        "*.findAllMatchIn",
        "*.replaceAllIn",
        "*.replaceFirstIn",
        "Pattern.compile",
        "Pattern.matches",
        "Pattern.quote",
        "*.matcher",
    ),
    "time": (
        "System.currentTimeMillis",
        "System.nanoTime",
        "Instant.",
        "Duration",  # scala.concurrent.duration.Duration(...) and java.time.Duration
        "Duration.",
        "FiniteDuration",
        "Deadline",
        "Deadline.",
        "LocalDate.",
        "LocalDateTime.",
        "LocalTime.",
        "ZonedDateTime.",
        "OffsetDateTime.",
        "Period.",
        "Clock.",
        "ChronoUnit.",
        "DateTimeFormatter.",
        "*.toNanos",  # duration conversion on TimeUnit / Duration (a bare TimeUnit.SECONDS constant is not time logic)
        "*.toMillis",
        "*.toSeconds",
        "*.toMinutes",
        "Date",
        "Calendar.",
        "SimpleDateFormat",
        "ZoneId.",
        "TimeZone.",
    ),
    "io": (
        "Source.",  # scala.io.Source.fromFile / fromURL / stdin
        "StdIn.",  # scala.io.StdIn
        "Files.",
        "FileReader",
        "FileWriter",
        "FileInputStream",
        "FileOutputStream",
        "RandomAccessFile",
        "Socket",
        "ServerSocket",
        "URL",
        "HttpURLConnection",
        "*.listFiles",
        "*.openStream",
        "*.openConnection",
        "readLine",  # scala.io.StdIn.readLine imported
    ),
    "bailout": (
        "sys.exit",  # scala.sys.exit
        "System.exit",
        "sys.error",  # scala.sys.error: throws RuntimeException
        "Runtime.getRuntime.exit",
        "Runtime.getRuntime.halt",
        "Runtime.getRuntime().exit",
        "Runtime.getRuntime().halt",
    ),
}

_DUR = _fs(
    "nanoseconds",
    "microseconds",
    "milliseconds",
    "seconds",
    "minutes",
    "hours",
    "days",
    "nanos",
    "micros",
    "millis",
    "second",
    "minute",
    "hour",
    "day",
)

SPECS: dict[str, SpecA] = {
    "csharp": SpecA(
        "c_sharp",
        (".cs",),
        _fs(
            "method_declaration",
            "constructor_declaration",
            "local_function_statement",
            "operator_declaration",
            "destructor_declaration",
            "conversion_operator_declaration",
        ),
        _fs("lambda_expression", "anonymous_method_expression"),
        _fs(
            "if_statement",
            "for_statement",
            "foreach_statement",
            "while_statement",
            "do_statement",
            "switch_section",
            "switch_expression_arm",
            "conditional_expression",
        ),
        _fs("throw_statement", "throw_expression"),
        _fs("invocation_expression", "object_creation_expression", "member_access_expression"),
        _CS_CALLS,
        lang="csharp",
        binary_types=_fs("binary_expression", "assignment_expression"),
        bit_ops=_fs("<<", ">>", ">>>", "^", "&", "|"),
        compound_bit_ops=_fs("<<=", ">>=", ">>>=", "^=", "&=", "|="),
        branch_ops=_fs("??", "??="),
        short_ops=_fs("&&", "||"),
        unary_types=_fs("prefix_unary_expression"),
        doc_prefixes=("///", "/**"),
        attr_types=_fs("attribute"),
    ),
    "kotlin": SpecA(
        "kotlin",
        (".kt", ".kts"),
        _fs("function_declaration", "secondary_constructor", "anonymous_initializer"),
        _fs("lambda_literal", "anonymous_function"),
        _fs(
            "if_expression",
            "for_statement",
            "while_statement",
            "do_while_statement",
            "when_entry",
            "elvis_expression",
        ),
        _fs(),
        _fs("call_expression", "navigation_expression"),
        _KT_CALLS,
        lang="kotlin",
        doc_prefixes=("/**",),
        attr_types=_fs("annotation"),
        duration_units=_DUR,
        bit_idents=_fs("shl", "shr", "ushr", "and", "or", "xor"),
    ),
    "swift": SpecA(
        "swift",
        (".swift",),
        _fs(
            "function_declaration",
            "init_declaration",
            "deinit_declaration",
            "protocol_function_declaration",
            "subscript_declaration",
        ),
        _fs("lambda_literal"),
        _fs(
            "if_statement",
            "guard_statement",
            "for_statement",
            "while_statement",
            "repeat_while_statement",
            "switch_entry",
            "ternary_expression",
            "nil_coalescing_expression",
        ),
        _fs(),
        _fs("call_expression", "navigation_expression"),
        _SW_CALLS,
        regex_node_types=_fs("regex_literal"),
        lang="swift",
        binary_types=_fs("bitwise_operation", "infix_expression"),
        bit_ops=_fs("<<", ">>", "^", "&", "|"),
        compound_bit_ops=_fs("<<=", ">>=", "^=", "&=", "|="),
        unary_types=_fs("prefix_expression"),
        doc_prefixes=("///", "/**"),
        attr_types=_fs("attribute"),
    ),
    "scala": SpecA(
        "scala",
        (".scala", ".sc"),
        _fs("function_definition", "function_declaration"),
        _fs("lambda_expression"),
        _fs(
            "if_expression",
            "for_expression",
            "while_expression",
            "do_while_expression",
            "case_clause",
        ),
        _fs("throw_expression"),
        _fs("call_expression", "instance_expression", "field_expression"),
        _SC_CALLS,
        lang="scala",
        binary_types=_fs("infix_expression"),
        bit_ops=_fs("<<", ">>", ">>>", "^", "&", "|"),
        compound_bit_ops=_fs("<<=", ">>=", ">>>=", "^=", "&=", "|="),
        short_ops=_fs("&&", "||"),
        unary_types=_fs("prefix_expression"),
        attr_types=_fs("annotation"),
        duration_units=_DUR,
        bailout_idents=_fs("???"),
        skip_in={"case_clause": "catch_clause"},  # a catch handler is not a decision (branch contract, corollary 1)
    ),
}

# ----------------------------------------------------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------------------------------------------------
_GENERIC = re.compile(r"<[^<>]*>")


def _clean(s: str) -> str:
    s = "".join(s.split())
    while True:
        t = _GENERIC.sub("", s)
        if t == s:
            break
        s = t
    return s.replace("?.", ".").replace("!!.", ".").replace("!.", ".").rstrip("!?")


def _match(full: str, patterns: tuple[str, ...]) -> str | None:
    """See module docstring for the pattern forms."""
    for p in patterns:
        if p.startswith("*."):
            if full.endswith(p[1:]):
                return p
        elif p.endswith("."):
            if full.startswith(p) or ("." + p) in full:
                return p
        elif "." in p:
            if full == p or full.endswith("." + p):
                return p
        elif full == p:
            return p
    return None


def _kids(node, typ):
    return [c for c in node.children if c.type == typ]


def _op(spec: SpecA, node) -> str:
    for f in spec.op_fields:
        o = node.child_by_field_name(f)
        if o is not None:
            return _text(o)
    return ""


# The `test` family, Kotlin (docs/test_rule_contract.md): Java's frameworks plus kotlin.test, MockK, springmockk, Kotest,
# Truth and the coroutine test runner. The name sets extend the Java reading's.
_KOTLIN_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a test, fixture or mock annotation, a JUnit 3 `testX()` method of a `TestCase` "
        "subclass, a framework assertion call, a mocking, stubbing or `should...` word bound by a framework import (`verify`, "
        "`every`, `mockk`, `shouldBe`), or a call on a framework class, one site per chain (not `assert` / `check` / `require`: "
        "safety's, corollary 1; not argument matchers)"
    ),
    "test",
)
_KT_TEST_PACKAGES = (
    *fots._JAVA_TEST_PACKAGES,
    "kotlin.test.",
    "kotlinx.coroutines.test.",
    "io.mockk.",
    "io.kotest.",
    "com.google.common.truth.",
    "com.ninjasquad.springmockk.",
)
_KT_TEST_ANNOTATIONS = fots._JAVA_TEST_ANNOTATIONS | {
    "MockK",
    "RelaxedMockK",
    "SpyK",
    "InjectMockKs",
    "MockkBean",
    "SpykBean",
}
_KT_TEST_ASSERTS = fots._JAVA_TEST_ASSERTS | {
    "assertFails",
    "assertFailsWith",
    "assertIs",
    "assertIsNot",
    "assertContains",
    "assertContentEquals",
    "assertSoftly",
}
_KT_TEST_WORDS = fots._JAVA_TEST_WORDS | {
    "mockk",
    "spyk",
    "mockkStatic",
    "mockkObject",
    "mockkConstructor",
    "every",
    "coEvery",
    "coVerify",
    "verifyOrder",
    "verifySequence",
    "coVerifyOrder",
    "coVerifySequence",
    "confirmVerified",
    "whenever",
    "argumentCaptor",
    "runTest",
}
_KT_TEST_CLASSES = fots._JAVA_TEST_CLASSES | {"Truth", "MockK"}
_KT_SHOULD = re.compile(r"should(?![a-z])")  # Kotest's matcher words (`x should m`, `x shouldBe 1`), import-bound


class _KtTestFile(NamedTuple):
    bound: dict[str, tuple[bool, str]]  # a local name -> (imported from a testing framework, its imported name)
    wildcard: bool  # `import <framework>.*`
    declared: frozenset[str]  # the function names the file declares


def _kt_name(node) -> str:
    return _text(node).replace("`", "")


def _kt_test_file(root) -> _KtTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    bound: dict[str, tuple[bool, str]] = {}
    wildcard = False
    declared: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "function_declaration":
            declared.update(_kt_name(c) for c in node.children if c.type == "simple_identifier")
        if node.type != "import_header":
            stack.extend(node.children)
            continue
        path = next((_kt_name(c) for c in node.children if c.type == "identifier"), "")
        framework = f"{path}.".startswith(_KT_TEST_PACKAGES)
        if any(c.type == "wildcard_import" for c in node.children):
            wildcard |= framework
            continue
        name = path.rsplit(".", 1)[-1]
        alias = next((c for c in node.children if c.type == "import_alias"), None)
        local = _kt_name(alias.named_children[0]) if alias is not None else name
        bound[local] = (framework, name)
    return _KtTestFile(bound, wildcard, frozenset(declared))


def _kt_annotations(node, file: _KtTestFile) -> list[str]:
    """The framework annotations in one `annotation` node (`@Test`, `@get:Rule`, `@[Test Ignore]`)."""
    types = [c for c in node.children if c.type == "user_type"]
    for c in node.children:
        if c.type == "constructor_invocation":
            types.extend(g for g in c.children if g.type == "user_type")
    out = []
    for t in types:
        full = _kt_name(t).split("<")[0]
        name = full.rsplit(".", 1)[-1]
        framework, name = file.bound.get(name, (True, name))
        if "." in full:
            framework = full.startswith(_KT_TEST_PACKAGES)
        if framework and name in _KT_TEST_ANNOTATIONS:
            out.append(f"@{name}")
    return out


def _kt_test_case_class(node) -> bool:
    """`node` sits in a class that extends a JUnit 3 (or Android) `TestCase`."""
    while node is not None:
        if node.type == "class_declaration":
            return any(
                re.search(r"TestCase2?(?:<.*>)?(?:\(.*\))?$", _text(c)) is not None
                for c in node.children
                if c.type == "delegation_specifier"
            )
        node = node.parent
    return False


def _kt_word(local: str, file: _KtTestFile, node) -> str | None:
    """The `test` token a bare or infix name is a site of."""
    if local in file.declared:
        return None
    imported = file.bound.get(local)
    if imported is not None and not imported[0]:
        return None
    name = imported[1] if imported else local
    if name in _KT_TEST_ASSERTS:
        return name
    bound = imported is not None or file.wildcard
    if name in _KT_TEST_WORDS:
        return name if bound or (name == "fail" and _kt_test_case_class(node)) else None
    return name if bound and _KT_SHOULD.match(name) else None


def _kt_path(node) -> str | None:
    """`a.b.C` when `node` is a plain dotted name, else None (a receiver that is itself a call is a later link of a chain)."""
    if node.type == "simple_identifier":
        return _kt_name(node)
    if node.type != "navigation_expression" or len(node.children) != 2:
        return None
    head, suffix = _kt_path(node.children[0]), _kt_name(node.children[1]).lstrip("?.")
    return f"{head}.{suffix}" if head else None


def _kt_test_call(node, file: _KtTestFile) -> str | None:
    """The `test` token a call or an infix call is a site of."""
    if node.type == "infix_expression":
        mid = node.named_children[1] if node.named_child_count == 3 else None
        if mid is None or mid.type != "simple_identifier" or not _KT_SHOULD.match(_text(mid)):
            return None
        return _kt_word(_text(mid), file, node)
    head = node.children[0]
    if head.type == "simple_identifier":
        return _kt_word(_kt_name(head), file, node)
    if head.type != "navigation_expression" or len(head.children) != 2:
        return None
    name = _kt_name(head.children[1]).lstrip("?.")
    # `x.shouldBe(1)`: an extension on the value under test. A bare `.should()` is a link of Mockito's `then(x).should()`.
    if _KT_SHOULD.match(name) and name != "should":
        return _kt_word(name, file, node)
    full = _kt_path(head.children[0])
    if full is None:
        return None
    owner = full.rsplit(".", 1)[-1]
    if f"{full}.".startswith(_KT_TEST_PACKAGES):
        framework = True
    else:
        framework = file.bound.get(full, (file.wildcard and full in _KT_TEST_CLASSES, full))[0]
    matcher = owner in fots._JAVA_TEST_MATCHER_CLASSES or name in fots._JAVA_TEST_MATCHERS or name.startswith("any")
    return f"{owner}." if framework and not matcher else None


def _kt_test_declaration(fn, file: _KtTestFile) -> str | None:
    """A JUnit 3 case: an un-annotated no-argument `testX()` of a `TestCase` subclass (an annotated one is its annotation)."""
    name = next((_kt_name(c) for c in fn.children if c.type == "simple_identifier"), "")
    if fn.type != "function_declaration" or not re.match(r"test(?![a-z])", name):
        return None
    params = next((c for c in fn.children if c.type == "function_value_parameters"), None)
    if (params is not None and params.named_children) or not _kt_test_case_class(fn):
        return None
    annotations = (a for c in fn.children if c.type == "modifiers" for a in c.children if a.type == "annotation")
    return None if any(_kt_annotations(a, file) for a in annotations) else "testX()"


_CSHARP_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: an xUnit, NUnit or MSTest test or fixture attribute, a call on a framework "
        "assertion class (`Assert.`), a mock created (`new Mock<T>()`, `Mock.Of`, `Substitute.For`), or a Moq, NSubstitute, "
        "FluentAssertions or Shouldly word bound by its `using`, one site per chain (not `Debug.Assert` / `Trace.Assert` / "
        "`Contract.Assert`: safety's, corollary 1; not data-row attributes or argument matchers)"
    ),
    "test",
)
_CS_MSTEST = "Microsoft.VisualStudio.TestTools.UnitTesting"
_CS_TEST_NAMESPACES = ("Xunit", "NUnit.Framework", _CS_MSTEST)
_CS_TEST_ATTRIBUTES = _fs(
    "Fact",
    "Theory",  # xUnit (and NUnit's Theory)
    "Test",
    "TestCase",
    "TestCaseSource",
    "TestFixture",
    "SetUp",
    "TearDown",
    "OneTimeSetUp",
    "OneTimeTearDown",  # NUnit
    "TestMethod",
    "DataTestMethod",
    "TestClass",
    "TestInitialize",
    "TestCleanup",
    "ClassInitialize",
    "ClassCleanup",
    "AssemblyInitialize",
    "AssemblyCleanup",  # MSTest
)
_CS_ASSERT_CLASSES = _fs("Assert", "StringAssert", "CollectionAssert")
_CS_FACTORIES = {("Mock", "Of"): "Moq", ("Substitute", "For"): "NSubstitute"}
_CS_RECEIVED = _fs("Received", "DidNotReceive", "ReceivedWithAnyArgs", "DidNotReceiveWithAnyArgs")
_CS_SHOULDLY = re.compile(r"Should[A-Z]")
_CS_TEST_LINKS = _fs("invocation_expression", "object_creation_expression")


class _CsTestFile(NamedTuple):
    usings: frozenset[str]  # the namespaces the file imports
    aliases: dict[str, str]  # `using A = X.Y;`
    types: frozenset[str]  # the type names the file declares
    methods: frozenset[str]  # the method names the file declares


def _cs_test_file(root) -> _CsTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    usings: set[str] = set()
    aliases: dict[str, str] = {}
    types: set[str] = set()
    methods: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "using_directive":
            parts = node.named_children
            target = _text(parts[-1]).removeprefix("global::") if parts else ""
            if any(c.type == "=" for c in node.children):
                aliases[_text(parts[0])] = target
            elif not any(c.type == "static" for c in node.children):
                usings.add(target)
            continue
        if node.type in ("class_declaration", "struct_declaration", "record_declaration", "interface_declaration"):
            types.add(_text(node.child_by_field_name("name")))
        elif node.type in ("method_declaration", "local_function_statement"):
            methods.add(_text(node.child_by_field_name("name")))
        stack.extend(node.children)
    return _CsTestFile(frozenset(usings), aliases, frozenset(types), frozenset(methods))


def _cs_imports(file: _CsTestFile, namespace: str) -> bool:
    return any(u == namespace or u.startswith(f"{namespace}.") for u in (*file.usings, *file.aliases.values()))


def _cs_class(path: str, namespaces: tuple[str, ...], file: _CsTestFile) -> str | None:
    """The simple name of the class `path` names, when it can be a class of one of `namespaces`. A bare name is accepted with
    no `using` (the import may be a `global using` in another file) unless this file declares or aliases it itself."""
    head, dot, rest = path.removeprefix("global::").partition(".")
    path = file.aliases.get(head, head) + dot + rest
    namespace, _, name = path.rpartition(".")
    if namespace:
        return name if namespace in namespaces else None
    return None if name in file.types else name


def _cs_attribute(node, file: _CsTestFile) -> str | None:
    """`@Fact` for a framework test or fixture attribute, written bare, qualified or with its `Attribute` suffix."""
    path = _text(node.child_by_field_name("name")).split("<")[0].removesuffix("Attribute")
    name = _cs_class(path, _CS_TEST_NAMESPACES, file)
    if name is None or name not in _CS_TEST_ATTRIBUTES or f"{name}Attribute" in file.types:
        return None
    return f"@{name}"


def _cs_path(node) -> str | None:
    """`a.b.C` when `node` is a plain dotted name, else None (a receiver that is itself a call is an earlier link of a chain)."""
    if node is None:
        return None
    if node.type in ("identifier", "alias_qualified_name", "qualified_name"):
        return _text(node)
    if node.type != "member_access_expression":
        return None
    head = _cs_path(node.child_by_field_name("expression"))
    return f"{head}.{_cs_name(node.child_by_field_name('name'))}" if head else None


def _cs_name(node) -> str:
    """A member or type name without its type arguments."""
    return _text(node).split("<")[0] if node is not None else ""


def _cs_member(function) -> tuple[object, str]:
    """(receiver, member name) of an invocation's function: `a.B`, or `a?.B`."""
    if function.type == "member_access_expression":
        return function.child_by_field_name("expression"), _cs_name(function.child_by_field_name("name"))
    if function.type == "conditional_access_expression":
        binding = next((c for c in function.children if c.type == "member_binding_expression"), None)
        if binding is not None:
            return function.named_children[0], _cs_name(binding.child_by_field_name("name"))
    return None, ""


def _cs_lambda_argument(node) -> bool:
    args = node.child_by_field_name("arguments")
    return args is not None and any(
        c.type == "lambda_expression" for a in args.named_children for c in a.named_children
    )


def _cs_test_link(node, file: _CsTestFile) -> str | None:
    """The `test` token one link of a chain (an invocation or a `new`) would be a site of."""
    if node.type == "object_creation_expression":
        typ = node.child_by_field_name("type")
        text = _text(typ)
        if "<" not in text or _cs_class(text.split("<")[0], ("Moq",), file) != "Mock":
            return None
        return "new Mock"
    if node.type != "invocation_expression":
        return None
    receiver, name = _cs_member(node.child_by_field_name("function"))
    if receiver is None:
        return None
    path = _cs_path(receiver)
    if path is not None:
        if _cs_class(path, _CS_TEST_NAMESPACES, file) in _CS_ASSERT_CLASSES:
            return f"{_cs_class(path, _CS_TEST_NAMESPACES, file)}."
        for (owner, factory), namespace in _CS_FACTORIES.items():
            if name == factory and _cs_class(path, (namespace,), file) == owner:
                return f"{owner}.{factory}"
    if name.startswith(("Setup", "Verify")) and _cs_imports(file, "Moq") and _cs_lambda_argument(node):
        return name
    if name in file.methods:
        return None
    if name == "Should" and _cs_imports(file, "FluentAssertions"):
        return name
    if _CS_SHOULDLY.match(name) and _cs_imports(file, "Shouldly"):
        return name
    return name if name in _CS_RECEIVED and _cs_imports(file, "NSubstitute") else None


def _cs_test_call(node, file: _CsTestFile) -> str | None:
    """`_cs_test_link`, once per chain: a link whose receiver already holds a site is not a second one."""
    site = _cs_test_link(node, file)
    inner = node
    while site is not None:
        if inner.type == "invocation_expression":
            inner = _cs_member(inner.child_by_field_name("function"))[0]
        elif inner.type == "member_access_expression":
            inner = inner.child_by_field_name("expression")
        elif inner.type == "parenthesized_expression":
            inner = inner.named_children[0]
        else:
            break
        if inner is None:
            break
        if _cs_test_link(inner, file):
            return None
    return site


# The `test` family, Swift (docs/test_rule_contract.md): XCTest and Swift Testing.
_SWIFT_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a `@Test` / `@Suite` attribute, an XCTest case (`testX()`) or fixture "
        "(`setUp` / `tearDown`) method of a test class, an `XCT...` call, an expectation word of XCTest or Swift Testing "
        "bound by its import (`expectation`, `wait(for:)`, `fulfillment(of:)`, `measure`, `Issue.record`, `confirmation`), "
        "or `#expect` / `#require`, one site per call (not `assert` / `precondition`: safety's, corollary 1; not `XCTSkip`: "
        "test_skip's)"
    ),
    "test",
)
_SW_FIXTURES = _fs("setUp", "setUpWithError", "tearDown", "tearDownWithError")
_SW_MACROS = _fs("expect", "require")
_SW_XCTEST_WORDS = {  # word -> the first argument label it needs
    "expectation": None,
    "keyValueObservingExpectation": None,
    "waitForExpectations": None,
    "addTeardownBlock": None,
    "measure": None,
    "measureMetrics": None,
    "wait": "for",
    "fulfillment": "of",
}
_SW_TESTING_WORDS = _fs("confirmation", "withKnownIssue")
# XCTest's own `XCT...` names (XCTSkip is test_skip's). A framework built on XCTest names its own types `XCT...` too
# (XCTVapor's `XCTHTTPRequest`), so the prefix alone is not the vocabulary; `XCTAssert...` helpers are assertions.
_SW_XCT = re.compile(
    r"XCTAssert\w*|XCT(?:Fail|Unwrap|ExpectFailure|Context|Waiter|Attachment|MeasureOptions|Issue)"
    r"|XCTest(?:Case|Suite|Expectation|Observation|ObservationCenter)?"
    r"|XCT(?:KVO|NSNotification|NSPredicate|DarwinNotification)Expectation"
    r"|XCT(?:Clock|CPU|Memory|Storage|OSSignpost|ApplicationLaunch)Metric"
)
_SW_TEST_NAME = re.compile(r"(?:Tests?|TestCase)$")


class _SwTestFile(NamedTuple):
    imports: frozenset[str]  # the modules the file imports
    functions: frozenset[str]  # the function names the file declares
    types: frozenset[str]  # the type names the file declares (not the types it extends)
    test_types: frozenset[str]  # the declared types that are XCTest classes


def _sw_type(node) -> tuple[str, str]:
    """(keyword, name) of a `class_declaration`: the grammar uses it for classes, structs, enums, actors and extensions."""
    kind = next((c.type for c in node.children if not c.is_named), "")
    name = next((_text(c) for c in node.children if c.type in ("type_identifier", "user_type")), "")
    return kind, name


def _sw_extends_test_case(node) -> bool:
    return any(_text(c).split("<")[0].endswith("TestCase") for c in node.children if c.type == "inheritance_specifier")


def _sw_test_file(root) -> _SwTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    imports: set[str] = set()
    functions: set[str] = set()
    types: set[str] = set()
    test_types: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "import_declaration":
            imports.update(_text(c).split(".")[0] for c in node.children if c.type == "identifier")
            continue
        if node.type == "function_declaration":
            functions.add(_text(node.child_by_field_name("name")))
        elif node.type in ("class_declaration", "protocol_declaration"):
            kind, name = _sw_type(node)
            if kind != "extension":
                types.add(name)
            if _sw_extends_test_case(node):
                test_types.add(name)
        stack.extend(node.children)
    return _SwTestFile(frozenset(imports), frozenset(functions), frozenset(types), frozenset(test_types))


def _sw_in_test_class(node, file: _SwTestFile) -> bool:
    """`node` sits in an XCTest class, or an extension of one."""
    while node is not None:
        if node.type == "class_declaration":
            kind, name = _sw_type(node)
            if kind not in ("class", "extension"):
                return False
            if name in file.test_types or _sw_extends_test_case(node):
                return True
            return "XCTest" in file.imports and _SW_TEST_NAME.search(name) is not None
        node = node.parent
    return False


def _sw_attribute(node, file: _SwTestFile) -> str | None:
    name = next((_text(c) for c in node.children if c.type == "user_type"), "").removeprefix("Testing.")
    return f"@{name}" if name in ("Test", "Suite") and name not in file.types else None


def _sw_test_declaration(fn, file: _SwTestFile) -> str | None:
    """An XCTest case or fixture method. A `@Test` one is its attribute, not a second site."""
    if fn.type != "function_declaration" or not _sw_in_test_class(fn, file):
        return None
    modifiers = [c for c in fn.children if c.type == "modifiers"]
    if any(_sw_attribute(a, file) for m in modifiers for a in m.children if a.type == "attribute"):
        return None
    if _kids(fn, "parameter"):
        return None
    name = _text(fn.child_by_field_name("name"))
    if name in _SW_FIXTURES:
        return f"{name}()"
    static = any(w in ("static", "class") for m in modifiers for c in m.children for w in [_text(c)])
    returns = any(c.type == "->" for c in fn.children)
    return "testX()" if name.startswith("test") and not static and not returns else None


def _sw_path(node) -> str | None:
    """`a.b` when `node` is a plain dotted name, else None."""
    if node is None:
        return None
    if node.type in ("simple_identifier", "self_expression"):
        return _text(node)
    if node.type != "navigation_expression" or len(node.named_children) != 2:
        return None
    head = _sw_path(node.named_children[0])
    return f"{head}.{_text(node.named_children[1]).lstrip('.')}" if head else None


def _sw_first_label(call) -> str:
    for suffix in _kids(call, "call_suffix"):
        for args in _kids(suffix, "value_arguments"):
            for arg in _kids(args, "value_argument")[:1]:
                return next((_text(c) for c in arg.children if c.type == "value_argument_label"), "")
    return ""


def _sw_test_call(node, file: _SwTestFile) -> str | None:
    """The `test` token a call or a macro invocation is a site of."""
    head = next((c for c in node.named_children), None)
    if node.type == "macro_invocation":
        name = _text(head)
        return f"#{name}" if name in _SW_MACROS and name not in file.functions else None
    path = _sw_path(head)
    if path is None:
        return None
    parts = path.split(".")
    if parts[0] in ("XCTest", "Testing", "self") and len(parts) > 1:
        parts = parts[1:]
    root, name = parts[0], parts[-1]
    if _SW_XCT.fullmatch(root):
        if root in file.functions or root in file.types:
            return None
        return f"{root}." if len(parts) > 1 else root
    if parts == ["Issue", "record"]:
        return "Issue." if "Testing" in file.imports and "Issue" not in file.types else None
    if len(parts) != 1 or name in file.functions:
        return None
    if name in _SW_TESTING_WORDS:
        return name if "Testing" in file.imports else None
    if name not in _SW_XCTEST_WORDS or "XCTest" not in file.imports:
        return None
    label = _SW_XCTEST_WORDS[name]
    return name if label is None or _sw_first_label(node) == label else None


# #11125 (state_mutation): the in-place mutator names of each standard library's containers and atomic cells.
_KT_MUTATORS = frozenset(
    (
        "add",
        "addAll",
        "addFirst",
        "addLast",
        "remove",
        "removeAt",
        "removeAll",
        "removeFirst",
        "removeLast",
        "retainAll",
        "put",
        "putAll",
        "set",
        "clear",
        "sort",
        "sortBy",
        "sortByDescending",
        "sortDescending",
        "reverse",
        "shuffle",
        "push",
        "pop",
        "compareAndSet",
        "getAndSet",
        "incrementAndGet",
        "decrementAndGet",
        "getAndIncrement",
        "getAndAdd",
        "addAndGet",
        "update",
        "offer",
        "poll",
    )
)
_SW_MUTATORS = frozenset(
    (
        "append",
        "insert",
        "remove",
        "removeAll",
        "removeLast",
        "removeFirst",
        "removeSubrange",
        "popLast",
        "popFirst",
        "toggle",
        "updateValue",
        "swapAt",
        "sort",
        "reverse",
        "shuffle",
        "formUnion",
        "formIntersection",
        "subtract",
    )
)
_SC_MUTATORS = frozenset(
    (
        "update",
        "append",
        "addOne",
        "addAll",
        "prepend",
        "remove",
        "clear",
        "put",
        "getAndSet",
        "compareAndSet",
        "incrementAndGet",
        "decrementAndGet",
        "set",
        "subtractOne",
        "enqueue",
        "dequeue",
        "push",
        "pop",
        "sortInPlace",
        "filterInPlace",
        "mapInPlace",
    )
)
_JVM_COMPARISONS = frozenset(("==", "!=", "<=", ">=", "===", "!==", "~="))


def _jvm_mutation_sites(lang: str, node) -> list[str]:
    """An assignment (not a declaration, a named argument or a `_` discard), `++` / `--`, or an in-place mutator call."""
    t = node.type
    if lang == "kotlin":
        if t == "assignment":
            return ["="]
        if t in ("postfix_expression", "prefix_expression"):
            return ["++"] if any(c.type in ("++", "--") for c in node.children) else []
        if t == "call_expression" and node.children and node.children[0].type == "navigation_expression":
            suffix = node.children[0].children[-1]
            name = _text(suffix).lstrip("?.")
            return [name] if name in _KT_MUTATORS else []
        return []
    if lang == "swift":
        if t == "assignment":
            return [] if _text(node.children[0]).strip() == "_" else ["="]
        if t == "infix_expression":
            op = next((c for c in node.children if c.type == "custom_operator"), None)
            text = _text(op)
            return [text] if text.endswith("=") and text[0] != "=" and text not in _JVM_COMPARISONS else []
        if t == "call_expression" and node.children:
            called = node.children[0]
            if called.type == "navigation_expression":
                name = _text(called.children[-1]).lstrip("?.!")
                return [name] if name in _SW_MUTATORS else []
            return ["swap"] if called.type == "simple_identifier" and _text(called) == "swap" else []
        return []
    if t == "assignment_expression":
        parent = node.parent
        # `f(name = 1)` names an argument.
        return [] if parent is not None and parent.type == "arguments" else ["="]
    if t == "infix_expression":
        text = _text(node.child_by_field_name("operator"))
        return [text] if text.endswith("=") and text[0] != "=" and text not in _JVM_COMPARISONS else []
    if t == "call_expression":
        called = node.child_by_field_name("function")
        if called is not None and called.type == "field_expression":
            name = _text(called.child_by_field_name("field"))
            return [name] if name in _SC_MUTATORS else []
    return []


class OracleA(TreeSitterOracle):
    def __init__(self, spec: SpecA) -> None:
        super().__init__(spec)
        self.spec: SpecA = spec
        if spec.lang == "kotlin":
            self.families += (fots.Family(*_KOTLIN_TEST_FAMILY),)
        if spec.lang == "csharp":
            self.families += (fots.Family(*_CSHARP_TEST_FAMILY),)
        if spec.lang in ("kotlin", "csharp"):
            shared = (fots._CAST_FAMILY, fots._GENERIC_FAMILY, fots._SAFETY_FAMILY)
            self.families += tuple(fots.Family(*row) for row in shared)
        if spec.lang == "csharp":
            rows = (fots._FREEZE_FAMILY, fots._POINTER_FAMILY, fots._MUTATION_FAMILY, fots._ENCAPSULATION_FAMILY)
            self.families += tuple(fots.Family(*row) for row in rows)
        if spec.lang in ("kotlin", "scala"):
            self.families += (fots.Family(*fots._FREEZE_FAMILY),)
        if spec.lang == "swift":
            self.families += (fots.Family(*_SWIFT_TEST_FAMILY), fots.Family(*fots._POINTER_FAMILY))
        if spec.lang in ("kotlin", "swift", "scala"):
            self.families += (fots.Family(*fots._MUTATION_FAMILY),)
        self._sw_file: tuple[bytes, _SwTestFile] | None = None  # likewise for Swift
        self._cs_file: tuple[bytes, _CsTestFile] | None = None  # likewise for C#
        self._kt_file: tuple[bytes, _KtTestFile] | None = None  # the last file read, by its bytes

    def _kt_context(self, node) -> _KtTestFile:
        while node.parent is not None:
            node = node.parent
        if self._kt_file is None or self._kt_file[0] != node.text:
            self._kt_file = (node.text, _kt_test_file(node))
        return self._kt_file[1]

    def _cs_context(self, node) -> _CsTestFile:
        while node.parent is not None:
            node = node.parent
        if self._cs_file is None or self._cs_file[0] != node.text:
            self._cs_file = (node.text, _cs_test_file(node))
        return self._cs_file[1]

    def _sw_context(self, node) -> _SwTestFile:
        while node.parent is not None:
            node = node.parent
        if self._sw_file is None or self._sw_file[0] != node.text:
            self._sw_file = (node.text, _sw_test_file(node))
        return self._sw_file[1]

    # ---- names ----------------------------------------------------------------------------------------------
    def _name_node(self, node):
        if self.spec.lang == "kotlin":
            return next((c for c in node.children if c.type == "simple_identifier"), None)
        return node.child_by_field_name("name")

    def _names(self, node) -> list[str]:
        """The names a scan may give the function: its identifier, plus the scan's own spellings (Swift `init?`, Kotlin backticked test names read as `fun`)."""
        t = node.type
        if t == "anonymous_initializer":
            return ["init"]
        if t == "subscript_declaration":
            return ["subscript"]
        if t == "secondary_constructor":
            return ["constructor"]
        nm = self._name_node(node)
        name = _text(nm)
        if not name:
            return []
        out = [name]
        if t == "init_declaration" and any(c.type == "?" for c in node.children):
            out.append(name + "?")
        if self.spec.lang == "kotlin" and name.startswith("`"):
            out.append("fun")
        return out

    # ---- index ----------------------------------------------------------------------------------------------
    def index(self, text: str) -> dict:
        """{(name, line): Fn}. A function is reachable by its first line, its name line, and every annotation / doc-comment
        line directly above it (a scan may key a decorated or documented function by its first such line)."""
        if self._parser is None:
            self._parser = fots.get_parser(self.spec.ts_name)
        root = self._parser.parse(text.encode("utf-8", "surrogateescape")).root_node
        lines = text.split("\n")
        index: dict = {}
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in self.spec.func_types:
                row = node.start_point[0]
                fn = Fn(node, self._doc_above(lines, row))
                nm = self._name_node(node)
                for name in self._names(node):
                    index.setdefault((name, row + 1), fn)
                    if nm is not None:
                        index.setdefault((name, nm.start_point[0] + 1), fn)
                    for c in node.children:
                        if c.type in ("modifiers", "attribute_list", "annotation", "attribute"):
                            index.setdefault((name, c.start_point[0] + 1), fn)
                    r = row - 1
                    while r >= 0 and _ABOVE.match(lines[r]):  # comment / annotation lines directly above
                        index.setdefault((name, r + 1), fn)
                        r -= 1
            stack.extend(node.children)
        return index

    def _doc_above(self, lines: list[str], row: int) -> bool:
        """Structured documentation directly above the function: `///` lines (C#, Swift) or a `/** ... */` block; plain comments do not count."""
        r = row - 1
        if r < 0:
            return False
        ln = lines[r].strip()
        if self.spec.lang in ("csharp", "swift") and ln.startswith("///"):
            return True
        if ln.endswith("*/"):
            while r >= 0 and "/*" not in lines[r]:
                r -= 1
            return r >= 0 and lines[r].lstrip().startswith("/**")
        return False

    # ---- per-language pieces --------------------------------------------------------------------------------
    def _params(self, fn) -> int:
        lang = self.spec.lang
        if lang == "swift":
            return len(_kids(fn, "parameter"))
        if lang == "scala":
            return sum(len(_kids(p, "parameter")) for p in fn.children_by_field_name("parameters"))
        if lang == "kotlin":
            fvp = next((c for c in fn.children if c.type == "function_value_parameters"), None)
            return len(_kids(fvp, "parameter")) if fvp is not None else 0
        if lang == "csharp":
            pl = fn.child_by_field_name("parameters")
            if pl is None:
                return 0
            n = len(_kids(pl, "parameter"))
            # grammar quirk: `params T[] x` parses as loose type/name children of the list rather than a `parameter`
            n += sum(
                1 for c in pl.children if c.type == "identifier" and pl.field_name_for_child(_idx(pl, c)) == "name"
            )
            return n
        return 0

    def _decorators(self, fn) -> list[str]:
        out: list[str] = []
        t = self.spec.attr_types
        for c in fn.children:
            if c.type in ("attribute_list", "modifiers"):
                out.extend(_text(a).split("(")[0] for a in c.children if a.type in t)
            elif c.type in t:
                out.append(_text(c).split("(")[0])
            elif c.type == "parameter_list" and self.spec.lang == "csharp":
                # #8863: a C# parameter attribute (`[NotNull] ref T x`) is a metadata attribute on the declaration it precedes
                for prm in c.children:
                    for al in prm.children:
                        if al.type == "attribute_list":
                            out.extend(_text(a).split("(")[0] for a in al.children if a.type in t)
        return out

    def _documented(self, fn) -> bool:
        prev = fn.prev_sibling
        if prev is None or "comment" not in prev.type or prev.end_point[0] < fn.start_point[0] - 1:
            return False
        return _text(prev).lstrip().startswith(self.spec.doc_prefixes)

    def _callee(self, node) -> str:
        lang, t = self.spec.lang, node.type
        if lang == "csharp":
            if t == "invocation_expression":
                return _clean(_text(node.child_by_field_name("function")))
            if t == "member_access_expression":
                return _clean(_text(node))
            return _clean(_text(node.child_by_field_name("type")))
        if lang == "scala":
            if t == "call_expression":
                return _clean(_text(node.child_by_field_name("function")))
            if t == "field_expression":
                return _clean(_text(node))
            return _clean(_text(next((c for c in node.children if c.is_named), None)))  # instance_expression
        if t == "navigation_expression":
            return _clean(_text(node))
        first = node.children[0] if node.children else None  # kotlin / swift call_expression
        return _clean(_text(first))

    def _operator(self, node, add) -> None:
        spec, t = self.spec, node.type
        lang = spec.lang
        if t in spec.binary_types:
            op = _op(spec, node)
            if lang == "swift" and t == "infix_expression":
                if op in spec.compound_bit_ops:
                    add("bitwise", op)
                return
            if op in spec.short_ops:
                add("short_circuit", op)
            elif op in spec.branch_ops:
                add("branch", op)
            elif op in spec.bit_ops or op in spec.compound_bit_ops:
                add("bitwise", op)
        elif t in spec.unary_types:
            first = node.children[0] if node.children else None
            if (first is not None and first.type == "~") or (
                lang == "swift" and _text(node.child_by_field_name("operation")) == "~"
            ):
                add("bitwise", "~")
        elif lang == "kotlin" and t == "infix_expression" and node.named_child_count == 3:
            mid = node.named_children[1]
            if mid.type == "simple_identifier" and _text(mid) in spec.bit_idents:
                add("bitwise", _text(mid))

    def count(self, fn):
        doc = fn.doc if isinstance(fn, Fn) else self._documented(fn)
        fn = fn.node if isinstance(fn, Fn) else fn
        spec = self.spec
        lang = spec.lang
        n: collections.Counter[str] = collections.Counter()
        tokens: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

        def add(key: str, tok: str | None = None) -> None:
            n[key] += 1
            if tok:
                tokens[key][tok] += 1

        kt_file = self._kt_context(fn) if lang == "kotlin" else None
        cs_file = self._cs_context(fn) if lang == "csharp" else None
        sw_file = self._sw_context(fn) if lang == "swift" else None
        if kt_file is not None:
            declared = _kt_test_declaration(fn, kt_file)
            if declared:
                add("test", declared)
        if sw_file is not None:
            declared = _sw_test_declaration(fn, sw_file)
            if declared:
                add("test", declared)

        row0, col0 = fn.start_point
        stack = list(fn.children)
        while stack:
            node = stack.pop()
            if lang == "scala" and node.is_named and node.start_point[0] > row0 and node.start_point[1] <= col0:
                continue  # scala-3 grammar quirk: an indented_block swallows the following sibling definitions; they are not this body
            stack.extend(node.children)
            if not node.is_named:
                continue
            t = node.type
            if lang in ("kotlin", "csharp"):
                cast = fots._cast_site(lang, node)
                if cast:
                    add("cast", cast)
                listed = fots._generic_site(node)
                if listed:
                    add("generics", listed)
                for token in fots._safety_sites(lang, node):
                    add("safety", token)
            if lang in ("csharp", "kotlin", "scala"):
                for token in fots._freeze_sites(lang, node):
                    add("freeze", token)
            if lang in ("csharp", "kotlin", "scala", "swift"):
                for token in fots._pointer_sites(lang, node):
                    add("pointer", token)
            if lang == "csharp":
                for token in fots._mutation_sites(lang, node):
                    add("mutation", token)
            if lang in ("csharp", "kotlin", "swift", "scala"):
                for token in fots._encapsulation_sites(lang, node):
                    add("encapsulation", token)
            if lang in ("kotlin", "swift", "scala"):
                for token in _jvm_mutation_sites(lang, node):
                    add("mutation", token)
            if (
                lang == "scala"
                and t == "wildcard"
                and node.parent is not None
                and node.parent.type in _SC_PLACEHOLDER_PARENTS
            ):
                add("closures", "placeholder")  # `_ + 1`, `_.name`, `f(_, 2)`: an anonymous function without `=>`
            if t in spec.branch_types:
                bad = spec.skip_in.get(t)
                if not (bad and _under(node, bad)):
                    add("branch", t)
            if t in ("conjunction_expression", "disjunction_expression"):  # kotlin / swift boolean operators
                add("short_circuit", t)
            self._operator(node, add)
            if t in spec.closure_types:
                add("closures", t)
            elif (
                lang == "scala"
                and t == "case_block"
                and node.parent is not None
                and node.parent.type not in ("match_expression", "catch_clause")
            ):
                add("closures", "case-block")  # `{ case ... }` is a pattern-matching function literal
            if t in spec.throw_types:
                add("bailout", "throw")
            if (
                lang == "swift"
                and t == "control_transfer_statement"
                and any(c.type == "throw_keyword" for c in node.children)
            ):
                add("bailout", "throw")
            if lang == "kotlin" and t == "jump_expression" and any(c.type == "throw" for c in node.children):
                add("bailout", "throw")
            if kt_file is not None:
                if t == "annotation":
                    for site in _kt_annotations(node, kt_file):
                        add("test", site)
                elif t in ("call_expression", "infix_expression"):
                    called = _kt_test_call(node, kt_file)
                    if called:
                        add("test", called)
            if cs_file is not None:
                if t == "attribute":
                    site = _cs_attribute(node, cs_file)
                else:
                    site = _cs_test_call(node, cs_file) if t in _CS_TEST_LINKS else None
                if site:
                    add("test", site)
            if sw_file is not None:
                if t == "attribute":
                    site = _sw_attribute(node, sw_file)
                else:
                    site = _sw_test_call(node, sw_file) if t in ("call_expression", "macro_invocation") else None
                if site:
                    add("test", site)
            if t in spec.regex_node_types:
                add("regex", "regex-literal")
            if lang == "scala" and t == "identifier" and _text(node) in spec.bailout_idents:
                add("bailout", "???")
            if lang == "scala" and t == "operator_identifier" and _text(node) in spec.bailout_idents:
                add("bailout", "???")
            if t in spec.call_types and not _is_callee(node):
                full = self._callee(node)
                for key, pats in spec.calls.items():
                    hit = _match(full, pats)
                    if hit:
                        add(key, hit)
                self._special_call(node, full, add)
            self._special_node(node, add)
        n["args"] = self._params(fn)
        deco = self._decorators(fn)
        if deco:
            n["decorators"] = len(deco)
            for d in deco:
                tokens["decorators"][d] += 1
        n["doc"] = 1 if doc else 0
        return n, tokens

    def _special_call(self, node, full: str, add) -> None:
        lang = self.spec.lang
        if lang == "kotlin" and full.endswith(".inv"):
            add("bitwise", "inv")
        if lang == "swift" and full in ("Data", "String"):
            labels = [_text(x) for x in node.children[1:] for x in _walk_types(x, "value_argument_label")]
            if any(lb in ("contentsOf", "contentsOfFile") for lb in labels):
                add("io", "contentsOf")
        if (
            lang == "swift"
            and full.endswith((".range", ".replacingOccurrences"))
            and "regularExpression" in _text(node)
        ):
            add("regex", "regularExpression")  # NSString/String options: [.regularExpression] runs the pattern (#9341)

    def _special_node(self, node, add) -> None:
        lang, t = self.spec.lang, node.type
        if lang == "kotlin" and t == "navigation_expression" and node.child_count >= 2:
            tgt, suf = node.children[0], node.children[-1]
            if (
                tgt.type in ("integer_literal", "real_literal")
                and suf.type == "navigation_suffix"
                and _text(suf).lstrip(".") in self.spec.duration_units
            ):
                add("time", "duration-literal")
        if lang == "scala" and t == "field_expression":
            val, fld = node.child_by_field_name("value"), node.child_by_field_name("field")
            if val is not None and fld is not None:
                if val.type in ("integer_literal", "floating_point_literal") and _text(fld) in self.spec.duration_units:
                    add("time", "duration-literal")
                if _text(fld) == "r" and val.type in ("string", "interpolated_string_expression"):
                    add("regex", ".r")


_ABOVE = re.compile(r"^\s*(//|/\*|\*|@|\[)")


class Fn:
    """What index() returns: the function node plus facts that need the source text."""

    def __init__(self, node, doc: bool) -> None:
        self.node = node
        self.doc = doc


_SC_PLACEHOLDER_PARENTS = frozenset(
    {"field_expression", "infix_expression", "arguments", "prefix_expression", "postfix_expression"}
)


def _is_callee(node) -> bool:
    """A member / navigation node that is the function part of a call: the call node is tested instead, so a call is counted once."""
    p = node.parent
    if p is None or node.type not in ("member_access_expression", "field_expression", "navigation_expression"):
        return False
    # callee of a call, or the receiver of a longer chain: only the outermost chain is tested
    return bool(
        p.children
        and p.children[0].id == node.id
        and (p.type in ("invocation_expression", "call_expression") or p.type == node.type)
    )


def _idx(parent, child) -> int:
    for i in range(parent.child_count):
        if parent.children[i].id == child.id:
            return i
    return -1


def _under(node, typ: str) -> bool:
    """True when the node's block-level parent (case_clause -> case_block) is `typ`: a catch arm, not a case nested somewhere inside a handler."""
    p = node.parent
    return p is not None and p.parent is not None and p.parent.type == typ


def _walk_types(node, typ):
    st = [node]
    while st:
        x = st.pop()
        if x.type == typ:
            yield x
        st.extend(x.children)


def _fsharp_name(node):
    """`let f x = ...` or `member this.M(...) = ...`; `let v = 1` is a value."""
    if node.type == "function_or_value_defn":
        return focs._child(focs._child(node, "function_declaration_left"), "identifier")
    held = focs._child(node, "property_or_ident")
    return held.named_children[-1] if held is not None and held.named_children else None


# `pointers` (#11125); crystal and fsharp also read `state_mutation` and `def_encapsulation`
# the in-place methods of the .NET mutable collections; F#'s own `Map` / `Set` return a new value under the same names
_FSHARP_MUTATORS = frozenset(
    "Add AddRange Remove RemoveAt RemoveAll Insert Clear Push Pop Enqueue Dequeue TryAdd TryRemove Sort".split()
)


# the .NET static methods that write their argument; they are calls of the class, so a discarded result is not asked
_FSHARP_STATIC_WRITES = {
    "Array": frozenset(
        "Sort Reverse Clear Fill Copy Resize fill blit set sortInPlace sortInPlaceBy sortInPlaceWith".split()
    ),
    "Buffer": frozenset(("BlockCopy", "MemoryCopy")),
    "Interlocked": frozenset("Increment Decrement Add Exchange CompareExchange And Or".split()),
}


def _fsharp_mutation(node):
    """A `<-` store, a `:=` cell write, `incr` / `decr`, a .NET static write, or a mutator method whose result is thrown away."""
    if node.type == "mutate_expression":
        return "<-"
    if node.type == "infix_op":
        return ":=" if focs._text(node) == ":=" else None
    if node.type != "application_expression" or not node.named_children:
        return None
    words = focs._text(node.named_children[0]).split(".")
    if len(words) == 1:
        return words[0] if words[0] in ("incr", "decr") else None
    if words[-1] in _FSHARP_STATIC_WRITES.get(words[-2], ()):
        return words[-1]
    return words[-1] if words[-1] in _FSHARP_MUTATORS and _discarded(node) else None


def _discarded(node) -> bool:
    """A statement followed by another, or `... |> ignore`: a call that returns a new value is kept instead."""
    parent = node.parent
    if parent.type == "sequential_expression":
        return parent.named_children[-1] != node
    last = parent.named_children[-1]
    return parent.type == "infix_expression" and last != node and focs._text(last) == "ignore"


def _fsharp_hidden(node):
    """A `private` / `internal` access modifier; a member's stands beside the definition, not inside it."""
    if node.type == "method_or_prop_defn":
        node = focs._child(node.parent, "access_modifier")
    if node is None or node.type != "access_modifier":
        return None
    word = focs._text(node)
    return word if word in ("private", "internal") else None


_POINTER_ONLY = {
    "fsharp": focs._FreezeReading(
        "fsharp",
        (".fs", ".fsx"),
        ("function_or_value_defn", "method_or_prop_defn"),
        _fsharp_name,
        mutation=_fsharp_mutation,
        pointers=True,
        hidden=_fsharp_hidden,
    ),
    "crystal": focs._FreezeReading(
        "crystal",
        (".cr",),
        ("method_def",),
        lambda node: focs._child(node, "identifier"),
        mutation=focs._crystal_mutation,
        pointers=True,
        hidden=focs._crystal_hidden,
    ),
}


def register() -> None:
    """Add the four languages, and the partial F# and Crystal readings, to family_oracle_ts (idempotent)."""
    for lang, spec in SPECS.items():
        fots.SPECS[lang] = spec
        fots._ORACLES[lang] = OracleA(spec)
    for lang, reading in _POINTER_ONLY.items():
        spec = Spec(
            reading.ts_name,
            reading.exts,
            _fs(*reading.functions),
            _fs(),
            _fs(),
            _fs(),
            _fs(),
            {},
            skip_families=_fs(*(f[0] for f in fots._COMMON_FAMILIES)),
        )
        fots.SPECS[lang] = spec
        fots._ORACLES[lang] = focs.FreezeOracle(spec, reading)
