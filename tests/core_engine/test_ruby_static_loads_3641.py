"""#3641: a Ruby static load whose path is a literal, written other than `keyword "path"`."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
for _dir in (TESTS, TESTS / "tools"):
    sys.path.insert(0, str(_dir))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor  # noqa: E402
from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

RUBY = LANGUAGE_DEFINITIONS["ruby"]
CAPTURE = RUBY["rules"]["_dependency_capture"]


def tokens(source: str) -> set[str]:
    return extract_raw_imports(CAPTURE, source + "\n", RUBY)


# source, the engine's token, the file the reference side must name for a requirer `a/app.rb`
LOADS = [
    ('autoload :Tool, "my/tool"', "my/tool", "lib/my/tool.rb"),
    ('autoload(:Tool, "my/tool")', "my/tool", "lib/my/tool.rb"),
    ('autoload "Tool", "my/tool"', "my/tool", "lib/my/tool.rb"),
    ('Object.autoload :Tool, "my/tool"', "my/tool", "lib/my/tool.rb"),
    ('autoload :Tool,\n  "my/tool"', "my/tool", "lib/my/tool.rb"),
    ('autoload :Tool, File.join(__dir__, "x")', "./x", "a/x.rb"),
    ('Kernel.require "my/tool"', "my/tool", "lib/my/tool.rb"),
    ('::Kernel.require("my/tool")', "my/tool", "lib/my/tool.rb"),
    ('Kernel.load "my/tool.rb"', "my/tool.rb", "lib/my/tool.rb"),
    ('require File.join(__dir__, "x")', "./x", "a/x.rb"),
    ('require(File.join(__dir__, "sub/x"))', "./sub/x", "a/sub/x.rb"),
    ('require ::File.join(File.dirname(__FILE__), "/x")', "./x", "a/x.rb"),
    ('require File.expand_path("x", __dir__)', "./x", "a/x.rb"),
    ('require File.expand_path("../x", __dir__)', "../x", "x.rb"),
    ('require File.expand_path("x", File.dirname(__FILE__))', "./x", "a/x.rb"),
    ('require File.expand_path("../x", __FILE__)', "./x", "a/x.rb"),
    ('require File.expand_path("../../x", __FILE__)', "../x", "x.rb"),
    ('require File.dirname(__FILE__) + "/x"', "./x", "a/x.rb"),
    ('require __dir__ + "/x"', "./x", "a/x.rb"),
    ('require "#{__dir__}/x"', "./x", "a/x.rb"),
    ('require "#{File.dirname(__FILE__)}/sub/x"', "./sub/x", "a/sub/x.rb"),
    ('require File.join __dir__, "x"', "./x", "a/x.rb"),
    ('require File.join __dir__, "sub/x" if ready', "./sub/x", "a/sub/x.rb"),
    ('require ::File.join File.dirname(__FILE__), "x"; run', "./x", "a/x.rb"),
    ('require_relative File.join(__dir__, "x")', "./x", "a/x.rb"),
    ('load File.join(__dir__, "x.rb")', "./x.rb", "a/x.rb"),
    # #10123: several literal segments
    ('require File.join(__dir__, "sub", "x")', "./sub/x", "a/sub/x.rb"),
    ('require(File.join(__dir__, "sub", "x"))', "./sub/x", "a/sub/x.rb"),
    ('require File.join __dir__, "sub", "x"', "./sub/x", "a/sub/x.rb"),
    ('require File.join(__dir__, "..", "x")', "../x", "x.rb"),
    ("require File.join(__dir__, '..', 'lib', 'my', 'tool')", "../lib/my/tool", "lib/my/tool.rb"),
    ('require File.join(File.dirname(__FILE__), "..", "x")', "../x", "x.rb"),
    ('require File.join(__FILE__, "..", "sub", "x")', "./sub/x", "a/sub/x.rb"),
    ('require ::File.join(__dir__, "sub/", "/x")', "./sub/x", "a/sub/x.rb"),
    ('require File.join(__dir__, ".", "x")', "./x", "a/x.rb"),
    ('require File.join(__dir__,\n  "sub",\n  "x"\n)', "./sub/x", "a/sub/x.rb"),
    ('require File.join __dir__, "sub", "x" unless done', "./sub/x", "a/sub/x.rb"),
    ('require File.join __dir__, "sub", "x" # why', "./sub/x", "a/sub/x.rb"),
    ('require File.expand_path(File.join(__dir__, "..", "x"))', "../x", "x.rb"),
    ('require File.expand_path(File.join(File.dirname(__FILE__), "x"))', "./x", "a/x.rb"),
    ('require File.expand_path File.join(__dir__, "sub", "x")', "./sub/x", "a/sub/x.rb"),
    ('require_relative File.join(__dir__, "sub", "x")', "./sub/x", "a/sub/x.rb"),
    ('load File.join(__dir__, "sub", "x.rb")', "./sub/x.rb", "a/sub/x.rb"),
    ('autoload :Tool, File.join(__dir__, "sub", "x")', "./sub/x", "a/sub/x.rb"),
]

# the path is not one static literal, or the call is not Ruby's load
NOT_LOADS = [
    'loader.require "x"',
    'YAML.load("x.rb")',
    'MyKernel.require "x"',
    "autoload :Tool",
    "autoload :Tool, path",
    'autoload "Tool", path',
    'require File.join(root, "x")',
    'require File.join(__dir__, "sub", name)',
    'require File.join(__dir__, name, "x")',
    'require File.join(__dir__, "sub", name, "x")',
    'require File.join(__dir__, "sub", "#{name}")',
    'require File.join(__dir__, "sub", name.to_s)',
    'require File.join(__dir__, "x") + name',
    'require File.join(__dir__, "sub", "x") << name',
    'require File.expand_path(File.join(__dir__, "x")) + name',
    'require File.expand_path(File.join(root, "x"))',
    'require File.join(__FILE__, "x")',
    'require File.join(__dir__, "..")',
    'require File.join __dir__, "sub", name',
    'require File.join __dir__, "x" + name',
    'require File.join root, "x"',
    'require File.expand_path("x", root)',
    'require File.expand_path("x", __FILE__)',
    'require __dir__ + "/sub/" + name',
    # #10123: interpolated, so the path exists only at run time
    'require "#{root}/x"',
    'require "x/#{name}"',
    'require "#{__dir__}/sub/#{name}"',
    'require "#{File.dirname("a")}/x"',
    'require "#$root/x"',
    'require "#@root/x"',
    'require_relative "#{name}"',
    'require("#{root}/x")',
    'Kernel.require "#{root}/x"',
    'load "#{root}/x.rb"',
    'autoload :C, "#{__dir__}/#{name}"',
    # single quotes do not interpolate: the text names no file
    "require '#{__dir__}/x'",
    # #10123: the literal is only a part of the path
    'require "sub/" + name',
    'require("sub/" + name)',
    'require "x" << name',
    'require "x_%s" % name',
    'require_relative "sub/" + name',
    'load "x" + ".rb"',
    'autoload :C, "sub/" + name',
    "require %q(x) + name",
    # #10123: a path held in a variable or built on the load path
    "require path",
    'require $LOAD_PATH[0] + "/x"',
    'require File.join($LOAD_PATH.first, "x")',
]


@pytest.mark.parametrize("source,token,_target", LOADS)
def test_the_engine_reads_the_path(source, token, _target):
    assert tokens(source) == {token}


@pytest.mark.parametrize("source", NOT_LOADS)
def test_no_token_without_a_static_path(source):
    assert tokens(source) == set()


def test_the_written_forms_still_read():
    assert tokens('require "a"\nrequire_relative("../b")\nload "c.rb", true\nrequire %q(d)') == {
        "a",
        "../b",
        "c.rb",
        "d",
    }
    assert tokens("include Foo::Bar") == {"Foo::Bar"}


@pytest.mark.parametrize(
    "source, token",
    [
        ('require "x#y"', "x#y"),
        ('require "x" if a + b', "x"),
        ('require "x" unless done', "x"),
        ('$LOAD_PATH.unshift "lib"\nrequire "x"', "x"),
    ],
)
def test_a_plain_literal_still_reads(source, token):
    assert tokens(source) == {token}


@pytest.mark.parametrize(
    "statement, expected",
    [
        ('require "my/tool"', {("a/app.rb", "lib/my/tool.rb")}),
        ('require "#{root}/tool"', set()),
        ('require "my/" + tool', set()),
    ],
)
def test_a_computed_path_draws_no_edge(statement, expected):
    sources = {"a/app.rb": statement, "lib/my/tool.rb": "", "lib/my.rb": ""}
    files = [{"path": path, "lang_id": "ruby", "raw_imports": tokens(text)} for path, text in sources.items()]
    assert set(NetworkRiskSensor()._resolve_edges(files)) == expected


def test_a_dir_path_is_never_an_external_package():
    (token,) = tokens('require File.join(__dir__, "x")')
    assert token.startswith(RUBY["local_import_prefixes"])


@pytest.mark.parametrize(
    "source",
    [
        'Kernel.require "x"',
        '::Kernel.load "x.rb"',
        'autoload :T, "x"',
        'Object.autoload :T, "x"',
        'Mod::Inner.autoload(:T, "x")',
        'Object.autoload :T, File.join(__dir__, "x")',
        'Object.autoload(:T,\n  "x")',
    ],
)
def test_the_import_count_sees_the_load(source):
    assert len(RUBY["rules"]["import"].findall(source)) == 1


class _Group:
    """The two lookups `ruby_imports` makes, over a fixed file set."""

    files = frozenset({"a/x.rb", "x.rb", "a/sub/x.rb", "lib/my/tool.rb"})

    def exact(self, path):
        return {path} & self.files

    def suffix(self, tail):
        return {f for f in self.files if f == tail or f.endswith("/" + tail)}


def reference(source: str) -> list[set[str]]:
    pytest.importorskip("tree_sitter_language_pack")
    from import_graph_accuracy import ruby_imports

    return ruby_imports((source + "\n").encode(), "a/app.rb", _Group())


@pytest.mark.parametrize("source,_token,target", LOADS)
def test_the_reference_side_names_the_same_file(source, _token, target):
    assert reference(source) == [{target}]


@pytest.mark.parametrize("source", NOT_LOADS)
def test_the_reference_side_agrees_on_the_negatives(source):
    assert not set().union(*reference(source))


@pytest.mark.parametrize(
    "unit",
    [
        "require ",
        "autoload :A, ",
        "require File.join(__dir__, ",
        'require File.expand_path("../',
        'require "#{__dir__}/',
        "require __dir__" + " " * 50,
        "require File.join __dir__, ",
        "require File.join" + " " * 50,
        'require File.join(__dir__, "a",',
        'require File.expand_path(File.join(__dir__, "a")' + " " * 50,
    ],
)
def test_the_capture_is_linear(unit):
    hostile = unit * 3000 + "\n" + unit + "a" * 100_000
    assert_cpu_below(lambda: tokens(hostile), 2.0)
