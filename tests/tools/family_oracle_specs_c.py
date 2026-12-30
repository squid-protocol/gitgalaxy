"""Tree-sitter oracle spec for C++ (grammar: cpp), batch C of the keyword-family validity tool (#8863).

Import after `family_oracle_ts` is on sys.path; `register()` adds `cpp` to `family_oracle_ts.SPECS` and installs `CppOracle`. The base
`TreeSitterOracle` reads C++ names and parameters like C (see `family_oracle_ts._name` / `_params`); what it cannot say is that
`std::cout << x` is a stream write and not a left shift, so `CppOracle.count` re-reads every `<<` / `>>` chain whose leftmost operand is a
standard stream: it is one `print` (or an input read, `io`, for `cin >>`) and no `bitwise`. A `catch` is a handler, not a branch (the
`branch` contract), so it is absent from the branch set. Callee lists are the author's reading of gitgalaxy/standards/signal_contracts.py.
Pattern syntax is `family_oracle_ts._matches`: a bare name matches the last segment, `a::b` the exact or suffixed qualified name.
"""

from __future__ import annotations

import collections
import re
from typing import Any, NamedTuple

import family_oracle_ts as fts
from family_oracle_ts import Spec, TreeSitterOracle, _fs, _text

_CPP_CALLS = {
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
        "std::print",
        "std::println",
    ),
    "sleep": ("sleep", "usleep", "nanosleep", "Sleep", "sleep_for", "sleep_until"),
    "regex": (
        "regcomp",
        "regexec",
        "std::regex_match",
        "std::regex_search",
        "std::regex_replace",
    ),
    "time": (
        "time",
        "clock",
        "gettimeofday",
        "clock_gettime",
        "localtime",
        "gmtime",
        "strftime",
        "difftime",
        "mktime",
        "std::chrono::system_clock::now",
        "std::chrono::steady_clock::now",
        "std::chrono::high_resolution_clock::now",
    ),
    "io": (
        "fopen",
        "fread",
        "fwrite",
        "fclose",
        "open",
        "read",
        "write",
        "close",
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
        "std::getline",
    ),
    "bailout": ("exit", "abort", "_exit", "_Exit", "quick_exit", "std::terminate", "std::exit", "std::abort"),
}

_CTOR_IO = frozenset({"std::ifstream", "std::ofstream", "std::fstream"})
_CTOR_REGEX = frozenset({"std::regex", "std::basic_regex"})
_OUT_STREAMS = frozenset({"cout", "cerr", "clog"})
_IN_STREAMS = frozenset({"cin"})

CPP = Spec(
    "cpp",
    (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"),
    _fs("function_definition"),
    _fs("lambda_expression"),
    _fs(
        "if_statement",
        "for_statement",
        "for_range_loop",
        "while_statement",
        "do_statement",
        "case_statement",
        "conditional_expression",
    ),
    _fs("throw_statement"),
    _fs("call_expression"),
    _CPP_CALLS,
    skip_families=_fs("struct_closures"),
)


def _leftmost(node):
    while node is not None and node.type == "binary_expression":
        node = node.child_by_field_name("left")
    return node


def _stream_kind(node) -> str | None:
    """`out` / `in` when `node` is a `<<` / `>>` chain that starts at a standard stream, else None."""
    if node.type != "binary_expression":
        return None
    op = _text(node.child_by_field_name("operator"))
    if op not in ("<<", ">>"):
        return None
    base = _text(_leftmost(node)).replace("std::", "").strip()
    if op == "<<" and base in _OUT_STREAMS:
        return "out"
    if op == ">>" and base in _IN_STREAMS:
        return "in"
    return None


_STRING_NODES = frozenset({"string_literal", "raw_string_literal", "concatenated_string"})
# Socket verbs: a free or global-scope call is a socket call, `signal.connect(...)` / `Object::connect(...)` / `fn.bind(...)` /
# `std::bind` are not (#9335, the `io` contract: data moves between the program and a system outside its runtime).
_SOCKET_VERBS = frozenset({"connect", "bind", "accept", "listen", "send", "recv"})


def _is_insertion(node) -> bool:
    """True for a `<<` link of a chain that holds a string literal: a literal cannot be shifted, so the chain is a stream insertion
    (`LOG(L"x " << n)`, `s << "a" << b`), not the shift `bitwise_ops` counts (#9335)."""
    if node.type != "binary_expression" or _text(node.child_by_field_name("operator")) != "<<":
        return False
    root = node
    while root.parent is not None and root.parent.type == "binary_expression":
        up = root.parent
        if _text(up.child_by_field_name("operator")) != "<<" or up.child_by_field_name("left") != root:
            break
        root = up
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur.type in _STRING_NODES:
            return True
        if cur.type == "binary_expression" and _text(cur.child_by_field_name("operator")) == "<<":
            stack.extend((cur.child_by_field_name("left"), cur.child_by_field_name("right")))
    return False


def _is_cast_address(node) -> bool:
    """`(WPARAM)&func`: tree-sitter reads a C cast of an address-of as a binary `&` whose left is a parenthesised bare type name."""
    if node.type != "binary_expression" or _text(node.child_by_field_name("operator")) != "&":
        return False
    left = node.child_by_field_name("left")
    if left is None or left.type != "parenthesized_expression" or left.named_child_count != 1:
        return False
    inner = left.named_children[0]
    return inner.type in ("identifier", "type_identifier", "qualified_identifier") and _text(inner)[:1].isupper()


def _io_miscount(node) -> str | None:
    """The io callee the base reading matched that the contract does not mean: a member call (`.write`, `->open`), a qualified
    socket verb (`Object::connect`) or `std::bind`; None when the call stays io."""
    full = "".join(_text(node.child_by_field_name("function")).split())
    hit = fts._matches(full, _CPP_CALLS["io"])
    if hit is None:
        return None
    if "." in full or "->" in full:
        return hit
    if hit in _SOCKET_VERBS and "::" in full.lstrip(":"):
        return hit
    return hit if full == "std::bind" else None


def _extra_params(fn) -> int:
    """Parameters the base C reading misses: defaulted (`int b = 1`), pack (`Args... a`) and a bare C-style `...`."""
    d = fn.child_by_field_name("declarator")
    while d is not None and d.type != "function_declarator":
        d = fts._inner(d)
    params = d.child_by_field_name("parameters") if d is not None else None
    if params is None:
        return 0
    return sum(
        1
        for c in params.children
        if c.type in ("optional_parameter_declaration", "variadic_parameter_declaration", "...")
    )


def _declared_type(node) -> str:
    """`std::ifstream in("x")` is a declaration, not a call: read the type it constructs."""
    if node.type != "declaration":
        return ""
    return "".join(_text(node.child_by_field_name("type")).split())


# The `test` family (docs/test_rule_contract.md): GoogleTest / GoogleMock, Catch2, doctest, Boost.Test, CppUnit, CUnit, LibTest.
_CPP_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a `TEST` / `TEST_F` / `TEST_P` / `TYPED_TEST` / `TEST_CASE` / "
        "`BOOST_..._TEST_CASE` declaration, a `SetUp` / `TearDown` of a `testing::Test` class, a GoogleTest, Boost.Test, "
        "CppUnit or CUnit assertion macro, an `EXPECT_*` / `ASSERT_*` helper of a test file, `CHECK` / `REQUIRE` / `SECTION` under a Catch2 or doctest include, `EXPECT` "
        "under a LibTest include, a mock (`MOCK_METHOD`, `EXPECT_CALL`, `ON_CALL`) or a statement naming `testing::`, one "
        "site per call (not `assert` / `static_assert`: safety's, corollary 1; not a framework name the file itself redefines)"
    ),
    "test",
)
_TEST_MACRO = re.compile(
    r"TEST(?:_F|_P|_CASE(?:_METHOD)?|_METHOD)?|TYPED_TEST(?:_P)?|(?:TEMPLATE|DOCTEST)_\w*TEST_CASE\w*"
    r"|BOOST_(?:\w+_)?TEST_CASE(?:_TEMPLATE)?"
)
_TEST_ASSERT = re.compile(
    r"(?:EXPECT|ASSERT)_(?:TRUE|FALSE|EQ|NE|LT|LE|GT|GE|STREQ|STRNE|STRCASEEQ|STRCASENE|FLOAT_EQ|DOUBLE_EQ|NEAR|THAT"
    r"|THROW|NO_THROW|ANY_THROW|DEATH|DEATH_IF_SUPPORTED|DEBUG_DEATH|EXIT|FATAL_FAILURE|NONFATAL_FAILURE|NO_FATAL_FAILURE"
    r"|PRED[1-5]|PRED_FORMAT[1-5]|HRESULT_SUCCEEDED|HRESULT_FAILED)|ADD_FAILURE(?:_AT)?"
    r"|BOOST_(?:WARN|CHECK|REQUIRE|TEST)(?:_\w+)?|CPPUNIT_(?:ASSERT\w*|FAIL)|CU_(?:ASSERT|PASS|FAIL)\w*"
    r"|EXPECT_CALL|ON_CALL|MOCK_(?:CONST_)?METHOD\w*"
)
_HELPER_ASSERT = re.compile(r"(?:EXPECT|ASSERT)_[A-Z0-9_]+")
_CATCH_WORDS = re.compile(r"(?:CHECK|REQUIRE)(?:_(?:FALSE|THAT|NOTHROW|THROWS\w*|UNARY\w*|EQ|NE|LT|LE|GT|GE))?|SECTION")
_LIBTEST_WORDS = re.compile(r"EXPECT(?:_\w+)?|BENCHMARK_CASE|TRY_OR_FAIL|FAIL")
_GTEST_BARE = frozenset({"FAIL", "SUCCEED"})
_CATCH_INCLUDE = re.compile(r"(?:^|/)(?:catch2?(?:/|\.h|_)|doctest)")
_TEST_INCLUDE = re.compile(r"(?:^|/)(?:gtest|gmock|googletest|LibTest|boost/test|cppunit|CUnit)(?:/|\.h)")
_GTEST_BASE = re.compile(r"\btesting::\w*Test\w*")
_FIXTURES = frozenset({"SetUp", "TearDown", "SetUpTestSuite", "TearDownTestSuite", "SetUpTestCase", "TearDownTestCase"})


class _CppTestFile(NamedTuple):
    catch: bool  # includes Catch2 or doctest
    libtest: bool  # includes SerenityOS LibTest
    tested: bool  # includes a test framework or declares a test
    defined: frozenset[str]  # the macro names the file #defines
    test_classes: frozenset[str]  # the classes that derive from a `testing::...Test...`, directly or in this file


def _cpp_test_file(root) -> _CppTestFile:
    """What the file under `root` includes and declares, as far as a `test` site depends on it."""
    includes: list[str] = []
    defined: set[str] = set()
    bases: dict[str, str] = {}
    declares = False
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type == "preproc_include":
            includes.append(_text(node.child_by_field_name("path")).strip('<>"'))
        elif node.type in ("preproc_def", "preproc_function_def"):
            defined.add(_text(node.child_by_field_name("name")))
        elif node.type in ("class_specifier", "struct_specifier"):
            clause = next((c for c in node.children if c.type == "base_class_clause"), None)
            if clause is not None:
                bases[_text(node.child_by_field_name("name"))] = _text(clause)
        elif node.type == "function_definition":
            declares = declares or _TEST_MACRO.fullmatch(fts._name(CPP, node)) is not None
    classes = {name for name, clause in bases.items() if _GTEST_BASE.search(clause)}
    for _ in bases:
        classes |= {n for n, clause in bases.items() if classes & set(re.findall(r"\w+", clause))}
    catch = any(_CATCH_INCLUDE.search(i) for i in includes)
    return _CppTestFile(
        catch,
        any(i.startswith("LibTest/") for i in includes),
        declares or catch or any(_TEST_INCLUDE.search(i) for i in includes),
        frozenset(defined),
        frozenset(classes),
    )


def _cpp_test_declaration(fn, file: _CppTestFile) -> str | None:
    """A test-case macro that opens a body, or a fixture method of a test class."""
    if fn.type != "function_definition":
        return None
    name = fts._name(CPP, fn)
    if _TEST_MACRO.fullmatch(name) and name not in file.defined:
        return name
    owner, _, method = name.rpartition("::")
    if method not in _FIXTURES:
        return None
    if not owner:
        up = fn.parent
        while up is not None and up.type not in ("class_specifier", "struct_specifier"):
            up = up.parent
        owner = _text(up.child_by_field_name("name")) if up is not None else ""
    return f"{method}()" if owner.split("::")[-1] in file.test_classes else None


def _cpp_test_call(node, file: _CppTestFile) -> str | None:
    """The `test` token a call is a site of."""
    name = _text(node.child_by_field_name("function")).split("<")[0].strip()
    if _TEST_ASSERT.fullmatch(name):
        return None if name in file.defined else name
    # C1: in a test file, a helper named like an assertion (`EXPECT_MAT_NEAR`) is one too
    if file.tested and _HELPER_ASSERT.fullmatch(name) and "NOT_REACHED" not in name:
        return name
    if name in file.defined:
        return None
    if file.catch and _CATCH_WORDS.fullmatch(name):
        return name
    if file.libtest and _LIBTEST_WORDS.fullmatch(name):
        return name
    return name if file.tested and name in _GTEST_BARE else None


def _statement(node):
    while node is not None and not (node.type.endswith("_statement") or node.type == "declaration"):
        node = node.parent
    return node


def _cpp_test_sites(fn, file: _CppTestFile) -> list[str]:
    """The declaration, each framework call, and one site for each further statement that names `testing::`."""
    declared = _cpp_test_declaration(fn, file)
    sites = [declared] if declared else []
    held: set[int] = set()  # the start bytes of the statements that already hold a site
    named: list[Any] = []
    stack = list(fn.children)
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type == "call_expression":
            site = _cpp_test_call(node, file)
            if site:
                sites.append(site)
                statement = _statement(node)
                if statement is not None:
                    held.add(statement.start_byte)
        elif node.type in ("qualified_identifier", "scoped_type_identifier") and _text(node).removeprefix(
            "::"
        ).startswith("testing::"):
            named.append(node)
    for node in named:
        statement = _statement(node)
        if statement is not None and statement.type != "compound_statement" and statement.start_byte not in held:
            held.add(statement.start_byte)
            sites.append("testing::")
    return sites


class CppOracle(TreeSitterOracle):
    def __init__(self, spec: Spec) -> None:
        super().__init__(spec)
        self.families += (fts.Family(*_CPP_TEST_FAMILY),)
        self._test_file: tuple[bytes, _CppTestFile] | None = None  # the last file's context

    def index(self, text: str) -> dict:
        """The engine names `TEST(Suite, name)` for its last argument, so a test body is keyed under that name too."""
        index = super().index(text)
        for (name, line), node in list(index.items()):
            if _TEST_MACRO.fullmatch(name):
                declarator = node.child_by_field_name("declarator")
                params = declarator.child_by_field_name("parameters") if declarator is not None else None
                if params is not None and params.named_child_count:
                    index.setdefault((_text(params.named_children[-1]), line), node)
        return index

    def _context(self, fn) -> _CppTestFile:
        while fn.parent is not None:
            fn = fn.parent
        if self._test_file is None or self._test_file[0] != fn.text:
            self._test_file = (fn.text, _cpp_test_file(fn))
        return self._test_file[1]

    def count(self, fn):
        n, tokens = super().count(fn)
        for site, hits in collections.Counter(_cpp_test_sites(fn, self._context(fn))).items():
            n["test"] += hits
            tokens["test"][site] += hits
        extra = _extra_params(fn)
        if extra:
            n["args"] += extra
        stack = list(fn.children)
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            ctor = _declared_type(node)
            for key, pats in (("io", _CTOR_IO), ("regex", _CTOR_REGEX)):
                if ctor in pats:
                    n[key] += 1
                    tokens[key][ctor] += 1
            if node.type == "declaration":
                # #9335: `[[maybe_unused]] auto x = ...;` attaches the attribute to the declaration it precedes (the contract)
                for c in node.children:
                    if c.type == "attribute_declaration":
                        n["decorators"] += 1
                        tokens["decorators"][_text(c).split("(")[0]] += 1
            if node.type == "call_expression":
                wrong = _io_miscount(node)
                if wrong:
                    n["io"] -= 1
                    tokens["io"][wrong] -= 1
                continue
            kind = _stream_kind(node)
            if kind is None:
                if _is_cast_address(node) or _is_insertion(node):
                    n["bitwise"] -= 1
                    tokens["bitwise"][_text(node.child_by_field_name("operator"))] -= 1
                continue
            op = _text(node.child_by_field_name("operator"))
            n["bitwise"] -= 1  # the base oracle counted this operator as a shift
            tokens["bitwise"][op] -= 1
            parent = node.parent
            if parent is not None and _stream_kind(parent) == kind:
                continue  # only the outermost link of a chain is the one write / read
            key = "print" if kind == "out" else "io"
            n[key] += 1
            tokens[key]["cout" if kind == "out" else "cin"] += 1
        for key in [k for k, v in n.items() if v <= 0 and k in ("bitwise", "io")]:
            del n[key]
        for key in [k for k, v in tokens.items() if not +v]:
            del tokens[key]
        return n, tokens


# The C `test` family (docs/test_rule_contract.md, #11121): cmocka, Unity, Check, CUnit, Criterion and the GoogleTest spellings.
_C_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a test or fixture declaration (`TEST`, `START_TEST`, Criterion `Test`, a "
        "cmocka `void f(void **state)`, a Unity `setUp` / `tearDown`), or a call into cmocka, Unity, "
        "Check, CUnit or Criterion (assertion, mock, registration or runner), an `EXPECT_*` / `ASSERT_*` macro of a test "
        "file, one site per call (not `assert`: safety's, corollary 1; not a name the file itself defines)"
    ),
    "test",
)
# cmocka.h's public names (its casts and `test_malloc` family aside), Check's, and Unity's, CUnit's and Criterion's prefixes.
_C_FRAMEWORK_CALL = re.compile(
    r"cmocka_\w+|assert_(?:true|false|return_code|function_not_called)|assert_(?:non_)?null(?:_msg)?"
    r"|assert_ptr_(?:not_)?equal(?:_msg)?|assert_(?:int|uint|float|double|string|memory)_(?:not_)?equal"
    r"|assert_(?:(?:int|uint|float)_)?(?:not_)?(?:in_range|in_set)"
    r"|will_(?:return|set_parameter|set_errno)\w*"
    r"|expect_(?:(?:(?:int|uint|float)_)?(?:not_)?(?:in_set|in_range)|(?:(?:int|uint)_)?(?:not_)?value"
    r"|(?:not_)?(?:string|memory|float|double)|check(?:_data)?|any|function_calls?|assert_failure)(?:_count|_always|_any)?"
    r"|check_expected(?:_any|_ptr|_int|_uint|_float|_double)?|mock_(?:type|int|uint|float|double|errno|ptr_type(?:_checked)?"
    r"|parameter(?:_\w+)?)|has_mock|function_called|ignore_function_calls|fail_msg"
    r"|ck_(?:assert|abort)\w*|suite_(?:create|add_tcase|tcase)|fail_unless|fail_if|mark_point"
    r"|tcase_(?:create|name|set_tags|set_timeout|add_(?:loop_)?(?:exit_)?test(?:_raise_signal)?|add_(?:un)?checked_fixture)"
    r"|srunner_(?:create|add_suite|free|run|run_all|run_tagged|ntests_failed|ntests_run|failures|results|print"
    r"|set_(?:log|xml|tap|fork_status)|has_(?:log|xml|tap)|(?:log|xml|tap)_fname|fork_status)"
    r"|TEST_(?:ASSERT|EXPECT|FAIL|IGNORE|PASS)\w*|TEST_(?:MESSAGE|PRINTF|PROTECT|ABORT|SETUP|TEAR_DOWN|GROUP(?:_RUNNER)?)"
    r"|UNITY_(?:BEGIN|END)|RUN_TEST(?:_CASE|_GROUP)?|IGNORE_TEST"
    r"|CU_(?:ASSERT|PASS|FAIL|TEST|add|basic|automated|console|curses|get|set|initialize|cleanup|register)\w*|cr_(?:assert|expect|fail|fatal|skip)\w*"
)
# A block macro on its own line (`END_TEST`, Unity's `EXPECT_ABORT_BEGIN`) has no `;`, and the grammar then swallows the
# next call into an error node: the line is blanked, which keeps every line number.
_C_BLOCK_MACRO = re.compile(r"(?m)^[ \t]*(?:\w+_(?:BEGIN|END)|END_TEST)[ \t]*$")
# `Test(suite, name) {` has no return type, so the grammar reads a call and a loose block: give it one (#11121)
_C_BARE_CASE = re.compile(r"(?m)^(?=(?:Test|TEST|TEST_F)[ \t]*\([ \t]*\w+[ \t]*,[ \t]*\w+[^;{}]*\)\s*\{)")
_C_EMPTY_CALL = _fs("mock", "fail")  # everyday words: cmocka's / Check's only as the empty call
_C_HELPER = re.compile(r"(?:EXPECT|ASSERT)_[A-Z0-9_]+")
_C_TEST_MACRO = _fs("TEST", "TEST_F", "TEST_CASE", "Test", "ParameterizedTest", "Theory")
_C_UNITY_HOOK = _fs("setUp", "tearDown", "suiteSetUp")  # a `test_x` name alone is not framework evidence
_C_CMOCKA_PARAMS = re.compile(r"\(\s*void\s*\*\s*\*\s*state\s*\)")
_C_TEST_INCLUDE = re.compile(r"(?:^|/)(?:cmocka|unity|unity_fixture|check|gtest|gmock|criterion|CUnit)(?:/|\.h)")


class _CTestFile(NamedTuple):
    tested: bool  # includes a test framework
    own: frozenset[str]  # names that are this file's, not a framework's


def _c_test_file(root) -> _CTestFile:
    includes: list[str] = []
    macros: set[str] = set()
    functions: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type == "preproc_include":
            includes.append(_text(node.child_by_field_name("path")).strip('<>"'))
        elif node.type in ("preproc_def", "preproc_function_def"):
            macros.add(_text(node.child_by_field_name("name")))
        elif node.type == "function_definition":
            functions.add(fts._name(fts.SPECS["c"], node))
    tested = any(_C_TEST_INCLUDE.search(i) for i in includes)
    # In a test file the grammar recovers a macro block (`EXPECT_ABORT_BEGIN`) as a "function" named for the next call.
    return _CTestFile(tested, frozenset(macros if tested else macros | functions))


def _start_test_case(node) -> tuple[str, int] | None:
    """Check's `START_TEST(name) {...} END_TEST`: the grammar reads the macro as the return type of the first case, and as
    the function's name after a previous `END_TEST`. Returns the case's name and the macro's line."""
    declarator = node.child_by_field_name("declarator")
    if declarator is None:
        return None
    if _text(node.child_by_field_name("type")) == "START_TEST" and declarator.type == "parenthesized_declarator":
        return _text(declarator).strip("() "), node.start_point[0] + 1
    if declarator.type == "function_declarator" and _text(declarator.child_by_field_name("declarator")) == "START_TEST":
        params = declarator.child_by_field_name("parameters")
        if params is not None and params.named_child_count:
            return _text(params.named_children[0]), declarator.start_point[0] + 1
    return None


def _c_test_declaration(fn) -> str | None:
    """A test-case macro that opens a body, or a function with a framework's test signature."""
    if _start_test_case(fn):
        return "START_TEST"
    name = fts._name(fts.SPECS["c"], fn)
    if name in _C_TEST_MACRO:
        return name
    declarator = fn.child_by_field_name("declarator")
    params = declarator.child_by_field_name("parameters") if declarator is not None else None
    if params is None or _text(fn.child_by_field_name("type")) != "void":
        return None
    if _C_CMOCKA_PARAMS.fullmatch(_text(params)):
        return "(void **state)"
    empty = "".join(_text(params).split()) in ("()", "(void)")
    return f"{name}(void)" if empty and name in _C_UNITY_HOOK else None


def _c_test_call(node, file: _CTestFile) -> str | None:
    name = _text(node.child_by_field_name("function"))
    if name in file.own:
        return None
    if _C_FRAMEWORK_CALL.fullmatch(name):
        return name
    if name in _C_EMPTY_CALL:
        args = node.child_by_field_name("arguments")
        return name if args is not None and not args.named_child_count else None
    return name if file.tested and _C_HELPER.fullmatch(name) else None


class COracle(TreeSitterOracle):
    def __init__(self, spec: Spec) -> None:
        super().__init__(spec)
        self.families += (fts.Family(*_C_TEST_FAMILY),)

    def index(self, text: str) -> dict:
        """The engine names `TEST(Suite, name)` for its last argument and `START_TEST(name)` for the name."""
        blanked = {text.count("\n", 0, m.start()) + 1 for m in _C_BLOCK_MACRO.finditer(text)}
        text = _C_BARE_CASE.sub("void ", _C_BLOCK_MACRO.sub("", text))
        index = super().index(text)
        lines = text.split("\n")
        for (name, line), node in list(index.items()):  # a scan may start the next function on the blanked line
            above = line - 1
            while above and not lines[above - 1].strip():
                if above in blanked:
                    index.setdefault((name, above), node)
                above -= 1
        stack = [fts.get_parser(self.spec.ts_name).parse(text.encode("utf-8", "surrogateescape")).root_node]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            case = _start_test_case(node) if node.type == "function_definition" else None
            if case:
                index.setdefault(case, node)
        for (name, line), node in list(index.items()):
            if name in _C_TEST_MACRO:
                declarator = node.child_by_field_name("declarator")
                params = declarator.child_by_field_name("parameters") if declarator is not None else None
                if params is not None and params.named_child_count:
                    index.setdefault((_text(params.named_children[-1]), line), node)
        return index

    def count(self, fn):
        n, tokens = super().count(fn)
        file = self._file_context(fn, _c_test_file)
        declared = _c_test_declaration(fn)
        sites = [declared] if declared else []
        stack = list(fn.children)
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if node.type == "call_expression":
                site = _c_test_call(node, file)
                if site:
                    sites.append(site)
        for site in sites:
            n["test"] += 1
            tokens["test"][site] += 1
        return n, tokens


# Dart: the `test` and `immutability_locks` families only (#11125). Every common family is skipped, so no unreviewed dart
# cell appears.
_DART = Spec(
    "dart",
    (".dart",),
    _fs("function_body"),
    _fs(),
    _fs(),
    _fs(),
    _fs(),
    {},
    skip_families=_fs(*(f[0] for f in fts._COMMON_FAMILIES)),
)
_DART_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework, in a file that imports `package:test`, `flutter_test`, mockito or mocktail: "
        "a `test` / `testWidgets` / `group` case, a `setUp` / `tearDown` hook, an `expect*` or `fail` assertion, a mockito "
        "`when` / `verify*`, a `find.x(` finder or a `WidgetTester` action; one site per chain and the calls inside its "
        "arguments, a closure body starts over (not `assert`: safety's, corollary 1)"
    ),
    "test",
)
_DART_WORDS = re.compile(
    r"test|testWidgets|group|setUp|tearDown|setUpAll|tearDownAll|addTearDown|expect|expectLater|expectAsync[0-6]?"
    r"|expectAsyncUntil[0-6]|fail|when|verify|verifyNever|verifyInOrder|verifyNoMoreInteractions|verifyZeroInteractions"
    r"|untilCalled"
)
_DART_TESTER = frozenset(
    [
        "pump",
        "pumpWidget",
        "pumpAndSettle",
        "pumpFrames",
        "pumpBenchmark",
        "tap",
        "tapAt",
        "tapOnText",
        "longPress",
        "longPressAt",
        "press",
        "drag",
        "dragFrom",
        "dragUntilVisible",
        "timedDrag",
        "timedDragFrom",
        "fling",
        "flingFrom",
        "trackpadFling",
        "enterText",
        "showKeyboard",
        "ensureVisible",
        "scrollUntilVisible",
        "startGesture",
        "createGesture",
        "sendKeyEvent",
        "sendKeyDownEvent",
        "sendKeyUpEvent",
        "simulateKeyDownEvent",
        "takeException",
        "runAsync",
        "idle",
        "widget",
        "widgetList",
        "firstWidget",
        "element",
        "elementList",
        "firstElement",
        "state",
        "stateList",
        "firstState",
        "renderObject",
        "renderObjectList",
        "firstRenderObject",
        "getCenter",
        "getSize",
        "getTopLeft",
        "getTopRight",
        "getBottomLeft",
        "getBottomRight",
        "getRect",
        "pageBack",
        "printToConsole",
    ]
)
_DART_IMPORT = re.compile(r"""['"]package:(?:test|flutter_test|test_api|mockito|mocktail|integration_test)/""")


class _DartTestFile(NamedTuple):
    framework: bool  # imports a test framework
    defined: frozenset[str]  # the function names the file declares itself
    testers: frozenset[str]  # `tester` and every parameter typed `WidgetTester`


def _dart_name(signature):
    """The name identifier of a `..._signature` node (under `method_signature` the inner one)."""
    if signature.type == "method_signature":
        signature = next((c for c in signature.named_children if c.type.endswith("signature")), signature)
    before: list[Any] = []
    for c in signature.children:
        if c.type in ("formal_parameter_list", "formal_parameter_part", "type_parameters"):
            break
        if c.type == "identifier":
            before.append(c)
    return before[-1] if before else None


def _dart_test_file(root) -> _DartTestFile:
    framework = False
    defined: set[str] = set()
    testers = {"tester"}
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type == "library_import":
            framework = framework or _DART_IMPORT.search(_text(node)) is not None
        elif node.type == "function_signature":
            name = _dart_name(node)
            if name is not None:
                defined.add(_text(name))
        elif node.type == "formal_parameter":
            words = [_text(c) for c in node.named_children if c.type in ("type_identifier", "identifier")]
            if len(words) == 2 and words[0] == "WidgetTester":
                testers.add(words[1])
    return _DartTestFile(framework, frozenset(defined), frozenset(testers))


def _dart_site(node, file: _DartTestFile) -> str | None:
    """The `test` token of the chain that starts at the identifier `node` (the chain is its following `selector` siblings)."""
    if node.type != "identifier":
        return None
    base = _text(node)
    member, sel = "", node.next_named_sibling
    if sel is not None and sel.type == "selector" and sel.named_child_count:
        head = sel.named_children[0]
        if head.type == "unconditional_assignable_selector":
            member, sel = _text(head).lstrip("."), sel.next_named_sibling
    if sel is None or sel.type != "selector" or not any(c.type == "argument_part" for c in sel.named_children):
        return None
    if base == "find" and member:
        return f"find.{member}" if "find" not in file.defined else None
    if member:
        return f".{member}" if base in file.testers and member in _DART_TESTER else None
    return base if _DART_WORDS.fullmatch(base) and base not in file.defined else None


def _dart_test_sites(body, file: _DartTestFile) -> list[str]:
    """One site per chain: a chain inside another site's arguments is not a second one, a closure body starts over."""
    sites: list[str] = []
    stack = [(body, False)]
    while stack:
        node, held = stack.pop()
        if node.type == "function_expression_body":
            held = False
        children = node.children
        inside = held
        for child in children:
            if child.type == "identifier" and not held:
                site = _dart_site(child, file)
                if site:
                    sites.append(site)
                    inside = True
            # the selectors that follow a site in the same parent are its chain
            stack.append((child, inside if child.type == "selector" else held))
            if child.type not in ("identifier", "selector"):
                inside = held
    return sites


# #11125: `state_mutation`. The writes of the contract: an assignment (any operator, destructuring and cascade ones too),
# `++` / `--`, an in-place collection mutator called on a receiver, and the framework write calls the contract names for Dart.
_DART_MUTATORS = frozenset(
    [
        "add",
        "addAll",
        "addEntries",
        "addFirst",
        "addLast",
        "insert",
        "insertAll",
        "remove",
        "removeAll",
        "removeAt",
        "removeFirst",
        "removeLast",
        "removeWhere",
        "removeRange",
        "retainAll",
        "retainWhere",
        "setAll",
        "setRange",
        "fillRange",
        "clear",
        "update",
        "updateAll",
        "putIfAbsent",
        "sort",
        "shuffle",
    ]
)
_DART_NOTIFIERS = frozenset({"setState", "notifyListeners", "markNeedsBuild"})
_DART_SELECTORS = ("unconditional_assignable_selector", "conditional_assignable_selector", "cascade_selector")


def _dart_argument_part(node):
    """The `argument_part` of the call that directly follows the selector `node`, else None."""
    holder = node.parent if node.parent is not None and node.parent.type == "selector" else node
    following = holder.next_named_sibling
    if following is None:
        return None
    if following.type == "argument_part":
        return following
    return next((c for c in following.named_children if c.type == "argument_part"), None)


def _dart_mutation_sites(node) -> list[str]:
    """The token of the write `node` itself is."""
    t = node.type
    if t in ("assignment_expression", "pattern_assignment"):
        return ["="]
    if t in ("postfix_expression", "unary_expression"):
        return (
            ["++"]
            if any(
                c.type in ("increment_operator", "postfix_operator") and _text(c) in ("++", "--") for c in node.children
            )
            else []
        )
    if t == "cascade_section":
        return ["..="] if any(not c.is_named and c.type.endswith("=") for c in node.children) else []
    if t in _DART_SELECTORS:
        name = next((_text(c) for c in node.named_children if c.type == "identifier"), "")
        call = _dart_argument_part(node) if name in _DART_MUTATORS | _DART_NOTIFIERS else None
        if call is None:
            return []
        # `DateTime.add(Duration(..))` returns a new value and writes nothing.
        return (
            [] if name == "add" and _text(call).lstrip("(").removeprefix("const ").startswith("Duration(") else [name]
        )
    if t == "identifier" and _text(node) in _DART_NOTIFIERS and node.parent is not None:
        following = node.next_named_sibling
        called = following is not None and following.type == "selector" and _text(following).startswith("(")
        return [_text(node)] if called else []
    return []


class DartOracle(TreeSitterOracle):
    """tree-sitter-dart puts a signature and its `function_body` side by side: the body is the function node."""

    def __init__(self, spec: Spec) -> None:
        super().__init__(spec)
        self.families += tuple(
            fts.Family(*f) for f in (_DART_TEST_FAMILY, fts._FREEZE_FAMILY, fts._MUTATION_FAMILY, fts._POINTER_FAMILY)
        )

    def index(self, text: str) -> dict:
        if self._parser is None:
            self._parser = fts.get_parser("dart")
        root = self._parser.parse(text.encode("utf-8", "surrogateescape")).root_node
        index: dict = {}
        stack = [root]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if node.type != "function_body":
                continue
            sig = node.prev_named_sibling
            while sig is not None and "comment" in sig.type:
                sig = sig.prev_named_sibling
            name = _dart_name(sig) if sig is not None and sig.type.endswith("signature") else None
            if name is None:
                continue
            lines = {sig.start_point[0] + 1, name.start_point[0] + 1}
            prev = sig.prev_named_sibling  # a scan may key a function by its annotation or doc-comment line
            while prev is not None and (prev.type == "annotation" or "comment" in prev.type):
                lines.add(prev.start_point[0] + 1)
                prev = prev.prev_named_sibling
            for line in lines:
                index.setdefault((_text(name), line), node)
        return index

    def count(self, fn):
        file = self._file_context(fn, _dart_test_file)
        n: collections.Counter[str] = collections.Counter()
        tokens: dict = collections.defaultdict(collections.Counter)
        if file.framework:
            for site in _dart_test_sites(fn, file):
                n["test"] += 1
                tokens["test"][site] += 1
        sig = fn.prev_named_sibling  # an address type in the signature is the function's too
        while sig is not None and "comment" in sig.type:
            sig = sig.prev_named_sibling
        stack = [sig, fn] if sig is not None and sig.type.endswith("signature") else [fn]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            for address in fts._pointer_sites("dart", node):
                n["pointer"] += 1
                tokens["pointer"][address] += 1
            if node.start_byte < fn.start_byte:
                continue  # the other families are read from the body only
            if node.is_named:
                for token in fts._freeze_sites("dart", node):
                    n["freeze"] += 1
                    tokens["freeze"][token] += 1
            for token in fts._encapsulation_sites("dart", node):
                n["encapsulation"] += 1
                tokens["encapsulation"][token] += 1
            for token in _dart_mutation_sites(node):
                n["mutation"] += 1
                tokens["mutation"][token] += 1
        return n, tokens


# The languages below have only an `immutability_locks` reading so far (#11125): every common family is skipped.
_PERL_LOCKS = re.compile(r"Readonly(?:::\w+)*|Internals::SvREADONLY")


def _ada_freeze(node) -> str | None:
    return "constant" if node.type == "constant" and not node.child_count else None


def _fortran_freeze(node) -> str | None:
    if node.type == "parameter_statement":
        return "parameter"
    if node.type != "type_qualifier":
        return None
    words = {_text(c).lower() for c in node.children}
    if "parameter" in words:
        return "parameter"
    if "intent" in words:  # `intent(inout)` and `intent(out)` keep the argument writable
        return "intent(in)" if "in" in words else None
    return "protected" if _text(node).lower() == "protected" else None


def _fortran_mutation(node) -> str | None:
    """An assignment or pointer association statement, and a `do` loop's control variable. An initializer in a
    declaration is an `init_declarator`, not a statement."""
    if node.type == "assignment_statement":
        return "="
    if node.type == "pointer_association_statement":
        return "=>"
    return "do" if node.type == "loop_control_expression" else None


def _solidity_freeze(node) -> str | None:
    return node.type if node.type in ("constant", "immutable") and not node.child_count else None


def _objc_freeze(node) -> str | None:
    if node.type == "type_qualifier":
        return "const" if _text(node) == "const" else None
    if node.type == "property_attribute":
        return "readonly" if _text(node) == "readonly" else None
    return None


def _powershell_freeze(node) -> str | None:
    """`New-Variable` / `Set-Variable` (`nv` / `sv`) whose `-Option` list holds `Constant` or `ReadOnly`."""
    if node.type != "command":
        return None
    name = next((_text(c).lower() for c in node.named_children if c.type == "command_name"), "")
    elements = next((c for c in node.named_children if c.type == "command_elements"), None)
    if name not in ("new-variable", "set-variable", "nv", "sv") or elements is None:
        return None
    in_option = False
    for item in elements.named_children:
        if item.type == "command_parameter":
            flag = _text(item).rstrip(":").lower()
            in_option = len(flag) >= 3 and "-option".startswith(flag)  # PowerShell takes an unambiguous prefix
        elif (
            in_option
            and item.type != "command_argument_sep"
            and {w.strip(" '\"").lower() for w in _text(item).split(",")} & {"constant", "readonly"}
        ):
            return f"{name} -Option"
    return None


def _perl_freeze(node) -> str | None:
    if (
        node.type == "use_statement"
    ):  # `use constant X => 1;` declares; a bare `use constant;` or `use Readonly;` imports
        kids = node.named_children
        return "use constant" if len(kids) > 1 and _text(kids[0]) == "constant" else None
    if not node.type.endswith("function_call_expression"):
        return None
    called = node.child_by_field_name("function")
    word = _text(called) if called is not None else ""
    if word == "const":  # Const::Fast: `const my $x => 1;`
        return "const" if re.match(r"const\s+(?:my|our)\b", _text(node)) else None
    return word if _PERL_LOCKS.fullmatch(word) else None


def _nim_freeze(node) -> str | None:
    return "const" if node.type == "constant" else None  # one `const` section, however many names; `let` is ordinary


# The in-place operations of `Ada.Containers` (RM A.18). `Delete`, `Replace` and `Move` also name file, directory and
# string operations, which write state too, so the name alone decides.
_ADA_MUTATORS = frozenset(
    {
        "append",
        "prepend",
        "append_vector",
        "prepend_vector",
        "insert",
        "insert_vector",
        "insert_space",
        "include",
        "exclude",
        "replace",
        "replace_element",
        "update_element",
        "delete",
        "delete_first",
        "delete_last",
        "delete_subtree",
        "delete_children",
        "delete_leaf",
        "clear",
        "swap",
        "swap_links",
        "splice",
        "splice_subtree",
        "splice_children",
        "move",
        "reverse_elements",
        "set_length",
        "reserve_capacity",
        "set_element",
        "append_child",
        "prepend_child",
        "insert_child",
    }
)


def _ada_mutation(node) -> str | None:
    """An assignment statement, or a call of an `Ada.Containers` mutator, prefixed or not. A declaration with an
    initializer is an `object_declaration`, not a statement."""
    if node.type == "assignment_statement":
        return ":="
    if node.type != "procedure_call_statement" or not node.named_children:
        return None
    target = node.named_children[0]
    args = _child(node, "actual_parameter_part")
    if args is None:  # every mutator takes the container
        return None
    word = _text(target.named_children[-1] if target.type == "selected_component" else target).lower()
    return word if word in _ADA_MUTATORS else None


# The mutating selectors of Foundation's mutable collections and strings, by their first keyword.
_OBJC_MUTATORS = re.compile(
    r"(?:set[A-Z]\w*|addObject|addObjectsFromArray|addEntriesFromDictionary|addIndex|addIndexes\w*"
    r"|removeObject\w*|removeAllObjects|removeLastObject|removeFirstObject|removeObjects\w*|removeIndex|removeIndexes\w*|removeAllIndexes"
    r"|insertObject|insertObjects|insertString|replaceObject\w*|replaceCharactersInRange|replaceOccurrencesOfString"
    r"|appendString|appendFormat|appendData|appendBytes|deleteCharactersInRange|exchangeObjectAtIndex"
    r"|sortUsing\w+|filterUsingPredicate|unionSet|minusSet|intersectSet|increaseLengthBy|resetBytesInRange)"
)


_OBJC_BARE_MUTATORS = frozenset({"removeAllObjects", "removeLastObject", "removeFirstObject", "removeAllIndexes"})


def _objc_mutation(node) -> str | None:
    """An assignment (compound ones too), `++` / `--`, or a message whose selector is a setter or a Foundation mutator.
    A declaration with an initializer is an `init_declarator`."""
    if node.type == "assignment_expression":
        return "="
    if node.type == "update_expression":
        return "++"
    if node.type != "message_expression":
        return None
    words = node.children_by_field_name("method")
    if not words:
        return None
    word = _text(words[0])
    if not any(
        c.type == ":" for c in node.children
    ):  # `removeAllObjects` takes no argument; a bare `set...` is no setter
        return word if word in _OBJC_BARE_MUTATORS else None
    return word if _OBJC_MUTATORS.fullmatch(word) else None


_PERL_ARRAY_OPS = frozenset({"push", "unshift", "splice", "pop", "shift"})


def _perl_mutation(node) -> str | None:
    """An assignment outside a `my` / `our` / `state` / `local` declaration, `++` / `--`, an array operator on a named
    array, `delete` of an element, a substitution or transliteration that rewrites its operand, `chomp` / `chop`.
    `undef $x` is `cleanup`'s."""
    t = node.type
    if t == "assignment_expression":
        left = node.child_by_field_name("left")
        left = node.named_children[0] if left is None and node.named_children else left
        declares = left is not None and left.type in ("variable_declaration", "localization_expression")
        return None if declares else "="
    if t in ("postinc_expression", "preinc_expression"):
        return "++"
    if t == "substitution_regexp":
        flags = _child(node, "substitution_regexp_modifiers")
        return None if flags is not None and "r" in _text(flags) else "s///"
    if t == "transliteration_expression":
        # `/r` returns a copy, and `tr/x//` with neither `d` nor `s` only counts.
        flags = _child(node, "transliteration_modifiers")
        flags = "" if flags is None else _text(flags)
        rewrites = _child(node, "replacement") is not None or {"d", "s"} & set(flags)
        return "tr///" if rewrites and "r" not in flags else None
    if not (t.endswith("function_call_expression") or t == "func1op_call_expression") or not node.children:
        return None
    called = node.child_by_field_name("function") or node.children[0]
    word = _text(called)
    if word in _PERL_ARRAY_OPS:
        return word if len(node.named_children) > (called.is_named) else None
    return word if word in ("delete", "chomp", "chop") else None


def _child(node, *types: str):
    return next((c for c in node.named_children if c.type in types), None) if node is not None else None


def _ada_name(node):
    spec = _child(node, "procedure_specification", "function_specification")
    return spec.named_children[0] if spec is not None and spec.named_children else None


def _fortran_name(node):
    return _child(_child(node, "function_statement", "subroutine_statement", "program_statement"), "name")


def _solidity_name(node):
    return node.children[0] if node.type == "constructor_definition" else _child(node, "identifier")


def _objc_name(node):
    if node.type == "method_definition":
        return _child(node, "identifier")
    while node is not None and node.type != "identifier":
        node = node.child_by_field_name("declarator")
    return node


# #11125: the standard library's in-place mutators (`system`, `sequtils`, `tables`, `sets`, `deques`, `strtabs`).
_NIM_COUNTERS = frozenset({"inc", "dec", "incl", "excl"})
_NIM_MUTATORS = _NIM_COUNTERS | frozenset(
    "add delete insert setLen clear reset del pop addFirst addLast popFirst popLast sort reverse".split()
)


def _nim_mutation(node) -> str | None:
    """An assignment statement (`var` / `let` / `const` are declaration nodes, a named argument is not a statement),
    or an in-place mutator called in any of Nim's spellings (`inc x`, `inc(x)`, `x.inc`, `s.add "a"`, `add(s, a)`)."""
    if node.type == "exprStmt":
        for child in node.children:
            if child.type == "=":
                return "="
            if child.type == "operator" and _text(child) in ("+=", "-=", "*=", "/=", "&=", "|=", "^=", "%="):
                return "op="
        return None
    if node.type != "primary" or not node.named_children:
        return None
    last = node.named_children[0]  # the callee so far: the head, then each `.name`
    for suffix in node.named_children[1:]:
        kind = suffix.named_children[0].type if suffix.named_children else ""
        if kind in ("functionCall", "cmdCall"):
            break
        if kind == "qualifiedSuffix":
            last = suffix
    else:  # no call: `x.inc` still calls, any other `.name` is a field read
        word = _text(last).lstrip(".")
        return word if last.type == "primarySuffix" and word in _NIM_COUNTERS else None
    word = _text(last).lstrip(".")
    return word if word in _NIM_MUTATORS else None


def _julia_freeze(node) -> str | None:
    return "const" if node.type == "const_statement" else None


def _julia_signature(node) -> bool:
    """True for the call that names a function: a `signature`, or the left side of the short form `f(x) = ...`."""
    head, parent = node, node.parent
    while parent is not None and parent.type in ("where_expression", "typed_expression"):
        head, parent = parent, parent.parent
    if parent is None:
        return False
    return parent.type == "signature" or (parent.type == "assignment" and parent.named_children[0].id == head.id)


def _julia_bound_names(node) -> set[str]:
    """The names a binding target introduces: `a`, `a::T`, `a, b`, `(a, b)`, `x...`, a default `a = 1`."""
    if node.type == "identifier":
        return {_text(node)}
    if node.type in ("typed_expression", "splat_expression", "assignment", "keyword_argument"):
        return _julia_bound_names(node.named_children[0]) if node.named_children else set()
    if node.type in ("open_tuple", "tuple_expression", "parenthesized_expression", "argument_list"):
        return set().union(*(_julia_bound_names(c) for c in node.named_children)) if node.named_children else set()
    return set()


_JULIA_SCOPES = frozenset(
    {
        "for_statement",
        "while_statement",
        "let_statement",
        "do_clause",
        "try_statement",
        "function_definition",
        "arrow_function_expression",
        "generator",
        "comprehension_expression",
    }
)


def _julia_visible(binding, node) -> bool:
    """Does `binding`'s name still exist at `node`: not local to a loop, block or closure that `node` is outside of,
    and not in another branch of the same `if`."""
    around = {}
    child, up = node, node.parent
    while up is not None:
        around[up.id] = child
        child, up = up, up.parent
    child, up = binding, binding.parent
    while up is not None and up.id not in around:
        if up.type in _JULIA_SCOPES:
            return False
        child, up = up, up.parent
    branches = ("elseif_clause", "else_clause")
    if up is None or up.type not in ("if_statement", "elseif_clause"):
        return True
    return not ((around[up.id].type in branches and child.type != around[up.id].type) or child.type in branches)


def _julia_rebinds(node, names: set[str]) -> bool:
    """Is one of `names` already bound where `node` assigns it: a parameter of an enclosing function, or an earlier
    assignment or loop binding inside the outermost function around it."""
    outer = None
    up = node.parent
    while up is not None:
        if up.type in ("function_definition", "macro_definition") or (
            up.type == "assignment" and up.named_children[0].type == "call_expression"
        ):
            outer = up
        up = up.parent
    if outer is None:
        return False
    stack = [outer]
    while stack:
        cur = stack.pop()
        stack.extend(cur.children)
        if cur.start_byte >= node.start_byte:
            continue
        if cur.type == "call_expression" and _julia_signature(cur):
            args = _child(cur, "argument_list")
            if args is not None and names & _julia_bound_names(args):
                return True
        elif cur.type in ("assignment", "for_binding") and cur.named_children:
            bound = cur.parent.type not in ("argument_list", "tuple_expression") and names & _julia_bound_names(
                cur.named_children[0]
            )
            if bound and _julia_visible(cur, node):
                return True
    return False


def _julia_mutation(node) -> str | None:
    """A compound or broadcast assignment, a call of a `!` function (Julia's mark for "writes an argument"), and a plain
    assignment into an element, a field, a `global` or `@.`, or to a name already bound. A first binding, `local`,
    `const`, a keyword argument, a default, a NamedTuple field and a short function definition are not writes."""
    t = node.type
    if t == "compound_assignment_expression":
        return "op="
    if t in ("call_expression", "broadcast_call_expression"):
        called = node.named_children[0] if node.named_children else None
        if called is None or _julia_signature(node):
            return None
        name = _text(called).rsplit(".", 1)[-1]
        # `!(x isa T)` is a negation the parser reads as a call of `!`; a mutator's name ends in one.
        return name if len(name) > 1 and name.endswith("!") and (name[-2].isalnum() or name[-2] == "_") else None
    if t != "assignment" or not node.named_children:
        return None
    up = node.parent
    if up.type in ("local_statement", "const_statement", "argument_list", "tuple_expression", "let_statement"):
        return None
    left = node.named_children[0]
    targets = left.named_children if left.type in ("open_tuple", "tuple_expression") else [left]
    if any(c.type in ("index_expression", "field_expression") for c in targets):
        return "element ="
    if up.type == "global_statement":
        return "global ="
    if up.type == "macro_argument_list" and _text(up.parent.named_children[0]) == "@.":
        return "@. ="
    names = set().union(*(_julia_bound_names(c) for c in targets if c.type in ("identifier", "open_tuple")))
    return "rebind" if names and _julia_rebinds(node, names) else None


def _julia_name(node):
    """`function Base.show(io)::T where {T}`: the name sits under the `where` / return type wrappers and the module.
    The short form `f(x) = ...` is an assignment whose left side is the call."""
    short = node.type == "assignment"
    head = node if short else _child(node, "signature")
    head = head.named_children[0] if head is not None and head.named_children else None
    if short and (head is None or head.type not in ("call_expression", "where_expression", "typed_expression")):
        return None
    while head is not None and head.type in ("where_expression", "typed_expression", "call_expression"):
        head = head.named_children[0]
    if head is not None and head.type == "field_expression":
        head = head.named_children[-1]
    return head if head is not None and head.type == "identifier" else None


def _apex_freeze(node) -> str | None:
    """`final` on a variable, field or parameter; on a class or method it locks a hierarchy (C2). Any letter case."""
    if node.type != "modifiers" or node.parent.type in fts._JAVA_FINAL_NOT_DATA:
        return None
    return "final" if any(_text(c).lower() == "final" for c in node.children) else None


# Apex `List` / `Set` / `Map` mutators, and `SObject.put`. `clear` is `cleanup`'s (corollary 4).
_APEX_MUTATORS = frozenset({"add", "addall", "put", "putall", "remove", "removeall", "retainall", "set", "sort"})
# `delete` / `undelete` are `high_risk_execution`'s.
_APEX_DML = frozenset({"insert", "update", "upsert", "merge"})


def _apex_mutation(node) -> str | None:
    """An assignment (not an SObject field initialiser, `new Account(Name = 'x')`), `++` / `--`, a DML statement or
    `Database.` call that writes, and a collection mutator on a receiver. Apex is case-insensitive."""
    t = node.type
    if t == "assignment_expression":
        up = node.parent
        initialiser = up.type == "argument_list" and up.parent.type == "object_creation_expression"
        return None if initialiser else "="
    if t == "update_expression":
        return "++"
    if t == "dml_expression":
        kind = _text(_child(node, "dml_type")).lower()
        return kind if kind in _APEX_DML else None
    if t == "method_invocation":
        receiver = node.child_by_field_name("object")
        if receiver is None:
            return None
        name = _text(node.child_by_field_name("name")).lower()
        names = _APEX_DML if _text(receiver).lower() == "database" else _APEX_MUTATORS
        return name if name in names else None
    return None


def _solidity_mutation(node) -> str | None:
    """An assignment (a tuple one too), a compound one, `++` / `--`, a Yul `x := y` and a storage array's `.push` /
    `.pop`. `delete` is `cleanup`'s (corollary 4); a declaration with an initialiser is not a write."""
    t = node.type
    if t == "yul_assignment":
        # The grammar splits `let a, b := g()` into a declaration `let a,` and an assignment to `b`.
        before = node.prev_sibling
        if before is not None and before.type == "yul_variable_declaration" and before.text.rstrip().endswith(b","):
            return None
        return "="
    if t in ("assignment_expression", "augmented_assignment_expression"):
        return "="
    if t == "update_expression":
        return "++"
    if t == "call_expression" and node.named_children:
        called = node.named_children[0]
        while called.type == "expression" and called.named_children:
            called = called.named_children[0]
        if called.type == "member_expression":
            name = _text(called.named_children[-1])
            return name if name in ("push", "pop") else None
    return None


_R_LOCKS = frozenset({"lockBinding", "lockEnvironment", "env_lock", "env_binding_lock"})


def _r_freeze(node) -> str | None:
    """A runtime lock call, bare or `pkg::`. `e$lockBinding(..)` is a member of an object, not the lock."""
    if node.type != "call":
        return None
    called = node.child_by_field_name("function")
    if called is not None and called.type == "namespace_operator":
        called = called.named_children[-1]
    word = _text(called) if called is not None and called.type == "identifier" else ""
    return word if word in _R_LOCKS else None


def _r_name(node):
    """`f <- function(x) ..` (or `=`, `<<-`): a function is the right side of an assignment to a name."""
    lhs, rhs = node.child_by_field_name("lhs"), node.child_by_field_name("rhs")
    if lhs is None or rhs is None or rhs.type != "function_definition" or lhs.type != "identifier":
        return None
    return lhs


def _tcl_freeze(node) -> str | None:
    """`const name value` (Tcl 9.0), or a trace on writes. The operation list is read from its text: `{write unset}`
    parses as a nested command, and an array name `a(k)` leaves ERROR nodes, so it is the word before the callback."""
    if node.type != "command" or not node.named_children:
        return None
    word = _text(node.named_children[0]).removeprefix("::")
    words = _child(node, "word_list")
    args = words.named_children if words is not None else []
    if word == "const":  # an unqualified scalar and one value
        return "const" if len(args) == 2 and re.fullmatch(r"[A-Za-z_]\w*", _text(args[0])) else None
    if word != "trace" or len(args) < 4:
        return None
    head = [_text(a) for a in args[:2]]
    ops = _text(args[-2])
    if head == ["add", "variable"] and "write" in re.findall(r"[\w-]+", ops):
        return "trace write"
    return "trace w" if head[0] == "variable" and re.fullmatch(r"[rua]*w[rua]*", ops) else None


def _r_operator(node) -> str:
    return next((c.type for c in node.children if not c.is_named), "")


def _r_scope(node):
    """The innermost `function` around `node`: a `<-` inside it binds there."""
    up = node.parent
    while up is not None and up.type != "function_definition":
        up = up.parent
    return up


def _r_exclusive(first, second) -> bool:
    """Are the two nodes in different branches of one `if`?"""
    around = {}
    child, up = second, second.parent
    while up is not None:
        around[up.id] = child
        child, up = up, up.parent
    child, up = first, first.parent
    while up is not None and up.id not in around:
        child, up = up, up.parent
    if up is None or up.type != "if_statement":
        return False
    branches = [b for b in (up.child_by_field_name(f) for f in ("consequence", "alternative")) if b is not None]
    ids = {b.id for b in branches}
    return child.id in ids and around[up.id].id in ids and child.id != around[up.id].id


def _r_rebinds(node, name: str) -> bool:
    """Is `name` already bound where `node` assigns it: a parameter of the enclosing function, or an earlier
    assignment or loop variable in that function (not one inside a nested function)."""
    scope = _r_scope(node)
    if scope is None:
        return False
    params = scope.child_by_field_name("parameters")
    for param in params.named_children if params is not None else []:
        bound = param.child_by_field_name("name")
        if bound is not None and _text(bound) == name:
            return True
    stack = [scope.child_by_field_name("body")]
    while stack:
        cur = stack.pop()
        if cur is None or cur.start_byte >= node.start_byte or cur.type == "function_definition":
            continue
        stack.extend(cur.children)
        target = None
        if cur.type == "for_statement":
            target = cur.child_by_field_name("variable")
        elif cur.type == "binary_operator" and _r_operator(cur) in ("<-", "="):
            target = cur.child_by_field_name("lhs")
        elif cur.type == "binary_operator" and _r_operator(cur) == "->":
            target = cur.child_by_field_name("rhs")
        if target is not None and target.type == "identifier" and _text(target) == name:
            if not _r_exclusive(cur, node):
                return True
    return False


def _r_mutation(node) -> str | None:
    """R has no declaration keyword, so (as Julia) a first binding is not a write. A super-assignment, `assign()`, a
    data.table `:=` inside `[..]`, an assignment into an element, field, slot or replacement function (`names(x) <-`),
    and a re-binding of a name its function already bound."""
    if node.type == "call":
        called = node.child_by_field_name("function")
        return "assign" if called is not None and _text(called) == "assign" else None
    if node.type != "binary_operator":
        return None
    op = _r_operator(node)
    if op in ("<<-", "->>"):
        return "<<-"
    if op == ":=":
        up = node.parent
        return ":=" if up.type == "argument" and up.parent.parent.type in ("subset", "subset2") else None
    if op not in ("<-", "=", "->"):
        return None
    target = node.child_by_field_name("rhs" if op == "->" else "lhs")
    if target is None:
        return None
    if target.type in ("extract_operator", "subset", "subset2", "call"):
        return "element <-"
    return "rebind" if target.type == "identifier" and _r_rebinds(node, _text(target)) else None


def _tcl_mutation(node) -> str | None:
    """Tcl has no declarations, so every `set name value` writes (contract corollary 1); `set name` alone reads.
    `dict unset` / `array unset` are left to `cleanup`, which owns the word `unset`."""
    if node.type == "set":
        parts = [c for c in node.named_children if c.type != "array_index"]
        # A value is set off by space. The grammar splits `org.x` into a name and a "value" glued to it, and then
        # may leave the real value outside the node, on the same line.
        if any(b.start_byte > a.end_byte for a, b in zip(parts, parts[1:])):
            return "set"
        after = node.next_sibling
        glued = len(parts) > 1 and after is not None and after.start_point[0] == node.end_point[0]
        return "set" if glued and after.start_byte > node.end_byte else None
    if node.type != "command" or not node.named_children:
        return None
    word = _text(node.named_children[0]).removeprefix("::")
    words = _child(node, "word_list")
    args = words.named_children if words is not None else []
    if word in ("incr", "lappend") and args:
        return word
    if word in ("append", "lset") and len(args) >= 2:
        return word
    sub = _text(args[0]) if args else ""
    if word == "dict" and sub in ("set", "lappend", "incr", "append") and len(args) >= 3:
        return "dict " + sub
    return "array set" if word == "array" and sub == "set" else None


_POWERSHELL_MUTATORS = frozenset(
    "add addrange insert insertrange remove removeat removeall removerange clear push pop enqueue dequeue sort reverse "
    "tryadd addfirst addlast removefirst removelast".split()
)


def _powershell_mutation(node) -> str | None:
    """An assignment (PowerShell has no declaration keyword, so every one is a write, `$null = ...` discards aside),
    `++` / `--`, `Set-Variable`, or an in-place collection mutator method. A parameter default and a class property
    initializer are declarations and are other node types."""
    t = node.type
    if t == "assignment_expression":
        left = next((c for c in node.children if c.type == "left_assignment_expression"), None)
        return None if left is None or _text(left).lower() == "$null" else "="
    if t in (
        "pre_increment_expression",
        "pre_decrement_expression",
        "post_increment_expression",
        "post_decrement_expression",
    ):
        return "++"
    if t == "command":
        name = next((_text(c).lower() for c in node.named_children if c.type == "command_name"), "")
        return name if name in ("set-variable", "sv") else None
    if t == "invokation_expression":
        member = next((c for c in node.children if c.type == "member_name"), None)
        name = _text(member).lower() if member is not None else ""
        return name if name in _POWERSHELL_MUTATORS else None
    return None


# `state_mutation` (#11125): zig, haskell and crystal
def _zig_mutation(node):
    """The operator of a write. The grammar reads a statement's `x = v` as a `variable_declaration` with no `var` /
    `const`; a struct literal's `.x = v` is a field's value, and `_ = v` discards."""
    if node.type == "variable_declaration":
        if any(c.type in ("var", "const") for c in node.children):
            return None
    elif node.type != "assignment_expression" or node.parent.type == "initializer_list":
        return None
    if not node.named_children or _text(node.named_children[0]) == "_":
        return None
    kinds = [_text(c) for c in node.children]
    return next((k for k in kinds if k.endswith("=") and k not in ("==", "!=", "<=", ">=")), None)


# the cell operations docs/state_mutation_rule_contract.md names for haskell
_HASKELL_CELL_WRITES = frozenset(
    "modifyIORef modifyIORef' writeIORef atomicModifyIORef atomicModifyIORef' atomicWriteIORef modifySTRef "
    "modifySTRef' writeSTRef writeTVar modifyTVar modifyTVar' putMVar modifyMVar modifyMVar_ swapMVar writeArray "
    "writeSTArray unsafeWrite modify modify' put".split()
)


def _haskell_mutation(node):
    """A cell operation used in an expression: not a signature, an import, a pattern or the name a binding gives."""
    if node.type != "variable" or _text(node) not in _HASKELL_CELL_WRITES:
        return None
    used, parent = node, node.parent
    if parent.type == "qualified":
        used, parent = parent, parent.parent
    if parent.type in ("apply", "infix", "infix_id", "parens", "left_section", "right_section", "exp"):
        return _text(node)
    held = parent.child_by_field_name("expression")  # `flip = put`, `x <- modify`
    return _text(node) if held is not None and held.start_byte == used.start_byte else None


_CRYSTAL_MUTATORS = frozenset(
    "push pop shift unshift delete delete_at delete_if clear concat insert replace add map! select! reject! sort! "
    "sort_by! uniq! compact! flatten! reverse! shuffle! rotate!".split()
)


def _crystal_mutation(node):
    """An assignment to a local, an instance or class variable, an attribute or an item, `<<`, or an in-place method.
    A constant and a typed declaration are not writes, and `_ = v` discards. A first binding counts, as ruby's."""
    if node.type in ("assign", "op_assign"):
        target = node.child_by_field_name("lhs")
        return "=" if target is not None and _text(target) != "_" else None
    if node.type == "multi_assign":
        return "="
    if node.type == "op_call":
        op = node.child_by_field_name("operator")
        return "<<" if op is not None and _text(op) == "<<" else None
    if node.type == "call" and node.child_by_field_name("receiver") is not None:
        method = node.child_by_field_name("method")
        return _text(method) if method is not None and _text(method) in _CRYSTAL_MUTATORS else None
    return None


def _crystal_hidden(node):
    """`private def` / `protected def`: the keyword is a token of the method."""
    return node.type if not node.is_named and node.type in ("private", "protected") else None


class _FreezeReading(NamedTuple):
    ts_name: str
    exts: tuple[str, ...]
    functions: tuple[str, ...]
    name: Any  # function node -> its name node
    site: Any = None  # node -> the token of the lock it is, or None; no `def_freeze_hits` reading without one
    mutation: Any = None  # node -> the token of the `state_mutation` write it is, or None
    pointers: bool = False  # `state_pointers`, read by `family_oracle_ts._pointer_sites`
    hidden: Any = None  # node -> the marker of the `def_encapsulation` site it is, or None


def _ocaml_name(node):
    """The name `let f x = ...` or `let f = fun ...` binds; `let v = 1` is a value."""
    pattern, body = node.child_by_field_name("pattern"), node.child_by_field_name("body")
    opens = any(c.type == "parameter" for c in node.named_children) or (
        body is not None and body.type in ("fun_expression", "function_expression")
    )
    return pattern if opens and pattern is not None and pattern.type == "value_name" else None


# the in-place container functions of the standard library, as module and name
_OCAML_ARRAY = _fs(
    "set", "unsafe_set", "fill", "blit", "sort", "stable_sort", "fast_sort", "map_inplace", "mapi_inplace", "shuffle"
)
_OCAML_BYTES = _fs(
    "set", "unsafe_set", "fill", "unsafe_fill", "blit", "unsafe_blit", "blit_string", "unsafe_blit_string",
    "set_int8", "set_uint8",
    *(f"set_{sign}int16_{end}" for sign in ("", "u") for end in ("le", "be", "ne")),
    *(f"set_int{width}_{end}" for width in (32, 64) for end in ("le", "be", "ne")),
    *(f"set_utf_{kind}_uchar" for kind in ("8", "16le", "16be")),
)  # fmt: skip
_OCAML_MUTATORS = {
    "Array": _OCAML_ARRAY,
    "ArrayLabels": _OCAML_ARRAY,
    "Bytes": _OCAML_BYTES,
    "BytesLabels": _OCAML_BYTES,
    "Hashtbl": _fs("add", "add_seq", "replace", "replace_seq", "remove", "reset", "clear", "filter_map_inplace"),
    "Buffer": _fs(
        "add_string",
        "add_char",
        "add_bytes",
        "add_buffer",
        "add_substring",
        "add_subbytes",
        "add_channel",
        "add_seq",
        "add_substitute",
        "add_int8",
        "add_uint8",
        "blit",
        "clear",
        "reset",
        "truncate",
        *(f"add_{sign}int16_{end}" for sign in ("", "u") for end in ("le", "be", "ne")),
        *(f"add_int{width}_{end}" for width in (32, 64) for end in ("le", "be", "ne")),
        *(f"add_utf_{kind}_uchar" for kind in ("8", "16le", "16be")),
    ),
    "Queue": _fs("add", "add_seq", "push", "pop", "take", "take_opt", "drop", "clear", "transfer"),
    "Stack": _fs("push", "add_seq", "pop", "pop_opt", "drop", "clear"),
    "Atomic": _fs("set", "exchange", "compare_and_set", "fetch_and_add", "incr", "decr"),
}


def _ocaml_mutation(node):
    """A `<-` store, a `:=` cell write, `incr` / `decr`, or a standard library function that changes its argument."""
    if node.type == "set_expression":
        return "<-"
    if node.type == "assign_operator":
        return ":="
    if node.type != "application_expression" or not node.named_children:
        return None
    path = node.named_children[0]
    if path.type != "value_path":
        return None
    head, _, name = _text(path).rpartition(".")
    if not head:
        return name if name in ("incr", "decr") else None
    # `Stdlib.Array.set`, `MoreLabels.Hashtbl.add`: the module is the last part of the path
    return _text(path) if name in _OCAML_MUTATORS.get(head.rpartition(".")[2], ()) else None


# a handle's property or application data set in place, and a `containers.Map` entry removed (cleanup contract C5b)
_MATLAB_MUTATORS = frozenset({"set", "setappdata", "remove"})


def _matlab_return_channel(assignment) -> bool:
    """True for `out = x` on an output variable the function mentions nowhere but in such bindings: MATLAB's
    `return value` (#2654). A multi-output statement is never one, as in the detector's scope filter."""
    target = assignment.named_children[0]
    if target.type != "identifier":
        return False
    fn = assignment.parent
    while fn is not None and fn.type != "function_definition":
        fn = fn.parent
    output = _child(fn, "function_output") if fn is not None else None
    if output is None:
        return False
    declared = output.named_children[0]
    outputs = {_text(n) for n in (declared.named_children if declared.type == "multioutput_variable" else [declared])}
    name = _text(target)
    if name not in outputs:
        return False
    stack = [_child(fn, "block")]
    while stack:
        node = stack.pop()
        if node is None:
            continue
        stack.extend(node.named_children)
        if node.type != "identifier" or _text(node) != name:
            continue
        if node.parent.type != "assignment" or node.parent.named_children[0] != node:
            return False
    return True


def _matlab_mutation(node):
    """An assignment (MATLAB declares nothing: state_mutation contract, corollary 1), except the return channel, or a
    call that changes its argument. A `name=value` argument and a `for` header are not assignments to the grammar."""
    if node.type == "assignment":
        return None if _matlab_return_channel(node) else "="
    if node.type == "function_call" and node.named_children:
        name = _text(node.named_children[0])
        return name if name in _MATLAB_MUTATORS and _child(node, "arguments") is not None else None
    return None


def _haskell_name(node):
    """The name of the first equation of a function; a `let` / `where` value and a later equation give none."""
    from family_oracle_declarations import _haskell_is_function

    name, prev = node.child_by_field_name("name"), node.prev_named_sibling
    if name is None or node.child_by_field_name("match") is None or not _haskell_is_function(node):
        return None
    again = prev is not None and prev.type == node.type and _same_name(prev, name)
    return None if again else name


def _same_name(node, name) -> bool:
    other = node.child_by_field_name("name")
    return other is not None and other.text == name.text


def _haskell_run(node) -> list:
    """A function's type signature and all its equations: one function to the scan."""
    name = node.child_by_field_name("name")
    run, prev, after = [node], node.prev_named_sibling, node.next_named_sibling
    if prev is not None and prev.type == "signature" and _same_name(prev, name):
        run.append(prev)
    while after is not None and (after.type == "comment" or (after.type == node.type and _same_name(after, name))):
        run.append(after)
        after = after.next_named_sibling
    return run


_FREEZE_ONLY = {
    "haskell": _FreezeReading(
        "haskell", (".hs",), ("function", "bind"), _haskell_name, mutation=_haskell_mutation, pointers=True
    ),
    "ocaml": _FreezeReading("ocaml", (".ml",), ("let_binding",), _ocaml_name, mutation=_ocaml_mutation, pointers=True),
    "ada": _FreezeReading(
        "ada",
        (".adb", ".ads", ".ada"),
        ("subprogram_body", "expression_function_declaration"),
        _ada_name,
        _ada_freeze,
        _ada_mutation,
        pointers=True,
    ),
    "fortran": _FreezeReading(
        "fortran",
        (".f90", ".f95", ".f03", ".f08", ".f", ".for", ".F90", ".F"),
        ("function", "subroutine", "program"),
        _fortran_name,
        _fortran_freeze,
        _fortran_mutation,
        pointers=True,
    ),
    "solidity": _FreezeReading(
        "solidity",
        (".sol",),
        ("function_definition", "constructor_definition", "modifier_definition"),
        _solidity_name,
        _solidity_freeze,
        _solidity_mutation,
    ),
    "objective-c": _FreezeReading(
        "objc",
        (".m", ".mm"),
        ("function_definition", "method_definition"),
        _objc_name,
        _objc_freeze,
        _objc_mutation,
    ),
    "powershell": _FreezeReading(
        "powershell",
        (".ps1", ".psm1"),
        ("function_statement", "class_method_definition"),
        lambda node: _child(node, "function_name", "simple_name"),
        _powershell_freeze,
        _powershell_mutation,
        pointers=True,
    ),
    "perl": _FreezeReading(
        "perl",
        (".pm", ".pl", ".PL", ".t"),
        ("subroutine_declaration_statement", "method_declaration_statement"),
        lambda node: node.child_by_field_name("name"),
        _perl_freeze,
        _perl_mutation,
    ),
    "nim": _FreezeReading(
        "nim", (".nim",), ("routine",), lambda node: _child(node, "symbol"), _nim_freeze, _nim_mutation, pointers=True
    ),
    "zig": _FreezeReading(
        "zig",
        (".zig",),
        ("function_declaration",),
        lambda node: node.child_by_field_name("name"),
        mutation=_zig_mutation,
        pointers=True,
    ),
    "julia": _FreezeReading(
        "julia",
        (".jl",),
        ("function_definition", "macro_definition", "assignment"),
        _julia_name,
        _julia_freeze,
        _julia_mutation,
        pointers=True,
    ),
    "apex": _FreezeReading(
        "apex",
        (".cls", ".trigger"),
        ("method_declaration", "constructor_declaration"),
        lambda node: node.child_by_field_name("name"),
        _apex_freeze,
        _apex_mutation,
    ),
    "r": _FreezeReading("r", (".r", ".R"), ("binary_operator",), _r_name, _r_freeze, _r_mutation, pointers=True),
    "matlab": _FreezeReading(
        "matlab",
        (".m",),
        ("function_definition",),
        lambda node: node.child_by_field_name("name"),
        mutation=_matlab_mutation,
    ),
    "tcl": _FreezeReading(
        "tcl", (".tcl",), ("procedure",), lambda node: _child(node, "simple_word"), _tcl_freeze, _tcl_mutation
    ),
}


def _body_cut_off(node, lines: list[str]) -> bool:
    """True when the next code line is still indented under the routine: the nim grammar ends some routines at the
    doc comment, so the parser never read the body and the function is left unmatched rather than counted as empty."""
    indent = node.start_point[1]
    for line in lines[node.end_point[0] + (node.end_point[1] > 0) :]:
        if line.strip() and not line.lstrip().startswith("#"):
            return len(line) - len(line.lstrip()) > indent
    return False


def _swallows(node) -> bool:
    """True when another method or type is inside the method, which crystal does not allow: after a `{% if %}` macro
    the grammar can lose a method's `end` and read what follows as its body, so the function is left unmatched."""
    stack = list(node.named_children)
    while stack:
        child = stack.pop()
        if child.type in ("method_def", "class_def", "module_def", "struct_def"):
            return True
        stack.extend(child.named_children)
    return False


class FreezeOracle(TreeSitterOracle):
    """An oracle for what the reading gives: `def_freeze_hits`, `state_flux` and `state_pointers`."""

    def __init__(self, spec: Spec, reading: _FreezeReading) -> None:
        super().__init__(spec)
        self.reading = reading
        # the spec skips every common family
        if reading.site:
            self.families += (fts.Family(*fts._FREEZE_FAMILY),)
        if reading.mutation:
            self.families += (fts.Family(*fts._MUTATION_FAMILY),)
        if reading.pointers:
            self.families += (fts.Family(*fts._POINTER_FAMILY),)
        if reading.hidden:
            self.families += (fts.Family(*fts._ENCAPSULATION_FAMILY),)

    def index(self, text: str) -> dict:
        if self._parser is None:
            self._parser = fts.get_parser(self.reading.ts_name)
        root = self._parser.parse(text.encode("utf-8", "surrogateescape")).root_node
        lines = text.split("\n")
        index: dict = {}
        stack = [root]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if not node.is_named or node.type not in self.reading.functions:
                continue
            name = self.reading.name(node)
            if name is None or (self.reading.ts_name == "nim" and _body_cut_off(node, lines)):
                continue
            if self.reading.ts_name == "crystal" and _swallows(node):
                continue
            rows = [node.start_point[0] + 1, name.start_point[0] + 1]
            if self.reading.ts_name == "haskell":  # a scan may key the function by its signature line
                rows += [part.start_point[0] + 1 for part in _haskell_run(node) if part.type == "signature"]
            for line in rows:
                index.setdefault((_text(name), line), node)
        return index

    def count(self, fn):
        n: collections.Counter[str] = collections.Counter()
        tokens: dict = collections.defaultdict(collections.Counter)
        stack = _haskell_run(fn) if self.reading.ts_name == "haskell" else [fn]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            # ada and solidity spell the lock as a bare keyword token
            token = self.reading.site(node) if self.reading.site else None
            if token:
                n["freeze"] += 1
                tokens["freeze"][token] += 1
            written = self.reading.mutation(node) if self.reading.mutation else None
            if written:
                n["mutation"] += 1
                tokens["mutation"][written] += 1
            for address in fts._pointer_sites(self.reading.ts_name, node) if self.reading.pointers else ():
                n["pointer"] += 1
                tokens["pointer"][address] += 1
            marker = self.reading.hidden(node) if self.reading.hidden else None
            for hidden in [marker] if marker else fts._encapsulation_sites(self.reading.ts_name, node):
                n["encapsulation"] += 1
                tokens["encapsulation"][hidden] += 1
        return n, tokens


def register() -> None:
    """Add C++, Dart and the freeze-only languages to family_oracle_ts, and give C its `test` family (idempotent)."""
    fts._ORACLES["c"] = COracle(fts.SPECS["c"])
    fts.SPECS["dart"] = _DART
    fts._ORACLES["dart"] = DartOracle(_DART)
    fts.SPECS["cpp"] = CPP
    fts._ORACLES["cpp"] = CppOracle(CPP)
    for lang, reading in _FREEZE_ONLY.items():
        spec = Spec(
            reading.ts_name,
            reading.exts,
            _fs(*reading.functions),
            _fs(),
            _fs(),
            _fs(),
            _fs(),
            {},
            skip_families=_fs(*(f[0] for f in fts._COMMON_FAMILIES)),
        )
        fts.SPECS[lang] = spec
        fts._ORACLES[lang] = FreezeOracle(spec, reading)
