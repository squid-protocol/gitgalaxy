# ruff: noqa: S101
"""Go fatal calls and untimed waits (#10894, owner rulings 2026-12-11 in signal_contracts.py).

A test framework's fatal call that stops the running test is a `panics_and_aborts` site, as is a logger's Fatal / Panic.
An untimed wait on other work (`wg.Wait()`, errgroup `Wait()`) is `concurrency`. The receiver's declared type decides,
so every case here varies the spelling and the declaration form.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("go", LANGUAGE_DEFINITIONS)


def _n(family: str, src: str) -> int:
    streams = _PRISM.split_streams(src, "go")
    res = _EXTRACTOR.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get(family, 0))


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        # testing values: T, B, F, TB, under any receiver name, as parameter, field and closure parameter
        ('func TestA(t *testing.T) {\n    t.Fatal(1)\n    t.Fatalf("%d", 1)\n    t.FailNow()\n}\n', 3),
        ("func BenchmarkA(bench *testing.B) {\n    bench.Fatal(err)\n}\n", 1),
        ('func FuzzA(f *testing.F) {\n    f.Fatalf("x")\n}\n', 1),
        ("func check(tb testing.TB) {\n    tb.FailNow()\n}\n", 1),
        ("type h struct {\n    t *testing.T\n}\nfunc (x *h) stop() {\n    x.t.Fatal()\n}\n", 1),
        ('func TestA(t *testing.T) {\n    t.Run("a", func(sub *testing.T) {\n        sub.Fatal()\n    })\n}\n', 1),
        # testify's unconditional stops, also under a renamed import
        (
            (
                'func f(t T) {\n    require.Fail(t, "a")\n    require.Failf(t, "a", "b")\n    require.FailNow(t, "a")\n'
                '    require.FailNowf(t, "a", "b")\n    assert.FailNow(t, "a")\n    assert.FailNowf(t, "a", "b")\n}\n'
            ),
            6,
        ),
        ('import r "github.com/stretchr/testify/require"\nfunc f(t T) {\n    r.FailNow(t, "a")\n}\n', 1),
        # a logger's Fatal / Panic: a typed value, a chain, a `...Logger` field
        ('func f(l *zap.Logger) {\n    l.Fatal("x")\n    l.Panic("x")\n    l.Sugar().Fatalw("x")\n}\n', 3),
        ('func (s *S) f() {\n    s.logger.Fatalln("x")\n}\n', 1),
        # counted once where the registry rule already names the call
        ("func f() {\n    log.Fatal(1)\n}\n", 1),
        ('func f() {\n    log := logrus.New()\n    log.Fatalf("x")\n}\n', 1),
        # not a stop: a failing check that goes on, a skip, a check that stops only when it fails
        (
            (
                'func TestA(t *testing.T) {\n    t.Error(1)\n    t.Errorf("x")\n    t.Fail()\n    t.Skip()\n    t.SkipNow()\n'
                '    require.NoError(t, err)\n    require.Equal(t, 1, 2)\n    assert.Fail(t, "a")\n}\n'
            ),
            0,
        ),
        # an untyped receiver, a zap DPanic, a string and a comment
        ("func f(x Thing) {\n    x.Fatal()\n    x.FailNow()\n}\n", 0),
        ('func f(l *zap.Logger) {\n    l.DPanic("x")\n}\n', 0),
        ('func TestA(t *testing.T) {\n    // t.Fatal()\n    s := "t.FailNow()"\n    _ = s\n}\n', 0),
    ],
)
def test_fatal_calls(src, expected):
    assert _n("panics_and_aborts", src) == expected


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("func f() {\n    var wg sync.WaitGroup\n    wg.Wait()\n}\n", 1),
        ("func f(pending *sync.WaitGroup) {\n    pending.Wait()\n}\n", 1),
        ("func f() {\n    wg := &sync.WaitGroup{}\n    wg.Wait()\n}\n", 1),
        ("var wg sync.WaitGroup\nfunc f() {\n    wg.Wait()\n}\n", 1),
        ("type S struct {\n    wg sync.WaitGroup\n}\nfunc (s *S) f() {\n    s.wg.Wait()\n}\n", 1),
        ("func f(ctx context.Context) error {\n    g, ctx := errgroup.WithContext(ctx)\n    return g.Wait()\n}\n", 1),
        ("func f() error {\n    g := new(errgroup.Group)\n    return g.Wait()\n}\n", 1),
        ("func f() error {\n    var g errgroup.Group\n    return g.Wait()\n}\n", 1),
        # not this receiver: a process wait, and a type mention
        ("func f(c *exec.Cmd) {\n    c.Wait()\n}\n", 0),
        ("func f(wg *sync.WaitGroup, g *errgroup.Group) {}\n", 0),
    ],
)
def test_untimed_waits(src, expected):
    assert _n("concurrency", src) == expected
