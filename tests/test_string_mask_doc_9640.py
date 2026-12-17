"""`doc` is the one comment-stream family still exempt from string masking; this pins where it reads a string (#9640).

`string_evidence.STRING_MASK_EXEMPT_FAMILIES` keeps `doc` out of the default shield "until measured" (its comment surface also
carries python docstrings). Measured here with one marker per language: a doc tag (`@param x`) written inside a string literal, and
the same tag in a comment. The comment probe must count at least 1 wherever the tag is a doc marker. The string probe is pinned as a
stated set, so masking `doc` (or a rule change) shows up as a test failure naming the language, instead of a silent drift.

Languages whose `doc` rule has a bare `@param` arm over the code stream (the c family, php, scala, kotlin, groovy, typescript,
yacc, solidity, dart, apex) count the tag inside a string. Every other language counts 0 for this probe.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_string_mask_default import _hits
from test_string_mask_planned_debt_9640 import PROBES, T

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.string_evidence import STRING_MASK_EXEMPT_FAMILIES

TAG = "@param x"

# Stated: `doc` counts a `@param x` written inside a string literal (the bare tag arm runs over the code stream).
READS_STRING = frozenset("apex c cpp dart groovy kotlin objective-c php scala solidity typescript yacc".split())

# Stated: a `@param x` comment does not count for `doc` here, so the comment probe cannot discriminate. These languages
# document through another form (a block, a docstring, a `description` key, a label), not through `@param`.
OTHER_DOC_FORM = frozenset(
    (
        "abap agc_assembly cobol crystal csharp dockerfile elixir embedded_python erlang fsharp go hcl hlasm html java javascript julia "
        "livecode lua makefile nim ocaml perl pli powershell python r rexx rust swift yaml zig"
    ).split()
)


def _cases() -> list[str]:
    return [
        lang
        for lang in sorted(PROBES)
        if (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get("doc") is not None and lang not in OTHER_DOC_FORM
    ]


def test_doc_is_still_exempt_from_the_default_shield():
    # If this fails, `doc` was masked: drop READS_STRING and pin the string probe at 0 for every language.
    assert "doc" in STRING_MASK_EXEMPT_FAMILIES


@pytest.mark.parametrize("lang", _cases())
def test_a_doc_tag_in_a_comment_counts_and_the_string_case_is_the_stated_set(lang):
    string_src, comment_src = (s.replace(T, TAG) for s in PROBES[lang])
    assert _hits(lang, "doc", comment_src) >= 1
    string_hits = _hits(lang, "doc", string_src)
    if lang in READS_STRING:
        assert string_hits >= 1, f"{lang}: `doc` no longer reads a string; drop it from READS_STRING"
    else:
        assert string_hits == 0, (
            f"{lang}: `doc` now counts a `@param` inside a string; add it to READS_STRING or mask it"
        )


def test_the_stated_sets_name_real_languages_with_a_doc_rule():
    for lang in READS_STRING | OTHER_DOC_FORM:
        assert (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get("doc") is not None, lang
    assert not READS_STRING & OTHER_DOC_FORM
    assert READS_STRING <= set(_cases())


@pytest.mark.parametrize("lang", sorted(OTHER_DOC_FORM))
def test_the_other_form_languages_really_ignore_a_param_comment(lang):
    _, comment_src = (s.replace(T, TAG) for s in PROBES[lang])
    assert _hits(lang, "doc", comment_src) == 0, f"{lang}: `@param` now counts as doc; move it out of OTHER_DOC_FORM"
