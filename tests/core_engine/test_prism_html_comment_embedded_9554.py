"""#9554: a script/style tag inside a multi-line html `<!-- -->` comment is comment text."""

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _code(text: str) -> str:
    return Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(text, "html")["code_stream"]


@pytest.mark.parametrize(
    "inner", ["<script>HIDDEN()</script>", "<style>HIDDEN{}</style>", "<script src=x>\nHIDDEN()\n</script>"]
)
@pytest.mark.parametrize("prefix", ["", "<p>a</p>\n"])
def test_tag_inside_multiline_comment_stays_out_of_code(inner, prefix):
    code = _code(f"{prefix}<!--\n{inner}\n-->\n<p>live</p>\n")
    assert "HIDDEN" not in code
    assert "<p>live</p>" in code


def test_real_script_after_comment_still_partitions():
    code = _code("<!--\n<script>HIDDEN()</script>\n-->\n<script>\nvar live = 1;\n</script>\n")
    assert "HIDDEN" not in code
    assert "live = 1" in code


def test_comment_opener_inside_script_body_does_not_hide_later_script():
    code = _code("<script>\nvar a = '<!--';\n</script>\n<p>x</p>\n<script>\nvar live = 2;\n</script>\n-->\n")
    assert "live = 2" in code
