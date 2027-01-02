"""embedded_python strict structural-signature coverage.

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

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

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


def test_embedded_python_comprehensions_redos_immunity():
    pattern = LANGUAGE_DEFINITIONS["embedded_python"]["rules"]["comprehensions"]
    assert_redos_immune(pattern, "(" * 40000, timeout_sec=3.0)
    assert pattern.search("[x for x in range(10)]")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE SWEEP: `@`-PREFIXED LEADING-\b BOUNDARY BUGS
# ==============================================================================
# Found while investigating dart's `test_skip` (`@Ignore` never matched) and
# broadening the earlier find_symbolic_boundary_bugs.py-style sweep to also
# check the START of each \b(...)\b alternative, not just the end. `@` is a
# non-word character, so a shared LEADING \b before a `@`-prefixed
# alternative can only fire when a word character immediately precedes the
# `@` -- never true for how annotations/attributes/decorators are actually
# written (always preceded by whitespace or a line start). This silently
# blinded 10 already-"closed" or partially-fixed languages to nearly all of
# their annotation-based structural signatures. Each language's own
# dedicated closure PR already covers this signature; these are targeted
# regressions for the specific alternatives found broken, bundled together
# the same way the earlier ReDoS (#631) and symbolic-\b (#637) cross-language
# sweeps were.


def test_embedded_python_route_decorators_leading_boundary_regression():
    r = LANGUAGE_DEFINITIONS["embedded_python"]["rules"]
    assert r["ssr_boundaries"].search('@app.get("/")')
    assert r["ssr_boundaries"].search('@app.post("/")')


# ==============================================================================
# EMBEDDED_PYTHON: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #580)
# ==============================================================================
# NOTE: Two embedded_python regression tests already exist earlier in this
# file and are NOT duplicated here:
#   - test_embedded_python_comprehensions_redos_immunity (comprehensions bound)
#   - test_embedded_python_route_decorators_leading_boundary_regression
#     (ssr_boundaries' @app.get/@app.post leading-@ fix)
EP_RULES = LANGUAGE_DEFINITIONS["embedded_python"]["rules"]

_EMBEDDED_PYTHON_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    # --- DEEP ADVERSARIAL CASES ---
    ("branch", "if (a == b):", "different"),
    ("branch", "while True:", "while_loop_name"),
    ("branch", "match data:", "matchable"),
    ("branch", "case 1:", "_case"),
    ("branch", "for i in range(10):", "foraging"),
    # 2822 corollary 1: `try` is safety's; `finally:` is cleanup's (#9625)
    ("branch", "elif x:", "try:"),
    ("structural_boundaries", "with open(f) as fh:", "finally:"),  # 2833: with is resource scope, not a branch
    ("short_circuit", "a and b", "random"),
    ("short_circuit", "a or b", "oracle"),
    ("structural_boundaries", 'with open("f") as f:', "without"),  # 2833: with is resource scope, not a branch
    ("args", 'def foo(a="bar)", b=2):', 'foo(a="bar)", b=2)'),
    ("args", "async def fetch(url):", "async fetch(url)"),
    ("args", "lambda: 5", "lambda_func: 5"),
    ("args", "lambda x, y: x+y", "lambda_x_y"),
    ("args", "lambda \nx: 5", "lambda_var = 5"),
    ("args", "def generic[T](x: T):", "generic[T](x)"),
    ("args", "def generic_nested[T: Sequence[int]](x: T):", "non_generic()"),
    ("func_start", "def bar():", "bar()"),
    ("func_start", "async def foo():", "foo()"),
    ("func_start", "    @staticmethod\n    def baz():", "def_baz():"),
    ("func_start", "@decorator(arg=1)\ndef wrapped():", "wrapped()"),
    ("func_start", "def foo[T]():", "foo[T]()"),
    ("func_start", "def foo[T: List[int]]():", "def_foo():"),
    ("func_start", "    async   def    many_spaces():", "def_many_spaces():"),
    ("class_start", "class Robot:", "Robot()"),
    ("class_start", "class Robot(Machine):", "Robot(Machine)"),
    ("class_start", "class Robot[T]:", "Robot[T]()"),
    ("class_start", "    @dataclass\n    class Robot(Machine, metaclass=ABCMeta):", "dataclass_robot"),
    ("class_start", "class Robot[T: Sequence[int]](Machine):", "Robot[T]()"),
    ("class_start", "class    SpacedClass ( object ) :", "SpacedClass(object)"),
    ("structural_boundaries", "yield x", "yield_value"),
    ("structural_boundaries", "await foo()", "awaitable"),
    ("structural_boundaries", "assert x == 1", "assertion"),
    ("structural_boundaries", "global x", "global_var"),
    ("structural_boundaries", "nonlocal y", "nonlocal_var"),
    ("structural_boundaries", "del x", "delete"),
    ("structural_boundaries", "pass", "passed"),
    ("structural_boundaries", "continue", "continuation"),
    ("structural_boundaries", "break", "break_point"),
    ("structural_boundaries", "type X = int", "type_var"),
    # --- END DEEP ADVERSARIAL CASES ---
    ("branch", "if button.value:\n    pass", "raise ValueError('x')"),
    ("args", "def blink(pin, times=3):", "blink(pin, times=3)"),
    ("structural_boundaries", "import machine", "imported = true"),
    ("func_start", "def blink():", "blink()"),
    ("class_start", "class Robot:", "Robot()"),
    ("safety", "try:\n    read_sensor()\nexcept OSError:\n    pass", "read_sensor()"),
    ("safety_bypasses", "except Exception:\n    pass", "except OSError:\n    handle(e)"),
    ("high_risk_execution", "machine.reset()", "print('safe')"),
    ("io", "i2c = I2C(0, scl=Pin(9), sda=Pin(8))", "i2c = 0"),
    ("api", "def read_temperature():\n    pass", "def _read_temperature():"),
    ("state_mutation", "x = 1", "led.value == 1"),  # #2817: plain reassignment counts
    ("state_mutation", "self.n = 1", "return self.value == by"),  # #9598
    ("state_mutation", "cls.n = 1", "return cls.n==by"),  # #9598
    ("dead_code", "# def old_blink():", "# just a note"),
    ("doc", '"""Blink the onboard LED."""', "'a string'"),
    ("test", "def test_login():\n    assert True", "def foo():"),
    ("concurrency", "async def main():\n    await asyncio.sleep(1)", "def main():"),
    ("ui_framework", "display.fill(0)", "d = 0"),
    ("closures", "cb = lambda pin: pin.value()", "cb = pin.value()"),
    ("globals", "global counter", "globals = 1"),
    ("decorators", "@app.route('/status')\ndef status():", "app.route('/status')"),
    ("generics", "def read() -> Optional[int]:", "def read():"),
    ("comprehensions", "[x for x in range(10)]", "x = 10"),
    ("scientific", "import ulab as np", "import foo"),
    ("reflection_metaprogramming", "getattr(sensor, 'read')", "sensor.read"),
    ("import", "from machine import Pin", "from_machine = True"),
    ("ownership", "__author__ = 'Jane Doe'", "author = 'Jane Doe'"),
    ("planned_debt", "# TODO: add debouncing", "# TODONE"),
    ("fragile_debt", "# HACK: temporary polling workaround", "# HACKATHON"),
    ("spec_exposure", "# [SPEC-123] implements the boot contract", "# spec sheet"),
    ("ssr_boundaries", 'microdot.Response("ok")', "m = 1"),
    ("events", "pin.irq(trigger=Pin.IRQ_FALLING, handler=on_press)", "pin = 1"),
    ("macros", "const(BAUD_RATE = 9600)", "consts = 1"),
    ("pointers", "addr = uctypes.addressof(buf)", "addr = 1"),
    ("memory_alloc", "buf = bytearray(64)", "buf = 1"),
    ("inline_asm", "@micropython.asm_thumb\ndef delay(r0):", "delay(r0)"),
    ("telemetry", "logger.info('boot complete')", "logger = 1"),
    ("debug_prints", "print('debug value:', x)", "printer = 1"),
    ("explicit_casts", "int(raw_value)", "raw_value.integer()"),
    ("panics_and_aborts", "raise ValueError('bad reading')", "ValueError = 1"),
    ("thread_sleeps", "time.sleep(1)", "time = 1"),
    ("bitwise_ops", "mask = flags << 2", "mask = flags < 2"),
    ("sync_locks", "lock.acquire()", "lock = _thread.allocate_lock()"),
    ("immutability_locks", "cfg = mappingproxy({'x': 1})", "cfg = 1"),
    ("cleanup", "i2c.close()", "i2c = 1"),
    ("encapsulation", "self._buffer = bytearray(16)", "self.buffer = bytearray(16)"),
    ("listeners", "pin.irq(handler=on_change)", "pin = 1"),
    ("test_skip", "@pytest.mark.skip", "pytest = 1"),
    ("serialization_parsing", "data = ujson.loads(raw)", "data = 1"),
    ("serialization_parsing", "s = json.dumps(d)", "json_data = d"),
    ("regex_execution", "m = ure.match(r'^boot', line)", "m = 1"),
    ("time_date_logic", "now = utime.ticks_ms()", "now = 1"),
    ("ipc_rpc_bridges", "s = usocket.socket()", "i2c = machine.I2C(0)"),  # 2898: peripherals are io's
]


@pytest.mark.parametrize("signature,positive,negative", _EMBEDDED_PYTHON_SIMPLE_CASES)
def test_embedded_python_signature_positive_and_negative(signature, positive, negative):
    pattern = EP_RULES[signature]
    assert pattern is not None, f"embedded_python's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"embedded_python {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"embedded_python {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_embedded_python_test_signature_pytest_convention_boundary_regression():
    """
    Regression test for a confirmed real bug: `test_` was wrapped inside the
    shared `\\b(unittest|pytest|assert|test_|setUp|tearDown|Mock)\\b` group.
    `_` is a word character, so the trailing `\\b` after `test_` demands a
    NON-word character immediately follow -- never true for the standard
    pytest naming convention, where a name always continues with more word
    characters (`test_login`, `test_parse_url`). Only a bare, standalone
    trailing "test_" (unrealistic) ever matched.

    Reproduced directly against the *old* (buggy) pattern here, then verified
    the fix (anchored as `def[ \\t]+test_`, matching python's own fix for the
    identical trap) resolves it -- using snippets with no `assert`/`Mock`/etc
    present, so the other alternatives can't mask whether the `test_` path
    itself actually fires.
    """
    old_buggy_pattern = re.compile(r"\b(unittest|pytest|assert|test_|setUp|tearDown|Mock)\b")
    assert not old_buggy_pattern.search("def test_login():\n    pass"), (
        "sanity check failed: the old pattern was expected to NOT match this realistic case"
    )
    assert not old_buggy_pattern.search("def test_parse_url():\n    pass")
    assert old_buggy_pattern.search("test_ "), "sanity check: old pattern only matched the unrealistic trailing form"

    fixed_pattern = EP_RULES["test"]
    assert fixed_pattern.search("def test_login():\n    pass"), "fix did not resolve def test_login()"
    assert fixed_pattern.search("def test_parse_url():\n    pass"), "fix did not resolve def test_parse_url()"
    assert fixed_pattern.search("async def test_boot_sequence():\n    pass"), (
        "fix did not resolve an async pytest-style test function"
    )
    # The other alternatives must still work unaffected by the fix.
    assert fixed_pattern.search("import unittest")
    assert fixed_pattern.search("m = Mock()")
    assert fixed_pattern.search("def setUp(self):")
    assert fixed_pattern.search("def tearDown(self):")
    # #2852 contract C1: the assert statement is the runtime guard -- safety's
    # hit, not test's (#2626 applied to the twin).
    assert not fixed_pattern.search("assert x == 1")
    assert EP_RULES["safety"].search("assert x == 1")


def test_embedded_python_generics_redos_immunity():
    """
    Regression test for a confirmed real O(n^2) ReDoS: `generics`'
    `\\[[^\\]]*\\]` was unbounded. On a run of repeated unclosed openers
    (e.g. "List[List[List[..."), every "List[" occurrence is a fresh,
    unanchored search start; at each one the engine greedily consumes to
    end-of-string then backtracks character-by-character looking for a "]"
    that never appears anywhere -- O(n) work per start position across O(n)
    start positions, for O(n^2) total.

    Confirmed via direct scaling measurement against the pre-fix pattern
    before bounding it (~4x runtime per size doubling at
    n=2000/4000/8000/16000 -- the signature of real catastrophic
    backtracking, not the ~2x of a linear scan): 0.0151s / 0.0595s /
    0.2366s / 0.9433s. Bounded to {0,300}; verify the fixed pattern stays
    immune and still matches realistic (including one-level-nested, per
    Rule 11) generic annotations.
    """
    # #2901: the pre-fix pattern
    #     \b(?:List|Dict|...|Iterable)\[[^\]]*\]|->
    # measured ~4x per size doubling at n=2000/4000/8000/16000. That
    # measurement used to run here as a `durations[-1] / durations[-2] > 2.0`
    # assertion; it is retained as this comment instead. It timed a regex
    # this repo no longer ships, and a ratio between sub-100ms samples is
    # inside the scheduling noise of a shared runner -- it went red on
    # macOS for unrelated PRs. The shipped pattern's immunity is asserted
    # below as an absolute bound in an isolated process, which is stable.
    pattern = EP_RULES["generics"]
    assert_redos_immune(pattern, "List[" * 40000, timeout_sec=3.0)
    assert pattern.search("def read() -> Optional[int]:")
    assert pattern.search("def f(x: Dict[str, List[int]]) -> None: ..."), (
        "fixed pattern lost one-level-nesting coverage (Dict[str, List[int]])"
    )


def test_embedded_python_spec_exposure_redos_immunity():
    """
    Regression test for a confirmed real O(n^2) ReDoS: `spec_exposure`'s
    SPEC alternative chains `\\d+` (unbounded) directly into `[^\\]]*`
    (also unbounded, and its character class overlaps `\\d+`'s -- digits
    satisfy both). On a long run of digits with no closing "]" (e.g.
    "[SPEC-" + "1" * n), `\\d+` greedily consumes them all, then backtracks
    one digit at a time while `[^\\]]*` re-consumes the released digit and
    re-fails to find "]" -- the classic adjacent-overlapping-quantifier
    shape.

    Confirmed via direct scaling measurement against the pre-fix pattern
    (~4x runtime per size doubling at n=2000/4000/8000/16000: 0.0030s /
    0.0119s / 0.0473s / 0.1886s). Bounded `\\d+` to `\\d{1,10}` and
    `[^\\]]*` to `{0,300}`; verify the fixed pattern stays immune and still
    matches realistic SPEC/audit tags.
    """
    # #2901: the pre-fix pattern
    #     \[(?:\s*SPEC\s*-\s*\d+|spec|audit)[^\]]*\]
    # measured ~4x per size doubling (the numbers are in the docstring
    # above). That measurement used to run here as a
    # `durations[-1] / durations[-2] > 2.5` assertion and is the specific
    # assert named in #2901: macOS run 34288012477 produced 2.31 on a PR
    # that touched none of this. Deleted rather than re-tuned -- it timed
    # a deleted regex, and no threshold is both meaningful and stable on
    # a shared runner. The shipped pattern's absolute bound is below.
    pattern = EP_RULES["spec_exposure"]
    assert_redos_immune(pattern, "[SPEC-" + "1" * 80000, timeout_sec=3.0)
    assert pattern.search("# [SPEC-123] implements the boot contract")
    assert pattern.search("# [audit] verified")


def test_embedded_python_func_start_and_class_start_capture_names():
    fs = EP_RULES["func_start"]
    m = fs.search("def read_temp():")
    assert m is not None
    assert m.group(1) == "read_temp"
    assert fs.search("    @staticmethod\n    def read_temp():"), "func_start failed to step over a decorator"
    assert fs.search("async def read_temp():")

    cs = EP_RULES["class_start"]
    m2 = cs.search("class Robot:")
    assert m2 is not None
    assert m2.group(1) == "Robot"


def test_embedded_python_api_excludes_underscore_prefixed_definitions():
    """api captures implicit-public root defs/classes; a leading underscore is explicitly private."""
    pattern = EP_RULES["api"]
    assert pattern.search("def read_temperature():\n    pass")
    assert pattern.search("class Robot:\n    pass")
    assert not pattern.search("def _read_temperature():\n    pass"), (
        "api incorrectly matched an underscore-prefixed function"
    )
    assert not pattern.search("class _Internal:\n    pass"), "api incorrectly matched an underscore-prefixed class"


def test_embedded_python_import_dependency_capture():
    dep_pattern = EP_RULES["_dependency_capture"]
    m = dep_pattern.search("from machine import Pin")
    assert m is not None
    assert m.group(4) == "machine"

    m2 = dep_pattern.search("import network, ujson")
    assert m2 is not None
    assert m2.group(5) == "network, ujson"

    m3 = dep_pattern.search("    from .. import core, queue")
    assert m3 is not None
    assert m3.group(1, 3) == ("..", "core, queue")

    m4 = dep_pattern.search("from . import (\n    core,\n)")
    assert m4 is not None
    assert m4.group(1) == "."
    assert m4.group(2).split() == ["core,"]

    assert not dep_pattern.search("from the sensor we read a value")


def test_embedded_python_structural_boundaries_and_args():
    boundaries = EP_RULES["structural_boundaries"]
    for kw_snippet in ("def foo():", "class Foo:", "return x", "import os", "yield x", "nonlocal y"):
        assert boundaries.search(kw_snippet), f"structural_boundaries failed to match {kw_snippet!r}"

    args = EP_RULES["args"]
    assert args.search("def foo(a, b):")
    assert args.search("async def foo(a, b):")
    assert args.search("lambda x: x + 1")


def test_embedded_python_bitwise_ops_and_closures_do_not_collide():
    """
    Known ambiguity pattern from the issue template: Python's `lambda`
    keyword shares no token with `<<`, `>>`, `^`, `~`, `&`, `|`.
    """
    bitwise = EP_RULES["bitwise_ops"]
    closures = EP_RULES["closures"]
    assert bitwise.search("mask = flags << 2")
    assert not bitwise.search("cb = lambda pin: pin.value()"), "bitwise_ops false-positived on a lambda"
    assert closures.search("cb = lambda pin: pin.value()")
    assert not closures.search("mask = flags << 2"), "closures false-positived on a bitwise shift"


def test_embedded_python_explicit_casts_vs_pointers_no_overlap():
    """
    Known ambiguity pattern from the issue template: `explicit_casts`
    checks builtin type calls (int(, str(, ...) plus a bare `cast(`;
    `pointers` checks uctypes/machine.mem-specific tokens. No shared
    token between them.
    """
    casts = EP_RULES["explicit_casts"]
    pointers = EP_RULES["pointers"]
    assert casts.search("int(raw_value)")
    assert not casts.search("uctypes.addressof(buf)"), "explicit_casts false-positived on a uctypes call"
    assert pointers.search("uctypes.addressof(buf)")
    assert not pointers.search("int(raw_value)"), "pointers false-positived on a builtin cast"


def test_embedded_python_test_vs_regex_execution_no_collision():
    """
    Known ambiguity pattern from the issue template: embedded_python's
    regex library is `ure` (`ure.compile`/`ure.search`/`ure.match`/
    `ure.sub`), not a `.test(`-style method, so it shares no token with
    `test`'s unittest/pytest/Mock/setUp/tearDown/def-test_
    alternatives.
    """
    test = EP_RULES["test"]
    regex_execution = EP_RULES["regex_execution"]
    assert test.search("def test_login():\n    pass")
    assert not regex_execution.search("def test_login():\n    pass"), (
        "regex_execution false-positived on a pytest-style test function"
    )
    assert regex_execution.search("m = ure.match(r'^boot', line)")
    assert not test.search("m = ure.match(r'^boot', line)"), "test false-positived on a ure.match call"


def test_embedded_python_func_start_vs_macros_no_collision():
    """
    Known ambiguity pattern from the issue template: `macros` maps to
    MicroPython's `const(...)` compile-time macro, which shares no
    `def`/`class` token with `func_start`'s executable-logic anchor.
    """
    func_start = EP_RULES["func_start"]
    macros = EP_RULES["macros"]
    assert macros.search("const(BAUD_RATE = 9600)")
    assert not func_start.search("const(BAUD_RATE = 9600)"), "func_start false-positived on a const() macro"
    assert func_start.search("def read_temp():")
    assert not macros.search("def read_temp():"), "macros false-positived on a function definition"


def test_embedded_python_safety_and_reflection_metaprogramming_intentional_double_classification():
    """
    Ambiguity sweep: `safety` and `reflection_metaprogramming` both list
    `hasattr` and both fire on the same `hasattr(sensor, 'read')` call.
    Confirmed genuine, intentional double-classification (present
    identically in python's own already-hardened rules dict, not an
    embedded_python-only accident): a runtime attribute-existence probe is
    simultaneously a defensive validation technique (safety) AND a
    dynamic/reflective attribute access (reflection_metaprogramming) --
    both are structurally true at once, the same accepted
    double-classification shape used elsewhere in this codebase (e.g.
    dockerfile's ENV firing both `globals` and `state_mutation`).

    #2869 contract: bare `getattr` dropped from `safety` (C3 twin-parity
    with python -- it's reflection_metaprogramming's alone now, the
    unchecked/no-default attribute pull is not itself a defensive form).
    `hasattr` keeps its dual role; `getattr` no longer does.
    """
    safety = EP_RULES["safety"]
    reflection = EP_RULES["reflection_metaprogramming"]

    line = "if hasattr(sensor, 'read'):"
    assert safety.search(line)
    assert reflection.search(line)

    line2 = "value = getattr(sensor, 'read', None)"
    assert not safety.search(line2), "getattr must no longer count as safety (#2869 C3 twin-parity)"
    assert reflection.search(line2)


def test_embedded_python_safety_bypasses_and_thread_sleeps_intentional_double_classification():
    """
    Ambiguity sweep: `safety_bypasses` and `thread_sleeps` both fire on
    `time.sleep(...)`. Confirmed genuine, intentional double-classification
    per the source comment on `safety_bypasses` ("blocking the event loop
    -- detrimental in embedded async"): a blocking sleep call is
    simultaneously a resource-management/thread-blocking event
    (thread_sleeps) AND, specifically in an embedded/async context, a
    safety bypass (it can starve a cooperative scheduler) -- both true at
    once, not an accidental duplication.
    """
    safety_bypasses = EP_RULES["safety_bypasses"]
    thread_sleeps = EP_RULES["thread_sleeps"]

    line = "time.sleep(5)"
    assert safety_bypasses.search(line)
    assert thread_sleeps.search(line)


def test_embedded_python_safety_bypasses_bare_except_vs_typed_except():
    """
    A bare `except:` or `except Exception:` swallows errors; a typed
    except does not. Bodies deliberately avoid a bare `pass` statement --
    `pass` is itself one of this rule's own alternatives, which would
    trigger a match for the wrong reason.
    """
    pattern = EP_RULES["safety_bypasses"]
    assert pattern.search("except:\n    log(e)")
    assert pattern.search("except Exception:\n    log(e)")
    assert not pattern.search("except OSError:\n    log(e)"), (
        "safety_bypasses incorrectly flagged a specific, typed except clause"
    )


def test_embedded_python_comprehensions_one_level_nesting():
    """
    Nested-delimiter audit (Rule 11): a comprehension nested one level
    deep inside another comprehension's iterable must still match within
    the {0,500}-bounded window fixed for ReDoS immunity.
    """
    pattern = EP_RULES["comprehensions"]
    assert pattern.search("[x for x in [y for y in range(10)]]")
    assert pattern.search("{k: v for k, v in {a: b for a, b in pairs}.items()}")


def test_embedded_python_doc_docstring_counts_once_regression():
    """
    #2658: same fix as python's doc rule -- one docstring must count once,
    not twice from unpaired open/close delimiter matches.
    """
    doc = LANGUAGE_DEFINITIONS["embedded_python"]["rules"]["doc"]

    assert len(doc.findall('"""one docstring"""')) == 1, "a single docstring must count once, not twice"

    two = '"""first"""\ndef f():\n    """second"""\n'
    assert len(doc.findall(two)) == 2, "two separate docstrings must count as 2"

    assert_redos_immune(doc, '"""' + "x" * 200000, timeout_sec=3.0)


@pytest.mark.parametrize("decorator", ["@staticmethod", "@classmethod", "@property"])
def test_embedded_python_declaration_decorators_are_not_reflection(decorator):
    """#8862: a declaration decorator is `decorators`' site, not run-time inspection."""
    code = f"class C:\n    {decorator}\n    def m(self):\n        return 1\n"
    assert not EP_RULES["reflection_metaprogramming"].search(code)
    assert EP_RULES["decorators"].search(code)


def test_embedded_python_viper_emitter_still_reflection():
    assert EP_RULES["reflection_metaprogramming"].search("@micropython.viper\ndef f(): pass")


def test_embedded_python_finally_is_cleanup_not_safety_9625():
    src = "try:\n    w()\nfinally:\n    d()"
    assert len(EP_RULES["safety"].findall(src)) == 1
    assert EP_RULES["cleanup"].search(src)


# #9596: augmented assignment rewrites existing state, so every operator on every lvalue form counts once.
_AUG_OPS = ["+=", "-=", "*=", "/=", "//=", "%=", "**=", "@=", "&=", "|=", "^=", "<<=", ">>="]
_AUG_LVALUES = ["total", "self.n", "d['n']", "a.b[c].d", "obj.items[i + 1]"]


@pytest.mark.parametrize("lvalue", _AUG_LVALUES)
@pytest.mark.parametrize("op", _AUG_OPS)
def test_embedded_python_state_mutation_counts_augmented_assignment_9596(op, lvalue):
    rule = EP_RULES["state_mutation"]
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
def test_embedded_python_state_mutation_ignores_non_assignments_beside_augmented_9596(src):
    assert not EP_RULES["state_mutation"].search(src), src


def test_embedded_python_state_mutation_augmented_redos_immunity_9596():
    assert_redos_immune(EP_RULES["state_mutation"], "x" + "[a" * 200 + " +")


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
def test_embedded_python_state_mutation_counts_unpacking_assignment_9597(src):
    rule = EP_RULES["state_mutation"]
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
def test_embedded_python_state_mutation_ignores_non_unpacking_commas_9597(src):
    assert not EP_RULES["state_mutation"].search(src), src


@pytest.mark.parametrize("evil", ["a" + ", a" * 5000, "(a" + " " * 5000, "a," + " " * 5000, "(" + "a, " * 5000])
def test_embedded_python_state_mutation_unpacking_redos_immunity_9597(evil):
    assert_redos_immune(EP_RULES["state_mutation"], evil)


def _embedded_bitwise_count(code: str) -> int:
    """`bitwise_ops` through the real Prism + StructuralExtractor pipeline, scope filters included."""
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "embedded_python")
    res = StructuralExtractor("embedded_python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return int(res["equations"].get("bitwise_ops", 0))


# #12200: the python twin's rule and per-operator count: every operator and augmented form once.
@pytest.mark.parametrize(
    "src,expected",
    [
        ("m = a & b", 1),
        ("m = a | b", 1),
        ("m = a ^ b", 1),
        ("m = ~a", 1),
        ("m = a << 2", 1),
        ("m = a >> 2", 1),
        ("m &= b", 1),
        ("m |= b", 1),
        ("m ^= b", 1),
        ("m <<= 1", 1),
        ("m >>= 1", 1),
        ("value = (r << 16) | (g << 8) | b", 4),
        ("flags &= ~0x1", 2),
    ],
)
def test_embedded_python_bitwise_ops_counts_each_operator(src, expected):
    assert _embedded_bitwise_count(src) == expected


# #12200: type unions, annotations and string contents are not sites.
@pytest.mark.parametrize(
    "src",
    [
        "def read(pin: int | None = None) -> bytes | str:\n    pass",
        "timeout: int | str = 5",
        "x: int | None",
        "y = None | int",
        'print("value & 0xFF << 2")',
        "url = 'a=1&b=2|c^d~e'",
        'doc = """\nmask = a & b\n"""',
        "ok = a and not b or c",
    ],
)
def test_embedded_python_bitwise_ops_ignores_types_and_strings(src):
    assert _embedded_bitwise_count(src) == 0


# #12200: an operator after a closed string on the line is a site; a dict union is not.
@pytest.mark.parametrize(
    "src,expected",
    [
        ('state["loop_max_us"] = int(lm >> 1)', 1),
        ("mask = regs['ctrl'] & 0x0F", 1),
        ('flags = cfg.get("mode", 0) | 0x80', 1),
        ('merged = {"host": host} | {"port": port}', 0),
        ('Annotated[Cat, Tag("cat")] | Annotated[Dog, Tag("dog")],', 0),
        ('label = "a|b" + "c&d"', 0),
    ],
)
def test_embedded_python_bitwise_ops_after_a_string(src, expected):
    assert _embedded_bitwise_count(src) == expected
