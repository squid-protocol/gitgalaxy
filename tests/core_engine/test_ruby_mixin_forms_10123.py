"""#10123: mixin forms that drew nothing: `include` after a `;` (`class App; include M`), `include M` at the top level,
and a mixin written outside its class (`App.include(M)`, `App.send(:include, M)`)."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

MAIN = "  def main\n    run()\n  end\n"


def _module(name: str) -> str:
    return f"module {name}\n  def run\n    1\n  end\nend\n"


def _edges(app: str, lang: str = "ruby", **files: str) -> set[tuple[str, str]]:
    """(caller, `file:target`) for every call out of `app` that landed on a repository definition. `Helpers` and `Other`
    both define `run`, so only a mixin can pick one."""
    ext = {"ruby": "rb", "crystal": "cr"}[lang]
    sources = {"app": app, "helpers": _module("Helpers"), "other": _module("Other"), **files}
    parsed = []
    for name, code in sources.items():
        out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append(
            {"path": f"{name}.{ext}", "lang_id": lang, "functions": out["functions"], "classes": out.get("classes", [])}
        )
    sites, _ = resolve_calls(parsed)
    return {
        (s["src_name"], f"{s['dst_path']}:{s['dst_name']}")
        for s in sites
        if s["src_path"] == f"app.{ext}" and s["dst_name"]
    }


def _hit(caller: str = "main", target: str = "helpers.rb:run") -> set[tuple[str, str]]:
    return {(caller, target)}


@pytest.mark.parametrize(
    "app",
    [
        f"class App; include Helpers\n{MAIN}end\n",
        f"class App < Base; include Helpers\n{MAIN}end\n",
        f"class App; attr_reader :a; include(Helpers)\n{MAIN}end\n",
        f"class App\n  attr_reader :a; prepend Helpers\n{MAIN}end\n",
        f"class App\n  self.include Helpers\n{MAIN}end\n",
        f"class App\n  send :include, Helpers\n{MAIN}end\n",
        f"class App\n  self.send(:include, Helpers)\n{MAIN}end\n",
        f"class App\n{MAIN}end\nApp.include(Helpers)\n",
        f"class App\n{MAIN}end\nApp.include Helpers\n",
        f"class App\n{MAIN}end\n::App.prepend(Helpers)\n",
        f"class App\n{MAIN}end\nApp.send(:include, Helpers)\n",
        f"class App\n{MAIN}end\nApp.__send__ :prepend, Helpers\n",
        f"class App\n{MAIN}end\nApp.public_send(:include,Helpers)\n",
        f"module Web\n  class App\n  {MAIN}  end\nend\nWeb::App.include(Helpers)\n",
    ],
)
def test_form_mixes_the_module_into_the_class(app):
    assert _edges(app) == _hit()


def test_a_later_outside_include_wins():
    app = f"class App\n  include Other\n{MAIN}end\nApp.include(Helpers)\n"
    assert _edges(app) == _hit()


@pytest.mark.parametrize(
    "app",
    [
        f"class App; end; include Helpers\nclass Zed\n{MAIN}end\n",
        f"class App; def x; include Helpers; end\n{MAIN}end\n",
        f"class App\n{MAIN}end\nThing.include(Helpers)\n",
        f"class App\n{MAIN}end\nWeb::App.include(Helpers)\n",
        f"class App\n{MAIN}end\nApp.include?(Helpers)\n",
        f"class App\n{MAIN}end\nApp.include Helpers.build\n",
        f"class App\n{MAIN}end\nApp.send(:extend, Helpers)\n",
        f"class App\n{MAIN}end\n# App.include(Helpers)\n",
        f"class App\n{MAIN}end\nDOC = <<~RUBY\nApp.include(Helpers)\ninclude Helpers\nRUBY\n",
    ],
)
def test_what_does_not_mix_in(app):
    assert _edges(app) == set()


@pytest.mark.parametrize("head", ["include Helpers\n", "include(Helpers)\n", "send :include, Helpers\n"])
def test_top_level_include_reaches_the_files_unowned_code(head):
    assert _edges(f"{head}def main\n  run()\nend\n") == _hit()
    assert _edges(f"{head}run()\n") == _hit("__global_context__")


def test_top_level_def_comes_before_the_included_module():
    app = "include Helpers\ndef run\n  2\nend\ndef main\n  run()\nend\n"
    assert _edges(app) == _hit(target="app.rb:run")


def test_top_level_include_is_not_the_classes():
    assert _edges(f"include Helpers\nclass App\n{MAIN}end\n") == set()


def test_crystal_top_level_include():
    assert _edges("include Helpers\ndef main\n  run()\nend\n", "crystal") == _hit(target="helpers.cr:run")


@pytest.mark.parametrize(
    "line",
    [
        "App.send(:include, Helpers)",
        "send :include, Helpers",
        "x.__send__(:prepend,Helpers)",
        "App.public_send(:extend, Helpers)",
        "App.prepend(Helpers)",
    ],
)
def test_the_import_is_drawn(line):
    found = LANGUAGE_DEFINITIONS["ruby"]["rules"]["_dependency_capture"].findall(line + "\n")
    assert ["Helpers"] == [group for match in found for group in match if group]


def test_long_statement_lines_scale_linearly():
    def run(n: int) -> None:
        code = "class App" + "; include A" * n + "\nend\n" + "App.include(B); " * n + "\n"
        StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")

    assert_scales_linearly(run, 500, 4000)
