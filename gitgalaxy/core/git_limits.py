"""How long a scan waits for git (#12438).

A git that goes silent (a hung network filesystem, a partial clone fetching from a dead remote) must not hang the scan:

* `GIT_CALL_TIMEOUT_S` is the `timeout=` of every one-shot git call in the scan. It is far above any honest call.
* `GitWatchdog` guards a streamed `git log`. A check inside `for line in process.stdout` never runs while git prints
  nothing, so the watchdog kills the process from another thread and the read ends.
"""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Iterable, Iterator

# A stall limit, not a performance budget: a call that hits it is answered by the caller's logged fallback.
GIT_CALL_TIMEOUT_S = 300.0

# The reader ends a stream that is still printing by its own clock. The watchdog waits this much longer, so that it
# acts only on a silent git and the two never race.
_GRACE_S = 0.25


class GitWatchdog:
    """Kills `process` once `budget_s` has passed since `lines()` began, or once git has printed nothing for `idle_s`.

    `None` or infinity means no such limit; with neither, no thread is started. `fired` says that the output was cut.
    """

    def __init__(
        self, process: subprocess.Popen[str], *, budget_s: float | None = None, idle_s: float | None = None
    ) -> None:
        self._process = process
        self._budget_s = float("inf") if budget_s is None else max(budget_s, 0.0) + _GRACE_S
        self._idle_s = float("inf") if idle_s is None else idle_s
        self._start = self._last = 0.0
        self._stop = threading.Event()
        self.fired = False

    def lines(self, stream: Iterable[str]) -> Iterator[str]:
        """The lines of `stream`, which ends when the watchdog kills git."""
        self._start = self._last = time.monotonic()
        if min(self._budget_s, self._idle_s) != float("inf"):
            threading.Thread(target=self._watch, name="git-watchdog", daemon=True).start()
        try:
            for line in stream:
                if self.fired:  # what is left in the pipe may end in half a line
                    return
                yield line
                self._last = time.monotonic()
        finally:
            self._stop.set()

    def _watch(self) -> None:
        while True:
            now = time.monotonic()
            left = min(self._start + self._budget_s - now, self._last + self._idle_s - now)
            if left <= 0:
                break
            if self._stop.wait(min(left, threading.TIMEOUT_MAX)):
                return
        if not self._stop.is_set():
            self.fired = True  # before the kill, so that the reader sees it when the pipe closes
            self._process.kill()
