# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Prism's scripting-language comment quirks (#7444): Python / Ruby docstrings, Ruby block spans, Perl POD, PHP
inline HTML and `#` comments, PowerShell here-strings, Groovy triple-quoted strings, Lua long brackets, shell shebang.

`ScriptingComments` is a mixin of `gitgalaxy.core.prism.Prism`; each language answers through `SCRIPTING_QUIRKS` (hook
name per language, resolved on the Prism instance), so a new scripting quirk edits this file, not prism.py. Never import
prism from here (prism imports this module).
"""

import logging
import re
from typing import TYPE_CHECKING, Any


class ScriptingComments:
    """Scripting-language comment hooks of the Prism (see `SCRIPTING_QUIRKS`)."""

    if TYPE_CHECKING:
        logger: logging.Logger
        LITERAL_MASK_PATTERN: str
        PHP_HEREDOC_PATTERN: re.Pattern
        REGEX_MATRIX: dict[str, re.Pattern]

        def _strip_single_line_comments_positional(self, text: str, lang_id: str) -> str:
            """Defined on Prism."""

    def _compile_scripting_patterns(self) -> None:
        """Compiles the scripting-language comment patterns (called once from `Prism.__init__`)."""
        # #9443: PHP also has `#` line comments (`#[` is an attribute, not one).
        self.PHP_COMMENT_PATTERN = re.compile(
            rf"{self.LITERAL_MASK_PATTERN}|(//[^\n]*|#(?!\[)[^\n]*|/\*.*?\*/)", re.S | re.M
        )
        # #9449: Lua's leveled long comments (`--[=[ ... ]=]`, any level) close only on the
        # same level, which the shared `multi_style_dash` fixed delimiters cannot express.
        # Same group contract as REGEX_MATRIX (group 1 shield, group 2 comment); selected in
        # `_generic_family_pattern`, so the code and positional comment streams agree.
        self.LUA_REGEX_MATRIX: dict[str, re.Pattern] = self._compile_lua_matrix()

    def _php_comment_pattern(self, lang_id: str, family: str) -> re.Pattern | None:
        """The generic comment pattern for a PHP segment: `//`, `#` and `/* */` (#9443)."""
        if lang_id == "php" and family == "standard_block":
            return self.PHP_COMMENT_PATTERN
        return self.REGEX_MATRIX.get(family)

    def _lua_comment_pattern(self, lang_id: str, family: str) -> re.Pattern | None:
        """The generic comment pattern for a Lua segment: leveled long comments (#9449)."""
        if lang_id == "lua" and family == "multi_style_dash":
            lua_pattern = self.LUA_REGEX_MATRIX.get(family)
            if lua_pattern is not None:
                return lua_pattern
        return self.REGEX_MATRIX.get(family)

    def _shell_shebang_comment(self, header: str) -> str:
        """#9462: a shell `#!` line is a `#` comment (POSIX 2.3), so it belongs to the comment
        surface; kept in the code stream, a keyword on it (`#!/bin/sh set -e`) counted."""
        return header.rstrip("\n")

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

    _LUA_LONG_STRING_LEVELS = 6

    def _compile_lua_matrix(self) -> dict[str, re.Pattern]:
        """#9449: Lua `multi_style_dash` pattern: shield, then a level-matched long comment
        (`--[==[ ... ]==]`, the closer must repeat the opener's `=` run; no nesting), else a
        `--` line comment. An unclosed long opener falls back to the line comment."""
        if not self.LITERAL_MASK_PATTERN:
            return {}
        try:
            # #9640: a long string (`[[ ... ]]`, `[=[ ... ]=]`) joins the shield inside group 1, so a `--` in it is
            # data. A backreference would shift the comment off group 2 (two consumers read it), so the levels are
            # spelled out; a level past `_LUA_LONG_STRING_LEVELS` is left to the line comment.
            long_strings = "|".join(rf"\[={{{n}}}\[.*?\]={{{n}}}\]" for n in range(self._LUA_LONG_STRING_LEVELS + 1))
            shield = f"({self.LITERAL_MASK_PATTERN[1:-1]}|{long_strings})"
            pattern = re.compile(
                rf"{shield}|(--\[(=*)\[.*?\]\3\]|--[^\n]*)",
                re.S | re.M,
            )
        except re.error as e:
            self.logger.error(f"Regex compilation failed for lua long comments: {e}")
            return {}
        return {"multi_style_dash": pattern}

    @staticmethod
    def _is_statement_string(m: "re.Match[str]") -> bool:
        """#9640: True when the matched triple-quoted string is a whole statement: only blanks before it on its line and
        only blanks (or a `#` comment) after it. Anything else (`x = \"\"\"..\"\"\"`, `f(\"\"\"..\"\"\")`, `\"\"\"..\"\"\".format()`)
        is a string used as a value."""
        s = m.string
        a, b = m.start(), m.end()
        ls = s.rfind("\n", 0, a) + 1
        if s[ls:a].strip():
            return False
        le = s.find("\n", b)
        tail = s[b : len(s) if le < 0 else le].strip()
        return not tail or tail.startswith("#")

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
            # #9640: only a string that stands alone as a statement is documentation (a docstring, an attribute
            # docstring, a block-comment string). A triple-quoted string that is an assignment value, an argument,
            # a `.format(...)` receiver or a return value is DATA (a numpy C template, a SQL text): it is still blanked
            # from the code stream, but it is not the comment surface, so a `TODO`, a commented-out-code shape or an
            # `__author__` line inside it is not a comment hit.
            if self._is_statement_string(m):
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
        lits: list[str] = []  # empty since #9640: a heredoc is data, nothing goes to the comment stream

        def capture_lit(m: re.Match) -> str:
            # #9640: a heredoc is data, not a comment: it leaves the code stream and is NOT sent to the comment stream
            # (a `TODO` or `__author__`-shaped line in it is not a comment hit)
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

        from gitgalaxy.core.template_holes import blank_keeping_multiline_holes

        def _repl(m: "re.Match[str]") -> str:
            # #9640: a here-string is data, not a comment: blanked from the code stream, not sent to the comment stream
            if m.group(0).startswith('@"'):  # #10126: its `$(...)` subexpressions are code
                return blank_keeping_multiline_holes(m.group(0), "powershell")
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

        from gitgalaxy.core.template_holes import blank_keeping_multiline_holes

        def _repl(m: "re.Match[str]") -> str:
            # #9640: a triple-quoted string is data, not a comment: blanked from the code stream, not sent to the comment stream
            if m.group(0).startswith('"""'):  # #10126: a GString's `${...}` holes are code
                return blank_keeping_multiline_holes(m.group(0), "groovy")
            return "".join("\n" if ch == "\n" else " " for ch in m.group(0))

        return self._GROOVY_TRIPLE_QUOTED_RE.sub(_repl, text), lits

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


_PYTHON_DOCSTRINGS = ("_strip_python_docstrings",)

# Hook names per language id; `gitgalaxy.core.prism.LANGUAGE_QUIRKS` documents each hook. A `pre_strip` tuple runs in
# order: Ruby blanks its `=begin` blocks and `__END__` section before the docstring pass.
SCRIPTING_QUIRKS: dict[str, dict[str, Any]] = {
    "python": {"pre_strip": _PYTHON_DOCSTRINGS},
    "micropython": {"pre_strip": _PYTHON_DOCSTRINGS},
    "embedded_python": {"pre_strip": _PYTHON_DOCSTRINGS},
    "ruby": {
        "pre_strip": ("_strip_ruby_block_spans", "_strip_python_docstrings"),
        "positional": "_positional_ruby_comments",
    },
    "php": {
        "file_prepass": "_blank_php_inline_html",  # #9444
        "pre_strip": ("_strip_php_string_mass",),
        "pattern": "_php_comment_pattern",
    },
    "powershell": {"pre_strip": ("_strip_powershell_herestrings",)},
    "groovy": {"pre_strip": ("_strip_groovy_triple_quoted_strings",)},
    "lua": {"pattern": "_lua_comment_pattern"},
    "shell": {"header_comment": "_shell_shebang_comment"},
    # perl is nominally "line_exclusive" (`#` line comments), but its own doc convention is POD (`=pod`/`=head1`/...
    # to `=cut`), which line_exclusive's stripper has never covered (see perl.py's "Known remaining gap" note).
    "perl": {"positional": "_positional_perl_comments"},
}
