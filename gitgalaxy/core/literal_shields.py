"""Per-language string-literal shields (owner decision 2026-11-29, batch 1 of "mask string literals by default";
batch 2 adds specs with no tree-sitter oracle -- pli, rexx, abap, easytrieve, clist, hlasm -- validated by traps and
a hand read of 30 random literals per language, owner policy (a) 2026-11-30).

`outside_literals` (#4136) compares a match against a shielded copy of the code stream in which every
string, character, regex and heredoc literal (and every comment) is blanked, interpolation holes kept as
code. Python and the brace languages use `detector._build_brace_safe_stream` /
`_build_indentation_safe_stream`; those are shaped for C-like and python syntax and misread other
languages' literals (a lisp `'x`, a lua `#t`, a shell `#`, a ruby `%w[]`, a haskell `foldl'`).
This module holds one verified literal spec PER LANGUAGE and one scanner that runs it.

    shield_literals(code, lang) -> str            same length as `code`; literal and comment characters
                                                  -> space (newlines kept); interpolation-hole code kept
    literal_mask(code, lang) -> bytearray | None  per character: MASK_* below (None for a language with no spec)

The spec table `SPECS` is data: comment markers, quote forms (open, close, escape, doubled-quote escape,
interpolation hole), and the names of the language's context-sensitive forms (`features`: heredocs,
ruby `%w`, perl `q//`, the apostrophe/prime/transpose ambiguity, ...). Each feature is one method of
`_Scanner`; `tests/test_literal_shields.py` pins every one with traps written from the language's own spec.

Rules shared by every language (they are what keeps a wrong guess local):
  * an unterminated literal or block comment ends at the end of its OPENING LINE, never later: it can not
    swallow the rest of the file;
  * a context-sensitive opener that is not clearly a literal (division vs regex, modulo vs `%w`, transpose
    vs string, prime vs char) is left as code;
  * the scan is one linear pass; the caller builds the shielded copy once per file segment.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

MASK_CODE = 0
MASK_DELIM = 1  # opening/closing delimiter, prefix, flags
MASK_STRING = 2  # literal interior
MASK_COMMENT = 3

_WS = " \t"
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}


@dataclass(frozen=True)
class Q:
    """One delimited literal form."""

    open: str
    close: str | None = None  # default: same as open
    esc: str | None = "\\"  # backslash escapes the next character
    doubled: bool = False  # a doubled close delimiter is an escaped quote (`''`, `""`)
    multiline: bool = True
    hole: str | None = None  # interpolation opener: "#{", "${", "$(", "{", "$"
    nest: bool = False  # bracket pairs nest (`%q(a(b)c)`)
    maxlines: int = 0  # a literal that runs past this many lines is not one (a mis-read `/`); 0 = no limit
    after: str | None = None  # characters allowed right after the close (tcl: a quoted word ends at a word boundary)
    zskip: bool = False  # lua `\\z`: skips the whitespace (newlines too) after it
    closed_only: bool = False  # an unterminated opener is code, not a literal to the end of its line (m4)

    @property
    def end(self) -> str:
        return self.close if self.close is not None else self.open


@dataclass(frozen=True)
class LitSpec:
    quotes: tuple[Q, ...] = ()
    # (marker, context): context None = anywhere, "word" = at a word start (shell, powershell), "cmd" = tcl,
    # "nodollar" = not right after a `$` or `${` (livecode `$#`, m4 `${#var}`)
    line_comments: tuple[tuple[str, str | None], ...] = ()
    block_comments: tuple[tuple[str, str, bool], ...] = ()  # open, close, nested
    features: tuple[str, ...] = ()  # context-sensitive forms, in priority order
    code_backslash: bool = False  # a backslash in code escapes the next character (shell, perl, tcl)
    comment_strings: bool = False  # strings inside block comments are lexed (ocaml, fsharp)
    triggers: str = ""  # extra regex alternatives that can start a literal at a word


@dataclass
class _Heredoc:
    ident: str
    indent: bool  # terminator may be indented (`<<-`, `<<~`)
    interp: bool
    hole: str | None
    end_literal: bool = True  # the terminator line is part of the literal (tree-sitter: ruby, perl yes, shell no)
    esc: str | None = "\\"  # escape character inside the body (an hcl heredoc has none)


# interpolation hole openers per hole kind (`Q.hole`); a hole is code, the text around it is the literal
HOLES: dict[str, tuple[str, ...]] = {
    "#{": ("#{",),  # ruby, crystal, elixir
    "shell": ("$(", "${", "`"),  # `$((..))` is `$(` + a paren
    "perl": ("${", "@{"),
    "ps": ("$(",),
    "jl": ("$(", "$"),  # `$name` is a hole whose text is just the name
    "{": ("{",),  # f# / nim interpolation (`{{` is a literal brace)
    "[": ("[",),  # tcl command substitution
    "hcl": ("${", "%{"),  # template interpolation and directive; `$${` / `%%{` are escapes (literal text)
    "nix": ("${",),  # `$${` is literal text
    "make": ("$(", "${"),  # a make reference: make expands it before the shell ever sees the quote
    "m4sh": ("$(",),  # a shell command substitution in a configure script's `"..."` value
}

YAML_BLOCK_SCALAR_IS_LITERAL = False  # a `run: |` body is an embedded program: code, not a yaml literal

HOLE_DEPTH = 12  # holes nested deeper than this are literal text
HOLE_SPAN = 4000  # an interpolation hole that does not close within this many characters is not one

# --- helpers ---------------------------------------------------------------------------------------------

_RUBY_KW = frozenset(
    {"if", "unless", "while", "until", "when", "and", "or", "not", "return", "elsif", "case", "then", "do", "puts", "print",
     "p", "yield", "in", "else", "begin", "rescue", "ensure"}
)  # fmt: skip
_PERL_KW = frozenset(
    {"if", "unless", "while", "until", "and", "or", "not", "return", "split", "grep", "map", "join", "x", "lt", "gt", "le",
     "ge", "eq", "ne", "cmp", "print", "push", "unshift", "when", "elsif", "foreach", "for", "else", "ref", "scalar",
     "defined", "lc", "uc", "die", "warn"}
)  # fmt: skip
_CHAR = re.compile(r"'(?:\\(?:u\{[0-9a-fA-F ]+\}|x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{4}|[0-7]{1,3}|o[0-7]+|.)|[^'\\\n])'")
_HS_CHAR = re.compile(r"'(?:\\(?:\^[@-_]|[0-9]+|x[0-9a-fA-F]+|o[0-7]+|[A-Z]+|.)|[^'\\\n])'")
_PERL_SIMPLE_BLOCK = re.compile(r"[$@]\{\s*\^?\w+\s*\}")
_FLAG_RE = re.compile(r"[A-Za-z]*")
_WORD_BEFORE = re.compile(r"[A-Za-z0-9_?!]+$")
# PL/I string suffixes (Enterprise PL/I LRM: bit, hex, graphic, mixed, widechar, UTF strings); REXX hex/binary strings
_PLI_SUFFIX = re.compile(r"(?i:BX|B[1-4]?|GX|G|M|WX|XN|XU|UX|X|U|A|E)(?![A-Za-z0-9_@#$])")
_REXX_SUFFIX = re.compile(r"(?i:[XB])(?![A-Za-z0-9_.!?@#$])")
_REXX_CMD_BEFORE = re.compile(
    r"(?i)[ \t]*(?:[A-Za-z_.!?$#@][\w.!?$#@]*:[ \t]*)?(?:ADDRESS[ \t]+[A-Za-z_$#@][\w$#@]*[ \t]+)?$"
)
_REXX_CMD_AFTER_KW = re.compile(r"(?i)\b(?:THEN|ELSE|OTHERWISE)[ \t]+(?:ADDRESS[ \t]+[A-Za-z_$#@][\w$#@]*[ \t]+)?$")
_REXX_CONT_LINES = 20  # a TSO/E string continued by a trailing comma: lines it may span
_CLIST_STR = re.compile(r"&(?:NR)?STR\(", re.IGNORECASE)
_CLIST_VAR = re.compile(r"(?<!&)&+[A-Za-z@#$][A-Za-z0-9@#$_]*")
_HLASM_ATTRS = frozenset("LTKNDISO")  # data attributes L' T' K' N' D' I' S' O' (HLASM Language Reference)


class _Scanner:
    def __init__(self, code: str, lang: str, spec: LitSpec):
        self.s = code
        self.n = len(code)
        self.lang = lang
        self.spec = spec
        self.mask = bytearray(self.n)
        self.pending: list[_Heredoc] = []
        self.noheredoc = 0
        self.halt = False
        self._handlers: list[Callable[[int], int | None]] = [
            getattr(self, "f_" + f) for f in spec.features if not f.startswith("line_")
        ]
        self._line_hooks: list[Callable[[int], int | None]] = [
            getattr(self, "l_" + f[5:]) for f in spec.features if f.startswith("line_")
        ]
        self._rx = self._trigger_rx(False)
        self._rx_hole = self._trigger_rx(True)
        self._last: dict[str, int] = {}
        self._no_end: dict[tuple[str, bool], int] = {}  # (terminator, indented) -> a position after which none exists
        self.steps = 0
        self.hole_depth = 0
        self._flow_end = -1  # yaml: the close of the flow collection the scan is in (-1: none)
        self._docker_ps = False  # dockerfile: a `SHELL ["powershell", ...]` is in force
        self._logical: dict[int, int] = {}  # physical line start -> logical line start (`logical_line_begin`)
        self.max_steps = 6 * self.n + 100_000  # a hard bound on the work, whatever the input (see `scan`)

    # ---- driver -------------------------------------------------------------------------------------------

    def _trigger_rx(self, with_brackets: bool) -> re.Pattern[str]:
        sp = self.spec
        alts: list[str] = [r"\n"]
        if with_brackets:
            alts.append(r"[{}()\[\]`]")
        alts += [re.escape(q.open) for q in sp.quotes]
        alts += [re.escape(m) for m, _c in sp.line_comments]
        alts += [re.escape(o) for o, _c, _n in sp.block_comments]
        if sp.code_backslash:
            alts.append(r"\\")
        alts += [_FEATURE_TRIGGERS[f] for f in sp.features if _FEATURE_TRIGGERS.get(f)]
        return re.compile("|".join(alts))

    def run(self) -> bytearray:
        first = self.line_start(0)  # a hook that consumed line 1 (a comment line) says where scanning resumes
        self.scan(first if first is not None else 0, None)
        return self.mask

    def mark(self, a: int, b: int, v: int) -> None:
        if b > a:
            self.mask[a:b] = bytes([v]) * (b - a)

    def scan(self, i: int, closer: str | None, limit: int | None = None) -> int:
        """Scan code from `i`; with `closer`, stop at its matching close bracket and return its index
        (-1 when it is not found before `limit`)."""
        s = self.s
        n = self.n if limit is None else limit
        opener = {")": "(", "}": "{", "]": "["}.get(closer or "", "")
        depth = 0
        rx = self._rx_hole if closer is not None else self._rx
        while i < n and not self.halt:
            self.steps += 1
            if self.steps > self.max_steps:
                self.halt = True  # an adversarial input: stop, what is left stays code (nothing more is blanked)
                break
            m = rx.search(s, i, n)
            if m is None:
                break
            i = m.start()
            c = s[i]
            if c == "\n":
                if self.pending:
                    i = self.flush_heredocs(i)
                else:
                    i += 1
                nxt = self.line_start(i) if i < n else None
                i = nxt if nxt is not None else i
                continue
            j = self.try_literal(i)
            if j is not None:
                i = j
                continue
            if closer is not None:
                if c == opener:
                    depth += 1
                elif c == closer:
                    if depth == 0:
                        return i
                    depth -= 1
            i += 1
        return -1 if closer is not None else n

    def try_literal(self, i: int) -> int | None:
        s = self.s
        sp = self.spec
        for h in self._handlers:
            r = h(i)
            if r is not None:
                return r
        for o, c, nested in sp.block_comments:
            if s.startswith(o, i):
                return self.block_comment(i, o, c, nested)
        for marker, ctx in sp.line_comments:
            if s.startswith(marker, i) and self.comment_ctx(i, ctx):
                return self.line_comment(i)
        for q in sp.quotes:
            if s.startswith(q.open, i):
                r = self.read_quote(i, q, strict=q.closed_only)
                if r is not None:
                    return r
        if sp.code_backslash and s[i] == "\\":
            return i + 2
        return None

    def line_start(self, i: int) -> int | None:
        """Hook run at the start of every physical line (pod, `=begin`, `%{`)."""
        for f in self._line_hooks:
            r = f(i)
            if r is not None:
                return r
        return None

    # ---- comments -----------------------------------------------------------------------------------------

    def eol(self, i: int) -> int:
        j = self.s.find("\n", i)
        return self.n if j < 0 else j

    def comment_ctx(self, i: int, ctx: str | None) -> bool:
        if ctx is None:
            return True
        s = self.s
        p = s[i - 1] if i else "\n"
        if ctx == "word":
            return p in " \t\n\r;|&()" or i == 0
        if ctx == "cmd":  # tcl: a comment starts where a command could
            j = i - 1
            while j >= 0 and s[j] in _WS:
                j -= 1
            return j < 0 or s[j] in "\n;{["
        if ctx == "nodollar":  # livecode / m4: `$#` is an argument count, m4sh `${#var}` a length: no comment
            return not (s.endswith("$", 0, i) or s.endswith("${", 0, i))
        if ctx == "m4dnl":  # m4: `dnl` is a macro name, so a whole word (`])dnl`, not `xdnl` or `dnl_x`)
            nxt = s[i + 3] if i + 3 < self.n else "\n"
            return not (p.isalnum() or p == "_" or nxt.isalnum() or nxt == "_")
        if ctx == "col1":  # abap `*` comment line: column 1 only
            return i == 0 or p == "\n"
        if ctx in (
            "linestart",
            "lead",
        ):  # a comment is a whole line (dockerfile) / the first non-blank of its line (easytrieve `*`)
            j = i - 1
            while j >= 0 and s[j] in _WS:
                j -= 1
            return j < 0 or s[j] == "\n"
        if ctx == "ws":  # yaml: `#` starts a comment only after whitespace (`a#b` belongs to a plain scalar)
            return i == 0 or p in " \t\n\r"
        if ctx == "make":  # make: anywhere unless `\#`; on a recipe line the text is the shell's (a word start)
            if self.recipe_line(i):
                return p in " \t\n\r;|&()" or i == 0
            return p != "\\"
        if ctx == "dashrun":  # haskell: `--` not part of an operator such as `-->` or `|--`
            j = i
            while j < self.n and s[j] == "-":
                j += 1
            nxt = s[j] if j < self.n else "\n"
            before = s[i - 1] if i else " "
            sym = "!#$%&*+./<=>?@\\^|~:"
            return nxt not in sym and before not in sym
        return True

    def line_comment(self, i: int) -> int:
        e = self.eol(i)
        self.mark(i, e, MASK_COMMENT)
        return e

    def block_comment(self, i: int, o: str, c: str, nested: bool) -> int | None:
        s = self.s
        j = i + len(o)
        depth = 1
        while j < self.n and not self.halt:
            self.steps += 1
            if self.steps > self.max_steps:
                self.halt = True
                break
            if self.spec.comment_strings and s[j] in "\"'":
                j = self._comment_literal(j)
                continue
            if nested and s.startswith(o, j):
                depth += 1
                j += len(o)
                continue
            if s.startswith(c, j):
                depth -= 1
                j += len(c)
                if depth == 0:
                    self.mark(i, j, MASK_COMMENT)
                    return j
                continue
            j += 1
        e = self.eol(i)  # unterminated: this line only
        self.mark(i, e, MASK_COMMENT)
        return e

    def _comment_literal(self, j: int) -> int:
        """Inside an ocaml / f# comment a string (`"*)"`) or char (`'"'`) is lexed, so it can not close the comment."""
        s = self.s
        if s[j] == "'":
            m = re.compile(r"'(?:\\.[^']{0,3}|[^'\\\n])'").match(s, j)
            return m.end() if m else j + 1
        k = j + 1
        while k < self.n and s[k] not in '"\n':
            k += 2 if s[k] == "\\" else 1
        return k + 1 if k < self.n and s[k] == '"' else j + 1

    # ---- generic delimited literal ------------------------------------------------------------------------

    def match_hole(self, j: int, key: str) -> str | None:
        """The hole opener of kind `key` starting at `j`, or None (`$name` needs a name; `{{` is a literal brace)."""
        s = self.s
        for o in HOLES[key]:
            if s.startswith(o, j):
                if o == "$":
                    return o if _IDENT.match(s, j + 1) else None
                if o == "{" and s.startswith("{{", j):
                    return None
                if key in ("hcl", "nix") and j and s[j - 1] == o[0]:
                    return None  # `$${` / `%%{`: an escaped opener, literal text
                if key == "perl" and _PERL_SIMPLE_BLOCK.match(s, j):
                    return None  # `${name}` / `@{name}` is a plain variable, no code to keep
                return o
        return None

    def read_quote(self, i: int, q: Q, open_len: int | None = None, *, strict: bool = False) -> int | None:
        """Read the literal opened at `i` and mark it. Unterminated: ends at the end of the opening line
        (`strict`: None instead, so the caller can fall back to code)."""
        s, n = self.s, self.n
        ol = len(q.open) if open_len is None else open_len
        end = q.end
        j = i + ol
        last = self._last.get(end)
        if last is None:
            last = self._last[end] = s.rfind(end)
        if last < j:  # no closing delimiter anywhere after the opener
            return None if strict else self._unterminated(i, ol)
        depth = 0
        opener = q.open[-1] if q.nest else ""
        spans: list[tuple[int, int]] = []
        start = hi = j
        nl = 0
        while j < n and not self.halt:
            self.steps += 1
            if self.steps > self.max_steps:
                self.halt = True
                break
            c = s[j]
            if q.esc is not None and c == q.esc:
                j += 2
                if q.zskip and s[j - 1 : j] == "z":
                    while j < n and s[j] in " \t\r\n":
                        j += 1
                continue
            if q.doubled and s.startswith(end + end, j):
                j += 2 * len(end)
                continue
            if q.nest and c == opener and opener != end:
                depth += 1
            elif s.startswith(end, j):
                if depth:
                    depth -= 1
                    j += len(end)
                    continue
                if q.after is not None and s[j + len(end) : j + len(end) + 1] not in ("", *q.after):
                    break  # `"a"b`: not a quoted word, so this `"` did not open one
                spans.append((start, j))
                self.mark(i, i + ol, MASK_DELIM)
                for a, b in spans:
                    self.mark(a, b, MASK_STRING)
                self.mark(j, j + len(end), MASK_DELIM)
                return j + len(end)
            elif q.hole is not None:
                if q.hole == "{" and s.startswith("{{", j):
                    j += 2
                    continue
                o = self.match_hole(j, q.hole)
                if o is not None:
                    r = self.read_hole(j, o)
                    if r is not None:
                        spans.append((start, j))
                        hi = max(hi, r)
                        start = j = r
                        continue
            if c == "\n":
                if not q.multiline:
                    break
                if q.maxlines:
                    nl += 1
                    if nl > q.maxlines:
                        break
            j += 1
        # unterminated: undo what a hole scanned, then end at the opening line (later lines are scanned afresh)
        self.mark(i, hi, MASK_CODE)
        return None if strict else self._unterminated(i, ol)

    def _unterminated(self, i: int, ol: int) -> int:
        e = self.eol(i + ol)
        self.mark(i, i + ol, MASK_DELIM)
        self.mark(i + ol, e, MASK_STRING)
        return e

    def read_hole(self, j: int, opener: str) -> int | None:
        """The hole opened at `j`: mark its delimiters, scan its code. Returns the index after it, or None when
        it does not close within `HOLE_SPAN` characters (then its `#{` is just literal text)."""
        s = self.s
        if opener == "$":  # a variable reference `$name`: the text is the name
            m = _IDENT.match(s, j + 1)
            return m.end() if m else j + 1
        if self.hole_depth >= HOLE_DEPTH:
            return None
        k = j + len(opener)
        closer = "`" if opener == "`" else {"{": "}", "(": ")", "[": "]"}[opener[-1]]
        saved = self.noheredoc
        if s.startswith("$((", j):
            self.noheredoc += 1
        self.hole_depth += 1
        e = self.scan(k, closer, min(self.n, k + HOLE_SPAN))
        self.hole_depth -= 1
        self.noheredoc = saved
        if e < 0:  # not closed: forget what the attempt marked
            self.mark(j, min(self.n, k + HOLE_SPAN), MASK_CODE)
            return None
        # the delimiters (`#{`, `$(`, `}`, ...) stay CODE, like the hole's text: a rule match may start at the opener
        # (shell `time_date_logic` begins at the `(` of `"$(date)"`) and a match is judged by its first non-blank character
        return e + 1

    # ---- heredocs -----------------------------------------------------------------------------------------

    def flush_heredocs(self, nl: int) -> int:
        """At the newline `nl` ending a line that opened heredocs: read each body in order."""
        s, n = self.s, self.n
        cur = nl + 1
        pend, self.pending = self.pending, []
        for h in pend:
            k = cur
            found = tstart = -1
            failed_at = self._no_end.get((h.ident, h.indent))
            if failed_at is not None and cur >= failed_at:
                continue  # a heredoc with this terminator already found none after an earlier point
            while k < n:
                e = self.eol(k)
                line = s[k:e].rstrip("\r")
                if line == h.ident or (h.indent and line.strip() == h.ident):
                    found, tstart = e, k
                    break
                k = e + 1
            if found < 0:
                self._no_end[(h.ident, h.indent)] = cur
                continue  # no terminator: nothing is blanked, no cascade
            self.mark(cur - 1, cur, MASK_STRING)  # the newline that opens the body counts (tree-sitter does)
            self.mark_body(cur, found if h.end_literal else tstart, h.hole if h.interp else None, h.esc)
            cur = min(found + 1, n)
        return cur

    def mark_body(self, a: int, b: int, key: str | None, esc: str | None = "\\") -> None:
        """Mark [a, b) as literal interior, leaving the interpolation holes of kind `key` as code."""
        if key is None:
            self.mark(a, b, MASK_STRING)
            return
        j = seg = a
        while j < b:
            if esc is not None and self.s[j] == esc:
                j += 2
                continue
            o = self.match_hole(j, key)
            if o is None:
                j += 1
                continue
            r = self.read_hole(j, o)
            if r is None:
                j += len(o)
                continue
            self.mark(seg, j, MASK_STRING)
            j = seg = max(r, j + len(o))
        self.mark(seg, b, MASK_STRING)

    def add_heredoc(self, h: _Heredoc) -> None:
        if not self.noheredoc:
            self.pending.append(h)

    # ---- context helpers ----------------------------------------------------------------------------------

    def prev_sig(self, i: int) -> int:
        s = self.s
        j = i - 1
        while j >= 0 and s[j] in _WS:
            j -= 1
        return j

    def value_before(self, i: int, kw: frozenset[str] = frozenset(), *, spaced_cmd: bool = True) -> bool:
        """True when what precedes `i` ends a value (so `/`, `%`, `'` are operators, not literal openers)."""
        s = self.s
        j = self.prev_sig(i)
        if j < 0 or s[j] == "\n":
            return False
        p = s[j]
        if p in ")]}\"'`":
            return True
        if p in "?!" and not (j and (s[j - 1].isalnum() or s[j - 1] == "_")):
            return False  # `!%w[a]`, `?` ternary: an operator, not a method-name suffix
        if p.isalnum() or p in "_?!$@":
            m = _WORD_BEFORE.search(s, max(0, j - 40), j + 1)
            w = m.group(0) if m else ""
            k = j - len(w)
            if k >= 0 and s[k] in "$@%&" and self.lang == "perl":
                return True  # a perl variable
            if k >= 0 and s[k] in ".:" and self.lang in ("ruby", "crystal"):
                return True
            if w in kw:
                return False
            # `puts /x/`, `puts %w[a]`: a command call with an argument
            return not (spaced_cmd and j < i - 1 and i + 1 < self.n and s[i + 1] not in " \t\n=")
        return False

    def shift_before(self, i: int) -> bool:
        """perl: `$x <<EOT` / `1<<FLAG` is a shift; `print <<EOT` / `= <<EOT` is a heredoc."""
        s = self.s
        j = self.prev_sig(i)
        if j < 0 or s[j] == "\n":
            return False
        p = s[j]
        if p in ")]}" or p.isdigit():
            return True
        if p.isalnum() or p == "_":
            m = _WORD_BEFORE.search(s, max(0, j - 40), j + 1)
            k = j - len(m.group(0)) if m else j
            return k >= 0 and s[k] in "$@%&"
        return False

    def adjacent_value(self, i: int, extra: str = "") -> bool:
        p = self.s[i - 1] if i else " "
        return p.isalnum() or p in "_'" + extra

    # ================== features ===========================================================================

    # ---- ruby / crystal ----

    def f_ruby_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "?" or i + 2 >= self.n or self.value_before(i, _RUBY_KW, spaced_cmd=False):
            return None
        c = s[i + 1]
        if c in " \t\n":
            return None
        if c == "\\":
            m = re.compile(r"\\(?:u[0-9a-fA-F]{4}|u\{[0-9a-fA-F ]+\}|x[0-9a-fA-F]{1,2}|[0-7]{1,3}|.)").match(s, i + 1)
            if not m:
                return None
            e = m.end()
        else:
            if s[i + 2].isalnum() or s[i + 2] == "_":
                return None
            e = i + 2
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, e, MASK_STRING)
        return e

    def f_ruby_gvar(self, i: int) -> int | None:
        s = self.s
        if s[i] == "$" and i + 1 < self.n and s[i + 1] in "\"'`/;,":
            return i + 2
        return None

    def f_ruby_symbol(self, i: int) -> int | None:
        s = self.s
        if s[i] == ":" and i + 1 < self.n and s[i + 1] in "\"'" and (i == 0 or s[i - 1] != ":"):
            q = Q('"', hole="#{") if s[i + 1] == '"' else Q("'")
            r = self.read_quote(i + 1, q)
            if r is not None:
                self.mark(i, i + 1, MASK_DELIM)
            return r
        return None

    def f_ruby_percent(self, i: int) -> int | None:
        s = self.s
        if s[i] != "%" or i + 1 >= self.n:
            return None
        c1 = s[i + 1]
        if c1 in "qQwWiIrsx" and i + 2 < self.n and not (s[i + 2].isalnum() or s[i + 2] in " \t\n"):
            kind, d, ol = c1, s[i + 2], 3
        elif not (c1.isalnum() or c1 in " \t\n=") and c1 not in "%":
            kind, d, ol = "Q", c1, 2
        else:
            return None
        if d in ")]}>" or (i and s[i - 1] == "{"):  # a closer can not open; `{% ... %}` is a crystal macro tag
            return None
        if self.value_before(i, _RUBY_KW):
            return None
        interp = kind in "QWIrx"
        close = _PAIRS.get(d, d)
        q = Q(d if ol == 2 else s[i : i + 3], close, "\\", hole="#{" if interp else None, nest=d in _PAIRS)
        r = self.read_quote(i, q, ol, strict=True)
        if r is None:
            return None
        if kind == "r":
            r = self.regex_flags(r)
        return r

    def regex_flags(self, r: int) -> int:
        m = re.compile(r"[a-z]*").match(self.s, r)
        end = m.end() if m else r  # `[a-z]*` always matches (possibly empty); the guard is for the type checker
        self.mark(r, end, MASK_DELIM)
        return end

    def f_ruby_regex(self, i: int) -> int | None:
        s = self.s
        if s[i] != "/" or self.value_before(i, _RUBY_KW):
            return None
        if i + 1 < self.n and s[i + 1] in " =" and self.value_before(i, _RUBY_KW, spaced_cmd=False):
            return None
        # crystal: one line. Prism cuts a `#` inside a regex (`/[!#-+]/`) as a comment before the shield runs, and the
        # stranded `/` then paired with the next line's regex; a multi-line crystal regex is rare (0 in the corpus).
        q = Q("/", multiline=False, hole="#{") if self.lang == "crystal" else Q("/", maxlines=40, hole="#{")
        r = self.read_quote(i, q, strict=True)
        if r is None:
            return None
        return self.regex_flags(r)

    def f_ruby_heredoc(self, i: int) -> int | None:
        s = self.s
        if not s.startswith("<<", i) or s.startswith("<<<", i):
            return None
        m = re.compile(r"<<([~-]?)(?:([\"'`])([^\"'`\n]+)\2|([A-Za-z_]\w*))").match(s, i)
        if not m:
            return None
        flag, quote, qid, bare = m.group(1), m.group(2), m.group(3), m.group(4)
        if self.lang == "crystal" and not flag:
            return None
        if bare and not flag and not re.fullmatch(r"[A-Z_][A-Z0-9_]*", bare):
            return None
        if not flag and not quote and i and s[i - 1] not in " \t\n(,=[{|&" and s[i - 1].isalnum():
            return None
        if self.prev_word(i) == "class":
            return None
        ident = qid or bare
        self.add_heredoc(_Heredoc(ident, bool(flag), quote != "'", "#{"))
        return m.end()

    def prev_word(self, i: int) -> str:
        j = self.prev_sig(i)
        m = _WORD_BEFORE.search(self.s, max(0, j - 20), j + 1) if j >= 0 else None
        return m.group(0) if m else ""

    def l_ruby_begin(self, i: int) -> int | None:
        s = self.s
        if s.startswith("=begin", i) and (i + 6 >= self.n or s[i + 6] in " \t\r\n"):
            k = s.find("\n=end", i)
            if k < 0:
                e = self.eol(i)
                self.mark(i, e, MASK_COMMENT)
                return e
            e = self.eol(k + 1)
            self.mark(i, e, MASK_COMMENT)
            return e
        return None

    def l_pod(self, i: int) -> int | None:
        """Perl pod: `=word` at the start of a line through the `=cut` line."""
        s = self.s
        if i < self.n and s[i] == "=" and i + 1 < self.n and s[i + 1].isalpha():
            m = re.compile(r"^=cut\b.*$", re.M).search(s, i + 1)
            if m is None:
                e = self.eol(i)
                self.mark(i, e, MASK_COMMENT)
                return e
            self.mark(i, m.end(), MASK_COMMENT)
            return m.end()
        return None

    def l_data_end(self, i: int) -> int | None:
        s = self.s
        if s.startswith("__END__", i) or s.startswith("__DATA__", i):
            self.halt = True
        return None

    # ---- shell ----

    def f_shell_heredoc(self, i: int) -> int | None:
        s = self.s
        if not s.startswith("<<", i) or s.startswith("<<<", i) or self.noheredoc:
            return None
        if i and s[i - 1] == "<":
            return None
        m = re.compile(
            r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\([^\s;&|<>()'\"\\$]+)|([^\s;&|<>()'\"\\$0-9-][^\s;&|<>()'\"\\]*))"
        ).match(s, i)
        if not m:
            return None
        ident = m.group(2) or m.group(3) or m.group(4) or m.group(5)
        quoted = bool(m.group(2) or m.group(3) or m.group(4))
        self.add_heredoc(_Heredoc(ident, bool(m.group(1)), not quoted, "shell", end_literal=False))
        return m.end()

    def f_shell_dollar(self, i: int) -> int | None:
        s = self.s
        if s[i] != "$" or i + 1 >= self.n:
            return None
        c = s[i + 1]
        if c == "'":
            q = Q("$'", "'")
            return self.read_quote(i, q, 2)
        if c == '"':
            return self.read_quote(i, Q('$"', '"', hole="shell"), 2)
        if c in "#?$!@*-" or c.isdigit():
            return i + 2
        if s.startswith("$((", i):  # arithmetic expansion in code: a `<<` in it is a shift, never a heredoc
            self.noheredoc += 1
            e = self.scan(i + 3, ")", min(self.n, i + 3 + HOLE_SPAN))
            self.noheredoc -= 1
            if e < 0:
                return i + 3
            return e + 2 if s[e + 1 : e + 2] == ")" else e + 1
        return None

    # ---- perl ----

    def f_perl_sigil(self, i: int) -> int | None:
        """`$#`, `$"`, `$'`, `$/`, `$;` ...: special variables whose second character is not a delimiter."""
        s = self.s
        if s[i] == "$" and i + 1 < self.n and s[i + 1] in "#'\"`/\\;,.&!@+-<>()]|?^0123456789":
            return i + 2
        return None

    def f_perl_quotelike(self, i: int) -> int | None:
        s = self.s
        m = re.compile(r"(?:qq|qw|qx|qr|q|m|s|tr|y)(?![\w])").match(s, i)
        if not m:
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_$@%&*:" or (s[i - 1] == ">" and i > 1 and s[i - 2] == "-")):
            return None
        if i and s[i - 1] == "-":
            return None
        if self.prev_word(i) == "sub":
            return None
        op = m.group(0)
        k = m.end()
        while k < self.n and s[k] in _WS:
            k += 1
        if k >= self.n:
            return None
        d = s[k]
        spaced = k > m.end()
        if d in ",;)" or d.isspace() or d.isalnum() or d == "_" or (d == "#" and spaced):
            return None
        if d in "=}]>":  # `s => 1`, `{s}`, a comparison: not a quote-like operator
            return None
        two = op in ("s", "tr", "y")
        interp = op in ("qq", "qr", "m", "s", "qx") and d != "'"
        hole = "perl" if interp else None
        close = _PAIRS.get(d, d)
        q1 = Q(d, close, "\\", hole=hole, nest=d in _PAIRS)
        r = self.read_quote(i, q1, k + 1 - i, strict=True)
        if r is None:
            return None
        self.mark(i, k, MASK_DELIM)
        flags_at = r
        if two:
            if d in _PAIRS:
                p = r
                while p < self.n and s[p] in " \t\r\n":
                    p += 1
                if p >= self.n or s[p] in "\n":
                    return None
                d2 = s[p]
                close2 = _PAIRS.get(d2, d2)
                q2 = Q(d2, close2, "\\", hole="perl" if interp else None, nest=d2 in _PAIRS)
                r2 = self.read_quote(p, q2, strict=True)
                if r2 is None:
                    return None
                flags_at = r2
            else:
                # `s/a/b/`: the middle delimiter closed part 1 and opens part 2 (same delimiter)
                q2 = Q(d, d, "\\", hole=hole)
                self.mark(r - 1, r, MASK_DELIM)
                r2 = self.read_quote(r - 1, q2, 1, strict=True)
                if r2 is None:
                    return None
                flags_at = r2
        m2 = _FLAG_RE.match(s, flags_at)
        end2 = m2.end() if m2 else flags_at  # the flag pattern always matches (possibly empty)
        self.mark(flags_at, end2, MASK_DELIM)
        return end2

    def f_perl_regex(self, i: int) -> int | None:
        s = self.s
        if s[i] != "/":
            return None
        j = self.prev_sig(i)
        after_value = self.value_before(i, _PERL_KW, spaced_cmd=False) or (j >= 0 and s[j] == "}")
        if not after_value and j >= 0 and s[j] == "\n" and s.startswith("//", i):
            # #10753: `//` / `//=` leading a continuation line: judge by the last token on an earlier line
            # (`split\n  //, $s` and `=~\n  //` stay regexes: a keyword or operator ends that token)
            k = i - 1
            while k >= 0 and s[k].isspace():
                k -= 1
            if k >= 0:
                after_value = s[k] == "}" or self.value_before(k + 1, _PERL_KW, spaced_cmd=False)
        if after_value:
            for op in ("//=", "//", "/="):  # defined-or, divide-assign: consumed whole so `//` is never read as a regex
                if s.startswith(op, i):
                    return i + len(op)
            return None
        r = self.read_quote(i, Q("/", "/", "\\", maxlines=40, hole="perl"), strict=True)
        if r is None:
            return None
        return self.regex_flags(r)

    def f_perl_heredoc(self, i: int) -> int | None:
        s = self.s
        if not s.startswith("<<", i) or s.startswith("<<<", i):
            return None
        m = re.compile(r"<<(~?)(?:\"([^\"\n]+)\"|'([^'\n]+)'|([A-Za-z_]\w*))").match(s, i)
        if not m:
            return None
        if m.group(4) and not m.group(1) and self.shift_before(i):
            return None
        ident = m.group(2) or m.group(3) or m.group(4)
        self.add_heredoc(_Heredoc(ident, bool(m.group(1)), not m.group(3), "perl"))
        return m.end()

    # ---- julia ----

    def f_julia_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "'":
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_)]}'.!"):
            return None  # adjoint / transpose
        m = _CHAR.match(s, i)
        if not m:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, m.end() - 1, MASK_STRING)
        self.mark(m.end() - 1, m.end(), MASK_DELIM)
        return m.end()

    def f_julia_string(self, i: int) -> int | None:
        s = self.s
        # prefixed string / command literal: `r"..."`, `raw"..."`, `md"""..."""`, `b"..."`
        m = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)(?=["`])').match(s, i)
        if m and (i == 0 or not (s[i - 1].isalnum() or s[i - 1] in "_")):
            k = m.end()
            if s.startswith('"""', k):
                r = self.read_quote(k, Q('"""', esc="\\"), strict=False)
            elif s[k] == '"':
                r = self.read_quote(k, Q('"', esc="\\", multiline=True), strict=False)
            else:
                r = self.read_quote(k, Q("`", esc="\\"), strict=False)
            if r is not None:
                self.mark(i, k, MASK_DELIM)
            return r
        return None

    # ---- powershell ----

    def f_ps_here(self, i: int) -> int | None:
        s = self.s
        for op, cl, interp in (("@'", "'@", False), ('@"', '"@', True)):
            if s.startswith(op, i):
                m = re.compile(r"[ \t]*\r?\n").match(s, i + 2)
                if not m:
                    return None
                body = m.end()
                k = body
                failed_at = self._no_end.get((cl, True))
                if failed_at is not None and body >= failed_at:
                    k = self.n + 1
                while k <= self.n:
                    e = self.eol(k)
                    if s.startswith(cl, k):
                        self.mark(i, i + 2, MASK_DELIM)
                        self.mark_body(i + 2, k, "ps" if interp else None, "`")
                        self.mark(k, k + 2, MASK_DELIM)
                        return k + 2
                    if e >= self.n:
                        break
                    k = e + 1
                self._no_end[(cl, True)] = body
                e = self.eol(i)
                self.mark(i, e, MASK_STRING)
                return e
        return None

    # ---- elixir ----

    def f_ex_sigil(self, i: int) -> int | None:
        s = self.s
        if s[i] != "~":
            return None
        m = re.compile(r"~([A-Za-z]+)(\"\"\"|'''|[/|\"'(\[{<])").match(s, i)
        if not m:
            return None
        name, d = m.group(1), m.group(2)
        interp = name[0].islower()
        if len(d) == 3:
            r = self._ex_heredoc(i, d, m.end(), interp)
        else:
            q = Q(d, _PAIRS.get(d, d), "\\", hole="#{" if interp else None, nest=d in _PAIRS)
            r = self.read_quote(i, q, m.end() - i, strict=True)
        if r is None:
            return None
        self.mark(i, i + 1 + len(name), MASK_DELIM)
        m2 = re.compile(r"[a-zA-Z]*").match(s, r)
        end2 = m2.end() if m2 else r  # always matches (possibly empty)
        self.mark(r, end2, MASK_DELIM)
        return end2

    def _ex_heredoc(self, i: int, d: str, after: int, interp: bool) -> int | None:
        r = self.read_quote(i, Q(d, hole="#{" if interp else None), after - i)
        return r

    def f_ex_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "?" or i + 1 >= self.n:
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_?!"):
            return None
        c = s[i + 1]
        if c in " \t\n":
            return None
        e = i + 3 if c == "\\" else i + 2
        if c == "\\" and i + 2 >= self.n:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, e, MASK_STRING)
        return e

    def f_ex_atom(self, i: int) -> int | None:
        s = self.s
        if s[i] == ":" and i + 1 < self.n and s[i + 1] in "\"'" and (i == 0 or s[i - 1] != ":"):
            q = Q(s[i + 1], hole="#{")
            r = self.read_quote(i + 1, q)
            if r is not None:
                self.mark(i, i + 1, MASK_DELIM)
            return r
        return None

    # ---- erlang ----

    def f_erl_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "$" or i + 1 >= self.n:
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] == "_"):
            return None
        e = i + 3 if s[i + 1] == "\\" else i + 2
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, min(e, self.n), MASK_STRING)
        return min(e, self.n)

    def f_erl_atom(self, i: int) -> int | None:
        """A quoted atom `'it''s'`/`'a b'` is an identifier, not a string: skipped so its quote
        characters and `%` never open a literal or comment, but left as code."""
        s = self.s
        if s[i] != "'":
            return None
        j = i + 1
        while j < self.n and s[j] != "\n":
            if s[j] == "\\":
                j += 2
                continue
            if s[j] == "'":
                return j + 1
            j += 1
        return i + 1

    # ---- haskell ----

    def f_hs_pragma(self, i: int) -> int | None:
        """`{-# LANGUAGE ... #-}` is a pragma, not a comment: the `decorators` rule reads it, so it stays code."""
        return i + 3 if self.s.startswith("{-#", i) else None

    def f_hs_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "'":
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_'"):
            return None  # a prime in an identifier (`foldl'`) or a promoted/TH quote after a name
        m = _HS_CHAR.match(s, i)
        if not m:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, m.end() - 1, MASK_STRING)
        self.mark(m.end() - 1, m.end(), MASK_DELIM)
        return m.end()

    def f_hs_string(self, i: int) -> int | None:
        s = self.s
        if s[i] != '"':
            return None
        j = i + 1
        while j < self.n:
            c = s[j]
            if c == "\\":
                if j + 1 < self.n and s[j + 1] in " \t\r\n":  # string gap: `\<white>\`
                    k = j + 1
                    while k < self.n and s[k] in " \t\r\n":
                        k += 1
                    if k < self.n and s[k] == "\\":
                        j = k + 1
                        continue
                j += 2
                continue
            if c == '"':
                self.mark(i, i + 1, MASK_DELIM)
                self.mark(i + 1, j, MASK_STRING)
                self.mark(j, j + 1, MASK_DELIM)
                return j + 1
            if c == "\n":
                break
            j += 1
        e = self.eol(i)
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, e, MASK_STRING)
        return e

    # ---- ocaml / fsharp ----

    def f_ml_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "'":
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_'"):
            return None
        m = re.compile(
            r"'(?:\\(?:[\\\"'ntbr ]|[0-9]{3}|x[0-9a-fA-F]{2}|o[0-3][0-7]{2}|u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4})|[^'\\\n])'"
        ).match(s, i)
        if not m:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, m.end() - 1, MASK_STRING)
        self.mark(m.end() - 1, m.end(), MASK_DELIM)
        return m.end()

    def f_ml_quoted(self, i: int) -> int | None:
        s = self.s
        if s[i] != "{":
            return None
        m = re.compile(r"\{([a-z_]*)\|").match(s, i)
        if not m:
            return None
        close = "|" + m.group(1) + "}"
        k = s.find(close, m.end())
        if k < 0:
            return None
        self.mark(i, m.end(), MASK_DELIM)
        self.mark(m.end(), k, MASK_STRING)
        self.mark(k, k + len(close), MASK_DELIM)
        return k + len(close)

    def f_fs_strings(self, i: int) -> int | None:
        s = self.s
        m = re.compile(r'(\$@|@\$|\$|@)?("""|")').match(s, i)
        if not m or (i and (s[i - 1].isalnum() or s[i - 1] in "_")):
            return None
        pre, d = m.group(1) or "", m.group(2)
        interp = "$" in pre
        verbatim = "@" in pre
        if d == '"""':
            q = Q('"""', esc=None, hole="{" if interp else None)
        elif verbatim:
            q = Q('"', esc=None, doubled=True, hole="{" if interp else None)
        else:
            q = Q('"', esc="\\", hole="{" if interp else None)
        r = self.read_quote(i, q, m.end() - i)
        if r is not None:
            self.mark(i, i + len(pre), MASK_DELIM)
            if r < self.n and s[r : r + 1] == "B" and not (r + 1 < self.n and s[r + 1].isalnum()):
                self.mark(r, r + 1, MASK_DELIM)
                r += 1
        return r

    def f_fs_op(self, i: int) -> int | None:
        if self.s.startswith("(*)", i):
            return i + 3
        return None

    # ---- scheme ----

    def f_scm_char(self, i: int) -> int | None:
        s = self.s
        if s.startswith("#\\", i) and i + 2 < self.n:
            e = i + 3
            if s[i + 2].isalnum():
                while e < self.n and (s[e].isalnum() or s[e] in "-_+"):
                    e += 1
            self.mark(i, i + 2, MASK_DELIM)
            self.mark(i + 2, e, MASK_STRING)
            return e
        return None

    def f_scm_bar(self, i: int) -> int | None:
        s = self.s
        if s[i] == "|" and not (i and s[i - 1] == "#"):
            j = i + 1
            while j < self.n and s[j] not in "|\n":
                if s[j] == "\\":
                    j += 1
                j += 1
            if j >= self.n or s[j] != "|":
                return i + 1
            # #10128: `|odd (name|` stays a name, but its parentheses must not count in a paren balance.
            for k in range(i + 1, j):
                if s[k] in "()":
                    self.mark(k, k + 1, MASK_STRING)
            return j + 1
        return None

    # ---- matlab ----

    def f_ml_ellipsis(self, i: int) -> int | None:
        if self.s.startswith("...", i):
            return self.line_comment(i)
        return None

    def f_mat_quote(self, i: int) -> int | None:
        s = self.s
        c = s[i]
        if c == "'":
            if i and (s[i - 1].isalnum() or s[i - 1] in "_)]}'."):
                return None  # transpose
            return self.read_quote(i, Q("'", esc=None, doubled=True, multiline=False))
        if c == '"':
            return self.read_quote(i, Q('"', esc=None, doubled=True, multiline=False))
        return None

    def l_mat_block(self, i: int) -> int | None:
        s = self.s
        e = self.eol(i)
        if s[i:e].strip() in ("%{", "#{"):
            depth = 0
            k = i
            while k < self.n:
                e2 = self.eol(k)
                t = s[k:e2].strip()
                if t in ("%{", "#{"):
                    depth += 1
                elif t in ("%}", "#}"):
                    depth -= 1
                    if depth == 0:
                        self.mark(i, e2, MASK_COMMENT)
                        return e2
                k = e2 + 1
            self.mark(i, e, MASK_COMMENT)
            return e
        return None

    # ---- nim ----

    def f_nim_string(self, i: int) -> int | None:
        s = self.s
        m = re.compile(r'(?:([A-Za-z_][A-Za-z0-9_]*)|(&))?(""")|(?:([A-Za-z_][A-Za-z0-9_]*)|(&))?(")').match(s, i)
        if not m:
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_"):
            return None
        ident = m.group(1) or m.group(2) or m.group(4) or m.group(5) or ""
        triple = m.group(3) is not None
        k = i + len(ident)
        interp = ident in ("fmt", "&")
        hole = "{" if interp else None
        if triple:
            e = s.find('"""', k + 3)
            if e < 0:
                return None
            while e + 3 < self.n and s[e + 3] == '"':
                e += 1
            self.mark(i, k + 3, MASK_DELIM)
            self.mark(k + 3, e, MASK_STRING)
            self.mark(e, e + 3, MASK_DELIM)
            return e + 3
        raw = bool(ident) and not interp
        q = Q('"', esc=None if raw else "\\", doubled=raw, multiline=False, hole=hole)
        r = self.read_quote(k, q)
        if r is not None:
            self.mark(i, k, MASK_DELIM)
        return r

    def f_nim_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "'":
            return None
        if i and (s[i - 1].isalnum() or s[i - 1] in "_`"):
            return None
        m = _CHAR.match(s, i)
        if not m:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, m.end() - 1, MASK_STRING)
        self.mark(m.end() - 1, m.end(), MASK_DELIM)
        return m.end()

    def f_backtick_ident(self, i: int) -> int | None:
        """`` `name` `` is an identifier (nim, r): skipped, left as code."""
        s = self.s
        if s[i] != "`":
            return None
        j = s.find("`", i + 1, self.eol(i))
        return j + 1 if j > 0 else i + 1

    # ---- crystal ----

    def f_cr_char(self, i: int) -> int | None:
        s = self.s
        if s[i] != "'":
            return None
        m = _CHAR.match(s, i)
        if not m:
            return None
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, m.end() - 1, MASK_STRING)
        self.mark(m.end() - 1, m.end(), MASK_DELIM)
        return m.end()

    # ---- lua ----

    def f_lua_long(self, i: int) -> int | None:
        """`[[...]]` / `[==[...]==]` long strings and `--[[...]]` / `--[==[...]==]` long comments."""
        s = self.s
        comment = s.startswith("--", i)
        k = i + 2 if comment else i
        m = re.compile(r"\[(=*)\[").match(s, k)
        if not m:
            return None
        close = "]" + m.group(1) + "]"
        e = s.find(close, m.end())
        if e < 0:  # unterminated: this line only
            e2 = self.eol(i)
            self.mark(i, e2, MASK_COMMENT if comment else MASK_STRING)
            return e2
        if comment:
            self.mark(i, e + len(close), MASK_COMMENT)
        else:
            self.mark(i, m.end(), MASK_DELIM)
            self.mark(m.end(), e, MASK_STRING)
            self.mark(e, e + len(close), MASK_DELIM)
        return e + len(close)

    # ---- r ----

    def f_r_raw(self, i: int) -> int | None:
        s = self.s
        m = re.compile(r"[rR](\"|')(-*)([(\[{])").match(s, i)
        if not m or (i and (s[i - 1].isalnum() or s[i - 1] in "_.")):
            return None
        quote, dashes, br = m.groups()
        close = _PAIRS[br] + dashes + quote
        k = s.find(close, m.end())
        if k < 0:
            return None
        self.mark(i, m.end(), MASK_DELIM)
        self.mark(m.end(), k, MASK_STRING)
        self.mark(k, k + len(close), MASK_DELIM)
        return k + len(close)

    # ---- sql (sqlite, postgresql, db2_sql) ----

    def f_sql_prefixed(self, i: int) -> int | None:
        """A prefixed string constant: `X'..'` / `B'..'` / `N'..'` / `G'..'` / `GX'..'` / `UX'..'` / `U&'..'` (doubled `''`
        only) and postgres `E'..'`, the one form where a backslash escapes (`E'it\\'s'`). The prefix is part of the literal."""
        s = self.s
        m = _SQL_PREFIX.match(s, i)
        if not m or (i and (s[i - 1].isalnum() or s[i - 1] in "_$")):
            return None
        esc = "\\" if m.group(1) in ("E", "e") else None
        return self.read_quote(i, Q("'", esc=esc, doubled=True), open_len=m.end() - i)

    def f_sql_ident(self, i: int) -> int | None:
        """A quoted identifier `"name"` (`""` escapes a quote; sqlite also `` `name` ``) is a NAME, not a string: tree-sitter
        reads an identifier and a rule hit in it is a hit on a table or column name. Skipped as code so a `'` or `--` inside
        it can not open a literal or comment; an unclosed one is a plain character."""
        s = self.s
        q = s[i]
        if q not in '"`':
            return None
        e = self.eol(i)  # linear: a failed scan ends at a run of `""` pairs, and the next quote closes at once
        j = i + 1
        while j < e:
            if s[j] == q:
                if s.startswith(q + q, j):
                    j += 2
                    continue
                return j + 1
            j += 1
        return i + 1

    def f_sql_bracket_ident(self, i: int) -> int | None:
        """sqlite `[name]` (the MS Access / T-SQL quoting sqlite accepts): skipped as code, on one line."""
        s = self.s
        if s[i] != "[":
            return None
        e = self.eol(i)
        # an earlier `[` on this line found no `]` before its end: neither will this one (keeps the scan linear)
        if self._last.get("sql]") == e:
            return i + 1
        j = s.find("]", i + 1, e)
        if j < 0:
            self._last["sql]"] = e
            return i + 1
        return j + 1

    # ---- tcl ----

    def f_tcl_quote(self, i: int) -> int | None:
        """A double quote opens a quoted word only at the start of a word; in the middle of one it is a character.

        Inside braces Tcl does no quote processing at all: the braced word is code (a `proc`/`if` body, parsed again when
        it runs) or data (SQL, JSON, an expected result) depending on the command, and a lexer cannot tell which. There a
        quoted word must close on its OWN line unless that line ends in a backslash continuation (`uplevel 1 "\\` + a
        code template, macports common.tcl); a quote that does not is data (`SELECT json_valid('" \\( "')` paired
        with a quote three lines down in batch 1) and stays code. At brace depth 0 Tcl parses `"..."` itself, so a
        quoted word may span lines (up to 12).

        Two shapes inside braces are an `expr` expression, where Tcl's expression parser reads `"..."` as a string (#10754):
        a quote right after an expression operator (`[permutation]=="x"`, `($a eq "x")`) opens one even mid-word, and a
        string closed on its line may be followed by `)`, `,` or an operator (`"yes") || $y`). Both stay single-line."""
        s = self.s
        if s[i] != '"':
            return None
        in_braces = bool(self._tcl_brace_depth(i))
        if i and s[i - 1] not in " \t\n;{[" and not (in_braces and s[i - 1] in _TCL_EXPR_BEFORE):
            return None
        e = self.eol(i)
        if in_braces and not s[i:e].rstrip("\r").endswith("\\"):
            q = Q('"', '"', "\\", hole="[", multiline=False, after=" \t\r\n;]}" + _TCL_EXPR_AFTER)
        else:
            q = Q('"', '"', "\\", hole="[", maxlines=12, after=" \t\r\n;]}")
        return self.read_quote(i, q, strict=True)

    def _tcl_brace_depth(self, i: int) -> int:
        """Brace nesting depth at `i` (a backslash-escaped brace does not count), from one linear pass built on first use."""
        depth = getattr(self, "_tcl_depth", None)
        if depth is None:
            depth = bytearray(self.n)
            d, k, s = 0, 0, self.s
            while k < self.n:
                c = s[k]
                depth[k] = min(d, 255)
                if c == "\\":
                    if k + 1 < self.n:
                        depth[k + 1] = min(d, 255)
                    k += 2
                    continue
                if c == "{":
                    d += 1
                elif c == "}" and d:
                    d -= 1
                k += 1
            self._tcl_depth = depth
        return depth[i]

    # ---- yacc / lex (one language id: `.y` grammars and `.l` scanners) ----

    _YACC_DECL = re.compile(
        r"^%(?:token|union|start|type|left|right|nonassoc|define|expect|parse-param|lex-param|pure)\b", re.M
    )

    def l_yacc_line(self, i: int) -> int | None:
        """Sections and lex patterns. A yacc/lex file is `definitions %% rules %% user code`; `%{ ... %}` blocks and the
        user-code section are C (or Go for goyacc) and get the spec's ordinary quotes. A LEX pattern is not C: in
        `\"[^"]*\"` the quote inside a `[...]` class and the escaped `\"` are characters, a `'` is an ordinary character,
        and only a `"..."` run is a quoted literal. A pattern starts in column 0 of the rules section (or after the name
        of a definition `name  pattern` in the definitions section) and ends at the first whitespace outside quotes and
        brackets; the action after it is code. A column-0 line inside a multi-line `{ ... }` action is code (brace depth,
        counted from the code characters the scan has already classed). A `.y` grammar (it declares `%token` / `%union`
        / ...) has no patterns: its `'c'` and `"..."` tokens are ordinary literals."""
        st = getattr(self, "_yy", None)
        if st is None:
            st = self._yy = {"sec": 0, "code": False, "lex": not self._YACC_DECL.search(self.s), "pos": 0, "depth": 0}
        s = self.s
        # brace depth over the code characters scanned since the last line start (linear over the file)
        d = st["depth"]
        for k in range(st["pos"], i):
            if self.mask[k] == MASK_CODE:
                c = s[k]
                if c == "{":
                    d += 1
                elif c == "}" and d:
                    d -= 1
        st["pos"], st["depth"] = i, d
        e = self.eol(i)
        line = s[i:e].rstrip()
        if line == "%%":
            st["sec"] += 1
            st["depth"] = 0
            return None
        if line.startswith("%{"):
            st["code"] = True
            return None
        if line.startswith("%}"):
            st["code"] = False
            return None
        if not st["lex"] or st["code"] or st["sec"] >= 2 or d or not line or s[i] in " \t":
            return None
        if line.startswith(("/*", "//", "%")):
            return None
        j = i
        if st["sec"] == 0:  # definition: `name<ws>pattern` (the pattern runs to the end of the line)
            m = re.compile(r"[A-Za-z_][\w-]*[ \t]+").match(s, i, e)
            if m is None:
                return None
            j = m.end()
        r = self._lex_pattern(j, e, to_eol=st["sec"] == 0)
        st["pos"] = r  # braces inside a pattern (`[{]`, `{D}+`) are not action braces
        return r

    def _lex_pattern(self, j: int, e: int, to_eol: bool) -> int:
        s = self.s
        while j < e:
            c = s[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":  # a character class: quotes inside are characters
                k = j + 1
                if k < e and s[k] == "^":
                    k += 1
                if k < e and s[k] == "]":
                    k += 1
                while k < e and s[k] != "]":
                    k += 2 if s[k] == "\\" else 1
                j = min(k + 1, e)
                continue
            if c == '"':
                k = j + 1
                while k < e and s[k] != '"':
                    k += 2 if s[k] == "\\" else 1
                if k >= e:  # unterminated: the rest of the pattern stays code
                    return e
                self.mark(j, j + 1, MASK_DELIM)
                self.mark(j + 1, k, MASK_STRING)
                self.mark(k, k + 1, MASK_DELIM)
                j = k + 1
                continue
            if c in " \t" and not to_eol:
                return j
            j += 1
        return e

    # ---- cobol / fortran / ada (batch 2) ----

    def l_cobol_fixed_comment(self, i: int) -> int | None:
        """Fixed-format COBOL: a `*` or `/` in the indicator area (column 7) makes the whole line a comment. Prism has
        already removed these lines from the code stream; on raw text the sequence area (columns 1-6) is anything."""
        s = self.s
        k = i + 6
        if k >= self.n or s[k] not in "*/" or "\n" in s[i:k] or s.startswith("*>", k):
            return None  # (`*>` in column 7 is a free-format inline comment: the `*>` marker handles it)
        e = self.eol(i)
        self.mark(i, e, MASK_COMMENT)
        return e

    def f_cobol_prefix(self, i: int) -> int | None:
        """`X'FF'`, `N'..'`, `NX'..'`, `Z'..'`, `G'..'`, `B'..'`, `U'..'`: the prefix belongs to the literal, which is the
        ordinary doubled-quote, one-line form."""
        s = self.s
        m = _COBOL_PREFIX.match(s, i)
        if not m or (i and (s[i - 1].isalnum() or s[i - 1] in "-_")):
            return None
        r = self.read_quote(m.end(), Q(s[m.end()], esc=None, doubled=True, multiline=False))
        if r is None:
            return None
        self.mark(i, m.end(), MASK_DELIM)
        return r

    def f_f90_quote(self, i: int) -> int | None:
        """A Fortran character literal: `'..'` / `".."` with the delimiter doubled to escape it (no backslash escape), an
        optional kind prefix (`ck_'abc'`), and free-form continuation: a `&` that ends the line continues the literal
        on the next line after an optional leading `&`. Any other line end ends an unterminated literal."""
        s, n = self.s, self.n
        a = i
        m = _F90_KIND.match(s, i)
        if m:
            if i and (s[i - 1].isalnum() or s[i - 1] in "_%"):
                return None
            i = m.end()
        if i >= n or s[i] not in "'\"":
            return None
        qc = s[i]
        j = i + 1
        spans: list[tuple[int, int]] = []
        start = j
        while j < n:
            self.steps += 1
            c = s[j]
            if c == qc:
                if s.startswith(qc + qc, j):
                    j += 2
                    continue
                spans.append((start, j))
                self.mark(a, i + 1, MASK_DELIM)
                for x, y in spans:
                    self.mark(x, y, MASK_STRING)
                self.mark(j, j + 1, MASK_DELIM)
                return j + 1
            if c == "\n":
                k = j - 1
                while k > start and s[k] in " \t\r":
                    k -= 1
                if k >= start and s[k] == "&" and len(spans) < 255:
                    spans.append((start, j))
                    j += 1
                    while j < n and s[j] in " \t\r":
                        j += 1
                    start = j  # the leading `&` of the continuation line is part of the literal
                    if j < n and s[j] == "&":
                        j += 1
                    continue
                break
            j += 1
        e = self.eol(i)
        self.mark(a, i + 1, MASK_DELIM)
        self.mark(i + 1, e, MASK_STRING)
        return e

    def f_ada_char(self, i: int) -> int | None:
        """An Ada apostrophe is a character literal (`'x'`, the quote character itself) or an attribute /
        qualified-expression tick (`X'Length`, `T'(..)`, `F(x)'Img`). It is a tick right after a name (not a reserved
        word, except `all`), a `)` or a string; otherwise a char literal when exactly one character and a quote follow."""
        s = self.s
        if s[i] != "'":
            return None
        j = i - 1
        while j >= 0 and s[j] in " \t":
            j -= 1
        if j >= 0:
            p = s[j]
            if p in ')"':
                return None
            if p.isalnum() or p == "_":
                k = j
                while k >= 0 and (s[k].isalnum() or s[k] == "_"):
                    k -= 1
                word = s[k + 1 : j + 1].lower()
                if word not in _ADA_RESERVED or word == "all":
                    return None
        if i + 2 < self.n and s[i + 2] == "'" and s[i + 1] != "\n":
            self.mark(i, i + 1, MASK_DELIM)
            self.mark(i + 1, i + 2, MASK_STRING)
            self.mark(i + 2, i + 3, MASK_DELIM)
            return i + 3
        return None

    # ---- batch 2: configuration and build languages ----

    def line_begin(self, i: int) -> int:
        k = self.s.rfind("\n", 0, i)
        return k + 1

    def indent_of(self, a: int) -> int:
        """Columns of leading blanks of the line starting at `a`."""
        j = a
        while j < self.n and self.s[j] in _WS:
            j += 1
        return j - a

    def f_hcl_label(self, i: int) -> int | None:
        """A block label (`resource "aws_sns_topic" "alerts" {`, `module "vpc" {`, `provider "aws" {`) is a NAME, not a
        string: HCL's native syntax allows a label to be quoted or a bare identifier, and every hcl rule keys on the
        resource TYPE name a label carries. Skipped as code when the line so far is a block type plus labels and the line
        goes on to more labels and an opening `{`. tree-sitter reads it as a `string_lit` (the oracle leaves block labels
        out, `TS_SKIP_PARENT`)."""
        s = self.s
        if s[i] != '"':
            return None
        ls_ = s.rfind("\n", 0, i) + 1
        if not _HCL_LABEL_BEFORE.match(s, ls_, i):
            return None
        m = _HCL_LABEL_REST.match(s, i)
        if not m:
            return None
        return i + len(m.group(1))

    def f_hcl_heredoc(self, i: int) -> int | None:
        """`<<EOT` / `<<-EOT` ... `EOT`: the body is a template (holes are code). tree-sitter's heredoc node runs from the
        `<<` to the terminator, so the opener is a delimiter here (ruby's opener stays code)."""
        m = _HCL_HEREDOC.match(self.s, i)
        if not m:
            return None
        self.add_heredoc(_Heredoc(m.group(2), True, True, "hcl", esc=None))
        self.mark(i, m.end(), MASK_DELIM)
        return m.end()

    def f_yaml_quote(self, i: int) -> int | None:
        """A quoted scalar opens only where a scalar can start: after `: `, a `- ` entry, `[`, `{`, `,`, `? `, a tag or
        anchor, or at the start of a line (a quoted key). `don't` in a plain scalar, or `== 'push'` inside a plain `if:`
        expression, is part of that plain scalar."""
        s = self.s
        if s[i] not in "\"'" or not self.yaml_scalar_start(i):
            return None
        if self.yaml_in_program_key(i):  # `run: 'chmod 777 x'` is an embedded shell program, like a `run: |` body
            return None
        q = Q('"', maxlines=60) if s[i] == '"' else Q("'", esc=None, doubled=True, maxlines=60)
        return self.read_quote(i, q)

    def yaml_in_program_key(self, i: int) -> bool:
        """The quote at `i` is a value (or a flow/list entry) of an embedded-program key (`run`, `script`, ...)."""
        s = self.s
        lb = self.line_begin(i)
        head = s[lb:i]
        if _YAML_PROGRAM_SAME_LINE.match(head):
            return True
        if not _YAML_ENTRY_HEAD.match(head):
            return False
        ind = self.indent_of(lb)  # `- 'cmd'` under `script:`: the nearest less-indented line is the key
        k = lb
        while k > 0:
            pb = self.line_begin(k - 1)
            line = s[pb : k - 1]
            if line.strip() and not line.lstrip().startswith("#"):
                pi = self.indent_of(pb)
                if pi < ind or (pi == ind and not line.lstrip().startswith("-")):
                    return bool(_YAML_PROGRAM_KEY_LINE.match(line))
            k = pb
        return False

    def yaml_scalar_start(self, i: int) -> bool:
        """A node can start at `i`: at a line start, after `: `, a `- ` / `? ` indicator, a `!tag` / `&anchor`, or after
        `[`, `{`, `,` INSIDE a flow collection (in a plain scalar such as `if: contains(a, 'b')` they are text)."""
        s = self.s
        j = self.prev_sig(i)
        if j < 0 or s[j] == "\n":
            return True
        c = s[j]
        if c == ":":
            # `a:'b'` is one plain scalar in block context; `{"a":"b"}` (JSON style) is two nodes
            return j < i - 1 or i < self._flow_end
        if c in "-?":
            return (j == 0 or s[j - 1] in " \t\n") and j < i - 1
        if c in ",[{":
            return i < self._flow_end
        m = _YAML_PROP_BEFORE.search(s, max(0, j - 200), j + 1)
        if not m or m.start(1) >= i or j >= i - 1:
            return False  # `!=` in `${{ a != 'b' }}` is an operator inside a plain scalar, not a tag
        return self.yaml_scalar_start(m.start(1))  # the tag / anchor must itself start the node

    def f_yaml_flow(self, i: int) -> int | None:
        """`[` / `{` where a node can start opens a flow collection: remember where it closes (quotes skipped), so a
        `,` / `[` / `{` before a quote counts only inside one. Never consumes anything."""
        s, n = self.s, self.n
        if s[i] not in "[{" or i < self._flow_end or not self.yaml_scalar_start(i):
            return None
        depth = 0
        j = i
        lim = min(n, i + 20_000)
        while j < lim:
            self.steps += 1
            c = s[j]
            if c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
                if depth == 0:
                    self._flow_end = j
                    return None
            elif c in "\"'" and (s[j - 1] in " \t\n[{,:" if j else True):
                k = j + 1
                while k < lim and s[k] != c:
                    k += 2 if (c == '"' and s[k] == "\\") else 1
                j = k
            elif c == "#" and s[j - 1] in " \t\n":
                j = self.eol(j)
                continue
            j += 1
        self._flow_end = self.eol(i)  # not closed: a flow collection on this line only
        return None

    def f_yaml_block(self, i: int) -> int | None:
        """A `|` / `>` block scalar: its body is the lines indented deeper than the line holding the header. The body is
        an EMBEDDED PROGRAM or text (a GitHub Actions `run: |` is shell), so it is left as code and never lexed as yaml
        (a quote inside it is not a yaml scalar)."""
        s = self.s
        m = _YAML_BLOCK_HDR.match(s, i)
        if not m:
            return None
        j = self.prev_sig(i)
        if j < 0 or s[j] not in ":-?":
            m2 = _YAML_PROP_BEFORE.search(s, max(0, j - 200), j + 1) if j >= 0 else None
            if not m2:
                return None
        if s[j] in "-?" and not (j == 0 or s[j - 1] in " \t\n"):
            return None
        base = self.indent_of(self.line_begin(i))
        k = m.end()  # the newline ending the header line
        end = k
        while k < self.n:
            a = k + 1
            e = self.eol(a)
            line = s[a:e]
            if line.strip():
                if self.indent_of(a) <= base:
                    break
                end = e
            k = e
            if e >= self.n:
                break
        hdr_end = m.end() - len(m.group(0)) + len(m.group(0).rstrip("\n"))
        if YAML_BLOCK_SCALAR_IS_LITERAL:  # measured alternative, off (literal-shield-validation.md)
            self.mark(i, hdr_end, MASK_DELIM)
            self.mark(hdr_end, end, MASK_STRING)
        return end

    def f_nix_indented(self, i: int) -> int | None:
        """`''...''`: escapes `'''` (two quotes), `''$` (a dollar), `''\\x`; `${...}` is a hole. An identifier may end in
        `'` (`foo'`), so `''` right after one is not an opener."""
        s, n = self.s, self.n
        if not s.startswith("''", i) or (i and (s[i - 1].isalnum() or s[i - 1] in "_'-")):
            return None
        j = i + 2
        spans: list[tuple[int, int]] = []
        start = j
        while j < n and not self.halt:
            self.steps += 1
            if self.steps > self.max_steps:
                self.halt = True
                break
            if s.startswith("''", j):
                if s.startswith("'''", j) or s.startswith("''$", j):
                    j += 3
                    continue
                if s.startswith("''\\", j):
                    j += 4
                    continue
                spans.append((start, j))
                self.mark(i, i + 2, MASK_DELIM)
                for a, b in spans:
                    self.mark(a, b, MASK_STRING)
                self.mark(j, j + 2, MASK_DELIM)
                return j + 2
            o = self.match_hole(j, "nix")
            if o is not None:
                r = self.read_hole(j, o)
                if r is not None:
                    spans.append((start, j))
                    start = j = r
                    continue
            j += 1
        self.mark(i, j, MASK_CODE)
        return self._unterminated(i, 2)

    def f_docker_heredoc(self, i: int) -> int | None:
        """`RUN <<EOT` makes the heredoc body the PROGRAM the step runs (shell code, its own quotes are literals);
        `COPY <<EOF file` or `cat <<EOF` inside a RUN makes it data (a shell heredoc)."""
        s = self.s
        if not s.startswith("<<", i) or s.startswith("<<<", i) or self._docker_ps:
            return None
        a = self.logical_line_begin(i)
        # `RUN [--flag ...] <<EOT`: the prefix is short (a longer one is not a bare RUN plus flags; bounding it keeps
        # a long continued instruction from making every `<<` re-read it)
        if i - a <= 4000 and _DOCKER_RUN_PREFIX.match(re.sub(r"[\\`][ \t]*\r?\n", " ", s[a:i])):
            m = re.compile(r"<<-?[ \t]*([\"']?)[A-Za-z_][\w.-]*\1").match(s, i)
            return m.end() if m else None  # the body is scanned on as code
        return self.f_shell_heredoc(i)

    def logical_line_begin(self, i: int, escapes: str = "\\`") -> int:
        """The start of the logical line holding `i`: a physical line ending in one of `escapes` (dockerfile `\\` or
        `` ` ``, make `\\`) continues onto the next. Memoised per physical line, so the scan stays linear."""
        s = self.s
        a = self.line_begin(i)
        walked: list[int] = []
        while a not in self._logical:
            walked.append(a)
            if a < 2:
                break
            k = a - 2  # the character before the newline ending the previous line
            while k >= 0 and s[k] in " \t\r":
                k -= 1
            if k < 0 or s[k] not in escapes:
                break
            a = self.line_begin(k)
        top = self._logical.get(a, a)
        for w in walked:
            self._logical[w] = top
        return top

    def l_docker_shell(self, i: int) -> int | None:
        """`SHELL ["powershell", ...]` / `["pwsh", ...]`: from here on a RUN step is PowerShell (`` ` `` escapes, `""`
        doubles); any other SHELL switches back."""
        m = _DOCKER_SHELL.match(self.s, i)
        if m:
            self._docker_ps = bool(m.group(1))
        return None

    def f_docker_quote(self, i: int) -> int | None:
        s = self.s
        if s[i] not in "\"'":
            return None
        if self._docker_ps:
            if s[i] == '"':
                return self.read_quote(i, Q('"', esc="`", doubled=True, hole="ps"))
            return self.read_quote(i, Q("'", esc=None, doubled=True))
        if s[i] == '"':
            return self.read_quote(i, Q('"', hole="shell"))
        return self.read_quote(i, Q("'", esc=None))

    def f_docker_dollar(self, i: int) -> int | None:
        return None if self._docker_ps else self.f_shell_dollar(i)

    def recipe_line(self, i: int) -> bool:
        """make: the logical line holding `i` is a recipe line (starts with a TAB, or continues one with `\\`)."""
        return self.s[self.logical_line_begin(i, "\\")] == "\t"

    def f_make_quote(self, i: int) -> int | None:
        """make itself has no strings: a quoted value is text that a shell (a recipe, `$(shell)`, a `-D` flag) or a
        conditional (`ifeq "a" "b"`) reads as a string. On a recipe line it is the shell's quote. Elsewhere it is a
        one-line literal that make's comment still ends (`X = "a # b"` is `"a ` plus a comment), and an apostrophe
        after a word (`$(error don't)`) is text. `$(VAR)` / `${VAR}` inside a quote (single quotes too: make expands
        them first) is code; a quote after a backslash (`-DV=\\"1\\"`) is an escaped character."""
        s = self.s
        if s[i] not in "\"'" or (i and s[i - 1] == "\\"):
            return None
        if self.recipe_line(i):
            if s[i] == '"':
                return self.read_quote(i, Q('"', hole="make", multiline=False))
            return self.read_quote(i, Q("'", esc=None, hole="make", multiline=False))
        if s[i] == "'" and i and (s[i - 1].isalnum() or s[i - 1] == "_"):
            return None
        e = self.eol(i)
        h = i + 1
        while True:
            h = s.find("#", h, e)
            if h < 0 or s[h - 1] != "\\":
                break
            h += 1
        stop = e if h < 0 else h
        r = self.read_quote(i, Q(s[i], esc=None, hole="make", multiline=False), strict=True)
        if r is not None and r <= stop:
            return r
        if r is not None:
            self.mark(i, r, MASK_CODE)  # the close lies past make's comment: undo, the literal ends at the `#`
        self.mark(i, i + 1, MASK_DELIM)
        self.mark(i + 1, stop, MASK_STRING)
        return stop

    def f_asm_quote(self, i: int) -> int | None:
        """`'...'` closed on the same line (nasm string, `'a'` char). A quote right after a letter or digit is an
        apostrophe (`don't` in a `!` comment); gas `'c` with no closing quote stays code."""
        s = self.s
        if s[i] != "'" or (i and (s[i - 1].isalnum() or s[i - 1] == "_")):
            return None
        return self.read_quote(i, Q("'", esc=None, doubled=True, multiline=False), strict=True)

    # ---- html: only a tag's quoted attribute values and `<!-- -->` are literals; text content is not ----

    _HTML_TAG_OPEN = re.compile(r"<[A-Za-z]")
    _HTML_ATTR_Q = Q('"', esc=None, multiline=True, maxlines=40)
    _HTML_ATTR_Q1 = Q("'", esc=None, multiline=True, maxlines=40)

    def f_html_tag(self, i: int) -> int | None:
        """`<!-- ... -->` is a comment (unterminated: to the end of the file, as a browser reads it). Inside a start tag
        (`<name ...>`) a `"..."` or `'...'` attribute value is a literal, so a `>` or a marker in it is data; the tag
        ends at the first `>` outside a value. Text content (`it's`) is never a string: a lone quote there opens
        nothing. A value with no closing quote within 40 lines is not one (the tag stays code)."""
        s, n = self.s, self.n
        if s.startswith("<!--", i):
            e = s.find("-->", i + 4)
            e = n if e < 0 else e + 3
            self.mark(i, e, MASK_COMMENT)
            return e
        if not self._HTML_TAG_OPEN.match(s, i):
            return None
        j = i + 1
        while j < n and not self.halt:
            self.steps += 1
            if self.steps > self.max_steps:
                self.halt = True
                break
            c = s[j]
            if c == ">":
                return j + 1
            if c in "\"'" and s[:j].rstrip(" \t\r\n")[-1:] == "=":
                q = self._HTML_ATTR_Q if c == '"' else self._HTML_ATTR_Q1
                val_end = self.read_quote(j, q, strict=True)
                if val_end is None:
                    j += 1
                    continue
                j = val_end
                continue
            if c == "<" and s.startswith("<!--", j):
                return j  # a tag that never closed before the next comment
            j += 1
        return n

    # ---- pl/i, rexx: a quoted string may carry a type suffix (`'0'B`, `'C1'X`, `'41'x`) ----

    def _suffixed_quote(self, i: int, suffix: re.Pattern[str]) -> int | None:
        """`'..'` or `".."`, doubled quote = the quote, no backslash escape, one line; then an optional type
        suffix, marked as part of the literal (a delimiter). A suffix followed by more name characters is not
        one: `'a'xyz` is abuttal of the string and the variable `xyz` (REXX), so it stays code."""
        q = self.s[i]
        if q not in "'\"":
            return None
        j = self.read_quote(i, Q(q, esc=None, doubled=True, multiline=False))
        if j is None or j >= self.n or self.s[j - 1] != q:
            return j  # unterminated: it already ran to the end of its line
        m = suffix.match(self.s, j)
        if m:
            self.mark(j, m.end(), MASK_DELIM)
            return m.end()
        return j

    def f_pli_quote(self, i: int) -> int | None:
        return self._suffixed_quote(i, _PLI_SUFFIX)

    def f_rexx_command(self, i: int) -> int | None:
        """A REXX clause that BEGINS with a string expression is a host command (`"FREE DD(X)"`, `"EXECIO * DISKW F (STEM
        L. FINIS"`, `Address ISPEXEC "CONTROL ERRORS RETURN"`, `If RC = 0 Then "ALLOC ..."`): REXX passes it to the
        environment to run, so it is code, the way a yaml `run: |` block is. The whole clause is skipped as code, up to a
        `;` or the end of a line that is not continued by a trailing comma (a quote-aware walk, at most 12 lines)."""
        s = self.s
        if s[i] not in "'\"":
            return None
        nl, sc = s.rfind("\n", 0, i), s.rfind(";", 0, i)
        a = max(nl, sc) + 1
        if nl > sc:  # a line after a trailing comma continues the clause above: not a clause start
            k = nl - 1
            while k >= 0 and s[k] in " \t\r":
                k -= 1
            if k >= 0 and s[k] == "," and self.mask[k] == MASK_CODE:
                return None
        if not _REXX_CMD_BEFORE.match(s, a, i):
            m = _REXX_CMD_AFTER_KW.search(
                s, a, i
            )  # `If RC = 0 Then "FREE ..."`: the keyword must be code, not string text
            if not m or self.mask[m.start()] != MASK_CODE:
                return None
        j, q, lines = i, "", 0
        while j < self.n:
            self.steps += 1
            c = s[j]
            if q:
                if c == q:
                    q = ""
                elif c == "\n":  # an unclosed string ends at its line
                    q = ""
                    continue
            elif c in "'\"":
                q = c
            elif c == ";":
                return j
            elif c == "\n":
                k = j - 1
                while k > i and s[k] in " \t\r":
                    k -= 1
                if s[k] != "," or lines >= 12:
                    return j
                lines += 1
            elif c == "/" and s.startswith("/*", j):
                return j  # a comment after the command: the scanner handles it
            j += 1
        return j

    def f_rexx_quote(self, i: int) -> int | None:
        """TSO/E REXX: a string whose line ends in a comma (inside the string) continues on the next line
        (`'TBCREATE X KEYS(K),` / `NAMES(A,B) NOWRITE'`); at most `_REXX_CONT_LINES` lines."""
        s = self.s
        q = s[i]
        if q not in "'\"":
            return None
        j = i + 1
        lines = 0
        while j < self.n:
            self.steps += 1
            c = s[j]
            if c == q:
                if s.startswith(q + q, j):
                    j += 2
                    continue
                self.mark(i, i + 1, MASK_DELIM)
                self.mark(i + 1, j, MASK_STRING)
                self.mark(j, j + 1, MASK_DELIM)
                j += 1
                m = _REXX_SUFFIX.match(s, j)
                if m:
                    self.mark(j, m.end(), MASK_DELIM)
                    return m.end()
                return j
            if c == "\n":
                if not s[i + 1 if not lines else s.rfind("\n", 0, j) + 1 : j].rstrip().endswith(",") or (
                    lines >= _REXX_CONT_LINES
                ):
                    break
                lines += 1
            j += 1
        return self._unterminated(i, 1)

    # ---- clist ----

    def f_clist_str(self, i: int) -> int | None:
        """`&STR(...)` (also `&NRSTR(...)`, `&SYSNSUB(..)` is not one): the argument is data, never evaluated as a
        CLIST statement; its parentheses nest and `&name` variable references inside stay code. Unclosed on its
        line: only the rest of the line."""
        m = _CLIST_STR.match(self.s, i)
        if not m:
            return None
        if i and (self.s[i - 1].isalnum() or self.s[i - 1] in "_&"):
            return None
        s = self.s
        j = m.end()
        e = self.eol(i)
        depth = 0
        k = j
        while k < e:
            c = s[k]
            if c == "(":
                depth += 1
            elif c == ")":
                if depth == 0:
                    break
                depth -= 1
            k += 1
        if k >= e:  # unclosed on this line (a `+`/`-` continuation is not followed): the rest of the line
            self.mark(i, m.end(), MASK_DELIM)
            self._mark_with_vars(j, e)
            return e
        self.mark(i, m.end(), MASK_DELIM)
        self._mark_with_vars(j, k)
        self.mark(k, k + 1, MASK_DELIM)
        return k + 1

    def _mark_with_vars(self, a: int, b: int) -> None:
        """Literal text from `a` to `b`, `&name` variable references kept as code (CLIST substitutes them)."""
        self.mark(a, b, MASK_STRING)
        for v in _CLIST_VAR.finditer(self.s, a, b):
            self.mark(v.start(), v.end(), MASK_CODE)

    # ---- hlasm: one statement at a time ----

    def l_hlasm(self, i: int) -> int | None:
        """An HLASM statement: [label] operation [operands [remarks]], fields split by blanks. Quotes are only
        special in the operand field, and a blank there (outside quotes and parentheses) ends it: what follows
        is a REMARK (a comment), whatever quotes it holds (`skip past ':'`). `*` / `.*` in column 1 is a comment
        line. A non-blank in column 72 continues the statement on the next line from column 16 (when that line
        is blank in columns 1-15); a quoted string open at column 71 continues there too. After an operand that
        ends in `, ` the continuation line holds more operands, otherwise it is more remark. `L'X` `T'&P` ... are
        attribute references, not strings. `EXEC CICS` / `EXEC SQL` operands contain blanks: no remarks there."""
        s = self.s
        e = self.eol(i)
        self.steps += e - i
        if i >= e:
            return None
        if s[i] == "*" or s.startswith(".*", i):
            self.mark(i, e, MASK_COMMENT)
            return e
        k = i
        if s[k] not in _WS:  # label
            while k < e and s[k] not in _WS:
                k += 1
        while k < e and s[k] in _WS:
            k += 1
        op0 = k
        while k < e and s[k] not in _WS:
            k += 1
        op = s[op0:k].upper()
        while k < e and s[k] in _WS:
            k += 1
        if k >= e:
            return None
        no_remarks = op == "EXEC"
        ls = i  # start of the current physical line
        depth = 0
        in_operands = True
        while True:
            lim = self._hlasm_limit(ls, e)
            while k < lim:
                c = s[k]
                if not in_operands:
                    self.mark(k, lim, MASK_COMMENT)
                    break
                if c == "'":
                    r = self._hlasm_quote(k, ls, e)
                    if r is not None:
                        k, ls, e = r
                        lim = self._hlasm_limit(ls, e)
                        continue
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth = max(0, depth - 1)
                elif c in _WS and depth == 0 and not no_remarks:
                    in_operands = s[k - 1] == "," and self._hlasm_continues(ls, e)
                    self.mark(k, lim, MASK_COMMENT)  # remarks
                    break
                k += 1
            nxt = self._hlasm_next(ls, e)
            if nxt is None:
                return e
            if lim < e:
                self.mark(lim, lim + 1, MASK_COMMENT)  # the continuation indicator in column 72
            ls, e = nxt, self.eol(nxt)
            self.steps += e - ls
            k = ls + 15
            if not in_operands:  # a continued remark
                self.mark(k, self._hlasm_limit(ls, e), MASK_COMMENT)
                k = e

    def _hlasm_continues(self, ls: int, e: int) -> bool:
        return self._hlasm_next(ls, e) is not None

    def _hlasm_limit(self, ls: int, e: int) -> int:
        """Where the statement text of a physical line ends: column 71 when column 72 holds a continuation
        indicator that a proper continuation line follows, else the end of the line."""
        return ls + 71 if self._hlasm_next(ls, e) is not None else e

    def _hlasm_next(self, ls: int, e: int) -> int | None:
        """Start of the continuation line of the physical line [ls, e), or None."""
        s = self.s
        if e - ls < 72 or s[ls + 71] in _WS or e >= self.n:
            return None
        nl = e + 1
        ne = self.eol(nl)
        if ne - nl < 16 or s[nl : nl + 15].strip() or not s[nl + 15 : ne].strip():
            return None  # a continuation line is blank in columns 1-15 (a continued remark may start after 16)
        return nl

    def _hlasm_quote(self, k: int, ls: int, e: int) -> tuple[int, int, int] | None:
        """A quote in the operand field at `k`: (index after the string, its physical line start and end), or
        None when it is an attribute reference (`L'FIELD`, `T'&PARM`), which is code."""
        s = self.s
        p = k
        while p > ls and (s[p - 1].isalnum() or s[p - 1] in "."):
            p -= 1
        prefix = s[p:k].upper()
        if prefix and p > ls and s[p - 1] in "@#$_&":
            prefix = "?"  # a symbol or variable name ending at the quote: `&A'` -- read as a string start below
        nxt = s[k + 1] if k + 1 < e else ""
        # an attribute letter is a reference, except L / D followed by a number: a long / double float constant
        float_const = prefix in ("L", "D") and (nxt.isdigit() or nxt in "+-.") and s.find("'", k + 1, e) >= 0
        if prefix in _HLASM_ATTRS and not float_const:
            return None
        j = k + 1
        while True:
            lim = self._hlasm_limit(ls, e)
            while j < lim:
                if s[j] == "'":
                    if j + 1 < lim and s[j + 1] == "'":
                        j += 2
                        continue
                    self.mark(k, k + 1, MASK_DELIM)
                    self._mark_strings(k + 1, j)
                    self.mark(j, j + 1, MASK_DELIM)
                    return j + 1, ls, e
                j += 1
            nl = self._hlasm_next(ls, e)
            if nl is None:  # unterminated: the rest of this physical line
                self.mark(k, k + 1, MASK_DELIM)
                self._mark_strings(k + 1, e)
                return e, ls, e
            self.mark(lim, lim + 1, MASK_COMMENT)
            ls, e = nl, self.eol(nl)
            self.mark(ls, ls + 15, MASK_STRING)
            j = ls + 15

    def _mark_strings(self, a: int, b: int) -> None:
        """Literal interior across physical lines: never marks over a newline's own class."""
        self.mark(a, b, MASK_STRING)


_HCL_HEREDOC = re.compile(r"<<(-?)([A-Za-z_][\w-]*)[ \t]*(?=\r?\n)")
_HCL_LABEL_BEFORE = re.compile(r'[ \t]*[A-Za-z_][\w-]*(?:[ \t]+(?:"[^"\n\\$%]*"|[A-Za-z_][\w-]*))*[ \t]+$')
_HCL_LABEL_REST = re.compile(r'("[^"\n\\$%]*")(?:[ \t]+(?:"[^"\n\\$%]*"|[A-Za-z_][\w-]*))*[ \t]*\{')
_YAML_PROGRAM_KEYS = r"(?:run|script|command|commands|before_script|after_script|entrypoint)"
_YAML_PROGRAM_SAME_LINE = re.compile(
    r"^[ \t]*(?:-[ \t]+)*" + _YAML_PROGRAM_KEYS + r"[ \t]*:[ \t]*(?:[!&]\S+[ \t]+)*(?:\[[^\]]*)?$"
)
_YAML_PROGRAM_KEY_LINE = re.compile(r"^[ \t]*(?:-[ \t]+)*" + _YAML_PROGRAM_KEYS + r"[ \t]*:[ \t]*(?:#.*)?$")
_YAML_ENTRY_HEAD = re.compile(r"^[ \t]*-[ \t]+$")
_YAML_BLOCK_HDR = re.compile(r"[|>](?:[1-9][-+]?|[-+][1-9]?)?[ \t]*(?:#[^\n]*)?\n")
_YAML_PROP_BEFORE = re.compile(r"(?:^|[ \t\[{,:-])([!&][\w!:/.<>%-]*)$")  # a `!tag` / `&anchor` right before the node
_DOCKER_RUN_PREFIX = re.compile(r"\A[ \t]*RUN(?:[ \t]+--\S+)*[ \t]*$", re.I)
_DOCKER_SHELL = re.compile(r"[ \t]*SHELL[ \t]*\[[ \t]*\"(?:(?:[^\"]*[\\/])?(powershell|pwsh)(?:\.exe)?|[^\"]*)\"", re.I)


_FEATURE_TRIGGERS = {
    "html_tag": r"<",
    "ruby_char": r"\?",
    "ruby_gvar": r"\$",
    "ruby_symbol": r":",
    "ruby_percent": r"%",
    "ruby_regex": r"/",
    "ruby_heredoc": r"<<",
    "shell_heredoc": r"<<",
    "shell_dollar": r"\$",
    "perl_sigil": r"\$",
    "perl_quotelike": r"\b(?:qq|qw|qx|qr|q|m|s|tr|y)\b",
    "perl_regex": r"/",
    "perl_heredoc": r"<<",
    "julia_char": r"'",
    "julia_string": r"\b[A-Za-z_][A-Za-z0-9_]*(?=[\"`])",
    "ps_here": r"@['\"]",
    "ex_sigil": r"~",
    "ex_char": r"\?",
    "ex_atom": r":",
    "erl_char": r"\$",
    "erl_atom": r"'",
    "hs_pragma": r"\{-#",
    "hs_char": r"'",
    "hs_string": r'"',
    "ml_char": r"'",
    "ml_quoted": r"\{",
    "fs_strings": r'[$@]*"',
    "fs_op": r"\(\*\)",
    "scm_char": r"#\\",
    "scm_bar": r"\|",
    "ml_ellipsis": r"\.\.\.",
    "mat_quote": r"['\"]",
    "nim_string": r'\b[A-Za-z_][A-Za-z0-9_]*(?=")|&?"',
    "nim_char": r"'",
    "backtick_ident": r"`",
    "cr_char": r"'",
    "r_raw": r"\b[rR](?=[\"'])",
    "tcl_quote": r'"',
    "lua_long": r"--\[=*\[|\[=*\[",
    "sql_prefixed": r"\b(?:[Gg][Xx]|[Uu][Xx]|[Uu]&|[EeXxBbNnGg])'",
    "sql_ident": r'["`]',
    "sql_bracket_ident": r"\[",
    "line_ruby_begin": "",
    "cobol_prefix": r"(?i:\b(?:NX|[XNZGBU]X?)(?=['\"]))",
    "f90_quote": r"\b[A-Za-z0-9_]+_(?=['\"])|['\"]",
    "ada_char": r"'",
    "hcl_label": r'"',
    "hcl_heredoc": r"<<",
    "yaml_quote": r"[\"']",
    "yaml_flow": r"[\[{]",
    "yaml_block": r"[|>]",
    "nix_indented": r"''",
    "docker_heredoc": r"<<",
    "docker_quote": r"[\"']",
    "docker_dollar": r"\$",
    "line_docker_shell": "",
    "make_quote": r"[\"']",
    "asm_quote": r"'",
    "pli_quote": r"['\"]",
    "rexx_command": r"['\"]",
    "rexx_quote": r"['\"]",
    "clist_str": r"&(?i:NR)?(?i:STR)\(",
    "line_hlasm": "",
}

_COBOL_PREFIX = re.compile(r"(?i:NX|[XNZGBU]X?)(?=['\"])")
_F90_KIND = re.compile(r"[A-Za-z0-9_]+_(?=['\"])")
_ADA_RESERVED = frozenset(
    {"abort", "abs", "abstract", "accept", "access", "aliased", "all", "and", "array", "at", "begin", "body", "case",
     "constant", "declare", "delay", "delta", "digits", "do", "else", "elsif", "end", "entry", "exception", "exit", "for",
     "function", "generic", "goto", "if", "in", "interface", "is", "limited", "loop", "mod", "new", "not", "null", "of",
     "or", "others", "out", "overriding", "package", "pragma", "private", "procedure", "protected", "raise", "range",
     "record", "rem", "renames", "requeue", "return", "reverse", "select", "separate", "some", "subtype", "synchronized",
     "tagged", "task", "terminate", "then", "type", "until", "use", "when", "while", "with", "xor"}
)  # fmt: skip

# tcl (#10754): inside braces a quote may follow an expression operator, and a one-line string may be followed by `)` / `,` / an operator
_TCL_EXPR_BEFORE = "=!<>(,"
_TCL_EXPR_AFTER = "),=!<>&|?:+-*/%"
_SQL_PREFIX = re.compile(r"([Gg][Xx]|[Uu][Xx]|[Uu]&|[EeXxBbNnGg])'")

# SQL: a `'..'` string escapes a quote by doubling it (`''`); a backslash is an ordinary character (standard SQL, sqlite,
# db2, postgres with standard_conforming_strings, its default since 9.1). A postgres dollar-quoted `$$..$$` / `$tag$..$tag$`
# is NOT shielded: in the corpus it is a `CREATE FUNCTION ... AS $$` / `DO $$` body, i.e. PL/pgSQL code whose IF / LOOP /
# EXCEPTION are real structure (its own `'..'` strings are shielded as usual).
_SQL_QUOTE = Q("'", esc=None, doubled=True)

SPECS: dict[str, LitSpec] = {
    "ruby": LitSpec(
        quotes=(Q('"', hole="#{"), Q("'"), Q("`", hole="#{")),
        line_comments=(("#", None),),
        features=(
            "ruby_gvar",
            "ruby_char",
            "ruby_symbol",
            "ruby_percent",
            "ruby_heredoc",
            "ruby_regex",
            "line_ruby_begin",
        ),
    ),
    "crystal": LitSpec(
        quotes=(Q('"', hole="#{"), Q("`", hole="#{")),
        line_comments=(("#", None),),
        features=("ruby_symbol", "cr_char", "ruby_percent", "ruby_heredoc", "ruby_regex"),
    ),
    "shell": LitSpec(
        quotes=(Q('"', hole="shell"), Q("'", esc=None)),
        line_comments=(("#", "word"),),
        features=("shell_dollar", "shell_heredoc"),
        code_backslash=True,
    ),
    "perl": LitSpec(
        quotes=(Q('"', hole="perl"), Q("'"), Q("`", hole="perl")),
        line_comments=(("#", None),),
        features=("perl_sigil", "perl_quotelike", "perl_heredoc", "perl_regex", "line_pod", "line_data_end"),
        code_backslash=True,
    ),
    "r": LitSpec(
        quotes=(Q('"'), Q("'")),
        line_comments=(("#", None),),
        features=("r_raw", "backtick_ident"),
    ),
    "julia": LitSpec(
        quotes=(Q('"""', hole="jl"), Q('"', hole="jl"), Q("`", hole="jl")),
        line_comments=(("#", None),),
        block_comments=(("#=", "=#", True),),
        features=("julia_char", "julia_string"),
    ),
    "lua": LitSpec(
        quotes=(Q('"', multiline=False, zskip=True), Q("'", multiline=False, zskip=True)),
        line_comments=(("--", None),),
        features=("lua_long",),
    ),
    "powershell": LitSpec(
        quotes=(Q('"', esc="`", doubled=True, hole="ps"), Q("'", esc=None, doubled=True)),
        line_comments=(("#", "word"),),
        block_comments=(("<#", "#>", False),),
        features=("ps_here",),
    ),
    "elixir": LitSpec(
        quotes=(Q('"""', hole="#{"), Q("'''", hole="#{"), Q('"', hole="#{"), Q("'", hole="#{")),
        line_comments=(("#", None),),
        features=("ex_sigil", "ex_char", "ex_atom"),
    ),
    "erlang": LitSpec(quotes=(Q('"'),), line_comments=(("%", None),), features=("erl_char", "erl_atom")),
    "haskell": LitSpec(
        line_comments=(("--", "dashrun"),),
        block_comments=(("{-", "-}", True),),
        features=("hs_pragma", "hs_char", "hs_string"),
    ),
    "ocaml": LitSpec(
        quotes=(Q('"'),),
        block_comments=(("(*", "*)", True),),
        features=("ml_char", "ml_quoted"),
        comment_strings=True,
    ),
    "fsharp": LitSpec(
        quotes=(),
        line_comments=(("//", None),),
        block_comments=(("(*", "*)", True),),
        features=("fs_op", "fs_strings", "ml_char"),
        comment_strings=True,
    ),
    "scheme": LitSpec(
        quotes=(Q('"'),),
        line_comments=((";", None),),
        block_comments=(("#|", "|#", True),),
        features=("scm_char", "scm_bar"),
    ),
    "matlab": LitSpec(
        line_comments=(("%", None),),
        features=("ml_ellipsis", "mat_quote", "line_mat_block"),
    ),
    "nim": LitSpec(
        line_comments=(("#", None),),
        block_comments=(("#[", "]#", True),),
        features=("nim_string", "nim_char", "backtick_ident"),
    ),
    "tcl": LitSpec(line_comments=(("#", "cmd"),), features=("tcl_quote",), code_backslash=True),
    # batch 2 (2026-11-30)
    "cobol": LitSpec(
        quotes=(Q("'", esc=None, doubled=True, multiline=False), Q('"', esc=None, doubled=True, multiline=False)),
        line_comments=(("*>", None),),
        features=("cobol_prefix", "line_cobol_fixed_comment"),
    ),
    "fortran": LitSpec(line_comments=(("!", None),), features=("f90_quote",)),
    "ada": LitSpec(
        quotes=(Q('"', esc=None, doubled=True, multiline=False),),
        line_comments=(("--", None),),
        features=("ada_char",),
    ),
    "sqlite": LitSpec(
        quotes=(_SQL_QUOTE,),
        line_comments=(("--", None),),
        block_comments=(("/*", "*/", False),),
        features=("sql_prefixed", "sql_ident", "sql_bracket_ident"),
    ),
    "postgresql": LitSpec(
        quotes=(_SQL_QUOTE,),
        line_comments=(("--", None),),
        block_comments=(("/*", "*/", True),),  # postgres block comments nest
        features=("sql_prefixed", "sql_ident"),
    ),
    "db2_sql": LitSpec(
        quotes=(_SQL_QUOTE,),
        line_comments=(("--", None),),
        block_comments=(("/*", "*/", False),),
        features=("sql_prefixed", "sql_ident"),
    ),
    # LiveCode (script and builder): `"..."` has no escape character (`"\"` is a one-backslash string; a quote inside is
    # spelled `quote`) and never spans a line; comments are `--`, `#`, `//` and `/* */` (#2419).
    "livecode": LitSpec(
        quotes=(Q('"', esc=None, multiline=False),),
        line_comments=(("--", None), ("#", "nodollar"), ("//", None)),
        block_comments=(("/*", "*/", False),),
    ),
    # yacc/lex: C (or Go, goyacc) prologue / actions / user code, `'c'` and `"..."` grammar tokens; lex patterns are read by
    # the `yacc_line` hook. A string does not span lines (C), so an unterminated one ends at its line.
    "yacc": LitSpec(
        quotes=(Q('"', multiline=False), Q("'", multiline=False), Q("`", esc=None)),
        line_comments=(("//", None),),
        block_comments=(("/*", "*/", False),),
        features=("line_yacc_line",),
    ),
    # ZScript (GZDoom): `"..."` strings and `'Name'` name literals (both with `\` escapes, one line), C comments. `#include`,
    # `#region` are directives (code); a state frame `"####"` is a string.
    "zscript": LitSpec(
        quotes=(Q('"', multiline=False), Q("'", multiline=False)),
        line_comments=(("//", None),),
        block_comments=(("/*", "*/", False),),
    ),
    # ACS (Hexen / ZDoom ACC): `"..."` strings, `'c'` chars, C comments; `#include "x"` / `#library "x"` take strings.
    "acs": LitSpec(
        quotes=(Q('"', multiline=False), Q("'", multiline=False)),
        line_comments=(("//", None),),
        block_comments=(("/*", "*/", False),),
    ),
    # ---- batch 2 (configuration and build languages) ----
    "hcl": LitSpec(
        quotes=(Q('"', hole="hcl", multiline=False),),
        line_comments=(("#", None), ("//", None)),
        block_comments=(("/*", "*/", False),),
        features=("hcl_label", "hcl_heredoc"),
    ),
    "css": LitSpec(
        quotes=(Q('"', multiline=False), Q("'", multiline=False)),
        block_comments=(("/*", "*/", False),),
    ),
    "yaml": LitSpec(line_comments=(("#", "ws"),), features=("yaml_block", "yaml_flow", "yaml_quote")),
    "nix": LitSpec(
        quotes=(Q('"', hole="nix"),),
        line_comments=(("#", None),),
        block_comments=(("/*", "*/", False),),
        features=("nix_indented",),
    ),
    "dockerfile": LitSpec(
        line_comments=(("#", "linestart"),),
        features=("docker_dollar", "docker_heredoc", "docker_quote", "line_docker_shell"),
        code_backslash=True,
    ),
    "makefile": LitSpec(line_comments=(("#", "make"),), features=("make_quote",)),
    "assembly": LitSpec(
        quotes=(Q('"', multiline=False),),
        # the comment markers prism strips (`;`, `#`), plus `//` (arm / aarch64 gas); a `#` mid-line is an arm immediate
        line_comments=((";", None), ("//", None), ("#", "linestart")),
        block_comments=(("/*", "*/", False),),
        features=("asm_quote",),
    ),
    # batch 2 (owner 2026-11-30, policy (a): no tree-sitter oracle; traps + a 30-literal hand read)
    "pli": LitSpec(block_comments=(("/*", "*/", False),), features=("pli_quote",)),
    "rexx": LitSpec(block_comments=(("/*", "*/", True),), features=("rexx_command", "rexx_quote")),
    "abap": LitSpec(
        # `"` is ALWAYS a comment in ABAP (never a string opener); `*` comments only in column 1
        quotes=(
            Q("'", esc=None, doubled=True, multiline=False),
            Q("`", esc=None, doubled=True, multiline=False),
            Q("|", esc="\\", hole="{", multiline=False),
        ),
        line_comments=(("*", "col1"), ('"', None)),
    ),
    "easytrieve": LitSpec(quotes=(Q("'", esc=None, doubled=True, multiline=False),), line_comments=(("*", "lead"),)),
    "clist": LitSpec(
        quotes=(Q("'", esc=None, doubled=True, multiline=False),),
        block_comments=(("/*", "*/", False),),
        features=("clist_str",),
    ),
    "hlasm": LitSpec(features=("line_hlasm",)),
    # JCL (#9640): a parameter value `'...'` doubles its quote (`''`) and is one statement line (a longer value continues on
    # the next `//` line, each piece quoted on its own). `//*` in column 1 is a comment statement.
    "jcl": LitSpec(quotes=(Q("'", esc=None, doubled=True, multiline=False),), line_comments=(("//*", "col1"),)),
    # BMS (#9640): an operand value `'...'` doubles its quote (`''`); a longer value continues on the next line (column 16, the
    # first line ends in a column-72 `*`), each piece closed or left unterminated on its own line. `*` / `.*` in column 1 is a comment.
    "bms": LitSpec(
        quotes=(Q("'", esc=None, doubled=True, multiline=False),), line_comments=(("*", "col1"), (".*", "col1"))
    ),
    # CSD (#9640): a DFHCSDUP command value in `'...'` doubles its quote (`''`), and is closed or left unterminated on its own
    # line (an apostrophe in an unquoted `DESCRIPTION(Bob's file)` ends at its line). Only `*` in column 1 is a comment.
    "csd": LitSpec(quotes=(Q("'", esc=None, doubled=True, multiline=False),), line_comments=(("*", "col1"),)),
    # AGC assembly (#9640): yaYUL source has no string literal at all; a `'` is a label character (`COUNT'EM`) and a `"` only
    # appears inside remarks. The one literal-like form is the `#` remark, which runs to the end of the line from any column.
    "agc_assembly": LitSpec(line_comments=(("#", None),)),
    # M4 / Autoconf (#9640): the one literal is a `"..."` value (the shell or C text a script emits), closed on its own line
    # (an unclosed `"` is code: m4 has no `"` quote, and embedded test programs hold lone ones), with `$(...)` as code. `#` (not `$#` or `${#`) and the word `dnl` comment to the end of the line. `[...]` and `` `...' `` are m4
    # quotes that hold macro bodies, so they are code, and `'` is m4's close quote, so it opens nothing. Stated limits: a
    # macro m4 would expand inside `"..."` is masked, `changequote` / `changecom` are not followed, `#` inside `[...]` reads
    # as a comment (Prism strips it the same way), and a shell `'...'` stays code.
    "m4": LitSpec(
        quotes=(Q('"', multiline=False, hole="m4sh", closed_only=True),),
        line_comments=(("#", "nodollar"), ("dnl", "m4dnl")),
        code_backslash=True,
    ),
    # HTML (#9640): markup has no free-standing strings: only a start tag's quoted attribute values and `<!-- -->`.
    "html": LitSpec(features=("html_tag",)),
}


def literal_mask(code: str, lang: str) -> bytearray | None:
    """Per-character class (MASK_*) of `code` under `lang`'s literal spec; None when the language has no spec."""
    spec = SPECS.get(lang)
    if spec is None:
        return None
    return _Scanner(code, lang, spec).run()


def shield_literals(code: str, lang: str) -> str:
    """`code` with every literal and comment character blanked (newlines kept, same length), interpolation-hole
    code kept. Languages with no spec come back unchanged."""
    mask = literal_mask(code, lang)
    if mask is None:
        return code
    if not any(mask):
        return code
    out = list(code)
    for k, v in enumerate(mask):
        if v and out[k] not in "\n\r":
            out[k] = " "
    return "".join(out)
