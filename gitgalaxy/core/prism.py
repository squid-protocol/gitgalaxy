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

from gitgalaxy.core import literal_shields
from gitgalaxy.core.cobol_source_format import blank_identification_area, blank_sequence_area, line_formats
from gitgalaxy.standards.language_standards import COMPILED_HANDSHAKE_REGISTRY, LENS_CONFIG, PRISM_CONFIG
from gitgalaxy.standards.language_standards._prism_c_family import (
    C_FAMILY_QUIRKS,
    REGEX_LITERAL_PATTERN,
    CFamilyComments,
)
from gitgalaxy.standards.language_standards._prism_c_family import (
    CPP_CHAR_LITERAL_PATTERN as CPP_CHAR_LITERAL_PATTERN,
)
from gitgalaxy.standards.language_standards._prism_c_family import (
    CPP_DIGIT_SEPARATED_NUMBER_PATTERN as CPP_DIGIT_SEPARATED_NUMBER_PATTERN,
)
from gitgalaxy.standards.language_standards._prism_c_family import CPP_LANG_IDS as CPP_LANG_IDS
from gitgalaxy.standards.language_standards._prism_c_family import (
    CPP_LITERAL_MASK_PATTERN as CPP_LITERAL_MASK_PATTERN,
)
from gitgalaxy.standards.language_standards._prism_nested import NESTED_FAMILIES, NestedComments
from gitgalaxy.standards.language_standards._prism_scripting import SCRIPTING_QUIRKS, ScriptingComments

# ==============================================================================
# GitGalaxy Phase 2: Payload & Surface Splitter (The Prism)
# Strategy Protocol: Safe Delimiter Extraction & Format Bypasses
# ==============================================================================

# #7444: the per-language comment quirks live in family modules beside the language profiles
# (`language_standards/_prism_c_family.py`, `_prism_scripting.py`, `_prism_nested.py`). Each family
# answers through a table of hook names per language id, merged here; the Prism resolves a hook by
# name on itself (so a test's monkeypatch of the method still applies). The hooks:
#   file_prepass    content -> content, before the metadata guard (both streams)
#   header_comment  a `#!` header -> its comment text; the header becomes a blank line
#   pre_strip       ordered tuple of text -> (text, literals) passes, before the family routing
#   segment_strip   text -> (code, literals): the language's whole code-stream stripper
#   positional      text -> positional comment stream for the language's segments
#   pattern         (lang_id, family) -> the generic comment pattern
QUIRK_HOOKS: frozenset[str] = frozenset(
    {"file_prepass", "header_comment", "pre_strip", "segment_strip", "positional", "pattern"}
)

# JCL is nominally line_exclusive with an (intentionally) empty delimiter list: its `//*` comment
# statements are stripped and positioned by the host's own JCL methods (#2610).
_MAINFRAME_QUIRKS: dict[str, dict[str, Any]] = {
    "jcl": {"segment_strip": "_strip_jcl_comments", "positional": "_positional_jcl_comments"},
}


def _merge_quirks(*tables: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """One table per language id; a language answers to exactly one family, and only named hooks."""
    merged: dict[str, dict[str, Any]] = {}
    for table in tables:
        for lang_id, hooks in table.items():
            if lang_id in merged:
                raise ValueError(f"prism quirks: {lang_id!r} is claimed by two families")
            unknown = set(hooks) - QUIRK_HOOKS
            if unknown:
                raise ValueError(f"prism quirks: {lang_id!r} names unknown hooks {sorted(unknown)}")
            merged[lang_id] = hooks
    return merged


# #10128: Ada's `'` is also the attribute and qualified-expression tick (`X'First`, `T'(..)`), so the shared shield,
# which pairs `'...'` as a string, left the `--` comments between two ticks in the code stream. Only a string (one
# line, `""` is a quote) and the character literal `'"'` can hide what a stripper looks for: no other character
# literal opens a string or holds `--`, so every other `'` is plain text.
_ADA_LITERAL_MASK_PATTERN = r"""("(?:""|[^"\n])*"|'"')"""

# #9640: a zig multiline-string line (`\\` at line start or after a blank, to end of line) is data, so its `//` is not a
# comment. Matched beside the shared shield, as the detector's own literal shield does (#6435).
_ZIG_MULTILINE_LINE_PATTERN = r"(?:^|(?<=[ \t]))\\\\[^\n]*"

# #10128: a perl `#` that is code, not a comment start. `$#a` / `$#{..}` / `$#$r` is an array's last index (`$$#` is
# the process id, then a comment). A match, quote or substitution may use `#` as its delimiter, or hold one between
# `!`, `|` or `,` delimiters (the comma forms need a `=~` / `!~` binding). Each body segment ends at its own
# delimiter, so matching stays linear.
_PERL_BODY = r"(?:[^{0}\\\n]|\\.)*{0}"
# Not a variable, method, hash key or the tail of a word before the operator's name.
_PERL_NO_OPERATOR_BEFORE = r"(?<![\w$@%&*:#>\-])"
_PERL_ONE_PART = "(?:m|q|qq|qw|qx|qr)"
_PERL_HASH_CODE_PATTERN = re.compile(
    "|".join(
        [r"(?<!\$)\$#(?=[\w{$:+\-])"]
        + [
            r"(?<=[=!]~)[ \t]*" + names + r"[ \t]*," + _PERL_BODY.format(",") * parts
            for names, parts in (("(?:m|qr)", 1), ("(?:s|tr|y)", 2))
        ]
        + [
            _PERL_NO_OPERATOR_BEFORE + names + d + _PERL_BODY.format(d) * parts
            for d in ("#", "!", "\\|")
            for names, parts in ((_PERL_ONE_PART, 1), ("(?:s|tr|y)", 2))
        ]
        + [
            _PERL_NO_OPERATOR_BEFORE
            + _PERL_ONE_PART
            + re.escape(o)
            + r"(?:[^\\\n"
            + re.escape(c)
            + r"]|\\.)*"
            + re.escape(c)
            for o, c in (("[", "]"), ("(", ")"), ("<", ">"))
        ]
    )
)
_ADA_QUIRKS: dict[str, dict[str, Any]] = {"ada": {"pattern": "_ada_comment_pattern"}}

LANGUAGE_QUIRKS: dict[str, dict[str, Any]] = _merge_quirks(
    C_FAMILY_QUIRKS, SCRIPTING_QUIRKS, _MAINFRAME_QUIRKS, _ADA_QUIRKS
)
_NO_QUIRKS: dict[str, Any] = {}

# #4392: `SOURCE-COMPUTER. ... WITH DEBUGGING MODE` turns column-7 `D` lines into code.
# #9640: languages whose line-comment pass skips a line that starts inside a multi-line literal (heredoc, multi-line string)
_MULTILINE_LITERAL_LANGS = frozenset(
    {
        "shell",
        "perl",
        "ruby",
        "elixir",
        "julia",
        "r",
        "erlang",
        "hcl",
        "crystal",
        "nim",
        "tcl",
        "nix",
        "dockerfile",
        "yaml",
    }
)
_IN_LITERAL = (literal_shields.MASK_DELIM, literal_shields.MASK_STRING)

_DEBUGGING_MODE = re.compile(r"(?<![\w-])DEBUGGING[ \t\n]+MODE(?![\w-])", re.I)


def extract_mitigations(content: str) -> list[str]:
    """The rule names of a file's inline `galaxyscope:ignore` directives. A delta scan calls this for unchanged files
    too: the directives are not stored in a baseline, and their risk is recomputed."""
    return [m.group(1).lower() for m in re.finditer(r"galaxyscope:ignore\s+([a-zA-Z0-9_-]+)", content, re.IGNORECASE)]


# #9554: an HTML comment runs to its `-->`, or to the end of the file when unclosed (linear: one lazy scan)
_HTML_COMMENT_SPAN = re.compile(r"<!--.*?(?:-->|\Z)", re.S)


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


class Prism(CFamilyComments, ScriptingComments, NestedComments):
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

        # #259: ABAP's `"` is a comment delimiter, never a string quote (its literals are `'...'`, `` `...` `` and
        # `|...|` templates); ABAP's inline split is `_abap_comment_start`, not a masking regex.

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
            q: re.compile(rf"\A(?:\\.|[^{re.escape(q)}\\])*{re.escape(q)}") for q in ('"', "'", "`")
        }

        # --- TIER 2: REGEX PRE-COMPILATION ---
        self.REGEX_MATRIX: dict[str, re.Pattern] = self._compile_regex_matrix()
        # #7444: each family compiles its own matrices (C++ / splice / Annex B / regex-literal; PHP, Lua).
        self._compile_c_family_matrices()
        self._compile_scripting_patterns()
        self.ADA_REGEX_MATRIX = self._compile_regex_matrix(literal_pattern=_ADA_LITERAL_MASK_PATTERN)
        self.ZIG_LITERAL_MASK_PATTERN = f"{_ZIG_MULTILINE_LINE_PATTERN}|{self.LITERAL_MASK_PATTERN}"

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

        quirks = LANGUAGE_QUIRKS.get(primary_lang, _NO_QUIRKS)
        if "file_prepass" in quirks:
            content = getattr(self, quirks["file_prepass"])(content)  # PHP inline HTML, #9444

        # 1. METADATA GUARD
        header, body = self._guard_metadata_signal(content, primary_lang)

        # 2. STATE INITIALIZATION
        code_parts: list[str] = []
        comment_parts: list[str] = []

        # #9451 (javascript / typescript) / #9462 (shell): a first-line `#!` is a comment, so it
        # belongs to the comment surface (see each family's `header_comment` hook).
        if "header_comment" in quirks and header.startswith("#!"):
            hashbang_comment = getattr(self, quirks["header_comment"])(header)
            if hashbang_comment:
                comment_parts.append(hashbang_comment)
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
            prepass = LANGUAGE_QUIRKS.get(primary_lang, _NO_QUIRKS).get("file_prepass")
            if prepass:
                content = getattr(self, prepass)(content)  # PHP inline HTML, #9444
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

        # ruby (`=begin` / `__END__`), perl (POD) and jcl (`//*` statements, which also feed the
        # function-grain comment rules and header-comment detection): the language's own stream.
        positional = LANGUAGE_QUIRKS.get(lang_id, _NO_QUIRKS).get("positional")
        if positional:
            return getattr(self, positional)(text)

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
        line_mask = self.ZIG_LITERAL_MASK_PATTERN if lang_id == "zig" else None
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
        # #9640: the same literal mask as `_strip_single_line_comments`, so heredoc / multi-line string text is no
        # comment here either.
        lit_mask = (
            literal_shields.literal_mask(normalized_text, lang_id) if lang_id in _MULTILINE_LITERAL_LANGS else None
        )
        next_off = 0
        for line in normalized_text.split("\n"):
            line_off, next_off = next_off, next_off + len(line) + 1
            if (
                lit_mask is not None
                and carry_quote is None
                and line
                and self._mask_decides_line(lit_mask, line_off, line, quotes_in_literals=lang_id == "ruby")
            ):
                cut = self._mask_comment_cut(lit_mask, line_off, line)
                out.append(line[cut:] if cut >= 0 else "")
                continue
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

            masked_line, masked_literals = self._mask_line_literals(line, line_mask)

            if lang_id == "perl":
                masked_line = _mask_perl_line_positional(masked_line, masked_literals)
                masked_line = self._mask_perl_hash_code(masked_line, masked_literals)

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

    def _strip_segment_comments(self, text: str, lang_id: str, family: str) -> tuple[str, str]:
        """Surgically strips documentation using an ordered, additive pipeline."""
        lits = []

        # 1. PRE-PROCESSING: Extract documentation surface BEFORE any early returns
        # (docstrings, Ruby block spans, PHP string mass, here-strings, triple-quoted strings, `/* */`
        # blocks: each family's `pre_strip` hooks, in order).
        quirks = LANGUAGE_QUIRKS.get(lang_id, _NO_QUIRKS)
        for pre_strip in quirks.get("pre_strip", ()):
            text, pre_lits = getattr(self, pre_strip)(text)
            lits.extend(pre_lits)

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

        if "segment_strip" in quirks:
            # #2610: jcl is nominally line_exclusive but its delimiter list is
            # (correctly) empty -- see JCL_COMMENT_LINE_PATTERN's construction
            # note. Without this branch, every `//*` comment line stayed in the
            # code stream, so jcl's comment surface (doc/ownership/debt rules,
            # doc_loc) was structurally dead engine-wide.
            code, seg_lits = getattr(self, quirks["segment_strip"])(text)
            lits.extend(seg_lits)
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
        hook = LANGUAGE_QUIRKS.get(lang_id, _NO_QUIRKS).get("pattern")
        if hook:
            return getattr(self, hook)(lang_id, family)
        return self.REGEX_MATRIX.get(family)

    def _ada_comment_pattern(self, _lang_id: str, family: str) -> re.Pattern | None:
        """#10128: the family matrix with Ada's literal shield (`_ADA_LITERAL_MASK_PATTERN`)."""
        return self.ADA_REGEX_MATRIX.get(family)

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
            # download_strategy.rb `fetch` ran 239 lines). Crystal and elixir share ruby's `#{}`
            # interpolation: a nested `"#{a}"` inside a hole, or a `#{}` inside a `/regex/` or `~r//`,
            # cut the line the same way (crystal http/client.cr `"Basic #{enc("#{u}:#{p}")}"` left an
            # open hole that blanked the next 51 lines under the literal shield, literal-shields batch 2).
            if token == "#" and lang_id in ("ruby", "crystal", "elixir"):  # noqa: S105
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

        # #9554: a `<script>` / `<style>` inside a multi-line `<!-- -->` comment is comment text; splitting there
        # leaves the `<!--` and its `-->` in different host segments, so neither half strips.
        comment_spans = (
            [(m.start(), m.end()) for m in _HTML_COMMENT_SPAN.finditer(content)]
            if primary_id == "html" and triggers
            else []
        )

        for t in triggers:
            if t["start"] < last_idx:
                continue
            if any(cs >= last_idx and cs < t["start"] < ce for cs, ce in comment_spans):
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

        # ABAP string templates (`|...{ expr }...|`): the `{ }` hole of a template may run onto later lines,
        # so the scanner's state (the template/hole stack) is carried from one line to the next.
        abap_stack: list[str] = []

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
            # didn't. ABAP takes its own path above (`_abap_comment_start`: its `"`
            # is the comment delimiter, and a `|...|` template's hole can span lines).
            # A literal continued onto a later line via a fixed-form column-7 `-`
            # indicator is out of scope: masking is deliberately line-bounded, so
            # a delimiter in the continuation half stays unshielded (#1184).
            if abap_mode:
                # A `"` inside a `'...'` text field, a `` `...` `` string or the text of a `|...|` template is a
                # character, not the inline comment marker; inside a template's `{ }` hole the code rules apply
                # again (#9640 follow-up: a `"` in `|... "{ x }"|` used to cut the line, dropping the hole's code).
                cut = self._abap_comment_start(line, abap_stack)
                if cut < 0:
                    code.append(line)
                    lits.append("")
                else:
                    code.append(line[:cut])
                    lits.append(line[cut:])
                continue
            mask_pat = self.LITERAL_MASK_PATTERN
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

    @staticmethod
    def _abap_comment_start(line: str, stack: list[str]) -> int:
        """Index of the `"` that starts an ABAP inline comment on `line`, or -1.

        `stack` is the open template / hole nesting carried in from the previous line and updated in place:
        "|" = inside a template's text, "{" = inside a `{ }` hole (code). ABAP rules (SAP keyword documentation,
        "Literals" and "String Templates"): a text field `'...'` doubles `''`, a string `` `...` `` doubles
        ` `` `, neither spans a line; a template's text escapes `\\|`, `\\{`, `\\}`, `\\\\` and ends at the line
        end (only a hole may continue onto the next line); a `"` is a comment only in code. An unterminated
        `'`/`` ` `` is left as code (the old masking regex did the same), so a later `"` still cuts."""
        i, n = 0, len(line)
        while i < n:
            ch = line[i]
            if stack and stack[-1] == "|":  # template text
                if ch == "\\":
                    i += 2
                    continue
                if ch == "{":
                    stack.append("{")
                elif ch == "|":
                    stack.pop()
                i += 1
                continue
            # code (top level or inside a hole)
            if ch == '"':
                return i
            if ch in "'`":
                j = line.find(ch, i + 1)
                while j != -1 and j + 1 < n and line[j + 1] == ch:  # doubled delimiter
                    j = line.find(ch, j + 2)
                if j != -1:
                    i = j + 1
                    continue
            elif ch == "|":
                stack.append("|")
            elif ch == "}" and stack and stack[-1] == "{":
                stack.pop()
            elif ch == "{" and stack:
                stack.append("{")  # a brace inside a hole (rare; keeps the nesting honest)
            i += 1
        # a template's text never continues onto the next line: drop text levels left open at the line end
        while stack and stack[-1] == "|":
            stack.pop()
        if len(stack) > 12:  # a runaway hole stack is not ABAP; start the next line clean
            stack.clear()
        return -1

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
        line_mask = self.ZIG_LITERAL_MASK_PATTERN if lang_id == "zig" else None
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
        # #9640: a line that STARTS inside a literal a previous line opened (a heredoc body, a multi-line string)
        # is data up to the literal's close; a `#` there is not a comment.
        lit_mask = (
            literal_shields.literal_mask(normalized_text, lang_id) if lang_id in _MULTILINE_LITERAL_LANGS else None
        )
        line_off = 0
        for line in normalized_text.split("\n"):
            head = ""
            if (
                lit_mask is not None
                and carry_quote is None
                and line
                and self._mask_decides_line(lit_mask, line_off, line, quotes_in_literals=lang_id == "ruby")
            ):
                # The mask decides the whole line (an unquoted heredoc body has `${x}` interpolation spans
                # classed as code, so the literal is not a clean prefix): the first comment-class character
                # is the real comment start, and no comment-class character means the line is all data.
                # The legacy quote-carry below must not see such a line: a `"` inside the data would open a
                # bogus carry and run the enclosing function to end of file.
                cut = self._mask_comment_cut(lit_mask, line_off, line)
                if cut < 0:
                    code.append(line)
                else:
                    code.append(line[:cut])
                    comments.append(line[cut:])
                line_off += len(line) + 1
                continue
            if carry_quote is not None:
                close_pattern = self.CARRY_QUOTE_CLOSE_PATTERNS[carry_quote]
                m = close_pattern.match(line)
                if not m:
                    # Still inside the carried-over literal for its entire
                    # length -- not code to search for a delimiter at all.
                    code.append(line)
                    line_off += len(line) + 1
                    continue
                head, line, carry_quote = line[: m.end()], line[m.end() :], None

            masked_line, masked_literals = self._mask_line_literals(line, line_mask)

            if mask_perl is not None:
                masked_line = mask_perl(masked_line, masked_literals)
                masked_line = self._mask_perl_hash_code(masked_line, masked_literals)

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
            line_off += len(head) + len(line) + 1

        return "\n".join(code), "\n".join(comments)

    @staticmethod
    def _mask_decides_line(lit_mask: bytearray, line_off: int, line: str, quotes_in_literals: bool = False) -> bool:
        """True when the literal mask must cut this line: it starts inside a literal, or a literal on the line holds a `#` the legacy per-line search would read as a comment (`%w[a # TODO]`, `~s(a # TODO)`, #9640).
        With `quotes_in_literals` (Ruby, #10128) also when a quote is no string delimiter: inside a regex, %-literal, `?'` or another string, or the `$'` global. The per-line quote reading would open a false string there and cut a later `#` inside a real one."""
        span = lit_mask[line_off : line_off + len(line)]
        if span[0] in _IN_LITERAL:
            return True
        if quotes_in_literals and any(
            c in "\"'`"
            and (
                span[i] == literal_shields.MASK_STRING
                or (span[i] == literal_shields.MASK_CODE and line[i - 1 : i] == "$")
            )
            for i, c in enumerate(line)
        ):
            return True
        if "#" not in line:
            return False
        return any(line[i] == "#" and span[i] in _IN_LITERAL for i in range(len(line)))

    @staticmethod
    def _mask_comment_cut(lit_mask: bytearray, line_off: int, line: str) -> int:
        """Index in `line` of the first comment-class character of the literal mask, or -1 when the line has none."""
        span = lit_mask[line_off : line_off + len(line)]
        return span.find(literal_shields.MASK_COMMENT)

    def _mask_line_literals(self, line: str, pattern: str | None = None) -> tuple[str, list[str]]:
        """Replaces each string/char literal on a single line with a `__MASK_N__` placeholder, returning the masked line and the literals in match order. `pattern` overrides the default LITERAL_MASK_PATTERN (e.g. #259's ABAP mask, which must not treat `"` as a quote)."""
        masked_literals: list[str] = []

        def shield_callback(m: re.Match) -> str:
            masked_literals.append(m.group(0))
            return f"__MASK_{len(masked_literals) - 1}__"

        return re.sub(pattern or self.LITERAL_MASK_PATTERN, shield_callback, line), masked_literals

    def _mask_perl_hash_code(self, masked: str, masked_literals: list[str]) -> str:
        """Shields a perl `#` that is code (`$#a`, `m,a#b,`) so the line-comment split does not cut there (#10128)."""

        def shield_callback(m: re.Match) -> str:
            masked_literals.append(m.group(0))
            return f"__MASK_{len(masked_literals) - 1}__"

        return _PERL_HASH_CODE_PATTERN.sub(shield_callback, masked)

    def _restore_masked_literals(self, masked: str, masked_literals: list[str]) -> str:
        """Reverses _mask_line_literals, substituting each `__MASK_N__` placeholder back for its original literal text."""
        prev = None
        while masked != prev:
            prev = masked
            masked = re.sub(r"__MASK_(\d+)__", lambda m: masked_literals[int(m.group(1))], masked)
        return masked
