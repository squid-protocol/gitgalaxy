# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
import logging
import re
from typing import Any, TypedDict

from gitgalaxy.core.cobol_source_format import blank_identification_area, blank_sequence_area, line_formats
from gitgalaxy.standards.language_standards import COMPILED_HANDSHAKE_REGISTRY, LENS_CONFIG, PRISM_CONFIG

# ==============================================================================
# GitGalaxy Phase 2: Payload & Surface Splitter (The Prism)
# Strategy Protocol: Safe Delimiter Extraction & Format Bypasses
# ==============================================================================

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


# #4392: `SOURCE-COMPUTER. ... WITH DEBUGGING MODE` turns column-7 `D` lines into code.
_DEBUGGING_MODE = re.compile(r"(?<![\w-])DEBUGGING[ \t\n]+MODE(?![\w-])", re.I)


def extract_mitigations(content: str) -> list[str]:
    """The rule names of a file's inline `galaxyscope:ignore` directives. A delta scan calls this for unchanged files
    too: the directives are not stored in a baseline, and their risk is recomputed."""
    return [m.group(1).lower() for m in re.finditer(r"galaxyscope:ignore\s+([a-zA-Z0-9_-]+)", content, re.IGNORECASE)]


NESTED_FAMILIES = (
    "recursive_block",
    "recursive_block_haskell",
    "recursive_block_lisp",
    "recursive_block_rexx",
    "recursive_block_ml",
)


class PrismResult(TypedDict):
    """
    The dual-output of the Prism.

    Attributes:
        code_stream (str): The executable payload.
        comment_stream (str): The documentation surface.
        coding_loc (int): Lines of code (non-empty, non-comment).
        doc_loc (int): Lines of comments/documentation.
        mitigations (List[str]): Extracted inline suppressions.
    """

    code_stream: str
    comment_stream: str
    coding_loc: int
    doc_loc: int
    mitigations: list[str]


class PrismError(Exception):
    """Exception raised for structural failures during the lexical scan."""

    pass


class Prism:
    """
    GitGalaxy Phase 2: The Prism (Payload & Surface Splitter)

    PURPOSE: Just as a physical prism splits a unified beam of light into distinct
    spectrums, this class performs high-speed structural scanning to separate a unified
    file into a pure executable payload and documentation surface while preserving string literals.

    DEFENSIVE ARCHITECTURE (Why Regex over AST?):
    Standard Abstract Syntax Trees (ASTs) are brittle, language-specific, and require
    compilable code. To achieve polyglot velocity and prioritize functional intent across
    50+ languages, the Prism utilizes highly bounded, ReDoS-proof regular expressions.

    PIPELINE RULES:
    1. Format Bypass: Respects 'undeterminable' files by passing them untouched to prevent pipeline stalls.
    2. Dynamic Regex Matrix: Pre-compiles standard comment rules at runtime based on the JSON configuration.
    3. O(1) String Literal Masking: Temporarily masks string literals to prevent the scanner from
       accidentally mutating URLs or string contents that mimic comment delimiters.
    4. Polyglot Delegation: Defers embedded language-mixing resolution to the primary Detector.
    """

    def __init__(
        self,
        comment_definitions: dict[str, Any],
        language_definitions: dict[str, Any],
        parent_logger: logging.Logger | None = None,
    ):
        """Initializes the Prism and pre-compiles the regex matrix."""

        # --- TELEMETRY SYNC ---
        if parent_logger:
            self.logger = parent_logger.getChild("prism")
            self.logger.setLevel(parent_logger.level)
        else:
            self.logger = logging.getLogger("prism")
            self.logger.setLevel(logging.INFO)

        # #386: was "mechanical_families", a key nothing ever wrote (see #378's
        # dead key audit finding) -- the real key in LEXICAL_FAMILY_HEURISTICS
        # (gitgalaxy_config.py) is "lexical_families". This alone was only half
        # the bug: the family NAMES used below and in _compile_regex_matrix()
        # also didn't match the real per-language "lexical_family" values
        # (standard_block/line_exclusive/recursive_block/positional_anchored),
        # so comment stripping never actually ran for ANY language even before
        # this fix -- see the family-name renames below and in
        # _compile_regex_matrix().
        self.lexical_families = comment_definitions.get("lexical_families", {})
        self.languages = language_definitions

        self.logger.debug("Initializing Prism and warming up regex matrix...")

        # --- TIER 1: STRING LITERAL MASKING ---
        # Defends against catastrophic backtracking and logic erosion inside strings
        self.LITERAL_MASK_PATTERN = PRISM_CONFIG.get("SHIELD_PATTERN", "")

        # #2419: LiveCode (`multi_style_live`) string literals have NO backslash
        # escapes -- `\` is an ordinary character, and `"` is the only string
        # delimiter (`'` and backtick are not string delimiters in either
        # dialect). The shared SHIELD_PATTERN's C-style, escape-aware,
        # newline-unbounded `"(?:\\.|[^"\\])*"` misreads `"\"` (a real one-char
        # LiveCode string containing a backslash, e.g. `replace quote with "\" &
        # quote`) as an escaped-quote-opening a string that runs -- under
        # `re.S` -- to the next `"` many lines away, desynchronizing every
        # subsequent quote pair and eventually exposing a `/*` inside a later
        # string literal as a bogus block-comment opener (confirmed:
        # revsaveasandroidstandalone.livecodescript, `filter ... with
        # "Android/*"`, swallowed ~17 handlers). Single-line, no-escape.
        self.MULTI_STYLE_LIVE_LITERAL_MASK_PATTERN = r'("[^"\r\n]*")'

        # #259: ABAP's `"` is a comment delimiter, never a string quote -- ABAP
        # string literals are `'...'` and string templates use backtick. Masking
        # with the shared SHIELD_PATTERN's `"..."` branch in _strip_positional_
        # comments would swallow an ABAP comment that happens to contain an inner
        # `"..."` pair as if it were a live literal, so ABAP's positional stripper
        # masks single-quote / backtick literals only.
        self.ABAP_LITERAL_MASK_PATTERN = r"((?<!\\)'(?:\\.|[^'\\])*'|(?<!\\)`(?:\\.|[^`\\])*`)"

        # #1271: detects a quote that opens but never closes before end-of-
        # line -- a backslash-newline-continued literal (legal in both Ruby
        # and Python) -- so _strip_single_line_comments can carry that
        # open-quote state to the next line instead of treating the
        # continuation as fresh code (see that method's docstring for the
        # full failure shape this closes).
        #
        # Deliberately just a bare character class, not an escape-aware
        # "opens but doesn't close" pattern: CodeQL flagged an earlier
        # `(?:\\.|(?!\1).)*$`-shaped version for exponential backtracking
        # (`.` in the second alternative doesn't exclude the backslash, so a
        # run of `\x` pairs partitions ambiguously between "one \\. escape"
        # vs "two separate chars" -- confirmed: a 26-char adversarial
        # payload alone took >8s), and a follow-up fix that excluded the
        # backslash from that alternative (matching SHIELD_PATTERN's own
        # `(?:\\.|[^"\\])*"` idiom) closed the ReDoS hole but silently broke
        # the one case that actually matters here -- a line ending in a bare
        # trailing backslash (real line continuation, e.g. Ruby's
        # `"...text \`) has no partner character for `\\.` to pair with and
        # isn't matchable by an alternative that excludes bare backslashes
        # either, so the whole match failed exactly for the payloads this
        # existed to catch. This class is simpler AND correct: by the time
        # `_mask_line_literals` hands back `code_part`, every COMPLETE
        # quoted literal on the line has already been consumed into a
        # `__MASK_N__` placeholder -- any raw quote character still present
        # is, by construction, not part of any complete pair, so it doesn't
        # need its own escape-parsing to prove that; finding its position is
        # enough to know a literal opened here and never closed on this
        # line. A trivial single-char-class search can't backtrack at all.
        self.UNTERMINATED_QUOTE_TAIL_PATTERN = re.compile(r"[\"'`]")
        self.CARRY_QUOTE_CLOSE_PATTERNS: dict[str, re.Pattern] = {
            q: re.compile(rf"(?:\\.|[^{re.escape(q)}\\])*{re.escape(q)}") for q in ('"', "'", "`")
        }

        # --- TIER 2: REGEX PRE-COMPILATION ---
        self.REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix()
        # #1718: C++ gets its own matrix whose literal shield understands digit
        # separators (see CPP_LITERAL_MASK_PATTERN). Selected only for a C++
        # segment in the generic `standard_block` family -- see
        # _generic_family_pattern. Every other language keeps REGEX_MATRIX.
        self.CPP_LITERAL_MASK_PATTERN = CPP_LITERAL_MASK_PATTERN
        # #9443: PHP also has `#` line comments (`#[` is an attribute, not one).
        self.PHP_COMMENT_PATTERN = re.compile(
            rf"{self.LITERAL_MASK_PATTERN}|(//[^\n]*|#(?!\[)[^\n]*|/\*.*?\*/)", re.S | re.M
        )
        self.CPP_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            literal_pattern=self.CPP_LITERAL_MASK_PATTERN
        )
        # #9451: javascript's matrix with the Annex B HTML-like comments.
        self.HTML_LIKE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            html_like=True, regex_literal=True
        )
        # #9452: typescript's matrix (no Annex B comments) with the regex-literal shield.
        self.REGEX_LITERAL_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(regex_literal=True)
        # #9449: Lua's leveled long comments (`--[=[ ... ]=]`, any level) close only on the
        # same level, which the shared `multi_style_dash` fixed delimiters cannot express.
        # Same group contract as REGEX_MATRIX (group 1 shield, group 2 comment); selected in
        # `_generic_family_pattern`, so the code and positional comment streams agree.
        self.LUA_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_lua_matrix()
        # #9434 / #9439: the same two matrices with a `//` comment that a backslash-newline continues.
        self.SPLICE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(splice=True)
        self.CPP_SPLICE_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix(
            literal_pattern=self.CPP_LITERAL_MASK_PATTERN, splice=True
        )

        # #697: _strip_single_line_comments() used to hardcode `#|--|;|//`
        # regardless of what a given family's real delimiters are. #1193:
        # a single shared pattern for the whole "line_exclusive" family was
        # its own bug -- `;`/`%` are only real delimiters for a couple of
        # the ~20 member languages, so they falsely truncated ordinary code
        # (`100 % 7`, CLI `--` args) for the rest. Precompile one pattern
        # PER LANGUAGE instead, keyed off each language's own real delimiter
        # set (gitgalaxy_config.py's "language_delimiters"), same pattern as
        # REGEX_MATRIX.
        self.SINGLE_LINE_DELIMITER_PATTERNS: dict[str, re.Pattern] = self._compile_single_line_delimiter_patterns()

        # Phase 6.1 Handshake Registry (Synchronized securely via Language Standards)
        # #2848: this used to compile LENS_CONFIG's patterns here with `re.I`
        # alone, while detector.py's copy used `re.I | re.M`. Every trigger is
        # `^`-anchored, so without re.M this partitioner only fired on a file
        # whose very FIRST byte opened the block -- a mid-file `<script>` (the
        # normal case) never formed an embedded segment, and html's `<!-- -->`
        # comment rules ran over the JavaScript body. Both copies now share the
        # one compiled registry that lives beside the patterns.
        # #2549's `open_delimiter` (host-syntax opening tag; None for a
        # paired-bracket handshake, whose bracket _find_balanced_end must keep
        # inside the embedded segment) rides along on the shared entries.
        self.EMBEDDED_TRIGGERS = COMPILED_HANDSHAKE_REGISTRY

        # Performance Constants
        self.EMBEDDED_LOOKAHEAD_LIMIT = LENS_CONFIG.get("THRESHOLDS", {}).get("HANDSHAKE_LOOKAHEAD_LIMIT", 50000)
        self.NESTED_PEEL_LIMIT = PRISM_CONFIG.get("THRESHOLDS", {}).get("NESTED_PEEL_LIMIT", 500)
        self.POSITIONAL_ANCHORS = PRISM_CONFIG.get("POSITIONAL_ANCHORS", {"*", "C", "c", "/", "!"})

        # Hardened Language Specific Extractors
        self.PYTHON_DOC_PATTERN = re.compile(PRISM_CONFIG.get("PYTHON_DOC_PATTERN", ""), re.M)
        self.PHP_HEREDOC_PATTERN = re.compile(PRISM_CONFIG.get("PHP_HEREDOC_PATTERN", ""), re.M)

        # #2610: JCL's `//*` comment is a whole-line positional prefix that the
        # line_exclusive delimiter stripper can't express (every JCL *statement*
        # also starts with `//`, so a bare `//` delimiter would comment out the
        # entire language -- which is why gitgalaxy_config.py's per-language
        # delimiter list for jcl is deliberately empty). Matched per-line in
        # _strip_jcl_comments instead. The negative lookahead keeps the ten
        # JES3 control statements (`//*MAIN`, `//*FORMAT`, ...) in the code
        # stream: they share the `//*` prefix but are real statements, not
        # comments. Deliberately case-SENSITIVE -- JES3 verbs are only valid
        # uppercase, while a lowercase `//*main story...` prose comment must
        # still strip.
        self.JCL_COMMENT_LINE_PATTERN = re.compile(
            r"^//\*(?!(?:MAIN|FORMAT|NET|DATASET|ENDDATASET|PROCESS|ENDPROCESS|OPERATOR|PAUSE|ROUTE)\b)"
        )

        self.logger.info(f"Structural Scanner Online | Calibrated {len(self.REGEX_MATRIX)} syntax rules.")

    def split_streams(self, content: str, primary_lang: str) -> PrismResult:
        """Decouples the file into mutually exclusive components (Executable Payload vs Documentation Surface)."""
        if not content:
            self.logger.debug("Structural Scan skipped: Empty content buffer.")
            return {
                "code_stream": "",
                "comment_stream": "",
                "coding_loc": 0,
                "doc_loc": 0,
                "mitigations": [],
            }

        # ---> INLINE SUPPRESSION EXTRACTION <---
        mitigations = extract_mitigations(content)
        self.logger.debug(f"Extracted inline suppressions: {mitigations}")

        # --- THE UNPARSABLE BYPASS (Spec 2.3.4.A.1) ---
        if primary_lang in ("undeterminable", "unknown"):
            self.logger.debug(f"Unparsable Bypass: '{primary_lang}' signal routed to Executable Logic intact.")
            coding_loc = len([l for l in content.split("\n") if l.strip()])
            return {
                "code_stream": content,
                "comment_stream": "",
                "coding_loc": coding_loc,
                "doc_loc": 0,
                "mitigations": mitigations,
            }

        # --- THE PROSE BYPASS ---
        # Simply add "xml" to the tuple!
        if primary_lang in ("markdown", "plaintext", "xml"):
            self.logger.debug(f"Prose Bypass: '{primary_lang}' signal routed to Documentation intact.")
            doc_loc = len([l for l in content.split("\n") if l.strip()])
            return {
                "code_stream": "",
                "comment_stream": content,
                "coding_loc": 0,
                "doc_loc": doc_loc,
                "mitigations": mitigations,
            }

        if primary_lang == "php":
            content = self._blank_php_inline_html(content)  # #9444

        # 1. METADATA GUARD
        header, body = self._guard_metadata_signal(content, primary_lang)
        hashbang_comment = ""
        if header.startswith("#!") and primary_lang in HASHBANG_COMMENT_LANG_IDS:
            hashbang_comment, header = header.strip(), "\n"

        # 2. STATE INITIALIZATION
        code_parts: list[str] = []
        comment_parts: list[str] = [hashbang_comment] if hashbang_comment else []

        # #9462: a shell `#!` line is a `#` comment (POSIX 2.3), so it belongs to the comment
        # surface; kept in the code stream, a keyword on it (`#!/bin/sh set -e`) counted.
        if primary_lang == "shell" and header.startswith("#!"):
            comment_parts.append(header.rstrip("\n"))
            header = "\n"  # a blank line keeps every later line number aligned with the file

        try:
            # 3. THE SLIDING LOOP (Phase 6)
            # We partition the file so embedded languages get their native comment rules applied.
            segments = self._partition_embedded_languages(body, primary_lang)

            if len(segments) > 1:
                self.logger.info(
                    f"Multi-language file detected in [{primary_lang}]. - Engaging dynamic syntax rule swap across {len(segments)} distinct file sections."
                )

            for lang_id, segment_text in segments:
                # #386: default fallback renamed to match the real taxonomy
                # ("standard_block" is what "c_style_comment" always meant here).
                family = self.languages.get(lang_id, {}).get("lexical_family", "standard_block")
                self.logger.debug(f"Scanning segment [{lang_id}] using syntax family '{family}'...")

                # Strip comments from the segment
                seg_code, seg_comments = self._strip_segment_comments(segment_text, lang_id, family)

                code_parts.append(seg_code)
                comment_parts.append(seg_comments)

            # 4. OUTPUT SYNTHESIS
            final_code = header + "".join(code_parts)
            final_comments = "\n".join(comment_parts).strip()

            # --- THE FIX: Prevent the "Inline Comment Double-Dip" ---
            # 1. Count the total non-blank lines in the original un-split file
            # #4300: a fixed-format COBOL line that holds nothing but its sequence / identification
            # fields (`003100`, `003100 ... IC4014.2`) is a blank line: neither code (the code
            # stream blanks those fields) nor documentation.
            active_text = content
            if primary_lang == "cobol":
                formats = line_formats(content)
                active_text = blank_sequence_area(blank_identification_area(content, formats), formats)
            total_active_lines = len([l for l in active_text.split("\n") if l.strip()])

            # 2. Count the pure coding lines
            coding_loc = len([l for l in final_code.split("\n") if l.strip()])

            # 3. Derive the documentation lines by subtracting code from the active total.
            # This forces mutual exclusivity: if a line has code and a comment, it counts as Code.
            doc_loc = max(0, total_active_lines - coding_loc)

            self.logger.debug(f"Structural Scan Complete: {coding_loc} Executable LOC | {doc_loc} Documentation LOC.")

            return {
                "code_stream": final_code,
                "comment_stream": final_comments,
                "coding_loc": coding_loc,
                "doc_loc": doc_loc,
                "mitigations": mitigations,
            }

        except Exception as e:
            self.logger.error(
                f"Catastrophic structural failure during structural scan: {e}",
                exc_info=True,
            )
            raise PrismError(f"Prism failure: {e}") from e

    def split_positional_comment_stream(self, content: str, primary_lang: str) -> str:
        """#2908 Phase 2: a line-number-aligned comment surface.

        `split_streams` above builds `comment_stream` by joining every
        segment's stripped comments into one blob (`"\\n".join(comment_parts)`
        at its own return) -- correct for the counting rules
        (`comment_analysis`) that only ever need a total, but useless for a
        POSITIONAL test: which line does a `doc`-rule match end on, in the
        original file? docs/risk_documentation_contract.md D3's
        `is_documented` needs exactly that.

        This mirrors `split_streams`'s own construction of `code_stream`
        (comments blanked to newlines-only, so code keeps its original line
        numbers) with the roles swapped: CODE is blanked (newlines
        preserved, so line numbers still match the original file) and
        COMMENTS are kept verbatim at their original position. detector.py's
        `splice()` then runs the language's own `doc` pattern's `finditer`
        over this stream and anchors each match's END line against a unit's
        header window.

        Only the families exercised by #2908 Phase 2's own contract tests
        are positionally supported today: the generic REGEX_MATRIX families
        (standard_block and siblings), `line_exclusive`, and
        `positional_anchored`/`positional_abap`. Every other family
        (recursive_block's three variants) contributes a blank,
        newline-preserving stretch -- safe by construction: it reads as "no
        positional doc match on this language" rather than raising, and
        those languages fall through to whatever `is_documented` fallback
        applies to them (none, today, outside the docstring-position
        family). Python/embedded_python/ruby's own docstring-stripping
        pre-pass (`_strip_python_docstrings`, run by `split_streams` BEFORE
        family routing) is deliberately NOT mirrored here: a real docstring
        is a string literal in `code_stream`, not a comment, so it can never
        appear in a comment-positional stream either way -- see D3's
        decided fallback in detector.py's `_has_below_position_doc_text`.
        """
        if not content:
            return ""
        if primary_lang in ("undeterminable", "unknown", "markdown", "plaintext", "xml"):
            return ""

        try:
            if primary_lang == "php":
                content = self._blank_php_inline_html(content)  # #9444
            header, body = self._guard_metadata_signal(content, primary_lang)
            out_parts = [self._blank_preserve_newlines(header)]

            segments = self._partition_embedded_languages(body, primary_lang)
            for lang_id, segment_text in segments:
                family = self.languages.get(lang_id, {}).get("lexical_family", "standard_block")
                out_parts.append(self._positional_comment_segment(segment_text, lang_id, family))

            return "".join(out_parts)
        except Exception as e:
            self.logger.error(f"Positional comment stream failure: {e}", exc_info=True)
            return self._blank_preserve_newlines(content)

    @staticmethod
    def _blank_preserve_newlines(text: str) -> str:
        """Collapses every run of non-newline characters to nothing, keeping
        every `\\n` exactly where it was -- so the result has the identical
        line count (and identical byte offset of each newline) as `text`,
        with none of its non-newline content. Used to blank CODE out of the
        positional comment stream while keeping line numbers aligned."""
        return re.sub(r"[^\n]+", "", text)

    def _positional_comment_segment(self, text: str, lang_id: str, family: str) -> str:
        """Per-segment dispatcher for `split_positional_comment_stream`, the
        positional-and-role-swapped sibling of `_strip_segment_comments`."""
        if family in ("positional_anchored", "positional_abap"):
            # `_strip_positional_comments` already returns one entry per
            # input line (blank for a code-only line, comment text --
            # possibly the whole line -- for a comment one), joined with
            # "\n": already exactly the positional shape this needs, with
            # zero new code required. Existing method, called read-only.
            _, positional_comments = self._strip_positional_comments(
                text,
                abap_mode=(family == "positional_abap"),
                cobol_mode=(lang_id == "cobol"),
                # #2503: hlasm is the same syntax bms's mode was built for
                # (bms IS HLASM macro source) -- '*'/'.*' column-1 comments,
                # no column-7 check, no inline split.
                bms_mode=(lang_id in ("bms", "hlasm", "easytrieve")),  # #9304
            )
            return positional_comments

        if family in NESTED_FAMILIES:
            # #2908 Phase 2 follow-up: rust/scala/swift (recursive_block),
            # haskell (recursive_block_haskell), scheme
            # (recursive_block_lisp) and rexx (recursive_block_rexx, #2504)
            # -- see _positional_nested_comments.
            return self._positional_nested_comments(text, family)

        if lang_id == "ruby":
            return self._positional_ruby_comments(text)

        if lang_id == "perl":
            # perl is nominally "line_exclusive" (`#` line comments), but its
            # own doc convention is POD (`=pod`/`=head1`/... to `=cut`), which
            # line_exclusive's stripper has never covered at all (see
            # perl.py's own "Known remaining gap, not fixed here" note) --
            # see _positional_perl_comments.
            return self._positional_perl_comments(text)

        if lang_id == "jcl":
            # jcl has no `doc` rule, but the stream also feeds the function-grain
            # comment rules (ownership/debt/dead_code) and header-comment
            # detection, so its `//*` comment statements must be positioned.
            # Same partition as _strip_jcl_comments: a whole physical line,
            # JES3 control verbs excluded.
            return self._positional_jcl_comments(text)

        if family == "line_exclusive":
            return self._strip_single_line_comments_positional(text, lang_id)

        # Generic REGEX_MATRIX families (standard_block and siblings) --
        # same pattern selection `_strip_segment_comments` uses for its own
        # generic branch.
        pattern = self._generic_family_pattern(lang_id, family)
        if not pattern:
            return self._blank_preserve_newlines(text)
        return self._positional_generic_strip(text, pattern)

    def _positional_generic_strip(self, text: str, pattern: "re.Pattern") -> str:
        """Positional sibling of `_strip_segment_comments`'s generic
        REGEX_MATRIX branch. That branch's `strip_callback` blanks a
        matched comment (group 2) to newlines-only and passes a matched
        literal shield (group 1) through unharmed, building `code_stream`.
        This builds the inverse: every character of `text` is accounted for
        exactly once, either blanked-preserving-newlines (real code, and
        literal-shield spans, which are code/strings, not comments) or kept
        verbatim (a real comment match) -- so the result has the identical
        newline count and position as `text`, and line N here corresponds to
        line N of the original segment.
        """
        out = []
        pos = 0
        for m in pattern.finditer(text):
            out.append(self._blank_preserve_newlines(text[pos : m.start()]))
            if m.group(2) is not None:
                out.append(m.group(0))
            else:
                out.append(self._blank_preserve_newlines(m.group(0)))
            pos = m.end()
        out.append(self._blank_preserve_newlines(text[pos:]))
        return "".join(out)

    def _strip_single_line_comments_positional(self, text: str, lang_id: str) -> str:
        """Positional sibling of `_strip_single_line_comments`: same
        per-line masking and carry-quote discipline, but returns ONE entry
        per input line (blank for a line with no comment) instead of
        compacting to just the lines that had one -- `_strip_single_line_
        comments`'s own `comments` list only grows `if comment_part is not
        None`, so its `"\\n".join(comments)` has no line correspondence at
        all, exactly the problem `split_positional_comment_stream` exists to
        avoid.

        #2908 Phase 2 follow-up: perl's `#`-comment detection now carries the
        same bare-regex/quote-like-operator masking `_mask_perl_line` (a
        closure private to `_strip_single_line_comments`) applies -- a
        duplicated, positional-safe copy of that same logic, gated the same
        way (`lang_id == "perl"`). Without it, a `/`- or `{...}`-delimited
        regex/quote-like operator (`m/foo#bar/`, `s{foo#bar}{baz}`, a bare
        `/pattern#here/` match) whose OWN literal text happens to contain a
        `#` would have that embedded `#` misread as opening a real comment,
        truncating the line early. `#`-DELIMITED forms (`m#pattern#`) are
        NOT covered -- `perl_candidate_pattern` below only recognises `/`/`{`
        as opening delimiters, matching the original `_mask_perl_line`'s own
        scope exactly; not a new gap this method introduces. POD
        (`=pod`/`=cut`) is NOT this method's job either -- see
        `_positional_perl_comments`, which calls this method for the
        `#`-only pass after carving POD lines out.
        """
        pattern = self.SINGLE_LINE_DELIMITER_PATTERNS.get(lang_id) or re.compile(r"(?!)")
        carry_aware = lang_id in ("python", "micropython", "embedded_python", "ruby", "shell")
        out: list[str] = []
        carry_quote: str | None = None

        # Compiled unconditionally (not just `if lang_id == "perl"`): cheap,
        # and it lets `_mask_perl_line_positional` close over plain
        # `re.Pattern` values instead of an `Optional` pair that would need
        # a runtime None-check on every call.
        perl_bare_regex_preceding = re.compile(
            r"(?:(?:=~|!~|\(|,|;|\{|&&|\|\|)[ \t]*$)|(?:\b(?:if|unless|while|split|grep|map|return)[ \t]+$)"
        )
        perl_candidate_pattern = re.compile(r"\b(?:qw|qq|qx|qr|tr|q|m|s|y)[ \t]*[\{/]|/")

        def _mask_perl_line_positional(line: str, masked_literals: list[str]) -> str:
            pos = 0
            parts = []
            while pos < len(line):
                match = perl_candidate_pattern.search(line, pos)
                if not match:
                    parts.append(line[pos:])
                    break
                start = match.start()
                parts.append(line[pos:start])
                matched_str = match.group(0)
                is_brace_op = matched_str.endswith("{")
                is_slash_op = matched_str.endswith("/") and len(matched_str) > 1
                is_bare_slash = matched_str == "/"
                if is_bare_slash and not perl_bare_regex_preceding.search(line[:start]):
                    parts.append("/")
                    pos = start + 1
                    continue
                op_start_idx = start
                if is_brace_op:
                    depth = 1
                    idx = match.end()
                    while idx < len(line):
                        ch = line[idx]
                        if ch == "\\":
                            idx += 2
                            continue
                        if ch == "{":
                            depth += 1
                        elif ch == "}":
                            depth -= 1
                            if depth == 0:
                                break
                        idx += 1
                    op_keyword = matched_str[:-1].strip()
                    end_idx = min(idx + 1, len(line))
                    if op_keyword in ("s", "tr", "y") and end_idx < len(line):
                        ws_match = re.match(r"[ \t]*", line[end_idx:])
                        ws_len = len(ws_match.group(0)) if ws_match else 0
                        second_start = end_idx + ws_len
                        if second_start < len(line) and line[second_start] == "{":
                            depth = 1
                            idx2 = second_start + 1
                            while idx2 < len(line):
                                ch = line[idx2]
                                if ch == "\\":
                                    idx2 += 2
                                    continue
                                if ch == "{":
                                    depth += 1
                                elif ch == "}":
                                    depth -= 1
                                    if depth == 0:
                                        break
                                idx2 += 1
                            end_idx = min(idx2 + 1, len(line))
                    span_text = line[op_start_idx:end_idx]
                    masked_literals.append(span_text)
                    parts.append(f"__MASK_{len(masked_literals) - 1}__")
                    pos = end_idx
                else:
                    idx = match.end()
                    while idx < len(line):
                        ch = line[idx]
                        if ch == "\\":
                            idx += 2
                            continue
                        if ch == "/":
                            break
                        idx += 1
                    end_idx = min(idx + 1, len(line))
                    op_keyword = matched_str[:-1].strip() if is_slash_op else ""
                    if op_keyword in ("s", "tr", "y") and end_idx < len(line):
                        idx2 = end_idx
                        while idx2 < len(line):
                            ch = line[idx2]
                            if ch == "\\":
                                idx2 += 2
                                continue
                            if ch == "/":
                                break
                            idx2 += 1
                        end_idx = min(idx2 + 1, len(line))
                    span_text = line[op_start_idx:end_idx]
                    masked_literals.append(span_text)
                    parts.append(f"__MASK_{len(masked_literals) - 1}__")
                    pos = end_idx
            return "".join(parts)

        normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
        for line in normalized_text.split("\n"):
            if carry_quote is not None:
                close_pattern = self.CARRY_QUOTE_CLOSE_PATTERNS[carry_quote]
                m = close_pattern.match(line)
                if not m:
                    # Still inside the carried-over literal for its entire
                    # length -- not code, and not a comment either.
                    out.append("")
                    continue
                line = line[m.end() :]
                carry_quote = None

            masked_line, masked_literals = self._mask_line_literals(line)

            if lang_id == "perl":
                masked_line = _mask_perl_line_positional(masked_line, masked_literals)

            if pattern.search(masked_line):
                parts = pattern.split(masked_line, 1)
                code_part = parts[0]
                comment_part = parts[1] + (parts[2] if len(parts) > 2 else "")
            else:
                code_part = masked_line
                comment_part = None

            if carry_aware:
                tail_match = self.UNTERMINATED_QUOTE_TAIL_PATTERN.search(code_part)
                if tail_match:
                    carry_quote = tail_match.group(0)

            out.append(self._restore_masked_literals(comment_part, masked_literals) if comment_part is not None else "")

        return "\n".join(out)

    # #2908 Phase 2 follow-up: perl's `doc` rule (language_standards/
    # languages/perl.py) matches a POD block -- `^=pod`/`=head1..6`/`=item`/
    # `=over`/`=back`/`=begin`/`=end`/`=encoding`/`=for`, paired to its
    # closing `^=cut`, or the bare opener alone if unpaired. Mirrored here
    # verbatim (not imported -- prism.py doesn't otherwise depend on any
    # per-language rules dict) so _positional_perl_comments makes exactly the
    # text the doc rule will itself re-match visible, at the right lines.
    _PERL_POD_SPAN = re.compile(
        r"^=(?:pod|head[1-6]|item|over|back|begin|end|encoding|for)\b(?:(?!(?<![^\n])=cut\b)[\s\S])*(?:(?<![^\n])=cut\b|\Z)",
        re.M,
    )

    # #9435/#9436: Ruby's `=begin` ... `=end` block comment (both markers at column 0) and the
    # `__END__` DATA section are multi-line non-code regions the line_exclusive stripper never
    # covered. One pattern for both streams so they agree. No nested quantifier over `[\s\S]`:
    # the body is a lazy scan that stops at the first `=end` line or the end of the text.
    _RUBY_BLOCK_SPAN = re.compile(
        r"^=begin\b[^\n]*(?:\n|\Z)(?:.*?^=end\b[^\n]*(?:\n|\Z)|[\s\S]*\Z)"
        r"|^__END__[ \t]*(?:\n[\s\S]*)?\Z",
        re.M | re.S,
    )

    def _strip_ruby_block_spans(self, text: str) -> tuple[str, list[str]]:
        """Blanks each Ruby `=begin`..`=end` block and the `__END__` DATA section out of the code
        stream (newlines kept, so line numbers hold) and returns their text as comment lits."""
        lits: list[str] = []

        def _blank(m: re.Match) -> str:
            lits.extend(m.group(0).splitlines())
            return "\n" * m.group(0).count("\n")

        return self._RUBY_BLOCK_SPAN.sub(_blank, text), lits

    def _positional_ruby_comments(self, text: str) -> str:
        """Positional comment surface for ruby: block spans kept verbatim at their real lines,
        `#` comments elsewhere. Span lines are blanked before the `#` pass (as perl's POD is)."""
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.split("\n")
        span_lines: set[int] = set()
        for m in self._RUBY_BLOCK_SPAN.finditer(normalized):
            end = m.end()
            if end > m.start() and normalized[end - 1] == "\n":
                end -= 1
            span_lines.update(range(normalized.count("\n", 0, m.start()), normalized.count("\n", 0, end) + 1))
        working = ["" if i in span_lines else ln for i, ln in enumerate(lines)]
        hash_lines = self._strip_single_line_comments_positional("\n".join(working), "ruby").split("\n")
        return "\n".join(lines[i] if i in span_lines else hash_lines[i] for i in range(len(lines)))

    def _positional_perl_comments(self, text: str) -> str:
        """Positional comment surface for perl: POD blocks (kept verbatim at
        their real lines) plus ordinary `#` comments elsewhere (via
        `_strip_single_line_comments_positional`, perl's masked variant).

        POD is perl's real doc convention and, per perl.py's own "Known
        remaining gap, not fixed here" note, was NEVER stripped into
        `comment_stream` by the production pipeline -- `comment_analysis`'s
        `doc` count has always read 0 for a POD-documented perl file. That
        gap is untouched here (comment_stream, comment_analysis and every
        existing count stay exactly as they are); this only makes POD text
        visible to the NEW positional pass, so #2908's `is_documented` can
        see what the counting pass structurally cannot.

        POD-span lines are blanked (not run through the `#`-scan) before
        that scan runs, so `#`/quote characters inside POD prose can't
        perturb its per-line masking or carry-quote state; the real POD text
        is spliced back in afterward, line-for-line.
        """
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.split("\n")

        pod_line_set: set[int] = set()
        for m in self._PERL_POD_SPAN.finditer(normalized):
            start_line = normalized.count("\n", 0, m.start())
            end_line = normalized.count("\n", 0, m.end())
            pod_line_set.update(range(start_line, end_line + 1))

        working_lines = ["" if i in pod_line_set else ln for i, ln in enumerate(lines)]
        hash_positional = self._strip_single_line_comments_positional("\n".join(working_lines), "perl")
        hash_lines = hash_positional.split("\n")

        out_lines = [lines[i] if i in pod_line_set else hash_lines[i] for i in range(len(lines))]
        return "\n".join(out_lines)

    def _positional_nested_comments(self, text: str, family: str) -> str:
        """Positional sibling of `_strip_nested_comments`: rust/scala/swift
        (recursive_block), haskell (recursive_block_haskell) and scheme
        (recursive_block_lisp) all nest block comments, so finding their real
        boundaries needs the same "peel the innermost pair, repeat" approach
        `_strip_nested_comments` uses -- reimplemented here rather than
        reused because that method's own string/char-literal masking
        replaces a matched literal with a variable-length `__GALAXY_STR_
        MASK_N__` placeholder token (fine for its own purpose -- only LINE
        correspondence, not byte offset, matters to its caller) and this
        method needs the search view to stay byte-for-byte aligned with
        `text` throughout, so a found delimiter's offset can be sliced
        directly out of the pristine original.

        Same discipline as `_strip_nested_comments`: string/char/backtick
        literals AND single-line comments are masked/found in one atomic
        combined-pattern pass first (so a delimiter-shaped character inside
        a string, or a `;`/`--`/`//` that starts a real line comment, can't
        be mistaken for a block-comment marker), then block comments are
        peeled from the innermost pair outward. Literal spans are neutralized
        (same length, newlines kept) rather than deleted; line-comment and
        block-comment spans are recorded and spliced back in verbatim from
        `text` at the end, everything else blanked.
        """
        delims = self.lexical_families.get(family, {}).get("delimiters", ["//", "/*", "*/"])
        if len(delims) < 3 and not (family == "recursive_block_ml" and len(delims) == 2):
            return self._blank_preserve_newlines(text)
        # recursive_block_ml (OCaml) has no line-comment token: delimiters are the block pair only.
        s_line, b_start, b_end = ("", delims[0], delims[1]) if len(delims) == 2 else (delims[0], delims[1], delims[2])

        # Same construction as _strip_nested_comments -- see that method's
        # own comment for why each alternative exists, why lisp's char
        # literal must be tried first, and why rexx swaps the quote branches.
        lisp_char_literal = r"#\\(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,31}|[^\s])|" if family == "recursive_block_lisp" else ""
        if family == "recursive_block_ml":
            combined_pattern = self._ml_combined_pattern()
        elif family == "recursive_block_rexx":
            combined_pattern = re.compile(
                r'"(?:""|[^"\n]){0,500}"'
                r"|'(?:''|[^'\n]){0,500}'" + rf"|{re.escape(s_line)}[^\n]*",
                re.S | re.M,
            )
        else:
            combined_pattern = re.compile(
                lisp_char_literal
                + r'(?<!\\)"(?:\\.|[^"\\])*"'
                + r"|(?<!\\)'(?![a-zA-Z_]\w*[=<>(),&|\]\s])(?:\\.|[^'\\]){0,10}'"
                + r"|(?<!\\)`(?:\\.|[^`\\]){0,200}`"
                + rf"|{re.escape(s_line)}[^\n]*",
                re.S | re.M,
            )

        def _neutralize(s: str) -> str:
            return "".join(ch if ch == "\n" else "\x00" for ch in s)

        keep_spans: list[tuple[int, int]] = []

        def _combined_replacer(m: "re.Match[str]") -> str:
            if s_line and m.group(0).startswith(s_line):
                keep_spans.append((m.start(), m.end()))
            return _neutralize(m.group(0))

        search_view = combined_pattern.sub(_combined_replacer, text)

        safety = 0
        while b_start in search_view and safety < self.NESTED_PEEL_LIMIT:
            # The closer is searched past the first opener: in `/*/ x */` the `*/` inside `/*/` overlaps the opener
            # (the `/` is ordinary text), and pairing it left the whole comment body in the code stream (#9461).
            end_match = re.compile(re.escape(b_end)).search(search_view, search_view.find(b_start) + len(b_start))
            if not end_match:
                break
            start_idx = search_view.rfind(b_start, 0, end_match.start())
            if start_idx == -1:
                break
            keep_spans.append((start_idx, end_match.end()))
            search_view = (
                search_view[:start_idx]
                + _neutralize(search_view[start_idx : end_match.end()])
                + search_view[end_match.end() :]
            )
            safety += 1

        keep_spans.sort()
        out = []
        pos = 0
        for a, b in keep_spans:
            if a < pos:
                # An inner span the first pass already recorded (e.g. a
                # line-comment-shaped token that turned out to sit inside a
                # block comment later peeled around it) -- already covered
                # by the enclosing span just emitted.
                continue
            out.append(self._blank_preserve_newlines(text[pos:a]))
            out.append(text[a:b])
            pos = b
        out.append(self._blank_preserve_newlines(text[pos:]))
        return "".join(out)

    def _strip_segment_comments(self, text: str, lang_id: str, family: str) -> tuple[str, str]:
        """Surgically strips documentation using an ordered, additive pipeline."""
        lits = []

        # 1. PRE-PROCESSING: Extract documentation surface BEFORE any early returns
        if lang_id == "ruby":
            text, ruby_lits = self._strip_ruby_block_spans(text)
            lits.extend(ruby_lits)
        if lang_id in ("python", "micropython", "embedded_python", "ruby"):
            text, python_lits = self._strip_python_docstrings(text)
            lits.extend(python_lits)
        elif lang_id == "php":
            text, php_lits = self._strip_php_string_mass(text)
            lits.extend(php_lits)
        elif lang_id == "powershell":
            text, ps_lits = self._strip_powershell_herestrings(text)
            lits.extend(ps_lits)
        elif lang_id == "groovy":
            text, groovy_lits = self._strip_groovy_triple_quoted_strings(text)
            lits.extend(groovy_lits)
        elif lang_id in ("assembly", "hcl"):  # #9553: HCL `/* */` blocks
            text, asm_lits = self._strip_asm_block_comments(text)
            lits.extend(asm_lits)

        # 2. SPECIALIZED LEXICAL FAMILY ROUTING
        # #386: these three used to check "recursive_c_style"/"column_sensitive"/
        # "single_line_only" -- names that never matched any real per-language
        # "lexical_family" value (the real taxonomy is standard_block/
        # line_exclusive/recursive_block/positional_anchored/block_exclusive/
        # non_lexical), so none of these branches, nor the generic REGEX_MATRIX
        # stripper below, ever actually ran for any language.
        if family in NESTED_FAMILIES:
            # #621: recursive_block_haskell added because Haskell's {- -}
            # blocks genuinely nest (unlike the standard_block family's flat
            # delimiters) but use -- for line comments and {- -} rather than
            # recursive_block's C-style // /* */ -- same nesting algorithm,
            # different token set, so this reads its own family's delimiters
            # instead of assuming "recursive_block" specifically.
            # #770: recursive_block_lisp added the same way for Scheme's ;
            # line comments and genuinely-nestable #| |# block comments --
            # scheme was previously misclassified "line_exclusive" (stateless,
            # no cross-line tracking), which only ever stripped a #| block
            # comment's opening line.
            code, nested_lits = self._strip_nested_comments(text, family, keep_pragmas=(lang_id == "haskell"))
            lits.extend(nested_lits)
            return code, "\n".join(lits)

        if family in ("positional_anchored", "positional_abap"):
            code, pos_lits = self._strip_positional_comments(
                text,
                abap_mode=(family == "positional_abap"),
                cobol_mode=(lang_id == "cobol"),
                # #2503: hlasm shares bms's mode -- bms IS HLASM macro
                # source, and full HLASM has the identical comment syntax
                # ('*'/'.*' in column 1, no inline marker).
                bms_mode=(lang_id in ("bms", "hlasm", "easytrieve")),  # #9304
            )
            if lang_id == "cobol":
                # #4264: columns 73-80 of a fixed-format line are the identification area, which
                # the compiler ignores -- blanked for every COBOL rule and reader downstream. A
                # free-format line keeps its text past column 72; the format is detected per file
                # and switched by >>SOURCE FORMAT / $SET SOURCEFORMAT directives.
                formats = line_formats(text)
                code = blank_identification_area(code, formats)
                # #4300: and the numbered sequence area (cols 1-6), which a split operand
                # (`PERFORM` / `000900     INIT-PARA`) otherwise read as its target.
                code = blank_sequence_area(code, formats)
            if pos_lits:
                lits.extend(pos_lits.splitlines())
            return code, "\n".join(lits)

        if lang_id == "jcl":
            # #2610: jcl is nominally line_exclusive but its delimiter list is
            # (correctly) empty -- see JCL_COMMENT_LINE_PATTERN's construction
            # note. Without this branch, every `//*` comment line stayed in the
            # code stream, so jcl's comment surface (doc/ownership/debt rules,
            # doc_loc) was structurally dead engine-wide.
            code, jcl_lits = self._strip_jcl_comments(text)
            lits.extend(jcl_lits)
            return code, "\n".join(lits)

        if family == "line_exclusive":
            code, single_lits = self._strip_single_line_comments(text, lang_id)
            if single_lits:
                lits.extend(single_lits.splitlines())
            return code, "\n".join(lits)

        # 3. GENERIC STRIPPER
        pattern = self._generic_family_pattern(lang_id, family)
        if not pattern:
            return text, "\n".join(lits)

        def strip_callback(m: re.Match) -> str:
            # If group 1 (literal shield) matched, pass it through unharmed
            if m.group(1) is not None:
                return m.group(0)

            # If group 2 (comment) matched, add it to lits and replace with exact number of newlines
            if m.group(2) is not None:
                lits.append(m.group(2).strip())
            return "\n" * m.group(0).count("\n")

        code = pattern.sub(strip_callback, text)
        return code, "\n".join(lits)

    def _generic_family_pattern(self, lang_id: str, family: str) -> re.Pattern | None:
        """Picks the generic comment-stripping pattern for one segment.

        #1718: a C++ `standard_block` segment uses CPP_REGEX_MATRIX, whose
        literal shield does not mistake a digit separator (`512'000`) for a
        char-literal opener. Everything else -- including C++ reconfigured
        into another family -- uses the shared REGEX_MATRIX unchanged. Used by
        both `_strip_segment_comments` and `_positional_comment_segment` so
        the code stream and the positional comment stream always agree.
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
        if lang_id == "lua" and family == "multi_style_dash":
            lua_pattern = self.LUA_REGEX_MATRIX.get(family)
            if lua_pattern is not None:
                return lua_pattern
        if lang_id == "php" and family == "standard_block":
            return self.PHP_COMMENT_PATTERN
        return (self.SPLICE_REGEX_MATRIX if splice else self.REGEX_MATRIX).get(family)

    def _compile_lua_matrix(self) -> dict[str, re.Pattern]:
        """#9449: Lua `multi_style_dash` pattern: shield, then a level-matched long comment
        (`--[==[ ... ]==]`, the closer must repeat the opener's `=` run; no nesting), else a
        `--` line comment. An unclosed long opener falls back to the line comment."""
        if not self.LITERAL_MASK_PATTERN:
            return {}
        try:
            pattern = re.compile(
                rf"{self.LITERAL_MASK_PATTERN}|(--\[(=*)\[.*?\]\3\]|--[^\n]*)",
                re.S | re.M,
            )
        except re.error as e:
            self.logger.error(f"Regex compilation failed for lua long comments: {e}")
            return {}
        return {"multi_style_dash": pattern}

    def _compile_regex_matrix(
        self,
        literal_pattern: str | None = None,
        splice: bool = False,
        html_like: bool = False,
        regex_literal: bool = False,
    ) -> dict[str, re.Pattern]:
        """Safely pre-compiles the standard regex matrix based on dynamic config lengths.

        `splice` (standard_block only): the `//` comment continues over a backslash-newline (each character matches one
        way, so the pattern stays linear)."""
        matrix = {}

        # #386: fam_key now matches the real per-language "lexical_family"
        # values. "recursive_block"/"recursive_block_haskell"/
        # "positional_anchored" are excluded here because
        # _strip_segment_comments() already special-cases and fully handles
        # them above, before this matrix is ever consulted.
        #
        # #621: "standard_block" used to carry 9 delimiter tokens covering 3
        # incompatible comment conventions shared across one regex for all 29
        # "standard_block" languages, which corrupted real C-family code
        # (`i-- > 0` and `#include <vector>` both got swallowed as comments).
        # Split into "multi_style_dash" (sqlite/lua), "embedded_syntax"
        # (powershell), and "recursive_block_haskell" (haskell) instead --
        # see gitgalaxy_config.py's LEXICAL_FAMILY_HEURISTICS. perl moved to
        # the existing "line_exclusive" family (needed no new family at all).
        for fam_key, data in self.lexical_families.items():
            if fam_key in (
                "recursive_block",
                "recursive_block_haskell",
                "recursive_block_lisp",
                "recursive_block_ml",
                "positional_anchored",
                "positional_abap",
            ):
                continue

            delims = data.get("delimiters", [])
            if not delims:
                continue

            # Secure array escape
            d = [re.escape(x) for x in delims]
            p = ""

            # Dynamically build regex based on family type and safe bounds checks
            if fam_key == "standard_block" and len(d) >= 3:
                line_body = r"(?:[^\n\\]|\\(?:\r?\n)?)*" if splice else r"[^\n]*"
                p = rf"({d[0]}{line_body}|{d[1]}.*?{d[2]})"
                if html_like:
                    # Annex B: `<!--` to end of line anywhere, `-->` only as the first token of a line.
                    p = p[:-1] + r"|<!--[^\n]*|^[ \t]*-->[^\n]*)"
            elif fam_key == "line_exclusive" and len(d) >= 1:
                p = rf"({d[0]}[^\n]*)"
            elif fam_key == "line_exclusive_dash" and len(d) >= 1:
                # #76: unlike "line_exclusive" above (whose single-delimiter
                # form here is actually dead code -- _strip_segment_comments
                # intercepts "line_exclusive" via _strip_single_line_comments
                # before this matrix is ever consulted), "line_exclusive_dash"
                # has no such interception, so this branch is the real,
                # active stripping path for it. Same shape (one delimiter,
                # runs to end of line) since Ada's `--` behaves identically.
                p = rf"({d[0]}[^\n]*)"
            elif fam_key == "embedded_syntax" and len(d) >= 3:
                # If len is 4, include d[3], otherwise just [0,1,2]
                if len(d) >= 4:
                    p = rf"({d[1]}.*?{d[2]}|{d[0]}[^\n]*|{d[3]}[^\n]*)"
                else:
                    p = rf"({d[1]}.*?{d[2]}|{d[0]}[^\n]*)"
            elif fam_key == "block_exclusive" and len(d) >= 2:
                p = rf"({d[0]}.*?{d[1]})"
            elif fam_key == "multi_style_dash" and len(d) >= 5:
                p = rf"({d[1]}.*?{d[2]}|{d[3]}.*?{d[4]}|{d[0]}[^\n]*)"
            elif fam_key == "multi_style_dash" and len(d) >= 3:  # Fallback
                p = rf"({d[1]}.*?{d[2]}|{d[0]}[^\n]*)"
            elif fam_key == "multi_style_live" and len(d) >= 5:
                p = rf"({d[3]}.*?{d[4]}|{d[0]}[^\n]*|{d[1]}[^\n]*|{d[2]}[^\n]*)"
            elif fam_key == "line_exclusive":
                # =====================================================================
                # THE FIX: Neutralized the Zero-Width ReDoS Bomb.
                #
                # HISTORICAL CONTEXT FOR FUTURE MAINTAINERS & LLMS:
                # A previous iteration of this regex started with `(|^[ \t]...`.
                # The leading `|` (OR) without a preceding token created a zero-width
                # assertion. This told Python's `re.sub` engine that matching an "empty
                # string" was a valid success state. Consequently, `re.sub` would
                # evaluate and trigger a callback at EVERY SINGLE CHARACTER BOUNDARY
                # in the file. For a 1MB Assembly file, this caused 1,000,000 redundant
                # Python loop executions, freezing the pipeline.
                #
                # DO NOT ADD A LEADING OR TRAILING `|` TO THIS CAPTURE GROUP.
                #
                # REGEX TOKEN BREAKDOWN:
                # This pattern explicitly maps a grab-bag of legacy/singular comment
                # tokens safely. It evaluates sequentially:
                #
                # 1. `^[ \t]*%\{.*?%\}` : Matlab block comments. Matches start of line,
                #                         optional whitespace, then %{ ... %} natively.
                #                         (Relies on re.M and re.S flags applied later).
                # 2. `;[^\n]*`          : Assembly, Lisp, and INI single-line comments.
                # 3. `//[^\n]*`         : C-style single-line comments.
                # 4. `(?i)\bdnl\b[^\n]*`: M4 macro comments ("Discard to Next Line").
                #                         (?i) sets case-insensitivity, \b ensures exact
                #                         word match.
                # 5. `%[^\n]*`          : TeX and Matlab single-line comments.
                # =====================================================================
                p = r"(//[^\n]*|;[^\n]*|%[^\n]*|^[ \t]*%\{.*?%\}|(?i)\bdnl\b[^\n]*)"

            if p:
                try:
                    # ---> THE FIX: Strip any rogue inline flags injected by the config <---
                    p = p.replace("(?i)", "").replace("(?m)", "").replace("(?s)", "")
                    # #1718: an explicit `literal_pattern` (e.g. C++'s
                    # digit-separator-aware shield) replaces the shared
                    # shield for every family built here; None keeps the
                    # default. Either way it must expose exactly one
                    # capturing group, so the shield stays group 1.
                    literal_mask = literal_pattern if literal_pattern is not None else self.LITERAL_MASK_PATTERN
                    # #2419: LiveCode has no `\` string escapes -- see
                    # MULTI_STYLE_LIVE_LITERAL_MASK_PATTERN's own comment.
                    if fam_key == "multi_style_live" and literal_pattern is None:
                        literal_mask = self.MULTI_STYLE_LIVE_LITERAL_MASK_PATTERN
                    if regex_literal:
                        # #9452: the regex literal joins the shield inside the one capturing group.
                        literal_mask = "(" + literal_mask[1:-1] + "|" + REGEX_LITERAL_PATTERN + ")"
                    # Literal shield first (group 1), then the comment (group 2):
                    # whichever starts first claims its whole span.
                    full_pattern = rf"{literal_mask}|{p}"

                    flags = re.S | re.M
                    if fam_key == "line_exclusive":
                        flags |= re.IGNORECASE

                    matrix[fam_key] = re.compile(full_pattern, flags)
                    self.logger.debug(f"Regex matrix compiled for family: {fam_key}")
                except re.error as e:
                    self.logger.error(f"Regex compilation failed for family '{fam_key}': {e}")

        return matrix

    def _compile_single_line_delimiter_patterns(self) -> dict[str, re.Pattern]:
        """
        Builds one delimiter alternation PER "line_exclusive" LANGUAGE,
        keyed by language id, from gitgalaxy_config.py's real
        "language_delimiters" map. #1193: this used to be a single pattern
        shared across all ~20 member languages, built from one flat
        "delimiters" list -- but `;` is only a real delimiter for
        assembly, and `%` only for matlab, so sharing one pattern falsely
        truncated ordinary code (`100 % 7`, CLI `--` args, `;`-terminated
        statements) for every other member. Falls back to the family's
        top-level "delimiters" list for any line_exclusive language without
        its own "language_delimiters" entry (defensive only -- every
        language currently in the family has one).

        Word-boundary-correct per Rule 9 (how_to_add_a_language.md): symbol-
        only tokens (#, ;, %, //, ::) are self-delimiting and get no \\b.
        `dnl`/`REM` are fully word-shaped and get \\b on both sides.
        `=begin`/`=end` start with a symbol but end in a word char -- a
        leading \\b would never fire at a real line start (same trap as
        PowerShell's `-Parallel` in the epic's recurring-bug-class list), so
        they only get a trailing \\b.
        """
        family = self.lexical_families.get("line_exclusive", {})
        fallback_delimiters = family.get("delimiters", [])
        language_delimiters = family.get("language_delimiters", {})

        patterns: dict[str, re.Pattern] = {}
        for lang_id, lang_data in self.languages.items():
            if lang_data.get("lexical_family") != "line_exclusive":
                continue
            delimiters = language_delimiters.get(lang_id, fallback_delimiters)
            patterns[lang_id] = self._compile_delimiter_alternation(delimiters, lang_id=lang_id)

        return patterns

    def _compile_delimiter_alternation(self, delimiters: list[str], lang_id: str = "") -> re.Pattern:
        """Compiles a single ReDoS-safe alternation over a flat delimiter list, applying Rule 9's word-boundary handling per token."""
        alternatives = []
        for token in delimiters:
            if not token:
                continue

            # In shell and makefile, '#' is only a comment if it is the start of a word (preceded by whitespace or start of line).
            # This protects POSIX parameter expansions like `${var##prefix}` from being falsely stripped.
            if token == "#" and lang_id in ("shell", "makefile"):  # noqa: S105
                alternatives.append(r"(?:^|(?<=\s))#")
                continue

            # #3646: in ruby, `#{` is an interpolation opener, never a comment. The
            # line masker shields only quoted strings, so the `#{` inside a
            # `%r{^https?://#{DOMAIN}/}o` / `%Q{...}` literal cut the line there,
            # stranded the literal's tail, and left a following `"` unbalanced -- a
            # multi-line "string" that hid every `end` below it (brew's
            # download_strategy.rb `fetch` ran 239 lines).
            if token == "#" and lang_id == "ruby":  # noqa: S105
                alternatives.append(r"#(?!\{)")
                continue

            escaped = re.escape(token)
            starts_word = token[0].isalnum() or token[0] == "_"
            ends_word = token[-1].isalnum() or token[-1] == "_"
            if starts_word and ends_word:
                alternatives.append(rf"\b{escaped}\b")
            elif ends_word:
                alternatives.append(rf"{escaped}\b")
            elif starts_word:
                alternatives.append(rf"\b{escaped}")
            else:
                alternatives.append(escaped)

        if not alternatives:
            # Defensive fallback if config is ever empty -- matches nothing
            # rather than silently reintroducing the old hardcoded set.
            return re.compile(r"(?!)")

        return re.compile("(" + "|".join(alternatives) + ")", re.IGNORECASE)

    def _strip_python_docstrings(self, text: str) -> tuple[str, list[str]]:
        """Extracts triple-quoted strings as documentation."""
        docs = []

        def callback(m: re.Match) -> str:
            if m.group("triple") is None:
                # Either an ordinary single/double-quoted string literal
                # (e.g. the `'"""'` inside `nxt.endswith('"""')`) or a `#`
                # comment -- pass it through untouched. They're only in
                # this alternation so their contents can atomically claim
                # their own span and never get reconsidered by the triple-
                # quote branch below. Without the plain-string branch, a
                # `'"""'`-shaped literal could false-open a "docstring"
                # that only closed at the next real `"""` many lines later,
                # silently swallowing every real line (including a `def`)
                # in between. Without the `#`-comment branch, an English
                # contraction apostrophe inside a comment (isn't, doesn't)
                # would false-open the single-quote branch instead and pair
                # with whatever `'` came next anywhere later in the file --
                # both are the same bug class #1184 already fixed in
                # `_apply_literal_shield` (#1198).
                return m.group(0)
            docs.append(m.group(0).strip())
            # Replace with exactly as many newlines as the match itself
            # spans -- a fixed single "\n" (the previous behavior) only
            # preserved line count by coincidence for a 2-line docstring;
            # every other length desynced every line number downstream of
            # it (off by +1 for a 1-line docstring, -1 for 3 lines, -2 for
            # 4, ...), which accumulates across a whole file and can shift
            # `def` lines out of any per-line boundary tracking entirely
            # (#1198).
            return "\n" * m.group(0).count("\n")

        # Using re.DOTALL ensures [\s\S] matches newlines correctly. The
        # plain-string and comment alternatives are ordered alongside the
        # triple-quote ones (not stripped separately beforehand, and not
        # deferred to the later per-family comment stripper) so whichever
        # construct actually starts first at a given position atomically
        # wins the match -- mirrors _apply_literal_shield's single-pass
        # design. Only "#" is needed here (not "--"/"//") since python,
        # micropython, and ruby -- the only lang_ids routed to this
        # function -- all use "#" for line comments.
        #
        # #1271: the plain-string alternatives' escape handling is `\\[\s\S]`
        # (was `\\.`, which cannot match a literal newline without re.DOTALL
        # on the whole pattern). A backslash-newline line continuation --
        # legal inside a plain double/single-quoted string in both Ruby and
        # Python -- previously broke the plain-string alternative's ability
        # to consume the whole string as one atomic span: the `\\.` branch
        # couldn't cross the newline, and `[^"\\]`/[^'\\]` explicitly exclude
        # the backslash itself, so the match stalled right at the `\`. The
        # regex then fell through to the bare-comment alternative for the
        # continuation line(s), which -- for Ruby specifically -- can
        # false-match a `#{...}` string-interpolation opener as if it were a
        # `#` comment (confirmed via the language-crucible corpus: a
        # `system "... \` continuation in `rails/generator.rb` blanked out
        # several real `def` lines further down the file). `\\[\s\S]`
        # consumes the backslash-newline pair as part of the escaped-char
        # alternative instead, closing the gap for both quote styles.
        pattern = re.compile(
            r'(?P<triple>"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\')|'
            r'"(?:\\[\s\S]|[^"\\])*"|'
            r"'(?:\\[\s\S]|[^'\\])*'|"
            r"(?:^|(?<=[ \t]))#[^\n]*",
            re.MULTILINE,
        )
        clean = pattern.sub(callback, text)
        return clean, docs

    def _strip_php_string_mass(self, text: str) -> tuple[str, list[str]]:
        """Surgically extracts PHP Heredoc and multi-line strings to prevent structural hallucinations."""
        lits = []

        def capture_lit(m: re.Match) -> str:
            # Save the literal into the Documentation stream
            lits.append(m.group(0).strip())
            # Replace with a safe, empty string literal to preserve PHP array syntax.
            # #3555: keep the statement's `;` (the pattern consumes it with the
            # closing label) and every newline the heredoc spanned. Collapsing the
            # body to a bare `""` dropped them, so every line after a heredoc was
            # numbered early -- wordpress/functions.php lost 10 lines, and each
            # later function's start_line with them.
            body = m.group(0)
            terminator = ";" if body.rstrip().endswith(";") else ""
            return '""' + terminator + "\n" * body.count("\n")

        # 1. Extract Heredoc/Nowdoc
        text = self.PHP_HEREDOC_PATTERN.sub(capture_lit, text)

        return text, lits

    # #2450: PowerShell here-strings -- `@"` (only whitespace after, then a newline)
    # ... `"@` at the start of a line, and the literal `@'` ... `'@` form. Their
    # bodies routinely carry code-shaped text (this file generates a C#/IDL
    # interface from a `Write-Output @"namespace ... enum ProviderType { ... }"@`
    # here-string), and PowerShell's `embedded_syntax` lexical family strips only
    # `#` / `<# #>` comments -- nothing shields string mass -- so `class_start` /
    # `func_start` matched `enum ProviderType` inside the here-string as a real
    # declaration. Blanked to same-length filler (newlines kept) so byte offsets
    # and line numbers are unchanged, same idiom as `_mask_lua_long_brackets`.
    _PS_HERESTRING_RE = re.compile(r"@\"[^\n]*\n.*?\n\"@|@'[^\n]*\n.*?\n'@", re.DOTALL)

    def _strip_powershell_herestrings(self, text: str) -> tuple[str, list[str]]:
        """Blanks PowerShell here-string bodies (`@\" ... \"@` / `@' ... '@`) so their
        code-shaped contents can't be mis-read as real declarations, capturing each
        to the documentation stream. Newline-count preserving."""
        lits: list[str] = []

        def _repl(m: "re.Match[str]") -> str:
            lits.append(m.group(0).strip())
            return "".join("\n" if ch == "\n" else " " for ch in m.group(0))

        return self._PS_HERESTRING_RE.sub(_repl, text), lits

    # Tri-comparison manual verification (2026-08-31): Groovy triple-quoted strings
    # (`"""..."""` / `'''...'''`) routinely carry code-shaped fixture text -- Gradle
    # integration-test build-script snippets (`buildFile '''class Circular { ... }'''`),
    # Spock's own compiler-smoke-test source samples (`compiler.compileSpecBody("""def
    # m1() { ... }""")`) -- and groovy's `standard_block` lexical family only strips
    # `//`/`/* */` comments, nothing shields multi-line string mass. The shared
    # SHIELD_PATTERN's single/double-quote branches can't help either: matched against
    # a `"""`  open, the double-quote branch's `(?:\\.|[^"\\])*"` immediately hits the
    # second `"` (excluded from its own negated class) and closes on it, consuming just
    # `""` as one empty string and leaving the third quote as a stray unshielded
    # character -- the real triple-quoted span is never treated as one unit, so
    # `class_start`/`func_start` matched real-looking text inside it directly, and a
    # stray/mismatched leftover quote could desync brace-counting for the rest of the
    # file. Non-greedy so back-to-back triple-quoted strings don't merge into one span.
    # Blanked to same-length filler (newlines kept) so byte offsets and line numbers
    # are unchanged, same idiom as `_strip_powershell_herestrings`/
    # `_mask_lua_long_brackets`.
    _GROOVY_TRIPLE_QUOTED_RE = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'')

    def _strip_groovy_triple_quoted_strings(self, text: str) -> tuple[str, list[str]]:
        """Blanks Groovy triple-quoted string bodies (`\"\"\"...\"\"\"` / `'''...'''`)
        so their code-shaped contents can't be mis-read as real declarations, capturing
        each to the documentation stream. Newline-count preserving."""
        lits: list[str] = []

        def _repl(m: "re.Match[str]") -> str:
            lits.append(m.group(0).strip())
            return "".join("\n" if ch == "\n" else " " for ch in m.group(0))

        return self._GROOVY_TRIPLE_QUOTED_RE.sub(_repl, text), lits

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

        return self._PS_HERESTRING_RE.sub(_repl, text), lits

    _LUA_LONG_BRACKET_RE = re.compile(r"(?:--)?\[(=*)\[.*?\]\1\]", re.DOTALL)

    @staticmethod
    def _lua_lb_opener_in_string(text: str, opener_start: int) -> bool:
        """#2437: a `[[` / `[=[` inside a single-line `"..."` / `'...'` string
        literal (`t("[=[alo]]")`, `"[[\\n...]]"` escape-test data) is string
        content, not a real long-bracket opener -- blanking it would corrupt the
        enclosing real string. Detected via an unclosed quote in the line
        prefix."""
        seg = text[text.rfind("\n", 0, opener_start) + 1 : opener_start]
        in_q: str | None = None
        i = 0
        while i < len(seg):
            c = seg[i]
            if c == "\\":
                i += 2
                continue
            if in_q is not None:
                if c == in_q:
                    in_q = None
            elif c in ('"', "'"):
                in_q = c
            i += 1
        return in_q is not None

    def _mask_lua_long_brackets(self, text: str) -> str:
        """Blanks Lua long-bracket literals -- strings `[[ ... ]]` / `[=[ ... ]=]`
        and long comments `--[[ ... ]]` -- to same-length filler, preserving every
        newline so byte offsets and line numbers are unchanged. Used only to build
        the embedded-language TRIGGER scan view: `<script>` / `<style>` sitting
        inside a `Write([[<!doctype html> ... ]])` heredoc is string data, not a
        real embedded segment, and must not split the enclosing Lua function
        (#2440)."""

        def _repl(m: "re.Match[str]") -> str:
            if self._lua_lb_opener_in_string(m.string, m.start()):
                return m.group(0)
            return "".join("\n" if ch == "\n" else " " for ch in m.group(0))

        return self._LUA_LONG_BRACKET_RE.sub(_repl, text)

    def _embedded_payload_start(self, content: str, trigger: dict[str, Any], end_idx: int) -> int:
        """#2549: where the embedded language's own text begins.

        The trigger's opening delimiter belongs to whichever language wrote it.
        For the markup handshakes that is the host document (`<script defer>` is
        html; only what follows the `>` is JavaScript), so the segment boundary
        moves to the end of the open tag. Everything else -- and any tag this
        cannot resolve (unterminated, or longer than the lookahead limit) --
        keeps the pre-#2549 boundary at the trigger's own start.
        """
        open_delimiter = trigger.get("open_delimiter")
        if open_delimiter is None:
            return trigger["start"]
        limit = min(trigger["trigger_end"] + self.EMBEDDED_LOOKAHEAD_LIMIT, len(content))
        m = open_delimiter.match(content, trigger["trigger_end"], limit)
        if m is None or m.end() > end_idx:
            return trigger["start"]
        return m.end()

    def _partition_embedded_languages(self, content: str, primary_id: str) -> list[tuple[str, str]]:
        """Splits content into language segments based on embedded language triggers."""
        segments = []
        last_idx = 0

        # #2440: detect triggers against a view where Lua long-bracket string
        # bodies are blanked (offsets preserved); segment slicing below still
        # uses the untouched `content`.
        scan_view = self._mask_lua_long_brackets(content) if primary_id == "lua" else content

        triggers: list[dict[str, Any]] = []
        # --- FAST PATH: The Universal Web Tax Shield ---
        # Bypasses expensive case-insensitive regex scans unless the trigger literal is actually present.
        content_lower = None

        for t_config in self.EMBEDDED_TRIGGERS:
            # Extract a reliable literal hint (e.g., 'script', 'style', 'asm')
            hint = (
                t_config["trigger"]
                .pattern.lower()
                .replace("\\s*", "")
                .replace("\\b", "")
                .replace("__", "")
                .split("<")[-1]
                .split("(")[0]
                .split("!")[0]
                .strip()
            )

            if len(hint) >= 3:
                if content_lower is None:
                    content_lower = scan_view.lower()  # One fast C-level allocation
                if hint not in content_lower:
                    continue  # Skip the expensive regex entirely!

            triggers.extend(
                {
                    "start": m.start(),
                    "end_pattern": t_config["end"],
                    "target": t_config["target"],
                    "pair": t_config["pair"],
                    "open_delimiter": t_config.get("open_delimiter"),
                    "trigger_end": m.end(),
                }
                for m in t_config["trigger"].finditer(scan_view)
            )

        triggers.sort(key=lambda x: x["start"])

        for t in triggers:
            if t["start"] < last_idx:
                continue

            self.logger.debug(
                f"Embedded Trigger: Embedded Language Block '{t['target']}' discovered at offset {t['start']}."
            )

            if t["pair"]:
                open_char, close_char = t["pair"]
                end_idx = self._find_balanced_end(content, t["start"], open_char, close_char)
            else:
                search_limit = min(t["trigger_end"] + self.EMBEDDED_LOOKAHEAD_LIMIT, len(content))
                end_match = t["end_pattern"].search(scan_view, pos=t["trigger_end"], endpos=search_limit)
                end_idx = end_match.end() if end_match else len(content)
                if not end_match and end_idx == search_limit:
                    self.logger.warning("Scanner Scope Guard: Failed to find closure within limit. Forcing clip.")

            # #2549: the opening `<script ...>` / `<style ...>` tag is host
            # markup, not payload -- it stays in the primary segment so the host
            # language's own rules can still see it, and the embedded segment
            # starts at the tag's `>`.
            payload_start = self._embedded_payload_start(content, t, end_idx)

            if payload_start > last_idx:
                segments.append((primary_id, content[last_idx:payload_start]))

            segments.append((t["target"], content[payload_start:end_idx]))
            last_idx = end_idx

        if last_idx < len(content):
            segments.append((primary_id, content[last_idx:]))

        return segments if segments else [(primary_id, content)]

    def _find_balanced_end(self, text: str, start_pos: int, opener: str, closer: str) -> int:
        """Balanced scoping implementation for paired-bracket embedded segments."""
        depth = 0
        in_string: str | None = None
        limit = int(min(start_pos + self.EMBEDDED_LOOKAHEAD_LIMIT, len(text)))

        i = start_pos
        while i < limit:
            char = text[i]

            # 1. EXACT Escape Handling
            if char in ('"', "'", "`"):
                # Count consecutive backslashes preceding the quote
                bs_count = 0
                j = i - 1
                while j >= start_pos and text[j] == "\\":
                    bs_count += 1
                    j -= 1

                # If backslashes are EVEN, the quote is real. If ODD, it is escaped.
                if bs_count % 2 == 0:
                    if not in_string:
                        in_string = char
                    elif in_string == char:
                        in_string = None

            # 2. Scope Tracking (Only active when NOT trapped inside a string)
            elif not in_string:
                if char == opener:
                    depth += 1
                elif char == closer:
                    depth -= 1
                    if depth <= 0:
                        self.logger.debug(f"Balanced scoping closed at offset +{i - start_pos} chars.")
                        return i + 1

            i += 1

        self.logger.warning(f"Scanner Scope Guard: Failed to find balanced '{opener}{closer}'. Forcing closure.")
        return limit

    @staticmethod
    def _ml_combined_pattern() -> "re.Pattern[str]":
        """Literal shield for OCaml's `(* ... *)` family: a delimiter-shaped `(*` inside a string,
        a quoted string `{id|...|id}` or a char literal must not open or close a comment.
        OCaml strings escape with a backslash and span lines; a quote that is a type variable
        (`'a`) is not a char literal (same guard as the shared pattern)."""
        return re.compile(
            r'(?<!\\)"(?:\\.|[^"\\])*"'
            r"|\{([a-z_]{0,20})\|.{0,20000}?\|\1\}"
            r"|'(?:\\(?:x[0-9a-fA-F]{2}|[0-9]{3}|.)|[^'\\\n])'",
            re.S,
        )

    def _strip_nested_comments(
        self, text: str, family: str = "recursive_block", keep_pragmas: bool = False
    ) -> tuple[str, list[str]]:
        """
        Iterative Peel loop for recursively nested block comments (e.g. Rust/Swift/Scala,
        or Haskell via the "recursive_block_haskell" family -- #621).
        Hardened with active string-masking to prevent logic erosion.
        """
        # #386 follow-up: was "recursive_c_style" -- missed in the original
        # rename pass. Currently harmless by coincidence (the fallback default
        # below matches "recursive_block"'s real delimiters exactly today),
        # but was silently ignoring the real config, not reading it.
        delims = self.lexical_families.get(family, {}).get("delimiters", ["//", "/*", "*/"])
        if len(delims) < 3 and not (family == "recursive_block_ml" and len(delims) == 2):
            return text, []

        # recursive_block_ml (OCaml) has no line-comment token: delimiters are the block pair only.
        s_line, b_start, b_end = ("", delims[0], delims[1]) if len(delims) == 2 else (delims[0], delims[1], delims[2])
        lits = []

        # 1. Protect Strings AND single-line comments via ONE atomic pass.
        # Masking prevents the `.rfind` mathematical loop from tearing apart string literals.
        #
        # BUG FIX (#1302, found while investigating #1266): this used to be the shared
        # `LITERAL_MASK_PATTERN`'s single-quote branch, unbounded (`'(?:\\.|[^'\\])*'`),
        # matching from ANY unpaired `'` to the NEXT unrelated `'` anywhere later in the
        # file -- run as its own pass, BEFORE single-line comments were stripped. Every
        # language routed through this function has a common source of unpaired single
        # quotes that are NOT real char literals: an English contraction inside a
        # `//`/`--`/`;` comment ("it's", "don't"), Scala's Symbol literals (`'foo`, no
        # closing quote), Haskell's idiomatic trailing-apostrophe identifiers (`x'`,
        # `map'`), and Scheme's pervasive quote syntax (`'expr`) -- and the identical shape
        # recurred for the backtick branch too (Scala/Kotlin-style backtick-quoted
        # identifiers are always short, but a single stray, unpaired backtick inside an
        # ordinary comment -- a real upstream typo, confirmed on a live Kafka corpus file:
        # `// 'protected` to allow override for testing` -- paired with the next unrelated
        # backtick anywhere later, e.g. a completely separate `` `counts` `` reference).
        # Either could mask out real characters (confirmed on real corpus files: one Scala
        # file's code_stream dropped to 13.75% of its original size, one Swift file to
        # 11.06%) -- silently misclassifying real functions as "string content" before
        # `func_start` ever sees them.
        #
        # Bounding each quote branch's width (single-quote to 10 chars, matching char
        # literals; backtick to 200, matching `func_start`'s own established identifier
        # bound) closes the WORST (multi-thousand-character) cascades, but doesn't fully
        # close the gap on its own: two unrelated backtick-marked references inside
        # nearby comments (a realistic, even common, distance in real files) can still
        # fall within that same bound and falsely pair with each other. The real fix,
        # matching the same atomic-pass idiom already proven for detector.py's Mode
        # C/D/E shields and prism.py's own generic REGEX_MATRIX stripper (#1184/#1192/
        # #1222) and Mode B's `_build_brace_safe_stream` (which already includes `//`/`/*`
        # as alternatives IN the same combined pattern): fold single-line-comment
        # recognition into this SAME pass as the quote alternatives, so whichever
        # construct starts first at a given position atomically claims its whole span.
        # Since a `//` marker always appears at or before any quote character later on
        # the same physical line, the comment alternative -- being the leftmost possible
        # match start -- claims the entire line before the scanner ever reaches an
        # apostrophe/backtick inside it, regardless of how far away an unrelated
        # real quote/backtick happens to sit.
        # #2674: Scheme's char literals are `#\x` -- and `#\;` / `#\"` / `#\(` are
        # all legal (cpnanopass.ss: `(write-char #\; p)`). With `;` as the family's
        # line-comment token, the comment branch below claimed `#\;` and ate the rest
        # of the line INCLUDING its closing parens, so every paren-balanced scan
        # downstream (the Mode-B function slicer, the #2674 scope filter) was one
        # level deep for the rest of the file. Claim the literal atomically first;
        # it goes through the same mask/unmask path as a string so the code stream
        # keeps it verbatim. Bounded exactly like detector.py's _LISP_SCOPE_TOKEN.
        lisp_char_literal = r"#\\(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,31}|[^\s])|" if family == "recursive_block_lisp" else ""
        # #2504: REXX strings double their quote to escape (`'don''t'`), never
        # backslash, and cannot span lines -- the default single-quote branch
        # here is char-literal-shaped (its lookahead guard rejects any real
        # REXX string like 'ISPEXEC ...'), which would leave a `/*` inside a
        # string un-masked and let the peel loop tear the line apart. Both
        # quote branches are swapped for REXX's own morphology, line-bounded
        # so an English apostrophe inside a comment can cascade at most to its
        # own line's end (the #1302 discipline); the backtick branch is
        # dropped (no backtick syntax in REXX).
        if family == "recursive_block_ml":
            combined_pattern = self._ml_combined_pattern()
        elif family == "recursive_block_rexx":
            combined_pattern = re.compile(
                r'"(?:""|[^"\n]){0,500}"'
                r"|'(?:''|[^'\n]){0,500}'" + rf"|{re.escape(s_line)}[^\n]*",
                re.S | re.M,
            )
        else:
            # #8904: a GHC `{-# ... #-}` pragma is an annotation (the decorators contract), not prose: claim
            # it atomically, ahead of the block-comment peel, so it stays in the code stream. A `--` line
            # comment starting earlier on the line still claims it first.
            pragma = r"\{-#(?:(?!-\})[\s\S]){0,500}?#-\}|" if keep_pragmas else ""
            combined_pattern = re.compile(
                pragma
                + lisp_char_literal
                + r'(?<!\\)"(?:\\.|[^"\\])*"'
                + r"|(?<!\\)'(?![a-zA-Z_]\w*[=<>(),&|\]\s])(?:\\.|[^'\\]){0,10}'"
                + r"|(?<!\\)`(?:\\.|[^`\\]){0,200}`"
                + rf"|{re.escape(s_line)}[^\n]*",
                re.S | re.M,
            )
        string_cache: dict[str, str] = {}

        def _combined_replacer(m: re.Match) -> str:
            matched = m.group(0)
            if s_line and matched.startswith(s_line):
                lits.append(matched.strip())
                return ""
            key = f"__GALAXY_STR_MASK_{len(string_cache)}__"
            string_cache[key] = matched
            return key

        # #9423: a `//` that sits INSIDE an open block comment is not a line comment, so a closer on that
        # line (`return true; // back side*/`, common when code is commented out) must still close the block.
        # Deleting the whole line left the block unterminated and leaked the commented code. Track the block
        # depth across the gaps between atomic matches, and keep (not delete) a `//` line holding `*/` while
        # the depth is open. Only a line containing the closer pays for this.
        if s_line:
            delim_re = re.compile(re.escape(b_start) + "|" + re.escape(b_end))
            pieces: list[str] = []
            depth = 0
            pos = 0
            for m in combined_pattern.finditer(text):
                gap = text[pos : m.start()]
                for d in delim_re.finditer(gap):
                    depth = depth + 1 if d.group(0) == b_start else max(0, depth - 1)
                pieces.append(gap)
                matched = m.group(0)
                if depth > 0 and matched.startswith(s_line) and b_end in matched:
                    # Not a comment: the closer must stay visible to the peel loop.
                    for d in delim_re.finditer(matched):
                        depth = depth + 1 if d.group(0) == b_start else max(0, depth - 1)
                    pieces.append(matched)
                else:
                    pieces.append(_combined_replacer(m))
                pos = m.end()
            pieces.append(text[pos:])
            protected_code = "".join(pieces)
        else:
            protected_code = combined_pattern.sub(_combined_replacer, text)

        # --- FAST O(1) UNMASKING ROUTINE ---
        def unmask(chunk: str) -> str:
            if "__GALAXY_STR_MASK_" not in chunk:
                return chunk
            # Instantly find masks via regex and retrieve the original string via O(1) dictionary lookup
            return re.sub(
                r"__GALAXY_STR_MASK_\d+__",
                lambda match: string_cache.get(match.group(0), match.group(0)),
                chunk,
            )

        # 2. Iteratively peel nested blocks from the inside out
        safety = 0
        while b_start in protected_code and safety < self.NESTED_PEEL_LIMIT:
            # The closer is searched past the first opener: in `/*/ x */` the `*/` inside `/*/` overlaps the opener
            # (the `/` is ordinary text), and pairing it left the whole comment body in the code stream (#9461).
            end_match = re.compile(re.escape(b_end)).search(protected_code, protected_code.find(b_start) + len(b_start))
            if not end_match:
                break

            start_idx = protected_code.rfind(b_start, 0, end_match.start())
            if start_idx == -1:
                break

            block_content = protected_code[start_idx : end_match.end()]

            # Unmask any strings safely captured within the comment block using O(1) lookup
            unmasked_block = unmask(block_content)
            lits.append(unmasked_block.strip())

            # #1532: replace with an equal count of newlines rather than deleting the
            # span outright -- this used to drop every line the comment itself spanned,
            # so every function AFTER even one multi-line block comment anywhere in the
            # file got attributed to the wrong (too-early) start_line, cumulative for
            # each such comment. Mirrors the generic REGEX_MATRIX stripper's own
            # `strip_callback` (`"\n" * m.group(0).count("\n")`, this same file) and
            # detector.py's index-aligned shields, which already preserve line counts
            # the same way. Count on the UNMASKED block: a multi-line string / backtick span
            # inside the comment (a ``` fence in a KDoc) is hidden behind one mask key, and
            # counting the masked text lost its newlines (every later function anchored early).
            protected_code = (
                protected_code[:start_idx] + ("\n" * unmasked_block.count("\n")) + protected_code[end_match.end() :]
            )
            safety += 1

        if safety >= self.NESTED_PEEL_LIMIT:
            self.logger.warning(f"Nested Peel Guard triggered: Reached max iteration limit ({self.NESTED_PEEL_LIMIT}).")

        # 3. Final Logic Unmasking
        return unmask(protected_code), lits

    def _positional_jcl_comments(self, text: str) -> str:
        """Line-aligned jcl comment surface: each `//*` comment statement kept
        verbatim at its line, every other line blanked (newlines preserved)."""
        return "\n".join(line if self.JCL_COMMENT_LINE_PATTERN.match(line) else "" for line in text.split("\n"))

    def _strip_jcl_comments(self, text: str) -> tuple[str, list[str]]:
        """
        Whole-line `//*` comment stripping for JCL (#2610).

        JCL has no inline comment form this engine models -- the comment
        statement is the entire physical line, prefix-anchored at column 1 --
        so this is a pure per-line partition with no literal shielding needed
        (a `//*` mid-line is operand text, and a line not starting `//*` can
        never become a comment partway through). Line count is preserved by
        emitting an empty code line per stripped comment, mirroring
        _strip_positional_comments, so downstream spatial line numbers stay
        aligned with the raw file. JES3 control verbs (`//*MAIN` etc.) are
        excluded by JCL_COMMENT_LINE_PATTERN and stay in the code stream.
        """
        code, lits = [], []
        for line in text.split("\n"):
            if self.JCL_COMMENT_LINE_PATTERN.match(line):
                lits.append(line)
                code.append("")
            else:
                code.append(line)
        return "\n".join(code), lits

    def _strip_positional_comments(
        self, text: str, abap_mode: bool = False, cobol_mode: bool = False, bms_mode: bool = False
    ) -> tuple[str, str]:
        """Column-anchored and Inline stripping for legacy languages (COBOL/Fortran/ABAP/BMS)."""
        code, lits = [], []

        # #1898: ABAP is free-form except for its OWN column-1 `*` full-line-comment
        # rule -- it has no column-7 indicator area and no `C`/`c`/`/`/`!` column-1
        # markers at all, unlike Fortran (`C` in column 1) and COBOL (fixed-form
        # column-7 markers), which the shared POSITIONAL_ANCHORS set was built for.
        # Real ABAP class headers are conventionally written flush-left (`CLASS foo
        # DEFINITION`), so column 1 is a literal "C" -- sharing Fortran/COBOL's
        # anchor set silently erased every real class declaration as a bogus
        # comment before class_start ever ran. ABAP gets its own anchor set (just
        # `*`) and skips the column-7 check entirely.
        # The shared POSITIONAL_ANCHORS ({'*','/','C','c','!'}) is a UNION of
        # Fortran's column-1 comment markers ('C'/'c'/'!'/'*') and COBOL's
        # fixed-form indicators. COBOL's ONLY column-7 comment indicators are
        # '*' (comment) and '/' (page-eject); 'C'/'c'/'!' are Fortran-specific.
        # Feeding the full set to COBOL's column checks erased any paragraph or
        # statement whose first token began with C/c (CLEAR-*, CLOSE, COMPUTE,
        # CALL, ...) or '!' when it sat at the anchor column -- e.g. fps.cob's
        # CLEAR-ENTITIES / CLEAR-WORLD / CLEAR-FRAMEBUF paragraphs, written in
        # 6-space Area A so 'C' lands in column 7. COBOL therefore gets the
        # narrow indicator set at both column 1 and column 7; Fortran keeps the
        # full column-1 set (and no column-7 check); ABAP keeps its lone '*'.
        # #2505: BMS (HLASM macro source) is the same shape as ABAP's case: its
        # ONLY full-line comment markers are `*` in column 1 (ordinary comment)
        # and `.*` in column 1 (macro comment). The shared set's 'C'/'c'/'/'/'!'
        # would erase any real macro statement whose column-1 name field starts
        # with one of them (`CUSTMAP DFHMDI ...` -- the #1898 ABAP class-header
        # bug, verbatim), and HLASM has no inline comment marker at all
        # (trailing remarks are positional, not delimited), so bms skips the
        # inline-split step below entirely.
        if bms_mode:
            col1_anchors: set[str] = {"*"}
            col7_anchors: set[str] | None = None
        elif abap_mode:
            col1_anchors = {"*"}
            col7_anchors = None
        elif cobol_mode:
            col1_anchors = col7_anchors = {"*", "/"}
        else:
            col1_anchors = self.POSITIONAL_ANCHORS
            col7_anchors = None

        # #4392: a fixed-format line with `D` / `d` in column 7 is a debugging line: code only when
        # SOURCE-COMPUTER says WITH DEBUGGING MODE, otherwise the compiler reads it as a comment (Enterprise
        # COBOL LR, "Debugging lines"). Read as code, CBSA BANKDATA's trailing `D    DISPLAY` lines extended
        # CDW010 past its last statement.
        debug_comments: list[bool] | None = None
        if cobol_mode and ("D" in text or "d" in text):
            formats = line_formats(text)
            plain = "\n".join(ln for ln in text.split("\n") if not (len(ln) >= 7 and ln[6] in "*/"))
            if not _DEBUGGING_MODE.search(plain):
                # Columns 1-6 must be a sequence area: one unbroken field (`064000D`, the indicator may
                # touch the code), or blank -- and then column 8 is blank too (`      D    DISPLAY`). In
                # cobol-check COPYR001, written from column 1, `  02  D    PIC` holds a data name `D`
                # and `      DEPENDING ON B OF A.` a word that merely starts in column 7.
                debug_comments = [
                    f == "fixed"
                    and len(ln) >= 7
                    and ln[6] in "Dd"
                    and (" " not in ln[:6] if ln[:6].strip() else ln[7:8] in ("", " ", "\t"))
                    for ln, f in zip(text.split("\n"), formats, strict=True)
                ]

        for n, line in enumerate(text.split("\n")):
            # 1. Legacy Column-1 (Fortran/COBOL) or Column-7 (COBOL only) anchors
            # (Fixed Form). Column 7 is COBOL's indicator area ('*' = comment) --
            # real fixed-form Fortran 77 has no such convention (its only comment
            # marker is column 1; column 6 is a continuation flag, not a comment
            # one). Confirmed real (tri-comparison-ledger-sweep, fortran, 2026-08-21):
            # applying the column-7 check to Fortran too silently erased any real
            # statement whose 7th character happened to coincide with an anchor
            # char -- e.g. a 3-space-indented `   FUNCTION foo(...)` puts the 'C'
            # of FUNCTION at column 7, wiping the whole declaration line as a
            # bogus comment before func_start ever saw it (wrf/module_configure.F:353
            # `in_use_for_config`, wrf/module_domain.F:1693 `first_loc_integer`).
            if (
                (len(line) >= 1 and line[0] in col1_anchors)
                or (col7_anchors is not None and len(line) >= 7 and line[6] in col7_anchors)
                or (bms_mode and line.startswith(".*"))
                or (debug_comments is not None and debug_comments[n])
            ):
                code.append("")
                lits.append(line)
                continue

            # #2505: HLASM has no inline comment marker -- `!`, `*>` and `"`
            # are ordinary characters inside a BMS operand or INITIAL literal,
            # so the inline-split step below must never run for bms.
            if bms_mode:
                code.append(line)
                lits.append("")
                continue

            # 2. Modern Inline Fortran (!), COBOL (*>), and ABAP (") comments.
            # #259: mask string/char literals first -- per line, the same bounded
            # discipline _strip_single_line_comments adopted for #1184 -- so a
            # delimiter-shaped character INSIDE a literal (`DISPLAY "Rate *> 5%"`,
            # `PRINT *, "Warning!"`, ABAP `x = 'he said "hi"'`) isn't mistaken for
            # a real inline-comment marker, truncating the statement mid-literal
            # and leaving code_stream with a dangling unterminated quote. Every
            # other stripping path in this file already shields this way; this one
            # didn't. ABAP masks single-quote/backtick only (its `"` is the
            # comment delimiter, not a quote -- see ABAP_LITERAL_MASK_PATTERN).
            # A literal continued onto a later line via a fixed-form column-7 `-`
            # indicator is out of scope: masking is deliberately line-bounded, so
            # a delimiter in the continuation half stays unshielded (#1184).
            mask_pat = self.ABAP_LITERAL_MASK_PATTERN if abap_mode else self.LITERAL_MASK_PATTERN
            masked_line, masked_lits = self._mask_line_literals(line, mask_pat)

            if "*>" in masked_line:
                head, tail = masked_line.split("*>", 1)
                code.append(self._restore_masked_literals(head, masked_lits))
                lits.append(self._restore_masked_literals("*>" + tail, masked_lits))
            elif abap_mode and '"' in masked_line:
                head, tail = masked_line.split('"', 1)
                code.append(self._restore_masked_literals(head, masked_lits))
                lits.append(self._restore_masked_literals('"' + tail, masked_lits))
            elif not abap_mode and "!" in masked_line:
                # #1911: `!` has no comment meaning in ABAP at all (its only
                # real markers are `*` in column 1 and `"` inline) -- it's
                # the classic ABAP formal-parameter-name escape prefix
                # (`!iv_url TYPE string`), extremely common in every method
                # signature's IMPORTING/EXPORTING/CHANGING clause. Without
                # this gate every `!param` line was truncated at the `!`,
                # erasing the parameter name and its TYPE clause.
                head, tail = masked_line.split("!", 1)
                code.append(self._restore_masked_literals(head, masked_lits))
                lits.append(self._restore_masked_literals("!" + tail, masked_lits))
            else:
                code.append(line)
                lits.append("")

        return "\n".join(code), "\n".join(lits)

    # #9444: PHP tags. An open tag starts PHP mode (`<? ` short tag only before whitespace, never `<?xml`).
    _PHP_OPEN_TAG = re.compile(r"<\?(?:php(?![A-Za-z0-9_])|=|(?=[ \t\r\n]))")
    # PHP-mode tokens that can hide a `?>`: heredoc, strings, block comment, then a line comment that stops BEFORE `?>`
    # (a `?>` ends a `//` or `#` comment), then the close tag itself (group 1).
    _PHP_MODE_SCAN = re.compile(
        r"<<<[ \t]*(?:'[A-Za-z_]\w*'|\"?[A-Za-z_]\w*\"?)[ \t]*\n.*?\n[ \t]*[A-Za-z_]\w*\b"
        r"|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|`(?:[^`\\]|\\.)*`|/\*.*?\*/"
        r"|(?://|#(?!\[))[^\n]*?(?=\?>|\n|$)|(\?>)",
        re.S,
    )

    def _blank_php_inline_html(self, text: str) -> str:
        """#9444: text outside `<?php ... ?>` is output, not code. Blank it to spaces (newlines kept, so every
        line number and offset is unchanged). A file with no open tag is a bare PHP fragment: left as is."""
        m = self._PHP_OPEN_TAG.search(text)
        if m is None:
            return text
        out: list[str] = []
        pos = 0
        while m is not None:
            out.append(re.sub(r"[^\n]", " ", text[pos : m.start()]))
            close = None
            for tok in self._PHP_MODE_SCAN.finditer(text, m.end()):
                if tok.group(1):
                    close = tok
                    break
            if close is None:
                out.append(text[m.start() :])
                return "".join(out)
            out.append(text[m.start() : close.end()])
            pos = close.end()
            m = self._PHP_OPEN_TAG.search(text, pos)
        out.append(re.sub(r"[^\n]", " ", text[pos:]))
        return "".join(out)

    def _guard_metadata_signal(self, content: str, lang_id: str = "") -> tuple[str, str]:
        """Protects shebangs and preprocessor headers from the stripping engine."""
        lines = content.split("\n", 1)
        if not lines:
            return "", ""

        first = lines[0]
        # #9445: in PHP only the `<?php` tag is guarded; a comment after it on line 1 is stripped like any other.
        if lang_id == "php" and first.startswith("<?php") and not first[5:6].isalnum() and first[5:6] != "_":
            return "<?php", content[5:]
        # Explicit guard for #! and early PHP/XML execution tags
        if first.startswith(("#!", "<?php", "<?xml")):
            return first + "\n", lines[1] if len(lines) > 1 else ""

        return "", content

    def _strip_single_line_comments(self, text: str, lang_id: str) -> tuple[str, str]:
        """
        Single-line comment stripper for the "line_exclusive" family, driven
        by each language's own real delimiter list (see
        _compile_single_line_delimiter_patterns) rather than one guess
        shared across the whole family. #697: this used to hardcode
        `#|--|;|//`, which incorrectly included `--` (never a configured
        line_exclusive delimiter). #1193: a shared delimiter list across all
        ~20 member languages was its own bug (`;`/`%` falsely truncating
        code in languages that don't use them as comment markers), and the
        delimiter search ran directly against raw text with zero string-
        literal shielding, so a delimiter character appearing INSIDE a
        string literal (e.g. Python's `"SELECT 1;"`) truncated the literal
        itself.

        Masks string/char literals with LITERAL_MASK_PATTERN before
        searching for the delimiter -- but PER LINE, not as one pass over
        the whole multi-line text. Masking the whole text in one pass
        reopens the exact hazard #1184 just fixed elsewhere: an unmatched
        quote inside a real comment (e.g. "# don't stop") pairs with a real
        string's quote many lines later and the mask swallows every real
        line of code in between. Bounding the mask to one line at a time
        means a stray quote can, at worst, mis-pair with another quote on
        that SAME line -- always fully recoverable on restore -- and can
        never reach into a different line.

        #1271: the one deliberate exception to "never reach into a
        different line" above -- a literal that opens on one line and only
        closes on a LATER one via backslash-newline continuation (legal in
        both Ruby and Python). Without tracking that, the continuation
        line(s) look like fresh code to this per-line scan, and a comment-
        delimiter-shaped token inside them (Ruby's `#{...}` string
        interpolation, most visibly) gets misread as a real comment,
        corrupting everything after it. Carrying the open quote char
        forward is safe against reintroducing #1184's hazard specifically
        because the carry is only ever opened from the CODE portion of a
        line (never the comment portion, split off first below) -- a stray
        quote inside a real comment can still only mis-pair within that
        same line, exactly as #1184 intended.

        Gated to `lang_id in ("python", "micropython", "embedded_python", "ruby")` --
        the same set already routed through `_strip_python_docstrings` above, whose
        `"`/`'` are always genuine string delimiters. Confirmed unsafe to
        widen to the rest of the "line_exclusive" family: Perl's `y///`,
        `tr///`, `s///`, and `m//` quote-like operators can contain a bare
        `"`/`'` that is NOT a string delimiter at all (e.g. `y/"//d`, a
        real idiom that transliterates away literal double-quotes) --
        without the gate, that bare quote false-opened a carry that
        persisted for hundreds of lines until an unrelated later quote
        happened to close it, corrupting every real comment in between
        (confirmed via language-crucible's perl/mojo/Template.pm).
        """
        pattern = self.SINGLE_LINE_DELIMITER_PATTERNS.get(lang_id) or re.compile(r"(?!)")
        carry_aware = lang_id in ("python", "micropython", "embedded_python", "ruby", "shell")
        code, comments = [], []
        carry_quote: str | None = None

        mask_perl = None
        if lang_id == "perl":
            perl_bare_regex_preceding = re.compile(
                r"(?:(?:=~|!~|\(|,|;|\{|&&|\|\|)[ \t]*$)|(?:\b(?:if|unless|while|split|grep|map|return)[ \t]+$)"
            )
            perl_candidate_pattern = re.compile(r"\b(?:qw|qq|qx|qr|tr|q|m|s|y)[ \t]*[\{/]|/")

            def _mask_perl_line(line: str, masked_literals: list[str]) -> str:
                pos = 0
                parts = []
                while pos < len(line):
                    match = perl_candidate_pattern.search(line, pos)
                    if not match:
                        parts.append(line[pos:])
                        break
                    start = match.start()
                    parts.append(line[pos:start])
                    matched_str = match.group(0)
                    is_brace_op = matched_str.endswith("{")
                    is_slash_op = matched_str.endswith("/") and len(matched_str) > 1
                    is_bare_slash = matched_str == "/"
                    if is_bare_slash and not perl_bare_regex_preceding.search(line[:start]):
                        parts.append("/")
                        pos = start + 1
                        continue
                    op_start_idx = start
                    if is_brace_op:
                        depth = 1
                        idx = match.end()
                        while idx < len(line):
                            ch = line[idx]
                            if ch == "\\":
                                idx += 2
                                continue
                            if ch == "{":
                                depth += 1
                            elif ch == "}":
                                depth -= 1
                                if depth == 0:
                                    break
                            idx += 1
                        op_keyword = matched_str[:-1].strip()
                        end_idx = min(idx + 1, len(line))
                        if op_keyword in ("s", "tr", "y") and end_idx < len(line):
                            ws_match = re.match(r"[ \t]*", line[end_idx:])
                            ws_len = len(ws_match.group(0)) if ws_match else 0
                            second_start = end_idx + ws_len
                            if second_start < len(line) and line[second_start] == "{":
                                depth = 1
                                idx2 = second_start + 1
                                while idx2 < len(line):
                                    ch = line[idx2]
                                    if ch == "\\":
                                        idx2 += 2
                                        continue
                                    if ch == "{":
                                        depth += 1
                                    elif ch == "}":
                                        depth -= 1
                                        if depth == 0:
                                            break
                                    idx2 += 1
                                end_idx = min(idx2 + 1, len(line))
                        span_text = line[op_start_idx:end_idx]
                        masked_literals.append(span_text)
                        parts.append(f"__MASK_{len(masked_literals) - 1}__")
                        pos = end_idx
                    else:
                        idx = match.end()
                        while idx < len(line):
                            ch = line[idx]
                            if ch == "\\":
                                idx += 2
                                continue
                            if ch == "/":
                                break
                            idx += 1
                        end_idx = min(idx + 1, len(line))
                        op_keyword = matched_str[:-1].strip() if is_slash_op else ""
                        if op_keyword in ("s", "tr", "y") and end_idx < len(line):
                            idx2 = end_idx
                            while idx2 < len(line):
                                ch = line[idx2]
                                if ch == "\\":
                                    idx2 += 2
                                    continue
                                if ch == "/":
                                    break
                                idx2 += 1
                            end_idx = min(idx2 + 1, len(line))
                        span_text = line[op_start_idx:end_idx]
                        masked_literals.append(span_text)
                        parts.append(f"__MASK_{len(masked_literals) - 1}__")
                        pos = end_idx
                return "".join(parts)

            mask_perl = _mask_perl_line

        # #1954: split on real newlines only. str.splitlines() also breaks
        # on vertical tab, form feed, the file/group/record separators, NEL
        # and the Unicode line/paragraph separators -- so a form feed inside
        # a comment (Cosmopolitan libc's ape.S uses form feed as a page-break
        # idiom) turned into a literal newline on rejoin, drifting every
        # downstream start_line by the running count of such characters.
        # CR / CRLF is still normalised the way splitlines() did.
        normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
        for line in normalized_text.split("\n"):
            head = ""
            if carry_quote is not None:
                close_pattern = self.CARRY_QUOTE_CLOSE_PATTERNS[carry_quote]
                m = close_pattern.match(line)
                if not m:
                    # Still inside the carried-over literal for its entire
                    # length -- not code to search for a delimiter at all.
                    code.append(line)
                    continue
                head, line, carry_quote = line[: m.end()], line[m.end() :], None

            masked_line, masked_literals = self._mask_line_literals(line)

            if mask_perl is not None:
                masked_line = mask_perl(masked_line, masked_literals)

            if pattern.search(masked_line):
                parts = pattern.split(masked_line, 1)
                code_part = parts[0]
                comment_part = parts[1] + (parts[2] if len(parts) > 2 else "")
            else:
                code_part = masked_line
                comment_part = None

            if carry_aware:
                # Only the code portion (never comment_part) may open a new
                # carry -- see the docstring note above on why this can't
                # reintroduce #1184.
                tail_match = self.UNTERMINATED_QUOTE_TAIL_PATTERN.search(code_part)
                if tail_match:
                    # Everything from the unpaired quote to end-of-line is
                    # the (so-far) unterminated literal's own text.
                    masked_literals.append(code_part[tail_match.start() :])
                    code_part = code_part[: tail_match.start()] + f"__MASK_{len(masked_literals) - 1}__"
                    carry_quote = tail_match.group(0)

            code.append(head + self._restore_masked_literals(code_part, masked_literals))
            if comment_part is not None:
                comments.append(self._restore_masked_literals(comment_part, masked_literals))

        return "\n".join(code), "\n".join(comments)

    def _mask_line_literals(self, line: str, pattern: str | None = None) -> tuple[str, list[str]]:
        """Replaces each string/char literal on a single line with a `__MASK_N__` placeholder, returning the masked line and the literals in match order. `pattern` overrides the default LITERAL_MASK_PATTERN (e.g. #259's ABAP mask, which must not treat `"` as a quote)."""
        masked_literals: list[str] = []

        def shield_callback(m: re.Match) -> str:
            masked_literals.append(m.group(0))
            return f"__MASK_{len(masked_literals) - 1}__"

        return re.sub(pattern or self.LITERAL_MASK_PATTERN, shield_callback, line), masked_literals

    def _restore_masked_literals(self, masked: str, masked_literals: list[str]) -> str:
        """Reverses _mask_line_literals, substituting each `__MASK_N__` placeholder back for its original literal text."""
        prev = None
        while masked != prev:
            prev = masked
            masked = re.sub(r"__MASK_(\d+)__", lambda m: masked_literals[int(m.group(1))], masked)
        return masked
