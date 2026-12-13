"""#10123: Ruby `include` / `extend` / `prepend` and Crystal `include` / `extend` name a module by constant and
draw its file edge."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _tokens(lang, text):
    definition = LANGUAGE_DEFINITIONS[lang]
    return sorted(extract_raw_imports(definition["rules"]["_dependency_capture"], text, definition))


def _edges(lang, sources):
    """`sources`: path -> (source text, declared class and module names)."""
    files = [
        {
            "path": path,
            "lang_id": lang,
            "raw_imports": _tokens(lang, text),
            "classes": [{"name": name} for name in names],
        }
        for path, (text, names) in sources.items()
    ]
    return set(NetworkRiskSensor()._resolve_edges(files))


@pytest.mark.parametrize(
    "lang, statement, expected",
    [
        ("ruby", "  include Helpers", ["Helpers"]),
        ("ruby", "  extend Helpers", ["Helpers"]),
        ("ruby", "  prepend Helpers", ["Helpers"]),
        ("ruby", "  x = 1; prepend Helpers", ["Helpers"]),
        ("ruby", "  include(::Util::Helpers)", ["::Util::Helpers"]),
        ("ruby", "  include Helpers, Util::Other", ["Helpers", "Util::Other"]),
        ("ruby", "  include Helpers,\n          Other", ["Helpers", "Other"]),
        ("ruby", "  base.extend(ClassMethods)", ["ClassMethods"]),
        ("ruby", "  include Helpers # Other", ["Helpers"]),
        ("ruby", "  name.prepend(PREFIX)", []),
        ("ruby", '  list.prepend "A"', []),
        ("ruby", "  extend self", []),
        ("ruby", "  include?(Helpers)", []),
        ("ruby", "  include helpers", []),
        ("ruby", "  include Helpers.build", []),
        ("ruby", "  include MODULES[0]", []),
        ("crystal", "  include Helpers", ["Helpers"]),
        ("crystal", "  extend Helpers", ["Helpers"]),
        ("crystal", "  include(::Util::Helpers)", ["::Util::Helpers"]),
        ("crystal", "  include Enumerable(T)", ["Enumerable"]),
        ("crystal", '  require "./a"\n  include Helpers # Other', ["./a", "Helpers"]),
        ("crystal", "  prepend Helpers", []),
        ("crystal", "  extend self", []),
        ("crystal", "  include helpers", []),
        ("crystal", "  include Helpers.build", []),
        ("crystal", "  include MODULES[0]", []),
    ],
)
def test_the_constants_a_mixin_statement_names(lang, statement, expected):
    assert _tokens(lang, f"class App\n{statement}\nend\n") == sorted(expected)


@pytest.mark.parametrize("keyword", ["include", "extend", "prepend"])
def test_a_mixin_draws_the_edge_to_the_declaring_file(keyword):
    app, helpers = "app.rb", "util/http_helpers.rb"
    sources = {
        app: (f"class App\n  {keyword} Util::HTTPHelpers\nend\n", ["App"]),
        helpers: ("module Util\n  module HTTPHelpers\n  end\nend\n", ["Util", "HTTPHelpers"]),
    }
    assert _edges("ruby", sources) == {(app, helpers)}


@pytest.mark.parametrize("keyword", ["include", "extend"])
def test_a_crystal_mixin_draws_the_edge_to_the_declaring_file(keyword):
    app, helpers = "src/app.cr", "src/util/http_helpers.cr"
    sources = {
        app: (f"class App\n  {keyword} Util::HTTPHelpers\nend\n", ["App"]),
        helpers: ("module Util::HTTPHelpers\nend\n", ["Util::HTTPHelpers"]),
    }
    assert _edges("crystal", sources) == {(app, helpers)}


@pytest.mark.parametrize(
    "others",
    [
        {"src/comparable.cr": ("module Sorting\nend\n", ["Sorting"])},
        {"a/comparable.cr": ("", ["Comparable"]), "b/comparable.cr": ("", ["Comparable"])},
        {"spec/comparable.cr": ("", ["Comparable"])},
    ],
)
def test_a_crystal_mixin_with_no_one_declaring_file_draws_nothing(others):
    sources = {"src/app.cr": ("class App\n  include Comparable(Int32)\nend\n", ["App"]), **others}
    assert _edges("crystal", sources) == set()


def test_a_compact_declaration_and_a_source_root_resolve():
    sources = {
        "app.rb": ("class App\n  prepend ::Util::Helpers\nend\n", ["App"]),
        "lib/util/helpers.rb": ("module Util::Helpers\nend\n", ["Util::Helpers"]),
    }
    assert _edges("ruby", sources) == {("app.rb", "lib/util/helpers.rb")}


@pytest.mark.parametrize(
    "others",
    [
        # no file declares it
        {"other.rb": ("module Other\nend\n", ["Other"])},
        # the path mirrors the name, the file declares something else
        {"comparable.rb": ("module Sorting\nend\n", ["Sorting"])},
        # two files declare it and neither is nearer
        {"a/comparable.rb": ("", ["Comparable"]), "b/comparable.rb": ("", ["Comparable"])},
        # only a test declares it
        {"spec/comparable.rb": ("", ["Comparable"])},
    ],
)
def test_a_mixin_with_no_one_declaring_file_draws_nothing(others):
    sources = {"app.rb": ("class App\n  include Comparable\nend\n", ["App"]), **others}
    assert _edges("ruby", sources) == set()


def test_the_importers_own_namespace_directory_wins():
    sources = {
        "billing.rb": ("class Billing\n  include Helpers\nend\n", ["Billing"]),
        "billing/helpers.rb": ("", ["Helpers"]),
        "shipping/helpers.rb": ("", ["Helpers"]),
    }
    assert _edges("ruby", sources) == {("billing.rb", "billing/helpers.rb")}


def test_a_module_the_importer_declares_is_its_own():
    sources = {
        "app.rb": ("module Helpers\nend\nclass App\n  include Helpers\nend\n", ["Helpers", "App"]),
        "helpers.rb": ("module Helpers\nend\n", ["Helpers"]),
    }
    assert _edges("ruby", sources) == set()


def test_a_file_of_another_language_is_not_the_module():
    files = [
        {"path": "app.rb", "lang_id": "ruby", "raw_imports": ["Util::Helpers"], "classes": [{"name": "App"}]},
        {"path": "util/helpers.cr", "lang_id": "crystal", "raw_imports": [], "classes": [{"name": "Helpers"}]},
    ]
    assert NetworkRiskSensor()._resolve_edges(files) == {}


@pytest.mark.parametrize("fragment", ["include A, ", "include " + "A::", "include ", "include( ", "; prepend "])
@pytest.mark.parametrize("lang", ["ruby", "crystal"])
def test_the_capture_stays_linear(lang, fragment):
    regex = LANGUAGE_DEFINITIONS[lang]["rules"]["_dependency_capture"]
    assert_scales_linearly(lambda n: regex.findall(fragment * n), 2000, 16000)
