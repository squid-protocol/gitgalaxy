"""#3641: a keyword written as a member name (`p.catch(f)`, `$q->unless(1)`) is a call; the bare keyword is not (contract C2)."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# language -> (unit template around a body)
UNITS = {
    "javascript": "function main(p, m, x) {\n%s\n}\n",
    "typescript": "function main(p: any, m: any, x: any) {\n%s\n}\n",
    "python": "def main(p, m, x):\n%s\n",
    "zig": "fn main(p: anytype) void {\n%s\n}\n",
    "php": "<?php\nfunction main($p, $x) {\n%s\n}\n",
    "perl": "sub main {\n  my ($p, $x) = @_;\n%s\n}\n",
}


def _unit(lang: str, body: str, name: str = "main") -> dict:
    code = UNITS[lang].replace("main", name, 1) % body
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return next(f for f in out["functions"] if f["name"] == name)


@pytest.mark.parametrize(
    "lang,body,member",
    [
        ("javascript", "  p.catch(x);", "catch"),
        ("javascript", "  p.then(x)\n    .catch(x);", "catch"),
        ("javascript", "  p?.finally(x);\n  m.if(x);", "if"),
        ("javascript", "  p.\n    catch(x);", "catch"),
        ("javascript", "  m.throw(x);", "throw"),
        ("typescript", "  m.if(x);", "if"),
        ("typescript", "  m?.return(x);", "return"),
        ("typescript", "  x.as(p);", "as"),
        ("python", "    x.include(p)", "include"),
        ("python", "    x.switch(p)", "switch"),
        ("zig", "    _ = p.await(1);", "await"),
        ("php", "  Arr::unset($x);", "unset"),
        ("php", "  $p->list($x);", "list"),
        ("php", "  $p?->empty($x);", "empty"),
        ("perl", "  $p->catch($x);", "catch"),
        ("perl", "  Foo::unless($x);", "unless"),
    ],
)
def test_member_name_is_a_call(lang, body, member):
    assert member in _unit(lang, body)["calls_out_to"]


@pytest.mark.parametrize(
    "lang,body,word",
    [
        ("javascript", "  if (x) { p(); }\n  try { p(); } catch (e) { m(); }", "if"),
        ("javascript", "  try { p(); } catch (e) { m(); }", "catch"),
        ("javascript", "  const o = { catch(e) { return e; } };", "catch"),
        ("javascript", "  m(...await (x));", "await"),
        ("javascript", "  m('p.catch(x)'); // p.catch(x)", "catch"),
        ("typescript", "  switch (x) { default: return (x); }", "switch"),
        ("python", "    from . import (a,\n                   b)", "import"),
        ("python", "    if (x):\n        return (x)", "return"),
        ("zig", "    for (0..switch (p) { else => 1 }) |_| {}", "switch"),
        ("php", "  $x = 'a' . empty($x);", "empty"),
        ("php", "  $x = 'a'.isset($x);", "isset"),
        ("perl", "  my $s = $x . unless($x);", "unless"),
        ("perl", "  unless ($x) { p(); }", "unless"),
    ],
)
def test_bare_keyword_is_not_a_call(lang, body, word):
    assert word not in _unit(lang, body)["calls_out_to"]


def test_bare_keyword_beside_a_member_adds_no_bare_receiver():
    unit = _unit("javascript", "  if (x) { m(); }\n  p.if(x);")
    assert unit["calls_out_to"].count("if") == 1
    assert unit["calls_out_qualifiers"]["if"] == ["p"]


def test_member_call_does_not_revive_self_recursion():
    assert "catch" not in _unit("javascript", "  this.catch(x);", name="catch")["calls_out_to"]
    assert "catch" in _unit("javascript", "  p.catch(x);", name="catch")["calls_out_to"]
