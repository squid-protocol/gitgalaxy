"""TypeScript decorators (#9344): a decorator line directly above a member counts for the member's unit."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _ts_leading_decorators
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _above(src: str) -> int:
    lines = src.splitlines()
    return _ts_leading_decorators(lines, next(i for i, ln in enumerate(lines, 1) if "target(" in ln))


@pytest.mark.parametrize(
    ("src", "n"),
    [
        ("  @memoize\n  get target() {}\n", 1),
        ("  @a\n  @b()\n  target() {}\n", 2),
        ("  @a() @b\n  target() {}\n", 2),
        ("  @a.b(1, 2)\n  target() {}\n", 1),
        ("  @memoize\n  // why\n  target() {}\n", 1),
        ("  @memoize\n  /** doc */\n  target() {}\n", 1),
        ("  @memoize\n\n  target() {}\n", 0),
        ("  @Input() name: string;\n  target() {}\n", 0),
        ("  foo() {}\n  target() {}\n", 0),
        ("  // @memoize\n  target() {}\n", 0),
        ("target() {}\n", 0),
    ],
)
def test_leading_decorators(src, n):
    assert _above(src) == n


def _hits(code: str, lang: str = "typescript") -> dict[str, int]:
    fns = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "", raw_content=code)["functions"]
    return {f["name"]: f["hit_vector"].get("decorators", 0) for f in fns if not f.get("is_synthetic_slice")}


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_the_unit_carries_its_leading_decorator(lang):
    code = (
        "class A {\n  @Input() name: string;\n\n  @memoize\n  get ready(): number {\n    return 1;\n  }\n\n"
        "  plain(): number {\n    return 2;\n  }\n}\n"
    )
    got = _hits(code, lang)
    assert got.get("ready") == 1
    assert got.get("plain", 0) == 0
