"""#3641: `Const.new` (Ruby, and Crystal, which writes it the same way) is a construction. It reaches the class's `initialize`, or the class
when it has none, and draws nothing when the scan cannot say which repository class is built."""

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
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


def test_scoped_name_with_the_leaf_in_two_files_draws_nothing():
    api = "module Api\n  class Client\n    def initialize\n    end\n  end\nend\n"
    other = "module Other\n  class Client\n  end\nend\n"
    assert _main("  Api::Client.new\n", api=api, other=other) == set()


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
