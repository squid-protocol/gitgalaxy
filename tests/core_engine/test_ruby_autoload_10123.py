"""#10123: a path-less `autoload :C`. Core Ruby's `Module#autoload` requires the filename, so it loads nothing;
`extend ActiveSupport::Autoload` derives the path from the namespace and the constant."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
for _dir in (TESTS, TESTS / "tools"):
    sys.path.insert(0, str(_dir))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.ruby_autoload import ruby_autoload_tokens  # noqa: E402
from gitgalaxy.core.template_holes import import_view  # noqa: E402
from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

RUBY = LANGUAGE_DEFINITIONS["ruby"]
CAPTURE = RUBY["rules"]["_dependency_capture"]
EXTEND = "  extend ActiveSupport::Autoload\n"


def tokens(source: str) -> set[str]:
    return ruby_autoload_tokens(*import_view(source + "\n", "ruby"))


def scanned(source: str) -> set[str]:
    """Every token a scan records, mixin names included."""
    return extract_raw_imports(CAPTURE, source + "\n", RUBY)


def mod(body: str, head: str = "module Shop", extend: str = EXTEND) -> str:
    return f"{head}\n{extend}{body}\nend"


# source, the tokens it names
LOADS = [
    (mod("  autoload :Cart"), {"shop/cart"}),
    (mod('  autoload "Cart"'), {"shop/cart"}),
    (mod("  autoload(:Cart)"), {"shop/cart"}),
    (mod("  self.autoload :Cart"), {"shop/cart"}),
    (mod("  autoload :Cart if defined?(Rails) # why"), {"shop/cart"}),
    (mod("  autoload :LineItem\n  autoload :HTTPClient"), {"shop/line_item", "shop/http_client"}),
    (mod("  autoload :Cart", head="module OnlineShop"), {"online_shop/cart"}),
    (mod("  autoload :Cart", head="module Shop::Admin"), {"shop/admin/cart"}),
    (mod("  autoload :Cart", head="class Shop < Base"), {"shop/cart"}),
    (mod("  autoload :Cart", extend="  extend ::ActiveSupport::Autoload\n"), {"shop/cart"}),
    (mod("  autoload :Cart", extend="  extend ActiveSupport::Concern, ActiveSupport::Autoload\n"), {"shop/cart"}),
    (mod("  autoload :Cart", extend="  extend ActiveSupport::Dependencies::Autoload\n"), {"shop/cart"}),
    (mod("  autoload :Cart", head="module ActiveSupport", extend="  extend Autoload\n"), {"active_support/cart"}),
    (mod("  eager_autoload do\n    autoload :Cart\n  end\n  autoload :Tax"), {"shop/cart", "shop/tax"}),
    (
        mod('  autoload_under "models" do\n    autoload :Cart\n  end\n  autoload :Tax'),
        {"shop/models/cart", "shop/tax"},
    ),
    (
        mod("  eager_autoload do\n    autoload_under 'models' do\n      autoload :Cart\n    end\n  end"),
        {"shop/models/cart"},
    ),
    (mod('  autoload_at "shop/errors" do\n    autoload :Missing\n    autoload :Stale\n  end'), {"shop/errors"}),
    (
        "module Shop\n  module Admin\n    extend ActiveSupport::Autoload\n\n    autoload :Cart\n  end\nend",
        {"shop/admin/cart"},
    ),
    # the same namespace reopened in one file is the same module
    (mod("") + "\nmodule Shop\n  autoload :Cart\nend", {"shop/cart"}),
    (mod("  class Error < StandardError; end\n  def self.root\n    nil\n  end\n  autoload :Cart"), {"shop/cart"}),
]

NOTHING = [
    # core `Module#autoload`: one argument is an ArgumentError
    "autoload :Cart",
    "module Shop\n  autoload :Cart\nend",
    mod("  autoload :Cart", extend="  extend Autoload\n"),
    mod("  autoload :Cart", extend="  extend Shop::Autoload\n"),
    "module Shop\n  autoload :Cart\n  extend ActiveSupport::Autoload\nend",
    mod("  module Admin\n    autoload :Cart\n  end"),
    mod("") + "\nmodule Other\n  autoload :Cart\nend",
    mod("  Other.autoload :Cart"),
    mod("  autoload :cart"),
    mod("  autoload name"),
    mod("  autoload_under dir do\n    autoload :Cart\n  end"),
    mod('  autoload_at "#{root}/errors" do\n    autoload :Missing\n  end'),
    mod("  class << self\n    autoload :Cart\n  end"),
    mod("  Other.class_eval do\n    autoload :Cart\n  end"),
    mod("  # autoload :Cart"),
    mod("  X = <<~DOC\n    autoload :Cart\n  DOC"),
    mod("") + "\n__END__\nautoload :Cart",
]

# valid Ruby the engine cannot follow: without indentation it cannot read which namespace a line is in
UNINDENTED = "module Shop\nextend ActiveSupport::Autoload\nautoload :Cart\nend"


@pytest.mark.parametrize("source,expected", LOADS)
def test_the_engine_derives_the_path(source, expected):
    assert tokens(source) == expected


@pytest.mark.parametrize("source", NOTHING)
def test_no_token_where_the_path_cannot_be_known(source):
    assert tokens(source) == set()


def test_an_unindented_file_draws_nothing():
    assert tokens(UNINDENTED) == set()
    assert reference(UNINDENTED, {"lib/shop/cart.rb"}) == {"lib/shop/cart.rb"}


def test_a_scan_records_the_derived_path():
    assert scanned(mod("  autoload :Cart")) == {"ActiveSupport::Autoload", "shop/cart"}


def test_the_written_path_still_wins():
    source = mod('  autoload :Cart, "other/cart"')
    assert tokens(source) == set()
    assert scanned(source) == {"ActiveSupport::Autoload", "other/cart"}


class _Group:
    """The two lookups `ruby_imports` makes, over a fixed file set."""

    def __init__(self, paths):
        self.files = frozenset(paths)

    def exact(self, path):
        return {path} & self.files

    def suffix(self, tail):
        return {f for f in self.files if f == tail or f.endswith("/" + tail)}


def reference(source: str, files: set[str]) -> set[str]:
    pytest.importorskip("tree_sitter_language_pack")
    from import_graph_accuracy import ruby_imports

    found = ruby_imports((source + "\n").encode(), "lib/shop.rb", _Group(files))
    return set().union(*found)


@pytest.mark.parametrize("source,expected", LOADS)
def test_the_reference_side_names_the_same_files(source, expected):
    files = {f"lib/{token}.rb" for token in expected}
    assert reference(source, files) == files


@pytest.mark.parametrize("source", NOTHING)
def test_the_reference_side_agrees_on_the_negatives(source):
    every = {f"lib/{token}.rb" for _, expected in LOADS for token in expected} | {"lib/other/cart.rb"}
    assert not reference(source, every)


@pytest.mark.parametrize(
    "unit",
    [
        "module A\n",
        "  extend A, ",
        "  extend " + "A::" * 20,
        "  autoload" + " " * 50,
        "  autoload_under " + " " * 200 + "do |",
        "  autoload_at 'a'" + " " * 50,
        "  a.class_eval " + "do " * 20,
    ],
)
def test_the_reader_is_linear(unit):
    head = "module Shop\n" + EXTEND
    hostile = head + unit * 3000 + "\n" + "  autoload_under " + "a" * 100_000 + "\n"
    assert_cpu_below(lambda: tokens(hostile), 2.0)
