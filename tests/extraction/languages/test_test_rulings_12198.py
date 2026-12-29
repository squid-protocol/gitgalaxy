"""The `test` and `safety` rules after the owner rulings of 2026-12-28 (#12170, child #12198), through the real pipeline.

- The language's built-in runtime assertion is safety's in every language (C1, overturning #11123): Rust `assert!` /
  `assert_eq!` / `assert_ne!` and their `debug_assert*!` twins, Kotlin `assert(`, Swift `assert` / `precondition`.
- Runner controls (`jest.setTimeout`, `jest.useFakeTimers`, `t.Parallel`, `t.Helper`, `t.Log`) are not test sites.
- A call of an assertion helper the file itself declares is the file's own helper; an inherited one still counts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

CASES = [
    # built-in assertions: safety's, not test's
    ("rust", "fn f() { assert!(a); assert_eq!(a, b); assert_ne!(a, b); debug_assert!(c); }\n", 0, 4),
    ("rust", "fn f() { prop_assert_eq!(a, b); assert_matches!(x, Some(_)); }\n", 2, 0),
    ("kotlin", "fun f() { assert(a > 0) }\n", 0, 1),
    ("kotlin", "fun f() { assertEquals(1, a) }\n", 1, 0),
    ("swift", "func f() { assert(a > 0); precondition(b) }\n", 0, 2),
    # runner controls
    ("javascript", "function f() { jest.setTimeout(1000); jest.useFakeTimers(); }\n", 0, None),
    ("typescript", "function f() { vi.useFakeTimers(); vi.advanceTimersByTime(10); }\n", 0, None),
    ("go", 'package p\n\nfunc TestX(t *testing.T) {\n\tt.Parallel()\n\tt.Helper()\n\tt.Log("x")\n}\n', 1, None),
    # the ruled test-context calls and doubles
    ("go", 'package p\n\nfunc TestX(t *testing.T) {\n\tt.Run("a", func(t *testing.T) {\n\t})\n}\n', 2, None),
    ("javascript", "function f() { const m = jest.fn().mockReturnValue(1); }\n", 1, None),
    ("ruby", 'gw = double("gateway")\nallow(gw).to receive(:pay)\nflunk "no"\n', 3, None),
    ("ruby", "x = { double: 1 }\ny = a ? double : spy\n", 0, None),
    ("python", "def f(self):\n    self.addCleanup(g)\n    with self.subTest(n=1):\n        pass\n", 2, None),
    ("kotlin", 'fun f() { fail("no"); verify(exactly = 1) { m.go() } }\n', 2, None),
    # the file's own assertion helper is not a site; an inherited one is
    (
        "python",
        "class T(Base):\n    def assertValid(self, x):\n        pass\n    def go(self):\n        self.assertValid(1)\n",
        0,
        None,
    ),
    ("python", "class T(Base):\n    def go(self):\n        self.assertValid(1)\n", 1, None),
    ("ruby", "def assert_valid(r)\n  r\nend\nassert_valid user\n", 0, None),
    ("ruby", "assert_valid user\n", 1, None),
    ("c", "#define ASSERT_OK(x) do { if (!(x)) abort(); } while (0)\nvoid f(void) { ASSERT_OK(g()); }\n", 0, None),
    ("c", "void f(void) { ASSERT_OK(g()); }\n", 1, None),
    ("cpp", "#define EXPECT_OK(x) EXPECT_TRUE((x).ok())\nvoid f() { EXPECT_OK(g()); }\n", 1, None),
    ("kotlin", "fun <T> assertKind(x: Any?): T = x as T\nfun f() { assertKind<Int>(1) }\n", 0, None),
]


@pytest.mark.parametrize(("lang", "src", "test", "safety"), CASES)
def test_rulings_2026_12_28(lang: str, src: str, test: int, safety: int | None) -> None:
    assert run_snippet(lang, "test", src) == test
    if safety is not None:
        assert run_snippet(lang, "safety", src) == safety
