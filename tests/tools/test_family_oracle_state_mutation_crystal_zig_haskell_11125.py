"""`state_mutation` readings for crystal, zig and haskell, and crystal's `encapsulation` (#11125)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(REPO))  # before any gitgalaxy import
sys.path.insert(0, str(TOOLS))

pytest.importorskip("tree_sitter_language_pack")

import family_oracle_ts as ts_oracle  # noqa: E402

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_WRAP = {
    "crystal": "def f(a = 0)\n  {}\nend\n",
    "zig": "fn f() void {{\n    {}\n}}\n",
    "haskell": "f r = do\n  {}\n",
}

_WRITES = [
    ("crystal", "x = 1"),
    ("crystal", "x += 1"),
    ("crystal", "x ||= 2"),
    ("crystal", "@x = 1"),
    ("crystal", "@@x = 1"),
    ("crystal", "a.b = 1"),
    ("crystal", "a[i] = 1"),
    ("crystal", "a << 1"),
    ("crystal", "a.push(1)"),
    ("crystal", "a.map! { |v| v }"),
    ("crystal", "if x = y\nend"),
    ("crystal", "while (n = io.read(b)) > 0\nend"),
    ("crystal", "if a && (x = y)\nend"),
    ("crystal", "name, value = parse(line)"),
    ("crystal", "@name, rest = parse(line)"),
    ("crystal", "@hash[key] = value"),
    ("crystal", "case out = @out\nend"),
    ("crystal", "r &+= n"),
    ("crystal", "HANDLERS[k] = v"),
    ("crystal", "d.@hash[k] = v"),
    ("crystal", "a.each { |i| h[i].next = i }"),
    ("zig", "x = 2;"),
    ("zig", "while (go()) : (i += 1) {}"),
    ("zig", "while (it) |c| : (it = c.next) {}"),
    ("zig", "switch (t) { .a => n += 1, else => {} }"),
    ("zig", "switch (t) {\n.a => out[0] = true,\nelse => {},\n}"),
    ("zig", "if (a.len > 0) r = a[0];"),
    ("zig", "if (a) |v| v.* = 1;"),
    ("zig", "defer p.x = old;"),
    ("zig", "if (a) {} else n += 1;"),
    ("zig", "@field(args, name) = mv;"),
    ("zig", "d.items(f)[i] = v;"),
    ("zig", 'd.items(.@"0")[at(l[0])].op = v;'),
    ("zig", '@"type".* = 1;'),
    ("zig", "o.?.len = 1;"),
    ("zig", "s.ptr().len = 1;"),
    ("zig", "a, b = c;"),
    ("zig", "x += 1;"),
    ("zig", "x +%= 1;"),
    ("zig", "x -|= 1;"),
    ("zig", "x <<= 1;"),
    ("zig", "p.* = 3;"),
    ("zig", "a[i] = 4;"),
    ("zig", "s.f = 5;"),
    ("haskell", "writeIORef r 1"),
    ("haskell", "Data.IORef.modifyIORef' r (+1)"),
    ("haskell", "atomicModifyIORef' r g"),
    ("haskell", "writeSTRef r 1"),
    ("haskell", "writeTVar r 1"),
    ("haskell", "putMVar r 1"),
    ("haskell", "writeArray a 0 1"),
    ("haskell", "modify (+1)"),
    ("haskell", "put $ r"),
    ("haskell", "r `writeIORef` 2"),
]

_NOT_WRITES = [
    ("crystal", "x == 1"),
    ("crystal", "x => 1"),
    ("crystal", "x =~ /a/"),
    ("crystal", "g(k: 1)"),
    ("crystal", "B = 1"),
    ("crystal", "if x == 1\nend"),
    ("crystal", "return 1 if a <= b"),
    ("crystal", "g(a, b: 1)"),
    ("crystal", 'puts "x = 1"'),
    ("crystal", "# x = 1"),
    ("zig", "var x: u8 = 1;"),
    ("zig", "const y = 2;"),
    ("zig", "var a, var b = c;"),
    ("zig", "switch (t) { .a => _ = f(), else => {} }"),
    ("zig", "if (a) _ = f();"),
    ("zig", "const S = enum {\na = 1,\nb = 2,\n};"),
    ("zig", "var x: [*]align(4) u8 = undefined;"),
    ("zig", "_ = x;"),
    ("zig", "if (x == 1) {}"),
    ("zig", "const t = T{ .x = 1 };"),
    ("zig", "// x = 1;"),
    ("haskell", "x <- readIORef r"),
    ("haskell", "-- writeIORef r 1"),
    ("haskell", 'print "writeIORef"'),
    ("haskell", "let put = 1"),
]


def _counts(lang: str, body: str) -> dict:
    oracle = ts_oracle.get_oracle(lang)
    index = oracle.index(_WRAP[lang].format(body))
    if lang == "zig" and not index:
        pytest.skip("zig reader needs the parser pack ci/requirements pins; older grammars name other nodes")
    fn = next(node for (name, _line), node in index.items() if name == "f")
    return oracle.count(fn)[0]


def _rule(lang: str, column: str, body: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"][column].findall(_WRAP[lang].format(body)))


@pytest.mark.parametrize("lang, body", _WRITES)
def test_oracle_and_rule_count_each_write_once(lang, body):
    assert _counts(lang, body)["mutation"] == 1
    assert _rule(lang, "state_mutation", body) == 1


@pytest.mark.parametrize("lang, body", _NOT_WRITES)
def test_oracle_and_rule_count_no_write(lang, body):
    assert _counts(lang, body)["mutation"] == 0
    if lang != "haskell":  # its rule matches operation names in text; unchanged here
        assert _rule(lang, "state_mutation", body) == _rule(lang, "state_mutation", "")


@pytest.mark.parametrize(
    "source, expected",
    [
        ("private def f\nend\n", 1),
        ("protected def f(x)\nend\n", 1),
        ("class A\n  private def self.f\n  end\nend\n", 1),
        ("def f\nend\n", 0),
        ('def f\n  "private"\n  # protected\nend\n', 0),
    ],
)
def test_crystal_encapsulation(source, expected):
    oracle = ts_oracle.get_oracle("crystal")
    fn = next(node for (name, _line), node in oracle.index(source).items() if name == "f")
    assert oracle.count(fn)[0]["encapsulation"] == expected


def test_crystal_method_the_grammar_runs_on_is_left_unmatched():
    source = "def a\n  {% if flag?(:x) %}\n  @t = 1\n  {% else %}\n  @t = 2\n  {% end %}\nend\n\nprivate def b\nend\n"
    index = ts_oracle.get_oracle("crystal").index(source)
    for (name, _line), node in index.items():
        assert name != "a" or b"def b" not in node.text
