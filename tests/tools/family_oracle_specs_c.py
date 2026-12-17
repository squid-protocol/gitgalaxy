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


def register() -> None:
    """Add C++ to family_oracle_ts (idempotent)."""
    fts.SPECS["cpp"] = CPP
    fts._ORACLES["cpp"] = CppOracle(CPP)
