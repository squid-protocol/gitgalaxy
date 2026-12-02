# ruff: noqa: S101
"""Go holdout fixes (#9916-#9929, #9815, #9810): pins of the constructs, not of the spellings the holdout cases used.

The holdout cases (tests/planted_holdout/test_holdout_go*.py) hold the counts for the shapes their author wrote. These
pins vary the SPELLING of each construct (a different package alias, a different method of the same package, a
declaration form the case did not use) so a rule that only knew the failing token would fail here.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core import go_bound_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("go", LANGUAGE_DEFINITIONS)


def _eq(src: str) -> dict:
    streams = _PRISM.split_streams(src, "go")
    res = _EXTRACTOR.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return res["equations"]


def _n(family: str, src: str) -> int:
    return int(_eq(src).get(family, 0))


# ---- declared types: the receiver's type decides, wherever the declaration is --------------------------------------------


@pytest.mark.parametrize(
    ("family", "src", "expected"),
    [
        # sync_locks: every method of a typed atomic, declared as a struct field, a parameter, a local and a package var
        (
            "sync_locks",
            "type C struct {\n    hits atomic.Int64\n}\nfunc (c *C) Hit() int64 {\n    c.hits.Add(1)\n    return c.hits.Load()\n}\n",
            2,
        ),
        ("sync_locks", "func f(n *atomic.Uint32) {\n    n.Store(1)\n    n.CompareAndSwap(1, 2)\n    n.Swap(3)\n}\n", 3),
        (
            "sync_locks",
            "func f() bool {\n    var done atomic.Bool\n    done.Store(true)\n    return done.Load()\n}\n",
            2,
        ),
        ("sync_locks", "var ready atomic.Pointer[Config]\nfunc f() *Config {\n    return ready.Load()\n}\n", 1),
        # the same words on an untyped receiver are not atomics
        ("sync_locks", "func f(m Map, wg Group) {\n    m.Add(1)\n    wg.Load()\n}\n", 0),
        # a lock or atomic TYPE is not a site, a call is (Q2)
        (
            "sync_locks",
            "type S struct {\n    mu sync.RWMutex\n    n atomic.Int64\n}\nfunc f(mu *sync.Mutex, g *Gate) {}\n",
            0,
        ),
        ("sync_locks", "func f(l sync.Locker) {\n    l.Lock()\n    l.Unlock()\n}\n", 2),
        # concurrency: an await is a call on a WaitGroup / errgroup receiver, whatever its name; a type mention is nothing
        ("concurrency", "func f() {\n    var group sync.WaitGroup\n    group.Wait()\n}\n", 1),
        ("concurrency", "func f(g *errgroup.Group) error {\n    return g.Wait()\n}\n", 1),
        ("concurrency", "func f(g *errgroup.Group) {\n    g.TryGo(work)\n}\n", 1),
        ("concurrency", "type P struct {\n    wg sync.WaitGroup\n}\nfunc (p *P) Stop() {\n    p.wg.Wait()\n}\n", 1),
        (
            "concurrency",
            "func f(ch chan int, out <-chan string, g *errgroup.Group) (chan bool, error) {\n    return make(chan bool), nil\n}\n",
            0,
        ),
        ("concurrency", "func f(c *exec.Cmd, cond *Cond) {\n    c.Wait()\n    cond.Wait()\n}\n", 0),
        # io: the whole database/sql call set on DB, Tx, Stmt and Conn values
        (
            "io",
            "func f(db *sql.DB) {\n    tx, _ := db.BeginTx(ctx, nil)\n    tx.ExecContext(ctx, q)\n    tx.Commit()\n    db.PingContext(ctx)\n}\n",
            4,
        ),
        ("io", "func f(db *sql.DB) {\n    st, _ := db.Prepare(q)\n    st.QueryRow(1)\n}\n", 2),
        ("io", "type R struct {\n    db *sql.DB\n}\nfunc (r *R) Get() {\n    r.db.QueryRowContext(ctx, q)\n}\n", 1),
        ("io", "func f(rows *sql.Rows) {\n    rows.Next()\n    rows.Scan(&a)\n}\n", 0),
        ("io", "func f(db *gorm.DB) {\n    db.Query(q)\n}\n", 0),
        # regex_execution: every evaluating method of a *regexp.Regexp, on any receiver name and declaration form
        (
            "regex_execution",
            "func f(pat *regexp.Regexp, b []byte) {\n    pat.Match(b)\n    pat.FindAll(b, -1)\n    pat.ReplaceAll(b, nil)\n}\n",
            3,
        ),
        (
            "regex_execution",
            "var word = regexp.MustCompilePOSIX(`a+`)\nfunc f(b []byte) [][]byte {\n    return word.FindAllSubmatch(b, -1)\n}\n",
            2,
        ),
        ("regex_execution", "func f() {\n    r, _ := regexp.CompilePOSIX(`x`)\n    r.FindIndex(nil)\n}\n", 2),
        ("regex_execution", "func f(m Matcher, b []byte) {\n    m.Match(b)\n    m.Find(b)\n}\n", 0),
        # time: every arithmetic, format, zone and epoch method, on a field, a parameter and a derived value
        (
            "time_date_logic",
            'type E struct {\n    Created time.Time\n}\nfunc (e *E) f() string {\n    return e.Created.UTC().Format("x")\n}\n',
            2,
        ),
        ("time_date_logic", "func f(t time.Time) {\n    t.Weekday()\n    t.UnixNano()\n    t.Round(time.Hour)\n}\n", 3),
        (
            "time_date_logic",
            "func f(t time.Time) {\n    t.Year()\n    t.Month()\n    t.Before(t)\n    t.IsZero()\n}\n",
            0,
        ),
        ("time_date_logic", "func f(d time.Duration) time.Duration {\n    return d.Round(time.Second)\n}\n", 1),
        # reflect: any method of a reflect value, a field of one included
        (
            "reflection_metaprogramming",
            "type W struct {\n    v reflect.Value\n}\nfunc (w *W) n() int {\n    return w.v.NumField()\n}\n",
            1,
        ),
        # test: failing assertions, a case declaration and a fixture on testing.T / B / F / TB values
        ("test", "func TestX(t *testing.T) {\n    t.Fatal(1)\n    t.Fail()\n    t.Cleanup(f)\n}\n", 4),
        (
            "test",
            'func BenchmarkX(b *testing.B) {\n    b.Errorf("x")\n    b.ReportAllocs()\n    b.Log(1)\n    b.Skip()\n}\n',
            2,
        ),
        ("test", 'func helper(tb testing.TB) {\n    tb.Helper()\n    tb.Errorf("x")\n}\n', 2),
        ("test", "func FuzzX(f *testing.F) {\n    f.Add(1)\n    f.Fuzz(g)\n}\n", 3),
        ("test", "func names() {\n    contest.Run()\n    attest.Errorf(1)\n}\n", 0),
    ],
)
def test_receiver_type_decides(family, src, expected):
    assert _n(family, src) == expected


# ---- import-bound names ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("family", "src", "expected"),
    [
        (
            "reflection_metaprogramming",
            'import rf "reflect"\nfunc f(x any) string {\n    return rf.TypeOf(x).Name()\n}\n',
            2,
        ),
        (
            "reflection_metaprogramming",
            'import (\n    ref "reflect"\n)\nfunc f(x any) int {\n    v := ref.ValueOf(x)\n    return v.NumField()\n}\n',
            2,
        ),
        ("sync_locks", 'import at "sync/atomic"\nfunc f(n *int64) {\n    at.AddInt64(n, 1)\n}\n', 1),
        ("cleanup", 'import fsys "os"\nfunc f(p string) error {\n    return fsys.RemoveAll(p)\n}\n', 1),
        ("io", 'import pg "github.com/jackc/pgx/v5"\nfunc f() {\n    pg.Connect(ctx, u)\n}\n', 1),
        ("regex_execution", 'import re2 "regexp"\nfunc f() {\n    re2.MustCompilePOSIX(`a`)\n}\n', 1),
        ("time_date_logic", 'import tm "time"\nfunc f() tm.Time {\n    return tm.Now().In(loc)\n}\n', 2),
        ("sync_locks", 'import sql "github.com/jmoiron/sqlx"\nfunc f(db *sql.DB) {\n    db.Query(q)\n}\n', 0),
    ],
)
def test_import_alias_is_resolved_for_any_package(family, src, expected):
    assert _n(family, src) == expected


def test_package_name_follows_the_path_convention():
    assert go_bound_calls.package_name("github.com/jackc/pgx/v5") == "pgx"
    assert go_bound_calls.package_name("gopkg.in/yaml.v3") == "yaml"
    assert go_bound_calls.package_name("net/http") == "http"
    assert go_bound_calls.alias_bindings(
        'import f "fmt"\nimport (\n    pg "github.com/jackc/pgx/v5"\n    "os"\n)\n'
    ) == {
        "f": "fmt",
        "pg": "pgx",
    }


# ---- the construct, not the token ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("family", "src", "expected"),
    [
        # closures: a func literal whose result type is a func type, to any depth up to three signatures
        (
            "closures",
            "func mk() func(int) func(int) int {\n    return func(a int) func(int) int {\n        return func(b int) int { return a + b }\n    }\n}\n",
            2,
        ),
        ("closures", "var f = func(a int) func() func() int {\n    return nil\n}\n", 1),
        ("closures", "type F func(int) func(int) int\nfunc mk() func(int) func(int) int {\n    return nil\n}\n", 0),
        # decorators: every directive form of the file
        ("decorators", "//go:build linux\n// +build linux\n\npackage p\n\n//export Add\nfunc Add() {}\n", 3),
        ("decorators", "//line gen.y:12\npackage p\n", 1),
        ("decorators", "package p\nfunc f() {\n    // +build not a constraint here\n    //export x\n}\n", 0),
        # explicit_casts: a conversion to a parenthesised type, and to a type the file declares (Q21)
        ("explicit_casts", "func f(p unsafe.Pointer) *T {\n    return (*T)(p)\n}\n", 1),
        ("explicit_casts", "func f(s string) []byte {\n    return ([]byte)(s)\n}\n", 1),
        (
            "explicit_casts",
            "type Meters int\ntype (\n    Feet   int\n    Inches int\n)\nfunc f(x int) (Meters, Feet) {\n    return Meters(x), Feet(x)\n}\n",
            2,
        ),
        ("explicit_casts", "func f(x int) int {\n    return Meters(x)\n}\n", 0),
        (
            "explicit_casts",
            "type Meters int\nfunc (m Meters) Double() Meters {\n    return m * 2\n}\nfunc f(x Meters) Meters {\n    return x.Double()\n}\n",
            0,
        ),
        # state_mutation: a blank-only target list writes nothing, a header assignment writes
        ("state_mutation", "func f(a, b int) {\n    _, _ = a, b\n    _ = a\n}\n", 0),
        ("state_mutation", "func f() {\n    var n int\n    n, _ = g()\n}\n", 1),
        (
            "state_mutation",
            "func f() {\n    var err error\n    if err = op(); err != nil {\n        return\n    }\n}\n",
            1,
        ),
        ("state_mutation", "func f() {\n    var x int\n    switch x = g(); x {\n    }\n}\n", 1),
        ("state_mutation", "func f() {\n    if v := g(); v != nil {\n    }\n}\n", 0),
        # telemetry: a field constructor is not a log call
        (
            "telemetry",
            'func f(l *zap.Logger, err error) {\n    l.Warn("x", zap.Error(err), zap.String("k", "v"))\n}\n',
            1,
        ),
        ("telemetry", 'func f() {\n    slog.InfoContext(ctx, "x")\n    slog.Log(ctx, 1, "x")\n}\n', 2),
        # cleanup: external-state removal; a Close inside a deferred closure is one site (Q22); delete is not cleanup (Q4)
        ("cleanup", "func f(p string) {\n    os.Remove(p)\n    os.RemoveAll(p)\n}\n", 2),
        ("cleanup", "func f(f *os.File) {\n    defer func() { _ = f.Close() }()\n}\n", 1),
        (
            "cleanup",
            "func f(f *os.File) {\n    defer func() {\n        if err := f.Close(); err != nil {\n            log.Println(err)\n        }\n    }()\n}\n",
            1,
        ),
        ("cleanup", "func f(f *os.File) {\n    defer func() { note() }()\n}\n", 1),
        ("cleanup", 'func f(m map[string]int) {\n    delete(m, "k")\n}\n', 0),
        ("state_mutation", 'func f(m map[string]int) {\n    delete(m, "k")\n}\n', 1),
    ],
)
def test_construct_forms(family, src, expected):
    assert _n(family, src) == expected
