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
    BLOCK_SYNTAX_TYPE_NAME,
    C_FAMILY_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)
from .c import (
    _C_CONCURRENCY_CALLS,
    _C_CONVERSION_GUARD,
    _C_CONVERSIONS,
    _C_DEBUG_PRINTS,
    _C_ENCODING_CALLS,
    _C_FATAL_CALLS,
    _C_LISTENER_CALLS,
    _C_MATH_FUNCS,
    _C_NOT_CONSOLE,
    _C_PROJECT_ASSERTS,
    _C_RAW_SUPPRESSIONS,
    _C_REFLECTION_CALLS,
    _C_RELEASE_CALLS,
    _C_RISK_CALLS,
    _C_SERIALIZATION,
    _C_SYNC_CALLS,
    _C_TELEMETRY,
)

# #12170: where a cast may open. Not after a name (`f(int) x`, `if (e) return`: C's #9433 guard), not the return type of a method
# line (`- (NSString *)name`), and after a selector's colon only inside a send: a parameter (`foo:(int)x {`) reaches its `{` or `;`
# with no `]`.
_OBJC_CAST_HEAD = (
    r"(?:(?<![\w:])(?<![\w:][ \t])(?<!^[-+])(?<!^[-+][ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bcase[ \t])"
    r"|(?:(?<=:)|(?<=:[ \t]))(?=\([^;{}]{0,300}\]))"
)
_OBJC_CAST_WORDS = r"(?:(?:const|volatile|struct|union|enum|unsigned|signed|long|short|__bridge(?:_transfer|_retained)?|__kindof)[ \t]++){0,4}"
_OBJC_TYPE = r"[" + ID_START + r"][" + ID_CONTINUE + r"]*+[ \t]*+(?:<[^()\n]{1,120}>[ \t]*+)?"
_OBJC_POINTER_CAST = (
    _OBJC_CAST_HEAD
    + r"\([ \t]*+"
    + _OBJC_CAST_WORDS
    + _OBJC_TYPE
    + r"(?:const[ \t]++)?\*{1,3}+[ \t]*+(?:const[ \t]*+)?\)(?=[ \t]*+["
    + ID_CONTINUE
    + r"$&*(\[@\"])"
)

# #10128 (contract C1): words `calls_out` reads that are no invocation. Block-syntax type names (shared with C), then:
# a later selector keyword after an argument that ends in `]` (`decodeObjectOfClass:[NSSet class] forKey:k`,
# `delegates:@[] error:&e`: the receiver branch of `calls_out` takes that `]` for a receiver's closer; only the
# FIRST keyword is the selector's call), an availability annotation (`API_AVAILABLE(ios(10.0))`, whose platform
# entries look like calls) and the `__typeof` operator. A nested receiver (`[[a b] c:x]`) keeps its selector:
# its `[` follows a `[`, not a `:`.
# Two more members of the same class: the same later keyword after a SUBSCRIPT argument (`setValue:h[k]
# forHTTPHeaderField:k`, `intoBuffer:&b[i] maxLength:n`: the base follows a `:`, a receiver `[arr[0] foo:1]`
# does not), and the ownership / storage words before `__typeof` (`__weak __typeof(self) w = self;`: blanking
# `__typeof` alone leaves `__weak (`, a new false call).
# And the `in` of a for-in loop before a parenthesised collection (`for (id v in (NSArray *)x)`): it follows the loop
# variable, so `for (i = in(x);` stays a call. The whole `for (... in` is blanked; the collection is still read.
# The variable's declaration may hold parentheses nested two deep (`__typeof(a) v`, a block type `void (^b)(void)`),
# and holds no `=`, which a C-style loop's initializer does.
_NON_CALL_WORDS = re.compile(
    BLOCK_SYNTAX_TYPE_NAME.pattern + r"|:\s*(?:@?\[(?:[^\[\]]|\[[^\[\]]{0,120}\]){0,200}\]"
    r"|(?:[&*]\s*)?["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]*(?:\s*(?:\.|->)\s*["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]*){0,4}"
    r"(?:\[(?:[^\[\]]|\[[^\[\]]{0,60}\]){0,100}\]){1,4})\s+(?P<mask>[" + ID_START + r"][" + ID_CONTINUE + r"]*)(?=\s*:)"
    r"|\b(?:[A-Z][A-Z0-9]*_){0,3}(?:AVAILABLE|UNAVAILABLE|DEPRECATED)(?:_[A-Z0-9]+){0,4}\s*"
    r"\((?:[^()]|\([^()]*\)){0,200}\)"
    r"|(?<![" + ID_CONTINUE + r"])(?:(?:__weak|__strong|__unsafe_unretained|__autoreleasing|__block|__unused"
    r"|const|volatile|static|register)\s+){0,4}__typeof(?:__)?(?=\s*\()"
    r"|(?<![" + ID_CONTINUE + r"])for\s*\((?:[^;(){}\[\]=]|\((?:[^;(){}=]|\([^;(){}=]{0,80}\)){0,100}\)){0,200}?"
    r"(?<=[" + ID_CONTINUE + r"*>)])\s{1,80}in(?=\s*\()"
)

_DICT_RECEIVER_RE = re.compile(r"\[[ \t\r\n]*@\{")
_DICT_RECEIVER_SPAN = 6000  # a dictionary literal longer than this keeps its old reading


def _rewrite_objc_literal_receivers(text: str) -> str:
    """#10128: a message sent to a dictionary literal, `[@{ k: v } mutableCopy]`, has a `}` where a receiver's closer
    belongs, so `calls_out` read no selector. The literal's outer braces become the brackets of an array literal
    (same length; its contents, and any send inside them, are untouched), which `calls_out` already reads as a
    receiver. Only a `{` that follows `[@` is touched: a `}` before `default:` or `else` stays a brace."""
    if "@{" not in text and "@ {" not in text:
        return text
    chars = None
    for m in _DICT_RECEIVER_RE.finditer(text):
        open_at = m.end() - 1
        depth = 0
        end = min(len(text), open_at + _DICT_RECEIVER_SPAN)
        for i in range(open_at, end):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    # a send needs a selector after the closer: `} word` then `]` or `:`
                    if _SEND_AFTER_LITERAL_RE.match(text, i + 1):
                        if chars is None:
                            chars = list(text)
                        chars[open_at] = "["
                        chars[i] = "]"
                    break
    return "".join(chars) if chars is not None else text


# #3641: possessive runs (consecutive classes are disjoint): linear, same matches
_SEND_AFTER_LITERAL_RE = re.compile(r"[ \t\r\n]++[" + ID_START + r"][" + ID_CONTINUE + r"]*+[ \t\r\n]*+[\]:]")

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Objective-C 2.0 (ARC) & Modern Runtime",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources, Objective-C++ files (.mm), and shared C/C++ headers.
    "extensions": [".m", ".mm", ".h"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Objective-C executes natively on Apple platforms; no extensionless configurations exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: The ultimate defense against MATLAB. Apple UI components and Xcode project files act as massive gravity anchors.
    "discriminators": [
        ".m",
        ".mm",
        "project.pbxproj",
        ".storyboard",
        ".xib",
        ".xcworkspace",
        "Podfile",
        "Cartfile",
    ],
    # #377: the symmetric counterpart to matlab's disqualifiers above -- heavy
    # presence of MATLAB's own ecosystem anchors elsewhere in the repo is
    # direct evidence AGAINST an ambiguous .m file being Objective-C.
    "disqualifiers": [".mat", ".fig", ".mlx", "project.prj"],
    # EXECUTION SIGNATURES: Compiled natively via LLVM/Clang; no shebangs exist.
    "shebangs": [],
    "internal_discriminator": re.compile(
        r'^[ \t]*#import\s+[<"][^>"]+\.h[>"]|'
        r"^[ \t]*@(?:interface|implementation|protocol|property|class)\b|"
        # #4546: Foundation-only headers -- an NS_ENUM/NS_ASSUME_NONNULL macro, a
        # FOUNDATION_EXPORT, or a NSString-style pointer declaration -- are Objective-C
        # with no `@interface` or `#import` anywhere in them.
        r"^[ \t]*(?:NS_ASSUME_NONNULL_BEGIN|FOUNDATION_EXPORT|UIKIT_EXTERN|APPKIT_EXTERN)\b|"
        r"\bNS_(?:ENUM|OPTIONS|CLOSED_ENUM|SWIFT_NAME|REFINED_FOR_SWIFT)\s*\(|"
        r"\bNS(?:String|MutableString|Array|MutableArray|Dictionary|MutableDictionary|Object|Error|Data|URL)\s*\*",
        re.M,
    ),
    # #4546: the shared `.h` extension. Objective-C is Tier-2 proven by the
    # `internal_discriminator` above or it is not a candidate for these extensions in
    # the Tier-3 lexical scan: its broad call/branch rules otherwise outscore C and
    # C++ on any macro-heavy API header (SDL/GL/Vulkan) that has no ObjC marker.
    "extensions_needing_discriminator": [".h"],
    # UPGRADED: Maps to Family 1 (Standard C-Style)
    # Rationale: Uses standard '//' for line-level literature and '/*' '*/' for blocks.
    "lexical_family": "standard_block",
    # #3553: `#import "x.h"` is searched in the importing file's own directory first
    # (network_risk_sensor.py tries dirname(importer)/x.h before a name search).
    "imports_resolve_from_importer_dir": True,
    "imports_follow_macro_includes": True,  # #10716: `#include HDR` through the file\'s `#define HDR "x.h"`
    # import-graph precision: an include names a file LITERALLY. An extensionless one
    # (`<chrono>`, `<ostream>`, `<QString>`) is a file with no extension, never a
    # same-stem `chrono.h` (fmt's own header), so the resolver matches it exactly.
    "include_names_file_literally": True,
    # #10718: `@import UIKit.UIView` names a submodule, never the header `UIView.h`.
    "dots_are_part_of_the_name": True,
    # #5639: `calls_out` groups are (C callee, receiver chain, selector); the detector keeps the receiver as the
    # send's qualifier (`self`, `super`, `obj.view`; a nested or call receiver is `<expr>`).
    "calls_out_message_receivers": True,
    # #10706: a local or parameter declared `Helper *h` types the send `[h assist]` (receiver_types.objc_receiver_types).
    "calls_out_receiver_types": True,
    # #10128: `(*fp)(x)` calls through a pointer (detector `_open_deref_calls`). A top-level helper flag.
    "calls_out_deref_callees": True,
    # #12170: c's comment pragmas (`// NOLINT`)
    "raw_directive_rules": {"safety_bypasses": re.compile(_C_RAW_SUPPRESSIONS)},
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #5639: three capture groups. Group 1 is a C call
        # `name(`; `@selector(` / `@synchronized(` are directives, not calls (`@` lookbehind).
        # Group 3 is a message send's selector (group 2 its receiver), by its FIRST keyword (`[obj set:a withB:b]` ->
        # `set`; later keywords are arguments, not calls): the word after the receiver and
        # before `]` or `:`. The receiver is a name chain (`self`, `obj.view`, `p->q`), with an
        # optional cast before it, or a closed nested send or call (`] sel`, `) sel]`).
        # `@selector(name:)` is a reference to a selector, not a send, so it records nothing.
        "calls_out": re.compile(
            r"(?<![" + ID_CONTINUE + r"@])\b([" + ID_START + r"][" + ID_CONTINUE + r"]*)(?=\s*\()"
            r"|(?:\[\s*(?:\([^()\[\]]{0,80}\)\s*)?"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*"
            r"(?:\s*(?:\.|->)\s*[" + ID_START + r"][" + ID_CONTINUE + r"]*){0,8})"
            r"\s+|\]\s*|\)\s+(?=[" + ID_START + r"][" + ID_CONTINUE + r"]*\s*\])"
            # #10128: a property of a send's result as receiver, `[[w foo:s].receiptID isEqual:d]`
            r"|\]\s*\.\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\s*\.\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*){0,3}\s+"
            # #10128: a boxed literal receiver: a shielded `@"str"` (`""`), `@YES` / `@NO`, `@12` / `@1.5`
            r"|\[\s*(?:\"\"|@(?:YES|NO|true|false)\b|@-?[0-9][0-9A-Za-z_.]*)\s+)"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*)(?=\s*[\]:])"
            # Group 4: a keyword send to a call receiver (`[f(x) a:1]`). It consumes only the `[` (the lookahead
            # reads the call's balanced one-level argument list), so `f(` is still recorded as a C call.
            r"|\[(?=\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\s*\((?:[^()\[\]]|\((?:[^()\[\]]|\([^()\[\]]*\))*\)){0,120}\)"
            r"\s+([" + ID_START + r"][" + ID_CONTINUE + r"]*)\s*:)"
        ),
        "_calls_out_rewrite": _rewrite_objc_literal_receivers,  # #10128: `[@{...} sel]`
        "_calls_out_masked_blocks": _NON_CALL_WORDS,  # #10128: block types, later selector keywords, annotations
        # #3645: `throw` is a keyword here; #10128: inline assembly calls nothing, and `[X self]` is a send
        "_calls_out_ignore": frozenset({"throw", "asm", "__asm__", "__asm", "_asm", "volatile", "__volatile__"}),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: Decisions that split flow. Includes Obj-C specific @try/@catch blocks.
        # BUG FIX: @try/@catch/@finally were inside the shared \b(...)\b
        # group. \b requires a word/non-word transition, but `@` is
        # non-word, so the leading \b could never match once `@` was
        # preceded by anything else non-word (a space, line start) --
        # meaning these 3 alternatives never actually matched real code.
        # #2545: `return` removed from branch -- was phantom-counting every early-return
        # method as a branch with no real decision point. C, objc's own base language,
        # doesn't count `return` either (though it does count `goto`, kept here to match).
        # `return` moves to `structural_boundaries` below instead, matching the convention
        # java/c/rust/go/csharp/kotlin/apex/powershell/zig all use -- not just deleted,
        # since objc had no other rule tracking it. Corpus impact: objective-c branch 18
        # (planted 3, +260%) -> exact.
        "branch": re.compile(r"\b(if|else|switch|case|default|for|while|do)\b|\?"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments). Captures method parameters (colons), C-style args, and Blocks (^).
        "args": re.compile(
            # =====================================================================
            # [ THE GHOST ARGS & BLOCK SHIELD (OBJECTIVE-C) ]
            # Objective-C functions look like standard C functions. The previous regex
            # `\b[a-zA-Z_]\w*\s*\([^)]*\)\s*(?:\{|;)` hallucinated `if (a) {` as a function.
            # FIX: Injected `(?!(?:if|for|while|switch|catch|return)\b)` to block control flow.
            # =====================================================================
            # #1209: branch 1 (keyword-message selectors) now captures
            # the WHOLE repeated `label:(Type)name label:(Type)name ...`
            # span in one group instead of matching just the FIRST
            # segment on its own -- the old single-segment match had no
            # way to represent "this method takes 2+ parameters" at all
            # (no commas exist in this syntax to count), so every
            # multi-param method silently undercounted to 1 regardless of
            # its real arity, and the unanchored single-segment form
            # could even false-match a `:(Type)` cast expression sitting
            # inside a DIFFERENT method's body. detector.py's
            # `_count_colon_selector_segments` counts the real parameter
            # count from this span by counting top-level `:`
            # occurrences (one per segment) instead of commas. Branches
            # 2/3 (Blocks and plain C-style functions) get the same
            # capture-group treatment as every other C-family language.
            #
            # #1335: the `(Type)` cast used to be REQUIRED after every
            # `label:`, so older, still-valid untyped keyword-message
            # style (`- back:sender`, defaulting to `id`, common in
            # 1990s NeXTSTEP-era code -- language-crucible/data/
            # objective-c/worldwideweb/HyperManager.m has ~20 of these
            # in one file) matched zero segments here and silently
            # undercounted to args=0. Added a SECOND, separate
            # alternative for this shape rather than loosening the
            # existing typed one in place -- the original
            # `(?:label)?:(Type)name` (label optional, type mandatory)
            # stays completely unchanged (every pre-#1335 valid/invalid
            # case for it is untouched), and the new
            # `label:name` (label MANDATORY, no type) alternative is
            # additive. The label is mandatory here specifically because
            # every real keyword-message parameter has one -- this loses
            # no real match, only narrows what an untyped segment can be.
            #
            # This still can't structurally tell a real untyped param
            # (`back:sender`) apart from a body-only lookalike with the
            # exact same shape -- a goto label followed by a statement
            # (`label: statement;`) or a ternary's true-branch read as a
            # label (`cond ? isOn : isOff`, "isOn" here IS a syntactically
            # valid label) -- because those are lexically identical to a
            # real untyped parameter; no local, bounded regex can
            # distinguish them without knowing it's inside a method
            # signature already. That's WHY this alternative is safe only
            # because detector.py's `_slice_by_braces` now bounds the
            # whole `args` search to the method's own signature text for
            # objc specifically (never the body), making a body-only
            # lookalike structurally unreachable in the real pipeline --
            # see `_calculate_block_metrics`'s `args_search_text` param
            # and tests/core_engine/test_detector.py's
            # test_objectivec_args_body_lookalikes_excluded_by_signature_bound.
            # In ISOLATION (the regex alone, as the adversarial test
            # gauntlet in tests/extraction/languages/test_objectivec.py
            # exercises it) these lookalikes DO still match -- a
            # documented, pipeline-shielded limitation, the same shape as
            # the pre-existing comment/string-lookalike one just below in
            # this same file's test suite.
            #
            # #2773: both arms were counting CALL SITES, not declared
            # parameters -- `args` counts the parameters a callable
            # DECLARES (docs/args_rule_contract.md), and a call consumes a
            # parameter surface rather than publishing one. Measured over
            # the code stream of language-crucible/data/objective-c
            # (worldwideweb), classified against a tree-sitter `objc`
            # parse of the same stream: 378 hits, only 101 of them real
            # declarations (26.7% precision).
            #   * The colon-selector arm matched every Objective-C MESSAGE
            #     SEND -- `[store setVersion:ANCHOR_CURRENT_VERSION]`,
            #     `[list objectAt:i]` -- because a send is lexically
            #     identical to the untyped `label:name` parameter shape
            #     (#1335). 120 of the 277 false hits, plus 3 ternaries
            #     (`cond ? MIN_HEIGHT : maxY`) and both `@interface
            #     Anchor:Object` superclass colons. Fixed by requiring the
            #     span to lead with a real method-declaration head,
            #     `^[-+]` plus an optional return type -- the one context
            #     a keyword-message SIGNATURE can appear in and a send
            #     never can (a send always leads with `[`). This also
            #     closes the string-literal hole the issue asked for a
            #     negative test on: prism strips comments, but not
            #     strings, so `@"status: ok"` used to be an `args` hit.
            #   * The plain C arm accepted ANY `name(...)` followed by
            #     `{`/`;`, so every bare call statement -- `free(conn);`,
            #     `abort();`, `printf("...", x);` -- scored an argument.
            #     146 of the false hits. Fixed by demanding the same
            #     structural proof c/cpp's own args rules demand: the
            #     parameter list must OPEN with a type token, and (unlike
            #     c/cpp, which stop at the type) that type must be
            #     followed by a parameter NAME or a `*`/`&` -- without the
            #     name requirement `StrAllocCopy(Address, tag);` still
            #     read as typed, since `Address` satisfies the PascalCase
            #     typedef fallback all three rules share.
            # After both: 378 -> 101 hits, 100 of them real declarations
            # (the 101st is a method definition tree-sitter itself
            # mis-parses). The only real declaration dropped is
            # `page_width()` -- an empty parameter list, i.e. no parameter
            # surface to count, exactly as c/cpp already treat it.
            # arm 1 -- a keyword-message method SIGNATURE: the `-`/`+` lead (with
            # func_start's own optional macro/`__attribute__` prefix and an optional
            # `(return type)`) is what separates a declaration from a message send.
            r"^[ \t]*(?:[A-Z_0-9]+[ \t]+|__attribute__[ \t]*\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)[ \t]+)*"
            r"[-+][ \t\n]*(?:\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)[ \t\n]*)?"
            r"((?:(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,80}[ \t\n]*)?:\s*\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*"
            r"|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,80}[ \t\n]*:\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*)+)|"
            # arm 2 -- a block literal's own parameter list, `^(int x){ ... }`.
            r"\^[ \t]*(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\s*)?(\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\))|"
            # arm 3 -- a plain C function declaration/definition. The parameter list
            # must open with a type token AND that token must be followed by a
            # parameter name or a `*`/`&`, which is what makes it a declaration
            # rather than a call whose first argument happens to be capitalised.
            r"(?!(?:if|for|while|switch|catch|return|sizeof)\b)\b(?<!["
            + ID_CONTINUE
            + r"])(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)[ \t\n]*"
            r"(\(\s*(?:(?:const|volatile|__strong|__weak|__unsafe_unretained|_Nullable|_Nonnull)\s+)*"
            r"(?:void\s*\)|(?:int|char|void|float|double|long|short|unsigned|signed|struct|enum|union"
            r"|id|BOOL|SEL|IMP|Class|instancetype|_*["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|[a-z_]["
            + ID_CONTINUE
            + r"]*_t|[a-z_]["
            + ID_CONTINUE
            + r"]*)(?!["
            + ID_CONTINUE
            + r"])"
            r"[ \t\n]*[*&]*[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[^)(]|\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\))*\)))"
            r"[ \t\n]*(?:\{|;)",
            re.M,
        ),
        # Which `args` capture-group index represents an objc
        # keyword-message colon-selector span (routes to
        # `_count_colon_selector_segments` in detector.py rather than
        # the generic comma/whitespace counters) -- see the comment on
        # `args` above. Leading underscore excludes this from the
        # structural-signal scan loop, same convention as haskell's
        # `_args_arrow_count_groups`.
        "_args_colon_selector_groups": {1},
        # 3. structural_boundaries (Structural Keywords). Structural boundaries defining interface, implementation, and memory types.
        # BUG FIX: the 8 @-prefixed alternatives never matched -- same
        # \b-before-@ shape as branch's fix above.
        # #2545: `return` added here (moved out of `branch` above) -- matches the
        # java/c/rust/go/csharp/kotlin/apex/powershell/zig convention of tracking `return`
        # as a structural boundary, not a branch.
        "structural_boundaries": re.compile(
            r"@(interface|implementation|protocol|end|synthesize|dynamic|class|import)\b|\b(typedef|struct|enum|union|__block|__weak|__strong|return|break|continue|goto)\b"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic.
        # The Critical Fix: Compiled with re.M and optional return types for TBL / NeXTSTEP syntax
        # #1336: injected a "not a function" shield -- `(?!(?:if|for|...)\b)` -- right before
        # the C-style alternative's (?:type-token)+ loop. Without it, this alternative already
        # matched bare two-token call/return statements like `return foo(x);` (any single
        # leading word satisfies the loop as a fake "return type") -- previously "harmless"
        # only because detector.py's brace-only fallback silently dropped the match when no
        # `{` followed nearby, but a `{` from unrelated later code (e.g. a neighboring
        # `@interface` block's own ivar-list braces) could still get wrongly attributed as
        # this phantom "function"'s body. `_slice_by_braces`'s objc branch now explicitly
        # detects and rejects the bodyless-`;` case for this alternative (prototypes have no
        # body to score, so they're out of func_start's scope, not a recall gap) instead of
        # falling through to that blind forward search -- this shield is what makes a bare
        # statement safe to have reach that rejection path at all, rather than being
        # misidentified as a genuine prototype. Blocks exactly the same control-flow-keyword
        # set `branch` above already treats as non-function-starting, so real prototypes
        # (`extern void foo(T x);`, whose leading token is always a type/modifier, never a
        # keyword) are unaffected.
        "func_start": re.compile(
            r"^[ \t]*(?:[A-Z_0-9]+\s+|__attribute__\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s+)*[-+][ \t\n]*(?:\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)[ \t\n]*|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]+){1,3})?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=[ \t\n]*(?:__attribute__\s*\([^()]*(?:\([^()]*\)[^()]*)*\)|\([^)]*\)|[A-Z_0-9])*[ \t\n]*[:\{;]|$)|"
            r"^[ \t]*(?:(?:static|inline|extern|__attribute__\s*\([^()]*(?:\([^()]*\)[^()]*)*\)|template\s*<[^>]*>)[ \t\n]+)*"
            r"(?!(?:if|for|while|switch|return|else|case|default|do|break|continue|goto|sizeof|catch)\b)"
            r"(?:(?:(?:\b(?<!["
            + ID_CONTINUE
            + r"])["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"])|extern\s+\"C\")[ \t\n]*(?:\*[ \t\n]*)*)+|(?=(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*::[ \t]*)+~?["
            + ID_START
            + r"]))"
            # #5639: an ObjC++ out-of-line member (`bool Cls::Method()`, `Cls::Cls()`, `Cls::~Cls()`) names its
            # last component; a qualifier needs no return type before it (constructor / destructor).
            r"(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*::[ \t]*)*(~?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=[ \t\n]*\()",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines OO boundaries.
        # #11125 (ABAP IMPLEMENTATION precedent): an `@implementation` fills in a type already declared,
        # and a category / class extension `@interface A (Cat)` / `A ()` reopens one: neither declares a type.
        "class_start": re.compile(
            r"^[ \t]*@\s*(?:interface|protocol)(?:\\?\s)+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=(?:\\?\s)*(?:[:<{/\n]|$))"
            # #11125: ObjC is a C superset, and the contract (C1) names a struct, union and enum: a tagged one
            # counts at its body (`struct Name {`, `typedef enum Name : int {`); a use (`struct Name *p;`), a forward
            # declaration or a tag-less body (`typedef struct {...} T;`) does not. The name is group 2 here.
            r"|^[ \t]*(?:typedef[ \t]+)?(?:struct|union|enum)[ \t]+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=[^;(){}=,*]{0,120}\{)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards): ARC memory qualifiers and Cocoa/NeXT assertions.
        # BUG FIX: @try/@catch/@finally never matched -- same \b-before-@
        # shape as branch's fix above.
        # C4: bare nil is every null literal. C1: NSError is a type name. ARC qualifiers stay: zeroing weak refs are a runtime crash-prevention mechanism (C5 note).
        "safety": re.compile(
            r"@(try|catch|finally)\b|\b(__weak|__strong|__auto_type|NSAssert|NSParameterAssert)\b"
            # #12170: a type or capability test before use, the `?:` fallback, bounded copies and asserts (c's arms), a crash handler
            r"|(?<!\))\b(?:isKindOfClass|isMemberOfClass|respondsToSelector|conformsToProtocol):|\?[ \t]?:(?!:)"
            r"|\b(?:strlcpy|strlcat|strncpy|strncat|snprintf|static_assert|assert|NSCAssert|NSCParameterAssert|NSSetUncaughtExceptionHandler)[ \t]*\("
            r"|" + _C_PROJECT_ASSERTS
        ),
        # 7. safety_bypasses (Unsafe Constructs: __unsafe_unretained, id, void*, dynamic selectors)
        # BUG FIX: `void\s*\*` (trailing \b after a literal `*`) and
        # `performSelector:` (trailing \b after a literal `:`) only
        # matched when immediately followed by another non-word char
        # (rare -- an identifier or `@selector(...)` almost always
        # follows in real code). Dropped the trailing \b for both;
        # also dropped the now-redundant "performSelector:withObject:"
        # alternative, since "performSelector:" already matches as its
        # prefix (alternation tries left-to-right and returns first hit).
        "safety_bypasses": re.compile(
            r"\b(__unsafe_unretained|unsafe_unretained|id)\b|void\s*\*|performSelector:|!\s*[;,\]\)\.]|#pragma\s+clang\s+diagnostic\s+ignored"
            # #12170: c's arms (an unchecked pointer cast, the unbounded string calls), and an empty handler
            r"|(?<![\w.>])(?:strcpy|strcat|sprintf|gets|alloca)[ \t]*\(|@catch[ \t]*\([^()\n]{0,100}\)\s{0,20}\{\s{0,40}\}|"
            + _OBJC_POINTER_CAST,
            re.M,
        ),
        # 8. danger: High-Risk Execution. Process killers.
        # #2878 contract C1b: system( and NSTask run a program (c parity; call form, C2).
        "high_risk_execution": re.compile(
            # #12170: c's calls (`exit(`, not `&exit`), and an implementation swapped under a live class
            r"\bNSTask\b|\bmethod_(?:exchangeImplementations|setImplementation)[ \t]*\(|"
            + _C_RISK_CALLS
            # #12189: script run by a JavaScript engine or web view, and NSTask's launch, sent as a message. A receiver
            # (or a continuation line) comes first, so a `- (void)evaluateScript:` declaration and a @selector are not.
            + r"|(?:(?<=[\w\]])|(?m:^))[ \t]+(?:evaluateScript|evaluateJavaScript|stringByEvaluatingJavaScriptFromString"
            r"|callAsyncJavaScript|launchAndReturnError):"
        ),
        # 9. io: I/O & Network Boundaries. Disk, Network, and URL fetching (Includes NeXTSTEP NX prefixes & TBL WWW wrappers).
        "io": re.compile(
            r"\b(NSFileHandle|NSFileManager|NSURLSession|NSURLConnection|NSData|NXNetPath|NXSocket|NXStream|NXFile|HTLoad|HyperText|HTGet|socket|connect|send|recv)\b"
            # #12170: Foundation's file and network messages, SQLite, and c's calls
            r"|\b(?:stringWithContentsOf|initWithContentsOf|arrayWithContentsOf|dictionaryWithContentsOf)(?:File|URL):|\bwriteTo(?:File|URL):"
            r"|(?<!\))\b(?:writeData|readDataOfLength|(?:data|download|upload)TaskWith(?:Request|URL)):|\breadDataToEndOfFile\b"
            r"|\bsqlite3_(?:open(?:_v2)?|exec|step|prepare(?:_v2)?)[ \t]*\(|(?<![.>\w])"
            + _C_NOT_CONSOLE
            + r"(?:fopen|fread|fwrite|fscanf|open|read|write"
            r"|stat|fseek|rename|fgets|fputs|fgetc|fputc|getline|mmap|pread|pwrite|recvfrom|sendto|recvmsg|sendmsg)[ \t]*\("
        ),
        # 10. api (Public / Exported Surface). Exposed interface/C-level exports and Interface Builder hooks.
        # BUG FIX #2730 (api contract): Objective-C's primary way of making a
        # method visible outside its file is declaring it in an `@interface`
        # -- a `-`/`+` method line terminated by `;` rather than a `{` body.
        # None of the C-level export macros above can see it, so a header's
        # entire published method list measured 0. The type-cast shape
        # (`\([ \t]*[A-Za-z_]...\)` then an identifier) is required so a
        # wrapped arithmetic continuation line (`+ ((slot/10)%3)* 40;`) cannot
        # match. Needs re.M for the new `^` anchor (Rule 13).
        # #2940 (contract corollary 3): the method DEFINITION counts too -- the
        # same line shape ending in `{` instead of `;`. Objective-C has no
        # method-level visibility at all, so every method a file implements is
        # dispatchable from outside it: the definition is the public-by-default
        # marker exactly as C's column-0 function declarator (#2907), matlab's
        # column-0 `function` and abap's `FORM` are. A file carrying both the
        # `@interface` declaration and the `@implementation` definition of one
        # method counts it twice -- the matlab order of approximation, accepted
        # by the contract; the per-unit `is_public` name-set union (#2908)
        # dedupes at the unit level. Same-line brace only, mirroring the
        # same-line `;` the declaration form already requires.
        "api": re.compile(
            r"\b(FOUNDATION_EXPORT|UIKIT_EXTERN|OBJC_EXPORT|extern)\b|@(property)\b|IBOutlet|IBAction|"
            r"^[ \t]*[-+][ \t]*\([ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r" \t*<>,]{0,120}\)[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[^;{\n]{0,300}[;{]",
            re.M,
        ),
        # 11. flux: State Mutation. State mutation (Property setters and raw assignments).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            r"(?:^|[;{}(),])[ \t]*\**["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:(?:\.|->)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{0,80}\])*[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
            # #11125: a setter or a Foundation mutator message, whatever its receiver (`[self.view setFrame:r]`,
            # `[[w child] addObject:x]`). The receiver ends in a name or `]`, so a `- (void)addObject:` declaration,
            # whose selector follows `)`, is not a send.
            r"|(?<=[" + ID_CONTINUE + r"\]])\s++(?:"
            r"(?:set["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*+|addObject|addObjectsFromArray|addEntriesFromDictionary|addIndex|addIndexes["
            + ID_CONTINUE
            + r"]*+|removeObject["
            + ID_CONTINUE
            + r"]*+|removeIndex|insertObject|insertObjects|insertString|replaceObject["
            + ID_CONTINUE
            + r"]*+|replaceCharactersInRange|replaceOccurrencesOfString|appendString|appendFormat|appendData|appendBytes"
            r"|deleteCharactersInRange|exchangeObjectAtIndex|sortUsing["
            + ID_CONTINUE
            + r"]++|filterUsingPredicate|unionSet|minusSet|intersectSet|increaseLengthBy|resetBytesInRange):"
            r"|(?:removeAllObjects|removeLastObject|removeFirstObject|removeAllIndexes)(?=\s*+\]))"
            # #12170: a block of memory overwritten, an atomic written
            r"|(?<![.>\w])(?:memcpy|memmove|memset|atomic_(?:store|exchange|compare_exchange|fetch)\w{0,30})[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code.
        # #7207: a statement's shape (`if (...)`, `NSLog(...)`, `[obj msg];`, `- (void)run`, `@interface Foo : Bar`),
        # not just the opener: `// if the user cancels` and `// [ ... ] see above` are prose.
        "dead_code": re.compile(
            commented_keyword_statement(
                "@interface|@implementation|if|NSLog",
                extra=r"(?:(?<=@interface)|(?<=@implementation))[ \t]+[A-Z]\w{0,64}(?:[ \t]*[:(][^\n]{0,100})?[ \t]*(?m:$)",
            )
            + r"|(?<![/*])(?://|/\*)[ \t]*(?:\[[^\n\]]{1,200}\][ \t]*;"
            r"|[-+][ \t]*\([ \t]*(?:void|id|BOOL|NSInteger|NSUInteger|instancetype|[A-Z]\w{0,40}[ \t]*\*?)[ \t]*\)[ \t]*[a-z]\w{0,64}[ \t]*(?:[;{:]|(?:\*/)?[ \t]*(?m:$)))"
        ),
        # 13. doc: Structured Documentation. Structured documentation (Includes NeXT style).
        # BUG FIX #2672: `/**`/`/*!`, `///` and the doc tags (`@param`,
        # `@brief`, ...) were independent alternatives, so one doc comment
        # counted doc proportional to its tag density. Block form first for
        # both the standard and NeXT-style (`/*!`) openers (bounded
        # 0,15000 chars non-greedy span, the #2658 shape), then the
        # line-marker form so `/// @param x` is one hit per line, not two;
        # bare tags stay last so a tag outside any doc comment still
        # counts. No corpus movement -- the rosetta corpus only plants one
        # of {marker, tag} for this language.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|/\*![\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|@param|@return|@brief|@discussion"
        ),
        # 14. test: Testing & Assertions. Unit testing framework markers (OCUnit/XCTest).
        "test": re.compile(
            r"\b(XCTest|XCTestCase|XCTAssert[A-Za-z]*|SenTestCase|STAssert[A-Za-z]*)\b|\b(?:setUp|tearDown)\s*\("
            # #12170: a test method and its fixtures, XCTest's other calls, OCMock's doubles
            r"|^[ \t]*[-+][ \t]*\([ \t]*void[ \t]*\)[ \t]*(?:test[A-Z0-9_]\w{0,100}|setUp|tearDown)\b|\b(?:measureBlock|measureMetrics|addTeardownBlock|expectationWithDescription):"
            r"|\b(?:XCTFail|XCTExpectFailure\w{0,20}|OCM(?:ClassMock|StrictClassMock|ProtocolMock|PartialMock|Stub|Verify|VerifyAll\w{0,12}|Expect))[ \t]*\(",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. GCD (Grand Central Dispatch), NSOperation, and Locks.
        # BUG FIX: @synchronized never matched -- same \b-before-@ shape
        # as branch's fix above.
        "concurrency": re.compile(
            # #12170: `NSThread sleep..` is thread_sleeps', a superclass is a declaration
            r"\b(dispatch_async|dispatch_sync|dispatch_once|dispatch_queue_t|NSOperation|(?<!: )NSThread(?![ \t]+sleep)|NSLock|NXConditionLock)\b|@(synchronized)\b"
            # the rest of GCD's submissions and waits, operation queues, background selectors, timers (ruled dual with thread_sleeps), c's calls
            r"|\bdispatch_(?:after|apply|group_async|group_notify|group_wait)(?:_f)?[ \t]*\(|\b(?:addOperations?|addOperationWithBlock|performSelectorInBackground"
            r"|performSelectorOnMainThread|detachNewThread\w{1,20}|(?:scheduledTimer|timer)WithTimeInterval):|"
            + _C_CONCURRENCY_CALLS
        ),
        # 16. ui_framework: UI / View Components. Cocoa, UIKit, and AppKit hierarchies (Includes legacy NX classes).
        "ui_framework": re.compile(
            r"\b(UIView|UIViewController|UIWindow|NSView|NSWindow|NXWindow|NXApp|NXBrowser|NXText|Text|ScrollView|HyperText|WorldWideWeb|SGML)\b"
            # #12170: a control built, and the messages that change the view tree
            r"|\[[ \t]*(?:UI|NS)(?:Label|Button|ImageView|TextField|TextView|TableView|CollectionView|StackView|ScrollView|Switch|Slider|SegmentedControl"
            r"|AlertController|Alert|NavigationController|TabBarController|ProgressView|PickerView|DatePicker|SearchBar|Menu|MenuItem|Toolbar)[ \t]+\w"
            r"|\b(?:addSubview|insertSubview|addArrangedSubview|activateConstraints|pushViewController|presentViewController|dismissViewControllerAnimated"
            r"|addChildViewController|animateWithDuration):|\b(?:removeFromSuperview|setNeedsDisplay|setNeedsLayout|layoutIfNeeded|layoutSubviews)(?=[ \t]*\])"
        ),
        # 17. closures: Closures / Anonymous Functions. Objective-C Blocks.
        # #3641: possessive blank and name runs (the next token is never a blank or a name character): linear, same
        # matches
        "closures": re.compile(r"\^[ \t]*+(?:[" + ID_START + r"][" + ID_CONTINUE + r"]*+\s*+)?\s*+\([^)]*\)[ \t]*+\{"),
        # 18. globals: Global / Shared State. Singleton/Shared instance access.
        # BUG FIX: the two bracket-message alternatives never matched --
        # `\b` requires a word/non-word transition, but `[`/`]` are both
        # non-word, so both the leading and trailing \b could never
        # match once flanked by anything else non-word (a space,
        # semicolon, line start). Split them out of the shared wrapper.
        "globals": re.compile(
            # #2858 contract: `extern`/`static` on a data declaration is a
            # program-lifetime binding (`static NSString *const kKey = @"k";`);
            # on a prototype it is linkage, not state (corollary 4).
            r"\b(?:extern(?![ \t]*\")|static)\b(?![^;=\n({]{0,200}\()"
            r"|\b(?:NSUserDefaults|NXDefaults|NXApp)\b|\[UIApplication\s+sharedApplication\]|\[NSWorkspace\s+sharedWorkspace\]"
        ),
        # 19. decorators: Decorators / Annotations. Attributes and Property decorators.
        "decorators": re.compile(r"\b__attribute__\s*\(\([^)]*\)\)|@property\s*\([^)]+\)"),
        # 20. generics: Generics / Type Parameters. Lightweight generics (introduced in Xcode 7).
        # #3641: `[^>]*` already eats the optional `\s*\*?\s*` before `>`, so the tail is `[^>]*+>`: same matches, no
        # 4th-degree split
        "generics": re.compile(r"<\s*[A-Z][^>]*+>"),
        # 21. comprehensions: Iterators / Comprehensions. Block-based array/set enumeration.
        # BUG FIX: the trailing \b (after a literal `:`) never matched --
        # `:` is non-word, so the boundary only worked when followed by
        # another non-word char, which is rare in real Obj-C selector
        # syntax (a block or argument almost always follows). Moved the
        # \b to before the colon instead, where it correctly applies to
        # the preceding word character.
        "comprehensions": re.compile(
            # #12170: the siblings on sets, dictionaries and index sets
            r"\b(?:enumerateObjects(?:UsingBlock|WithOptions|AtIndexes)|enumerateKeysAndObjects(?:UsingBlock|WithOptions)|enumerateIndexesUsingBlock"
            r"|filtered(?:Array|Set|OrderedSet)UsingPredicate|makeObjectsPerformSelector|index(?:es)?OfObjects?(?:PassingTest|WithOptions)|objects(?:PassingTest|WithOptions)"
            r"|keysOfEntries(?:PassingTest|WithOptions)|sortedArrayUsing(?:Comparator|Selector|Descriptors|Function))\b:"
        ),
        # 22. scientific: Numerical / Compute Libraries. C-Math and CoreGraphics structs.
        "scientific": re.compile(
            # #12170 (rulings 2026-12-28): c's math functions in call form, `abs` never; random numbers, simd / Accelerate, a GPU device
            bare_math_call(_C_MATH_FUNCS)
            + r"|\barc4random(?:_uniform|_buf)?[ \t]*\(|\b(?:simd|vDSP|cblas)_\w{1,40}[ \t]*\(|\bMTLCreateSystemDefaultDevice[ \t]*\("
            r"|\b(math\.h|NSDecimalNumber|CGVector|CGAffineTransform|CGPoint|CGRect|CGSize|NXRect|NXSize)\b"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Objective-C Runtime Swizzling and dynamic messaging.
        "reflection_metaprogramming": re.compile(
            r"\b(objc_msgSend|performSelector|method_exchangeImplementations|class_addMethod|objc_allocateClassPair|isa|object_setClass)\b|<objc/runtime\.h>"
            # #12170: a class, selector or member looked up by name, associated objects, key-value coding, c's lookups
            r"|\bNS(?:Class|Selector|Protocol)FromString[ \t]*\(|\bNSStringFrom(?:Class|Selector|Protocol)[ \t]*\((?![ \t]*@selector\b)|(?<!\))\b(?:respondsToSelector|methodSignatureForSelector|valueForKey|valueForKeyPath):"
            r"|\bsetValue:[^;\n]{0,200}?\bforKey(?:Path)?:|\b(?:class|method|object|objc|sel|protocol|ivar|property)_(?:get|copy|set|replace|add|create|register|lookUp)\w{1,40}[ \t]*\(|"
            + _C_REFLECTION_CALLS
        ),
        # 24. import: Dependency Inclusions. Module and header inclusion.
        "import": re.compile(r"^[ \t]*(?:#import|#include|@import)\b", re.M),
        # #3641: possessive blanks before the optional line continuation: linear, same matches
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:#\s*import|#\s*include)\s*+(?:\\?\n\s*+)?(?:<([^>]+)>|[\"']([^\"']+)[\"'])|^[ \t]*@\s*import\s+(["
            + ID_CONTINUE
            + r".]+)",
            re.M,
        ),
        # 25. ownership: Authorship metadata.
        # BUG FIX: `@author` (leading \b before non-word `@`) and
        # `Author:` (trailing \b after non-word `:`) never matched --
        # same shape as branch's @try fix above.
        # #2882 contract: C1 a person's name (`Tim Berners-Lee`) is not a rule; C2 `Copyright` out; Xcode's dated `Created by X on <date>` is the colon-less form kept
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|\\author[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*//+[ \t]*Created[ \t]+by[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]+on[ \t]+\d[^\n]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": C_FAMILY_FRAGILE_DEBT,
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d{1,10}|(?:spec|audit)(?!\w)(?![ \t]*[,=])|RFC|W3C|CERN|TBL|ENQUIRE)[^\]]{0,300}\]|\b(?:WorldWideWeb|HyperText\s+Proposal|NeXTSTEP\s+Docs)\b",
            re.I,
        ),
        "ssr_boundaries": re.compile(r"\b(WOComponent|WOResponse|WOContext|WOApplication|WODirectAction|WebObjects)\b"),
        "events": re.compile(
            r"\b(NSNotificationCenter(?![ \t]+defaultCenter\][ \t\n]{0,40}(?:addObserver|removeObserver))|postNotification|NXApp\s+run|sendEvent)\b"
            # #12170: the other ways to post: by name, through a queue, Darwin's center, a control's own event
            r"|\bpostNotificationName:|\benqueueNotification:|\bsendActionsForControlEvents:|\bCFNotificationCenter(?:Post\w{1,30}|Get\w{1,30}Center)[ \t]*\(|\bnotify_post[ \t]*\("
        ),
        # BUG FIX: `inject:`/`initWithDependency:` (trailing \b after a
        # literal `:`) only matched when immediately followed by another
        # non-word char -- true for a plain identifier argument, but
        # false for the equally common `@selector(...)` argument form.
        # Moved the \b to before the colon instead.
        "dependency_injection": re.compile(
            r"\b(TyphoonComponentFactory|TyphoonDefinition|JSObjection)\b|\b(?:inject|initWithDependency)\b:"
        ),
        "macros": re.compile(
            r"^[ \t]*#(?:define|undef|ifdef|ifndef|if|elif|else|endif|pragma)\b",
            re.M,
        ),
        "pointers": re.compile(
            r"->|&["
            + ID_CONTINUE
            + r"]+|\b(?:id|Class|SEL|IMP)\b|(?<=[=(,])[ \t]*\*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
        ),
        "memory_alloc": re.compile(
            r"\b(alloc|init|new|copy|mutableCopy|retain|malloc|calloc|NX_MALLOC|NX_ZONEMALLOC|NSZoneMalloc)\b"
            # #12170: c's other requests, and a buffer or collection given its size
            r"|\b(?:realloc|reallocf|posix_memalign|aligned_alloc|valloc|mmap|alloca|strdup|strndup|asprintf|CFAllocator(?:Allocate|Reallocate))[ \t]*\("
            r"|\b(?:(?:array|dictionary|set|string|data)WithCapacity|dataWithLength|setLength):(?![ \t]*0[ \t]*\])"
        ),
        # GCC stacks its qualifiers (`asm volatile goto (`, `asm inline (`, `__asm__ __volatile__ (`).
        "inline_asm": re.compile(
            r"\b(?:__asm__|asm|__asm)\b(?:\s+(?:volatile|__volatile__|__volatile|inline|__inline__|__inline|goto)){0,4}"
            r"\s*\([^)]*\)"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics.
        # #12170: unified logging's levels and signposts (`os_log_create` / `os_log_type_enabled` record nothing), c's calls
        "telemetry": re.compile(
            r"\b(os_log|OSLog|DDLogInfo|DDLogError|DDLogWarn|DDLogDebug|DDLogVerbose|syslog)\b"
            r"|\bos_log_(?:info|debug|error|fault|with_type)[ \t]*\(|\bos_signpost_(?:interval_begin|interval_end|event_emit)[ \t]*\(|"
            + _C_TELEMETRY
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        # #12170: c's console calls (`fprintf` only to stdout / stderr), plus Foundation's
        "debug_prints": re.compile(
            r"\b(NXPrintf|NSLog)\b|\b(?:CFShow|backtrace_symbols_fd)[ \t]*\(|" + _C_DEBUG_PRINTS
        ),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit type coercion.
        # #3641: possessive blank and name runs (the next token is never a blank or a name character): linear, same
        # matches
        "explicit_casts": re.compile(
            # #12170: `if (e) return` and a method's own types are no casts; qualified, bridged, generic and multi-pointer types are
            _OBJC_POINTER_CAST
            + r"|"
            + _OBJC_CAST_HEAD
            + r"\([ \t]*+"
            + _OBJC_CAST_WORDS
            + _OBJC_TYPE
            + r"\)[ \t]*+["
            + ID_START
            + r"$\[]|typeof\b"
            # conversion calls: c's, NSNumber boxing, text to number and back, dates, encodings, collections
            r"|(?=[abcmsw])" + _C_CONVERSION_GUARD + r"(?:" + _C_CONVERSIONS + r")[ \t]*\("
            r"|\bnumberWith(?:Int|Integer|UnsignedInteger|UnsignedInt|Long|LongLong|UnsignedLongLong|Float|Double|Bool|Char|Short|UnsignedChar|UnsignedShort|UnsignedLong):|\b(?:dateFromString|numberFromString|stringFromNumber):"
            r"|(?<=[\w\]])[ \t]+(?:intValue|integerValue|longLongValue|floatValue|doubleValue|boolValue|stringValue|allObjects"
            r"|longValue|charValue|shortValue|decimalValue|unsigned(?:Integer|Int|Long|LongLong|Char|Short)Value|mutableCopy)(?=[ \t]*\])"
            # #12203: the same accessors in dot form, `description`, boxing of a value that is no literal, the runtime's
            # name and geometry text functions, collections and values built from another
            r"|(?<=[\w\]])(?<!\bself)\.(?:intValue|integerValue|longValue|longLongValue|floatValue|doubleValue|boolValue|unsigned(?:Integer|Int|LongLong)Value)"
            r"\b(?![ \t]*(?:\(|=(?!=)))"
            r"|(?<=[\w\]])(?<!\[super)[ \t]+description(?=[ \t]*\])"
            r"|@\((?![ \t]*(?:YES|NO|true|false|[-\d'\"]))"
            r"|\b(?:NSStringFrom(?:Class|Selector|Protocol|Range|CGRect|CGPoint|CGSize|Rect|Point|Size)|NS(?:Class|Selector|Protocol)FromString"
            r"|CG(?:Rect|Point|Size)FromString)[ \t]*\("
            r"|\b(?:setWithArray|orderedSetWithArray|arrayWithArray|dictionaryWithDictionary|URLWithString|fileURLWithPath"
            r"|decimalNumberWithString|initWithUUIDString):"
            r"|\bNS\w{0,20}(?:Array|Set|Dictionary)[ \t]+alloc\][ \t]*initWith(?:Array|Set|Dictionary):"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|"
            + _C_ENCODING_CALLS
            + r"|\b(?:dataUsingEncoding|cStringUsingEncoding|stringWithUTF8String|initWithUTF8String|stringWithCString|initWithCString):"
            r"|(?<=[\w\]])(?:[ \t]+UTF8String(?=[ \t]*\])|\.UTF8String\b)|\binitWith(?:Data|Bytes):[^\n;]{0,200}?\bencoding:",
            re.M,
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort) Aborting execution context.
        # BUG FIX: @throw never matched -- same \b-before-@ shape as
        # branch's fix above.
        "panics_and_aborts": re.compile(
            # #12170: calls, not the bare names; an exception raised by message, XCTest's unconditional fail (ruling 2026-12-11), c's
            r"@(throw)\b|(?<![.>\w])(?:abort|exit|_exit|_Exit|quick_exit)[ \t]*\(|\bNSException[ \t]+raise:|(?<=\w)[ \t]+raise(?=[ \t]*\])|\bXCTFail[ \t]*\(|"
            + _C_FATAL_CALLS
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) Forcing threads to sleep.
        # #8907: the Foundation sleep and the timed deferrals are the same contract
        # ("a sleep, a timed wait, a timeout-driven deferral").
        "thread_sleeps": re.compile(
            r"\b(sleep|usleep|nanosleep|dispatch_after)\s*\("
            r"|\[\s*NSThread\s+sleep(?:ForTimeInterval|UntilDate)\s*:"
            r"|\bperformSelector\s*:[^;\]]*\bafterDelay\s*:"
            # #12170: a repeating or delayed timer, and the waits given a deadline
            r"|\b(?:(?:scheduledTimer|timer)WithTimeInterval|waitUntilDate|lockBeforeDate|waitForExpectationsWithTimeout|waitUntilTimeout):"
            r"|\bdispatch_(?:semaphore|group|block)_wait[ \t]*\((?![^;\n]{0,120}\bDISPATCH_TIME_(?:FOREVER|NOW)[ \t]*\))|\bpthread_cond_timedwait[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8907: `&` and `^` count only in binary position (an operand before them). A unary
        # address-of (`= &a`, `(&a`, `return &a`) and a block caret (`(^blk)`, `= ^{`, `:^(`)
        # have no operand before them. Compound assignments are unambiguous.
        "bitwise_ops": re.compile(
            r"(?<!\|)\|(?!\|)|<<|>>|~|&=|\|=|\^="
            r"|(?:\b(?!return\b|case\b)\w+|[)\]])[ \t]*[&^](?![&=])"
        ),
        # 44. sync_locks (Resource Management & Stability) Coordinated threading logic.
        # BUG FIX: @synchronized never matched -- same \b-before-@ shape
        # as branch's fix above.
        # #12170: messages and calls, not a lock's type or creation (owner ruling 2026-12-26); waiting and signalling count.
        "sync_locks": re.compile(
            r"@synchronized\b|\[[ \t]*[\w.>-]{1,80}[ \t]+(?:lock|unlock|tryLock|signal|broadcast|lockBeforeDate:|lockWhenCondition:|unlockWithCondition:)"
            r"|(?:[lL]ock|[cC]ond(?:ition)?)\w{0,40}[ \t]+wait\]|\bdispatch_semaphore_(?:wait|signal)[ \t]*\("
            r"|\bdispatch_(?:barrier_)?sync[ \t]*\(|\bOSAtomic\w+[ \t]*\(|\bos_unfair_lock_(?:try|un)?lock[ \t]*\(|"
            + _C_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability.
        "immutability_locks": re.compile(r"\b(const|readonly|immutable)\b"),
        # 46. cleanup (Resource Cleanup / Teardown) Resource release (Crucial for MRC NeXT era).
        "cleanup": re.compile(
            r"(?<![-+] )(?<!\))\b(dealloc|release|autorelease|free|NX_FREE)\b|@autoreleasepool\b"
            # #12170: the teardown region, CoreFoundation's release, a handle closed, a file removed, an observer dropped, c's calls
            r"|@finally\b|\bCF(?:Release|AutoRelease)[ \t]*\(|(?<=[\w\]])[ \t]+(?:closeFile|closeAndReturnError:|finishEncoding|invalidateAndCancel)\b|\bremoveItemAt(?:Path|URL):|\bremoveObserver:|"
            + _C_RELEASE_CALLS,
            re.M,
        ),  # #2888 C1: `- free` and `- (void)free` declare; `[super free]` and free(x) are sites
        # 47. encapsulation Hiding logic from the application.
        # BUG FIX: the leading \b before `@` never matched (same shape as
        # branch's fix above). The trailing \b is fine as-is (each
        # keyword ends in a letter).
        "encapsulation": re.compile(r"@(?:private|protected|package)\b"),
        # 48. listeners (Event Listeners / Observers) Waiting for state broadcasts.
        # BUG FIX: trailing \b after a literal `:` only matched when
        # immediately followed by another non-word char -- true for a
        # plain identifier argument, false for the equally common
        # `@selector(...)` argument form. Moved the \b to before the colon.
        "listeners": re.compile(
            r"\b(?:addObserver|observeValueForKeyPath|subscribeNext)\b:"
            # #12170: block and target-action registrations, Darwin's center, GCD sources, crash and signal hooks (c's arms)
            r"|\b(?:addObserverForName|addTarget|addLocalMonitorForEventsMatchingMask|addGlobalMonitorForEventsMatchingMask):"
            r"|\b(?:CFNotificationCenterAddObserver|dispatch_source_set_(?:event|cancel)_handler|NSSetUncaughtExceptionHandler|notify_register_dispatch)[ \t]*\(|"
            + _C_LISTENER_CALLS
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            # #12170: the conditional skips, and a test renamed out of the run
            r"\b(XCTSkip(?:If|Unless)?|xit|xdescribe)\b|^[ \t]*-[ \t]*\([ \t]*void[ \t]*\)[ \t]*(?:(?i:disabled)_?|x)[tT]est\w{0,100}",
            re.M,
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Objective-C Specifics) ---
        # auth_middleware (#3004): LocalAuthentication's policy evaluation
        # (selector-anchored) and the Authorization Services calls.
        "auth_middleware": re.compile(
            r"\b(?:canE|e)valuatePolicy:"
            r"|\bAuthorization(?:Create|CopyRights)[ \t]*\("
        ),
        "serialization_parsing": re.compile(
            r"\b(NSJSONSerialization|NSKeyedUnarchiver|NSKeyedArchiver|NSXMLParser|NSPropertyListSerialization)\b"
            r"|\b\w{0,30}(?:[pP]arser)[ \t]+parse(?=[ \t]*\])|"
            + _C_SERIALIZATION  # #12170: the parse itself; c's libraries
        ),
        "regex_execution": re.compile(
            r"\b(NSRegularExpression|NSRegularExpressionSearch)\b"
            # #12170: the matching messages, POSIX regex (c's arm)
            r"|\b(?:firstMatchInString|matchesInString|numberOfMatchesInString|rangeOfFirstMatchInString|stringByReplacingMatchesInString|replaceMatchesInString"
            r"|enumerateMatchesInString):|\b(?:regcomp|regexec)[ \t]*\("
        ),
        "time_date_logic": re.compile(
            # #12170: a timer is concurrency's and thread_sleeps' (ruling 2026-12-26)
            r"\b(NSDate|NSDateFormatter|CFAbsoluteTimeGetCurrent|NSDateComponents)\b"
            r"|\b(?:stringFromDate|dateFromString|timeIntervalSinceDate|dateByAdding\w{1,40}|timeZoneWith(?:Name|Abbreviation)|timeZoneForSecondsFromGMT|dateFromComponents):"
            r"|(?<=[\w\]])[ \t]+timeIntervalSinceNow\b|\b(?:CACurrentMediaTime|mach_absolute_time)[ \t]*\("
            r"|(?<![.>\w])(?:clock_gettime|gettimeofday|(?:local|gm)time(?:_r)?|strftime|strptime|difftime|mktime|timegm|time|clock)[ \t]*\("
        ),
        "ipc_rpc_bridges": re.compile(
            # #12204: NSURLSession and NSURLConnection are plain HTTP, io's (ruling 2026-12-29); their WebSocket forms are below
            r"\b(NSXPCConnection|NSTask|NSPipe|NSMachPort)\b"
            # #12170: XPC, message ports and Mach, a pipe's writing end, sockets and forks, a foreign symbol, script in a web view
            r"|\bNSXPCListener\b|\b(?:synchronousRemote|remote)ObjectProxy(?:WithErrorHandler\b|(?=[ \t]*\]))|\bxpc_(?:connection|session)_(?:create|send)\w{0,40}[ \t]*\("
            r"|\bCFMessagePort(?:SendRequest|Create\w{1,10})[ \t]*\(|\bmach_msg(?:_overwrite|_send)?[ \t]*\(|\bfileHandleForWriting\]?[ \t]+write"
            r"|(?<![.>\w])(?:fork|pipe|shmget|shmat|socketpair|socket|bind|listen|accept|sendto|sendmsg|recvfrom|recvmsg|dlsym|mkfifo)[ \t]*\(|\bevaluateJavaScript:"
            # #12204: C's connected sockets, spawns, loaded libraries and message queues; CF and Foundation endpoints,
            # cross-process notifications, platform channels, peer messaging and script run by a bridge
            r"|(?<![.>\w])(?:connect|send|recv|posix_spawnp?|popen|system(?=\()|exec(?:l|le|lp|v|ve|vp)|dlopen|shm_open|msgget|msgsnd|msgrcv"
            r"|mq_(?:open|send|receive)|notify_post|bootstrap_look_up|nw_(?:connection|listener)_create(?:_with_port)?|nw_connection_send)[ \t]*\("
            r"|\b(?:CFSocketCreate\w{0,30}|CFSocketConnectToAddress|CFSocketSendData|CFStreamCreatePairWithSocket\w{0,20})[ \t]*\("
            r"|\bgetStreamsToHost\w{0,10}:|\b(?:NSPort|NSSocketPort|NSConnection|NSDistributedNotificationCenter|NSAppleScript)[ \t]+\w"
            r"|\bCFNotificationCenterGetDarwinNotifyCenter[ \t]*\(|\bNSURLSessionWebSocketTask[ \t]+(?:alloc|new)\b|\bwebSocketTaskWith\w{1,20}:"
            r"|\bFlutter(?:Method|Event|BasicMessage)Channel[ \t]+\w{1,40}With|\binvokeMethod:|\bsendMessage(?:Data)?:[^\n\]]{0,120}\breplyHandler:"
            r"|\bsendData:[^\n\]]{0,120}\btoPeers:|\bMCSession[ \t]+alloc\b|\bsendMessage:[^\n\]]{0,120}\bcompletionHandler:"
            r"|\bevaluateScript:|\bstringByEvaluatingJavaScriptFromString:|\bGCD(?:Async(?:Udp)?)Socket[ \t]+alloc\b"
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation form -- same file-I/O reasoning as c; NSUserDefaults
        # is the app's own state.
        "system_config_mutation": None,
    },
}
