# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Prism's C-family comment quirks (#7444): the C / C++ / Objective-C splice and literal shield, JavaScript and
TypeScript hashbang, Annex B and regex-literal comments, and the `/* */` pre-pass assembly and HCL borrow.

`CFamilyComments` is a mixin of `gitgalaxy.core.prism.Prism`; each language answers through `C_FAMILY_QUIRKS` (hook
name per language, resolved on the Prism instance), so a new C-family quirk edits this file, not prism.py. Never import
prism from here (prism imports this module).
"""

import re
from typing import TYPE_CHECKING, Any

# #1718: C++14 digit separators (`512'000`, `0xDE'AD'BE'EF`, `1'000.5`) put a
# bare `'` inside a numeric literal. The shared SHIELD_PATTERN's unbounded
# `'(?:\\.|[^'\\])*'` char branch read that separator as a char-literal opener
# and ran to the next unrelated `'` anywhere later in the file, hiding every
# real comment (prism) or every real brace (detector) in between. These
# fragments are shared by prism's C++ comment matrix and detector.py's C++
# brace-safe stream.
#
# CPP_LANG_IDS: the language ids whose code gets the C++-aware literal shield.
CPP_LANG_IDS: frozenset[str] = frozenset({"cpp"})
# SPLICE_LANG_IDS: the language ids whose `//` comment continues over a backslash-newline (C11 5.1.1.2 phase 2,
# C++ [lex.phases]); in Java / JS / Go a trailing backslash ends the comment as usual (#9434, #9439).
SPLICE_LANG_IDS: frozenset[str] = frozenset({"c", "cpp", "objectivec"})
# HASHBANG_COMMENT_LANG_IDS: a first-line `#!` is a comment (ES2023 HashbangComment; TypeScript accepts it) and
# leaves the code stream. HTML_LIKE_COMMENT_LANG_IDS: ECMA-262 Annex B.1.1 `<!--` and line-leading `-->` comments
# (script goal; TypeScript has none) (#9451).
HASHBANG_COMMENT_LANG_IDS: frozenset[str] = frozenset({"javascript", "typescript"})
HTML_LIKE_COMMENT_LANG_IDS: frozenset[str] = frozenset({"javascript"})
# REGEX_LITERAL_LANG_IDS: a regex literal (`/^https?:\/\//`) is a shield, so the `//` inside it is not a comment (#9452).
REGEX_LITERAL_LANG_IDS: frozenset[str] = frozenset({"javascript", "typescript"})
# A regex literal only where an operand is expected: after `( , = : [ ! & | ? { ;`, `return`, or at line start (a `/`
# after an identifier or `)` is division). The body starts with neither `/` nor `*` (that is a comment) and every
# alternative is disjoint, so the pattern is linear. Not capturing: it joins the shared shield inside group 1.
_REGEX_LITERAL_OPERAND_BEFORE = (
    "(?:(?<=[" + "(,=:\\[!&|?{;" + "])|(?<=[" + "(,=:\\[!&|?{;" + "][ \t])|(?<=\\breturn[ \t])|(?<![^\n]))"
)
REGEX_LITERAL_PATTERN = _REGEX_LITERAL_OPERAND_BEFORE + r"/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*"

# A pp-number that contains at least one digit separator. Only numbers that
# actually carry a separator are claimed (plain numbers need no shielding).
# The lookbehind keeps an encoding prefix's digit (`u8'a'`) or an identifier's
# trailing digit (`x1'...`) from starting a number. Every repetition is
# bounded and each position has exactly one way to match (`'` is excluded from
# the pre-separator class; `[eEpP][+-]` only wins when a sign follows), so it
# cannot backtrack catastrophically. A separator must be followed by a digit
# or letter -- a trailing `'` is never swallowed.
CPP_DIGIT_SEPARATED_NUMBER_PATTERN = (
    r"(?<![0-9A-Za-z_])\.?[0-9]"
    r"(?:[eEpP][+-]|[0-9A-Za-z_.]){0,63}"
    r"'[0-9A-Za-z_]"
    r"(?:[eEpP][+-]|'(?=[0-9A-Za-z_])|[0-9A-Za-z_.]){0,255}"
)

# A real C++ char literal: one line, short, escape-aware (`'a'`, `'\n'`,
# `'\''`, `'\x41'`, `'\U0001F600'`, multi-char `'abcd'`). Bounded to 16
# units so a stray `'` (e.g. `#error don't`) can no longer pair with a quote
# far away.
CPP_CHAR_LITERAL_PATTERN = r"'(?:\\.|[^'\\\n]){1,16}'"

# The C++ literal shield for prism's comment matrix: identical to the shared
# SHIELD_PATTERN's `"` and backtick branches, with the separator-bearing
# number tried BEFORE the (now bounded) char branch. Exactly one capturing
# group, so the literal shield stays group 1 in `<shield>|<comment>`.
CPP_LITERAL_MASK_PATTERN = (
    r'((?<!\\)"(?:\\.|[^"\\])*"|'
    + CPP_DIGIT_SEPARATED_NUMBER_PATTERN
    + r"|(?<!\\)"
    + CPP_CHAR_LITERAL_PATTERN
    + r"|(?<!\\)`(?:\\.|[^`\\])*`)"
)


class CFamilyComments:
    """C-family comment hooks of the Prism (see `C_FAMILY_QUIRKS`)."""

    if TYPE_CHECKING:
        LITERAL_MASK_PATTERN: str
        REGEX_MATRIX: dict[str, re.Pattern]

        def _compile_regex_matrix(
            self,
            literal_pattern: str | None = None,
            splice: bool = False,
            html_like: bool = False,
            regex_literal: bool = False,
        ) -> dict[str, re.Pattern]:
            """Defined on Prism."""

    def _compile_c_family_matrices(self) -> None:
        """Compiles the C-family comment matrices (called once from `Prism.__init__`)."""
        # #1718: C++ gets its own matrix whose literal shield understands digit
        # separators (see CPP_LITERAL_MASK_PATTERN). Selected only for a C++
        # segment in the generic `standard_block` family -- see
        # _generic_family_pattern. Every other language keeps REGEX_MATRIX.
        self.CPP_LITERAL_MASK_PATTERN = CPP_LITERAL_MASK_PATTERN
        self.CPP_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            literal_pattern=self.CPP_LITERAL_MASK_PATTERN
        )
        # #9451: javascript's matrix with the Annex B HTML-like comments.
        self.HTML_LIKE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            html_like=True, regex_literal=True
        )
        # #9452: typescript's matrix (no Annex B comments) with the regex-literal shield.
        self.REGEX_LITERAL_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(regex_literal=True)
        # #9434 / #9439: the same two matrices with a `//` comment that a backslash-newline continues.
        self.SPLICE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(splice=True)
        self.CPP_SPLICE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            literal_pattern=self.CPP_LITERAL_MASK_PATTERN, splice=True
        )

    def _c_family_comment_pattern(self, lang_id: str, family: str) -> re.Pattern | None:
        """The generic comment pattern for a C-family segment.

        #1718: a C++ `standard_block` segment uses CPP_REGEX_MATRIX, whose
        literal shield does not mistake a digit separator (`512'000`) for a
        char-literal opener. Everything else -- including C++ reconfigured
        into another family -- uses the shared REGEX_MATRIX unchanged.
        """
        if lang_id in HTML_LIKE_COMMENT_LANG_IDS and family == "standard_block":
            html_pattern = self.HTML_LIKE_REGEX_MATRIX.get(family)
            if html_pattern is not None:
                return html_pattern
        if lang_id in REGEX_LITERAL_LANG_IDS and family == "standard_block":
            regex_pattern = self.REGEX_LITERAL_MATRIX.get(family)
            if regex_pattern is not None:
                return regex_pattern
        splice = lang_id in SPLICE_LANG_IDS and family == "standard_block"
        if lang_id in CPP_LANG_IDS and family == "standard_block":
            cpp_pattern = (self.CPP_SPLICE_REGEX_MATRIX if splice else self.CPP_REGEX_MATRIX).get(family)
            if cpp_pattern is not None:
                return cpp_pattern
        return (self.SPLICE_REGEX_MATRIX if splice else self.REGEX_MATRIX).get(family)

    def _hashbang_comment(self, header: str) -> str:
        """#9451: a first-line `#!` is a comment (ES2023 HashbangComment) and leaves the code stream."""
        return header.strip()

    def _strip_asm_block_comments(self, text: str) -> tuple[str, list[str]]:
        """Strips C-style `/* ... */` block comments before assembly's own `line_exclusive`
        family (`;`/`#` line comments only, per its own docstring: "The language possesses no
        native multi-line block syntax") ever runs. Real gap, not theoretical: `.S` files are
        routed through the C preprocessor before assembling, so both GAS and NASM `.S`/`.asm`
        sources routinely carry genuine `/* */` blocks (BSD/FreeBSD kernel license headers, Emacs
        modelines, register-usage doc comments) that `line_exclusive` never recognized at all --
        confirmed real corpus false positives (`func_start` matching label-shaped text INSIDE an
        unstripped block comment): `Result:` (linux_1_0_kernel/drivers_FPU-emu_reg_u_div.S, a
        stack-layout doc comment) and `r9:`/`r10:`/`r11:` (freebsd_kernel_arch/amd64_amd64_
        kexec_tramp.S, a register-usage doc comment), 5 occurrences total across the corpus.

        Runs BEFORE `;`/`#` line-stripping, not after -- deliberately, confirmed by direct corpus
        measurement rather than assumed either way. 121 real `/* ... */` blocks in this same
        corpus contain a bare `;` or `#` (copyright-header prose, URLs, Emacs modelines like
        `/*-*- mode:unix-assembly; indent-tabs-mode:t; ... -*-*/`, and `/* #define ... */`-style
        commented-out-code notes) -- stripping line comments FIRST would truncate every one of
        those blocks at its first internal `;`/`#`, corrupting the search for the block's real
        closing `*/` (silently swallowing everything up to the next UNRELATED `*/` later in the
        file, or the whole rest of the file if none exists). The reverse direction was also
        checked and found clean: zero lines in this corpus have a `;`/`#` line comment containing
        an unclosed `/*` that could similarly mis-pair with a later real `*/`. Same shielded-
        alternation idiom as the generic REGEX_MATRIX stripper (LITERAL_MASK_PATTERN tried first
        so a `/*`-shaped byte sequence inside a real string literal, e.g. `.ascii "a /* b"`,
        passes through unharmed), same non-greedy-bounded-by-two-fixed-delimiters shape already
        accepted as ReDoS-safe for every "standard_block" C-family language's own `/\\*.*?\\*/`.
        """
        lits: list[str] = []
        pattern = re.compile(rf"{self.LITERAL_MASK_PATTERN}|(/\*.*?\*/)", re.DOTALL)

        def _repl(m: "re.Match[str]") -> str:
            if m.group(1) is not None:
                return m.group(0)
            comment = m.group(2)
            lits.append(comment.strip())
            return "\n" * comment.count("\n")

        return pattern.sub(_repl, text), lits


def _c_family_quirks() -> dict[str, dict[str, Any]]:
    quirks: dict[str, dict[str, Any]] = {}
    for lang_id in sorted(CPP_LANG_IDS | SPLICE_LANG_IDS | HTML_LIKE_COMMENT_LANG_IDS | REGEX_LITERAL_LANG_IDS):
        quirks.setdefault(lang_id, {})["pattern"] = "_c_family_comment_pattern"
    for lang_id in sorted(HASHBANG_COMMENT_LANG_IDS):
        quirks.setdefault(lang_id, {})["header_comment"] = "_hashbang_comment"
    for lang_id in ("assembly", "hcl"):  # #9553: HCL `/* */` blocks
        quirks.setdefault(lang_id, {})["pre_strip"] = ("_strip_asm_block_comments",)
    return quirks


# Hook names per language id; `gitgalaxy.core.prism.LANGUAGE_QUIRKS` documents each hook.
C_FAMILY_QUIRKS: dict[str, dict[str, Any]] = _c_family_quirks()
