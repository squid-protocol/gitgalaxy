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
    CALLS_OUT_LUA,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS

# #9450: the skip arms of the raw-text EmmyLua scan (see `raw_directive_rules`): long comment, long string, quoted
# strings. Built from parts, not one dense literal (X-Ray entropy).
_RAW_SKIP = (
    r"(?s:--\[(?P<lvl>=*)\[.*?(?:\](?P=lvl)\]|\Z))"
    + r"|(?s:\[(?P<lvs>=*)\[.*?(?:\](?P=lvs)\]|\Z))"
    + r"|\"(?:\\.|[^\"\\\n])*\""
    + r"|'(?:\\.|[^'\\\n])*'"
)
_RAW_LINE_COMMENT = r"|--[^\n]*"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Lua 5.5 / Luau / LuaLS Annotations / LuaJIT",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard scripts, Luau (Roblox), Nmap Scripting Engine (.nse), and LuaRocks package specs (.rockspec).
    "extensions": [".lua", ".luau", ".nse", ".pd_lua", ".wlua", ".rockspec"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Tooling and documentation configurations that are secretly pure Lua code.
    # #9450: an EmmyLua `---@` annotation is a `--` line comment, blanked before the code-stream rules run, so
    # `decorators` / `generics` also read it from the raw text. The scan skips long comments (the closer must have
    # the opening level, no nesting, unterminated runs to end of file), long strings, quoted strings and any other
    # `--` comment; the annotation must start its line (after indentation).
    "raw_directive_rules": {
        "decorators": re.compile(
            _RAW_SKIP + r"|(?P<hit>^[ \t]*---@[a-zA-Z_]\w*)" + _RAW_LINE_COMMENT,
            re.M,
        ),
        "generics": re.compile(
            _RAW_SKIP + r"|(?P<hit>^[ \t]*---@(?:generic|type)[ \t]+[a-zA-Z_]\w*(?:<[^>\n]*>)?)" + _RAW_LINE_COMMENT,
            re.M,
        ),
        # #12170: a LuaLS or luacheck suppression is a comment too
        "safety_bypasses": re.compile(
            _RAW_SKIP
            + r"|(?P<hit>---@diagnostic[ \t]*+disable\b|--[ \t]*+luacheck:[ \t]*+ignore\b)[^\n]*"
            + _RAW_LINE_COMMENT,
            re.M,
        ),
    },
    "exact_matches": ["config.ld"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and linting configs to resolve ambiguous files.
    "discriminators": [".lua", ".luacheckrc", "stylua.toml", ".rockspec"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for CLI, Game-Engine, and embedded scripts.
    # #3116: `luatrace` (the darwin-xnu tracing scripts' interpreter) resolved
    # only because `lua` used to match as a bare substring of the shebang line;
    # token matching needs it named. Same shape as shell.py's csh/pfsh gap.
    "shebangs": ["lua", "luajit", "luau", "texlua", "luatrace"],
    # Maps to Family 5 (Hybrid Dash) -- #621: this comment always said
    # "Family 5 (Hybrid Dash)" but the value below was "standard_block"
    # until now, so lua shared a regex with C-style languages and got
    # zero comment stripping (standard_block never used the `--` token).
    # "multi_style_dash" is the real family for this shape.
    # Rationale: Uses '--' for lines and '--[[ ... ]]' for blocks.
    "lexical_family": "multi_style_dash",
    # #3544: `require "a.b"` is a/b.lua under a package.path root, so a candidate file must
    # end in a/b even when it is the only b.lua (network_risk_sensor.py).
    "import_path_mirrors_module_path": True,
    # #10715: `package.path` holds `?/init.lua` after `?.lua`: a module no file is named after is a directory's.
    "import_directory_init_files": ("init.lua", "init.luau"),
    # #10717: a `require` inside a string or long bracket string is text. Escapes are read, so `\\"` does not close
    # a string; a long string is bounded, so an unclosed `[[` rescans at most that far.
    # #10715: `open` consumes an unclosed quote, so it is read once, not once from every later quote. It hides
    # nothing (galaxyscope._literal_text_test).
    "import_skip_literal_spans": (
        r"\"(?:[^\"\\\n]|\\.)*+\"|'(?:[^'\\\n]|\\.)*+'"
        r"|\[(=*+)\[[\s\S]{0,20000}?\]\1\]"
        r"|(?P<open>\"(?:[^\"\\\n]|\\.)*+|'(?:[^'\\\n]|\\.)*+)"
    ),
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_LUA,  # #10126: `f"s"`, `f{..}` as well as `f(`
        # #3359 (contract C2): keywords and special forms, never calls. The
        # built-ins that used to lead this set are calls (#3361).
        "_calls_out_ignore": frozenset(
            {
                "not",
                "or",
                "and",
                "elseif",
                "then",
                "until",
                "in",
                "else",
                "local",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes standard loops and Lua 5.2+ goto.
        "branch": re.compile(r"\b(if|elseif|else|for|while|repeat)\b"),
        "short_circuit": re.compile(r"\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments). Captures parameters in named and anonymous function signatures.
        # #1209: parameter-list span wrapped in its own capture group (was
        # only reachable via group(0), the whole match including the
        # "function"/name prefix) so detector.py's counter isolates just
        # "(...)" -- the whole-match fallback overcounted every zero/
        # one-arg signature by +1 the same way Python's did (#1199). Name
        # group added too, purely so existing extraction tests keep
        # passing.
        "args": re.compile(
            r"\bfunction\s*([a-zA-Z_][\w.:]*\s*)?(?:<(?:[^<>]|<[^<>]*>)*>\s*)?(\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\))"
        ),
        # 3. structural_boundaries (Structural Keywords). Structural boundaries defining scope and data definitions.
        "structural_boundaries": re.compile(
            r"\b(local|end|require|module|return|break|export\s+type|type|then|in|do|until|goto)\b|<\s*(?:const|close|toclose)\s*>"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic blocks (named functions).
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL FUNCTION SHIELD (LUA) ]
            # Lua developers frequently split the `local`, `function`, and identifier
            # across newlines.
            # FIX: Upgraded horizontal `[ \t]+` bounds to `[ \t\n]+` across the
            # modifier stack, and securely allowed `[ \t\n]*` in the positive
            # lookahead for the parenthesis. Includes support for Luau generic types.
            # =====================================================================
            # #2461: also anchor after a `;` -- a `local function` / `function`
            # declaration is not always the first statement on its line
            # (`local a; local function f(x) ... end`, common in the Lua test
            # suite). `;` is a bare statement separator once strings/comments
            # are shielded, so a `function` keyword immediately after one is a
            # real declaration head, not text.
            r"(?:^[ \t]*|;[ \t]*)(?:local[ \t\n]+)?(?:export[ \t\n]+)?function[ \t\n]+([a-zA-Z_][\w.:]*)(?=[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>[ \t\n]*)?\()",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Captures proto-tables or EmmyLua class definitions.
        "class_start": re.compile(
            r"^[ \t]*---@class\s+([a-zA-Z_]\w*)|^[ \t]*(?:local[ \t\n]+)?(?:export[ \t\n]+)?(?:type[ \t\n]+)?([A-Z][a-zA-Z0-9_]*)(?=[ \t\n]*=[ \t\n]*\{)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards): protected calls, assertions, and type checks.
        # C2: error( raises; type/getmetatable/rawequal/ipairs/pairs/next are introspection/iteration. C3: <close|toclose> cleanup's (verified owner); <const> immutability's.
        "safety": re.compile(
            r"\b(pcall|xpcall|assert)\b"
            # #12170: a count hook with no event mask is a watchdog on the running code
            r"|\bdebug\.sethook[ \t]*\([^,()\n]{1,80},[ \t]*(?:\"\"|'')[ \t]*,[ \t]*[\w.]"
        ),
        # 7. safety_bypasses (Unsafe Constructs: environment manipulation and raw access)
        # BUG FIX (#2675): dropped `_G`/`_ENV` (a bare reference to the global
        # table -- `globals` owns it via `\b(_G|_ENV|_VERSION|arg)\b`) and
        # `collectgarbage` (GC control, not a bypass -- `cleanup` owns it).
        # probe_globals in a.lua and probe_cleanup in c.lua each contributed
        # +1 of this rule's +2 over the planted value.
        "safety_bypasses": re.compile(
            r"\b(rawget|rawset|rawlen|debug\.[a-zA-Z0-9_]+|getfenv|setfenv)\b"
            # #12170: a pcall whose result is dropped or an empty error handler swallows the error; `ffi.cast` reinterprets
            # (ruling 2026-12-28: also explicit_casts')
            r"|(?:^|;|\bthen\b|\bdo\b|\belse\b)[ \t]*pcall[ \t]*\("
            r"|\bxpcall[ \t]*\([^\n]{1,160}?,[ \t]*function[ \t]*\([^()\n]{0,40}\)[ \t]*end\b|\bffi\.cast\b",
            re.M,
        ),
        # 8. danger: High-Risk Execution. Dynamic evaluation and OS-level execution hooks.
        # #2878 contract C4: os.remove/os.rename touch one file (cleanup's question, #2843);
        # io.popen and dofile join (C1b/C1c).
        # #12170: `package.loadlib` and `ffi.load` load a native library (C2b).
        "high_risk_execution": re.compile(
            r"\b(os\.execute|os\.exit|io\.popen|load|loadstring|loadfile|dofile|package\.loadlib)\b|\bffi\.load[ \t]*[(\"']"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|\bdir\.rmtree[ \t]*\(|\bvim\.fn\.delete[ \t]*\("
            + ARGS
            + r",[ \t]*[\"']r?f?r[\"'f]|\bvim\.fs\.rm[ \t]*\("
            + ARGS
            + r"\brecursive[ \t]*=[ \t]*true\b"
        ),
        # 9. io: I/O & Network Boundaries. Standard IO library and environment inquiries.
        # #9339: file-handle methods (f:read / f:write / f:lines / f:seek) and io.tmpfile are streams too; io.stdout/io.stderr
        # handles are the console (print's), so they are skipped.
        "io": re.compile(
            r"\b(io\.open|io\.read|io\.lines|io\.input|io\.output|io\.popen|io\.tmpfile|os\.getenv)\b"
            r"|(?<!io\.stdout)(?<!io\.stderr):(?:read|write|lines|seek)\s*[(\"'{]"
            # #12170: a file move, LuaSocket's request, a query on a database handle
            r"|\bos\.rename\b|\b(?:http|https)\.request[ \t]*[({\"']"
            r"|(?<![\w])\w{0,30}(?:db|sql|sqlite|pg|conn)\w{0,10}:(?:exec|execute|query|nrows|urows)[ \t]*[(\"']"
        ),
        # 10. api (Public / Exported Surface). Functions NOT marked local or explicit module returns.
        # BUG FIX #2657: The 'return M' module-export idiom is anchored to column 0 (^return)
        # to avoid false positives on indented function-body returns, which spiked risk_api_exposure.
        # BUG FIX #2730 (api contract): `[^_]` accepted ANY non-underscore
        # character, so `function ()` -- an anonymous function, which
        # declares no name at all -- counted as a public declaration (16 of
        # the crucible corpus's 288 matches). Requiring a letter keeps the
        # `_`-prefixed private-by-convention exclusion the class was written
        # for while demanding a real name.
        "api": re.compile(
            r"^[ \t]*function\s+[A-Za-z][\w.:]*|^return[ \t]+[a-zA-Z_]\w*[ \t]*$|---@public|\bexport\b",
            re.M,
        ),
        # 11. flux: State Mutation. State mutation (assignments and table mutators).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `local x = v` declares (corollary 1); a bare `x = v` writes (a global, an
            # upvalue, or a re-assignment). A `{ key = value, }` line is a table
            # constructor field, not a statement. `table.concat` reads.
            # A statement also starts after `then` / `do` / `else` / `repeat` or a closing
            # `)` (`function (x) x = nil end`), and may write several targets at once
            # (`a, t[i] = 1, 2`). A `table.*` mutator counts when called, not when passed.
            r"(?:^|;|\bthen\b|\bdo\b|\belse\b|\brepeat\b|\))[ \t]*(?!local\b)"
            r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]\n]{0,80}\])*"
            r"(?:[ \t]*,[ \t]*[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]\n]{0,80}\])*)*"
            r"[ \t]*=(?![=])(?![^\n(]{0,300},[ \t]*(?m:$))"
            r"|\btable\.(?:insert|remove|move|sort)\b(?=[ \t]*[({])"
            r"|\bffi\.(?:copy|fill)\b(?=[ \t]*\()",  # #12170: writes into the buffer
            re.M,
        ),
        # #11125: a `name =` directly inside a `{ }` table constructor is a field, not a statement
        "_scope_filters": {"state_mutation": "outside_literals+table_field"},
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code trails.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a trailing `then` / `do`, a quote / `{` argument, or a
        # bare `function name` / `return value`), not just the keyword. `---` doc lines are not commented-out code.
        "dead_code": re.compile(
            commented_keyword_statement(
                "if|local|function|for|while|print|return",
                marker=r"(?<!-)--(?:\[=*\[)?",
                extra=r"[^\n]{0,400}[ \t](?:then|do)[ \t]*(?m:$)"
                r"|[ \t]+[\"'{]"
                r"|(?:(?<=function)|(?<=return))[ \t]+[\w.:]+[ \t]*(?m:$)",
            ),
            re.M,
        ),
        # 13. doc: Structured Documentation. LDoc/EmmyLua style documentation.
        "doc": re.compile(
            r"---@(?:param|return|field|see|alias|private|protected|diagnostic)|---\s*[A-Z]",
            re.M,
        ),
        # 14. test: Testing & Assertions. Busted, LuaUnit, and custom verification markers.
        "test": re.compile(
            # #2852 contract C1: bare assert( is Lua's runtime guard -- safety's hit; the framework form is the matcher chain assert.<chain>
            r'\b(?:setup|teardown|busted|luassert|mock|stub|spy|luaunit|Test[A-Z]\w*)\b|\bassert\s*\.|\b(?:describe|it)\s*[\'"(]'
            r"|(?<![\w.:])(?:before|after)_each[ \t]*\(|(?<![\w.:])(?:lazy|strict)_(?:setup|teardown)[ \t]*\("  # #12170
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Lua coroutines and task schedulers.
        "concurrency": re.compile(
            # #12170: asking for a coroutine's status starts, awaits and hands off nothing; OpenResty's threads and timers do
            r"\b(ngx\.thread\.(?:spawn|wait)|ngx\.timer\.(?:at|every)|coroutine\.(?:create|resume|yield|wrap|close)|task\.(?:spawn|wait|defer|delay)|uv\.[a-zA-Z0-9_]+)\b"
        ),
        # 16. ui_framework: UI / View Components. Game engine hooks (LÖVE, Solar2D, Defold, Roblox).
        "ui_framework": re.compile(
            r"\b(love\.[a-zA-Z0-9_]+|display\.new[a-zA-Z0-9_]+|gui\.[a-zA-Z0-9_]+|Roact\.[a-zA-Z0-9_]+|Instance\.new)\b"
        ),
        # 17. closures: Closures / Anonymous Functions. Anonymous function depth.
        "closures": re.compile(r"(?:^|[(=,\s])function\s*\([^)]*\)", re.M),
        # 18. globals: Global / Shared State. Access to global registries.
        "globals": re.compile(
            # #2858 contract corollary 3: `arg` is the script's global argument
            # table only when it is not being declared as a local (`local arg =
            # {...}`), assigned, or read as a field (`t.arg`).
            r"\b(?:_G|_ENV|_VERSION)\b|(?<!local )(?<![\w.:])arg\b(?![ \t]*=(?![=]))|^[ \t]*[A-Z][A-Z0-9_]*[ \t]*=(?![=])",
            re.M,
        ),
        # 19. decorators: Decorators / Annotations. EmmyLua annotations.
        "decorators": re.compile(r"^[ \t]*---@[a-zA-Z_]\w*", re.M),
        # 20. generics: Generics / Type Parameters. EmmyLua generic type annotations (counted on the raw text, `raw_directive_rules`, #9450).
        "generics": re.compile(r"^[ \t]*---@(?:generic|type)[ \t]+[a-zA-Z_]\w*(?:<[^>\n]*>)?", re.M),
        # 21. comprehensions: Iterators / Comprehensions. Functional iterator patterns.
        "comprehensions": re.compile(
            r"\b(?:pairs|ipairs|next|string\.gmatch)\b|\b(?:lume|moses|_\.)(?:map|filter|reduce|each|find|any|all)\b"
        ),
        # 22. scientific: Numerical / Compute Libraries. Standard math library.
        # Rulings 2026-12-28 (#12170): abs / ceil / floor / max / min and integer bit work (`bit32`, `<<`, `>>`) are sites in no
        # language, and `//` is an operator, not a library call. Torch is the array library.
        "scientific": re.compile(
            r"\bmath\.(?!(?:abs|ceil|floor|max|min)\b)[a-zA-Z0-9_]+\b"
            r"|\btorch\.(?!(?:save|load|class|type|include|packageLuaPath|test)\b)[A-Za-z]\w{0,40}[ \t]*\("
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Metatable overrides and Dunder methods.
        "reflection_metaprogramming": re.compile(
            r"\b(__index|__newindex|__call|__add|__sub|__mul|__div|__mod|__pow|__unm|__idiv|__band|__bor|__bxor|__bnot|__shl|__shr|__concat|__len|__eq|__lt|__le|__gc|__close|__mode)\b"
            # #12170: a metatable set or read, code built from text, the debug library's introspection, a global by its name
            r"|\b[sg]etmetatable[ \t]*\(|(?<![\w.:])load(?:string)?[ \t]*[(\"']"
            r"|\bdebug\.(?:[sg]et\w{1,20}|upvalueid|upvaluejoin)[ \t]*\(|(?<![\w.])_G\[[ \t]*+(?![\"'\d])"
        ),
        # 24. import (Dependency Inclusions)
        # `loadfile("x.lua")` reads the file as `dofile` does (#10716).
        # #9474: a protected loader call (`pcall(require, 'x')`, `xpcall(dofile, handler, 'x')`) binds the unit too.
        # #3641: possessive blanks around the optional `(`: linear, same matches
        "import": re.compile(
            r"\b(?:require|dofile|loadfile)\b[ \t\n]*+\(?[ \t\n]*+['\"]"
            r"|\bx?pcall[ \t\n]*\([ \t\n]*(?:require|dofile|loadfile)[ \t\n]*,[ \t\n]*(?:[\w.]{1,64}[ \t\n]*,[ \t\n]*)?['\"]",
            re.M,
        ),
        # #3641: possessive blanks around the optional `(`: linear, same matches
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (LUA) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Anchored to `^[ \t]*`. In Lua, modules are simply tables
            # returned by the `require` function. They are frequently lazy-loaded
            # inside local functions or conditionally assigned. Furthermore, because
            # the regex demanded the assignment (`local x = require...`) to touch the
            # left margin, it missed indented conditionals and inline evaluations entirely.
            #
            # THE FIX: Stripped the `^` anchor and completely deleted the bloated
            # variable-assignment capture group. We now scan directly for the `require`
            # or `dofile` boundary.
            #
            # [ THE PARENTHESIS SHIELD ]
            # Lua allows calling functions with a single string argument without
            # parentheses: `require "math"` vs `require("math")`. The `\(?` safely
            # bridges both syntaxes.
            # =====================================================================
            # #10124: a member of that name (`loader.require`, `obj:require`, `x.dofile`) is not the loader;
            # `..` concatenation and the globals table (`_G.require`, `_ENV.require`) are.
            r"\b(?:require(?:(?<![.:]require)|(?<=\.\.require)|(?<=(?<![\w.:])_G\.require)|(?<=(?<![\w.:])_ENV\.require))"
            r"|dofile(?:(?<![.:]dofile)|(?<=\.\.dofile)|(?<=(?<![\w.:])_G\.dofile)|(?<=(?<![\w.:])_ENV\.dofile)))"
            r"[ \t\n]*+\(?[ \t\n]*+['\"]([^'\"]+)['\"]"
            # #10716: `loadfile("x.lua")` compiles that file. A literal that is only the head of a
            # concatenation (`loadfile("a/" .. name)`) names no file.
            r"|(?<![\w.:])(?:(?:_G|_ENV)\.)?loadfile[ \t\n]*+\(?[ \t\n]*+['\"]([^'\"]+)['\"](?![ \t\n]*+\.\.)"
            r"|\bx?pcall[ \t\n]*\([ \t\n]*(?:require|dofile|loadfile)[ \t\n]*,[ \t\n]*(?:[\w.]{1,64}[ \t\n]*,[ \t\n]*)?['\"]([^'\"]+)['\"]",
            re.M,
        ),
        # 25. ownership: Authorship metadata in comments.
        # #2882 contract: C2 `Copyright:`/`License:` out
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:--+(?:\[\[)?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]", re.I),
        # 31. ssr_boundaries: View Horizon. Server-side rendering (Lapis/OpenResty).
        "ssr_boundaries": re.compile(r"\b(ngx\.say|ngx\.print|ngx\.exit|ngx\.req|lapis\.Serve|lapis\.Application)\b"),
        # 32. events: Pub/Sub Network. Signal handlers and event brokers.
        "events": re.compile(
            # #12170: `on` / `emit` / `Connect` count as calls, not as a declared function or a name
            r"\b(?:dispatchEvent|EventEmitter|FireServer|FireClient)\b"
            r"|(?<!function )\bemit\b[ \t]*[({\"']"
            r"|\blove\.event\.push\b|\bworker_events\.post(?:_local)?\b|:publish[ \t]*\(|\b\w{0,30}producer:new[ \t]*\("
        ),
        # 33. dependency_injection: Inversion of Control. Service locator patterns.
        "dependency_injection": re.compile(r"\b(inject|container:get|container:resolve|Locator)\b"),
        # 34. macros: Preprocessor Hooks. (Lua lacks a native preprocessor).
        "macros": None,
        # 35. pointers: Memory Map. FFI raw memory interactions.
        # #11125: `cdef`, `typeof`, `sizeof`, `alignof` and `offsetof` describe types and take or follow no address.
        "pointers": re.compile(r"\bffi\.(?:cast|new|string|copy|fill|addressof)\b"),
        # 36. memory_alloc: Manual Memory Management. Garbage collection triggers and FFI malloc.
        # #10892: `ffi.C.free` is a release, counted by `cleanup`.
        "memory_alloc": re.compile(r"\b(ffi\.C\.malloc|ffi\.C\.calloc|ffi\.C\.realloc|collectgarbage)\b"),
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics.
        "telemetry": re.compile(
            r"\b(?:log\.(?:info|warn|error|debug|trace)|ngx\.log|ngx\.ERR|ngx\.INFO)\b"
            r"|\b\w{0,30}logger[.:](?:debug|info|warn|error|fatal|log)[ \t]*[(\"']"  # #12170: LuaLogging's object
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        "debug_prints": re.compile(
            r"\b(print|warn|io\.write)\b|\bio\.std(?:out|err):write\b|\bpretty\.dump[ \t]*\("  # #12170
        ),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax.
        "explicit_casts": re.compile(
            r"\b(ffi\.cast|tonumber|tostring)\b"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?:\bstring\.byte[ \t]*\([^(),\n]{1,60},|:byte[ \t]*\()[ \t]*1[ \t]*,[ \t]*(?:-1|#[\w.]{1,40})[ \t]*\)|\b(?:string|utf8)\.char[ \t]*\("
            # #12203: a float with an integer value to an integer; `math.floor` rounds and is not a site
            r"|\bmath\.tointeger[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #2898: `assert` removed -- safety's token (its rule already counts it).
        # #12170: LuaUnit's fatal call stops the test (ruling 2026-12-11)
        "panics_and_aborts": re.compile(r"\b(error|os\.exit)\b|\b(?:luaunit|lu)\.fail[ \t]*\("),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9339: host-library sleeps (LuaSocket, OpenResty, luaposix) and the boot-loader delay.
        "thread_sleeps": re.compile(
            r'\b(task\.wait|loader\.delay|socket\.sleep|ngx\.sleep|posix\.(?:unistd\.)?u?sleep|os\.execute\s*\(?[\'"]sleep)\b'
            # #12170: more hosts' sleeps, and a timer (ruling 2026-12-11: also concurrency's)
            r"|\b(?:love\.timer|uv|luv|cqueues|copas|system)\.sleep\b|\bngx\.timer\.(?:at|every)\b"
            r"|\b\w{0,30}timer:start[ \t]*\([ \t]*\d|\buv\.timer_start\b"
        ),
        # 43. bitwise_ops (Bitwise Operations). #9339: `^` is exponentiation in Lua (xor is binary `~`).
        # `<<` `>>` `&` `|` need an operand on both sides, so a `"|"` / `">>> "` string or log marker is not counted.
        "bitwise_ops": re.compile(r"(?:(?<=[\w)\]}])|(?<=[\w)\]}] ))(?:<<|>>|&|\|)(?=\s*[\w(\-~{#\"'])|~(?!=)"),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(r"\b(mutex|lock|semaphore|critical_section|uv\.mutex)\b", re.I),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"<\s*const\s*>"),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"\b(ffi\.C\.free|collectgarbage(?![ \t]*\([ \t]*[\"\'](?:stop|restart|isrunning|count|setpause|setstepmul|incremental|generational)\b)|io\.close)\b|:[ \t]*close\b|<\s*(?:close|toclose)\s*>"
            r"|\bos\.remove\b|\blfs\.rmdir\b|:shutdown[ \t]*\("  # #12170: external state removed, a socket shut down
        ),  # #2888 C4: collectgarbage("stop"/"restart"/...) configures the collector
        # 47. encapsulation
        # #2766: contract-level absence. `local` is lexical scoping of every variable
        # (scope is not API visibility) and `---@private` is a doc annotation, not a
        # language construct. Lua's module-privacy idiom (not returning a name from
        # the module table) is structural, not a marker.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        # #12201: a subscription call (`:on`, `:Connect`, `subscribe`), a signal or editor hook, or a handler
        # assigned to an `on...` property. A declared `function x:on` is none; assigning nil removes one.
        "listeners": re.compile(
            r"(?<!function )(?<![\w])(?:on|once)[ \t]*[({]"
            r"|(?<!function )\b(?:subscribe|addEventListener|Connect(?:Parallel)?|Once|RegisterEvent|nvim_create_autocmd)[ \t]*[({\"']"
            r"|:SetScript[ \t]*\([ \t]*[\"']On\w{1,40}[\"'][ \t]*,(?![ \t]*nil\b)"
            r"|(?<!function )\bsignal\.signal[ \t]*\("
            r"|\.(?:on(?:click|change|input|submit|load|message|error|close|open|focus|blur|keydown|keyup|keypress|resize"
            r"|scroll|abort|progress|timeout|data|mouse[a-z]{2,10})|On[A-Z]\w{1,40})[ \t]*=(?!=)"
            r"(?![ \t]*(?:nil\b|true\b|false\b|[\"'\d{]))"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(xdescribe|xit|skip)\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Lua Specifics) ---
        # auth_middleware (#3004): contract-level absence. Lua is an embedded
        # scripting language -- authentication belongs to the host (openresty's
        # access phase, a game engine's account service); no native vocabulary.
        "auth_middleware": None,
        "serialization_parsing": re.compile(r"\b(string\.dump|loadstring|load|cjson\.decode|cjson\.encode)\b"),
        # #9339: method-form s:match( / s:gmatch( / s:gsub( count; s:find only with a string-literal pattern (a plain-value find is not a pattern).
        "regex_execution": re.compile(
            r"\b(string\.match|string\.gmatch|string\.find|string\.gsub)\b|:(?:match|gmatch|gsub)\s*[(\"']|:find\s*\(\s*[\"']"
        ),
        "time_date_logic": re.compile(r"\b(os\.time|os\.clock|os\.date|os\.difftime)\b"),
        # #2898: the coroutine.* family removed -- in-process control transfer is
        # concurrency's (its rule already counts `coroutine`); a bridge crosses a
        # process boundary, which os.execute/io.popen do.
        "ipc_rpc_bridges": re.compile(r"\b(os\.execute|io\.popen)\b"),
        # system_config_mutation (#3084): contract-level absence. embedded
        # scripting layer; host config is reachable only through os.execute
        # command text (high_risk_execution's boundary).
        "system_config_mutation": None,
    },
}
