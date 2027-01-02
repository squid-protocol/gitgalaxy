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

from .._shared_patterns import CALLS_OUT_C_STYLE, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement
from .._tree_and_bytes import ARGS

# MATLAB separator between `import` and/or space-separated import arguments, with optional `...` line continuations.
# Disjoint leading characters (`[ \t]` vs `.`) keep scaling strictly linear on long whitespace/token runs.
_ML_IMPORT_SEP = r"(?:[ \t]+(?:\.\.\.[^\n]*\r?\n[ \t]*){0,10}|(?:\.\.\.[^\n]*\r?\n[ \t]*){1,10})"
_ML_IMPORT_ARG = r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*){0,20}(?:\.\*)?"


def _separate_matlab_concat_elements(text: str) -> str:
    """`_calls_out_rewrite`: inside `[...]` / `{...}` horizontal concatenation, whitespace between an
    identifier and `(` (`[a (b+c)]`) separates two elements (`[a, (b+c)]`), never calls `a(...)`."""
    if "[" not in text and "{" not in text:
        return text
    out = list(text)
    delims: list[str] = []
    n = len(out)
    i = 0
    while i < n:
        ch = out[i]
        if ch in "([{":
            if ch == "(" and delims and delims[-1] in "[{" and i > 0 and out[i - 1] in " \t":
                j = i - 1
                while j > 0 and out[j - 1] in " \t":
                    j -= 1
                if j > 0 and (out[j - 1].isalnum() or out[j - 1] == "_"):
                    out[i - 1] = ","
            delims.append(ch)
        elif ch == ")" and delims:
            if delims[-1] == "(":
                delims.pop()
        elif ch == "]" and delims:
            while delims and delims[-1] == "(":
                delims.pop()
            if delims and delims[-1] == "[":
                delims.pop()
        elif ch == "}" and delims:
            while delims and delims[-1] == "(":
                delims.pop()
            if delims and delims[-1] == "{":
                delims.pop()
        i += 1
    return "".join(out)


# #12170, scientific judged by function (ruling 2026-12-28): elementary and special functions, linear algebra, statistics,
# random numbers, transforms, interpolation, solvers, grids, GPU arrays and plots. Not abs, round, floor, min, max, sum.
_ML_SCIENTIFIC_CALLS = (
    r"sqrt|nthroot|realsqrt|hypot|exp|expm1|expm|log|log2|log10|log1p|logm|sqrtm"
    r"|a?(?:sin|cos|tan|sec|csc|cot)[hd]?|atan2d?|gamma|gammaln|erf|erfc|erfinv|bessel[jyikh]|legendre"
    r"|lu|qr|chol|schur|pinv|norm|kron|eigs|svds|null|orth|linsolve|lsqnonneg|mldivide|mtimes"
    r"|mean|median|std|var|cov|corrcoef|histcounts|rand|randn|randi|randperm|normrnd|rng"
    r"|fft2|fftn|ifft2|ifftn|fftshift|conv|conv2|deconv|filter|filtfilt|butter|pwelch|spectrogram"
    r"|interp[123n]|polyval|roots|spline|pchip|trapz|cumtrapz|quad|quadgk|integral[23]|gradient"
    r"|ode23s?|ode113|fzero|fsolve|fminsearch|fminunc|fmincon|fminbnd|linprog|quadprog|lsqcurvefit|lsqnonlin"
    r"|linspace|logspace|meshgrid|ndgrid|vpa|sym|vpasolve|gpuArray"
    r"|plot|plot3|scatter3?|surfc?|mesh|contourf?|semilog[xy]|loglog|histogram|errorbar|quiver|imagesc|polarplot"
)
# `start(t)` of a timer object, told by the constructor or a variable named for it.
_ML_TIMER_START = r"|(?<![.\w@])start[ \t]*\([ \t]*(?:\w{0,40}[tT]imer\w{0,40}|tmr)\b"
# The assertion verbs matlab.unittest puts on a test case, after `verify`, `assert` or `fatalAssert`.
_ML_QUALIFICATIONS = (
    r"(?:Equal|NotEqual|True|False|Empty|NotEmpty|Error|ErrorFree|Warning|WarningFree|Fail|That|Size|Length|NumElements"
    r"|GreaterThan|GreaterThanOrEqual|LessThan|LessThanOrEqual|InstanceOf|Class|SameHandle|NotSameHandle|Substring"
    r"|Matches|ReturnsTrue|NumArgumentsOut|Called|NotCalled|Accessed|Set)"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "MATLAB R2024b",
        "last_updated": "2026-02-27",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard scripts, functions, and modern Live Scripts (.mlx).
    "extensions": [".m", ".mlx"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: MATLAB and Octave rely strictly on extensions for execution.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Critical for resolving the massive .m collision with Objective-C. Binary workspace and figure files act as absolute anchors.
    "discriminators": [".m", ".mat", ".fig", ".mlx", "project.prj"],
    # #377: this is exactly the "massive .m collision with Objective-C" the
    # comment above already calls out -- heavy presence of Objective-C's OWN
    # ecosystem anchors (its own "discriminators", below) elsewhere in the
    # repo is direct evidence AGAINST an ambiguous .m file being MATLAB.
    "disqualifiers": [".mm", "project.pbxproj", ".storyboard", ".xib", ".xcworkspace", "Podfile", "Cartfile"],
    # Instantly claims any .m file that uses MATLAB's unique comment character (%)
    # or the MATLAB function declaration syntax. Defeats Objective-C gravity theft.
    # Instantly claims any .m file via a definitive MATLAB section break (%%)
    # or properly formatted comment. (Removed 'function' to prevent stealing extensionless shell scripts).
    "internal_discriminator": re.compile(r"^[ \t]*(?:%[ \t]+|%%)", re.M),
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for GNU Octave or headless MATLAB CLI scripts.
    "shebangs": ["octave", "matlab"],
    # UPGRADED: Maps to Family 8 (Singular/Unique)
    # Rationale: (CORRECTION) Uses '%' for lines and '%{ %}' for blocks. Mapping this to
    # hybrid_dash would cause the engine to look for '--', missing the math entirely.
    "lexical_family": "line_exclusive",
    # Prism's `line_exclusive` `%` stripper erases `%{` and `%}` lines individually, leaving block-comment bodies behind.
    # Read raw source for import extraction and mask `%{ ... %}`, `%` comments, and string literals in `extract_raw_imports`.
    "import_capture_raw": True,
    "import_whitespace_separated": True,
    "imports_follow_matlab_packages": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        "_calls_out_rewrite": _separate_matlab_concat_elements,
        "_calls_out_ignore": frozenset(
            {
                "error",
                "elseif",
                "parfor",
                "case",
                "spmd",
                "arguments",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: MATLAB control flow. EXCLUDES 'error' and 'rethrow' (Error Exits).
        "branch": re.compile(r"\b(?:if|elseif|else|switch|case|otherwise|for|parfor|while)\b|~="),
        "short_circuit": re.compile(r"&&|\|\|"),
        # args: Captures standard function inputs and return signatures `function [out1, out2] = myFun(in1, in2)`.
        # CRITICAL GUARDRAIL: Safely bounds `\([^)]*\)` and `\[[^\]]*\]`.
        # #1209: the trailing input-parameter parens wrapped in its own
        # capture group (was only reachable via group(0), the whole
        # match including the "function [outputs] = name" prefix) so
        # detector.py's counter isolates just the real INPUT arg list --
        # the whole-match fallback both overcounted zero/one-arg
        # signatures by +1 like every other language (#1199) AND, worse,
        # mixed the output-list `[out1, out2]` in as if it were part of
        # the input signature. Name group added too, purely so existing
        # extraction tests keep passing.
        "args": re.compile(
            r"\bfunction(?:[ \t\n]|\.\.\.[^\n]*\n)+(?:\[[^\]]*\](?:[ \t\n]|\.\.\.[^\n]*\n)*=(?:[ \t\n]|\.\.\.[^\n]*\n)*|[a-zA-Z_]\w*(?:[ \t\n]|\.\.\.[^\n]*\n)*=(?:[ \t\n]|\.\.\.[^\n]*\n)*)?([a-zA-Z_]\w*)(?:[ \t\n]|\.\.\.[^\n]*\n)*(\([^)]*\))|@(?:[ \t\n]|\.\.\.[^\n]*\n)*(\([^)]*\))"
        ),
        # structural_boundaries (Structural Keywords): classdef/properties/methods/return/end and the like.
        # CRITICAL GUARDRAIL: Access modifiers (private, protected) explicitly omitted.
        "structural_boundaries": re.compile(
            r"\b(?:classdef|properties|methods|events|enumeration|return|global|persistent|continue|break|end)\b"
        ),
        # func_start: Anchors logic blocks. Exactly anchors executable blocks.
        # Negative lookahead explicitly prevents control flow or OOP structures from generating false positive logic anchors.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL OUTPUT ARRAY SHIELD (MATLAB) ]
            # MATLAB functions define their return types *before* the function name
            # (e.g., `function [out1, out2] = myFunc()`). Developers will frequently
            # wrap these output arrays across multiple vertical lines.
            # FIX: Exchanged horizontal `[ \t]*` constraints with `[ \t\n]*` inside
            # the optional `(?:\[[^\]]*\]...)?` output array matcher, allowing the
            # regex to crawl down to the assignment operator `=` and map the name.
            # =====================================================================
            r"^[ \t]*(?!(?:if|for|while|switch|catch|classdef)\b)function(?:[ \t\n]|\.\.\.[^\n]*\n)+(?:\[[^\]]*\](?:[ \t\n]|\.\.\.[^\n]*\n)*=(?:[ \t\n]|\.\.\.[^\n]*\n)*|[a-zA-Z_]\w*(?:[ \t\n]|\.\.\.[^\n]*\n)*=(?:[ \t\n]|\.\.\.[^\n]*\n)*)?([a-zA-Z_]\w*)(?=(?:[ \t\n]|\.\.\.[^\n]*\n)*(?:\(|%|;|$))",
            re.M,
        ),
        # class_start: Defines an object-oriented boundary.
        # Safely steps over optional class attributes like `classdef (ConstructOnLoad) MyClass`
        "class_start": re.compile(
            r"^[ \t]*classdef(?:(?:[ \t\n]|\.\.\.[^\n]*\n)*\([^)]*\))?(?:[ \t\n]|\.\.\.[^\n]*\n)+([a-zA-Z_]\w*)(?=(?:[ \t\n]|\.\.\.[^\n]*\n)*(?:<|%|;|$))",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # safety (Defensive Checks: assert/try/guards): modern argument validation (`arguments` block), and type/shape checks.
        "safety": re.compile(
            r"\b(?:try|catch|narginchk|nargoutchk|validateattributes|validatestring|mustBe[A-Za-z_]\w*|assert|isa|isempty|isnumeric|ischar|isstruct|isfield|iscell|islogical|arguments)\b"
            # #12170: a default for missing values, a file's error status, a warning promoted to an error.
            r"|(?<![.\w])(?:fillmissing|ferror)[ \t]*\(|\bwarning[ \t]*\([ \t]*['\"]error['\"]"
        ),
        # safety_bypasses (Unsafe Constructs: dynamic eval, caller-workspace writes, warnings off)
        # #12170: `typecast` reinterprets bits (ruling 2026-12-28), a `catch` with an empty body swallows the error, and
        # `coder.extrinsic` keeps a call out of the code generator's checks.
        "safety_bypasses": re.compile(
            r"\b(?:eval|evalin|assignin|evalc)\b|\bwarning[ \t]*\([ \t]*['\"]off['\"]|\bwarning[ \t]+off\b"
            r"|(?<![.\w])typecast[ \t]*\(|\bcoder\.extrinsic[ \t]*\("
            r"|\bcatch\b(?:[ \t]+[A-Za-z_]\w{0,62})?[ \t]*[;,]?[ \t\n]{0,200}\bend\b"
        ),
        # danger: Destructive workspace actions and OS bypasses.
        # CRITICAL GUARDRAIL: Raw terminal prints (`disp`) strictly routed to print_hits.
        # #2878 contract C5: `clear all`/`clc` reset the workspace (cleanup's, batch4 dual retired).
        "high_risk_execution": re.compile(
            # #12170: a handle (`runner = @system`) invokes nothing (contract C2). Loading a native library, running Python
            # text and running a script file by name are families (b) and (c).
            r"(?<!@)\b(?:system|dos|unix|exit|quit|keyboard)\b|^[ \t]*![ \t]*[a-zA-Z_]"
            r"|(?<![.\w@])(?:loadlibrary|pyrun|pyrunfile)[ \t]*\("
            r"|(?<![.\w@])run[ \t]*\([ \t]*(?:['\"]|\w{0,40}(?:script|file|path)\w{0,40}[ \t]*[,)])"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![.\w@])rmdir[ \t]*\(" + ARGS + r",[ \t]*['\"]s['\"]|^[ \t]*rmdir[ \t]+[^\s(=,;]{1,120}[ \t]+s\b",
            re.M | re.I,
        ),
        # io: Interactions with disk, hardware, or web.
        "io": re.compile(
            r"\b(?:load|save|fopen|fread|fwrite|fscanf|webread|webwrite|urlread|urlwrite|readtable|writetable|readmatrix|writematrix|serialport|imread|imwrite|audioread)\b"
            # #12170: standard input, directory listings, mapped files, databases and the rest of the file readers and
            # writers; `fprintf(fid, ..)` writes a file (ruling 2026-12-27), told by the handle's name.
            r"|(?<![.\w@])(?:input|dir|memmapfile|sqlread|sqlwrite|fgetl|fgets|textscan|textread|fileread|importdata"
            r"|dlmread|dlmwrite|csvread|csvwrite|xlsread|xlswrite|readcell|writecell|readlines|writelines|readstruct"
            r"|writestruct|readtimetable|writetimetable|parquetread|parquetwrite|h5read|h5write|ncread|ncwrite|websave"
            r"|audiowrite|copyfile|movefile|mkdir)[ \t]*\("
            r"|(?<![.\w])fprintf[ \t]*\([ \t]*(?:\w{0,30}(?:fid|Fid|FID|[Ff]ile|fout)\w{0,30}|fp|fh)[ \t]*,"
        ),
        # api: Public APIs. We track explicit Methods blocks that don't declare private access.
        # BUG FIX 1: the bare `methods` literal had no trailing boundary at all
        # (not even `\b`), so it matched as a false-positive prefix of any
        # identifier merely starting with "methods" (e.g. `methodsList = ...`).
        # Added `\b` right after the literal -- "methods" is all word chars, so
        # a plain `\b` is correct here (not the Rule 9 shared-group trap).
        # BUG FIX 2 (Rule 1, Semantic Intent): the Access=public check was an
        # optional *positive* group instead of a *negative* exclusion, so it
        # never actually gated anything -- `methods (Access = private)` and
        # `methods (Access = protected)` both still matched via the bare
        # `methods\b` alone, directly contradicting this rule's own documented
        # purpose ("don't declare private access"). Replaced with a negative
        # lookahead that excludes an explicit private/protected declaration
        # anywhere in a (possibly multi-attribute) attribute list, while still
        # matching bare `methods` (implicitly public by MATLAB default) and
        # explicit `Access = public`. Bounded to 200 chars per Rule 5.
        # BUG FIX #2730 (api contract): a MATLAB *function file* has no
        # visibility syntax at all -- the function it declares is callable by
        # name from anywhere on the path -- so a corpus of function files
        # measured 0 against a rule that could only see a `classdef` methods
        # block. Added the column-0 `function` declaration as MATLAB's
        # file-level surface (the documented fallback family, see
        # docs/api_rule_contract.md). Column 0 deliberately: a `function`
        # inside a `classdef` is indented under its `methods` block and is
        # already counted by the alternative above, so the two cannot
        # double-count the same declaration.
        "api": re.compile(
            r"^[ \t]*methods\b(?![ \t]*\([^)]{0,200}\bAccess[ \t]*=[ \t]*(?:private|protected)\b)|"
            r"^function\b",
            re.M | re.I,
        ),
        # flux: Mutation of state via assignment.
        # Safely clamped with `[ \t]*=[ \t]*` to avoid newline spirals. Bounded nested fields `{0,5}`.
        # BUG FIX (Rule 11, nested-delimiter coverage): the flat `[^)]*`/`[^}]*`
        # classes broke on one level of nested indexing, e.g. `data(idx(1)) = v;`
        # -- a common, realistic MATLAB pattern (indexing by another array/
        # function's result). The truncated inner match left a stray closing
        # bracket unconsumed, which then broke the required trailing `=`, so
        # the WHOLE assignment went undetected (a true false negative, unlike
        # a bare boolean-only rule where truncation still finds *a* match).
        # Widened each segment to tolerate one level of self-nesting, same
        # non-overlapping-alternatives shape the doc's Rule 11 example uses.
        "state_mutation": re.compile(
            r"^[ \t]*[a-zA-Z_]\w*"
            r"(?:\((?:[^()]|\([^()]*\))*\)|\{(?:[^{}]|\{[^{}]*\})*\}|\.[a-zA-Z_]\w*){0,5}"
            # #2765 contract: `clear`/`clearvars` release state and are the `cleanup`
            # rule's tokens (count contract corollary 4); the write is the assignment.
            r"[ \t]*=[ \t]*[^=]"
            # #12170: a handle's property or application data set in place, and an entry removed from a containers.Map
            # (cleanup contract C5b).
            r"|^[ \t]*(?:set|setappdata|remove)[ \t]*\([ \t]*[A-Za-z_]"
            # #11125: a multi-output assignment (`[m, i] = max(x)`, `[~, ~] = f()`), over `...` continuation lines too.
            r"|^[ \t]*\[(?:[^\[\]\n.]|\.(?!\.\.)|\.\.\.[^\n]{0,80}\n){1,200}\][ \t]*=(?!=)",
            re.M,
        ),
        # #2654: MATLAB has no `return <value>` statement -- a function result
        # IS an assignment to a variable named in the `function [out] = f(...)`
        # signature. So the rule above charged every language-crucible and
        # rosetta function one state_mutation just for RETURNING, the one
        # language in the registry that pays for it (c/go/java's `return env;`
        # costs nothing for the identical statement). The discriminator is not
        # anything on the assignment's own line -- it is whether the enclosing
        # function ever READS the variable back. `out = env;` in a body that
        # never mentions `out` again is the return channel; runica.m's
        # `weights = startweights;` in a body that reads `weights` throughout
        # is genuine working state and still counts, as does any indexed or
        # self-referential write (`out(i) = x`, `out = out + i`). See
        # `_matlab_return_channel_offsets` in detector.py. Measured: the
        # rosetta corpus drops 15 of 19 hits (all four files' `out = <arg>;`
        # returns), eeglab drops 15 of 1321 (1.1%) and every one of those is a
        # terminal `com = ''` / `varargout = {...}` / `h = uimenu(...)` binding.
        "_scope_filters": {"state_mutation": "matlab_return_channel"},
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: a statement's shape (`;`, `(...)`, an assignment, a bare `function name`, `classdef Name < base`,
        # `if a > b`, `while true`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "if|for|while|function|classdef",
                marker=r"^[ \t]*%",
                extra=r"(?<=function)[ \t]+[\w.]+[ \t]*(?m:$)"
                r"|(?<=classdef)[ \t]+\w+(?:[ \t]*<[ \t]*[\w.& ]{1,100})?[ \t]*(?m:$)"
                r"|(?<=if)[ \t]+[\w.]+[ \t]*(?:[<>~=]=?)[ \t]*[\w.]+[ \t]*(?m:$)"
                r"|(?<=while)[ \t]+(?:true|1)[ \t]*(?m:$)",
            ),
            re.M,
        ),
        # doc: Standard MATLAB Help text (`%%` sections) or typed annotations.
        "doc": re.compile(
            r"^[ \t]*%[ \t]*@(?:param|return|author)|^[ \t]*%%[ \t]*[A-Z][A-Z0-9_]*",
            re.M,
        ),
        # test: MATLAB unit testing framework keywords.
        "test": re.compile(
            r"\b(?:matlab\.unittest|TestCase)\b|\b(?:verify|assert|fatalAssert)" + _ML_QUALIFICATIONS + r"\b"
            # #12170: function-based suites, a class's test and fixture blocks, added teardowns and mocks.
            r"|\b(?:functiontests|runtests|addTeardown|createMock)[ \t]*\("
            r"|^[ \t]*methods[ \t]*\([^()\n]{0,80}\bTest(?:(?:Class|Method|Suite)(?:Setup|Teardown))?\b[^()\n]{0,80}\)",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: Parallel Computing Toolbox (parallel loops and batch jobs).
        "concurrency": re.compile(
            r"\b(?:parfor|parfeval|spmd|batch|createJob|createTask|BackgroundPool|parpool|fetchOutputs)\b"
            # #12170: the other future calls, starting a timer (thread_sleeps' too, ruling 2026-12-11), waiting on a job.
            r"|(?<![.\w@])(?:parfevalOnAll|fetchNext|afterEach|afterAll|startat)[ \t]*\("
            + _ML_TIMER_START
            + r"|(?<![.\w@])wait[ \t]*\("
        ),
        # ui_framework: MATLAB UI Figures and App Designer interfaces.
        "ui_framework": re.compile(
            r"\b(?:uifigure|uicontrol|uiaxes|uilabel|uibutton|appdesigner|guide|drawnow|msgbox|errordlg|warndlg|figure|plot|scatter|surf)\b"
        ),
        # closures: Anonymous functions (MATLAB's lambdas).
        "closures": re.compile(r"@[ \t]*\([^)]*\)"),
        # globals: Globals and persistent memory retaining state across calls.
        "globals": re.compile(r"\b(?:global|persistent|setenv|getenv)\b"),
        # decorators: MATLAB Property/Method attribute blocks (e.g., `methods (Access = private)`).
        # Safely bounded with `\([^)]*\)` to avoid ReDoS.
        "decorators": re.compile(r"^[ \t]*(?:properties|methods|events)[ \t]*\([^)]*\)", re.M),
        # generics: MATLAB is dynamically typed. Generics do not exist natively.
        "generics": None,
        # comprehensions: MATLAB array mapping functions (the closest equivalent to list comprehensions).
        "comprehensions": re.compile(r"\b(?:arrayfun|cellfun|structfun|rowfun|varfun)\b"),
        # scientific: The core of MATLAB. High-density built-in numerical solvers and DSP operations.
        "scientific": re.compile(
            r"\b(?:fft|ifft|svd|eig|inv|det|polyfit|ode45|ode15s|integral|cross|dot)\b|\.\*|\./|\.\^"
            r"|(?<![.\w@])(?:" + _ML_SCIENTIFIC_CALLS + r")[ \t]*\("
        ),
        # reflection_metaprogramming (Metaprogramming: feval), implicit expansion (bsxfun), and reflection.
        "reflection_metaprogramming": re.compile(
            r"\b(?:feval|bsxfun|cell2mat|mat2cell|num2cell|struct2cell|str2func|func2str|metaclass)\b|\?[a-zA-Z_]\w*"
            # #12170: field and method introspection, and a member named at run time (`s.(name)`). `import meta.class`
            # is import's.
            r"|(?<!import )\bmeta\.class\b|(?<![.\w])(?:fieldnames|ismethod|isprop|findprop|getfield|setfield)[ \t]*\("
            r"|(?<=[\w)}])\.\([ \t]*[A-Za-z_\['\"]"
        ),
        # import: Namespace/Class loading.
        "import": re.compile(r"^[ \t]*import[ \t]+[a-zA-Z0-9_.*]+", re.M),
        "_dependency_capture": re.compile(
            r"^[ \t]*import"
            + _ML_IMPORT_SEP
            + r"("
            + _ML_IMPORT_ARG
            + r"(?:"
            + _ML_IMPORT_SEP
            + _ML_IMPORT_ARG
            + r"){0,20})",
            re.M,
        ),
        # ownership: Standard MATLAB comment authorship signatures.
        # #2882 contract: C2 `Copyright` out; `Authors:` joins
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:%+\{?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # BUG FIX: adjacent unbounded quantifiers with overlapping character
        # sets (`\d+` immediately followed by `[^\]]*`, which also matches
        # digits) -- the same ReDoS shape already found and fixed
        # independently in embedded_python, css, and tcl in this epic.
        # Confirmed via scaling sweep (~4x per doubling before the fix).
        # Bounded both quantifiers, consistent with the established fix.
        "spec_exposure": re.compile(
            r"\[(?:[ \t]*SPEC[ \t]*-[ \t]*\d{1,10}|(?:spec|audit)(?!\w)(?![ \t]*[,=]))[^\]]{0,300}\]", re.I
        ),
        # ssr_boundaries: Web App compiler hooks.
        "ssr_boundaries": re.compile(r"\b(?:webwindow|htmlTree)\b"),
        # events: MATLAB Object-Oriented Event triggering.
        "events": re.compile(
            r"\b(?:notify|event\.EventData|event\.PropertyEvent)\b"
            # #12170: a broker client and a ROS publisher.
            r"|(?<![.\w@])(?:mqttclient|ros2?publisher)[ \t]*\("
        ),
        "dependency_injection": None,
        "macros": None,
        # pointers: C/C++ FFI pointer manipulation via MATLAB's `libpointer` or `handle` class.
        "pointers": re.compile(r"\b(?:libpointer|calllib)\b|<[ \t]*handle\b"),
        # memory_alloc: Explicit pre-allocation (a critical MATLAB performance mechanism to avoid array resizing).
        "memory_alloc": re.compile(
            r"\b(?:zeros|ones|nan|NaN|false|true|cell|struct|prealloc)[ \t]*\([^)]*\)",
            re.I,
        ),
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: Custom structured logging frameworks.
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27, #12194): getLogger, setLogLevel and `logger.DEBUG` are
            # not. mlog is MathWorks' logger.
            r"\b(?:log4m(?:\.getLogger\([^()\n]{0,120}\))?|logger)\.(?:trace|info|debug|warn|error|fatal|critical)[ \t]*\("
            r"|\b(?:logDebug|logInfo|logWarn|logError)\b|\bmlog\.Logger[ \t]*\([^()\n]{0,120}\)\.write[ \t]*\(",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        "debug_prints": re.compile(
            # #12170: `warning('off', id)` and its siblings set a state and print nothing.
            r"\b(?:disp|warning(?![ \t]*\([ \t]*['\"](?:off|on|error|query)['\"]|[ \t]+(?:off|on)\b)"
            r"|fprintf(?![ \t]*\([ \t]*[a-zA-Z_]))\b"
            # A statement whose value nobody takes prints it: the variable list, the call stack, the elapsed time.
            r"|^[ \t]*(?:who|whos|dbstack|toc)\b(?![ \t]*=)",
            re.M,
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #12203: the converter functions (number, text, cell, struct, table, date); `obj.single(..)` is a method
            r"(?<![\w.])(?:cast|typecast|int8|uint8|int16|uint16|int32|uint32|int64|uint64|single|double|logical"
            r"|string|char|cellstr|categorical|datenum|num2str|str2double|str2num|int2str|mat2str|num2cell|cell2mat"
            r"|cell2struct|struct2cell|array2table|cell2table|struct2table|table2struct|table2array|table2cell"
            r"|func2str|str2func|dec2hex|hex2dec|dec2bin|bin2dec|convertStringsToChars|convertCharsToStrings)\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![.\w@])(?:unicode2native|native2unicode)[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # BUG FIX (Rule 3, Annotation & Execution Isolation): the bare `error`
        # alternative fired on `logger.error(...)`/`log.error(...)` -- a
        # custom logging framework's benign structured-logging call (already
        # captured by `telemetry`), not MATLAB's built-in `error()` function,
        # which actually throws and halts execution. A dot immediately before
        # "error" is always a method-call chain, never the standalone
        # builtin, so excluded via a negative lookbehind.
        "panics_and_aborts": re.compile(
            # #12170: building an MException raises nothing; `exit` / `quit` as a statement end the process, and
            # `fatalAssertFail` stops the test run (ruling 2026-12-11).
            r"\b(?:throw|rethrow|throwAsCaller|fatalAssertFail)\b|(?<!\.)\berror\b"
            r"|(?:^|[,;])[ \t]*(?:exit|quit)[ \t]*(?:\(|[;,]|$)",
            re.M,
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(
            r"\bpause[ \t]*\("
            # #12170: a wait with a time limit, a timer started (ruling 2026-12-11), Java's sleep.
            r"|(?<![.\w@])uiwait[ \t]*\([^(),\n]{1,80},|(?<![.\w@])wait[ \t]*\([^(),\n]{1,80},[^()\n]{0,40}\d"
            r"|(?<![.\w@])startat[ \t]*\(" + _ML_TIMER_START + r"|\bjava\.lang\.Thread\.sleep[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(r"\b(?:bitand|bitor|bitxor|bitcmp|bitshift|bitsll|bitsrl|bitsra|bitset|bitget)\b"),
        # sync_locks: Managing parallel data queues and thread pooling barriers.
        "sync_locks": re.compile(
            r"\b(?:labBarrier|labSend|labReceive|labBroadcast|spmdBarrier|spmdSend|spmdReceive|spmdBroadcast)\b"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\bConstant\b"),
        # cleanup: Garbage collection and explicit file/handle destruction.
        "cleanup": re.compile(
            r"(?:^|[,;])[ \t]*(?:clear|clearvars|close|fclose|delete)\b(?![ \t]*=(?!=))|\b(?:delete|close|fclose|onCleanup)[ \t]*\("
            # #12170: a directory removed, a System object's resources released, a native library unloaded.
            r"|(?<![.\w@])(?:rmdir|release|unloadlibrary)[ \t]*\(",
            re.M,
        ),  # #2888 C3: command form at statement position or call form; a bare token mid-expression is a name
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"Access[ \t]*=[ \t]*(?:private|protected)"),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"\b(?:addlistener|event\.listener|event\.proplistener)\b"),
        # 49. test_skip (Bypassed Tests / Ignored Specs) Safety Theater bypasses.
        "test_skip": re.compile(r"\b(?:assume|assumeFail|assumeTrue|assumeFalse)\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (MATLAB Specifics) ---
        # auth_middleware (#3004): contract-level absence. A numerical computing
        # environment; authorization is the OS's or a database's, never the
        # language's.
        "auth_middleware": None,
        "serialization_parsing": re.compile(r"\b(jsondecode|jsonencode|xmlread|xmlwrite|load|save|readtable)\b"),
        "regex_execution": re.compile(r"\b(regexp|regexpi|regexprep)\b"),
        "time_date_logic": re.compile(r"\b(tic|toc|datetime|clock|now|pause|cputime)\b"),
        # BUG FIX: missing `re.M` entirely on this `^`-anchored alternative
        # (epic recurring bug class #6) -- `^` anchored to true string start
        # only, so the shell-escape `!cmd` form could only ever fire if `!`
        # were the very first character of the entire file, never on any
        # later line where a real shell-escape command actually appears in
        # practice. Also switched `\s*` to `[ \t]*` per Rule 5 (horizontal-
        # only spacing must not cross newlines under `re.M`).
        "ipc_rpc_bridges": re.compile(
            r"\b(system|dos|unix|tcpclient|tcpserver|parpool|parfor)\b|^[ \t]*!",
            re.M,
        ),  # '!' is MATLAB's native shell escape,
        # system_config_mutation (#3084): contract-level absence. numeric-
        # computing environment; no host-configuration vocabulary of its own.
        "system_config_mutation": None,
    },
}
