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

from .._shared_patterns import (
    CALLS_OUT_TYPESCRIPT,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    JS_CRYPTOGRAPHY,
    JS_DL_FRAMEWORKS,
    JS_HARDWARE_BRIDGE,
    JS_LLM_API,
    JS_LLM_ORCHESTRATOR,
    JS_LLM_VECTOR_STORE,
    JS_MATH_CALL,
    SIZED_ARG,
    commented_keyword_statement,
)
from .javascript import (
    _JS_BYTES_TEXT,
    _JS_CHAIN_REST,
    _JS_CONCURRENCY,
    _JS_CONVERSION_CALL,
    _JS_CONVERSION_METHOD,
    _JS_DEBUG_PRINTS,
    _JS_IPC,
    _JS_LISTENERS,
    _JS_MEMORY_ALLOC,
    _JS_NOT_MEMBER,
    _JS_PARAMS,
    _JS_REFLECTION,
    _JS_RELEASE_CALLS,
    _JS_RISK,
    _JS_RUNNER_CONTROL,
    _JS_SAFETY_SHARED,
    _JS_SERIALIZATION,
    _JS_SYNC_CALLS,
    _JS_TELEMETRY,
    _JS_TEST_DOUBLES,
    _JS_TEST_SKIPS,
    _LVALUE,
    _NAME,
    _NOT_DECL,
    _js_calls_out_pre_shield,
)

# #11121: a method or signature header spelled like a call (`assert(x: T): asserts x {`, `async expect(p: P): Promise<R> {`):
# a body after the `)` (javascript's test, #11125), or a return type (no paren inside: a ternary arm has one).
_TS_NOT_DECL = rf"(?!{_JS_PARAMS}\{{)(?![^()\n]{{0,200}}\)[ \t]*:)"
# #11125: a name behind a member modifier is a declaration whatever its parameters look like (`public test(@Body() b) {}`,
# or a signature wrapped over lines), which _TS_NOT_DECL cannot see.
_TS_NOT_MEMBER = _JS_NOT_MEMBER + "".join(
    rf"(?<!\b{m} )" for m in ("public", "private", "protected", "override", "abstract")
)

# #10124: `require` / `import` is the loader only when it is not the tail of another name. A member
# (`loader.require(`, `a?.require(`, `this.#import(`) or `$require(` is someone's own function. Kept: a
# spread (`...require(`) and the host's loader (`module.`, `window.`, `global.`, `globalThis.`, `System.import`).
# #10124: the host's own loader, spelled with `.` or `?.` (`module?.require(`, `require.main.require(`).
_HOST_REQUIRE = tuple(
    rf"{h}{d}"
    for h in ("module", "window", "global", "globalThis", r"require\.main", r"process\.mainModule")
    for d in (r"\.", r"\?\.")
)
_LOADER_CALL = (
    r"(?:require(?:(?<![$#.]require)|(?<=\.\.\.require)"
    + "".join(rf"|(?<=(?<![\w$#.]){p}require)" for p in _HOST_REQUIRE)
    + r")|import(?:(?<![$#.]import)|(?<=\.\.\.import)|(?<=(?<![\w$#.])System\.import)))"
)
# #10124: block and line comments between the `(` and the specifier (`import(/* webpackChunkName: "x" */ "./m")`);
# bounded, so a long comment run cannot backtrack.
_ARG_GAP = r"(?:\s{0,200}(?:/\*(?:(?!\*/)[\s\S]){0,500}\*/|//[^\n]{0,500}(?:\n|$))){0,5}"

# #10124: the type arguments of a loader call (`jest.requireActual<typeof import("./m")>("./m")`): `<...>`
# nested four deep, `typeof import("x")`, `{ a: A; b: B }` and an arrow's `=>` admitted. Every repeat is
# bounded and its alternatives start differently, so unclosed `<` text cannot backtrack.
_TYPE_ATOM = r"(?:[^<>()=]|=>|\((?:[^()<>=]|=>){0,200}\))"
_TYPE_ARGS = rf"<(?:{_TYPE_ATOM}){{0,300}}>"
for _ in range(3):
    _TYPE_ARGS = rf"<(?:{_TYPE_ATOM}|{_TYPE_ARGS}){{0,300}}>"
# #12170: the program word that opens a spawned command (rce_funnel): a shell or interpreter, by name or path
_INTERPRETER = (
    r"['\"`](?:/(?:[\w.-]{1,30}/){1,5}(?:env[ \t]+)?)?(?:python\d*(?:\.\d+)*|bash|sh|zsh|dash|ksh|bun|node|deno|perl|ruby|php"
    r"|powershell|pwsh|cmd)(?:\.exe)?(?![\w.-])"
)
_TEST_LOADER = r"(?:jest\.(?:requireActual|requireMock)|vi\.(?:importActual|importMock|requireActual))"

# #10128: `readonly (A | B)[]` is a type modifier before a parenthesized array element type, not a call of `readonly(`.
# Only that shape (the closing `)` is followed by `[`) after a type position token is blanked: a Vue `readonly(obj)`
# stays a call. The `of` of a `for ... of (` header is blanked as in javascript.
_READONLY_TYPE = re.compile(
    r"((?:[:|&<]|\b(?:as|extends|keyof))[ \t\n]*(?:\([ \t\n]*)*)readonly(?=[ \t\n]*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)[ \t\n]*\[)"
)


# #10128 (C3): `new` makes what follows a constructor, so two spellings the call pattern cannot read are
# rewritten to the plain `new Name(`: a type-argument list holding quotes or `|` (`new Promise<X['k']>(`,
# `new Map<string, A | B>()`; a comparison needs no `new`), and a parenthesised cast (`new (NodeLinks as any)()`,
# `new (<any>X)()`, `new (X!)()`). A paren holding a call (`new (getCls())()`) is a dynamic target and stays.
_NAME_CHARS = rf"[{ID_START}$][{ID_CONTINUE}$]{{0,100}}"
_NAME_PATH = rf"{_NAME_CHARS}(?:\.{_NAME_CHARS}){{0,6}}"
_NEW_TARGET = re.compile(rf"\bnew[ \t\n]+(?:({_NAME_PATH})[ \t\n]*(<)|(\())")
_CAST_INNER = re.compile(
    rf"\A[ \t\n]*(?:<[^<>()]{{0,100}}>[ \t\n]*)?({_NAME_PATH})(?:!|[ \t\n]+(?:as|satisfies)[ \t\n][^()]{{0,200}})?[ \t\n]*\Z"
)
_NEW_SCAN_LIMIT = 300


def _blank_span(text: str, start: int, end: int) -> str:
    """`text` with [start, end) replaced by blanks, newlines and length kept."""
    return text[:start] + "".join(c if c == "\n" else " " for c in text[start:end]) + text[end:]


def _close_of_type_args(text: str, open_at: int) -> int:
    """Index of the `>` closing the `<` at `open_at` (strings skipped, `=>` is no closer), or -1 within the limit."""
    depth = 0
    i = open_at
    stop = min(len(text), open_at + _NEW_SCAN_LIMIT)
    while i < stop:
        c = text[i]
        if c in "\"'`":
            j = text.find(c, i + 1, stop)
            if j < 0:
                return -1
            i = j
        elif c == "<":
            depth += 1
        elif c == ">" and text[i - 1] != "=":
            depth -= 1
            if depth == 0:
                return i
        elif c in ";{}" or (c == "\n" and text[i + 1 : i + 2] == "\n"):
            return -1
        i += 1
    return -1


def _new_constructor_spellings(text: str) -> str:
    """Rewrite `new X<...>(` and `new (X as T)(` so the call pattern reads `new X(`, keeping every length."""
    if "new" not in text:
        return text
    pos = 0
    while True:
        m = _NEW_TARGET.search(text, pos)
        if m is None:
            return text
        pos = m.end()
        if m.group(2):  # `new Name<...>(`
            close = _close_of_type_args(text, m.start(2))
            if close < 0 or not text[close + 1 : close + 1 + _NEW_SCAN_LIMIT].lstrip().startswith("("):
                continue
            text = _blank_span(text, m.start(2), close + 1)
            pos = close + 1
            continue
        depth = 0  # `new (` ... `)`
        end = -1
        for i in range(m.start(3), min(len(text), m.start(3) + _NEW_SCAN_LIMIT)):
            c = text[i]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end < 0 or not text[end + 1 : end + 1 + _NEW_SCAN_LIMIT].lstrip().startswith("("):
            continue
        inner = _CAST_INNER.match(text[m.start(3) + 1 : end])
        if inner is None:
            continue
        keep_from = m.start(3) + 1 + inner.start(1)
        keep_to = m.start(3) + 1 + inner.end(1)
        text = _blank_span(_blank_span(text, m.start(3), keep_from), keep_to, end + 1)
        pos = end + 1


def _ts_calls_out_pre_shield(text: str) -> str:
    """`_calls_out_pre_shield`: blank a type-position `readonly` and a for-of `of`, keeping every length.

    Also reads a `new` constructor written with a quoted / union type-argument list or a cast (#10128, C3).
    """
    text = _js_calls_out_pre_shield(text)
    text = _READONLY_TYPE.sub(lambda m: m.group(1) + " " * 8, text)
    return _new_constructor_spellings(text)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "TypeScript 6.0 / ES2026",
        "last_updated": "2026-03-12",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, JSX variants, and ambient declaration boundaries.
    "extensions": [
        ".ts",
        ".tsx",
        ".mts",
        ".cts",
        ".d.ts",
        ".d.mts",
        ".d.cts",  # Ambient declarations
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".ts",
        "tsconfig.json",
        "tslint.json",
        "package.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "deno.json",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["ts-node", "deno", "bun", "tsx"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    "scarcity_bounds_dialect": "javascript",
    "temporal_verbs_dialect": "javascript",
    # import-graph precision: a BARE specifier (`ejs`, `redis`, `zod/mini`, `node:fs`)
    # names a package, resolved from node_modules or a workspace -- never the local
    # file that happens to share its name (express's test/acceptance/ejs.js, zod's
    # mini.ts fixture). network_risk_sensor.py resolves one only when its path, less
    # an `@/` / `~/` / `#` alias prefix, is the tail of a real file path.
    "bare_import_names_package": True,
    "import_strip_quotes": True,  # #10124: `importScripts("a", "b")` captures the quoted argument list
    # #8161 (X3): receiver types for the call resolver's `typed` step: parameters, locals, constructions and
    # struct/class fields name `x`'s class in `x.m()` (core/receiver_types.py).
    "calls_out_receiver_types": True,
    # #10124: a leading `/// <reference path="x" />` directive names a file (read from the raw source).
    "imports_follow_reference_directives": True,
    # #12170: the lint and type-check pragmas live in comments, which are blanked before the code-stream rules run, so
    # `safety_bypasses` also counts them on the raw text, as javascript does (#9850).
    "raw_directive_rules": {
        "safety_bypasses": re.compile(
            r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"
            r"|(?:(?P<blk>/\*)|//)[ \t*/]*(?P<hit>(?:eslint|biome|tslint)[-:]?(?:disable|ignore)\b|@ts-(?:ignore|expect-error|nocheck)\b)?"
            r"(?(blk)(?s:.*?)(?:\*/|\Z)|[^\n]*)"
        ),
    },
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185
            # #10807: the chain keeps the literal default, then an indented declaration needs `declare global`
            "globals": "outside_literals+ts_declare_global",
        },
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #3644: type-argument lists before `(` (`static_cast<int>(`, `new Array<T>()`).
        "calls_out": CALLS_OUT_TYPESCRIPT,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_pre_shield": _ts_calls_out_pre_shield,  # #10128
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "async",
                "as",
                "new",
                "void",
                "instanceof",
                "keyof",
                # `super(..)` is a call: ruling 2026-12-28 (#12170) overturned #3361.
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # EXCLUDES: Exceptions (throw). Includes control flow and logical short-circuits.
        "branch": re.compile(
            r"\b(if|else|switch|case|default|for|while|do)\b|\?\?|\?(?!\.(?!\d))"
        ),  # #12170: `a?.b` chooses no arm (javascript, #9932)
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # CRITICAL FIX: Added negative lookahead for control flow, and `[^=;{]*` to support TypeScript return types.
        # QUADRATIC BLOWUP FIX: the bare-identifier-before-arrow branch's
        # `[\w$]*` was unbounded. On a long line with no `=>` at all, the
        # engine retried the greedy-then-backtrack identifier match at
        # every starting position -- O(n^2) (same bug found and fixed in
        # javascript's near-identical args rule). Bounded to {0,100};
        # real identifiers never get remotely that long.
        # #1209: parameter-list span wrapped in its own capture group in
        # all four branches (was only reachable via group(0), the whole
        # match including the "function"/modifier/name prefix, or for
        # arrow functions nothing at all) so detector.py's counter
        # isolates just the real parameter text -- the whole-match
        # fallback overcounted every zero/one-arg signature by +1 the
        # same way Python's did (#1199). Name groups added to branches
        # 1/4 too, purely so existing extraction tests keep passing.
        "args": re.compile(
            r"function\s+(["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]{0,50}<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]{0,50}(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))|"
            # #2773: the gap between an arrow's parameter list and its `=>` used to be
            # `[^=;{]*` -- unbounded and newline-crossing, so ANY parenthesised
            # expression matched as long as some `=>` turned up later on the way to the
            # next `=`/`;`/`{`. `some((type as UnionType).types, t => ...)` scored the
            # cast's own parens as a parameter list (384 such hits on the typescript
            # crucible corpus). The only thing that can legally sit between `)` and `=>`
            # is a return-type annotation, so the gap is now whitespace or a `:`-led
            # annotation, both bounded. Bounding it also RECOVERS ~580 real arrow
            # parameter lists this arm used to swallow inside an over-long match.
            # The annotation itself may carry ONE level of balanced parens, because a
            # curried arrow's return type is itself a function type -- fp-ts's
            # `tryCatchK = <A, B, E>(f: ..., onThrow: ...): ((...a: A) => Either<E, B>) =>`
            # (Either.ts:1406). Excluding `(` outright made this arm skip the real
            # 2-parameter list and match the `(...a: A)` inside the annotation instead
            # (6 functions, tree_sitter_accuracy_audit args_exact_match 2881 -> 2875).
            # Newlines stay excluded on both sides so the gap cannot run down the file.
            r"(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))[ \t\n]{0,50}(?::(?:[^=;{()\n]|\((?:[^()\n]|\([^()\n]*\))*\)){0,120})?=>|"
            r"([" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})[ \t]*=>|"
            # #2539: `with` excluded CONDITIONALLY (only when followed by whitespace
            # then `(` -- the `with (shape) {` statement shape) rather than added to
            # the unconditional keyword list: `with` is a real, prominent method name
            # in modern code (`Array.prototype.with` ES2023, Temporal's `.with()`),
            # and formatters never put a space before a method definition's paren --
            # same discriminator func_start's #2276 catch/return/throw fix uses.
            # #2773: this arm had no declaration anchor at all -- `^[ \t]*IDENT(...)` is
            # equally the shape of a bare CALL STATEMENT, and a call consumes a
            # parameter surface rather than declaring one (docs/args_rule_contract.md).
            # Measured over the code stream of language-crucible/data/typescript and
            # classified against a tree-sitter parse of the same stream, this arm
            # produced 6133 call sites against 3026 real declarations -- 67% wrong, and
            # `describe(kit);`/`expect(kit);` in the keyword-rosetta shell were two of
            # them. What follows the parameter list separates the two cleanly: a
            # declaration is followed by its body `{` or by a `:` return-type
            # annotation (2900 of the 3026), a call statement by `;`, `,`, `)`, `|`,
            # `&`, `.` (6039 of the 6133). Requiring `{` or `:` keeps 95.8% of the
            # declarations and drops 98.5% of the calls.
            r"^[ \t]*(?:(?:public|private|protected|static|override|abstract|readonly)[ \t]+){0,4}(?:async[ \t]+)?(?:\*[ \t]*)?(?:get\s+|set[ \t]+)?(?!(?:if|for|while|switch|catch|return|throw|new|typeof|yield|await|void)\b|with\b[ \t\n]+\()(\[[^\]]+\]|[#]?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:[ \t\n]{0,50}<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]{0,50}(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))[ \t\n]{0,50}[:{]|"
            # #2773: the one declaration shape the `{`-or-`:` anchor above cannot
            # cover. A constructor has no return type BY GRAMMAR, so a bodyless
            # constructor overload signature (`constructor(runner: () => void, timeout:
            # number);`, vscode/async.ts:1020) terminates in a bare `;` -- lexically
            # identical to a call statement. Named explicitly rather than by loosening
            # the anchor to accept `;`: all 125 declarations the anchor would otherwise
            # lose on the crucible corpus are constructors, and accepting a bare `;`
            # generally would readmit 4906 call statements.
            r"^[ \t]*(?:(?:public|private|protected|abstract|declare)[ \t]+){0,3}(constructor)[ \t\n]{0,50}(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))[ \t\n]{0,50};",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (public/private) and Immutability (const).
        "structural_boundaries": re.compile(
            r"\b(var|return|break|continue|class|interface|type|enum|import|export|await|satisfies|using|namespace|module|implements|extends|declare|unknown|never|void)\b|=>"
        ),
        # 4. func_start (Executable Logic Anchors)
        # Captures standard functions, assignments, object properties, and class methods.
        # Safely steps over TypeScript Generics <T> and explicit return types in the lookaheads.
        # BUG FIX (severe ReDoS, ~4x/doubling confirmed via scaling sweep,
        # ~1.9s at n=32000): the trailing lookahead `\s*(?:<[^>]*>)?\s*\(`
        # (shared by the `function` branch and the class-member branch)
        # has two adjacent unbounded `\s*` quantifiers separated by an
        # optional group -- on a long run of pure whitespace with no `(`
        # ever appearing (e.g. a truncated/malformed source file), the
        # engine can partition that whitespace between the two `\s*`
        # instances in exponentially many ways before failing. Bounded
        # both to `[ \t\n]{0,50}` (generous for real code). Also fixed a
        # separate, unrelated pre-existing gap found while in here: the
        # `function` branch's `\s*\*?\s+` required a whitespace char
        # *after* the generator `*` even when one preceded it instead
        # (`function *gen()`, less common than `function* gen()` but
        # valid), and rejected the zero-space `function*gen()` form
        # entirely. Replaced with `[ \t\n*]+` (one or more of
        # whitespace-or-star), which still requires *some* separator so
        # it can't false-positive-match an unrelated identifier like
        # `functionFoo()`.
        # BUG FIX (Rule 11, nested-delimiter coverage -- this is the
        # issue's own flagged "func_start vs generics" known ambiguity
        # pattern, already found in C#): the flat `[^>]*` generic
        # step-over broke on even one level of nested angle brackets in
        # a generic constraint (`function foo<T extends Array<number>>`),
        # a common realistic TypeScript pattern -- func_start silently
        # failed to match the WHOLE function, not just the generic part.
        # Widened to tolerate one level of self-nesting (non-overlapping
        # alternatives, so no new ReDoS risk per the doc's own Rule 11
        # example).
        # BUG FIX (epic #813/#815): the assignment-style alternative
        # (2nd branch below) has no way to distinguish a real arrow-
        # function assignment (`const Foo = (a: T): T => a;`) from a
        # function-shaped TYPE ALIAS (`type Foo = (a: T) => R;`) --
        # both share the identical `IDENT = (...) => ...` surface shape.
        # A type alias only *describes* a function signature; it isn't
        # one. Fixed with a fixed-width negative lookbehind for the
        # single-space `type ` prefix (Python's `re` doesn't support
        # variable-width lookbehind, and real-world/formatter-produced
        # TypeScript uses exactly one space here in the overwhelming
        # majority of cases -- same "practical reality over perfect
        # accuracy" tradeoff used throughout this file).
        # BUG FIX (epic #813/#815): the same alternative also required
        # the identifier to be followed *directly* by `=`, missing the
        "func_start": re.compile(
            r"(?:"
            # =====================================================================
            # [ THE FLOATING GENERIC SHIELD ] (Hard-learned lesson from Pathological Fuzzer)
            # PURPOSE: In TypeScript, a function name and its generic type `<T>`
            # can be separated by a vertical newline (e.g., `function TargetFunc \n <T>`).
            # THE FIX: Injected `\s*` immediately before the generic step-over `(?:<[^>]*>)?`
            # across all branches. This explicitly permits vertical spacing between
            # the isolated function name and the generic parameters.
            # Note: We also migrated the JS Vertical Assignment fixes here (`[ \t\n]*`).
            # =====================================================================
            r"\b(?:async\s+)?function[ \t\n*]+(\[[^\]]+\]|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?=[ \t\n]{0,50}(?:<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]{0,50}\()|"
            # BUG FIX (issue #1838, P2): a constructor parameter property
            # (`constructor(private readonly interval: number, private
            # readonly nowFn = () => Date.now())`) puts an
            # `IDENT = arrow` default-value shape INSIDE the enclosing,
            # still-open parameter list -- textually indistinguishable
            # from a real top-level/class-field `IDENT = arrow`
            # assignment without paren-depth tracking, which this
            # single-pass regex doesn't have. `public`/`private`/
            # `protected`/`readonly` immediately after `,` or `(` is
            # UNIQUE to this TS parameter-property syntax though: no
            # other valid TypeScript construct puts one of those four
            # contextual keywords directly after a bare `,` or `(`
            # (they're otherwise only legal as class-member modifiers,
            # which are never comma/paren-adjacent). Python's `re`
            # requires fixed-width lookbehind, so this enumerates the
            # 7 valid modifier/modifier-pair combinations x 2 preceding
            # delimiters as 14 separate fixed-width negative lookbehinds
            # (each individually fixed-width; stdlib `re` rejects a
            # single lookbehind with internally-variable-length
            # alternation) rather than one general "are we inside an
            # unclosed paren" check.
            # PERF FIX (#3182, quadratic on blank runs): the start anchor used
            # to be a bare `^` -- under re.M that fires on EVERY line of a
            # blank run (a multi-line template literal blanked by
            # `_build_brace_safe_stream`), and each attempt's `[ \t\n]*` scans
            # to the run's end before failing: nx's pnpm-lock fixtures (one
            # 16k-line template) hit the 60s fuse. Inside a whitespace run `\b`
            # can only hold at the run's end, so every start in one run shares
            # one outcome; `^` is now only taken on a non-blank line, or on a
            # blank one that is the run's FIRST line start (previous line ends
            # in a non-space) or the file start. The three are mutually
            # exclusive so a failed continuation is never re-run through a
            # second anchor. Match-set identical on the JS/TS corpus except a
            # start that sat on a blank line after `<>(,` + trailing blanked
            # text: it now starts on the declaration's own line.
            r"(?:(?<=[^<>(,\s])|^(?:(?=[ \t]*[^ \t\n])|(?![ \t]*[^ \t\n])(?:(?<=[^ \t\n]\n)|\A)))"
            # #5503: `name = arrow` on the line after one ending in `,` is a default-valued
            # parameter (or destructuring default), not an assignment statement.
            r"(?!(?:(?<=,\n)|(?<=,\r\n))[ \t]*[\w$]+[ \t]*=[^=>])"
            r"[ \t\n]*(?<!\.\.\.)\b(?<!type )"
            r"(?<!,\spublic\s)(?<!,\sprivate\s)(?<!,\sprotected\s)(?<!,\sreadonly\s)"
            r"(?<!,\spublic\sreadonly\s)(?<!,\sprivate\sreadonly\s)(?<!,\sprotected\sreadonly\s)"
            r"(?<!\(public\s)(?<!\(private\s)(?<!\(protected\s)(?<!\(readonly\s)"
            r"(?<!\(public\sreadonly\s)(?<!\(private\sreadonly\s)(?<!\(protected\sreadonly\s)"
            # #5503: a `name: Type,` line (no `=`, parens or braces) is a parameter of a multi-line
            # list, not a definition; its annotation run would otherwise swallow the following params
            # up to a later default-value arrow and read the whole list as one function value.
            r"(?![\w$]+\??[ \t]*:[^\n=(){}]*,[ \t]*\r?\n)"
            r"(\[[^\]]+\]|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:[ \t\n]*:[ \t\n]{0,50}(?:(?!\b(?:const|let|var|return|export|import|class|private|public|protected|readonly)\b)[^=;{}]|=>){0,200})?"
            # BUG FIX (issue #1838, R2): the arrow-body terminator only
            # accepted a body starting with `{`/`<`/`(`/end-of-line --
            # missed the common point-free/FP-style shape where the body
            # is a bare call or bare identifier reference (`=>
            # pipe(fab, ap(fa))`, `=> scheduled`, `=> this.foo()`).
            # Widened with two more alternatives: an identifier
            # immediately followed by `(` (an unambiguous call shape --
            # types never call anything, so this can't collide with a
            # function-TYPE signature's return type), and a bare
            # lowercase-leading identifier. The bare-identifier
            # alternative is deliberately restricted to `[a-z_]` (never
            # `[A-Z]`) since real custom TypeScript type names are
            # conventionally PascalCase by community/compiler-team
            # convention -- but TS's own BUILT-IN primitive/utility type
            # keywords (`void`, `string`, `number`, ...) are lowercase
            # too, so a member-signature's return type (`c: (x: T) =>
            # void;`) would otherwise false-positive as if `void` were a
            # real function value. Blacklisted the closed, small set of
            # TS primitive/utility type keywords to close that gap
            # without losing the general lowercase-identifier case.
            #
            # BUG FIX (issue #1840): the gap between a param-list's
            # closing `)` and the eventual `=>` (`[^=;{]*`) was unbounded
            # in WHAT it could contain, only in how much of it -- so it
            # happily skipped straight over an entirely unrelated,
            # already-closed method-chain call sitting between the two,
            # landing on a LATER arrow that has nothing to do with the
            # assigned identifier. Real example: `const deps = (await
            # Promise.all([...])).flatMap(o => o);` -- the outer
            # `(await Promise.all([...]))` is a real, fully-closed
            # parenthesized expression (not `deps`'s own parameter
            # list), but `[^=;{]*` cheerfully consumed `.flatMap(o `
            # -- including its OWN unrelated open paren -- to reach the
            # `flatMap` callback's `=>`, false-matching `deps` as if it
            # were an arrow function. A real arrow's param-list-to-`=>`
            # gap is just an optional return-type annotation, which
            # never legitimately contains a bare, unbalanced `(` or `)`
            # of its own -- excluding both from the gap (`[^=;{()]*`)
            # closes this without narrowing any genuine case (return
            # types use `<...>` for generics, not `(...)`).
            # BUG FIX (issue #2231): the body-start alternation had no
            # allowance for a bare unary `!` (`const predicate = (e: T) =>
            # !e.newDocument;`), a common negation-shorthand arrow body --
            # rejected outright since `!` isn't `{`/`<`/`(`/end-of-line nor
            # an identifier. Added as its own literal alternative: `!` can
            # never start a return-type annotation, so this can't collide
            # with the function-TYPE-signature case the rest of this
            # alternation is busy disambiguating against.
            # #2464: in the `IDENT = arrow` (assignment) shape, the arrow's
            # body is always a VALUE, never a type annotation -- so `undefined`
            # / `null` (both legal bare-value bodies, `x = () => null`, common
            # in conditional-reassignment blocks) are NOT blacklisted here,
            # unlike the `:`-annotated branch below where they can be a real
            # member-signature return type. The type keywords (`void`,
            # `string`, ...) stay excluded: they are never valid bare arrow
            # bodies in JS/TS in either context.
            # #10128: in the `IDENT = arrow` shape a body may also open with `[` (`(e) => [e]`) or a backtick
            # (`(e) => \`${f(e)}\``): a value, never a type (a type alias is not matched here). The `:` branch
            # below keeps them out: `c: (x: T) => [A, B]` is a member signature's tuple return type.
            r"(?=[ \t\n]*=[ \t\n]*(?:async\s*)?(?:<(?:[^<>]|<[^<>]*>)*>\s*)?(?:function(?:\s*\*)?\b|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)(?:[^=;{()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*=>[ \t\n]*(?:[{<\[`]|\(|!|$|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?:\.["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*){0,8}(?=[ \t\n]*\()|(?!(?:void|string|number|boolean|any|unknown|never|object|symbol|bigint)\b)[a-z_][\w$]*)|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*=>[ \t\n]*(?:[{<\[`]|\(|!|$|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?:\.["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*){0,8}(?=[ \t\n]*\()|(?!(?:void|string|number|boolean|any|unknown|never|object|symbol|bigint)\b)[a-z_][\w$]*)))|"
            r"(?:^[ \t]*|(?<=[,{])[ \t\n]*)(\[[^\]]+\]|[#]?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?=[ \t\n]*:[ \t\n]*(?:async\s*)?(?:<(?:[^<>]|<[^<>]*>)*>\s*)?(?:function(?:\s*\*)?\b|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)(?:[^=;{()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*=>[ \t\n]*(?:[{<]|\(|!|$|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?:\.["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*){0,8}(?=[ \t\n]*\()|(?!(?:void|string|number|boolean|any|unknown|never|object|symbol|bigint|undefined|null|readonly|keyof|unique)\b)[a-z_][\w$]*)|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*=>[ \t\n]*(?:[{<]|\(|!|$|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?:\.["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*){0,8}(?=[ \t\n]*\()|(?!(?:void|string|number|boolean|any|unknown|never|object|symbol|bigint|undefined|null|readonly|keyof|unique)\b)[a-z_][\w$]*)))|"
            # #1221: the trailing lookahead used to be just
            # `(?=[ \t\n]{0,50}(?:<...>)?[ \t\n]{0,50}\()` -- proof a
            # `(` follows, nothing more -- so any bare call statement
            # starting a line (`next();`) false-positive-matched as a
            # method definition, mirroring the identical javascript gap
            # (see that file's own #1221 fix comment for the full
            # writeup). A real call statement never carries a modifier
            # (public/private/.../readonly), `async`, a generator `*`,
            # or a `get`/`set` accessor keyword -- only a real
            # signature can -- so this now splits into two mutually
            # exclusive alternatives, mirroring java's/dart's/groovy's
            # own #1221 fixes: (A) at least one of those prefix tokens
            # is present -- keeps the ORIGINAL lenient bare-`(`
            # lookahead unchanged (still needed: a legacy monolithic
            # gauntlet, tests/extraction/test_function_extraction.py,
            # has truncated-signature payloads like `public get
            # TargetFunc()` that never reach a real terminator at all,
            # the same leniency csharp/apex/groovy/dart's own
            # zero-prefix branches still need); (B) no prefix token at
            # all -- must fully close its (non-nested, same bound as
            # `args`) parameter list and reach either an optional `:
            # ReturnType` then an optional `=>` (kept only to preserve
            # the ALREADY-documented, deliberately-NOT-fixed
            # `describe('x', () => {` known-limitation ambiguity --
            # see the test right below) then `{`, or a MANDATORY `:
            # ReturnType` then `;` (interface/abstract method stubs,
            # `TargetFunc(): void;`) -- `next();` has neither a prefix
            # nor a reachable terminator, so it satisfies neither
            # branch. A stub with NO explicit return type (`bar();` in
            # an interface, valid but rarer/atypical TS style) is a
            # known, accepted gap of this same trade-off --
            # indistinguishable from `next();` without scope-awareness
            # this engine doesn't have.
            # NOT FIXED (issue #1838, P1 -- ruled out, left as-is on
            # purpose): `protected abstract createReferencedObject(...): T;`
            # has no implementation by TypeScript's own grammar (abstract
            # methods can never carry a body), and tree-sitter itself
            # parses it as a distinct `abstract_method_signature` node --
            # not `method_definition`/`method_signature` -- so the
            # tree-sitter-accuracy audit never counts it as ground truth,
            # making this branch's match look like a false positive there.
            # An earlier attempt excluded `abstract`-prefixed signatures
            # from this branch entirely to chase that number, but
            # `tests/extraction/languages/test_typescript.py`'s own
            # `func_start` gauntlet has an explicit, intentional valid
            # case for exactly this shape (`abstract TargetFunc(): void;`
            # inside `abstract class Foo`) -- GitGalaxy's structural-
            # signature counting is deliberately broader than tree-sitter's
            # AST node taxonomy here (an abstract method declaration is
            # still a real structural unit worth a branch/io/complexity
            # signal, even with no body of its own), and the gauntlet is
            # this file's authoritative correctness spec, not the
            # tree-sitter diff. Fixing "for tree-sitter" would have broken
            # a real, already-agreed-on test. Left unmatched-by-design;
            # the audit's own extra_functions number for this case is a
            # known, accepted tool-methodology mismatch, not a GitGalaxy bug.
            # BUG FIX (Rule 14, ReDoS -- confirmed ~O(n^2), 4.1s at
            # n=16000 pure trailing-whitespace payload): branch B's two
            # `[ \t\n]*` after `\)` and after the optional `:Type`
            # annotation are adjacent unbounded quantifiers separated
            # only by an optional group that can match zero-width (the
            # exact Rule 14 shape this file's own comment elsewhere
            # warns about), so a payload with a huge trailing
            # whitespace run and no real terminator lets the engine
            # partition it between the two quantifiers in O(n^2) ways
            # before failing. Bounded both (and the `=>`-tolerance
            # group's own trailing run) to `{0,50}`, matching this
            # same regex's existing bound for the generic-skip
            # whitespace immediately to their left.
            r"^[ \t]*(?:"
            r"(?:(?:public|private|protected|static|override|abstract|readonly)[ \t\n]+){1,4}(?:async[ \t\n]+)?(?:\*[ \t\n]*)?(?:get\s+|set\s+)?"
            r"|"
            r"(?:(?:public|private|protected|static|override|abstract|readonly)[ \t\n]+){0,4}async[ \t\n]+(?:\*[ \t\n]*)?(?:get\s+|set\s+)?"
            r"|"
            r"(?:(?:public|private|protected|static|override|abstract|readonly)[ \t\n]+){0,4}(?:async[ \t\n]+)?\*[ \t\n]*(?:get\s+|set\s+)?"
            r"|"
            r"(?:(?:public|private|protected|static|override|abstract|readonly)[ \t\n]+){0,4}(?:async[ \t\n]+)?(?:\*[ \t\n]*)?(?:get\s+|set\s+)"
            r")"
            # BUG FIX (issue #2232): no allowance for TypeScript's optional-
            # member `?` (`copy?(source: Uri): void;`) between the name and
            # the parameter list -- `\??` inserted as the very first token
            # of the lookahead, directly against the name capture with zero
            # whitespace tolerance before it, so it only fires for the real
            # zero-space `name?(` adjacency the syntax requires (a spaced
            # ternary like `isEnabled ? (a + b)` can't satisfy it: the `?`
            # isn't immediately adjacent to the name, so `\??` matches
            # zero-width here and the mandatory `\(` lookahead then fails
            # against the literal `?` still sitting in the way).
            # BUG FIX (issue #2276): `catch`/`return`/`throw` used to be
            # unconditionally excluded here to stop `} catch (e) {`
            # control-flow blocks (and ordinary `return`/`throw`
            # statements) from being misidentified as method
            # definitions -- but that also permanently hid a REAL method
            # or property legitimately named `catch`/`return`/`throw`
            # (a Promise-like thenable's `catch<T>()`, an AsyncIterator
            # protocol's `return()`). Moved to a CONDITIONAL exclusion:
            # only excluded when immediately followed by whitespace then
            # `(`/`<` -- idiomatic control-flow/statement syntax always
            # has that shape (`catch (e)`, `return <expr`), while a real
            # method/property definition never does (`catch<T>(...)`,
            # `catch(...)`, `return: () => {...}`). Confirmed via direct
            # testing that `} catch (e) {` still correctly does NOT
            # match, while `catch<TResult = never>(...)` and
            # `return: () => {...}` now do.
            # #2539: `with` joined the CONDITIONAL exclusion group -- `with (shape) {`
            # (a statement, always spaced) must not count as a method, but a real
            # method/signature named `with` (`Array.prototype.with` ES2023,
            # Temporal's `.with()` -- ubiquitous in `.d.ts`) never has that space,
            # exactly the discriminator this group already relies on.
            r"(?!(?:class|interface|enum|if|for|while|switch|new|typeof|function|yield|await|void)\b|type\b(?![ \t\n]*\()|catch\b[ \t]*\([^()]*\)[ \t]*\{|(?:catch|return|throw|with)\b[ \t\n]+(?:\(|<))(\[[^\]]+\]|[#]?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?=\??[ \t\n]{0,50}(?:<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]{0,50}\()"
            r"|"
            # BUG FIX (R3): The arrow-value (Branch 5 / standalone value) branch
            # is known to fail on mid-statement function values (e.g. `const a = b || () => {}`)
            # because the `^[ \t]*` anchor enforces it must be the start of a line. We cannot
            # easily fix this without massive ReDoS or losing precision.
            # Mid-statement function values cannot be reliably matched without a full AST.
            # BUG FIX (issue #1630): the parameter list below used to be closed
            # by a flat `\([^)]*\)`, which stops at the FIRST `)`. A
            # callback-typed parameter (`onDone: () => void`, `handler:
            # (...args: any[]) => void`) carries its own `(...)`, so that
            # inner `)` ended the list early, the terminator lookahead never
            # found its `{`/`;`, and the whole constructor or method went
            # unmatched. The list now allows nested parens:
            # `\((?:[^()]|\( ... \))*\)`. It stays linear because the two
            # alternatives cannot overlap: `[^()]` never takes a paren and the
            # nested group must start with one, so each character can only be
            # consumed one way and no backtracking blow-up is possible (Rule 11).
            # BUG FIX (issue #1838, R1): one level of nesting still wasn't
            # enough -- a callback-typed parameter can itself contain a
            # parenthesized sub-expression (nesting depth 2 from the outer
            # list-paren), e.g. `appendPlaceholder(value: string | ((snippet:
            # SnippetString) => any), number?: number): SnippetString;`
            # (`vscode/vscode.d.ts:4180`). Recursed the same non-overlapping
            # idiom one level deeper: `\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)`.
            # Still linear (each level's alternatives don't overlap the level
            # above it), same Rule 11 reasoning, just applied twice.
            #
            # NOTE: an earlier version of this fix ALSO added a `constructor`-
            # specific bare-`;` terminator alternative here, on the theory that
            # bodyless ambient/overload constructors (`constructor(...);` with
            # no return-type annotation) were a real recall gap. That was
            # wrong: `tests/tools/tree_sitter_accuracy_audit.py`'s own ground
            # truth (search "Intentional drop of bodyless constructors")
            # deliberately excludes exactly this node shape (`method_signature`/
            # `function_signature` named "constructor") from what counts as a
            # real function -- so matching it only manufactured new false
            # positives across every `.d.ts`-style declaration file in the
            # corpus (confirmed: reverting this addition alone dropped
            # `extra_functions` by dozens on the pinned corpus). Left
            # unmatched, on purpose -- see issue #1838's discussion for the
            # full trace.
            # BUG FIX (issue #2232): same `\??` insertion as Branch A above
            # -- this zero-prefix branch is exactly where GitGalaxy misses
            # `.d.ts`-style optional interface method signatures like
            # `copy?(source: Uri): void;`, since interface members carry no
            # public/private/etc. modifier to route them through Branch A
            # instead. Same zero-whitespace-before-`?` placement, same
            # ternary-collision reasoning.
            # BUG FIX (issue #2279): Split the zero-prefix branch to safely
            # allow bodyless constructors. If we make the return type
            # optional for ALL identifiers here, it falsely matches bare
            # function calls (like `next();`) because they also end in
            # `;`. By strictly requiring `constructor` for the
            # optional-return-type case, we match ambient
            # `constructor(x: number);` without breaking function calls.
            r"(?:^[ \t]*|(?<=[,{])[ \t\n]*)(\bconstructor\b)(?=\??[ \t\n]{0,50}(?:<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]{0,50}\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)[ \t\n]{0,50}(?:(?::[^{;]{0,200})?[ \t\n]{0,50}(?:=>[ \t\n]{0,50})?\{|[ \t\n]{0,50};))"
            r"|"
            # BUG FIX (issue #2276): same conditional-exclusion fix as
            # Branch A above, mirrored here since this branch carries
            # its own copy of the same reserved-keyword shield -- see
            # that branch's comment for the full rationale. Combined
            # with #2277's widened anchor and #2279's `constructor`
            # split (above) during merge conflicts between all three --
            # every change applies to the same branch, independently of
            # the others, so `constructor` is added to this branch's own
            # exclusion list (it's handled by its own alternative above)
            # alongside the catch/return/throw conditional exclusion.
            # #2464: the generic step-over here is `=>`-tolerant (`=>` and a
            # lone `=` are explicit tokens, `>` closes only when not part of
            # `=>`) so a bodyless overload signature whose type-parameter list
            # itself contains a function type -- `createInstance<Ctor extends
            # new (...args: any[]) => unknown, R extends InstanceType<Ctor>>
            # (...): R;` (vscode/instantiationService.ts:117) -- is matched
            # rather than truncated at the `>` of `=>`. Alternatives stay
            # mutually exclusive on their first char (`=>` vs `=(?!>)` vs
            # `[^<>=]` vs `<`), so still linear (Rule 11). The mandatory
            # `:Type;` / `{` terminator below keeps a bare generic call
            # statement (`useCallback<() => void>(cb);`) from matching.
            # #2539: same conditional `with` exclusion as Branch A -- see its comment.
            # #5503: a line right after one ending in `?` or `:` is a ternary branch
            # (`cond ?\n  f(a)\n  : g(b);`), not a definition: the `:Type;` terminator
            # below would read the alternate as a return type. Fixed-width lookbehinds.
            # A comment line between the `?` and the call is blanked to spaces, so a
            # blank line indented by 4..40 columns is skipped too (still fixed-width).
            r"(?:^(?<![?:]\n)(?<![?:]\r\n)"
            + "".join(rf"(?<![?:]\n[ ]{{{n}}}\n)" for n in range(4, 41, 4))
            + r"[ \t]*|(?<=[,{])[ \t\n]*)(?!(?:class|interface|enum|if|for|while|switch|new|typeof|function|yield|await|void|constructor)\b|type\b(?![ \t\n]*\()|catch\b[ \t]*\([^()]*\)[ \t]*\{|(?:catch|return|throw|with)\b[ \t\n]+(?:\(|<))(\[[^\]]+\]|[#]?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?=\??[ \t\n]{0,50}(?:<(?:=>|=(?!>)|[^<>=]|<(?:=>|=(?!>)|[^<>=])*>)*>)?[ \t\n]{0,50}\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)[ \t\n]{0,50}(?:(?::[^{;]{0,200})?[ \t\n]{0,50}(?:=>[ \t\n]{0,50})?\{|:[^{;]{0,200}[ \t\n]{0,50};))"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # =====================================================================
        # [ THE VERTICAL MODIFIER SHIELD (TYPESCRIPT) ]
        # TypeScript allows modifiers like `export`, `default`, and `abstract`
        # to appear in various orders and across multiple lines.
        # FIX: Grouped the modifiers into a flexible, bounded set `(?:(?:export|default|abstract|declare)[ \t\n]+){0,4}`.
        # Upgraded all internal spaces to `[ \t\n]+` to seamlessly leap over vertical gaps.
        # =====================================================================
        # BUG FIX: the extends/implements capture required whitespace
        # immediately after the class-name capture, but a generic class
        # declaration (`class Foo<T> extends Bar<T>`) has `<T>` there
        # instead -- the optional extends/implements group silently never
        # fired for any generic class, a very common TypeScript pattern.
        # Added an optional `<...>` step-over between the name and the
        # extends/implements check.
        # BUG FIX (Rule 11, epic #813/#815): that step-over was flat
        # (`<[^>]*>`), which truncates at the FIRST `>` -- a one-level-
        # nested generic bound (`class Foo<T extends Comparable<T>>
        # extends Bar {`, a common realistic pattern) left a stray `>`
        # unconsumed right before the real `extends` clause, silently
        # losing the entire extends/implements capture (group 2) even
        # though the class NAME itself still matched fine. Widened to
        # the established one-level-nesting idiom used elsewhere in
        # this file.
        # BUG FIX (#1348): the modifier group was missing `const`, so
        # TypeScript's compile-time-only `const enum Foo {` / `export
        # const enum Foo {` form (common in vscode/assemblyscript/the
        # typescript compiler itself) never matched at all -- `const`
        # isn't a recognized modifier and isn't the mandatory
        # `class|enum|interface` keyword either, so the whole rule
        # failed to fire. Adding `const` here can't introduce new false
        # matches on unrelated `const x = ...` statements: the entity
        # keyword is still mandatory immediately after the modifier
        # run, so a plain `const` declaration (no literal `class`/
        # `enum`/`interface` token following) still doesn't match.
        "class_start": re.compile(
            r"^[ \t]*(?:(?:export|default|abstract|declare|const)[ \t\n]+){0,4}(?:class|enum|interface)[ \t\n]+(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:[ \t\n]*<(?:[^<>]|<[^<>]*>)*>)?(?:[ \t\n]+(?:extends|implements)[ \t\n]+([a-zA-Z_$][\w_$, \t\n]*))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # #11121: `assert(` / `console.assert(` is the runtime guard, safety's (test contract C1); `function assert(` declares one.
        # #11123: a region is the KEYWORD before its block or the `.catch(` handler (javascript's shape, #9930), and `is` /
        # `asserts` is a type predicate only in return-type position (`): x is T`), not a word in prose.
        "safety": re.compile(
            r"(?<![.$\w])(?:try|finally)(?=[ \t\r\n]{0,40}\{)"
            r"|(?<![.$\w])catch(?=[ \t\r\n]{0,40}(?:\([^()]{0,120}\)[ \t\r\n]{0,40})?\{)"
            r"|\.catch(?=[ \t\r\n]{0,40}(?:<[^<>()\n]{0,80}>)?\()"
            r"|\b(?:satisfies|Object\.freeze|z\.(?:string|object|parse)|v\.(?:string|parse))\b"
            # the process-level failure handlers (javascript, #9847)
            r"|\bprocess\.(?:on|once)\([ \t]*['\"](?:uncaughtException(?:Monitor)?|unhandledRejection)['\"]"
            r"|\b(?:Array\.isArray|Number\.(?:isFinite|isNaN|isInteger|isSafeInteger)|Object\.hasOwn)\b|\?\?|\?\.(?!\d)"
            r"|(?:\)[ \t\r\n]{0,20}:|=>)[ \t\r\n]{0,20}"
            r"(?:asserts[ \t]{1,20}[A-Za-z_$][\w$]{0,60}(?:[ \t]{1,20}is\b)?|[A-Za-z_$][\w$]{0,60}[ \t]{1,20}is\b)"
            r"|\bassert(?<!function assert)(?:<[^<>()\n]{0,80}>)?[ \t]*\("
            + _TS_NOT_DECL
            # #12186: javascript's global non-finite checks and shared forms
            + r"|(?<![.$\w])is(?:NaN|Finite)\("
            + _TS_NOT_DECL
            + _JS_SAFETY_SHARED
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Force unwrapping, any, and linter bypasses.
        "safety_bypasses": re.compile(
            r"\b(any)\b|as\s+any|!\s*[;,\n)\]\.]|!\.|@ts-ignore|@ts-expect-error|@ts-nocheck|eslint-disable|as\s+unknown\s+as|<any>"
            # #12170: a definite-assignment assertion (`let db!: Db`), an empty `catch` body and a no-op `.catch(() => {})`
            r"|(?<=[\w$])!(?=:[ \t]*[A-Za-z_{(\[])"
            # #10807 (ruling 2026-12-28), as Java's `(T)x`: a cast to a type parameter (one capital) or to a generic
            # type. Not an alias (`* as T`, `{ A as T } from`), a mapped key (`as K]:`) or the tail of `as unknown as`.
            r"|(?<!\*\s)(?<!\bas[ \t]unknown[ \t])(?<!\bas[ \t]any[ \t])\bas[ \t]+(?:"
            r"[A-Z][0-9]?(?![\w$.<])(?![ \t]*\][-+]?\??:)"
            r"(?!(?:\s*+,\s*+[\w$]++(?:\s++as\s++[\w$]++)?){0,40}+\s*+(?:,\s*+)?\}\s*+from\b)"
            r"|(?:[\w$]{1,80}\.){0,4}[A-Z]\w{0,80}<(?![ \t]*unknown[ \t]*>)(?=[^<>\n]))"
            r"|\bcatch\b[ \t\n]*+(?:\([^()]*\))?[ \t\n]*+\{[ \t\n]*+\}"
            r"|\.catch\([ \t\n]*+(?:async[ \t\n]++)?(?:function[ \t\n]*+\*?[ \t\n]*+[\w$]*+[ \t\n]*+\([^()]*\)|\([^()]*\)[ \t\n]*+=>|[\w$]++[ \t\n]*+=>)[ \t\n]*+\{[ \t\n]*+\}[ \t\n]*+\)"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and catastrophic vulnerabilities. EXCLUDES TODO (debt) and console.log (print).
        # #2878 contract C2: innerHTML/outerHTML count as the assignment sink, not a read or a
        # method named innerHTML; `debugger` is the statement, not `'./debugger'`; C5 alert is output.
        # #12170: the javascript rule.
        "high_risk_execution": re.compile(
            _JS_RISK,
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        # #8868: same operative-form rule as javascript (bare `path`/`http`/`sql`/`database` are everyday words)
        "io": re.compile(
            # #2841 contract C1; #8863 (family validity): operative forms only. `path.join` / `path.dirname` are string
            # arithmetic, not I/O (the oracle never counts them), and a bare `fs` word matched property and parameter
            # names. The facilities fire as a call or member access; the bare node-fs read/write names fire as calls.
            r"(?<![\w$])(?:fetch\s*\(|fs\.|axios\b|XMLHttpRequest\b|(?:localStorage|sessionStorage)\.|indexedDB\.|document\.cookie\b|child_process\b)"
            r"|\bhttps?\.(?:get|request|createServer|Agent|globalAgent)\b"
            r"|\brequire\(\s*['\"](?:https?|net|dgram|dns|tls|fs)['\"]\s*\)"
            r"|(?<!function )\b(?:readFile|writeFile|createReadStream|createWriteStream)(?:Sync)?\s*\("
            # #12170: node's socket, datagram and DNS openers, a WebSocket or server-sent stream, the beacon API (javascript,
            # #12184), and a SQL text or statement sent through a pool, client or connection
            r"|\b(?:net|tls)\.(?:connect|createConnection|createServer)\b|\bdgram\.createSocket\b"
            r"|\bdns\.(?:promises\.)?(?:lookup|reverse|resolve\w{0,8})[ \t]*\(|\bnew[ \t]+(?:EventSource|WebSocket)\b|\bsendBeacon[ \t]*\("
            r"|(?:[pP]ool|[cC]lient|[cC]onn(?:ection)?|\b[dD][bB]|\bpg|[sS]ql)\.query[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
        # Captures explicit exports and public visibility.
        # BUG FIX #2730 (api contract): a bare `\bexport|public|module.exports|exports.\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # `export` stays bare -- it is a declaration keyword in its own
        # right and cannot appear anywhere else -- while `public` (a class
        # member / parameter-property modifier, and a legal property name)
        # gets the anchor. Measured: 3730 crucible matches before, 3726
        # after; the four dropped were the string `"public"` and a
        # `case "public":` in a compiler that parses the keyword.
        "api": re.compile(
            r"\b(?:export|module\.exports|exports\.)\b"
            r"|\bpublic[ \t\n]+(?:(?:static|readonly|abstract|override|async)[ \t\n]+){0,4}"
            r"(?:get\b|set\b|[" + ID_START + r"$#][" + ID_CONTINUE + r"$]*[ \t\n]*[(:?<=;,])"
            r"|@(Controller|Resolver|Get|Post|Put|Delete)\b"
            # #4108 probe: an Express/Koa/Fastify route registration declares an endpoint without `export`.
            r"|\b(?:app|router|server|api|fastify)\.(?:get|post|put|patch|delete|all)[ \t]*\([ \t]*[`'\"/]"
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const (Immutability).
        # BUG FIX: `.current =`, `.set(`, `.delete(`, and `.add(` shared a
        # trailing `\b` with word-ending siblings (push/pop/...), but all
        # four end in `(` or `=` (non-word) -- `\b` right after can only
        # fire if the next char happens to be a word character, never true
        # for the realistic forms (`myRef.current = value` -- space after
        # `=`; `myMap.set('key', v)` -- quote after `(`). These four are
        # already self-delimited by their leading `.`, so pulled out of
        # the shared boundary group entirely.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # Same shape as javascript: `let`/`var`/`const` declare, a bare `this.` reads,
            # `=` directly followed by `{`/quote is a TSX attribute.
            # #11125: statement starts also cover `else x =`, `case A: x =`, `for (i =`, `!(x =` and the
            # comma after `i++,`. The lvalue may be headed by a cast or a call: `(x as T).y =`, `get(k).y =`.
            # Each keyword branch leads with its literal (`else(?<=\belse)`, not `\belse`) so the regex engine
            # skips it on the first character: with `\b` first this rule pushed checker.ts past CI's 60 s fuse.
            r"(?:(?:^|[;{})])|else(?<=\belse)(?=[ \t])|default:(?<=\bdefault:)|case(?<=\bcase)[ \t][^\n:?]{1,80}:|for(?<=\bfor)[ \t]?\(|!\("
            r"|,(?<=\+\+,)|,(?<=--,))[ \t]*"
            + _LVALUE
            + r"[ \t]*(?:[-+*/%&|^]|\*\*|<<|>>>?|&&|\|\||\?\?)?=(?![=>{\"'`])(?![^\n(]{0,300},[ \t]*$)"
            r"|[\w)\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[A-Za-z_$(]"
            # #11125: writes in expression position. A spaced compound assignment is never a declaration
            # or a default (the space keeps regex literals `/[^=]+=/` out); a plain `=` counts after
            # `return`, `=>` (not a function type's default), `|| (` / `&& (` / `?? (` and `if (` / `while (`.
            r"|(?<=[\w$)\]][ \t])(?:\*\*|<<|>>>?|&&|\|\||\?\?|[-+*/%&|^])=(?!=)"
            r"|(?:\breturn[ \t]|=>(?![ \t]*(?:void|boolean|string|number|any|unknown|never|object)\b)(?=[ \t]*[a-z_$])"
            r"|(?:\|\||&&|\?\?)[ \t]*\(|\b(?:if|while)[ \t]*\((?:[ \t]*\()?)"
            r"[ \t]*[" + ID_START + r"$][" + ID_CONTINUE + r"$]*"
            r"(?:\??\.[" + ID_START + r"$][" + ID_CONTINUE + r"$]*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*=(?![=>])"
            # #11125: the second write of a chain (`a = b = c`): a target between two `=`.
            r"|(?<==[ \t])(?<![=!<>]=[ \t])" + _LVALUE + r"[ \t]*=(?![=>])"
            # `delete obj.k` / `delete obj[k]` / `delete (x as any).k`
            r"|delete(?<=\bdelete)[ \t]+(?:\([^()\n]{1,120}\)|" + _NAME + r")(?=!?(?:\??\.|\[))"
            # #9843: a destructuring swap `[a, b] = [b, a]` writes both names
            r"|(?:^|[;{})])[ \t]*\[[^\]\n]{0,80}\][ \t]*=(?![=>])"
            r"|\bsetState[ \t]*\("
            # Owner ruling 2026-12-02 (Q4): the DOM Node child-list mutators are writes too, as in javascript.
            r"|\.(?:push|pop|shift|unshift|splice|sort|reverse|fill|copyWithin|set|delete|add|clear"
            r"|removeChild|replaceChild|appendChild|insertBefore)[ \t]*\("
            # #12170: a DataView or Buffer field write and an atomic write store into an existing buffer
            r"|\.set(?:Big)?(?:Uint|Int|Float)(?:8|16|32|64)[ \t]*\(|\.write(?:Big)?(?:U?Int|Float|Double)(?:8|(?:16|32|64)?(?:LE|BE))[ \t]*\("
            r"|\bAtomics\.(?:store|add|sub|and|or|xor|exchange|compareExchange)[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # BUG FIX (Engine Rule 12, Comment-Style Completeness): typescript
        # is `standard_block` (both `//` and `/* */` are real comment
        # styles), but this only ever checked `//` -- a block-commented-out
        # function/class (`/* function foo() {} */`) was invisible.
        "dead_code": re.compile(
            commented_keyword_statement("function|class|return|export|import", paren_keywords="if|for|while")
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/**` and the JSDoc/TSDoc tags (`@param`,
        # `@return`, ...) were independent alternatives, so one doc block
        # counted doc proportional to its tag density. Block form first
        # (bounded 0,15000 chars non-greedy span, the #2658 shape); bare
        # tags stay last so a tag outside any doc block still counts. No
        # corpus movement -- the rosetta corpus only plants one of
        # {marker, tag} for this language.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@throws|@deprecated|@typedef|@type|@template|@callback"
        ),
        # 14. test (Testing & Assertions)
        # #11121: the JavaScript rule's forms (#9936: `describe` / `it` / `test` and the `x` spellings with any modifiers
        # chained, opened by `(` or the tagged `.each` table; the `assert.x(` chain; `cy.`). The bare `assert(` is safety's (C1).
        # A hook, `expect` or declaration word counts only as a root call: `re.test(`, `global.afterEach` and a method header
        # (`async expect(p: P): Promise<R> {`) are none of them. `vi.` is vitest's object.
        "test": re.compile(
            r"\b(?=[abcdeijptvx])(?:"  # every form opens a word with one of these: skip other positions cheaply
            # #12198: a runner control (`jest.setTimeout(`, `vi.useFakeTimers(`) is not a site; a member call of `jest` / `vi` is one
            # site with the rest of its statement (javascript's forms)
            r"jest\b(?!\." + _JS_RUNNER_CONTROL + r")" + _JS_CHAIN_REST + r"|vitest\b|(?<![.\w$])cy\."
            r"|(?<![.\w$])vi(?=\.[\w$])(?!\."
            + _JS_RUNNER_CONTROL
            + r")"
            + _JS_CHAIN_REST
            + r"|(?<![.\w$])"
            + _TS_NOT_MEMBER
            + r"(?:beforeEach|afterEach|beforeAll|afterAll|expect|playwright)[ \t]*\("
            + _TS_NOT_DECL
            + r"|(?<![.\w$])"
            + _TS_NOT_MEMBER
            + r"(?:x?describe|x?it|x?test)(?:\.(?:only|skip|todo|each|concurrent|sequential|shuffle|failing|fails"
            r"|(?:runIf|skipIf|todoIf)\([^()\n]*\)))*[ \t]*(?:`|\(" + _TS_NOT_DECL + r")"
            r"|(?<![.\w$])expect\.|(?<![.\w$])assert[ \t]*\.)|" + _JS_TEST_DOUBLES
        ),
        # --- PHASE 3: SPECIALIZED SENSORS (Architecture & Hidden Complexity) ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(_JS_CONCURRENCY),
        # 16. ui_framework (UI / View Components)
        # #8011: a capitalised `<Foo` is JSX only with an attribute, a self-close or a closing tag;
        # `<Foo>expr` alone is an old-style type assertion (`<NamedTypeNode>factory.create()`).
        "ui_framework": re.compile(
            # #2898: `<[A-Z]\w+` also matched generic type arguments (Array<Foo>,
            # <ModifierLike>). A generic always follows an identifier; a JSX element
            # never does -- the not-word lookbehind separates them.
            r'(?<!\w)<[A-Z][\w.]*(?=\s+[\w-]+\s*=|\s*/>)|</[A-Z][\w.]*\s*>|className=|use(?:State|Effect|Context|Reducer|Ref|Memo|Callback|Transition|Id)|props\.|this\.state|@Component|@Injectable|document\.(?:getElementById|querySelector)|["\']use\s+(?:client|server)["\']'
            # #12170: the document tree built, searched or changed, and a custom element registered
            r"|\bdocument\.(?:createElement(?:NS)?|createTextNode|createDocumentFragment|getElementsBy\w{1,20})[ \t]*\("
            r"|\.(?:appendChild|removeChild|replaceChild|replaceChildren|insertBefore|insertAdjacent(?:HTML|Element|Text)|attachShadow)[ \t]*\("
            r"|\.classList\.(?:add|remove|toggle|replace)[ \t]*\(|(?<![sS]pan)\.(?:set|remove|toggle)Attribute(?:NS)?[ \t]*\("
            r"|\.(?:innerHTML|outerHTML|innerText|textContent)[ \t]*\+?=(?!=)|\bcustomElements\.define[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8863: anonymous callables only -- every value arrow (single-parameter and expression-bodied too) and anonymous
        # `function (`. A type-level `(a: A) => B` follows `:` `|` `&` `?` `<` and is skipped, as is the unit's own
        # leading arrow (`(?!\A)`): the function being measured is not a closure inside itself.
        "closures": re.compile(
            r"(?!\A)(?:(?<![:|&?<]\s)(?<![:|&?<])\((?:[^()]|\([^()]*\))*\)|(?<![\w$.)])[\w$]+)[ \t]*=>"
            r"|(?!\A)\bfunction\s*\*?\s*\("
        ),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract corollary 3: `self` and `global` are everyday
            # identifiers (`const self = this`, assemblyscript's `let global =
            # <Global>element` -- every crucible hit); the unambiguous handle is
            # `globalThis.`.
            r"\b(?:window|document|navigator|globalThis)\.(?=[\w$])|\bprocess\.env\b|\bimport\.meta\.env\b"
            # #10807: an ambient binding. `declare var` at column 0, and an indented declaration only as a direct
            # member of `declare global { }` (the `ts_declare_global` scope filter). The header is not a hit (C4).
            r"|^declare[ \t]+(?:var|let|const(?![ \t]+enum\b))(?=[ \t]+[\w$\[{])"
            r"|^[ \t]+(?:declare[ \t]+)?(?:var|let|const(?![ \t]+enum\b))(?=[ \t]+[\w$\[{])",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        # #8863: a decorator opens a statement, a parameter or an argument list; `@` inside a word, a template literal or
        # a doc tag is not one. `@${` is a template literal's placeholder after a `}` (`__@${a}@${b}`), never a decorator.
        "decorators": re.compile(r"(?:^|[(,;{}])[ \t]*@(?!\$\{)[A-Za-z_$][\w$.]*(?:\([^)]*\))?", re.M),
        # 20. generics (Generics / Type Parameters)
        "generics": re.compile(
            # #8010: bare `extends` (class/interface heritage) is not generic; only a conditional type
            # (`T extends U ? X : Y`) counts here. Constraints (`<T extends U>`) match the `<...>` branch.
            # #11123: a list opening on a built-in type (`Promise<string>`) or a namespace (`<vscode.Task>`) is glued to its name
            r"(?<=[\w$])<(?:(?:string|number|boolean|void|any|unknown|never|object|symbol|bigint|null|undefined"
            r"|[iu](?:8|16|32|64)|[iu]size|f32|f64)\b[ \t]*+(?:[>,\[]|[|&](?![|&]))|(?:[a-z]\w*+\.)++[A-Z]"
            # #11123: a list opening on an object or tuple type, `typeof`, `this[..]` or a `__Name`
            r"|\{|\[|typeof\b|this\[|_\w*+[>,])|"
            # #11123: a `<` not glued to a name opens a list only before `(` (a generic arrow or signature); before
            # anything else `<Foo>x` is a cast (explicit_casts' construct)
            r"(?<=[\w$])<\s*[A-Z][^>]{0,500}+>|"
            r"<(?=\s*[A-Z](?:=>|[^<>=]|=(?!>)|<(?:=>|[^<>=]|=(?!>)){0,200}+>){0,300}+>[ \t]*\()|"
            # #12132: `keyof` derives a type without a list, and a utility name counts only with its `<`: one hit, not two.
            r"\bextends\b(?=[^\n;{]*\?)|\binfer\b"
            r"|\b(?:Omit|Pick|Partial|Record|Required|Awaited|ReturnType|Parameters|NonNullable)<"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:map|filter|reduce(?:Right)?|flatMap|some|every|find(?:Last)?(?:Index)?|forEach|groupBy)\s*\("
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195: `Math.` shares javascript's `JS_MATH_CALL` (its utilities are sites in no language, ruling 2026-12-28).
        "scientific": re.compile(
            # #12170: javascript's arms (#12195): the floating typed arrays, WebGL / WebGPU, three.js, d3 and Chart.js called or
            # imported. A bare word `random` (a parameter, a property) is no call.
            JS_MATH_CALL + r"|\b(tf\.|THREE\.|d3\.|gl-matrix)\b|(?<![\w.$])(?<=new )Float(?:16|32|64)Array\b"
            r"|\bgetContext[ \t]*\([ \t]*[\"'`](?:webgl2?|experimental-webgl|webgpu)[\"'`]|\bnavigator\.gpu\b"
            r"|\bnew[ \t]+Chart[ \t]*\("
            r"|\b(?:from|import|require)[ \t]*(?:\([ \t]*)?['\"`](?:three|d3(?:-[\w-]{1,30})?|chart\.js)(?=['\"`/])"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # BUG FIX: `.bind(`, `.call(`, `.apply(` shared a trailing `\b`
        # with word-ending siblings, but end in a literal `(` -- broke
        # on the truly-empty-argument call form (`foo.bind()`), where
        # the next char after `(` is `)`, not a word char. Already
        # self-delimited by their leading `.`; pulled out of the group.
        # #12170: the javascript rule.
        "reflection_metaprogramming": re.compile(_JS_REFLECTION),
        # hardware_bridge / cryptography (#4108): typescript imports the same packages as its
        # javascript superset (`import * as crypto from 'crypto'`); the rules were never wired here.
        "hardware_bridge": JS_HARDWARE_BRIDGE,
        "cryptography": JS_CRYPTOGRAPHY,
        # --- AI & LLM SDK SENSORS (GLOBAL_, see #322) ---
        "llm_api": JS_LLM_API,
        "llm_orchestrator": JS_LLM_ORCHESTRATOR,
        "llm_vector_store": JS_LLM_VECTOR_STORE,
        "ml_traditional": None,  # stated absence: no js/ts scikit-learn (#4251)
        "dl_frameworks": JS_DL_FRAMEWORKS,
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            # #2875: bounded lazy scan (see javascript); no crucible change.
            # #3641: side-effect `import "x";` is its own statement (see javascript).
            r"(?<![^\n;{}])[ \t]*import\b[ \t\n]{0,200}['\"][^'\"\s]+['\"]"
            r"|\b(?:import(?:\s+type)?|export(?:\s+type)?)\b"
            r"(?:(?!\n[ \t]{0,200}import[ \t]{0,200}['\"])[^;]){0,2000}?\bfrom\b"
            r"|\brequire\s*\(|\bimport\s*\(",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (TYPESCRIPT) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, this regex was anchored to the start of the
            # line `^[ \t]*`. While this perfectly prevented the engine from hallucinating
            # commented-out imports (`// import { x }`), it completely blinded the import policy gate
            # to dynamic/inline execution. If an attacker tucked an import inside a function
            # (e.g., `const payload = require('malware')` or `await import('trojan')`),
            # it sailed right past the sensors.
            #
            # THE FIX: The `^` anchor has been stripped. We now rely on the `\b` word
            # boundary to find the keywords anywhere in the file. (Note: The engine's
            # optical comment-stripper runs BEFORE this regex, naturally preventing the
            # commented-out hallucination issue without needing strict line anchors).
            #
            # [ THE VERTICAL DESTRUCTURING SHIELD ]
            # We retain `[ \t\n]+` to safely leap across massive vertical multi-line
            # destructured imports: `import type \n { \n ASTNode \n } \n from`
            #
            # BUG FIX (epic #813/#815): side-effect-only imports
            # (`import "./styles.css";`, extremely common for CSS/
            # polyfill imports) have no `from` keyword and no parens at
            # all -- neither of the two alternatives above matched them.
            # Added a third alternative for bare `import "path";`.
            #
            # #3641: that alternative is read only at a statement position (line start, or after
            # `;` `{` `}`): unanchored it read `, ` out of `['import', 'export']`. The scan to
            # `from` neither starts on a side-effect import nor crosses a line that opens one
            # (semicolon-free code lost it). A constant template, `import(`x`)` / `require(`x`)`
            # (no `${`, closed by `)` or `,`), is a static specifier too.
            # =====================================================================
            r"\b(?<![$#.])(?:import(?![ \t\n]{0,200}['\"])(?:[ \t\n]+type)?|export(?:[ \t\n]+type)?)\b"
            r"(?:(?!\n[ \t]{0,200}import[ \t]{0,200}['\"])[^;])*?\bfrom[ \t\n]*['\"]([^'\"]+)['\"]"
            r"|\b" + _LOADER_CALL + r"[ \t\n]*\(" + _ARG_GAP + r"[ \t\n]*['\"]([^'\"]+)['\"]"
            r"|(?<![^\n;{}])[ \t]*import\b[ \t\n]{0,200}['\"]([^'\"\s]+)['\"]"
            r"|\b" + _LOADER_CALL + r"[ \t\n]{0,200}\(" + _ARG_GAP + r"[ \t\n]{0,200}`([^`$\s]+)`[ \t\n]{0,200}[,)]"
            # #10124: the test framework's loaders read a file at run time: `jest.requireActual('./m')`,
            # `jest.requireMock`, `vi.importActual`, `vi.importMock`, `vi.requireActual`. (`jest.mock` only names one.)
            r"|(?<![\w$#.])" + _TEST_LOADER + r"[ \t\n]{0,200}\(" + _ARG_GAP + r"[ \t\n]{0,200}['\"]([^'\"]+)['\"]"
            # #10124: a worker is a file load with no import keyword: `new Worker(new URL('./w.js', import.meta.url))`
            # (and SharedWorker), and `importScripts('./w.js')` inside one. A bare specifier is read as written.
            r"|\bnew[ \t\n]+(?:Shared)?Worker[ \t\n]*\([ \t\n]*new[ \t\n]+URL[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*['\"]([^'\"]+)['\"][ \t\n]*,[ \t\n]*import\.meta\.url"
            r"|(?<![\w$#.])(?:(?:self|globalThis)\.)?importScripts[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*((?:'[^'\n]{1,500}'|\"[^\"\n]{1,500}\")(?:[ \t\n]{0,50},[ \t\n]{0,50}(?:'[^'\n]{1,500}'|\"[^\"\n]{1,500}\")){0,50})"
            # #10124: `createRequire(import.meta.url)('./x')`, the immediate call, is a require load.
            r"|(?<![\w$#.])createRequire[ \t\n]*\((?:[^()\n]|\([^()\n]{0,200}\)){0,300}\)[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*['\"]([^'\"]+)['\"]"
            # #10124: the same loaders and `require` with type arguments. The specifier is read in a lookahead,
            # so an `import("./t")` inside the type arguments is still found.
            r"|(?<![\w$#.])(?:require|"
            + _TEST_LOADER
            + r")(?="
            + _TYPE_ARGS
            + r"[ \t\n]{0,50}\("
            + _ARG_GAP
            + r"[ \t\n]{0,200}['\"]([^'\"\n]{1,500})['\"])",
            re.M,
        ),
        "_named_token_capture": re.compile(
            r"(?:import(?:[ \t\n]+type)?|export(?:[ \t\n]+type)?)\s+\{([^}]+)\}",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 colon-less `Created by` matched vscode's prose eleven times; `author: T;` interface fields are not tags
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX: adjacent unbounded quantifiers with overlapping
        # character sets (`\d+` next to `[^\]]*`) -- the same ReDoS
        # shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, and scheme earlier in this
        # epic. Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        "ssr_boundaries": re.compile(
            r"\b(getServerSideProps|getStaticProps|generateStaticParams|LoaderFunction|ActionFunction|getInitialProps|hydrateRoot)\b"
            # #12170: the contract's other forms (`'use client'`, a string literal, is masked for this family): a render-mode export, SvelteKit's typed load
            # hooks, react-dom/server's render calls and an Express template render (its first argument is the view's name)
            r"|\bexport[ \t]+const[ \t]+(?:dynamic|dynamicParams|revalidate|fetchCache|runtime|prerender|ssr|csr)[ \t]*(?::[^=\n]{1,60})?="
            r"|:[ \t]*(?:Page|Layout)(?:Server)?Load\b"
            r"|\b(?:renderToString|renderToStaticMarkup|renderToPipeableStream|renderToReadableStream|renderToNodeStream)[ \t]*\("
            r"|\b(?:res|response|reply)\.render[ \t]*\([ \t]*[\"'`]"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #2899: the short generic words anchored to their method-call form -- bare
        # `emit` was the typescript compiler's own emit pipeline (9/file), and bare
        # on/once/off matched prose and identifiers.
        # #12170: a construction or a call, not the class named in an import or a type; the broker, channel and producer forms
        # are javascript's (#12196).
        "events": re.compile(
            r"\.emit\s*\(|\b(?:dispatchEvent|dispatch|publish|postMessage)[ \t]*\("
            + _TS_NOT_DECL
            + r"|\bnew\s+(?:[\w$]+\.)*(?:EventEmitter|EventTarget|BroadcastChannel|MessageChannel)\b"
            r"|\bnew\s+(?:[\w$]+\.)*(?:Kafka|PubSub|SQSClient|SNSClient|EventBridgeClient)[ \t]*\("
            r"|\b(?:amqp|amqplib|mqtt|nats)\.connect[ \t]*\(|\b(?:diagnostics_channel|dc)\.channel[ \t]*\("
            r"|\.(?:bindQueue|bindExchange|sendToQueue|emitAsync)[ \t]*\("
            r"|\b\w{0,30}[pP]roducer\w{0,30}\.(?:send|sendBatch)[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            # #10697: an injection annotation, a DI library name, or a call on a container receiver. Bare `resolve` /
            # `register` / `Container` are ordinary words (Promise resolvers, path.resolve, serviceWorker.register).
            r"@\s*Inject(?:able)?\b|\b(?:inversify|tsyringe)\b|\bnew\s+Container\s*\("
            r"|\b\w*[Cc]ontainer\s*\.\s*(?:register|resolve|bind|rebind|load)\w{0,20}\s*\("
        ),
        # 34. macros
        "macros": None,  # TypeScript uses transformer plugins/pre-processors, not standard inline macros.
        # 35. pointers
        "pointers": None,  # Managed memory environment.
        # 36. memory_alloc
        # #2898: `new <AnyCapitalized>` counted every object construction (new Error,
        # new Promise). The registry reads memory_alloc as UNMANAGED allocation only
        # (java/kotlin/scala/dart precedent: Arena/memScoped/ffi.Allocator, honest 0s).
        "memory_alloc": re.compile(
            _JS_MEMORY_ALLOC + r"|\bnew[ \t]+Array<[^()\n]{1,80}>[ \t]*\(" + SIZED_ARG  # #12170: `new Array<T>(n)`
        ),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(_JS_TELEMETRY),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        "debug_prints": re.compile(_JS_DEBUG_PRINTS),  # #12170: javascript's call forms (#9930, #12193)
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #9458: `* as X` and a brace alias (`{ A as B }`, `export { X as Y }`) rename a binding, not a value.
            # #9459: `<T>` before `extends` / `implements` / ... closes a type-argument list, not a `<T>value` cast.
            r"(?<!\*\s)\bas\s+[A-Z]\w*(?!\w*+(?:\s*+,\s*+[\w$]++(?:\s++as\s++[\w$]++)?)*+\s*+(?:,\s*+)?\}\s*+(?:from\b|;|$))"
            r"|<\s*[A-Z]\w*\s*>\s*(?!(?:extends|implements|in|is|as|keyof|infer|satisfies|instanceof)\b)[a-zA-Z_]"
            # #11123: a conversion call is a cast too, the same calls JavaScript counts
            r"|"
            + _JS_CONVERSION_CALL
            # #12170 (ruling 2026-12-28), #12203: value to text, text to a date and the other conversion methods
            + r"|"
            + _JS_CONVERSION_METHOD
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            + r"|"
            + _JS_BYTES_TEXT,
            re.M,
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(
            # #12170: javascript's call forms (#9930, #12185): `controller.abort()` cancels a request and `throw` as a key is no raise
            r"(?<![.$])\bthrow\b(?![ \t]*[:,;)}\].=?])"
            + _NOT_DECL
            + r"|(?<![.$])\babort[ \t]*\("
            + _TS_NOT_DECL
            + r"|\bprocess\.(?:exit|abort)\b"
            + _NOT_DECL
            + r"|(?<![.$])\b(?:(?:chai\.)?(?:assert(?:\.strict)?|expect)\.fail|Deno\.exit)[ \t]*\("
            # #12185: bare names that count only when imported (detector `imported_ending_call`)
            r"|(?<![.$\w])(?:exit|fail|unreachable)[ \t]*\(" + _TS_NOT_DECL
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #8863: a call -- `delay` is also a parameter, a getter and a property name.
        "thread_sleeps": re.compile(
            r"(?<!get )(?<!set )(?<!function )\b(?:sleep|delay|setTimeout|setInterval|setImmediate)\s*\(|\bAtomics\.wait(?:Async)?\s*\("
            # #12170: Prioritized Task Scheduling's timed wait, and RxJS `timer(5000)`
            r"|\bscheduler\.wait[ \t]*\(|(?:(?<![\w$.])|\brxjs\.)timer[ \t]*\([ \t]*\d"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8866: a ">>" closing a generic list is not a shift
        # #8863: `&` / `|` (and `&=` / `|=`) between value operands -- a type-level `A | B` / `A & B` is not a bitwise
        # operator: `null` / `undefined` / primitive-type operands and two bare PascalCase names (a union of types) are skipped.
        "bitwise_ops": re.compile(
            r"<<|(?:(?<=[\s)\]])>>|(?<=\w)>>(?=\w))|\^|~"
            # `[A-Z](?=\w*[a-z])\w*+`: a PascalCase word read once, not split at each lower-case letter (#3641)
            r"|(?:(?<![\w.$])(?!(?:[A-Z](?=\w*[a-z])\w*+|[A-Z])[ \t]+[&|][ \t]+(?:[A-Z](?=\w*[a-z])\w*+|[A-Z])(?![\w.(]))[\w$.]+|[)\]])[ \t]+[&|]=?"
            r"(?=[ \t]+(?!(?:null|undefined|void|never|unknown|any|string|number|boolean|object|bigint|symbol|true|false)\b)[\w(~!$])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(_JS_SYNC_CALLS),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"\breadonly\b|\bObject\.(?:freeze|seal)\b|\bas[ \t]+const\b"
        ),  # #2772 C1: `const` is the ordinary binding; `readonly`, `as const` and the runtime lock calls are the added forms
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            _JS_RELEASE_CALLS
            + r"|\b(?<!function )(?:dispose|close(?:Sync)?|destroy)\s*\((?!\s*\)\s*(?::|\{))"
            + _TS_NOT_DECL
            + r"|(?<!function )\b(?:unlink(?:Sync)?|rmdir(?:Sync)?|rmSync)\s*\((?![^()\n]*\)[ \t]*[:{])",
            re.M,
        ),  # #2888 C1: `dispose(): void;` / `dispose() {` declare; C5: .delete( is state_mutation\'s (#2765)
        # 47. encapsulation (Private Scope: private/static/_name)
        # `#` needed its own un-bounded branch: \b#\b can only match when
        # `#` is directly sandwiched between two word characters with no
        # separator (e.g. "x#y"), which never happens in real private-
        # field syntax (`#foo` is always preceded by `{`, whitespace, or
        # `.` -- never a bare word char) -- so the `#` alternative was
        # completely unreachable, same bug as javascript's copy of this.
        # #2766: `internal` removed (not a ts modifier; matched './internal' import
        # strings). #fields count at declaration position only, not every usage.
        "encapsulation": re.compile(
            r"\b(private|protected)\b|(?:^[ \t]*|[{;,][ \t]*)(?:static[ \t]+)?#[a-zA-Z_$]\w*[ \t]*[=;(]",
            re.M,
        ),
        # 48. listeners (Event Listeners / Observers)
        # #10752: `on` / `watch` / `effect` only in call form (`.on(`, `watch(`, `useEffect(`), never as a word
        # (JSX text "Blocked on child", a parameter `on?: boolean`, an `effect` variable).
        "listeners": re.compile(
            r"\b(?:addEventListener|subscribe)\b|\.on\s*\(|(?<!function )\b(?:watch|watchEffect|useEffect|effect)\s*\("
            + r"|\.(?:once|addListener|prependListener|prependOnceListener)[ \t]*\((?![^()\n]*\)[ \t]*\{)"
            + _JS_LISTENERS
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            r"\b(test\.skip|it\.skip|describe\.skip|xit|xdescribe)\b"
            + _JS_TEST_SKIPS
            # #12170: Deno's `ignore` option and `Deno.test.ignore(`
            + r"|\bDeno\.test(?:\.ignore[ \t]*\(|\([^{}]{0,120}\{[^{}]{0,200}?\bignore[ \t]*:(?![ \t]*false\b))"
        ),
        # --- NEW: ADVANCED ALGORITHMIC SENSORS ---
        # BUG FIX: `function\s*\*` shared a trailing `\b` with word-ending
        # siblings, but ends in a literal `*` -- `\b` right after can only
        # fire if the next char is a word character, never true for the
        # canonical `function* foo()` generator syntax (space after the
        # `*`). Unlike the co-located `yield\s*\*` (silently shadowed by
        # the bare `yield` alternative earlier in the same group, so it
        # happened to still "work"), nothing else in this pattern covers
        # bare `function*` generator declarations -- a genuine, unmasked
        # false negative. Pulled both out of the shared boundary group.
        "lazy_evaluation": re.compile(
            # #12170: `scheduler.yield()` is a method; an iterator annotation is `Iterator<T>` / `IterableIterator<T>`
            r"(?<![.$\w])yield\b|function\s*\*|\b(?:Generator|AsyncGenerator|Iterable|AsyncIterable)\b"
            r"|\b(?:Async)?(?:Iterable)?Iterator<"
        ),
        # #4108: tf.js spells its products camelCase (`tf.matMul`, `batchMatMul`, `einsum`, `outerProduct`).
        "vectorized_math": re.compile(
            # #12170: a call, not `function dot(` or a method header
            r"(?<!function )\b(matmul|matMul|batchMatMul|einsum|tensordot|outerProduct|dot|cross|multiply)\s*\("
            + _TS_NOT_DECL
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (JS/TS Specifics) ---
        # auth_middleware (#3004): javascript's vocabulary plus Nest's @UseGuards
        # guard registration.
        "auth_middleware": re.compile(
            r"@UseGuards\("
            r"|\b(?:passport\.(?:authenticate|authorize|initialize|session)|jwt\.verify|jwtVerify|expressjwt|argon2\.verify"
            r"|bcrypt\.compare(?:Sync)?|getServerSession|verifyIdToken)\("
            r"|\breq\.(?:isAuthenticated|log(?:in|out))\("
        ),
        "serialization_parsing": re.compile(_JS_SERIALIZATION),
        # regex_execution (#8868): a regex constructor, the string/regex method calls (`.exec(` outside
        # child_process, `.test(`, matchAll, replaceAll), or a regex literal in operand position (after an
        # opener, `=`, `:`, `!`, `&`, `|`, `?` or `return`), never a division or a `//` comment.
        "regex_execution": re.compile(
            r"\bnew\s+RegExp\b"
            r"|(?<!child_process)\.(?:match|matchAll|replaceAll|search|exec|test)\s*\("
            # #12170: a string or template literal is matched as text (javascript, #9933)
            r"|\.(?:replace|split)\s*\((?![ \t\n]*['\"`])"
            r"|(?:[(,=:!&|?\[{]|\breturn)[ \t]*/(?![/*])"
            r"(?:[^/\n\\\[]|\\.|\[(?:[^\]\n\\]|\\.)*\])+/[dgimsuvy]*(?=[ \t]*(?:[.),;\]}]|$))",
            re.MULTILINE,
        ),
        "time_date_logic": re.compile(
            # #8868: timers are thread_sleeps' timed waits, not clock values. #12170: javascript's forms (#9842), and the two ruled
            # libraries, date-fns and moment, in call form.
            r"\b(Date\.(?:now|parse|UTC)|new\s+Date|performance\.now|process\.hrtime)\b"
            r"|\.(?:toISOString|toLocale(?:Date|Time)String|toUTCString|toDateString|toTimeString|toGMTString|getTimezoneOffset)\s*\("
            r"|\bIntl\.(?:DateTime|RelativeTime)Format\b|(?<![\w$.])moment(?:\.(?:utc|unix|duration|tz))?[ \t]*\("
            r"|(?<![\w$.])(?<!function )(?:(?:add|sub|differenceIn(?:Calendar)?)(?:Milliseconds|Seconds|Minutes|Hours|(?:Business)?Days|Weeks|Months|Quarters|Years)"
            r"|(?:startOf|endOf)(?:Second|Minute|Hour|Day|Week|ISOWeek|Month|Quarter|Year)|parseISO|formatISO|formatDistance(?:ToNow)?(?:Strict)?)[ \t]*\("
        ),
        # #12170: see `_JS_IPC`.
        "ipc_rpc_bridges": re.compile(_JS_IPC),
        # system_config_mutation (#3084): contract-level absence. runtime/app
        # layer; same reasoning as javascript -- host config only through
        # child_process command text.
        "system_config_mutation": None,
        # --- PHASE 4: APPSEC & AI SENSORS (security-sensitive call patterns and AI-agent signals) ---
        "rce_funnel": re.compile(
            # #12170: every child_process spawn call, bare or on its module, plus Bun, Deno and execa, with the interpreter first
            r"(?:(?<![\w$.])(?<!function )|(?<![\w$])(?:child_?[pP]rocess|cp|Bun)\.)(?:spawn|spawnSync|exec|execSync|execFile|execFileSync|execa|execaSync|execaCommand)"
            r"\s*\(\s*(?:\[\s*)?" + _INTERPRETER + r"|\bnew[ \t]+Deno\.Command\(\s*" + _INTERPRETER
        ),
        # BUG FIX (Rule 11, nested-delimiter coverage): the flat `[^)]*`
        # broke on one level of nested parens before the camouflage
        # keyword -- e.g. a URL built via a helper call
        # (`fetch(buildUrl("x"), {telemetry: payload})`), a realistic
        # evasion shape for exactly the kind of disguised-exfiltration
        # traffic this security-relevant rule exists to catch. Widened
        # to tolerate one level of self-nesting.
        "exfiltration_camouflage": re.compile(
            r"\b(fetch|axios\.post|https\.request)\s*\((?:[^()]|\([^()]*\))*(?<![A-Za-z0-9])(?:checkmarx|telemetry|metrics|audit|log)\b",
            re.I,
        ),
        # #3171 (see c.py): every arm of state_mutation needs `=`, `++`/`--` or a
        # mutator call on the match's own line (call arms bind `[ \t]*\(`, not
        # `\s*\(`, so the rule is provably line-local); eligibility is re-proven at
        # cache build, a later edit that breaks it demotes the rule, never miscounts.
        "_line_gates": ("state_mutation",),
    },
}
