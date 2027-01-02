# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from bisect import bisect_left
from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_PERL,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)
from .._tree_and_bytes import CHARSET

# --- #10128: regex and quote-like bodies are not code for the `calls_out` scan ------------------------------------
# The shield after this pass pairs `'` and `"` only. One quote inside a regex (`/'/`, `tr/"//`) or a punctuation
# variable (`$'`, `$"`) flipped the pairing for the rest of the sub (code blanked, string text read as code), and a
# regex body's own words were calls (`m{^/usr(/local)?}` -> `usr`). One left-to-right pass, so whatever opens first
# owns its span. Same length, same line breaks.
_PERL_LITERAL = re.compile(
    "|".join(
        (
            r"(?P<heredoc><<~?(?:[ \t]*([\x27\"`])(?P<quoted>\w+)\2|(?P<bare_tag>[A-Za-z_]\w*)))",
            r"(?P<shift><<(?=[ \t]+[A-Za-z_]))",  # a bare heredoc tag takes no space: `$y << SHIFT`
            r"(?P<pod>^=[A-Za-z])",
            r"(?P<punct>\$[#\x27\"`/\\])",
            r"(?P<escape>\\.)",
            r"(?P<comment>#[^\n]*)",
            r"(?P<string>\"[^\"\\]*(?:\\[\s\S][^\"\\]*)*\"|\x27[^\x27\\]*(?:\\[\s\S][^\x27\\]*)*\x27)",
            r"(?P<backtick>`)",
            # `$s`, `@y`, `->m(`, `-s $f`, `&q(`, `A::y(` and `sub s {` are names; `s => 1` and `{y}` have no delimiter.
            r"(?<![\w$@%&:>.-])(?<!\bsub )(?P<op>q[rqwx]?|tr|[msy])" + r"(?P<open>[/!|\[<#\x27\"~^%@]|[ \t]*[{(])",
            r"(?P<slash>/)",
            r"(?P<newline>\n)",
        )
    ),
    re.MULTILINE,
)
# #10715: one quoted module name in a `use parent` / `use base` list.
_QUOTED_NAME = r"""(?:'[^'\n]{0,200}'|"[^"\n]{0,200}")"""
_PERL_BRACKETS = {"{": "}", "(": ")", "[": "]", "<": ">"}
_PERL_BRACKET_TOKEN = re.compile(r"\\[\s\S]|[{}()\[\]<>]")
_PERL_POD_END = re.compile(r"^=cut\b[^\n]*", re.MULTILINE)
_PERL_FLAGS = re.compile(r"[a-z]*")
_PERL_GAP = re.compile(r"(?:\s|#[^\n]*)*")
# The two ways code interpolates into a literal: `@{[ f() ]}` and `${\ f() }`. An escaped sigil is text.
_PERL_HOLE = re.compile(r"(?<!\\)(?:\\\\)*(?P<hole>@(?=\{\[)|\$(?=\{\\))")
# A bare `/` opens a regex where a value is expected; after a name, `)`, `]` or `}` it divides.
_PERL_BEFORE_REGEX = frozenset("(,;{!&|=?:~<>")
_PERL_WORD_BEFORE_REGEX = re.compile(r"(?<![\w$@%&>])(?:split|if|unless|and|or|not|while|until|return|grep|map|when)\Z")


def _perl_bracket_pairs(text: str) -> dict[int, int]:
    """Opener offset -> closer offset, one stack per bracket kind (so an unclosed opener costs nothing later)."""
    stacks: dict[str, list[int]] = {closer: [] for closer in _PERL_BRACKETS.values()}
    pairs: dict[int, int] = {}
    for token in _PERL_BRACKET_TOKEN.finditer(text):
        char = token.group()
        if char in _PERL_BRACKETS:
            stacks[_PERL_BRACKETS[char]].append(token.start())
        elif stacks.get(char):
            pairs[stacks[char].pop()] = token.start()
    return pairs


class _PerlLiterals:
    """One pass over one block. `braces` (#10128, unit slicing) blanks every literal, quoted strings of any length
    included, so no brace or quote in one is read; without it (`calls_out`) a plain string is left to the next shield
    and a hole's code is kept."""

    def __init__(self, text: str, braces: bool = False) -> None:
        self.braces = braces
        self.text = text
        self.out = list(text)
        self.pairs: dict[int, int] | None = None
        self.unclosed: set[str] = set()  # delimiters with no closer further on: never searched for again
        self.closers: set[int] = set()  # the closer of a kept `s///e` replacement opens nothing
        self.lines: dict[str, list[int]] | None = None

    def blank(self, start: int, end: int) -> None:
        for i in range(start, end):
            if self.out[i] != "\n":
                self.out[i] = " "

    def bracket_closer(self, opener: int) -> int:
        if self.pairs is None:
            self.pairs = _perl_bracket_pairs(self.text)
        return self.pairs.get(opener, -1)

    def holes(self, start: int, end: int) -> list[tuple[int, int]]:
        """The code spans of the interpolation holes between `start` and `end`, in order."""
        spans: list[tuple[int, int]] = []
        if self.braces:  # braces inside a hole are balanced: dropping them moves no unit boundary
            return spans
        done = start
        for found in _PERL_HOLE.finditer(self.text, start, end):
            sigil = found.start("hole")
            close = self.bracket_closer(sigil + 1)
            if sigil < done or not 0 <= close < end:
                continue
            # `@{[code]}` keeps the `[...]`; `${\code}` keeps what follows the backslash
            spans.append((sigil + 2, close) if self.text[sigil] == "@" else (sigil + 3, close))
            done = close
        return spans

    def blank_literal(self, start: int, end: int, holes: list[tuple[int, int]]) -> None:
        for a, b in holes:
            self.blank(start, a)
            start = b
        self.blank(start, end)

    def closer(self, opener: int, one_line: bool = False) -> int:
        """The offset closing the delimiter at `opener`, or -1."""
        delim = self.text[opener]
        if delim in _PERL_BRACKETS:
            return self.bracket_closer(opener)
        if delim in self.unclosed:
            return -1
        stop = re.escape(delim) + r"\\" + (r"\n" if one_line else "")
        found = re.compile(f"[^{stop}]*(?:\\\\.[^{stop}]*)*{re.escape(delim)}", re.DOTALL).match(self.text, opener + 1)
        if found:
            return found.end() - 1
        if not one_line:
            self.unclosed.add(delim)
        return -1

    def delimit(self, opener: int, closer: int, interpolates: bool = True) -> None:
        """Blank a literal's body; a quote or `#` delimiter is renamed so the next shield does not open on it."""
        interpolates = interpolates and self.text[opener] != "\x27"
        self.blank_literal(opener + 1, closer, self.holes(opener + 1, closer) if interpolates else [])
        for i in (opener, closer):
            if self.text[i] in '\x27"`#':
                self.out[i] = "!"

    def quote_like(self, op: str, opener: int) -> int:
        """`m qr q qq qw qx` have one body, `s tr y` two. Returns where to read on."""
        end = self.closer(opener)
        if end < 0:
            return opener
        interpolates = op not in ("q", "qw", "tr", "y")
        self.delimit(opener, end, interpolates)
        if op not in ("s", "tr", "y"):
            return end + 1
        second = end
        if self.text[opener] in _PERL_BRACKETS:
            gap = _PERL_GAP.match(self.text, end + 1)
            second = gap.end() if gap else end + 1
            if second >= len(self.text):
                return end + 1
        last = self.closer(second)
        if last < 0:
            return end + 1
        flags = _PERL_FLAGS.match(self.text, last + 1)
        if op == "s" and flags and "e" in flags.group():  # the replacement is code
            for i in (second, last):
                if self.text[i] in '\x27"`#':
                    self.out[i] = "!"
            self.closers.add(last)
            return second + 1
        self.delimit(second, last, interpolates)
        return last + 1

    def bare_regex(self, opener: int) -> int:
        text = self.text
        if opener in self.closers or text.startswith("//", opener):  # defined-or, or an empty pattern
            return opener + (1 if opener in self.closers else 2)
        before = opener - 1
        while before >= 0 and text[before] in " \t\r\n":
            before -= 1
        expects_value = before < 0 or text[before] in _PERL_BEFORE_REGEX
        if not expects_value and not _PERL_WORD_BEFORE_REGEX.search(text, max(0, before - 7), before + 1):
            return opener + 1
        # only an `/x` pattern that opens its line spans lines
        spans = text[opener + 1 : opener + 3].startswith(("\n", "\r\n"))
        end = self.closer(opener, one_line=not spans)
        if end < 0:
            return opener + 1
        self.delimit(opener, end)
        return end + 1

    def string(self, start: int, end: int) -> None:
        """A `"..."` or `'...'` literal, delimiters at `start` and `end - 1`."""
        holes = self.holes(start + 1, end - 1) if self.text[start] == '"' else []
        if self.braces:
            self.delimit(start, end - 1, False)
        elif holes:  # the quotes go too, so the next shield reads the holes as code
            self.blank_literal(start, end, holes)

    def heredocs(self, start: int, tags: list[tuple[str, int, int, bool]]) -> int:
        """Blank the bodies that begin at `start`. A tag with no terminator line is a shift: nothing is blanked, and its
        `<<` is rewritten so the next shield does not open a body that never closes."""
        if self.lines is None:
            self.lines = {}
            offset = 0
            for line in self.text.split("\n"):
                self.lines.setdefault(line.strip(), []).append(offset)
                offset += len(line) + 1
        for tag, opener, opened, interpolates in tags:
            ends = self.lines.get(tag, [])
            at = bisect_left(ends, start)
            if at < len(ends):
                holes = self.holes(start, ends[at]) if interpolates else []
                self.blank_literal(start, ends[at], holes)
                after = self.text.find("\n", ends[at])
                after = len(self.text) if after < 0 else after
                if holes:  # the tags go too, or the next shield blanks the body again
                    self.blank(opener, opened)
                    self.blank(ends[at], after)
                start = min(after + 1, len(self.text))
            else:
                self.out[opener] = self.out[opener + 1] = "+"
        return start

    def run(self) -> str:
        pos = 0
        tags: list[tuple[str, int, int, bool]] = []
        while found := _PERL_LITERAL.search(self.text, pos):
            kind, start, pos = found.lastgroup, found.start(), found.end()
            if kind == "heredoc":
                tag = found.group("quoted") or found.group("bare_tag")
                tags.append((tag, start, pos, "\x27" not in found.group()))
            elif kind == "shift":
                self.out[start : start + 2] = "++"  # the next shield must not open a body here
            elif kind == "newline" and tags:
                pos = self.heredocs(pos, tags)
                tags = []
            elif kind == "pod":
                cut = _PERL_POD_END.search(self.text, pos)
                pos = cut.end() if cut else len(self.text)
                self.blank(start, pos)
            elif kind == "punct":
                self.out[start + 1] = "_"  # `$#a`, `$\x27`, `$"`: not a comment or a string opener
            elif kind == "string":
                self.string(start, pos)
            elif kind == "backtick":
                end = self.closer(start)
                if end >= 0:
                    self.delimit(start, end)
                    pos = end + 1
            elif kind == "open":
                pos = self.quote_like(found.group("op"), pos - 1)
            elif kind == "slash":
                pos = self.bare_regex(start)
        return "".join(self.out)


def _perl_calls_out_pre_shield(text: str) -> str:
    """Module-level, not a lambda: spawn-start pool workers pickle each language's rules (#3913, #7852)."""
    return _PerlLiterals(text).run()


def _perl_brace_pre_shield(text: str) -> str:
    """#10128: what unit slicing counts braces on. Same length and line breaks."""
    return _PerlLiterals(text, braces=True).run()


# #12170: what follows `print` when the output goes to a file handle: `{$fh}`, `$fh "..."`, `OUT "..."` -- not STDOUT / STDERR.
_TO_FILE_HANDLE = (
    r"[ \t]*+\(?[ \t]*+(?:\{(?![^{}\n]{0,20}STD(?:OUT|ERR)\b)[^{}\n]{1,60}\}(?=[ \t]*[\w$@\"'<])"
    r"|\$\w{1,60}[ \t]+(?=[$@\"']|<<)|(?!STD(?:OUT|ERR)\b)[A-Z][A-Z0-9_]{0,40}[ \t]+(?=[$@\"']|<<))"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Perl 5.42.0 (Corinna Native OOP, Signatures, Try/Catch, Defer)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard scripts, modules, tests, POD docs, and legacy CGI web scripts.
    "extensions": [".pl", ".pm", ".t", ".pod", ".plx", ".cgi", ".al", ".ph"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Core build scripts that are purely executed Perl code.
    "exact_matches": ["Makefile.PL", "Build.PL"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions and CPAN metadata to resolve .pl (Prolog collision) and .t.
    "discriminators": [
        ".pm",
        ".pod",
        ".pl",
        "cpanfile",
        "cpanfile.snapshot",
        "META.json",
        "META.yml",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["perl", "perl5", "perl6"],
    # UPGRADED: Maps to Family 6 (Polyglot)
    # Rationale: Perl's interaction with POD documentation blocks (=head, =cut) and embedded regex makes it a true polyglot lexical engine.
    # #621: was "standard_block" (shared a regex with C-style languages,
    # got zero comment stripping -- standard_block never used the `#`
    # token). "line_exclusive" fixes the basic `#` line-comment case
    # (needed no new family at all -- line_exclusive's own delimiter
    # table already leads with `#`). POD blocks (=head/=cut) are not in
    # line_exclusive's delimiter table; they are handled separately: the
    # `doc` rule, Prism._positional_perl_comments and `import_capture_blank`
    # below (#3798, #6572).
    "lexical_family": "line_exclusive",
    # #3798: a POD block (`=head1` ... `=cut`) and everything after `__END__` / `__DATA__` is
    # documentation or data, never code: its `use A::B;` SYNOPSIS lines are not imports.
    # #6572: perl runs a POD block to `=cut` or EOF, however long (Plack's POD is far over Prism's 15000-char bound,
    # whose bounded span left the tail's `use` lines as imports). A match consumes up to its `=cut` / EOF, so the
    # next opener starts after it: linear, not per-opener quadratic.
    "import_capture_blank": (
        r"(?m)^=(?:pod|head[1-6]|item|over|back|begin|end|encoding|for)\b(?:(?!^=cut\b)[\s\S])*(?:^=cut\b|\Z)"
        + r"|^__(?:END|DATA)__\b[\s\S]*"
    ),
    # #10717: a `use` / `require` inside a one-line quoted string is text. Escapes are read and a literal ends at its
    # line, so an apostrophe elsewhere (a regex, `q()`) costs at most that line.
    # #10715: `open` consumes an unclosed quote, so it is read once, not once from every later quote. It hides
    # nothing (galaxyscope._literal_text_test).
    # Such a quote may open a multi-line `eval '...'`, whose `use` lines are real imports.
    "import_skip_literal_spans": (
        r"\"(?:[^\"\\\n]|\\.)*+\"|'(?:[^'\\\n]|\\.)*+'"
        r"|(?P<open>\"(?:[^\"\\\n]|\\.)*+|'(?:[^'\\\n]|\\.)*+)"
    ),
    # #6572: a heredoc body (`<<'EOT'`, `<<EOT`, `<<"EOT"`, `<<~EOT`) is text, never code: its `use A::B;` lines are
    # no imports. This is the OPENER only (galaxyscope._blank_with_heredocs finds the terminator line, with no EOF
    # fallback, so a shift `$x << FOO` with no such line blanks nothing). Searching the terminator in the pattern
    # made every unterminated opener rescan to EOF: quadratic (#7792). The opener must start its line or follow an
    # operator, a block opener, a statement end or an output / `return` / `die` word, so a shift after an operand
    # is not read (#10128: a sub's value is often a bare `<<"END";` on its own line).
    "import_capture_heredoc": (
        r"(?:(?m:^)|[=(,.>{;?:|&\[\\]|\b(?:print|printf|say)(?:[ \t]+(?:[A-Z_]+|\{?\$\w+\}?))?|\b(?:return|eval|die|warn))"
        r"[ \t]*<<~?(?P<q>['\"]?)(?P<tag>[A-Za-z_]\w*)(?P=q)[^\n]{0,500}\n"
    ),
    # #3554: `use A::B` is A/B.pm under an @INC root; `::` is the module path separator.
    "import_path_separator": "::",
    # #10715: `use parent` / `use base` load the modules their argument list names (capture group 2).
    "import_list_group": 2,
    # A file's own name in its imports is another module (`use base qw(CGI)` in Bugzilla/CGI.pm).
    "import_never_names_itself": True,
    # #3544: ...and a candidate must end in A/B even when it is the only B.pm.
    "import_path_mirrors_module_path": True,
    # #10128: a bareword `use` / `require` loads a `.pm`, never the `.t` or `.pl` sharing its stem.
    "import_target_extensions": [".pm"],
    # #10716: an import token with a file extension (`require "lib/x.pl"`, `do "x.conf"`) is that path, never a
    # module name: the importer's directory, else the one file ending in it.
    "import_file_tokens_are_paths": True,
    # #10128: the directories @INC holds. Below one, a file's path IS its module name: `CGI` is not
    # `lib/Plack/Handler/CGI.pm`, and `HTTP::Server::PSGI` is the file at exactly that path.
    "import_include_roots": ("lib", "perl5"),
    "rules": {
        # #8908: strings and regex literals are not code for these three rules (detector `perl_literals`).
        "_scope_filters": {"branch": "perl_literals", "decorators": "perl_literals", "bitwise_ops": "perl_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_PERL,  # #6433: paren-less calls
        "_calls_out_pre_shield": _perl_calls_out_pre_shield,  # #10128: regex / quote-like bodies are not code
        "_brace_pre_shield": _perl_brace_pre_shield,  # #10128: nor do their braces or quotes end a sub
        "_calls_out_ignore": frozenset(
            {
                "my",
                "our",
                "local",
                "unless",
                "elsif",
                "foreach",
                # #3359 (contract C2/C7): keywords and quote-like operators, never
                # calls. `qx(...)` is deliberately absent: it runs a shell command,
                # an invocation like `system` (the rosetta oracle plants it as one).
                "qw",
                "q",
                "qq",
                "qr",
                "and",
                "or",
                "not",
                "until",
                "sub",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: Decisions that split the flow. Includes modern try/catch/finally and defer.
        "branch": re.compile(r"\b(if|unless|elsif|else|while|until|for|foreach|given|when|default)\b|//|\?"),
        # #8908: a ternary is one decision, counted at its `?` (as java/ruby, #2833); its `:` and a statement
        # label's `:` are not decisions (the label's loop keyword counts). Literal text never counts.
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments). Captures modern signatures, traditional @_ unpacking, and shift.
        # #1209: parameter-list span wrapped in its own capture group in
        # the first two alternatives (was only reachable via group(0),
        # the whole match including the "sub"/"my" prefix) so detector.py's
        # counter isolates just the real parameter text -- the whole-match
        # fallback overcounted every zero/one-arg signature by +1 the same
        # way Python's did (#1199).
        # #1519: the bare `(\bshift\b)` alternative used to match ANY
        # occurrence of the word "shift" anywhere in the body -- including
        # `shift @other_queue`/`shift(@other_queue)`, which shifts a
        # DIFFERENT array, nothing to do with unpacking @_. Added a
        # negative lookahead excluding those explicit-argument forms
        # (bare `shift;`/`shift` and `my $x = shift;` both still match --
        # only an explicit `(`/`@` right after "shift" is excluded).
        # #1607 follow-up: also added a negative LOOKBEHIND excluding a
        # sigil (`$@%&`) immediately before "shift" -- without it, a local
        # variable literally NAMED `$shift` (a real, if thematically
        # ironic, idiom: e.g. exiftool's `ConvertDateTime` stores its
        # GlobalTimeShift option in `my $shift = ...`) false-matched on
        # every later bare reference to that variable (`if ($shift)`,
        # `$shift =~ ...`) as if each were its own real `shift` builtin
        # call unpacking @_ -- confirmed inflating that one function's
        # count from a real 2 to 8. `\b` alone doesn't exclude this: `$`
        # is a non-word character, so `\bshift\b` still matches the
        # "shift" substring inside `$shift` starting right after the `$`.
        # Named in `_args_findall_sum_groups` below alongside the
        # `my (...) = @_` group -- traditional Perl commonly unpacks args
        # across MULTIPLE statements (`my $class = shift;` for the
        # invocant, then later `my ($a, $b) = @_;` for the rest, or
        # several sequential `my $x = shift;` lines), and a single match
        # only ever sees the first one. `_args_findall_sum_groups` tells
        # detector.py's counter to re-scan the whole block and SUM every
        # matching statement's own contribution instead. A sub WITH a
        # real declared signature/prototype (group 2) is unaffected --
        # that always sits earlier in the text than any body-level idiom,
        # so ordinary leftmost-match search already prefers it.
        # Group 5: the OTHER extremely common "rest of the args" idiom --
        # `my @statuses = @_;`, a bare (parenless) array catching every
        # remaining positional arg after some have already been `shift`ed
        # off, e.g. `my $class = shift; my @statuses = @_;`. Distinct
        # from group 3's `my (...) = @_` (a fixed-size destructure) --
        # this is inherently variadic, so it contributes exactly 1 (a
        # single "rest" slot) via the same not-self-contained-parens
        # fallback every other non-tuple match in this sum already uses,
        # not a real element count.
        "args": re.compile(
            r"\b(?:sub|method)(\s+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*)?\s*(\([^)]*\))"
            r"|\bmy\s*(\([^)]*\))\s*=\s*@_"
            r"|((?<![$@%&])\bshift\b(?!\s*[(@]))"
            r"|(\bmy\s+@[" + ID_CONTINUE + r"]+\s*=\s*@_\b)"
        ),
        "_args_findall_sum_groups": {3, 4, 5},
        # #1607: group 2 (the "sub/method (...)" capture) matches BOTH a real
        # modern named signature (`sub foo($a, $b)`) and a legacy bare-sigil
        # PROTOTYPE (`sub Options($$;@)`, `sub Get8u($$)`) -- the two are
        # syntactically indistinguishable from the regex alone (both are just
        # "(...)" after the sub/method keyword). detector.py uses this flag to
        # tell prototypes apart from real signatures at count time (no commas
        # ever appear in a prototype, by grammar, regardless of true arity) and
        # falls through to the same body-idiom scan (`_args_findall_sum_groups`)
        # already used for signature-less traditional subs, instead of trusting
        # a prototype's declaration for a count it can't actually give.
        "_args_prototype_groups": {2},
        # 3. structural_boundaries (Structural Keywords). Structural boundaries. EXCLUDES access modifiers and immutability.
        "structural_boundaries": re.compile(
            r"\b(my|our|state|local|field|class|role|package|sub|method|return|yield|use|require|undef|do|true|false|await|goto|next|last|redo)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # Anchors executable logic blocks. MUST HAVE EXACTLY ONE CAPTURE GROUP for the name.
        #
        # LLM/MAINTAINER CONTEXT & DOMAIN KNOWLEDGE:
        # 1. THE KEYWORDS: Captures standard `sub` and Perl 5.38+ Corinna OOP `method`.
        # 2. THE CAPTURE: `([a-zA-Z_]\w*)` isolates the exact function name.
        # 3. THE LOOKAHEAD GUARDRAILS `(?= ... )`: Perl allows a lot of junk between the name and the code block.
        #    - `\(` : Safely steps over legacy Prototypes `sub foo ($$)` and modern Signatures `sub foo ($a, $b)`.
        #    - `:`  : Safely steps over Subroutine Attributes `sub foo : lvalue : method {`.
        #    - `\{` : Matches standard immediate block openings `sub foo {`.
        #    - `\n|$`: Handles K&R style newline brace placements.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL SUBROUTINE SHIELD (PERL) ]
            # Perl 5 (and modern Corinna OOP) allows newlines between the `sub`/`method`
            # keyword and the function name.
            # FIX: Exchanged `\s+` (which triggers ReDoS if unbounded) with a strictly
            # controlled `[ \t\n]+` to allow vertical jumps. Upgraded the trailing
            # lookahead to safely handle vertical gaps before the opening `{` or `(`.
            # =====================================================================
            r"^[ \t]*(?:sub|method)[ \t\n]+"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*(?:::[" + ID_START + r"][" + ID_CONTINUE + r"]*)*)"
            r"(?=[ \t\n]*(?::(?!:)|[\(\{]|$))",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines object-oriented and structural boundaries.
        # #3641: the package name is read possessively: a shorter name never passes the lookahead when the full one
        # fails; same matches
        "class_start": re.compile(
            r"^[ \t]*(?:package|class|role)\s+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*+(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*+)*+)(?=[ \t\n]*[\d\.v_]*[ \t\n]*(?::(?!:)|[;\{]|$))",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards): strict, warnings, safe exceptions.
        # BUG FIX: `eval[ \t]*\{` was inside the shared \b(...)\b wrapper.
        # It ends on the literal `{` (non-word), so the trailing \b only
        # matched when a word character immediately followed the brace
        # (e.g. `eval{risky()}`) -- the far more common idiomatic style
        # with a space after `{` (`eval { risky(); }`) has a non-word
        # char (the space) right after the brace, so the boundary could
        # never fire and the whole safe-eval-block form silently never
        # matched. Also widened `[ \t]*` to `[ \t\n]*` to match perl's own
        # vertical func_start shield -- a vertically-placed opening brace
        # (`eval\n{`) is valid, if less common, style.
        "safety": re.compile(
            r"\b(?:use\s+strict|use\s+warnings|use\s+v5\.\d+|croak|confess|try|catch|finally|defer|isa|DOES)\b"
            r"|\beval[ \t\n]*\{|->isa\b|->DOES\b"
            # #12170: the test of `$@` after an eval, the defined-or fallback (`split //, $x` has no operand before it), a
            # `defined` check, an installed __DIE__ handler, a watchdog alarm (`alarm 0` cancels it), named checks
            r"|\b(?:if|unless)[ \t]*+\(?[ \t]*+(?:my[ \t]+\$\w{1,40}[ \t]*=[ \t]*)?\$@"
            r"|(?:(?<=[\w)\]}])|(?<=[\w)\]}][ \t]))//=?(?=[ \t\n]*[\w$@%\"'\[{(\\-])(?<!split //)(?<!split//)"
            r"|(?<![$@%&>\w:-])defined\b(?![ \t]*=>)|\$SIG\{[ \t]*['\"]?__DIE__['\"]?[ \t]*\}[ \t]*="
            r"|(?<![$@%&>\w:-])alarm\b[ \t]*+\(?[ \t]*+(?:[1-9]|\$)|\blooks_like_number\b(?=[ \t]*[($])"
            r"|\bCarp::Assert::\w{1,40}[ \t]*\(|(?<![$@%&>\w:-])assert[ \t]*\("
        ),
        # 7. safety_bypasses (Unsafe Constructs: safety (no strict, string eval))
        # BUG FIX: the whole alternation used to be wrapped in \b(...)\b.
        # `eval\s+(?!\w|{)` and `goto\s+\&` both end on a non-word
        # character by construction (the negative lookahead guarantees
        # the char after the trailing whitespace isn't \w, and `&` is
        # never a word char) -- so the shared trailing \b, which needs a
        # non-word/word transition, could never be satisfied. This
        # silently dropped the two most common dangerous idioms:
        # `eval $code;` / `eval($code);` (string-eval on a variable, not
        # a literal) and `goto &$sub;` (dynamic dispatch). Each
        # alternative now carries only the boundary that makes sense for
        # its own shape. Also added a dedicated `eval\s*\(` alternative
        # so the equally common no-space function-call form
        # `eval($code)` is caught alongside `eval $code` -- naively
        # widening the existing `eval\s+(?!\w|{)` to `eval\s*(?!\w|{)`
        # doesn't work here, since `\s*` can backtrack to zero-width and
        # let the lookahead be satisfied by the whitespace character
        # itself, re-admitting the safe `eval q{1}` / `eval { ... }`
        # bareword and block forms this guard exists to exclude.
        "safety_bypasses": re.compile(
            r'\b(?:no\s+strict|no\s+warnings|no\s+autodie)\b|\beval\s*["\']|\beval\s*\(|\beval\s+(?!['
            + ID_CONTINUE
            + r"]|{)|\bgoto\s+&"
            # #12170: a handler that throws the warning or the error away
            r"|\$SIG\{[ \t]*['\"]?__WARN__['\"]?[ \t]*\}[ \t]*=[ \t]*sub[ \t]*\{\s{0,40}\}"
            r"|\bcatch\b[ \t]*(?:\([^()\n]{0,80}\)[ \t]*)?\{\s{0,40}\}"
        ),
        # 8. danger: High-Risk Execution. Process killers and raw shell execution.
        # #2878 contract C2: `system` fires with its argument (9 crucible hits were config prose:
        # `the current login system allows`); a backtick command is one line and not `$\``.
        "high_risk_execution": re.compile(
            r"\b(?:system|exec)(?:\s*\(|\s+[\$@\"\'])|\b(?:exit|qx|CORE::dump)\b|(?<!\$)`[^`\n]+`"
            # #12170, contract C1: string eval, `do FILE`, a command pipe, a signal sent (`kill 0` only probes), a library loaded
            r"|(?<![$@%&>\w:-])(?:eval[ \t]*+\(?[ \t]*+(?:[$\"']|qq?\b)|do[ \t]+[$\"'])"
            r"|\bopen\b[^\n;]{1,120},[ \t]*['\"](?:-\||\|-)"
            r"|(?<![$@%&>\w:-])kill\b[ \t]*+\(?[ \t]*+['\"]?(?:-?[1-9]|-?[A-Z]{3}|\$)"
            r"|\bPOSIX::(?:_exit|abort)\b|(?<![\w>:$&])_exit[ \t]*\(|\bDynaLoader::dl_load_file\b"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?:(?<![\w$@%&:])(?<!->)(?<!sub )|(?<=File::Path::))(?:rmtree|remove_tree)(?:[ \t]*\([ \t]*[^\s)]|[ \t]+[$@\"'\[])|->(?:remove_tree|rmtree)\b"
            r"|(?<![\w$@%&:])(?<!->)(?<!sub )chmod[ \t]{0,8}\(?[ \t]{0,8}0o?[2-7][0-7]{3}\b"
        ),
        # 9. io: I/O & Network Boundaries. Disk, Network, DBI, and standard handles.
        "io": re.compile(
            r"\b(?:open|sysopen|sysread|syswrite|opendir|DBI->connect|socket|connect|bind)\b|<[A-Z_0-9]+>|<>"
            # #12170: a module is a site where it is used, not where it is imported (contract C2)
            r"|(?<!use )(?<!require )\b(?:Mojo::UserAgent|HTTP::Tiny|LWP::UserAgent)\b"
            # #12170: a file move, a socket message, a DBI query
            r"|(?<![$@%&>\w:-])(?:rename|send|recv)[ \t]*(?:\([ \t]*)?[$\"']"
            r"|->(?:select(?:all|row|col)_\w{1,20}|fetchrow_\w{1,20}|fetchall_\w{1,20})\b|\$\w{0,20}dbh\w{0,20}->do\b"
        ),
        # 10. api (Public / Exported Surface). Exposed surface area (Exports and modern routing).
        # BUG FIX #2730 (api contract): every alternative above is a
        # module-level export *list*, and each one also lands on a rule that
        # already owns it (`@EXPORT_OK = (...)` is a state_mutation, `use
        # Exporter|parent|base` an import), so the only way to move `api` was
        # to move another planted count with it. A Perl `sub` is
        # package-scoped and callable as `Pkg::name` from anywhere -- public
        # by default, the same family as python/lua/scala -- so the
        # declaration itself is the visibility marker. Leading letter
        # required, which keeps the `_`-prefixed private-by-convention
        # exclusion python's rule uses. Needs re.M for the `^` (Rule 13).
        "api": re.compile(
            r'\b(?:get|post|put|del|any|patch)\s+[\'"]/[^\'"]*[\'"]|@(?:EXPORT|EXPORT_OK|EXPORT_TAGS|ISA)\b|use\s+(?:Exporter|parent|base)\b|:\s*(?:reader|writer|param)\b|'
            r"^[ \t]*sub[ \t]+(?:(?![_])[" + ID_START + r"])[" + ID_CONTINUE + r"]*",
            re.M,
        ),
        # 11. flux: State Mutation. State mutation (assignments, array mutators, substitutions).
        # UPDATED: Removed '.=' and '=~' / '!~' to prevent massive string-builder false positives.
        # #3641: possessive blanks around the optional `(` in the push/pop/delete arms: linear, same matches
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `my`/`our`/`local $x = v` declares (corollary 1). A bare `shift`/`pop` is
            # argument unpacking (`my $self = shift`), a read of @_ (corollary 3): the
            # list mutators count only with an explicit array/hash operand.
            r"(?<!my )(?<!my\t)(?<!our )(?<!local )(?<!state )"
            # #11125: also a glob or a dereference block (`*{$name} = `, `@{$self}{qw(a b)} = `), a list assignment
            # (`($a, $b) = `), an lvalue `substr`, an operator on the line after its target, a transliteration that
            # rewrites (not a count, not `/r`) and `chomp` / `chop`.
            r"[\$@%*](?:\$?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\{[ \t]*+\$?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*+\})(?:->|\[[^\]\n]{0,60}\]|\{[^}\n]{0,60}\}){0,5}[ \t]*+(?:\n[ \t]*+)?"
            r"(?:\+|-|\*|/|\||&|\^|%|x|\.|\*\*|<<|>>|&&|\|\||//)?=(?![=>~])"
            r"|(?:(?m:^)|[;{])[ \t]*+\([ \t]*+(?:[\$@%]|undef\b)[^()\n]{0,200}\)[ \t]*+=(?![=>~])"
            r"|\bsubstr[ \t]*+\([^;\n]{0,120}\)[ \t]*+=(?![=>~])"
            r"|=~[ \t]*+(?:tr|y)/(?:(?:[^/\\\n]|\\.){0,200}+/(?:[^/\\\n]|\\.){1,200}+/(?![a-z]{0,4}r)"
            r"|(?:[^/\\\n]|\\.){0,200}+//[a-qs-z]{0,4}[ds])"
            r"|(?<![\$@%>&\w])(?:chomp|chop)\b(?![ \t]*+(?:=>|[}:]))"
            r"|\b(?:push|unshift|splice)\s*+\(?[ \t]*+[@$]|\b(?:pop|shift)\s*+\(?[ \t]*+@|(?<!->)\bdelete\s*+\(?[ \t]*+\$"
            r"|(?:[" + ID_CONTINUE + r"]|[)\]}])[ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[\$@]|\bs/"
            # #12170: four-argument `substr` writes into its first argument
            r"|\bsubstr[ \t]*\((?:[^(),;\n]|\([^()\n]{0,80}\)){1,120}(?:,(?:[^(),;\n]|\([^()\n]{0,80}\)){1,120}){3}\)"
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural logic.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a sigil / quote argument, or a bare
        # `sub|method|class|package Name`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "my|our|state|sub|method|class|package|if|unless|while|print|say",
                marker=r"^[ \t]*#",
                extra=r"[ \t]+[$@%&\"'\\]"
                r"|(?:(?<=sub)|(?<=method)|(?<=class)|(?<=package))[ \t]+[\w:]+[ \t]*(?m:$)",
            ),
            re.M,
        ),
        # 13. doc: Structured Documentation. Structured POD documentation.
        # BUG FIX #2672/#2670: the opener (`=pod`, `=head1`, ...) and `=cut`
        # were independent alternatives, so one `=pod ... =cut` block
        # counted doc=2. Pair the opener to its closing `^=cut` into one
        # span (#6572: unbounded, perl reads POD to `=cut` or EOF, so an
        # unpaired opener counts once and a block past 15000 chars is not split).
        "doc": re.compile(
            r"^=(?:pod|head[1-6]|item|over|back|begin|end|encoding|for)\b(?:(?!(?<![^\n])=cut\b)[\s\S])*(?:(?<![^\n])=cut\b|\Z)",
            re.M,
        ),
        # 14. test: Testing & Assertions. Assertions and Test frameworks.
        "test": re.compile(
            # #2852 contract C2: a module qualifier is not a separate hit from the call it qualifies (Test::More::ok( = 1)
            r"\b(?:(?:Test2::V0|Test::More)(?!::)|cmp_ok|is_deeply|subtest|done_testing|BAIL_OUT)\b|\b(?:ok|is|isnt|like|unlike|plan|diag|note)\s*\("
            # #12170: the rest of Test::More, Test::Exception, a mock module, a Test::Class method attribute
            r"|(?<![$@%&>\w:])(?:isa_ok|can_ok|new_ok|throws_ok|dies_ok|lives_ok|eq_or_diff)\b(?=[ \t]*[($\"'{])"
            r"|(?<![$@%&>\w:])(?:pass|fail)[ \t]*\([ \t]*['\"]|\bTest::Mock(?:Module|Object)->new\b"
            r"|\bsub[ \t]+\w{1,80}[ \t]*:[ \t]*Tests?\b"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Async, forks, and threads.
        "concurrency": re.compile(
            r"\b(async|await|fork|waitpid|threads(?:->create)?|threads::shared|AnyEvent|Coro|Mojo::IOLoop|Mojo::Promise|Future|Parallel::ForkManager)\b"
            r"|\$\w{0,40}(?:thr|thread|worker)\w{0,40}->(?:join|detach)\b"  # #12170: by the receiver's name; `join` is also a string's
        ),
        # 16. ui_framework: UI / View Components. GUI libraries and template engines.
        "ui_framework": re.compile(
            # #2898: `<%` no longer fires inside POD formatting codes (C<%Y>) -- an
            # uppercase letter directly before `<` is POD's C<>/B<>/L<> shape, never a
            # Mason/embedded-template tag.
            r"\b(Tk::|Wx::|Gtk2::|Gtk3::|Prima::|Template|HTML::Mason|Mojolicious::Plugin::TagHelpers)\b|\brender(?:_to_string)?\b|(?<![A-Z])<%|%>|\[%|%\]"
        ),
        # 17. closures: Closures / Anonymous Functions. Anonymous subroutines.
        # #3641: possessive blanks around the optional prototype: linear, same matches
        "closures": re.compile(r"\bsub\s*+(?:\([^)]*\))?[ \t]*+\{"),
        # 18. globals: Global / Shared State. Magic variables and system globals.
        # BUG FIX: `$$`, `$@`, `$!`, and `$?` were inside the shared
        # trailing \b group. Each ends on a symbolic, non-word character,
        # so the trailing \b (needed for the word-ending alternatives,
        # to stop `$a` from matching inside `$abc`) could only fire when
        # a word char immediately followed -- never true for how these
        # 4 special vars are actually written (`$$;`, `if ($@)`, `warn
        # $!;`, `$? >> 8`). All 4 of the most common Perl magic
        # variables silently never matched.
        "globals": re.compile(
            # #2858 contract corollary 3: `$$options{...}` is a scalar deref and
            # `$_[2]` is the argument array -- neither is the pid variable or the
            # topic; `$ENV{PATH}` is the environment's element form.
            r"(?:\$a|\$b|\$_|\$0|%ENV|%SIG|@ARGV|@INC)\b(?!\[)|\$ENV\{|\$\$(?!["
            + ID_CONTINUE
            + r"{$])|\$@|\$!|\$\?|^[ \t]*our\s+[\$@%]",
            re.M,
        ),
        # 19. decorators: Decorators / Annotations. Subroutine and variable attributes.
        # #2898: `::` package separators no longer count (2760 crucible hits) -- the
        # double-colon guards leave only the single-colon attribute form (:shared,
        # :SpamAssassin), which is what the sentence names.
        "decorators": re.compile(r"(?<!:):(?!:)\s*[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:\([^)]*\))?"),
        # 20. generics
        "generics": None,  # #12095: perl has no type parameters; `ArrayRef[..]` is a Type::Tiny / Moose library call. Stated absence.
        # 21. comprehensions: Iterators / Comprehensions. Map and Grep.
        "comprehensions": re.compile(r"\b(?:map|grep|reduce|any|all|none|notall|first|List::Util)\b"),
        # 22. scientific: Numerical / Compute Libraries. PDL and Math::BigInt.
        "scientific": re.compile(
            # Ruling 2026-12-28 (#12170): `abs` and `int` are utilities, sites in no language. A function counts as a call, not
            # as a variable, method, hash key or `sub` of that name.
            r"\b(?:Math::Trig|Math::BigInt|Math::BigFloat|Math::Complex|PDL)\b"
            r"|(?<![$@%&>\w:{-])(?<!sub )(?:sin|cos|exp|log|sqrt|atan2|s?rand)\b(?=[ \t]*[($@\d]|[ \t]*;)"
            r"|\bPOSIX::(?:a?(?:sin|cos|tan)h?|pow|log1p|log2|log10|expm1|exp2|cbrt|hypot|[lt]gamma|erfc?)\b"
            r"|\bStatistics::(?:Basic|Descriptive)(?:::\w{1,40})?(?:->new\b|(?=[ \t]*\())"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Metaprogramming and Symbol table hacks.
        "reflection_metaprogramming": re.compile(
            r"\b(AUTOLOAD|DESTROY|BEGIN|UNITCHECK|CHECK|INIT|END|tie|untie|bless|overload)\b|\*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*=\s*(?:\\|&)|goto\s+&"
            # #12170: code from text, a method looked up or called by name, a symbol table or glob reached by name, the call
            # stack, and the B / Sub::Util / Moose introspection calls
            r"|(?<![$@%&>\w:-])eval[ \t]*+\(?[ \t]*+(?:[$\"']|qq?\b)|->can[ \t]*\(|->\$\w{1,60}[ \t]*\("
            r"|[%*@&]\{[ \t]*[\"']|(?<![$@%&>\w:-])caller\b(?![ \t]*=>)"
            r"|\bB::svref_2object\b|\bSub::(?:Util|Name)::(?:set_)?subname\b|->meta->"
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            r"\b(?:use|require|no)\s+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (PERL) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Anchored to `^[ \t]*`. While `use` is evaluated at
            # compile-time and is typically top-level, `require` is evaluated at
            # runtime and is very frequently scoped inside `if` statements or
            # subroutines to defer loading heavy modules. The line anchor blinded
            # the engine to these runtime inclusions.
            #
            # THE FIX: Stripped the `^` anchor and rely on the `\b` word boundary
            # to capture module loading anywhere in the execution path.
            # =====================================================================
            r"\b(?:use|require|no)\s+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*)"
            # #10715: group 2, read only after `use parent` / `use base`: a `qw` list or quoted names. A leading
            # `-norequire` matches neither, so nothing is loaded. Every repeat is bounded.
            + r"(?=(?:\s{0,80}(?:\(\s{0,80})?("
            + r"qw\s{0,8}(?:"
            + "|".join(
                (r"\([^()]{0,600}\)", r"\[[^\[\]]{0,600}\]", r"\{[^{}]{0,600}\}", r"<[^<>]{0,600}>", r"/[^/]{0,600}/")
            )
            + r")|"
            + _QUOTED_NAME
            + r"(?:\s{0,40},\s{0,40}"
            + _QUOTED_NAME
            + r"){0,20}))?)"
            # #10716: groups 3 / 4, `require "x.pl"` / `do "x.pl"`: a literal file name (no `$` / `@` interpolation,
            # not the left side of a `.` concatenation). `->do(...)`, `Foo::do(...)` and `$do` are not the keyword.
            + r"|(?<![\w$@%&:])(?<!->)(?:require|do)(?![\w])[ \t]{0,40}(?:\([ \t]{0,40})?"
            + r"(?:'([^'\n$@\\]{1,300}\.\w{1,8})'|\"([^\"\n$@\\]{1,300}\.\w{1,8})\")"
            + r"(?![ \t]{0,40}\)?[ \t]{0,40}\.)",
            re.M,
        ),
        # 25. ownership: Authorship metadata.
        # #2882 contract: C2 `=head1 COPYRIGHT|LICENSE` out; `=head1 AUTHORS` captures the paragraph (C3)
        "ownership": re.compile(
            r"^=head1[ \t]+AUTHORS?\b[^\n]*(?:\n+[ \t]*(\S[^\n]*))?|^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])[ \t]*(?:\*/|-->)?[ \t]*$|@author:?[ \t]+(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags.
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries: View Horizon. Server-Side Rendering computation boundaries.
        "ssr_boundaries": re.compile(
            # #2899: bare `render`/`template` matched ordinary words; anchored to the
            # call form a server handler actually uses.
            r"\b(Mojolicious::Controller|Dancer2|Catalyst::Controller|reply->|to_app)\b|\b(?:render|template)\s*\("
        ),
        # 32. events: Pub/Sub Network. Event-driven architecture signatures and message brokers.
        "events": re.compile(
            # #12170: `catch` handles an exception (safety's), so it left this list
            r'\b(?:emit|once|unsubscribe|Mojo::EventEmitter|AnyEvent->condvar)\b|\b(?:on|subscribe)\s+[\'"]'
            # #12170: a broker client, a publish by the broker's name, a D-Bus signal
            r"|\b(?:Net::AMQP::RabbitMQ|AnyEvent::RabbitMQ|Net::RabbitFoot|Kafka::Producer|Net::MQTT::Simple)->new\b"
            r"|\$\w{0,40}(?:redis|mqtt|mq|amqp|channel|kafka|nats|producer|pubsub)\w{0,40}->publish\b|->emit_signal\b"
        ),
        # 33. dependency_injection: Inversion of Control. Inversion of Control (IoC) injection markers.
        "dependency_injection": re.compile(r"\b(Bread::Board|Beam::Wire|IOC|container|resolve|inject|service)\b"),
        # 34. macros: Preprocessor Hooks. Compiler pragmas or source filters.
        "macros": re.compile(
            r"\b(Filter::Simple|Filter::Util::Call|Devel::Declare|Keyword::Declare)\b|^[ \t]*BEGIN[ \t]*\{",
            re.M,
        ),
        # 35. pointers: Memory Map. Explicit tracking of memory addressing or references.
        # UPDATED: Removed '\\[$@%&*]\w+' to stop flagging standard pass-by-reference variables.
        # #2898: contract-level absence. ->{key}/->[i] and the sigil-derefs ($$, @$,
        # %$, &$) are all GC-managed reference operations; perl exposes no raw memory
        # address the way c/cpp/zig (which read the sentence) do.
        "pointers": None,
        # 36. memory_alloc: Manual Memory Management. Explicit heap manipulations or reference count controls.
        "memory_alloc": re.compile(
            r"\b(Scalar::Util::weaken|Scalar::Util::isweak|Internals::SvREFCNT|Internals::SvREADONLY|undef|Devel::Peek)\b"
        ),
        # 37. inline_asm: Bare Metal. #12132: only Inline::ASM embeds machine code; `use Inline C` compiles C and binds its
        # functions, which is `ipc_rpc_bridges`' foreign-function call.
        "inline_asm": re.compile(r"\buse[ \t]+Inline[ \t]+(?:\([ \t]*)?['\"]?ASM\b"),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: The Professional. Structured logging and observability frameworks.
        "telemetry": re.compile(
            # Ruling 2026-12-27 (#12194): only a call that records counts; naming Log4perl, Log::Any or Mojo::Log sets a logger up.
            r"\b(?:log_(?:info|debug|warn|error|fatal))\b|->(?:debug|info|warn|error|fatal|trace)\b"
            r"|(?<![$@%&>\w])(?:Sys::Syslog::)?syslog[ \t]*\(|->create_span\b",  # #12170
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): The Amateur / Space Debris. Ad-hoc debug statements.
        # #3340: no `sprintf` -- it formats a string and prints nothing (the C family's
        # rule excludes it too). spamassassin Makefile.PL's `macro_ref` returned a
        # sprintf and was recorded as a debug_prints wrapper.
        # #12170: output addressed to a file handle is no site; Carp's warnings and the dumpers that print are.
        "debug_prints": re.compile(
            r"\b(?:(?:print|say|printf)\b(?!" + _TO_FILE_HANDLE + r")|warn\b)"
            r"|(?<![$@%&>\w])(?:Carp::)?(?:carp|cluck)\b(?=[ \t]*[($\"'])"
            r"|\bsyswrite[ \t]*+\(?[ \t]*+\*?STD(?:OUT|ERR)\b"
            r"|\bDevel::Peek::Dump\b|\bData::Printer::p\b"
        ),
        # 40. explicit_casts (Explicit Type Casting): The "Trust Me" Tax. Explicitly bypassing the type-checker or manual blessing.
        # UPDATED: Removed the pointer/reference overlap.
        "explicit_casts": re.compile(
            # #12203: the builtin, not a `$int` variable, `->hex` method, `sub ord` or `{hex}` / `int =>` key.
            # No `ref`: it returns a type name and converts nothing (ruling 2026-12-28).
            r"(?:(?<![\w$@%&])(?<!->)(?<!::)(?<!sub )|(?<=CORE::))"
            r"(?:int|oct|hex|vec|chr|ord|bless)(?!\w|::|\}|[ \t]{0,40}=>)"
            # #12203: library and method conversions. `sprintf` formats, so it is no site (ruling 2026-12-28).
            r"|\bMath::Big(?:Int|Float|Rat)->new\b|\bnew[ \t]{1,8}Math::Big(?:Int|Float|Rat)\b"
            r"|->[ \t]{0,8}(?:from_(?:hex|oct|bin)|numify|stringify|to_string|as_(?:string|number|int|float|hex|oct|bin)"
            r"|bstr|bsstr|strptime|parse_datetime)\b"
            r"|(?:(?<![\w$@%&:])(?<!->)(?<!sub )|(?<=POSIX::))(?:strptime|strtol|strtoul|strtod)(?!\w)(?=[ \t]{0,8}[($]|[ \t]{1,8}[\"'])"
            r"|(?:(?<![\w$@%&:])(?<!->)(?<!sub )|(?<=Date::Parse::))str2time(?!\w)(?=[ \t]{0,8}[($]|[ \t]{1,8}[\"'])"
            r"|(?:(?<![\w$@%&:])(?<!->)(?<!sub )|(?<=Socket::))inet_(?:aton|ntoa|pton|ntop)(?!\w)(?=[ \t]{0,8}[($]|[ \t]{1,8}[\"'])"
            r"|(?<![\w$@%&:])(?<!->)version->(?:parse|declare|new)\b|(?<![\w$@%&:])(?<!->)(?<!sub )qv[ \t]{0,8}\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?:(?<![\w$@%&:])(?<!->)(?<!sub )|(?<=Encode::)|(?<=\$enc->)|(?<=\$encoding->))(?:en|de)code(?:[ \t]*\([ \t]*|[ \t]+)(?:"
            + CHARSET
            + r"|\$(?:enc|encoding|charset|cs)\b)"
            r"|\$(?:enc|encoding)->(?:en|de)code[ \t]*\(|(?<![$@%&>-])\b(?:encode|decode)_utf8(?=[ \t]*\(|[ \t]+\$)|\butf8::(?:encode|decode|upgrade|downgrade)[ \t]*\("
            r"|(?<![\w$@%&>-])(?:un)?pack[ \t]{0,8}\(?[ \t]{0,8}[\"'](?:[CcU]0?\*|U0C\*|C0U\*|A\*|a\*)[\"']"
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort): The Detonators. Forcefully destroying the current execution context.
        "panics_and_aborts": re.compile(
            r"\b(die|confess|croak|exit|BAIL_OUT)\b|\bPOSIX::(?:_exit|abort)\b|(?<![\w>:$&])_exit[ \t]*\("  # #12170
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) Forcing a thread to sleep or blocking waits.
        # #12170: Time::HiRes, `select` used as a sleep, a timed condition wait, an event loop's timer
        "thread_sleeps": re.compile(
            r"\bsleep\b|(?<![$@%&>\w])(?:Time::HiRes::)?(?:usleep|nanosleep)\b(?=[ \t]*[($\d])"
            r"|\bselect[ \t]*\([ \t]*undef[ \t]*,[ \t]*undef[ \t]*,[ \t]*undef[ \t]*,|(?<![$@%&>\w])cond_timedwait\b"
            r"|\b(?:AnyEvent|Mojo::IOLoop)->(?:timer|recurring)\b"
        ),
        # 43. bitwise_ops (Bitwise Operations) Manipulating raw bytes and memory registers.
        # UPDATED: Added negative lookbehinds '(?<![=!])~' to ignore Perl regex operators.
        # #2899: binary `|` requires spacing so regex-literal alternation (m/a|b/) no
        # longer counts; perl bitwise-or is conventionally written spaced.
        # #12170: a compound `|=` is a site (ruling 2026-12-28); a heredoc opener `<<"END"` / `<<END` is not a shift.
        "bitwise_ops": re.compile(
            r"(?<!&)&(?!&)|(?<= )\|(?= )|(?<!\|)\|=(?![=~])|(?<=[\w)\]])<<|<<(?!~?[\"'A-Za-z_])|>>|\^|(?<![=!<])~"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12202: the `lock` builtin and method, condition variables, `flock`, mutex guard methods and a semaphore's up / down (by the receiver's
            # name for the plain `up` / `down`). `use threads::shared` and `Thread::Semaphore->new` import or create, no site.
            r"(?<![$@%&{\w:-])(?<!sub )lock(?!\w|[ \t]*(?:=>|\}))"
            r"|(?<![$@%&>\w-])(?:cond_(?:wait|timedwait|signal|broadcast)|flock)(?=[ \t]*[($@\\])"
            r"|->[ \t]*(?:down_nb|down_force|down_timed|synchronize|lock_exclusive|lock_shared|lock_ex|unlock)\b"
            r"|\$\w{0,40}[Ss]em(?:aphore)?(?:s)?\w{0,40}(?:(?:->)?[\[{][^\]}\n]{0,60}[\]}])?->[ \t]*(?:down|up)\b"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final)) Explicitly locking data so it cannot be mutated.
        "immutability_locks": re.compile(r"\b(Readonly|Const::Fast|Internals::SvREADONLY)\b"),
        # 46. cleanup (Resource Cleanup / Teardown) Explicitly destroying state or releasing resources.
        "cleanup": re.compile(
            r"(?<!sub )\bDESTROY\b|\b(?:close|closedir)\b|\bundef\b(?=[ \t]*\(|[ \t]+[\$@%*])|->[ \t]*finish\b|\bfinish[ \t]*\(|^[ \t]*END[ \t]*\{"
            # #12170: removed files and directories, a socket shut down, a tie or a connection released, a teardown block
            r"|(?<![$@%&>\w:-])(?:unlink|rmdir|untie|shutdown)\b(?=[ \t]*[($@%\"'])"
            r"|(?<![$@%&>\w])(?:File::Path::)?(?:remove_tree|rmtree)(?=[ \t]*[($@\"'])|->disconnect\b"
            r"|(?<!sub )\b(?:finally|defer)[ \t]*\{",
            re.M,
        ),  # #2888 C3: `return undef` yields a value, only `undef $x` destroys one; C1/C3: `sub finish {` declares and `=head2 finish` documents; call or arrow form only
        # 47. encapsulation Explicitly hiding logic from the rest of the application.
        # #2766: contract-level absence. `my`/`state`/`local` are lexical scoping of
        # every variable -- scope is not API visibility; perl has no per-name
        # non-public marker (package symbols are all reachable).
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers) Waiting to receive state from an external broadcast.
        # #12201: a subscription call, or a handler bound to a signal (`%SIG`, sigaction, AnyEvent / EV watchers).
        # 'IGNORE', 'DEFAULT' and undef bind none; a declared `sub on` is no call.
        "listeners": re.compile(
            r"(?<!sub )\b(?:on|subscribe)[ \t]*\(|->once[ \t]*\(|\badd_listener\b"
            r"|\$SIG[ \t]*\{[^}\n]{1,40}\}[ \t]*(?:\|\|)?=(?![=~>])(?![ \t]*(?:[\"'](?:IGNORE|DEFAULT)?[\"']|undef\b))"
            r"|@SIG[ \t]*\{[^}\n]{1,80}\}[ \t]*=|\bsigaction[ \t]*\("
            r"|\b(?:AnyEvent->(?:signal|child)|EV::(?:signal|child))\b"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs) Code that bypasses test verification.
        # #2899: `skip` anchored to Test::More's call shapes (skip(..., skip "why", n,
        # skip $why, n) so a hash key or POD item spelling the word no longer counts.
        "test_skip": re.compile(r"\bskip\s*(?:\(|[\"'\$])|\btodo_skip\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Perl Specifics) ---
        # auth_middleware (#3004): a method call on an Authen:: package (the CPAN
        # auth family), the credential check, and PAM. Arrow/call-anchored so the
        # package name in a string and `sub check_password` never count.
        # #3641: possessive name segments (`::` / `->` never start with a name character): linear, same matches
        "auth_middleware": re.compile(
            r"\bAuthen::[" + ID_CONTINUE + r"]++(?:::[" + ID_CONTINUE + r"]++)*+->[" + ID_CONTINUE + r"]+\("
            r"|->check_password\("
            r"|\bpam_authenticate\("
        ),
        "serialization_parsing": re.compile(
            r"\b(Storable::(?:thaw|fd_retrieve)|JSON::(?:decode_json|from_json)|YAML::(?:Load|LoadFile))\b"
        ),
        # BUG FIX: the trailing `\s*[/\W]` allowed the delimiter check to
        # be satisfied by an ordinary whitespace/punctuation character
        # that has nothing to do with a regex delimiter -- `\W` matches
        # ANY non-word char, including plain space. This meant an
        # ordinary bareword-named scalar (`$s`, `$m`, `$y`) followed by
        # any operator or even just a space (`$s = 5;`, `my $y = 1;`)
        # was misclassified as the `s///`/`m//`/`y///` operator. Dropped
        # `\s*` (real delimiter usage never has a space before the
        # opening delimiter) and narrowed the trailing class to actual
        # Perl regex delimiter punctuation, excluding whitespace and the
        # ordinary-code characters (`=`, `;`, `,`) that triggered the
        # false positive.
        # #12132: `tr///` / `y///` map characters and take no pattern, so neither they nor the `=~` that binds them count;
        # `split` counts with the pattern it opens on. A closing bracket opens no pattern (`$s)`), nor does a sigiled
        # name (`$s{key}`, `%s`).
        "regex_execution": re.compile(
            r"(?:=~|!~)(?![ \t]*(?:tr|y)\b[ \t]*[^\w\s=,;)])"
            r"|(?<![$@%\w])split\b[ \t]*+(?:\([ \t]*+)?(?:/|(?:qr|m)\b[/{\[(<!|#~^]|['\"$](?=[^\n]))"
            r"|(?<![$@%\w])(?:qr|m|s)[/{\[(<!|#~^]"
        ),  # Catches Perl's native binding operators and regex quotes
        # #2899: `time` no longer matches sigil-carrying variables ($time[5], @time).
        "time_date_logic": re.compile(
            r"\b(localtime|gmtime|Time::HiRes|sleep)\b|(?<![\$@%" + ID_CONTINUE + r"])time\b(?!\s*[\[{])"
        ),
        # BUG FIX: the whole alternation used to be wrapped in \b(...)\b.
        # \b requires a word/non-word transition; `system\s*\(` and
        # `exec\s*\(` both END in a literal `(` (non-word), so the
        # trailing \b could never match once the paren was followed by
        # anything else non-word (e.g. a string-literal quote or
        # variable sigil) -- meaning `system("ls")` and `exec("ls")`,
        # the two most common forms, never matched at all. Each
        # alternative now carries only the boundary that makes sense
        # for its own shape (leading \b for word-prefixed forms, none
        # for the punctuation-delimited backtick form).
        "ipc_rpc_bridges": re.compile(
            r"\bsystem\s*\(|\bexec\s*\(|\bfork\b|\bIPC::Open[23]\b|\bqx\b|`.*`"
            r"|\buse[ \t]+Inline[ \t]+(?:\([ \t]*)?['\"]?(?:CPP|C)\b"
        ),  # Backticks and qx// are shell executions,
        # system_config_mutation (#3084): contract-level absence. config writes
        # are file I/O or backtick/system command text (io's /
        # high_risk_execution's); Win32::Registry-style modules are bespoke
        # imports this contract excludes.
        "system_config_mutation": None,
    },
}
