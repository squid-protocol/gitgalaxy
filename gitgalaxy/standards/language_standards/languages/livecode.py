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

from .._shared_patterns import (
    CALLS_OUT_COMMAND_POSITION,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)

# #7207: a LiveCode variable by convention (local `t`, param `p`, script-local `s`, global `g` + a capital; case-sensitive
# inside the case-insensitive rule), and a comparison (`<>=`, `contains`, `is not empty`, `is 3`).
_LC_VAR = r"(?-i:[tpsg][A-Z]\w{0,60})"
_LC_COMPARE = (
    r"(?:[<>=]|[ \t]contains[ \t]|[ \t]is[ \t]+(?:not[ \t]+)?(?:empty|true|false|\d+|\"[^\"\n]{0,100}\"|"
    + _LC_VAR
    + r")\b)"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "LiveCode 9.6 / 10.0 (Current Stable/DP)",
        "last_updated": "2026-02-19",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Includes modern server scripts, builder files, binary stacks, and legacy Revolution stacks.
    "extensions": [".lc", ".livecodescript", ".lcb", ".livecode", ".stack", ".rev"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: LiveCode environments rarely use extensionless execution scripts.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions to anchor the LiveCode server/builder environment.
    "discriminators": [".lc", ".livecode", ".lcb", ".livecodescript"],
    # #5624: `.rev` is also the extension of one-line ASCII build counters (DOOM-FX `bank00.a.rev`: `116`), so
    # it is LiveCode only on content: a handler header (`on mouseUp`, `function f`, `command c`, `getProp`,
    # `setProp`), a `script "..."` property or the `REVO` stack signature. The discriminator is scoped to
    # `.rev` (`internal_discriminator_extensions`): the other LiveCode extensions stay uncontested Tier 1.
    "extensions_needing_discriminator": [".rev"],
    "internal_discriminator_extensions": [".rev"],
    # #3641: the name, gap and argument runs are possessive (longest is always the one that can succeed): linear, same
    # matches
    "internal_discriminator": re.compile(
        r"(?m)^[ \t]*(?:private[ \t]+)?(?:on|function|command|getprop|setprop)[ \t]+[A-Za-z_]\w{0,63}+[ \t]*+"
        r"(?:\([^)\n]{0,200}\)|[\w, \t]{0,200}+)?[ \t]*+$"
        r"|^[ \t]*script[ \t]+\"|^REVO\d",
        re.M | re.I,
    ),
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for LiveCode Server environments.
    "shebangs": ["livecode-server"],
    # UPGRADED: Maps to Family 1d (multi_style_live)
    # Rationale: Accepts '--', '//', '#', and '/* */' to support both its legacy HyperTalk roots and modern C-style syntax.
    "lexical_family": "multi_style_live",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). LiveCode (xTalk) handler names
    # are case-insensitive. Measured: four crucible handlers read as uncalled although called in
    # another case, e.g. engine_builder's `engineBuilderBuildiOS` for `engineBuilderBuildIOS`. TOP
    # LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_COMMAND_POSITION,
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "on",
                "end",
                "then",
                "else",
                "repeat",
                "into",
                "exit",
                "pass",
                "local",
                "global",
                # #3359 (contract C2): keywords and special forms, never calls
                "private",
                "public",
                "command",
                "variable",
                "case",
                "break",
                "module",
                "handler",
                "default",
                "constant",
                "unsafe",
                "use",
                "next",
                "begin",
                "returns",
                "syntax",
                "foreign",
                "script",
                "the",
                "there",
                "not",
                "library",
                "widget",
                "metadata",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes English-like loops and try-catch.
        "branch": re.compile(
            r"\b((?<!end )if|else|(?<!end )switch|case|default|(?<!end )(?<!next )(?<!exit )repeat)\b",
            re.I,
        ),
        "short_circuit": re.compile(r"\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments). Captures parameters in handlers (on, command, function).
        # BUG FIX (livecode tri-comparison manual verification, 2026-08-28): this
        # `^`-anchored per-line pattern was compiled `re.I` only -- missing the
        # `re.M` its structurally-identical `func_start` sibling below has -- so
        # `^` only ever matched the very start of the file. Result: at most one
        # args match per file (only when line 1 is a handler header), and ZERO
        # across the entire language-crucible/data/livecode corpus (99 files, 781
        # real handlers). Same one-flag omission class as any `^`-anchored
        # signal rule; the pattern itself was already correct on a single line.
        #
        # #2409: second alternative for LiveCode Builder `.lcb` handlers, whose
        # param list IS parenthesized and typed (`handler Foo(in x as String,
        # out y as Integer)`) -- captures the parenthesized body; the generic
        # per-function derivation then counts the comma-separated `in`/`out`/
        # `inout` clauses. Single-physical-line only (a `\`-continued multi-line
        # header still counts group 1 as whatever fit before the break) --
        # matches how LiveCode Script's own branch already behaves for a
        # continued line, and good enough for a proxy metric.
        # #3641: the argument capture walks blank-run + character tokens (a blank never ends it), so the end check is
        # not rescanned per character: linear, same matches
        "args": re.compile(
            r"^[ \t]*(?:"
            r"(?:private[ \t]+|public[ \t]+)?(?:on|command|function|getprop|setprop)[ \t]+[a-zA-Z0-9_-]+[ \t]+((?:(?!--|//|#|/\*)[^ \t\r\n])(?:(?![ \t]*+(?:--|//|#|/\*))[ \t]*+[^ \t\r\n])*+)(?=[ \t]*(?:--|//|#|/\*|\r|\n|$))"
            r"|"
            r"(?:public[ \t]+|private[ \t]+)?handler[ \t]+(?!type[ \t])[a-zA-Z_][a-zA-Z0-9_]*[ \t]*\(([^)\r\n]+)\)"
            r")",
            re.I | re.M,
        ),
        # 3. structural_boundaries (Structural Keywords). Structural boundaries and state transformation verbs.
        # BUG FIX (#593): "constant" used to be listed here too, duplicating
        # immutability_locks and violating this key's own documented EXCLUDES
        # rule (immutability keywords belong in immutability_locks, not here).
        "structural_boundaries": re.compile(
            r"\b(next\s+repeat|exit\s+repeat|put|get|set|go|send|dispatch|pass|return|add|subtract|multiply|divide|visual\s+effect|play|sort|find|replace|then|while|until|times)\b",
            re.I,
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic blocks (handlers).
        # Two dialects, one rule (#2409):
        #   * LiveCode Script (`.livecodescript`/`.lc`) -- `[public|private]
        #     on|command|function|getprop|setprop <name>` with an
        #     *unparenthesized* arg list, so the name is followed by
        #     whitespace/EOL/comment, never `(` (the `("function TargetFunc()",
        #     None)` invalid case in test_livecode.py stays invalid). Name in group 1.
        #   * LiveCode Builder (`.lcb`) -- `[public|private] handler <name>(...)`
        #     with a *parenthesized*, typed param list, or a `\` line
        #     continuation before the params. Name in group 2. The optional
        #     `(?:public|private)` prefix followed directly by `handler` (never
        #     `foreign`) means every `foreign handler` / `public foreign handler`
        #     FFI *binding declaration* -- C-prototype shaped, `binds to
        #     "<builtin>"`, no `... end handler` body -- is excluded by
        #     construction (parallel to a C header prototype not being a
        #     definition; decided in #2409). detector.py's Mode D naming goes
        #     through `_extract_semantic_name`, not these groups, so the
        #     two-group shape only affects the raw `struct_func_start` count.
        "func_start": re.compile(
            r"^[ \t]*(?:"
            r"(?:private[ \t]+|public[ \t]+)?(?:on|command|function|getprop|setprop)[ \t]+([a-zA-Z0-9_-]+)(?=[ \t\r\n]|--|//|#|/\*|$)"
            r"|"
            r"(?:public[ \t]+|private[ \t]+)?handler[ \t]+(?!type[ \t])([a-zA-Z_][a-zA-Z0-9_]*)[ \t]*(?=\(|\\[ \t]*(?:\r?\n|$))"
            r")",
            re.I | re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines structural entities (Stacks, Behaviors, Widgets).
        # BUG FIX (#593, Rule 11 nested-delimiter/coverage class): the name
        # class `["\'a-zA-Z_]\w*` stopped at the first non-word char, so it
        # could never consume dotted reverse-DNS module names -- LiveCode
        # Builder's real, dominant declaration form (`module
        # com.livecode.string`, confirmed against the language-crucible
        # corpus). The lookahead then required whitespace/EOL immediately
        # after that partial match, which a `.` never satisfies, so the
        # whole match failed outright. Widened to allow up to 10 dotted
        # segments (numerically bounded per Rule 5) and dropped the
        # never-functional leading quote-char option (a quote immediately
        # after would break the same lookahead, so it never actually
        # matched anything either).
        #
        # BUG FIX (livecode tri-comparison manual verification, 2026-08-28):
        # added a real quoted-name alternative as its OWN capture branch
        # (`"([^"\r\n]{1,200})"`), distinct from the broken char-class option
        # removed above. A LiveCode Script stack/behavior script exported to a
        # `.livecodescript` file opens with `script "Name"` (quoted, one per
        # file) -- the dominant declaration form for the Script half of the
        # corpus, ~63 files -- and the bareword-only capture matched NONE of
        # them (struct_class_start was 33, all from `.lcb` `module com.x.y`
        # bareword decls, 0 from `.livecodescript`). Two capture groups now;
        # `_resolve_class_start_match` in detector.py already handles the
        # group-1-or-group-2 alternation shape (same as fortran/lua/abap).
        "class_start": re.compile(
            r"^[ \t]*(?:script|behavior|widget|module|library)[ \t]+"
            r"(?:\"([^\"\r\n]{1,200})\"|([a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*){0,10}))"
            r"(?=[ \t]*(?:--|//|#|/\*|\r?$))",
            re.I | re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards). Defensive programming and screen/message locking.
        # C2: throw raises, not handles. (batch4's livecode throw safety+branch pair retires.)
        "safety": re.compile(
            r"\b(try|catch|finally|lock\s+screen|lock\s+messages|lock\s+errordialogs|assert|strict\s+compilation|is\s+a|is\s+strictly)\b"
            # #12170: a check of the last command's status, and the socket watchdog
            r"|(?<!end )\bif[ \t][^\n]{0,120}?(?:\bthe[ \t]+result[ \t]+(?:is|contains|begins)\b|\bthe[ \t]+result[ \t]*(?:<>|=|\u2260)|\bsysError[ \t]*\()"
            r"|\bset[ \t]+(?:the[ \t]+)?socketTimeoutInterval[ \t]+to\b",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: disabled messages, screen locks, raw do)
        # BUG FIX (#593, Rule 9/10-class trailing-boundary bug): the "do"
        # alternative's own negative lookahead exists specifically to
        # target "do" followed by a NON-identifier (a raw string/
        # expression -- the actual dynamic-eval bypass), yet the shared
        # trailing `\b` on the outer group required a WORD character
        # right after the consumed whitespace. Since the realistic target
        # of this alternative is almost always a quote or paren (both
        # non-word), that trailing boundary could essentially never be
        # satisfied for the alternative's own intended match --
        # `do "put 1 into x"` and `do (tExpr)` both silently never
        # matched. Pulled "do\s+(?!...)" out of the group (the lookahead
        # already fully delimits it; no trailing \b needed).
        # BUG FIX (#2675): dropped the `global\s+` alternative -- it's a scope
        # declaration, not a safety bypass, and `globals` already owns it
        # exclusively (`\b(global\s+|the\s+global|...)\b`). The corpus's
        # probe_globals plants two `global` declarations in a.lc that this
        # rule was double-counting, the entire +2 over the planted value.
        "safety_bypasses": re.compile(
            r"\b(disable\s+messages|unlock\s+(?:screen|messages)|lock\s+error\s?dialogs?)\b|\bdo\s+(?![a-zA-Z_]\w*\b)"
            # #12170: a handler that swallows the error, certificate checks off, undeclared variables allowed
            r"|\bcatch\b(?:[ \t]{1,8}\w{1,60})?[ \t]{0,8}\r?\n\s{0,200}(?:end[ \t]+try|finally)\b|\blibURLSetSSLVerification[ \t(]+false\b"
            r"|\bset[ \t]+(?:the[ \t]+)?explicitVariables[ \t]+to[ \t]+false\b",
            re.I,
        ),
        # 8. danger: High-Risk Execution. Process killers and blocking UI alerts in execution flow.
        # #2878 contract C5: answer/ask are dialogs; C4 `delete file|folder|url` is a single
        # resource (cleanup's question, #2843); shell( runs a command (C1b).
        "high_risk_execution": re.compile(
            r"\b(?:do(?!\s+(?:AppleScript|VBScript))|quit|exit\s+to\s+top)\b|\bshell\s*\("
            # #12170: C1: `value(` evaluates text, `launch` / `open process` start a program, `kill process` ends one, and
            # `set the script of` rewrites code
            r"|\bvalue[ \t]*\(|^[ \t]*launch[ \t]+(?!url\b)[^\s,)=]|\bopen[ \t]+(?:elevated[ \t]+)?process\b"
            r"|\bkill[ \t]+(?:[\w\"]{1,40}[ \t]+)?process\b|\bset[ \t]+the[ \t]+script[ \t]+of\b"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|^[ \t]*(?:[^\n\"]{0,80}?\b(?:then|else)[ \t]+)?revDeleteFolder[ \t]+[^\s,)]",
            re.I | re.M,
        ),
        # 9. io: I/O & Network Boundaries. Disk, Network, and URL fetching.
        # BUG FIX (#593): "post" used `[^ \t\n]+?` to span the payload
        # expression before "to url", which excludes spaces -- so any
        # realistic multi-word payload (`post "action=" & tAction to url
        # tURL`, string concatenation, function calls with args) never
        # matched; only a single bare token did. Widened to `[^\n]{1,300}?`
        # (bounded per Rule 5, still linear) so it spans the whole
        # single-line expression instead of stopping at the first space.
        # #3641: the `\s+` before the lazy span is possessive, plus one branch for `to url` right after the blank run
        # (the only match a shorter `\s+` adds): linear, same matches
        "io": re.compile(
            r"\b(open\s+(?:file|socket|process)|read\s+from|write\s+to|post(?:\s++[^\n]{1,300}?\s++to\s+url\b|\s(?=\s*?[^\S\n]\s)\s++to\s+url\b)|get\s+url|put\s+url|load\s+url)\b"
            # #12170: a write to a file, process or socket, a URL container written, a directory listed, a database addressed
            r"|\bwrite[ \t]+[^\n]{1,300}?[ \t]to[ \t]+(?:file|process|socket|driver)\b|\bput[ \t]+[^\n]{1,300}?[ \t]into[ \t]+url\b"
            r"|(?<!\w)(?:files|folders)[ \t]*\(|\bthe[ \t]+(?:(?:detailed|long)[ \t]+)?(?:files|folders)\b"
            r"|\b(?:revOpenDatabase|revDataFromQuery|revQueryDatabase\w{0,8}|revExecuteSQL)\b",
            re.I,
        ),
        # 10. api (Public / Exported Surface). Exposed surface area (Any non-private handler).
        "api": re.compile(
            r"^[ \t]*(?:public[ \t]+)?(?!(?:private)[ \t]+)(?:on|command|function|getprop|setprop)[ \t]+[a-zA-Z0-9_-]+",
            re.I | re.M,
        ),
        # 11. flux: State Mutation. State mutation (The 'put into' core of xTalk).
        # BUG FIX (#593): the put/add/subtract source-expression matchers
        # used `[^ \t\n]+?`, which excludes spaces -- so the dominant real
        # form (`put the effective filename of this stack into tPath`,
        # `add the number of lines of tList to tTotal`, any multi-word
        # expression before the keyword) never matched; only a single bare
        # token before "into"/"to"/"from" did. Widened to `[^\n]{1,300}?`
        # (bounded per Rule 5, still linear) so it spans the whole
        # single-line expression.
        # #3641: each `\s+` before a lazy span is possessive, plus one branch for the keyword right after the blank run
        # (the only match a shorter `\s+` adds): linear, same matches
        "state_mutation": re.compile(
            r"\b(?:put(?:\s++[^\n]{1,300}?\s++(?:into|after|before)\b|\s(?=\s*?[^\S\n]\s)\s++(?:into|after|before)\b)|set\s+(?:the[ \t]+)?[a-zA-Z0-9_.]+\s+to|add(?:\s++[^\n]{1,300}?\s++to\b|\s(?=\s*?[^\S\n]\s)\s++to\b)|subtract(?:\s++[^\n]{1,300}?\s++from\b|\s(?=\s*?[^\S\n]\s)\s++from\b))\b"
            # #12170: the other in-place arithmetic, an object's property, a container sorted or edited in place, and an array
            # element or chunk removed from it (cleanup contract C5b)
            r"|\b(?:multiply|divide)[ \t]+[^\n]{1,200}?[ \t]by\b|\bset[ \t]+(?:the[ \t]+)?[\w.]{1,80}(?:\[[^\]\n]{0,80}\])?[ \t]+of[ \t]+[^\n]{1,200}?[ \t]to\b"
            r"|(?<![^\n])[ \t]*sort[ \t]+[^\s=,)][^\n]{0,200}|(?<![^\n])[ \t]*replace[ \t]+(?=[^\n]{1,200}?[ \t]with[ \t])[^\n]{1,400}?[ \t]in[ \t]"
            r"|\bdelete[ \t]+(?:variable|local|global)[ \t]+\w{1,80}\["
            r"|\bdelete[ \t]+(?:the[ \t]+)?(?:(?:first|last|any)[ \t]+)?(?:char(?:acter)?|item|line|word|token|byte)\b",
            re.I | re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code.
        # #7207: a statement's shape (a camelCase handler header, `end if`, `put <value> into <target>`,
        # `if <comparison> then`, `repeat with i = 1 to 3`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "on|command|function|put|get|set|if|repeat|try|end",
                marker=r"^[ \t]*(?:--|#|//)",
                extra=r"(?:(?<=on)|(?<=command)|(?<=function))[ \t]+(?:[a-z]+[A-Z]\w{0,60}|\w{0,60}_\w{0,60})(?:[ \t]+\w{1,40}(?:,[ \t]*\w{1,40}){0,8})?[ \t]*(?m:$)"
                r"|(?<=end)[ \t]+(?:if|repeat|try|switch|[a-z]+[A-Z]\w{0,60})[ \t]*(?m:$)"
                r"|(?<=try)[ \t]*(?m:$)"
                r"|(?<=put)[ \t]+(?:\"[^\"\n]{0,200}\"|-?\d+(?:\.\d+)?|empty|"
                + _LC_VAR
                + r")[ \t]+(?:into|before|after)[ \t]+[^\n]{1,100}(?m:$)"
                r"|(?<=get)[ \t]+(?:"
                + _LC_VAR
                + r"|(?:fld|field|btn|button|line|char|item|word)[ \t]+[\d\"][^\n]{0,100}"
                r"|url[ \t]+\"[^\n]{0,200}|the[ \t]+\w+[ \t]+of[ \t]+(?:fld|field|btn|button|card|stack|group|img|image)[ \t]+[^\n]{1,100})(?m:$)"
                r"|(?<=set)[ \t]+the[ \t]+\w+[ \t]+of[ \t]+[^\n]{1,100}?[ \t]+to[ \t]+(?:\"[^\n]{0,100}|true|false|\d+|"
                + _LC_VAR
                + r")[ \t]*(?m:$)"
                r"|(?<=if)[ \t]+[^\n]{0,150}?" + _LC_COMPARE + r"[^\n]{0,150}?[ \t]then\b"
                r"|(?<=repeat)[ \t]+(?:forever[ \t]*(?m:$)"
                r"|for[ \t]+each[ \t]+(?:line|item|char|word|token|element|key)[ \t]+"
                + _LC_VAR
                + r"[ \t]+in[ \t]+[^\n]{1,100}(?m:$)"
                r"|(?:\d+|" + _LC_VAR + r")[ \t]+times[ \t]*(?m:$)"
                r"|(?:until|while)[ \t]+[^\n]{0,100}?" + _LC_COMPARE + r")",
            ),
            re.I | re.M,
        ),
        # 13. doc: Structured Documentation. Structured documentation (/** or --@ tags).
        # BUG FIX (#593, Rule 9/10-class trailing-boundary bug): the
        # `Description|Purpose|Author|Summary` alternation had a trailing
        # `\b` placed immediately after the literal `:` it requires. `:`
        # is a non-word character, so that `\b` only fires if the very
        # next character is a word character -- but the near-universal
        # real form is "Author: John Doe" (colon then a space), which is
        # non-word on both sides of that position, so the boundary never
        # fired and the tag never matched. `:` is already self-delimiting
        # (same principle as Rule 10), so the trailing `\b` is dropped.
        #
        # BUG FIX (#2659): `Author:` is already exclusively captured by the
        # `ownership` rule. Including it in `doc`'s bare-tag alternation
        # caused a double-count on every header author line. Removed here,
        # following the established precedent in ada.py. Genuine structured
        # `@author` tags remain in `doc`.
        "doc": re.compile(
            r"^[ \t]*(?:--\||--@|/\*\*|//!).*(?:@param|@return|@author)|\b(?:Description|Purpose|Summary):",
            re.I | re.M,
        ),
        # 14. test: Testing & Assertions. Unit testing framework markers.
        "test": re.compile(
            r"\b(command\s+test[a-zA-Z0-9_]*|pass\s+test|fail\s+test|Levure|LcU|runTests)\b",
            re.I,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Message scheduling and non-blocking waits.
        # BUG FIX (#593): the "send X in Y seconds" target-message matcher
        # used `[^ \t\n]+?`, which excludes spaces -- so the dominant real
        # form (`send "myHandler" to me in 2 seconds`, any multi-word
        # message/target expression) never matched; only a single bare
        # token did. Widened to `[^\n]{1,300}?` (bounded per Rule 5, still
        # linear).
        "concurrency": re.compile(
            r"\b(send\s+[^\n]{1,300}?\s+in\s+[^\n]{1,300}?\s+(?:seconds|milliseconds|ticks)|wait\s+(?:for[ \t]+)?\d+\s+[^ \t\n]+?\s+with\s+messages|pendingMessages|cancel)\b"
            # #12170: `dispatch` runs its handler before the next line, so it is events' alone. A wait that lets messages run, and a
            # download that reports back by message
            r"|\bwait[ \t]+(?:until|while|for)[ \t]+[^\n]{1,200}?[ \t]with[ \t]+messages\b"
            r"|\bload[ \t]+(?:url[ \t]+)?[^\n]{1,300}?[ \t]with[ \t]+message\b|^[ \t]*libURLDownloadToFile\b",
            re.I | re.M,
        ),
        # 16. ui_framework: UI / View Components. HyperCard-descendant object hierarchy.
        "ui_framework": re.compile(
            r"\b(card|stack|background|bg|button|btn|field|fld|group|grp|graphic|grc|image|img|scrollbar|browser|data\s+grid|widget)\b",
            re.I,
        ),
        # 17. closures: Closures / Anonymous Functions. (LiveCode Script lacks native lambdas).
        "closures": None,
        # 18. globals: Global / Shared State. Global state and environmental bindings.
        # BUG FIX (#593, Rule 9): `$ENV` started with the symbolic `$`,
        # which can never satisfy the shared leading `\b` -- real usage is
        # always preceded by whitespace/line-start (non-word on both
        # sides of that position), so it never matched. Pulled out of the
        # group with only a trailing `\b` (the `$` is self-delimiting).
        "globals": re.compile(
            # #2858 contract corollary 1: `it` is the handler-local result variable
            # (60+ of 385 crucible hits were `return it` / `if it is empty`), not
            # global state; `the platform` / `the environment` are ambient reads.
            r"\bglobal[ \t]+[a-zA-Z_]|\bthe[ \t]+(?:globals?|environment|platform)\b|\$ENV\b",
            re.I,
        ),
        # 19. decorators: Decorators / Annotations. LCB attributes.
        "decorators": re.compile(r"^[ \t]*@(?:metadata|property|type|name|title)\b", re.M),
        # 20. generics: Generics / Type Parameters. (LCS is dynamically typed).
        "generics": None,
        # 21. comprehensions: Iterators / Comprehensions. Implicit list processing.
        # BUG FIX (#593): the `filter` target matcher used `[^ \t\n]+?`,
        # which excludes spaces -- so the common multi-word target form
        # (`filter lines of tData with "*.txt"`) never matched; only a
        # single bare token did. Widened to `[^\n]{1,300}?` (bounded per
        # Rule 5, still linear).
        # #3641: the `\s+` before the lazy span is possessive, plus one branch for `with` right after the blank run (the
        # only match a shorter `\s+` adds): linear, same matches
        "comprehensions": re.compile(
            r"\brepeat\s+for\s+each\s+(?:item|line|word|char|key|element)\b|\bfilter(?:\s++[^\n]{1,300}?\s++(?:with|without)\b|\s(?=\s*?[^\S\n]\s)\s++(?:with|without)\b)",
            re.I,
        ),
        # 22. scientific: Numerical / Compute Libraries. Native math commands.
        "scientific": re.compile(
            # #12170 (rulings 2026-12-28): the call form (`sin(x)`, `the sin of x`); abs, round, trunc, min and max are utilities,
            # sites in no language; a statistics call is one. `any` is a chunk word.
            r"\b(?:sqrt|exp|exp1|exp2|exp10|ln|ln1|log2|log10|sin|cos|tan|asin|acos|atan|atan2|random|average|avg|median|variance"
            r"|(?:population|sample)?(?:standardDeviation|stdDev|variance)|(?:arithmetic|geometric|harmonic)Mean|matrixMultiply|transpose)[ \t]*\("
            r"|\bthe[ \t]+(?:sqrt|exp|ln|log2|log10|sin|cos|tan|asin|acos|atan|random|average|median|variance|standardDeviation)[ \t]+of\b"
            r"|(?<![\w.\"$-])pi\b(?![\w.\"(-])",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Dynamic execution and path hijacking.
        # BUG FIX (#593, Rule 10): `value(` and `evaluate(` end on the
        # self-delimiting `(`, but the shared trailing `\b` required a
        # word character immediately after it -- so the dominant real
        # call shape (a quoted expression, e.g. `value("1+1")`) never
        # matched; only an unquoted bare-identifier argument
        # (`value(tExpr)`) did. Pulled both out of the group with the
        # trailing `\b` dropped. Same defect hit `do\s+`: the dominant
        # real form of dynamic script execution is `do "some script"`
        # (a quoted string), but the shared trailing `\b` required a
        # word character right after the consumed whitespace, which a
        # quote never satisfies -- only `do <bareIdentifier>` matched.
        # Pulled "do\s+" out too (already self-delimited by \s+).
        "reflection_metaprogramming": re.compile(
            r"\b(the\s+params|the\s+paramcount|frontscripts|backscripts|insert\s+script)\b|\bdo\s+|value\(|evaluate\("
            # #12170: a handler named by a variable, an object's script rewritten, its properties or the running context listed
            r"|\bdispatch[ \t]+(?:(?:function|command)[ \t]+)?" + _LC_VAR + r"\b(?=[ \t]+(?:to|with)\b|[ \t]*(?:\n|$))"
            r"|^[ \t]*(?:call|send)[ \t]+" + _LC_VAR + r"[ \t]+(?:of|to)\b|\bset[ \t]+the[ \t]+script[ \t]+of\b"
            r"|\bthe[ \t]+(?:custom)?(?:properties|keys|propertySets?)[ \t]+of[ \t]+(?:me\b|this\b|the[ \t]+target\b|(?:stack|card|cd|group|grp|field|fld|button|btn|image|img|graphic|grc|widget|player|scrollbar)\b)"
            r"|\bthe[ \t]+(?:customProperties|customKeys|customPropertySets?)[ \t]+of\b|\bthe[ \t]+(?:executionContexts|variableNames|localNames|globalNames|revAvailable\w{1,20})\b",
            re.I | re.M,
        ),
        # 24. import: Dependency Inclusions. Library and stack loading.
        # #2875 contract C3/C5: `module com.x` declares the file's OWN module and
        # `end module` closes it (35 of 83 crucible hits); the LCB import form is
        # `use com.livecode.foreign`. Every form in statement position.
        "import": re.compile(
            r"^[ \t]*(?:start[ \t]+using[ \t]+(?:stack|behavior)\b|use[ \t]+[A-Za-z_]\w*(?:\.\w+)+|(?:require|include)[ \t]+\S)",
            re.I | re.M,
        ),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:start[ \t]+using[ \t]+(?:stack[ \t]+|behavior[ \t]+)?|require[ \t]+|include[ \t]+|use[ \t]+)(?:['\"]([^'\"]+)['\"]|([^'\"\s]+))",  # #2875 C3: own module out, `use` in
            re.I | re.M,
        ),
        # 25. ownership: Authorship metadata in comments.
        # #2882 contract: C2 `Copyright:` out
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:--+|//+|#+|/\*+|\*+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]", re.I),
        # 31. ssr_boundaries: View Horizon. Server-side rendering.
        # BUG FIX: the whole alternation used to be wrapped in \b(...)\b.
        # \b requires a word/non-word transition; `<?lc`, `?>`, and every
        # `$_POST`-style superglobal START with a non-word character
        # (`<` or `$`), so the leading \b could never match once that
        # symbol was preceded by anything else non-word (e.g. a space or
        # line start) -- meaning none of those 6 alternatives (everything
        # except the plain-word "put header") ever actually matched.
        # Each alternative now carries only the boundary that makes
        # sense for its own shape.
        "ssr_boundaries": re.compile(
            r"<\?lc|\?>|\$_POST|\$_GET|\$_SERVER|\$_COOKIE|\$_SESSION|\bput\s+header\b",
            re.I,
        ),
        # 32. events: Pub/Sub Network. Signal handlers and event brokers.
        "events": re.compile(
            r"^[ \t]*on\s+(?:mouseUp|mouseDown|openCard|closeCard|preOpenCard|openStack|closeStack|resizeStack|rawKeyDown|textChanged)\b"
            # #12170: the contract's dispatch call and an immediate message to an object (`send .. in 2 seconds` is a timer)
            r"|\bdispatch[ \t]+(?:(?:function|command)[ \t]+)?(?:\"|\w)|^[ \t]*send[ \t]+(?![^\n]{0,300}?[ \t]in[ \t]+[^\n]{1,60}(?:sec|milli|tick))[^\n]{1,200}?[ \t]to[ \t]",
            re.I | re.M,
        ),
        # 33. dependency_injection: Inversion of Control. Service locator patterns.
        "dependency_injection": re.compile(
            r"\b(?:set\s+the\s+behavior\s+of|start\s+using\s+(?:stack|behavior)|insert\s+script\s+into\s+(?:front|back))\b",
            re.I,
        ),
        # 34. macros: Preprocessor Hooks.
        "macros": None,
        # 35. pointers
        "pointers": None,  # #12095: `@pList` passes by reference, a managed reference the contract excludes. Stated absence.
        # 36. memory_alloc: Manual Memory Management.
        "memory_alloc": None,
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics.
        "telemetry": re.compile(
            r"\b(revLog|syslog|logError|logInfo|logWarn|logDebug|mergLog|rreLog|lcLog)\b",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Raw terminal output (puts to message box without target).
        # #12170: any expression put with no `into` / `before` / `after` (a `\` runs on to the next line), the message box, and
        # the standard streams (ruling 2026-12-27)
        "debug_prints": re.compile(
            r"^[ \t]*put[ \t]+(?!(?:binary[ \t]+)?header\b|cookie\b)"
            r"(?:\"[^\"\n]{0,300}\"|(?!\b(?:into|before|after)\b)[^\"\n\\]){1,300}$"
            r"|\bput[ \t]+[^\n]{1,300}?[ \t](?:into|before|after)[ \t]+(?:msg\b|(?:the[ \t]+)?(?:msg|message)[ \t]+box\b)"
            r"|\bwrite[ \t]+[^\n]{1,300}?[ \t]to[ \t]+std(?:out|err)\b",
            re.I | re.M,
        ),
        # 40. explicit_casts (Explicit Type Casting): English-style type checking.
        "explicit_casts": re.compile(
            r"\bis\s+(?:not\s+)?(?:a\b|an[ \t]+(?:integer|array)\b)|\bis\s+strictly\b"
            # #12203: character, byte, code point and base conversions, called or as `the X of`
            r"|\b(?:numToChar|charToNum|numToByte|byteToNum|numToCodepoint|codepointToNum|numToNativeChar|nativeCharToNum"
            r"|baseConvert)[ \t]*\("
            r"|\bthe[ \t]+(?:numToChar|charToNum|numToByte|byteToNum|numToCodepoint|codepointToNum|numToNativeChar"
            r"|nativeCharToNum)[ \t]+of\b"
            # #12203: the `convert <date> to <form>` command
            r"|(?:(?<![^\n])|\bthen\b|\belse\b)[ \t]*convert\b[^\n]{1,120}?[ \t]to[ \t]+"
            r"(?:(?:long|short|abbr|abbrev|abbreviated|internet|system|english)[ \t]+){0,3}(?:seconds|date|time|dateItems)\b"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\b(?:textEncode|textDecode|uniEncode|uniDecode)[ \t]*\(",
            re.I,
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort): Hard detonations.
        "panics_and_aborts": re.compile(r"\b(exit\s+to\s+top|quit|throw|abort)\b", re.I),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay): Temporal Duct Tape (Blocking wait).
        # #12170: `wait .. with messages` still holds the handler for the time named, and `send .. in <time>` is a timer: both are
        # sites here and in concurrency (the timer dual, ruling 2026-12-11)
        "thread_sleeps": re.compile(
            r"\bwait[ \t]+(?:for[ \t]+)?(?:\d+(?:\.\d+)?|"
            + _LC_VAR
            + r")[ \t]+(?:milli(?:second|sec)s?|sec(?:ond)?s?|ticks?)\b"
            r"|\bsend[ \t]+[^\n]{1,300}?[ \t]in[ \t]+[^\n]{1,80}?[ \t](?:milli(?:second|sec)s?|sec(?:ond)?s?|ticks?)\b",
            re.I,
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(r"\b(bitAnd|bitOr|bitXor|bitNot|bitShiftLeft|bitShiftRight)\b", re.I),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": None,  # #12095: `lock screen` / `lock messages` / `lock errordialogs` suspend redraws, messages and dialogs, not threads. Stated absence.
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\b(constant\s+)\b", re.I),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: the other handles, database connections and files (contract C2, C6), a cached URL released, and `finally`,
            # the guaranteed-teardown opener; `delete variable t[k]` removes an entry (state_mutation, C5b)
            r"\b(delete\s+variable(?!\s+\w{1,80}\[)|close\s+(?:file|socket|process|driver)|stop\s+using|remove\s+script)\b"
            r"|\bdelete[ \t]+(?:file|folder|directory|url)\b|\bunload[ \t]+(?:url\b|t[A-Z])|\brevClose(?:Database|Cursor)\b|^[ \t]*finally\b",
            re.I | re.M,
        ),
        # 47. encapsulation
        "encapsulation": re.compile(r"\b(private\s+)\b", re.I),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"^[ \t]*on\s+[a-zA-Z0-9_-]+", re.I | re.M),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(skip\s+test)\b", re.I),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (LiveCode Specifics) ---
        # auth_middleware (#3004): contract-level absence. Event-handler GUI
        # scripting with no auth framework or privilege vocabulary.
        "auth_middleware": None,
        "serialization_parsing": re.compile(
            r"(?i)\b(jsonImport|jsonExport|arrayEncode|arrayDecode|revXMLCreateTree)\b"
        ),
        "regex_execution": re.compile(r"(?i)\b(matchText|matchChunk|replaceText|filter\s+.*\s+with\s+regex)\b"),
        "time_date_logic": re.compile(
            r"(?i)\b(the\s+(?:seconds|ticks|time|date|internet date)|wait\s+(?:for|until))\b"
        ),
        # BUG FIX (#593, Rule 10): `shell\s*\(` ends on the self-delimiting
        # `(`, but the shared trailing `\b` required a word character
        # immediately after it -- so the dominant real call shape (a
        # quoted command string, e.g. `shell("ls -la")`) never matched;
        # only an unquoted bare-identifier argument (`shell(tCmd)`) did.
        # Pulled out of the group with the trailing `\b` dropped. Also
        # bounded the unbounded `.*` in `post\s+.*to` per Rule 5 (was
        # already empirically linear here, but bounding it removes the
        # theoretical risk while this line was already being touched).
        # #3641: `to` cannot start inside the blank run, so `\s+` is possessive: linear, same matches
        "ipc_rpc_bridges": re.compile(
            r"(?i)\b(open\s+socket|read\s+from\s+socket|post\s++[^\n]{0,300}to|get\s+url|open\s+process)\b|shell\s*\("
            # ruling 2026-12-29 (#12170): LiveCode Builder's foreign-function declaration
            r"|(?im:^[ \t]*(?:(?:public|private|unsafe)[ \t]+){0,3}foreign[ \t]+handler[ \t]+\w)"
        ),
        # system_config_mutation (#3084): contract-level absence. desktop
        # scripting layer; no host-configuration vocabulary of its own -- file
        # writes are io's.
        "system_config_mutation": None,
    },
}
