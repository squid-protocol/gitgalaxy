"""#3641: a keyword written as a member name (`p.catch(f)`, `$q->unless(1)`) is a call; the bare keyword is not (contract C2)."""

import pytest

from gitgalaxy.core.detector import (
    _CALLS_OUT_GLOBAL_IGNORE,
    _CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS,
    _NEVER_MEMBER_WORDS,
    StructuralExtractor,
)
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# language -> (unit template around a body)
UNITS = {
    "javascript": "function main(p, m, x) {\n%s\n}\n",
    "typescript": "function main(p: any, m: any, x: any) {\n%s\n}\n",
    "python": "def main(p, m, x):\n%s\n",
    "zig": "fn main(p: anytype) void {\n%s\n}\n",
    "php": "<?php\nfunction main($p, $x) {\n%s\n}\n",
    "perl": "sub main {\n  my ($p, $x) = @_;\n%s\n}\n",
    "swift": "func main(p: P, x: Int) {\n%s\n}\n",
    "scala": "def main(p: P, x: Int) = {\n%s\n}\n",
    "groovy": "def main(p, x) {\n%s\n}\n",
    "dart": "void main(p, x) {\n%s\n}\n",
    "lua": "function main(p, x)\n%s\nend\n",
    "ruby": "def main(p, x)\n%s\nend\n",
    "crystal": "def main(p, x)\n%s\nend\n",
    "powershell": "function main($p, $x) {\n%s\n}\n",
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


def _ignored(lang: str) -> set[str]:
    own = LANGUAGE_DEFINITIONS[lang]["rules"].get("_calls_out_ignore") or frozenset()
    return set((_CALLS_OUT_GLOBAL_IGNORE - _CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS.get(lang, frozenset())) | own)


# #10126: the whole ignore vocabulary of each language, written as a member
@pytest.mark.parametrize(
    "lang,sep",
    [("swift", "."), ("scala", "."), ("groovy", "."), ("dart", "."), ("dart", ".."), ("lua", "."), ("lua", ":")],
)
def test_every_ignored_word_is_a_call_as_a_member_unless_reserved(lang, sep):
    reserved = _NEVER_MEMBER_WORDS.get(lang, frozenset())
    words = _ignored(lang)
    if lang == "lua":
        words -= reserved  # `p.for(x)` is not Lua: the `for` opens a block
    kept = {w for w in words if w in _unit(lang, f"  p{sep}{w}(x)")["calls_out_to"]}
    assert kept == words - reserved


@pytest.mark.parametrize(
    "lang,body,member",
    [
        ("swift", "  p?.return(x)", "return"),
        ("swift", "  p!.catch(x)", "catch"),
        ("swift", "  m(.if(x))", "if"),
        ("swift", "  p.catch { e in m(e) }", "catch"),
        ("swift", "  p\n    .catch(x)", "catch"),
        ("swift", "  Foo.for<Int>(x)", "for"),
        ("scala", "  p.include[A](x)", "include"),
        ("scala", "  p.await { x }", "await"),
        ("groovy", "  p?.if(x)", "if"),
        ("groovy", "  p*.in(x)", "in"),
        ("dart", "  p?.import(x);", "import"),
        ("dart", "  p!.when(x);", "when"),
        ("dart", "  p\n    ..include(x);", "include"),
        ("dart", "  p.include<int>(x);", "include"),
        ("lua", "  p.include 'x'", "include"),
        ("lua", "  p:try{ x }", "try"),
    ],
)
def test_member_forms_10126(lang, body, member):
    assert member in _unit(lang, body)["calls_out_to"]


@pytest.mark.parametrize(
    "lang,body,word",
    [
        ("swift", "  if (x > 0) { m() }", "if"),
        ("swift", "  for i in 0...switch (x) { }", "switch"),
        ("swift", '  m("p.catch(x)") // p.catch(x)', "catch"),
        ("scala", "  while (x > 0) { m() }", "while"),
        ("scala", '  m("p.include(x)") // p.include(x)', "include"),
        ("groovy", "  switch (x) { }", "switch"),
        # groovy `super(x)` / `this(x)` left the ignored words: constructor chaining is a call (ruling 2026-12-28, #12170)
        ("dart", "  m([...await (x)]);", "await"),
        ("dart", "  if (x) { m(); }", "if"),
        ("dart", "  m('p.when(x)'); // p.when(x)", "when"),
        ("lua", "  local s = x..include(x)", "include"),
        ("lua", "  ::done:: switch(x)", "switch"),
        ("lua", "  m('p:try(x)') -- p:try(x)", "try"),
    ],
)
def test_not_a_member_10126(lang, body, word):
    assert word not in _unit(lang, body)["calls_out_to"]


# #10123: ruby, crystal, powershell
@pytest.mark.parametrize("lang,sep", [(lang, sep) for lang in ("ruby", "crystal") for sep in (".", "&.", "::")])
def test_every_ignored_word_is_a_call_as_a_member_10123(lang, sep):
    words = _ignored(lang)
    if sep == "::":
        words = {w for w in words if w[0].islower()}  # `Foo::Bar(` names a constant
    kept = {w for w in words if w in _unit(lang, f"  p{sep}{w}(x)")["calls_out_to"]}
    assert kept == words - _NEVER_MEMBER_WORDS.get(lang, frozenset())


@pytest.mark.parametrize("receiver", ["$p.", "$p?.", "[Foo]::"])
@pytest.mark.parametrize("case", [str.lower, str.title, str.upper])
def test_every_ignored_word_is_a_powershell_member_in_any_case(receiver, case):
    words = {case(w) for w in _ignored("powershell")}
    kept = {w for w in words if w in _unit("powershell", f"  {receiver}{w}($x)")["calls_out_to"]}
    assert kept == words


@pytest.mark.parametrize(
    "lang,body,member",
    [
        ("ruby", "  p.\n    include(x)", "include"),
        ("ruby", "  p\n    .try(:a)", "try"),
        ("ruby", "  p&.try { x }", "try"),
        ("ruby", "  App.include(Helpers)", "include"),
        ("crystal", "  p\n    .select(x)", "select"),
        ("powershell", "  $p.Where({ $_ }).ForEach({ $_ })", "ForEach"),
        ("powershell", "  [Foo]::new()", "new"),
        ("powershell", "  [Foo]::New($x)", "New"),
        ("powershell", "  [System.Collections.Generic.List[int]]::new()", "new"),
    ],
)
def test_member_forms_10123(lang, body, member):
    assert member in _unit(lang, body)["calls_out_to"]


@pytest.mark.parametrize(
    "lang,body,word",
    [
        ("ruby", "  raise(x) if x", "raise"),
        ("ruby", "  include(x)", "include"),
        ("ruby", "  m(1..yield(x))", "yield"),
        ("ruby", "  m(1...raise(x))", "raise"),
        ("ruby", "  m('p.try(x)') # p.try(x)", "try"),
        ("crystal", "  p.as(Int32)", "as"),
        ("crystal", '  m("p.select(x)") # p.select(x)', "select"),
        ("powershell", "  if ($x) { m }", "if"),
        ("powershell", "  If ($x) { m }", "If"),
        ("powershell", "  Process($x)", "Process"),
        ("powershell", "  Copy-Item $x -Destination .\n  if ($x) { m }", "if"),
        ("powershell", "  . Process($x)", "Process"),
        ("powershell", "  Write-Host '$p.End()' # $p.End()", "End"),
    ],
)
def test_not_a_member_10123(lang, body, word):
    assert word not in _unit(lang, body)["calls_out_to"]


def test_a_keyword_named_method_does_not_call_itself():
    assert "try" not in _unit("ruby", "  self.try(x)", name="try")["calls_out_to"]
    # powershell records no variable receiver, so any same-name member reads as recursion (as `$p.foo()` in `foo`)
    assert "End" not in _unit("powershell", "  $this.End()", name="End")["calls_out_to"]


def test_powershell_bare_block_beside_a_member_is_one_call():
    unit = _unit("powershell", "  Process($x)\n  $p.Process()")
    assert unit["calls_out_to"] == ["Process"]


@pytest.mark.parametrize(
    "lang,code,word",
    [
        ("javascript", "function Box(p) {\n  if (p) {}\n  function run() { p.if(1); }\n}\n", "if"),
        ("powershell", "function Box($a) {\n  if ($a) { }\n  function run($p) {\n    $p.if(1)\n  }\n}\n", "if"),
    ],
)
def test_nested_member_call_leaves_no_bare_keyword_outside(lang, code, word):
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    units = {f["name"]: f for f in out["functions"]}
    assert word in units["run"]["calls_out_to"]
    assert word not in units["Box"]["calls_out_to"]


@pytest.mark.parametrize(
    "line,calls",
    [("include Helpers", False), ("App.include(Helpers)", True), ("App.send(:include, Helpers)", False)],
)
def test_ruby_mixin_forms_keep_their_inheritance(line, calls):
    code = f"def main\n  {line}\nend\n"
    out = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")
    unit = next(f for f in out["functions"] if f["name"] == "main")
    assert ("include" in unit["calls_out_to"]) is calls


@pytest.mark.parametrize(
    "body,calls",
    [
        ("  h = {} of Exception.class => Int32", []),
        ("  x = uninitialized Foo::Bar.class", []),
        ("  p.class", ["class"]),
        ("  self.class.to_s", ["class", "to_s"]),
    ],
)
def test_crystal_metaclass_type_is_not_a_call(body, calls):
    """#10123: `Exception.class` names a type; `ex.class` and `self.class` call the method."""
    assert sorted(_unit("crystal", body)["calls_out_to"]) == calls
