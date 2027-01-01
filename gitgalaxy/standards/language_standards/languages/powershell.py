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

from .. import _embedded_shell as sh
from .._shared_patterns import (
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS

# #3303: a parenthesised parameter list, three paren levels deep, with quoted strings stepped over whole
# so a paren inside a string (`[ValidatePattern("^v(\\d+)$")]`) neither unbalances nor deepens the match.
# Every alternative starts on a distinct character class, so there is no overlap to backtrack over.
# #12203: .NET type accelerators beyond the ones the first `explicit_casts` arm lists, and array types.
_PS_CAST_TYPE = (
    r"\[(?:u?int(?:16|32|64)|uint|ulong|short|ushort|sbyte|single|bigint|datetime|timespan|guid|version|uri|xml"
    r"|ipaddress|regex|type|pscustomobject|(?:int|string|char|byte|object)\[\])\]"
)

_PS_STR = r"""(?:"(?:[^"`]|`.)*"|'[^']*')"""
_PS_PAREN1 = r"\((?:[^()\"']|" + _PS_STR + r")*\)"
_PS_PAREN2 = r"\((?:[^()\"']|" + _PS_STR + r"|" + _PS_PAREN1 + r")*\)"
_PS_PARENS = r"\((?:[^()\"']|" + _PS_STR + r"|" + _PS_PAREN2 + r")*\)"


def _ps_skip_single_quoted(text: str, i: int) -> int:
    """Index after a PowerShell `'...'` literal (`''` escapes a single quote)."""
    n, j = len(text), i + 1
    while j < n:
        if text[j] == "'":
            if j + 1 < n and text[j + 1] == "'":
                j += 2
                continue
            return j + 1
        j += 1
    return n


def _ps_subexpr_end(text: str, i: int) -> int:
    """Index of the `)` closing a `$(...)` subexpression whose body starts at `i`."""
    n, depth = len(text), 0
    while i < n:
        ch = text[i]
        if ch == "`":
            i += 2
            continue
        if ch == "'":
            i = _ps_skip_single_quoted(text, i)
            continue
        if ch == '"':
            i += 1
            while i < n:
                c = text[i]
                if c == "`":
                    i += 2
                    continue
                if c == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                if c == "$" and i + 1 < n and text[i + 1] == "(":
                    i = _ps_subexpr_end(text, i + 2) + 1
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


def _ps_expose_subexpressions(text: str) -> str:
    """`_calls_out_pre_shield`: expose `$(...)` subexpressions inside PowerShell double-quoted
    strings (`"$(Join-Path $a $b)"`, `"$($x.ToLower())"`) and blank `@" ... "@` / `@' ... '@`
    here-string bodies (which the generic literal shield does not recognize) while exposing
    any `$(...)` inside `@" ... "@`. Single-pass linear scan; preserves newlines."""
    if "$(" not in text and '@"' not in text and "@'" not in text:
        return text
    out: list[str] = []
    n, i = len(text), 0
    while i < n:
        ch = text[i]
        # Block comment <# ... #>
        if ch == "<" and i + 1 < n and text[i + 1] == "#":
            end = text.find("#>", i + 2)
            j = n if end == -1 else end + 2
            out.append(text[i:j])
            i = j
            continue
        # Line comment # ...
        if ch == "#":
            end = text.find("\n", i + 1)
            j = n if end == -1 else end
            out.append(text[i:j])
            i = j
            continue
        # Single-quoted here-string @' ... '@ -> blank body (preserving newlines)
        if ch == "@" and i + 1 < n and text[i + 1] == "'":
            end = text.find("\n'@", i + 2)
            j = n if end == -1 else end + 3
            out.append("''" + "\n" * text[i:j].count("\n"))
            i = j
            continue
        # Single-quoted string '...'
        if ch == "'":
            j = _ps_skip_single_quoted(text, i)
            out.append(text[i:j])
            i = j
            continue
        # Double-quoted here-string @" ... "@ or normal "..."
        is_here = ch == "@" and i + 1 < n and text[i + 1] == '"'
        if is_here or ch == '"':
            start = i
            j = i + (2 if is_here else 1)
            holes: list[str] = []
            while j < n:
                c = text[j]
                if c == "`":
                    j += 2
                    continue
                if is_here:
                    if c == "\n" and text[j : j + 3] == '\n"@':
                        j += 3
                        break
                else:
                    if c == '"':
                        if j + 1 < n and text[j + 1] == '"':
                            j += 2
                            continue
                        j += 1
                        break
                if c == "$" and j + 1 < n and text[j + 1] == "(":
                    end = _ps_subexpr_end(text, j + 2)
                    holes.append(text[j + 2 : end])
                    j = end + 1
                    continue
                j += 1
            if holes:
                newlines = text[start:j].count("\n")
                exposed = "; ".join(f"$({_ps_expose_subexpressions(h)})" for h in holes)
                out.append('""' + "\n" * newlines + " ; " + exposed + " ")
            elif is_here:
                out.append('""' + "\n" * text[start:j].count("\n"))
            else:
                out.append(text[start:j])
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


_PS_ENUM_BLOCK = re.compile(r"\benum[ \t]+[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t\n]*\{[^{}]{0,4000}\}", re.I)
_PS_ATTR_BLOCK = re.compile(
    r"\[(?:Parameter|CmdletBinding|OutputType|Alias|Validate[A-Za-z]+|SuppressMessage|Diagnostics\.CodeAnalysis\.[A-Za-z]+)[ \t]*\([^()\n]{0,300}\)\]",
    re.I,
)


def _blank_preserving_newlines(m: "re.Match[str]") -> str:
    return "".join("\n" if c == "\n" else " " for c in m.group(0))


# #10710: a construction names the class away from command position. The type accelerators are .NET's own, never a
# repository class; a dotted name (`[System.Text.StringBuilder]`) does not match either pattern.
_PS_STATIC_NEW = re.compile(
    r"\[[ \t]{0,8}(["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]{0,200})[ \t]{0,8}\](?=[ \t]{0,8}::[ \t]{0,8}new[ \t]{0,8}\()",
    re.I,
)
_PS_NEW_OBJECT = re.compile(
    r"(?<![" + ID_CONTINUE + r"-])(New-Object)([ \t]{1,20}(?:-TypeName(?:[ \t]{1,20}|:))?)"
    r"([" + ID_START + r"][" + ID_CONTINUE + r"]{0,200})(?![" + ID_CONTINUE + r".+\[(-])([ \t]?)",
    re.I,
)
_PS_TYPE_ACCELERATORS = frozenset(
    {
        "array",
        "bigint",
        "bool",
        "byte",
        "char",
        "datetime",
        "decimal",
        "double",
        "guid",
        "hashtable",
        "int",
        "ipaddress",
        "long",
        "mailaddress",
        "object",
        "ordered",
        "powershell",
        "pscredential",
        "pscustomobject",
        "psobject",
        "ref",
        "regex",
        "runspace",
        "scriptblock",
        "securestring",
        "semver",
        "string",
        "switch",
        "timespan",
        "type",
        "uri",
        "version",
        "void",
        "xml",
    }
)


def _ps_static_new(m: "re.Match[str]") -> str:
    if m.group(1).lower() in _PS_TYPE_ACCELERATORS:
        return m.group(0)
    return (";" + m.group(1) + ";").ljust(len(m.group(0)))  # `::new` stays a member call (#10123)


def _ps_new_object(m: "re.Match[str]") -> str:
    if m.group(3).lower() in _PS_TYPE_ACCELERATORS:
        return m.group(0)
    return m.group(1) + ";".ljust(len(m.group(2))) + m.group(3) + (";" if m.group(4) else "")


# #10714: `& 'Get-Thing'` / `. "Get-Thing"` runs the command the string names; only a plain name, never a path
_PS_QUOTED_COMMAND = re.compile(r"(?<![^\s|;{(=])([&.])([ \t]+|(?<=&))(['\"])([A-Za-z_]\w*(?:-\w+)*)\3")
# #10707: `Box() : base(1)` runs the base class's constructor
_PS_BASE_CTOR = re.compile(r"\)\s{0,40}:\s{0,40}base[ \t]*\(", re.I)


def _ps_calls_pre_shield(text: str) -> str:
    """`_calls_out_pre_shield`: unquote a command name run by `&` or `.` before the literal shield blanks it, then
    expose the subexpressions. Same length."""
    if "'" in text or '"' in text:
        text = _PS_QUOTED_COMMAND.sub(lambda m: f"{m[1]}{m[2]} {m[4]} ", text)
    return _ps_expose_subexpressions(text)


def _ps_blank_non_calls(text: str) -> str:
    """`_calls_out_rewrite`: blank `enum { ... }` bodies and `[Parameter(...)]` attribute args, and put the class a
    `[Box]::new(` or `New-Object Box` constructs at command position."""
    if "enum" in text.lower():
        text = _PS_ENUM_BLOCK.sub(_blank_preserving_newlines, text)
    if "[" in text:
        text = _PS_ATTR_BLOCK.sub(_blank_preserving_newlines, text)
    if "::" in text:
        text = _PS_STATIC_NEW.sub(_ps_static_new, text)
    if ":" in text:
        text = _PS_BASE_CTOR.sub(lambda m: m[0].lower(), text)
    if "-object" in text.lower():
        text = _PS_NEW_OBJECT.sub(_ps_new_object, text)
    return text


_PS_CALLS_OUT = re.compile(
    r"(?:"
    r"(?:(?<!\.)\.|::)(?=[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:\[[^\]\n]{1,120}\])?[ \t]*\()"
    r"|\)\s{0,40}:\s{0,40}(?=base[ \t]*\()"
    r"|(?:^[ \t]*|(?:[|;{&]|&&|\|\||(?<![=!<>])=|\$\(|@\(|\()[ \t]*|\b(?:return|throw|else)\b[ \t]+)"
    r"(?:\.[ \t]+)?"  # #10714: `. Get-Thing` dot-invokes the command
    r"(?:(?:global|script|local|private):)?"
    r"(?:[A-Za-z_][\w.]{0,80}\\(?=[A-Za-z]\w*-))?"  # #10714: `Module\Verb-Noun`; the detector records the module
    r"(?=["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"-]*(?<=["
    + ID_CONTINUE
    + r"])(?![="
    + ID_CONTINUE
    + r".(-])(?![ \t]*=))"
    r")"
    r"([" + ID_START + r"][" + ID_CONTINUE + r"-]*)(?<=[" + ID_CONTINUE + r"])",
    re.I | re.M,
)

# #10715: the parameters Import-Module may carry before the module: switches, value parameters, and `-Name`.
_PS_IMPORT_PARAMETERS = (
    r"(?:[ \t]+-(?:(?:Force|Global|PassThru|DisableNameChecking|NoClobber|Verbose|AsCustomObject|SkipEditionCheck"
    r"|UseWindowsPowerShell)\b"
    r"|(?:ErrorAction|EA|WarningAction|Scope|Prefix|MinimumVersion|MaximumVersion|RequiredVersion|Version)"
    r"(?:[ \t]+|:)(?:'[^'\n]*'|\"[^\"\n]*\"|[\w.$]+)"
    r"|Name\b:?)){0,8}"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "PowerShell 7.5.4 (Core / Cross-Platform / PSClasses)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard scripts (.ps1), modules (.psm1), data files evaluated as AST (.psd1), and type formatting files.
    "extensions": [".ps1", ".psm1", ".psd1", ".ps1xml", ".psc1", ".pssc", ".cdxml"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: PowerShell rarely uses extensionless execution scripts; its conventions demand extensions.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions and analyzer settings to lock in context.
    "discriminators": [
        ".ps1",
        ".psm1",
        "PSScriptAnalyzerSettings.psd1",
        "psake.ps1",
    ],
    # EXECUTION SIGNATURES: Modern cross-platform and legacy Windows interpreters found on Line 1.
    "shebangs": ["pwsh", "powershell"],
    # Maps to Family 4 (Hybrid Hash) -- #621: this comment always said
    # "Family 4 (Hybrid Hash)" but the value below was "standard_block"
    # until now, meaning PowerShell shared a regex with C-style languages
    # and got zero comment stripping (standard_block never used the `#`
    # token). "embedded_syntax" is the real family for this shape.
    # Rationale: PowerShell uses '#' for single-line comments but relies on
    # a unique '<# #>' syntax for multi-line block comments, requiring hybrid parsing logic.
    "lexical_family": "embedded_syntax",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). PowerShell command and function
    # names are case-insensitive. Measured: crucible roslyn/build-utils.ps1 calls
    # `Ensure-DotNetSdk` for `Ensure-DotnetSdk`, which the case-sensitive test read as uncalled.
    # TOP LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    # #10708: the script's own statements call too (`Get-Thing` after the functions of a .ps1).
    "module_level_unit": True,
    # #10718: a module or namespace name holds dots (`Az.Accounts`, `System.Text`); they never separate a path.
    "dots_are_part_of_the_name": True,
    # #10716: the capture groups holding a literal path under `$PSScriptRoot`.
    "import_script_dir_groups": ("dir_sq", "dir_dq", "dir_bare"),
    # #10715: `#Requires -Modules a, @{ModuleName='b'}` names modules in a comment the code stream drops.
    "imports_follow_requires_directives": True,
    # #10715: a match that starts inside a string (`"run; . ./a.ps1"`) is text, not a load. The closing quote is
    # optional so an unclosed one is read once, not once per later quote.
    "import_skip_literal_spans": r'"(?:[^"`\n]|`.)*+"?|\'[^\'\n]*+\'?',
    "rules": {
        # Epic #3264: PowerShell commands (statement/pipeline/RHS/subexpression) + .NET method/static calls
        "calls_out": _PS_CALLS_OUT,
        "_calls_out_pre_shield": _ps_calls_pre_shield,
        "_calls_out_rewrite": _ps_blank_non_calls,
        "_calls_out_ignore": frozenset(
            {
                "param",
                "begin",
                "process",
                "end",
                "elseif",
                "else",
                "foreach",
                "do",
                "until",
                "trap",
                # #3359 (contract C2): keywords and special forms, never calls
                "break",
                "continue",
                "exit",
                "default",
                "function",
                "filter",
                "return",
                "throw",
                "static",
                "enum",
                "class",
                "dynamicparam",
                "try",
                "catch",
                "finally",
                "if",
                "for",
                "while",
                "switch",
                "hidden",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: decisions that split flow. Includes ternary operators (?) and null-coalescing (??).
        # #2545: `return` removed -- was phantom-counting every early-return function/script
        # as a branch with no real decision point (no other checked shell/scripting or
        # C-family sibling counts bare `return`). Already tracked under
        # `structural_boundaries` below (`(?:return|exit)\b`), so this is a pure
        # de-duplication. Corpus impact: powershell branch 10 (planted 3, +100%) -> exact.
        "branch": re.compile(
            # #8903: `[switch]` is a parameter TYPE (preceded by `[`), and `ForEach-Object` is an
            # iteration cmdlet (the `comprehensions` rule owns it), not a statement.
            r"(?<![-$.\[])\b(if|else|elseif|switch|for|foreach(?!-)|while|do|until)\b|\?\?|(?<=\s)\?(?=\s|\{)",
            re.I,
        ),
        "short_circuit": re.compile(r"(?<![-$.\w])-(?:and|or|xor)\b"),
        # args (Calls & Signatures With Arguments). Captures the param block mass of functions and script files.
        # RULE 11 FIX (epic #813/#834): both alternatives used the flat `\([^)]*\)`,
        # truncating at the FIRST `)` and breaking on a realistic default-value expression
        # containing its own parens (`param($Config = (Get-DefaultConfig))`, extremely common
        # for computed defaults) -- the paren variant of the same Rule-11 bug class already
        # fixed for angle- and square-bracket generics elsewhere. Widened to the established
        # one-level-nesting idiom.
        # MISSING-DECLARATION-SHAPE FIX (epic #813/#834): PS class constructors
        # (`Foo([string]$name) { ... }`) have no leading `function` keyword and no return-type
        # bracket, so their parameter list was invisible to this rule entirely -- added as a
        # third alternative, anchored to a trailing `{` (not just optional) specifically so it
        # can't also match a bare call statement (`Foo($a, $b)` with no body), which PowerShell
        # constructors/methods always have and bare calls never do immediately on the same line.
        # SCOPE-QUALIFIER FIX (epic #813/#834): PowerShell allows an explicit scope modifier
        # before a function name (`function global:Foo(...)`, also `script:`/`local:`/
        # `private:`, a real idiom for module-authored functions that need global-scope
        # visibility). The identifier class `[a-zA-Z0-9_-]+` doesn't include `:`, so the whole
        # alternative failed to match at all past the scope prefix -- added as an optional
        # non-capturing step-over before the name.
        # NEW-ALTERNATIVE FALSE-POSITIVE FIX (epic #813/#834): the bare-identifier constructor
        # alternative just above, on its own, ALSO matched PowerShell's own control-flow
        # statements -- `if (...) {`, `while (...) {`, `switch (...) {`, `for (...) {`,
        # `foreach (...) {`, `elseif (...) {` all share the exact "identifier, parens, trailing
        # brace" shape a constructor call has. Caught by hand-testing the fix's own "invalid"
        # case (`if ($a -eq $b) {`) before shipping, not by crucible (matches recurring class 21's
        # lesson about a new alternative's own blind spots -- here at authoring time instead of
        # via a corpus diff). Fixed with a negative-lookahead keyword exclusion.
        # #1209: parameter-list span wrapped in its own capture group in
        # all three branches (was only reachable via group(0), the whole
        # match including the "param"/"function"/name prefix) so
        # detector.py's counter isolates just "(...)" -- the whole-match
        # fallback overcounted every zero/one-arg signature by +1 the
        # same way Python's did (#1199). Name groups added to branches
        # 2/3 too, purely so existing extraction tests keep passing.
        "args": re.compile(
            r"\b(param)\s*(" + _PS_PARENS + r")"
            r"|\bfunction\s+(?:(?:global|script|local|private):)?([" + ID_CONTINUE + r"-]+)\s*(" + _PS_PARENS + r")"
            r"|^[ \t]*(?:(?:hidden|static)\s+)*(?:\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*)?"
            r"(?!(?:if|elseif|switch|while|for|foreach|until|trap|catch)\b)"
            # `)\s*\{`: was `\s*[ \t\n]*` (the same blanks twice), quadratic (#3641)
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*)\s*(" + _PS_PARENS + r")\s*\{",
            re.I | re.M,
        ),
        # structural_boundaries (Structural Keywords). Structural boundaries defining scope (process, begin, end).
        # EXCLUDES access modifiers (hidden, static) to prevent Structural Complexity Inflation.
        "structural_boundaries": re.compile(
            r"(?<![-$.])\b(?:(?:function|filter|workflow|configuration|class|enum)\s+[" + ID_START + r"]"
            r"|(?:process|begin|end|clean)\s*\{"
            r"|(?:return|exit|throw|break|continue)\b(?![-])"
            r"|using\s+(?:namespace|module)\b)",
            re.I,
        ),
        # func_start: Executable Logic Anchors. Anchors executable logic blocks.
        # EXCLUDES class/enum to fix False Positives.
        # BUG FIX: the return-type bracket class `[^\]]+` couldn't
        # represent one level of nested brackets, so a PS class method
        # with a generic .NET return type (e.g.
        # `[Dictionary[string,int]] GetMap() {` /
        # `[System.Collections.Generic.List[string]] GetItems() {`) --
        # a common real-world form -- never matched at all, unlike the
        # identical non-generic form (`[int] GetValue() {`), which did.
        # MISSING-DECLARATION-SHAPE FIX (epic #813/#834): PS class constructors
        # (`Foo([string]$name) { ... }`) have neither a leading `function` keyword nor a
        # return-type bracket, so they were entirely invisible to this rule (only typed
        # methods and `function`-keyword declarations matched). Added as a third
        # alternative, anchored to a trailing `{` (not just optional) specifically so it
        # can't also match a bare call statement (`Foo($a, $b)` with no body) -- PowerShell
        # constructors/methods always have a body immediately following on the same
        # logical statement, and a bare call never continues into an unrelated `{` like
        # that in realistic code.
        # SCOPE-QUALIFIER FIX (epic #813/#834): PowerShell allows an explicit scope modifier
        # before a function name (`function global:Foo {}`, also `script:`/`local:`/
        # `private:`). The identifier class doesn't include `:`, so the capture greedily
        # consumed only the SCOPE KEYWORD itself (e.g. "global") as if it were the function
        # name, silently returning a wrong name rather than failing to match -- worse than a
        # non-match. Added an optional non-capturing step-over before the name.
        # NEW-ALTERNATIVE FALSE-POSITIVE FIX (epic #813/#834): same as `args` above -- the
        # bare-identifier constructor alternative just below also matched PowerShell's own
        # control-flow statements (`if (...) {`, `while (...) {`, `switch (...) {`, `for (...)
        # {`, `foreach (...) {`, `elseif (...) {`). Fixed with the same negative-lookahead
        # keyword exclusion.
        "func_start": re.compile(
            r"^[ \t]*(?:function|filter|workflow)\s+(?:(?:global|script|local|private):)?([" + ID_CONTINUE + r"-]+)"
            r"|^[ \t]*(?:(?:hidden|static)\s+)*\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*(?!(?:if|elseif|switch|while|for|foreach|until|trap|catch|param)\b)(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=\s*\()"
            r"|^[ \t]*(?:(?:hidden|static)\s+)*(?!(?:if|elseif|switch|while|for|foreach|until|trap|catch|param)\b)"
            # `)\s*\{`: was `\s*[ \t\n]*`, quadratic (#3641)
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*)\s*\((?:[^()]|\([^()]*\))*\)"
            # #10707: a constructor's `: base(...)` sits between its parameters and its body
            r"(?:\s{0,40}:\s{0,40}base[ \t]*\((?:[^()]|\([^()]*\)){0,400}\))?"
            r"\s*\{",
            re.I | re.M,
        ),
        # class_start: Object / Entity Declarations. Defines OO boundaries (Classes and Enums).
        # #1295-adjacent: no capture group around the name meant every match collapsed into
        # "Anonymous_Class" in the named-extraction path -- powershell has been in
        # _CLASS_START_NAMED_EXTRACTION_LANGS since #1264, but this specific gap was never
        # caught (real_classes=5 in the corpus, found_classes=0). Purely additive change --
        # doesn't alter which lines match or how many, only makes match.groups() richer.
        "class_start": re.compile(r"^[ \t]*(?:class|enum)\s+([" + ID_START + r"][" + ID_CONTINUE + r"]*)", re.I | re.M),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # safety (Defensive Checks: assert/try/guards): strict mode, validation attributes, and null-conditional access (?.).
        "safety": re.compile(
            r"\b(try|catch|finally|trap|Set-StrictMode|ValidateNotNull|ValidateSet|ValidateRange|ValidatePattern)\b|-ErrorAction\s+Stop|\$\?|\?\."
            # #12170: the other runtime validators, the null fallback (`??`, as php / ts / c#), stop-on-error, .NET's assertion
            r"|\bValidate(?:NotNullOrEmpty|NotNullOrWhiteSpace|Length|Count|Script)\b|\?\?"
            r"|\$(?:\w{1,10}:)?ErrorActionPreference[ \t]*=[ \t]*['\"]?(?:\[[\w.]{1,60}\]::)?Stop\b"
            r"|\bDebug\]::Assert[ \t]*\(",
            re.I,
        ),
        # safety_bypasses (Unsafe Constructs: silenced errors, discarded output, policy bypass)
        "safety_bypasses": re.compile(
            r"-ErrorAction\s+SilentlyContinue|-WarningAction\s+SilentlyContinue|Out-Null|\[void\]|ExecutionPolicy\s+Bypass|\bIgnore\b"
            # #12170: an empty handler swallows the error; silencing or relaxing a check for the whole scope; a lint suppression
            r"|\bcatch\b[ \t]*(?:\[[^\]\n]{1,120}\][ \t]*+(?:,[ \t]*+)?){0,4}+\{\s{0,40}\}"
            r"|\$(?:\w{1,10}:)?(?:ErrorAction|Warning)Preference[ \t]*=[ \t]*['\"]?(?:\[[\w.]{1,60}\]::)?SilentlyContinue\b"
            r"|\bSet-StrictMode[ \t]+-Off\b|\[[ \t]*(?:[\w.]{1,60}\.)?SuppressMessage(?:Attribute)?[ \t]*\(",
            re.I,
        ),
        # danger: High-Risk Execution. Dynamic code execution and process terminators.
        # #2878 contract C1b: Start-Process runs a program (Process.Start parity).
        # #12170: text compiled to a script block or type (C1b), an assembly loaded from a file (C1c, C2b; `-AssemblyName`
        # names an installed one, an import), `FailFast` (C1a).
        "high_risk_execution": re.compile(
            r"\b(Invoke-Expression|iex|Stop-Process|Start-Process|kill|Exit)\b"
            r"|\[(?:[\w.]{1,60}\.)?ScriptBlock\]::Create[ \t]*\("
            r"|\bAdd-Type\b(?=[ \t]+[-$@'\"])(?![^\n;|]{0,200}-Assembly(?:Name)?\b)"
            r"|\bAssembly\]::(?:Load|LoadFrom|LoadFile|UnsafeLoadFrom)[ \t]*\(|\bEnvironment\]::FailFast[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![-\w$.\\/])(?<!docker )(?<!git )(?:Remove-Item|ri|rm|del|erase|rd|rmdir)(?=[ \t])(?:[^\n;|`]|`\r?\n|`[^\r\n]){0,240}?[ \t]-r[a-z]{0,6}\b(?!:[ \t]*\$false)"
            r"|\bDirectory\]::Delete[ \t]*\("
            + ARGS
            + r",[ \t]*\$true\b|\.Delete[ \t]*\([ \t]*\$true[ \t]*\)|"
            + sh.SETID,
            re.I,
        ),
        # io: I/O & Network Boundaries. Disk, Network, and URL fetching (Includes CERN/TBL legacy emulation triggers).
        "io": re.compile(
            r"\b(Get-Content|Set-Content|Out-File|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|TcpClient|HttpListener|HTLoad|HTGet|ENQUIRE)\b"
            # #12170: the other file, console-input and database cmdlets, and .NET's own file calls
            r"|(?<![\w$-])(?:Read-Host|Add-Content|New-Item|Copy-Item|Move-Item|Rename-Item|Import-Csv|Export-Csv"
            r"|Import-Clixml|Export-Clixml|Invoke-Sqlcmd)(?![\w-])"
            r"|\[(?:System\.)?IO\.(?:File|Directory)\]::(?:Open|Read|Write|Append|Create|Copy|Move|Replace|GetFiles"
            r"|GetDirectories|Enumerate)\w{0,40}[ \t]*\("
            r"|\bMemoryMappedFile\]::(?:Open|Create)\w{0,40}[ \t]*\("
            r"|\[(?:System\.)?IO\.(?:Stream(?:Reader|Writer)|FileStream)\]::new[ \t]*\("
            r"|\bNew-Object[ \t]+(?:-TypeName[ \t]+)?['\"]?(?:System\.)?IO\.(?:Stream(?:Reader|Writer)|FileStream)\b",
            re.I,
        ),
        # api (Public / Exported Surface). Exposed surface area (Module exports and non-hidden functions).
        # BUG FIX: Issue #2656. The bare-identifier alternative lacked the keyword-exclusion
        # negative lookahead that func_start and args carry, causing 'param(', 'if (',
        # and 'switch (' lines to miscount as API surface. Added the exclusion set.
        # BUG FIX #2730 (api contract): the bare-identifier alternative
        # matched `<name>(` at the start of a line, which in PowerShell is a
        # .NET method CALL or a control-flow statement -- a reference, never
        # a declaration (a PowerShell function is declared `function Name`,
        # a class method `[type] Name(`). #2656's keyword exclusion could not
        # fix that, and could not even hold the line it was written for: the
        # exclusion set is lowercase while the pattern is `re.I`, so `If (`
        # and `Param(` matched anyway. All 61 of its crucible matches were
        # statements (`return (`, `throw (`, `Param(`, `If (`). Removed;
        # PowerShell's real published surface is `Export-ModuleMember` (and
        # the `New-Alias`/`CmdletBinding` markers), which the first
        # alternative already owns.
        "api": re.compile(r"\b(Export-ModuleMember|New-Alias|CmdletBinding)\b", re.I),
        # #2774: the ORPHAN-CENSUS EXEMPTION -- see the matching note in
        # shell.py. This rule captures the exported NAME (not the visibility
        # modifier the `api` rule matches), and `_is_orphan` discounts only that
        # capture's own span, so naming a function in an export statement stops
        # counting as a use. Leading `_` keeps it out of `coding_analysis`'s
        # rule loop and the counts schema, the same way `_scope_filters` does.
        "_visibility_export": re.compile(
            r"\bExport-ModuleMember[ \t]+-Function[ \t]+([" + ID_START + r"][" + ID_CONTINUE + r"]*)", re.I
        ),
        # 11. flux (State Mutation)
        # Mutation of state. Captures assignments, scoped variables, array indexing, and anchored increments.
        "state_mutation": re.compile(
            # PATH A: EXPLICIT CMDLET MUTATION
            r"\bSet-Variable\b|"
            # PATH B: STANDARD ASSIGNMENT (Variables, Scopes, Properties, and Arrays)
            # Safely captures $var, $global:var, $env:PATH, ${any name} and [Type]::Member.
            # `$null = ...` discards, and a line ending in `,` is a `param()` default.
            r"(?:\$(?!null\b)(?:(?:[a-zA-Z]+:)?[" + ID_START + r"][" + ID_CONTINUE + r"]*|\{[^}\n]{1,80}\})"
            r"|\[[\w.]{1,80}\]::\w{1,80})"
            # The Chain: Safely captures .Property OR ['Index'], clamped to {0,4} to prevent runaway depth
            r"""(?:\.(?:[""" + ID_START + r"][" + ID_CONTINUE + r"""]*|"[^"\n]{0,80}")|\[[^\]\n]{1,200}\]){0,4}"""
            # The Operator: Uses [ \t]* instead of \s* to prevent O(N^2) vertical newline bleeding
            r"[ \t]*(?:\+|-|\*|/|%)?=(?!=)(?![^\n]{0,300},[ \t]*(?:#[^\n]{0,200})?(?m:$))|"
            # A collection changed in place: `$list.Add($x)`, `[array]::Sort($a)`.
            r"(?:\$[\w:]{1,80}(?:\.\w{1,80}){0,4}\.|\[(?:System\.)?Array\]::)"
            r"(?:Add|AddRange|Insert|InsertRange|Remove|RemoveAt|RemoveAll|RemoveRange|Clear|Push|Pop"
            r"|Enqueue|Dequeue|Sort|Reverse|TryAdd|AddFirst|AddLast|RemoveFirst|RemoveLast"
            r"|Append|AppendLine|AppendFormat)[ \t]{0,8}\(|"  # #12170: a StringBuilder grows in place
            # PATH C: PRE-INCREMENT / PRE-DECREMENT
            # Anchored to a variable to prevent matching "C++" in strings
            r"(?:\+\+|--)[ \t]*\$(?:[a-zA-Z]+:)?[" + ID_START + r"][" + ID_CONTINUE + r"]*|"
            # PATH D: POST-INCREMENT / POST-DECREMENT
            # Includes property/array chaining before the increment (e.g. $arr[0]++)
            r"\$(?:[a-zA-Z]+:)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{1,200}\]){0,4}[ \t]*(?:\+\+|--)(?![\w-])",
            re.I,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out execution logic indicating dead features. Supports both `//` and `#` style comments.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a bare `function Verb-Noun` / `class Name`,
        # `return $x`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "function|class|if|foreach|while|return",
                marker=r"(?:#|<#)",
                extra=r"(?:(?<=function)|(?<=class))[ \t]+[\w-]+(?:[ \t]*:[ \t]*[\w.]+)?[ \t]*(?:#>)?[ \t]*(?m:$)"
                r"|(?<=return)[ \t]+(?:\$[\w:.]+|[\"'])[^\n]{0,400}(?m:$)",
            ),
            re.I,
        ),
        # doc: Structured Documentation. Get-Help comment-based documentation.
        "doc": re.compile(
            r"\.(?:SYNOPSIS|DESCRIPTION|PARAMETER|EXAMPLE|NOTES|LINK|INPUTS|OUTPUTS|ROLE)\b",
            re.I,
        ),
        # 14. test (Testing & Assertions)
        # Triggers indicating internal verification. MUST strictly anchor 'it', 'test', and 'toBe' with opening parentheses to prevent triggering on prose inside Pest/PHPUnit tests.
        "test": re.compile(
            r'\b(?:Mock|Assert-MockCalled|BeforeAll|AfterAll|BeforeEach|AfterEach|Should)\b|\b(?:Describe|Context|It)\s+[\'"]'
            r"|\bImport-Module[ \t]+(?:-Name[ \t]+)?['\"]?Pester\b|\bInvoke-Pester\b",  # #12170: the framework named
            re.I,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: Temporal Static. Jobs, Runspaces, and PS7 Parallel pipelines.
        # BUG FIX: `-Parallel` starts with `-` (non-word), so the
        # shared leading \b could only fire when a word char
        # immediately preceded the `-` -- never true for how this
        # ForEach-Object flag is actually written (preceded by
        # whitespace). PS7's parallel pipeline feature never matched.
        "concurrency": re.compile(
            r"\b(?:Start-Job|Wait-Job|Receive-Job|Start-ThreadJob|RunspaceFactory|PowerShell\.Create)\b|-Parallel\b"
            # #12170: a command or cmdlet run as a job, .NET tasks, threads and timers, an async pipeline start
            r"|(?<=[ \t])-AsJob\b|(?<=[^\s&>][ \t])&[ \t]*$"
            r"|\bTask(?:\]::Factory\.StartNew|\]::(?:Run|WaitAll|WaitAny|WhenAll|WhenAny|Delay))[ \t]*\("
            r"|\[powershell\]::Create[ \t]*\(|\.BeginInvoke[ \t]*\("
            r"|(?:\[(?:System\.)?|\bNew-Object[ \t]+(?:System\.)?)(?:Threading\.(?:Timer|Thread)|Timers\.Timer)(?:\]::new[ \t]*\(|(?!\w|\]|\.))",
            re.I | re.M,
        ),
        # ui_framework: UI / View Components. WinForms/WPF bridges (Includes TBL WWW rendering emulation triggers).
        "ui_framework": re.compile(
            r"\[System\.Windows\.(?:Forms|Controls|Markup)\]|New-Object\s+System\.Windows\.|Out-GridView|HtmlDocument|WebBrowser|SGML|WorldWideWeb",
            re.I,
        ),
        # closures: Closures / Anonymous Functions. ScriptBlocks (The foundation of PS closures).
        # BUG FIX (ReDoS): the unbounded `[^}]*` before the closing `}`,
        # combined with unanchored search, is O(n^2) on payloads with many
        # `{` and no matching `}` (each of the n starting positions scans
        # ~n chars before failing) -- confirmed via scaling measurements
        # (~4x slowdown per input-size doubling). Bounded quantifiers cap
        # the per-position scan cost, same fix shape as go/dart closures.
        # #8903: a scriptblock counts only where it is a VALUE (right of `=`, `|`, `(`, `,`, `&`,
        # `.`, a `-Param` name, or a cmdlet that takes one), never the body of `function f {`,
        # `if (...) {`, `else {` or a `@{` hashtable.
        "closures": re.compile(
            r"(?:[|=(,&.]|-[A-Za-z]\w{0,40}|(?<![\w$-])(?:ForEach-Object|Where-Object|Select-Object"
            r"|Sort-Object|Group-Object|Start-Job|Start-ThreadJob|Invoke-Command|ForEach|Where)|%|\?)"
            r"[ \t]{0,20}\{\s{0,20}(?:param\s{0,10}\([^)]{0,300}\))?[^}]{0,500}\}",
            re.I,
        ),
        # globals: Global / Shared State. Environment and global/script scope variables.
        "globals": re.compile(
            r"\$(?:global|env|script):["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\b(?:ErrorActionPreference|WarningPreference|ConfirmPreference)\b",
            re.I,
        ),
        # decorators: Decorators / Annotations. Cmdlet and Parameter attributes.
        "decorators": re.compile(
            r"\[(?:CmdletBinding|Parameter|Alias|OutputType|AllowNull|AllowEmptyString)\s*\([^)]*\)\]",
            re.I,
        ),
        # generics: Generics / Type Parameters. .NET generic type invocations.
        "generics": re.compile(r"\[[" + ID_START + r".]+(?:`\d+)?\[[^\]]*\]\]", re.I),
        # comprehensions: Iterators / Comprehensions. Pipeline filtering and projection.
        "comprehensions": re.compile(
            r"\|\s*(?:Where-Object|\?|Select-Object|select|ForEach-Object|%)[ \t]*\{",
            re.I,
        ),
        # scientific: Numerical / Compute Libraries. .NET Math primitives.
        "scientific": re.compile(
            # Ruling 2026-12-28 (#12170): Abs, Ceiling, Floor, Max, Min and Round are utilities, sites in no language.
            r"\[(?:System\.)?Math\]::(?:Acosh?|Asinh?|Atan[2h]?|Cosh?|Exp|Log(?:2|10)?|Pow|Sinh?|Sqrt|Cbrt|Tanh?|PI)\b"
            # #12170: random numbers, big, complex and matrix types, the MathNet library
            r"|\bGet-Random\b(?!-)|\[(?:System\.)?Random\]::new\b|\bNew-Object[ \t]+(?:System\.)?Random\b"
            r"|\[(?:(?:System\.)?Numerics\.(?!BitOperations\b)\w{1,40}|bigint|MathNet\.[\w.]{1,80})\]::|\busing[ \t]+namespace[ \t]+System\.Numerics\b",
            re.I,
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Reflection and on-the-fly C# compilation via Add-Type.
        "reflection_metaprogramming": re.compile(
            r"\b(Add-Type|System\.Reflection|System\.Management\.Automation\.Language|Invoke-Expression|iex)\b|&\s*\$["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            # #12170: member, variable, function and call-stack lookup at run time, and code built from text
            r"|(?<![\w$-])(?:Get-Member|Get-PSCallStack|Get-Variable)(?![\w-])|\bSet-Variable[ \t]+(?:-Name[ \t]+)?\$"
            r"|\bGet-Command\b[^\n|;]{0,120}[ \t]-(?:CommandType[ \t]+['\"]?(?:Function|Cmdlet|Alias|Filter)|Module|Syntax)\b"
            r"|\[(?:[\w.]{1,60}\.)?ScriptBlock\]::Create[ \t]*\(|\bActivator\]::CreateInstance[ \t]*\("
            r"|\.PSObject\.(?:Properties|Methods|Members)\b"
            r"|\.Get(?:Propert(?:y|ies)|Methods?|Fields?|Members?|Constructors?|CustomAttributes)[ \t]*\(",
            re.I,
        ),
        # import: Dependency Inclusions. Module and assembly loading.
        # BUG FIX: the dot-sourcing alternative (`. .\script.ps1`)
        # starts with `.` (non-word), so the shared leading \b could
        # only fire when a word char immediately preceded the `.` --
        # never true for how dot-sourcing is actually written (always
        # preceded by whitespace or a line start). This common
        # PowerShell module-loading idiom never matched at all.
        "import": re.compile(
            r"\b(?:Import-Module|using\s+module|using\s+namespace|using\s+assembly)\b|\.\s+[\w.\/\\]+\.ps1\b",
            re.I,
        ),
        # --- UPDATED LINE FOR THE ORCHESTRATOR ---
        # BUG FIX (epic #813/#834): the quoted-path branches used `['\"]?...['\"]?` -- an
        # OPTIONAL quote pair around a capture class that excludes `\s` regardless of whether
        # a quote is actually present. So a quoted path containing a space (e.g. the extremely
        # common Windows `'C:\Program Files\MyModule\MyModule.psd1'`) silently truncated at the
        # first space, losing everything after it. Replaced the single optional-quote capture
        # with three real alternatives per import form (single-quoted / double-quoted / bare):
        # a quoted capture now allows any character except its own quote (so spaces are fine),
        # while the bare (unquoted) form keeps the original space/semicolon exclusion, since an
        # unquoted PowerShell path genuinely cannot contain a space.
        # #11127: `using namespace` is left out: it names a .NET namespace, never a file, so a one-segment
        # one (`using namespace System`) must not bind a `System.ps1`. Likewise `using assembly <bare name>`;
        # an assembly path or dotted name is still recorded.
        "_dependency_capture": re.compile(
            # #10715: a load also follows `;` or an opening `{` on the same line (`if ($x) { . ./a.ps1 }`).
            # #10716: `. (Join-Path $PSScriptRoot 'x.ps1')` / `Import-Module (Join-Path $PSScriptRoot 'x.psm1')`: a
            # literal child of the script's own directory. Any other base is unknown and is left alone.
            r"(?:^|(?<=[;{]))[ \t]*(?:\.|(?:Import-Module|ipmo)" + _PS_IMPORT_PARAMETERS + r")"
            r"[ \t]*\([ \t]*Join-Path[ \t]+(?:-Path[ \t]+)?\$\{?PSScriptRoot\}?[ \t]+(?:-ChildPath[ \t]+)?"
            r"(?:'(?P<dir_sq>[^'\n$*?]+)'|\"(?P<dir_dq>[^\"\n$`*?]+)\""
            r"|(?P<dir_bare>[^\s'\"()$`*?;-][^\s'\"()$`*?;]*))[ \t]*\)"
            # #10715: `ipmo` and parameters before the module (`-Name`); a bare operand is never a parameter,
            # a parenthesised expression or a splat, and may be a `a, b` list.
            r"|(?:^|(?<=[;{]))[ \t]*(?:(?:Import-Module|ipmo)" + _PS_IMPORT_PARAMETERS + r"(?:[ \t\n]+|(?<=:))"
            r"|using[ \t\n]+(?:module|assembly"
            r"(?![ \t\n]+(?:'[\w-]+'|\"[\w-]+\"|[\w-]+(?=[\s;#]|$))))[ \t\n]+)"
            r"(?:'([^'\n]+)'|\"([^\"\n]+)\"|([^'\"\s;(@-][^'\"\s;,]*(?:,[ \t]*[^'\"\s;,(@-][^'\"\s;,]*)*))"
            r"|(?:^|(?<=[;{]))[ \t]*\.[ \t\n]+"
            r"(?:'([^'\n]+\.ps1)'|\"([^\"\n]+\.ps1)\"|([^'\"\s;]+\.ps1))",
            re.I | re.M,
        ),
        # ownership: Authorship indicators in comments or metadata.
        # #2882 contract: C2 `Copyright:` out; `<#` help blocks
        # #3641: `(?<![ \t])` -- the lazy name never ends in a blank (the shorter name already matched), so the
        # trailing-blank tail is tried once per blank run; `(?:(?:\*/|-->)[ \t]*)?` reads the blanks once. Linear.
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:#+|<#)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])(?<![^,;{(][ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*\.AUTHOR[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]", re.I),
        "ssr_boundaries": re.compile(
            r"\b(New-PodeServer|Add-PodeRoute|Write-PodeHtmlResponse|New-UDEndpoint|New-UDPage)\b",
            re.I,
        ),
        "events": re.compile(
            r"\bWait-Event\b"
            # #12170: raising an engine event; publishing to, or constructing the client of, a broker
            r"|(?<![\w$-])New-Event(?![\w-])|\.(?:GenerateEvent|BasicPublish(?:Async)?)[ \t]*\("
            r"|\b(?:ServiceBusClient|EventHubProducerClient|RabbitMQ\.Client\.ConnectionFactory)(?:\]::new[ \t]*\(|(?<=\w)(?=[ \t]*(?:\(|$)))",
            re.I,
        ),
        "dependency_injection": re.compile(
            r"\b(InversionOfControl|DependencyInjection|Register-Service|Get-Service|Resolve-Dependency)\b",
            re.I,
        ),
        "macros": None,  # PowerShell lacks a preprocessor
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # .NET's raw-handle types and the `Marshal` calls that go through an address. `[ref]` passes an argument by
        # reference and is no pointer (#11125).
        "pointers": re.compile(
            r"\[(?:System\.)?U?IntPtr(?:\[\])?\]"
            r"|\bMarshal\]::(?:Read\w*|Write\w*|PtrToString\w*|PtrToStructure|StructureToPtr|Copy)\b",
            re.I,
        ),
        "memory_alloc": re.compile(
            r"\[System\.Runtime\.InteropServices\.Marshal\]::(?:AllocHGlobal|AllocCoTaskMem)",
            re.I,
        ),
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: Professional observers. Structured pipeline logging.
        "telemetry": re.compile(
            # Ruling 2026-12-27 (#12170): Write-Verbose / -Debug / -Information / -Warning write to a diagnostic stream,
            # which is debug_prints' alone.
            r"\b(?:Start-Transcript|Write-Log|Write-EventLog|New-WinEvent)\b"
            # #12170: the .NET forms of the c# rulings: ILogger, System.Diagnostics, Serilog
            r"|\$\w{0,40}log(?:ger)?\.Log(?:Trace|Debug|Information|Warning|Error|Critical)?[ \t]*\("
            r"|\bDiagnostics\.Trace\]::Trace(?:Information|Warning|Error)[ \t]*\("
            r"|\.(?:StartActivity|SetTag|AddEvent)[ \t]*\(|\$\w{0,40}(?:histogram|counter|gauge)\.(?:Record|Add)[ \t]*\("
            r"|\[Serilog\.Log\]::(?:Verbose|Debug|Information|Warning|Error|Fatal)[ \t]*\(",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        # #12170: every diagnostic stream (ruling 2026-12-27), the .NET console and the host itself.
        "debug_prints": re.compile(
            r"\b(Write-Host|echo)\b|(?<![\w$-])(?:Write-(?:Verbose|Debug|Information|Warning|Error)|Out-Host|Trace-Command)(?![\w-])"
            r"|\[(?:System\.)?Console\]::(?:(?:Error|Out)\.)?Write(?:Line)?[ \t]*\(",
            re.I,
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # Forceful type coercion. PHP has a strict, built-in casting syntax which prevents false positives naturally.
        "explicit_casts": re.compile(
            r"\[(?:int|long|string|char|byte|bool|double|float|decimal|array|hashtable)\]\s*[\$\(]"
            # #12203: the other .NET type accelerators, and array types, cast a value, literal or hashtable the same way.
            # Before a variable they also declare a parameter, so there an expression or an assignment must surround them.
            r"|" + _PS_CAST_TYPE + r"[ \t]*(?:[(\"'@]|\$(?=[\w:]{1,80}[ \t]*=(?!=)))"
            r"|(?:(?<=[=|+])|(?<=[=|+] )|(?<=return ))" + _PS_CAST_TYPE + r"[ \t]*\$(?![\w:]{1,80}[ \t]*=(?!=))"
            # #12203: the `-as` operator, and the conversion calls: Parse, [Convert], [BitConverter], and no-argument To...().
            r"|(?<![\w-])-as[ \t]+\[|\]::(?:Try)?Parse(?:Exact)?[ \t]*\("
            r"|\b(?:Bit)?Convert(?:er)?\]::(?:To\w{1,30}|FromBase64\w{0,20}|ChangeType|GetBytes)[ \t]*\("
            r"|\.To(?:String|CharArray|Array|List)[ \t]*\([ \t]*\)"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|Encoding\]::\w{1,20}(?:\([^()\n]{0,60}\))?\.Get(?:Bytes|String|Chars)[ \t]*\(|(?:enc|encoding|utf8|utf8NoBom|ascii)\)?\.Get(?:Bytes|String|Chars)[ \t]*\("
            r"|Encoding(?:\([^()\n]{0,40}\))?\)\.Get(?:Bytes|String|Chars)[ \t]*\(|\[byte\[\]\][ \t]*\[char\[\]\]|\[char\[\]\][ \t]*\[byte\[\]\]",
            re.I,
        ),
        # 41. panics_and_aborts (Error Exits: throw/Exit/-ErrorAction Stop)
        "panics_and_aborts": re.compile(
            # ruling 2026-12-29 (#12170): a script's plain `exit` is high_risk_execution's alone, as in shell
            r"\bthrow\b|-ErrorAction\s+Stop"
            r"|\.ThrowTerminatingError[ \t]*\(|\bEnvironment\]::(?:FailFast|Exit)[ \t]*\(",  # #12170
            re.I,
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #12170: .NET's timed waits (only with a time limit) and its timer (ruling 2026-12-11: also concurrency's)
        "thread_sleeps": re.compile(
            r"\b(Start-Sleep|sleep)\b|\bTask\]::Delay[ \t]*\(|\.Wait(?:One)?[ \t]*\([ \t]*(?:\d|\$\w{0,40}(?:ms|sec|seconds|timeout|delay|interval)\w{0,20}\b)"
            r"|\bMonitor\]::Wait[ \t]*\([^(),\n]{1,80},"
            r"|\bWait-(?:Event|Job|Process)\b[^\n;|]{0,160}[ \t]-Timeout\b"
            r"|(?:\[(?:System\.)?|\bNew-Object[ \t]+(?:System\.)?)(?:Threading\.Timer|Timers\.Timer)(?:\]::new[ \t]*\(|(?!\w|\]|\.))",
            re.I,
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # Low-level byte manipulation. CRITICAL: Removed the pipe '|' (PHP 8 Union Types), ampersand '&' (Pass-by-reference `&$var`), and used lookarounds for `<<` to prevent triggering on Heredocs (`<<<EOF`).
        "bitwise_ops": re.compile(r"-(?:band|bor|bxor|bnot|shl|shr)\b", re.I),
        # sync_locks: Barricades. Coordinated threading logic.
        "sync_locks": re.compile(
            # #12202: .NET monitor, mutex, semaphore, reader-writer lock, event / barrier and interlocked calls. A type name or `::new` creates, no
            # site; the plain `Wait` / `Release` / `Set` / `Enter` / `Exit` count by the receiver's name.
            r"\b(?:Monitor\]::(?:Enter|Exit|TryEnter|Wait|Pulse|PulseAll)|Interlocked\]::(?:Increment|Decrement|Add|Exchange|CompareExchange|Read|And|Or)"
            r"|Volatile\]::(?:Read|Write)|Thread\]::(?:VolatileRead|VolatileWrite|MemoryBarrier)|WaitHandle\]::(?:WaitAll|WaitAny|SignalAndWait)"
            r"|Lock-Object)\b"
            r"|\.(?:WaitOne|ReleaseMutex|SignalAndWait|(?:Try)?Enter(?:Upgradeable)?(?:Read|Write)Lock|Exit(?:Upgradeable)?(?:Read|Write)Lock)[ \t]*\("
            r"|\$[\w:]{0,40}?(?:sem|lock|mutex|gate|barrier|countdown)\w{0,40}\.(?:Wait|WaitAsync|Release|Enter|TryEnter|Exit|Signal)[ \t]*\("
            r"|\$[\w:]{0,40}?(?:event|signal)\w{0,40}\.(?:Set|Reset|Wait)[ \t]*\(",
            re.I,
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"(?<![\w$.:-])(?:New-Variable|Set-Variable|nv|sv)(?![\w-])[^;\n]{0,200}?"  # `nv` / `sv` are the aliases
            r"-op(?:t(?:i(?:on?)?)?)?(?:[ \t]+|:)"  # an unambiguous prefix of `-Option`
            r"(?:['\"]?[A-Za-z]{1,20}['\"]?[ \t]{0,4},[ \t]{0,4}){0,4}['\"]?(?:Constant|ReadOnly)\b",
            re.I,
        ),  # #2772 C3: bare `readonly` matched string prose; the -Option Constant/ReadOnly act is the lock
        # 46. cleanup (Resource Cleanup / Teardown) Resource release.
        "cleanup": re.compile(
            r"\b(dispose|Remove-Variable|Remove-Item|Remove-Module|Stop-Transcript)\b"
            # #12170: a handle's Close, the teardown region, sessions, drives, jobs and subscriptions, a forced collection
            r"|\.Close[ \t]*\(|\bfinally\b\s{0,40}\{|\[(?:System\.)?GC\]::Collect[ \t]*\("
            r"|(?<![\w$-])(?:Remove-(?:PSSession|CimSession|PSDrive|Job|Event)|Unregister-Event)(?![\w-])",
            re.I,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # #2766: anchored to declaration shapes -- the bare words matched string
        # literals ('Private') and prose. `hidden` is the class-member modifier;
        # private: is the scope qualifier on variables and function names.
        "encapsulation": re.compile(r"^[ \t]*hidden[ \t]+|\$private:|\b(?:function|filter)[ \t]+private:", re.I | re.M),
        # 48. listeners (Event Listeners / Observers)
        # #12201: an event subscription, a .NET event accessor or AddHandler, a signal / cancellation / key handler.
        # `on_` and `Connect-` were names and client connections.
        "listeners": re.compile(
            r"(?<![\w$-])(?:Register-(?:Object|Engine|Wmi|CimIndication)Event|Set-PSReadLineKeyHandler)(?![\w-])"
            r"|(?:\.|::)add_\w{1,60}[ \t]*[({]|\.AddHandler[ \t]*\("
            r"|\bPosixSignalRegistration\]::Create[ \t]*\(|(?:\.Token|\$\w{0,40}(?:Token|ct))\.Register[ \t]*\(",
            re.I,
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs) Safety Theater.
        "test_skip": re.compile(r"\b(pending|skip|Ignore)\b", re.I),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (PowerShell Specifics) ---
        # auth_middleware (#3004): the credential prompt, elevation via
        # `-Verb RunAs`, and the WindowsPrincipal role query.
        "auth_middleware": re.compile(
            r"\bGet-Credential\b"
            r"|-Verb[ \t]+RunAs\b"
            r"|\[Security\.Principal\.WindowsPrincipal\]"
            r"|\.IsInRole\(",
            re.I,
        ),
        "serialization_parsing": re.compile(
            r"(?i)\b(ConvertFrom-Json|ConvertTo-Json|Import-Clixml|ConvertFrom-Csv|Import-Csv)\b"
        ),
        # BUG FIX: `-match`/`-replace`/`-split` all start with `-`
        # (non-word), so the shared leading \b could only fire when a
        # word char immediately preceded the `-` -- never true for how
        # these operators are actually written (always preceded by
        # whitespace, after the left-hand operand). PowerShell's THREE
        # most common native regex operators never matched at all.
        # Same shape on `[regex]::` (leading `\b` before `[`, a
        # non-word char, requires a preceding word char that's never
        # actually there -- always whitespace, `=`, or line start) --
        # dropped since `[` is already self-delimiting.
        "regex_execution": re.compile(
            r"(?i)-match\b|-replace\b|-split\b|\bSelect-String\b|\[regex\]::(?:Match|Replace|Matches)\b"
        ),
        "time_date_logic": re.compile(r"(?i)\b(Get-Date|New-TimeSpan|Start-Sleep|Measure-Command)\b"),
        "ipc_rpc_bridges": re.compile(
            r"(?i)\b(Invoke-Command|Invoke-RestMethod|Invoke-WebRequest|Start-Process|Start-Job|Enter-PSSession)\b"
        ),
        # system_config_mutation (#12598): service definitions, registry writes (the cmdlets only when the line names a
        # registry path), `reg` / `sc.exe` / `netsh` / `setx` writes, firewall rules and machine or user environment
        # variables. Not counted: a registry path held in a variable or piped in. `sc` alone is Set-Content.
        "system_config_mutation": re.compile(
            r"(?i)(?<![\w$.-])(?<!function )(?:(?:New|Set|Remove)-Service"
            r"|(?:New|Set|Remove|Enable|Disable)-NetFirewallRule"
            r"|(?:Set|New|Remove|Clear|Rename)-Item(?:Property)?(?=[^\n;|]{0,300}?(?:\bHK(?:LM|CU|CR|U|CC):|\bRegistry::|\bHKEY_))"
            r"|reg(?:\.exe)?[ \t]+(?:add|delete|import|copy|restore|load|unload)"
            r"|sc\.exe(?:[ \t]+\\\\[\w.$-]{1,80})?[ \t]+(?:create|config|delete|failure|description|sdset)"
            r"|netsh(?:\.exe)?(?=[ \t][^\n;|]{0,200}?[ \t](?:set|add|delete|reset)\b)"
            r"|setx(?:\.exe)?(?=[ \t]))(?![\w-])"
            r"|\[(?:System\.)?Environment\]::SetEnvironmentVariable\((?=[^\n]{0,200}?(?:\bMachine\b|\bUser\b))"
            r"|\[(?:Microsoft\.Win32\.)?Registry\]::SetValue\("
        ),
    },
}
