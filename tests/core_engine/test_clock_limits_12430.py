"""#12430: a time limit that code enforces with its own clock, or an OS alarm, is a `timeout` bound."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_cpu_below

from gitgalaxy.core.clock_limits import find_clock_limits
from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds


def _timeouts(dialect: str, code: str) -> list[tuple[str, str]]:
    return [
        (b["construct"], b["literal"]) for b in extract_scarcity_bounds(dialect, code) if b["bound_kind"] == "timeout"
    ]


ENFORCED = [
    ("python", "signal.alarm(60)\n", ("signal.alarm", "60")),
    ("python", "signal.setitimer(signal.ITIMER_REAL, 5)\n", ("signal.setitimer", "5")),
    ("python", "while time.monotonic() < deadline:\n    poll()\n", ("monotonic", "deadline")),
    ("python", "for x in xs:\n    if time.time() - t0 > 60:\n        break\n", ("time.time", "60")),
    ("python", "while True:\n    now = time.time()\n    if now >= end: raise Late()\n", ("time.time", "end")),
    (
        "python",
        "while True:\n    rem = end - time.monotonic()\n    if rem <= 0:\n        return\n",
        ("monotonic", "rem"),
    ),
    ("python", "while not (seen and time.time() - last > 1):\n    poll()\n", ("time.time", "1")),
    ("python", "if start + limit < time.monotonic():\n    raise BatchTimeout()\n", ("monotonic", "start + limit")),
    ("go", "for time.Now().Before(deadline) {\n}\n", ("time.Now", "deadline")),
    ("go", "for {\n if time.Since(t) > 5*time.Second {\n  return\n }\n}\n", ("time.Since", "5*time.Second")),
    ("java", "while (System.nanoTime() < deadline) {\n}\n", ("System.nanoTime", "deadline")),
    (
        "java",
        "for (;;) {\n if (System.currentTimeMillis() - t > 50)\n  break;\n}\n",
        ("System.currentTimeMillis", "50"),
    ),
    ("java", "while (Instant.now().isBefore(end)) {}\n", ("Instant.now", "end")),
    ("javascript", "while (true) { if (Date.now() - t > 5000) { return } }\n", ("Date.now", "5000")),
    ("c_cpp", "for (;;) {\n if (time(NULL) - t > 60) {\n  break;\n }\n}\n", ("time(NULL)", "60")),
    ("c_cpp", "do { poll(); } while (time(NULL) < end);\n", ("time(NULL)", "end")),
    ("c_cpp", "setitimer(ITIMER_REAL, &it, NULL);\n", ("setitimer", "&it")),
    ("csharp", "while (sw.ElapsedMilliseconds < 5000) {\n}\n", ("ElapsedMilliseconds", "5000")),
    ("rust", "loop {\n if t.elapsed() > lim {\n  break;\n }\n}\n", ("elapsed", "lim")),
    ("rust", "while Instant::now() < deadline {\n}\n", ("Instant::now", "deadline")),
]


@pytest.mark.parametrize(("dialect", "code", "want"), ENFORCED)
def test_an_enforced_limit_is_a_timeout_bound(dialect: str, code: str, want: tuple[str, str]) -> None:
    assert _timeouts(dialect, code) == [want]


NOT_ENFORCED = [
    ("python", "signal.alarm(0)\n", "disarms the alarm"),
    ("python", "for x in xs:\n    if time.time() - t0 > 60:\n        log.warning('slow')\n", "only logs"),
    ("python", "def get(c):\n    if time.time() - c.at > TTL:\n        return None\n", "age of a cached value"),
    ("python", "for p in ps:\n    if time.time() - p.seen < 5:\n        return True\n", "too early yet"),
    (
        "python",
        "def w():\n    rx, end, i = f(), time.monotonic() + t, 0\n    while i < len(xs):\n        i += 1\n",
        "index",
    ),
    ("python", "s = 'while time.time() < end:'\n", "inside a string"),
    ("go", "for {\n if time.Since(t) < minWait {\n  return\n }\n}\n", "too early yet"),
    (
        "go",
        "for {\n if time.Now().After(exp) {\n  if err := skip(); err != nil {\n   return err\n  }\n  continue\n }\n}\n",
        "skips one expired item",
    ),
    ("javascript", "if (Date.now() - t > 5000) { console.log(t) }\n", "only logs"),
    ("c_cpp", "for (;;) { if (sts->expires > time(NULL)) { return x; } }\n", "still valid"),
]


@pytest.mark.parametrize(("dialect", "code", "why"), NOT_ENFORCED)
def test_a_clock_comparison_that_stops_nothing_is_not_a_bound(dialect: str, code: str, why: str) -> None:
    assert _timeouts(dialect, code) == [], why


def test_the_engines_own_limits_are_seen() -> None:
    root = Path(__file__).resolve().parents[2] / "gitgalaxy"
    history = _timeouts("python", (root / "metrics" / "chronometer.py").read_text(encoding="utf-8"))
    assert ("time.time", "timeout_limit") in history
    fuse = _timeouts("python", (root / "galaxyscope.py").read_text(encoding="utf-8"))
    assert ("signal.alarm", "fuse_s") in fuse


@pytest.mark.parametrize(
    "hostile",
    [
        "while time.time() < (" * 2000,
        "now = time.time()\n" * 3000,
        "if (Date.now() - t > 5) {\n" * 2000,
        "x = " + "- " * 20000 + "time.time()\n",
    ],
    ids=["open-parens", "many-clocks", "nested-ifs", "many-minus"],
)
def test_hostile_input_stays_cheap(hostile: str) -> None:
    for dialect in ("python", "javascript", "go"):
        assert_cpu_below(lambda d=dialect: find_clock_limits(hostile, d), 2.0, what=f"clock limits ({dialect})")
