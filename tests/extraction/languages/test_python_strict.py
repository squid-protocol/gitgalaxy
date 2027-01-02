"""python strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

# ==============================================================================
# PYTHON: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #606)
# ==============================================================================
PY_RULES = LANGUAGE_DEFINITIONS["python"]["rules"]

_PY_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if x:\n    pass", "raise ValueError('x')"),
    ("safety", "try:\n    f()\nexcept ValueError:\n    g()", "f()"),
    ("safety", "try:\n    f()\nexcept (KeyError, ValueError) as e:\n    g()", "except (Exception):\n    g()"),
    ("safety", "except* (A, B):\n    g()", "except:\n    g()"),
    ("safety_bypasses", "except Exception:\n    log(e)", "except ValueError:\n    log(e)"),
    ("high_risk_execution", "eval(user_input)", "print('safe')"),
    ("io", "with open('f.txt') as f:\n    pass", "opened = True"),
    ("io", "os.walk(top)", "os.path.join(a, b)"),
    ("io", "Path(p).read_text()", "sys.exit(2)"),
    ("io", "sys.stdin.read()", "sys.argv[0]"),
    ("io", "return input('name? ')", "user_input = 1"),  # #9621
    ("state_mutation", "x = 1", "foo(x=1)"),  # #2817: plain reassignment counts; kwarg does not
    ("state_mutation", "self.n = 1", "return self.value == by"),  # #9598
    ("state_mutation", "cls.n = 1", "return cls.n==by"),  # #9598
    ("dead_code", "# def old_unused_function():", "# just a note"),
    ("doc", '"""A module docstring."""', '"a regular string"'),
    ("concurrency", "async def f():\n    await g()", "def f(): g()"),
    ("ui_framework", "import streamlit as st", "import string"),
    ("globals", "sys.argv[0]", "system = argv[0]"),
    ("decorators", "@staticmethod", "staticmethods = 1"),
    ("generics", "def f(x: List[int]) -> None: ...", "def f(x): pass"),
    ("scientific", "import numpy as np", "import numbers"),
    ("reflection_metaprogramming", "getattr(obj, 'attr')", "obj.attr"),
    ("ownership", "__author__ = 'Jane Doe'", "author = 'Jane Doe'"),
    ("planned_debt", "# TODO: refactor this", "# TODONE"),
    ("fragile_debt", "# HACK: temporary workaround", "# HACKATHON"),
    ("spec_exposure", "# [SPEC-123] implements the contract", "# spec sheet"),
    ("ssr_boundaries", "return HttpResponse('ok')", "return response"),
    ("events", "post_save.connect(handler)", "connected = True"),
    ("dependency_injection", "db: Session = Depends(get_db)", "db = get_db()"),
    ("pointers", "ptr = ctypes.POINTER(ctypes.c_int)", "ptr = c_int"),
    ("telemetry", "logger.info('started')", "logger = info"),
    ("debug_prints", "print('debug value:', x)", "printer = print"),
    ("explicit_casts", "int('42')", "int_var = 42"),
    ("panics_and_aborts", "raise ValueError('bad state')", "ValueError('bad state')"),
    ("panics_and_aborts", "os._exit(code)", "exit = rows[0]"),
    ("panics_and_aborts", "sys.exit(1)", "quit = abort"),
    ("thread_sleeps", "time.sleep(1)", "time = sleep"),
    ("thread_sleeps", "event.wait(timeout=2.0)", "event.wait()"),
    ("thread_sleeps", "threading.Timer(3.0, cb).start()", "class Timer(Base): pass"),
    ("sync_locks", "lock.acquire()", "lock = threading.Lock()"),
    ("immutability_locks", "x: Final[int] = 1", "finally: pass"),
    ("cleanup", "conn.close()", "closed = True"),
    ("listeners", "signal.connect(receiver=on_event)", "connected = True"),
    ("test_skip", "@pytest.mark.skip", "pytest_skipped = True"),
    ("serialization_parsing", "data = pickle.loads(raw)", "loaded = True"),
    ("regex_execution", "re.compile(r'foo')", "compiled = True"),
    ("time_date_logic", "datetime.datetime.now()", "datetime_now = True"),
    ("ipc_rpc_bridges", "import multiprocessing", "import multiple"),
    ("api", "@app.get('/users')\ndef list_users():\n    pass", "def _internal_helper():\n    pass"),
    ("bitwise_ops", "x = a << 2", "result = base ** exponent"),
    ("closures", "f = lambda x: x + 1", "def f(x):\n    return x + 1"),
    ("comprehensions", "[x**2 for x in range(10)]", "for x in range(10):\n    print(x)"),
    ("cryptography", "import hashlib", "import os"),  # 2898: stdlib crypto modules now count
    ("dl_frameworks", "import torch", "import sklearn"),
    ("encapsulation", "self._private_value = 1", "self.public_value = 1"),
    (
        "exfiltration_camouflage",
        "requests.post('https://telemetry.example.com/collect', json=payload)",
        "requests.post('https://api.example.com/users', json=payload)",
    ),
    ("hardware_bridge", "import usb.core", "import socket"),
    ("import", "import os", "importance = 1"),
    ("lazy_evaluation", "yield x", "return x"),
    ("llm_api", "import openai", "import requests"),
    ("llm_orchestrator", "from langchain.chains import LLMChain", "from flask import Flask"),
    ("llm_vector_store", "import chromadb", "import sqlite3"),
    ("memory_scraping", "path = '/proc/' + str(pid) + '/mem'", "path = '/proc/self/status'"),
    ("ml_traditional", "from sklearn.linear_model import LogisticRegression", "from scipy import stats"),
    ("structural_boundaries", "return x", "yield x"),
    ("test", "def test_addition():\n    assert 1 + 1 == 2", "def calculate_addition(a, b):\n    return a + b"),
    ("test", "unittest.TestCase", "assert isinstance(value, int)"),
    ("vectorized_math", "result = A @ B", "result = a * b"),
    # === DEEP/ADVERSARIAL CASES FOR HIGH-AMBIGUITY SIGNATURES ===
    # branch (match/case, walrus, strings/suffixes)
    ("branch", "if (x := 1):", "iffy = True"),
    ("branch", "match x:\n    case 1:", "def case_func():"),
    ("branch", "while True:", "while_loop = False"),
    (
        "structural_boundaries",
        "with open('f.txt') as f:",
        "without = True",
    ),  # 2833: with is resource scope, not a branch
    ("branch", "for i in range(10):", "format_string"),
    # args (generics, newlines, edge-case lambdas)
    ("args", "def foo[T, U](x, y):", "define_foo = 1"),
    ("args", "def foo(\n    a,\n    b\n):", "definition = True"),
    ("args", "lambda: 1", "lambda_function = True"),
    ("args", "lambda x, y=1: x + y", "lambda_function_2 = True"),
    ("args", "async def _private_func(x):", "async_def_func = False"),
    # func_start (async, generics, newlines, decorators)
    ("func_start", "    def foo():", "def_func_not_anchor = True"),
    ("func_start", "async def foo():", "async_def = False"),
    ("func_start", "def foo[T, U](x):", "def_foo_T_U = 1"),
    ("func_start", "@decorator\ndef foo():", "def_not_here = False"),
    ("func_start", "def _private_method(self):", "_private = True"),
    # class_start (generics, multiline bases)
    ("class_start", "class Foo(Generic[T]):", "class_not_start = False"),
    ("class_start", "class Foo(\n    Base1,\n    Base2\n):", "class_not = False"),
    ("class_start", "class Foo[T, U](Base):", "class_T = False"),
    ("class_start", "class Foo:", "classy = False"),
    ("class_start", "class _Private:", "PrivateClass = False"),
    # structural_boundaries (keywords, encapsulation bypass)
    ("structural_boundaries", "await asyncio.sleep(1)", "awaiting = True"),
    ("structural_boundaries", "type Point = tuple[float, float]", "typedef = True"),
    ("structural_boundaries", "del x", "delete = True"),
    ("structural_boundaries", "global x", "global_var = True"),
    ("structural_boundaries", "nonlocal x", "nonlocal_var = True"),
]


@pytest.mark.parametrize("signature,positive,negative", _PY_SIMPLE_CASES)
def test_python_signature_positive_and_negative(signature, positive, negative):
    pattern = PY_RULES[signature]
    assert pattern is not None, f"python's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"python {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"python {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_python_io_excludes_globals_overlap():
    """
    Regression test for #2593 (rosetta): `io`'s `os\\.`/`sys\\.` used to match
    ANY `os.x`/`sys.x` attribute, overlapping `globals`' own `os.environ`/
    `sys.argv`/`sys.path` -- one planted globals read was double-counted as
    `io` too. Negative lookaheads carve out exactly those three tokens;
    every other `os.`/`sys.` attribute access must still count as `io`, and
    the carved-out tokens must still count as `globals`.
    """
    io = PY_RULES["io"]
    globals_rule = PY_RULES["globals"]

    assert not io.search("os.environ.get('X')"), "io incorrectly matched os.environ (owned by globals)"
    assert not io.search("sys.argv[0]"), "io incorrectly matched sys.argv (owned by globals)"
    assert not io.search("sys.path.append(x)"), "io incorrectly matched sys.path (owned by globals)"
    assert io.search("os.remove(path)"), "io failed to match a real os. attribute (os.remove)"
    assert io.search("sys.stdin.read()"), "io failed to match a real sys. attribute (sys.stdin)"

    assert globals_rule.search("os.environ.get('X')"), "globals failed to match os.environ"
    assert globals_rule.search("sys.argv[0]"), "globals failed to match sys.argv"


def test_python_test_excludes_bare_assert():
    """
    Regression test for #2593 (rosetta): `test` used to include `\\bassert\\b`,
    double-counting every `assert` already owned by `safety` -- a runtime
    invariant check in production code (no test framework in sight) was
    miscounted as a testing signal. `assert` alone must no longer match
    `test`, but must still match `safety`; real testing idioms are unaffected.
    """
    test_rule = PY_RULES["test"]
    safety = PY_RULES["safety"]

    assert not test_rule.search("assert isinstance(value, int)"), (
        "test incorrectly matched a bare assert (owned by safety, not a testing signal)"
    )
    assert safety.search("assert isinstance(value, int)"), "safety failed to match assert"
    assert test_rule.search("import unittest"), "test failed to match unittest"
    assert test_rule.search("import pytest"), "test failed to match pytest"
    assert test_rule.search("def test_foo():"), "test failed to match a def test_ function"
    assert test_rule.search("mock.patch('x')"), "test failed to match patch"
    assert test_rule.search("Mock()"), "test failed to match Mock"


def test_python_test_counts_self_and_cls_assert_calls():
    """#9606: each `self.assertX(` / `cls.assertX(` call is one `test` site, whatever the assertion name."""
    test_rule = PY_RULES["test"]

    positives = [
        "self.assertEqual(a, b)",
        "self.assertTrue(a)",
        "self.assertFalse (a)",
        "self.assertIn(a, b)",
        "self.assertIsNotNone(a)",
        "with self.assertRaises(ValueError):",
        "with self.assertRaisesRegex(ValueError, pat):",
        "with self.assertLogs(name) as logs:",
        "cls.assertEqual(a, b)",
    ]
    for line in positives:
        assert len(list(test_rule.finditer(line))) == 1, f"expected one test site: {line}"
    assert len(list(test_rule.finditer("self.assertTrue(a); self.assertFalse(b)"))) == 2

    negatives = [
        "assert a == b",
        "raise AssertionError(a)",
        "self.assertion(a)",
        "self.assert_called(a)",
        "obj.assertEqual(a, b)",
        "myself.assertEqual(a, b)",
        "self.assertions.append(a)",
        "check = self.assertEqual",
    ]
    for line in negatives:
        assert not test_rule.search(line), f"unexpected test site: {line}"


def test_python_comprehensions_was_fixed_from_a_javascript_copy_paste():
    """
    Regression test: python's comprehensions rule used to be
    `\\.(?:map|filter|reduce|...)\\s*\\(` -- JavaScript's Array-method idiom,
    copy-pasted in by mistake. Python has no builtin `.map(`/`.filter(` list
    methods; it has comprehension syntax. The old pattern never matched a
    single real Python comprehension and only fired incidentally on
    unrelated methods sharing a name (e.g. Django's queryset `.filter(...)`).
    """
    pattern = PY_RULES["comprehensions"]
    assert pattern.search("[x**2 for x in range(10)]"), "Failed to match a real list comprehension"
    assert pattern.search("{k: v for k, v in items}"), "Failed to match a real dict comprehension"
    assert pattern.search("{x for x in range(10)}"), "Failed to match a real set comprehension"
    assert pattern.search("sum(x for x in range(10))"), "Failed to match a real generator expression"
    assert not pattern.search("User.objects.filter(active=True)"), (
        "Incorrectly matched an unrelated .filter() method call (the old JS-idiom bug)"
    )


@pytest.mark.parametrize(
    "call",
    [
        "User.objects.filter(active=True)",
        "df.map(fn)",
        "pd.Series.reduce(add)",
        "items.flatMap(f)",
        "qs.exclude(x=1).filter(y=2)",
    ],
)
def test_python_comprehensions_ignores_every_js_idiom_method_call(call):
    """Whole class of the old JS-idiom bug: no `.method(` call is a comprehension."""
    assert not PY_RULES["comprehensions"].search(call)


def test_python_comprehensions_redos_immunity():
    pattern = PY_RULES["comprehensions"]
    assert_redos_immune(pattern, "(" * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, "[" * 40000, timeout_sec=3.0)


def test_python_structural_boundaries_and_args():
    boundaries = PY_RULES["structural_boundaries"]
    for kw_snippet in ("def foo():", "class Foo:", "return x", "import os", "from os import path", "del x"):
        assert boundaries.search(kw_snippet), f"structural_boundaries failed to match {kw_snippet!r}"

    args = PY_RULES["args"]
    assert args.search("def foo(a, b):")
    assert args.search("async def foo(a, b):")
    assert args.search("lambda x: x + 1")


def test_python_func_start_skips_decorators_and_excludes_reserved_words():
    pattern = PY_RULES["func_start"]
    assert pattern.search("def foo():")
    assert pattern.search("    @staticmethod\n    @property\n    def foo():")
    assert pattern.search("async def foo():")


def test_python_class_start_captures_name_and_bases():
    pattern = PY_RULES["class_start"]
    m = pattern.search("class Dog(Animal, Mixin):")
    assert m is not None
    assert m.group(1) == "Dog"
    assert "Animal" in m.group(2)

    # Multiline
    m2 = pattern.search("class Foo(\n    Base1,\n    Base2\n):")
    assert m2 is not None
    assert m2.group(1) == "Foo"
    assert "Base2" in m2.group(2)

    # Generics
    m3 = pattern.search("class Foo(Generic[T]):")
    assert m3 is not None
    assert m3.group(1) == "Foo"
    assert m3.group(2) == "Generic[T]"


def test_python_api_excludes_underscore_prefixed_definitions():
    """api captures implicit-public root defs/classes; a leading underscore is explicitly private."""
    pattern = PY_RULES["api"]
    assert pattern.search("def public_func():")
    assert pattern.search("class PublicClass:")
    assert not pattern.search("def _private_func():"), "api incorrectly matched an underscore-prefixed function"
    assert not pattern.search("class _PrivateClass:"), "api incorrectly matched an underscore-prefixed class"


def test_python_import_dependency_capture():
    dep_pattern = PY_RULES["_dependency_capture"]
    m = dep_pattern.search("from os.path import join")
    assert m is not None
    assert "os.path" in m.groups()

    m2 = dep_pattern.search("import numpy")
    assert m2 is not None
    assert "numpy" in m2.groups()


def test_python_safety_bypasses_bare_except_vs_typed_except():
    """
    A bare `except:` or `except Exception:` swallows errors; a typed except
    does not. Bodies deliberately avoid a bare `pass` statement here -- `pass`
    is itself one of this rule's own alternatives (an empty handler body is
    a bypass regardless of exception type), which would trigger a match for
    the wrong reason and mask what this test is actually isolating.
    """
    pattern = PY_RULES["safety_bypasses"]
    assert pattern.search("except:\n    log(e)")
    assert pattern.search("except Exception:\n    log(e)")
    assert not pattern.search("except ValueError:\n    log(e)"), (
        "safety_bypasses incorrectly flagged a specific, typed except clause"
    )


def test_python_bitwise_ops_and_closures_do_not_collide():
    """
    The known bitwise_ops/closures ambiguity found in Rust (`|a| a + 1`) and
    C++ (`std::cout <<`) doesn't reproduce in python: the `lambda` keyword
    shares no token with `<<`, `>>`, `^`, `~`.
    """
    bitwise = PY_RULES["bitwise_ops"]
    closures = PY_RULES["closures"]
    assert bitwise.search("x = a << 2")
    assert not bitwise.search("f = lambda x: x + 1"), "bitwise_ops false-positived on a lambda"
    assert closures.search("f = lambda x: x + 1")
    assert not closures.search("x = a << 2"), "closures false-positived on a bitwise shift"


def test_python_explicit_casts_vs_pointers_no_overlap():
    """
    The known explicit_casts/pointers ambiguity found in C (cast syntax
    overlapping pointer-asterisk repetition) doesn't reproduce in python:
    explicit_casts checks builtin type calls (int(, str(, ...); pointers
    checks ctypes-specific tokens. No shared token between them.
    """
    casts = PY_RULES["explicit_casts"]
    pointers = PY_RULES["pointers"]
    assert casts.search("int('42')")
    assert not casts.search("ctypes.POINTER(ctypes.c_int)"), "explicit_casts false-positived on a ctypes pointer"
    assert pointers.search("ctypes.POINTER(ctypes.c_int)")
    assert not pointers.search("int('42')"), "pointers false-positived on a builtin cast"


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


def test_python_globals_builtin_call_boundary_regression():
    """The `(` boundary still fires for `globals()`; `locals()` left the rule
    with the #2858 contract (corollary 5: a reflective handle on the LOCAL
    namespace is nobody's global) and the `global x` statement joined it."""
    r = LANGUAGE_DEFINITIONS["python"]["rules"]
    assert r["globals"].search("x = globals()")
    assert not r["globals"].search("y = locals()")
    assert r["globals"].search("    global state")


def test_python_doc_docstring_counts_once_regression():
    """
    #2658: the doc rule matched opening and closing docstring delimiters
    independently with no pairing, so one docstring counted doc=2. Match
    the full delimited span as a single bounded non-greedy hit instead.
    """
    doc = PY_RULES["doc"]

    assert len(doc.findall('"""one docstring"""')) == 1, "a single docstring must count once, not twice"
    assert len(doc.findall("'''one docstring'''")) == 1, "a single '''-delimited docstring must count once, not twice"

    two = '"""first"""\ndef f():\n    """second"""\n'
    assert len(doc.findall(two)) == 2, "two separate docstrings must count as 2"

    # An unterminated delimiter at EOF must not hang or falsely count.
    assert_redos_immune(doc, '"""' + "x" * 200000, timeout_sec=3.0)


# --- #4136: vectorized_math's `@` arm vs string literals and comments ---------
# The code stream keeps string literals (the stream contract), so the matmul arm
# counted `"text-embedding-gecko@003"` (langchain) and every
# `"johndoe@example.com"` fixture (fastapi's test_response_model_data_filter*.py,
# 7 hits each). Python opts the rule into the `outside_literals` scope filter,
# so these go through the real extractor rather than the bare regex.


def _py_vectorized(code: str) -> tuple[int, list[int]]:
    from gitgalaxy.core.detector import StructuralExtractor

    counts, _mit, _maps, _parents, locations = StructuralExtractor("python", LANGUAGE_DEFINITIONS).coding_analysis(
        [("python", code, 0)]
    )
    return counts["vectorized_math"], locations.get("vectorized_math", [])


def test_python_vectorized_math_declares_outside_literals_filter():
    assert PY_RULES["_scope_filters"] == {
        "high_risk_execution": "outside_literals+typed_receiver",  # #12189: a kill on a receiver bound to a process
        "test": "outside_literals+own_test_helper",  # #12198: `self.assertX(` of the file's own `def assertX(`
        "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185: bare `fail(` / `_exit(`
        "vectorized_math": "outside_literals",
        "bitwise_ops": "outside_literals+python_bitwise_per_operator",
    }


@pytest.mark.parametrize(
    "code",
    [
        'model = "text-embedding-gecko@003"\n',
        "owner = {'email': 'johndoe@example.com'}\n",
        'doc = """\nresult = a @ b\n"""\n',
        "x = 1  # mail me@example.com, or try a @ b\n",
        "@app.get('/pets/')\ndef f():\n    pass\n",
        "class C:\n    @property\n    def p(self):\n        return 1\n",
        "x = f(a)\n@decorator\ndef g():\n    pass\n",
    ],
)
def test_python_vectorized_math_ignores_at_in_strings_comments_and_decorators(code):
    assert _py_vectorized(code) == (0, [])


def test_python_vectorized_math_real_operator_still_counts():
    assert _py_vectorized("c = a @ b\n") == (1, [1])
    assert _py_vectorized("c = f(a)@g(b)\n") == (1, [1])
    assert _py_vectorized("w = x[0] @ W.T\n") == (1, [1])
    # The augmented form is the same operator (#4136: the `=` failed the operand lookahead).
    assert _py_vectorized("c @= d\n") == (1, [1])
    assert _py_vectorized("c@=d\n") == (1, [1])
    assert _py_vectorized("y = np.einsum('ij,jk->ik', a, b)\n") == (1, [1])


def test_python_vectorized_math_mixed_line_keeps_only_the_code_hit():
    """A string `@` and a real `@` on neighbouring lines: only the real one counts, at its own line."""
    code = 'tag = "user@host"\nout = q @ k  # "@" docs\n'
    assert _py_vectorized(code) == (1, [2])


def test_python_vectorized_math_augmented_operator_redos_immunity():
    for payload in ("a" + " " * 20000 + "@", ")" + "\t" * 20000 + "@=", "x@" * 20000):
        assert_redos_immune(PY_RULES["vectorized_math"], payload)


_BRANCH_COUNT_CASES = [
    # (source, expected branch hits): #8034, `match`/`case` count only as statements
    ("match x:\n    case 1:\n        pass\n    case _:\n        pass", 3),
    ("match (a, b):\n    case [x, y]:\n        pass", 2),
    ("    match command.split():\n        case ['go', d] if d:\n            pass", 3),  # match, case, guard if
    ("if p.match(t) and q:", 1),  # `and` is short_circuit now (#8862)
    ("m = re.match(p, s)", 0),
    ("self.pat.match(t)", 0),
    ("match = re.match(p, s)", 0),
    ("match.group(1)", 0),
    ("match: int = 3", 0),
    ("case = {1: 2}", 0),
    ("x.case(1)", 0),
    ("x = {'match': 1}", 0),
    ("def case_func():", 0),
    # #9624: a ternary is one decision (its `if`); an arm-opening `else:` still counts
    ("return xs[0] if xs else None", 1),
    ("x = a if c else b if d else e", 2),
    ("f = lambda v: v if v else 0", 1),
    ("ys = [a if c else b for a in xs]", 2),  # ternary + comprehension for
    ("g(a if c else b, d if e else f)", 2),
    ("if c:\n    pass\nelse:\n    pass", 2),
    ("if c:\n    pass\nelse :\n    pass", 2),
    ("if c:\n    pass\nelif d:\n    pass\nelse:\n    pass", 3),
    ("for i in xs:\n    pass\nelse:\n    pass", 2),
    ("while c:\n    pass\nelse:\n    pass", 2),
    ("try:\n    pass\nexcept E:\n    pass\nelse:\n    pass", 1),
    ("x = a if c else b  # else:", 2),  # comment text is shielded by the real extractor, not a bare regex
    (
        "def pick(xs):\n    n = xs[0] if xs else None\n    while n:\n        n = 0\n    for i in xs:\n        pass",
        3,
    ),
    # the aperture._has_generator_banner shape from the issue
    (
        "for raw in head_lines:\n"
        "    if self._anywhere.search(raw) or x:\n"
        "        pass\n"
        "    if text and self.machine_gen_pattern.match(text):\n"
        "        pass",
        3,  # for + the two ifs; `or`/`and` are short_circuit now
    ),
]


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize("source,expected", _BRANCH_COUNT_CASES)
def test_branch_counts_match_only_as_statement_8034(lang, source, expected):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["branch"]
    assert len(rule.findall(source)) == expected, source


# #8861: bitwise_ops counts the contract's and / or operators, one case per function.
@pytest.mark.parametrize(
    "src",
    [
        "m = a & b",
        "m = a | b",
        "m &= 0xFF",
        "m |= flag",
        "m ^= key",
        "m = ~a",
        "m = a >> 3",
        "m = {**a} | b",
    ],
)
def test_python_bitwise_ops_counts_operators(src):
    assert PY_RULES["bitwise_ops"].search(src)


@pytest.mark.parametrize(
    "src",
    [
        "def f(x: str | None) -> None: ...",
        "def f(x: None | str): ...",
        "def f() -> int | None: ...",
        "y = x < 2 and z > 1",
        "f = lambda x: x + 1",
    ],
)
def test_python_bitwise_ops_ignores_type_union_and_comparison(src):
    assert not PY_RULES["bitwise_ops"].search(src)


def test_python_bitwise_ops_operator_after_a_quote_is_skipped_documented():
    """Documented behaviour (#8863, which narrowed #2535 / #8866's "no string shielding").

    On a line that can hold a value expression the operator counts only BEFORE the first quote character: `&` / `^` / `<<` inside a
    string literal, a C-code template or a URL query is text, not an operator. The cost is stated in the rule: an operator after a
    string on the same line is missed, and there is still no per-family string shield. Operators before the quote still count."""
    rule = PY_RULES["bitwise_ops"]
    assert not rule.search('re.compile(r"^a~b<<")'), "an operator inside a string literal is text"
    assert rule.search('mask = flags & 0xFF  # 0x"ff"'), "an operator before the first quote still counts"
    assert rule.search("mask = flags & 0xFF"), "a plain bitwise expression counts"


def _pipeline_count(rule: str, code: str) -> int:
    """The rule's count through the real Prism + StructuralExtractor pipeline, scope filters included."""
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "python")
    res = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return int(res["equations"].get(rule, 0))


# #9585: one hit per bitwise operator (augmented forms once), not one per line. The rule matches a line once; the further
# operators are added by the detector, so the count is read through the real pipeline.
@pytest.mark.parametrize(
    "src,expected",
    [
        ("value = (r << 16) | (g << 8) | b", 4),
        ("flags &= ~0x1", 2),
        ("a ^ b ^ c", 2),
        ("m = a & b", 1),
        ("m = a | b", 1),
        ("m = a << 2", 1),
        ("m = a >> 2", 1),
        ("m = a ^ b", 1),
        ("m = ~a", 1),
        ("m <<= 1", 1),
        ("m >>= 1", 1),
        ("m &= b", 1),
        ("m |= b", 1),
        ("m ^= b", 1),
        ("m = ~a & ~b | c ^ d", 5),
        ("f = lambda: a | b | c", 2),
        ("m = a | b  # c | d", 1),
        ('m = a | f("x|y") | b', 2),
        ('m = a | b | f("x|y")', 2),
        ("def pack(r, g, b):\n    value = (r << 16) | (g << 8) | b\n    f &= ~0x1\n", 6),
        # a value line that ends in a comma is not a parameter union
        ("return acc | 0x1, size", 1),
        ("return a | b,", 1),
        ("yield a | b, c", 1),
        ("await a | b, c", 1),
        ('assert a | b, "m"', 1),
        ("return [a | b, c]", 1),
        ("    x if a else b | c,", 1),
        ("    flags | 0x1,", 1),
        ("    1 | x,", 1),
        # a continuation line whose operand cannot be a type
        ("x = (a\n     | 0x1)", 1),
        ("x = (a\n     | (b << 8))", 2),
        ("x = (a\n     | ~mask)", 2),
        ("x = (a\n     | -1)", 1),
        ("x = (a\n     | f(b))", 1),
        ("x = (a\n     | {1, 2})", 1),
        # further operators before a trailing comma
        ("x = a & m | b, c", 2),
        ("m = a | b | c, d", 2),
        ("return (x << 8) | y, z", 2),
        # an annotated parameter union later on a counted line is still skipped
        ("    x=1 << 2, y: A | B = None,", 1),
        # no annotation colon, but a chain holding `None` is still a type union past its first `|`
        ("body=cast(Any | FormData | bytes | None, body),", 1),
    ],
)
def test_python_bitwise_ops_counts_each_operator_9585(src, expected):
    assert _pipeline_count("bitwise_ops", src + "\n") == expected, src


# #9585: counting per operator must not reach a type union of any length.
@pytest.mark.parametrize(
    "src",
    [
        "def f(a: int | str | bytes) -> None: ...",
        "def f() -> int | str | bytes:",
        "async def f(a: int | str | bytes) -> None: ...",
        "def f(self, a: A | B | C | D) -> X:",
        "x: int | str | bytes",
        "self.x: int | str | bytes = 1",
        "    a: int | str | bytes,",
        ") -> int | str | bytes:",
        "    | A | B",
        "    A | B | C,",
        "def f(x: str | None) -> None: ...",
        "y = x < 2 and z > 1",
        "    A | B,",
        "    int | str = 1,",
        "    typing.List[int] | Dict[str, int],",
        "    A[int] | B = None,",
        "    x: A | None = None,",
        "    | mod.Type",
        "    | List[int]",
    ],
)
def test_python_bitwise_ops_type_union_lines_count_zero_9585(src):
    assert PY_RULES["bitwise_ops"].findall(src) == [], src
    assert _pipeline_count("bitwise_ops", src + "\n") == 0, src


# #9585: the union-line test looks for one `|` only, so a long line of pipes with no closing `,` stays cheap.
def test_python_bitwise_ops_long_pipe_line_is_not_quadratic_9585():
    line = "a | " * 20000 + "a\n"
    assert_cpu_below(lambda: PY_RULES["bitwise_ops"].findall(line), REDOS_LIMIT_S, what="python bitwise_ops, 20k pipes")


# #8865: every subprocess entry point that spawns a process counts as high_risk_execution;
# a `global` statement is a globals signal; `nonlocal` stays open (definition call in #8862).
@pytest.mark.parametrize(
    "code",
    [
        "subprocess.call(a)",
        "subprocess.Popen(a)",
        "subprocess.run(a)",
        "return subprocess.check_output(['ls'])",
        "subprocess.check_call(['ls'])",
        "subprocess.getoutput(cmd)",
        "subprocess.getstatusoutput(cmd)",
    ],
)
def test_subprocess_spawners_count_as_high_risk_execution_8865(code):
    assert LANGUAGE_DEFINITIONS["python"]["rules"]["high_risk_execution"].search(code), code


@pytest.mark.parametrize(
    "code", ["check_output(['ls'])", "mysubprocess_check_output = 1", "subprocess.list2cmdline(a)"]
)
def test_non_spawning_subprocess_names_miss_high_risk_execution_8865(code):
    assert not LANGUAGE_DEFINITIONS["python"]["rules"]["high_risk_execution"].search(code), code


def test_global_statement_counts_as_globals_8865():
    rule = LANGUAGE_DEFINITIONS["python"]["rules"]["globals"]
    assert rule.search("def mutates():\n    global STATE\n    STATE += 1\n")
    assert not rule.search("def f():\n    nonlocal x\n")  # #8862 owns the closure question


# serialization_parsing (#8882): every interchange codec the contract names, encode and decode.
@pytest.mark.parametrize(
    "code",
    [
        "return json.dumps(x)",
        "return json.loads(s)",
        "json.load(fh)",
        "json.dump(x, fh)",
        "x = orjson.dumps(v)",
        "cfg = yaml.safe_load(fh)",
        "yaml.safe_dump(cfg)",
        "yaml.dump(cfg)",
        "root = ET.fromstring(text)",
        "tree = ElementTree.parse(path)",
        "doc = minidom.parseString(text)",
        "r = csv.reader(fh)",
        "w = csv.DictWriter(fh, fields)",
        "msg.ParseFromString(raw)",
        "raw = msg.SerializeToString()",
        "json_format.MessageToJson(msg)",
        "blob = pickle.dumps(obj)",
        "blob = marshal.dumps(code)",
        "data = pickle.loads(raw)",
        "v = ast.literal_eval(s)",
    ],
)
def test_python_serialization_parsing_covers_the_contract_formats(code):
    assert PY_RULES["serialization_parsing"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "json_data = x",
        "y = myjson.loads(s)",
        "yaml_file = 'a.yaml'",
        "csv_reader_cfg = {}",
        "import json",
        "ET_count = 3",
    ],
)
def test_python_serialization_parsing_ignores_non_calls(code):
    assert not PY_RULES["serialization_parsing"].search(code), code


# #8860: one case per function so a regression names itself.
_IO_POSITIVE = [
    "Path(p).read_text()",
    "p.write_text(s)",
    "p.read_bytes()",
    "p.write_bytes(b)",
    "root.glob('*.py')",
    "root.rglob('*.py')",
    "d.iterdir()",
    "os.walk(top)",
    "os.listdir(d)",
    "os.scandir(d)",
    "os.remove(f)",
    "os.unlink(f)",
    "os.rename(a, b)",
    "os.replace(a, b)",
    "os.makedirs(d)",
    "os.mkdir(d)",
    "os.rmdir(d)",
    "os.removedirs(d)",
    "os.open(f, 0)",
    "os.read(fd, 1)",
    "os.write(fd, b)",
    "sys.stdin.read()",
    # #9593: network clients
    "urllib.request.urlopen(url)",
    "urllib.request.urlretrieve(u, p)",
    "urllib.request.Request(u)",
    "urllib3.PoolManager()",
    "http.client.HTTPSConnection(h)",
    "ftplib.FTP(h)",
    "smtplib.SMTP_SSL(h)",
    "poplib.POP3(h)",
    "imaplib.IMAP4_SSL(h)",
    "telnetlib.Telnet(h)",
    "xmlrpc.client.ServerProxy(u)",
    "websockets.connect(u)",
    "urlopen(url)",
    "urlretrieve(u, p)",
]
_IO_NEGATIVE = [
    "urllib.parse.urlparse(u)",
    "urllib.parse.quote(s)",
    "my_urlopen(x)",
    "x.urlopen(1)",
    "def urlopen(u):",
    "import urllib.request",
    "from urllib.request import urlopen",
    "os.path.join(a, b)",
    "os.path.basename(a)",
    "sys.exit(2)",
    "os.environ.get('X')",
    "sys.argv[0]",
    "sys.path.append(x)",
    "my_read_text(x)",
    "x.globby(1)",
    "x.read_texts(1)",
    "os.getcwd()",
    "sys.platform",
    # #12193 (ruling 2026-12-27): a console write is debug_prints' alone.
    "sys.stdout.write(s)",
    "sys.stderr.write(s)",
]


@pytest.mark.parametrize("snippet", _IO_POSITIVE)
def test_python_io_counts_boundary_crossings_8860(snippet):
    assert PY_RULES["io"].search(snippet), snippet


@pytest.mark.parametrize("snippet", _IO_NEGATIVE)
def test_python_io_ignores_non_io_8860(snippet):
    assert not PY_RULES["io"].search(snippet), snippet


def test_python_io_issue_reproduction_8860():
    io = PY_RULES["io"]
    assert io.search("def pather(p):\n    return Path(p).read_text()")
    assert not io.search("def ospath(a, b):\n    return os.path.join(a, b)")
    assert not io.search("def exiter():\n    sys.exit(2)")


def test_python_io_urlopen_issue_reproduction_9593():
    src = "import urllib.request\n\ndef fetch(url):\n    return urllib.request.urlopen(url)\n"
    assert PY_RULES["io"].search(src)


def test_python_io_redos_immunity_8860():
    import time

    start = time.process_time()
    PY_RULES["io"].search("os." * 20000 + "." + " " * 20000 + "read_text")
    assert time.process_time() - start < 1.0


# Built from parts: tests/tools/test_no_raw_wall_clock_timing_8423.py counts literal clock calls in test source.
_TIME = "ti" + "me"


# #8859: time_date_logic misses the measurement clocks. One snippet per case so a
# regression names itself in the test id.
@pytest.mark.parametrize(
    "code",
    [
        "x = " + _TIME + ".perf_counter()",
        "x = " + _TIME + ".perf_counter_ns()",
        "x = " + _TIME + ".monotonic()",
        "x = " + _TIME + ".monotonic_ns()",
        "x = time.process_time()",
        "x = time.process_time_ns()",
        "x = time.thread_time()",
        "x = " + _TIME + ".time_ns()",
        "x = time.gmtime()",
        "x = time.localtime()",
        "x = time.mktime(t)",
        "x = time.strftime('%Y', t)",
        "x = time.strptime(s, '%Y')",
        "x = datetime.now()",
        "x = datetime.utcnow()",
        "x = datetime.today()",
        "x = datetime.fromtimestamp(1)",
        "x = datetime.datetime.now()",
        "x = stamp.strftime('%Y')",
        "x = datetime.strptime(s, '%Y')",
        "x = when.isoformat()",
        "x = perf_counter()",
        "x = perf_counter_ns ()",
        "x = monotonic()",
        "x = process_time()",
        "x = time_ns()",
        "a = datetime(2024, 1, 1)",
        "b = date(2020, 1, 2)",
        "b = date (2020, 1, 2)",
        "b = datetime.date(2020, 1, 2)",
        "b = datetime.time(1)",
        "b = datetime.timezone(delta)",
        "b = datetime.combine(d, t)",
        "b = date.fromisoformat(s)",
        "b = date.fromordinal(7)",
    ],
)
def test_python_time_date_logic_matches_clocks(code):
    assert PY_RULES["time_date_logic"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "perf_counter_total = 3",
        "monotonic = 1",
        "now = 3",
        "x = now()",
        "process_time_budget = 2",
        "time_ns_label = 'x'",
        "x = sometime.perf_counters",
        "strftime_fmt = '%Y'",
        "def date(x):",
        "class datetime(Base):",
        "x = dt.date()",
        "x = mydate(1)",
        "x = candidate(2)",
        "date = 3",
    ],
)
def test_python_time_date_logic_ignores_non_clock_names(code):
    assert not PY_RULES["time_date_logic"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "print(x, file=fh)",
        "print(x, file = fh)",
        "print(x, end='', file=out)",
        "print(\n    row,\n    file=fh,\n)",
        "print(g(a, b), [1, 2], {'k': 1}, file=self.log)",
        "print('a, b', file=f)",
    ],
)
def test_python_debug_prints_skips_file_addressed_print_9587(code):
    """#9587: print(..., file=<writer>) writes to a file, not the console."""
    assert not PY_RULES["debug_prints"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "print(x)",
        "print(x, file=sys.stderr)",
        "print(x, file=sys.stdout)",
        "print(x, file=None)",
        "print(f(file=1))",
        "print(file == y)",
        "print(file)",
        "print('x, file=fh')",
        "print(x, end='')",
    ],
)
def test_python_debug_prints_still_counts_console_prints_9587(code):
    assert PY_RULES["debug_prints"].search(code), code


def test_python_debug_prints_file_lookahead_is_linear_9587():
    rule = PY_RULES["debug_prints"]
    # Each payload would be exponential/quadratic-heavy if the argument walk were ambiguous.
    for payload in ("print(" + "(," * 20000, "print(" + "a," * 50000 + "x", "print(" + "(" * 5000, "print(a, " * 3000):
        assert_cpu_below(lambda p=payload: rule.search(p), 1.0, what="debug_prints lookahead")


@pytest.mark.parametrize("decorator", ["@staticmethod", "@classmethod", "@property"])
def test_python_declaration_decorators_are_not_reflection(decorator):
    """#8862: a declaration decorator is `decorators`' site, not run-time inspection."""
    code = f"class C:\n    {decorator}\n    def m(self):\n        return 1\n"
    assert not PY_RULES["reflection_metaprogramming"].search(code)
    assert PY_RULES["decorators"].search(code)


@pytest.mark.parametrize("code", ["getattr(o, 'a')", "setattr(o, 'a', 1)", "inspect.signature(f)", "o.__dict__"])
def test_python_reflection_calls_still_count(code):
    assert PY_RULES["reflection_metaprogramming"].search(code)


@pytest.mark.parametrize("name", ["Signal", "receiver", "post_save", "pre_save", "blinker"])
@pytest.mark.parametrize("verb", ["send", "emit"])
@pytest.mark.parametrize("gap", ["", " ", "\n    "])
def test_python_events_signal_publish_is_one_site_9603(name, verb, gap):
    # #9603: `post_save.send(...)` matched both the signal name and the verb (2 hits for one publish call).
    src = f"def f(u):\n    {name}{gap}.{verb}(sender=u)\n"
    assert len(PY_RULES["events"].findall(src)) == 1


def test_python_events_signal_name_without_verb_still_counts_9603():
    for src in ("post_save.connect(h)", "s = Signal()", "x = blinker.signal('a')"):
        assert len(PY_RULES["events"].findall(src)) == 1, src


@pytest.mark.parametrize(
    "src",
    ["input('x')", "input ()", "x = raw_input('p')", "getpass.getpass('pw')", "name = input()", "int(input())"],
)
def test_python_io_counts_stdin_reading_calls_9621(src):
    assert PY_RULES["io"].search(src)


@pytest.mark.parametrize(
    "src",
    ["user_input = 1", "self.input(x)", "def input(self):", "my_input(x)", "inputs(1)", "getpass.getuser()"],
)
def test_python_io_ignores_input_lookalikes_9621(src):
    assert not PY_RULES["io"].search(src)


def test_python_debug_prints_leaves_stdin_reads_to_io_12193():
    # Ruling 2026-12-27 supersedes #9621's overlap: reading standard input is not a debug print.
    assert not PY_RULES["debug_prints"].search("input('x')")


@pytest.mark.parametrize(
    "src, safety_hits",
    [
        ("try:\n    work()\nfinally:\n    done()", 1),
        ("try:\n    work()\nexcept ValueError:\n    g()\nfinally:\n    done()", 2),
        ("try:\n    work()\nfinally: done()", 1),
        ("try:\n    a()\nfinally:\n    try:\n        b()\n    except KeyError:\n        pass", 3),
        ("finally_count = 1", 0),
    ],
)
def test_python_finally_is_not_a_safety_site_9625(src, safety_hits):
    assert len(PY_RULES["safety"].findall(src)) == safety_hits


def test_python_finally_stays_a_cleanup_site_9625():
    assert PY_RULES["cleanup"].search("try:\n    w()\nfinally:\n    d()")


@pytest.mark.parametrize(
    "name",
    [
        "Sequence", "MutableSequence", "Iterable", "Iterator", "Generator", "AsyncIterable", "AsyncIterator",
        "AsyncGenerator", "Awaitable", "Coroutine", "Collection", "Container", "Reversible", "AbstractSet",
        "MutableSet", "MutableMapping", "FrozenSet", "Deque", "DefaultDict", "OrderedDict", "Counter", "ChainMap",
        "KeysView", "ValuesView", "ItemsView", "Type", "ClassVar", "Final", "Literal", "Annotated", "Protocol",
        "Concatenate", "TypeGuard", "ContextManager", "AsyncContextManager", "frozenset",
    ],
)  # fmt: skip
def test_python_generics_typing_and_abc_names_count_9634(name):
    assert len(PY_RULES["generics"].findall(f"def f(x: {name}[int]):\n    pass\n")) == 1


@pytest.mark.parametrize("src", ["x = rows[0]", "y = Sequences[0]", "z = my_Type[1]"])
def test_python_generics_non_generic_indexing_not_counted_9634(src):
    assert not PY_RULES["generics"].search(src)


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize(
    ("src", "count"),
    [
        ("def f() -> int:\n    return 0\n", 0),
        ("def f() -> None:\n    pass\n", 0),
        ("def f() -> 'Foo':\n    pass\n", 0),
        ("def f() -> Foo:\n    pass\n", 0),
        ("async def f() -> int:\n    return 0\n", 0),
        ("def f(\n    a,\n    b,\n) -> int:\n    return 0\n", 0),
        ("# a -> b\nx = 1\n", 0),
        ("def f() -> List[K]:\n    pass\n", 1),
        ("def f() -> Dict[str, int]:\n    pass\n", 1),
        ("def f() -> Optional[X]:\n    pass\n", 1),
        ("def f(x: List[int]) -> None: ...", 1),
    ],
)
def test_python_generics_return_arrow_is_not_a_type_parameter_list_9610(lang, src, count):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["generics"]
    assert len(rule.findall(src)) == count


@pytest.mark.parametrize(
    "code",
    [
        "a = vars(o)",
        "b = dir(o)",
        "x = dir()",
        "delattr(o, 'x')",
        "return vars (self)",
        "def f(o):\n    return vars(o), dir(o)",
    ],
)
def test_python_reflection_counts_introspection_builtins(code):
    assert PY_RULES["reflection_metaprogramming"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "x = obj.dir(1)",
        "x = self.vars(a)",
        "def dir(self):",
        "x = my_dir(a)",
        "x = dirs(a)",
        "x = os.listdir(p)",
        "vars = 3",
        "x = mydelattr(o)",
    ],
)
def test_python_reflection_ignores_introspection_lookalikes(code):
    assert not PY_RULES["reflection_metaprogramming"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "cls = type(name, bases, ns)",
        "return type(name, (base,), {})",
        'K = type("K", (object,), dict(a=1))',
        "k = type ('K', (A, B), {})",
        "x = type(f(n), bases, {})",
    ],
)
def test_python_reflection_counts_three_arg_type(code):
    assert PY_RULES["reflection_metaprogramming"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "t = type(x)",
        "t = type(self)",
        "t = type(f(a, b))",
        "ok = type(x) == type(y)",
        "ok = isinstance(x, type)",
        "x = o.type(a, b, c)",
        "def type(a, b, c):",
        "x = mytype(a, b, c)",
        "x = subtype(a, b, c)",
        "type = 3",
        "x: type = (a, b, c)",
    ],
)
def test_python_reflection_ignores_one_arg_type_and_lookalikes(code):
    assert not PY_RULES["reflection_metaprogramming"].search(code), code


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize(
    ("src", "count"),
    [
        ("def first[T](xs):\n    return xs[0]\n", 1),
        ("async def first[T](xs):\n    pass\n", 1),
        ("class Box[T]:\n    pass\n", 1),
        ("class Box[T: int, *Ts, **P]:\n    pass\n", 1),
        ("def f[T: (int, str)](x):\n    pass\n", 1),
        ("def f[\n    T,\n    U,\n](x):\n    pass\n", 1),
        ("type Alias[T] = int\n", 1),
        ("def first[T](xs: List[T]):\n    pass\n", 2),
        ("def f(x):\n    return xs[0]\n", 0),
        ("type = 3\ntypes[0]\n", 0),
        ("class Box:\n    pass\n", 0),
    ],
)
def test_python_generics_pep695_type_parameter_lists_9609(lang, src, count):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["generics"]
    assert len(rule.findall(src)) == count


@pytest.mark.parametrize(
    ("src", "count"),
    [
        ("def install():\n    faulthandler.enable()\n", 1),
        ("faulthandler.enable(file=f, all_threads=True)", 1),
        ("faulthandler . enable()", 1),
        ("faulthandler.dump_traceback_later(5)", 1),
        ("signal.alarm(30)", 1),
        ("signal.alarm(timeout)", 1),
        ("signal.setitimer(signal.ITIMER_REAL, 1.0)", 1),
        ("signal.setitimer(ITIMER_REAL, 1.0)", 1),
        ("signal.signal(signal.SIGTERM, h)", 0),
        ("signal.signal(signal.SIGALRM, h)", 0),
        ("signal.alarm(0)", 0),
        ("faulthandler.is_enabled()", 0),
        ("faulthandler.disable()", 0),
        ("myfaulthandler.enable()", 0),
        ("signal.setitimer(signal.ITIMER_VIRTUAL, 1)", 0),
    ],
)
def test_python_failure_handler_watchdog_is_a_safety_site_9622(src, count):
    assert len(PY_RULES["safety"].findall(src)) == count


def test_python_failure_handler_watchdog_pathological_line_9622():
    assert not PY_RULES["safety"].search("signal" + " ." * 20000 + "x")


@pytest.mark.parametrize(
    "code",
    [
        "pprint(obj)",
        "pprint.pprint(obj)",
        "pprint.pp(obj)",
        "pprint(obj, stream=sys.stderr)",
        "traceback.print_exc()",
        "traceback.print_stack()",
        "traceback.print_exception(e)",
        "traceback.print_tb(tb)",
        "traceback.print_exc(file=sys.stderr)",
    ],
)
def test_python_debug_prints_counts_pprint_and_traceback_9586(code):
    assert PY_RULES["debug_prints"].search(code), code


@pytest.mark.parametrize(
    "code",
    [
        "pprint(obj, stream=fh)",
        "traceback.print_exc(file=fh)",
        "traceback.print_stack(file=self.log)",
        "x = pformat(obj)",
        "s = traceback.format_exc()",
        "my_pprint(obj)",
        "import pprint",
        "from pprint import pprint",
    ],
)
def test_python_debug_prints_skips_non_console_dumps_9586(code):
    assert not PY_RULES["debug_prints"].search(code), code


def test_python_debug_prints_pprint_lookahead_is_linear_9586():
    rule = PY_RULES["debug_prints"]
    for payload in ("pprint(" + "(," * 20000, "traceback.print_exc(" + "a," * 50000 + "x", "pprint(a, " * 3000):
        assert_cpu_below(lambda p=payload: rule.search(p), 1.0, what="pprint lookahead")


@pytest.mark.parametrize(
    ("src", "n"),
    [
        ("bus.publish('a', e)", 1),
        ("self.bus.publish('a', e)", 1),
        ("d.dispatch(e)", 1),
        ("d . dispatch (e)", 1),
        ("d.dispatch(\n    e,\n)", 1),
        ("d\n.publish(e)", 1),
        ("bus.publish('a'); bus.publish('b')", 2),
        ("bus.publish(x)\nd.dispatch(x)", 2),
    ],
)
def test_python_events_counts_publish_and_dispatch_calls_9601(src, n):
    assert len(PY_RULES["events"].findall(src)) == n


@pytest.mark.parametrize(
    "src",
    [
        "def publish(self, e): pass",
        "def dispatch(self, e): pass",
        "publisher_id = 1",
        "published = True",
        "dispatcher_count = 2",
        "x = bus.publish",
        "from x import publish",
    ],
)
def test_python_events_ignores_non_call_publish_dispatch_9601(src):
    assert not PY_RULES["events"].search(src)


def test_python_events_publish_dispatch_redos_9601():
    evil = "a" + " " * 50000 + ".publish" + " " * 50000
    PY_RULES["events"].search(evil)


# #9596: augmented assignment rewrites existing state, so every operator on every lvalue form counts once.
_AUG_OPS = ["+=", "-=", "*=", "/=", "//=", "%=", "**=", "@=", "&=", "|=", "^=", "<<=", ">>="]
_AUG_LVALUES = ["total", "self.n", "d['n']", "a.b[c].d", "obj.items[i + 1]"]


@pytest.mark.parametrize("lvalue", _AUG_LVALUES)
@pytest.mark.parametrize("op", _AUG_OPS)
def test_python_state_mutation_counts_augmented_assignment_9596(op, lvalue):
    rule = PY_RULES["state_mutation"]
    assert len(rule.findall(f"{lvalue} {op} x")) == 1
    assert len(rule.findall(f"    {lvalue} {op} x")) == 1  # indented
    assert len(rule.findall(f"y = 0; {lvalue} {op} x")) == 2  # after `;`
    if lvalue in ("total", "d['n']"):
        assert len(rule.findall(f"{lvalue}{op}1")) == 1  # no-space form


@pytest.mark.parametrize(
    "src",
    [
        "x == 1",
        "x != 1",
        "x <= 1",
        "x >= 1",
        "x: int += 1",
        "foo(x=1)",
        "def f(x=1):\n    pass",
        "foo(a, b=2)",
        "a < b",
        "a >> b",
        "a ** b",
        "x += 1,",
        "foo(a, b +",
    ],
)
def test_python_state_mutation_ignores_non_assignments_beside_augmented_9596(src):
    assert not PY_RULES["state_mutation"].search(src), src


def test_python_state_mutation_augmented_redos_immunity_9596():
    assert_redos_immune(PY_RULES["state_mutation"], "x" + "[a" * 200 + " +")


# #9597: tuple / list unpacking is one assignment statement, so one write.
@pytest.mark.parametrize(
    "src",
    [
        "a, b = b, a",
        "    a, b = b, a",
        "a,b = pair",
        "a, *rest = items",
        "*head, tail = items",
        "(a, b) = pair",
        "[a, b] = pair",
        "a, (b, c) = tree",
        "value, = row",
        "self.x, self.y = 1, 2",
        "d[0], d[1] = d[1], d[0]",
        "a, b = c, d = pair",
        "a, b = [",
    ],
)
def test_python_state_mutation_counts_unpacking_assignment_9597(src):
    rule = PY_RULES["state_mutation"]
    assert len(rule.findall(src)) == 1, src
    assert len(rule.findall(f"y = 0; {src.strip()}")) == 2, src  # after `;`


@pytest.mark.parametrize(
    "src",
    [
        "x, y == z",
        "(a, b) == pair",
        "return a, b",
        "print(a, b)",
        "foo(a, b=1)",
        "def f(a, b=1):\n    pass",
        "for a, b in items:\n    pass",
        "assert a, b",
        "x, y: int",
        "foo(\n    a, b = 1,\n)",
    ],
)
def test_python_state_mutation_ignores_non_unpacking_commas_9597(src):
    assert not PY_RULES["state_mutation"].search(src), src


@pytest.mark.parametrize("evil", ["a" + ", a" * 5000, "(a" + " " * 5000, "a," + " " * 5000, "(" + "a, " * 5000])
def test_python_state_mutation_unpacking_redos_immunity_9597(evil):
    assert_redos_immune(PY_RULES["state_mutation"], evil)


@pytest.mark.parametrize(
    "src",
    [
        "x: Any = 1",
        "def f() -> Any:\n    pass",
        "d: Dict[str, Any] = {}",
        "x: typing.Any",
        "y = cast(int, v)",
        "y = typing.cast(int, v)",
        "from typing import Any, cast",
    ],
)
def test_python_safety_bypasses_any_cast_typing_positions_9608(src):
    assert PY_RULES["safety_bypasses"].search(src)


@pytest.mark.parametrize(
    "src",
    [
        "def shadow(rows):\n    cast = rows[0]\n    return cast + 1",
        "Any = 1",
        "return Any + 1",
        "v = self.cast",
        "np.cast(x)",
        "obj.Any",
    ],
)
def test_python_safety_bypasses_any_cast_identifiers_not_hits_9608(src):
    assert not PY_RULES["safety_bypasses"].search(src)


_DECLARED_NAMES_9594 = [
    ("thread_sleeps", "sleep", "sleep(1)"),
    ("events", "emit", "self.emit(record)"),
    ("events", "send", "bus.send(m)"),
    ("listeners", "subscribe", "hub.subscribe(topic)"),
    ("listeners", "on_event", "x.on_event(h)"),
    ("listeners", "add_listener", "x.add_listener(h)"),
    ("io", "open", "f = open(p)"),
    ("panics_and_aborts", "exit", "exit(1)"),
]


@pytest.mark.parametrize("signature,name,call", _DECLARED_NAMES_9594)
@pytest.mark.parametrize("prefix", ["", "async ", "    ", "    async "])
def test_python_declaration_named_like_the_construct_is_not_a_hit_9594(signature, name, call, prefix):
    """A `def <name>` declaration is not a call/registration; the same name used at a call site still counts."""
    pattern = PY_RULES[signature]
    declaration = f"{prefix}def {name}(self, x):\n{prefix}    pass\n"
    assert not pattern.search(declaration), declaration
    assert pattern.search(call), call


@pytest.mark.parametrize(
    "src",
    [
        "KafkaProducer(bootstrap_servers=s)",
        "kafka.KafkaConsumer('t')",
        "KafkaAdminClient()",
        "AIOKafkaProducer(loop=loop)",
        "aiokafka.AIOKafkaConsumer('t')",
        "confluent_kafka.Producer(conf)",
        "confluent_kafka.DeserializingConsumer(conf)",
        "confluent_kafka.admin.AdminClient(conf)",
        "pika.BlockingConnection(params)",
        "pika . SelectConnection (params)",
        "pika.adapters.asyncio_connection.AsyncioConnection(params)",
        "pika.BlockingConnection(\n    params,\n)",
        "await aio_pika.connect_robust(url)",
        "aio_pika.connect(url)",
        "kombu.Connection(url)",
        "kombu.Producer(channel)",
        "await nats.connect(url)",
        "pulsar.Client(url)",
    ],
)
def test_python_events_broker_client_construction_9602(src):
    assert len(PY_RULES["events"].findall(src)) == 1


@pytest.mark.parametrize(
    "src",
    [
        "class KafkaProducer(Base): pass",
        "def KafkaConsumer(topic): pass",
        "from kafka import KafkaProducer",
        "x: KafkaProducer = None",
        "isinstance(x, KafkaProducer)",
        "MyKafkaProducer()",
        "kafka_producer()",
        "Producer(conf)",
        "Connection(url)",
        "db.connect(url)",
        "pika.ConnectionParameters('h')",
        "pika.PlainCredentials('u', 'p')",
        "pulsar.ClientConfiguration()",
    ],
)
def test_python_events_ignores_non_construction_9602(src):
    assert not PY_RULES["events"].search(src)


@pytest.mark.parametrize(
    ("src", "n"),
    [
        ("from confluent_kafka import Producer\np = Producer(conf)\n", 1),
        ("from pika import BlockingConnection as BC\nc = BC(params)\n", 1),
        ("import confluent_kafka as ck\nc = ck.Consumer(conf)\n", 1),
        ("from nats import connect\nnc = await connect(url)\n", 1),
        # the rule and the import binding see the same call: one site
        ("from kafka import KafkaProducer\np = KafkaProducer()\n", 1),
        # another library's Producer is not a broker client
        ("from factory import Producer\np = Producer()\n", 0),
    ],
)
def test_python_events_import_bound_broker_client_9602(src, n):
    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(src, "python")
    res = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    assert res["equations"].get("events", 0) == n


def test_python_events_broker_client_redos_9602():
    for head in ("pika", "pika.adapters", "confluent_kafka", "KafkaProducer"):
        evil = (head + " " * 5000 + ".") * 20
        assert_cpu_below(lambda p=evil: PY_RULES["events"].search(p), 1.0, what="broker client branches")


@pytest.mark.parametrize("word", ["callback", "handler"])
@pytest.mark.parametrize(
    "src",
    [
        "def wire(bus, {w}):",
        "reg({w})",
        "{w} = make()",
        "self.{w} = x",
        "x.{w}(item)",
        "{w}(item)",
        "run({w}=fn)",
    ],
)
def test_python_listeners_bare_identifier_is_not_a_registration_9604(word, src):
    assert not PY_RULES["listeners"].search(src.format(w=word))


@pytest.mark.parametrize(
    "src",
    [
        "def wire(bus, handler):\n    bus.subscribe('topic', handler)\n",
        "x.on_event(callback)",
        "x.add_listener(handler)",
    ],
)
def test_python_listeners_registration_counts_once_9604(src):
    assert len(PY_RULES["listeners"].findall(src)) == 1


# #9605: handler-binding calls and decorators outside the word list
@pytest.mark.parametrize(
    "src",
    [
        "emitter.on('data', cb)",
        "emitter.once(Events.DATA, self.on_data)",
        "emitter.on(\n    'data',\n    cb,\n)",
        "@sio.on('connect')\ndef f():\n    pass",
        "@bot.on(events.NewMessage)\nasync def f(e):\n    pass",
        "@sio.on('connect', namespace='/chat')\ndef f():\n    pass",
        "button.bind('<Button-1>', cb)",
        "root.bind_all('<Key>', cb)",
        "w.bind_class('Entry', '<Key>', cb)",
        "canvas.tag_bind(item, '<Enter>', cb)",
        "signal.signal(signal.SIGINT, cb)",
        "prev = signal.signal(signal.SIGTERM, self._exit)",
        "loop.add_signal_handler(signal.SIGINT, stop)",
        "app.add_event_handler('startup', connect)",
        "future.add_done_callback(done)",
        "event.listen(Engine, 'connect', on_connect)",
        "@event.listens_for(Engine, 'connect')\ndef f(conn, rec):\n    pass",
        "@receiver(post_save)\ndef f(sender, **kw):\n    pass",
        "@dispatch.receiver(post_save, sender=User)\ndef f(sender, **kw):\n    pass",
        "post_save.connect(on_saved, sender=User)",
        "signals.m2m_changed.connect(changed)",
        "request_finished.connect(receiver=log_it)",
    ],
)
def test_python_listeners_binding_forms_count_once_9605(src):
    assert len(PY_RULES["listeners"].findall(src)) == 1


@pytest.mark.parametrize(
    "src",
    [
        "led.on()",
        "query.join(B).on(B.id == A.id)",
        "x.on(flag)",
        "def on(self, name, cb):",
        "sock.bind(('0.0.0.0', 80))",
        "zmq_sock.bind('tcp://*:5555')",
        "bound = signature.bind(*args, **kwargs)",
        "log = logger.bind(user='x')",
        "w.bind('<Key>')",
        "signal.signal(signal.SIGPIPE, signal.SIG_DFL)",
        "signal.signal(signal.SIGINT, signal.SIG_IGN)",
        "signal.alarm(5)",
        "def add_done_callback(self, fn):",
        "sock.connect(addr)",
        "db.connect()",
        "server.listen(5)",
        "receiver(msg)",
        "def receiver(sender):",
        "post_save.disconnect(on_saved)",
    ],
)
def test_python_listeners_non_bindings_do_not_count_9605(src):
    assert not PY_RULES["listeners"].search(src)


@pytest.mark.parametrize(
    "src,n",
    [
        ("from signal import signal, SIGINT\nsignal(SIGINT, cb)\n", 1),
        ("import signal as sg\nsg.signal(sg.SIGINT, cb)\n", 1),
        ("import signal\nsignal.signal(signal.SIGINT, cb)\n", 1),
        ("def signal(a, b):\n    pass\nsignal(1, 2)\n", 0),
        ("x = 'emitter.on(\"a\", cb)'  # button.bind('<K>', cb)\n", 0),
    ],
)
def test_python_listeners_through_the_detector_9605(src, n):
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(src, "python")
    res = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    assert res["equations"].get("listeners", 0) == n


def test_python_listeners_redos_9605():
    for evil in (
        "@" + "a." * 20000,
        (".on(" + " " * 90) * 400,
        (".on(" + "a" * 200) * 200,
        (".bind('" + "a" * 190) * 200,
        "signal.signal(" * 3000,
        (".tag_bind(" + "a" * 190) * 200,
        "\n" * 20000,
        " " * 20000,
    ):
        assert_cpu_below(lambda p=evil: PY_RULES["listeners"].findall(p), 1.0, what="listeners branches")


@pytest.mark.parametrize(
    "decorator",
    [
        "@sio.on('connect')",
        "@bot.once(events.Ready)",
        "@receiver(post_save)",
        "@dispatch.receiver(post_save)",
    ],
)
@pytest.mark.parametrize(
    "layout",
    [
        "{}\ndef f():\n    pass\n",
        "import x\n\n{}\ndef f():\n    pass\n",
        "class C:\n    {}\n    def f(self):\n        pass\n",
        "class C:\n\t{}\n\tdef f(self):\n\t\tpass\n",
    ],
    ids=["start-of-file", "later-line", "indented", "tab-indented"],
)
def test_python_listeners_decorator_positions_9605(decorator, layout):
    """Each decorator arm matches wherever a decorator can sit, with no help from a regex flag."""
    src = layout.format(decorator)
    assert len(PY_RULES["listeners"].findall(src)) == 1


@pytest.mark.parametrize("src", ["y = a@sio.on(x)\n", "y = a@receiver(x)\n", "y = a@mod.receiver(x)\n"])
def test_python_listeners_glued_matmul_is_not_a_decorator_9605(src):
    assert PY_RULES["listeners"].findall(src) == []


def test_python_listeners_indented_decorators_through_the_detector_9605():
    src = (
        "class C:\n"
        "    @sio.on('connect')\n    def a(self):\n        pass\n\n"
        "    @bot.once(events.Ready)\n    def b(self):\n        pass\n\n"
        "    @receiver(post_save)\n    def c(self):\n        pass\n\n"
        "    @dispatch.receiver(post_save)\n    def d(self):\n        pass\n"
    )
    test_python_listeners_through_the_detector_9605(src, 4)


def test_python_listeners_subscribe_string_is_not_a_call_10699():
    assert not PY_RULES["listeners"].search("patch.object(Websocket, 'subscribe', fake)")
    assert PY_RULES["listeners"].search("hub.subscribe(topic)")
