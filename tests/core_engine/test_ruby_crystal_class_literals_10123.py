"""Ruby / Crystal literal text declares nothing (#10123): a `class`, mixin or `def` written in a heredoc body,
string, `%` literal or regex makes no class record and no count, and a column-0 line of it ends no class body."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _ruby_module_text
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

LANGS = ("ruby", "crystal")
FAMILIES = ("func_start", "class_start", "args")


def _scan(lang, body):
    """A real class with `body` assigned ahead of its mixin and its one method."""
    code = f"class Host\n  x = {body}\n  include Real\n  def a(p, q)\n    real(1)\n  end\nend\n"
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")


def _shape(parsed):
    classes = {c["name"]: (c["inheritance"], c["method_count"]) for c in parsed["classes"]}
    counts = {f: parsed["equations"].get(f, 0) for f in FAMILIES}
    return classes, {f["name"] for f in parsed["functions"]}, counts


def _lines(pad):
    return "".join(f"{pad}{line}\n" for line in ("class Yy < Zz", "include Mm", "def zz(a, b)", "end", "end"))


# every literal holds the same declarations; the heredocs also at column 0, where they used to end the class
BOTH = {
    "heredoc_dash": f"<<-EOS\n{_lines('      ')}    EOS",
    "heredoc_dash_column0": f"<<-EOS\n{_lines('')}EOS",
    "heredoc_dash_single": f"<<-'EOS'\n{_lines('')}  EOS",
    "heredoc_two": f"[<<-ONE, <<-TWO]\n{_lines('')}ONE\n{_lines('')}TWO",
    "double_quoted": f'"one\n{_lines("")}two"',
    "backtick": f"`one\n{_lines('')}two`",
    "percent_w": f"%w[one\n{_lines('')}two]",
    "percent_i": f"%i[one\n{_lines('')}two]",
    "percent_paren": f"%(one\n{_lines('')}two)",
    "percent_q": f"%q{{one\n{_lines('')}two}}",
    "percent_upper_q": f"%Q|one\n{_lines('  ')}two|",
    "regex": "/class Yy < Zz|include Mm|def zz(a, b)/",
}
RUBY_ONLY = {
    "heredoc_tilde": f"<<~EOS\n{_lines('      ')}    EOS",
    "heredoc_tilde_single": f"<<~'TAG'\n{_lines('      ')}    TAG",
    "heredoc_tilde_column0": f'<<~"TAG"\n{_lines("")}TAG',
    "heredoc_bare": f"<<EOS\n{_lines('')}EOS",
    "single_quoted": f"'one\n{_lines('')}two'",
    "percent_r": f"%r{{one\n{_lines('')}two}}",
}
CASES = [(lang, k, v) for k, v in BOTH.items() for lang in LANGS] + [("ruby", k, v) for k, v in RUBY_ONLY.items()]


@pytest.mark.parametrize(("lang", "name", "body"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_literal_text_declares_nothing(lang, name, body):
    classes, functions, counts = _shape(_scan(lang, body))
    assert (classes, functions, counts) == _shape(_scan(lang, "1"))
    assert classes == {"Host": (["Real"], 1)}
    assert functions == {"a"}


@pytest.mark.parametrize("lang", LANGS)
def test_real_declarations_are_still_read(lang):
    """A `<<` shift, a division, a symbol argument and a hole hide none of the code after them."""
    code = (
        "class Host < Base\n"
        '  x = "a #{n <<B} b"\n'
        "  y = total / count\n"
        "  send(:include, Mm)\n"
        "  class Inner\n"
        "    def b(p)\n"
        '      "#{hole(p)}"\n'
        "    end\n"
        "  end\n"
        "end\n"
    )
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    classes = {c["name"]: c for c in parsed["classes"]}
    assert set(classes) == {"Host", "Inner"}
    assert classes["Host"]["inheritance"] == ["Mm", "Base"]
    assert classes["Inner"]["qualified_name"] == "Host::Inner"
    units = [f for f in parsed["functions"] if f["name"] != "__global_context__"]  # class-body calls, #11127
    assert [set(f["calls_out_to"]) for f in units] == [{"hole"}]
    assert parsed["equations"]["class_start"] == 2
    assert parsed["equations"]["func_start"] == 1


@pytest.mark.parametrize("lang", LANGS)
def test_linear(lang):
    def work(n):
        _scan(lang, "<<-EOS\n" + "class Yy\n" * n + "EOS")

    assert_scales_linearly(work, 500, 2000, what=f"{lang} heredoc class scan")


# #11127: a call outside every `def` belongs to the module unit
def _calls(code):
    units = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "app.rb")["functions"]
    return {c for u in units for c in u.get("calls_out_to") or []}


@pytest.mark.parametrize(
    "code",
    [
        "class App\n  assist(1)\n\n  def run\n    2\n  end\nend\n",
        "module App\n  assist 1\nend\n",
        "class App\n  LIMIT = assist(1)\nend\n",
    ],
)
def test_a_class_body_call_is_recorded(code: str) -> None:
    assert "assist" in _calls(code)


def test_a_computed_define_method_body_is_not_the_modules() -> None:
    code = "class App\n  define_method(name) do |x|\n    assist(x)\n  end\nend\n"
    assert "assist" not in _calls(code)
    assert "assist" not in _ruby_module_text(code)
    assert _ruby_module_text(code).count("\n") == code.count("\n")
