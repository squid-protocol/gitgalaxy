"""`ownership` and `spec_exposure` do not read a string literal, in every string-masked language (#9640).

`test_string_mask_planned_debt_9640.py` pins the debt markers; this file pins the other two comment-stream families the
code-stream pass also runs (`ownership`: `@author x`, `Author: x`; `spec_exposure`: `[audit]`, `[SPEC-1]`). Every language in
`STRING_MASKED_LANGS` with the rule gets one string-literal probe (counts 0) and one comment probe (counts at least 1), so a
masking that blanks everything cannot pass. Languages that still read a quoted value are pinned as a stated set with the
reason, so a new one, or a fixed one, shows up here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_string_mask_default import _hits
from test_string_mask_planned_debt_9640 import PROBES, T

from gitgalaxy.standards import string_evidence as se
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

OWNER = "@author joe"
SPEC = "[audit]"

# `ownership` rules that anchor on a line start (`# Author: x`) cannot be probed with a same-line string: the string is a
# multi-line literal whose second line starts with the marker. language -> (string source, comment source)
OWNER_LINE_PROBES: dict[str, tuple[str, str]] = {
    "elixir": ('x = "\nAuthor: joe\n"\n', "# Author: joe\n"),
    "r": ('x <- "\nAuthor: joe\n"\n', "# Author: joe\n"),
    "julia": ('x = "\nAuthor: joe\n"\n', "# Author: joe\n"),
    "hcl": ('x = "\nAuthor: joe\n"\n', "# Author: joe\n"),
    # yaml ownership is the `author:` key itself (metadata), not a comment line
    "yaml": ('x: "a\n  author: joe"\n', "author: joe\n"),
    "jcl": ("//S1 EXEC PGM=X,PARM='Author: joe'\n", "//* Author: joe\n"),
    "html": ('<a title="Author: joe">x</a>\n', "<!-- Author: joe -->\n"),
    "agc_assembly": ("COUNT'EM\tCAF\tBIT13\n", "\t\tCAF\tBIT13\t# Author: joe\n"),
    "bms": ("  DFHMDF POS=(1,1),INITIAL='Author: joe'\n", "* Author: joe\n"),
    "csd": (" DEFINE FILE(A) GROUP(G) DESCRIPTION('Author: joe')\n", "* Author: joe\n"),
    "m4": ('echo "Author: joe"\n', "dnl Author: joe\n"),
    # COBOL has no multi-line literal; its `*>` inline comment carries `@author`.
    "cobol": ('       01 X PIC X(20) VALUE "@author joe".\n', "       01 X PIC X(20). *> @author joe\n"),
}
# The fortran `spec_exposure` rule takes only `[SPEC-n]` / `[AUDIT-x]`.
SPEC_OVERRIDE = {"agc_assembly": "GSOP", "fortran": "[SPEC-1]"}

# Stated: the shield does not apply, with why (`string_evidence.READS_STRINGS_RULES` holds the perl one).
READS_STRINGS = {
    ("perl", "ownership"): "the `=head1 AUTHOR` pod block is where perl authorship lives; the shield blanks pod",
    (
        "tcl",
        "spec_exposure",
    ): "`[spec]` in a tcl quoted word is command substitution (code), and a braced word is code or data",
}

# Languages outside STRING_MASKED_LANGS that still read a quoted value (no verified literal shield yet).
UNMASKED_GAPS = frozenset({"clist", "easytrieve"})


def _probe(family: str, lang: str) -> tuple[str, str]:
    if family == "ownership" and lang in OWNER_LINE_PROBES:
        return OWNER_LINE_PROBES[lang]
    string_src, comment_src = PROBES[lang]
    marker = OWNER if family == "ownership" else SPEC_OVERRIDE.get(lang, SPEC)
    return string_src.replace(T, marker), comment_src.replace(T, marker)


def _cases() -> list[tuple[str, str]]:
    return [
        (family, lang)
        for family in ("ownership", "spec_exposure")
        for lang in sorted(PROBES)
        if (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get(family) is not None
    ]


@pytest.mark.parametrize(("family", "lang"), _cases())
def test_a_marker_in_a_string_is_not_a_hit_but_one_in_a_comment_is(family, lang):
    string_src, comment_src = _probe(family, lang)
    string_hits = _hits(lang, family, string_src)
    if (lang, family) in READS_STRINGS:
        assert string_hits >= 1, f"{lang}::{family} now masks strings: drop its READS_STRINGS entry"
    else:
        assert string_hits == 0
    assert _hits(lang, family, comment_src) >= 1


def test_every_masked_language_with_a_rule_has_a_probe():
    for family in ("ownership", "spec_exposure"):
        masked = {
            lang
            for lang in se.STRING_MASKED_LANGS
            if lang in LANGUAGE_DEFINITIONS and (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get(family) is not None
        }
        assert masked - set(PROBES) == set()
    assert {k[0] for k in READS_STRINGS} <= set(PROBES)


@pytest.mark.parametrize("family", ["ownership", "spec_exposure"])
def test_the_unmasked_languages_with_the_rule_are_the_known_gaps(family):
    unmasked = {
        lang
        for lang, d in LANGUAGE_DEFINITIONS.items()
        if lang not in se.STRING_MASKED_LANGS and (d.get("rules") or {}).get(family) is not None
    }
    assert unmasked == UNMASKED_GAPS
