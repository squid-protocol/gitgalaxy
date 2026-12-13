# ruff: noqa: S101
"""Go planted-test fixes (#9804-#9830, #9861): pipeline-level pins for the behaviours the planted cases only sample.

The planted cases (tests/planted/test_planted_go*.py) hold the counts; these pin the shapes a regex edit could silently
lose: the doc comment as a block above a declaration, the import-alias and typed-value call readers, the
Test<Upper> declaration test, and the false-hit guards that keep the new alternatives from reading a plain call.
"""

from __future__ import annotations

import pytest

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


def test_doc_is_one_hit_per_block_directly_above_a_declaration_9807_9808_9809():
    src = (
        "// Package q is a queue.\npackage q\n\n"
        "// Scale multiplies.\n//\n// It copies.\nfunc Scale() {\n    // note\n    x := 1 // trailing\n    _ = x\n}\n\n"
        "/*\nPoint is a position.\n*/\ntype Point struct{}\n\n"
        "// detached by a blank line\n\nfunc helper() {}\n"
        "func raw() string {\n    return `\n// Add returns.\nfunc Add() {}\n`\n}\n"
    )
    assert _eq(src)["doc"] == 3


def test_doc_directive_only_block_is_not_documentation_9345():
    assert _eq("//go:build linux\npackage main\n\n//go:noinline\nfunc f() {}\n")["doc"] == 0


def test_decorators_read_go_directive_lines_not_trailing_or_spaced_9806():
    src = "//go:noinline\nfunc a() {}\n\nvar (\n    //go:embed a.txt\n    a string\n)\n\nfunc b() {\n    x := 1 //go:nosplit\n    // go:generate x\n    _ = x\n}\n"
    assert _eq(src)["decorators"] == 2


@pytest.mark.parametrize(
    ("family", "src", "k"),
    [
        ("debug_prints", 'import f "fmt"\nfunc s(x int) { f.Println(x) }\n', 1),
        ("io", 'import fs "os"\nfunc r(p string) { fs.ReadFile(p) }\n', 1),
        ("thread_sleeps", 'import t "time"\nfunc n() { t.Sleep(1) }\n', 1),
        ("thread_sleeps", 'import t "time"\nfunc n() { x := "t.Sleep(1)"; _ = x }\n', 0),
        ("time_date_logic", "func f(t time.Time, loc *time.Location) { u := t.In(loc); _ = u.Format(x) }\n", 2),
        ("time_date_logic", "func f(wg *sync.WaitGroup, s Set) { wg.Add(1); s.Add(2) }\n", 0),
        ("reflection_metaprogramming", 'func f(v reflect.Value) { v.FieldByName("a").SetInt(1) }\n', 2),
        ("reflection_metaprogramming", "func f(x any) reflect.Type { return reflect.TypeOf(x) }\n", 1),
        ("telemetry", 'func f(l *zap.Logger) { l.Info("up"); s.logger.Errorf("x") }\n', 2),
        ("telemetry", "func f() { log.Println(1); c.Inc(); span.End() }\n", 3),
        ("regex_execution", 'func f(s string) []string { return strings.Split(s, ",") }\n', 0),
        ("regex_execution", "func f(re *regexp.Regexp, s string) []string { return re.Split(s, -1) }\n", 1),
        ("concurrency", "func f() { g.Go(func() error { return nil }) }\n", 1),
        ("generics", 'func f(m map[string]int, i int) int { return m["a"] + arr[i] }\n', 0),
        ("generics", "func f() { s := Stack[int]{}; _ = Map[int, string](a, b); _ = s }\n", 2),
        ("test", "func TestOk(t *testing.T) {}\nfunc TestNot(x int) {}\nfunc helper(tb testing.TB) {}\n", 2),
        ("cleanup", "func f() { defer f.Close(); defer cancel(); close(ch); clear(m) }\n", 4),
        ("cleanup", "func (c *Conn) Close() error { return nil }\n", 0),
        ("sync_locks", "func (g *Gate) Lock() {}\nfunc f() { mu.TryLock() }\n", 1),
        ("closures", "func f() func(int) int { return func(x int) int { return x } }\n", 1),
        ("bitwise_ops", "func f(x uint8) uint8 { x &= ^uint8(1); return x }\n", 2),
        ("explicit_casts", "func f(n int) time.Duration { return time.Duration(n) }\n", 1),
        ("panics_and_aborts", 'func f() { log.Fatalf("x"); log.Panicln(1); log.Fatal(2) }\n', 3),
    ],
)
def test_go_pipeline_counts(family: str, src: str, k: int) -> None:
    assert _eq(src)[family] == k
