"""#9640: text inside a multi-line literal is not a comment in the positional (line-aligned) comment stream either.

The positional stream feeds the per-function comment hits and header-comment detection, so a `# TODO` inside a
heredoc or a multi-line string used to be charged to the enclosing function.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import _MULTILINE_LITERAL_LANGS, Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

# Every `NO` is inside a literal; every `YES` is a real comment.
_SAMPLES = {
    "shell": 'cat <<EOF\n# NO ${x}\n# NO\nEOF\na="x\n# NO"  # YES\n# YES\n',
    "ruby": 'a = <<~E\n  # NO #{x}\nE\nb = "x\n # NO"  # YES\nc = %w[a # NO]\n# YES\n',
    # a `run: |` body and a `RUN <<EOF` body are embedded programs: their `#` lines are comments, as in comment_stream
    "yaml": 'run: |\n  # YES\nb: "x\n  # NO"  # YES\n# YES\n',
    "perl": 'my $a = <<E;\n# NO\nE\nmy $b = "x\n# NO";  # YES\n# YES\n',
    "elixir": 'a = """\n# NO\n"""\nb = ~s(a # NO)\n# YES\n',
    "julia": 'a = """\n# NO\n""" # YES\n# YES\n',
    "r": 'a <- "x\n# NO"  # YES\n# YES\n',
    "erlang": 'a() -> "x\n% NO".  % YES\n% YES\n',
    "hcl": 'a = <<EOF\n# NO\n// NO\nEOF\nb = "x" # YES\n// YES\n',
    "crystal": 'a = <<-E\n # NO\n E\nb = "x\n # NO"  # YES\n# YES\n',
    "nim": 'a = """\n# NO\n"""\n# YES\n',
    "tcl": 'set a "x\n# NO"\n# YES\n',
    "nix": "a = ''\n  # NO\n''; # YES\n# YES\n",
    "dockerfile": "COPY <<EOF /x\n# NO\nEOF\nRUN <<EOF\n# YES\nEOF\n# YES\n",
}


def test_every_masked_language_has_a_sample():
    assert set(_SAMPLES) == set(_MULTILINE_LITERAL_LANGS)


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("lang", sorted(_SAMPLES))
def test_positional_stream_skips_literal_text(lang, newline):
    source = _SAMPLES[lang]
    positional = _PRISM.split_positional_comment_stream(source.replace("\n", newline), lang)
    assert "NO" not in positional

    source_lines = source.split("\n")
    lines = positional.split("\n")
    assert len(lines) == len(source_lines)
    for number, (src, got) in enumerate(zip(source_lines, lines, strict=True), start=1):
        assert ("YES" in got) == ("YES" in src), f"line {number}: {got!r}"

    # the line-aligned surface and the file-level comment surface hold the same comments
    comment_stream = _PRISM.split_streams(source, lang)["comment_stream"]
    assert [ln.strip() for ln in lines if ln.strip()] == [ln.strip() for ln in comment_stream.split("\n") if ln.strip()]


def test_a_todo_inside_a_heredoc_is_not_a_function_hit():
    source = "quiet() {\ncat <<EOF\n# TODO: not a comment\nEOF\n}\nloud() {\n  # TODO: real\n  :\n}\n"
    streams = _PRISM.split_streams(source, "shell")
    result = StructuralExtractor("shell", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"],
        comment_stream=streams["comment_stream"],
        raw_content=source,
        positional_comment_stream=_PRISM.split_positional_comment_stream(source, "shell"),
    )
    hits = {f["name"]: f["hit_vector"].get("planned_debt", 0) for f in result["functions"]}
    assert hits == {"quiet": 0, "loud": 1}
