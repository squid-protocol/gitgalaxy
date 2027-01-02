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

from .. import _embedded_shell as sh
from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# #5640: a prefix word that runs the command after it (`time foo`, `exec foo`, `nohup foo`), with up to
# four option words (`time -p foo`). Consumed, so the capture is the command it runs; a bare `exec >log`
# or `time` alone does not match it and stays an ignored word.
# `FOO=1 BAR=2 cmd` and `>out 2>&1 cmd` put words before the command that are no command (a value holding `(`
# or a backtick is a substitution, not a word of its own). `trap handler SIG` runs the handler by name (`trap EXIT` resets the trap).
# `*+`: no word given back can be the command (`=` or a redirect sign is never one), so possessive is exact and
# linear (#3641).
_PREFIX = r"(?:(?:[A-Za-z_][A-Za-z0-9_]{0,100}\+?=[^\s;&|()`]{0,500}|[0-9]*[<>]{1,2}&?[^\s;&|()`]{0,500})[ \t]+)*+"
_WRAPPER = (
    _PREFIX + r"(?:(?:time|exec|nohup|nice|sudo)[ \t]+(?:-[^\s]*[ \t]+){0,4}|trap[ \t]+(?=[^\s]+[ \t]+[A-Z0-9]))?"
)

# #9338: command position -- the start of a line or what follows `; & | ( { ` then do else`, optionally behind an
# assignment/redirect prefix and a command-running wrapper. A bare word in an argument, a prose line or a variable
# name is not a command; only the command a family names counts (`date` in `echo date` and `read x` are not clocks).
_CMDPOS = (
    r"(?:(?<!\\\n)^|[;&|({`)]|\b(?:then|do|else)\b)[ \t]*"  # a `^` after a `\` continuation is an argument line
    + _PREFIX
    + r"(?:(?:sudo|command|builtin|nohup|env|nice|exec|xargs)[ \t]+(?:-[^\s]*[ \t]+){0,4})?"
    + r"(?:/?[\w.-]{1,40}/){0,6}"  # `/bin/date`
)
# The same without `(` and the backtick: an `echo` opening a `$(...)` or backtick capture is data flow, not console output.
_CMDPOS_NO_CAPTURE = _CMDPOS.replace("{`)]", "{)]").replace("|({)]", "|{)]")
# #10715: command position of `source` / `.`, shared by the `import` count and the edge capture. A boundary (#2875 C5:
# line start, `; | & ( ` `, a keyword; a `{` standing as its own word opens a group) or a case arm's `pattern)`, then
# up to four words that still run the builtin in this shell (`builtin`, `command -p`, `time -p`, `!`, `eval`, `VAR=x`).
# `command -v source` only looks it up. A `\` before the word skips an alias. A case arm is read only at a line start,
# after `;;` or `case x in`, and with a space after the `)`: a sed `\(..\) . x` or a prose `(2). Then` is none. Linear.
_CASE_PATTERN = r"(?:[^\s()'\"`;&|#=$\\]|\"[^\"\n]{0,80}+\"|'[^'\n]{0,80}+'){1,80}+"
_SOURCE_CMD = (
    r"(?:(?:^|;;|;&|\bcase[ \t]++[^\s;]{1,80}+[ \t]++in[ \t])[ \t]*+"
    + _CASE_PATTERN
    + r"(?:[ \t]*+\|[ \t]*+"
    + _CASE_PATTERN
    + r"){0,8}+\)(?=[ \t])"
    r"|^|[;|&(`]|(?<![^\s;&|()])\{(?=[ \t])|\b(?:then|else|do|if|elif|until|while)[ \t])[ \t]*+"
    r"(?:(?:(?:builtin|command(?:[ \t]++-p)?|time(?:[ \t]++-p)?|eval)(?:[ \t]++--)?|!"
    r"|[A-Za-z_]\w{0,63}+\+?=(?:[^\s;&|()`'\"]|\"[^\"\n]{0,200}\"|'[^'\n]{0,200}'){0,200}+)[ \t]++){0,4}+"
    r"\\?(?:source[ \t]+|\.[ \t]+)"
)

# A word that ends at a command's name: not `echo-foo`, `date=1`, `time.sleep` or `exit_code`.
_ENDW = r"(?![\w=.-])"
# An `echo` is console output unless piped on (`| tr`) or written to a real file (`> f`; `>&2`, `2>f`, /dev/std* stay console).
_NOT_DATA_FLOW = r"(?![^\n;&|]*\|(?!\|))" + r"(?![^\n;&|]*(?<![2&])>>?[ \t]*(?!&|/dev/(?:null|std|fd|tty)|\s)\S)"

_HEREDOC_OPEN = re.compile(r"<<-?[ \t]*(?P<q>['\"]?)(?P<tag>[A-Za-z_][A-Za-z0-9_]{0,63})(?P=q)[^\n]*\n")


def _sh_cmd_subst_end(text: str, i: int) -> int:
    """Index of the `)` closing a `$(...)` command substitution whose body starts at `i`."""
    n, depth = len(text), 0
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "'":
            end = text.find("'", i + 1)
            i = n if end == -1 else end + 1
            continue
        if ch == '"':
            i += 1
            while i < n:
                c = text[i]
                if c == "\\":
                    i += 2
                    continue
                if c == '"':
                    i += 1
                    break
                if c == "$" and i + 1 < n and text[i + 1] == "(":
                    i = _sh_cmd_subst_end(text, i + 2) + 1
                    continue
                i += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return i
            depth -= 1
        i += 1
    return n


# #11127: the opener of a heredoc, with its delimiter; a quote or `\\` before the tag makes the body literal text
_SH_HEREDOC_WORD = re.compile(r"<<-?[ \t]{0,20}(?P<q>['\"\\]?)(?P<tag>[A-Za-z_]\w{0,63})['\"]?")


def _sh_backtick_end(text: str, i: int) -> int:
    """Index of the unescaped backtick closing the substitution whose body starts at `i`, or -1."""
    n = len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "`":
            return i
        i += 1
    return -1


def _sh_exposed(holes: list[str]) -> str:
    """The substitution bodies as `$( ... )` commands of their own (the space keeps `$((` arithmetic apart)."""
    return "; ".join(f"$( {_sh_expose_subshells(h)} )" for h in holes)


def _sh_text_holes(text: str) -> list[str]:
    """The `$(...)` and backtick substitution bodies in text the shell expands: an unquoted here-document body."""
    holes: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
        elif text.startswith("$((", i):
            i += 3  # arithmetic is no command substitution
        elif text.startswith("$(", i):
            end = _sh_cmd_subst_end(text, i + 2)
            holes.append(text[i + 2 : end])
            i = end + 1
        elif text[i] == "`" and (end := _sh_backtick_end(text, i + 1)) != -1:
            holes.append(text[i + 1 : end])
            i = end + 1
        else:
            i += 1
    return holes


def _sh_heredoc_body(text: str, i: int, tag: str) -> tuple[int, int] | None:
    """(end of the body, end of the terminator line) of the here-document starting at `i`, or None."""
    term = re.compile(rf"^[ \t]*{re.escape(tag)}[ \t\r]*$", re.M).search(text, i)
    return None if term is None else (term.start(), term.end())


# #11127: `trap 'cmds' SIG` runs the quoted text when the signal arrives, so its commands are code. Matched against
# the 80 characters before the quote: `trap` in command position, its `--` if any, then the quote.
_SH_TRAP_HEAD = re.compile(r"(?:[;&|({)\n]|\b(?:then|do|else)\b)[ \t]{0,40}trap[ \t]{1,8}(?:--[ \t]{1,8})?\Z")
# the closing quote and the signal that makes the first argument an action (`trap 'x'` alone names a signal)
_SH_TRAP_ACTION = {
    "'": re.compile(r"'(?P<body>[^']*)'(?=[ \t]+[\w$\"'])"),
    '"': re.compile(r'"(?P<body>(?:[^"\\]|\\.)*+)"(?=[ \t]+[\w$"\'])', re.S),
}


def _sh_trap_action(text: str, i: int) -> tuple[str, int] | None:
    """(the action as `$( ... )` commands, its end) for the quoted trap action opening at `i`, or None."""
    head = ("\n" if i <= 80 else "") + text[max(0, i - 80) : i]
    if _SH_TRAP_HEAD.search(head) is None or (m := _SH_TRAP_ACTION[text[i]].match(text, i)) is None:
        return None
    body = m.group("body")
    if text[i] == '"':
        body = body.replace('\\"', '"')
    return f"$( {_sh_expose_subshells(body)} )", m.end()


def _sh_expose_subshells(text: str) -> str:
    """`_calls_out_pre_shield`: expose the command substitutions the literal shield would blank -- `$(...)`
    and backticks, bare or inside double-quoted strings (`target="$(readlink "$1")"`), and in the body of an
    unquoted here-document (#10709), and the quoted action of a `trap` (#11127). Single-pass linear scan."""
    if "$(" not in text and "`" not in text and "trap" not in text:
        return text
    out: list[str] = []
    n, i = len(text), 0
    pending: list[tuple[int, str, bool]] = []  # (index of the opener in `out`, delimiter, body is literal)
    while i < n:
        ch = text[i]
        if ch == "\\":
            out.append(text[i : i + 2])
            i += 2
            continue
        if ch == "\n" and pending:
            out.append(ch)
            i += 1
            for slot, tag, literal in pending:
                span = _sh_heredoc_body(text, i, tag)
                if span is None:
                    continue
                body = text[i : span[0]]
                holes = [] if literal else _sh_text_holes(body)
                if holes:
                    # the opener and terminator go, or the shield would blank the exposed commands as body
                    out[slot] = " "
                    out.append("\n" * body.count("\n") + " ; " + _sh_exposed(holes) + " ")
                else:
                    out.append(text[i : span[1]])
                i = span[1]
            pending = []
            continue
        if ch == "#" and (i == 0 or text[i - 1] in " \t\n;|&({"):
            # Comment only at start of line or after whitespace
            end = text.find("\n", i + 1)
            j = n if end == -1 else end
            out.append(text[i:j])
            i = j
            continue
        if ch == "<" and text.startswith("<<", i):
            if text.startswith("<<<", i):
                out.append("<<<")
                i += 3
                continue
            if (m := _SH_HEREDOC_WORD.match(text, i)) is not None:
                pending.append((len(out), m.group("tag"), bool(m.group("q"))))
                out.append(m.group(0))
                i = m.end()
                continue
        if ch in "'\"" and (action := _sh_trap_action(text, i)) is not None:
            out.append(action[0])
            i = action[1]
            continue
        if ch == "'":
            end = text.find("'", i + 1)
            j = n if end == -1 else end + 1
            out.append(text[i:j])
            i = j
            continue
        if ch == "`" and (end := _sh_backtick_end(text, i + 1)) != -1:
            out.append(_sh_exposed([text[i + 1 : end]]))
            i = end + 1
            continue
        if ch == '"':
            start = i
            j = i + 1
            holes = []
            while j < n:
                c = text[j]
                if c == "\\":
                    j += 2
                    continue
                if c == '"':
                    j += 1
                    break
                if c == "$" and j + 1 < n and text[j + 1] == "(":
                    if j + 2 < n and text[j + 2] == "(":
                        # Arithmetic $((...)) is not a command substitution
                        j += 3
                        continue
                    end = _sh_cmd_subst_end(text, j + 2)
                    holes.append(text[j + 2 : end])
                    j = end + 1
                    continue
                if c == "`" and (end := _sh_backtick_end(text, j + 1)) != -1:
                    holes.append(text[j + 1 : end])
                    j = end + 1
                    continue
                j += 1
            if holes:
                newlines = text[start:j].count("\n")
                out.append('""' + "\n" * newlines + " ; " + _sh_exposed(holes) + " ")
            else:
                out.append(text[start:j])
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


_SH_LINE_CONT = re.compile(r"\\(?:\r?\n)+[ \t]*")


# #11127: `complete -F fn tool` (and `-C cmd`, `compgen -F`) runs the function or command it names. Each word
# before it starts after blanks and holds none, so the repeat is linear.
_SH_COMPLETION = re.compile(
    r"(?:^|[;&|({)]|\b(?:then|do|else)\b)[ \t]*(?:builtin[ \t]+)?(?:complete|compgen)"
    r"(?:[ \t]+(?!-[FC](?![\w-]))[^\s;&|]++){0,20}+[ \t]+-[FC][ \t]+(?P<fn>[A-Za-z_][\w.:-]*+)",
    re.M,
)


def _blank_shell_heredocs(text: str) -> str:
    """Blank heredoc body + closing delimiter lines (`<<'EOF' ... EOF`) and join `\\` line
    continuations so continued argument lines (`cmd arg1 \\\n    arg2`) are never scanned as
    new shell commands. It runs on shielded text, so it also names the function a completion runs (#11127)."""
    if "<<" in text:
        out: list[str] | None = None
        pos = 0
        while (m := _HEREDOC_OPEN.search(text, pos)) is not None:
            tag = m.group("tag")
            body_start = m.end()
            term = re.search(rf"^[ \t]*{re.escape(tag)}[ \t]*$", text[body_start:], re.M)
            if term is None:
                pos = body_start
                continue
            end = body_start + term.end()
            if out is None:
                out = list(text)
            for i in range(body_start, end):
                if out[i] != "\n":
                    out[i] = " "
            pos = end
        if out is not None:
            text = "".join(out)
    if "\\\n" in text or "\\\r\n" in text:
        text = _SH_LINE_CONT.sub(" ", text)
    if "comp" in text:
        text = _SH_COMPLETION.sub(lambda m: f"{m.group(0)} ; $( {m.group('fn')} )", text)
    return text


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Bash 5.2 / Zsh 5.9 / Modern DevOps Scripts",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [
        ".sh",
        ".bash",
        ".zsh",
        ".ksh",
        ".dash",
        ".command",
        ".csh",
        ".tcsh",
        ".fish",
        ".bats",
    ],
    # Thorough Exact Match List: Captures hidden configuration and profile scripts.
    "exact_matches": [
        ".bashrc",
        ".zshrc",
        ".profile",
        ".bash_profile",
        ".bash_logout",
        ".inputrc",
        "bash_completion",
        "PKGBUILD",
    ],
    # Thorough Shebang mapping: Essential for identifying extensionless scripts.
    # #3116: `csh`, `tcsh`, `pfsh` (Solaris profile shell) and `Shell`
    # (SerenityOS's own) are real interpreters this list was missing. They
    # resolved anyway while a trigger was matched as a bare SUBSTRING of the
    # shebang line -- `sh` is inside all four -- so the substring bug was
    # simultaneously causing false positives (`tclsh` -> shell) and covering
    # for these false negatives. Token matching exposed them: the crucible's
    # `#!/bin/csh`, `#!/bin/Shell` and `#!/usr/bin/pfsh` files dropped from
    # Tier 0 consensus to Tier 2 extension-only. Named explicitly now, so the
    # match is intentional rather than accidental.
    "shebangs": ["bash", "sh", "zsh", "ksh", "dash", "ash", "rbash", "csh", "tcsh", "pfsh", "shell"],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Relies strictly on '#' for line-level Commented / Non-Executable Text; no native block delimiters.
    "lexical_family": "line_exclusive",
    # #3598: `source "$DIR/lib/x.sh"` -- the variable is configuration. Only the literal
    # path after the last expansion names the file, and only as a whole path tail
    # (network_risk_sensor.py); `~/...` is the user's home, never the repository.
    "import_path_may_start_with_variable": True,
    # #10717: a heredoc body (`<<EOF`, `<<-'EOF'`, `<<"EOF"`, `<<\\EOF`) is text, never code: a `source lib.sh` line in
    # it is no import. The OPENER only; galaxyscope._blank_with_heredocs finds the terminator line, and an opener with
    # none blanks nothing. `<<<` (a here-string) is no opener, and a tag must be a word so `1 << 3` is not one.
    "import_capture_heredoc": (r"(?<!<)<<(?!<)-?[ \t]*(?P<q>['\"\\]?)(?P<tag>[A-Za-z_]\w*)(?P=q)[^\n]{0,500}\n"),
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #5640: a command word is a call. The resolver keeps only the names a script defines or
        # sources (`echo`, `grep` resolve to nothing), so the list may name external commands.
        # Command position = a line start, after `;` `&` `|` `{` `!`, after a reserved word that
        # takes a command (`then do else elif if while until`), or opening `$(` / a backtick. A
        # name followed by `=` is an assignment and by `(` a definition; a case arm `name)` is not
        # a command, so a bare `)` ends a name only inside `$(...)` / backticks. Two alternatives
        # each look ahead at the name, so there is one capture group.
        "calls_out": re.compile(
            # after a line start, `;` `&` `|` `{` `!`; a reserved word is never the name there, it is the
            # prefix of the alternative that follows it
            # a case arm `pattern)` opens a command (tried first: `a|b)` must not read `a` as one)
            r"(?m)(?:^[ \t]*\(?[^\s()]+\)[ \t]*(?=[A-Za-z_][A-Za-z0-9_.:-]*(?:[ \t;&|}`\r]|$))"
            r"|(?:^|[;&|!]|(?<!\$)\{)[ \t]*(?!(?:then|do|else|elif|if|while|until)\b)"
            + _WRAPPER
            + r"(?=[A-Za-z_][A-Za-z0-9_.:-]*(?:[ \t;&|}`\r]|$))"
            r"|\b(?:then|do|else|elif|if|while|until)\b[ \t]*"
            + _WRAPPER
            + r"(?=[A-Za-z_][A-Za-z0-9_.:-]*(?:[ \t;&|}`\r]|$))"
            # a subshell `( cmd )` / process substitution `<(cmd)`; not `$(` (below), `((`, or an array `=(a b)`
            # (not after `^` or `|` either: a regex group `=~ ^(a|b)` is no command, so `|` ends no name here)
            r"|(?<![=($(^|])\([ \t]*" + _WRAPPER + r"(?=[A-Za-z_][A-Za-z0-9_.:-]*(?:[ \t;&)}`\r]|$))"
            # the next stage of a pipeline or list inside `$( ... )`, which ends at a `)`
            r"|(?<=[ \t&|])[;&|][ \t]+" + _WRAPPER + r"(?=[A-Za-z_][A-Za-z0-9_.:-]*[ \t]*\))"
            r"|(?:\$\((?!\()|`)[ \t]*" + _WRAPPER + r"(?=[A-Za-z_][A-Za-z0-9_.:-]*(?:[ \t;&|)}`\r]|$)))"
            r"([A-Za-z_][A-Za-z0-9_.:-]*)"
        ),
        "_calls_out_pre_shield": _sh_expose_subshells,
        "_calls_out_rewrite": _blank_shell_heredocs,
        "_calls_out_ignore": frozenset(
            {
                # reserved words
                "if",
                "then",
                "else",
                "elif",
                "fi",
                "for",
                "while",
                "until",
                "do",
                "done",
                "case",
                "esac",
                "in",
                "select",
                "function",
                "time",
                "coproc",
                # builtins no script need redefine: they resolve to nothing, so keep the list short
                "echo",
                "printf",
                "cd",
                "read",
                "test",
                "eval",
                "exec",
                "exit",
                "return",
                "shift",
                "set",
                "unset",
                "export",
                "local",
                "readonly",
                "declare",
                "typeset",
                "source",
                "true",
                "false",
                "trap",
                "wait",
                "break",
                "continue",
                "pushd",
                "popd",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logic jumps. Includes test constructs [[ ]] and [ ].
        # CRITICAL: Excluded bare '((' and '))' to prevent ReDoS on massive subshell nesting.
        "branch": re.compile(
            r"\b(if|else|elif|case|for|while|until|select)\b"
            # #12170: the arithmetic ternary `$(( x ? 1 : 0 ))`, not `$?`
            r"|\(\((?:[^()\n?]|\$\?|\([^()\n]{0,80}\)){1,200}(?<!\$)\?(?=[^\n:]{1,200}:)"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Positional parameters and expansion markers.
        # BUG FIX (epic #813/#835): the braced form only matched a bare
        # `${1}`/`${10}` -- it had no allowance for the extremely common
        # bash default-value/error-message expansion operators (`:-`,
        # `:=`, `:?`, `:+`), so `${1:-default}` (arguably the single most
        # common way positional params actually appear in real scripts)
        # was entirely invisible to this rule. Added an optional
        # `:[-=?+]...` suffix using the same one-level-nesting-safe idiom
        # already established elsewhere in this file's `safety` rule
        # (`(?:[^{}]|\{[^{}]*\})*`), so a nested default like
        # `${1:-${DEFAULT:-x}}` is captured in full instead of truncating
        # at the inner `}`. Confirmed linear-time (no ReDoS) up to a
        # 200k-char adversarial input before landing.
        # #1518: whole rule wrapped in one outer capture group so
        # detector.py's counter can name it in `_args_findall_max_groups`
        # below -- bash has no formal parameter list at all (a function's
        # own `()` are always empty, permanently, by grammar), so a
        # single match only ever sees the FIRST positional-parameter
        # reference in the block and silently drops every one after it
        # (`readlink "$1"` ... later `"$2"` measured got=1, not 2). This
        # tells the shared counter to re-scan the WHOLE block and take
        # the highest $N seen instead of trusting the first hit.
        "args": re.compile(r'(\$(?:[1-9]|\{#?[1-9][0-9]*(?:[:#%^,/~-](?:[^{}]|\{[^{}]*\})*)?\}|@|\*|#)|"\$@"|"\$\*")'),
        "_args_findall_max_groups": {1},
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries and straight-line execution verbs.
        # BOUNDARY FIX: `.` (the dot-source operator) is a non-word char, so it
        # can never satisfy a shared leading `\b` -- the same trap documented on
        # `_dependency_capture` below. Pulled out into its own statement-boundary
        # anchored alternative instead of sitting inside the `\b(...)\b` group.
        "structural_boundaries": re.compile(
            r"\b(local|readonly|export|declare|typeset|return|break|continue|exit|source|read|cd|pwd|ls|cp|mv|rm|mkdir|touch|then|fi|esac|done|do)\b|(?<!\|)\|(?!\s*\|)|(?:^|[ \t;|&])\.(?=[ \t])|\[\[|\]\]|(?:^|(?<=\s|;|\||&))\[(?=\s)|(?<=\s)\](?=\s|;|\||&|$)",
            re.M,
        ),
        # Anchors executable logic blocks. Captures `function foo` or `foo()`.
        # Handled by Mode D (Semantic Handshake) in detector.py.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL FUNCTION SHIELD (SHELL) ]
            # Bash/Zsh allow extreme spacing and newlines between the `function`
            # keyword and the identifier name.
            # FIX: Upgraded horizontal spaces `[ \t]+` to `[ \t\n]+` for the
            # `function` keyword path, allowing it to easily consume weird formatting.
            #
            # BUG FIX (epic #813/#835): the POSIX `name()` branch's keyword
            # exclusion only listed 5 of bash's ~17 word-based reserved words
            # (if/while/for/case/until) -- `done() {`, `elif() {`, `select() {`,
            # `function() {`, etc. all falsely matched as function definitions.
            # None of these are ever valid bash (a reserved word can't be used
            # as a POSIX function name -- the real parser errors on it), but
            # this is a regex-only engine scanning arbitrary/malformed text, so
            # the same defensive intent that motivated the original 5-word list
            # applies equally to the rest. Widened to the full reserved-word set.
            # =====================================================================
            r"^[ \t]*(?:function[ \t\n]+([a-zA-Z_][a-zA-Z0-9_.:-]*)|"
            r"(?!(?:if|then|elif|else|fi|case|esac|while|until|for|in|do|done|function|select|time|coproc)\b)"
            r"([a-zA-Z_][a-zA-Z0-9_.:-]*)[ \t\n]*\(\))",
            re.M,
        ),
        # 5. class_start
        # Shell is strictly procedural.
        "class_start": None,
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Shell hardening: strict modes, traps, and robust quoting.
        # QUADRATIC BLOWUP + NESTING FIX: the trap clause's `[^\n]*` and both
        # `${...}` clauses' flat `[^}]+`/`[^}]*` were unbounded and unanchored --
        # O(n^2) on a long run of unclosed traps/expansions (confirmed ~4x
        # slowdown per input-size doubling). The trap clause is bounded to
        # {0,300}; the `${...}` clauses use the one-level-nesting form so a
        # realistic nested default like `${LOG_LEVEL:-${DEFAULT:-info}}` is
        # captured in full instead of truncating at the inner `}`.
        # C4: quoted expansion is ordinary shell. The ${VAR:-default} fallback form stays (C1).
        "safety": re.compile(
            # `(?=[a-zA-Z]*e)[a-zA-Z]*+`: the flag word holds an `e`, read once, not split at every `e` (#3641)
            r"\b(set\s+-(?:(?=[a-zA-Z]*e)[a-zA-Z]*+|u|o\s+(?:pipefail|errexit|nounset))|trap\s+[^\n]{0,300}(?:ERR|EXIT|INT|TERM))\b|\bcommand\s+-v\b|\$\{[a-zA-Z0-9_]+:[-=?](?:[^{}]|\{[^{}]*\})*\}"
            # #12170: a hardening option, and a watchdog on the command it runs
            r"|\bshopt[ \t]+-s[ \t]+(?:failglob|inherit_errexit)\b"
            r"|(?m:" + _CMDPOS + r")g?timeout[ \t]+(?:-[^\s]{1,40}[ \t]+){0,4}[\"']?[$\d]"
        ),
        # 7. safety_bypasses (Unsafe Constructs: unquoted variables, eval, network-to-shell piping)
        # Unquoted variables, dynamic evaluation, and blind network-to-shell piping.
        "safety_bypasses": re.compile(
            r'\b(eval)\b(?!\s*\()|(?<!")\$(?![\(?])\w+(?!")|\|\|\s*(?:true\b|:(?=[\s;)}]|$))|>\s*/dev/null(?:\s*2>&1)?|\bcurl\s+[^|\n]{1,200}\|[ \t]*(?:bash|sh|zsh)\b'
            # #12170: switching a strict mode off
            + r"|\bset[ \t]+\+(?:(?=[a-zA-Z]*[eu])[a-zA-Z]*+\b|o[ \t]+(?:pipefail|errexit|nounset)\b)"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Destructive commands and privilege elevation. EXCLUDES echo (Phase 5).
        # Owner ruling 2026-12-29 (#12170), over #2878 C4: a recursive delete counts whatever its target (makefile/dockerfile/yaml
        # agree; on a path it is cleanup's too); C1a `kill -0` probes and `kill -l` lists.
        "high_risk_execution": re.compile(
            r"(?<![-\w])sudo(?![-\w])|\b(?:chmod\s+(?:-R[ \t]+)?777|chown\s+(?:-R[ \t]+)?root|mkfs(?:\.\w+)?|dd)\b|\bkill(?:all)?\b(?![ \t]+-[0l]\b)"
            # #12170, contract C1b: `exec cmd` replaces the process with a program (`exec >log`, `exec 3<f` only redirect),
            # `bash -c "$text"` runs text as code
            r"|(?m:^|[;&|({])[ \t]*exec[ \t]+(?:-[acl]+[ \t]+){0,3}(?![0-9]*[<>]|\{\w+\}[<>]|-)[^\s;&|]"
            r"|(?<![\w.-])(?:ba|z|k|da)?sh[ \t]+(?:-[a-zA-Z]{1,8}[ \t]+){0,3}-[a-zA-Z]{0,6}c[ \t]"
            # ruling 2026-12-29: `exit` ends the script, as STOP RUN does
            r"|(?m:" + _CMDPOS + r"exit" + _ENDW + r")"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|"
            + sh.TREE_DELETE
            + r"|"
            + sh.SETID
            # #12189: `source` / `.` of a file held in a variable (a whole first operand, as tcl's): the script that
            # runs is chosen at run time. `source "$DIR/x.sh"` names a file and stays `import`'s.
            + r"|(?m:"
            + _SOURCE_CMD
            + r"(?P<srcq>\"?)\$(?:\{(?:[A-Za-z_]\w{0,80}|[0-9]{1,3})\}|[A-Za-z_]\w{0,80}|[0-9])(?P=srcq)(?=[ \t\r]|$|[;&|)}]))"
        ),
        # 9. io (I/O & Network Boundaries)
        # Redirections, pipes, and network clients.
        # #9338: a redirect to or from a real file (not `>&2`, `2>f`, /dev/std*, a heredoc `<<`, a here-string, `<(` / `>(`) and a
        # command whose job is moving file or network data, at command position. A pipe and a `>` / `<` comparison move no data.
        "io": re.compile(
            r"(?<![<>&2])(?:>>?|<)(?![<>&(=])[ \t]*(?!/dev/(?:null|std|fd|tty)|\s)[^\s;&|)<>]"
            + r"|"
            + _CMDPOS
            + r"(?:cat|cp|mv|mkdir|touch|ln|tee|dd|curl|wget|scp|rsync|nc|ncat|read|mapfile|readarray|mktemp"
            + r"|sqlite3|psql|mysql)"  # #12170: a database client
            + _ENDW,
            re.M,
        ),
        # 10. api (Public / Exported Surface)
        # Exported variables and identifiers modifying the global environment.
        # BUG FIX #2730 (api contract): the way a shell script makes a
        # FUNCTION visible to its children is `export -f name`; the old
        # pattern demanded a bare identifier straight after `export`, so the
        # `-f` form (and every other flag spelling) never matched and the
        # rule could only ever see exported variables. The flag run is
        # bounded to one token each so it cannot chew through an argument
        # list.
        "api": re.compile(r"^[ \t]*export[ \t]+(?:-[a-zA-Z]+[ \t]+)*[a-zA-Z_]\w*", re.M),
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
        "_visibility_export": re.compile(r"^[ \t]*export[ \t]+-f[ \t]+([a-zA-Z_]\w*)", re.M),
        # 11. flux (State Mutation)
        # Mutation of state via assignment or arithmetic.
        # QUADRATIC BLOWUP FIX: the arithmetic-expansion branch's two
        # `[^)]*` quantifiers were unbounded -- on a long run of unclosed
        # `(` characters, each opening pair is a candidate match start
        # scanning to the end looking for the required operator + `))`,
        # for O(n^2) total. Bounded to {0,200} each; real `(( ... ))`
        # arithmetic expressions don't get remotely that long.
        "state_mutation": re.compile(
            # #2765 contract: shell has no declaration syntax, so `x=v` is the write;
            # `declare x=v` / `local x=v` / `readonly x=v` declare (count contract
            # corollary 1) and `let x=v` evaluates arithmetic into an existing variable.
            # #11125: an assignment counts wherever a statement starts, not only at the start of a line.
            r"(?:"
            r"^(?<!\\\n)"  # a line start that does not continue the command above
            r"|(?<=;)|(?<=&&)|(?<=\|\|)|(?<=[&|][ \t])|(?<=\{[ \t])|(?<=\()(?<!=\()"
            r"|(?<![\w$./-])(?:(?:if|elif|while|until)[ \t]{1,20}(?:![ \t]{1,20})?|(?:then|else|do)(?=[ \t]))"
            # a `case` arm: `-v) x=1`, `case $1 in a|b) x=1`, `;; *) x=1`
            r"|(?:^|;;|(?<=[ \t])in(?=[ \t]))[ \t]{0,40}\(?[^()\n;=]{0,120}\)"
            r")"
            r"[ \t]*[a-zA-Z_]\w*(?:\[[^\]\n]{0,200}\])?\+?=(?![=~])"
            # `IFS= read -r x` / `CC=gcc make` set one command's environment, not a variable of this script
            r"(?!(?:[^ \t\n;&|()<>{\"'`]|\"[^\"\n]{0,200}\"|'[^'\n]{0,200}'){0,200}[ \t]{1,20}"
            r"(?![a-zA-Z_]\w{0,100}\+?=)[a-zA-Z_./\"$\[])"
            # arithmetic: `(( i++ ))`, `$((x = 5))`, `for ((i = 0; ...))`
            r"|\(\((?:[^()]|\([^()]{0,80}\)){0,200}?(?:\([^()]{0,80}?)?"  # the write may sit in a group
            r"(?:\+\+|--|(?<![=!<>])=(?!=)|<<=|>>=)(?:[^()]|\([^()]{0,80}\)|\)(?!\))){0,200}\)\)"
            r"|\blet[ \t]+(?:(?:\+\+|--)[a-zA-Z_]|[a-zA-Z_]\w*(?:\+\+|--|(?:[-+*/%&|^]|<<|>>)?=(?!=)))"
            r"|\$\{[a-zA-Z_]\w*(?:\[[^\]\n]{0,100}\])?:?="  # `${x:=default}` assigns it
            r"|(?<![\w-])printf[ \t]+-v(?![\w-])"
            # #12170: one entry out of a live array (cleanup contract C5b)
            r"|\bunset[ \t]+(?:-v[ \t]+)?['\"]?[A-Za-z_]\w{0,63}\[",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out execution logic indicating dead features.
        # #7207: a statement's shape (`;`, `{}`, `(...)`, an assignment, or a quote / `$` / pipe / redirect), not just the command word.
        "dead_code": re.compile(
            commented_keyword_statement(
                "if|for|while|function|export|echo|printf|cd|rm|sudo|ls",
                marker="#",
                extra=r"[^\n]{0,400}[\"$|<>&]|[^\n]{0,400}[ \t]-{1,2}\w|[^\n]{0,400}[ \t](?:\.{0,2}|~)/\w|[^\n]{0,400};[ \t]*(?:then|do)\b",
            )
        ),
        # 13. doc (Structured Documentation)
        "doc": re.compile(
            r"^[ \t]*#\s*(?:@param|@return|Usage:|Description:|Examples:|Options:)|#\s*shellcheck\s+disable",
            re.M | re.I,
        ),
        # 14. test (Testing & Assertions)
        # shunit2 and bats (docs/test_rule_contract.md, "Shell framework forms"). Most of these words mean the framework
        # only in a file that shows it, so `shell_test_framework` (detector.py) drops the rest; it reads the named groups.
        "test": re.compile(
            # `testX() {` / `setup() {` / `function setUp {`: a test or fixture declaration
            r"^[ \t]*(?:function[ \t]+(?P<fdecl>(?:test[\w:.-]{0,200}|setUp|tearDown|oneTimeSetUp|oneTimeTearDown|setup|teardown|setup_file|teardown_file))(?![\w:.=-])"
            r"|(?P<decl>(?:test[\w:.-]{0,200}|setUp|tearDown|oneTimeSetUp|oneTimeTearDown|setup|teardown|setup_file|teardown_file))(?=[ \t]{0,20}\([ \t]{0,20}\)))"
            # `. ./shunit2` / `source "${TH_SHUNIT}"`: the source command that brings the framework in
            r"|(?:^|(?<=[;&|{]))[ \t]*(?P<source>\.|source)(?=[ \t]+[^\s;&|]{0,200}?(?:shunit|SHUNIT|shUnit))"
            # bats / shunit2 words, only as a command
            r"|(?:^|(?<=[;&|({)!])|(?<=\bif)|(?<=\bdo)|(?<=\bthen)|(?<=\belse)|(?<=\bwhile))[ \t]*"
            r"(?P<cmd>fail|startSkipping|endSkipping|suite_addTest|run|load|skip|bats_\w{1,100}|(?:assert|refute)(?:_\w{1,100})?)"
            r"(?![\w:.=/-])(?![ \t]*\()"
            # assertion names no ordinary identifier matches, and the framework named
            r"|\b(?P<word>assert(?:Not)?(?:Equals|Same|Contains|Null)|assertTrue|assertFalse|failNot(?:Equals|Same|Found)"
            r"|fail(?:Same|Found)|assert_?eq|assert_?match|bats|shunit2)\b"
            # bats' declaration
            r"|^[ \t]*@test[ \t]"
            # #12170: ShellSpec's block words take a quoted title, `Mock name` stands alone on its line
            r"|^[ \t]*(?:Describe|Context|ExampleGroup|It|Specify|Example)[ \t]+['\"]|^[ \t]*Mock[ \t]+[\w.-]{1,60}[ \t]*$",
            re.M,
        ),
        "_scope_filters": {
            "test": "outside_literals+shell_test_framework",
            "test_skip": "outside_literals+shell_test_framework",
        },
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # QUADRATIC BLOWUP + NESTING FIX: the process-substitution clauses'
        # flat `[^)]*` were unbounded and unanchored -- O(n^2) on a long run
        # of unclosed `<(`/`>(` (confirmed ~4x slowdown per input-size
        # doubling). Upgraded to the one-level-nesting form so a realistic
        # nested process substitution (e.g. `diff <(sort <(cat a)) <(sort b)`)
        # is captured in full instead of truncating at the inner `)`.
        "concurrency": re.compile(
            r"&[ \t]*$|\b(wait(?:\s+-n)?|coproc|nohup|parallel|jobs|fg|bg|disown|xargs\s+-P)\b|&\s*\|\||<\((?:[^()]|\([^()]*\))*\)|>\((?:[^()]|\([^()]*\))*\)",
            re.M,
        ),
        # 16. ui_framework (UI / View Components)
        # Terminal UI builders and ANSI sequences.
        "ui_framework": re.compile(
            r"\b(dialog|whiptail|zenity|kdialog|notify-send|tput|gum|tmux)\b|\\033\[[0-9;]+m|\\e\[[0-9;]+m"
        ),
        # 17. closures
        "closures": None,  # Shell lacks native anonymous lambdas.
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract corollary 3: an environment variable is global state
            # in its variable form -- a read `$NAME` / `${NAME` or a top-level
            # assignment `NAME=` / `export NAME=` -- never as a bare word: `TERM`
            # in `trap : TERM` is a signal name, `PATH` in a log string is prose.
            r"\$\{?(?:PATH|HOME|USER|SHELL|EDITOR|PWD|OLDPWD|TERM|LANG|OSTYPE|MACHTYPE|UID|EUID|GROUPS)\b"
            r"|^[ \t]*(?:export[ \t]+)?(?:PATH|HOME|USER|SHELL|EDITOR|PWD|OLDPWD|TERM|LANG|OSTYPE|MACHTYPE|UID|EUID|GROUPS)=",
            re.M,
        ),
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions (Iterators / Comprehensions)
        # Brace expansions acting as inline loops.
        "comprehensions": re.compile(r"\{[0-9]+(?:\.\.|,)[0-9]+(?:\.\.[0-9]+)?\}|\{[a-zA-Z]\.\.[a-zA-Z]\}"),
        # 22. scientific (Numerical / Compute Libraries)
        "scientific": re.compile(r"\b(bc|awk|dc|expr|jq|RANDOM|SRANDOM)\b|\$\(\("),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Sub-languages and indirect expansion -- the code whose behaviour is
        # decided at runtime by a name, not written in the file. (ReDoS Shielded)
        # VOCABULARY LEAK FIX (#2722): two alternatives counted ordinary shell
        # as dynamism. (a) `\$\{!?...\}` made the indirection marker OPTIONAL,
        # so plain `${var}` matched -- 4,117 of the crucible's 4,863 shell hits
        # (85%) were variable expansions, while `${!var}` itself never occurs.
        # (b) `$(...)` and backticks counted every command substitution, one per
        # 33 lines of real shell: running a program yields data, not code, and no
        # other language's rule counts invocation (python's does not fire on
        # `subprocess.run`). Both dropped. `eval` is now unanchored -- the old
        # `\beval\s+\$` missed `eval "$cmd"` -- and namerefs plus `source`/`.`
        # of a computed path are added, which is what dynamic dispatch in shell
        # actually looks like. Since #2719 this count IS the file's dynamism,
        # read by documentation risk and cognitive load, so the leak was
        # structural rather than cosmetic.
        "reflection_metaprogramming": re.compile(
            r"\beval\b"
            r"|\$\{![a-zA-Z0-9_]+\}"
            # a nameref in any flag cluster (`-n`, `-nx`, `-rn`: #9475); the flag word is read once (#3641)
            r"|\b(?:declare|typeset|local)[ \t]+-(?=[a-zA-Z]*n)[a-zA-Z]*+\b"
            r"|(?:^|[ \t;|&])(?:source\b|\.(?=[ \t]))[ \t]+[\"']?\$"
            # #12170: introspection of functions, variables and the call stack
            r"|\b(?:declare|typeset)[ \t]+-[a-zA-Z]{0,4}[fFp]\b|\bcompgen[ \t]+-[Aabckv]\b|\btype[ \t]+-t\b"
            + r"|"
            + _CMDPOS
            + r"caller(?=[ \t]*(?:\d|\$|[;)\n]|\Z))"
            r"|\b(?:awk|sed|perl|python[23]?|ruby)\s+['\"][^'\"]{0,500}",
            re.M,
        ),
        # 24. import (Dependency Inclusions)
        # #2875 contract C5: command position only -- a lone `.` after a plain space is a
        # path argument (`find -s . -mindepth`, `--init-path . name`), not the source builtin.
        "import": re.compile(_SOURCE_CMD + r"[^\s;]+", re.M),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (SHELL) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, this regex was anchored to the start of the
            # line `^[ \t]*`. This blinded the import policy gate to dynamic or conditional shell
            # execution. Shell scripts frequently source environment files inside `if`
            # blocks (e.g., `if [ -f .env ]; then source .env; fi`) or after logical
            # operators (e.g., `test -f lib.sh && . lib.sh`). The anchored regex missed
            # these entirely.
            #
            # THE FIX: The `^` anchor has been replaced with a Shell Statement Boundary:
            # `(?:^|[ \t;|&])`. This allows the engine to recognize a `source` or `.`
            # command immediately following a pipe `|`, a background task `&`, a logic
            # gate `&&`, a command separator `;`, or standard whitespace, without
            # triggering false positives on prose in echo statements.
            #
            # [ THE DOT-OPERATOR WORD BOUNDARY TRAP ]
            # We CANNOT use a standard `\b` word boundary for the entire group because
            # the dot operator (`.`) is a non-word character. `\b\.` will fail.
            # Therefore, we explicitly branch: `source` gets a word boundary `\b`,
            # and `.` gets a positive lookahead for whitespace `(?=[ \t])`.
            # =====================================================================
            _SOURCE_CMD + r"['\"]?"  # #2875 C5
            # #3641: `$(dirname "$0")/x.sh` -- a substitution holding spaces and quotes, then a literal path
            r"((?:\$\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,200}\)){0,200}\)){0,200}\)|`[^`\n]{0,200}`)"
            r"['\"]?/[^'\"\s;`]+"
            r"|\$[^'\"\s;]*(?:['\"][^'\"\s;]+)?|[^'\"\s;]+)['\"]?",  # #3798 `"$OSH"/tools/x.sh` keeps its literal tail
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 colon-optional `Copyright` counted every notice (131 of 256 crucible files)
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # QUADRATIC BLOWUP FIX: the trailing `[^\]]*` was unbounded and
        # unanchored -- O(n^2) on a long run of unclosed `#[SPEC-...` tags
        # (confirmed ~4x slowdown per input-size doubling). Bounded to
        # {0,300}; real spec/audit tags don't get remotely that long.
        "spec_exposure": re.compile(r"#\s*\[(?:\s*SPEC\s*-\s*\d+|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # Legacy CGI shell environments.
        "ssr_boundaries": re.compile(
            r'\b(?:CONTENT_TYPE|QUERY_STRING|HTTP_USER_AGENT)\b|echo\s+"Content-type:\s*text/(?:html|plain|json)'
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # Named pipes and OS signal handlers.
        "events": re.compile(
            r"\b(mkfifo|mknod|inotifywait|inotifywatch|fswatch|tail\s+-f|kill\s+-(?:SIG)?(?:USR1|USR2|HUP|TERM))\b"
            # #12170: publishing to a bus or broker through its command-line client
            r"|(?m:"
            + _CMDPOS
            + r")(?:mosquitto_pub|dbus-send|nats[ \t]+pub|amqp-publish|kafka-console-producer(?:\.sh)?|gdbus[ \t]+emit"
            r"|aws[ \t]+(?:sns[ \t]+publish|events[ \t]+put-events|sqs[ \t]+send-message)|rabbitmqadmin[ \t]+publish"
            r"|gcloud[ \t]+pubsub[ \t]+topics[ \t]+publish|redis-cli\b[^\n;|]{0,200}[ \t](?:PUBLISH|publish))" + _ENDW
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        # #12132: `command -v git` looks a program up on PATH and `${1:-x}` defaults an argument; nothing registers or injects
        # a dependency. Both are `safety`'s. Stated absence.
        "dependency_injection": None,
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(r"^[ \t]*(?:alias|shopt)\b", re.M),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": None,  # #12095: `local -n` / `${!x}` refer to a variable by name; shell has no addresses. Stated absence.
        # 36. memory_alloc
        "memory_alloc": None,
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(?:logger|syslog|log_info|log_err|log_warn|log_debug|systemd-cat)\b|>\s*/dev/(?:stderr|console)"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #9338: `read` is input, not a print; an echo piped on, redirected to a file or captured in `$(...)` is data flow.
        # #12170: `printf -v` writes a variable; `cat <<EOF >&2` prints its here-document on the diagnostic stream.
        "debug_prints": re.compile(
            _CMDPOS_NO_CAPTURE
            + r"(?:(?:echo|printf|print)"
            + _ENDW
            + r"(?![ \t]+-v[ \t])"
            + _NOT_DATA_FLOW
            + r"|cat[ \t]+(?:>&2[ \t]*<<(?!<)|<<-?[ \t]*['\"\\]?\w{1,64}['\"]?[ \t]*(?:1)?>&2))",
            re.M,
        ),
        # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": None,
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #9338: a process exit only -- `return N` is an error return, `kill` signals another process (high_risk_execution's).
        # #12170: `kill ... $$` signals this shell itself.
        "panics_and_aborts": re.compile(
            _CMDPOS + r"kill[ \t]+(?:-[^\s]{1,12}[ \t]+){0,2}\"?\$(?:\$|\{?BASHPID\b)", re.M
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #12170: `sleep() {` declares a function
        "thread_sleeps": re.compile(r"\b(?:u?sleep\b(?![ \t]*\([ \t]*\))|read\s+-[a-zA-Z]{0,6}t\b)"),
        # 43. bitwise_ops (Bitwise Operations)
        # #9338: shift, and, or, xor, complement in arithmetic only -- `$(( ))`, `(( ))` and `let`; not `&&`, `||`, a pipe, a heredoc or `&`.
        "bitwise_ops": re.compile(
            r"\(\((?:(?!\)\))[^\n]){0,200}?(?:<<|>>|\^|~|(?<!&)&(?!&)|(?<!\|)\|(?!\|))"
            + r"|\blet[ \t]+[^\n;]{0,200}?(?:<<|>>|\^|~|(?<!&)&(?!&)|(?<!\|)\|(?!\|))"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(r"\b(flock|mkdir|mkfifo|lockfile|sem)\b"),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            # `readonly X`, or `local` / `declare` / `typeset` with an `r` flag. Not `-f` (locks a function, C2) or
            # `-p` (prints). Flag words are bounded, and the letters before the `r` exclude it, so no run backtracks.
            r"(?:^|[;&|]|\$\()[ \t]*(?:readonly[ \t]+(?:-[aA]{1,2}[ \t]+){0,3}[A-Za-z_]"
            r"|(?:local|declare|typeset)[ \t]+(?:-[a-eg-oqr-zA-EG-Z]+[ \t]+){0,3}"
            r"-[a-eg-oqs-zA-EG-Z]*r[a-eg-oqr-zA-EG-Z]*[ \t]+(?:-[a-eg-oqr-zA-EG-Z]+[ \t]+){0,3}[^ \t\n;&|#<>()-])",
            re.M,
        ),  # #2772 C3: command position only -- readonly='readonly' inside echo'd HTML strings is prose
        # 46. cleanup (Resource Cleanup / Teardown)
        # QUADRATIC BLOWUP FIX: same class of bug as `safety`'s trap clause
        # above -- the unbounded `.*` before the required `EXIT` literal was
        # unanchored, O(n^2) on a long run of `trap ` occurrences that never
        # resolve to EXIT (confirmed ~4x slowdown per input-size doubling).
        # Bounded to {0,300}, matching the fix already applied to `safety`.
        "cleanup": re.compile(
            # `(?=[a-zA-Z]*f)[a-zA-Z]*+`: the flag word holds an `f`, read once (#3641)
            r"\brm[ \t]+-(?=[a-zA-Z]*f)[a-zA-Z]*+[ \t]+(?!/(?:[^A-Za-z]|$))\S|\btrap[ \t]+[^\n]{0,300}\bEXIT\b|\bunset\b(?![ \t]+(?:-v[ \t]+)?['\"]?\w{1,64}\[)"
            # #12170: other removals and releases: a directory, a file, a mount, an IPC object, a descriptor
            r"|(?m:" + _CMDPOS + r")(?:rmdir|unlink|umount|ipcrm)(?=[ \t])"
            r"|(?<=[ \t}\d])[<>]&-"
        ),  # #2888 C2: exit terminates (panics_and_aborts owns it); rm flags-with-f on a non-root target destroys external state (#2843; rm -rf / stays high_risk\'s)
        # 47. encapsulation (Private Scope: private/static/_name)
        # Physical Reality: local variables represent internal state scope.
        # #2766: contract-level absence. `local`/`typeset`/`declare` scope variables
        # inside functions -- scope is not API visibility; shell has no per-name
        # non-public marker.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        # #12201: a registration to receive -- a trap with a handler, a zsh hook, a key bound to a command, a watcher or
        # subscriber command. `read` takes input. `trap - SIG`, `trap '' SIG` and `trap -p` register nothing.
        "listeners": re.compile(
            r"(?m:" + _CMDPOS + r")(?:trap[ \t]+(?:--[ \t]+)?"
            r"(?:'[^']{1,600}'|\"(?:[^\"\\]|\\.){1,600}\"|\$'[^'\n]{1,200}'|[A-Za-z_$\\][\w${}:./-]{0,80})"
            r"[ \t]+(?:(?:SIG)?[A-Z][A-Z0-9]{1,11}\b|[0-9]{1,2}\b|[\"']?\$)"
            r"|add-zsh-hook(?![ \t]+-)"
            r"|bind[ \t]+(?:-m[ \t]+[\w-]{1,30}[ \t]+)?-x(?=[ \t]))"
            r"|\b(?:zshexit|precmd|preexec|chpwd|periodic)_functions\+=\("
            # a watcher, a bus monitor, a broker subscriber, a listening socket
            r"|(?<!command -v )(?<![\w./=-])(?:inotifywait|fswatch|mosquitto_sub|dbus-monitor|kafka-console-consumer(?:\.sh)?"
            r"|nats[ \t]+sub(?:scribe)?|(?:gdbus|busctl|udevadm)[ \t]+monitor|n(?:c|cat)[ \t]+-[a-zA-Z]{0,8}l[a-zA-Z]{0,8}"
            r"|redis-cli\b[^\n;|]{0,200}[ \t](?:P?SUBSCRIBE|p?subscribe))" + _ENDW
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BOUNDARY FIX: `#\s*SKIP` starts with `#` (non-word), so it could
        # never satisfy the shared leading `\b` -- real comment markers are
        # always preceded by whitespace or line start (also non-word), so a
        # `# SKIP: ...` comment never matched at all. Pulled out of the
        # group with the leading `\b` dropped (the `#` is self-delimiting).
        # #11121: shunit2's `startSkipping` and bats' `skip` are the framework's own skip commands. Both are ordinary words, so they
        # count only in a file that shows the framework (`shell_test_framework`, the same gate as the `test` rule); the other arms
        # are not gated by file, only by the filter's heredoc rule.
        "test_skip": re.compile(
            r"\b(?:test\.skip|bats_skip)\b|#\s*SKIP\b"
            r"|(?:^|(?<=[;&|({)!])|(?<=\bif)|(?<=\bdo)|(?<=\bthen)|(?<=\belse)|(?<=\bwhile))[ \t]*"
            r"(?P<cmd>startSkipping|skip)(?![\w:.=/-])(?![ \t]*\()",
            re.M,
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Shell Specifics) ---
        # auth_middleware (#3004): identity and credential commands in command
        # position. `sudo` is deliberately NOT here -- high_risk_execution has
        # owned it since before this key existed, and one construct keeps one
        # owner. kinit/kdestroy obtain and drop Kerberos credentials,
        # passwd/chpasswd rotate one, `su -`/runuser switch identity.
        # `(?:^|[|&;])[ \t]*`: was `[ \t]*` twice after the separator, quadratic (#3641)
        "auth_middleware": re.compile(
            r"(?:^|[|&;])[ \t]*(?:kinit|kdestroy|chpasswd|runuser)\b"
            r"|(?:^|[|&;])[ \t]*passwd[ \t]"
            r"|(?:^|[|&;])[ \t]*su[ \t]+-",
            re.M,
        ),
        # #2898: sed/awk removed -- general text processors, not format codecs
        # (sed alone was 529 crucible hits); jq/yq/xmlstarlet parse a format.
        "serialization_parsing": re.compile(r"\b(jq|yq|xmlstarlet)\b"),
        "regex_execution": re.compile(r"\b(grep|egrep|sed|awk)\b|=~"),
        # BOUNDARY FIX: the trailing `\s+` before the shared closing `\b`
        # required a word char to immediately follow the whitespace --
        # never true for how `date`/`sleep` are actually invoked (almost
        # always followed by a `-flag` or `+FORMAT`, both non-word). The
        # single most common real-world form of `date` (`date +%Y-%m-%d`)
        # never matched at all. The `\s+` was redundant anyway -- `\b`
        # alone already prevents partial-word matches like "update".
        # #9338: a clock or calendar read at command position, or a clock variable; `sleep` is thread_sleeps', not time.
        "time_date_logic": re.compile(
            _CMDPOS + r"(?:date|time|hwclock|uptime|cal)" + _ENDW + r"|\$\{?(?:EPOCHSECONDS|EPOCHREALTIME|SECONDS)\b",
            re.M,
        ),
        "ipc_rpc_bridges": re.compile(r"\b(curl|wget|nc|netcat|ssh|scp|xargs|socat)\b"),
        # system_config_mutation (#12598): persistent host and service settings, in command position. start, stop,
        # restart and status change no configuration; a bare `sysctl key` reads.
        "system_config_mutation": re.compile(
            _CMDPOS
            + r"(?:sysctl(?:[ \t]+-[A-Za-z-]+){0,4}?[ \t]+(?:-w|-p|-f|--write|--load|--system|[\w./]{1,80}(?==))"
            r"|systemctl(?:[ \t]+--?[\w=.-]+){0,4}[ \t]+(?:enable|disable|reenable|mask|unmask|set-default|set-property|preset(?:-all)?|edit|revert|add-wants|add-requires|link)"
            r"|update-rc\.d(?![ \t]+-n\b)(?=[ \t])"
            r"|chkconfig(?=[^\n;&|]{0,200}?(?:--add|--del|[ \t](?:on|off|reset)\b))"
            r"|update-alternatives(?=[^\n;&|]{0,200}?--(?:install|set|remove|remove-all|auto|config)\b)"
            r"|(?:hostnamectl|timedatectl|localectl)(?:[ \t]+--?[\w=.-]+){0,3}[ \t]+set-[a-z0-9-]+"
            r"|defaults(?:[ \t]+-[A-Za-z]+){0,2}[ \t]+(?:write|delete|rename|import)"
            r"|firewall-cmd(?=[^\n;&|]{0,200}?--permanent\b)(?=[^\n;&|]{0,200}?--(?:add|remove|set|new|delete|change)-))"
            + r"(?![\w-])",
            re.M,
        ),
    },
}
