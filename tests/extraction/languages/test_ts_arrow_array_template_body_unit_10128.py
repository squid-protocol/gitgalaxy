"""#10128: an `IDENT = arrow` whose body opens with `[` or a backtick (`(e) => [e]`) is a unit."""

from __future__ import annotations

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS as LD

FS = LD["typescript"]["rules"]["func_start"]


def _names(text: str) -> list[str]:
    return [g for m in FS.finditer(text) for g in m.groups() if g]


@pytest.mark.parametrize(
    "text",
    [
        "const cb = (e) => [e]",
        "const cb = (e: A) => [e, 1];",
        "const cb = e => [e]",
        "const cb = () => [f(1), g(2)]",
        "export const cb = async (e: A): Promise<B[]> => [e]",
        "const cb = (e) => `x${f(e)}`",
        "const cb = e => `${e}`",
        "const cb = (e) =>\n  [e]",
        "let cb: Fn = (e) => [e]",
    ],
)
def test_array_or_template_body_is_a_unit(text):
    assert "cb" in _names(text)


@pytest.mark.parametrize(
    "text",
    [
        "type F = (a: number) => [A, B];",
        "export type F = (a: number) => `a${B}`;",
        "interface F {\n  cb: (x: T) => [A, B];\n}",
        "type T = { cb: (x: T) => `a${B}` }",
        "declare const cb: (a: number) => [A];",
    ],
)
def test_type_position_is_not_a_unit(text):
    assert "cb" not in _names(text)
    assert "F" not in _names(text)


def test_pathological_bracket_body_is_fast():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from _timing import assert_cpu_below

    payload = "const x = (a) => [" + "[" * 5000 + " "
    assert_cpu_below(lambda: FS.search(payload), 1.0)
