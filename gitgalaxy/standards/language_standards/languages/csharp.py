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
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_C_STYLE_GENERIC,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    SIZED_ARG,
    commented_keyword_statement,
)
from .._tree_and_bytes import DOTNET_BYTES_TEXT, DOTNET_TREE_DELETE

# #12170 ui_framework: the WinForms and WPF control and panel classes.
_WIN_CONTROLS = (
    r"(?:Form|Button|Label|TextBox|RichTextBox|CheckBox|RadioButton|ComboBox|ListBox|ListView|TreeView|DataGridView"
    r"|DataGrid|PictureBox|ProgressBar|NumericUpDown|DateTimePicker|TabControl|TabPage|TabItem|GroupBox|FlowLayoutPanel"
    r"|TableLayoutPanel|SplitContainer|MenuStrip|ToolStrip|StatusStrip|ContextMenuStrip|ToolStripMenuItem|MenuItem|ToolTip"
    r"|OpenFileDialog|SaveFileDialog|FolderBrowserDialog|ColorDialog|FontDialog|StackPanel|WrapPanel|DockPanel|Grid"
    r"|TextBlock|ScrollViewer|UserControl|Window)"
)

# #12194: a call's arguments, one level of nesting deep
_CSHARP_LOG_ARGS = r"\((?:[^()]|\([^()]{0,60}\)){0,200}\)"

# Standalone C# attribute lines (`[Obsolete("...", true)]`, `[Experimental(...)]`,
# `[return: NotNullIfNotNull("x")]`) are metadata declarations (C1), not calls.
_CSHARP_ATTRIBUTE_LINE = re.compile(
    r"^[ \t]*\[(?:[^\[\]\n]|\((?:[^()\n]|\([^()\n]{0,100}\)){0,100}\)){1,600}\](?=[ \t]*(?://|$))",
    re.M,
)


def _blank_csharp_attributes(text: str) -> str:
    return _CSHARP_ATTRIBUTE_LINE.sub(lambda m: " " * len(m.group(0)), text)


# #11127: a receiver wrapped in syntax that hides its name from the call scan, which then guessed by the
# method name alone: `x!.F()`, `(x).F()`, `((T)x).F()`, `(x as T).F()`, `(new T()).F()`. The wrapper is
# blanked at the same length, leaving the name (or the written type) as the receiver.
_CSHARP_NOT_NULL = re.compile(r"(?<=[\w\])])!(?=\??\.[A-Za-z_])")
_CSHARP_PATH = r"[A-Za-z_]\w{0,127}(?:\.[A-Za-z_]\w{0,127}){0,8}"
_CSHARP_TYPE_NAME = r"[A-Z]\w{0,127}(?:\.[A-Z]\w{0,127}){0,8}"
# `(` that is not a call's or a generic call's argument list: it follows punctuation, `=>`, `return` or `await`
_CSHARP_GROUP_OPEN = r"(?:(?<=[{};=(,&|?:\[])|(?<==>)|(?<=\breturn)|(?<=\bawait)|^)([ \t]{0,80})"
_CSHARP_WRAPPED_RECEIVERS = tuple(
    re.compile(_CSHARP_GROUP_OPEN + body + r"(?=\??\.[A-Za-z_])", re.M)
    for body in (
        rf"\([ \t]*\([ \t]*(?P<keep>{_CSHARP_TYPE_NAME})[ \t]*\)[ \t]*{_CSHARP_PATH}[ \t]*\)",
        rf"\([ \t]*{_CSHARP_PATH}[ \t]+as[ \t]+(?P<keep>{_CSHARP_TYPE_NAME})[ \t]*(?:\?[ \t]*)?\)",
        rf"\((?P<keep>[ \t]*new[ \t]+{_CSHARP_TYPE_NAME}[ \t]*\([^()\n]{{0,200}}\)[ \t]*)\)",
        rf"\([ \t]*(?P<keep>{_CSHARP_PATH})[ \t]*\)",
    )
)


def _keep_receiver(m: "re.Match[str]") -> str:
    """The match with everything but `keep` (and the text before the group) turned to blanks."""
    start, (lo, hi) = m.start(), m.span("keep")
    whole, lead = m.group(0), len(m.group(1))
    return whole[:lead] + " " * (lo - start - lead) + m.group("keep") + " " * (m.end() - hi)


def _csharp_calls_view(text: str) -> str:
    text = _CSHARP_NOT_NULL.sub(" ", _blank_csharp_attributes(text))
    for pattern in _CSHARP_WRAPPED_RECEIVERS:
        text = pattern.sub(_keep_receiver, text)
    return text


# #11123: the parts of a cast type. Generic argument runs stop at `( ) ; { } =`, so each `<` has one reading (ReDoS-safe).
_CSHARP_BUILTIN = (
    "sbyte|byte|short|ushort|int|uint|long|ulong|nint|nuint|char|float|double|decimal|bool|string|object|dynamic"
)
_CSHARP_ARGS = r"[^<>();{}=]{0,80}"
_CSHARP_GENERIC = rf"<{_CSHARP_ARGS}(?:<{_CSHARP_ARGS}(?:<{_CSHARP_ARGS}>{_CSHARP_ARGS}){{0,4}}>{_CSHARP_ARGS}){{0,4}}>"
_CSHARP_NAME = rf"[{CAPITAL}][{ID_CONTINUE}]*"
_CSHARP_NAMED_TYPE = (
    rf"(?:global::)?{_CSHARP_NAME}(?:\.{_CSHARP_NAME}){{0,8}}(?:{_CSHARP_GENERIC}(?:\.{_CSHARP_NAME})?)?"
)
_CSHARP_TYPE_SUFFIX = r"\??(?:\[,{0,4}\]\??){0,3}\*{0,2}"
# what may follow a cast's `)`: a primary or a prefix operator, never an operator keyword (`(x) is T`, `(x) switch`)
_CSHARP_OPERAND = (
    r"(?!(?:is|as|and|or|when|switch|with|in|equals|on|where|select|orderby|group|join|let|into|ascending|descending)\b)"
    r"""(?:[\w$@("'~]|!(?!=))"""
)
# a tuple type, `(int, Foo b)`, and a function-pointer type, `delegate* unmanaged[Cdecl]<int, void>`
_CSHARP_ELEMENT = (
    rf"(?:(?:{_CSHARP_BUILTIN})\b|{_CSHARP_NAMED_TYPE}){_CSHARP_TYPE_SUFFIX}(?:[ \t]+[{ID_CONTINUE}]{{1,80}})?"
)
_CSHARP_TUPLE_TYPE = rf"\(\s*{_CSHARP_ELEMENT}(?:\s*,\s*{_CSHARP_ELEMENT}){{1,7}}\s*\)"
_CSHARP_ARGUMENTS = r"<[^<>;{}=]{0,80}(?:<[^<>;{}=]{0,80}>[^<>;{}=]{0,80}){0,4}>"
_CSHARP_FUNCTION_POINTER = (
    rf"delegate[ \t]*\*[ \t]*(?:(?:un)?managed(?:[ \t]*\[[^\[\]\n]{{0,80}}\])?[ \t]*)?{_CSHARP_ARGUMENTS}"
)

# #11123: a conversion call is an explicit cast (owner Q1, 2026-12-02, first ruled on Java). The BCL's static conversion
# API: `Convert`, `BitConverter`, `Parse` / `TryParse` of the value types, the `From*` factories of the date and time
# types, `Enum.ToObject`, the `char` code-point conversions, and LINQ `Cast<T>()`. Instance conversions are
# `_CSHARP_INSTANCE_CONVERSIONS`.
_CSHARP_PARSED_TYPES = (
    "sbyte|byte|short|ushort|int|uint|long|ulong|nint|nuint|char|float|double|decimal|bool|"
    "SByte|Byte|Int16|UInt16|Int32|UInt32|Int64|UInt64|Int128|UInt128|IntPtr|UIntPtr|Half|Single|Double|Decimal|Boolean|Char|"
    "DateTimeOffset|DateTime|DateOnly|TimeOnly|TimeSpan|Guid|Enum|Version|IPAddress|IPEndPoint|BigInteger"
)
_CSHARP_CONVERSION_CALL = (
    r"(?<![\w.])(?:(?:global::)?System\.(?:Numerics\.|Net\.)?)?(?:"
    r"Convert\.(?:To\w+|From\w+|TryTo\w+|TryFrom\w+|ChangeType)"
    r"|BitConverter\.(?:To\w+|GetBytes|TryWriteBytes|\w+BitsTo\w+|\w+To\w*Int\d+Bits)"
    rf"|(?:{_CSHARP_PARSED_TYPES})\.(?:Try)?Parse(?:Exact)?(?:[ \t]*{_CSHARP_ARGUMENTS})?"
    r"|(?:DateTimeOffset|DateTime|DateOnly|TimeOnly|TimeSpan)\.From\w+"
    r"|Enum\.ToObject"
    r"|(?:char|Char)\.(?:ConvertToUtf32|ConvertFromUtf32|GetNumericValue)"
    rf")[ \t]*\(|\.Cast[ \t]*{_CSHARP_ARGUMENTS}[ \t]*\("
)


# #12203 (owner ruling 2026-12-28): the reinterpretations (`Unsafe.As`, `MemoryMarshal.Cast`; safety_bypasses sites too), value to
# text (`x.ToString()`, with a format argument too), the collection conversions (LINQ, EF Core `Async`, immutable and frozen),
# `decimal.ToInt32`, `new decimal(x)` and `new string(chars)`. `new string('-', 40)` repeats a character and converts nothing;
# `new string(` consumes only the `(`, so a conversion inside it still counts.
_CSHARP_INSTANCE_CONVERSIONS = (
    rf"\b(?:Unsafe\.(?:As|BitCast)|MemoryMarshal\.(?:Cast|AsBytes))(?:[ \t]*{_CSHARP_ARGUMENTS})?[ \t]*\("
    r"|\.[ \t]*To(?:String|CharArray|(?:List|Array|Dictionary|HashSet|Lookup)(?:Async)?|(?:Immutable|Frozen)\w{0,20})"
    rf"(?:[ \t]*{_CSHARP_ARGUMENTS})?[ \t]*\("
    r"|(?<![\w.])(?:System\.)?(?:decimal|Decimal)\.To(?:S?Byte|U?Int(?:16|32|64)|Single|Double|OACurrency)[ \t]*\("
    r"|\bnew[ \t]+(?:decimal|Decimal)[ \t]*\((?![ \t]*\))"
    r"""|\bnew[ \t]+(?:string|String)[ \t]*\((?=[ \t]*[^ \t'")\n](?:[^(),\n]|\((?:[^()\n]|\([^()\n]{0,40}\)){0,60}\)){0,80}\))"""
)


def _not_after_keywords(*keywords: str) -> str:
    """#9424: negative lookbehinds so a `(` right after a control keyword (0-2 blanks) opens a condition, never a cast."""
    return "".join(rf"(?<!\b{k})(?<!\b{k}[ \t])(?<!\b{k}[ \t][ \t])" for k in keywords)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "C# 14 / .NET 10 / Modern ASP.NET Core & Blazor",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, legacy ASP.NET, and build-tooling formats.
    "extensions": [
        ".cs",
        ".csx",
        ".razor",
        ".cshtml",
        ".cake",
        ".linq",
        ".ashx",
        ".asmx",
        ".ascx",
        ".svc",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": ["build.cake"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".cs",
        ".csproj",
        ".sln",
        "packages.config",
        "nuget.config",
        "global.json",
        "App.config",
        "Web.config",
        "project.json",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["dotnet-script", "csi"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    "scarcity_bounds_dialect": "csharp",
    "temporal_verbs_dialect": "csharp",
    # C# `using` directives resolve by declared namespace and type name, never by file path or bare stem
    # (`core/csharp_namespaces.py`); read raw source so raw/verbatim/interpolated string literals and comments
    # are masked in a single C#-aware linear pass before `_dependency_capture` runs.
    "import_capture_raw": True,
    "imports_follow_csharp_namespaces": True,
    # #8161 (PR 5): record each callee's argument counts and argument types at its call sites, and each unit's
    # declared parameter types and the counts it accepts (defaults, `params` / `vararg`), so the call resolver
    # chooses among same-named overloads (call_resolver.OVERLOAD_LANGS, core/overload_types.py)
    "calls_out_arities": True,
    "calls_out_arg_types": True,
    # #8161 (PR 5, X3): receiver types for the call resolver's `typed` step: `JsonWriter writer` / `var w = new
    # JTokenWriter()` / a field types `writer.WriteValue()` (core/overload_types.receiver_types). Not Kotlin yet: on
    # kotlinpoet it adds recall (35.9 -> 39.1) but its nested same-named `Builder` classes cost precision (97.3 -> 97.0)
    "calls_out_receiver_types": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "args": "outside_literals",
            "high_risk_execution": "outside_literals+typed_receiver",
            "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185
        },  # #9784
        "_typed_receivers": {"high_risk_execution": {"r_thread": ("Thread",)}},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #3644: type-argument lists before `(` (`static_cast<int>(`, `new Array<T>()`).
        "calls_out": CALLS_OUT_C_STYLE_GENERIC,
        "_calls_out_rewrite": _csharp_calls_view,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "foreach",
                "nameof",
                "default",
                "var",
                "is",
                "not",
                "or",
                "and",
                "when",
                "lock",
                "this",
                "base",
                "new",
                "static",
                "internal",
                "private",
                "protected",
                "public",
                "in",
                "out",
                "ref",
                "fixed",
                "checked",
                "unchecked",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. EXCLUDES throw (Error Exits).
        # Includes pattern matching (and, or, not) and null-coalescing.
        "branch": re.compile(
            r"\b(if|else|switch|case|default|for|foreach|while|do|yield\s+return)\b|\?\?|(?<=\s)\?(?=\s)"
        ),
        "short_circuit": re.compile(r"&&|\|\||\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks for methods, primary constructors, and lambdas.
        "args": re.compile(
            # =====================================================================
            # [ THE GHOST ARGS SHIELD (C#) ]
            # To prevent hallucinating standard function invocations, we demand structural proof.
            # Branch 1: Standard Methods MUST have a return type (e.g., `Task<T> Foo(...)`).
            # Branch 2: Constructors lack return types, so they MUST be anchored to `:` or `{`.
            # Branch 3: Standard fat-arrow lambdas.
            # Upgraded all spaces to `[ \t\n]+` to support Pathological vertical parameters.
            # QUADRATIC BLOWUP FIX: Branch 3's bare-identifier lambda form
            # (`[a-zA-Z_$][\w_$]*` with no \b anchor, unlike Branches 1/2
            # which are `^`-anchored) got retried at every position in a
            # long `=>`-less line, backtracking O(n) per position for
            # O(n^2) total (same bug found and fixed in javascript's args).
            # Bounded to {0,100}; real identifiers don't get that long.
            # =====================================================================
            # #1209: parameter-list span wrapped in its own capture group
            # in all three branches (was only reachable via group(0), the
            # whole match including the attribute/modifier/return-type/
            # name prefix, or for lambdas nothing at all) so detector.py's
            # counter isolates just the real parameter text -- the
            # whole-match fallback overcounted every zero/one-arg
            # signature by +1 the same way Python's did (#1199). Name
            # groups added to branches 1/2 too, purely so existing
            # extraction tests keep passing.
            r"(?:"
            # 1. Standard Methods
            r"^[ \t]*(?:\[[^\]]*\][ \t\n]*){0,5}(?:(?:public|private|protected|internal|static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|file|ref|scoped|readonly)[ \t\n]+){0,5}(?:(?!(?:new|if|for|while|switch|return|yield|delegate|event)\b)(?:[\w<>\[\]?,.*]|\([^()]{0,100}\))+[ \t\n]{1,200}){1,10}(operator[ \t\n]+(?:[+\-*/%&|^~!=<>]+|true|false|[\w_$.]+)|(?!(?:new|if|for|while|switch|return|yield|delegate|event)\b)["
            + ID_CONTINUE
            + r"]+)(?:[ \t\n]*<[^>]{0,100}>)?[ \t\n]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))|"
            # 2. Constructors
            r"^[ \t]*(?:(?:public|private|protected|internal|static|unsafe)[ \t\n]+)?(["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]*<[^>]{0,100}>)?[ \t\n]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))[ \t\n]*(?::[ \t\n]*(?:base|this)|[{])|"
            # 3. Lambdas
            r"(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)|[" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})[ \t\n]*=>"
            r")",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and const/readonly (Immutability).
        # #8010: `=>` is closures' alone (a lambda arrow is not a declaration keyword).
        "structural_boundaries": re.compile(
            r"\b(var|return|break|continue|class|interface|struct|record|enum|using|namespace|yield|await|delegate|event|init|required|field|implements|extends|declare)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES types/classes.
        #
        # =====================================================================
        # [ CONTEXT: C# "IRON WALL" FUNCTION EXTRACTOR & REDOS SHIELD ]
        # PURPOSE: Anchors executable logic blocks (methods) in C# up to C# 14.
        # VULNERABILITY: C# allows massive return types (e.g., nested tuples),
        #   generics, and explicit interface implementations. If spaces are allowed
        #   freely inside unbounded quantifiers, massive Roslyn test strings cause
        #   Catastrophic Backtracking, locking the Python GIL at the C-level.
        # THE FIX: Strict character exclusion, numeric bounding, and mutual
        #   exclusivity between word characters and spaces.
        #
        # [ THE VERTICAL IRON WALL UPDATE ] (Hard-learned from Pathological Fuzzer):
        #   Developers often place attributes, modifiers, return types, and names
        #   on completely separate lines. We replaced horizontal spaces `[ \t]+`
        #   with strictly bounded multi-line spaces `[ \t\n]+`. We EXPLICITLY DO NOT
        #   use `\s+` because unbounded wildcards with newlines trigger ReDoS.
        # =====================================================================
        "func_start": re.compile(
            # 1. THE HORIZONTAL ANCHOR & ATTRIBUTE SHIELD
            # Anchors to the line start. Steps over C# attributes [Obsolete], [Fact], etc.
            # [REDOS ARMOR]: the body is bounded (`{0,250}` units) so a missing closing bracket
            # can't spiral across the entire file. `{0,5}` caps the max number of stacked attributes.
            # [VERTICAL FIX]: `[ \t\n]*` allows attributes to sit on lines above the function.
            # #3320: a `[...]` run at a line start had three derivations (this shield, the
            # return-type loop's single `[`/`]` chars, and its `\[[^\]]{0,80}\]` token), so
            # k adjacent brackets parsed 3^k ways on failure (`[GetA][Get0][G1][operator]1True`
            # x6 lines = 12s). Brackets now have ONE owner: this shield at the line start, and
            # the return-type token's `\[...\]` suffix (`int[]`, `T[,]`); `[` is gone from the
            # token's char class; a token may START with `[` only as an empty rank specifier
            # (`byte [] M()`, `T [,] M()`). The shield body tolerates two levels of nested brackets
            # (`[A(new int[] {1})]`, `[A([B])]`) with char classes that exclude `[`/`]`, so each
            # attribute still parses exactly one way.
            # Same mechanism for angle brackets: the return-type token had `<` as a char AND as the
            # start of its `<...>` group, so `.C0<int>.C1<int>...` (NestedGenericClasses.cs, 260
            # levels) parsed 2^k ways. The `<` char alternative now applies only where the group
            # cannot match (3+ levels of nesting), so each `<` has one owner.
            r"^[ \t]*(?:\[(?:[^\[\]]|\[(?:[^\[\]]|\[[^\[\]]{0,40}\]){0,80}\]){0,250}\][ \t\n]*){0,5}"
            # =====================================================================
            # [THE INSTANTIATION SHIELD]: AST-FREE HALLUCINATION PREVENTION
            # If an object instantiation `new TargetFunc()` is poorly indented against
            # the left margin, the engine will hallucinate it as a constructor definition
            # (because constructors naturally lack return types).
            # FIX: Forcefully abort matching if the sequence begins with the 'new' keyword
            # followed immediately by an identifier and an opening parenthesis.
            # =====================================================================
            r"(?!new[ \t\n]+[@" + ID_START + r"$][" + ID_CONTINUE + r"$.]*(?:<[^>]{0,100}>)?[ \t\n]*\()"
            r"(?:"
            # 2. MODIFIERS (Linkage, Storage, & Access)
            # Matches `public async`, `protected internal static`, etc.
            # [VERTICAL FIX]: `[ \t\n]+` allows modifiers to wrap across newlines.
            r"(?:(?:public|private|protected|internal|static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|file|ref|readonly)[ \t\n]+){1,5}"
            # 3. THE "IRON WALL" RETURN TYPE
            # Safely captures complex modern C# return types before the function name.
            # Supports: standard types `int`, arrays `int[]`, generics `List<T>`,
            # namespaces `System.Threading.Tasks.Task`, tuples `(int, string)`, and nullables `string?`.
            # [REDOS ARMOR 1]: `(?![ \t]*#)` prevents the engine from crossing into a #region or #if block.
            # [REDOS ARMOR 2]: The character class `[...]+` STRICTLY FORBIDS spaces/tabs. The `[ \t\n]+`
            # follows it outside the group. This mutual exclusivity guarantees O(N) parsing.
            # [REDOS ARMOR 3]: Explicitly prevents return types from eating modifiers during a backtrack,
            # sealing the overlapping permutation leak that caused Catastrophic Backtracking.
            # BUG FIX (Rule 14): this loop's trailing `[ \t\n]+` and the
            # final `[ \t\n]*\(` before the opening paren (item 5 below)
            # are two effectively-adjacent unbounded whitespace
            # quantifiers -- once a real method never follows (no `(`
            # anywhere), the engine must retry every possible split of
            # the same trailing whitespace run across both gaps, O(n^2).
            # Confirmed ~4x/doubling, 1.5s at n=32000 on a bare
            # `"int foo" + " "*n` payload. Bounded both to `{1,200}`/
            # `{0,200}`, same fix shape already applied in cpp.
            # #1314: this per-token exclusion only banned MODIFIER keywords, so a statement
            # header preceding a call expression -- `foreach (var x in someList.Method())`,
            # `for (...)`, `using (...)` -- could get silently swallowed token-by-token as
            # fake "return type" tokens, letting the walk land on the call's own receiver+
            # method (e.g. `someList.Method`) as if it were a real function name (group 1's
            # `[\w_$.]*` already permits dots, meant for explicit interface implementations
            # like `IFoo.DoWork`, but that also legalizes `receiver.Method` as a shape).
            # Added the same statement/control-flow keyword set item 4 already excludes at
            # the FINAL identifier position, plus the contextual keywords item 4 also gained
            # below (`var`/`in`/`when`/`or`/`and`/`not`/`is`) since those can equally start a
            # parenthesized non-function construct (`var (a, b) = ...`, `... in expr(...)`)
            # mid-walk, not just at position zero. Confirmed via language-crucible/data/
            # csharp/roslyn/{CSharpCompilation,Workspace}.cs (real, mainstream Roslyn source).
            # #2054: (1) a bare comma in this token class let the walk absorb comma-separated
            # CALL ARGUMENTS (`ref mdName,`/`SpecialType.None,` inside a multi-line call) as if
            # they were return-type tokens, landing on the call's own target identifier as a
            # phantom function name. A real return type never has a bare top-level comma outside
            # a tuple's own parens, a generic's own angle brackets, or an array's own brackets --
            # moved comma-tolerance into explicit `<...>`/`[...]` single-token alternatives
            # (tuple commas already had `\([^()]{0,80}\)`) instead of allowing it bare. Confirmed
            # via a full corpus diff this also retroactively closes ~190 previously-unknown
            # phantom occurrences of the identical shape (`this.EatToken`, `this.ParseXxx`,
            # `_syntaxFactory.Xxx`, etc. -- every one confirmed to have zero real declaration
            # anywhere in the file, only call sites) that were never in scope for #1314/#2035's
            # own fixes but shared this exact root cause.
            # (2) `(?!\?)` at each token's start rejects a token beginning with `?` -- closes a
            # ternary operator (`\n ? expr`) being consumed as if it were a nullable-type marker
            # (`string?`, where the `?` never STARTS a token, it ends the preceding one).
            # The `<...>` alternative itself tolerates ONE level of nesting inside the outer
            # angle brackets (mirrors the pre-existing groovy pattern at this file's Java/Groovy
            # rule) -- needed for real multi-generic return types like `ImmutableSegmentedDictionary
            # <ReadOnlyMemory<byte>, OneOrMany<SyntaxTree>>` (roslyn/CSharpCompilation.cs), which a
            # flat `<[^>]{0,100}>` can't span since it stops at the FIRST inner `>`. Bounded to 5
            # nested pairs per outer token -- 3+ levels of nesting (`List<Foo<Bar<Baz>>>`) is a
            # real, accepted gap, not attempted, since it wasn't found in the corpus.
            r"(?:(?![ \t]*#)(?!(?:public|private|protected|internal|static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|file|ref|readonly|delegate|event|if|for|foreach|while|switch|catch|using|lock|return|class|interface|struct|record|enum|yield|throw|await|sizeof|typeof|nameof|var|in|when|or|and|not|is)\b)(?!\?|[<>][ \t\n]|\[(?![ \t,]*\]))(?:[a-zA-Z0-9_>\]?.*]|(?!<[^<>]{0,100}(?:<[^<>]{0,100}>[^<>]{0,100}){0,5}>)<|\([^()]{0,80}\)|<[^<>]{0,100}(?:<[^<>]{0,100}>[^<>]{0,100}){0,5}>|\[[^\]]{0,80}\])+[ \t\n]{1,200}){0,10}"
            # 4. THE "NOT A FUNCTION" SHIELD
            # Negative lookahead ensuring we don't accidentally capture control flow,
            # primitive type keywords, or object instantiations as function names.
            # #1314: also excludes the contextual keywords that can directly precede a `(` in
            # non-function constructs -- `static (args) => ...` (a static lambda, C# 9+),
            # `var (a, b) = Method(...)` (tuple deconstruction), `catch (Ex e) when (...)`
            # (exception filter), and the pattern-combinator keywords `or`/`and`/`not`/`is`
            # (`x is Foo or Bar`, C# 9+ pattern matching) -- each of which was previously
            # captured whole as a phantom function literally named "static"/"var"/"when"/"or"
            # etc. when no preceding modifier/type tokens were consumed. Confirmed via the
            # same Roslyn corpus files as item 3's fix above.
            r"(?!(?:if|for|foreach|while|switch|catch|using|lock|fixed|checked|unchecked|new|return|class|interface|struct|record|enum|yield|throw|await|sizeof|typeof|nameof|delegate|event|var|in|when|or|and|not|is|static)\b)"
            # 5. THE IDENTIFIER CAPTURE (GROUP 1) & GENERIC STEPPER
            # Captures the actual satellite name:
            # - `[@A-Za-z_$]` supports C# verbatim identifiers (e.g., `@class`).
            # - `[\w_$.]*` supports explicit interface implementations (e.g., `IMyInterface.DoWork`).
            # - `(?:[ \t\n]*<[^>]{0,100}>)?` safely steps over method-level generic definitions
            #   like `<T, U>` BEFORE hitting the opening parenthesis.
            # [VERTICAL FIX]: Removed `\n` exclusion from the generic stepper to support multi-line generics.
            r"((?:operator[ \t\n]+(?:[+\-*/%&|^~!=<>]+|true|false|[\w_$.]+)|[@"
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$.]*))(?:[ \t\n]*<[^>]{0,100}>)?[ \t\n]{0,200}\("
            r"|"
            # Branch B: Has return type (no modifier)
            r"(?:(?:public|private|protected|internal|static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|file|ref|readonly)[ \t\n]+){0,5}"
            # #2054: same fix as Branch A's identical token loop above -- see its comment for
            # full rationale (bare comma let call-argument lists be absorbed as return-type
            # tokens; `(?!\?)` closes a ternary `?` being consumed as a nullable-type marker).
            r"(?:(?![ \t]*#)(?!(?:public|private|protected|internal|static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|file|ref|readonly|delegate|event|if|for|foreach|while|switch|catch|using|lock|return|class|interface|struct|record|enum|yield|throw|await|sizeof|typeof|nameof|var|in|when|or|and|not|is)\b)(?!\?|[<>][ \t\n]|\[(?![ \t,]*\]))(?:[a-zA-Z0-9_>\]?.*]|(?!<[^<>]{0,100}(?:<[^<>]{0,100}>[^<>]{0,100}){0,5}>)<|\([^()]{0,80}\)|<[^<>]{0,100}(?:<[^<>]{0,100}>[^<>]{0,100}){0,5}>|\[[^\]]{0,80}\])+[ \t\n]{1,200}){1,10}"
            r"(?!(?:if|for|foreach|while|switch|catch|using|lock|fixed|checked|unchecked|new|return|class|interface|struct|record|enum|yield|throw|await|sizeof|typeof|nameof|delegate|event|var|in|when|or|and|not|is|static)\b)"
            r"((?:operator[ \t\n]+(?:[+\-*/%&|^~!=<>]+|true|false|[\w_$.]+)|[@"
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$.]*))(?:[ \t\n]*<[^>]{0,100}>)?[ \t\n]{0,200}\("
            r"|"
            # Branch C: Zero-prefix (No modifier, No return type)
            # #1418: The zero-prefix branch matches ordinary multi-line bare call statements if their
            # argument list spans multiple lines and ends in a bare ';' with no '{'. We apply an
            # "Invocation Shield" (similar to dart #1221 / rust #1319 / csharp's own args shield) to
            # only allow the bare-';' tolerance on branches that matched a modifier or return type
            # (which a real abstract/interface method declaration has). For this zero-prefix path, we
            # require the signature to actually open a block (`{` or `=>`).
            # #3182 [REDOS ARMOR]: this lookahead used to be
            # `[ \t\n]*(?:[^)]|\([^)]*\))*[ \t\n]*\)` -- three overlapping whitespace consumers
            # (`[^)]` matches whitespace too), so a failed attempt was polynomial in the
            # whitespace between the `(` and its decisive `)`. `safe_code` blanks string
            # literals to same-length whitespace, so roslyn's `verifier.VerifyIL("...", @"<8KB
            # of IL>")` test calls cost ~10s EACH; ~90s per file, tripping the 60s worker fuse
            # (1,968s of roslyn's scan, files shipped with 0 functions). Rewritten as the SAME
            # language, deterministically: every `)` before the decisive one must close a
            # segment containing a `(` (the old `\([^)]*\)` arm), the final segment is free.
            # Identical match set by construction; linear per attempt.
            # #5631: `base`/`this` are excluded here only: a constructor initializer on a continuation
            # line (`Ctor(args) :\n    base(...)\n{`) is a call the signature owns, not a function.
            r"(?!(?:if|for|foreach|while|switch|catch|using|lock|fixed|checked|unchecked|new|return|class|interface|struct|record|enum|yield|throw|await|sizeof|typeof|nameof|delegate|event|var|in|when|or|and|not|is|static|base|this)\b)"
            r"((?:operator[ \t\n]+(?:[+\-*/%&|^~!=<>]+|true|false|[\w_$.]+)|[@"
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$.]*))(?:[ \t\n]*<[^>]{0,100}>)?[ \t\n]{0,200}\("
            # #5685: the parameter list holds no `;` and no brace. A call passing a multi-line lambda
            # (`Walk(n, (x) => { Use(x); if (Check(x)) {`) otherwise ran through the lambda body to a
            # later `) {` and was counted as a definition of `Walk`; so did `Walk(n, (x) => f(x));`
            # followed by an `if (...) {` line.
            r"(?=(?:[^();{}]*\([^);{}]*\))*[^();{}]*\)[ \t\n]*(?:\{|=>))"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # RULE 11 FIX (epic #813/#820): there was no generic-parameter step-over between the
        # class/interface/etc. name and the base-list `:` check, so ANY generic type with a base
        # list (`class Foo<T> : Base<T> {`, extremely common) left the class's own `<...>`
        # unconsumed right before `:`, silently losing the entire base-list capture (group 2)
        # even though the name (group 1) still matched fine -- same failure shape as java's
        # #816 class_start bug. Also added a primary-constructor parameter-list step-over
        # (`record Foo<T>(T Value) : Base<T>`, C# 9+ records / C# 12 primary constructors on
        # classes/structs, mainstream and common) for the same reason -- the `(...)` between the
        # generics and the `:` was equally unconsumed.
        # Issue #1708: `readonly` and `ref` are also valid type-declaration modifiers (C# 7.2+).
        # `readonly struct` promises the compiler every field is immutable (so it can skip
        # defensive copies), and `ref struct` pins a struct to the stack (Span<T>-style types
        # that must never be boxed or captured on the heap). They combine in either order
        # (`readonly ref struct`, `ref readonly struct`) and with `record struct`. Both keywords
        # still have to sit in the modifier run directly before a type keyword + name, so
        # fields (`private readonly Foo _x;`) and ref returns (`public ref readonly T Get()`)
        # remain unmatched. The modifier run cap is 6 (was 5) to leave room for the longer
        # stacks these enable (e.g. `public readonly ref partial struct`), still bounded.
        "class_start": re.compile(
            r"^[ \t]*(?:\[[^\]]*\][ \t]*){0,5}(?:(?:public|internal|private|protected|static|sealed|abstract|partial|file|unsafe|new|readonly|ref)[ \t]+){0,6}(?:class|interface|struct|record(?:[ \t]+(?:struct|class))?|enum)\s+(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:\s*<(?:[^<>]|<[^<>]*>)*>)?(?:\s*\((?:[^()]|\([^()]*\))*\))?(?:\s*:\s*(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$, \t<>\?]*))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # #11123: runtime assertion calls and the whole `ThrowIf*` guard family
        "safety": re.compile(
            r"\b(try|catch|finally|checked|is|as|nameof|required|ArgumentNullException|ThrowIfNull|ThrowIfNullOrWhiteSpace)\b|\b(?:Debug|Trace|Contract)\.(?:Assert|Requires|Ensures)\b|\bThrowIf\w{1,40}\b|\[(?:Required|NotNull|Authorize)\]|\?\?|\?\."
            # #12186: the try-pattern and fallback calls, the null-conditional index (never the `T?[]` array type), the
            # non-finite checks and the process-wide failure hooks.
            r"|\.[ \t]*(?:TryParse(?:Exact)?|TryGetValue|GetValueOrDefault)(?=[ \t]*(?:<[^<>\n]{0,60}>[ \t]*)?\()"
            r"|(?<=[\w)\]])(?<!new string)(?<!new object)(?<!new int)(?<!new byte)\?\[(?![ \t]*[\],])"
            r"|\b(?:double|float|Double|Single|Half)\.(?:IsNaN|IsInfinity|IsPositiveInfinity|IsNegativeInfinity|IsFinite)(?=[ \t]*[(),])"
            r"|\b(?:UnhandledException|UnobservedTaskException|DispatcherUnhandledException|ThreadException)[ \t\n]{0,20}\+="
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Null-forgiving operator, dynamic, and unsafe bypasses.
        "safety_bypasses": re.compile(
            r"!\.|\bnull!|#pragma\s+warning\s+disable|\.Result\b|\.Wait\(\)|\b(dynamic)\b"
            # #12190: a postfix null-forgiving `!`, a check switched off, and a swallowed exception.
            r"|(?<=[\w)\]])!(?=[ \t]*[;,)\]}\[])|\bunchecked\s{0,40}+[({]|#nullable[ \t]+disable\b"
            r"|\bSuppressMessage(?:Attribute)?[ \t]*\("
            r"|\bcatch\b(?:[ \t]*\([^()\n]{0,120}\))?(?:\s{0,40}+when[ \t]*\((?:[^()\n]|\([^()\n]{0,60}\)){0,120}\))?"
            r"\s{0,40}+\{\s{0,200}+\}"
            r"|\bunsafe\b(?=\s*\{)|\bunsafe[ \t]+(?:static|class|struct|void|partial|delegate|\w+[ \t*]+\w+[ \t]*\()|\bMarshal\.(?:Read|Write|PtrTo|StructureTo|Copy)\w{0,30}|\bUnsafe\.(?:As|Add|Read|Write|AsRef|AsPointer)\w{0,20}|\bMemoryMarshal\.\w+"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Extreme tech debt/vulnerabilities. EXCLUDES TODO (debt) and Console (print).
        # #2878 contract C3: `goto` is a jump inside the unit and nobody's signal (as in c/go/perl).
        # #12170: assemblies and native libraries loaded, scripts run, processes killed, stores wiped.
        "high_risk_execution": re.compile(
            r"\b(?:Thread\.Abort|Process\.Start|Environment\.FailFast|Environment\.Exit|Application\.Exit|Debugger\.(?:Break|Launch))[ \t]*\(|(?:[pP]roc|[pP]rocess)\.(?:Start|Kill|CloseMainWindow)[ \t]*\(|Process\.Kill[ \t]*\("
            r"|\bAssembly\.(?:Load|LoadFrom|LoadFile|UnsafeLoadFrom)[ \t]*\(|\.(?:LoadFromAssembly(?:Path|Name)|LoadFromStream)[ \t]*\(|\bMarshal\.GetDelegateForFunctionPointer\b|\bNativeLibrary\.(?:Load|TryLoad)[ \t]*\("
            r"|(?<!extern IntPtr )\bLoadLibrary(?:Ex)?[AW]?[ \t]*\(|\bCSharpScript\.\w{1,20}[ \t]*(?:<[^<>()\n]{0,60}>)?[ \t]*\(|\.CompileAssemblyFrom\w{1,12}[ \t]*\("
            r"|\.(?:Flush(?:AllDatabases|Database)|EnsureDeleted)(?:Async)?[ \t]*\("
            # #12189: a forced thread stop (by declared type or name), a world-writable mode, a drive root, emitted code
            r"|\bThread[ \t]+(?P<thread>\w{1,40})\b[^{}]{0,200}?(?<![\w.])(?P=thread)\.(?:Abort|Suspend)[ \t]*\("
            r"|(?<![\w.])(?:\w{1,30}Thread|thread)\.(?:Abort|Suspend)[ \t]*\(|\bThread\.CurrentThread\.(?:Abort|Suspend)[ \t]*\("
            r"|\bSetUnixFileMode[ \t]*\([^;{}]{0,300}?\bUnixFileMode\.OtherWrite\b|\bFileSystemAccessRule[ \t]*\([ \t]*\"Everyone\""
            r"|\bDirectory\.Delete[ \t]*\([ \t]*@?\"(?:/|[A-Za-z]:\\{1,2})\""
            r"|\bDefineDynamicAssembly[ \t]*\(|\bnew[ \t]+DynamicMethod\b"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|" + DOTNET_TREE_DELETE + r"|\bSetUnixFileMode[ \t]*\([^;{}]{0,300}?\bUnixFileMode\.Set(?:User|Group)\b"
            # #12189: a forced stop on any other name, counted when the file declares it a Thread (`_typed_receivers`)
            r"|(?:(?<![\w.])|(?<=\bthis\.))(?P<r_thread>[A-Za-z_]\w{0,40})\??\.(?:Abort|Suspend)[ \t]*\("
        ),
        # 9. io (I/O & Network Boundaries)
        # #8863: `Path.` (GetFileName / Combine / GetExtension) is string arithmetic on a path, not data crossing the runtime
        # boundary, so it no longer counts; the stream / socket / file-info types and the HttpClient / Stream async verbs do.
        "io": re.compile(
            r"\b(File|Directory|Stream|HttpClient|SqlConnection|SqlCommand|DbContext|DbSet|HttpRequest|HttpResponse)\b\.|\[Table\("
            r"|\bnew\s+(?:FileStream|StreamReader|StreamWriter|BinaryReader|BinaryWriter|FileInfo|DirectoryInfo|TcpClient|TcpListener|UdpClient|Socket)\b"
            r"|\.(?:Get|Post|Put|Delete|Send|GetStream|GetString|GetByteArray|Read|Write|CopyTo|Patch|GetFromJson|PostAsJson|PutAsJson|Receive|ReceiveFrom|ReceiveMessageFrom|SendTo|Connect|AcceptTcpClient|AcceptSocket|ExecuteReader|ExecuteScalar|ExecuteNonQuery|SaveChanges)Async(?:<[^<>()\n]{0,60}>)?\("
            # #12184: ADO.NET's and EF's synchronous names, and Dapper's queries. `ExecuteAsync(` only over literal SQL: a
            # resilience policy carries the name too.
            r"|\.(?:ExecuteReader|ExecuteScalar|ExecuteNonQuery|SaveChanges)[ \t]{0,8}\("
            r"|\.Query(?:First|FirstOrDefault|Single|SingleOrDefault|Multiple)?Async[ \t]{0,8}(?:<[^<>()\n]{0,60}>[ \t]{0,8})?\("
            r"|\.ExecuteAsync[ \t]{0,8}\([ \t\n]{0,40}[$@]{0,2}\""
        ),
        # 10. api (Public / Exported Surface)
        # Public exposure surface. Explicit visibility + Controller mapping.
        # BUG FIX #2730 (api contract): a bare `\bpublic|internal\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # The type slot also accepts a tuple type (`(bool ok, int n)?`) and
        # the name slot a generic argument list, both of which real Roslyn
        # source puts between the modifier and the `(`. Measured: 387
        # crucible matches before, 387 after.
        "api": re.compile(
            r"\b(?:public|internal)[ \t\n]+"
            r"(?:(?:static|virtual|override|abstract|sealed|async|unsafe|partial|new|extern|readonly|const|volatile|required|ref|event|delegate|implicit|explicit|file)[ \t\n]+){0,5}"
            r"(?:class|interface|struct|record|enum|delegate|event|void\b"
            r"|(?:\((?:[^()\n]|\([^()\n]*\))*\)\??|[@"
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*(?:[ \t\n]*<(?:[^<>]|<[^<>]*>){0,200}>)?\??(?:\[[ \t\n,]*\])*)"
            r"[ \t\n]+[@"
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t\n]*<(?:[^<>]|<[^<>]*>){0,200}>)?[ \t\n]*[({=;,]"
            r"|[@" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t\n]*\()"
            r"|\[(?:HttpGet|HttpPost|HttpPut|HttpDelete|Route|ApiController|HubMethodName)\]|\bapp\.Map(?:Get|Post|Put|Delete|Group)\b"
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const/readonly (Immutability).
        # BUG FIX (Rule 13): `^[ \t]*(?:this\.)?\w+[ \t]*=` requires
        # `re.M` for the `^` to anchor per-line -- without it, `^` only
        # matches true string-start, so this alternative (the plain
        # `field = value;` assignment form, arguably the most common
        # state-mutation shape in any real C# file) could only ever
        # fire if the assignment happened to be the first line of the
        # entire scanned content.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # A property accessor (`set;`) and `volatile` describe state (corollary 2).
            # `ref x` / `out x` count at a CALL site, where the callee writes the caller's
            # variable: one identifier then `,`/`)`. A parameter declaration (`ref int x`)
            # carries a type and is not matched; `out var x` declares.
            # #11125: a statement also starts after `)`, `:`, `=>`, `else`, `return` and `do`. A `{`
            # that opens an object or `with` initializer (`{ A = 1 }`, `{ A = 1, B = 2 }`) does not.
            r"(?:^|[;}):]|=>|\b(?:else|return|do)\b"
            r"|\{(?![ \t]*[" + ID_CONTINUE + r".]+[ \t]*=(?![=>])[^;,\n(){}]{0,200}[,}]))"
            r"[ \t]*\**(?:"
            # `x`, `a.b`, `a!.b`, `p->x`, `a[i]`, `((Foo)o).A`, `Foo().Bar`; then `(x, y) = t`.
            r"(?:[" + ID_START + r"][" + ID_CONTINUE + r"]*+(?:\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)(?=[.\[]))?"
            r"|\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,40}\)){0,40}\)){0,120}\)(?=[.\[]))"
            r"(?:(?:!?\.|->)[" + ID_START + r"][" + ID_CONTINUE + r"]*+|\[[^\]\n]{0,80}\]){0,16}"
            r"|\([" + ID_CONTINUE + r".]+(?:,[ \t]*[" + ID_CONTINUE + r".]+){1,8}\))"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>|\?\?)?=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
            r"|(?<=[(,])[ \t]*(?:ref|out)[ \t]+(?!_\b)[" + ID_START + r"][" + ID_CONTINUE + r".]*[ \t]*(?=[,)])"
            r"|\.(?:Add|AddRange|AddFirst|AddLast|TryAdd|Remove|RemoveAll|RemoveAt|RemoveFirst|RemoveLast|TryRemove"
            r"|Clear|Insert|InsertRange|Push|Pop|TryPop|Enqueue|Dequeue|TryDequeue|Set|Update|Sort|UnionWith"
            r"|ExceptWith|IntersectWith)(?:<[^<>()\n]{0,80}>)?[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # BUG FIX (Rule 12): only checked `//` line comments, entirely
        # missing `/* */` block comments despite csharp being a
        # `standard_block` language where both styles are equally
        # idiomatic (`/* if (x) foo(); */`).
        "dead_code": re.compile(
            commented_keyword_statement(
                "public|private|protected|internal|class|void|if|for|foreach|while|return|using"
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: apply the family-wide line-marker fix (#2658
        # shape) so `///` swallows the rest of its line as one hit. The
        # more specific `///\s*<summary>` etc. alternatives already require
        # the `///` prefix (they are not independent bare tags), so this
        # was never a double-count vector here -- no corpus or behavior
        # change; a run of consecutive `///` lines still counts once per
        # line (unchanged, explicit non-goal).
        "doc": re.compile(r"///[^\n]*|///\s*<summary>|///\s*<param|///\s*<returns>|///\s*<remarks>"),
        # 14. test (Testing & Assertions)
        # BUG FIX: `Should\(\)` (FluentAssertions) ends on `)`
        # (non-word), so the shared trailing \b could never fire --
        # the fluent form is always immediately chained with another
        # `.method(...)`, never followed by a word character. Never
        # matched.
        "test": re.compile(
            r"\[(?:Test|Fact|Theory|TestMethod|TestClass|SetUp|TearDown)\]"
            # #11121: the rest of the NUnit / MSTest / xUnit declarations (with or without arguments), and Moq named by its own forms
            r"|\[(?:Test|Fact|Theory|TestMethod|TestCase|TestCaseSource|TestFixture|DataRow|DataTestMethod|InlineData|ClassData|MemberData"
            r"|OneTimeSetUp|OneTimeTearDown|TestInitialize|TestCleanup|ClassInitialize|ClassCleanup|AssemblyInitialize|AssemblyCleanup)[\](]"
            r"|\bnew[ \t]{1,20}Mock<|\bIt\.(?:IsAny|Is|IsIn|IsNotIn|IsRegex)<"
            r"|\b(?:Assert\.|Mock\.|Substitute\.For)\b|Should\(\)"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: starting, scheduling or awaiting work, not the type names `Task` / `Thread` / `Channel`. `SemaphoreSlim`,
            # `Mutex` and `Interlocked` are `sync_locks`'.
            r"\b(?:async|await)\b|\bTask\.(?:Run|Factory|WhenAll|WhenAny|WhenEach|WaitAll|WaitAny)\b"
            r"|\bnew[ \t]+(?:[\w.]{1,60}\.)?(?:Thread|Timer|PeriodicTimer|BackgroundWorker|Task(?:<[^<>\n]{1,80}>)?)[ \t]*\("
            r"|\bParallel\.(?:For|ForEach|ForEachAsync|Invoke)\b|\bThreadPool\.\w{0,10}QueueUserWorkItem\b"
            r"|\.(?:AsParallel|ContinueWith|BeginInvoke)[ \t]*\(|(?:(?:[tT]hread|[wW]orker)\w{0,20}|\b(?:t|th|thr)\d?)\.(?:Start|Join)[ \t]*\([ \t]*\)|(?:[tT]asks?\w{0,20}|\bt\d?)\.Wait[ \t]*\([ \t]*\)"
        ),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r"\b(ControllerBase|IActionResult|Binding|ObservableCollection|DependencyProperty|ComponentBase|RenderFragment|MonoBehaviour)\b"
            # #12170: WinForms and WPF -- a control built, a window class, the control tree, layout and repaint calls.
            r"|\bnew[ \t]+(?:System\.Windows\.(?:Forms|Controls)\.)?" + _WIN_CONTROLS + r"[ \t]*[({]"
            r"|\bclass[ \t]+\w{1,80}[ \t]*:[ \t]*(?:System\.Windows\.(?:Forms\.)?)?(?:Form|Window|UserControl|ContentPage)\b"
            r"|\.(?:Controls|Children)\.(?:Add|AddRange|Remove|Clear)[ \t]*\(|\bMessageBox\.Show(?:Async)?[ \t]*\("
            r"|(?<!void )(?<![\w.])InitializeComponent[ \t]*\(|\.ShowDialog[ \t]*\(|\.FindName[ \t]*\("
            r"|\b(?:Grid|Canvas|DockPanel|Panel)\.Set(?:Row|Column|RowSpan|ColumnSpan|Left|Top|Right|Bottom|Dock|ZIndex)[ \t]*\("
            # #12206: a widget named by its prefix (`lblTotal`) as well as its suffix, its state properties, data binding,
            # and list, grid and tree items.
            r"|(?:[lL]abel|[bB]utton|[tT]ext[bB]ox|[tT]ext[bB]lock|(?:[bB]tn|[lL]bl|[tT]xt)\w{0,40})"
            r"\.(?:Text|Content|Visible|Enabled|IsVisible|IsEnabled|Checked)[ \t]*\+?=(?![=>])"
            r"|\.Visibility[ \t]*=[ \t]*Visibility\.|\.ItemsSource[ \t]*=(?![=>])"
            r"|\.SetBinding[ \t]*\(|\.DataBindings\.Add[ \t]*\(|\.DataBind[ \t]*\(\)|\bApplication\.(?:Run|EnableVisualStyles)[ \t]*\("
            r"|(?:(?:[gG]rid(?:View)?|[lL]ist(?:Box|View)|[cC]ombo(?:Box)?|[rR]epeater)\w{0,20}|\b(?:dgv|cmb|cbo|lst)\w{0,40})"
            r"\.DataSource[ \t]*=(?![=>])"
            r"|(?:(?:[gG]rid(?:View)?|[lL]ist(?:Box|View)|[cC]ombo(?:Box)?|[tT]ree(?:View)?|[mM]enu(?:Strip)?)\w{0,20}"
            r"|\b(?:dgv|cmb|cbo|lst)\w{0,40})\.(?:Items|Rows|Nodes|Columns)\.(?:Add|AddRange|Insert|Remove|RemoveAt|Clear)[ \t]*\("
            r"|(?:[pP]anel|[cC]ontrol|[cC]anvas|[fF]orm|[cC]hart|[vV]iew|[gG]rid|[bB]ox|[wW]indow|\bthis)\.(?:Invalidate(?:Visual"
            r"|Arrange|Measure)?|PerformLayout|SuspendLayout|ResumeLayout)[ \t]*\("
            # #12170: Blazor's refresh call and render-tree builder.
            r"|\bStateHasChanged\b|\.(?:Open|Close)(?:Element|Component)(?:<\w{1,60}>)?[ \t]*\("
            r"|\.Add(?:MarkupContent|ComponentParameter)[ \t]*\("
            # #12206: a control looked up by name, and Blazor's lifecycle overrides.
            r"|(?<![\w.])(?<!\w )FindName[ \t]*\(|\.FindControl[ \t]*\("
            r"|\boverride[ \t]+(?:async[ \t]+)?(?:void|Task)[ \t]+(?:OnInitialized|OnParametersSet|OnAfterRender)(?:Async)?[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8863: an anonymous callable only -- a lambda `x =>` / `(a, b) =>` (optionally `async` / `static`) or an anonymous method
        # `delegate {` / `delegate (...) {`. An expression-bodied member (`int F(int a) => a;`, `int P => 1;`), an accessor
        # (`get =>`) and a switch-expression arm (`"a" =>`, `Foo f =>`) are not closures: the arrow must follow `(`, `,`, `=`, `:`,
        # `?`, `=>` or a keyword, never a member header's name or a type.
        "closures": re.compile(
            r"delegate[ \t]*(?:\{|\([^()\n]{0,200}\)[ \t]*\{)"
            r"|(?:[(,=:?]|\b(?:async|static|return)\b|=>|(?m:^)(?![ \t]*(?:_|null|true|false|default|get|set|init|add|remove)\b))[ \t]*"
            r"(?:(?:async|static)[ \t]+){0,2}(?:@?[" + ID_CONTINUE + r"]+|\([^()\n]{0,200}\))[ \t]*=>"
        ),
        # 18. globals (Global / Shared State)
        # BUG FIX (Rule 9): the `public static ... = ` alternative ends
        # in `=` (non-word) but shared a trailing `\b` with word-ending
        # siblings -- only fired when the assignment had zero
        # whitespace around `=` (`X=5;`), breaking on the idiomatic
        # spaced form (`MAX_VALUE = 100;`) that's the dominant real C#
        # style.
        "globals": re.compile(
            # #2858 contract corollary 5: `Environment.Exit` / `.FailFast` end the
            # process -- high_risk_execution's hit, not an access to the environment.
            # #2859 (contract C1: scope, not visibility): any class-static FIELD is a
            # program-scope binding, not just the `public … SCREAMING_CASE =` one the
            # #2858 rule saw. The `[=;]` terminator excludes `static` methods (a `(`
            # follows) and `static { get; }` auto-properties (a `{` follows).
            r"\b(?:ConfigurationManager|AsyncLocal)\b|\bEnvironment\.(?!(?:Exit|FailFast)\b)|"
            r"\b(?:private|protected|internal|public)?[ \t]*static[ \t]+(?:readonly[ \t]+)?["
            + ID_CONTINUE
            + r"<>\[\].]+[ \t]+["
            + ID_CONTINUE
            + r"]+[ \t]*[=;]|\[ThreadStatic\]"
        ),
        # 19. decorators (Decorators / Annotations)
        # #8863: a collection-initializer / indexer key `[Key] = value` is not an attribute (the `]` is followed by `=`).
        # A parameter attribute (`[NotNullWhen(true)] out T x`) counts: it attaches to the parameter it precedes.
        "decorators": re.compile(
            r"^[ \t]*\[[" + ID_START + r"][^\]\n]*\](?![ \t]*=)"
            # a parameter attribute inside a parameter list: `([NotNullWhen(true)] out T x)`
            r"|[(,][ \t]*\[[" + ID_START + r"][^\]\n]{0,80}\][ \t]+[" + ID_START + r"]",
            re.M,
        ),
        # 20. generics (Generics / Type Parameters)
        # #11123: a list opening on a built-in type (`ImmutableArray<byte>`) or a tuple is glued to its name
        "generics": re.compile(
            r"<\s*[A-Z][^>]*>|\bwhere\s+[" + ID_CONTINUE + r"]+\s*:"
            r"|(?<=\w)<(?:(?:" + _CSHARP_BUILTIN + r")\b[ \t]*+[>,?\[]|\((?=[^<>;\n]{0,80}\)\??>))"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:Select|Where|GroupBy|Aggregate|Any|All|ToList|ToArray|SelectMany)\(|(?:^|[=(,]|\breturn\b)[ \t]*from\s+["
            + ID_CONTINUE
            + r"]+\s+in\s+"
            # #12170: LINQ's aggregates (ruling 2026-12-28) and its other transforms, `List.ForEach` and `ConvertAll`
            r"|\.(?:Sum|Average|ConvertAll|ToDictionary|ToHashSet|ToLookup|TakeWhile|SkipWhile)\("
            r"|(?<!Parallel)\.ForEach\("
            # #12207: type filters and casts, `List<T>`'s predicate searches, keyed aggregates, the argument-less
            # aggregates, and calls that are a transform only when given a lambda (`File.Exists(path)` is not)
            r"|\.(?:OfType|Cast)<[^<>()\n]{1,60}(?:<[^<>()\n]{1,60}>)?>\(\)"
            r"|\.(?:FindAll|FindIndex|FindLast|FindLastIndex|TrueForAll|MaxBy|MinBy|DistinctBy|CountBy|AggregateBy|GroupJoin)"
            r"\((?![ \t]*\))|\.(?:Count|LongCount|Max|Min)\(\)"
            r"|\.(?:First|FirstOrDefault|Last|LastOrDefault|Single|SingleOrDefault|Count|LongCount|Max|Min|Find|Exists)"
            r"\([ \t]*(?:async[ \t]+)?(?:\w{1,40}|\([^()\n]{0,60}\))[ \t]*=>",
            re.M,
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): `Math` / `MathF` members but the utilities (Abs, Round, Min, Max, Floor,
        # Ceiling, Truncate: sites in no language); the System.Numerics vector, matrix, quaternion, complex and big-integer
        # types, tensors and `Random`; and two dominant libraries: Math.NET Numerics (linear algebra) and TorchSharp (tensors).
        "scientific": re.compile(
            r"\b(?:Math|MathF)\.(?!(?:Abs|Round|Min|Max|Floor|Ceiling|Truncate)\b)[A-Za-z_]"
            r"|\b(?:Vector[234]|Matrix3x2|Matrix4x4|Quaternion|Random|Complex|BigInteger|Tensor|TensorPrimitives|DenseMatrix"
            r"|SparseMatrix|DenseVector|SparseVector)\b|\b(?:System|MathNet)\.Numerics\b"
            r"|\b(?:Matrix|Vector)<(?:double|float|Complex|Complex32)>\.Build\b|(?<![\w.])torch\.[a-z]"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Reflection and dynamic Emit. A `using` import and a bare `Emit` name are not a call (#8862).
        # #12170: calls, not a type name; `Marshal.` moved to `safety_bypasses` (owner ruling 2026-12-26).
        # #11125: `[DllImport]` / `[LibraryImport]` declare a foreign function: `ipc_rpc_bridges` (ruling 2026-12-29).
        "reflection_metaprogramming": re.compile(
            r"\bActivator\.\w|\bnew[ \t]+DynamicMethod\b|\.Emit(?:Call)?\(|\.GetILGenerator\(|\.Define(?:Method|Type|Field|Property|Constructor|Dynamic\w{1,10}|EnumBuilder)\w{0,10}[ \t]*\("
            r"|\bAssembly\.Get(?:ExecutingAssembly|EntryAssembly|CallingAssembly|Assembly|Types?|ExportedTypes|ReferencedAssemblies|CustomAttributes?)[ \t]*\(|\.(?:GetType|GetMethods?|GetProperties|GetFields?|GetConstructors?|GetInterfaces?|GetCustomAttributes?|GetGenericArguments|GetGenericTypeDefinition|GetRuntime\w{1,12}"
            r"|MakeGenericType|MakeGenericMethod|IsAssignableFrom|IsSubclassOf|IsInstanceOfType|CreateDelegate|InvokeMember|IsDefined)[ \t]*(?:<[^<>()\n]{1,60}>)?[ \t]*\("
            r"|(?:\b\w{0,30}[tT]ype|typeof\([^()\n]{1,60}\)|GetType\(\))\??\.(?:GetProperty|GetMembers?)[ \t]*\(|\.GetTypeInfo\(\)|\b\w{0,30}(?:[mM]ethod|[cC]tor|[cC]onstructor|MethodInfo|\bmi)\??\.Invoke[ \t]*\("
            r"|\b\w{0,30}(?:[pP]rop|[pP]roperty|[fF]ield|Info|\bpi|\bfi)\??\.(?:Set|Get)Value[ \t]*\(|\bExpression\.[A-Z]\w{1,20}[ \t]*(?:<[^<>()\n]{1,60}>)?[ \t]*\("
        ),
        # 24. import (Dependency Inclusions)
        # #2875 contract C1: the alias directive `using Alias = Target.Namespace;` binds a
        # unit (the capture below already reads it); a `using` statement/declaration
        # (`using (var x = …)`, `using var f = …;`) is a scope, not a binding.
        "import": re.compile(
            r"^[ \t]*(?:global[ \t]+)?using[ \t]+(?:static[ \t]+)?(?:["
            + ID_CONTINUE
            + r"]+[ \t]*=[ \t]*)?["
            + ID_CONTINUE
            + r".]+(?:<[^;\n]*>)?[ \t]*;",
            re.M,
        ),
        # ALIAS DIRECTIVE FIX (epic #813/#820): `using Alias = Target.Namespace;` (a using-alias
        # directive, common for shortening long generic types or disambiguating identical type
        # names from different namespaces) didn't match AT ALL -- there was no allowance for the
        # `IDENT =` prefix before the actual target, so the whole statement produced zero
        # dependency-graph edges. Added an optional alias-prefix skip-over so the capture lands
        # on the real target (`Target.Namespace`), not the local alias name. Also added an
        # optional generic-suffix step-over after the target capture: an alias directive's
        # target is very commonly a CLOSED generic type (`using StringList =
        # System.Collections.Generic.List<string>;` -- the primary real-world reason alias
        # directives exist, to shorten long generics), and the required trailing `;` check
        # failed on the unconsumed `<...>` without it.
        # #10715: a statement also starts after the `;` or `}` that ends the one before it on the same line. Or after a namespace `{`.
        "_dependency_capture": re.compile(
            r"(?:^|(?<=[;{}]))[ \t]*(?:global[ \t\n]+)?using[ \t\n]+(?:static[ \t\n]+|(?:unsafe[ \t\n]+)?@?[\w]+[ \t\n]*=[ \t\n]*)?(?:unsafe[ \t\n]+)?(?:global[ \t\n]*::[ \t\n]*)?(@?[\w]+(?:[ \t\n]*\.[ \t\n]*@?[\w]+)*)(?:[ \t\n]*<(?:[^<>]|<[^<>]{0,200}>){0,200}>)?[ \t\n]*;",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 colon-less `Created by` matched prose (`being created by compiling`); <author>, @author, keyed lines
        "ownership": re.compile(
            r"<author>[ \t]*([^<\n]+)|@author:?[ \t]+(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])[ \t]*(?:\*/|-->)?[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust,
        # c, and cpp earlier in this epic (the 10th hit). Bounded both
        # quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (The Blazor/Razor Horizon)
        # #12170: ASP.NET's own render forms: an MVC action's view result, a Razor page or component result, Blazor's HtmlRenderer and the
        # render-mode hooks.
        "ssr_boundaries": re.compile(
            r"@(?:page|rendermode|code|layout)|\[(?:Route|CascadingParameter)\]"
            r"|(?:\breturn|=>)[ \t]+(?:this\.)?(?:(?:Partial)?View|ViewComponent|Page)[ \t]*\("
            r"|\bnew[ \t]+(?:PageResult|ViewResult|PartialViewResult|RazorComponentResult)\b"
            r"|\.RenderComponentAsync\b|\.(?:Add|Map)?(?:Add)?Interactive(?:Server|WebAssembly|Auto)RenderMode[ \t]*\("
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # BUG FIX: `+=`/`-=` (event subscribe/unsubscribe operators) used
        # to be inside the \b(...)\b wrapper. \b requires a word/non-word
        # transition; since neither `+`/`=` nor `-`/`=` is a word
        # character, `\b+=\s*\b` could only match with no surrounding
        # whitespace at either edge (e.g. "x+=y"), never idiomatic C#
        # like "MyEvent += handler" (spaced on both sides). Split out
        # unguarded, same fix shape as #621's dash/hash families.
        "events": re.compile(
            r"\b(event\s+["
            + ID_CONTINUE
            + r"<>]+\s+["
            + ID_CONTINUE
            + r"]+|EventHandler|Raise|MediatR|INotification|IRequest|Publish)\b"
            # #10752: a raise names its sender or is called on an event-named member; any other `Invoke` is a delegate or reflection call.
            r"|\.Invoke[ \t]*\(\s{0,40}(?:this|sender)\b"
            r"|\b(?:On[A-Z]\w{0,80}|[A-Z]\w{0,80}(?:ed|ing|Click|Tick|Event))"
            r"[ \t]*!?\??\.Invoke[ \t]*\("
            # ruling 2026-12-29 (#12170): `+=` of a handler is listeners' alone
            # #12196: publish and send calls of the bus and broker libraries, client and channel construction, readiness waits
            r"|\.(?:PublishAsync|BasicPublish|BasicPublishAsync|ProduceAsync|Produce|DispatchAsync|Dispatch|RaiseEvent)"
            r"(?:[ \t]{0,8}<[^<>()\n]{0,80}>)?[ \t]{0,8}\("
            r"|(?i:mediator|bus|sender)\w{0,30}\.(?:Send|SendAsync|SendMessageAsync|SendMessagesAsync)[ \t]*\("
            r"|\bnew\s+(?:\w{1,40}\.){0,6}(?:ServiceBusClient|ConnectionFactory|ProducerBuilder|ConsumerBuilder"
            r"|EventHubProducerClient|EventGridPublisherClient|MqttFactory|NatsConnection|EventAggregator|EventBus|MessageBus)\b"
            r"|\bChannel\.Create(?:Bounded|Unbounded)(?:Prioritized)?\b"
            r"|\bSocket\.Select[ \t]*\(|\.Poll[ \t]*\([^;\n]{0,80}\bSelectMode\."
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            r"\b(IServiceCollection|AddTransient|AddScoped|AddSingleton|AddKeyed|FromServices|IServiceProvider)\b"
            r"|\[Inject\]"  # #4108: `]` is non-word, so `\[Inject\]` behind `\b(...)\b` needed a word char on both sides
        ),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"^[ \t]*#(?:define|undef|if|elif|else|endif|region|endregion|pragma|warning|error)\b",
            re.M,
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Native pointers and modern memory structures (Span/Memory).
        "pointers": re.compile(
            # #12170: a function pointer type, `delegate*<int, void>`
            r"\bdelegate[ \t]*\*|(?<!@)\b(?:fixed|stackalloc)\b|\b(?:Unsafe\.AsPointer|U?IntPtr(?!\.Zero\b)|nint|nuint)\b|->"
            # Pointer types, one hit per level (#11125): a cast `(byte*)`, or a declarator `int* p`.
            r"|(?<=[\w?*\]])\*(?=\*{0,8}(?:[)>\[]|[ \t]{1,8}@?[A-Za-z_]\w{0,128}[ \t]{0,8}[=;,)]))"
            r"|(?:(?<=\bint )|(?<=\bbyte )|(?<=\bchar )|(?<=\bvoid ))\*(?=\*{0,8}[ \t]{0,8}[\w)])"
            # Unary address-of and dereference, where an expression starts: `= &x`, `(*p)`, `*p++ = 0`.
            r"|(?:(?<=[=(,{;])|(?<=[=(,{;] )|(?<=return ))[&*](?=[A-Za-z_(])"
            r"|(?m:^[ \t]{0,64}\*(?=[A-Za-z_]\w{0,128}(?:\+\+|--)?[ \t]{0,8}[-+*/|&^]?=(?!=)))"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12208: a pool's `Rent`, not the pool type; `ref struct` and `scoped ref` request nothing. Memory-mapped files, the
        # string-to-native copies and an assigned `.Capacity`.
        "memory_alloc": re.compile(
            r"\b(?:Marshal\.AllocHGlobal|GC\.AllocateArray)\b"
            r"|\b(?:ArrayPool|MemoryPool)<[^<>\n]{0,60}(?:<[^<>\n]{0,60}>)?[^<>\n]{0,20}>\.Shared\.Rent\b"
            r"|\b\w{0,30}[Pp]ool\.Rent[ \t]*\("
            r"|\bMemoryMappedFile\.Create(?:New|FromFile|OrOpen)\b"
            r"|\bMarshal\.(?:StringTo(?:BSTR|(?:HGlobal|CoTaskMem)(?:Ansi|Auto|Uni|UTF8))"
            r"|SecureStringTo(?:BSTR|(?:GlobalAlloc|CoTaskMem)(?:Ansi|Unicode)))\b"
            r"|\.[ \t]*Capacity[ \t]*=(?![=>])(?![ \t]*0\b)"
            # #12170 (ruling 2026-12-27): an array with a dimension, a sized collection or builder, resizes, the native allocators
            # and the other GC array allocators. `new UserSession()` and `Activator.CreateInstance` are no sites.
            r"|\bnew[ \t]+[\w.]{1,60}(?:<[^<>\n]{0,40}>)?[ \t]*(?:\[[ \t]*(?!0[ \t]*\])[^\]\s][^\]\n]{0,60}\]){1,4}"
            r"|\bnew[ \t]+(?:List|Dictionary|HashSet|Queue|Stack|StringBuilder|MemoryStream|ArrayList|SortedList|PriorityQueue|ConcurrentDictionary)(?:<[^<>\n]{0,60}>)?[ \t]*\("
            + SIZED_ARG
            + r"|\b(?:Array\.Resize|stackalloc|NativeMemory\.(?:Alloc|AllocZeroed|Realloc|AlignedAlloc|AlignedRealloc)|Marshal\.(?:AllocCoTaskMem|ReAllocHGlobal)|Array\.CreateInstance"
            r"|GC\.AllocateUninitializedArray)\b|\.[ \t]*EnsureCapacity[ \t]*\("
        ),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(?:ILogger|_logger|Log|TelemetryClient|ActivitySource)\.(?:LogInformation|LogError|LogWarning|LogDebug|StartActivity|TrackEvent)\b"
            # #12194: ILogger on any logger-named receiver, Serilog's static `Log`, System.Diagnostics Activity / Metrics /
            # EventSource, and Application Insights (library ruling 2026-12-27: Serilog).
            r"|\b\w{0,30}[Ll]ogger\.(?:Log\w{0,12}|Information|Error|Warning|Debug|Fatal|Verbose|Write)[ \t]*[(<]"
            r"|\bLog\.(?:Information|Debug|Error|Warning|Fatal|Verbose|Write)\b"
            # #12194 (ruling 2026-12-27): `[LoggerMessage]` and `ForContext` set a logger up and record nothing. The level call
            # ending a `ForContext` chain counts once, as does one on a held Serilog logger named `log`.
            r"|(?:\bLog|\b\w{0,30}[Ll]ogger)\.ForContext(?:<[^<>\n]{0,80}>)?[ \t]*"
            + _CSHARP_LOG_ARGS
            + r"(?:\s{0,40}\.[ \t]*ForContext(?:<[^<>\n]{0,80}>)?[ \t]*"
            + _CSHARP_LOG_ARGS
            + r"){0,6}\s{0,40}\.[ \t]*(?:Information|Debug|Error|Warning|Fatal|Verbose|Write)[ \t]*[(<]"
            r"|\b_?log\.(?:Information|Debug|Error|Warning|Fatal|Verbose)[ \t]*[(<]"
            r"|\b\w{0,30}[Cc]ounter\.(?:Add|Increment)[ \t]*\(|\b\w{0,30}[Hh]istogram\.Record[ \t]*\("
            r"|\.[ \t]*(?:StartActivity|AddEvent|TrackException|TrackMetric|TrackTrace)[ \t]*\(|\bEventLog\.WriteEntry\b"
            r"|\b\w{0,30}[Ee]ventSource\.Write\w{0,8}[ \t]*\("
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        "debug_prints": re.compile(
            r"\b(Console\.(?:Write|WriteLine|Error)|Debug\.(?:Write|WriteLine|Print))\b"
            # #12170: the console's writer by name, the conditional forms, and System.Diagnostics.Trace (the telemetry ruling
            # of 2026-12-27 does not take it)
            r"|\bConsole\.Out\.Write(?:Line)?(?:Async)?[ \t]*\(|\bDebug\.Write(?:Line)?If[ \t]*\("
            r"|\bTrace\.(?:Write(?:Line)?(?:If)?|TraceInformation|TraceWarning|TraceError)[ \t]*\("
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # #11123: `as T`, or `(T)` with an operand after it. The operand is a lookahead, so `(A)(object)x` counts both casts.
        # A `(` glued to a name (`typeof(T)`, `M(A)(b)`) or after a control keyword is no cast. `-` follows a built-in type only:
        # `(Count) - 1` is a subtraction. A conversion call is a cast too (`_CSHARP_CONVERSION_CALL`).
        "explicit_casts": re.compile(
            rf"\bas\s+(?:(?:{_CSHARP_BUILTIN})\b|{_CSHARP_NAMED_TYPE})|"
            + _not_after_keywords(
                "if",
                "while",
                "for",
                "foreach",
                "switch",
                "catch",
                "using",
                "lock",
                "fixed",
                "when",
                "checked",
                "unchecked",
                "typeof",
                "sizeof",
                "default",
                "nameof",
            )
            + r"(?:(?<![\w\]])|(?<=\breturn))(?<![\w>\]]>)\(\s*"
            + rf"(?:(?:(?:{_CSHARP_BUILTIN}){_CSHARP_TYPE_SUFFIX}|void\*{{1,2}})\s*\)(?=\s*(?:[-+&*]|{_CSHARP_OPERAND}))"
            + rf"|(?:{_CSHARP_NAMED_TYPE}|{_CSHARP_TUPLE_TYPE}){_CSHARP_TYPE_SUFFIX}\s*\)(?=\s*(?:{_CSHARP_OPERAND}))"
            + rf"|{_CSHARP_FUNCTION_POINTER}\s*\)(?=\s*(?:&|{_CSHARP_OPERAND})))|"
            + _CSHARP_CONVERSION_CALL
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            + r"|"
            + DOTNET_BYTES_TEXT
            # #12203: instance conversions, reinterpretations and constructors
            + r"|"
            + _CSHARP_INSTANCE_CONVERSIONS
        ),
        # 41. panics_and_aborts (Error Exits: throw/abort/FailFast/Environment.Exit)
        "panics_and_aborts": re.compile(
            r"\b(?:throw|abort|FailFast|Environment\.Exit)\b"
            # #12185: the test and diagnostics fails, the UI process exit, and a captured exception rethrown.
            r"|\b(?:Assert|Debug|Trace)\.Fail[ \t]*\(|\bApplication\.Exit[ \t]*\("
            r"|\bExceptionDispatchInfo\b[^;{}\n]{0,120}?\.Throw[ \t]*\("
            # #12185: the bare names `using static` brings in (`imported_ending_call` checks the import)
            r"|(?<![\w.])(?:Fail|Exit)[ \t]*\("
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # BUG FIX: `Wait\(\)` ends on `)` (non-word), so the shared
        # trailing \b could never fire (`task.Wait();` -- the next
        # char is always `;`, a newline, or another `.method`, never a
        # word character). Never matched.
        # #12170: only a wait with a time limit is a site: `task.Wait()` waits on other work and is concurrency's (ruling 2026-12-11, #8863).
        # A lower-case `delay` is a parameter, not a call. Timed forms: `Monitor.Wait(o, ms)`, `WaitOne(ms)`, `WaitAsync(ms)`, the timers.
        "thread_sleeps": re.compile(
            r"(?<![\w.])(?:sleep|delay)[ \t]*\(|\bTask\.Delay\b|\bThread\.Sleep\b"
            r"|\b(?:Monitor\.Wait|SpinWait\.SpinUntil|(?:Task|WaitHandle)\.Wait(?:All|Any))[ \t]*\("
            r"(?:[^()\n;]|\([^()\n]{0,80}\)){1,200}?,[ \t]*(?!Timeout\.Infinite)"
            r"(?:\d|TimeSpan\b|\w{0,40}(?:[Tt]imeout|[Mm]illis|[Dd]elay|[Ii]nterval|Ms\b))"
            r"|\.(?:Wait|WaitAsync|WaitOne|Join)[ \t]*\([ \t]*(?!Timeout\.Infinite)"
            r"(?:\d|TimeSpan\b|\w{0,40}(?:[Tt]imeout|[Mm]illis|[Dd]elay|[Ii]nterval|Ms\b))"
            r"|\bnew[ \t]+(?:System\.(?:Threading|Timers)\.)?(?:Periodic)?Timer[ \t]*\([ \t]*[^ \t)]"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # Low-level byte manipulation. Safely maps to C# bitwise operators without overlapping language-specific pipelines.
        # #8866: a ">>" closing a generic list is not a shift
        # #8863: `&` / `|` (and `&=` / `|=`) between value operands (`&&` / `||` and a unary address-of are not); a `^` that
        # is an index-from-end (`xs[^1]`, `[..^2]`) is not xor; a `>>` after `)` closes a tuple generic (`List<(int, int)>>`).
        "bitwise_ops": re.compile(
            r"<<|(?:(?<=[\s\]])>>|(?<=\w)>>(?=\w))|(?<![\[.(,])\^|~"
            r"|(?:[" + ID_CONTINUE + r".]|[)\]])[ \t]+[&|]=?(?![&|=])(?=\s)"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: the `lock` statement and the acquire / release / wait / signal calls; a lock type or a lock being created is not a site
            # (owner ruling 2026-12-26). `.Wait()` is also a Task's (`concurrency`), so it needs a lock or event's name.
            r"\block[ \t\n]*\(|\b(?:Monitor|Interlocked)\.\w+(?:<[^<>;()]{0,80}(?:<[^<>;()]{0,80}>)?[^<>;()]{0,20}>)?[ \t]*\(|(?<!Marshal)\.Release[ \t]*\(|\bVolatile\.(?:Read|Write)[ \t]*\(|\bWaitHandle\.\w+[ \t]*\(|\bMethodImplOptions\.Synchronized\b"
            r"|\.[ \t]*(?:WaitOne|ReleaseMutex|(?:Try)?Enter\w*Lock|Exit\w*Lock|EnterScope|AcquireReaderLock|AcquireWriterLock|SignalAndWait|Signal)[ \t]*\("
            r"|(?i:gate|sem|semaphore|slim|lock|event|signal|latch|barrier|countdown|throttler?|mutex)\w{0,10}\.(?:Wait|WaitAsync|Set|Reset|Enter|TryEnter|Exit)[ \t]*\("
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"\b(const|readonly|init|Immutable[" + CAPITAL + r"][" + ID_CONTINUE + r"]*)\b"
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        # BUG FIX (grammar mismatch): this was entirely case-sensitive
        # and only matched lowercase `dispose(`/`close(`/etc -- but
        # idiomatic C# always PascalCases public members
        # (`.Dispose()`, `.Close()`), so the realistic form never
        # matched at all; only a non-idiomatic lowercase call would.
        "cleanup": re.compile(
            # #12170: `using (..)` / `using var x = ..` and `finally {` open a teardown region (`using X = A.B;` is an alias directive: one name
            # before the `=`). `void Dispose()` / `ValueTask DisposeAsync()` declare the routine (#2888 C1).
            r"(?i:(?<!void )(?<!task )\b(?:dispose|disposeasync|close|closeasync|free|delete|shutdown|GC\.Collect|GC\.SuppressFinalize)\b\s*\()"
            r"|\busing[ \t]*\(|\busing[ \t]+[\w.]{1,80}(?:<[^;=\n]{0,120}>)?\??[ \t]+\w+[ \t]*=|\bfinally[ \t\r\n]*\{"
            r"|\bMarshal\.(?:Free\w+|Release\w*)[ \t]*\(|\.Shared\.Return[ \t]*\(|(?:[tT]imer|[sS]ubscription)\w{0,40}\.Unsubscribe[ \t]*\("
            # #12188: pools, safe handles, secrets, registry / store removal, C6 disconnect, timer and listener stop, and
            # the `-=` that detaches an event handler (never arithmetic `-=`)
            r"|\bNativeMemory\.AlignedFree[ \t]*\(|(?<!bool )\bCloseHandle[ \t]*\("
            r"|\.(?:ClearPool|ClearAllPools|DangerousRelease|ZeroFreeBSTR|ZeroFree(?:CoTaskMem|GlobalAlloc)\w{0,10}"
            r"|DeleteSubKey|DeleteSubKeyTree|DeleteValue|DeleteFile|ZeroMemory|Disconnect)[ \t]*\("
            r"|[rR]egistration\w{0,40}\.Unregister[ \t]*\(|(?:[tT]imer|[lL]istener|[wW]atcher)\w{0,40}\??\.Stop[ \t]*\("
            r"|(?:AppDomain|[cC]ontext|\balc)\w{0,20}\.Unload[ \t]*\("
            r"|-=[ \t]*(?:[\w]{1,60}\.)?(?:On[A-Z]\w{0,60}|Handle\w{0,60}|\w{0,60}(?:Handler|Callback|Listener))[ \t]*;"
            r"|\.[A-Z]\w{0,60}(?:Changed|Changing|Closed|Opened|Loaded|Event|Completed|Received|Raised|Exited|Tick|Updated"
            r"|Connected|Disconnected|Click)[ \t]*-=[ \t]*(?:this\.)?[A-Z]\w{0,60}[ \t]*;"
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|protected|internal|file)\b"),
        # 48. listeners (Event Listeners / Observers)
        # BUG FIX (grammar mismatch): case-sensitive lowercase
        # `subscribe`/`on` never matched idiomatic C# PascalCase
        # (Rx.NET's `.Subscribe(...)`, SignalR's `.On<T>(...)`) --
        # same shape as the `cleanup` fix above.
        # #10752: `+=` counts only as a handler registration (a lambda, `delegate`, `new XxxHandler(...)`,
        # an event-named target, or a handler-named method group), never arithmetic/string `+=`; `On` only
        # in call form `.On(` / `.On<T>(` (`PinyinMode.On` is an enum member), case-sensitive.
        "listeners": re.compile(
            r"\b(?:addEventListener|[Ss]ubscribe|EventHandler)\b"
            r"|\.On\s*(?:<[^<>()]*>)?\("
            r"|\+=\s*(?:new\s{1,8}[\w.]{0,80}Handler\b|delegate\b|async\b|\w+\s*=>"
            r"|\([\w \t,.<>\[\]?]{0,120}\)\s{0,8}=>"
            r"|(?:[\w.]*\.)?(?:On[A-Z]\w*|Handle\w*|\w*(?:Handler|Callback|Listener))\s*;)"
            r"|\b\w*(?:Click|Changed|Changing|Closed|Closing|Opened|Opening|Loaded|Unloaded|Event|Events|Completed"
            r"|Received|Raised|Exited|Started|Stopped|Failed|Tick|Pressed|Released|Updated|Created|Deleted"
            r"|Disposed|Connected|Disconnected|Activated|Deactivated|Shown|Hidden|Selected)\s*\+=\s*[A-Za-z_]"
            + r"|(?:[tT]oken|\bct)\w{0,20}\.(?:Unsafe)?Register[ \t]*\(|\bPosixSignalRegistration\.Create[ \t]*\(|\bChangeToken\.OnChange\b"
            r"|\.(?:Unhandled|FirstChance|UnobservedTask)Exception\s*\+=|\.(?:AddEventHandler|BasicConsume(?:Async)?|RegisterChangeCallback)[ \t]*\("
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX (real coverage gap): missing xUnit's `[Fact(Skip =
        # "...")]` / `[Theory(Skip = "...")]` form entirely -- the
        # dominant real xUnit skip idiom (NUnit/MSTest use a standalone
        # `[Ignore]` attribute instead, which was already covered).
        "test_skip": re.compile(
            r"\[(?:Ignore|Skipped|Explicit)[\](]|\[(?:Fact|Theory)\([^)]*Skip\s*=|test\.skip\("
            # #11121: NUnit / MSTest run-time skips and xUnit's Skip helper
            r"|\bAssert\.(?:Ignore|Inconclusive)[ \t]{0,20}\(|\bSkip\.(?:If|IfNot)[ \t]{0,20}\("
            + r"|\bAssert\.Skip(?:When|Unless)?[ \t]{0,20}\(|\bAssume\.That[ \t]{0,20}\(|\[Platform\([^()\n]{0,200}\bExclude\b"
            r"|\[Conditional(?:Fact|Theory|Class)\b|\[(?:SkipOn\w{0,30}|ActiveIssue)\("
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (C# Specifics) ---
        # auth_middleware (#3004): ASP.NET's [Authorize] attribute, the
        # authentication/authorization pipeline registration, Identity's sign-in
        # and credential checks, and the principal role query.
        "auth_middleware": re.compile(
            r"\[Authorize[\](]"
            r"|\.(?:UseAuthentication|UseAuthorization|SignInAsync|SignOutAsync"
            r"|CheckPasswordAsync|VerifyHashedPassword)\("
            r"|\.IsInRole\("
            # #12170: the policy and claim queries, a token's validation, Identity's password sign-in, the challenge, the service registrations and
            # an endpoint's requirement, and a GRANT / REVOKE statement run from code.
            r"|\.(?:AuthorizeAsync|AuthenticateAsync|ChallengeAsync|PasswordSignInAsync|HasClaim|ValidateToken(?:Async)?"
            r"|AddAuthentication|AddAuthorization(?:Core)?|RequireAuthorization)\("
            r"|\b(?:ExecuteSqlRaw(?:Async)?|ExecuteNonQuery|Execute|SqlCommand)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: encode as well as decode, and by instance (`xmlSerializer.Deserialize(stream)`): System.Text.Json, XmlSerializer,
        # DataContractSerializer, System.Xml.Linq and Newtonsoft (library ruling 2026-12-27).
        "serialization_parsing": re.compile(
            r"\b(?:XmlSerializer|BinaryFormatter|NetDataContractSerializer)\b"
            r"|\.[ \t]*(?:Serialize|Deserialize|SerializeAsync|DeserializeAsync|LoadXml)[ \t]*(?:<[^<>\n]{1,80}>[ \t]*)?\("
            # `this.WriteObject(` / `base.ReadObject(` is the class's own method, not a DataContractSerializer's
            r"|(?<!\bthis)(?<!\bbase)\.[ \t]*(?:ReadObject|WriteObject)[ \t]*\("
            r"|\b(?:JsonConvert\.(?:Serialize|Deserialize)\w{0,20}|(?:JsonDocument|JsonNode|JsonObject|JsonArray|JObject|JArray|JToken|XDocument|XElement)\.(?:Parse|ParseAsync|Load|FromObject))\b"
            r"|\b(?:XmlReader|XmlWriter)\.Create\b|\bnew[ \t]+Utf8Json(?:Reader|Writer)\b"
        ),
        # #8863: the split / count / enumerate forms, and an instance `regex.IsMatch(` / `.EnumerateMatches(` call.
        "regex_execution": re.compile(
            r"\bRegex\.(?:Match(?:es)?|Replace|IsMatch|Split|Count|EnumerateMatches)\b|\bnew\s+Regex\b|\.(?:IsMatch|EnumerateMatches)\("
            # #12170: the instance calls whose names other types share, on a receiver named like a regex
            r"|\b\w{0,60}(?:(?<=\w)Regex|regex|REGEX|RegEx)\w{0,20}(?:\(\))?\??\.(?:Match(?:es)?|Replace|Split|Count)\("
        ),
        # #8863: any `DateTime.` / `Stopwatch.` / `TimeZoneInfo.` / `DateOnly.` / `TimeOnly.` static member (Today, Parse, MinValue,
        # GetTimestamp ...), `new DateTime(` / `new Stopwatch(`, and the tick counters -- not a bare type name in a signature.
        # #12205: the invocation, not a type name in a declaration. BCL and NodaTime factories, calendar arithmetic, a
        # TimeSpan's unit totals, zone conversions, date format strings and the stopwatch's elapsed reads.
        "time_date_logic": re.compile(
            r"\b(?:DateTime|DateTimeOffset|TimeSpan|Stopwatch|TimeZoneInfo|DateOnly|TimeOnly)\.[A-Za-z]"
            r"|\bnew[ \t]+(?:System\.)?(?:DateTime|DateTimeOffset|TimeSpan|Stopwatch|DateOnly|TimeOnly|LocalDate|LocalDateTime|LocalTime)\b"
            r"|\bEnvironment\.TickCount(?:64)?\b|\bSystemClock\.Instance\b|\bDateTimeZoneProviders\.\w"
            r"|\b(?:Instant|LocalDate|LocalDateTime|LocalTime|ZonedDateTime|Period|Duration)\.(?:From\w{1,30}|Between)[ \t]*\("
            r"|\b(?:Instant|LocalDate|LocalDateTime|LocalTime|OffsetDateTime|ZonedDateTime)Pattern\.\w"
            r"|(?<!SystemClock\.Instance)\.(?:GetCurrentInstant|GetUtcNow|GetLocalNow|InZone)[ \t]*\("
            r"|\.(?:Add(?:Years|Months|Days|Hours|Minutes|Seconds|Milliseconds|Microseconds|Ticks)|ToUniversalTime|ToLocalTime"
            r"|ToOffset|To(?:Short|Long)(?:Date|Time)String)[ \t]*\("
            r"|\.Total(?:Days|Hours|Minutes|Seconds|Milliseconds|Microseconds|Nanoseconds)\b"
            r"|\.Elapsed(?:Milliseconds|Ticks)?\b(?![ \t]*[+\-]=)"
            r"|\.ToString[ \t]*\([ \t]*@?\"[^\"\n]{0,40}(?:yyyy|HH:mm|hh:mm|mm:ss|MM[-/.]dd|dd[-/.]MM|MMM)"
        ),
        # #12170: every pipe stream, a socket's construction and send, a native library load and function pointer, and a gRPC service or client registration.
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Process\.Start|NamedPipe(?:Server|Client)Stream|ChannelFactory|GrpcChannel)\b"
            r"|\bnew[ \t]+(?:AnonymousPipe(?:Server|Client)Stream|UnixDomainSocketEndPoint|Socket|TcpClient|TcpListener|UdpClient|ClientWebSocket)[ \t]*\("
            r"|(?:\b(?:_?socket|_?ws|udp)|[a-z0-9_]Socket|\b(?:udp|_udp)Client)\??\.Send(?:To)?(?:Async)?[ \t]*\("
            r"|\[(?:DllImport|LibraryImport)\b"  # ruling 2026-12-29: a foreign-function declaration
            r"|\bNativeLibrary\.(?:Try)?(?:Load|GetExport)[ \t]*\("
            r"|\bMarshal\.Get(?:DelegateForFunctionPointer|FunctionPointerForDelegate)\b"
            r"|\.(?:MapGrpcService|AddGrpcClient|MapHub)[ \t]*<"
            # a process started through a variable, and a write to its stdin
            r"|\b(?:_?proc|\w{0,30}[Pp]rocess)\.Start[ \t]*\([ \t]*\)|\bStandardInput\.(?:BaseStream\.)?Write\w{0,10}[ \t]*\("
            r"|\bnew[ \t]+(?:HubConnectionBuilder\b|(?:Web)?ServiceHost[ \t]*\()"
            r"|\bnew[ \t]+[A-Z]\w{0,60}\.[A-Z]\w{0,60}Client[ \t]*\([ \t]*\w{0,40}[Cc]hannel\b"
            # shared memory between processes, COM and Blazor's JavaScript bridge
            r"|\bMemoryMappedFile\.(?:CreateNew|CreateOrOpen|OpenExisting)[ \t]*\(|\[ComImport\b|\bType\.GetTypeFrom(?:ProgID|CLSID)[ \t]*\("
            r"|\b(?:JSRuntime|JS|_?[Jj]s(?:Runtime)?)\.Invoke(?:Void)?Async(?:<[^;()\n]{0,60}>)?[ \t]*\("
        ),
        # system_config_mutation (#12598): registry writes, machine or user environment variables, IIS configuration
        # commits and service installation. `.SetValue` alone is also reflection's and arrays', so it counts only on a
        # registry hive or a receiver named for a registry key. Not counted: a bare `key.SetValue` with no value type,
        # `sc` / `reg` launched as processes, the P/Invoke
        # service calls, process-scope environment variables and service start / stop.
        "system_config_mutation": re.compile(
            r"\bRegistry[ \t]*\.[ \t]*SetValue[ \t]*\("
            r"|\bRegistry[ \t]*\.[ \t]*(?:LocalMachine|CurrentUser|ClassesRoot|Users|CurrentConfig)[ \t]*\??\.[ \t]*"
            r"(?:SetValue|DeleteValue|SetAccessControl)[ \t]*\("
            r"|\??\.[ \t]*(?:CreateSubKey|DeleteSubKey|DeleteSubKeyTree)[ \t]*\("
            r"|(?<![\w.])(?:this\.)?_?(?:rk|subKey|subkey|reg(?:istry)?|\w{0,30}(?:[Rr]eg|[Rr]egistry|Sub)Key|reg(?:istry)?Key)"
            r"[ \t]*[?!]?\.[ \t]*(?:SetValue|DeleteValue)[ \t]*\("
            # a write chained on a subkey just opened, or one that names a registry value type on any receiver
            r"|\.[ \t]*OpenSubKey[ \t]*\([^;]{0,200}?\)[ \t]*[?!]?\.[ \t]*(?:SetValue|DeleteValue)[ \t]*\("
            r"|\.[ \t]*SetValue[ \t]*\((?=[^;]{0,300}?\bRegistryValueKind[ \t]*\.)"
            r"|\bEnvironment[ \t]*\.[ \t]*SetEnvironmentVariable[ \t]*\("
            r"(?=[^;]{0,300}?\bEnvironmentVariableTarget[ \t]*\.[ \t]*(?:Machine|User)\b)"
            r"|\b\w{0,40}[Ss]erverManager[ \t]*\??\.[ \t]*CommitChanges[ \t]*\("
            r"|\bManagedInstallerClass[ \t]*\.[ \t]*InstallHelper[ \t]*\("
        ),
        # #3171 (see c.py, python.py): the mutator-call arm binds `[ \t]*\(`, not
        # `\s*\(`, so the rule is provably line-local (zero match movement on the
        # crucible + rosetta corpora); eligibility is re-proven at cache build.
        "_line_gates": ("state_mutation",),
    },
}
