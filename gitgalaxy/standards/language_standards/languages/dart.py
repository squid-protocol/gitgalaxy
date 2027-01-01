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
    CALLS_OUT_DART,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)

# #12170: a method declaration spelled like a call (`Future<void> delete() async {`), once its `(` is consumed.
_NOT_DECL_OPENED = r"(?![^()\n]{0,200}\)[ \t]*(?:async\*?[ \t]*)?(?:\{|=>))"
# #12170: type arguments between a name and its `(` (`fold<double>(`), nested one deep.
_TYPE_ARGS = r"(?:<(?:[^<>()\n;]|<[^<>()\n;]{0,60}>){1,80}>)?"
# #12170: analyzer suppressions are comments, counted from the raw text; the other arms consume strings and comments.
_DART_RAW_SUPPRESSIONS = (
    r"(?P<hit>//[ \t]*+ignore(?:_for_file)?:)[^\n]*"
    r"|'''(?s:.*?)(?:'''|\Z)|\"\"\"(?s:.*?)(?:\"\"\"|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)
# #12170: the power, root, exponential, logarithm and trigonometric functions and constants of dart:math (its min, max,
# Point and Rectangle are not scientific sites).
_DART_MATH = r"sqrt|pow|exp|log|sin|cos|tan|asin|acos|atan2?"

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_DART_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Dart 3.11 (Records, Patterns, Class Modifiers, Macros, FFI)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Dart sources.
    "extensions": [".dart"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Dart rarely uses extensionless configurations.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, pub package manifests, and analyzer configurations to anchor Flutter/Dart projects.
    "discriminators": [
        ".dart",
        "pubspec.yaml",
        "pubspec.lock",
        "analysis_options.yaml",
        ".metadata",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for standalone Dart scripting.
    "shebangs": ["dart"],
    # UPGRADED: Maps to Family 2 (Nested C)
    # Rationale: (CORRECTION) Like Swift and Rust, Dart officially supports nested multi-line
    # comments (/* /* */ */). Standard C parsing would prematurely terminate here causing geometry failure.
    "lexical_family": "standard_block",
    # #3597: `package:name/path.dart` is <the name package>/lib/path.dart; `dart:` is the
    # SDK. Neither ever falls to a name search.
    "import_package_scheme": "package:",
    # #10715: the package is the directory whose pubspec.yaml declares `name`; only an
    # undeclared name falls back to the path tail `name/lib/path.dart`.
    "imports_follow_pubspec_names": True,
    # A relative URI (`import 'src/client.dart'`) names a file beside the importer; the
    # same name repeats across a monorepo's packages.
    "imports_resolve_from_importer_dir": True,
    # #10718: a URI with no scheme means that one location. One naming no scanned file (a
    # generated `part 'x.g.dart'`, a file outside the repo) draws no edge, not a name search.
    "relative_imports_are_exact": True,
    "calls_out_receiver_types": True,  # #11127: core/receiver_types.py, DartIndex
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_DART,  # #3359 C1; #6454 `f<T>(x)`, `C<T?>()`
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "when",
                "final",
                "var",
                "Function",  # the function-TYPE keyword: `void Function(int)`
                # #3361: statement keywords here (`assert(x)`, a constructor's
                # `super(x)`); they left the global set because C's assert macro
                # and Python's super() ARE calls.
                "assert",
                "super",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes modern pattern guards (when) and null-coalescing.
        # #6097: `break`/`continue` are unconditional transfers, so they sit in structural_boundaries beside
        # `return` (branch_rule_contract.md, #2832), as in C.
        "branch": re.compile(
            # #8906: a ternary's `?` (whitespace before it, as dart format writes it) and `??`
            # count once. A nullable type `T?`, `?.`, `?..` and `?[` are not decisions. Known
            # undercount: an unspaced `a?b:c`.
            r"\b(if|else|switch|case|default|for|while|do|when)\b|\?\?|(?<=\s)\?(?![.\[?=])",
            re.I,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Captures parameters in function, method, and lambda signatures.
        # #1209: parameter-list span wrapped in its own capture group in
        # both alternatives (was only reachable via group(0), the whole
        # match including the name prefix) so detector.py's counter
        # isolates just "(...)" -- the whole-match fallback overcounted
        # every zero/one-arg signature by +1 the same way Python's did
        # (#1199). Name group added to the first alternative too, purely
        # so existing extraction tests keep passing.
        # #2309 (investigated, NOT fixed via this regex -- see detector.py's
        # dart branch instead): a bodyless (`;`-terminated) `this.`/`super.`-
        # forwarding constructor (`_DeleteTextAction(this.state, ...);`,
        # flutter/editable_text.dart:6353) reads 0 args because `func_start`
        # accepts a bare `;` terminator for these but this SEPARATE
        # `args`-counting regex never did. Adding `;` to the trailing
        # lookahead here was tried and reverted: `test_dart_args_invalid`
        # (`tests/extraction/languages/test_dart.py`) already asserts this
        # regex must NEVER match a bare call statement (`foo(x);`) --
        # `func_start`'s own Invocation Shield (#1221) doesn't apply here,
        # since this regex is also `.search()`ed over the whole function
        # `block` when dart supplies no `args_search_text` (true before
        # #2309's own detector.py fix), so a `;`-accepting version matches
        # the FIRST bare call statement inside a zero-paren declaration's own
        # body (e.g. `Rect get bounds { ... box.getTransformTo(null); ...
        # }`, wrongly borrowing 1 arg) just as readily as a real bodyless
        # ctor. Fixed instead via `args_count_override` in detector.py,
        # which counts the real parameter list directly for this one shape
        # without loosening this shared regex's own contract.
        "args": re.compile(
            r"(?!(?:if|for|while|switch|catch|case|when|return|throw|new)\b)\b(?<!["
            + ID_CONTINUE
            + r"])(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:[ \t\n]*<[^>]*>)?[ \t\n]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))(?=[ \t\n]*(?:\{|=>|:|async|sync))|(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))[ \t\n]*=>",
            re.I | re.M,
        ),
        # 3. structural_boundaries (Structural Keywords): structural boundaries. EXCLUDES access modifiers and const/final.
        "structural_boundaries": re.compile(
            r"\b(var|late|return|break|continue|yield|await|class|mixin|extension|enum|typedef|import|export|part|library|base|sealed|interface|macro)\b|=>",
            re.I,
        ),
        # 4. func_start (Executable Logic Anchors)
        # ReDoS clamped to {0,5}. Strict capture group and positive lookahead applied.
        # #1221: the trailing lookahead's parenthesized alternative
        # used to be a bare `\(` -- proof a `(` follows, nothing more
        # -- so a bare call statement at true line start (`next();`)
        # false-positive-matched as a method/function definition. Dart
        # has both a genuinely prefixed stub case that ends in bare
        # `;` with no `{`/`=>` anywhere (`external void
        # externalFunc();`, has a modifier + return type) and a
        # legitimate zero-prefix case (the bare constructor shape
        # `MyClass() {}`, no modifier and no return type) that always
        # reaches a real `{` anyway -- so, mirroring groovy's #1221
        # fix, this is split into three alternatives instead of one:
        # (A) has a modifier (static/external/abstract/covariant/
        # late), (B) has no modifier but has a return-type-shaped
        # prefix token -- both keep the original lenient lookahead
        # (bare `;` still allowed, since a real call statement never
        # carries a modifier or a return type), or (C) has neither --
        # must fully close its (non-nested, same bound as `args`)
        # parameter list and reach a real `=>`/`{`, never a bare `;`
        # (a bare call and a zero-prefix stub are otherwise
        # indistinguishable here, but dart's zero-prefix valid cases
        # are all constructors that always have bodies anyway, so this
        # loses no coverage).
        # =====================================================================
        # [ THE RETURN-TYPE BOUNDARY SHIELD (DART) ]
        # Issue #1417: The previous return-type token class `[\w<>\[\],?(){}]`
        # allowed `{`, `}`, `(`, `)` as valid literal characters. Combined with
        # lazy repetition, this let the return-type guess wander across a real
        # function's own parameter-list close and body-open `) {` and land on an
        # unrelated identifier deep inside the body (e.g. `Navigator.of`),
        # misreporting it as a phantom function definition.
        # FIX: Tightened the character class to `(?:[\w<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))`
        # to reject `{`/`}` entirely and only permit `(`/`)` if they are balanced.
        # This prevents the regex from crossing structural boundaries like `) {`.
        # =====================================================================
        "func_start": re.compile(
            r"^[ \t]*(?!(?:implements|with|extends)\b)(?:@["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*\b(?:\([^)]*\))?[ \t\n]*){0,5}"
            r"(?:"
            r"(?:(?:static|external|abstract|covariant|late)[ \t\n]+){1,5}"
            r"(?!(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,5}?)(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\())\b)"
            r"(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,4}?(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+(?<!,)[ \t\n]+))?"
            r"(?!(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\()|Function)\b)"
            r"(?:(?:(?P<getA>get)|set|factory|const)[ \t\n]+)?((?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|operator[ \t\n]+[^\s"
            + ID_CONTINUE
            + r"]+)"
            # #2462: one level of generic-argument nesting in the method's
            # own type-parameter list (`foo<T extends State<StatefulWidget>>()`)
            # -- a bare `<[^>]*>` stops at the inner `>` and the whole
            # generic method is missed.
            r"(?=[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>[ \t\n]*)?(?:\(|=>|\{|(?(getA);|(?!))))"
            r"|"
            r"(?:(?:static|external|abstract|covariant|late)[ \t\n]+){0,5}"
            r"(?!(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,5}?)(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\())\b)"
            r"(?:(?!\?[ \t\n]+(?:get|set|factory|["
            + ID_START
            + r"]))(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,4}?(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+(?<!,)[ \t\n]+)))"
            r"(?!(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\()|Function)\b)"
            r"(?:(?:(?P<getB>get)|set|factory|const)[ \t\n]+)?((?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|operator[ \t\n]+[^\s"
            + ID_CONTINUE
            + r"]+)"
            r"(?=[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>[ \t\n]*)?(?:\(|=>|\{|(?(getB);|(?!))))"
            r"|"
            # #2308 item 1: `implements`/`with` added to every occurrence of this
            # keyword-exclusion list (all 8, shared verbatim across all 4
            # alternatives). The outermost `(?!(?:implements|with|extends)\b)`
            # guard at this regex's very start only rejects a match that STARTS
            # on one of these keywords -- it doesn't stop the return-type-prefix
            # token loop below from swallowing one of them as an ordinary interior
            # token when the match starts on an earlier line instead (e.g. a
            # multi-line `class Foo extends Base\n    with\n        MixinA,\n
            # MixinB\n    implements SomeInterface {` header, where a match
            # starting on `MixinB`'s own line can consume `implements` as its
            # final "return-type" token and land on `SomeInterface` as a phantom
            # function name). Confirmed via flutter/editable_text.dart:2480's
            # `EditableTextState ... implements AutofillClient {` header.
            # Deliberately does NOT add `extends` here -- already confirmed unsafe
            # in this same investigation (#2072 item 1): `extends` also appears
            # inside a generic method's own type-parameter bound
            # (`pushNamed<T extends Object?>(...)`), which this token loop cannot
            # distinguish from a bare class-header continuation without real
            # bracket-depth tracking. A class header that continues via a bare
            # `extends` on its own line (rare -- `extends` is almost always
            # attached to the same line as `class Foo`) can still slip through;
            # left as a known, documented residual limitation rather than risk
            # breaking the far more common generic-bound pattern.
            # #2071: this zero-prefix branch's lookahead used to accept a bare
            # `=>` unconditionally (no `get` required) and validated a preceding
            # "parameter list" with a naive, non-balanced-paren `\([^)]*\)` --
            # together these made Dart 3 switch-expression arms (`Pattern =>
            # result,`, including bare `_ => result,`) and ordinary call
            # statements with a lambda argument (`obj.method((x) => ...)`, whose
            # nested `)` satisfied the naive paren check) false-positive-match as
            # function/getter definitions. Dart's real grammar has no
            # parameterless `=> expr` construct without an explicit `get`, so the
            # bare-arrow alternative is now gated the same way the bare `;`
            # alternative already is via `(?(getC)...)`. The paren alternative now
            # reuses the SAME balanced-paren pattern the `args` rule and this
            # regex's own return-type-prefix groups already use elsewhere, and
            # rejects a parameter list that opens with `:` (only valid in Dart's
            # object-destructuring patterns, e.g. `StatefulElement(:final T
            # state) => state,` -- never a real parameter list).
            r"(?!(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,5}?)(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\())\b)"
            r"(?!(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\()|Function)\b)"
            r"(?:(?:(?P<getC>get)|set|factory|const)[ \t\n]+)?((?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|operator[ \t\n]+[^\s"
            + ID_CONTINUE
            + r"]+)"
            r"(?=[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>[ \t\n]*)?(?:\((?!\s*:)(?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)[ \t\n]*(?:async\*?|sync\*)?[ \t\n]*(?:=>|\{|:)|(?(getC)=>|(?!))|\{))"
            r"|"
            r"(?!(?:(?:(?:["
            + ID_CONTINUE
            + r"<>\[\],.?]|\((?:[^()]|\([^()]*\))*\))+[ \t\n]+){0,5}?)(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\())\b)"
            r"(?!(?:class|mixin|enum|extension(?![ \t\n]*[(<])|typedef|implements|with|in|on|if|for|while|switch|catch|try|finally|case|when|assert|return|throw|new|var|final|const(?![ \t\n]+(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\.)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*(?:<[^>]*>[ \t\n]*)?\()|Function)\b)"
            r"(?:const[ \t\n]+)?(_?["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)?)"
            # #2308 item 2 / #2462: this alternative originally required
            # `this.`/`super.` inside the parens. A bodyless DEFAULT/named
            # constructor with an EMPTY parameter list (`ClassName();`,
            # `ClassName.foo();` -- e.g. flutter/semantics.dart's
            # `ChildSemanticsConfigurationsResultBuilder();`) has neither and
            # never matched. The lookahead now also accepts whitespace-only
            # parens -- but that form is shape-identical to a bare zero-arg
            # call statement (`FlutterTimeline.finishSync();`,
            # `SystemNavigator.selectSingleEntryHistory();`), so detector.py's
            # dart branch gates the empty-paren case on real brace-depth
            # tracking: it's kept only when the name's leading segment is the
            # nearest brace-enclosing class/mixin/enum -- true for a real
            # constructor, never for a call statement. The `this.`/`super.`
            # form stays regex-only (unambiguous on its own).
            r"(?=[ \t\n]*(?:<[^>]*>[ \t\n]*)?\((?:[ \t\n]*|[^)]*(?:this\.|super\.)[^)]*)\)[ \t\n]*;)"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # =====================================================================
        # [ THE VERTICAL MODIFIER & INHERITANCE SHIELD (DART) ]
        # Dart allows modifiers to stack (e.g., `abstract base mixin class`)
        # and extends/implements declarations that broke the rigid trailing lookahead.
        # FIX: Grouped the class modifiers into a bounded set `(?:(?:abstract|sealed|base|interface|final|macro)[ \t\n]+){0,5}`.
        # Upgraded all internal spaces to `[ \t\n]+` to jump vertical gaps, and
        # swapped the rigid lookahead for an optional non-capturing inheritance
        # group `(?:[ \t\n]+(?:extends|implements|with).*?)?` to handle inheritance paths.
        # =====================================================================
        "class_start": re.compile(
            r"^[ \t]*(?:@[" + ID_CONTINUE + r".]+\b(?:\([^)]*\))?[ \t\n]*){0,5}"
            r"(?:(?:abstract|sealed|base|interface|final|macro|mixin)[ \t\n]+){0,5}"
            r"(?:class|mixin|enum|extension(?:[ \t\n]+type(?:[ \t\n]+const)?)?|extension)[ \t\n]+(?:/\*.*?\*/[ \t\n]*)?(["
            + CAPITAL
            + r"_]["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]+(?:extends|implements|with)[ \t\n]+["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"_<>, \t\n]*)?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards): Null safety boundaries, type assertions, and required parameters.
        # BUG FIX: `@immutable` and `@mustCallSuper` both start with `@`
        # (non-word), so the shared leading \b could only fire when a
        # word char immediately preceded the `@` -- never true for how
        # annotations are actually written (always preceded by
        # whitespace or a line start). Both never matched at all.
        # (`!is` is a separate, harmless case: it still "matches" via
        # the bare `is` alternative catching its own tail as a
        # substring, so it isn't a functional miss -- left as-is.)
        "safety": re.compile(
            r"\b(?:try|catch|finally|on\s+["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|assert|required|late|is|!is|SafeArea)\b"
            # #12170: `?.` with its dot escaped: any `x?` followed by a character (`String? token`, a ternary) was a hit
            r"|@immutable|@mustCallSuper|\?\?|\?\.(?!\d)"
            # #12170: a guarded zone, an async handler, an argument check and an isolate's error listener
            r"|\brunZonedGuarded\b[^(\n]{0,40}\(|\.(?:catchError|onError)[ \t]*"
            + _TYPE_ARGS
            + r"\(|\b(?:RangeError\.check\w{1,30}|ArgumentError\.checkNotNull|addErrorListener)[ \t]*\(",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: sound null safety or static analysis)
        "safety_bypasses": re.compile(
            r"!\s*[;,\n)\.\]]|\bdynamic\b|//\s*ignore(?:_for_file)?:\s*[" + ID_CONTINUE + r"]+"
            # #12170: an FFI pointer reinterpreted or made from an integer, an empty `catch` body, a no-op `catchError`
            r"|(?:[pP]tr|[pP]ointer)\w{0,10}\.cast[ \t]*(?:<|\()|\bPointer[ \t]*"
            + _TYPE_ARGS
            + r"\.fromAddress[ \t]*\("
            r"|\bcatch[ \t\n]{0,20}\([^()\n]{0,80}\)[ \t\n]{0,40}\{[ \t\n]{0,200}\}"
            r"|\.catchError[ \t]*\([ \t\n]{0,40}\([^()\n]{0,80}\)[ \t]*(?:async[ \t]*)?\{[ \t\n]{0,200}\}"
        ),
        # 8. danger: High-Risk Execution. Process killers and catastrophic exit commands.
        # #2878 contract C5: `exitCode` is a property that records a code; it ends nothing.
        # #12170: `exit` is the call, not a name; a spawned program, code loaded at run time and a native library are the
        # contract's other forms.
        "high_risk_execution": re.compile(
            r"(?<![.$\w])exit[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\bProcess\.(?:killPid|run|runSync|start)\b|\bIsolate\.spawnUri\b"
            r"|\bDynamicLibrary\.(?:open|process|executable)[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|\.delete(?:Sync)?[ \t]*\([ \t\r\n]*recursive[ \t]*:[ \t]*true\b"
        ),
        # 9. io: I/O & Network Boundaries. Disk, Network, WebSockets, and Uri parsing (Includes legacy CERN triggers).
        "io": re.compile(
            # #2841 contract C1: these are case-sensitive type names; re.I
            # made prose `file` a hit.
            r"\b(File|Directory|HttpClient|HttpServer|ServerSocket|WebSocket|Uri\.parse|HtmlDocument|HttpRequest|HttpResponse|HTRequest|Nexus|ENQUIRE)\b"
            # #12170: standard input, sockets, the read / write calls of a file reached through a variable, package:http and a
            # SQL statement sent to a database
            r"|\bstdin\.(?:readLineSync|readByteSync|transform|listen|pipe)\b|\b(?:Secure|Raw)?Socket\.(?:connect|startConnect)[ \t]*\("
            r"|\bRawDatagramSocket\.bind[ \t]*\("
            r"|\.(?:readAs(?:String|Bytes|Lines)|writeAs(?:String|Bytes))(?:Sync)?[ \t]*\(|\.open(?:Read|Write)[ \t]*\("
            r"|\bhttp\.(?:get|post|put|patch|delete|head|read|readBytes)[ \t]*\(|\.raw(?:Query|Insert|Update|Delete)[ \t]*\(",
        ),
        # 10. api (Public / Exported Surface). Exposed visibility (Lack of _ prefix) and routing decorators.
        # BUG FIX #2730 (api contract), two halves:
        #  * `@pragma` is a compiler hint (`@pragma('vm:prefer-inline')`),
        #    not a visibility marker -- 34 of the crucible corpus's 174
        #    matches were pragmas. Dropped.
        #  * Dart's primary public surface is a TOP-LEVEL function whose name
        #    does not start with `_`, which none of the remaining
        #    alternatives could see (they count class-like declarations and
        #    `export` directives), so a library of free functions measured 0.
        #    Added at column 0: a top-level declaration is unindented, while
        #    every method and nested function sits inside a body. The leading
        #    negative lookahead keeps statement and declaration keywords out
        #    of the return-type slot, and `[A-Za-z]` on the name keeps Dart's
        #    `_`-prefixed private convention excluded.
        "api": re.compile(
            r"\b(export|part\s+of)\b|@(Route|Get|Post|Mapping|visibleForTesting)\b|"
            r"^[ \t]*(?:class|mixin|enum|extension|typedef)\s+(?![_])(?!_)[" + ID_START + r"][" + ID_CONTINUE + r"]*|"
            r"^(?!(?:import|export|part|library|class|mixin|enum|extension|typedef|abstract|final|const|var|late|external|covariant|static|return|if|for|while|switch|do|try|catch|throw|new|assert|case|default|break|continue|yield|await|async|with|implements|extends|on|in|is|as|super|this|null|true|false)\b)"
            r"(?:void|[" + ID_START + r"$][" + ID_CONTINUE + r"$]*(?:<(?:[^<>]|<[^<>]*>){0,100}>)?\??(?:\[\])?)[ \t]+"
            r"(?:get[ \t]+|set[ \t]+)?(?!_)[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*[(<]",
            re.I | re.M,
        ),
        # 11. flux: State Mutation. State mutation (setState and reactive collection mutators).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `setState`/`notifyListeners`/`markNeedsBuild` are the framework's write sites.
            # A statement also starts after `=>`, `if (...)`, `else`, `return` and `case x:`.
            r"(?:^|[;{}]|=>|\belse\b|\breturn\b|\bdefault:|\bcase\b[^\n:?;]{0,80}:"
            r"|\b(?:if|while)[ \t]*\((?:[^\n()]|\([^\n()]{0,80}\)){0,200}\))[ \t]*"
            # `({this.x = 0, ...})` is a default value, not a write.
            r"(?!(?<=\{)this\.)"
            r"[" + ID_START + r"$][" + ID_CONTINUE + r"$]*"
            r"(?:!?\??\.[" + ID_START + r"$][" + ID_CONTINUE + r"$]*|[!?]{0,2}\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|~/|<<|>>>?|\?\?)?=(?![=>])"
            # `x = name {` ends a constructor initializer list; a trailing comma is an
            # initializer-list entry, enum member or named argument, not a statement.
            r"(?![ \t]*(?!const\b)[" + ID_START + r"$][" + ID_CONTINUE + r"$]*[ \t]*\{[ \t]*$)"
            r"(?!(?:[^\n()]|\([^\n()]{0,120}\)){0,300},[ \t]*$)"
            # cascade writes `..x = v`, `..[i] = v`
            r"|(?<!\.)\.\.(?!\.)(?:[" + ID_START + r"$][" + ID_CONTINUE + r"$]*|\[[^\]\n]{0,80}\])"
            r"(?:!?\??\.[" + ID_START + r"$][" + ID_CONTINUE + r"$]*|[!?]{0,2}\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|~/|<<|>>>?|\?\?)?=(?![=>])"
            # `??=` writes wherever it sits, including a declaration's initializer
            r"|\?\?="
            # pattern assignment `(a, b) = ...`
            r"|^[ \t]*\([" + ID_CONTINUE + r"$., \t]{1,200}\)[ \t]*=(?![=>])"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
            # a `void setState(` line declares the method, it does not call it
            r"|(?<!void )\b(?:setState|notifyListeners|markNeedsBuild)\s*\("
            # `x.add(Duration(...))` is DateTime arithmetic, which returns a new value
            r"|\.(?!add\([ \t]*(?:const[ \t]+)?Duration\b)"
            r"(?:add|addAll|addEntries|addFirst|addLast|insert|insertAll|remove|removeAll|removeAt"
            r"|removeFirst|removeLast|removeWhere|removeRange|retainAll|retainWhere|setAll|setRange"
            r"|fillRange|clear|update|updateAll|putIfAbsent|sort|shuffle)\s*\("
            # #12170: a ByteData field write, and a field written through a mirror
            r"|\.set(?:Uint|Int|Float)(?:8|16|32|64)[ \t]*\(|[mM]irror\w{0,20}\.setField[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code or dead widgets.
        "dead_code": re.compile(
            # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a bare `class|mixin Name [extends ...]`), not just
            # the keyword.
            commented_keyword_statement(
                "class|mixin|void|if|for|while|print|Widget|return",
                extra=r"(?:(?<=class)|(?<=mixin))[ \t]+(?-i:[A-Z])\w*(?:[ \t]+(?:extends|with|implements|on)\b[^\n]{0,200})?[ \t]*(?m:$)",
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc: Structured Documentation. dartdoc annotations and structured comments.
        # BUG FIX #2672: `/**`, `///` and the doc tags (`@param`, `@return`)
        # were independent alternatives, so one doc comment counted doc
        # proportional to its tag density. Block form first (bounded
        # 0,15000 chars non-greedy span, the #2658 shape), then the
        # line-marker form so `/// @param x` is one hit per line, not two;
        # bare tags stay last so a tag outside any doc comment still
        # counts. No corpus movement -- the rosetta corpus only plants one
        # of {marker, tag} for this language.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|@param|@return"),
        # 14. test: Testing & Assertions. Flutter test frameworks and standard expect/verify markers.
        "test": re.compile(
            # #2852 contract C3: bare test/group matched ordinary identifiers (a predicate parameter, a loop
            # variable); a test-case declaration is the call with its description string
            r"\b(?:testWidgets|setUp|tearDown|pumpWidget|pumpAndSettle|find\.(?:byType|text|byKey))\b|\b(?:test|group)\s*\(\s*['\"]|\b(?:expect|verify|when)\s*\("
            # #12170: package:test's other hooks, checks and unconditional failure, and the framework named in an import
            r"|\b(?:setUpAll|tearDownAll|addTearDown|expectLater|verifyNever|verifyInOrder|blocTest)\b[^(\n]{0,60}\("
            r"|(?<![\w$.])(?<!void )fail[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\bimport[ \t]+['\"]package:(?:test|flutter_test|mockito|mocktail|integration_test)/"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Event Loop primitives (Future, Stream, Isolate).
        # BUG FIX: `sync\*` ended on `*` (non-word) inside the shared
        # trailing \b group -- the generator-function modifier
        # `sync* { ... }` never matched (no bare "sync" alternative
        # exists to mask it, unlike `async*`, which happened to still
        # match via the bare "async" alternative catching it as a
        # substring). Pulled both `\*`-suffixed forms out for
        # consistency.
        "concurrency": re.compile(
            # #12170: the site that starts, schedules or awaits work, as javascript's: a type name (`Future<User> f`, a port)
            # does none of it.
            r"\b(?:async|await)\b|\bsync\*"
            r"|\bFuture\.(?:wait|any|delayed|microtask|sync|value|error|forEach|doWhile)\b|\bStream\.(?:periodic|fromFutures?|fromIterable|multi)\b"
            r"|\bIsolate\.(?:run|spawn|spawnUri)\b|(?<!class )\b(?:Future|Completer)" + _TYPE_ARGS + r"(?:\.sync)?\("
            r"|(?<!class )\bTimer(?:\.(?:periodic|run))?[ \t]*\(|(?<![\w$.])(?<!void )(?:scheduleMicrotask|unawaited)[ \t]*\("
            r"|(?<![\w$.])compute[ \t]*\(" + _NOT_DECL_OPENED + r"|\.(?:then|whenComplete)[ \t]*" + _TYPE_ARGS + r"\("
        ),
        # 16. ui_framework: UI / View Components. Flutter Component trees and DOM nodes (Includes TBL triggers).
        # #2899: re.I dropped -- flutter's types are exact-case, and the fold made
        # `widget`/`text` inside prose strings count.
        "ui_framework": re.compile(
            r"\b(Widget|BuildContext|StatefulWidget|Scaffold|Container|Text|HtmlElementView|RichText|Hyperlink|SGML|HyperText|Browser)\b"
            # #12170: the app's entry, a state change, a widget construction, navigation, dialogs and inherited look-ups
            r"|(?<![\w$.])(?<!void )(?:runApp|setState|show(?:Dialog|ModalBottomSheet|BottomSheet|MenuS?|DatePicker|TimePicker|GeneralDialog|CupertinoDialog))[ \t]*"
            + _TYPE_ARGS
            + r"\("
            r"|(?<!class )\b(?:MaterialApp|CupertinoApp|AppBar|Column|Row|Stack|Center|Padding|Align|Expanded|Flexible|Positioned|SizedBox|Wrap|Card"
            r"|ListView|GridView|PageView|CustomScrollView|SingleChildScrollView|ListTile|SafeArea|Icon|Image|TextField|TextFormField"
            r"|(?:Elevated|Text|Outlined|Icon|FloatingAction|Filled)Button|GestureDetector|InkWell|Drawer|TabBar|TabBarView|BottomNavigationBar"
            r"|(?:Animated|Layout|Stream|Future|Value[Ll]istenable)Builder|CircularProgressIndicator|CustomPaint|AlertDialog|SnackBar|Checkbox|Switch|Slider)"
            r"(?:\.(?:builder|separated|count|extent|custom|asset|network|file|memory|all|adaptive|icon|extended|expand|shrink|fill))?[ \t]*\("
            r"|\bNavigator\.(?:of|push\w{0,30}|pop\w{0,20}|canPop|maybePop)[ \t]*"
            + _TYPE_ARGS
            + r"\(|\b(?:Theme|MediaQuery|ScaffoldMessenger)\.of[ \t]*\("
        ),
        # 17. closures: Closures / Anonymous Functions. Fat-arrows and anonymous function blocks.
        # BUG FIX (ReDoS): `[^)]*` was unbounded. Confirmed quadratic
        # scaling (0.011s/0.045s/0.179s/0.713s/2.85s for n=5k/10k/20k/
        # 40k/80k -- ~4x per doubling) against an adversarial run of
        # unclosed `(` characters: at each of the ~n candidate `(`
        # start positions, the unbounded class scans to the end of the
        # string looking for a `)` that never appears, backtracking
        # across the whole remaining length -- O(n) work at each of
        # O(n) positions. Bounded to `{0,300}`, the same fix shape used
        # elsewhere in this sweep.
        # #2898: the paren-block arm matched `if (...) {` and every parameter list
        # (3282 crucible hits). An anonymous function's list sits in expression
        # position -- directly after `(`/`,`/`=`/`:`/`[` -- a statement keyword's never does.
        # #8906: the `=>` of a declaration (named function, getter, operator, switch arm) is its
        # own body, not an anonymous callable: `=>` counts only after an expression-position list.
        "closures": re.compile(
            r"(?:^|(?<=[,(=:\[?])|(?<=\breturn))\s*\(\s*[^)]{0,300}\)\s*(?:async\*?|sync\*?)?[ \t]*(?:\{|=>)"
        ),
        # 18. globals: Global / Shared State. Static class fields and environmental bindings.
        # BUG FIX (#2651): Anchored to true column-0 (no indentation) to prevent
        # function-local var/const declarations from being incorrectly counted as globals.
        # #2859 (contract C1: scope, not mutability): `static var` is the mutable
        # class-static binding and `late final` at column 0 is a top-level program
        # binding -- both are program-scope declarations the #2858 rule did not yet
        # see. Added beside the existing `static final`/`static const` forms.
        "globals": re.compile(
            r"\b(static\s+(?:final|const|var)|Platform\.environment|window\.|Zone\.current)\b|^(?![ \t])(?:final|const|var|late[ \t]+final)\s+["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t]*=",
            re.I | re.M,
        ),
        # 19. decorators: Decorators / Annotations. Annotations applied to methods/classes.
        "decorators": re.compile(r"@[" + ID_START + r"$][" + ID_CONTINUE + r"$]*(?:\([^)]*\))?"),
        # 20. generics: Generics / Type Parameters. Parameterized collections and generic classes.
        "generics": re.compile(r"<\s*[A-Z][^>]*>"),
        # 21. comprehensions: Iterators / Comprehensions. Collection for/if and functional pipelines.
        "comprehensions": re.compile(
            # #2898: the `{` arm matched statement blocks (`{ if (...)`) -- a set/map
            # literal's brace sits in expression position (after =/,/(/:/[), a block's
            # never does. `[` needs no guard: it can't open a code block.
            r"\[\s*(?:for|if)\s*\([^)]*\)|(?:^|(?<=[=,(:\[]))\s*\{\s*(?:for|if)\s*\([^)]*\)|\.(?:map|where|reduce|fold|expand|every|any"
            # #12170: the siblings, each with optional type arguments
            r"|forEach|whereType|firstWhere|lastWhere|singleWhere|indexWhere|asyncMap|asyncExpand)\s*"
            + _TYPE_ARGS
            + r"\("
        ),
        # 22. scientific: Numerical / Compute Libraries. math.pi, typed binary arrays, and Matrix4 vectors.
        "scientific": re.compile(
            r"\b(Float64List|Float32List|Int32List|Uint8List|Vector2|Vector3|Matrix4)\b"
            # #12170: dart:math judged by function (ruling 2026-12-28), prefixed or bare, and its import
            r"|(?<![\w$.])[mM]ath\.(?:(?:"
            + _DART_MATH
            + r"|Random)\b|pi\b|e\b|ln2\b|ln10\b|log2e\b|log10e\b|sqrt2\b|sqrt1_2\b)"
            r"|"
            + bare_math_call(_DART_MATH)
            + r"|(?<![\w$.])Random(?:\.secure)?[ \t]*\(|\bimport[ \t]+['\"]dart:math['\"]"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Reflection, Native Bridges, and code generation markers.
        # #8862: `reflect` counts only as a call (`reflect(x)`), not the word in a string or comment.
        "reflection_metaprogramming": re.compile(
            # #12170: dart:mirrors' other calls, a member read, written or invoked through a mirror, and `Function.apply`
            r"\b(?:reflectType|currentMirrorSystem|MirrorSystem\.\w{1,20}|Function\.apply)[ \t]*\("
            r"|[mM]irror\w{0,20}\.(?:getField|setField|invoke|invokeGetter|invokeSetter|newInstance|delegate)[ \t]*\(|"
            r'\b(MethodChannel|EventChannel|dart:mirrors|reflectClass|noSuchMethod|dart:js_interop)\b|\breflect\s*\(|part\s+[\'"][^\'"]+\.(?:g|freezed)\.dart[\'"]',
            re.I,
        ),
        # 24. import: Dependency Inclusions. Dependency resolution and library partitions.
        "import": re.compile(r'^[ \t]*(?:import|export|part|part\s+of)\b\s*[\'"][^\'"]+[\'"]', re.M),
        # #3660: a conditional import's alternatives are real, platform-selected
        # imports too -- `import 'stub.dart' if (dart.library.io) 'io_client.dart'`.
        # The third branch takes each `if (...) 'uri'` right after a closing quote
        # (the previous URI's); a collection-`if` in code (`['a', if (c) 'b']`)
        # always has a comma there, so it never matches. Bounded, one condition.
        # #10718: only a URI names a file. The legacy `part of my_lib;` names a library by name, and
        # the library's own `part 'x.dart';` already draws the edge.
        "_dependency_capture": re.compile(
            r"(?:^|[ \t;{}])(?:import|export|part(?:[ \t\n]+of)?)\b[ \t\n]*['\"]([^'\"]+)['\"]"
            r"|(?<=['\"])[ \t\n]{1,40}if[ \t\n]*\([^()\n]{1,120}\)[ \t\n]*['\"]([^'\"\n]+)['\"]",
            re.M,
        ),
        # 25. ownership: Authorship indicators.
        # #2882 contract: C2 `Copyright:` out; @author joins; the keyed line needs its marker or a capitalised tag (a `owner:` named argument is not one, C1)
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags and architecture specs.
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit|RFC|W3C|CERN|TBL|ENQUIRE)[^\]]{0,300}\]|\b(?:Tim\s+Berners-Lee|WorldWideWeb|HyperText\s+Proposal)\b",
            re.I,
        ),
        # 31. ssr_boundaries: View Horizon. shelf/Serverpod response handlers.
        # BUG FIX: `Router\(\)` ends on `)` -- shared trailing \b never
        # fired. Never matched.
        "ssr_boundaries": re.compile(
            r"\b(?:shelf|dart_frog|Serverpod|Response\.(?:ok|internalServerError)|RequestContext|Handler|Serve|renderHtml)\b"
            r"|Router\(\)"
            # #12170: Jaspr's client directive and server render, and the template engines' render calls
            r"|@client\b|\brenderComponent[ \t]*\(|\.renderString[ \t]*\(|\bres(?:ponse)?\.render[ \t]*\([ \t]*['\"]"
            r"|\.getTemplate[ \t]*\([^()\n]{1,120}\)\.render[ \t]*\(",
            re.I,
        ),
        # 32. events: Pub/Sub Network. Stream subscriptions and broadcast observables.
        "events": re.compile(
            r"\b(StreamController|EventBus|Subject|BehaviorSubject|PublishSubject|EventEmitter|BlocProvider|notifyListeners)\b"
            # #12170: a DOM event dispatched, a broadcast channel opened, an event fired on a bus or put on a sink
            r"|\.dispatchEvent[ \t]*\(|\bBroadcastChannel[ \t]*\(|\b\w{0,20}bus\.fire[ \t]*\(|\.sink\.add[ \t]*\(",
            re.I,
        ),
        # 33. dependency_injection: Inversion of Control. GetIt, Provider, and Injectable markers.
        # BUG FIX: `@injectable` starts with `@` (non-word), so the
        # shared leading \b could only fire when a word char
        # immediately preceded the `@` -- never true for how
        # annotations are actually written. Never matched at all.
        "dependency_injection": re.compile(
            r"\b(?:GetIt\.I|GetIt\.instance|Provider\.of|ConsumerWidget|ref\.watch|ref\.read|Injector)\b|@injectable",
            re.I,
        ),
        # 34. macros
        "macros": None,  # #12095: dart never shipped macros (https://dart.dev/go/macros); `@freezed` / `@JsonSerializable` are annotations, which `decorators` counts. Stated absence.
        # 35. pointers: Memory Map. dart:ffi bridging to native memory space.
        # #11125: case-sensitive type names: the word "opaque" in a doc string or `opaque: false` is not a pointer.
        "pointers": re.compile(r"\b(?:Pointer|NativeFunction|Opaque|IntPtr|UintPtr|nullptr|addressOf)\b"),
        # 36. memory_alloc: Manual Memory Management. Allocators bypassing the GC.
        "memory_alloc": re.compile(
            # #12170: `malloc.free` releases, cleanup's alone (ruling 2026-12-29); a typed-data buffer, a sized list and an
            # allocator's call request (ruling 2026-12-27)
            r"(?i:\b(?:ffi\.Allocator|malloc\.allocate|calloc\.allocate|Arena|using\s*\(\s*\(Arena)\b)"
            r"|\b(?:U?[iI]nt(?:8|16|32|64)(?:Clamped)?List|Uint(?:8|16|32|64)(?:Clamped)?List|Float(?:32|64)List|ByteData)[ \t]*\("
            r"|\bList" + _TYPE_ARGS + r"\.filled[ \t]*\(|(?<![\w$.])(?:malloc|calloc)[ \t]*" + _TYPE_ARGS + r"\("
            r"|[aA]lloc(?:ator)?\.allocate[ \t]*" + _TYPE_ARGS + r"\("
        ),
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics (Structured logs).
        "telemetry": re.compile(
            r"\b(developer\.log|Logger|log|FirebaseCrashlytics|Sentry)\.(?:info|error|warn|severe|debug|trace|recordError)\b|\bdart:developer\b"
            # #12170: package:logging's levels on a logger-named receiver, dart:developer's log and timeline, and the
            # OpenTelemetry span calls javascript counts (#12194)
            r"|(?<![\w$])_?\w{0,20}log(?:ger)?\.(?:finest|finer|fine|config|warning|shout|wtf|fatal|log)[ \t]*\(|\bdeveloper\.log[ \t]*\("
            r"|\bTimeline\.(?:startSync|finishSync|instantSync|timeSync)[ \t]*\("
            r"|\.(?:startSpan|startActiveSpan|recordException)[ \t]*\(|\b\w{0,20}span\.(?:setAttributes?|addEvent|setStatus)[ \t]*\(",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        "debug_prints": re.compile(
            r"\b(print|debugPrint)\s*\("
            # #12170: the console streams (ruling 2026-12-27) and Flutter's stack print
            r"|\bstd(?:out|err)\.(?:write|writeln|writeAll|writeCharCode)[ \t]*\(|\bdebugPrintStack[ \t]*\(",
            re.I,
        ),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit casting.
        "explicit_casts": re.compile(
            r"\bas\s+["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|\(\s*["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*\s*\)\s*["
            + ID_START
            + r"$]"
            # #12170 (rulings 2026-12-27 and 2026-12-28): a cast to a lower-case type; text parsed to a number, a boolean or a
            # date; the `to..` conversions; a collection built from another
            r"|\bas[ \t]+(?:int|double|num|bool|dynamic)\b"
            r"|(?<![\w$.])(?:int|double|num|bool|BigInt|DateTime|Uri)\.(?:parse|tryParse)[ \t]*\("
            r"|\.to(?:String|Int|Double|List|Set|BigInt)[ \t]*\("
            r"|(?<![\w$.])(?:List|Set|Map|Queue|HashMap|HashSet|LinkedHashMap)"
            + _TYPE_ARGS
            + r"\.(?:from|of|castFrom)[ \t]*\("
            r"|(?:[pP]tr|[pP]ointer)\w{0,10}\.cast[ \t]*(?:<|\()"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w$])(?:utf8|ascii|latin1|systemEncoding)\.(?:encode|decode)[ \t]*\(|\bUtf8(?:En|De)coder\([^()\n]{0,60}\)\.convert[ \t]*\("
            r"|\.transform[ \t]*\([ \t\r\n]*(?:const[ \t]+)?(?:(?:utf8|ascii|latin1|systemEncoding)\.(?:en|de)coder\b|Utf8(?:En|De)coder\()"
            r"|\bString\.fromCharCodes?[ \t]*\(|\.codeUnits\b"
            # #12203: a code unit, a typed-data copy, an enum by name, a re-typed view, a number rounded to an int or written
            # in a radix, and the map conversions. `jsonDecode` is serialization and `toStringAsFixed` formats: neither is a site
            r"|\.(?:codeUnitAt|toRadixString)[ \t]*\(|\.values\.byName[ \t]*\("
            r"|(?<![\w$.])(?:Ui|I)nt(?:8|16|32|64|8Clamped)List\.fromList[ \t]*\(|(?<![\w$.])Float(?:32|64)List\.fromList[ \t]*\("
            r"|\.cast" + _TYPE_ARGS + r"[ \t]*\([ \t]*\)|\.(?:round|floor|ceil|truncate|toMap|asMap)[ \t]*\([ \t]*\)"
            r"|(?<![\w$.])(?:Map|HashMap|LinkedHashMap|SplayTreeMap)"
            + _TYPE_ARGS
            + r"\.(?:fromEntries|fromIterables?)[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort) Aborting context.
        "panics_and_aborts": re.compile(
            # #12170: calls and statements: `exitCode = 1` records a code and ends nothing (#2878 C5). package:test's `fail(` stops
            # the running test (ruling 2026-12-11).
            r"\b(?:throw|rethrow)\b|\bProcess\.killPid\b|\bError\.throwWithStackTrace[ \t]*\("
            r"|(?<![\w$.])(?<!void )(?:exit|fail)[ \t]*\(" + _NOT_DECL_OPENED
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) (Forced waits/delays).
        "thread_sleeps": re.compile(
            r"\b(sleep|delay|setTimeout|setInterval)\s*\("
            # #12170: a delayed future and the timers (rulings 2026-12-11 and 2026-12-28)
            r"|\bFuture"
            + _TYPE_ARGS
            + r"\.delayed[ \t]*\(|(?<!class )\bTimer(?:\.periodic)?[ \t]*\(|\bStream"
            + _TYPE_ARGS
            + r"\.periodic[ \t]*\(|\bRx\.timer[ \t]*\(",
            re.I,
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8866: a `>>` closing a generic list is not a shift.
        "bitwise_ops": re.compile(
            r"(?<!&)&(?!&)|(?<!\|)\|(?!\|)|<<|(?:(?<=[\s)\]])>>>?|(?<=\w)>>>?(?=\w))|\^|~(?!=|/)"
        ),
        # 44. sync_locks (Resource Management & Stability) Coordinated threading.
        # #12170: calls, not a lock's name, type or creation (owner ruling 2026-12-26). A `Completer` completes a future.
        "sync_locks": re.compile(
            r"\.[ \t]*(?:synchronized|protect|protectRead|protectWrite|acquireRead|acquireWrite|withResource)[ \t]*\("
            r"|(?:[lL]ock|[mM]utex|[sS]em(?:aphore)?)\w{0,40}\.[ \t]*(?:acquire|release|lock|unlock|lockSync|unlockSync)[ \t]*\("
        ),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability.
        # BUG FIX: `@immutable` starts with `@` (non-word), so the
        # shared leading \b could only fire when a word char
        # immediately preceded it -- never true for how annotations are
        # actually written. Never matched at all.
        "immutability_locks": re.compile(
            r"\bconst\b|@immutable", re.I
        ),  # #2772 C1: `final` is dart's ordinary binding choice; `const` is the restricted compile-time form
        # 46. cleanup (Resource Cleanup / Teardown) Resource release.
        "cleanup": re.compile(
            r"\b(?<!void )(dispose|close|cleanup|cancel|drop|free)\s*\("
            # #12170: the teardown region, a socket destroyed, a file or directory removed (its only arguments)
            r"|\bfinally[ \t\n]{0,20}\{|\.destroy[ \t]*\(|\.delete(?:Sync)?[ \t]*\([ \t]*(?:\)|recursive[ \t]*:)",
            re.I,
        ),  # #2888 C1: `void dispose() {` declares
        # 47. encapsulation Scope hiding (Underscore prefix).
        # #2766: declaration-position only -- the `_` marker is part of the
        # identifier, so the bare-word form counted every usage. `@private` dropped
        # (not a dart/meta annotation); @protected kept (non-public intent marker).
        "encapsulation": re.compile(
            # The var/final arm requires `= `/`;` right after the name so `final
            # _Type publicName` (a private-TYPE usage) doesn't count; the method arm
            # excludes statement keywords so `return _call(...)` doesn't.
            r"@protected\b|\b(?:class|enum|mixin|extension|typedef)[ \t]+_[" + ID_CONTINUE + r"$]+"
            r"|^[ \t]*(?!return\b|await\b|yield\b|throw\b|case\b)(?:static[ \t]+)?(?:["
            + ID_CONTINUE
            + r"<>,\[\]$?]+[ \t]+){1,3}_["
            + ID_CONTINUE
            + r"$]+[ \t]*[=;(]",
            re.M,
        ),
        # 48. listeners (Event Listeners / Observers) Waiting for state broadcasts.
        # BUG FIX: `on\(` ends on `(` (non-word), so the shared trailing
        # \b could only fire when a word char immediately followed --
        # never true for the common real call shape `on('event', ...)`,
        # where a quote follows the paren.
        "listeners": re.compile(
            r"\bon\(|\b(?:addEventListener|subscribe|watch|useEffect|listen)\b"
            # #12170: a listenable's and an isolate's listeners, a subscription's handlers, a handler property assigned
            r"|\.(?:addListener|addStatusListener|addOnExitListener|addErrorListener)[ \t]*\(|\.onData[ \t]*\(|\b\w{0,30}sub(?:scription)?\.on(?:Error|Done)[ \t]*\("
            r"|\bFlutterError\.onError[ \t]*=(?!=)(?![ \t]*null\b)",
            re.I,
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX: `@Ignore` starts with `@` (non-word), so the shared
        # leading \b could only fire when a word char immediately
        # preceded it -- never true for how annotations are actually
        # written. Never matched at all.
        "test_skip": re.compile(
            r"(?i:@Ignore|\b(?:test\.skip|t\.Skip|xit)\b)"
            # #12170: package:test's own forms: the `skip:` argument after a test's body, `markTestSkipped(`, and `Skip` as a
            # library annotation or a platform's value
            r"|\}[ \t\n]{0,40},[ \t\n]{0,40}skip:(?![ \t]*(?:false|null)\b)|(?<!void )\bmarkTestSkipped[ \t]*\(|(?<![\w$.])Skip[ \t]*\("
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Dart Specifics) ---
        # auth_middleware (#3004): Firebase/Google sign-in (flutter's dominant
        # auth surface) and JWT verification, instance-anchored.
        "auth_middleware": re.compile(
            r"\bFirebaseAuth\.instance\.(?:signIn|signOut|createUser)[" + ID_CONTINUE + r"]*\("
            r"|\bGoogleSignIn\("
            r"|\bJWT\.verify\("
        ),
        "serialization_parsing": re.compile(
            r"\b(jsonDecode|jsonEncode|json\.decode|json\.encode|Utf8Decoder|Utf8Encoder)\b"
            # #12170: a configured or streamed JSON codec, package:yaml and package:xml
            r"|\bJson(?:En|De)coder(?:\.withIndent)?[ \t]*\([^()\n]{0,60}\)\.convert[ \t]*\(|\bjson\.(?:en|de)coder\b"
            r"|(?<![\w$.])loadYaml(?:Documents?|Stream)?[ \t]*\(|\bXmlDocument\.parse[ \t]*\("
        ),
        "regex_execution": re.compile(
            r"\b(RegExp\s*\()|\.(hasMatch|allMatches|stringMatch|firstMatch|matchAsPrefix|replaceAllMapped|replaceFirstMapped|splitMapJoin)\b"
        ),
        # BUG FIX: `Duration\s*\(` ends on `(` (non-word), so the shared
        # trailing \b only fired when a word char immediately followed
        # -- true for the common named-argument form (`Duration(seconds:
        # 5)`) but not for the zero-argument form (`Duration()`), where
        # `)` (non-word) follows and the boundary fails.
        "time_date_logic": re.compile(
            # #12170: timers are thread_sleeps' (ruling 2026-12-28). A date built, parsed, formatted, shifted to another zone or
            # subtracted; `difference` / `add` / `subtract` need a receiver named like a date (a Set has `difference` too).
            r"\bDateTime\.now\b|\bStopwatch\b|\bDuration\s*\("
            r"|(?<![\w$.])DateTime(?:\.(?:utc|timestamp|parse|tryParse|fromMillisecondsSinceEpoch|fromMicrosecondsSinceEpoch))?[ \t]*\("
            r"|\.to(?:Iso8601String|Utc|Local)[ \t]*\(|(?<![\w$.])DateFormat(?:\.\w{1,30})?[ \t]*\("
            r"|(?:At|[tT]ime|(?<![uU]p)[dD]ate|\b[nN]ow)\.(?:difference|add|subtract)[ \t]*\("
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(Isolate\.spawn|ReceivePort|SendPort|Process\.run|Process\.start|HttpClient)\b"
            # #12170: dart:ffi bindings, sockets, a child's stdin pipe, Flutter's platform channels and gRPC
            r"|\bDynamicLibrary\.(?:open|process|executable)[ \t]*\(|\.lookup(?:Function)?[ \t]*<|\b(?:Method|Event|BasicMessage)Channel[ \t]*"
            + _TYPE_ARGS
            + r"\("
            r"|\.invoke(?:List|Map)?Method[ \t]*"
            + _TYPE_ARGS
            + r"\(|\b(?:Secure|Raw)?Socket\.connect[ \t]*\(|\b(?:Secure|Raw)?ServerSocket\.bind[ \t]*\("
            r"|\bRawDatagramSocket\.bind[ \t]*\(|[sS]ocket\.(?:send|add|write|writeln)[ \t]*\(|\.stdin\.(?:write|writeln|add)[ \t]*\(|\bClientChannel[ \t]*\("
        ),
        # system_config_mutation (#3084): contract-level absence. application/UI
        # framework layer; no host-configuration vocabulary of its own.
        "system_config_mutation": None,
    },
}
