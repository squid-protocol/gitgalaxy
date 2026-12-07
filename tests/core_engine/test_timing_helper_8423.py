"""The shared CPU-clock helper (#8423): fastest-of-N, retry only after an over-limit run, one stated ReDoS limit."""

import gc
import sys
from pathlib import Path

import pytest

_TESTS = str(Path(__file__).resolve().parents[1])
if _TESTS not in sys.path:
    sys.path.insert(0, _TESTS)

from _timing import LINEARITY_ATTEMPTS, REDOS_LIMIT_S, assert_scales_linearly, best_cpu_seconds, cpu_best_of  # noqa: E402


def _clock(costs):
    """A fake clock: each run of the work advances it by the next cost."""
    state = {"t": 0.0, "i": 0, "start": True}

    def clock():
        if state["start"]:
            state["start"] = False
            return state["t"]
        state["start"] = True
        state["t"] += costs[state["i"]]
        state["i"] += 1
        return state["t"]

    return clock, state


def test_best_cpu_seconds_takes_the_fastest_run():
    clock, _ = _clock([0.9, 0.2, 0.5])
    assert abs(best_cpu_seconds(lambda: None, 3, clock=clock) - 0.2) < 1e-9


def test_a_passing_first_run_is_not_repeated():
    clock, state = _clock([0.1, 5.0, 5.0])
    assert cpu_best_of(lambda: None, REDOS_LIMIT_S, clock=clock) == 0.1
    assert state["i"] == 1


def test_a_stalled_first_run_is_retried_and_the_fastest_wins():
    clock, state = _clock([3.0, 0.4, 0.2])
    assert abs(cpu_best_of(lambda: None, REDOS_LIMIT_S, clock=clock) - 0.4) < 1e-9
    assert state["i"] == 2


def test_a_run_slow_every_time_stays_over_the_limit():
    clock, state = _clock([3.0, 2.0, 4.0])
    assert cpu_best_of(lambda: None, REDOS_LIMIT_S, clock=clock) == 2.0
    assert state["i"] == 3


@pytest.mark.parametrize("helper", [best_cpu_seconds, cpu_best_of])
@pytest.mark.parametrize("enabled", [True, False])
def test_the_collector_is_off_while_timing_and_restored_even_when_the_work_raises(helper, enabled):
    seen = []

    def work():
        seen.append(gc.isenabled())
        raise ValueError("boom")

    was_enabled = gc.isenabled()
    try:
        gc.enable() if enabled else gc.disable()
        with pytest.raises(ValueError):
            helper(work)
        assert seen == [False]
        assert gc.isenabled() is enabled
    finally:
        gc.enable() if was_enabled else gc.disable()


def _linear(clock, **kw):
    """assert_scales_linearly over a 4x input (limit 8x), one repeat per side: the clock's costs are
    small, large, small, large, ..."""
    return assert_scales_linearly(lambda _n: None, 1000, 4000, repeats=1, clock=clock, **kw)


def test_a_linear_first_measurement_is_not_repeated():
    clock, state = _clock([0.1, 0.4, 9.0, 9.0])
    assert abs(_linear(clock) - 4.0) < 1e-9
    assert state["i"] == 2


def test_a_noisy_large_side_is_measured_again_and_the_lowest_ratio_counts():
    """#9042: the large input missed every quiet window once (9x against a limit of 8x); the next measurement is
    clean, so the code is shown linear."""
    clock, state = _clock([0.1, 0.9, 0.1, 0.45])
    assert abs(_linear(clock) - 4.5) < 1e-9
    assert state["i"] == 4


def test_a_quadratic_regression_still_fails_every_attempt():
    clock, state = _clock([0.1, 1.6] * LINEARITY_ATTEMPTS)
    with pytest.raises(AssertionError, match=r"16\.0x .*the lowest of 3 measurements"):
        _linear(clock, what="quadratic")
    assert state["i"] == 2 * LINEARITY_ATTEMPTS


def test_attempts_of_one_is_the_old_single_measurement():
    clock, state = _clock([0.1, 0.9, 0.1, 0.4])
    with pytest.raises(AssertionError, match=r"9\.0x"):
        _linear(clock, attempts=1)
    assert state["i"] == 2


def test_the_redos_harnesses_take_their_default_limit_from_the_helper():
    import inspect

    langs = str(Path(__file__).resolve().parents[1] / "extraction" / "languages")
    ext = str(Path(__file__).resolve().parents[1] / "extraction")
    for d in (langs, ext):
        if d not in sys.path:
            sys.path.insert(0, d)
    import _extraction_harness
    import _strict_harness

    for mod in (_strict_harness, _extraction_harness):
        assert inspect.signature(mod.assert_redos_immune).parameters["timeout_sec"].default == REDOS_LIMIT_S
