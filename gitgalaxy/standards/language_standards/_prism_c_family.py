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

        def _strip_single_line_comments_positional(self, text: str, lang_id: str) -> str:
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

    def _strip_assembly_block_comments(self, text: str) -> tuple[str, list[str]]:
        """Assembly's `/* */` pre-pass: `_strip_asm_block_comments` with a ONE-LINE string guard. An assembly string or
        char literal never spans lines, but the shared SHIELD_PATTERN's `'...'` branch does, so an apostrophe in prose
        (`; don't`, `! It loads 'setup'`, a gas `'c` constant) paired with a quote lines later and hid the real block
        comments in between: 20 `/*` openers reached the code stream on language-crucible v1.9.0 (`ape.S`
        `testb $1/*don't ignore*/,...`, `bios_clear_screen.S`, `boot_head.S`), 0 after."""
        lits: list[str] = []

        def _repl(m: "re.Match[str]") -> str:
            if m.group(1) is None:
                return m.group(0)
            lits.append(m.group(1).strip())
            return "\n" * m.group(1).count("\n")

        return _ASM_BLOCK.sub(_repl, text), lits

    def _asm_slash_comment_spans(self, text: str) -> list[tuple[int, int]]:
        """The `//` line comments of an assembly text, as (start, end-of-line) spans; [] for a NASM file.

        `//` is a comment in GAS on arm / aarch64 and in every `.S` file the C preprocessor runs over, but in NASM /
        YASM it is SIGNED DIVISION (`;` is NASM's comment). Prism sees no file name, so the dialect comes from the
        text (`_asm_dialect`). Measured on language-crucible v1.9.0 (228 assembly files, before this pass): 2,476 `//`
        outside strings reached the code stream, all in GAS files, 1,280 at a line start and 1,735 after whitespace
        following a complete statement (`.short 0x1000  // MZ: ...`); 0 after an operator or a comma; every `//` in a
        `.asm` file sits inside a `;` comment already. So, per line, outside a one-line string literal and before any
        `;` / `#` comment (the line stripper owns those):

        * GAS (any GAS directive or C-preprocessor line, so a mixed file too): `//` at a line start, or after
          whitespace when the text before it does not end in an operator or a comma (never between two operands);
        * NASM (NASM markers and no GAS marker): never;
        * unknown (no marker either way): only at a line start, where a division can not stand.
        """
        dialect = _asm_dialect(text)
        if dialect == "nasm":
            return []
        spans: list[tuple[int, int]] = []
        off = 0
        for line in text.split("\n"):
            if "//" in line:
                masked = _ASM_LINE_STRING.sub(lambda m: " " * len(m.group(0)), line)
                stop = min((k for k in (masked.find(";"), masked.find("#")) if k >= 0), default=len(masked))
                k = masked.find("//", 0, stop)
                while k >= 0:
                    before = masked[:k]
                    head = before.rstrip()
                    if not head or (
                        dialect == "gas" and before[-1:] in " \t" and head[-1] not in _ASM_OPERATOR_BEFORE_SLASH
                    ):
                        spans.append((off + k, off + len(line)))
                        break
                    k = masked.find("//", k + 2, stop)
            off += len(line) + 1
        return spans

    def _strip_asm_slash_comments(self, text: str) -> tuple[str, list[str]]:
        """Moves assembly `//` line comments (see `_asm_slash_comment_spans`) out of the code stream into the comment
        stream; runs after the `/* */` pre-pass, so a `//` inside a block comment is already gone."""
        spans = self._asm_slash_comment_spans(text)
        if not spans:
            return text, []
        out: list[str] = []
        lits: list[str] = []
        pos = 0
        for a, b in spans:
            out.append(text[pos:a])
            lits.append(text[a:b].strip())
            pos = b
        out.append(text[pos:])
        return "".join(out), lits

    def _positional_asm_comments(self, text: str) -> str:
        """Assembly's line-aligned comment stream: the `/* */` blocks and `//` comments the code-stream pre-passes move
        out, then the `;` / `#` comments the shared line_exclusive pass finds, merged per line."""
        lines_extra: dict[int, list[str]] = {}
        chars = list(text)

        def take(a: int, b: int) -> None:
            line_no = text.count("\n", 0, a)
            for piece in text[a:b].split("\n"):
                if piece.strip():
                    lines_extra.setdefault(line_no, []).append(piece.strip())
                line_no += 1
            for k in range(a, b):
                if chars[k] != "\n":
                    chars[k] = " "

        for m in _ASM_BLOCK.finditer(text):
            if m.group(1) is not None:
                take(m.start(1), m.end(1))
        blanked = "".join(chars)
        for a, b in self._asm_slash_comment_spans(blanked):
            take(a, b)
        base = self._strip_single_line_comments_positional("".join(chars), "assembly").split("\n")
        for line_no, parts in lines_extra.items():
            if line_no < len(base):
                base[line_no] = " ".join([*parts, base[line_no]]).strip()
        return "\n".join(base)


# A one-line string literal of an assembly line (`.ascii "a // b"`, nasm `'it''s'`); an unclosed gas `'c` is not one.
_ASM_LINE_STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
# a one-line string (passed through) or a `/* */` block comment (group 1)
_ASM_BLOCK = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(/\*.*?\*/)', re.DOTALL)
# what may end the text before a `//` that is then an OPERATOR position, not a comment (`a, // b`, `x + // y`)
_ASM_OPERATOR_BEFORE_SLASH = frozenset(",+-*/%(<>&|^~=[!")
_ASM_NASM_MARKER = re.compile(
    r"^[ \t]*(?:%(?:define|xdefine|assign|macro|imacro|include|ifn?def|if|rep|endmacro)\b"
    r"|\[?bits[ \t]+(?:16|32|64)\]?|(?:section|segment)[ \t]+\.?\w|(?:global|extern|cpu)[ \t]+\w"
    r"|org[ \t]+\S|\w+:?[ \t]+(?:res[bwdq]|times)\b)",
    re.M | re.I,
)
_ASM_GAS_MARKER = re.compile(
    r"^[ \t]*(?:\.(?:globl|global|section|text|data|bss|type|size|macro|include|ascii|asciz|string|byte|"
    r"word|long|quad|align|balign|p2align|code16|code32|code64|arch|syntax|cpu|equ|set|org|fill|space|"
    r"skip|short|int|hword)\b|#[ \t]*(?:include|define|if|ifdef|ifndef|endif)\b)",
    re.M | re.I,
)


def _asm_dialect(text: str) -> str:
    """'gas' when any GAS directive / C-preprocessor line is present (decisive: NASM has neither), 'nasm' when only NASM
    markers are, else 'unknown'."""
    if _ASM_GAS_MARKER.search(text):
        return "gas"
    if _ASM_NASM_MARKER.search(text):
        return "nasm"
    return "unknown"


def _c_family_quirks() -> dict[str, dict[str, Any]]:
    quirks: dict[str, dict[str, Any]] = {}
    for lang_id in sorted(CPP_LANG_IDS | SPLICE_LANG_IDS | HTML_LIKE_COMMENT_LANG_IDS | REGEX_LITERAL_LANG_IDS):
        quirks.setdefault(lang_id, {})["pattern"] = "_c_family_comment_pattern"
    for lang_id in sorted(HASHBANG_COMMENT_LANG_IDS):
        quirks.setdefault(lang_id, {})["header_comment"] = "_hashbang_comment"
    for lang_id in ("assembly", "hcl"):  # #9553: HCL `/* */` blocks
        quirks.setdefault(lang_id, {})["pre_strip"] = ("_strip_asm_block_comments",)
    # GAS `//` line comments (never in NASM, where `//` is signed division); the positional stream gets both kinds
    quirks["assembly"]["pre_strip"] = ("_strip_assembly_block_comments", "_strip_asm_slash_comments")
    quirks["assembly"]["positional"] = "_positional_asm_comments"
    return quirks


# Hook names per language id; `gitgalaxy.core.prism.LANGUAGE_QUIRKS` documents each hook.
C_FAMILY_QUIRKS: dict[str, dict[str, Any]] = _c_family_quirks()
