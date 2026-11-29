"""#9451: JS/TS first-line hashbang and JS Annex B HTML-like comments leave the code stream."""

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _code(src: str, lang: str) -> str:
    return _PRISM.split_streams(src, lang)["code_stream"]


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
def test_hashbang_is_a_comment_and_keeps_line_numbers(lang):
    res = _PRISM.split_streams("#!/usr/bin/env node\nconst a = 1;\n", lang)
    assert res["code_stream"] == "\nconst a = 1;\n"
    assert "#!/usr/bin/env node" in res["comment_stream"]


def test_hashbang_stays_code_for_python():
    assert _code("#!/usr/bin/env python3\nx = 1\n", "python").startswith("#!/usr/bin/env python3")


def test_annex_b_html_like_comments_javascript():
    code = _code("a(); <!-- SNIP1\n  --> SNIP2\nb();\n", "javascript")
    assert "SNIP" not in code
    assert "a();" in code and "b();" in code


@pytest.mark.parametrize(
    "src",
    ['const s = "<!-- keep";\n', "const s = `<!-- keep`;\n", "while (x --> 0) { keep(); }\n"],
)
def test_annex_b_lookalikes_stay_code(src):
    code = _code(src, "javascript")
    assert "keep" in code or "x --> 0" in code


def test_typescript_has_no_annex_b_comments():
    assert "SNIP" in _code("a(); <!-- SNIP\n", "typescript")
