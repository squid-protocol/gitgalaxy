"""#9444 / #9445: PHP text outside `<?php ... ?>` is output, and a comment on the line-1 opener line is a comment."""

from __future__ import annotations

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_CODE = 'Log::info("x");'


def _code(src: str) -> str:
    return _PRISM.split_streams(src, "php")["code_stream"]


@pytest.mark.parametrize(
    "src",
    [
        f"<p>{_CODE}</p>\n<?php $x = 1; ?>\n",
        f"<?php $x = 1; ?>\n<p>{_CODE}</p>\n",
        f"<?php $x = 1; ?>\n<p>{_CODE}</p>\n<?php $y = 2; ?>\n<i>{_CODE}</i>\n",
        f"<?= $x ?>\n<p>{_CODE}</p>\n",
        f"<?php // note ?>{_CODE}\n<?php $x = 1;\n",
        f"<?xml version='1.0'?>\n<p>{_CODE}</p>\n<?php $x = 1; ?>\n",
        f"<script>{_CODE}</script>\n<?php $x = 1; ?>\n",
    ],
    ids=["before", "after", "between-and-after", "short-echo", "line-comment-ends-at-close", "xml-decl", "script"],
)
def test_html_outside_tags_is_not_code(src: str):
    assert _CODE not in _code(src)


@pytest.mark.parametrize(
    "src",
    [
        f"<?php\n{_CODE}\n",
        f"<?php {_CODE}\n",
        f'<?php $s = "?>"; {_CODE}\n',
        f"<?php $s = '?>'; {_CODE}\n",
        f"<?php /* ?> */ {_CODE}\n",
        f"<?php $s = <<<EOT\n?>\nEOT;\n{_CODE}\n",
        f"<?php if ($a): ?>\n<b>x</b>\n<?php {_CODE} endif; ?>\n",
        f"<?php\n{_CODE}",  # no close tag
        _CODE + "\n",  # bare fragment: no open tag at all, nothing blanked
    ],
    ids=[
        "line2",
        "same-line",
        "close-in-dq",
        "close-in-sq",
        "close-in-block",
        "close-in-heredoc",
        "alt-syntax",
        "unclosed",
        "fragment",
    ],
)
def test_code_inside_tags_still_counts(src: str):
    assert _CODE in _code(src)


def test_line_numbers_are_preserved():
    src = f"<p>a</p>\n<p>b</p>\n<?php\n{_CODE}\n?>\n<p>c</p>\n"
    code = _code(src)
    assert code.count("\n") == src.count("\n")
    assert code.split("\n")[3].strip() == _CODE


def test_crlf_line_endings():
    code = _code(f"<p>x</p>\r\n<?php\r\n{_CODE}\r\n?>\r\n<p>{_CODE}</p>\r\n")
    assert code.count(_CODE) == 1


@pytest.mark.parametrize("comment", ["// {S}", "/* {S} */", "# {S}"])
def test_comment_on_the_opener_line_is_not_code(comment: str):
    assert _CODE not in _code("<?php " + comment.format(S=_CODE) + "\n$x = 1;\n")


def test_code_on_the_opener_line_still_counts():
    assert _CODE in _code(f"<?php {_CODE} // trailing\n")


def test_opener_attribute_and_shebang_unchanged():
    assert "#[Route" in _code('<?php #[Route("/a")]\nfunction f() {}\n')
    assert _CODE in _code(f"#!/usr/bin/env php\n<?php\n{_CODE}\n")


def test_positional_comment_stream_keeps_line_alignment():
    src = f"<p>x</p>\n<?php // c\n{_CODE}\n?>\n"
    pos = _PRISM.split_positional_comment_stream(src, "php")
    assert pos.count("\n") == src.count("\n")
    assert "c" in pos.split("\n")[1]
    assert _CODE not in pos
