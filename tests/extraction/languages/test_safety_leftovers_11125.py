"""`safety` leftovers from #11739 (#11125, #11123): TypeScript, Go, C++ and Kotlin sites and lookalikes."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import assert_scales_linearly  # noqa: E402


def _count(lang: str, text: str) -> int:
    return sum(1 for _ in LANGUAGE_DEFINITIONS[lang]["rules"]["safety"].finditer(text))


CASES = [
    # TypeScript: the keyword before its block, and the promise handler
    ("typescript", "try {\n} catch (e: unknown) {\n} finally {\n}", 3),
    ("typescript", "try\n{ a() } catch { b() }", 2),
    ("typescript", "p.catch(onError);", 1),
    ("typescript", "p.catch<void>(onError);", 1),
    # ... not `.finally(`, a key, a declaration or a property called like the keyword
    ("typescript", "p.finally(() => done());", 0),
    ("typescript", "Effect.try({ try: () => 1, catch: (cause) => cause })", 0),
    ("typescript", "catch<T = never>(reject?: (r: unknown) => T): Promise<T>;", 0),
    ("typescript", "finally(onfinally?: (() => void) | null): Promise<T> {", 0),
    ("typescript", "x.try; y.finally = 1;", 0),
    # type predicates sit in return-type position; one predicate is one site
    ("typescript", "function f(x: any): x is string {", 1),
    ("typescript", "const g = (x: unknown): x is Foo => true;", 1),
    ("typescript", "type Guard = (x: unknown) => x is Foo;", 1),
    ("typescript", "isLeaf(): this is Leaf;", 1),
    ("typescript", "function h(x: any): asserts x is string {", 1),
    ("typescript", "function h(x: any): asserts x {", 1),
    ("typescript", 'throw new Error("referer is already specified");', 0),
    ("typescript", 'log("Navigation is interrupted: this is it");', 0),
    # runtime validators and optional calls
    ("typescript", "if (Array.isArray(a) && Number.isFinite(n) && Object.hasOwn(o, k)) {}", 3),
    ("typescript", "Number.isNaN(x); Number.isInteger(x); Number.isSafeInteger(x);", 3),
    ("typescript", "Number.parseInt(x); Array.from(a);", 0),
    ("typescript", "host.cache?.(); a?.[0]; b?.c;", 3),
    ("typescript", "const y = x ?.5 : 1;", 0),
    ("typescript", "Debug.assert(isInJSFile(node));", 1),
    # Go: a `!=` error check on either side, any error-like name
    ("go", "if err != nil {", 1),
    ("go", "if err == nil {", 1),
    ("go", "if _, err := f(); err == nil {", 1),
    ("go", "if e.err == nil && n > 0 {", 1),
    ("go", "if err == nil || err.Error() != want {", 1),
    ("go", "case err == nil:", 1),
    ("go", "if nil == lastErr {", 1),
    ("go", "err == nil", 0),  # pinned by test_go_strict
    ("go", "return err == nil", 0),
    ("go", "if node == nil {", 0),
    ("go", "if nil != lastErr {", 1),
    ("go", "return s.parseError2 != nil", 1),
    ("go", "if err == io.EOF {", 0),
    ("go", "if node != nil {", 0),
    # Go comma-ok: index, type assertion, receive
    ("go", "v, ok := m[k]", 1),
    ("go", "if v, ok := b.args[key]; ok {", 1),
    ("go", "val, found = s.items[i][j]", 1),
    ("go", "n, isNode := x.(*Node)", 1),
    ("go", "c, ok := cmd.(interface{ Name() string })", 1),
    ("go", "s, ok := f().value.(string)", 1),
    ("go", "msg, open := <-ch", 1),
    ("go", "_, ok = <-ctx.Done()", 1),
    ("go", "d, ok := (m[k]), true", 0),
    ("go", "v, ok := f()", 0),
    ("go", "v, ok := f(m[k])", 0),
    ("go", "a, b = x[0], y", 0),
    ("go", "a[i], a[j] = a[j], a[i]", 0),
    ("go", "a, b := s[1:], t", 0),
    ("go", "head, tail := s[0], s[1:]", 0),
    ("go", "for k, v := range m[x] {", 0),
    ("go", "switch a, b := x.(type) {", 0),
    ("go", "x, y := m[k].Split()", 0),
    ("go", "v := m[k]", 0),
    # C++
    ("cpp", "int n = opt.value_or(0);", 1),
    ("cpp", "auto n = p->value_or<int>(0);", 1),
    ("cpp", "auto n = opt.value_or<std::pair<int, int>>({});", 1),
    ("cpp", "value_or_default(x); opt.value_orx(1); int value_or = 0;", 0),
    # Kotlin: declarations are not calls
    ("kotlin", "fun <T> Result<T>.onFailure(action: (Throwable) -> Unit): Result<T> {", 0),
    ("kotlin", "public inline fun <R> R.runCatching(block: R.() -> R) =", 0),
    ("kotlin", "fun Foo.check(@Suppress value: Int) {", 0),
    ("kotlin", "fun Foo.require(crossinline lazy: () -> Any) {", 0),
    ("kotlin", "fun String.onSuccess(\n    action: () -> Unit,\n) {", 0),
    ("kotlin", "result.onFailure { log(it) }", 1),
    ("kotlin", "result.onFailure(::log).onSuccess(action = done)", 2),
    ("kotlin", "check(a::isInitialized)", 1),
    ("kotlin", "require(x > 0) { \"x: $x\" }", 1),
    ("kotlin", "val v = requireNotNull(map[key])", 1),
]


@pytest.mark.parametrize("lang,text,expected", CASES)
def test_safety_sites(lang: str, text: str, expected: int) -> None:
    assert _count(lang, text) == expected


@pytest.mark.parametrize(
    "lang,unit",
    [
        ("typescript", "): x "),
        ("typescript", "catch ( "),
        ("go", ", a = b.c"),
        ("go", ", a := b[c]."),
        ("go", "err "),
        ("cpp", ".value_or<a<"),
        ("kotlin", "check(@a("),
    ],
)
def test_safety_rules_scale_linearly(lang: str, unit: str) -> None:
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["safety"]
    assert_scales_linearly(lambda n: list(rule.finditer(unit * n)), 4000, 32000)
