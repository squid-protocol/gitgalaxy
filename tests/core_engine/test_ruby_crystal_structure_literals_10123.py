"""Ruby / Crystal literal text is not read as structure (#10123): a `def` spelled in a heredoc body, multi-line string,
`%literal` or regex makes no function, and the real functions and calls around it are kept."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

LANGS = ("ruby", "crystal")


def _funcs(lang, body):
    code = f"class A\n  def a\n{body}    real(1)\n  end\n  def b\n  end\nend\n"
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: set(f["calls_out_to"]) for f in parsed["functions"]}


# each body spells a `def fake ... zz(1) ... end` only as literal text
BOTH = {
    "heredoc_dash": "    x = <<-EOS\n      def fake\n        zz(1)\n      end\n    EOS\n",
    "heredoc_dash_single": "    x = <<-'EOS'\n      def fake\n        zz(1)\n      end\n      EOS\n",
    "dq_multiline": '    x = "one\n def fake\n zz(1)\n end"\n',
    "percent_w": "    x = %w[a\n def fake\n zz(1)\n end ]\n",
    "regex": "    x = /def fake|zz(1)/\n",
}
RUBY_ONLY = {
    "heredoc_tilde_single": "    x = <<~'TAG'\n      def fake\n        zz(1)\n      end\n    TAG\n",
    "heredoc_dash_single_indented": "    x = <<-'TAG'\n      def fake\n        zz(1)\n      end\n      TAG\n",
}
CASES = [(lang, k, v) for k, v in BOTH.items() for lang in LANGS] + [("ruby", k, v) for k, v in RUBY_ONLY.items()]


@pytest.mark.parametrize(("lang", "name", "body"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_literal_text_makes_no_function(lang, name, body):
    funcs = _funcs(lang, body)
    assert set(funcs) == {"a", "b"}
    assert funcs["a"] == {"real"}


@pytest.mark.parametrize("lang", LANGS)
def test_interpolation_hole_stays_code(lang):
    funcs = _funcs(lang, '    x = "def fake #{hole(1)}"\n')
    assert set(funcs) == {"a", "b"}
    assert funcs["a"] == {"real", "hole"}


@pytest.mark.parametrize("lang", LANGS)
def test_linear(lang):
    def work(n):
        _funcs(lang, "    x = <<-EOS\n" + "      def fake\n" * n + "    EOS\n")

    assert_scales_linearly(work, 500, 2000, what=f"{lang} heredoc structure scan")
