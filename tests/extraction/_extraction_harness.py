"""
Shared assertion helpers for the per-language extraction test files under
tests/extraction/languages/. See tests/extraction/how_to_harden_extraction.md
for the methodology these support.

Each per-language file owns its own case dicts and thin
pytest.mark.parametrize-decorated test functions; this module holds only the
common valid/invalid/pathological assertion logic (lifted from the four
original monolithic gauntlets: test_function_extraction_strict.py,
test_args_extraction_strict.py, test_class_extraction_strict.py,
test_dependency_extraction_strict.py) so it isn't duplicated four times per
language.

Per-language files should import this module via a `sys.path` insertion of
this file's own directory (see any tests/extraction/languages/test_*.py for
the exact pattern), not via a `tests.extraction._extraction_harness`-style
dotted import -- this repo's `tests/` tree has no `__init__.py` files, so a
dotted import only works by accident locally (e.g. `python -m pytest` from
the repo root happens to put the root on `sys.path`) and fails in CI, which
invokes the `pytest` console script directly.
"""

import multiprocessing
import re

from _timing import REDOS_LIMIT_S, cpu_best_of


def _plain(pattern: re.Pattern) -> re.Pattern:
    """A real compiled pattern for `pattern` (#3914: registry rules are `LazyPattern`s). A
    LazyPattern unpickles through gitgalaxy's language registry, so a spawned child would import
    all of it (~1.6 s) inside the ReDoS timeout and be read as hung; a plain pattern unpickles
    through `re` alone. Compiling here, in the parent, also keeps compilation out of any timing."""
    if isinstance(pattern, re.Pattern) or not hasattr(pattern, "pattern"):
        return pattern  # a real pattern, or a disabled rule (None) the sweeps pass through as they always did
    return re.compile(pattern.pattern, pattern.flags)


def _cpu_of(pattern: re.Pattern, payload: str) -> float:
    """CPU seconds of one regex scan of `payload`, fastest of three, as the ReDoS limit judges it (#8423)."""
    return cpu_best_of(lambda: list(pattern.finditer(payload)), REDOS_LIMIT_S)


def _hang_cap(timeout_sec: float) -> float:
    """Wall-clock seconds to wait before declaring the child hung and killing it (#4477).

    The property under test is the regex's CPU time (`_detonate` measures it in the child and the caller bounds
    it by `timeout_sec`); wall time is only the kill switch for a truly non-terminating pattern, so it sits an
    order of magnitude above the CPU bound: a loaded CI runner stretches a 0.09 s call past 1 s of wall time,
    while a catastrophic pattern runs for minutes to years."""
    return max(10.0, timeout_sec * 10)


def _detonate(pattern: re.Pattern, payload: str, result_queue: "multiprocessing.Queue", started=None):
    """Executes a regex against a payload inside an isolated OS process."""
    if started is not None:
        started.set()  # the parent's clock starts here, not at spawn (slow on Windows, #4494)
    result_queue.put(_cpu_of(pattern, payload))  # child CPU time, fastest of 3 (#4477, #8423)


class RewriteProbe:
    """Times a text rewrite (not a regex) in the ReDoS chamber, which only calls `finditer` (#12110). `fn` must be a
    module-level function, so the probe pickles into the child."""

    def __init__(self, fn):
        self.fn = fn

    def finditer(self, text: str):
        self.fn(text)
        return iter(())

    def __repr__(self) -> str:
        return f"RewriteProbe({getattr(self.fn, '__name__', self.fn)})"


# One spawned child per test process, reused: a call sends (pattern, payload) down a pipe and the child answers with the
# regex's CPU seconds, measured as _detonate measures them. A fresh interpreter per call (~0.3-1 s on a runner) was most
# of these tests' time (Smoke Tests: the language contracts' *_rules_are_redos_immune alone, 16 files, ~22% of the suite).
# A regex past the hang cap kills the child (and fails, as before); the next call starts another.
_CHAMBER: list = []  # [(process, connection)] while one is up
_LOAD_CAP_S = 120.0  # wall seconds for the child to import and unpickle a job, outside the hang cap (#12110)


def _chamber_loop(conn, started):
    """Answers each job with ("loaded", None), then ("cpu", seconds) or ("error", text) (#12110)."""
    started.set()
    while True:
        try:
            job = conn.recv()  # unpickling an adapter imports its module: the parent does not time this
        except EOFError:
            return
        except Exception as exc:
            conn.send(("error", f"{type(exc).__name__}: {exc}"))
            continue
        conn.send(("loaded", None))
        try:
            reply = ("cpu", _cpu_of(*job))  # child CPU time, fastest of 3 (#4477, #8423)
        except Exception as exc:
            reply = ("error", f"{type(exc).__name__}: {exc}")
        conn.send(reply)


def _reply(conn, timeout: float, hung: str):
    """The child's next answer. Silence past `timeout`, an error or a dead child all FAIL: nothing was timed (#12110)."""
    if not conn.poll(timeout):
        _discard()
        raise AssertionError(hung)
    try:
        kind, value = conn.recv()
    except EOFError:
        _discard()
        raise AssertionError(f"the ReDoS child died, so nothing was timed. {hung}") from None
    assert kind != "error", f"the ReDoS child raised, so nothing was timed: {value}"
    return value


def _chamber():
    if _CHAMBER and _CHAMBER[0][0].is_alive():
        return _CHAMBER[0]
    _discard()
    ctx = multiprocessing.get_context("spawn")
    conn, child = ctx.Pipe()
    started = ctx.Event()
    p = ctx.Process(target=_chamber_loop, args=(child, started), daemon=True)
    p.start()
    child.close()
    # The timeout bounds the regex, not interpreter start-up: a spawned child on a loaded Windows runner
    # can take over a second before it runs anything (#4494).
    assert started.wait(60), "the ReDoS child process never started"
    _CHAMBER[:] = [(p, conn)]
    return p, conn


def _discard():
    if _CHAMBER:
        p, conn = _CHAMBER.pop()
        if p.is_alive():
            p.terminate()  # Violently kill the OS process so it doesn't trap pytest's atexit handler
        p.join()  # Reap the zombie process instantly
        conn.close()


def assert_redos_immune(pattern: re.Pattern, payload: str, timeout_sec: float = REDOS_LIMIT_S):
    """
    Runs a regex in an isolated process. If it exceeds timeout_sec, it is
    flagged as a Catastrophic Backtracking (ReDoS) vulnerability, and the
    OS process is violently terminated to prevent pytest from hanging.
    """
    plain = _plain(pattern)
    if plain is None:  # a disabled rule: nothing to detonate
        return
    if not hasattr(plain, "finditer"):
        raise TypeError(f"{plain!r} has no finditer, so there is nothing to time (#12110)")
    shown = getattr(pattern, "pattern", pattern)
    _, conn = _chamber()
    conn.send((plain, payload))
    _reply(conn, _LOAD_CAP_S, f"the ReDoS child never loaded {shown}")
    duration = _reply(
        conn, _hang_cap(timeout_sec), f"🔥 ReDoS TRIGGERED! Regex hung on payload:\n{payload}\nRegex: {shown}"
    )
    assert duration < timeout_sec, f"Regex took too long: {duration:.4f}s"


def assert_valid_match(pattern, payload, expected_name, label):
    """
    Positive case: the payload MUST match, and -- if a capture group exists --
    the expected name must appear among the non-None captured groups (not just
    the whole match, which would include dirty modifiers/return types).
    Patterns with no capture group are checked via substring on the whole
    match instead.
    """
    match = pattern.search(payload)
    assert match is not None, f"[{label}] Iron Wall Blocked Valid Case: {payload!r}"

    if expected_name is None:
        return

    if pattern.groups > 0:
        captured = [g for g in match.groups() if g is not None]
        assert captured, f"[{label}] Matched but captured nothing: {payload!r}"
        assert any(expected_name in g for g in captured), (
            f"[{label}] Captured {captured!r} instead of clean target {expected_name!r} from {payload!r}"
        )
    else:
        assert expected_name in match.group(0), (
            f"[{label}] Matched string {match.group(0)!r} failed to contain target {expected_name!r}"
        )


def assert_invalid_no_match(pattern, payload, label):
    """Negative case: a structural lookalike MUST NOT match at all."""
    match = pattern.search(payload)
    if match is not None:
        raise AssertionError(
            f"[{label}] Ghost hallucinated a match on lookalike: {payload!r} (matched {match.group(0)!r})"
        )


def assert_pathological_match(pattern, payload, expected_name, label):
    """
    Adversarial case: same assertion shape as assert_valid_match, but kept as
    a separate function so pathological-tier failures get their own message
    (this is a ReDoS/vertical-formatting survival proof, not a baseline
    correctness proof, even though the check is identical).
    """
    match = pattern.search(payload)
    assert match is not None, f"[{label}] Engine choked on pathological formatting: {payload!r}"

    if expected_name is None:
        return

    if pattern.groups > 0:
        captured = [g for g in match.groups() if g is not None]
        assert captured, f"[{label}] Matched but captured nothing: {payload!r}"
        assert any(expected_name in g for g in captured), (
            f"[{label}] Captured {captured!r} instead of clean target {expected_name!r} from {payload!r}"
        )
    else:
        assert expected_name in match.group(0), (
            f"[{label}] Matched string {match.group(0)!r} failed to contain target {expected_name!r}"
        )


def assert_valid_dependency_match(pattern, payload, expected_path, label):
    """
    _dependency_capture's positive case is stricter than the other three
    rules: it MUST use a capture group (there's no "whole match" fallback,
    since the whole match usually includes the import/require keyword itself,
    not just the clean path) and the expected path must appear in one of the
    non-None groups (some languages use alternate groups for import vs.
    require-style syntax).
    """
    match = pattern.search(payload)
    assert match is not None, f"[{label}] Iron Wall Blocked Valid Import: {payload!r}"

    if pattern.groups == 0:
        raise AssertionError(f"[{label}] _dependency_capture MUST use a capture group to isolate the path!")

    captured = [g for g in match.groups() if g is not None]
    assert captured, f"[{label}] Matched but captured nothing: {payload!r}"
    assert any(expected_path in g for g in captured), (
        f"[{label}] Captured {captured!r} instead of clean path {expected_path!r} from {payload!r}"
    )


def assert_pathological_dependency_match(pattern, payload, expected_path, label):
    """Pathological-tier counterpart to assert_valid_dependency_match."""
    match = pattern.search(payload)
    assert match is not None, f"[{label}] Engine choked on pathological import formatting: {payload!r}"

    if pattern.groups == 0:
        raise AssertionError(f"[{label}] _dependency_capture MUST use a capture group to isolate the path!")

    captured = [g for g in match.groups() if g is not None]
    assert captured, f"[{label}] Matched but captured nothing: {payload!r}"
    assert any(expected_path in g for g in captured), (
        f"[{label}] Captured {captured!r} instead of clean path {expected_path!r} from {payload!r}"
    )
