# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE

from .._shared_patterns import CALLS_OUT_LISP_FAMILY, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #6097: the two datum shapes a `case` clause head `[(d ...) body]` holds (see "branch" below).
_SYMBOL_DATUM = r"[A-Za-z_*<>/+-][^\s()\[\]?=;]*"
_LITERAL_DATUM = r"(?:[+-]?[0-9][0-9a-zA-Z.#/+-]*|#\\[^\s()\[\]]+|#[tf]|\"[^\"\n]*\")"
# #12170: head (operator) position, and not the head of the definition `(define (name ..`: an argument, a parameter or
# a variable of the same name is no call.
_HEAD = r"(?<=[(\[])(?<!define \()(?<!define\* \()(?<!define/who \()"
_END = r"(?![^ \t)\]\n\r])"
# One datum on a call's own line: a string, a character, an atom, or a group two levels deep.
_ONE_DATUM = (
    r"(?:\"(?:[^\"\\]|\\.){0,300}\"|#\\[^\s][^\s()\[\]]{0,20}|['`,]?[^\s()\[\]\"';`,#][^\s()\[\]\"';]{0,80}|#[^\s()\[\]\"'\\;]{1,80}"
    r"|['`]?[(\[][^()\[\]\n]{0,120}(?:[(\[][^()\[\]\n]{0,120}[)\]][^()\[\]\n]{0,120}){0,6}[)\]])"
)
_BLANK = r"[ \t\n\r]{1,40}"
# #12203: the type names of a `<from>-><to>` conversion procedure.
_CAST_TYPES = (
    r"(?:exact-integer|double-flonum|hash-table|bytevector|inexact|integer|keyword|number|string|symbol|vector|fixnum"
    r"|flonum|stream|syntax|datum|alist|bytes|digit|exact|char|date|hash|list|path|real|set|fx|fl)"
)
# The console's own ports, and any other port (ruling 2026-12-27: a console write is debug_prints', a file write is io's).
_NOT_CONSOLE = r"(?!\(?current-(?:output|error)-port\b|\(?console-(?:output|error)-port\b|#t\b|\*)"
_PORT_OPERAND = (
    r"(?:newline"
    + _BLANK
    + r"|(?:display|displayln|write|write-string|write-char|print|pretty-print)"
    + _BLANK
    + _ONE_DATUM
    + _BLANK
    + r")"
)
_TO_PORT = _PORT_OPERAND + _NOT_CONSOLE + r"(?=[^\s)\];])"

# #5909: a binder is a name, not a call. Every `let`-family form binds with `((name init) ...)`, which a
# fixed-width lookbehind reaches only for the first binding of a plain `let`. Walked with balanced parens.
# #10128: `[ ]` is the same list as `( )` (R6RS / Racket: `(let ([name init]) ...)`).
_BINDING_FORMS = ("let", "let*", "letrec", "letrec*", "fluid-let", "do")
_VALUES_FORMS = ("let-values", "let*-values")
_ATOM_END = " \t\r\n()[]"
_OPENERS = ("(", "[")
_CLOSERS = (")", "]")


def _skip_group(text: str, i: int) -> int:
    """Index just past the balanced `(...)` / `[...]` opening at `i` (`#\\(` is a character, not a paren)."""
    depth, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "#" and text[i + 1 : i + 2] == "\\":
            i += 3
            continue
        depth += ch in _OPENERS
        depth -= ch in _CLOSERS
        i += 1
        if depth == 0:
            break
    return i


def _skip_atom(text: str, i: int) -> int:
    while i < len(text) and text[i] not in _ATOM_END:
        i += 1
    return i


def _skip_ws(text: str, i: int) -> int:
    while i < len(text) and text[i] in _ATOM_END[:4]:
        i += 1
    return i


def _blank_let_binders(text: str) -> str:
    """`text` with every `let`-family binder blanked (same length): `(a init)` of any binding, a named let's
    first one included, and the `(a b)` formals of `let-values`. The init expression stays, so its calls count."""
    out = list(text)
    pos = 0
    while True:
        at = text.find("(", pos)
        if at < 0:
            return "".join(out)
        pos = at + 1
        end = _skip_atom(text, pos)
        form = text[pos:end]
        if form not in _BINDING_FORMS and form not in _VALUES_FORMS:
            continue
        i = _skip_ws(text, end)
        if form == "let" and i < len(text) and text[i] not in "()[]":
            i = _skip_ws(text, _skip_atom(text, i))  # the name of a named let
        if text[i : i + 1] not in _OPENERS:
            continue
        i = _skip_ws(text, i + 1)
        while i < len(text) and text[i] not in _CLOSERS:
            if text[i] not in _OPENERS:
                i = _skip_ws(text, _skip_atom(text, i))
                continue
            j = _skip_ws(text, i + 1)
            if form in _VALUES_FORMS and text[j : j + 1] in _OPENERS:
                blank_to = _skip_group(text, j)
            else:
                blank_to = _skip_atom(text, j)
                init = _skip_ws(text, blank_to)
                if text[init : init + 1] not in (*_OPENERS, *_CLOSERS, ""):  # `(a b)`: a bare init is no call
                    blank_to = _skip_atom(text, init)
            for q in range(i, blank_to):
                if out[q] not in "\n":
                    out[q] = " "
            i = _skip_ws(text, _skip_group(text, i))


_QUASI_FORMS = ("quasiquote", "unquote", "unquote-splicing")


def _datum_end(text: str, i: int) -> int:
    """Index just past the datum at `i`: reader prefixes, a `#(` / `#u8(` vector tag, then a group or an atom."""
    n = len(text)
    while i < n and text[i] in "'`,@":
        i += 1
    if text[i : i + 1] == "#":
        j = _skip_atom(text, i + 1)
        if text[j : j + 1] in _OPENERS:
            return _skip_group(text, j)
    if text[i : i + 1] in _OPENERS:
        return _skip_group(text, i)
    return _skip_atom(text, i)


def _quasi_holes(text: str, i: int, end: int, level: int, holes: list[tuple[int, int]]) -> None:
    """Walk the quasiquoted datum `text[i:end]`, appending to `holes` each `,` / `,@` / `(unquote ..)` datum that
    returns to code (a nested quasiquote needs one more `,` per level). Strings and comments hold no hole."""
    while i < end:
        ch = text[i]
        if ch == "#" and text[i + 1 : i + 2] == "\\":
            i += 3
        elif ch == ";":
            while i < end and text[i] != "\n":
                i += 1
        elif ch == "#" and text[i + 1 : i + 2] == "|":
            close = text.find("|#", i + 2)
            i = end if close < 0 else close + 2
        elif ch == '"':
            i += 1
            while i < end and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
        elif ch == "`":
            nxt = max(_datum_end(text, i + 1), i + 1)
            _quasi_holes(text, i + 1, nxt, level + 1, holes)
            i = nxt
        elif ch == ",":
            j = i + 1 + (text[i + 1 : i + 2] == "@")
            nxt = max(_datum_end(text, j), i + 1)
            if level == 1:
                holes.append((j, nxt))
            else:
                _quasi_holes(text, j, nxt, level - 1, holes)
            i = nxt
        elif ch in _OPENERS and text[i + 1 : _skip_atom(text, i + 1)] in _QUASI_FORMS:
            atom_end = _skip_atom(text, i + 1)
            form = text[i + 1 : atom_end]
            nxt = max(_skip_group(text, i), i + 1)
            if form == "quasiquote":
                _quasi_holes(text, atom_end, nxt, level + 1, holes)
            elif level == 1:
                holes.append((i, nxt))
            else:
                _quasi_holes(text, atom_end, nxt, level - 1, holes)
            i = nxt
        else:
            i += 1


def _blank_quoted_data(text: str) -> str:
    """`text` with every quoted datum blanked (same length): `'(f 1)` and `(quote (f 1))` are a list, not a call of
    `f`. A quasiquote is data too except its `,expr` / `,@expr` holes, which are code and scanned in turn."""
    out = list(text)
    _scan_quotes(text, out, 0, len(text))
    return "".join(out)


def _scan_quotes(text: str, out: list[str], i: int, n: int) -> None:
    while i < n:
        ch = text[i]
        if ch == "#" and text[i + 1 : i + 2] == "\\":
            i += 3  # `#\(` / `#\'` is a character
            continue
        if ch == ";":  # a line comment (its `'` is an apostrophe)
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "#" and text[i + 1 : i + 2] == "|":  # a block comment
            close = text.find("|#", i + 2)
            i = n if close < 0 else close + 2
            continue
        if ch == '"':  # a string literal
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
            continue
        if ch == "'" and text[i - 1 : i] == "#":
            i += 1  # `#'` is a syntax template, whose body is code (Racket / R6RS)
            continue
        is_form = ch in _OPENERS and text[i + 1 : i + 11] == "quasiquote" and text[i + 11 : i + 12] in _ATOM_END
        if ch == "`" or is_form:
            end = max(_skip_group(text, i) if is_form else _datum_end(text, i + 1), i + 1)
            holes: list[tuple[int, int]] = []
            _quasi_holes(text, i + 11 if is_form else i + 1, end, 1, holes)
            for q in range(i, end):
                if out[q] != "\n":
                    out[q] = " "
            for lo, hi in holes:
                out[lo:hi] = text[lo:hi]
                _scan_quotes(text, out, lo, hi)
            i = end
            continue
        if ch == "'":
            start, j = i, i + 1
            while j < n and text[j] == "'":
                j += 1
            end = _datum_end(text, j)
        elif ch in _OPENERS and text[i + 1 : i + 6] == "quote" and text[i + 6 : i + 7] in (" ", "\t", "\n", "\r"):
            start, end = i, _skip_group(text, i)
        else:
            i += 1
            continue
        if "," in text[start:end]:  # an unquote hole (`'#,x`, `(quote #,(f y))`) holds code: leave it
            i = max(end, i + 1)
            continue
        for q in range(start, end):
            if out[q] != "\n":
                out[q] = " "
        i = max(end, i + 1)


_DEPENDENCY_FORM = re.compile(r"\((?:import|use-modules|require)[ \t\r\n]+(?=[(\[])")


def _blank_dependency_forms(text: str) -> str:
    """`text` with every `(import (scheme base) ..)` blanked (same length): a library name is no call (#12170)."""
    out, done = list(text), 0
    for m in _DEPENDENCY_FORM.finditer(text):
        if m.start() < done:
            continue
        done = _skip_group(text, m.start())
        for q in range(m.start(), done):
            if out[q] != "\n":
                out[q] = " "
    return "".join(out)


def _blank_call_noise(text: str) -> str:
    return _blank_let_binders(_blank_dependency_forms(_blank_quoted_data(text)))


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "R5RS / R6RS / Guile (GnuPG gpgscm)",
        "last_updated": "2026-03-11",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Scheme, legacy PLT/Chez suffixes, and Racket sources.
    "extensions": [".scm", ".ss", ".rkt", ".sch", ".sld", ".sls", ".sps"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Scheme rarely uses extensionless configurations.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Guile build definitions, Racket manifests, and Lisp package formats.
    "discriminators": [".scm", ".rkt", "info.rkt", "guix.scm"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for shell wrappers invoking Scheme/Guile/Racket.
    "shebangs": ["guile", "scheme", "csi", "racket", "racketsh"],
    # BUG FIX (#770): this comment always described a genuine nested
    # block-comment family ("Perfectly captures the Lisp ecosystem's
    # reliance on ';' for line-level comments and `#| |#` for nested
    # block-level Commented / Non-Executable Text"), but the field itself
    # was left at "line_exclusive" -- which has NO cross-line state at
    # all (per how_to_add_a_language.md: "no native multi-line block
    # syntax; the engine ignores closing tags"), the literal opposite of
    # what this comment claims. Confirmed empirically: a real multi-line
    # `#| ... |#` block only had its first line recognized as a comment;
    # every subsequent line up to and including the closing `|#` leaked
    # into code_stream as live code. Fixed by actually creating the
    # dedicated family (recursive_block_lisp), reusing the same
    # iterative-peel algorithm recursive_block_haskell already uses for
    # {- -}, just with Scheme's own ; / #| / |# tokens.
    "lexical_family": "recursive_block_lisp",
    # #3641: imports are read from the load forms themselves (core/scheme_imports.py): a
    # library `(a b)` is the token `a/b`, which only a file ending in a/b satisfies, and a
    # path string is exactly the file beside the importer. `_dependency_capture` switches
    # the phase on and feeds the signal tests; it no longer chooses the tokens.
    "imports_follow_scheme_forms": True,
    "import_path_mirrors_module_path": True,
    "relative_imports_are_exact": True,
    # A library name never means the same-named C source or stub beside it, and where a
    # `.sld` declaration and the `.scm` body it includes share a name, it means the `.sld`.
    "import_target_extensions": [".scm", ".ss", ".rkt", ".sch", ".sld", ".sls", ".sps"],
    "import_preferred_ext": ".sld",
    # #10126: a library is found by the name it declares (galaxyscope reads the declarations), not by its file path.
    "imports_may_name_declaration": True,
    "imports_declaration_is_flat": True,
    # #10717: a file that declares libraries, none named by the import, is not that library, whatever its path.
    "import_file_must_declare_name": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #5640: the family pattern, minus the formals list of a `(lambda (y) ...)` / `(named-lambda (f y) ...)`,
        # which is a parameter list and not a call (`(y` read as one).
        # A `let`-family binder is a name, not a call: `_calls_out_rewrite` blanks every binding (#5909).
        "calls_out": re.compile(r"(?<!\(lambda\s)(?<!\(named-lambda\s)" + CALLS_OUT_LISP_FAMILY.pattern),
        "_calls_out_rewrite": _blank_call_noise,
        "_calls_out_ignore": frozenset(
            {
                "define",
                "cond",
                "lambda",
                "quote",
                "begin",
                "let",
                "when",
                "unless",
                "do",
                "and",
                "or",
                "case",
                "else",
                "delay",
                "export",
                "define-syntax",
                "syntax-rules",
                "set!",
                # #12170: a dependency form, import's, never a call (`_blank_dependency_forms` takes its library names)
                "import",
                "use-modules",
                "require",
                # #3359 (contract C2): keywords and special forms, never calls
                "let*",
                "letrec",
                "letrec*",
                "let-values",
                "let*-values",
                "define-values",
                "define-record-type",
                "case-lambda",
                "syntax-case",
                "with-syntax",
                "let-syntax",
                "letrec-syntax",
                "parameterize",
                "fluid-let",
                "guard",
                "quasiquote",
                "unquote",
                "unquote-splicing",
                "delay-force",
                "fields",
                "mutable",
                "immutable",
                "sealed",
                "opaque",
                "protocol",
                "nongenerative",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Lisp control flow branches. Uses custom S-expression boundaries.
        # #6097: each `case` clause is one arm (C counts every `case X:`). A clause head is a bracketed datum list,
        # `[(1 2) ...]` / `[(sym) ...]`: a lone symbol, or literals first. A call test such as `[(null? x) ...]` or
        # `[(f a b) ...]` (symbol first, then more than one datum) is not matched.
        # (?>...(?=[ \t)])): a datum ends only at the next blank or `)`, so an atomic datum is linear (#3641).
        "branch": re.compile(
            r"(?<![^ \t\n\r(\[])(if|cond|case|when|unless)(?![^ \t)\]\n\r])"
            + r"|\[\((?:"
            + _SYMBOL_DATUM
            + "|"
            + _LITERAL_DATUM
            + r"(?:[ \t]+(?>(?:"
            + _LITERAL_DATUM
            + "|"
            + _SYMBOL_DATUM
            + r")(?=[ \t)])))*)\)"
            # #12170: pattern dispatch and the loops, as `while` and `for` count in every language
            + r"|"
            + _HEAD
            + r"(?:match\*?|do|while|until|for\*?)(?=[ \t\n\r]+[(\[\w])"
        ),
        "short_circuit": re.compile(r"(?<![^ \t\n\r(\[])(?:and|or)(?![^ \t)\]\n\r])"),
        # 2. args (Calls & Signatures With Arguments)
        # Captures the parameter list inside a standard function definition: (define (func arg1 arg2) ...)
        "args": re.compile(
            # =====================================================================
            # [ THE S-EXPRESSION ARGS SHIELD (SCHEME) ]
            # Scheme arguments are inside the same parenthesis as the function name.
            # FIX 1 (Pathological): Upgraded horizontal spaces to `[ \t\n]*` for vertical layouts.
            # FIX 2 (Positive): The previous regex strictly required a space and arguments.
            # Made the argument capture group `(?:[ \t\n]+[^)]*)?` optional so
            # parameter-less functions like `(define (func))` cleanly pass.
            # =====================================================================
            # #1209: name and parameter-list span split into their own
            # capture groups (was only reachable via group(0), the whole
            # "(define (name arg1 arg2)" match including the "(define"
            # prefix and function name) so detector.py's counter isolates
            # just the space-separated parameter text -- the whole-match
            # fallback whitespace-split "(define" and the name as
            # spurious extra args on top of the real ones (the same
            # overcount shape #1199 fixed for Python, just off by 2 here
            # instead of 1 since Scheme has two prefix tokens, not one).
            # REDOS FIX (found verifying #1209, pre-existing -- not
            # introduced by the groups above): the name class
            # `[^ \t\n()]+` and the trailing `[^)]*` are adjacent
            # unbounded quantifiers over near-identical character
            # classes (the second is a superset of the first), so an
            # unterminated `(define (xxxx...` with no closing `)`
            # anywhere made the engine give back the name one char at a
            # time and re-scan the whole remaining run as the args span
            # at each step -- O(n^2) confirmed via scaling sweep (247x
            # time for 16x input). Bounding the name to a realistic
            # identifier length caps the number of give-back steps to a
            # constant, restoring linear behavior.
            r"^[ \t\n]*\([ \t\n]*define[ \t\n]+\([ \t\n]*([^ \t\n()]{1,100})([^)]*)\)",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries defining scope and sequential execution.
        "structural_boundaries": re.compile(r"(?<![^ \t\n\r(\[])(let|let\*|letrec|letrec\*|begin|do)(?![^ \t)\]\n\r])"),
        # 4. func_start (Executable Logic Anchors)
        # Anchors logic blocks. Captures the function name immediately following the parenthesis.
        # BUG FIX: the identifier capture class `[a-zA-Z0-9_!?-]+` excluded
        # `> < = * + / . ~ $ % ^ &` -- but real Scheme identifiers are
        # extremely permissive (R7RS special-initial/special-subsequent
        # chars), and the "X->Y" type-conversion naming convention
        # (`list->vector`, `string->number`, ...) is idiomatic in the
        # standard library itself. The truncated capture broke the
        # following lookahead entirely, so func_start silently failed to
        # match ANY such definition (`1+`, `foo*`, `list->vector`, etc.),
        # not just a partial-name capture. Widened to the realistic set.
        "func_start": re.compile(
            # =====================================================================
            # [ THE S-EXPRESSION SHIELD (SCHEME/LISP) ]
            # S-expressions format heavily around parentheses, often pushing the
            # `define`, the inner parenthesis `(`, and the identifier onto separate lines.
            # FIX: Replaced `\s+` and `\s*` with `[ \t\n]+` and `[ \t\n]*` inside
            # the S-expression structure to ensure the parser can track the
            # identifier no matter how deeply it is vertically nested.
            # =====================================================================
            # #5640: `(define name (lambda ...))` (also case-lambda / named-lambda) is a procedure definition
            # too. The second alternative is a lookahead only, so the single name group is shared.
            r"^[ \t\n]*\([ \t\n]*define[ \t\n]+(?:\([ \t\n]*|(?=[" + ID_CONTINUE + r"!?*+/<>=.~$%^&@:-]+[ \t\n]+"
            r"\([ \t\n]*(?:lambda|case-lambda|named-lambda)[ \t\n)]))"
            r"([" + ID_CONTINUE + r"!?*+/<>=.~$%^&@:-]+)(?![^ \t\n)\]\r])",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # Scheme lacks traditional objects; SRFI-9 Records serve as structural entities.
        # BUG FIX: same identifier-capture defect as func_start above --
        # missed the extremely common `<TypeName>` angle-bracket naming
        # convention for record types (SRFI-9/R6RS idiom, e.g. `<point>`).
        "class_start": re.compile(
            r"^[ \t\n]*\([ \t\n]*define-record-type[ \t\n]+(?:\([ \t\n]*)?(["
            + ID_CONTINUE
            + r"!?*+/<>=.~$%^&@:-]+)(?![^ \t\n)\]\r])",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Continuations, exception guards, and dynamic-wind state protectors.
        "safety": re.compile(
            r"(?<![^ \t\n\r(\[])(guard|with-exception-handler|call-with-current-continuation|call/cc|assert|check)(?![^ \t)\]\n\r])"
            # #12170: `dynamic-wind` opens a teardown region, cleanup's. Racket's handlers; a lookup with a fallback.
            r"|"
            + _HEAD
            + r"(?:with-handlers\*?|call-with-exception-handler)"
            + _END
            + r"|"
            + _HEAD
            + r"hash(?:-table|table)?-ref"
            + _BLANK
            + _ONE_DATUM
            + _BLANK
            + _ONE_DATUM
            + _BLANK
            + r"[^\s)\];]"
        ),
        # 7. safety_bypasses (Unsafe Constructs: cons mutation and interaction-environment)
        # Explicit, raw manipulation of cons cells or unrestricted environments.
        "safety_bypasses": re.compile(
            r"(?<![^ \t\n\r(\[])(set-car!|set-cdr!|interaction-environment)(?![^ \t)\]\n\r])"
            # #12170: Racket's unchecked operations, a raw pointer reread, a handler that throws the failure away
            r"|"
            + _HEAD
            + r"unsafe-[a-z][\w!?*+/<>=:-]{0,60}"
            + _END
            + r"|"
            + _HEAD
            + r"cast[ \t\n]+"
            + _ONE_DATUM
            + r"[ \t\n]+_\w"
            + r"|"
            + _HEAD
            + r"(?:pointer->bytevector|bytevector->pointer|make-pointer)"
            + _END
            + r"|"
            + _HEAD
            + r"guard[ \t\n]+[(\[][^\s()\[\]]{1,60}[ \t\n]+[(\[](?:else|#t)[ \t\n]+(?:#f|#t|'\(\)|\(void\)|\(values\))[ \t]*[)\]]"
            + r"|"
            + _HEAD
            + r"with-handlers\*?[ \t\n]+[(\[][(\[][^\s()\[\]]{1,60}[ \t\n]+\((?:lambda|"
            + chr(0x3BB)
            + r")[ \t]+\([^()\n]{0,60}\)[ \t\n]+(?:#f|'\(\)|\(void\))[ \t]*\)"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Dynamic code execution and emergency system exits.
        "high_risk_execution": re.compile(
            r"(?<![^ \t\n\r(\[])(eval|exit|emergency-exit|quit)(?![^ \t)\]\n\r])"
            # #12170: a file run as code, another program run, a native library loaded or called
            r"|"
            + _HEAD
            + r"(?:load|load/use-compiled|system\*?(?:/exit-code)?|process\*?|subprocess|open-process|execlp?|execle|primitive-load"
            r"|dynamic-link|dynamic-call|ffi-lib|load-shared-object|load-foreign-library)(?=[ \t\n]+[^\s)])"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|"
            + _HEAD
            + r"(?:delete-directory/files|delete-file-recursively)(?=[ \t\n]+[^\s)])|"
            + _HEAD
            + r"delete-directory[ \t\n]+"
            + _ONE_DATUM
            + r"[ \t]+(?:#t|'recursively)(?![\w])"
        ),
        # 9. io (I/O & Network Boundaries)
        # File operations and output ports.
        "io": re.compile(
            # #12170: `display`, `write` and `newline` are io when they name a port, and debug_prints' on the console
            # (ruling 2026-12-27); `format` builds a string or writes the console.
            r"(?<![^ \t\n\r(\[])(open-input-file|open-output-file|read|read-char|call-with-input-file|call-with-output-file|load)(?![^ \t)\]\n\r])"
            r"|"
            + _HEAD
            + _TO_PORT
            + r"|"
            + _HEAD
            + r"(?:read-(?:line|string|u8|bytes?|bytevector!?|bytes-line)|write-(?:u8|bytes?|bytevector)|peek-(?:char|u8|byte)|fprintf"
            r"|get-(?:u8|char|line|string-n|string-all|bytevector-n|bytevector-some|bytevector-all|datum)|put-(?:u8|char|string|bytevector|datum)"
            r"|open-(?:binary-)?(?:input|output|input/output|file)(?:-file)?|open-file-(?:input|output|input/output)-port"
            r"|with-(?:input-from|output-to)-file|call-with-(?:input|output)-file\*|file->(?:string|lines|bytes|list|value)|port->(?:string|lines|bytes|list)"
            r"|file-exists\?|directory-exists\?|directory-list|directory-files|delete-file|delete-directory(?:/files)?|rename-file|rename-file-or-directory"
            r"|copy-file|make-directory\*?|mkdir|tcp-(?:connect|listen|accept)|udp-(?:send|send-to|receive!)|pipe(?=\))"
            r"|query-(?:rows?|exec|list|value|maybe-row|maybe-value))" + _END
        ),
        # ipc_rpc_bridges (#12597): a native library loaded or a foreign function declared, a socket, and a child process talked to
        # over pipes. `make-pipe`, places and threads stay in the process.
        "ipc_rpc_bridges": re.compile(
            _HEAD
            + r"(?:(?:ffi-lib|get-ffi-obj|load-shared-object|foreign-procedure|foreign-lambda\*?|dynamic-link|dynamic-func"
            r"|dynamic-call|load-foreign-library|foreign-library-function|pointer->procedure|load-extension"
            r"|tcp-connect(?:/enable-break)?|tcp-listen|unix-socket-(?:connect|listen)|udp-send(?:-to)?\*?"
            r"|subprocess|open-process|open-(?:input-|output-|input-output-)?pipe\*?)(?=[ \t\n]+[^\s)])"
            r"|udp-open-socket"
            + _END
            # `process` is also a common variable name: its command is a string or a form.
            + r"|process\*?(?:/ports)?(?=[ \t\n]+[\"(])"
            r"|socket(?=[ \t\n]+(?:PF|AF)_))"
        ),
        # 10. api (Public / Exported Surface)
        # Module exports defining the public surface.
        "api": re.compile(r"^[ \t]*\([ \t]*(?:export|define-public)(?![^ \t)\]\n\r])", re.M),
        # #2823: the plural form of #2774's `_visibility_export`. Naming a
        # function in an export statement is a visibility DECLARATION, not a
        # use, and `unreferenced_by_name`'s corollary 2 says a declaration must
        # not clear the flag. Scheme never got one of #2774's five rules, so 12
        # of its 13 keyword-rosetta probe functions read as REFERENCED with
        # nothing calling any of them (0.25 unreferenced per file against a 2.50
        # corpus median), each cleared by its own `(export probe-globals)`.
        #
        # The list form rather than the singular one because both of Scheme's
        # export constructs take an arbitrary number of names in one clause: the
        # R7RS `(export a b c)` inside a `define-library`, and Guile's
        # `#:export (a b c)` inside a `define-module`. Group 1 or group 2 is the
        # clause's contents; detector.py records the start offset of each name
        # token in it. Both arms exclude nested parens, so a renaming export
        # (`(export (rename internal external))`) is deliberately not matched --
        # the name in it is not the one the definition writes.
        "_visibility_export_list": re.compile(
            # `[ \t\r\n]++`: a blank given back only re-starts the capture, which ends where it did (#3641)
            r"\([ \t]*export[ \t\r\n]++([^()]*)\)|#:export[ \t\r\n]*\(([^()]*)\)",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. In Scheme, all mutating functions end with a bang (!).
        "state_mutation": re.compile(
            # #2765 contract: a `set!`-family form in operator position writes.
            r"(?<![^ \t\n\r(\[])(set!|vector-set!|string-set!|hash-table-set!|hashtable-set!|bytevector-u8-set!|set-box!|list-set!|vector-fill!)(?![^ \t)\]\n\r])"
            # #12170: a record field's or any container's `..-set!` (`set-car!` stays safety_bypasses'), an entry removed, a block copied in
            r"|"
            + _HEAD
            + r"[^\s()\[\]\"';]{1,60}(?<!vector)(?<!string)(?<!hash-table)(?<!hashtable)(?<!bytevector-u8)(?<!list)-set!"
            + _END
            + r"|"
            + _HEAD
            + r"(?:hash-(?:remove|update|clear|table-delete|table-update|table-update!/default)!?(?<=!)"
            r"|hashtable-(?:delete|update|clear)!|(?:string|bytevector|bytes|vector)-(?:copy|fill)!|assq-set!|assoc-set!|hashq-set!|hashv-set!)(?<!vector-fill!)"
            + _END
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented out S-expressions.
        "dead_code": re.compile(
            r"^[ \t]*;+[ \t]*\([ \t]*(?:define|let|if|cond|lambda)(?![^ \t)\]\n\r])",
            re.M,
        ),
        # 13. doc (Structured Documentation)
        # Scheme documentation standards (triple semicolons or texinfo).
        "doc": re.compile(r"^[ \t]*;;;|^[ \t]*;[ \t]*@(?:param|return|author)", re.M),
        # 14. test (Testing & Assertions)
        # SRFI-64 and Guile testing frameworks (essential for mapping gpgscm tests).
        "test": re.compile(
            r"(?<=\()(test-begin|test-end|test-assert|test-eqv|test-equal|test-eq|check-equal\?|check-true|test)(?![^ \t)\]\n\r])"
            # #12170: the rest of SRFI 64 and RackUnit; `test-expect-fail` still runs its test (ruling 2026-12-28); the framework imported
            r"|"
            + _HEAD
            + r"(?:test-(?:group|group-with-cleanup|error|approximate|expect-fail|case|suite|exn|check|pred|true|false|not-false)"
            r"|check-(?:eqv?\?|not-eqv?\?|not-equal\?|false|not-false|pred|exn|not-exn|=|within|match|regexp-match))"
            + _END
            + r"|\(srfi[ \t]+:?64\)|\(srfi[ \t]+srfi-64\)|\brequire[ \t\n]+rackunit\b"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # SRFI-18 Multithreading primitives.
        "concurrency": re.compile(
            r"(?<![^ \t\n\r(\[])(make-thread|thread-start!|thread-yield!)(?![^ \t)\]\n\r])"
            # #12170: locks and conditions are sync_locks' alone (rulings 2026-12-26 and 2026-12-29); threads, futures and
            # parallel maps of Guile, Racket and Chez, and the calls that wait for them
            r"|"
            + _HEAD
            + r"(?:thread-join!|join-thread|thread-terminate!|call-with-new-thread|begin-thread|fork-thread|thread-wait|touch"
            r"|n?-?par-(?:map|for-each)|parallel|letpar|sync(?:/timeout|/enable-break)?|place|dynamic-place|place-wait|new[ \t]+timer%)(?=[ \t\n]+[^\s)])"
            # `thread` and `future` are common names, so only `(thread <a procedure>)`: not a binding, a field or a keyword
            r"|(?<=\()(?:thread|future)[ \t\n]+(?=[(\w])"
        ),
        # 16. ui_framework
        "ui_framework": None,
        # 17. closures (Closures / Anonymous Functions)
        # Anonymous function depth.
        # `lambda` and its Greek-letter spelling (Racket, #8927), built with chr() (X-Ray flags literals).
        "closures": re.compile(r"(?<![^ \t\n\r(\[])(lambda|" + chr(0x3BB) + r")(?![^ \t)\]\n\r])"),
        # 18. globals (Global / Shared State)
        # Top-level state bindings (defines that are NOT functions).
        # BUG FIX: same identifier-class defect as func_start/class_start --
        # a top-level binding using the "X->Y" convention (e.g.
        # `default->value`) failed to match at all.
        "globals": re.compile(r"^[ \t]*\([ \t]*define\s+[" + ID_CONTINUE + r"!?*+/<>=.~$%^&@:-]+\s+[^(\s]", re.M),
        # #2674: the regex above matches BOTH a module-level `(define x v)` (a
        # real global) and an internal define inside a lambda/let/procedure
        # body (a local binding, R7RS 5.3.2) -- and in Scheme indentation
        # doesn't separate them: the whole of Chez's cpnanopass.ss sits inside
        # a `(let () ...)` wrapper, so its 682 defines are ALL indented and
        # the #2651 column-0 anchor would have zeroed them. Measured over the
        # language-crucible Chez/Racket sources the bare regex is 42.7%
        # precise (53 globals / 71 locals). The discriminator is the
        # ENCLOSING FORM, which no flat pattern can see, so detector.py's
        # coding_analysis runs a paren-depth scope pass over the segment and
        # keeps only the matches whose define is module-level (top level,
        # `library`/`module`/`define-library`, or a bindings-less let-family
        # file wrapper). See `_lisp_module_level_define_offsets` in
        # detector.py; on the same corpus it keeps 53 / drops 71.
        "_scope_filters": {"globals": "lisp_body_position"},
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions (Iterators / Comprehensions)
        # Functional list operations (SRFI-1).
        "comprehensions": re.compile(
            r"(?<![^ \t\n\r(\[])(map|for-each|filter|fold|reduce|fold-right|fold-left)(?![^ \t)\]\n\r])"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # Scheme's native mathematical tower.
        # #2899: anchored to head (operator) position -- directly after `(`/`[` -- so
        # `exp` as a field/variable name in operand position no longer counts.
        "scientific": re.compile(
            r"(?<=[(\[])(sin|cos|tan|asin|acos|atan|exp|log|sqrt|expt|gcd|lcm|numerator|denominator)(?![^ \t)\]\n\r])"
            # #12170: judged by function (ruling 2026-12-28): not abs, floor, ceiling, truncate or round, and `exact->inexact`
            # is a conversion. Flonum and Racket spellings, complex and random numbers, numeric vectors, matrices, plots.
            r"|"
            + _HEAD
            + r"(?:fl(?:sin|cos|tan|asin|acos|atan|exp|log|sqrt|expt)|sinh|cosh|tanh|exact-integer-sqrt|integer-sqrt"
            r"|make-(?:rectangular|polar)|random(?:-real|-integer)?|(?:make-)?f(?:32|64)vector|make-flvector|flvector"
            r"|matrix-(?:solve|inverse|determinant|transpose)|matrix\*|plot(?:3d)?(?:-file)?)(?=[ \t\n)][^)]|\))"
            r"|\(scheme[ \t]+(?:inexact|complex)\)|\brequire[ \t\n]+(?:math(?:/[\w-]+)?|plot)(?=[\s)])"
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Metaprogramming and syntactic abstractions.
        "reflection_metaprogramming": re.compile(
            r"(?<![^ \t\n\r(\[])(define-macro|define-syntax|syntax-rules|syntax-case|let-syntax|letrec-syntax)(?![^ \t)\]\n\r])"
            # #12170: the contract's quote form, spelled out or as a template (a bare `'x` is the plain literal), syntax objects
            # taken apart and built, and a procedure inspected
            r"|"
            + _HEAD
            + r"(?:quote|quasiquote|datum->syntax(?:-object)?|syntax->datum|syntax-object->datum|procedure-arity|procedure-arity-includes\?"
            r"|procedure-name|object-name|expand|macroexpand|expand-once)(?=[ \t\n]+[^\s)])|(?<![\w`'])`(?=[(\[])"
        ),
        # 24. import (Dependency Inclusions)
        # Scheme module resolution dependencies.
        "import": re.compile(r"^[ \t]*\([ \t]*(?:import|use-modules|require)(?![^ \t)\]\n\r])", re.M),
        # BUG FIX (#2652): added _dependency_capture to support DAG edge creation.
        # Handles both the rosetta corpus's bare `(import a)` form and real R7RS
        # `(import (scheme base))` / Guile `(use-modules (ice-9 popen))` library-list
        # forms; captures the last path component / module name as the DAG resolver
        # expects. The optional leading `\(?` and bounded `{0,6}` component repeat
        # keep this ReDoS-safe (no nested unbounded quantifiers).
        "_dependency_capture": re.compile(
            # `(?:\([ \t\n]*)?` / `(?:\)[ \t\n]*)?`: one blank run unless a paren splits it, linear (#3641)
            r"^[ \t]*\([ \t\n]*(?:import|use-modules|require)[ \t\n]+"
            r"(?:\([ \t\n]*)?(?:[" + ID_CONTINUE + r"!?*+/<>=.~$%^&@:-]+[ \t\n]+){0,6}"
            r"([" + ID_CONTINUE + r"!?*+/<>=.~$%^&@:-]+)[ \t\n]*(?:\)[ \t\n]*)?\)",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out; `Authors:` joins
        # #3641: `(?<![ \t])` -- the lazy name never ends in a blank (the shorter name already matched), so the
        # trailing-blank tail is tried once per blank run; `(?:(?:\*/|-->)[ \t]*)?` reads the blanks once. Linear.
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:;+|#\|)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])(?<![^,;{(][ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- 🌌 PHASE 4: EXTENDED DIMENSIONS (Specialized Sub-Equations) ---
        # 26. planned_debt
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure
        # BUG FIX: adjacent unbounded quantifiers with overlapping character
        # sets (`\d+` immediately followed by `[^\]]*`, which also matches
        # digits) -- the same ReDoS shape already found and fixed
        # independently in embedded_python, css, tcl, and matlab earlier in
        # this epic. Confirmed via scaling sweep (~4x per doubling before,
        # ~linear after bounding both quantifiers).
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Hook paradigms common in Guile/Emacs environments.
        "events": re.compile(r"(?<![^ \t\n\r(\[])(hook|add-hook!|run-hooks)(?![^ \t)\]\n\r])"),
        # 33. dependency_injection
        "dependency_injection": None,
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"(?<![^ \t\n\r(\[])(define-syntax|define-macro|syntax-rules|syntax-case)(?![^ \t)\]\n\r])"
        ),
        # 35. pointers
        "pointers": None,
        # 36. memory_alloc
        # Explicit heap instantiations.
        # #2898: contract-level absence. cons/list/make-* are all GC-managed allocation
        # (cons alone was 150/file); the registry reads memory_alloc as UNMANAGED
        # allocation only, and portable scheme has no unmanaged form.
        "memory_alloc": None,
        # 37. inline_asm
        "inline_asm": None,
        # serialization_parsing (#12594): Racket's json and xml libraries and racket/fasl, and Guile's / SSAX's SXML
        # reader and writer, in application position.
        "serialization_parsing": re.compile(
            _HEAD + r"(?:read-json|write-json|jsexpr->(?:string|bytes)|(?:string|bytes)->jsexpr"
            r"|read-xml(?:/document|/element)?|write-xml(?:/content)?|write-xexpr|string->xexpr|xexpr->string"
            r"|(?:ssax:)?xml->sxml|sxml->xml|s-exp->fasl|fasl->s-exp)" + _END
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"(?<![^ \t\n\r(\[])(log-info|log-error|log-warn|log-warning|log-fatal|log-debug|log-message|syslog)(?![^ \t)\]\n\r])"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(
            # #12170: with no port, or the console's; Racket's and Guile's printers
            _HEAD
            + r"(?!"
            + _TO_PORT
            + r")(?:display|displayln|write|write-string|write-char|newline|pretty-print|pp)"
            + _END
            + r"|"
            + _HEAD
            + r"(?:e?printf|display-backtrace|format[ \t\n]+#t)"
            + _END
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # Type coercions crossing memory boundaries.
        "explicit_casts": re.compile(
            # #12203: `<type>-><type>` over a closed list of types, so a program's own `node->string` is none.
            r"(?<![^ \t\n\r(\[])(?<!set-who! )(?<!define \()(?<!define\* \()(?<!define/who \()"
            r"(?:"
            + _CAST_TYPES
            + r")->(?:"
            + _CAST_TYPES
            + r")"
            + _END
            + r"|(?<![^ \t\n\r(\[])(?<!define \()digit-value"
            + _END
            # R6RS / R7RS `(exact x)` / `(inexact x)`: head position with an argument.
            + r"|"
            + _HEAD
            + r"(?:in)?exact(?=[ \t\n\r]{1,40}[^ \t\n\r)\]])"
            r"|" + _HEAD + r"cast[ \t\n]+" + _ONE_DATUM + r"[ \t\n]+_\w"  # #12170: a reinterpretation is a cast too
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![^ \t\n\r(\[])(?<!set-who! )(?<!define \()(?:string->(?:utf-?8|utf-?16|bytes/(?:utf-8|latin-1|locale)|bytevector)|(?:utf-?8|utf-?16|bytes|bytevector)->string(?:/(?:utf-8|latin-1|locale))?)(?![^ \t)\]\n\r])"
        ),
        # 41. panics_and_aborts (Error Exits: error/abort/exit/emergency-exit)
        # Racket/R6RS/Guile raise forms count too (#8927).
        "panics_and_aborts": re.compile(
            r"(?<![^ \t\n\r(\[])(error|abort|exit|emergency-exit|raise|raise-continuable|raise-exception|throw|errorf|assertion-violationf?"
            r"|raise-(?:user|argument|arguments|result|range|type|syntax)-error)(?![^ \t)\]\n\r])"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(
            r"(?<![^ \t\n\r(\[])(sleep|usleep|thread-sleep!)(?![^ \t)\]\n\r])"
            # #12170: a wait with its time limit, and Racket's timer
            r"|" + _HEAD + r"(?:sync/timeout|alarm-evt)(?=[ \t\n])|" + _HEAD + r"new[ \t]+timer%"
            r"|"
            + _HEAD
            + r"(?:mutex-unlock!|wait-condition-variable|condition-wait)"
            + _BLANK
            + _ONE_DATUM
            + _BLANK
            + _ONE_DATUM
            + _BLANK
            + r"[^\s)\];]"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(
            r"(?<![^ \t\n\r(\[])(bitwise-and|bitwise-ior|bitwise-xor|bitwise-not|arithmetic-shift|ash)(?![^ \t)\]\n\r])"
            # #12170: Guile's and Chez's `log..` names, the fixnum forms, and R6RS / SRFI 151 shifts and tests
            r"|"
            + _HEAD
            + r"(?:(?:fx)?log(?:and|ior|or|xor|not|test|bit\?|bit[01])|fx(?:and|ior|xor|not|sll|srl|sra|lshift|rshift)"
            r"|(?:bitwise-|fx)arithmetic-shift(?:-left|-right)?|bitwise-(?:nand|nor|bit-set\?|bit-field|if)|bit-(?:and|or|xor))"
            + _END
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: creating a lock is no site (ruling 2026-12-26), so `make-mutex` left; the unlock and the conditions join
            r"(?<![^ \t\n\r(\[])(mutex-lock!|mutex-unlock!|condition-variable-(?:signal|broadcast)!)(?![^ \t)\]\n\r])"
            r"|"
            + _HEAD
            + r"(?:(?:try-)?lock-mutex|unlock-mutex|with-mutex|mutex-(?:acquire|release)|(?:wait|signal|broadcast)-condition-variable"
            r"|condition-(?:wait|signal|broadcast)|semaphore-(?:wait|post|try-wait\?)|call-with-semaphore|box-cas!)(?=[ \t\n]+[^\s)])"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # Immutable strings and explicit quotations (meaning the list cannot be mutated safely).
        "immutability_locks": re.compile(
            r"(?<![^ \t\n\r(\[])(string->immutable-string)(?![^ \t)\]\n\r])"
        ),  # #2772: a quote is the ordinary literal syntax (987 crucible hits were datum quotes); the explicit lock call stays
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"(?<=[(\[])[ \t]*(close-input-port|close-output-port|close-port)(?![^ \t)\]\n\r])"
            # #12170: other releases, external state removed, and the openers of a guaranteed teardown
            r"|"
            + _HEAD
            + r"(?:tcp-close|delete-file|delete-directory(?:/files)?|custodian-shutdown-all|dynamic-wind|call-with-port)(?=[ \t\n]+[^\s)])"
        ),  # #2888 C3: head position only; `(call-port-handler close-port ...)` passes the name
        # #12595: Racket's regexp match / split / replace / constructor calls and Guile's regexp procedures, at the head of a
        # form. R7RS defines none. A predicate (`regexp?`), a quoting call and an `#rx"..."` literal are not sites.
        "regex_execution": re.compile(
            _HEAD
            + r"(?:regexp-(?:try-)?match(?:-peek)?(?:-positions)?(?:-immediate)?(?:/end)?\*?|regexp-match(?:-exact)?\?|regexp-split"
            r"|regexp-replaces|regexp-replace\*?|p?regexp|byte-p?regexp|string-match|make-regexp|regexp-exec"
            r"|regexp-substitute(?:/global)?|list-matches|fold-matches)" + _END
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Module-internal definitions.
        "encapsulation": re.compile(r"^[ \t]*\([ \t]*define-private(?![^ \t)\]\n\r])", re.M),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"(?<![^ \t\n\r(\[])(add-hook!|sigaction)(?![^ \t)\]\n\r])"),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            r"(?<![^ \t\n\r(\[])(test-skip)(?![^ \t)\]\n\r])"
        ),  # #12170: `test-expect-fail` is test's,
    },
}
