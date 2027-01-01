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

from gitgalaxy.core.ada_calls import ada_call_pass
from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import CALLS_OUT_C_STYLE, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement
from .._tree_and_bytes import ARGS

# #10128: Ada writes a parameterless procedure or entry call with no parentheses (`Report;`, `Set.Clear;`,
# RM 6.4), so `name(` never saw it. A name or dotted name that is a whole statement can be nothing else.
_ADA_RESERVED = frozenset(
    re.findall(
        r"\w+",
        """abort abs abstract accept access aliased all and array at begin body case constant declare delay delta
        digits do else elsif end entry exception exit for function generic goto if in interface is limited loop mod
        new not null of or others out overriding package parallel pragma private procedure protected raise range
        record rem renames requeue return reverse select separate some subtype synchronized tagged task terminate
        then type until use when while with xor""",
    )
)
# A candidate: a whole (dotted) name just before `;`. A name after `.`, `'` or a closing quote starts no match.
_ADA_BARE_STATEMENT = re.compile(
    r"(?<![" + ID_CONTINUE + r".'\"])[" + ID_START + r"][" + ID_CONTINUE + r"]*"
    r"(?:\s*\.\s*[" + ID_START + r"][" + ID_CONTINUE + r"]*){0,8}(?=\s*;)"
)
# The words that open a sequence of statements. Not `or`: `A or B;` is an expression.
_ADA_STATEMENT_OPENERS = frozenset({"begin", "then", "else", "loop", "do", "select"})
# `and then` / `or else` are operators and `end loop Name;` closes a loop.
_ADA_NOT_AN_OPENER = frozenset({("and", "then"), ("or", "else"), ("end", "loop"), ("end", "select")})
_ADA_LAST_TWO_WORDS = re.compile(r"(?:\b(\w+)\s+)?(?<![.'])\b(\w+)\Z")
_ADA_WHEN = re.compile(r"\bwhen\b", re.I)
_ADA_BACK_WINDOW = 300


def _ada_opens_a_statement(text: str, end: int) -> bool:
    """Whether a statement may start right after `text[:end]` (which ends in no blank)."""
    if end == 0:
        return False
    if text[end - 1] == ";" or text.endswith(">>", 0, end):  # a `<<Label>>`
        return True
    window = text[max(0, end - _ADA_BACK_WINDOW) : end]
    if window.endswith("=>"):
        # Only a `when ... =>` alternative: an aspect or a named association (`Convention => C;`) is none.
        parts = _ADA_WHEN.split(window[:-2])
        choices = parts[-1]
        return (
            len(parts) > 1
            and ";" not in choices
            and "=>" not in choices
            and choices.count("(") == choices.count(")")
            and "with" not in choices.lower().split()
        )
    words = _ADA_LAST_TWO_WORDS.search(window)
    if words is None:
        return False
    before, last = (words.group(1) or "").lower(), words.group(2).lower()
    return last in _ADA_STATEMENT_OPENERS and (before, last) not in _ADA_NOT_AN_OPENER


# A candidate selected from an applied result: `F (X).Name;`, `T.Header ("a").New_Row;`. Starts at the `)`.
_ADA_APPLIED_STATEMENT = re.compile(r"\)\s*(?:\.\s*[" + ID_START + r"][" + ID_CONTINUE + r"]*\s*)+(?=;)")


def _ada_before(text: str, i: int) -> int:
    """The index of the last non-blank character before `i`, or -1."""
    i -= 1
    while i >= 0 and text[i].isspace():
        i -= 1
    return i


def _ada_applied_name_start(text: str, i: int) -> int | None:
    """Where the whole name starts whose argument list closes at `text[i]`, or None when it is no name.

    The walk stops at a `;`, so candidates (each ends in one) never walk over each other: linear."""
    while i >= 0:
        if text[i] == ")":
            depth = 0
            while i >= 0 and text[i] != ";":
                depth += (text[i] == ")") - (text[i] == "(")
                if not depth:
                    break
                i -= 1
            if depth:
                return None
            i = _ada_before(text, i)  # what is applied: a name or another group
            continue
        word = _ADA_BEFORE_TICK.search(text, max(0, i + 1 - _ADA_BACK_WINDOW), i + 1)
        if word is None or (word.group(0).lower() in _ADA_RESERVED and word.group(0).lower() != "all"):
            return None  # `(Expr).C`, `T'(..).C`
        dot = _ada_before(text, word.start())
        if dot < 0 or text[dot] not in ".'":
            return word.start()
        i = _ada_before(text, dot)
    return None


def _ada_open_bare_calls(text: str, out: list[str]) -> None:
    """The `;` in `out` ending a bare call statement of `text` becomes `(`, so `calls_out` reads the name."""
    for m in _ADA_BARE_STATEMENT.finditer(text):
        if any(part.strip().lower() in _ADA_RESERVED for part in m.group(0).split(".")):
            continue  # `null;`, `return;`, `Handler.all;`
        end = m.start()
        while end > 0 and text[end - 1].isspace():
            end -= 1
        if _ada_opens_a_statement(text, end):
            out[text.index(";", m.end())] = "("
    # #10128: a statement that is only a name is a call (RM 5.1), also when the name starts with an applied one.
    for m in _ADA_APPLIED_STATEMENT.finditer(text):
        if m.group(0).rsplit(".", 1)[1].strip().lower() in _ADA_RESERVED:
            continue  # `F (X).all;`
        start = _ada_applied_name_start(text, m.start())
        if start is None:
            continue
        if _ada_opens_a_statement(text, _ada_before(text, start) + 1):
            out[m.end()] = "("


# #10128: a `name (` that applies nothing. Each match ends at that `(`.
_ADA_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"]*"
_ADA_DOTTED = _ADA_NAME + r"(?:\." + _ADA_NAME + r")*(?:'Class)?"
# #10128: an operator symbol, a function's name when quoted (`function "<"`): the whole set of RM 6.1(9).
_ADA_OPERATOR = r'"(?:<=|>=|/=|\*\*|[=<>+&*/-]|and|or|xor|mod|rem|abs|not)"'
# #12170: `X : T with Address => Y'Address;` and `for X'Address use Y'Address;` read one object's bytes as another type.
_ADA_OVERLAY = (
    r"(?:\bAddress\s*=>|\bfor\s+[" + ID_CONTINUE + r"]{1,80}'Address\s+use)\s*[" + ID_CONTINUE + r".]{1,120}'Address\b"
)
# The name a subprogram header declares, quotes included for an operator.
_ADA_SUBPROGRAM_NAME = r"(?:" + _ADA_NAME + r"|" + _ADA_OPERATOR + r")"
_ADA_NO_CALL_PARENS = (
    # a declared name before its profile, with a body or without: `procedure P (X : T);`, `function F (..) return T
    # renames G;`, `.. is null;`, `entry E (..);`, `accept E (..) do`. It declares; a call in a default is still read.
    re.compile(r"\b(?:procedure|function|entry|accept)\s+" + _ADA_DOTTED + r"\s*\(", re.I),
    # `pragma Unreferenced (This);`: a compiler directive (its arguments are still read)
    re.compile(r"\bpragma\s+" + _ADA_NAME + r"\s*\(", re.I),
    # the subtype mark of a declaration: `G : Directories.Guard (..)`, `S : constant String (1 .. 8)`
    re.compile(r":(?!=)\s*(?:aliased\s+)?(?:constant\s+)?(?:not\s+null\s+)?" + _ADA_DOTTED + r"\s*\(", re.I),
    # a type's own discriminant part: `type Info (N : Positive) is record`
    re.compile(r"\b(?:sub)?type\s+" + _ADA_NAME + r"\s*\(", re.I),
    # the parent or subtype mark of a type: `type T is new Base (K)`, `subtype S is Rec (K)`
    re.compile(
        r"\b(?:sub)?type\s+"
        + _ADA_NAME
        + r"\s+is\s+(?:(?:abstract|limited)\s+)?(?:new\s+)?(?:not\s+null\s+)?"
        + _ADA_DOTTED
        + r"\s*\(",
        re.I,
    ),
)
# A slice or an index constraint, `Message (1 .. Len)`: a range is no actual parameter. Group 1 is what
# precedes the `..`; a membership test or a quantified expression there (`F (X in 1 .. 9)`) is an argument.
_ADA_RANGE_PARENS = re.compile(r"(?<![" + ID_CONTINUE + r"])" + _ADA_NAME + r"\s*(\()(?=([^();=,]{0,80}?)\.\.)")
_ADA_RANGE_ARGUMENT = re.compile(r"\b(?:in|for)\b", re.I)
# `Line (Line'First)`: what an array attribute of the same name indexes is that array. Group 2 is the `(`.
_ADA_OWN_BOUNDS_PARENS = re.compile(
    r"(?<![" + ID_CONTINUE + r".'])(" + _ADA_NAME + r"(?:\." + _ADA_NAME + r")*)\s*(\()"
    r"(?=\s*\1\s*'(?:First|Last|Length|Range)\b)",
    re.I,
)
# `T'Class (Object)` converts to the class-wide type of `T` (contract C3): `Class` names no function.
_ADA_CLASS_WIDE = re.compile(r"'Class(?=\s*\()", re.I)


# #10128: the literal shield pairs any two apostrophes, but an Ada one is usually an attribute or
# qualification tick (`A'First + F (1) + B'Last` lost `F`, and the `..` of `A (A'First .. A'Last)`).
_ADA_TICK = "\x01"  # what a tick is while the shield runs: no quote, no blank, no name character
_ADA_QUOTE_OR_SKIP = re.compile(r"""--[^\n]*|"[^"\n]*"|'""")
_ADA_BEFORE_TICK = re.compile(r"[" + ID_CONTINUE + r"]+\Z")


def _ada_is_a_tick(text: str, i: int) -> bool:
    """Whether the apostrophe at `text[i]` is a tick: it follows a name (no reserved word but `all`), a `)` or a
    string. The same rule as `literal_shields.f_ada_char`."""
    j = i - 1
    while j >= 0 and text[j] in " \t":
        j -= 1
    if j < 0:
        return False
    if text[j] in ')"':
        return True
    word = _ADA_BEFORE_TICK.search(text, max(0, j - _ADA_BACK_WINDOW), j + 1)
    if word is None:
        return False
    return word.group(0).lower() == "all" or word.group(0).lower() not in _ADA_RESERVED


def _ada_calls_out_pre_shield(text: str) -> str:
    """`_calls_out_pre_shield`, same length: hides each tick from the literal shield (`_ada_calls_out_rewrite`
    puts it back), and blanks the character of a literal (`'''`, `'\\'`) so the shield pairs its two quotes."""
    out = list(text)
    pos = 0
    while (m := _ADA_QUOTE_OR_SKIP.search(text, pos)) is not None:
        i, pos = m.start(), m.end()
        if m.group(0) != "'":
            continue  # a comment or a string: the shield's own business
        if _ada_is_a_tick(text, i):
            out[i] = _ADA_TICK
        elif text[i + 2 : i + 3] == "'" and text[i + 1] != "\n":
            out[i + 1] = " "
            pos = i + 3
    return "".join(out)


def _ada_calls_out_rewrite(text: str) -> str:
    """`_calls_out_rewrite`, same length: restores the ticks, opens bare call statements, and shuts (`(` to `[`)
    every parenthesis after a name that applies nothing. Both read the `text` with its ticks restored."""
    text = text.replace(_ADA_TICK, "'")
    out = list(text)
    _ada_open_bare_calls(text, out)
    for pattern in _ADA_NO_CALL_PARENS:
        for m in pattern.finditer(text):
            out[m.end() - 1] = "["
    for m in _ADA_RANGE_PARENS.finditer(text):
        if not _ADA_RANGE_ARGUMENT.search(m.group(2)):
            out[m.start(1)] = "["
    for m in _ADA_OWN_BOUNDS_PARENS.finditer(text):
        out[m.start(2)] = "["
    for m in _ADA_CLASS_WIDE.finditer(text):
        out[m.start() : m.end()] = " " * len(m.group(0))
    return "".join(out)


def _ada_call(names: str) -> str:
    """#12170: a call of one of `names`, bare or qualified: the name before its `(`, never the profile that declares it."""
    return (
        r"(?<!["
        + ID_CONTINUE
        + r"])(?<!procedure )(?<!function )(?<!entry )(?<!accept )(?:"
        + names
        + r")[ \t\n]*(?=\()"
    )


# #12170: the first argument of a `Put_Line` / `New_Line` that names a file object: a name followed by `,` (`Put_Line` has
# one parameter on the console) or `File =>`. The standard streams are the console.
_ADA_CONSOLE = r"(?:[\w.]{0,60}\.)?(?:Standard|Current)_(?:Output|Error)\b"
_ADA_TO_FILE = (
    r"\(\s*(?:File\s*=>\s*(?!"
    + _ADA_CONSOLE
    + r")|(?!"
    + _ADA_CONSOLE
    + r")["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r".]*\s*,)"
)
_ADA_ENDS_FILE_LINE = r"\s*\([ \t]*[" + ID_CONTINUE + r".]{0,60}File[ \t]*\)"  # `New_Line (Out_File);`
# `Put` also prints a number with its width (`Put (Count, 4)`), so a positional file must carry `File` in its name.
_ADA_PUT_TO_FILE = (
    r"\(\s*(?:File\s*=>\s*(?!" + _ADA_CONSOLE + r")|[" + ID_CONTINUE + r".]{0,60}File[" + ID_CONTINUE + r"]{0,40}\s*,)"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Ada 2012 / SPARK 2014 (GNAT Pro / GNAT CE)",
        "last_updated": "2026-08-07",
        "blueprint_version": "v6.3",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: .ads (package/subprogram specs), .adb
    # (bodies), and the historic single-extension convention .ada.
    "extensions": [".adb", ".ads", ".ada"],
    "exact_matches": [],
    # ECOSYSTEM ANCHORS: GNAT project files (.gpr) are the dominant
    # Ada build-system anchor (GPRbuild/GNAT Studio), the closest
    # analogue to a manifest file for disambiguation purposes.
    "discriminators": [".adb", ".ads", ".gpr"],
    # EXECUTION SIGNATURES: Ada is compiled; there is no interpreter
    # shebang convention in real-world use.
    "shebangs": [],
    # Rationale (Lexical-family sanity check, how_to_add_a_language.md
    # Step 4 item 8): issue #76 / epic #75 both label this "hybrid_dash",
    # but Ada genuinely has no block-comment form at all -- "no native
    # block comments historically" is stated directly in #76's own
    # checklist, which contradicts the "hybrid_dash" name it also asks
    # for. Reusing the existing "line_exclusive" family was also
    # rejected: that family's shared delimiter list is consumed by a
    # literal-string family-name check in prism.py, and several of its
    # existing members (Perl, Assembly) use `--` as a real
    # operator/decrement -- widening that shared list would silently
    # truncate real code in unrelated languages (the exact failure mode
    # #621 already fixed once by narrowing "standard_block"). Registered
    # a new, properly-wired "line_exclusive_dash" family instead (single
    # `--` delimiter, no block form) -- see gitgalaxy_config.py's
    # LEXICAL_FAMILY_HEURISTICS and prism.py's _compile_regex_matrix.
    "lexical_family": "line_exclusive_dash",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). Ada identifiers are
    # case-insensitive (RM 2.3). Measured: two crucible alire units now read as referenced, both
    # only by an English word in a string literal (`"No changes between ..."`, `"clone"`) -- the
    # stated corollary-3 limit (#2535: nothing shields literals), which folding exposes but does
    # not introduce. TOP LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    # #3641: a `with` names a compilation unit (RM 10.1.2), so it resolves only through the
    # declaration index and never by file name (`with Ada.Real_Time;` is the run-time library).
    "case_insensitive_imports": True,
    "imports_may_name_declaration": True,
    "imports_declaration_is_flat": True,
    "imports_name_only_declarations": True,
    "import_target_langs": frozenset({"ada"}),
    # A string or character literal holding `; with X;` is not a context clause.
    "import_capture_blank": "'\"'" + r'|"[^"\n]{0,4000}"',
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        "_calls_out_pre_shield": _ada_calls_out_pre_shield,
        "_calls_out_rewrite": _ada_calls_out_rewrite,
        "_calls_out_file_pass": ada_call_pass,
        # #3359 (contract C2) / #10128: a reserved word is never a callee (`access procedure (`,
        # `A'Range (1)`); `Volatile` and `Suppress` are pragma names.
        "_calls_out_ignore": _ADA_RESERVED | {"volatile", "suppress"},
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: Ada's short-circuit forms are the two-word "and then"/
        # "or else" (no && / || symbols exist in Ada).
        "branch": re.compile(
            # #12170: a `select` statement chooses between its alternatives at run time, as Go's does.
            r"\b(?:(?<!end[ \t])(?:if|case|loop|select)|elsif|else|when|for|while)\b",
            re.I,
        ),
        "short_circuit": re.compile(r"\b(?:and[ \t]+then|or[ \t]+else)\b", re.I),
        # args (Calls & Signatures With Arguments): parameter profile following a procedure/function name.
        # Bounded 3-level nested-paren capture (Rule 11) since default
        # expressions routinely contain nested calls/aggregates, e.g.
        # `Y : Integer := Compute(A, (B + C))`.
        "args": re.compile(
            r"\b(?:procedure|function)\b[ \t\n]+" + _ADA_SUBPROGRAM_NAME + r"[ \t\n]*"
            r"\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)",
            re.I,
        ),
        # structural_boundaries (Structural Keywords): procedure/function/begin/end (per #76's
        # explicit checklist) plus package (Ada's module/namespace
        # boundary keyword) and return (statement form, distinct from
        # func_start's own "return TYPE" clause).
        "structural_boundaries": re.compile(r"\b(?:procedure|function|package|begin|end|return|exit)\b", re.I),
        # func_start: STRICT EXECUTION ANCHORING (Rule 7) -- only a real
        # subprogram BODY, not a bare spec-only declaration. Ada's spec
        # declaration ends `;` right after the profile/return type with
        # no "is"; a body always has a literal "is" there instead. Must
        # also exclude "is abstract"/"is null" (null procedures, both
        # still declarations, not bodies) and "is new" (generic
        # subprogram instantiation, not a body either). SPARK code
        # commonly attaches `with Pre => ..., Post => ...` aspect
        # clauses directly on a body between the profile and "is" --
        # bounded (not unbounded `.*`) so it can't cross a statement
        # terminator or blow up on an adversarial payload.
        "func_start": re.compile(
            r"\b(?:procedure|function)[ \t\n]+(" + _ADA_SUBPROGRAM_NAME + r")"
            r"(?:[ \t\n]*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?"
            r"(?:[ \t\n]+return[ \t\n]+(?:not[ \t\n]+null[ \t\n]+)?"
            r"(?:access[ \t\n]+(?:(?:all|constant)[ \t\n]+)?)?"
            r"[" + ID_START + r"][" + ID_CONTINUE + r".]*(?:'(?:Class|Base))?)?"
            r"(?:[ \t\n]+with\b[^;{}]{0,300}?\bis\b|[ \t\n]*is\b)(?![ \t\n]*(?:abstract|null|new)\b)",
            re.I,
        ),
        # class_start: Ada's OOP entity is a *tagged* type, either a root
        # declaration (`type Foo is tagged record ...`) or a derived/
        # extended one (`type Dog is new Animal with record ...` --
        # inheritance is expressed via "is new BASE with", the literal
        # word "tagged" is NOT repeated on a derived type, so both forms
        # need their own alternative or the (more common, in an
        # OOP-heavy codebase) derived form is entirely invisible).
        # A discriminant part -- `type Root (<>) is tagged private;`, `type State (N : Natural) is new Dep (N) with
        # record` -- may follow the type name and the parent name (#11125: 7 of the 13 oracle declarations on the
        # crucible). It is one bounded parenthesis group (`[^()]*`, no nesting), so the match stays linear. An
        # `interface` type (`is [limited|task|protected|synchronized] interface`, or `new A and B with`) is a tagged
        # type with no components and counts too.
        "class_start": re.compile(
            r"\btype[ \t]+([" + ID_START + r"][" + ID_CONTINUE + r"]*)(?:[ \t\n]*\([^()]*\))?[ \t\n]+is[ \t\n]+"
            r"(?:(?:abstract[ \t\n]+)?(?:limited[ \t\n]+)?tagged\b"
            r"|(?:limited[ \t\n]+|task[ \t\n]+|protected[ \t\n]+|synchronized[ \t\n]+)?interface\b"
            r"|(?:abstract[ \t\n]+)?(?:limited[ \t\n]+)?new[ \t\n]+[" + ID_START + r"][" + ID_CONTINUE + r".]*"
            r"(?:[ \t\n]*\([^()]*\))?(?:[ \t\n]+and[ \t\n]+[" + ID_START + r"][" + ID_CONTINUE + r".]*)*"
            r"[ \t\n]+with\b)",
            re.I,
        ),
        # --- PHASE 2: SAFETY & EXECUTION RISK ---
        # safety (Defensive Checks: range constraints, assert pragmas, exceptions): per #76's explicit ask -- strict-typing range
        # constraints (`type ... is range`, but also the equally common
        # `subtype X is Base range Lo .. Hi` form, where "is" and
        # "range" are NOT adjacent -- matching only "is range" verbatim
        # would miss the subtype form entirely) and safety-oriented
        # pragmas/aspects (Assert, Precondition, Postcondition,
        # Invariant, Predicate) -- deliberately NOT bare "pragma" (Rule
        # 1: many pragmas, e.g. Pack or Import, have nothing to do with
        # safety; matching all of them would be keyword-stuffing, not
        # semantic intent). Also real exception-handling constructs.
        # (?<!') on "range" excludes the unrelated `Arr'Range` attribute
        # (array index-range query), which shares the bare word but has
        # nothing to do with a type's strict-typing constraint.
        "safety": re.compile(
            # #12170: `Bad : exception;` declares a type of error and guards nothing. `'Valid` tests a value, `Unsuppress`
            # turns a check back on, and a task's termination handler is an installed failure handler. The language's own
            # assertion procedure is safety's, not test's (ruling 2026-12-28).
            r"\bexception\b(?!\s*(?:;|renames\b))|\bwhen[ \t]+others\b"
            r"|'Valid(?:_Scalars)?\b|\bAda\.Assertions\.Assert[ \t]*\("
            r"|" + _ada_call(r"Set_Specific_Handler|Set_Dependents_Fallback_Handler") + r""
            r"|\bpragma[ \t]+(?:Unsuppress|Assert|Assertion_Policy|Precondition|Postcondition|Invariant|Predicate)\b"
            r"|(?<!')\brange\b",
            re.I,
        ),
        # safety_bypasses (Unsafe Constructs: unchecked conversion, suppressed checks): Unchecked_Conversion (raw memory
        # reinterpretation -- Rule 2's own canonical example),
        # pragma Suppress (disables compiler-inserted runtime checks),
        # pragma Import (FFI boundary bypassing Ada's normal safety),
        # and the GNAT-specific 'Unrestricted_Access attribute
        # (bypasses accessibility/aliasing rules entirely).
        "safety_bypasses": re.compile(
            r"\bUnchecked_Conversion\b|\bpragma[ \t]+Suppress\b|\bpragma[ \t]+Import\b"
            r"|'Un(?:restricted|checked)_Access\b"
            # #12170: checks and warnings turned off, a swallowed exception, and one object laid over another's address.
            r"|\bpragma[ \t]+(?:Warnings|Style_Checks|SPARK_Mode)[ \t]*\([ \t]*Off\b|\bSPARK_Mode[ \t]*=>[ \t]*Off\b"
            r"|\bwhen[ \t]+others[ \t]*=>[ \t\n]*null[ \t]*;"
            r"|" + _ADA_OVERLAY,
            re.I,
        ),
        # high_risk_execution: GNAT.OS_Lib.OS_Exit is Ada's real
        # equivalent of process.exit -- an immediate, uncatchable
        # process termination (distinct from `raise`/`abort`, which are
        # ordinary language-level exception/task-termination constructs
        # routed to panics_and_aborts per the branch/func_start
        # exclusion notes above).
        "high_risk_execution": re.compile(
            # #12170: OS_Abort, and running another program: GNAT's Spawn family and the POSIX binding's Exec.
            r"\bOS_Exit\b|\bGNAT\.OS_Lib\.OS_Exit\b|(?<!procedure )\bOS_Abort\b"
            r"|\bGNAT\.(?:OS_Lib|Expect(?:\.TTY)?)\.(?:Non_Blocking_)?Spawn\b"
            r"|" + _ada_call(r"(?:Non_Blocking_)?Spawn") + r""
            r"|\bPOSIX\.Unsafe_Process_Primitives\.Exec(?:_Search)?\b"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|" + _ada_call(r"(?:Ada\.Directories\.)?Delete_Tree") + r""
            r"|"
            + _ada_call(r"(?:GNAT\.Directory_Operations\.)?Remove_Dir")
            + r"\("
            + ARGS
            + r",[ \t\n]*(?:Recursive[ \t]*=>[ \t]*)?True\b",
            re.I,
        ),
        # io: disk/network/external-system boundaries. EXCLUDES
        # Put_Line/Put (stdout -- debug_prints below).
        "io": re.compile(
            # #12170: a close is cleanup's (ruling 2026-12-11); composing or splitting a file name moves nothing. A `Put_Line` with a file first is a file write (ruling 2026-12-27).
            r"\bAda\.Text_IO\.(?:Open|Create|Delete|Reset)\b"
            # A context or use clause names the package and is import's (io contract C2).
            r"|(?<!with )(?<!use )(?:\bAda\.Directories\b(?!\.(?:Compose|Full_Name|Simple_Name|Containing_Directory|Extension|Base_Name"
            r"|End_Search)\b)"
            r"|\bAda\.Streams\b(?!\.Stream_IO\.Close\b)|\bAda\.Direct_IO\b"
            r"|\bAda\.Sequential_IO\b|\bGNAT\.Sockets\b(?!\.(?:Close_Socket|Close_Selector|Shutdown_Socket)\b))"
            r"|(?<!procedure )\b(?:Put_Line|New_Line)(?=\s*" + _ADA_TO_FILE + r")"
            r"|(?<!procedure )\bPut(?=\s*" + _ADA_PUT_TO_FILE + r")|\bNew_Line(?=" + _ADA_ENDS_FILE_LINE + r")"
            r"|" + _ada_call(r"Get_Line|Get_Immediate|Skip_Line") + r""
            r"|\bGNAT\.Serial_Communications\.(?:Open|Read|Write)\b"
            r"|\bGNATCOLL\.SQL\.Exec\.(?:Execute|Fetch|Insert_And_Get_PK|Commit|Rollback)\b",
            re.I,
        ),
        # api (Public / Exported Surface): per #76's explicit ask -- package specifications. EXCLUDES
        # "package body" (private implementation, not a public spec) and
        # "package X is new ..." (generic package instantiation, not a
        # spec declaration -- both use negative lookaheads, not an
        # optional group, per Rule 15).
        # BUG FIX #2730 (api contract): a package spec is a separate `.ads`
        # compilation unit, so a corpus of `.adb` bodies measured 0 even when
        # every subprogram in it is a library-level unit. Added the
        # library-level subprogram declaration: a `procedure`/`function` at
        # COLUMN 0 is a compilation unit of its own, visible to any unit that
        # `with`s it, while every nested (package-body-local, therefore
        # private) subprogram is indented under its enclosing declarative
        # part. Column-0 anchoring is the same shape go's rule already uses;
        # `^[ \t]*` here would count the private ones too. Needs re.M
        # (Rule 13).
        "api": re.compile(
            r"\bpackage[ \t]+(?!body\b)(?:private[ \t]+)?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*)[ \t\n]+is\b(?![ \t\n]*new\b)|"
            r"^(?:procedure|function)[ \t]+[" + ID_START + r"]",
            re.M | re.I,
        ),
        # state_mutation (State Mutation): Ada's assignment operator `:=` is lexically
        # distinct from `=` (equality) -- no ambiguity to guard against.
        "state_mutation": re.compile(
            # #2765 contract: `X := v` at statement start writes; `X : T := v` declares
            # (the `:` before the type breaks the match), as does `X : constant T := v`.
            # #11125: a statement also starts after `;`, `then`, `else`, `loop`, `begin`, `do` or `=>`, and a call of an
            # `Ada.Containers` mutator there (`V.Append (X);`, `Append (V, X);`) updates a container in place.
            r"(?:^|;|=>|\b(?i:then|else|loop|begin|do)\b)[ \t]*+(?:"
            r"["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*(?:[ \t]*\([^()\n]{0,80}\)(?:\.["
            + ID_CONTINUE
            + r".]{1,80})?){0,3}[ \t]*:="
            r"|(?:[" + ID_START + r"][" + ID_CONTINUE + r"]*+(?:[ \t]*+\([^()\n]{0,80}\))?\.){0,6}"
            r"(?i:append|prepend|append_vector|prepend_vector|insert|insert_vector|insert_space|include|exclude|replace"
            r"|replace_element|update_element|delete|delete_first|delete_last|delete_subtree|delete_children|delete_leaf"
            r"|clear|swap|swap_links|splice|splice_subtree|splice_children|move|reverse_elements|set_length"
            r"|reserve_capacity|set_element|append_child|prepend_child|insert_child)"
            r"[ \t]*+\()",
            re.M,
        ),
        # dead_code: commented-out structural code (line_exclusive_dash
        # has exactly one comment style, so no completeness gap per
        # Rule 12).
        # #7207: a statement's shape (`;`, `(...)`, `:=`, a trailing `then`/`loop`, a bare `begin`, or
        # `procedure|function|package|type Name is`), not just the keyword; `---` is a doc line.
        "dead_code": re.compile(
            commented_keyword_statement(
                "procedure|function|if|for|while|begin|end|type|package",
                marker=r"(?<!-)--",
                extra=r"(?:(?<=if)[^\n]{0,300}?[ \t]then|(?:(?<=for)|(?<=while))[^\n]{0,300}?[ \t]loop)[ \t]*(?m:$)"
                r"|(?<=begin)[ \t]*(?m:$)"
                r"|(?:(?<=procedure)|(?<=function)|(?<=package)|(?<=type))[ \t]+[\w.]+[ \t]+is\b",
            ),
            re.I | re.M,
        ),
        # doc: structured doc-comment conventions (GNATdoc-style tags;
        # Ada has no single standardized docstring format).
        "doc": re.compile(
            r"--[ \t]*(?:@param|@return|@exception|Purpose:|Parameters?:|Returns?:|Preconditions?:|Postconditions?:)",
            re.I,
        ),
        # test: AUnit (the dominant Ada unit-testing framework) and the
        # standard-library Ada.Assertions.Assert.
        "test": re.compile(
            # #12170: the language's own assertion (`pragma Assert`, Ada.Assertions.Assert) is safety's (ruling 2026-12-28).
            # Overriding a test case's Set_Up / Tear_Down declares its fixture. Ahven is the other xUnit framework.
            r"\bAUnit\b|(?<!pragma )(?<!Ada\.Assertions\.)\bAssert[ \t]*\(|\bAhven\.(?:Fail|Assert)\b"
            r"|\bprocedure[ \t]+(?:Set_Up|Tear_Down)(?:_Case)?[ \t\n]*\([ \t]*\w{1,60}[ \t]*:[ \t]*in[ \t]+out\b",
            re.I,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: Ada's built-in hardware concurrency model --
        # tasks, protected objects, the select/accept rendezvous, and
        # delay. Broad domain signal, intentionally overlapping the more
        # specific sync_locks/thread_sleeps/events/listeners below (same
        # design already established for COBOL's EXEC CICS ENQ/DELAY).
        "concurrency": re.compile(
            # #12170: `requeue` hands the caller to another entry, Ada 2022's `parallel` starts threads of control, and a
            # timing event is a timer (ruling 2026-12-11: a timer is thread_sleeps' too).
            r"\btask\b|\bprotected\b|\bselect\b|\bdelay\b|\baccept\b|\bentry\b|\brequeue\b"
            r"|\bparallel(?=\s*(?:\([^()\n]{0,80}\)\s*)?(?:for|do)\b)|" + _ada_call(r"Set_Handler"),
            re.I,
        ),
        # ui_framework: no idiomatic built-in UI paradigm (GtkAda exists
        # but isn't a realistic default host -- Strict Feature Parity,
        # Rule 4: an empty/never-matching rule is worse than an absent
        # one, since it implies detection coverage that doesn't exist).
        "ui_framework": None,
        # closures: Ada has no anonymous-function/lambda literal syntax.
        "closures": None,
        # globals: SPARK's own Global aspect explicitly declares a
        # subprogram's global-state dependencies -- a direct, idiomatic
        # match for this key. pragma Volatile marks genuinely shared
        # (e.g. memory-mapped hardware register) state.
        "globals": re.compile(r"\bGlobal[ \t]*=>|\bpragma[ \t]+Volatile\b", re.I),
        # decorators: Ada 2012 aspect specifications (`with Pre => ...`)
        # attached to a declaration, PLUS SPARK's data-flow refinement
        # aspects (Abstract_State/Initializes/Refined_Global/
        # Refined_Post/Refined_State/Refined_Depends -- how a package's
        # private state gets formally modeled for the prover; common in
        # real SPARK code, distinct from the Pre/Post/Global/Depends
        # contract basics above) and the `pragma SPARK_Mode (On);` form
        # (a structurally different shape from the `with SPARK_Mode`
        # aspect form -- both are real and common). Must NOT overlap the
        # plain `with` import clause below -- distinguished by a fixed,
        # known aspect-mark vocabulary rather than by punctuation, since
        # several boolean aspects (Inline, Pure, ...) have no `=>` at
        # all and would otherwise be lexically identical to a bare
        # package-name import list. Keep this list in sync with
        # import/_dependency_capture's exclusion lookahead below.
        "decorators": re.compile(
            r"\bwith[ \t]+(?:Pre|Post|Invariant|Static_Predicate|Dynamic_Predicate|Global|Depends"
            r"|Convention|Import|Export|Inline|Volatile|Atomic|Pack|SPARK_Mode|No_Return"
            r"|Pure|Preelaborate|Elaborate_Body"
            r"|Abstract_State|Initializes|Refined_Global|Refined_Post|Refined_State|Refined_Depends)\b"
            r"|\bpragma[ \t]+SPARK_Mode\b",
            re.I,
        ),
        # generics: `generic` keyword, and instantiation scoped to
        # `package|procedure|function NAME is new ...` specifically --
        # NOT bare "is new" alone, which would collide with
        # class_start's tagged-type derivation (`type Dog is new Animal
        # with ...`), a genuinely different construct sharing the same
        # two words.
        "generics": re.compile(
            r"\bgeneric\b|\b(?:package|procedure|function)\b[ \t]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]+is[ \t\n]+new\b",
            re.I,
        ),
        # comprehensions: Ada 2012 quantified expressions (`for all` /
        # `for some`), the closest analogue to an inline iterator/
        # comprehension.
        "comprehensions": re.compile(r"\bfor[ \t]+(?:all|some)\b", re.I),
        # scientific: Ada.Numerics and its generic elementary-functions
        # children.
        "scientific": re.compile(r"\bAda\.Numerics\b", re.I),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto): tagged-type
        # dispatch/RTTI -- 'Class and 'Tag attributes, Ada.Tags.
        "reflection_metaprogramming": re.compile(r"'Class\b|'Tag\b|\bAda\.Tags\b", re.I),
        # import: context-clause `with` (compilation-unit dependency),
        # explicitly excluding the same known aspect-mark vocabulary
        # decorators uses above so a `with Pre => ...` aspect clause on
        # a declaration is never miscounted as a dependency.
        "import": re.compile(
            r"^[ \t]*with[ \t\n]+(?!(?:Pre|Post|Invariant|Static_Predicate|Dynamic_Predicate|Global|Depends"
            r"|Convention|Import|Export|Inline|Volatile|Atomic|Pack|SPARK_Mode|No_Return"
            r"|Pure|Preelaborate|Elaborate_Body"
            r"|Abstract_State|Initializes|Refined_Global|Refined_Post|Refined_State|Refined_Depends)\b)"
            r"["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*(?:[ \t\n]*,[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*){0,20}[ \t\n]*;",
            re.I | re.M,
        ),
        # #3641: group 1 is the WHOLE name list of a context clause (`with A, B.C;`, `limited`
        # / `private with`, several clauses on a line); `extract_raw_imports` comma-splits it. The
        # clause starts a line or follows `;` and ends at `;`, so an aspect (`with Pre => X`) and a
        # type extension or generic formal (`with record`, `with procedure P`) are not clauses.
        "_dependency_capture": re.compile(
            r"(?:^|;)[ \t]*(?:limited[ \t\n]+)?(?:private[ \t\n]+)?with[ \t\n]+"
            r"(?!(?:Pre|Post|Invariant|Static_Predicate|Dynamic_Predicate|Global|Depends"
            r"|Convention|Import|Export|Inline|Volatile|Atomic|Pack|SPARK_Mode|No_Return"
            r"|Pure|Preelaborate|Elaborate_Body"
            r"|Abstract_State|Initializes|Refined_Global|Refined_Post|Refined_State|Refined_Depends"
            r"|record|private|null|procedure|function|package|type)\b(?!\.))"
            r"([" + ID_START + r"][" + ID_CONTINUE + r".]*"
            r"(?:[ \t\n]*,[ \t\n]*[" + ID_START + r"][" + ID_CONTINUE + r".]*){0,500})"
            r"[ \t\n]*(?=;)",
            re.I | re.M,
        ),
        # #3641: the library unit a file declares (`package body Pkg.Child`), at column 0 so a
        # nested subprogram is not one. A `with` names this unit, never the file.
        "_declaration_capture": re.compile(
            r"^(?:private[ \t]+)?(?:package|procedure|function)[ \t]+(?:body[ \t]+)?"
            r"([" + ID_START + r"][" + ID_CONTINUE + r".]*)",
            re.I | re.M,
        ),
        # ownership: header comment convention, same shape as the JCL/
        # COBOL entries.
        # #2882 contract: C1 keyed line on `--`; @author joins
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:--+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # hardcoded_secrets: assigned Ada string-literal declarations
        # for common secret-shaped identifiers.
        "hardcoded_secrets": re.compile(
            r"\b(?:password|secret|token|api[_-]?key|private[_-]?key|client[_-]?secret)\b"
            r"[ \t]*:[ \t]*(?:constant[ \t]+)?[" + ID_START + r"][" + ID_CONTINUE + r".]*[ \t]*:=[ \t]*\"[^\"]{8,}\"",
            re.I,
        ),
        "spec_exposure": re.compile(r"\[(?:SPEC[ \t]*-[ \t]*\d{1,6}|spec|audit)\]", re.I),
        # ssr_boundaries: no idiomatic Ada web-application framework
        # (Strict Feature Parity, Rule 4).
        "ssr_boundaries": None,
        # events: a task/protected object *accepting* an entry call --
        # the moment a message/event is actually handled. Intentionally
        # overlaps concurrency's broader domain signal above.
        # #12170: also a D-Bus connection or send, and a GObject signal or property notification (GtkAda).
        "events": re.compile(
            r"\baccept\b|\bD_Bus\.Connection\.(?:Connect|Send)\b|\bGlib\.Object\.Notify\b|"
            + _ada_call(r"Emit_By_Name"),
            re.I,
        ),
        # dependency_injection: no idiomatic IoC/DI framework or
        # convention in Ada (generics already cover its real compile-
        # time parameterization mechanism).
        "dependency_injection": None,
        # macros: gnatprep, GNAT's optional conditional-compilation
        # preprocessor (`#if` / `#elsif` / `#else` / `#end if;`) --
        # real and commonly used in embedded/avionics Ada for
        # per-target-hardware conditional builds.
        "macros": re.compile(r"^[ \t]*#[ \t]*(?:if|elsif|else|end[ \t]+if)\b", re.I | re.M),
        # pointers: every `access` (a reserved word: type definitions, anonymous
        # parameters / components / returns, access-to-subprogram), the `.all`
        # dereference, the 'Access family and 'Address, and System.Address.
        # #11125: `is access` alone missed most of them. The attribute arm is
        # first, so `'Access` is one hit.
        "pointers": re.compile(
            r"'(?:Unchecked_|Unrestricted_)?Access\b|\baccess\b|\.all\b|'Address\b|\bSystem\.Address\b",
            re.I,
        ),
        # memory_alloc: the `new` allocator.
        "memory_alloc": re.compile(r"\bnew[ \t]+[" + ID_START + r"]", re.I),
        # inline_asm: System.Machine_Code's Asm construct -- a real,
        # if niche, GNAT-standard extension used in kernel/embedded Ada.
        "inline_asm": re.compile(r"\bSystem\.Machine_Code\b|\bAsm[ \t]*\(", re.I),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: GNATCOLL.Traces, the de facto AdaCore-ecosystem
        # tracing/logging library.
        # #12170: only a call that records (ruling 2026-12-27, #12194): creating a handle or reading the configuration is not
        # one, nor is the context clause. Util.Log (Ada Utility Library) is the second logging library.
        "telemetry": re.compile(
            r"\bGNATCOLL\.Traces\.(?:Trace|Assert|Increase_Indent|Decrease_Indent)\b"
            r"|(?<![\w.])(?<!procedure )Trace[ \t]*\([ \t]*[" + ID_START + r"][" + ID_CONTINUE + r".]*[ \t]*,"
            r"|\bUtil\.Log\.Loggers\.(?:Debug|Info|Warn|Error|Fatal|Print)\b"
            r"|\bLog\.(?:Debug|Info|Warn|Error|Fatal)[ \t]*\(",
            re.I,
        ),
        # debug_prints: Ada.Text_IO's Put_Line/Put/New_Line -- the
        # stdout-print idiom, distinct from io's file/network calls
        # above.
        "debug_prints": re.compile(
            # #12170: text put to a file or into a string buffer (`Put (To => ..)`) is no console write (ruling 2026-12-27).
            r"\bPut_Line\b(?!\s*" + _ADA_TO_FILE + r")"
            r"|\bNew_Line\b(?!\s*" + _ADA_TO_FILE + r"|" + _ADA_ENDS_FILE_LINE + r")"
            r"|\bPut\b(?=\s*\()(?!\s*(?:\(\s*To\s*=>|" + _ADA_PUT_TO_FILE + r"))|\bPrint_Info_Stdout\b",
            re.I,
        ),
        # explicit_casts: Ada qualified-expression syntax
        # `Type_Name'(Expr)` -- a real, lexically-unambiguous marker for
        # explicit type conversion/qualification (unlike a bare type
        # conversion `T(Expr)`, which is syntactically identical to a
        # function call and can't be told apart without semantic info).
        "explicit_casts": re.compile(
            r"\b(?<![" + ID_CONTINUE + r"])[" + ID_START + r"][" + ID_CONTINUE + r".]{0,200}'\("
            # #12170: a reinterpretation is a site here and of safety_bypasses (ruling 2026-12-28).
            r"|"
            + _ADA_OVERLAY
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            + r"|\bUTF_Encoding\.(?:\w{1,30}\.)?(?:Encode|Decode|Convert)[ \t]*\("
            # #12203: `Type (X)` reads as a call, so only the predefined and Interfaces numeric types are known to convert.
            r"|\b(?:Integer|Natural|Positive|Short_Integer|Long_Integer|Long_Long_Integer|Float|Short_Float|Long_Float"
            r"|Long_Long_Float|Duration|(?:Unsigned|Integer)_(?:8|16|32|64))[ \t]*\("
            r"|\bC\.(?:int|unsigned|long|unsigned_long|short|char|unsigned_char|size_t|C_float|double)[ \t]*\("
            # The attributes that convert between a value and its text or position number.
            r"|'(?:(?:Wide_){0,2}(?:Value|Image)|Img|Val|Pos|Enum_Rep|Enum_Val)\b"
            # An Unchecked_Conversion instance is a reinterpretation; `To_String` and its kin are conversion calls.
            r"|\bnew[ \t\n]{1,80}(?:Ada\.)?Unchecked_Conversion\b"
            r"|(?<!function )(?<!procedure )\bTo_(?:String|Unbounded_String|Bounded_String|Wide_String|Wide_Wide_String"
            r"|Address|Pointer|Ada|C)[ \t]*\(",
            re.I,
        ),
        # panics_and_aborts (Error Exits): `raise` (exception propagation) and
        # `abort` (forceful task termination -- the schema's own
        # baseline definition lists "abort()" as a canonical example).
        "panics_and_aborts": re.compile(
            # #12170: the call forms of a raise, and the process-exit calls the contract names.
            r"\braise\b|\babort\b|"
            + _ada_call(r"Raise_Exception|Reraise_Occurrence|Abort_Task|OS_Exit")
            + r"|(?<!procedure )\bOS_Abort\b",
            re.I,
        ),
        # thread_sleeps (Sleeps & Timed Waits): the `delay` statement.
        # #12170: and arming a timing event, a timer (ruling 2026-12-11).
        "thread_sleeps": re.compile(r"\bdelay\b|" + _ada_call(r"Set_Handler"), re.I),
        # bitwise_ops: Interfaces' Shift_Left/Shift_Right, the only
        # spelling of a shift, and `xor` (unlike bare `and`/`or`, `xor` has no
        # short-circuit "and then"/"or else"-style logical variant in
        # Ada, so it's unambiguously the bitwise/boolean-parity
        # operator, not a branch-control keyword).
        "bitwise_ops": re.compile(
            # #12170: a rotate is a bit-manipulation library call and no site (ruling 2026-12-28). `and` / `or` / `not` are
            # modular operators only where an operand is visibly one: a based literal or an Unsigned_N conversion.
            r"\bShift_Left\b|\bShift_Right\b|\bShift_Right_Arithmetic\b|\bxor\b"
            r"|\b(?:and|or|not)\b(?=\s+(?:(?:2|8|16)#[0-9A-F_]{1,40}#|(?:Interfaces\.)?Unsigned_\d{1,3}\s*\())",
            re.I,
        ),
        # sync_locks: protected objects/types are Ada's built-in
        # monitor/mutex primitive. Intentionally overlaps concurrency.
        "sync_locks": re.compile(
            # #12170: waiting on or signalling a suspension object or a barrier, and the atomic operations and lock calls. A
            # lock's type and an `Atomic` aspect or pragma are declarations, not sites (rulings 2026-12-26).
            r"\bprotected\b|"
            + _ada_call(
                r"Suspend_Until_True|Wait_For_Release|Set_True|Set_False"
                r"|Atomic_(?:Test_And_Set|Clear|Load|Store|Exchange|Compare_And_Exchange)"
                r"|Atomic_(?:(?:Fetch_And_)?(?:Add|Subtract)|(?:Add|Subtract)_And_Fetch|Increment|Decrement)"
            )
            # `GNAT.Task_Lock` and the `GNAT.Semaphores` objects take no argument, so there is no `(`.
            + r"|\bTask_Lock\.(?:Lock|Unlock)\b|\.Seize\b"
            r"|(?:semaphore|mutex|(?<![a-z])(?:sem|lock))\w{0,30}\.Release\b",
            re.I,
        ),
        # immutability_locks (Immutability): the `constant` keyword.
        "immutability_locks": re.compile(r"\bconstant\b", re.I),
        # cleanup: Ada.Unchecked_Deallocation (the generic instantiated
        # to build a "Free" procedure) and Ada.Finalization/Finalize
        # (RAII-style teardown). Deliberately NOT paired with
        # Unchecked_Conversion in safety_bypasses above -- this mirrors
        # C's free()/dispose(), a normal cleanup action, not a type-
        # safety bypass.
        "cleanup": re.compile(
            # #12170: declaring Finalize releases nothing (contract C1). Closing a file, socket or directory search, giving
            # storage back to its pool and deleting a file or directory do.
            r"\bAda\.Unchecked_Deallocation\b|(?<!procedure )(?<!end )\bFinalize\b|\bAda\.Finalization\b|"
            + _ada_call(
                r"Close|Close_Socket|Close_Selector|End_Search|Deallocate|Deallocate_Subpool|Delete_File|Delete_Directory"
                r"|Delete_Tree"
            )
            + r"|\bAda\.Text_IO\.Delete\b",
            re.I,
        ),
        # encapsulation (Private Scope): the `private` keyword (package private parts,
        # private type declarations).
        "encapsulation": re.compile(r"\bprivate\b", re.I),
        # listeners: a task entry declaration -- the endpoint waiting to
        # receive an external call, before it's actually accepted
        # (events, above).
        # #12170: and attaching an interrupt handler, a signal handler (ruling 2026-12-26).
        "listeners": re.compile(r"\bentry\b|\bpragma[ \t]+Attach_Handler\b|" + _ada_call(r"Attach_Handler"), re.I),
        # test_skip: no native language/AUnit-standard skip primitive;
        # falls back to a comment-marker convention.
        "test_skip": re.compile(r"--[ \t]*(?:SKIP|SKIPPED|DISABLED)\b", re.I),
        # --- HYBRID DOMAIN SENSORS ---
        # auth_middleware (#3004): contract-level absence. Safety-critical /
        # embedded domain; no standard auth framework or privilege vocabulary --
        # any auth logic is bespoke identifiers this contract excludes.
        "auth_middleware": None,
        # serialization_parsing: GNATCOLL.JSON and XML/Ada (DOM/SAX).
        "serialization_parsing": re.compile(r"\bGNATCOLL\.JSON\b|\bDOM\.Core\b|\bInput_Sources\b", re.I),
        # regex_execution: GNAT.Regpat / GNAT.Regexp, GNAT's native
        # regex engines.
        "regex_execution": re.compile(r"\bGNAT\.Regpat\b|\bGNAT\.Regexp\b", re.I),
        # time_date_logic: Ada.Calendar / Ada.Real_Time.
        "time_date_logic": re.compile(r"\bAda\.Calendar\b|\bAda\.Real_Time\b|\bClock\b", re.I),
        # ipc_rpc_bridges: the Distributed Systems Annex (Annex E)
        # pragmas and PolyORB (Ada's CORBA-like ORB), used in real
        # distributed defense/aerospace Ada systems.
        "ipc_rpc_bridges": re.compile(
            r"\bpragma[ \t]+Remote_Call_Interface\b|\bpragma[ \t]+Remote_Types\b"
            r"|\bpragma[ \t]+Shared_Passive\b|\bPolyORB\b",
            re.I,
        ),
        # system_config_mutation (#3084): contract-level absence. safety-
        # critical/embedded domain; programs do not reconfigure host
        # infrastructure -- any tunable write is bespoke I/O this contract
        # excludes.
        "system_config_mutation": None,
    },
}
