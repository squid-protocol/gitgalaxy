"""Load-independent performance assertions for tests (#4477).

A test that asserts "this took < 1.0 s" on a wall clock measures the CI runner, not the code: three
`pytest -n auto` parts on one 4-core runner stretch a 0.09 s call past 1 s. Two rules replace it:

1. Measure CPU time of the calling thread (`time.thread_time`), not wall time. Time spent descheduled
   while other workers run is not counted, which is most of the noise on a loaded machine.
2. Take the MINIMUM of several repeats. Noise only ever adds time, so the minimum converges on the
   cost of the code itself.
3. Pause the cyclic garbage collector while the clock runs (as `timeit` does). A full collection walks every
   live object, so late in a suite process it charges the session's heap to whichever input allocates enough
   to trigger it: a linear pass read 9x to 14x for a 4x input on CI (#10424).

`assert_scales_linearly` then proves the property the tests care about, "no quadratic or catastrophic
growth", as a RATIO between a small and a large input of the same work (linear ~k, quadratic ~k^2 for
a k-times larger input), which is independent of the machine's absolute speed. `assert_cpu_below` is
for a single fixed pathological payload: the bound must sit far above the honest cost and far below
what a super-linear regression would cost on that payload (state both in the calling test).
"""

from __future__ import annotations

import gc
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

# Smallest CPU time we trust as a ratio denominator: below this the clock tick, not the code, dominates.
# Windows `thread_time` advances in ~15.6 ms ticks, so a 16 ms sample can be a single tick (#4840: 0.0156 s
# vs 0.1250 s read as 8.0x for a 4x input). 50 ms is >= 3 ticks; size `small` so honest work clears it.
MIN_RELIABLE_S = 0.05


# The ReDoS limit, stated once: a single regex run on a fixed payload must take less CPU than this (#8423).
# The honest cost of every rule is far below it and a catastrophic pattern runs for minutes.
REDOS_LIMIT_S = 1.0
# Fastest-of-N for "this must be fast" checks: noise only adds time (#8210).
CPU_REPEATS = 3
# A linearity ratio over its limit is measured again, up to this many times in all (see assert_scales_linearly).
LINEARITY_ATTEMPTS = 3


@contextmanager
def _gc_paused() -> Iterator[None]:
    """Collector off for the block, then back to how it was."""
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


def best_cpu_seconds(work: Callable[[], Any], repeats: int = 5, clock: Callable[[], float] | None = None) -> float:
    """The minimum CPU time of `repeats` runs of `work` (see the module docstring for why).
    `clock` is injectable so the helper (and `linear_assert`) can be tested on a deterministic clock."""
    clock = clock or time.thread_time
    best = float("inf")
    with _gc_paused():
        for _ in range(repeats):
            start = clock()
            work()
            best = min(best, clock() - start)
    return best


def cpu_best_of(
    work: Callable[[], Any],
    limit_s: float | None = None,
    repeats: int = CPU_REPEATS,
    clock: Callable[[], float] | None = None,
) -> float:
    """The fastest CPU time of up to `repeats` runs of `work`.

    With `limit_s`, a run under the limit returns at once (the minimum cannot get worse than a passing run), so
    a passing check costs one run and only a slow first run pays for the retries."""
    clock = clock or time.thread_time
    best = float("inf")
    with _gc_paused():
        for _ in range(repeats):
            start = clock()
            work()
            best = min(best, clock() - start)
            if limit_s is not None and best < limit_s:
                break
    return best


def assert_scales_linearly(
    work: Callable[[int], Any],
    small: int,
    large: int,
    *,
    max_ratio: float | None = None,
    repeats: int = 5,
    attempts: int = LINEARITY_ATTEMPTS,
    what: str = "work",
    clock: Callable[[], float] | None = None,
) -> float:
    """Assert `work(large)` costs about `large/small` times `work(small)`, not its square.

    The default `max_ratio` is the geometric middle between linear (k) and quadratic (k*k), so a
    quadratic regression is caught at k >= 3 with room for noise on both sides. Pick `small` so that
    `work(small)` takes 50+ ms of CPU (several Windows clock ticks) (MIN_RELIABLE_S floors the denominator).

    A measurement over the limit is taken again, up to `attempts` times in all, and the lowest ratio counts. The
    minimum of `repeats` runs only finds a quiet moment as long as one run, and the large input runs several times
    longer than the small one, so on a shared runner the large side can miss every quiet window while the small side
    finds one (#9042: 9.4x, 8.2x and 8.1x against an 8x limit, on three runs of one test that measures 4.4x on an idle
    box). Noise only adds time, so one measurement under the limit proves the code is not super-linear, and a real
    quadratic regression reads ~k*k on every attempt and still fails. A passing check costs one measurement.
    Returns the lowest measured ratio."""
    k = large / small
    limit = max_ratio if max_ratio is not None else k**1.5
    best = (float("inf"), 0.0, 0.0)  # ratio, t_large, t_small of the attempt with the lowest ratio
    for _ in range(max(1, attempts)):
        t_small = max(best_cpu_seconds(lambda: work(small), repeats, clock), MIN_RELIABLE_S)
        t_large = best_cpu_seconds(lambda: work(large), repeats, clock)
        best = min(best, (t_large / t_small, t_large, t_small))
        if best[0] < limit:
            break
    ratio, t_large, t_small = best
    assert ratio < limit, (
        f"{what}: {large} units cost {ratio:.1f}x {small} units (CPU {t_large:.4f}s vs {t_small:.4f}s, the lowest of "
        f"{attempts} measurements); linear is ~{k:g}x, quadratic ~{k * k:g}x, limit {limit:g}x"
    )
    return ratio


def assert_cpu_below(work: Callable[[], Any], bound_s: float, *, repeats: int = 3, what: str = "work") -> float:
    """Assert the best-of-`repeats` CPU time of `work` is under `bound_s`. Returns that time."""
    best = best_cpu_seconds(work, repeats)
    assert best < bound_s, f"{what}: best CPU time {best:.3f}s of {repeats} runs, bound {bound_s}s"
    return best
