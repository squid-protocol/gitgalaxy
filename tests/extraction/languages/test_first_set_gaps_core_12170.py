"""#12170: core-language forms the 2026-12-28 blind first sets found missing or wrongly counted.

Each is settled by its family's contract or by a dated ruling in signal_contracts.py. Families: thread_sleeps, ipc_rpc_bridges,
auth_middleware, ssr_boundaries, and the leftovers of inline_asm, lazy_evaluation and vectorized_math."""

import pytest

from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "python": ("def f():\n", "\n", "    "),
    "javascript": ("function f() {\n", "\n}\n", "  "),
    "java": ("class A {\n  void f() {\n", "\n  }\n}\n", "    "),
    "c": ("void f(void) {\n", "\n}\n", "  "),
    "cpp": ("void f() {\n", "\n}\n", "  "),
    "csharp": ("class A {\n  void F() {\n", "\n  }\n}\n", "    "),
    "go": ("package a\n\nfunc f() {\n", "\n}\n", "\t"),
    "rust": ("fn f() {\n", "\n}\n", "    "),
    "ruby": ("def f\n", "\nend\n", "  "),
    "php": ("<?php\nfunction f() {\n", "\n}\n", "    "),
    "kotlin": ("fun f() {\n", "\n}\n", "    "),
    "swift": ("func f() {\n", "\n}\n", "    "),
}

FOUND: list[tuple[str, str, str]] = []
NOT_FOUND: list[tuple[str, str, str]] = []

FOUND += [
    ("python", "thread_sleeps", "s.enter(30, 1, refresh)"),
    ("javascript", "thread_sleeps", "scheduler.postTask(save, { priority: 'background', delay: 50 });"),
    ("java", "thread_sleeps", "boolean ok = lock.tryLock(2, TimeUnit.SECONDS);"),
    ("java", "thread_sleeps", "sleepUninterruptibly(Duration.ofMillis(5));"),
    ("c", "thread_sleeps", "clock_nanosleep(CLOCK_REALTIME, 0, &ts, NULL);"),
    ("c", "thread_sleeps", "pthread_rwlock_timedwrlock(&rw, &abs);"),
    ("c", "thread_sleeps", "WaitForSingleObject(h, 500);"),
    ("cpp", "thread_sleeps", "cv->wait_until(lk, deadline);"),
    ("cpp", "thread_sleeps", "timer_.expires_after(std::chrono::seconds(1));"),
    ("csharp", "thread_sleeps", "job.Wait(250);"),
    ("csharp", "thread_sleeps", "done.WaitOne(waitTimeout);"),
    ("csharp", "thread_sleeps", "var t = new Timer(Tick, null, 0, 100);"),
    ("go", "thread_sleeps", "idleTimer.Reset(wait)"),
    ("rust", "thread_sleeps", "let m = inbox.recv_timeout(limit);"),
    ("rust", "thread_sleeps", "let mut t = time::interval(period);"),
    ("ruby", "thread_sleeps", "@cond.wait(@lock, limit)"),
    ("ruby", "thread_sleeps", "worker.join(5)"),
    ("ruby", "thread_sleeps", "jobs.pop(timeout: 1)"),
    ("php", "thread_sleeps", "$loop->addPeriodicTimer(1.0, $tick);"),
    ("php", "thread_sleeps", "\\usleep(100);"),
    ("kotlin", "thread_sleeps", "gate.await(1, TimeUnit.SECONDS)"),
    ("kotlin", "thread_sleeps", "fixedRateTimer(period = 10L) { tick() }"),
    ("swift", "thread_sleeps", "_ = sem.wait(timeout: limit)"),
    ("swift", "thread_sleeps", "src.schedule(deadline: .now())"),
]
NOT_FOUND += [
    ("python", "thread_sleeps", "form.enter(name)"),
    ("javascript", "thread_sleeps", "scheduler.postTask(save);"),
    ("java", "thread_sleeps", "long delay = base * 2;"),
    ("java", "thread_sleeps", "boolean ok = lock.tryLock();"),
    ("c", "thread_sleeps", "int sleep = 3;"),
    ("c", "thread_sleeps", "WaitForSingleObject(h, INFINITE);"),
    ("cpp", "thread_sleeps", "cv.wait(lk);"),
    ("csharp", "thread_sleeps", "job.Wait();"),  # ruling 2026-12-11 (#8863)
    ("csharp", "thread_sleeps", "int delay = Next(delay, max);"),
    ("csharp", "thread_sleeps", "done.WaitOne(Timeout.Infinite);"),
    ("go", "thread_sleeps", "buf.Reset()"),
    ("rust", "thread_sleeps", "let d = Duration::from(raw);"),
    ("ruby", "thread_sleeps", "@cond.wait(@lock)"),
    ("ruby", "thread_sleeps", "jobs.pop(true)"),
    ("php", "thread_sleeps", "$this->sleep(5);"),
    ("kotlin", "thread_sleeps", "yield()"),
    ("kotlin", "thread_sleeps", "val delay = 5L"),
    ("swift", "thread_sleeps", "sem.wait()"),
]


def _count(lang: str, family: str, code: str) -> int:
    head, tail, indent = WRAP[lang]
    body = "\n".join(indent + line for line in code.split("\n"))
    return run_snippet(lang, family, head + body + tail) - run_snippet(lang, family, head + tail)


@pytest.mark.parametrize("lang, family, code", FOUND)
def test_found(lang, family, code):
    assert _count(lang, family, code) >= 1


@pytest.mark.parametrize("lang, family, code", NOT_FOUND)
def test_left_alone(lang, family, code):
    assert _count(lang, family, code) == 0
