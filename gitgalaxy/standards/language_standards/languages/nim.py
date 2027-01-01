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

from .._shared_patterns import CALLS_OUT_NIM, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT
from .._tree_and_bytes import SETID_CALL

# A Nim identifier (style-insensitive, but written with letters, digits and `_`).
_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"]*"
# A routine name: an identifier or a backticked operator (`` `+` ``, `` `[]=` ``).
_ROUTINE_NAME = r"(?:`[^`\n]{1,30}`|" + _NAME + r")"
# The keyword that opens a routine definition.
_ROUTINE = r"(?:proc|func|method|iterator|template|macro|converter)"
# #12170: an integer literal as the whole right operand of `and` / `or` / `not` (`flags and 0xFF`), not the start of a
# comparison (`a and 0 < b`): the operator then works on bits.
_INT_OPERAND = (
    r"[ \t]+(?:0[xXbBoO][0-9a-fA-F_]{1,80}|\d[\d_]{0,40})(?:'?[iu](?:8|16|32|64)?)?(?![\w.'])"
    r"(?![ \t]*(?:[<>=!+*/%-]|\.\.|(?:in|notin|mod|div|is)\b))"
)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Nim 2.x (procs, templates, macros, ARC / ORC, async, Nimble)",
        "last_updated": "2026-11-11",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # #12095: a routine without `*` is private to its module, so unmarked functions count as hidden in API exposure.
    "hidden_by_default": True,
    # Source, script / config and package files. No other profile claims these.
    "extensions": [".nim", ".nims", ".nimble"],
    "exact_matches": [],
    "discriminators": [".nimble", ".nims"],
    "shebangs": ["nim", "nimscript"],
    # `#` line comments. A `#[ ... ]#` block comment stays in the code stream for the rules (the family has no
    # nested-block form); `import_capture_blank` keeps an import inside one, or inside a string, from counting.
    "lexical_family": "line_exclusive",
    # #6572: a `#[ ... ]#` block (one level, lazy with a fixed terminator), a `"""` string, a `#` line comment and a
    # one-line `"..."` string hold no imports. The block form is first so `#[` is not read as a line comment.
    "import_capture_blank": r"#\[[\s\S]*?\]#"
    + "|"
    + r'"""[\s\S]*?"""'
    + "|"
    + r"#[^\n]*"
    + "|"
    + r'(?!"\.\.?"/)"(?:[^"\\\n]|\\.){0,20000}"'
    # #10715: `open` is an escaped quote outside a literal: it never opens one, so an unclosed quote is read once.
    + r'|(?P<open>\\")',
    "import_name_quote": '"',
    # #10704: `import "util"` names its module in a one-line string, so only a multi-line literal and a `#` comment are
    # blanked (the one-line strings stay for quote parity); an import keyword inside one never starts a line.
    "import_capture_multiline_only": True,
    "import_capture_blank_comment_prefix": "#",
    # Nim resolves relative to the importing file first, and imports `.nim` modules (never `.nimble` manifests).
    "imports_resolve_from_importer_dir": True,
    "import_target_langs": frozenset({"nim"}),
    "import_target_extensions": frozenset({".nim"}),
    "rules": {
        # #10704: `f(x)` and the command call `f x`; keywords and word operators are never callees.
        "calls_out": CALLS_OUT_NIM,
        # A keyword inside a string literal is not a decision.
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "state_mutation": "outside_literals+nim_declaration",
        },
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: if / elif / else / when / case / of arms / loops. A handler (try / except / finally) is not a decision (#8926). An `of` counts only as a
        # case arm (line-leading): `object of RootObj` is inheritance.
        "branch": re.compile(
            r"\b(?:if|elif|else|when|case|for|while)\b|^[ \t]*of\b",
            re.M,
        ),
        "short_circuit": re.compile(
            # #12170: `flags and 0xFF` works on the bits of an integer: bitwise_ops'.
            r"\b(?:and|or)\b(?!" + _INT_OPERAND + r")"
        ),
        # args: group 1 is the parenthesised parameter list of a routine, after an optional `*` export mark and
        # generic parameters.
        "args": re.compile(
            r"\b" + _ROUTINE + r"[ \t]+" + _ROUTINE_NAME + r"\*?[ \t]*(?:\[[^\]\n]{0,200}\])?[ \t]*\(([^)\n]*)\)"
        ),
        "structural_boundaries": re.compile(
            r"\b(?:proc|func|method|iterator|template|macro|converter|type|object|enum|tuple|concept|import|from|include"
            r"|export|const|let|var|block|when)\b"
        ),
        # func_start: a routine definition at any indent. Group 1 is the name (a backticked operator keeps its
        # backticks). A `proc` type (`proc (x: int)`) names nothing, so it never matches.
        # A prototype whose head ends in an import / magic pragma (`{.importc.}`, `{.magic: "X".}`, possibly run onto the
        # next lines) has no `= body`: it declares a routine implemented elsewhere and opens no executable block (C1), so it is not counted (#11125).
        "func_start": re.compile(
            r"^[ \t]*"
            + _ROUTINE
            + r"[ \t]+("
            + _ROUTINE_NAME
            + r")(?=[ \t]*[*(\[=:{])"
            + r"(?![^\n{]{0,300}\{\.[^}]{0,300}?\b(?:magic|importc|importcpp|importjs|importobjc|importwasm|dynlib)\b[^}]{0,300}\.\}[ \t]*(?:\#[^\n]{0,200})?$)",
            re.M,
        ),
        # class_start: a `type` section entry that declares an `object`, `enum`, `tuple`, `concept` or `distinct`
        # type, with or without the `type` keyword on the line (`ref object` / `ptr object` allowed). Group 1 is
        # the name. A plain alias (`type A = int`) is not a class. Group 2 is an object's parent (`object of T`, the
        # last name of a dotted path), read in a lookahead on the same line, so a variant's `of` arm is never one.
        "class_start": re.compile(
            r"^[ \t]*(?:type[ \t]+)?("
            + _NAME
            + r")\*?[ \t]*(?:\[[^\]\n]{0,200}\])?[ \t]*(?:\{\.[^}\n]{0,100}\.\})?[ \t]*=[ \t]*"
            r"(?:(?:ref|ptr)[ \t]+)?(?:object\b(?=(?:(?:[ \t]*\{\.[^}\n]{0,100}\.\})?[ \t]+of[ \t]+(?:"
            + _NAME
            + r"\.){0,20}("
            + _NAME
            + r"))?)|(?:enum|tuple|concept|distinct)\b)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(
            # #12170: a read with a default (`.get(5000)`, `getOrDefault`), a Result's `isErr`, a Ctrl-C handler and a check switched on; `Option[T]`
            # is a type, not a guard (C1).
            r"\b(?:try|except|finally|isSome|isNone|isNil|isErr|isOk|doAssert|assert|require|getOrDefault|mgetOrPut|setControlCHook)\b"
            r"|\.get\([ \t]*(?:-?\d|\"\"|true\b|false\b|@\[\])|\{\.(?:push[ \t]+)?(?:checks|boundChecks|overflowChecks|rangeChecks|nilChecks|fieldChecks|assertions)[ \t]*:[ \t]*on\b"
        ),
        "safety_bypasses": re.compile(
            # #12170: also a forced `Option.get()` (ruling 2026-12-27), the `{.cast(gcsafe).}` pragma, `noinit`, and an `except` that only
            # discards.
            r"\b(?:cast\[|unsafeAddr|unsafeGet|unsafeNew|unsafeRef)|\{\.(?:push[ \t]+)?"
            r"(?:checks|boundChecks|overflowChecks|rangeChecks|nilChecks|assertions|stackTrace|warning\[[^\]\n]{0,60}\]"
            r"|hint\[[^\]\n]{0,60}\])[ \t]*:[ \t]*off\b|\{\.emit\b"
            r"|\.(?:get|unsafeValue)\([ \t]*\)|\{\.[ \t]*+cast\(|\{\.(?:[ \t]{0,4}+\w{1,30}+[ \t]{0,4}+,){0,4}[ \t]{0,4}+noinit\b"
            r"|\bexcept\b[^\n:]{0,60}+:\s{0,40}+discard\b(?=[ \t]*+(?:\n|#|\Z))"
        ),
        "high_risk_execution": re.compile(
            # #12170: the call, not a proc passed as a value (C2); also `quit`, the POSIX exit, kill and exec calls.
            r"\b(?:execCmd|execCmdEx|execProcess|execProcesses|execShellCmd|startProcess|staticExec|gorgeEx?|loadLib|dlopen)\b(?=[ \t]*\(|[ \t]+[\"\w&$@])"
            r"|(?<![\w.])quit\b(?=[ \t]*(?:\(|\n|\Z)|[ \t]+[\"\w-])|\b(?:exitnow|execvp?e?|execlp?e?)[ \t]*\(|\bposix\.(?:kill|_exit)[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<!proc )(?<![\w])(?:removeDir|rmDir)(?=[ \t]*\(|[ \t]+[\"\w$])|" + SETID_CALL
        ),
        "io": re.compile(
            # #12170: `stdout` / `stderr` are the console, debug_prints' alone (ruling 2026-12-27). Also `open(`, HTTP client, socket and SQL calls.
            r"\b(?:readFile|writeFile|readLine|readAll|newFileStream|openFileStream|readBuffer|writeBuffer"
            r"|copyFile|moveFile|removeFile|createDir|walkDir|walkFiles|walkDirRec|newSocket|newAsyncSocket|openAsync|stdin)\b"
            r"|(?<!stdout\.)(?<!stderr\.)\bwriteLine\b(?![ \t]*+\(?+(?:stdout|stderr)\b)"
            r"|(?<![\w.`])(?<!proc )(?<!func )(?<!method )(?<!template )open[ \t]*\(|\bmemfiles\.open\b|\.(?:getContent|postContent|putContent|deleteContent|patchContent|downloadFile)[ \t]*\("
            r"|\b\w{0,40}[sS]ock(?:et)?\.(?:send|sendTo|recv|recvLine|recvFrom|connect)\b"
            r"|\b(?:getAllRows|fastRows|instantRows|tryExec|insertID|tryInsertID)\b|\.(?:exec|getRow|getValue|rows)[ \t]*\([ \t]*sql\b"
        ),
        # api: a routine or type exported with `*` (#12095). A use of a library type, or a route, declares nothing.
        # A type needs its keyword after `=`, because `x* = 4` in a `const` / `var` section is neither; a plain
        # exported alias (`A* = int`) is therefore not counted.
        "api": re.compile(
            r"^[ \t]*"
            + _ROUTINE
            + r"[ \t]+"
            + _ROUTINE_NAME
            + r"\*|^[ \t]*(?:type[ \t]+)?"
            + _NAME
            + r"\*(?:[ \t]*\[[^\]\n]{0,200}\])?(?:[ \t]*\{\.[^}\n]{0,100}\.\})?[ \t]*=[ \t]*"
            + r"(?:ref|ptr|object|enum|tuple|concept|distinct)\b",
            re.M,
        ),
        # #11125: `op=`, `inc` / `dec` / `incl` / `excl`, in-place mutators (`s.add(v)`, `s.add v`), and a plain `=`
        # that cannot be a declaration: to `result`, to a field or element (`a.b =`, `a[i] =`, also through an empty-paren accessor, `a.get().b =`), or after an inline
        # condition (`if c: x = v`). A bare `x = v` on its own line (`rebind`) is dropped by the `nim_declaration` filter
        # in a `var` / `let` / `const` / `type` section or inside brackets.
        "state_mutation": re.compile(
            r"[+\-*/&]=(?!=)|\b(?:inc|dec|incl|excl)\b"
            r"|\.(?:add|delete|insert|setLen|clear|reset|del|pop|addFirst|addLast|popFirst|popLast|sort|reverse)"
            r"(?:\(|(?=[ \t]+[\"\w@]))"
            r"|(?:(?<![^\n])[ \t]*(?:(?:if|elif|else|of|for|while|except)\b[^\n:\"#]{0,80}:[ \t]*)?"
            r"(?:result(?![\w])|[A-Za-z]\w{0,60}(?=[.\[]))(?:\.\w{1,60}(?:\(\))?|\[[^\]\n]{0,60}\]){0,8}"
            r"|(?<![^\n])[ \t]*(?:if|elif|else|of|for|while|except)\b[^\n:\"#]{0,80}:[ \t]*[A-Za-z]\w{0,60})"
            r"[ \t]*=(?![=])(?![ \t]*(?:ref|ptr|object|enum|tuple|distinct)\b)"
            # #12170: `n = n + 1` reads its own name, so it re-assigns; also the call spelling `del(s, i)` and an atomic's `store`
            r"|(?<![^\n])[ \t]*+([A-Za-z]\w{0,60})[ \t]*=[ \t]*\1\b"
            # the call spelling, also in a one-line arm (`of 'x': add(s, c)`)
            r"|(?<![^\n])[ \t]*+(?:(?:if|elif|else|of|for|while|except)\b[^\n:\"#]{0,80}:[ \t]*)?"
            r"(?:(?:add|del|delete|insert|setLen)\([ \t]*[a-z]\w{0,60}(?:\.\w{1,60}|\[[^\]\n]{0,60}\]){0,4}[ \t]*,"
            r"|(?:clear|reset|pop|popFirst|popLast|addFirst|addLast|sort|reverse)"
            r"\([ \t]*[a-z]\w{0,60}(?:\.\w{1,60}|\[[^\]\n]{0,60}\]){0,4}[ \t]*[,)])"
            r"|(?<![^\n])[ \t]*+(?P<rebind>[A-Za-z]\w{0,60})[ \t]*=(?![=>])(?![ \t]*(?:ref|ptr|object|enum|tuple|distinct)\b)"
            r"|\.(?:store|fetchAdd|fetchSub|exchange|compareExchange)\(|\b(?:atomicInc|atomicDec)\b"
        ),
        "dead_code": re.compile(
            r"^[ \t]*#[ \t]*(?:proc|func|method|template|macro|let|var|const|echo|import|when|if|for|while)\b", re.M
        ),
        # doc: `##` doc comments and `##[` block doc comments (not a `###` banner).
        "doc": re.compile(r"(?<!#)##(?!#)"),
        "test": re.compile(
            # #12170: also `setup:` / `teardown:` fixtures, unittest's `require` and `fail()`.
            r"\bimport[ \t]+(?:std/)?unittest\b|^[ \t]*(?:suite|test)[ \t]+\"|\bdoAssert\b|^[ \t]*(?:check|expect)\b|\btestament\b"
            r"|^[ \t]+(?:setup|teardown)[ \t]*:[ \t]*(?:#[^\n]*)?$|^[ \t]*require\b(?=[ \t]*[:(]|[ \t]+[\w(])|^[ \t]*fail\(\)",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170: the calls and keywords that start or await work, not a type (`Future[T]`, `Channel`, `Atomic`) nor a lock (sync_locks', reading of
            # 2026-12-26). `addTimer` is a deliberate dual with thread_sleeps (2026-12-11).
            r"\b(?:spawn|createThread|joinThreads?|asyncCheck|asyncSpawn|waitFor|await|async|newFuture|runForever|addTimer|setTimer)\b"
        ),
        "ui_framework": re.compile(r"\b(?:nigui|owlkettle|wNim|nimx|illwill|karax|gintro|sdl2|raylib|nimgl|imgui)\b"),
        "closures": re.compile(r"\b(?:proc|func)[ \t]*\(|[ \t]=>[ \t]|\bdo[ \t]*(?:\(|:)"),
        "globals": re.compile(r"^var\b|\{\.global\.\}|\bgetEnv\b", re.M),
        "decorators": re.compile(r"\{\.[ \t]*" + _NAME),
        # generics: a routine or type declared with a `[T, ...]` parameter list.
        "generics": re.compile(
            r"\b" + _ROUTINE + r"[ \t]+[^\s(\[=]{1,60}\[[^\]\n]{1,100}\]"
            r"|^[ \t]*(?:type[ \t]+)?[A-Z]\w*\*?\[[^\]\n]{1,100}\][ \t]*=[ \t]*(?:(?:ref|ptr)[ \t]+)?"
            r"(?:object|tuple|enum|distinct)\b",
            re.M,
        ),
        "comprehensions": re.compile(
            r"\b(?:mapIt|filterIt|anyIt|allIt|foldl|foldr|collect|toSeq|applyIt|keepItIf|zip|apply)\b"
        ),
        "scientific": re.compile(
            # #12170: the elementary functions in call form, `math.`-qualified calls but not its utilities (`floor`, `abs`, ruling 2026-12-28), random
            # draws, statistics, rationals and complex. A bare `log(` is the logging module's too.
            r"\b(?:arraymancer|numericalnim|nimpy|linalg|Tensor|sqrt|ln|arctan2?|arcsin|arccos|sinh|cosh|tanh|fmod)\b"
            r"|\bimport[ \t]+(?:std/)?(?:math|random|stats|complex|rationals)\b"
            r"|\bmath\.(?!(?:floor|ceil|round|trunc|abs|min|max|floorDiv|floorMod|ceilDiv|sum|clamp|sgn)\b)[a-zA-Z]\w*|\b(?:random|stats|complex|rationals)\.[a-z]\w*"
            r"|(?<![\w.`])(?<!proc )(?<!func )(?<!template )(?:sin|cos|tan|exp|log2|log10|pow|cbrt|hypot|gamma|erfc?|rand|gauss|randomize|initRand|initRational|toRational|complex64|complex)[ \t]*\("
        ),
        "reflection_metaprogramming": re.compile(
            # #12170: also a macro or template definition, the AST constructors, field iteration and run-time type information.
            r"\b(?:getAst|newNimNode|newIdentNode|parseExpr|parseStmt|getTypeImpl|getTypeInst|astToStr|bindSym|genSym"
            r"|newCall|newStmtList|newLit|newTree|newProc|newLetStmt|newVarStmt|newAssignment|newDotExpr|toAny|fieldPairs"
            r"|NimNode|typedesc|compiles|declared|hasCustomPragma)\b|\bnnk[A-Z]\w*|\bquote[ \t]+do\b"
            r"|\bin[ \t]+(?:\w{1,60}\.fields\b|fields\()|^[ \t]*(?:macro|template)[ \t]+[\w`]",
            re.M,
        ),
        "import": re.compile(r"^[ \t]*(?:import|from|include)[ \t]+[./\"A-Za-z_]", re.M),
        # Group 1: `from <module> import ...`; Group 2: single-line `import`/`include` comma-separated list
        # (including `prefix/[a, b]` bracket groups, stopping before `except`); Group 3: multi-line `import`/`include`
        # followed by indented module lines (bounded to 40 lines).
        "_dependency_capture": re.compile(
            r"^[ \t]*from[ \t]+((?:\.{1,2}/)*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:/["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*)[ \t]+import\b"
            r"|^[ \t]*(?:import|include)[ \t]+((?:[^ \t\n]++|[ \t]++(?!except\b))+)"
            r"|^[ \t]*(?:import|include)[ \t]*\r?\n((?:(?:[ \t]+[^\n]*|[ \t]*)\r?\n?){1,40})",
            re.M,
        ),
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"#[ \t]*(?:@author|Authors?|Created[ \t]+by|Maintainers?|Owners?)[ \t]*+:?[ \t]*+(\S(?:[ \t]*+[^ \t\n])*+)[ \t]*+$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "events": re.compile(
            # #12170: also an emitter's constructor and `emit`, and the Redis / NATS client calls.
            r"\b(?:AsyncEvent|newAsyncEvent|addTimer|addEvent|addSignal|addProcess|setControlCHook|onSignal|(?:init|new)EventEmitter|newNatsClient)\b"
            r"|(?<=[\w)\]])\.(?:emit|publish)[ \t]*\("
        ),
        "dependency_injection": None,  # #12132: a `concept` constrains a type (class_start reads it). Stated absence.
        "macros": re.compile(r"^[ \t]*(?:template|macro)\b|\bstatic:|\bquote[ \t]+do\b", re.M),
        # #11125: `ref` is a traced, safe reference, not a raw address; `p[]` dereferences one or the other.
        "pointers": re.compile(r"\b(?:ptr|addr|unsafeAddr|pointer|cstring)\b|(?<=[\w)\]])\[\]"),
        "memory_alloc": re.compile(
            r"\b(?:alloc|alloc0|allocShared|allocShared0|createShared|realloc|reallocShared|newSeq|newSeqOfCap|newString"
            r"|newStringOfCap|newSeqUninitialized|GC_fullCollect|GC_disable|GC_enable|GC_ref|GC_unref)\b"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27): building a logger or adding a handler does not. Also `logging.error(`, a logger's
            # `.log(lvlWarn, ..)`, `syslog(` and the command form `info "text"`.
            r"\b(?:info|debug|notice|warn|fatal)[ \t]*\(|\b(?:logging|chronicles)\.(?:trace|debug|info|notice|warn|error|fatal|log)\b|\.log\([ \t]*(?:lvl[A-Z]|Level\.)|(?<![\w.`])(?:posix\.)?syslog[ \t]*\("
            r"|^[ \t]*(?:trace|debug|info|notice|warn|fatal)[ \t]+\"",
            re.M,
        ),
        "debug_prints": re.compile(
            # #12170: also the styled forms and a write to `stdout` / `stderr`.
            r"\b(?:echo|debugEcho|styledEcho|writeStackTrace|dump)\b|\b(?:stdout|stderr)\.(?:write|writeLine|styledWrite|styledWriteLine)\b"
            r"|(?<!\.)\b(?:write|writeLine|styledWrite|styledWriteLine)[ \t]*+\(?+(?:stdout|stderr)\b"
        ),
        "explicit_casts": re.compile(
            r"\b(?:int|int8|int16|int32|int64|uint|uint8|uint16|uint32|uint64|float|float32|float64|char|byte|cstring"
            r"|string|bool)\(|\b(?:parseInt|parseFloat|parseBiggestInt|parseBiggestUInt|parseUInt|parseHexInt|toInt"
            r"|toFloat|toBiggestInt)\b|\bcast\["
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\btoOpenArrayByte[ \t]*\(|\bstring\.fromBytes[ \t]*\("
            # #12203: the `$` to-string operator (`` proc `$` `` declares it), `x.float` / `x.ord`, and the named conversions
            # (`x.byte` / `x.char` read like field names and stay open)
            r"|(?<![\w$`.\])}\"'])\$(?=[A-Za-z_(])"
            r"|\.(?:u?int(?:8|16|32|64)?|float(?:32|64)?)(?![\w(\[])(?![ \t]*(?::|=(?!=)))"
            r"|\.(?:chr|ord)\b(?![ \t]*(?::|=(?!=)))|(?<![\w`])(?<!proc )(?<!func )(?:chr|ord)(?=[ \t]*\()"
            r"|(?:(?<=\.)|\b(?<!proc )(?<!func )(?<!template )(?<!iterator )(?=\w+[ \t]*[(\[]))"
            r"(?:toSeq|toHashSet|toOrderedSet|toTable|toOrderedTable|toCountTable|toRunes|parseEnum|parseBool"
            r"|toHex|toOct|toBin|fromHex|fromOct|fromBin)\b"
            r"|\bseq\[(?:byte|char|uint8)\][ \t]*\("
        ),
        "panics_and_aborts": re.compile(
            # #12170: also the POSIX exits.
            r"\b(?:raise|quit|raiseAssert|sysFatal|panic|abort|unreachable|exitnow)\b|\bposix\._exit\b"
        ),
        # #3641: possessive blanks around the optional `(`: linear, same matches
        "thread_sleeps": re.compile(
            # #12170: any argument, not only a digit; also a timed wait and the timers (ruling 2026-12-11).
            r"(?<!proc )(?<!func )\b(?:sleep|sleepAsync|usleep|nanosleep|withTimeout|addTimer|setTimer)[ \t]*\(|\b(?:sleep|sleepAsync)[ \t]+[\w]|\bposix\.alarm\b"
        ),
        "bitwise_ops": re.compile(
            # #12170: `and` / `or` / `not` with an integer literal on the right, the one place text shows integer operands. `countSetBits` and the rotates
            # are library calls, no sites (ruling 2026-12-28).
            r"\b(?:shl|shr|ashr|xor)\b|\b(?:and|or|not)\b(?=" + _INT_OPERAND + r")"
        ),
        "sync_locks": re.compile(
            # #12202: lock, condition and atomic calls and the guarded `with*Lock` blocks. `initLock` / `deinitLock` and the types `Lock`, `Cond`,
            # `RwLock` create or name, no site (ruling 2026-12-26).
            r"(?<!proc )(?<!func )(?<!template )(?<!method )(?:"
            r"\b(?:withLock|withRLock|withReadLock|withWriteLock|tryAcquire|compareExchange(?:Weak|Strong)?|fetch(?:Add|Sub|And|Or|Xor)"
            r"|testAndSet|atomicInc|atomicDec|atomic(?:AddFetch|SubFetch|LoadN|StoreN|ExchangeN|CompareExchangeN|ThreadFence))\b"
            r"|\bfence[ \t]*\([ \t]*mo[A-Z]"
            r"|\.(?:acquire|release|wait|signal|broadcast)\("
            r"|\.(?:load|store|exchange)[ \t]*\((?=[^()\n]{0,80}\bmo(?:Relaxed|Consume|Acquire|Release|AcquireRelease|SequentiallyConsistent|SeqCst)\b)"
            # the free-call spellings: one argument, or (for `wait`) a lock as the second
            r"|(?<![\w.])(?:acquire|release|signal|broadcast)[ \t]*\([ \t]*[\w.]{1,60}(?:\[[^\]\n]{0,40}\])?[ \t]*\)"
            r"|(?<![\w.])wait[ \t]*\([ \t]*[\w.]{1,60}[ \t]*,[ \t]*[\w.]{0,40}(?:[Ll]ock|[Mm]utex|[Mm]tx)\w{0,20}[ \t]*\))"
        ),
        # #11125: `let` is the ordinary binding (C1); `func` / `noSideEffect` lock behaviour, not data (C2)
        "immutability_locks": re.compile(r"\bconst\b"),
        "cleanup": re.compile(
            # #12170: also file and directory removal and an unmap.
            r"\b(?:close|closeFile|closeSocket|defer|dealloc|deallocShared|deinitLock|deinitCond|finally|destroy|removeFile|tryRemoveFile|removeDir|munmap)\b"
            r"|=destroy"
        ),
        "encapsulation": None,  # #12095: hiding is the unmarked default (contract C5, as zig), read by `hidden_by_default`; `distinct` defines a type. Stated absence.
        "listeners": re.compile(
            r"\b(?:listen|accept|acceptAddr|bindAddr|bindUnix|serve|runForever)[ \t]*\(|\bnewAsyncHttpServer\b"
        ),
        # inline_asm (#12600): the opener of Nim's `asm` statement, `asm """..."""` or `asm {.volatile.} "..."`, first on
        # its line or after a `:`. `{.emit.}` injects C code, not assembly (safety_bypasses).
        "inline_asm": re.compile(r'(?:^|(?<=:))[ \t]*asm(?=[ \t]*(?:r?"|\{\.))', re.M),
        "test_skip": re.compile(r"^[ \t]*skip\b|\{\.disabled\b", re.M),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Nim specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:bcrypt|argon2|jwt|nimcrypto|libsodium|bearer|authenticate|authorize|hmac|pbkdf2|oauth2?|scram)\b",
            re.I,
        ),
        "serialization_parsing": re.compile(
            r"\b(?:parseJson|parseXml|parseCsv|parseCfg|parseToml|toJson|fromJson|jsony|msgpack4nim|protobuf|flatty"
            r"|packedjson|marshal|loadToml|loadYaml|newJObject|JsonNode)\b"
        ),
        "regex_execution": re.compile(
            r"\b(?:nre|regex|pegs|re)\.[a-z]\w*|\bre\"|\bpeg\"|=~|\b(?:findAll|findAllBounds|replacef|matchLen)\b"
            r"|\bimport[ \t]+(?:std/)?(?:re|nre|pegs|regex)\b"
        ),
        "time_date_logic": re.compile(
            r"\b(?:getTime|epochTime|cpuTime|getMonoTime|initDuration|initDateTime|parseTime|toTime|fromUnix|toUnix"
            r"|fromUnixFloat|getLocalTime|getGMTime|DateTime|Duration|MonoTime|Timezone|inSeconds|inMilliseconds)\b"
            r"|\bnow\(\)|\bimport[ \t]+(?:std/)?times\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:grpc|zmq|zeromq|nanomsg|nng|jsonrpc|nimqtt|dbus|socketpair|createPipe|newAsyncPipe|asyncPipe"
            r"|RpcClient|RpcServer)\b|\bnewRpc\w+"
        ),
        "system_config_mutation": re.compile(
            r"\b(?:putEnv|delEnv|setCurrentDir|setFilePermissions|setLastModificationTime|createSymlink|createHardlink"
            r"|removeDir|removeFile|moveFile|moveDir|createDir|setFileAttrs|chdir|chmod|chown|umask|setuid|setgid"
            r"|setrlimit|setLocale)\b"
        ),
    },
}
