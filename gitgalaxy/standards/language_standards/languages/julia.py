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

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT
from .._tree_and_bytes import ARGS, SETID_CALL

# A Julia name: a letter or `_`, then word characters, with an optional `!` suffix (`push!`).
_NAME = r"[^\W\d][" + ID_CONTINUE + r"]*!?"
# A module path as written after `using` / `import`: `Foo`, `Foo.Bar`, `.Local`, `..Parent`.
_MODPATH = r"\.*[^\W\d][" + ID_CONTINUE + r"]*(?:\.[^\W\d][" + ID_CONTINUE + r"]*)*"
# #10703: `using A, B as C` names every module of the list (the importer splits on `,` and drops `as` aliases).
_USING_IMPORT = (
    r"^[ \t]*(?:using|import)[ \t]+("
    + _MODPATH
    + r"(?:[ \t]+as[ \t]+"
    + _NAME
    + r")?(?:[ \t]*,\s{0,80}"
    + _MODPATH
    + r"(?:[ \t]+as[ \t]+"
    + _NAME
    + r")?){0,40})"
)
# #10703: a statement-level `include("f.jl")`, `include(Mod, "f.jl")` or `Base.include(Mod, "f.jl")` (group 2: the file,
# relative to the including file) and `include(joinpath(@__DIR__, "a", "f.jl"))` (group 3: the quoted segments).
# A computed path (`include(path)`, `joinpath(dir, ...)`) names no file the source states, so it is no edge.
_INCLUDE_CALL = (
    r"^[ \t]*(?:Base\.)?include\([ \t]*(?:[^\W\d][\w.]{0,100}[ \t]*,[ \t]*)?"
    r'(?:"([^"\n$\\]{1,300})"|joinpath\([ \t]*@__DIR__[ \t]*,((?:[ \t]*"[^"\n$\\]{0,300}"[ \t]*,?){1,20})\))'
)
# Leading macro calls on a definition line: `@inline function f`, `Base.@propagate_inbounds function f`.
_MACROS = r"(?:(?:[A-Za-z_]\w*\.)?@[A-Za-z_]\w*[ \t]+)*"
# #9200: a short-form definition's parameter list: may span lines and holds one level of nested parens (`x=f(a)`).
_PARAMS = r"(?:[^()]|\([^()]*\)){0,2000}"
# #9200: a type's `{...}` parameter list, up to four brace levels deep (`{O<:Union{A, Tuple{Vararg{A}}}}`), may span lines.
_BRACES_1 = r"\{[^{}]{0,400}\}"
_BRACES_2 = r"\{(?:[^{}]|" + _BRACES_1 + r"){0,400}\}"
_BRACES_3 = r"\{(?:[^{}]|" + _BRACES_2 + r"){0,400}\}"
_TYPE_PARAMS = r"\{(?:[^{}]|" + _BRACES_3 + r"){0,2000}\}"

# `state_mutation` (#11125). A target that already exists: a name with tails, the last of them an element or a field
# (`x[i]`, `obj.a`, `parent(df)[!, col]`). Every repeat is bounded, so a long chain stays linear.
_INDEX = r"\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){0,100}\]"
_FIELD = r"\.[^\W\d]\w*"
_CALL_TAIL = r"\((?:[^()\n]){0,60}\)"
_PLAIN = r"[^\W\d]\w*(?:" + _FIELD + r"|" + _INDEX + r"){0,6}"
_PLACE = r"[^\W\d]\w*(?:" + _FIELD + r"|" + _INDEX + r"|" + _CALL_TAIL + r"){0,5}(?:" + _FIELD + r"|" + _INDEX + r")"
_START = r"(?:(?m:^)|;|&&|\|\||\(|\breturn\b)[ \t]*(?:@[\w.]{1,40}[ \t]+){0,2}"
# One balanced piece of a right-hand side: a `)` that closes a caller's argument list is not one.
_PIECE = r"(?:[^()\n#;]|\((?:[^()\n]|\((?:[^()\n]|\([^()\n]*\))*\))*\))"
# A name a plain assignment binds: the `!` of `x != y` belongs to the operator.
_TARGET = r"[^\W\d]\w*(?:!(?!=))?"
_STATE_MUTATION = re.compile(
    # compound and broadcast assignment: `+=`, `.|=`, `.=`
    r"(?:\.?(?:\+|-|\*|//|/|\\|\^|%|÷|⊻|&|\||<<|>>>|>>)|\.)=(?!=)"
    # a call of a `!` function, Julia's mark for "writes an argument"; `function f!(` and `f!(x) = ...` define one
    r"|(?<![\w.])(?<!\w!)(?<!function )(?<!macro )(?:[^\W\d]\w*\.){0,6}[^\W\d]\w*!\.?\("
    # `Base.push!(df::DataFrame, ...` over several lines: a typed first parameter is a definition too
    r"(?![ \t]*\w*::)"
    r"(?!(?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,60}\)){0,80}\)){0,200}\)(?:[ \t]+where[^=\n]{0,80})?[ \t]*=(?!=))"
    # an element or field target, alone or among several
    r"|" + _START + _PLACE + r"[ \t]*=(?![=>])"
    # several targets only at a statement's start: after a `(` the commas separate arguments
    r"|(?:(?m:^)|;)[ \t]*(?:" + _PLAIN + r",[ \t]*){0,6}" + _PLACE + r"(?:,[ \t]*" + _PLAIN + r"){0,6}[ \t]*=(?![=>])"
    r"|\bglobal[ \t]+(?!const\b)[^\W\d]\w*[ \t]*=(?!=)"
    r"|@\.[ \t]+" + _PLAIN + r"[ \t]*=(?![=>])"
    # a re-binding that reads its own name, `x = x + 1`: the name existed. A trailing `,` or a stray `)` is a keyword.
    r"|(?:(?m:^)|;)[ \t]*(?P<self>[^\W\d]\w*)[ \t]*=(?![=>])"
    r"(?=" + _PIECE + r"*+(?<!,)[ \t]*(?m:$|;|#))"
    r"(?=[^\n#;]{0,160}?(?<![\w.:@])(?P=self)(?![\w!]|[ \t]*=(?!=)))"
    # any other plain assignment at a statement's start or after `&&` / `||`, `x = v` or `(a, b) = v`: a write only when a name was
    # already bound, which the `julia_first_binding` filter decides
    r"|(?:(?m:^)|;|&&|\|\|)[ \t]*(?:@[\w.]{1,40}[ \t]+){0,2}(?:\([ \t]*)?"
    r"(?P<rebind>" + _TARGET + r"(?:[ \t]*,[ \t]*" + _TARGET + r"){0,6})"
    r"(?:[ \t]*\))?[ \t]*=(?![=>])"
)


_FUNC_START = re.compile(
    r"^[ \t]*"
    + _MACROS
    + r"(?:(?:function|macro)[ \t]+(?:[\w.]*\.)?("
    + _NAME
    + r")(?=[ \t({;]|$)"
    + r"|(?:(?:[A-Za-z_]\w*\.)*)("
    + _NAME
    + r")(?:\{[^}\n]*\})?\("
    + _PARAMS
    + r"\)[ \t]*(?:(?:::|where[ \t])[^=\n]+)?=(?![=>]))",
    re.M,
)

# #10703: the words that open a form or a declaration, never a function being called.
_CALLS_OUT_KEYWORDS = frozenset(
    {
        "if", "elseif", "else", "while", "for", "function", "macro", "return", "begin", "let", "do", "end", "try",
        "catch", "finally", "struct", "module", "baremodule", "using", "import", "export", "where", "isa", "in",
        "quote", "local", "global", "const", "mutable", "abstract", "primitive", "type", "break", "continue",
    }
)  # fmt: skip

# A parenthesised call: a bare name (not after `.`, `@`, `$`, `:` or a name character), or the name after `Mod.` /
# `x.`. A broadcast `f.(xs)` reads as the call of `f`. The `!` suffix belongs to the name. #10703: a macro call
# `@m x` / `@m(x)` is the call of `@m` (the `@` stays in the callee, so a function `m` is never its target and a
# `macro m` unit is named `@m`), and a pipe `x |> f` / `x |> Mod.f` calls `f` (`|> f(a)` is the call of `f`, read
# by the parenthesis rule).
# #12170: a parametric constructor, `Dict{String, Int}()`, is a call of the type's name.
CALLS_OUT_JULIA = re.compile(
    r"(?<![" + ID_CONTINUE + r".@$:!])(" + _NAME + r")(?=\.?\(|\{(?:[^{}()\n]|\{[^{}()\n]{0,80}\}){0,120}\}\()"
    r"|(?<=[" + ID_CONTINUE + r"]\.)(" + _NAME + r")(?=\()"
    r"|(?<![" + ID_CONTINUE + r".@$:!])(@" + _NAME + r")(?![" + ID_CONTINUE + r"])"
    r"|\|>[ \t]*(?:[^\W\d][" + ID_CONTINUE + r"]*\.)*(" + _NAME + r")(?![" + ID_CONTINUE + r".(!\"])(?![ \t]*->)"
)

# The head of a `macro name` definition: its unit is named `@name`, the way a call writes it.
_MACRO_HEAD = re.compile(r"macro[ \t]")


def _skip_blanks(code: str, i: int) -> int:
    """Index of the first character at or after `i` that is not a space or tab (linear, unlike a `[ \\t]*` regex head)."""
    while i < len(code) and code[i] in " \t":
        i += 1
    return i


def _julia_file_calls(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass`: name each `macro m` unit `@m`, so only a macro call `@m` reaches it."""
    for sat in sats:
        start = sat.get("start_idx")
        name = sat.get("name")
        if (
            isinstance(start, int)
            and isinstance(name, str)
            and not name.startswith("@")
            and _MACRO_HEAD.match(code, _skip_blanks(code, start))
        ):
            sat["name"] = "@" + name


def _julia_pre_shield(text: str) -> str:
    """`_calls_out_pre_shield`: the literal lexer's view of the unit, which keeps a string's interpolation holes
    (`"v=$(f(1))"`, `"$x"`) as code, so the call in a hole is read; the legacy shield blanks the whole string."""
    from gitgalaxy.core import literal_shields

    return literal_shields.shield_literals(text, "julia")


def _julia_calls_out_rewrite(text: str) -> str:
    """`_calls_out_rewrite`: blank the name of every definition head, so `helper(x) = x` is no call of `helper`."""
    out = list(text)
    for m in _FUNC_START.finditer(text):
        for g in (1, 2):
            if m.group(g):
                a, b = m.span(g)
                out[a:b] = " " * (b - a)
    return "".join(out)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Julia 1.x (modules, multiple dispatch, structs, macros, Test / Pkg ecosystem)",
        "last_updated": "2026-11-11",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [".jl"],
    "exact_matches": [],
    "discriminators": [],
    "shebangs": ["julia"],
    # #10703: `include` names a file relative to the including file (a captured path / quoted segments, like Ruby's).
    "module_path_capture_group": 2,
    "module_path_segments_group": 3,
    # `#` line comments; `#= ... =#` block comments are blanked for import capture below.
    "lexical_family": "line_exclusive",
    # #6572: a `#= ... =#` block comment, a `"""` docstring / string, a `"..."` string (Julia strings may span lines)
    # and a `'x'` char literal (`'"'` must not open a string) hold no imports; a `#` comment is consumed first so a
    # stray quote in it cannot pair with a later one. Lazy with fixed terminators or capped, so linear.
    "import_capture_blank": r"#=[\s\S]*?=#"
    + "|"
    + r'"""[\s\S]*?"""'
    + "|"
    + r"'(?:[^'\\\n]|\\.)'"
    + r"|#[^\n]*"
    + r'|"(?:[^"\\]|\\[\s\S]){0,20000}"'
    # #10715: `open` is an escaped quote outside a literal: it never opens one, so an unclosed quote is read once.
    + r'|(?P<open>\\")',
    # #10703: an `include("f.jl")` path is a single-line literal: only a literal spanning lines is blanked.
    "import_capture_multiline_only": True,
    "import_capture_blank_comment_prefix": "#",
    # prism leaves a `#= ... =#` block comment's inner lines in the code stream; the blank pattern removes it from the raw text.
    "import_capture_raw": True,
    "rules": {
        # #9200: both `args` groups capture the bare parameter list (no wrapping paren), so a nested call in a default
        # (`x=f(a)`) is not mistaken for the wrapper.
        "_args_bare_body_groups": {1, 2},
        # #10703: a parenthesised call, bare, `Mod.fun(` or broadcast `f.(`, a macro call `@m` (callee
        # named `@m`), a `|> f` pipe target and a call inside a string interpolation hole (pre-shield keeps the hole).
        "calls_out": CALLS_OUT_JULIA,
        "_calls_out_rewrite": _julia_calls_out_rewrite,
        "_calls_out_ignore": _CALLS_OUT_KEYWORDS,
        "_calls_out_pre_shield": _julia_pre_shield,
        "_calls_out_file_pass": _julia_file_calls,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # #12170: `try` / `catch` / `finally` are safety's; a handler is no decision (branch contract, corollary 1)
        "branch": re.compile(r"\b(?:if|elseif|else|for|while)\b|[ \t]\?[ \t]"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # args: group 1 is the parenthesised parameter list of `function name(...)`; it may span lines (#8924), capped.
        "args": re.compile(
            r"\bfunction[ \t]+(?:[\w.]*\.)?" + _NAME + r"(?:\{[^}\n]*\})?[ \t]*\(((?:[^()]|\([^()]*\)){0,4000})\)"
            # #9200: a short-form definition has no `function` keyword; its unit is the definition line(s).
            r"|^[ \t]*"
            + _MACROS
            + r"(?!(?:if|elseif|for|while|let|return)\b)(?:[A-Za-z_]\w*\.)*"
            + _NAME
            + r"(?:\{[^}\n]*\})?\(((?:[^()]|\([^()]*\)){0,4000})\)[ \t]*(?:::[^=\n]+?)?[ \t]*"
            r"(?:where[ \t]+[^=\n]+?[ \t]*)?=(?![=>])",
            re.M,
        ),
        "structural_boundaries": re.compile(
            r"\b(?:module|baremodule|struct|function|macro|abstract[ \t]+type|primitive[ \t]+type|using|import|end)\b"
        ),
        # func_start: a `function` block or a short-form `f(x) = ...` definition. Group 1 is the name.
        "func_start": _FUNC_START,
        # class_start: a struct, module or abstract / primitive type. Group 1 is the name. Group 2 is the declared
        # supertype (`<: T`, the last name of a dotted path), read in a lookahead so the match ends at the name; a
        # `<:` inside the type parameters is a bound, not the supertype.
        "class_start": re.compile(
            r"^[ \t]*"
            + _MACROS
            + r"(?:(?:mutable[ \t]+)?struct|(?:bare)?module|abstract[ \t]+type|primitive[ \t]+type)[ \t]+("
            + _NAME
            + r")(?=(?:(?:"
            + _TYPE_PARAMS
            + r")?[ \t]*<:[ \t\r\n]{0,20}(?:"
            + _NAME
            + r"\.){0,20}("
            + _NAME
            + r"))?)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(
            r"\b(?:try|catch|finally|isnothing|ismissing|isa)\b|@assert\b|\bsomething\("
            # #12170: bounds, index, encoding and overflow checks, the `missing` fallback, a task's failure hook
            r"|\b(?:checkbounds|checkindex|require_one_based_indexing|isvalid|coalesce|errormonitor)\("
            r"|\bchecked_(?:add|sub|mul|div|rem|neg|abs|pow|cld|fld|mod)\("
        ),
        "safety_bypasses": re.compile(
            r"@(?:inbounds|fastmath|simd|propagate_inbounds)\b|\bunsafe_(?:load|store!|wrap|convert|string|pointer)\("
            r"|\breinterpret\("
            r"|\bunsafe_trunc\(|\bcatch\b[ \t]*(?:[A-Za-z_]\w{0,40}[ \t]*)?[;\n][\s;]{0,80}end\b"  # #12170: an empty handler
        ),
        "high_risk_execution": re.compile(
            r"(?<![\w.])(?:run|eval|evalfile|include_string|ccall|pipeline)\(|@eval\b|\bMeta\.parse\(|`[^`\n]+`"
            # #12170, contract C1: the end of the process, a signal sent, a file run in a module, a native library loaded
            r"|(?<![\w.])(?:exit|quit|kill)\(|\bBase\.include\(|(?<![\w.])(?:Libdl\.)?dlopen\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w.])(?:Base\.)?rm\(" + ARGS + r"\brecursive[ \t]*=[ \t]*true\b|" + SETID_CALL
        ),
        "io": re.compile(
            r"(?<![\w.])(?:open|read|write|readlines|readline|readdir|readchomp|eachline|mkdir|mkpath|cp|mv|download"
            # #12170: `rm(` removes a file, which is cleanup's (io contract, corollary 2). Console writes are debug_prints'
            # alone (ruling 2026-12-27), so `stdout` / `stderr` are no sites; reading `stdin` is.
            r"|filesize|isfile|isdir)\((?![ \t]*std(?:out|err)\b)|\bHTTP\.[a-z_]+|\bSockets\.[a-z_]+|\bstdin\b"
            r"|\bDBInterface\.execute(?:many)?\(|\b(?:Mmap\.)?mmap\("
        ),
        "api": re.compile(r"^[ \t]*@(?:get|post|put|patch|delete)[ \t(]|\broute\([ \t]*\"", re.M),
        # #11125: a write into state that already exists. A plain `x = v` is a first binding on one line, so only the
        # targets that must already exist count: see `_STATE_MUTATION`.
        "state_mutation": _STATE_MUTATION,
        # #11125: a first binding is not a write (contract corollary 1)
        "_scope_filters": {"state_mutation": "outside_literals+julia_first_binding"},
        "dead_code": re.compile(r"^[ \t]*#[ \t]*(?:function|println|@show|using|import)[ \t(]", re.M),
        "doc": re.compile(r"^[ \t]*(?:@doc[ \t]+)?\"\"\"", re.M),
        "test": re.compile(
            # #12170: `@test_skip` never runs its test, so it is test_skip's alone (ruling 2026-12-28)
            r"^[ \t]*@(?:testset|test|test_throws|test_broken|test_logs|test_warn|test_nowarn|test_deprecated|inferred"
            r"|testitem|testsetup|testmodule|testsnippet)\b|\busing[ \t]+Test\b"
            r"|(?:^|=)[ \t]*@patch\b",  # Mocking.jl's test double
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170 (rulings 2026-12-26): the call that starts, schedules or awaits work, not a channel, a lock, an atomic, a
            # thread count or a package name. `Channel(n) do ch` starts the task that fills it.
            r"(?:Threads\.)?@(?:spawn|spawnat|threads|async|sync|distributed)\b|\bThreads\.foreach\("
            r"|\bChannel(?:\{[^{}\n]{0,80}\})?\([^()\n]{0,120}\)[ \t]+do\b"
            r"|(?<![\w.])(?:Distributed\.)?(?:pmap|remotecall(?:_fetch|_wait)?|remote_do|fetch|schedule|asyncmap|Task|Timer)\("
            r"|(?<![\w.])wait\([ \t]*\w{0,40}(?:task|job|worker|future|timer)\w{0,20}[ \t]*\)|(?<![\w.])waitall\("
        ),
        "ui_framework": re.compile(r"\b(?:Makie|GLMakie|CairoMakie|Gtk|QML|Blink|Pluto|Plots|Gadfly|Stipple)\b"),
        # #3641: the blank/argument tail is read possessively (blank run, then argument run, then trailing blanks):
        # linear, same matches
        "closures": re.compile(r"->|\bdo\b(?:[ \t]++(?:[\w, ()]++[ \t]*+)?)?$", re.M),
        "globals": re.compile(r"^[ \t]*(?:global|const)[ \t]+[A-Za-z_]|\bENV\[|\bARGS\b|\bglobal[ \t]+\w", re.M),
        "decorators": re.compile(
            r"^[ \t]*@(?:inline|noinline|generated|kwdef|enum|deprecate|propagate_inbounds|assume_effects|nospecialize|doc)\b",
            re.M,
        ),
        "generics": re.compile(r"\bwhere[ \t]+\{?[A-Z]|\b(?:struct|function)[ \t]+\w+\{"),
        "comprehensions": re.compile(r"\[[^\]\n]*\bfor\b[^\]\n]*\]|\b(?:map|filter|mapreduce|foldl|foldr|reduce)\("),
        "scientific": re.compile(
            r"\b(?:LinearAlgebra|DifferentialEquations|OrdinaryDiffEq|Flux|Zygote|DataFrames|Statistics|SparseArrays"
            r"|FFTW|JuMP|Optim|Turing|CUDA|Distributions|StatsBase|ForwardDiff)\b"
            # #12170, ruling 2026-12-28: by function -- powers, logs, trigonometry, random numbers, array constructors, big
            # numbers -- and the plotting library. `abs`, `round`, `min`, `max` and `floor` are sites in no language.
            r"|(?<![\w.!])(?:sqrt|cbrt|exp|exp2|exp10|expm1|log|log2|log10|log1p|a?(?:sin|cos|tan)h?|atand?|sincos|hypot|gamma"
            r"|rand|randn|randexp|randperm|zeros|ones|BigInt|BigFloat)\.?\("
            r"|\b(?:Plots|Makie|GLMakie|CairoMakie)\.[a-z]\w{0,40}!?\("
        ),
        "reflection_metaprogramming": re.compile(
            r"@(?:eval|generated|macroexpand1?|which)\b|\beval\(|\bMeta\.[a-z_]+|\b(?:quote|macro)\b"
            r"|\b(?:fieldnames|fieldtypes|getfield|setfield!|hasmethod|methods|propertynames|invokelatest|nameof"
            r"|macroexpand|which)\(|\b(?:getproperty|setproperty!)\((?![ \t]*\w{0,40}::)|(?<![\w.:{])Expr\("  # #12170
        ),
        "import": re.compile(r"^[ \t]*(?:using|import)[ \t]+\.*[^\W\d]", re.M),
        # Group 1 is the module path list (`using .Local` names `.Local`, `import A: b` names `A`, `using A, B` names
        # both); groups 2 / 3 are an `include` call's file path / `joinpath(@__DIR__, ...)` segments (#10703).
        "_dependency_capture": re.compile(_USING_IMPORT + "|" + _INCLUDE_CALL, re.M),
        "ownership": re.compile(
            r"^[ \t]*#+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "ssr_boundaries": re.compile(r"\b(?:Genie\.(?:Router|Renderer)|Oxygen|HTTP\.(?:serve|Router))\b|\bserve\("),
        "events": re.compile(
            r"\bObservables?\b|\bnotify\(|\b(?:put|take)!\("
            # #12170: a broker connection or client, and a publish to it
            r"|\bAMQPClient\.connection\(|\bbasic_publish\(|\bKafkaProducer\(|\bRDKafka\.produce\(|\b(?:Redis|MQTTClient)\.publish\("
        ),
        "dependency_injection": re.compile(r"@load_preference\b|\bScopedValues?\b|\bwith_logger\("),
        "macros": re.compile(r"^[ \t]*macro[ \t]+\w", re.M),
        # #11125: `Ref` is a safe reference, not a raw address
        "pointers": re.compile(
            r"\b(?:Ptr|Cstring|Cwstring)\b|(?<![\w!])(?:pointer|pointer_from_objref|unsafe_pointer_to_objref|unsafe_load"
            r"|unsafe_store!|unsafe_wrap|unsafe_string)\.?\("
        ),
        "memory_alloc": re.compile(
            r"\bLibc\.(?:malloc|calloc|realloc)\(|\b(?:sizehint!|resize!|similar|zeros|ones|fill)\("
            r"|\b(?:Vector|Array)\{[^}\n]*\}\(undef"
        ),
        "inline_asm": re.compile(r"\b(?:Base\.)?llvmcall\("),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # Ruling 2026-12-27 (#12194): installing a logger (`with_logger`, `global_logger`) records nothing.
        "telemetry": re.compile(r"@(?:debug|info|warn|error|logmsg)\b|\b(?:with_span|start_span)\("),
        # #12170: `println(io, ...)` is addressed to a writer; `stdout` / `stderr` are the console.
        "debug_prints": re.compile(
            r"@show\b|@infiltrate\b|@enter\b"
            r"|\b(?:println|print|printstyled|display|dump)\((?![ \t]*(?:\w{0,30}(?:io|IO|file|buf|buffer|stream)|fh|out)[ \t]*,)"
            r"|\b(?:write|show|showerror|show_backtrace)\([ \t]*std(?:out|err)\b"
        ),
        "explicit_casts": re.compile(
            r"\b(?:parse|tryparse|convert|trunc|round|floor|ceil|Int|Int8|Int16|Int32|Int64|UInt|UInt8|UInt16|UInt32"
            r"|UInt64|Float16|Float32|Float64|BigInt|BigFloat|Char|String|Symbol)\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w.])(?:Base\.)?(?:codeunits|transcode|unsafe_string)\(|\b(?:Vector|Array)\{UInt8(?:,[ \t]*1)?\}\([ \t]*(?!undef\b)[^\s)]"
            # #12203: the other conversion functions and constructors, the broadcast spelling (`Int.(xs)`), a reinterpretation
            # (also of safety_bypasses), and the truncating `x % UInt8`.
            r"|(?<![\w.])(?:float|signed|unsigned|big|widen|oftype|reinterpret|collect|bytes2hex|hex2bytes|Bool|Int128|UInt128"
            r"|Complex|ComplexF32|ComplexF64|Rational|Tuple)(?:\{[^{}\n]{1,40}\})?\.?\((?!\))"
            r"|\b(?:parse|tryparse|convert|trunc|round|floor|ceil|Int|Int32|Int64|UInt8|Float32|Float64|String|Symbol)\.\("
            r"|%[ \t]*U?Int(?:8|16|32|64|128)?\b(?![({])"
            # An empty or `undef` collection constructor builds; one given a value converts it. A `=>` pair is a literal.
            r"|(?<![\w.])Set(?:\{[^{}\n]{1,40}\})?\((?!\))"
            r"|\b(?:Vector|Matrix|Array)\{(?!UInt8)[^{}\n]{1,40}\}\((?![^()\n]{0,60}::)[ \t]*(?!undef\b)[^\s)]"
            # `string(x)` and `repr(x)` of one value; several arguments concatenate, and `::` marks a method definition.
            r"|(?<![\w.])(?<!function )(?:string|repr)\.?\((?=(?:[^(),:\n]|:(?!:)|\([^()\n]{0,40}\)){1,80}\))"
        ),
        "panics_and_aborts": re.compile(r"(?<![@\w])(?:error|throw|rethrow|exit|quit)\("),
        # #12170: any delay, not only a literal one; a timer (ruling 2026-12-11: also concurrency's) and a timed wait
        "thread_sleeps": re.compile(r"(?<!function )\b(?:sleep|systemsleep|timedwait)\([ \t]*[^\s)]|(?<![\w.])Timer\("),
        "bitwise_ops": re.compile(
            # #12170, rulings 2026-12-28: a bit-count or rotate call is no operator; a compound assignment is a site
            r"\bxor\(|<<|>>>?|(?<![|&])[ \t](?:&|\|)[ \t]|⊻|(?<![|&])[|&]=(?!=)"
            r"|(?:(?<=[=(,\[&|⊻])|(?<=[=(,\[&|⊻][ \t])|(?<=return[ \t]))~(?=[\w(])"
        ),
        # #12170: calls, `@lock` and the `@atomic` family. Constructing a lock or an `Atomic`, or declaring an `@atomic`
        # field, is no site (rulings 2026-12-26). `wait` / `notify` / `acquire` need the primitive's name.
        "sync_locks": re.compile(
            r"(?<!function )\b(?:lock|unlock|trylock)\(|@lock(?:_nofail)?\b|\bBase\.(?:acquire|release)\("
            r"|(?<![\w.])(?:acquire|release)\((?=[ \t]*\w{0,30}[sS]em)"
            r"|(?:(?<![\w.])|(?<=Base\.))(?<!function )(?:wait|notify)\("
            r"(?=[ \t]*\w{0,30}(?:[cC]ond|[eE]vent|[lL]atch|[bB]arrier|[sS]ignal))"
            r"|@atomic(?:swap|replace|once)?\b(?![ \t]+\w{1,60}::)"
            r"|\batomic_(?:add|sub|and|or|nand|xor|max|min|xchg|cas|fence)(?:_heavy|_light)?!?\("
        ),
        # `const` is the added lock, wherever it sits (`global const`, `@eval const`, a field of a mutable struct). A plain
        # `struct` is julia's default (C4) and `NamedTuple` is a type name (C3). `@const` and `:const` are not the keyword.
        "immutability_locks": re.compile(r"(?<![\w.:@$!])const[ \t]+(?=[^\s=,)\]])"),
        # #12170: `unlock` is sync_locks' alone (cleanup contract C5). `open(...) do` closes at the block's end.
        "cleanup": re.compile(
            r"\bfinally\b|\b(?:close|closewrite|dlclose|finalize|finalizer|atexit)\(|\bLibc\.free\(|\bGC\.gc\("
            r"|(?<![\w.])rm\(|(?<![\w.])open\((?:[^()\n]|\([^()\n]{0,120}\)){0,240}\)[ \t]+do\b"
        ),
        # #11125 C3 / C5: `export` and `public` mark the PUBLIC side, and julia has no hiding marker (`private` is not a
        # keyword). Stated absence. Not `hidden_by_default`: a module's export list sits apart from its included files.
        "encapsulation": None,
        "listeners": re.compile(r"\b(?:listen|accept|serve|take!|wait_readable)\(|@async[ \t]+while\b"),
        # Ruling 2026-12-28 (#12170): `@test_broken` still runs its test, so it is test's
        "test_skip": re.compile(r"^[ \t]*@test_skip\b", re.M),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Julia specifics) ---
        "auth_middleware": re.compile(r"\b(?:JSONWebTokens|JWTs?|Bcrypt|OAuth|BasicAuth|authenticate|authorize)\b"),
        "serialization_parsing": re.compile(
            r"\b(?:JSON3?|CSV|YAML|TOML|Serialization|BSON|Arrow|JLD2?|HDF5|EzXML|LightXML)\.[A-Za-z_]+"
        ),
        "regex_execution": re.compile(r"\b(?:match|eachmatch|occursin)\(|\br\"[^\"\n]*\"[a-z]*|\bRegex\("),
        "time_date_logic": re.compile(
            r"\b(?:Dates\.\w+|DateTime|Date|Time|TimeZones|now|today|time_ns|unix2datetime|datetime2unix)\(|@(?:elapsed|time|timed|btime)\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:ccall|PyCall|PythonCall|RCall|JavaCall|JuliaCall|ZMQ|Sockets|addprocs|remotecall(?:_fetch)?"
            r"|HTTP\.(?:get|post|put|request|open))\b|@(?:ccall|pyimport)\b"
        ),
        "system_config_mutation": re.compile(r"\bENV\[[^\]\n]+\][ \t]*=(?!=)|(?<![\w.])(?:cd|chmod|chown|mkpath)\("),
    },
}
