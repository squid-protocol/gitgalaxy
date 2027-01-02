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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# #5909: a `switch` arm is `label body`. The label is a pattern, not a command, and a one-line body
# (`x { doX }`) is not at command position. `_rewrite_tcl_calls` blanks each label and puts the body on
# its own line, with `;` as a line break. It also blanks `proc` parameter lists (whose default-value
# braces `{a ""}` `{b ""}` otherwise trigger `} {`), joins `\` line continuations, blanks braced data
# values of `set` and `foreach`/`lmap` lists, and exposes one-line `{body}` blocks of `foreach`/`lmap`,
# `after <ms|idle>`, and `uplevel <level>`.
_WS = " \t\r\n"
_QUOTE_BEFORE = frozenset(" \t\r\n[{;(,=")


def _scan_tcl_quoted(text: str, start: int, out: list[str]) -> int:
    r"""Scan a Tcl double-quoted string starting at `start` (`text[start] == '"'`).

    If a matching closing `"` is found:
    - When it contains unescaped `[...]` command substitutions, blank the outer quotes and literal
      bytes while preserving `[...]` (recursively processing nested `"..."` inside them).
    - When it contains no `[...]`, blank the interior (keeping newlines and the outer `"..."`
      delimiters) so `_apply_literal_shield` and `_rewrite_tcl_calls` still see a single quoted
      word token (e.g. a `switch` arm label `"a b"`).
    If unmatched, leave `out` untouched and return `start + 1`.
    """
    n = len(text)
    i = start + 1
    # Collect interior indices to blank so an unmatched `"` (e.g. inside `{"}`) leaves `out` unchanged.
    to_blank: list[int] = []
    nested_quotes: list[tuple[int, int]] = []
    bracket_depth = 0
    has_subst = False
    while i < n:
        ch = text[i]
        if ch == "\\":
            if bracket_depth == 0:
                to_blank.append(i)
                if i + 1 < n and text[i + 1] != "\n":
                    to_blank.append(i + 1)
            i += 2
            continue
        if bracket_depth == 0:
            if ch == '"':
                if has_subst:
                    out[start] = " "
                    out[i] = " "
                for idx in to_blank:
                    if out[idx] != "\n":
                        out[idx] = " "
                for q_start, q_end in nested_quotes:
                    for idx in range(q_start, q_end):
                        if out[idx] != "\n":
                            out[idx] = " "
                return i + 1
            if ch == "[":
                bracket_depth = 1
                has_subst = True
                i += 1
                continue
            if ch != "\n":
                to_blank.append(i)
            i += 1
        else:
            if ch == "[":
                bracket_depth += 1
                i += 1
            elif ch == "]":
                bracket_depth -= 1
                i += 1
            elif ch == '"' and (i == 0 or text[i - 1] in _QUOTE_BEFORE):
                # Recursively scan a double-quoted string inside `[...]` command substitution.
                sub_out = list(text)
                end_q = _scan_tcl_quoted(text, i, sub_out)
                if end_q > i + 1:
                    nested_quotes.extend(
                        (idx, idx + 1) for idx in range(i, end_q) if sub_out[idx] == " " and text[idx] != " "
                    )
                    i = end_q
                else:
                    i += 1
            else:
                i += 1
    return start + 1


def _expose_tcl_quoted_substitutions(text: str) -> str:
    r"""Pre-shield rewrite for Tcl: expose `[...]` command substitutions inside `"..."` strings
    before `_apply_literal_shield` blanks quoted literals, and cleanly blank multi-line `"..."`
    strings with escaped `\"` / `\[` / `\\\n`."""
    if '"' not in text:
        return text
    out = list(text)
    n = len(text)
    i = 0
    at_line_start = True
    while i < n:
        ch = text[i]
        if ch == "\n":
            at_line_start = True
            i += 1
            continue
        if at_line_start and ch in " \t":
            i += 1
            continue
        if at_line_start and ch == "#":
            # Skip `#` comment line (including `\\\n` continuations) so `"` in comments doesn't open a string.
            while i < n and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] == "\n":
                    i += 2
                    continue
                i += 1
            continue
        at_line_start = False
        if ch == "\\":
            i += 2
            continue
        if ch == '"' and (i == 0 or text[i - 1] in _QUOTE_BEFORE):
            i = _scan_tcl_quoted(text, i, out)
            continue
        i += 1
    return "".join(out)


def _word_end(text: str, i: int, stop: str) -> int:
    """Index just past the Tcl word at `i`: a braced / quoted / bracketed word, or a bare one up to `stop`."""
    close = {"{": "}", '"': '"', "[": "]"}.get(text[i])
    n = len(text)
    if close is None:
        while i < n and text[i] not in stop:
            i += 2 if text[i] == "\\" else 1
        return min(i, n)
    opener, depth, i = text[i], 1, i + 1
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        depth += ch == opener != close
        depth -= ch == close
        i += 1
        if depth == 0:
            return i
    return n


def _skip_blank(text: str, i: int, newlines: bool) -> int:
    ws = _WS if newlines else " \t"
    while i < len(text) and (text[i] in ws or text.startswith("\\\n", i)):
        i += 2 if text[i] == "\\" else 1
    return i


def _blank_span(out: list[str], start: int, end: int) -> None:
    for q in range(start, end):
        if out[q] != "\n":
            out[q] = " "


def _is_cmd_pos(text: str, at: int) -> bool:
    before = text[:at].rstrip(" \t")[-1:]
    return not before or before in "\n[{;"


def _expose_braced_body(text: str, out: list[str], start: int, end: int) -> None:
    if start < end and text[start] == "{" and end - 1 > start and text[end - 1] == "}":
        out[start] = "\n"
        out[end - 1] = " "


def _join_line_continuations(text: str) -> str:
    """Replace Tcl backslash-newline continuations (`\\\n`) with two spaces (same length)."""
    if "\\\n" not in text:
        return text
    out = list(text)
    n = len(text)
    i = 0
    while i < n - 1:
        if text[i] == "\\" and text[i + 1] == "\n":
            # Count consecutive preceding backslashes: only an odd total continues the line.
            bs = 1
            j = i - 1
            while j >= 0 and text[j] == "\\":
                bs += 1
                j -= 1
            if bs % 2 == 1:
                out[i] = " "
                out[i + 1] = " "
            i += 2
        else:
            i += 1
    return "".join(out)


def _rewrite_tcl_calls(text: str) -> str:
    """Same-length structural rewrite for Tcl `calls_out` extraction."""
    text = _join_line_continuations(text)
    out = list(text)
    n = len(text)

    # 1. Blank `proc <name> {<args>}` parameter lists so default-value braces `{v ""}` never fire `} {`,
    # and expose the proc's `{body}` so one-line procs (`proc f {args} { uplevel ... }`) stay at command position.
    pos = 0
    while True:
        at = text.find("proc", pos)
        if at < 0:
            break
        pos = at + 4
        if not _is_cmd_pos(text, at) or text[pos : pos + 1] not in (" ", "\t"):
            continue
        i = _skip_blank(text, pos, False)
        if i >= n or text[i] in "\n;]":
            continue
        i = _skip_blank(text, _word_end(text, i, _WS + ";]"), False)  # proc name
        if i < n and text[i] == "{":
            args_end = _word_end(text, i, _WS)
            _blank_span(out, i, args_end)
            body_i = _skip_blank(text, args_end, False)
            if body_i < n and text[body_i] == "{":
                body_end = _word_end(text, body_i, _WS)
                _expose_braced_body(text, out, body_i, body_end)

    # 2. `switch`: blank arm labels and expose braced arm bodies.
    pos = 0
    while True:
        at = text.find("switch", pos)
        if at < 0:
            break
        pos = at + 6
        if not _is_cmd_pos(text, at) or text[pos : pos + 1] not in (" ", "\t"):
            continue
        i = _skip_blank(text, pos, False)
        while i < n and text[i] == "-":  # options, then `--`
            i = _skip_blank(text, _word_end(text, i, _WS), False)
        if i >= n or text[i] in "\n;]":
            continue
        i = _skip_blank(text, _word_end(text, i, _WS + ";]"), False)  # the subject
        if text[i : i + 1] == "{":
            end = _word_end(text, i, _WS)
            i, newlines = i + 1, True
            end -= 1
            word_stop = _WS  # inside `{ ... }`, `]` in a regex pattern does not end a label
        else:
            end, newlines = n, False
            word_stop = _WS + ";]"
        while True:
            i = _skip_blank(text, i, newlines)
            if i >= end or text[i] in "\n;]":
                break
            label_end = _word_end(text, i, word_stop)
            _blank_span(out, i, label_end)
            i = _skip_blank(text, label_end, newlines)
            if i >= end or text[i] in "\n;]":
                break
            body_end = _word_end(text, i, word_stop)
            if text[i] == "{":
                _expose_braced_body(text, out, i, body_end)
            i = body_end

    # 3. `foreach` / `lmap`: blank braced list arguments and expose the trailing braced body.
    for kw in ("foreach", "lmap"):
        klen = len(kw)
        pos = 0
        while True:
            at = text.find(kw, pos)
            if at < 0:
                break
            pos = at + klen
            if not _is_cmd_pos(text, at) or text[pos : pos + 1] not in (" ", "\t"):
                continue
            words: list[tuple[int, int]] = []
            i = _skip_blank(text, pos, False)
            while i < n and text[i] not in "\n;]":
                w_end = _word_end(text, i, _WS + ";]")
                words.append((i, w_end))
                i = _skip_blank(text, w_end, False)
            if len(words) >= 3:
                # Words are (varlist1, list1, [varlist2, list2, ...], body).
                body_s, body_e = words[-1]
                if text[body_s] == "{":
                    _expose_braced_body(text, out, body_s, body_e)
                for idx in range(1, len(words) - 1, 2):
                    ls, le = words[idx]
                    if text[ls] == "{":
                        _blank_span(out, ls, le)

    # 4. `after <ms|idle> {body}` and `uplevel <level> {body}`: expose braced script body.
    for kw in ("after", "uplevel"):
        klen = len(kw)
        pos = 0
        while True:
            at = text.find(kw, pos)
            if at < 0:
                break
            pos = at + klen
            if not _is_cmd_pos(text, at) or text[pos : pos + 1] not in (" ", "\t"):
                continue
            i = _skip_blank(text, pos, False)
            if i >= n or text[i] in "\n;]":
                continue
            w1_end = _word_end(text, i, _WS + ";]")
            w1 = text[i:w1_end]
            if kw == "after" and not (w1.isdigit() or w1 == "idle"):
                continue
            if kw == "uplevel" and not (w1.isdigit() or (w1.startswith("#") and w1[1:].isdigit())):
                continue
            i = _skip_blank(text, w1_end, False)
            if i < n and text[i] == "{":
                body_end = _word_end(text, i, _WS + ";]")
                _expose_braced_body(text, out, i, body_end)

    # 5. `set <var> {data}`: a braced value assigned by `set` is literal data, never executed here.
    pos = 0
    while True:
        at = text.find("set", pos)
        if at < 0:
            break
        pos = at + 3
        if not _is_cmd_pos(text, at) or text[pos : pos + 1] not in (" ", "\t"):
            continue
        i = _skip_blank(text, pos, False)
        if i >= n or text[i] in "\n;]":
            continue
        i = _skip_blank(text, _word_end(text, i, _WS + ";]"), False)  # varName
        if i < n and text[i] == "{":
            val_end = _word_end(text, i, _WS + ";]")
            _blank_span(out, i, val_end)

    return "".join(out)


# #12170: command position: a line's start, or after `[`, `;` or `{`. A word elsewhere is an argument.
_TCL_CMD = r"(?:^|(?<=[\[;{]))[ \t]*(?:::)?"
# #12170: `puts ?-nonewline? channel string`: two words, the first a channel that is not the console.
_TCL_PUTS_CHANNEL = (
    r"[ \t]+(?:-nonewline[ \t]+)?(?!std(?:out|err)\b)(?:\$\{[^{}\n]{1,80}\}|\$?["
    + ID_CONTINUE
    + r":]{1,80}(?:\([^()\n]{0,80}\))?)"
    r"[ \t]+(?=[^\s;\]}])"
)
_TCL_LOG_LEVELS = r"(?:debug|info|notice|warn|error|critical|alert|emergency)"
# An operand of an expression operator: a variable, a number, a substitution or a group. `| sort` and `<<Event>>` are not.
_TCL_OPERAND = r"(?=[ \t]*[$(\[0-9~])"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Tcl 8.6 / SQLite Test Suite",
        "last_updated": "2026-03-11",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard scripts and Tcl modules.
    "extensions": [".tcl", ".itcl", ".tbc", ".tm"],  # Removed .test
    # ABSOLUTE IDENTITY & EXACT FILENAMES:
    "exact_matches": ["tclIndex", "pkgIndex.tcl"],
    # ECOSYSTEM ANCHORS: Added .test here so it only anchors, but doesn't claim globally.
    "discriminators": [".tcl", "tclIndex", ".test", "Makefile"],
    # EXECUTION SIGNATURES: Standard interpreters found on Line 1.
    "shebangs": ["tclsh", "wish", "bin/expect", "jimsh"],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Tcl natively uses '#' exclusively for line-level comments. It does not
    # have native block comments (developers sometimes hack `if 0 { ... }`, but `#` is the standard).
    "lexical_family": "line_exclusive",
    "calls_out_namespace_qualifiers": True,
    # Tcl `package require pkg::name` names a package declared via `package provide pkg::name`
    # inside a file whose path/stem may differ from the package name (e.g. `nameserv::auto` in `nns_auto.tcl`).
    "imports_may_name_declaration": True,
    "imports_declaration_is_flat": True,
    # #10717: `set text {package require x}` holds data: a brace opened as the value of set/variable/lappend is text.
    "import_skip_after": r"\b(?:set|variable|lappend)[ \t]+\S{1,200}[ \t]+\Z",
    "import_target_langs": frozenset({"tcl"}),
    # #10716: `source [file join [file dirname [info script]] lib x.tcl]`: the group holds the literal words
    # joined onto the script's own directory, one path part each.
    "import_script_dir_groups": ("dir_words",),
    "import_script_dir_words": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #3359 (contract C7): command position, minus the upper-case SQL keywords
        # that start the lines of a brace-quoted query (`db eval { SELECT ...\n
        # WHERE ... }`). Tcl cannot shield braces, which are also code bodies, so
        # the SQL words are excluded by name, upper-case only: `set`/`update` are
        # real Tcl commands. The lookahead is one bounded alternation (Rule 5).
        # #5640: a one-line brace body is command position too: after `} {` (`if {$a} {foo}`), after `;`
        # (`set x 1; foo`), or after a script-taking word (`catch {qux}`). `after <ms|idle>`, `uplevel <level>`,
        # `foreach`, `lmap`, and `switch` bodies are exposed by `_rewrite_tcl_calls`.
        # Contract C6: `ns::cmd` / `::cmd` emits the leaf callee (`cmd`) with `ns` as its qualifier.
        "calls_out": re.compile(
            r"(?m)(?:^[ \t]*|\[[ \t]*|;[ \t]*|\}[ \t]*\{[ \t]*"
            r"|(?:(?<=\bcatch)|(?<=\belse)|(?<=\btry)|(?<=\bfinally)|(?<=\beval)|(?<=\buplevel))[ \t]+\{[ \t]*)"
            r"(?!(?:SELECT|INSERT|UPDATE|DELETE|REPLACE|FROM|WHERE|SET|VALUES|INTO|AND|OR|NOT"
            r"|UNION|WITH|AS|ON|USING|JOIN|INNER|OUTER|LEFT|CROSS|NATURAL|ORDER|GROUP|HAVING|LIMIT|OFFSET"
            r"|CREATE|DROP|ALTER|TABLE|INDEX|VIEW|TRIGGER|BEGIN|COMMIT|ROLLBACK|PRAGMA|COALESCE|CASE|WHEN"
            r"|THEN|ELSE|END|EXCEPT|INTERSECT|RETURNING|DISTINCT|ALL|IN|IS|NULL|LIKE|BETWEEN)(?!["
            + ID_CONTINUE
            + r":-]))"
            r"(?!::env(?![-" + ID_CONTINUE + r"]))"
            r"(?:(?:::)?(?:[" + ID_START + r"][" + ID_CONTINUE + r"-]*::)+|::)?"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"-]*)(?<=[" + ID_CONTINUE + r"])(?![" + ID_CONTINUE + r":.$,=])"
        ),
        # Expose `[...]` command substitutions inside `"..."` before the literal shield blanks strings.
        "_calls_out_pre_shield": _expose_tcl_quoted_substitutions,
        # #5909: `switch` arms, `proc` param lists, `\` line continuations, `foreach`/`lmap`/`after`/`uplevel`/`set`.
        "_calls_out_rewrite": _rewrite_tcl_calls,
        "_calls_out_ignore": frozenset(
            {
                "proc",
                "namespace",
                "source",
                "elseif",
                "else",
                "foreach",
                "variable",
                "package",
                "global",
                "then",
                "break",
                "continue",
                "error",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Tcl control flow keywords.
        "branch": re.compile(
            # #12170: and expr's `?:` choice.
            r"\b(?:if|elseif|else|switch|while|for|foreach)\b|(?<=[\w)\]\"}][ \t])\?(?=[ \t][^\n?]{0,200}[ \t]:[ \t])"
        ),
        # #12592: expr's lazy `&&` / `||`, only where an expr operand follows (`$x`, `[cmd]`, `(`, `!`, a string,
        # a brace, a number, a boolean word or a math function), so SQL's `||` before a column name or a `'` string
        # inside a braced query is not one.
        "short_circuit": re.compile(
            r"(?:&&|\|\|)(?=[\s\\]{0,80}(?:[$\[(!\"{~+\-0-9]|(?:true|false|yes|no)\b|[a-z_]\w{0,30}\())"
        ),
        # 2. args (Calls & Signatures With Arguments)
        # Safely captures the parameter list `{...}` immediately following a proc name.
        "args": re.compile(
            # =====================================================================
            # [ THE VERTICAL PROC SHIELD (TCL) ]
            # Tcl developers can break the `proc`, name, and argument brace `{}`
            # across newlines.
            # FIX: Upgraded horizontal `[ \t]+` constraints to vertical `[ \t\n]+`.
            # =====================================================================
            # BUG FIX: Expanded to support 3 levels of nesting to handle deeply nested default values.
            # BUG FIX: Expanded name character set to include -, !, ?
            r"^[ \t]*proc[ \t\n]+["
            + ID_CONTINUE
            + r":\-!?]+[ \t\n]+\{((?:[^{}]|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})*)\}",
            re.M,
        ),
        # Tcl default-value argument lists (#1512): opt-in for depth-aware braced parameter parsing.
        "_args_tcl_pattern_list_groups": {1},
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: global/upvar (globals/heat).
        "structural_boundaries": re.compile(r"\b(?:proc|return|break|continue|namespace|variable|yield)\b"),
        # 4. func_start (Executable Logic Anchors)
        # MUST HAVE EXACTLY ONE CAPTURE GROUP.
        # Captures standard procs and namespaced procs (e.g., `proc ::my::func`).
        # BUG FIX: Expanded name character set to include -, !, ?
        "func_start": re.compile(
            r"^[ \t]*proc[ \t\n]+(["
            + ID_CONTINUE
            + r":\-!?]+)(?:[ \t\n]+\{(?:[^{}]|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})*\})?(?=[ \t\n]*\{|[ \t\n]|$)",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # Captures TclOO, Snit, and Itcl class definitions.
        # BUG FIX: Expanded name character set to include -, !, ?
        "class_start": re.compile(
            r"^[ \t]*(?:oo::class[ \t\n]+create|snit::type|itcl::class)[ \t\n]+(["
            + ID_CONTINUE
            + r":\-!?]+)(?=[ \t]*\{|[ \t\n]|$)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # Safe evaluation and error catching.
        "safety": re.compile(
            r"\b(?:catch|try|trap|finally|info[ \t]+exists|assert)\b"
            # #12170: a key's presence, as a variable's; a value validated; an installed error handler; a safe interpreter.
            r"|\bdict[ \t]+exists\b|\bstring[ \t]+is[ \t]+\w{1,20}[ \t]+(?:-failindex[ \t]+\S{1,80}[ \t]+)?-strict\b"
            r"|\binterp[ \t]+(?:bgerror\b|create[ \t]+-safe\b)"
        ),
        # 7. safety_bypasses (Unsafe Constructs: eval, uplevel, upvar)
        # Unrestricted evaluation and context manipulation.
        "safety_bypasses": re.compile(
            r"\b(?:eval|uplevel|upvar)\b"
            # #12170: a swallowed error: `catch {..}` as a whole statement, nobody reading its result, or an empty handler.
            r"|(?:^|(?<=[;{]))[ \t]*catch[ \t]+\{[^{}\n]{0,200}\}[ \t]*(?=$|[;}])"
            r"|\b(?:on[ \t]+error|trap[ \t]+(?:\{[^{}\n]{0,80}\}|\w{1,40}))[ \t]+\{[^{}\n]{0,80}\}[ \t]+\{\s{0,80}\}",
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # OS command execution and process termination.
        # #2878 contract C2: hyphen-guarded (`ports_deactivate_no-exec`); `file delete -force`
        # deletes a tree (owner ruling 2026-12-29, #12170, over C4).
        "high_risk_execution": re.compile(
            r"(?<![-" + ID_CONTINUE + r"])(?:exec|exit)(?![-" + ID_CONTINUE + r"])"
            # #12170: a command pipeline opened as a channel, and `subst`, which runs the commands in its text.
            r"|\bopen[ \t]+(?:\"\||\{\||\||\[[ \t]*list[ \t]+\|)|"
            + _TCL_CMD
            + r"subst(?![\w:-])(?![^\n;\]]{0,60}-nocommands)|"
            # #12189: `load` of a native library, and `source` of a path held in a variable
            + _TCL_CMD
            + r"load[ \t]+(?:-(?:global|lazy)[ \t]+|--[ \t]+){0,3}"
            r"(?:\"?\$|[^\n;]{0,100}?(?:\.(?:so|dll|dylib)\b|\[info[ \t]+sharedlibextension\]))|"
            + _TCL_CMD
            + r"source[ \t]+(?:-encoding[ \t]+[\w-]{1,32}[ \t]+)?"
            r"\$(?:\{[^{}\n]{1,80}\}|[\w:]{1,80}(?:\([^()\n]{0,80}\))?)(?=[ \t\r]*(?:$|[;\]}]))"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w:-])file[ \t]+delete[ \t]+-force\b|(?<![\w:-])file[ \t]+attributes[ \t][^\n;\]]{1,120}?-permissions[ \t]+(?:0?o?[2-7][0-7]{3}\b|[ugoa]{0,4}[+=][rwxXt]{0,5}s)",
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        # File system, sockets, and configuration. (Excludes puts which is mapped to print_hits).
        "io": re.compile(
            # #2841 contract: C2 -- `source` is import's hit, `close` is cleanup's;
            # C1 -- everyday words fire only in command position (line start or
            # after `[`), `file` only with a filesystem subcommand.
            # #12170: `file join`, `tail`, `dirname` and `normalize` are arithmetic on a name (owner ruling 2026-12-02, Q8).
            # `puts` with a channel writes a file or socket (ruling 2026-12-27).
            r"(?:^[ \t]*|\[)(?:open|read|gets|socket|fconfigure|glob|fcopy)\b"
            r"|"
            + _TCL_CMD
            + r"(?:puts(?="
            + _TCL_PUTS_CHANNEL
            + r")|chan[ \t]+(?:pipe|read|gets|puts|copy|configure)\b"
            r"|http::geturl\b)|(?:^|(?<=[\[;{]))[ \t]*\$?\w{0,30}db\w{0,10}[ \t]+(?:eval|onecolumn)\b"
            r"|\bvfs::"
            r"|\bfile[ \t]+(?:exists|mkdir|delete|rename|copy|size|isfile|isdirectory|stat|atime|mtime)\b",
            re.M,
        ),
        # ipc_rpc_bridges (#12597): a command pipeline, a socket, a shared library or C binding, and a message to another process.
        # `thread::send` stays in the process; `http::geturl` is io's.
        "ipc_rpc_bridges": re.compile(
            _TCL_CMD + r"(?:open[ \t]+(?:\"\||\{\||\||\[[ \t]*list[ \t]+\|)"
            r"|socket(?![\w:-])(?=[ \t]+[^\s;\]])|chan[ \t]+pipe(?![\w:-])"
            r"|load(?![\w:-])[ \t]+(?:-(?:global|lazy)[ \t]+){0,2}(?:--[ \t]+)?\"?"
            r"(?:\$|\[(?:file|info)\b|\{\}[ \t]|[^\s;\[\]{}\"]{0,120}\.(?:so|dll|dylib)\b)"
            r"|(?:critcl::(?:cproc|ccommand)|ffidl::callout|udp_open)(?![\w:-])"
            r"|comm::comm[ \t]+send(?![\w:-])|dde[ \t]+(?:execute|poke|request)(?![\w:-]))",
            re.M,
        ),
        # 10. api (Public / Exported Surface)
        # Exposing packages or namespace exports.
        "api": re.compile(r"^[ \t]*(?:package[ \t]+provide|namespace[ \t]+export)\b", re.M),
        # #2774: the ORPHAN-CENSUS EXEMPTION. `_is_orphan` is a textual
        # name-recurrence test, so naming a function in an export statement --
        # the one place a library is *guaranteed* to name a function it never
        # calls itself -- counted as a use and cleared its orphan flag. Measured
        # on keyword-rosetta/data/shell: 3 orphans per file without the export
        # lines, 0 with them. Five languages publish a FUNCTION (rather than a
        # variable) by naming it, and all five sat at `raw_state_unreferenced`
        # 0.25 against a 2.50 median because of it.
        #
        # This is deliberately NOT the `api` rule, though it overlaps it. `api`
        # matches broad visibility MODIFIERS in most languages (javascript's is
        # a bare `export`, java's a bare `public`), so discounting every line it
        # matched would silently swallow a genuine call in
        # `export const x = foo();`. This rule instead captures the exported
        # NAME, and only that capture's own span is discounted -- so a language
        # opts in by declaring it, and the other 41 are unchanged by
        # construction. Leading `_` keeps it out of `coding_analysis`'s rule
        # loop and the counts schema, the same way `_scope_filters` does.
        "_visibility_export": re.compile(
            r"^[ \t]*namespace[ \t]+export[ \t]+([" + ID_START + r"][" + ID_CONTINUE + r"]*)", re.M
        ),
        # 11. flux (State Mutation)
        # Variable state mutations.
        # #11125: `set` needs a value (`set x` alone reads the variable).
        "state_mutation": re.compile(
            r"\bset\b[ \t]+[" + ID_CONTINUE + r":][^\s;\[\](){}\"$]{0,200}(?:\([^)\n]{0,80}\))?[ \t]+(?=[^\s;\]}])"
            r"|\b(?:lappend|lset|dict[ \t]+(?:set|lappend|incr|append)|array[ \t]+set|incr|append)\b"
            r"[ \t]+[" + ID_CONTINUE + r":]+"
            # #12170: an entry taken out of a dict or an array it leaves alive (cleanup contract C5b).
            r"|\bdict[ \t]+unset[ \t]+["
            + ID_CONTINUE
            + r":]+|(?<!dict )(?<!array )\bunset[ \t]+(?:-nocomplain[ \t]+)?(?:--[ \t]+)?["
            + ID_CONTINUE
            + r":]{1,120}\("
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented out structural code.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, `set x $y` / `set x 1`, `return $x`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "proc|set|if|while|foreach|return",
                marker=r"^[ \t]*#",
                extra=r"(?<=set)[ \t]+[\w:()$]+[ \t]+(?:[\"$\[{][^\n]{0,400}|-?\d+(?:\.\d+)?[ \t]*)(?m:$)"
                r"|(?<=return)[ \t]+(?:\$[\w:]+|[\"\[]|-code\b)[^\n]{0,400}(?m:$)",
            ),
            re.M,
        ),
        # 13. doc (Structured Documentation)
        # Tcl doc blocks.
        "doc": re.compile(r"^[ \t]*#[ \t]*@(?:param|return|brief|author)", re.M),
        # 14. test (Testing & Assertions)
        # *THE SQLITE MEGA-SENSOR*: Accurately maps the SQLite custom test harnesses alongside standard tcltest.
        "test": re.compile(
            r"\b(?:do_test|do_execsql_test|do_catchsql_test|do_eqp_test|do_ioerr_test|do_faultsim_test|test\s+["
            + ID_CONTINUE
            + r"-]+|tcltest::|finish_test)\b"
            r"|\bpackage[ \t]+require[ \t]+(?:-exact[ \t]+)?tcltest\b"  # #12170: the framework named
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # Event loops, delays, and threads.
        "concurrency": re.compile(
            # #12170: `after 1000` with no script only sleeps, and a mutex or condition is sync_locks'. tpool hands off work.
            r"\b(?:vwait|after(?![ \t]+[$\w:{}]{1,60}[ \t]*(?:$|[;\]}]))|thread::(?!(?:mutex|rwmutex|cond)\b)|coroutine|yield)\b"
            r"|\btpool::(?:post|wait)\b",
            re.M,
        ),
        # 16. ui_framework (UI / View Components)
        # Tkinter/Tk graphical elements.
        "ui_framework": re.compile(r"\b(?:button|pack|grid|place|canvas|frame|label|ttk::)\b"),
        # 17. closures (Closures / Anonymous Functions)
        # Tcl 8.6 anonymous functions.
        "closures": re.compile(r"\bapply[ \t]+\{"),
        # 18. globals (Global / Shared State)
        # Tcl relies heavily on global imports and environment arrays.
        # BUG FIX: `::env` starts with `::` (non-word) inside the
        # shared `\b(...)\b` group. Real usage (`$::env(HOME)`) always
        # precedes it with `$`, also non-word -- `\b` between two
        # non-word chars can never fire, so `::env` never matched.
        # Pulled out with no leading `\b` (self-delimiting on `::`).
        # #2859: `global NAME…` is the statement form; `$global` is an ordinary
        # variable read, so the `(?<!\$)` guard keeps the command and drops the
        # sigil'd identifier an ordinary reference cannot be a declaration.
        "globals": re.compile(r"(?<!\$)\bglobal\b|::env\b|upvar[ \t]+#0"),
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions
        # Tcl 8.6 list map.
        "comprehensions": re.compile(r"\blmap\b"),
        # 22. scientific (Numerical / Compute Libraries)
        # Explicit math invocations via expr.
        # #12170: judged by function (ruling 2026-12-28): the elementary functions, not `expr` itself, whose use is mostly plain
        # arithmetic, nor abs, floor, round, min and max.
        "scientific": re.compile(
            r"(?<![\w$:])(?:sin|cos|tan|asin|acos|atan2?|sinh|cosh|tanh|sqrt|isqrt|exp|log|log10|pow|hypot|fmod|rand|srand)[ \t]*\("
            r"|\bmathfunc::(?:sin|cos|tan|asin|acos|atan2?|sinh|cosh|tanh|sqrt|isqrt|exp|log|log10|pow|hypot|fmod|rand|srand)\b"
            r"|\bmath::\w"
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # High Cognitive Load: Intercepting variables, tracking execution, and runtime aliasing.
        "reflection_metaprogramming": re.compile(
            r"\b(?:trace[ \t]+add|rename|interp[ \t]+create|interp[ \t]+alias)\b"
            # #12170: introspection of procedures, frames and objects; a class changed after its definition.
            r"|\binfo[ \t]+(?:procs|commands|body|args|default|level|frame|vars|locals|globals|class|object)\b|\boo::(?:objdefine|define)\b"
        ),
        # system_config_mutation (#12598): the core `registry` command's writes, in command position. `get`, `keys`,
        # `type`, `values` and `broadcast` change nothing. Not counted: `exec`-run utilities and `twapi` services.
        "system_config_mutation": re.compile(
            _TCL_CMD + r"registry[ \t]+(?:-(?:32|64)bit[ \t]+)?(?:set|delete)(?=[ \t])",
            re.M,
        ),
        # 24. import (Dependency Inclusions)
        # Package and module loading.
        "import": re.compile(r"^[ \t]*(?:package[ \t]+require|source|load)\b", re.M),
        "dependency_injection": None,
        "_declaration_capture": re.compile(
            r"(?:^[ \t]*|[;{][ \t]*)package[ \t]+provide[ \t]+(?:\{?[\"']?)([\w:.-]+)[}\"']?(?=[ \t]+(?:\d|\$|\[))",
            re.M,
        ),
        "_dependency_capture": re.compile(
            r"(?:^[ \t]*|[;\[{][ \t]*)(?:package[ \t]+require|source|load)[ \t]+(?:-exact[ \t]+|-encoding[ \t]+\S+[ \t]+)?(?:\{?[\"']?)(?!-)([^\"'\s#{}\[\];]+)"
            # #10716: only literal words; a `$var` word or another base directory is unknown and draws nothing.
            r"|(?:^[ \t]*|[;\[{][ \t]*)source[ \t]+(?:-encoding[ \t]+\S+[ \t]+)?\[[ \t]*file[ \t]+join[ \t]+"
            r"\[[ \t]*file[ \t]+dirname[ \t]+(?:\[[ \t]*info[ \t]+script[ \t]*\]"
            r"|\[[ \t]*file[ \t]+normalize[ \t]+\[[ \t]*info[ \t]+script[ \t]*\][ \t]*\])[ \t]*\]"
            r"""(?P<dir_words>(?:[ \t]+(?:[\w.+-][\w./+-]*|"[\w.+-][\w./+-]*")){1,8})[ \t]*\]""",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # BUG FIX: confirmed O(n^2) ReDoS -- the SPEC alternative's
        # unbounded `\d+` sits directly adjacent to the also-unbounded
        # `[^\]]*`, whose charset fully overlaps digits. Same bug shape
        # already found and fixed in embedded_python's and css's
        # independent copies of this pattern. Measured ~4x runtime per
        # doubling. Bounded `\d+` to `\d{1,10}` and `[^\]]*` to
        # `{0,300}`.
        "spec_exposure": re.compile(r"\[(?:[ \t]*SPEC[ \t]*-[ \t]*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Tcl event bindings and file event handlers.
        "events": re.compile(
            # #12170: Tk and tcllib events generated, a NATS client, `chan event` (fileevent's new name).
            r"\b(?:fileevent|vwait)\b|\bevent[ \t]+generate\b|\buevent::generate\b|\bchan[ \t]+event\b"
            r"|\bnats::connection[ \t]+new\b"
        ),
        "macros": None,
        "pointers": None,
        "memory_alloc": None,
        "inline_asm": None,
        # serialization_parsing (#12594): tcllib's json, json::write, yaml, huddle and csv codecs, in command position.
        "serialization_parsing": re.compile(
            _TCL_CMD + r"(?:json::(?:many-)?json2dict"
            r"|json::write[ \t]+(?:object|object-strings|array|array-strings|string)"
            r"|yaml::(?:yaml2dict|yaml2huddle|dict2yaml|list2yaml|huddle2yaml)"
            r"|huddle(?:::huddle)?[ \t]+jsondump|huddle::jsondump"
            r"|csv::(?:split|split2matrix|split2queue|join|joinlist|joinmatrix|read2matrix|read2queue|writematrix|writequeue))"
            r"(?![\w:-])",
            re.M,
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27, #12194), so `logger::init` is none; tcllib's logger writes
            # through the service's own namespace (`${log}::info`).
            r"\blog::(?:log|logMsg|logError|logArray|logHex|logsubst)\b|\blogger::"
            + _TCL_LOG_LEVELS
            + r"\b|\bsyslog\b|\$\{\w{1,60}\}::"
            + _TCL_LOG_LEVELS
            + r"\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(r"\bputs\b(?!" + _TCL_PUTS_CHANNEL + r")|\bparray\b"),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #12203: expr's conversion functions wherever the expression sits (`expr {int($x)}`, an `if` condition), not
            # an array element of that name; `scan` with a numeric or %c specifier; `clock scan`, which parses a date.
            r"(?<![\w$:.-])(?<!set )(?<!exists )(?<!incr )(?<!append )(?:int|double|wide|entier|bool)\("
            r"[ \t]{0,10}(?=[$\[\d(\"{!~+-]|[a-z_]\w{0,30}\()"
            r"|(?<![\w$:.-])(?<!binary )(?<!clock )scan[ \t]+"
            r"(?:\"[^\"\n]{0,200}\"|\{[^{}\n]{0,200}\}|\[[^\[\]\n]{0,200}\]|[^\s\[\]{}\"]{1,100})[ \t]+"
            r"(?:\"[^\"\n]{0,60}?|\{[^{}\n]{0,60}?)?%\*?\d{0,6}(?:ll|[hl])?[dioubxXfeEgGc]"
            r"|(?<![\w$:.-])clock[ \t]+scan\b"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w:-])encoding[ \t]+convert(?:to|from)\b|(?<![\w:-])binary[ \t]+(?:scan[ \t]+\S{1,80}|format)[ \t]+[\"{]?[caA](?:u?\*)"
        ),
        # 41. panics_and_aborts (Error Exits: error/exit)
        "panics_and_aborts": re.compile(
            # #12170: in command position, so `on error {..}` and `[list error ..]` are none; `throw`, `return -code error` and
            # the rethrow `return -options $opts`.
            _TCL_CMD + r"(?:error|exit|throw)(?![\w:-])|\breturn[ \t]+(?:-code[ \t]+(?:error|1)\b|-options\b)",
            re.M,
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(
            # #12170: a delay held in a variable, and a condition wait with its time limit.
            r"\bafter[ \t]+(?:[0-9]+\b|\$\{?[\w:]+)|\bthread::cond[ \t]+wait[ \t]+\S{1,80}[ \t]+\S{1,80}[ \t]+[$\[0-9]"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(
            # #12170: an operator has an operand after it, so a pipeline (`| sort`), `<<Event>>` and most patterns are none.
            r"(?:(?<!&)&(?!&)|(?<!\|)\|(?!\|)|\^|~|<<|>>)" + _TCL_OPERAND
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: creating a lock is no site (ruling 2026-12-26).
            r"\bthread::(?:mutex|rwmutex|cond)\b(?![ \t]+(?:create|destroy)\b)"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # A write trace (the pre-9.0 idiom for freezing) and Tcl 9.0's `const name value`. The trace's operation list
        # counts when it holds `write`, bare, braced, quoted or built with `[list ..]`; `trace variable .. w` is the old
        # spelling (#11125). `const` takes an unqualified scalar and ends its line, so embedded C declarations do not match.
        "immutability_locks": re.compile(
            r"\btrace[ \t]+(?:add[ \t]+variable[ \t]+(?:\$\{[^{}\n]{0,80}\}|[^\s;\[\]{}\"])+[ \t]+"
            r"(?:write(?![\w-])"
            r"|\{[^{}\n]{0,80}?(?<![\w-])write(?![\w-])[^{}\n]{0,80}\}"
            r"|\"[^\"\n]{0,80}?(?<![\w-])write(?![\w-])[^\"\n]{0,80}\""
            r"|\[list(?:[ \t]+[a-z]{1,8}){0,3}?[ \t]+write(?![\w-])[^\]\n]{0,80}\])"
            r"|variable[ \t]+(?:\$\{[^{}\n]{0,80}\}|[^\s;\[\]{}\"])+[ \t]+[rua]{0,3}w[rua]{0,3}(?![\w-]))"
            r"|(?<![^;\n])[ \t]*(?:::)?const[ \t]+[A-Za-z_]\w*[ \t]+"
            r"(?:\"[^\"\n]{0,200}\"|\{[^{}\n]{0,200}\}|\[[^\[\]\n]{0,200}\]|[^\s;\[\]{}\"*(),][^\s;\[\]{}\"(),]{0,200})"
            r"[ \t]*$",
            re.M,
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: `dict unset` and `unset a(k)` take an entry out of a live container: state_mutation's (contract C5b).
            r"\bclose\b|(?<!dict )\bunset\b(?![ \t]+(?:-nocomplain[ \t]+)?(?:--[ \t]+)?["
            + ID_CONTINUE
            + r":]{1,120}\()"
            r"|\bfile[ \t]+delete\b|rename[ \t]+[" + ID_CONTINUE + r':]+[ \t]+""'
            # A token, an object, an interpreter, a namespace or a lock given up; the opener of a teardown region.
            r"|\bhttp::cleanup\b|\$\{?[\w:]{1,80}\}?[ \t]+destroy\b|\binterp[ \t]+delete\b|\bnamespace[ \t]+delete\b"
            r"|\bthread::(?:mutex|rwmutex|cond)[ \t]+destroy\b|\bfinally[ \t]*\{"
        ),  # #2888/#2843: file delete destroys external state
        # #12595: `regexp` / `regsub` in command position, and the `-regexp` mode of `switch`, `lsearch` and `array names`.
        # `string match` is a glob, not a regular expression.
        "regex_execution": re.compile(
            r"(?:^|(?<=[\[{;]))[ \t]*(?:::)?(?:regexp|regsub)(?=[ \t]+[^\s=])"
            r"|\b(?:switch|lsearch)(?:[ \t]+(?:-(?!regexp\b)(?:\w+|-)|\d+)){0,8}[ \t]+-regexp(?![\w-])"
            r"|\barray[ \t]+names[ \t]+\S{1,80}[ \t]+-regexp(?![\w-])",
            re.M,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Internal namespaces and private `_` prefixed procs.
        # #2766: contract-level absence. `namespace eval` defines a namespace
        # boundary (structure, not a per-name visibility marker) and the `proc _x`
        # underscore is convention without probe incidence; tcl names remain
        # reachable via qualified paths.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        # #12201: a binding with a script, a trace, a window-manager protocol, a signal trap, a server socket's accept
        # handler. `fileevent` / `chan event` wait for readiness: `events` (ruling 2026-12-26).
        "listeners": re.compile(
            r"\bbind[ \t]+(?:tag[ \t]+)?[^\s\]]{1,80}[ \t]+(?:<[^>\n]{1,80}>|[^\s\]}]{1,80})[ \t]+(?!\{\}|\"\")(?=[^\s\]}])"
            r"|\btrace[ \t]+(?:add|variable)\b|\bwm[ \t]+protocol[ \t]+\S{1,80}[ \t]+WM_\w{1,40}[ \t]+(?!\{\}|\"\")(?=[^\s\]}])"
            r"|\bsignal[ \t]+(?:-restart[ \t]+)?trap\b|\bsocket[ \t]+-server\b"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # Using TclTest constraints to silently skip tests on certain OS environments.
        "test_skip": re.compile(
            r"-constraints[ \t]+[" + ID_CONTINUE + r"]+(?![" + ID_CONTINUE + r"])|\btestConstraint\b"
        ),
    },
}
