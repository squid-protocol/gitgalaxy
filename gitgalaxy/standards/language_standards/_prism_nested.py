# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Prism's nested-comment family (#7444): the `recursive_block*` lexical families (Rust, Scala, Swift, Kotlin,
Haskell, Scheme, REXX, OCaml), whose block comments nest.

`NestedComments` is a mixin of `gitgalaxy.core.prism.Prism`, so a nested-comment fix edits this file, not prism.py.
Never import prism from here (prism imports this module).
"""

import logging
import re
from typing import TYPE_CHECKING, Any

NESTED_FAMILIES = (
    "recursive_block",
    "recursive_block_haskell",
    "recursive_block_lisp",
    "recursive_block_rexx",
    "recursive_block_ml",
    "recursive_block_fsharp",
    "recursive_block_sql",
)

# Scheme reader tokens that can hide or open a `#;` datum comment (#10128): a string, a `#\x` character, a `|bar|`
# symbol, a line comment, a block-comment opener and the datum comment itself. Leftmost wins, so `#;` beats `;`.
_SCHEME_TOKEN = re.compile(
    "|".join(
        (
            r'"(?:\\.|[^"\\])*"?',
            r"#\\.",
            r"\|(?:\\.|[^|\\])*\|?",
            r";[^\n]*",
            r"#\|",
            r"#;",
        )
    ),
    re.S,
)
_SCHEME_BLOCK_EDGE = re.compile("|".join((re.escape("#|"), re.escape("|#"))))
_SCHEME_PREFIX = re.compile("|".join(("#,@", "#[',`]", ",@", "[',`]")))
_SCHEME_ATOM_REST = re.compile("[^" + r"\s" + re.escape('()[]{}";') + "]*")


def _scheme_block_end(text: str, i: int) -> int:
    """Index past the nested `#| ... |#` opening at `i`, or -1 when it never closes."""
    depth = 0
    for edge in _SCHEME_BLOCK_EDGE.finditer(text, i):
        depth += 1 if edge.group(0) == "#|" else -1
        if depth == 0:
            return edge.end()
    return -1


def _scheme_datum_end(text: str, i: int) -> int | None:
    """Index past the datum a `#;` ending at `i` comments out (`#;#;a b` takes two).

    None when a closer comes first (there is no datum); -1 when the text ends inside it."""
    depth, wanted, n = 0, 1, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if text.startswith("#|", i):
            i = _scheme_block_end(text, i)
            if i < 0:
                return -1
            continue
        if text.startswith("#;", i):
            wanted += depth == 0
            i += 2
            continue
        prefix = _SCHEME_PREFIX.match(text, i)
        if prefix:
            i = prefix.end()
            continue
        if ch in "([{":
            depth += 1
            i += 1
            continue
        if ch in ")]}":
            if depth == 0:
                return None
            depth -= 1
            i += 1
        elif ch in '";|':
            token = _SCHEME_TOKEN.match(text, i)
            i = token.end() if token else n
            if ch == ";":
                continue
        else:
            start = i
            i = _SCHEME_ATOM_REST.match(text, i + 3 if text.startswith("#\\", i) else i).end()  # type: ignore[union-attr]
            if text[start] == "#" and text[i : i + 1] == "(":
                continue  # `#(`, `#vu8(`: the vector's list follows
        if depth == 0:
            wanted -= 1
            if wanted == 0:
                return i
    return -1


def _scheme_datum_comment_spans(text: str) -> list[tuple[int, int]]:
    """`(start, end)` of every `#;` datum comment, from its `#` to the end of the datum (#10128).

    Read as a `;` line comment, `#;(if a b))` took the enclosing form's closers with it, and a datum spanning lines
    lost only its first one; both broke the paren balance every function slice depends on. One linear pass: a datum
    the text ends inside stops it (the rest keeps the line-comment reading)."""
    spans: list[tuple[int, int]] = []
    pos = 0
    while True:
        token = _SCHEME_TOKEN.search(text, pos)
        if not token:
            return spans
        pos = token.end()
        if token.group(0) == "#|":
            pos = _scheme_block_end(text, token.start())
            if pos < 0:
                return spans
        elif token.group(0) == "#;":
            end = _scheme_datum_end(text, pos)
            if end is None:
                continue
            if end < 0:
                return spans
            spans.append((token.start(), end))
            pos = end


# Rust raw string r"..." / r#"..."# (any hash count): no escapes, so a `"` or `\` inside is text and a `//` inside is
# not a comment. Tried first, or the plain string alternative pairs the wrong quotes and the rest of the file is read
# out of step (#10128). Other families in the group have no `r"` literal, so it never matches there.
_RAW_STRING = r'(?<![\w#])r(?P<hashes>#*)"(?:(?!"(?P=hashes)).){0,100000}"(?P=hashes)'


class NestedComments:
    """Nested-comment stripping of the Prism (both streams)."""

    if TYPE_CHECKING:
        logger: logging.Logger
        lexical_families: dict[str, Any]
        NESTED_PEEL_LIMIT: int

        @staticmethod
        def _blank_preserve_newlines(text: str) -> str:
            """Defined on Prism."""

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
        if family == "recursive_block_fsharp":
            combined_pattern = self._fsharp_combined_pattern(s_line)
        elif family == "recursive_block_ml":
            combined_pattern = self._ml_combined_pattern()
        elif family == "recursive_block_sql":
            combined_pattern = self._sql_combined_pattern(s_line)
        elif family == "recursive_block_lisp":
            combined_pattern = self._lisp_combined_pattern(s_line)
        elif family == "recursive_block_rexx":
            combined_pattern = re.compile(
                r'"(?:""|[^"\n]){0,500}"'
                r"|'(?:''|[^'\n]){0,500}'" + rf"|{re.escape(s_line)}[^\n]*",
                re.S | re.M,
            )
        else:
            combined_pattern = re.compile(
                _RAW_STRING
                + r'|(?<!\\)"(?:\\.|[^"\\])*"'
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

        source = text
        if family == "recursive_block_lisp" and "#;" in text:
            # Kept from its `;`, as the line-comment reading kept it; neutralized so nothing inside is re-read.
            for a, b in _scheme_datum_comment_spans(text):
                keep_spans.append((a + 1, b))
                source = source[:a] + _neutralize(source[a:b]) + source[b:]
        search_view = combined_pattern.sub(_combined_replacer, source)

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

    @staticmethod
    def _lisp_combined_pattern(s_line: str) -> "re.Pattern[str]":
        """Literal shield for Scheme: a char literal, a string, then the line comment.

        #2674: `#\\;` / `#\\"` / `#\\(` are legal char literals (cpnanopass.ss: `(write-char #\\; p)`); with `;`
        the line-comment token, the comment branch ate the rest of the line, closing parens included. Claim them
        first, bounded like detector.py's _LISP_SCOPE_TOKEN. #10128: `'` and the backtick quote a datum here and
        never open a string; paired as one, a backtick swallowed the `;` of the next comment."""
        return re.compile(
            r"#\\(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,31}|[^\s])"
            r'|(?<!\\)"(?:\\.|[^"\\])*"' + rf"|{re.escape(s_line)}[^\n]*",
            re.S | re.M,
        )

    @staticmethod
    def _sql_combined_pattern(s_line: str) -> "re.Pattern[str]":
        """Literal shield for PostgreSQL's nesting `/* ... */` blocks (#9550, SQL Lexical Structure 4.1.5).

        Claimed atomically, leftmost first: an `E'...'` string (backslash escapes), a `'...'` string (quote
        doubled, may span lines), a `"ident"` (quote doubled), then the `--` line comment. Dollar-quoted
        bodies stay visible: a comment inside a function body is a real comment. Bounded quantifiers only."""
        return re.compile(
            r"\b[eE]'(?:\\.|''|[^'\\]){0,20000}'"
            r"|'(?:''|[^']){0,20000}'"
            r'|"(?:""|[^"]){0,2000}"' + rf"|{re.escape(s_line)}[^\n]*",
            re.S,
        )

    @staticmethod
    def _fsharp_combined_pattern(s_line: str) -> "re.Pattern[str]":
        """Literal shield for F#'s `//` line comments and nested `(* ... *)` blocks (#9558).

        Claimed atomically, leftmost first: a triple-quoted string, a verbatim `@"..."` string (a quote is
        doubled, a backslash is literal), a regular string (backslash escapes, may span lines), a char literal
        (`'a` type variables and `'T` generics are not), the `(*)` multiplication operator (kept as code, not a
        comment opener), then the `//` line comment. Bounded quantifiers only (the ReDoS discipline)."""
        return re.compile(
            r'"""(?:(?!""").){0,20000}"""'
            r'|@"(?:""|[^"]){0,20000}"'
            r'|(?<!\\)"(?:\\.|[^"\\]){0,20000}"'
            r"|'(?:\\(?:u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|U[0-9a-fA-F]{8}|[0-9]{3}|.)|[^'\\\n])'"
            r"|\(\*\)" + rf"|{re.escape(s_line)}[^\n]*",
            re.S,
        )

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
        if family == "recursive_block_lisp" and "#;" in text:
            # #10128: a datum comment leaves with exactly its datum; code after it on the line stays.
            kept: list[str] = []
            pos = 0
            for a, b in _scheme_datum_comment_spans(text):
                lits.append(text[a:b].strip())
                kept.append(text[pos:a] + " " + "\n" * text.count("\n", a, b))
                pos = b
            text = "".join(kept) + text[pos:]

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
        # #2504: REXX strings double their quote to escape (`'don''t'`), never
        # backslash, and cannot span lines -- the default single-quote branch
        # here is char-literal-shaped (its lookahead guard rejects any real
        # REXX string like 'ISPEXEC ...'), which would leave a `/*` inside a
        # string un-masked and let the peel loop tear the line apart. Both
        # quote branches are swapped for REXX's own morphology, line-bounded
        # so an English apostrophe inside a comment can cascade at most to its
        # own line's end (the #1302 discipline); the backtick branch is
        # dropped (no backtick syntax in REXX).
        if family == "recursive_block_fsharp":
            combined_pattern = self._fsharp_combined_pattern(s_line)
        elif family == "recursive_block_ml":
            combined_pattern = self._ml_combined_pattern()
        elif family == "recursive_block_sql":
            combined_pattern = self._sql_combined_pattern(s_line)
        elif family == "recursive_block_lisp":
            combined_pattern = self._lisp_combined_pattern(s_line)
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
                + _RAW_STRING
                + r'|(?<!\\)"(?:\\.|[^"\\])*"'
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
