"""
Shared ReDoS-testing harness for tests/extraction/languages/test_<lang>_strict.py.

Moved verbatim out of the top of tests/core_engine/test_language_standards_strict.py
when that file was split into one file per language, then colocated here
alongside the extraction gauntlets' own _extraction_harness.py (whose role
this mirrors, one per test concern rather than shared, to keep each
concern's helpers independently auditable).
"""

import multiprocessing
import re

from _timing import REDOS_LIMIT_S, best_cpu_seconds, cpu_best_of


# ==============================================================================
# THE BLAST CHAMBER (ReDoS Detonator)
# ==============================================================================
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


def _detonate(pattern: re.Pattern, payload: str, result_queue: multiprocessing.Queue, started=None):
    """
    Executes a regex against a payload inside an isolated OS process.
    Passes the duration back via a multiprocessing Queue.
    """
    if started is not None:
        started.set()  # the parent's clock starts here, not at spawn (slow on Windows, #4494)
    result_queue.put(_cpu_of(pattern, payload))  # child CPU time, fastest of 3 (#4477, #8423)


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


def _detonate_all(jobs: list, conn, started=None):
    """`_detonate` over a list of (pattern, payload), one duration per job, in order (#5166).
    The durations go down a Pipe, not a Queue: a Queue's feeder thread cannot flush while the next
    job's regex holds the GIL, so an earlier result would be stuck behind a later hang."""
    if started is not None:
        started.set()
    for pattern, payload in jobs:
        conn.send(_cpu_of(pattern, payload))


def assert_redos_immune_all(pairs, timeout_sec: float = REDOS_LIMIT_S):
    """`assert_redos_immune` for many (pattern, payload) pairs in ONE isolated process (#5166).

    A sweep of N pairs paid N interpreter spawns, which was most of its time. Every pair is still
    timed on the child's own CPU clock and bounded by `timeout_sec`; a pair that does not finish
    within the hang cap kills the child and fails naming that pair's payload and regex."""
    pairs = [(pat, payload) for pat, payload in pairs if pat is not None]  # a disabled rule has nothing to detonate
    if not pairs:
        return
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    started = ctx.Event()
    p = ctx.Process(target=_detonate_all, args=([(_plain(pat), payload) for pat, payload in pairs], sender, started))
    p.start()
    sender.close()  # the child holds the only write end, so its death reads as EOF below
    try:
        assert started.wait(60), "the ReDoS child process never started"
        for pattern, payload in pairs:
            shown = getattr(pattern, "pattern", pattern)
            if not receiver.poll(_hang_cap(timeout_sec)):
                p.terminate()
                raise AssertionError(f"🔥 ReDoS TRIGGERED! Regex hung on payload:\n{payload}\nRegex: {shown}")
            try:
                duration = receiver.recv()
            except EOFError:
                raise AssertionError(f"the ReDoS child died on payload {payload[:60]!r} for {shown}") from None
            assert duration < timeout_sec, (
                f"Regex took too long: {duration:.4f}s on payload {payload[:60]!r} for {shown}"
            )
    finally:
        if p.is_alive():
            p.terminate()
        p.join()


def _best_of_timing(pattern: re.Pattern, payload: str, trials: int = 5) -> float:
    """
    Times a single in-process `.search()` call, taking the minimum of
    several trials to filter out one-off OS scheduling noise (e.g. a
    preceding subprocess-based ReDoS test leaving a scheduling hiccup on
    the very next timing measurement). Used for scale-relative ReDoS
    sanity checks, which compare a ratio between two sizes rather than
    asserting an absolute wall-clock threshold -- absolute thresholds are
    flaky across CI hardware of varying speed.

    trials defaults to 5 (raised from 3, #713): a real CI failure on a
    contended macOS/Python-3.9 smoke-test runner measured a genuinely
    quadratic pattern's ratio at 2.49x -- just under the (also lowered,
    see the ratio callers) 2.5 threshold -- purely from timing noise
    under heavy parallel load. More trials tightens the min-of-N
    distribution further without changing what's being proven.
    """
    pattern = _plain(pattern)  # compiled before the clock starts
    return best_cpu_seconds(lambda: pattern.search(payload), trials)
