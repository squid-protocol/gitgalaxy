"""#10128: a TypeScript call is a call however type syntax parts the callee from its `(`.

`build<A | B>(x)`, `new Map<K, { a: A }>()` and `(this.emit as any)(x)` call `build`, `Map` and `emit`. A comparison,
a declaration's type parameters, an argument list and a dynamic callee are read as before.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.ts_call_spellings import read_typed_calls
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402


def _calls(body: str) -> list[str]:
    code = f"function main(a) {{\n{body}\n}}\n"
    out = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS).splice(code, "")
    return next(f for f in out["functions"] if f["name"] == "main")["calls_out_to"]


@pytest.mark.parametrize(
    "body,callee",
    [
        ("build<A | B>(a);", "build"),
        ("build<A & B>(a);", "build"),
        ("const t = parseTokenNode<ReadonlyKeyword | PlusToken | MinusToken>();", "parseTokenNode"),
        ("forEach<ImportSpecifier | ExportSpecifier, boolean>(a, b);", "forEach"),
        ("flatMap(a, fromOption<E1 | E2>(b)(a));", "fromOption"),
        ("useState<string | null>(null);", "useState"),
        ("build<{ a: A; b?: B[] }>(a);", "build"),
        ("build<[A, B?] | []>(a);", "build"),
        ("build<'x' | \"y\" | -1>(a);", "build"),
        ("build<(v: A) => B | C>(a);", "build"),
        ("build<typeof a | keyof B>(a);", "build"),
        ("_.tail(a).reduce<Promise<Either<E, NonEmptyArray<B>>>>((x) => x, a);", "reduce"),
        ("build<\n  A | B, // why\n  C\n>(a);", "build"),
        ("a.b.build<A | B>(a);", "build"),
        ("a?.build<A | B>(a);", "build"),
        ("build<A | B>?.(a);", "build"),
        ("const m = new Map<K, { type: T; declarations: D[] }>();", "Map"),
        ("(this.emit as any)(a.method as any, a.params);", "emit"),
        ("(emit as unknown as (x: A) => void)(a);", "emit"),
        ("(emit satisfies Handler<A | B>)(a);", "emit"),
        ("(a.emit!)(a);", "emit"),
        ("(<any>emit)(a);", "emit"),
        ("return (a!.hooks.emit as any)?.(a);", "emit"),
        ("await (emit as any)(a);", "emit"),
        ("a.forEach((x) => x && (emit as any)(x));", "emit"),
        ("run((emit as any)(a));", "emit"),
        ("(\n  emit as any\n)(a);", "emit"),
        ("const s = `v ${build<A | B>(a)}`;", "build"),
    ],
)
def test_a_call_behind_type_syntax_is_a_call(body, callee):
    assert callee in _calls(body)


@pytest.mark.parametrize(
    "body",
    [
        "if (a<b || c>(d)) {}",
        "if (a<b && c>(d)) {}",
        "const x = a<<2 | c>(d);",
        "const x = i<n + 1 ? y>(d) : 0;",
        "const x = a < b | c > (d);",
        "const x = [i<n, j>(d)] ;\n\nconst y = 1;".replace("i<n, j>(d)", "i<n; j>(d)"),
        "function inner<T extends A | B>(v: T) {}",
        "function inner<T = A | B>(v: T) {}",
        "f(a as T)(d);",
        "list[0](a as T)(d);",
        "if (a!) (d);",
        "(a || b)(d);",
        "(a ?? b)(d);",
        "(a ? b : c)(d);",
        "(a as T, b)(d);",
        "(a as T || b)(d);",
        "(emit)(d);",
        "(a.b() as T)(d);",
        'const s = ["x<", f(a), ">("];',
        "const x = y as unknown as (a: A) => B;",
    ],
)
def test_what_is_no_typed_call_is_left_alone(body):
    assert read_typed_calls(body) == body


@pytest.mark.parametrize(
    "body",
    ["build<A | B>(a)", "build<{\n a: A;\n}>(a)", "(this.emit as any)(a)", "(\n emit as any\n)(a)"],
)
def test_the_rewrite_keeps_length_and_newlines(body):
    out = read_typed_calls(body)
    assert out != body
    assert len(out) == len(body)
    assert [i for i, c in enumerate(out) if c == "\n"] == [i for i, c in enumerate(body) if c == "\n"]


def test_the_receiver_survives_a_cast():
    assert read_typed_calls("(this.emit as any)(a)").split() == ["this.emit", "(a)"]


def test_javascript_is_not_rewritten():
    code = "function main(a) {\n  const x = build<A | B>(a);\n}\n"
    out = StructuralExtractor("javascript", LANGUAGE_DEFINITIONS).splice(code, "")
    assert "build" not in next(f for f in out["functions"] if f["name"] == "main")["calls_out_to"]


@pytest.mark.parametrize(
    "payload",
    [
        "a<" * 3000 + ">(",
        "a<b>" * 3000 + "(",
        "build<" + "A | " * 5000 + "B>(a)",
        "(a as " * 3000 + ")(" * 100,
        "(x! " * 3000 + ")(",
        "a<'" * 3000 + ">(",
    ],
)
def test_pathological_input_is_bounded(payload):
    assert_cpu_below(lambda: read_typed_calls(payload), REDOS_LIMIT_S, what="read_typed_calls")
