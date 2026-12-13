"""#10128: a one-line arrow whose body is a dotted member call (`() => Regex.and(a, b)`) is a unit."""

from __future__ import annotations

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS as LD

FS = LD["typescript"]["rules"]["func_start"]


def _names(text: str) -> list[str]:
    out = []
    for m in FS.finditer(text):
        out.extend(g for g in m.groups() if g)
    return out


@pytest.mark.parametrize(
    "text,name",
    [
        ("const builder = () => Regex.and(a, b);", "builder"),
        ("const builder = (x: number) => R.visit(x);", "builder"),
        ("const deep = () => A.b.c.d(1);", "deep"),
        ("const one = x => NS.f(x);", "one"),
        ("const o = {\n  key: () => Regex.and(a, b),\n};", "key"),
        ("const o = {\n  key: x => Foo.bar(x),\n};", "key"),
        ("const call = () => visit(y);", "call"),
    ],
)
def test_dotted_member_call_body_is_a_unit(text, name):
    assert name in _names(text)


@pytest.mark.parametrize(
    "text,name",
    [
        ("type F = (a: number) => NS.T;", "F"),
        ("interface I {\n  c: (x: T) => NS.Result;\n}", "c"),
        ("const v = () => Foo.Bar;", "v"),
    ],
)
def test_type_or_value_body_is_not_a_unit(text, name):
    assert name not in _names(text)


def test_pathological_dotted_body_is_fast():
    payload = "const x = () => " + ".".join(["a"] * 5000) + " "
    FS.search(payload)
