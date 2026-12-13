"""#3641: `Const.new` (Ruby, and Crystal, which writes it the same way) is a construction. It reaches the class's `initialize`, or the class
when it has none, and draws nothing when the scan cannot say which repository class is built."""

import sqlite3

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

GREETER = "class Greeter\n  def initialize(a = nil)\n    @a = a\n  end\n\n  def hello\n    1\n  end\nend\n"
PLAIN = "class Plain\n  def hello\n    1\n  end\nend\n"


def _edges(files: dict[str, str], lang: str = "ruby") -> set[tuple[str, str]]:
    """(caller, `file:target`) for every call that landed on a repository definition."""
    parsed = []
    for path, code in files.items():
        out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append({"path": path, "lang_id": lang, "functions": out["functions"], "classes": out.get("classes", [])})
    sites, _ = resolve_calls(parsed)
    return {(s["src_name"], f"{s['dst_path']}:{s['dst_name']}") for s in sites if s["dst_name"]}


def _main(body: str, **others: str) -> set[tuple[str, str]]:
    files = {"app.rb": f"def main(xs, klass)\n{body}end\n"}
    files.update({f"{name}.rb": code for name, code in others.items()})
    return {e for e in _edges(files) if e[0] == "main"}


@pytest.mark.parametrize(
    "body",
    [
        "  Greeter.new\n",
        "  Greeter.new(1)\n",
        "  g = Greeter.new\n",
        "  return Greeter.new(xs)\n",
        "  xs.each do |x|\n    Greeter.new(x)\n  end\n",
        "  xs.map { |x| Greeter.new x }\n",
        "  Greeter.new\n  Greeter.new(2)\n",
        "  klass.new\n  Greeter.new\n",
        "  Greeter::new\n",
        "  Greeter::new(1)\n",
        "  @greeter ||= Greeter.new\n",
        "  xs || Greeter.new\n",
        "  [Greeter.new]\n",
        "  {k: Greeter.new}\n",
        "  puts(Greeter.new)\n",
        "  Greeter.new { 1 }\n",
        "  Greeter.new do\n    1\n  end\n",
        "  Greeter\n    .new\n",
        "  Greeter.new if xs\n",
        "  Greeter.new rescue nil\n",
        "  xs ? Greeter.new : nil\n",
        "  -> { Greeter.new }\n",
    ],
)
def test_every_written_form_reaches_initialize(body):
    assert _main(body, greeter=GREETER) == {("main", "greeter.rb:initialize")}


def test_class_without_initialize_is_the_target():
    assert _main("  Plain.new\n", plain=PLAIN) == {("main", "plain.rb:Plain")}


def test_chained_call_keeps_both_edges():
    assert _main("  Greeter.new.hello\n", greeter=GREETER) == {
        ("main", "greeter.rb:initialize"),
        ("main", "greeter.rb:hello"),
    }


def test_each_constructed_class_gets_its_own_edge():
    assert _main("  Greeter.new\n  Plain.new\n", greeter=GREETER, plain=PLAIN) == {
        ("main", "greeter.rb:initialize"),
        ("main", "plain.rb:Plain"),
    }


def test_scoped_class():
    client = "module Api\n  class Client\n    def initialize\n    end\n  end\nend\n"
    assert _main("  Api::Client.new\n", client=client) == {("main", "client.rb:initialize")}


@pytest.mark.parametrize(
    "body",
    [
        "  Widget.new\n",
        "  Net::Greeter.new\n",
        "  klass.new\n",
        "  xs.first.new\n",
        "  # Greeter.new\n  'Greeter.new'\n",
    ],
)
def test_unknown_receivers_draw_nothing(body):
    assert _main(body, greeter=GREETER) == set()


def test_reopened_core_class_is_not_constructed():
    assert _main("  Hash.new\n", core_ext="class Hash\n  def deep\n    1\n  end\nend\n") == set()


def test_scoped_name_with_the_leaf_in_two_files_picks_its_own_path():
    api = "module Api\n  class Client\n    def initialize\n    end\n  end\nend\n"
    other = "module Other\n  class Client\n  end\nend\n"
    assert _main("  Api::Client.new\n", api=api, other=other) == {("main", "api.rb:initialize")}
    assert _main("  Client.new\n", api=api, other=other) == set()


def test_repeated_segment_needs_more_than_one_namespace():
    module = "module Homebrew\n  module Cask\n  end\nend\n"
    assert _main("  Cask::Cask.new\n", cask=module) == set()


def test_namespace_declared_only_in_another_file_draws_nothing():
    api = "module Api\nend\n"
    assert _main("  Api::Greeter.new\n", api=api, greeter=GREETER) == set()


def test_two_same_named_classes_in_one_file_draw_nothing():
    both = "module Api\n  class Client\n    def initialize\n    end\n  end\nend\nmodule Other\n  class Client\n  end\nend\n"
    assert _main("  Api::Client.new\n  Other::Client.new\n", both=both) == set()


def test_a_class_with_its_own_new_keeps_the_call():
    own = "class Maker\n  def self.new(a = nil)\n    a\n  end\n\n  def initialize\n  end\nend\n"
    assert _main("  Maker.new(1)\n", maker=own) == {("main", "maker.rb:new")}


def test_construction_inside_the_class_itself():
    node = "class Node\n  def initialize\n  end\n\n  def child\n    Node.new\n  end\nend\n"
    assert ("child", "node.rb:initialize") in _edges({"node.rb": node})


def test_recorded_calls_are_not_rewritten():
    parsed = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice("def main\n  Greeter.new\nend\n", "")
    greeter = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(GREETER, "")
    main = parsed["functions"][0]
    before = (list(main["calls_out_to"]), dict(main["calls_out_qualifiers"]))
    resolve_calls(
        [
            {"path": "app.rb", "lang_id": "ruby", "functions": parsed["functions"], "classes": []},
            {"path": "greeter.rb", "lang_id": "ruby", "functions": greeter["functions"], "classes": greeter["classes"]},
        ]
    )
    assert (main["calls_out_to"], main["calls_out_qualifiers"]) == before


@pytest.mark.parametrize(
    "body, target",
    [
        ("  Greeter.new(1)\n", "greeter.cr:initialize"),
        ("  Plain.new\n", "plain.cr:Plain"),
        ("  Api::Client.new\n", "client.cr:initialize"),
        ("  Widget.new\n  Array.new\n", None),
    ],
)
def test_crystal_constructions(body, target):
    files = {
        "app.cr": f"def main\n{body}end\n",
        "greeter.cr": "class Greeter\n  def initialize(@a : Int32)\n  end\nend\n",
        "plain.cr": "class Plain\n  def hello\n    1\n  end\nend\n",
        "client.cr": "module Api\n  class Client\n    def initialize\n    end\n  end\nend\n",
    }
    assert _edges(files, "crystal") == ({("main", target)} if target else set())


@pytest.mark.parametrize(
    "code, caller",
    [
        ("Greeter.new\n", "__global_context__"),
        ("class App\n  def self.build\n    Greeter.new\n  end\nend\n", "build"),
        ("def main(g = Greeter.new)\n  g\nend\n", "main"),
    ],
)
def test_construction_outside_a_plain_method_body(code, caller):
    edges = _edges({"app.rb": code, "greeter.rb": GREETER})
    assert edges == {(caller, "greeter.rb:initialize")}


@pytest.mark.parametrize(
    "code",
    [
        "def main\n  Box.new\nend\n",
        "def main\n  Box(Int32).new(1)\nend\n",
        "def main\n  Box(Array(Int32)).new([1])\nend\n",
        'def main\n  box = Box(String).new "a"\nend\n',
        "def main\n  Box(Int32)\n    .new(1)\nend\n",
        "def main\n  [1].map { |x| Box(Int32).new(x) }\nend\n",
    ],
)
def test_crystal_generic_constructions(code):
    box = "class Box(T)\n  def initialize(@value : T)\n  end\nend\n"
    assert _edges({"app.cr": code, "box.cr": box}, "crystal") == {("main", "box.cr:initialize")}


# #10123: a construction whose receiver is the surrounding class (`self.class.new`, a bare `new` in `def self.x`)
# or a root-scoped constant (`::Foo.new`)
_NODE = "class Node\n  def initialize(a = nil)\n    @a = a\n  end\n\n{body}end\n"
_PLAIN_NODE = "class Node\n  def hello\n    1\n  end\n\n{body}end\n"


@pytest.mark.parametrize(
    "method",
    [
        "  def copy\n    self.class.new\n  end\n",
        "  def copy\n    self.class.new(@a)\n  end\n",
        "  def copy\n    self.class::new(@a)\n  end\n",
        "  def copy\n    x = self.class.new @a\n    x\n  end\n",
        "  def copy\n    [1].map { |i| self.class.new(i) }\n  end\n",
        "  def copy\n    self.class\n      .new(@a)\n  end\n",
        "  def self.copy\n    new\n  end\n",
        "  def self.copy\n    new(1)\n  end\n",
        "  def self.copy\n    new 1\n  end\n",
        "  def self.copy\n    x = new\n    x\n  end\n",
        "  def self.copy\n    return new\n  end\n",
        "  def self.copy\n    self.new\n  end\n",
        "  def self.copy\n    [1].map { new }\n  end\n",
        "  def self.copy; new; end\n",
        "  def Node.copy\n    new\n  end\n",
        "  def copy\n    ::Node.new\n  end\n",
        "  def copy\n    x = ::Node.new(1)\n    x\n  end\n",
        "  def copy\n    return ::Node.new\n  end\n",
        "  def copy\n    (::Node.new)\n  end\n",
        "  def copy\n    foo(1, ::Node.new)\n  end\n",
    ],
)
@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_own_class_and_root_scoped_construction(method, lang, ext):
    code = _NODE.format(body=method)
    assert ("copy", f"node.{ext}:initialize") in _edges({f"node.{ext}": code}, lang)


@pytest.mark.parametrize("call", ["new", "new(1)", "self.new", "x = new"])
def test_singleton_class_body_constructs_the_enclosing_class(call):
    """`class << self` is Ruby only (Crystal writes `def self.x`)."""
    code = _NODE.format(body=f"  class << self\n    def copy\n      {call}\n    end\n  end\n")
    assert ("copy", "node.rb:initialize") in _edges({"node.rb": code})


def test_own_class_construction_without_initialize_is_the_class():
    code = _PLAIN_NODE.format(body="  def self.copy\n    new\n  end\n")
    assert _edges({"node.rb": code}) == {("copy", "node.rb:Node")}


def test_root_scoped_namespace_reaches_initialize():
    client = "module Api\n  class Client\n    def initialize\n    end\n  end\nend\n"
    assert _main("  ::Api::Client.new\n", client=client) == {("main", "client.rb:initialize")}
    assert _main("  x = ::Api::Client.new\n", client=client) == {("main", "client.rb:initialize")}


@pytest.mark.parametrize(
    "method",
    [
        "  def copy\n    new\n  end\n",  # an instance method calling an instance method `new`
        "  def copy\n    new(1)\n  end\n",
        "  def copy\n    self.new\n  end\n",
        "  def copy\n    # self.class.new\n    'self.class.new'\n  end\n",
        "  def self.copy\n    # new\n    'new'\n  end\n",
        "  def self.copy\n    self.class.new\n  end\n",  # `self.class` of a class is Class
        "  class << self\n    def copy\n      self.class.new\n    end\n  end\n",
        "  def self.copy\n    :new\n  end\n",
        "  def self.copy\n    {new: 1}\n  end\n",
        "  def copy\n    ::Other.new\n  end\n",
    ],
)
def test_own_class_forms_that_construct_nothing(method):
    code = _NODE.format(body=method)
    assert {e for e in _edges({"node.rb": code}) if e[0] == "copy"} == set()


def test_own_class_with_its_own_new_keeps_the_call():
    own = "class Maker\n  def self.new(a = nil)\n    a\n  end\n\n  def self.build\n    new\n  end\n\n  def dup\n    self.class.new\n  end\nend\n"
    edges = _edges({"maker.rb": own})
    assert {e for e in edges if e[0] in ("build", "dup")} == {("build", "maker.rb:new"), ("dup", "maker.rb:new")}


# #10123: receiver typing, `g = Foo.new; g.hello`
HELLO = {("main", "greeter.rb:hello")}
CTOR_AND_HELLO = {("main", "greeter.rb:initialize"), ("main", "greeter.rb:hello")}


@pytest.mark.parametrize(
    "body",
    [
        "  g = Greeter.new\n  g.hello\n",
        "  g = Greeter.new(1)\n  g.hello\n",
        "  g = ::Greeter.new\n  g.hello\n",
        "  g = Greeter.new 1\n  g.hello\n",
        "  g = Greeter.new { 1 }\n  g.hello\n",
        "  g = Greeter.new do\n    1\n  end\n  g.hello\n",
        "  g = Greeter.new\n  g.hello\n  g.hello\n",
        "  g = Greeter.new\n  xs.each do |x|\n    g.hello\n  end\n",
        "  g = Greeter.new\n  g.hello()\n",
        "  g = Greeter.new\n  g&.hello\n",
        "  g = Greeter.new\n  g = Greeter.new(2)\n  g.hello\n",
    ],
)
def test_local_bound_to_a_construction_resolves_its_message(body):
    assert _main(body, greeter=GREETER) == CTOR_AND_HELLO


def test_scoped_and_inherited_and_mixed_in_methods_resolve_through_the_local():
    client = "module Api\n  class Client\n    def initialize\n    end\n\n    def ping\n      1\n    end\n  end\nend\n"
    assert _main("  c = Api::Client.new\n  c.ping\n", client=client) == {
        ("main", "client.rb:initialize"),
        ("main", "client.rb:ping"),
    }
    child = "class Child < Greeter\nend\n"
    edges = _main("  c = Child.new\n  c.hello\n", greeter=GREETER, child=child)
    assert ("main", "greeter.rb:hello") in edges
    mixed = "module Hi\n  def hello\n    1\n  end\nend\n\nclass Host\n  include Hi\nend\n"
    assert ("main", "mixed.rb:hello") in _main("  h = Host.new\n  h.hello\n", mixed=mixed)


@pytest.mark.parametrize(
    "body",
    [
        "  g = Greeter.new\n  g = xs\n  g.hello\n",  # rebound to something else
        "  g = Greeter.new\n  g = Plain.new\n  g.hello\n",  # two classes
        "  g = Greeter.new\n  g ||= klass\n  g.hello\n",
        "  g, h = Greeter.new, 1\n  g.hello\n",
        "  xs.each do |g|\n    g.hello\n  end\n",  # a block parameter
        "  g = Greeter.new\n  xs.each do |g|\n    g.hello\n  end\n",
        "  g = Greeter.new.run\n  g.hello\n",  # the value is what `run` returns
        "  g = Greeter.new(1).run\n  g.hello\n",
        "  g = Greeter.new || xs\n  g.hello\n",
        "  g = klass.new\n  g.hello\n",  # not a repository class
        "  g = Hash.new\n  g.hello\n",  # a core class
        "  g = Net::Greeter.new\n  g.hello\n",  # a namespace the repository does not declare
        "  g = Greeter\n  g.hello\n",
        "  for g in xs\n    g.hello\n  end\n",
        "  begin\n    xs\n  rescue => g\n    g.hello\n  end\n",
    ],
)
def test_local_without_one_known_class_draws_no_message_edge(body):
    assert ("main", "greeter.rb:hello") not in _main(body, greeter=GREETER, plain=PLAIN)


def test_parameter_named_like_the_local_hides_the_construction():
    # `hello` is also defined in another file, so no unique-name fallback lands the call
    other = "class Other\n  def hello\n    2\n  end\nend\n"
    files = {"app.rb": "def main(g = Greeter.new)\n  g.hello\nend\n", "greeter.rb": GREETER, "other.rb": other}
    assert ("main", "greeter.rb:hello") not in _edges(files)


def test_typed_local_picks_its_class_among_same_named_methods():
    other = "class Other\n  def hello\n    2\n  end\nend\n"
    got = _main("  g = Greeter.new\n  g.hello\n", greeter=GREETER, other=other)
    assert ("main", "greeter.rb:hello") in got and ("main", "other.rb:hello") not in got


OTHER = "class Other\n  def hello\n    2\n  end\nend\n"  # a second `hello`: no unique-name fallback lands the call


def test_class_with_its_own_new_is_not_typed_by_the_local():
    own = "class Maker\n  def self.new(a = nil)\n    a\n  end\n\n  def hello\n    1\n  end\nend\n"
    assert ("main", "maker.rb:hello") not in _main("  g = Maker.new\n  g.hello\n", maker=own, other=OTHER)


def test_message_with_no_local_is_unchanged():
    assert ("main", "greeter.rb:hello") not in _main("  g.hello\n", greeter=GREETER, other=OTHER)


def test_crystal_local_bound_to_a_construction():
    files = {
        "app.cr": "def main(xs)\n  g = Greeter.new\n  g.hello\nend\n",
        "greeter.cr": GREETER,
        "other.cr": OTHER,
    }
    assert ("main", "greeter.cr:hello") in _edges(files, "crystal")
    files["app.cr"] = "def main(xs)\n  g : Greeter = Greeter.new\n  g.hello\nend\n"
    assert ("main", "greeter.cr:hello") in _edges(files, "crystal")
    files["app.cr"] = "def main(g)\n  g.hello\nend\n"
    assert ("main", "greeter.cr:hello") not in _edges(files, "crystal")


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_top_level_local_does_not_type_a_defs_receiver(lang, ext):
    # a `def` cannot see a top-level local, so only the top-level call is typed
    app = "g = Greeter.new\ndef f\n  g.hello\nend\ng.hello\n"
    greeter = "class Greeter\n  def hello\n  end\nend\n"
    other = "class Other\n  def hello\n  end\nend\n"
    edges = _edges({f"app.{ext}": app, f"greeter.{ext}": greeter, f"other.{ext}": other}, lang)
    assert ("__global_context__", f"greeter.{ext}:hello") in edges
    assert not {e for e in edges if e[0] == "f"}


# #10123: only a class-level `new` is the class's own. An instance method of that name (a controller action) is not.
_MAKER = "class Maker\n  def initialize\n  end\n\n  def hello\n    1\n  end\n\n{body}end\n"
_INSTANCE_NEWS = [
    "  def new\n    1\n  end\n",
    "  def new(a = nil)\n    a\n  end\n",
    "  def new; end\n",
    "  private def new\n    1\n  end\n",
    "  private\n\n  def new\n    1\n  end\n",
]


@pytest.mark.parametrize("method", _INSTANCE_NEWS)
@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_an_instance_method_named_new_is_not_the_class_new(method, lang, ext):
    files = {f"maker.{ext}": _MAKER.format(body=method), f"app.{ext}": "def main\n  g = Maker.new\n  g.hello\nend\n"}
    assert {e for e in _edges(files, lang) if e[0] == "main"} == {
        ("main", f"maker.{ext}:initialize"),
        ("main", f"maker.{ext}:hello"),
    }


def test_a_define_method_new_is_an_instance_method():
    own = _MAKER.format(body="  define_method(:new) do\n    1\n  end\n")
    assert _main("  Maker.new\n", maker=own) == {("main", "maker.rb:initialize")}


def test_instance_new_on_a_class_without_initialize():
    assert _main("  Maker.new\n", maker="class Maker\n  def new\n    1\n  end\nend\n") == {("main", "maker.rb:Maker")}


@pytest.mark.parametrize("caller", ["  def self.copy\n    new\n  end\n", "  def copy\n    self.class.new\n  end\n"])
def test_own_class_construction_beside_an_instance_new(caller):
    own = _MAKER.format(body="  def new\n    1\n  end\n\n" + caller)
    assert ("copy", "maker.rb:initialize") in _edges({"maker.rb": own})


def test_bare_new_in_an_instance_method_still_calls_the_instance_new():
    own = _MAKER.format(body="  def new\n    1\n  end\n\n  def create\n    new\n  end\n")
    assert {e for e in _edges({"maker.rb": own}) if e[0] == "create"} == {("create", "maker.rb:new")}


@pytest.mark.parametrize(
    "method",
    [
        "  def self.new\n    1\n  end\n",
        "  def self.new; 1; end\n",
        "  def Maker.new\n    1\n  end\n",
        "  private def self.new\n    1\n  end\n",
        "  private_class_method def self.new\n    1\n  end\n",
        "  class << self\n    def new\n      1\n    end\n  end\n",
        "  class << self\n    define_method(:new) { 1 }\n  end\n",
        "  define_singleton_method(:new) do\n    1\n  end\n",
        "  self.define_singleton_method(:new) do\n    1\n  end\n",
    ],
)
def test_every_class_level_new_keeps_the_call(method):
    assert _main("  Maker.new\n", maker=_MAKER.format(body=method)) == {("main", "maker.rb:new")}


def test_class_level_new_written_outside_the_class_body():
    own = _MAKER.format(body="") + "\ndef Maker.new\n  1\nend\n"
    assert ("main", "maker.rb:initialize") not in _main("  Maker.new\n", maker=own)


def test_another_classs_own_new_does_not_block():
    other = "class Other\n  def self.new\n    1\n  end\nend\n"
    own = _MAKER.format(body="  def new\n    1\n  end\n")
    assert _main("  Maker.new\n", maker=own, other=other) == {("main", "maker.rb:initialize")}


@pytest.mark.parametrize(
    "method",
    [
        "  private def self.copy\n    new\n  end\n",
        "  define_singleton_method(:copy) do\n    new\n  end\n",
    ],
)
def test_bare_new_under_a_prefixed_singleton_head(method):
    assert ("copy", "node.rb:initialize") in _edges({"node.rb": _NODE.format(body=method)})


def test_bare_new_in_another_constants_singleton_method_builds_that_constant():
    code = "class Other\n  def Maker.copy\n    new\n  end\nend\n"
    edges = _edges({"maker.rb": _MAKER.format(body=""), "other.rb": code})
    assert {e for e in edges if e[0] == "copy"} == {("copy", "maker.rb:initialize")}


@pytest.mark.parametrize("head", ["def self.new", "private def self.new", "def Maker.new"])
def test_crystal_class_level_new_keeps_the_call(head):
    files = {"maker.cr": _MAKER.format(body=f"  {head}\n    1\n  end\n"), "app.cr": "def main\n  Maker.new\nend\n"}
    assert ("main", "maker.cr:initialize") not in _edges(files, "crystal")


# --- #10123: same-named classes in different modules are told apart by their full module path ---

INIT = "    def initialize\n      @a = 1\n    end\n"


def _nested(module: str, body: str = INIT, name: str = "Widget") -> str:
    return f"module {module}\n  class {name}\n{body}  end\nend\n"


def _compact(path: str) -> str:
    return f"class {path}\n{INIT}end\n"


ALPHA = _nested("Alpha")
BETA = _nested("Beta")


def _parse(files: dict[str, str], lang: str = "ruby") -> list[dict]:
    parsed = []
    for path, code in files.items():
        out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append({"path": path, "lang_id": lang, "functions": out["functions"], "classes": out.get("classes", [])})
    return parsed


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize(
    "alpha, beta",
    [
        (ALPHA, BETA),
        (_compact("Alpha::Widget"), _compact("Beta::Widget")),
        (_compact("Alpha::Widget"), BETA),
        (ALPHA, _compact("Beta::Widget")),
        (ALPHA, "class Widget\n" + INIT + "end\n"),
    ],
    ids=["nested", "compact", "compact-nested", "nested-compact", "nested-toplevel"],
)
def test_the_path_picks_the_class(lang, ext, alpha, beta):
    files = {f"app.{ext}": "def main\n  Alpha::Widget.new\nend\n", f"a.{ext}": alpha, f"b.{ext}": beta}
    assert _edges(files, lang) == {("main", f"a.{ext}:initialize")}


@pytest.mark.parametrize("call", ["Alpha::Widget.new(1)", "::Alpha::Widget.new", "Alpha::Widget::new"])
def test_the_written_forms_of_a_path(call):
    assert _main(f"  {call}\n", a=ALPHA, b=BETA) == {("main", "a.rb:initialize")}


def test_each_path_reaches_its_own_class():
    app = "def main\n  Alpha::Widget.new\n  Beta::Widget.new\nend\n"
    sites, _ = resolve_calls(_parse({"app.rb": app, "a.rb": ALPHA, "b.rb": BETA}))
    assert sorted((s["callee"], s["dst_path"]) for s in sites if s["src_name"] == "main") == [
        ("Widget", "a.rb"),
        ("Widget", "b.rb"),
    ]


def test_a_path_without_initialize_reaches_the_class():
    assert _main("  Alpha::Widget.new\n", a=_nested("Alpha", ""), b=BETA) == {("main", "a.rb:Widget")}
    deep = "module Alpha\n  module Core\n    class Widget\n    end\n  end\nend\n"
    assert _main("  Alpha::Core::Widget.new\n", a=deep, b=BETA) == {("main", "a.rb:Widget")}


@pytest.mark.parametrize(
    "call, files",
    [
        ("Widget.new", {"a": ALPHA, "b": BETA}),
        ("Gamma::Widget.new", {"a": ALPHA, "b": BETA}),
        ("Alpha::Widget.new", {"a": ALPHA, "b": ALPHA, "c": BETA}),
        ("Alpha::Widget.new", {"a": ALPHA + BETA}),
        ("Alpha::Widget.new", {"a": ALPHA, "b": "module Outer\n" + ALPHA + "end\n"}),
        ("Net::HTTP.new", {"a": _nested("Other", name="HTTP"), "b": _nested("More", name="HTTP")}),
        ("Alpha::Widget.new", {"a": _nested("Alpha", "    def self.new\n      1\n    end\n"), "b": BETA}),
    ],
    ids=["unscoped", "no-such-path", "reopened", "one-file", "longer-path", "library", "own-new"],
)
def test_no_edge_when_the_path_names_no_one_class(call, files):
    edges = {target for _, target in _main(f"  {call}\n", **files)}
    assert not {e for e in edges if e.endswith((":initialize", ":Widget", ":HTTP"))}, edges


@pytest.mark.parametrize("head, a_new", [("def self.new", False), ("def new", False), ("def self.new", True)])
def test_only_the_named_class_s_own_new_blocks_its_path(head, a_new):
    method = f"    {head}\n      1\n    end\n"
    alpha, beta = _nested("Alpha", INIT + (method if a_new else "")), _nested("Beta", INIT + ("" if a_new else method))
    assert (("main", "a.rb:initialize") in _main("  Alpha::Widget.new\n", a=alpha, b=beta)) is not a_new


def test_a_lone_class_in_a_compactly_written_namespace_is_reached_by_its_path():
    assert _main("  Alpha::Widget.new\n", a=_compact("Alpha::Widget")) == {("main", "a.rb:initialize")}


def test_only_nested_classes_carry_a_path():
    code = "module Alpha\n  class ::Top\n  end\n  class Inner::Leaf\n  end\n  class << self\n  end\nend\n"
    (parsed,) = _parse({"a.rb": code})
    assert {c["name"]: c.get("qualified_name") for c in parsed["classes"]} == {
        "Alpha": None,
        "Top": None,
        "Inner::Leaf": "Alpha::Inner::Leaf",
        "<< self": None,
    }


def test_the_path_survives_a_delta_scan(tmp_path):
    parsed = _parse({"app.rb": "def main\n  Alpha::Widget.new\nend\n", "a.rb": ALPHA, "b.rb": BETA})
    sites, stats = resolve_calls(parsed)
    session = {"target": "R", "git_audit": {"commit_hash": "c10123", "latest_commit_date": "2026-12-07T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(parsed, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT qualified_name FROM class_data WHERE class_name = 'Widget'").fetchall()
    assert sorted(rows) == [("Alpha::Widget",), ("Beta::Widget",)]
    cache = StateRehydrator(db).load_state("R")["ram_cache"]
    restored = [{**node, "path": path, "lang_id": "ruby"} for path, node in cache.items()]
    sites, _ = resolve_calls(restored)
    assert {(s["src_name"], s["dst_path"], s["dst_name"]) for s in sites if s["dst_name"]} == {
        ("main", "a.rb", "initialize")
    }


# #10123: an unscoped or partly scoped name is looked up from where the call is written. `app` sits beside Beta's
# file, so the nearest-file rule alone picks Beta.


def _from(app: str, lang: str = "ruby", alpha: str = ALPHA, beta: str = BETA) -> set[str]:
    ext = {"ruby": "rb", "crystal": "cr"}[lang]
    files = {f"z/app.{ext}": app, f"a/a.{ext}": alpha, f"z/b.{ext}": beta}
    return {target for caller, target in _edges(files, lang) if caller == "go"}


def _go(call: str, head: str = "module Alpha\n  class User\n", tail: str = "  end\nend\n") -> str:
    return f"{head}    def go\n      {call}\n    end\n{tail}"


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize(
    "app",
    [
        _go("Widget.new"),
        _go("Widget.new(1)"),
        _go("[1].each { |x| Widget.new(x) }"),
        "module Alpha\n  def self.go\n    Widget.new\n  end\nend\n",
        "module Alpha\n  class User\n    def self.go\n      Widget.new\n    end\n  end\nend\n",
        _go("Widget.new", "module Alpha\n  module Deep\n    class User\n", "    end\n  end\nend\n"),
    ],
    ids=["method", "args", "block", "module-method", "singleton", "outer-scope"],
)
def test_an_unscoped_name_is_the_enclosing_module_s(lang, ext, app):
    assert _from(app, lang) == {f"a/a.{ext}:initialize"}


def test_the_innermost_scope_wins():
    inner = "module Beta\n module Alpha\n  class Widget\n" + INIT + "  end\n end\nend\n"
    app = _go("Widget.new", "module Beta\n module Alpha\n  class User\n", "  end\n end\nend\n")
    assert _from(app, beta=inner) == {"z/b.rb:initialize"}


@pytest.mark.parametrize("lang, ext, found", [("ruby", "rb", "z/b"), ("crystal", "cr", "a/a")])
def test_a_compact_header_opens_the_outer_namespace_only_in_crystal(lang, ext, found):
    # Ruby: no scope declares it, so the nearest-file rule still decides
    app = _go("Widget.new", "class Alpha::User\n", "end\n")
    assert _from(app, lang) == {f"{found}.{ext}:initialize"}


@pytest.mark.parametrize("call", ["Inner::Widget.new", "Inner::Widget::new"])
def test_a_partly_scoped_name_is_looked_up_the_same_way(call):
    deep = "module %s\n module Inner\n  class Widget\n" + INIT + "  end\n end\nend\n"
    assert _from(_go(call), alpha=deep % "Alpha", beta=deep % "Beta") == {"a/a.rb:initialize"}


def test_a_class_without_initialize_is_the_lexical_target():
    assert _from(_go("Widget.new"), alpha=_nested("Alpha", "")) == {"a/a.rb:Widget"}


@pytest.mark.parametrize(
    "alpha",
    [
        ALPHA + _nested("Gamma"),
        _nested("Alpha", INIT + "    def self.new\n      1\n    end\n"),
    ],
    ids=["two-in-one-file", "own-new"],
)
def test_a_scoped_class_that_cannot_be_pinned_picks_no_other(alpha):
    assert not {e for e in _from(_go("Widget.new"), alpha=alpha) if e.endswith((":initialize", ":Widget"))}


def test_a_path_reopened_in_two_files_picks_no_other():
    files = {"z/app.rb": _go("Widget.new"), "a/a.rb": ALPHA, "a/again.rb": ALPHA, "z/b.rb": BETA}
    assert not {e for e in _edges(files) if e[0] == "go"}


def test_a_member_the_found_namespace_lacks_picks_no_other():
    other = "module Beta\n module Inner\n  class Widget\n" + INIT + "  end\n end\nend\n"
    alpha = "module Alpha\n  module Inner\n  end\nend\n"
    assert not _from(_go("Inner::Widget.new"), alpha=alpha + _nested("Gamma"), beta=other)


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_a_rooted_name_is_not_rebound_by_the_caller_s_scope(lang, ext):
    top = "class Widget\n" + INIT + "end\n"
    assert _from(_go("::Widget.new"), lang, beta=top) == {f"z/b.{ext}:initialize"}
    assert _from(_go("::Beta::Widget.new"), lang) == {f"z/b.{ext}:initialize"}
    both = _from(_go("::Widget.new\n      Widget.new"), lang, beta=top)
    assert both == {f"a/a.{ext}:initialize", f"z/b.{ext}:initialize"}


def test_a_top_level_caller_and_a_lone_path_are_unchanged():
    assert _from("def go\n  Widget.new\nend\n") == {"z/b.rb:initialize"}
    assert _from(_go("Widget.new"), alpha="module Alpha\nend\n") == {"z/b.rb:initialize"}


def test_the_caller_s_scope_and_the_root_survive_a_delta_scan(tmp_path):
    top = "class Widget\n" + INIT + "end\n"
    app = _go("Widget.new") + "def rooted\n  ::Widget.new\nend\n"
    parsed = _parse({"z/app.rb": app, "a/a.rb": ALPHA, "z/b.rb": top})
    sites, stats = resolve_calls(parsed)
    want = {("go", "a/a.rb"), ("rooted", "z/b.rb")}
    assert {(s["src_name"], s["dst_path"]) for s in sites if s["dst_name"]} == want
    session = {"target": "R", "git_audit": {"commit_hash": "c10123b", "latest_commit_date": "2026-12-07T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(parsed, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    cache = StateRehydrator(db).load_state("R")["ram_cache"]
    sites, _ = resolve_calls([{**node, "path": path, "lang_id": "ruby"} for path, node in cache.items()])
    assert {(s["src_name"], s["dst_path"]) for s in sites if s["dst_name"]} == want


# #10123: every other message to a same-named class is looked up the same way as `new`.


def _scoped(ns: str, body: str = INIT) -> str:
    methods = "    def self.build\n      1\n    end\n\n    def hello\n      2\n    end\n"
    return _nested(ns, body + methods)


def _send(call: str, lang: str = "ruby", alpha: str = "", beta: str = "", **kw: str) -> set[str]:
    edges = _from(_go(call, **kw), lang, alpha=alpha or _scoped("Alpha"), beta=beta or _scoped("Beta"))
    return {e for e in edges if not e.endswith(":initialize")}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize(
    "call, name",
    [
        ("Widget.build", "build"),
        ("Widget::build", "build"),
        ("Widget.build(1)", "build"),
        ("Alpha::Widget.build", "build"),
        ("g = Widget.new\n      g.hello", "hello"),
        ("g = Alpha::Widget.new\n      g.hello", "hello"),
        ("Widget.new.hello", "hello"),
    ],
    ids=["constant", "colons", "args", "scoped", "local", "scoped-local", "chained"],
)
def test_a_message_reaches_the_enclosing_module_s_class(lang, ext, call, name):
    assert _send(call, lang) == {f"a/a.{ext}:{name}"}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize(
    "call, name",
    [
        ("Beta::Widget.build", "build"),
        ("::Beta::Widget.build", "build"),
        ("g = ::Beta::Widget.new\n      g.hello", "hello"),
        ("::Beta::Widget.new.hello", "hello"),
    ],
    ids=["scoped", "rooted", "rooted-local", "rooted-chain"],
)
def test_a_message_naming_another_module_reaches_it(lang, ext, call, name):
    assert _send(call, lang) == {f"z/b.{ext}:{name}"}


@pytest.mark.parametrize("call", ["::Widget.build", "g = ::Widget.new\n      g.build"])
def test_a_rooted_receiver_is_the_top_level_class(call):
    top = "class Widget\n  def self.build\n    1\n  end\nend\n"
    assert _send(call, beta=top) - {"z/b.rb:Widget"} == {"z/b.rb:build"}  # `Widget`: its own construction


@pytest.mark.parametrize(
    "call, alpha",
    [
        ("Widget.build", _nested("Alpha")),
        ("g = Widget.new\n      g.hello", _nested("Alpha")),
        ("Widget.build", _scoped("Alpha") + _nested("Gamma")),
    ],
    ids=["no-such-method", "local-no-such-method", "two-in-one-file"],
)
def test_a_message_the_named_class_cannot_answer_picks_no_other(call, alpha):
    if "def hello" not in alpha:  # the method exists, only on another Widget
        alpha = alpha.replace("def initialize", "def other")
    assert not {e for e in _send(call, alpha=alpha) if e.startswith("z/")}


def test_a_method_in_a_reopening_file_is_reached():
    files = {"z/app.rb": _go("Widget.build"), "a/a.rb": _nested("Alpha"), "a/more.rb": _scoped("Alpha", "")}
    files["z/b.rb"] = _scoped("Beta")
    assert {t for c, t in _edges(files) if c == "go"} == {"a/more.rb:build"}


def test_one_module_s_class_and_a_top_level_caller_are_unchanged():
    assert _send("Widget.build", alpha="module Alpha\nend\n") == {"z/b.rb:build"}
    assert _from("def go\n  Widget.build\nend\n", alpha=_scoped("Alpha"), beta=_scoped("Beta")) == {"z/b.rb:build"}


TOP = "class Widget\n  def initialize\n    @a = 0\n  end\n\n  def self.build\n    1\n  end\n\n  def hello\n    2\n  end\nend\n"
FORMS = [
    ("Widget.new", "initialize"),
    ("Widget.build", "build"),
    ("Widget::build", "build"),
    ("g = Widget.new\n      g.hello", "hello"),
    ("Widget.new.hello", "hello"),
]
FORM_IDS = ["new", "constant", "colons", "local", "chained"]


def _find(app: str, lang: str = "ruby", top: str = TOP, **more: str) -> set[str]:
    """`go`'s targets with `Alpha::Widget` (a/a), `Beta::Widget` (z/b) and the top-level `Widget` (q/top)."""
    ext = {"ruby": "rb", "crystal": "cr"}[lang]
    files = {"z/app": app, "a/a": _scoped("Alpha"), "z/b": _scoped("Beta"), **({"q/top": top} if top else {}), **more}
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in files.items()}, lang) if c == "go"}


def _singleton(call: str, kind: str = "class") -> str:
    # `def` indented inside the block: at the block's own indent the slicer gives the method to the class instead.
    return f"module Alpha\n  {kind} User\n    class << self\n      def go\n        {call}\n      end\n    end\n  end\nend\n"


@pytest.mark.parametrize("kind", ["class", "module"])
@pytest.mark.parametrize("call, name", FORMS, ids=FORM_IDS)
def test_a_singleton_class_body_looks_up_from_the_class_it_opens(kind, call, name):
    found = _find(_singleton(call, kind), top="")
    assert f"a/a.rb:{name}" in found and not any(t.startswith("z/") for t in found)


def test_each_singleton_class_body_in_a_file_keeps_its_own_scope():
    other = _singleton("Widget.build").replace("Alpha", "Beta").replace("def go", "def other")
    files = {"z/app.rb": _singleton("Widget.build") + other, "a/a.rb": _scoped("Alpha"), "z/b.rb": _scoped("Beta")}
    assert _edges(files) == {("go", "a/a.rb:build"), ("other", "z/b.rb:build")}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize("head", ["class User < Alpha\n", "class User\n  include Alpha\n"], ids=["super", "include"])
@pytest.mark.parametrize("call, name", FORMS, ids=FORM_IDS)
def test_an_ancestor_s_class_comes_before_the_top_level_one(lang, ext, head, call, name):
    found = _find(_go(call, head=head, tail="end\n"), lang)
    assert f"a/a.{ext}:{name}" in found and all(t.startswith("a/") for t in found)


def test_a_mixin_of_a_mixin_is_searched():
    mixin = "module Helpers\n  include Alpha\nend\n"
    app = _go("Widget.build", head="class User\n  include Helpers\n", tail="end\n")
    assert _find(app, **{"m/helpers": mixin}) == {"a/a.rb:build"}


def test_the_enclosing_module_comes_before_an_ancestor_in_ruby():
    app = _go("Widget.build", head="module Beta\n  class User < Alpha\n")
    assert _find(app) == {"z/b.rb:build"}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize("head, tail", [("", ""), ("module Gamma\n  class User\n", "  end\nend\n")])
@pytest.mark.parametrize("call, name", FORMS, ids=FORM_IDS)
def test_a_name_no_scope_declares_is_the_top_level_class(lang, ext, head, tail, call, name):
    found = _find(_go(call, head=head, tail=tail), lang)
    assert f"q/top.{ext}:{name}" in found and all(t.startswith("q/") for t in found)


def test_a_singleton_class_body_does_not_search_the_superclass():
    app = _singleton("Widget.build").replace("class User", "class User < Beta").replace("Alpha", "Gamma")
    assert _find(app) == {"q/top.rb:build"}


def test_an_ancestor_two_paths_share_picks_none():
    twice = _nested("Base").replace("module Base", "module Other::Base")
    mine = _nested("Base")
    app = _go("Widget.build", head="class User < Base\n", tail="end\n")
    assert not _find(app, **{"m/base": mine, "m/other": twice})


def test_a_caller_name_two_classes_share_does_not_borrow_ancestors():
    other = "module Other\n  class User < Beta\n  end\nend\n"
    app = _go("Widget.build", head="module Gamma\n  class User\n")
    assert not _find(app, **{"m/other": other})


def test_the_singleton_scope_survives_a_delta_scan(tmp_path):
    app = _singleton("Widget.new")
    parsed = _parse({"z/app.rb": app, "a/a.rb": ALPHA, "z/b.rb": BETA})
    sites, stats = resolve_calls(parsed)
    want = {("go", "a/a.rb")}
    assert {(s["src_name"], s["dst_path"]) for s in sites if s["dst_name"]} == want
    session = {"target": "R", "git_audit": {"commit_hash": "c10123c", "latest_commit_date": "2026-12-08T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(parsed, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    cache = StateRehydrator(db).load_state("R")["ram_cache"]
    sites, _ = resolve_calls([{**node, "path": path, "lang_id": "ruby"} for path, node in cache.items()])
    assert {(s["src_name"], s["dst_path"]) for s in sites if s["dst_name"]} == want


# #10123: a path declared in two files (a reopened class), and a method only an ancestor defines.

BASE = "class Base\n  def self.build\n    1\n  end\n\n  def hello\n    1\n  end\nend\n"
REOPEN = "module Alpha\n  class Widget\n    def self.build\n      1\n    end\n\n    def hello\n      1\n    end\n  end\nend\n"
FAR = "module Beta\n  class Widget\n    def initialize\n      @a = 2\n    end\n\n    def self.build\n      2\n    end\n\n    def hello\n      2\n    end\n  end\nend\n"
PLAIN_WIDGET = "module Alpha\n  class Widget\n  end\nend\n"


def _reopened(call: str, lang: str, **files: str) -> set[str]:
    ext = {"ruby": "rb", "crystal": "cr"}[lang]
    base = {"z/app": _go(call), "z/b": FAR}
    base.update(files)
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in base.items()}, lang) if c == "go"}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize("call, name", FORMS, ids=FORM_IDS)
def test_a_class_reopened_in_two_files_is_reached_in_the_file_that_has_the_method(lang, ext, call, name):
    found = _reopened(call, lang, **{"a/a": _scoped("Alpha", ""), "a/more": REOPEN})
    assert found and all(t.startswith("a/") for t in found), found


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_new_on_a_reopened_class_reaches_the_one_initialize(lang, ext):
    found = _reopened("Widget.new", lang, **{"a/a": PLAIN_WIDGET, "a/more": ALPHA})
    assert found == {f"a/more.{ext}:initialize"}


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
def test_new_on_a_reopened_class_without_initialize_is_the_class(lang, ext):
    found = _reopened("Widget.new", lang, **{"a/a": PLAIN_WIDGET, "a/more": PLAIN_WIDGET})
    assert len(found) == 1 and next(iter(found)).startswith("a/")


def test_two_initializes_across_the_reopening_files_pick_none():
    assert not _reopened("Widget.new", "ruby", **{"a/a": ALPHA, "a/more": ALPHA})


def test_a_reopening_file_with_two_classes_of_the_leaf_picks_none():
    twice = ALPHA + _nested("Gamma")
    assert not _reopened("Widget.new", "ruby", **{"a/a": ALPHA, "a/more": twice})


def test_a_reopened_class_with_its_own_new_is_left_alone():
    own = _nested("Alpha", "    def self.new\n      1\n    end\n")
    assert not {
        t for t in _reopened("Widget.new", "ruby", **{"a/a": ALPHA, "a/more": own}) if t.endswith(":initialize")
    }


def _heir(head: str = "class Widget < Base") -> str:
    return _nested("Alpha").replace("class Widget", head)


INHERITED = [("Widget.build", "build"), ("Widget::build", "build"), ("Widget.new.hello", "hello")]


@pytest.mark.parametrize("lang, ext", [("ruby", "rb"), ("crystal", "cr")])
@pytest.mark.parametrize("call, name", INHERITED, ids=["constant", "colons", "chained"])
def test_a_method_only_the_superclass_defines_is_reached(lang, ext, call, name):
    found = _reopened(call, lang, **{"a/a": _heir(), "m/base": BASE})
    assert f"m/base.{ext}:{name}" in found and not any(t.startswith("z/") for t in found), found


def test_a_method_reached_through_a_mixin_and_a_mixin_of_a_mixin():
    mixin = "module Helpers\n  include Tools\nend\n"
    tools = "module Tools\n  def hello\n    1\n  end\nend\n"
    alpha = _nested("Alpha").replace("class Widget\n", "class Widget\n    include Helpers\n")
    found = _reopened("Widget.new.hello", "ruby", **{"a/a": alpha, "m/helpers": mixin, "m/tools": tools})
    assert found == {"a/a.rb:initialize", "m/tools.rb:hello"}


def test_the_class_s_own_method_beats_its_ancestor_s():
    alpha = _heir().replace("    def initialize", "    def self.build\n      3\n    end\n\n    def initialize")
    assert _reopened("Widget.build", "ruby", **{"a/a": alpha, "m/base": BASE}) == {"a/a.rb:build"}


def test_the_other_class_s_bases_are_not_borrowed():
    beta = FAR.replace("class Widget", "class Widget < Base")
    found = _reopened("Widget.build", "ruby", **{"a/a": _nested("Alpha"), "z/b": beta, "m/base": BASE})
    assert not found


def test_an_ancestor_that_two_paths_share_picks_none():
    other = "module Other\n  class Base\n    def self.build\n      9\n    end\n  end\nend\n"
    assert not _reopened("Widget.build", "ruby", **{"a/a": _heir(), "m/base": BASE, "m/other": other})


def test_the_reopened_and_inherited_edges_survive_a_delta_scan(tmp_path):
    app = _go("Widget.new") + _go("Widget.build", head="module Alpha\n  class Other\n").replace("def go", "def inh")
    files = {"z/app.rb": app, "a/a.rb": PLAIN_WIDGET, "a/more.rb": _heir().replace("Base", "Base"), "m/base.rb": BASE}
    files["z/b.rb"] = FAR
    parsed = _parse(files)
    sites, stats = resolve_calls(parsed)
    want = {(s["src_name"], s["dst_path"], s["dst_name"]) for s in sites if s["dst_name"] and s["src_name"] == "go"}
    assert want
    session = {"target": "R", "git_audit": {"commit_hash": "c10123d", "latest_commit_date": "2026-12-09T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(parsed, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    cache = StateRehydrator(db).load_state("R")["ram_cache"]
    sites, _ = resolve_calls([{**node, "path": path, "lang_id": "ruby"} for path, node in cache.items()])
    assert {
        (s["src_name"], s["dst_path"], s["dst_name"]) for s in sites if s["dst_name"] and s["src_name"] == "go"
    } == want
