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
    C_MACRO_FUNC_START_GUARD,
    C_MACRO_FUNC_START_SOURCE,
    CALLS_OUT_C_STYLE_GENERIC,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS
from .c import (
    _C_ALLOC_CALLS,
    _C_CALL_SITE,
    _C_CHECK_OFF,
    _C_CONCURRENCY_CALLS,
    _C_CONSOLE_FD,
    _C_CONVERSION_GUARD,
    _C_CONVERSIONS,
    _C_DEBUG_PRINTS,
    _C_ENCODING_CALLS,
    _C_FATAL_CALLS,
    _C_IO_CALLS,
    _C_LISTENER_CALLS,
    _C_MATH_FUNCS,
    _C_NOT_CONSOLE,
    _C_POINTER_CAST,
    _C_PROJECT_ASSERTS,
    _C_RAW_SUPPRESSIONS,
    _C_REFLECTION_CALLS,
    _C_REGEX_CALLS,
    _C_RELEASE_CALLS,
    _C_RISK_CALLS,
    _C_SAFETY_CALLS,
    _C_SERIALIZATION,
    _C_STATE_MUTATION,
    _C_SYNC_CALLS,
    _C_TELEMETRY,
    _C_TEST_SKIPS,
    _WIN32_UI_CALLS,
)

# scientific (#12195): the `<cmath>` functions that are power, root, exponential, logarithm, trigonometric, hyperbolic or
# special functions, the `<complex>` ones and `std::rand`, as `std::` members.
_CPP_STD_MATH = (
    r"(?:sqrt|cbrt|pow|exp|exp2|expm1|log|log2|log10|log1p|sin|cos|tan|asin|acos|atan|atan2|sinh|cosh|tanh|asinh|acosh|atanh"
    r"|hypot|erf|erfc|tgamma|lgamma|fmod|remainder|fma)[fl]?|isnan|isinf|isfinite|norm|arg|polar|conj|real|imag|s?rand|beta"
    r"|expint|riemann_zeta|cyl_bessel_[ijk]|cyl_neumann|sph_bessel|sph_neumann|sph_legendre|(?:assoc_)?(?:legendre|laguerre)"
    r"|hermite|(?:comp_)?ellint_[123]"
)

# #11123: one template argument: a (qualified) type name or constant, with cv / tag words, `*` / `&`, `[]` or a call signature
_CPP_ID = "[" + ID_START + "][" + ID_CONTINUE + "]*+"
_CPP_QUALIFIER = _CPP_ID + r"(?:<[^<>()\n]{0,80}>)?+::"
# #11123: the type of a cast to a function, member or array pointer (`void (*)(int)`, `void (T::*)() const`, `char (*)[10]`):
# a parenthesised `*` with no name is an abstract declarator, never an expression or a declaration
_CPP_FNPTR_TYPE = (
    r"(?:(?:::)?+(?:" + _CPP_QUALIFIER + r")*+" + _CPP_ID + r"(?:<[^<>()\n]{0,80}>)?+[ \t\n]*+(?:[*&][ \t\n]*+)*+){1,6}"
    r"\([ \t\n]*+(?:"
    + _CPP_ID
    + r"(?!:)[ \t\n]*+)?+(?:"
    + _CPP_QUALIFIER
    + r")*+(?:\*[ \t\n]*+)++(?:const[ \t\n]*+)?+\)[ \t\n]*+"
    r"(?:\((?:[^()]|\([^()]{0,60}\)){0,200}\)(?:[ \t]*+(?:const|noexcept))*+|\[[^\[\]\n]{0,40}\])[ \t\n]*+"
)
# #11123: what may not open the operand of a cast to a qualified name (`(Ns::flag) and x`)
_CPP_NOT_OPERAND = r"(?!(?:const|volatile|noexcept|override|final|throw|requires|and|or|xor|bitand|bitor|not_eq|and_eq|or_eq|xor_eq)\b)"
_CPP_TYPE_ARG = (
    r"[ \t\n]*+(?:(?:const|unsigned|signed|typename|struct|class)[ \t]++){0,2}+[\w:]{1,80}+"
    r"(?:[ \t]*+[*&]{1,2}+)?(?:\[\])?(?:\([^<>()\n]{0,80}+\))?"
)

# #11123: C's conversion calls (optionally `std::`), and the `<string>` / `<charconv>` / `<cstddef>` ones, which need `std::`
_CPP_CONVERSIONS = (
    r"(?:(?:(?:std)?::)?(?:" + _C_CONVERSIONS + r")"
    r"|std::(?:sto(?:i|ll|l|ull|ul|f|ld|d)|to_w?string|(?:from|to)_chars|to_integer(?:<[^<>()\n]{0,60}>)?"
    r"|to_underlying|as_(?:writable_)?bytes|ranges::to(?:<(?:[^<>()\n]|<[^<>()\n]{0,60}>){0,80}>)?))"
)

# #12203: one argument of a call, with no top-level comma (each alternative starts on its own character)
_CPP_ONE_ARGUMENT = (
    r"(?:[^()\[\]{},;\"'\n]"
    r"|\"(?:[^\"\\\n]|\\.){0,200}\"|'(?:[^'\\\n]|\\.){0,8}'"
    r"|\((?:[^()\n]|\([^()\n]{0,60}\)){0,120}\)|\[[^\[\]\n]{0,80}\]|\{[^{}\n]{0,80}\}){1,120}+"
)
# #12203: `std::string(x)` / `std::string{x}` converts x (a literal, a view, a range of chars). Not an empty or two-argument
# construction, a function type (`std::function<std::string(int)>`), a declarator (`std::string (*f)()`), a `new`, or the
# body brace after a trailing return type (`-> std::string {`).
_CPP_STRING_CONSTRUCTION = (
    r"(?<![\w<])(?<!\w::)(?<!<::)(?<!new )(?<!-> )(?<!->)(?<!operator )std::(?:w|u8|u16|u32)?string(?:_view)?"
    # the argument is only looked at, so a conversion inside it (`std::string(std::to_string(n))`) is still its own site
    r"(?:[ \t]?\((?![ \t]*+(?:[*&)]|(?:const|int|char|bool|void|float|double|long|unsigned|size_t)\b))(?="
    + _CPP_ONE_ARGUMENT
    + r"\))|\{(?![ \t]*+\})(?="
    + _CPP_ONE_ARGUMENT
    + r"\}))"
)

# #5462: a class-template qualifier segment (`Foo<A, B>::`) in an out-of-line member
# definition; the template argument list nests two levels and is bounded by the `::`.
_TPL_QUAL = r"(?:<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?"

# #9328: a lone scope-delimiter macro line (`FMT_END_NAMESPACE`, `FMT_BEGIN_EXPORT`, `G_BEGIN_DECLS`) is never a return
# type. Left in the generic branch it was read as one: `FMT_END_NAMESPACE\nTEST(a, b) {` became a unit named `TEST`
# (the function-macro branch never saw its line) and `FMT_BEGIN_EXPORT\n/** doc */ inline auto f()` started at the macro.
# The match retries at the next line. Named by its BEGIN/END/NAMESPACE/DECLS word, so `HRESULT\nFoo()` stays a definition.
_SCOPE_MACRO_LINE = r"(?![A-Z0-9_]*(?:BEGIN|END|NAMESPACE|DECLS)[A-Z0-9_]*[ \t]*(?:\([ \t]*\))?[ \t]*(?:\r?\n|\Z))"

# #5462: the tail between a definition's parameter list and its body (func_start item 8).
# A one-level-nested parenthesised group: `noexcept(sizeof(T) > 4)`, `throw(A, B)`, `decltype(a + b)`.
_PARENS = r"\((?:[^()]|\([^()]*\))*\)"
# A specifier macro (`THROWS`, `ASIO_NOEXCEPT`, `Q_DECL_OVERRIDE`): a bare ALL-CAPS name of two characters
# or more, on the `)` line or indented below it. Never one with an argument list or at column 0: that is
# the next macro statement of a chain (gzdoom `EXTERN_CVAR(Bool, x)` / `CUSTOM_CVAR(Int, y, 0, 0) {`).
_SPEC_MACRO = r"(?:[ \t]+|[ \t]*\n[ \t]+)[A-Z][A-Z0-9_]{1,63}(?![" + ID_CONTINUE + r"]|[ \t]*\()"
# #3772: a thread-safety annotation macro WITH arguments, on its own indented line below the `)`:
# `void Mock::AllowLeak(const void* p)\n    GTEST_LOCK_EXCLUDED_(mu) {`. Without this the macro line was read as the
# definition (named `GTEST_LOCK_EXCLUDED_`) and the real function lost its name. Narrowed to the lock-annotation
# vocabulary (LOCK / EXCLUDE / REQUIRE / ACQUIRE / RELEASE / GUARDED): any other indented `MACRO(args) {` stays a
# macro statement chain. The lookahead keeps the name class single, so no two repeats compete for a character.
_ANNOT_MACRO = (
    r"[ \t]*\n[ \t]+(?=[A-Z0-9_]{0,63}(?:LOCK|EXCLUDE|REQUIRE|ACQUIRE|RELEASE|GUARDED))[A-Z][A-Z0-9_]{1,63}[ \t]*"
    + _PARENS
)
# A trailing return type token: a qualified name with optional template arguments
# (`std::map<int, int>`, `join_view<decltype(a), decltype(b)>`). Excludes `{};` to stay bounded.
_RET_TPL = r"(?:<(?:[^<>{};]|<(?:[^<>{};]|<[^<>{};]*>)*>)*>)?"
_RET_TOKEN = r"[a-zA-Z_:" + ID_CONTINUE + r"*]+" + _RET_TPL

# #12170 ui_framework: the Qt widget and layout classes.
_QT_WIDGETS = (
    r"Q(?:Application|MainWindow|Dialog|DialogButtonBox|MessageBox|PushButton|ToolButton|RadioButton|CheckBox|ComboBox"
    r"|Label|LineEdit|TextEdit|PlainTextEdit|SpinBox|DoubleSpinBox|Slider|ProgressBar|ProgressDialog|TabWidget"
    r"|TableWidget|TableView|TreeWidget|TreeView|ListWidget|ListView|GroupBox|Frame|ScrollArea|Splitter|StackedWidget"
    r"|StackedLayout|VBoxLayout|HBoxLayout|GridLayout|FormLayout|Menu|MenuBar|ToolBar|StatusBar|DockWidget"
    r"|SystemTrayIcon|GraphicsView|GraphicsScene|SplashScreen)"
)

# #12193: C's console calls plus the stream objects, `std::print` / `fmt::print` (not addressed to another stream) and Qt.
_CPP_DEBUG_PRINTS = (
    _C_DEBUG_PRINTS + r"|(?<!using )\bstd::w?(?:cout|cerr|clog)\b"
    r"|(?<![\w.:>])w?(?:cout|cerr|clog)(?=[ \t]*<<)"
    r"|\b(?:std|fmt)::print(?:ln)?[ \t]*\((?![ \t]*(?!std(?:out|err)\b)[\w.>-]{1,80}[ \t]*,)"
    r"|\bqDebug[ \t]*\("
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "C++23 (Modules, Concepts, Coroutines, Ranges, std::print)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources, headers, template implementations, inline implementations, and legacy UNIX casing conventions.
    "raw_directive_rules": {"safety_bypasses": re.compile(_C_RAW_SUPPRESSIONS)},
    "extensions": [
        ".cpp",
        ".cc",
        ".cxx",
        ".c++",
        ".hpp",
        ".hh",
        ".hxx",
        ".h++",
        ".tpp",
        ".inc",
        ".inl",
        ".ipp",
        ".cp",
        ".C",
        ".H",
        # #5465: Arduino / Processing-style sketches are C++ (an Arduino port's entry file is a .ino).
        ".ino",
        ".pde",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files (like .h or .inc).
    "discriminators": [
        ".cpp",
        ".cc",
        ".cxx",
        "CMakeLists.txt",
        "conanfile.txt",
        "vcpkg.json",
        "Makefile",
        "BUILD.bazel",
        "WORKSPACE",
    ],
    # #4546: C++ evidence for a shared `.h` (cpp does not list `.h`: a plain header is C).
    # Line-anchored constructs C cannot contain; `extern "C"` guards are NOT evidence.
    "shared_extension_evidence": {
        ".h": re.compile(
            r"^[ \t]*namespace\s+(?:\w+\s*)?\{|"
            r"^[ \t]*using\s+namespace\s+\w|"
            r"^[ \t]*template\s*<|"
            r"^[ \t]*class\s+(?:\w+\s+)?\w+(?:\s+final)?\s*[:{]|"
            r"^[ \t]*struct\s+\w+(?:\s+final)?\s*:\s*(?:public|private|protected|virtual)\b|"
            r"^[ \t]*(?:public|private|protected)\s*:|"
            r"\bstd::\w|"
            r"^[ \t]*#\s*include\s*<(?:vector|string|map|set|memory|iostream|algorithm|functional|utility|cstdint|cstdio|cstdlib|cstring|unordered_map|array|optional|mutex|thread)>|"
            r"\b(?:constexpr|nullptr|noexcept)\b|"
            r"^[ \t]*(?:static\s+)?(?:inline\s+)?(?:virtual|explicit)\s+\w",
            re.M,
        ),
    },
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["cling", "cint"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    "scarcity_bounds_dialect": "c_cpp",
    "temporal_verbs_dialect": "c_cpp",
    # #3553: `#include "x.h"` is searched in the including file's own directory first
    # (network_risk_sensor.py tries dirname(importer)/x.h before a name search).
    "imports_resolve_from_importer_dir": True,
    "imports_follow_macro_includes": True,  # #10716: `#include HDR` through the file\'s `#define HDR "x.h"`
    # import-graph precision: an include names a file LITERALLY. An extensionless one
    # (`<chrono>`, `<ostream>`, `<QString>`) is a file with no extension, never a
    # same-stem `chrono.h` (fmt's own header), so the resolver matches it exactly.
    "include_names_file_literally": True,
    # #5629: an ALL-CAPS `NAME(` before the body's `{` is a macro in the header (the defining macro of a
    # macro-defined unit, a parameter-list macro), not a call. A top-level helper flag, not a `rules` pattern.
    "calls_out_header_macros_are_not_calls": True,
    # #3644 (calls_out C3): `Type var(args)` in a body constructs a Type -- the callee is
    # the type, never the variable. A top-level helper flag, not a `rules` pattern (#2806).
    "calls_out_declarator_constructs": True,
    # #3784: record each callee's argument counts so the call resolver can choose among same-named
    # overloads (call_resolver.OVERLOAD_LANGS). A top-level helper flag, not a `rules` pattern.
    "calls_out_arities": True,
    "calls_out_arg_types": True,
    # #8161 (P3): constructions the text does not write as a call (`T x;`, `T x{..}`, `T x = lit;`,
    # `make_unique<T>(..)`) become `ctor` edges (core/cpp_ctor_forms.py), never `call` ones.
    "calls_out_ctor_forms": True,
    # #8161 (X3): receiver types for the call resolver's `typed` step: parameters, locals, constructions and
    # struct/class fields name `x`'s class in `x.m()` (core/receiver_types.py).
    "calls_out_receiver_types": True,
    # #10128: `(*fp)(x)` calls through a pointer (detector `_open_deref_calls`). A top-level helper flag.
    "calls_out_deref_callees": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        # #12198: `test` also drops a `#define`d assertion macro's uses (the file's own helper); detector.py adds that filter
        # to the default `outside_literals`, so a test macro in a `#define` body keeps counting
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #3644: type-argument lists before `(` (`static_cast<int>(`, `new Array<T>()`).
        "calls_out": CALLS_OUT_C_STYLE_GENERIC,
        "_calls_out_masked_blocks": BLOCK_SYNTAX_TYPE_NAME,  # #10128: `void (^done)(int)` calls nothing
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                # #12170 (owner 2026-12-28): the named casts are keywords; `std::bit_cast` is a function and stays
                "static_cast",
                "dynamic_cast",
                "const_cast",
                "reinterpret_cast",
                "asm",  # #10128: an inline assembly block and its qualifiers call nothing
                "__asm__",
                "__asm",
                "_asm",
                "volatile",
                "__volatile__",
                "static_assert",
                "operator",
                "constexpr",
                "alignas",
                "noexcept",
                "requires",
                "typeid",
                "co_await",
                "co_yield",
                "co_return",
                "foreach",  # #6266: a Qt loop statement `foreach (T x, c)`, as Q_FOREACH
                "Q_FOREACH",
            }
        ),
        # 1. branch (Control Flow / Branching)
        # Control flow jumps. Includes modern coroutine jumps (co_yield, co_await).
        # EXCLUDES exceptions (Error Exits).
        "branch": re.compile(r"\b(if|else|switch|case|default|for|while|do|co_yield|co_await)\b|\?"),
        # #12170: `and` / `or` are the same operators spelled as words (the contract names them). An `&&` that ends a type
        # (`auto&& x`, `T&& x,`, `(T&&)`, `vector<T> &&x`) declares a reference and joins no operands.
        "short_circuit": re.compile(
            r"(?<!\bauto)(?<!\bauto )(?<!>)&&(?!(?<=> &&)\w)(?![ \t]*(?:[),>;{=\]]|\.\.\.))"
            r"(?!(?<=[\w:]&&)[ \t]{1,4}\w{1,60}[ \t]*(?:[,={:]|\)[ \t]*(?:[{:;]|const\b|noexcept\b|override\b|->)))"
            r"|\|\||(?<=[\w)\]\"'][ \t])(?:and|or)(?=[ \t]*\n|[ \t]+[\w(!*&~\"'-])"
        ),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks of functions and lambdas. Bounded to prevent ReDoS on massive signatures.
        # OUT-OF-LINE OPERATOR + RULE 11 FIX (epic #813/#821): same gaps as func_start -- no
        # allowance for a class-qualified operator name (`TargetClass::operator=`) at all, and
        # the method's own template-argument step-over was the flat `<[^>]*>`, breaking a
        # nested type arg (`Foo::Bar<Baz<int>>(...)`, an explicit template specialization).
        # #1209: parameter-list span wrapped in its own capture group (was
        # only ever reachable via group(0), the whole match including the
        # name/template/return-type-keyword prefix) so detector.py's
        # counter isolates just "(...)" -- the whole-match fallback
        # overcounted every zero/one-arg signature by +1 the same way
        # Python's did (#1199), including a genuinely empty lambda
        # `[]()`. A name group (group 1) is added too, ahead of the
        # args-list groups, purely so the existing extraction tests
        # (which check the captured name) keep passing -- detector.py
        # already picks the highest-numbered participating group via
        # `lastindex`, so it still resolves to the args group either way.
        # #1883: the first-parameter type gate also accepts leading-underscore
        # Windows SAL annotation macros (`_In_`, `_Out_`, `_Inout_`,
        # `_In_opt_`, `_In_reads_(n)`, ...) as an optional, repeatable prefix
        # ahead of the real type, the same way `const`/`volatile` already are
        # -- a real SAL-annotated signature (`f(_In_ int nCode, ...)`)
        # otherwise failed the whole `search()` because `_In_` matched none
        # of the type alternatives. `_[A-Z][A-Za-z0-9_]*_` (required trailing
        # `_`, uppercase first letter) is narrow enough not to catch `_t`
        # types or `__attribute__`/`__cdecl`; the `\([^()]{0,64}\)` tail
        # covers the sized forms.
        "args": re.compile(
            r"\b(?!(?:if|for|while|switch|catch)\b)((?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|operator[ \t]*[^a-zA-Z_\s(]+|operator[ \t]+(?:new|delete)(?:\[\])?))(?:<(?:[^<>]|<[^<>]*>)*>)?\s*(\(\s*(?:(?:const|volatile|_["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*_(?:\([^()]{0,64}\))?)\s+)*(?:int|char|void|float|double|bool|long|short|unsigned|signed|struct|class|auto|std::|["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|[a-z_]["
            + ID_CONTINUE
            + r"]*_t)\b[^)]*\))|\[[^\]]*\]\s*(\([^)]*\))"
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and const (Immutability).
        "structural_boundaries": re.compile(
            r"\b(namespace|using|class|struct|enum|union|template|typename|concept|requires|auto|return|void|inline|virtual|explicit|friend|module|export|import|typedef|goto|break|continue)\b"
        ),
        "func_start": re.compile(
            # #5630: a line that follows a line ending in `,` is a base-class-list entry
            # (`class RefValue : public Value,\n    DE_OBSERVES(Variable, Deletion)\n{`), never a definition.
            r"(?<!,\n)(?<!,\r\n)(?<!,[ \t]\n)(?<!,[ \t]\r\n)"
            "(?:(?!" + C_MACRO_FUNC_START_GUARD + ")"
            # =====================================================================
            # [ CONTEXT: C++ FUNCTION AST EXTRACTOR & REDOS SHIELD]
            # PURPOSE: Anchors executable logic blocks (methods/functions) in C++.
            # VULNERABILITY: C++ allows multi-line function signatures and complex
            #   return types (e.g., `std::vector<int> \n myFunc()`). In files with
            #   massive macro lists (like hardware register maps), the `[ \t\n]+`
            #   allowances cause catastrophic backtracking (ReDoS).
            # THE "IRON WALL" FIX: `(?![ \t]*#)` is a negative lookahead injected at
            #   high-risk multi-line boundaries. It explicitly forbids the regex engine
            #   from crossing into preprocessor directives, capping the permutation tree.
            # =====================================================================
            r"^[ \t]*"
            + _SCOPE_MACRO_LINE
            +
            # BUG FIX (false-positive correctness): the return-type loop
            # (item 4) never excluded control-flow keywords from being
            # consumed as a generic return-type word -- only the later
            # identifier-capture shield (item 5) excluded them from
            # being the FUNCTION NAME itself. This let a two-word
            # control-flow form slip through: `if constexpr (x) {}`
            # falsely matched with "constexpr" captured as the function
            # name ("if" consumed by the loop, "constexpr" landing in
            # the identifier position, which the shield doesn't reject).
            # Rejects any line starting with one of these keywords
            # outright, before the loop even starts.
            # #3772: a definition after a namespace opener on the same line
            # (`namespace n { T Box<T>::get() {...} }`).
            r"(?:namespace(?:[ \t]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*){0,5})?[ \t]*\{[ \t]*){0,3}"
            # #6266: `case T(x):` before a block is a label, not a definition named `T`; a Qt `foreach (..) {` is a loop.
            r"(?!(?:if|for|while|switch|catch|else|case|__except|__finally|RpcExcept|RpcFinally|foreach|Q_FOREACH|forever)\b)"
            # #6266: an indented `SERVER_ONLY(\n if (x) {..})` (the body starts on the next line) or `AGOBJECT_FOREACH_CHILD(d,
            # &list, t) {` (an address-of argument) is a statement macro inside a body, not a definition. Plain-identifier
            # arguments (`DEFINE_THING(a, b) {`) stay a definition; column 0 is the function-macro branch's, below.
            r"(?!(?<=[ \t])[A-Z][A-Z0-9]*_[A-Z0-9_]*[ \t]*\((?:[ \t]*\n|[^()\n]*&))"
            r"(?:template[ \t\n]*<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>[ \t\n]*)?"
            # 2. LINKAGE & STORAGE MODIFIERS (Now supports vertical formatting)
            r"(?:(?:static|inline|extern|virtual|_Noreturn|constexpr|consteval|constinit|__inline__|__forceinline)[ \t\n]+){0,5}"
            # 3. COMPILER ATTRIBUTES PRE-TYPE (Includes C23 [[...]])
            # #2460: also a SAL / entry-point annotation macro -- a `__`- or
            # `_Uppercase`-prefixed identifier optionally taking a bracketed
            # argument (`__control_entrypoint(DllExport)`, `_Ret_maybenull_`,
            # `_Check_return_`). Bounded to that naming shape so it can't eat
            # an ordinary lowercase function call as a phantom prefix.
            r"(?:(?:__attribute__[ \t]*\((?:[^)(]|\([^)]*\))*\)|\[\[[^\]]*\]\]|__declspec[ \t]*\([^)]*\)|(?:__[a-z]["
            + ID_CONTINUE
            + r"]*|_[A-Z][A-Za-z0-9]*_)(?:[ \t]*\((?:[^)(]|\([^)]*\))*\))?)[ \t\n]*){0,5}"
            # 4. THE RETURN TYPE (Pointers/references explicitly bound)
            # [IRON WALL]: Prevents the engine from reading a `#define` on the next line as a return type.
            # [POINTER AMBIGUITY FIX]: Strictly enforces sequential evaluation of pointers and spaces.
            r"(?:(?:struct|union|enum)[ \t\n]+)?"
            # BUG FIX (Rule 11): the return-type's flat `<[^>]*>` broke
            # on any nested template argument (`std::vector<std::pair<
            # int,int>>`, `std::map<K, std::vector<V>>`) -- extremely
            # common in real C++ -- causing the whole rule to never
            # match at all (no fallback path exists once the return
            # type fails to consume correctly). Extended to a bounded
            # 2-level nesting tolerance.
            # BUG FIX (Rule 14): this loop's trailing `[ \t\n]+` and the
            # parameter block's leading `[ \t\n]*` (item 7 below) are
            # two effectively-adjacent unbounded whitespace quantifiers
            # -- once a real function never follows (no `(` anywhere),
            # the engine must retry every possible split of the same
            # trailing whitespace run across both gaps, O(n^2).
            # Confirmed ~4x/doubling, 2.8s at n=32000 on a bare
            # `"int foo" + " "*n` payload. Bounded both to `{1,200}`.
            # BUG FIX (#1263): `[*&]*[ \t\n]{1,200}` demanded the pointer/
            # reference symbol sit glued to the type with MANDATORY
            # trailing whitespace before the name -- matching only the
            # `Type* name()` style. Real-world C++ (including large chunks
            # of the language-crucible corpus, e.g. Godot's `Type
            # *name()` / `Type * name()`) overwhelmingly puts the space
            # BEFORE the star instead, with the star landing glued to the
            # name (no trailing whitespace at all left to consume) --
            # that shape couldn't complete this loop iteration, so the
            # entire rule failed to match and the whole function
            # definition was invisible, not just misclassified. Split
            # into two bounded alternatives: one or more pointer/
            # reference symbols (with optional bounded whitespace on
            # EITHER side of the run, covering `Type*name`, `Type* name`,
            # `Type *name`, and `Type * name` alike), or -- when no
            # pointer/reference symbol is present at all -- the original
            # mandatory whitespace run (still the only valid separator
            # between two bare words like `void foo`). The two
            # alternatives never both match the same span (one requires a
            # literal `[*&]`, the other forbids consuming past the first
            # non-whitespace char), so this doesn't reopen the Rule 14
            # backtracking gap the surrounding bounds were built to close.
            # OPERATOR-KEYWORD GUARD: no segment of a return-type word may be
            # the `operator` keyword. Without this, `Box::operator Payload()`
            # was read as return type `Box::operator` + function `Payload`.
            r"(?:(?![ \t]*#)(?!operator\b)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::(?!operator\b)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*"
            r"(?:<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?"
            r"(?:[ \t]{0,20}[*&]{1,5}[ \t\n]{0,200}|[ \t\n]{1,200})){0,5}"
            # 5. THE "NOT A FUNCTION" SHIELD
            # Prevents control flow (if, while) and primitive types from being captured as function names.
            r"(?!(?:if|for|while|switch|return|catch|__except|__finally|RpcExcept|RpcFinally|else|elif|sizeof|alignas|new|delete|ARGS\d+|NOARGS|int|float|double|char|void|long|short|unsigned|signed|bool|INTEGER|LOGICAL|real|__attribute__|__declspec|__asm__)\b)"
            # #5630: a macro-statement loop or observer dispatch is a statement, not a definition: doomsday's
            # `DE_FOR_EACH_CONST(T, i, c)\n{`, `DE_FOR_OBSERVERS(i, a)`, `DE_NOTIFY_PUBLIC(Swap, i) {`, `DE_NOTIFY_VAR(`.
            r"(?!DE_(?:FOR_(?:EACH|OBSERVERS)|NOTIFY)(?![" + ID_CONTINUE + r"]*[a-z]))"
            # #6266: doomsday's `LOG_AS("Updater")` opens a log section with no `;`, so `LOG_AS("X")\n try {` reads as a
            # function-try-block head (`f() try {`) and the real function loses its body's calls to a phantom `LOG_AS`.
            r"(?!LOG_AS(?![" + ID_CONTINUE + r"]))"
            # #5630: gzdoom's scripting-call macros open a block like `if` (`IFVIRTUALPTRNAME(act, "Cls", Fn)\n{ VMCall(..); }`).
            r"(?!IF(?:VM|(?:OVERRIDEN)?VIRTUAL(?:PTR)?(?:NAME)?)(?![" + ID_CONTINUE + r"]))"
            # #5630: moodycamel's `MOODYCAMEL_CONSTEXPR_IF (c) {..}` (`if constexpr`) and `MOODYCAMEL_CATCH(...) {..}` open a block.
            r"(?!MOODYCAMEL_(?:CONSTEXPR_IF|CATCH)(?![" + ID_CONTINUE + r"]))"
            # 6. THE IDENTIFIER CAPTURE (FUNCTION IDENTIFIER - GROUP 1)
            # [IRON WALL]: Ensures the actual function/operator name isn't hijacked by a macro definition.
            # OUT-OF-LINE OPERATOR FIX (epic #813/#821): the operator alternatives had no
            # allowance for a preceding class-qualifier (`TargetClass::operator=`, `TargetClass::
            # operator==`), unlike the plain-identifier alternative which already supports
            # `(?:[a-zA-Z_]\w*::)*`. Out-of-line operator overload definitions (defined in a
            # .cpp file, declared in the header) are mainstream, common C++ -- completely
            # invisible to func_start before this fix.
            # CALL / CONVERSION OPERATORS: two more operator shapes.
            #   - function-call operator `Widget::operator()(int x)`: the symbol
            #     alternative can't take it (its class excludes `(`), so the
            #     literal `()` gets its own branch; the real parameter list
            #     follows in item 7.
            #   - conversion operator `Handle::operator bool()`,
            #     `Path::operator std::string()`, `operator const char*()`,
            #     `operator Vector<T>()`: up to two cv-qualifiers, a qualified
            #     type name (at most 10 `::` segments), an optional 2-level
            #     template argument list and an optional pointer/reference run.
            #     Tried after `new`/`delete` so those keep their own branch.
            #   Every repeat is bounded or separated by a literal (`::`, `<`),
            #   so no two quantifiers compete for the same characters.
            r"(?![ \t]*#)((?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*operator[ \t]*[^a-zA-Z_\s(]+|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*operator[ \t]*\(\)|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*operator[ \t]+(?:new|delete)(?:\[\])?|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*operator[ \t]+(?:(?:const|volatile)[ \t]+){0,2}(?:::)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:::["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*){0,10}(?:<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?(?:[ \t]{0,20}[*&]{1,5})?|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            + _TPL_QUAL
            + r"::)*[~"
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)"
            # 7. THE PARAMETER BLOCK (Supports vertical gap)
            # [NESTED PARENTHESIS FIX]: Uses 1-Level Nesting Trick to swallow function pointers without ReDoS.
            # [LAMBDA-ARGUMENT SHIELD] (#2013): a lambda passed as a constructor argument or
            # member-initializer-list entry (`m_draggingState([this]() { ... }),`,
            # `std::thread([...]() { ... }).detach();`) balances its own parens just fine, but
            # nothing AFTER the closing `)` distinguishes "this was a real function's own
            # parameter list" from "this was a call passing a lambda" -- the very next
            # non-whitespace token legitimately IS `{` either way (a real function body, or,
            # for the initializer-list case, the ENCLOSING constructor's own body), so stage 10
            # can't tell them apart. The one reliable, local signal: a real C++ parameter list
            # can never syntactically START with a bare `[` -- only a lambda's capture-list
            # does that (`[this]`, `[=]`, `[&x]`, `[]`); the sole exception is a parameter-level
            # `[[attribute]]`, which always has a literal DOUBLE bracket. Confirmed via direct
            # testing: FancyZones.cpp's `m_draggingState`/`std::thread` false positives are both
            # this exact shape, and every `[[attribute]] Type param` case in the existing
            # extraction gauntlet still matches (the lookahead only excludes a single `[` NOT
            # immediately followed by a second one).
            # #5462: a parameter list holds no `;` and no brace other than a flat brace-init default
            # (`= {}`, `= {1, 2}`). A call passing a multi-line lambda AFTER its first argument
            # (`walk(node, [&](T& x) noexcept {` ... `if (f(x)) {`) otherwise ran through the
            # lambda's body to a later `) {` and was counted as a definition of `walk`.
            # #6266: the brace-init default may hold a flat call, `Line(const WrappedLine &ln = {CString(), 0})` (doomsday):
            # without it the nested constructor was no unit and its head's calls went to the enclosing class.
            r"[ \t\n]{0,200}(?:ARGS\d+\s*\([^)]*\)|\((?![ \t\n]{0,20}\[(?!\[))(?:[^)(;{}]|\([^);{}]*\)|\{(?:[^(){};]|\([^(){};]*\))*\})*\)|NOARGS)"
            # 8. POST-PARAMETER MODIFIERS & TRAILING RETURN TYPES
            # [OVERLAP PREVENTION]: Removed ambiguous \s* inside attribute matcher.
            # #5462: also `noexcept(expr)`, `throw(...)`, a specifier macro (`readBit() THROWS {`),
            # a trailing return type with cv-qualifiers, `decltype(...)`, commas or a pointer
            # (`-> const char *`), a C++20 `requires` clause and a function-try-block (`f() try {`).
            r"(?:[ \t\n]+(?:const|volatile|noexcept(?:[ \t]*"
            + _PARENS
            + r")?|throw[ \t]*"
            + _PARENS
            + r"|override|final|&{1,2}|__attribute__\((?:[^)(]|\([^)]*\))*\)|\[\[[^\]]*\]\])|"
            + _SPEC_MACRO
            + r"|"
            + _ANNOT_MACRO
            + r"){0,10}"
            r"(?:[ \t\n]*->[ \t]*(?:(?:const|volatile|typename|unsigned|signed|long|short|struct|enum)[ \t]+){0,4}(?:decltype[ \t]*"
            + _PARENS
            + r"|"
            + _RET_TOKEN
            + r"(?:,[ \t]*"
            + _RET_TOKEN
            + r"){0,10})(?:[ \t]*[*&]{1,3})?)?"
            r"(?:[ \t\n]+requires[ \t\n(][^{};#]{0,300})?"
            r"(?:[ \t\n]+try)?"
            # #5630: a macro class head is a chain, `DE_PIMPL(X),\nDE_OBSERVES(A, B)\n{`: the unit starts at the first
            # macro, not at the last one before the `{`.
            r"(?:[ \t\n]*,[ \t\n]*[A-Z][A-Z0-9_]{2,}[ \t]*\((?:[^()]|\([^()]*\))*\)){0,8}"
            # 9. THE K&R C AND C++ CONSTRUCTOR GAP (ReDoS mitigated via Strict Bounding)
            # Handles C++ initializer lists (e.g., `MyClass() : a(1) {`) and legacy K&R declarations.
            # [IRON WALL - CATASTROPHIC BACKTRACKING FIX]:
            # We enforce strict numeric bounds (`{0,500}` and `{0,100}`) instead of `+` or `*`.
            # This caps the permutation tree instantly.
            # #5630: an entry whose argument holds a flat brace-init (`hiddenTags({"a", "b"})`, `ids{1, 2}`) is
            # consumed whole (a lambda argument's body too, to three brace levels), so its `{` is not taken for the
            # body's; an entry that does not balance falls back to the plain run below.
            # #6266: a computed-goto label macro (`OP(CLSS):\n{`, `OP(RET):\n if (..) {`, `OP(X):\n#if 0`) is no
            # initializer list: its colon is followed at once by a brace, a directive or a statement keyword.
            r"(?:[ \t\n]*(?![ \t]*#):(?![ \t\n]*(?:[{#]|(?:if|for|while|switch|return|do|else|goto|case|break|continue)\b))"
            r"(?:(?:[^{;(]|\((?:[^(){}]|\([^()]*\)|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})*\)|(?<=["
            + ID_CONTINUE
            + r">])\{[^(){};]*\}){0,2000}(?=[ \t\n]*\{)|[^{;]{0,2000})|(?:[ \t\n]+(?![ \t]*#)["
            + ID_START
            + r"][^(){};]{0,100};){1,20})?"
            # 10. THE IGNITION (The opening brace confirming it is a definition, not a declaration)
            r"[ \t\n]*\{" + "|" + C_MACRO_FUNC_START_SOURCE + ")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # =====================================================================
        # [ THE C++ ATTRIBUTE & TEMPLATE SHIELD ]
        # C++ entity declarations can be preceded by massive, multi-line templates
        # and C++20 `[[attributes]]` wedged directly before the class name.
        # FIX 1 (Negative Test): Dropped standard C-style `enum` to avoid hallucinating
        # minor constants; restricted to strongly-typed `enum class` / `enum struct`.
        # FIX 2 (Pathological): Injected `(?:\[\[[^\]]*\]\][ \t\n]*){0,5}` to step
        # over attributes, converted `\s*` to `[ \t\n]*` for the template wrapper,
        # and added the exact capture group `([a-zA-Z_]\w*)`.
        # =====================================================================
        # BUG FIX (Rule 11): the template-skip's flat `<[^>]*>` broke on
        # any nested default template argument (`template<typename T =
        # std::vector<int>> class Foo`), truncating at the inner `>` and
        # failing to match at all on the (very common) single-line form
        # -- the multi-line form appeared to "work" only because the
        # optional template group could be skipped entirely via
        # backtracking, re-anchoring on a later line's bare `class Foo`.
        # Extended to the same bounded 2-level nesting tolerance used in
        # func_start's return type.
        "class_start": re.compile(
            r"^[ \t]*(?:export[ \t\n]+)?"
            r"(?:template[ \t\n]*<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>[ \t\n]*)?"
            r"(?:class|struct|union|enum[ \t\n]+class|enum[ \t\n]+struct"
            # #11122: a plain `enum Name {` / `enum Name : T {` is a named type; `enum Name x;` (a C-style use) is not,
            # so the body's `{` must follow the name within a bounded gap
            r"|enum(?=[ \t\n]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[^;(){}=,*]{0,120}\{))[ \t\n]+(?:(?:\[\[[^\]]*\]\]|__attribute__[ \t]*\((?:[^)(]|\((?:[^)(]|\([^)(]*\))*\))*\))[ \t\n]*){0,5}"
            # a specialization written with its qualifier (`struct fmt::formatter<T>`) is the unit `formatter<T>`,
            # not the namespace `fmt`: step over each `Name::` and capture the last segment
            r"(?:[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*::[ \t]*)*"
            # #6266: an export macro between the keyword and the name (`class LIBGUI_PUBLIC ImageItem : Item`) is not
            # the class: step over an ALL-CAPS word that a second identifier (not `final`) follows
            r"(?:[A-Z][A-Z0-9_]+[ \t\n]+(?=[" + ID_START + r"])(?!final\b))?"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*(?:<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?)"
            # #11125: a bodiless declaration (`class X;`, `enum class X : int;`, `struct T x = {0};`, `struct T *p,`) is not
            # a named type: no `;` `(` `)` `=` may come before the next `{` or `}` (bounded, no nesting, linear)
            r"(?![^;{}()=]{0,120}[;()=])",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        "safety": re.compile(
            r"\b(try|catch|finally|std::unique_ptr|std::shared_ptr|std::weak_ptr|override|final|noexcept|static_assert|assert|std::optional|std::expected|std::span|std::variant|std::lock_guard|std::atomic)\b"
            # #11123: the handled-absence member call `.value_or(` / `->value_or<T>(`
            r"|(?:\.|->)[ \t]{0,20}value_or(?=[ \t]{0,20}(?:<(?:[^<>()\n]|<[^<>()\n]{0,40}>){0,60}>)?[ \t]{0,20}\()"
            # #12186 (keyword depth V4): C's vocabulary, then checked access, range and alternative checks, checked
            # downcasts, parsing, failure handlers and library assertion macros. Bare `CHECK(` is a test framework's.
            r"|" + _C_SAFETY_CALLS + r"|\bstd::(?:ranges::)?(?:clamp|in_range|get_if|holds_alternative|from_chars)"
            r"(?=[ \t]{0,20}[(<])"
            r"|\bdynamic_(?:pointer_)?cast(?=[ \t]{0,20}<)"
            r"|(?:\.|->)[ \t]{0,20}(?:at(?=[ \t]{0,20}\((?![ \t]{0,20}\)))|has_value(?=[ \t]{0,20}\())"
            r"|" + _C_CALL_SITE + r"(?:set_terminate|set_new_handler|Expects|Ensures|BOOST_(?:STATIC_)?ASSERT(?:_MSG)?"
            r"|(?:ABSL_(?:RAW_|INTERNAL_)?)?D?CHECK_(?:EQ|NE|LE|LT|GE|GT|NOTNULL|OK|STREQ|STRNE|STRCASEEQ|STRCASENE|NEAR|DOUBLE_EQ|FLOAT_EQ|INDEX|BOUNDS)|ABSL_(?:RAW_|INTERNAL_)?D?CHECK|DCHECK)(?=[ \t]*\()"
            r"|" + _C_PROJECT_ASSERTS
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Swallowing errors or bypassing types. EXCLUDES standard casting (Phase 5).
        # BUG FIX (Rule 9): `void\s*\*` ends in `*` (non-word) but shared
        # a trailing `\b` with word-ending `std::any` -- the boundary
        # could only fire if a word character immediately followed the
        # `*` with zero whitespace (`void *p`), breaking on the equally
        # common `void* p`/`void * p` forms and any non-identifier
        # continuation (`(void*)src`). Pulled out with only a leading
        # `\b`.
        # #12190: the casts that reinterpret or drop const, C-style pointer casts, and a check switched off.
        "safety_bypasses": re.compile(
            r"\bstd::any\b|\bvoid\s*\*|catch\s*\(\s*\.\.\.\s*\)"
            r"|\b(?:reinterpret_cast|const_cast)\b"
            r"|\bstd::(?:reinterpret_pointer_cast|const_pointer_cast|launder|bit_cast)\b"
            r"|" + _C_POINTER_CAST + r"|" + _C_CHECK_OFF
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and low-level blits. EXCLUDES prints (Phase 5).
        # #2878 contract C2: call form -- Godot's `bool exit = false; exit = true;` is an
        # identifier, `"Thread exit status"` is prose; C5 memcpy/memset are memory primitives,
        # not a danger family; setjmp is the landing point, longjmp the site.
        # #12170: the C calls plus the C++ and Qt forms.
        "high_risk_execution": re.compile(
            _C_RISK_CALLS
            # #12189: Qt's fatal log, Boost.DLL, a script engine's evaluate, a whole-database drop.
            + r"|\bqFatal[ \t]*\(|\bboost::dll::(?:import(?:_symbol|_alias)?|shared_library)\b[ \t]*(?=[<({\w])"
            r"|(?<!\w)(?:m_)?(?:\w{0,20}Engine|engine)(?:\.|->)evaluate[ \t]*\(|(?:\.|->)(?:dropDatabase|DropDatabase)[ \t]*\("
            r"|\bstd::terminate[ \t]*\(|\b(?:boost::process|bp)::(?:system|child|spawn)\b|(?:\.|->)(?:flushdb|flushall)[ \t]*\(|\bQProcess::(?:start|startDetached|execute)[ \t]*\("
            r"|(?<!\w)(?:[pP]roc|[pP]rocess|m_process)(?:\.|->)(?:start|startDetached|startCommand|kill|terminate)[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w.>])(?:\w{1,30}::){0,3}remove_all[ \t]*\((?![ \t]*(?:const\b|\)))|(?:\.|->)removeRecursively[ \t]*\("
            r"|\bpermissions[ \t]*\(" + ARGS + r"\bperms::set_[ug]id\b"
        ),
        # 9. io (I/O & Network Boundaries)
        "io": re.compile(
            r"\b"
            + _C_NOT_CONSOLE
            + r"(std::fstream|std::ifstream|std::ofstream|std::filesystem|fopen|fread|fwrite|socket|recv|send|asio::|curl_easy_perform|std::cin)\b"
            # #8868 libc/POSIX transfer calls, call form only; member calls and longer names stay out.
            r"|(?<![.>\w])"
            + _C_NOT_CONSOLE
            + r"(?:fgets|fputs|fgetc|fputc|mmap|pread|pwrite|recvfrom|sendto|recvmsg|sendmsg)[ \t]{0,4}\("
            # #12184: C's vocabulary, the global-namespace POSIX call, and the iostream forms whose arguments name them.
            r"|" + _C_IO_CALLS + r"|(?<![\w>])::(?!write" + _C_CONSOLE_FD + r")(?:read|write|open)[ \t]{0,4}\("
            r"|\.open[ \t]{0,4}\([^;\n]{0,160}?\bstd::ios(?:_base)?::(?:in|out|app|ate|trunc|binary)\b"
            r"|\.(?:read|write)[ \t]{0,4}\([ \t]{0,4}reinterpret_cast[ \t]{0,4}<[ \t]{0,4}(?:const[ \t]{1,4})?"
            r"(?:(?:unsigned|signed)[ \t]{1,4})?char[ \t]{0,4}\*"
            r"|\.(?:read|write)[ \t]{0,4}\([^;\n]{0,160}?\bstd::streamsize\b"
            # #9335 a capitalised class's static open (`FileAccess::open(`, `DirAccess::open(`): a file or directory handle.
            r"|\b[A-Z]\w{2,40}::open[ \t]{0,4}\("
        ),
        # 10. api (Public / Exported Surface)
        # Code exposed to the world. Explicit visibility and module exports.
        # BUG FIX (Rule 9): `public:`, `__declspec(dllexport)`, and
        # `__attribute__((visibility("default")))` all end in non-word
        # characters (`:`/`)`) but shared a trailing `\b` with
        # word-ending `export module`/`export import`/`export class` --
        # the boundary could never fire for the realistic forms
        # (whitespace/newline follows `public:`; nothing but whitespace
        # follows the closing `)`). Pulled all three out with only a
        # leading `\b`.
        "api": re.compile(
            r"\b(?:export\s+module|export\s+import|export\s+class)\b|"
            r'\bpublic:|__declspec\(dllexport\)|__attribute__\(\(visibility\("default"\)\)\)|'
            r"^[ \t]*export\b(?!\s*module)",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. Includes moves and increments.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `mutable` / `std::atomic` name mutable state (contract corollary 2), `std::move`
            # is a cast and `&` a borrow (corollary 3): none of them writes anything.
            # `std::swap`/`std::exchange` and the container mutators do.
            # #3072: the call parens in the swap/mutator arms bind with `[ \t]*`,
            # not `\s*` -- the paren must open on the same line as the method
            # name. That loses only the pathological `x.push_back\n(v)` layout
            # (zero occurrences corpus-wide when narrowed) and makes every arm
            # provably newline-free, which is what lets this rule opt into
            # `_line_gates` below.
            _C_STATE_MUTATION + r"|\bstd::(?:swap|exchange)[ \t]*\(|\bstd::mem::(?:swap|replace)[ \t]*\("
            r"|(?:\.|->)(?:push_back|push_front|emplace_back|emplace_front|emplace|insert|erase|clear"
            r"|pop_back|pop_front|push|pop|append|resize|assign|swap)[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out execution logic indicating dead features. MUST enforce that the structural keyword immediately follows the comment token.
        # BUG FIX (Rule 12): only checked `//` line comments, entirely
        # missing `/* */` block comments despite cpp being a
        # `standard_block` language where both styles are equally
        # idiomatic (`/* if (x) foo(); */`).
        "dead_code": re.compile(
            commented_keyword_statement(
                "auto|class|struct|std::cout|std::print|printf|void|int",
                paren_keywords="if|for|while",
                semicolon_keywords="return",
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/**`, `///` and the Doxygen tags (`@param`,
        # `\param`, ...) were independent alternatives, so one Doxygen
        # comment counted doc proportional to its tag density. Block form
        # first (bounded 0,15000 chars non-greedy span, the #2658 shape),
        # then the line-marker form so `/// @param x` is one hit per line,
        # not two; bare tags stay last so a tag outside any doc comment
        # still counts. Banner guard: `/****` box borders (2+ extra stars) and
        # one-line `/*** section ***/` boxes are not Doxygen blocks, but a
        # `/***` + newline docblock is; `(?<!/)///(?!/)` drops `////` dividers.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|@param|@return|@brief|@details|@tparam"
            r"|\\param|\\return|\\brief|\\details|\\tparam"
        ),
        # 14. test (Testing & Assertions)
        # Triggers indicating internal verification. Anchors explicit GTest/Catch2 macros and prevents prose collisions.
        # #11121: the GoogleTest, Catch2 / doctest, Boost.Test, CppUnit and CUnit macros the contract names. `FAIL` /
        # `SUCCEED` and `SetUp` / `TearDown` are everyday words, so only the empty call and the declaration count.
        "test": re.compile(
            r"\b(?:TEST(?:_F|_P|_CASE(?:_METHOD)?|_METHOD)?|TYPED_TEST(?:_P)?"
            r"|(?:TEMPLATE|DOCTEST)_\w{0,60}TEST_CASE\w{0,40}|BOOST_(?:\w{1,40}_)?TEST_CASE(?:_TEMPLATE)?"
            r"|BOOST_(?:WARN|CHECK|REQUIRE|TEST)(?:_\w{1,60})?|CPPUNIT_(?:ASSERT\w{0,40}|FAIL)"
            r"|CU_(?:ASSERT|PASS|FAIL)\w{0,40}|ADD_FAILURE(?:_AT)?|ON_CALL|MOCK_(?:CONST_)?METHOD\w{0,20}"
            r"|SECTION|REQUIRE|CHECK|EXPECT_[A-Z0-9_]+|ASSERT_[A-Z0-9_]+|Catch::|GTest)\b"
            r"|\b(?:FAIL|SUCCEED)\s*\(\s*\)"
            r"|\bvoid\s+(?:\w{1,60}::)?(?:SetUp|TearDown)(?:TestSuite|TestCase)?\s*\(\s*(?:void\s*)?\)(?=\s*(?:override\b|\{))"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: starting, scheduling or awaiting work, not a type in a signature. `std::mutex` and the other primitives are
            # `sync_locks`'.
            r"\bco_await\b|\bstd::j?thread\s{0,20}(?:\w{1,60}\s{0,20})?[({]|\bstd::async\b\s{0,20}[<(]"
            r"|\bstd::(?:packaged_task|promise)\s{0,20}<[^;{}]{1,120}>\s{0,20}\w{0,60}\s{0,20}[;({]"
            r"|\bstd::execution::par(?:_unseq)?\b|\basio::(?:post|dispatch|defer|co_spawn)\s{0,20}\(|\btbb::parallel_\w{1,20}"
            r"|\bQTimer::singleShot\s{0,20}\(|\bQtConcurrent::\w{1,30}\s{0,20}\("
            r"|(?:(?:[tT]hread|[wW]orker)\w{0,20}|\b(?:t|th|thr)\d?)(?:\.|->)join\s{0,20}\(\s{0,20}\)|[fF]ut(?:ure)?\w{0,20}(?:\.|->)(?:get|wait)\s{0,20}\(\s{0,20}\)|"
            + _C_CONCURRENCY_CALLS
        ),
        # 16. ui_framework (UI / View Components)
        # BUG FIX (Rule 9): `slots:`/`signals:` end in `:` (non-word) but
        # shared a trailing `\b` with word-ending siblings -- broke on
        # the realistic Qt form (`signals:` followed by a newline, never
        # a word character). `ImGui::` also ends in non-word (`::`) but
        # verified self-healing: real usage is always immediately
        # followed by an identifier (`ImGui::Begin(...)`), so left as-is.
        "ui_framework": re.compile(
            r"\b(?:Q_OBJECT|QWidget|wxFrame|ImGui::|Fl_Window)\b|\bslots:|\bsignals:"
            # #12170: Qt widgets and layouts -- built on the heap, in a smart pointer or as a value, or subclassed --
            # their static dialogs, and the setters only a widget has.
            r"|\bnew[ \t]+" + _QT_WIDGETS + r"\b|\bmake_(?:unique|shared)<[ \t]*" + _QT_WIDGETS + r"[ \t]*>"
            r"|\b(?:public|protected|private)[ \t]+" + _QT_WIDGETS + r"\b"
            r"|(?<!class )(?<!new )\b" + _QT_WIDGETS + r"[ \t]+\w{1,60}[ \t]*[({;]"
            r"|\b(?:QMessageBox|QFileDialog|QInputDialog|QColorDialog|QFontDialog)::\w{1,40}[ \t]*\("
            r"|(?<!uilder)(?:\.|->)(?:addWidget|addLayout|setLayout|setText|setStyleSheet|setWindowTitle|setCentralWidget|setPixmap"
            r"|setPlaceholderText|setToolTip)[ \t]*\(|(?:\.|->)findChild(?:ren)?[ \t]*<"
            # #12170: wxWidgets controls and sizers, and Win32.
            r"|\b(?:new|public)[ \t]+wx(?:Panel|Dialog|Button|BitmapButton|StaticText|TextCtrl|CheckBox|RadioButton|Choice"
            r"|ComboBox|ListBox|ListCtrl|TreeCtrl|Notebook|Slider|Gauge|SpinCtrl|Menu|MenuBar|ToolBar|StatusBar|App"
            r"|BoxSizer|StaticBoxSizer|GridSizer|FlexGridSizer|GridBagSizer)\b|\bwxMessageBox[ \t]*\("
            r"|" + _WIN32_UI_CALLS + r"[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        "closures": re.compile(
            # #9441: a lambda introducer `[` never directly follows an identifier character or `]`; an array
            # declarator / subscript (`a[] {..}`, `new int[3]{..}`, `m[2] {}`) always does.
            r"(?<!["
            + ID_CONTINUE
            + r"\]])\[[^\]]*\]\s*(?:<[^>]*>\s*)?(?:\([^)]*\))?\s*(?:(?:mutable|constexpr|consteval|noexcept)\s+)*(?:mutable|constexpr|consteval|noexcept)?\s*(?:->\s*["
            + ID_CONTINUE
            + r":<>_]+)?[ \t]*\{"
        ),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract: `static`/`extern`/`thread_local` on a DATA declaration
            # is a binding with program lifetime (file scope, class-static or a
            # function-static); on a procedure it declares linkage, not state
            # (corollary 4: `static void f();`, `extern "C" {`). The lookahead stops
            # at `=`, so `static T x = f();` still counts; `static thread_local` is
            # one declaration, one hit.
            r"\b(?:(?:extern|static)(?![ \t]*(?:assert\b|\"))(?:[ \t]+thread_local)?|thread_local)\b(?![^;=\n({]{0,200}\()"
            r"|(?<!static )\binline[ \t]+constexpr\b",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        # #9335: `[[fallthrough]];` / `[[likely]];` stand alone as a statement and attach to no declaration; an
        # attribute that precedes a declaration or statement is not followed by `;`.
        "decorators": re.compile(r"\[\[\s*[" + ID_START + r":][^\]]*\]\](?![ \t]*;)"),
        # 20. generics (Generics / Type Parameters)
        # #11123: the contract names an instantiation too (`std::vector<int>`, `make_unique<Foo>(`): a name glued to a flat
        # list of type-like arguments (the innermost list of a nested one). Not a named cast's `<T>` (explicit_casts'),
        # an `#include<..>` or a spaced comparison `a < b`.
        "generics": re.compile(
            r"\btemplate\s*<[^>]*>|\b(?:concept|requires)\b"
            r"|\b(?!(?:static_cast|dynamic_cast|reinterpret_cast|const_cast|bit_cast|include)\b)[A-Za-z_]\w*+<"
            rf"{_CPP_TYPE_ARG}(?:,{_CPP_TYPE_ARG}){{0,8}}[ \t]*>"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # Range pipelines acting as functional mappers.
        "comprehensions": re.compile(
            r"\b(std::ranges::|std::views::|views::|std::transform|std::accumulate|std::reduce|std::for_each|std::filter)\b|\|\s*std::views::"
            # #12170: the filtering, folding and testing algorithms beside them
            r"|\bstd::(?:copy_if|remove_copy_if|remove_if|erase_if|partition_copy|transform_reduce|inner_product|for_each_n"
            r"|any_of|all_of|none_of|count_if|find_if(?:_not)?)\b"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): a `<cmath>` / special function in its call form, qualified (`std::sqrt(`) or
        # bare (c's `_C_MATH_FUNCS`, not `obj.log(` or a declaration), never the utilities (abs, floor, ceil, round, trunc,
        # min, max); the library numeric, array, SIMD and random-engine types; Eigen, Blaze and GLM; CUDA runtime and OpenGL
        # calls; and the include of a numeric header.
        "scientific": re.compile(
            r"\b(?:Eigen|blaze|glm)::|\b(?:cblas|LAPACKE|gsl)_|\bdgemm\b|\b__m(?:64|128|256|512)\b"
            r"|\bstd::(?:complex|valarray|mdspan|simd|linalg|numbers|mt19937(?:_64)?|random_device|default_random_engine"
            r"|minstd_rand0?|ranlux(?:24|48)(?:_base)?|knuth_b|\w{1,30}_distribution)\b"
            r"|\bstd::(?:" + _CPP_STD_MATH + r")[ \t]*[(<]|\b(?:cuda|gl)[A-Z][A-Za-z0-9]{1,40}[ \t]*\("
            r"|#[ \t]*include[ \t]*<(?:cmath|complex|random|valarray|numbers|linalg|math\.h|Eigen/\w{1,30}|glm/[\w/.]{1,60})>"
            r"|" + bare_math_call(_C_MATH_FUNCS)
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # SFINAE, compile-time reflection, and macros.
        # BUG FIX (Rule 9): `sizeof...` ends in `.` (non-word) but shared
        # a trailing `\b` with word-ending siblings -- the realistic
        # form (`sizeof...(Args)`) is immediately followed by `(`, also
        # non-word, so no boundary transition ever occurs and this
        # alternative could never fire. Pulled out with only a leading
        # `\b`.
        # #12170: compile-time features (`decltype`, `if constexpr`) are not sites and `#define` is `macros`' (owner ruling 2026-12-26).
        "reflection_metaprogramming": re.compile(
            _C_REFLECTION_CALLS
            + r"|\btypeid[ \t]*\(|\b(?:abi::)?__cxa_demangle[ \t]*\(|\bQMetaObject::\w{1,30}[ \t]*\(|(?:->|\.)metaObject\(\)|(?:->|\.)(?:setProperty[ \t]*\(|property[ \t]*\([ \t]*\")|\bstd::stacktrace::current[ \t]*\("
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            r'^[ \t]*(?:#[ \t]*(?:include_next|include|embed)\s*[<"][^>"]+[>"]|import\s+['
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".:]*\s*;|export\s+import\s+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".:]*\s*;)",
            re.M,
        ),
        "_dependency_capture": re.compile(
            r'^[ \t]*(?:#[ \t\n]*(?:include_next|include|embed)[ \t\n]*[<"]([^>"]+)[>"]|(?:export\s+)?import\s+(['
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".:]*)\s*;)",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 the copyright notice and the license's own prose out (62 -> 1); \author, keyed lines, Xcode's dated `Created by` in
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|\\author[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*//+[ \t]*Created[ \t]+by[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]+on[ \t]+\d[^\n]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": C_FAMILY_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust,
        # and c earlier in this epic (the 9th hit). Bounded both
        # quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: inja's namespace is lower case and its render is the site; Drogon's view response and Crow's mustache page.
        "ssr_boundaries": re.compile(
            r"\b(?:FCGI_Accept|render_template|ctemplate::|inja::render(?:_to|_file)?[ \t]*\()"
            r"|(?:\.|->)render_file[ \t]*\(|\bnewHttpViewResponse[ \t]*\(|\bmustache::load(?:_text)?[ \t]*\([^()\n]{0,120}\)\.render(?:_string)?[ \t]*\("
            r"|\.render[ \t]*\([ \t]*\"[^\"\n]{1,120}\.(?:html?|xhtml|jinja2?|j2|tera|hbs|mustache|ftlh?|kte|jte|stencil|leaf|tmpl|tpl)\""
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #2899: `signal` anchored to its call form so the word inside prose strings
        # no longer counts.
        # #12196: call forms, not the bare words `slot` / `notify` / `publish`. Qt emit / connect / postEvent, publish and
        # observer calls, broker clients, and readiness waits (ruling 2026-12-26). A condition variable's `notify_one`
        # is not one, nor is `signal(` (handler binding: listeners).
        "events": re.compile(
            r"(?<![\w.>])(?:emit|Q_EMIT)[ \t]+(?=[A-Za-z_])|(?:\.|->)emit[ \t]*\(|\bboost::signals2\b"
            r"|(?:\.|->)(?:publish|Publish|notify|notifyObservers|notifyListeners|notifySubscribers"
            r"|postEvent|sendEvent|dispatchEvent|publishEvent)[ \t]*\("
            r"|\b(?:QCoreApplication|QApplication|QGuiApplication)::(?:postEvent|sendEvent)[ \t]*\("
            # ruling 2026-12-29 (#12170): a signal connected to its handler and a subscription are listeners' alone
            r"|\b(?:create_publisher|advertise)[ \t]{0,4}<"
            r"|\b(?:rd_kafka_new|rd_kafka_produce|mosquitto_new|mosquitto_connect|mosquitto_publish)[ \t]*\("
            r"|\bRdKafka::(?:Producer|KafkaConsumer)::create[ \t]*\(|\bzmq::socket_t\b"
            r"|\b(?:epoll_wait|epoll_pwait|epoll_ctl|kevent|WSAPoll|zmq_poll)[ \t]*\("
            r"|(?<![\w.>])(?<![\w>]::)(?<!\bint )(?<!\bvoid )(?<!\bbool )(?<!\bauto )(?:select|pselect|poll|ppoll)[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(r"\b(boost\.di|fruit::|[I]nject|IServiceCollection)\b"),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"^[ \t]*#[ \t]*(?:define|undef|ifdef|ifndef|if|elifdef|elifndef|elif|else|endif|pragma|warning|error)\b",
            re.M,
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Raw memory addressing and pointer manipulation. CRITICAL: Uses lookbehinds `(?<=[=\s,(])` to strictly capture pointer dereferences `*ptr` and memory addresses `&var` without flagging standard multiplication `a * b` or logical AND `a & b`.
        "pointers": re.compile(
            # Member access. A trailing return type names a type keyword or `std::` where a member name would be.
            r"(?<!\) )(?<!const )(?<!noexcept )(?<!mutable )(?<!override )(?<!\] )(?<!\} )(?<!operator)->"
            r"(?![ \t]{0,8}(?:decltype|typename|const|void|bool|auto|int|char|float|double|std::))"
            r"|\b(?:uintptr_t|intptr_t)\b"
            # Address-of is `&` where an expression starts; after a type or `>` it declares a reference (#11125).
            r"|(?:(?<=[=(,{?;])|(?<=[=(,{?;] )|(?<=return )|(?<=<< )|(?<=&& )|(?<=\|\| )|(?m:^)[ \t]{0,64})"
            r"&(?=[(*:" + ID_CONTINUE + r"])"
            # Address-of behind a pointer cast: `(void **)&x`.
            r"|(?:(?<=\*\))|(?<=\*\) ))&(?=[(" + ID_CONTINUE + r"])"
            # A pointer star, one hit per level (#11125), in the positions text can decide. Before `)` `>` `,` it is
            # a type (`(char *)`, `<T*>`, `T *&ref`): multiplication has a right operand.
            r"|(?<=[" + ID_CONTINUE + r"> *\]])(?<!operator)\*(?=\*{0,8}(?:&|(?:[ \t]{0,8}const)?[ \t]{0,8}[)>,]))"
            # Tight on the type and spaced from the name: `int* p`, `T** out`.
            r"|(?<=[" + ID_CONTINUE + r">*])(?<!operator)\*(?=\*{0,8}[ \t]{1,8}[A-Za-z_])"
            # Prefix on a name, stacked too: `*p`, `**argv`, `T *const p`.
            r"|(?<=[=\s,(\[!{;*])\*(?=\*{0,8}(?:\+\+|--|[ \t]{0,8}const\b[ \t]{0,8})?[" + ID_CONTINUE + r"])"
            # Dereference of a parenthesised expression: `*(p + 1)`, `return *(T *)x`.
            r"|(?:(?<=[=(,!\[{;])|(?<=[=(,!\[{;] )|(?<=return )|(?m:^)[ \t]{0,64})\*(?=\*{0,8}\()"
            # The return type on its own line: `PyObject *` / `static char **`.
            r"|(?m:^[ \t]{0,32}(?:(?:static|extern|inline|const|struct|unsigned)[ \t]{1,8}){0,3}["
            + ID_CONTINUE
            + r"]{1,128}[ \t]{0,8}\*{1,8}$)"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170: C++ is not garbage-collected: `new` and the malloc family always count (ruling 2026-12-27), as do `make_unique` /
        # `make_shared` (they wrap `new`), capacity requests on a container, and the allocator's `allocate`.
        "memory_alloc": re.compile(
            r"\b(new|malloc|calloc|realloc|reallocarray|posix_memalign|memalign|aligned_alloc|mmap|alloca"
            r"|make_unique|make_shared|make_unique_for_overwrite|allocate_shared)\b"
            r"|\.[ \t]*(?:reserve|resize)[ \t]*\([ \t]*[^)\s]|(?:::|\.|->)allocate(?:_at_least)?[ \t]*\(|"
            # #12208: the C requests under their call form (`strdup(`, `HeapAlloc(`, the kernel's), the same list as C.
            + _C_ALLOC_CALLS
        ),
        # 37. inline_asm (The Bare Metal)
        # GCC stacks its qualifiers (`asm volatile goto (`, `asm inline (`, `__asm__ __volatile__ (`).
        "inline_asm": re.compile(
            r"\b(?:__asm__|asm|__asm)\b(?:\s+(?:volatile|__volatile__|__volatile|inline|__inline__|__inline|goto)){0,4}"
            r"\s*\(|\b(?:__asm__|asm|__asm)\b[ \t]*\{"
            # #12170: MSVC's one-line statement, `__asm int 3`.
            r"|\b__asm[ \t]+(?!(?:_{0,2}(?:volatile|inline)_{0,2}|goto)\b)[a-zA-Z]\w{1,10}\b(?![ \t]*\()"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # #12194: the POSIX calls, glog's `LOG(WARNING) <<` macros, spdlog, and any logger-named receiver.
        "telemetry": re.compile(
            r"\b(log|logger|LOGGER|spdlog|glog|syslog)(?:\.|->|::)(?:info|error|warn|debug|trace)\b"
            r"|\b\w{0,30}Logger(?:\.|->)(?:info|error|warn|warning|debug|trace|critical)[ \t]*\("
            r"|\b[DP]?LOG(?:_IF|_EVERY_N|_FIRST_N)?[ \t]*\([ \t]*(?:INFO|WARNING|ERROR|FATAL)\b|\bVLOG[ \t]*\("
            r"|\bStartSpan[ \t]*\(|" + _C_TELEMETRY
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(_CPP_DEBUG_PRINTS),
        # # 40. explicit_casts (Explicit Type Casting)
        # Forceful type coercion bypassing the safety engine. Captures modern explicitly named casts and strict C-style groupings.
        # BUG FIX (false-positive correctness): the bare `<\s*[A-Za-z_]
        # \w*\s*>` alternative had no requirement that this actually be
        # used as a cast -- it fired on ANY single-identifier template
        # instantiation (`std::vector<int>`, `std::unique_ptr<Foo>`,
        # `Container<T>`), which is an ordinary declaration, not a cast.
        # Since every modern C++ file is full of these, this alternative
        # was a major over-broad false-positive source. Restricted to
        # require a functional-cast-style identifier prefix and a call
        # immediately after the closing `>` (`narrow_cast<int>(x)`,
        # `gsl::narrow_cast<T>(x)`), which is structurally distinct from
        # a plain declaration (identifier follows, not `(`).
        # Also fixed: the C-style-cast alternative required a bare
        # `(int)` with no asterisk, so it never matched C++'s equally
        # valid, common C-style POINTER cast (`(int*)ptr`) -- the exact
        # overlap the issue asked to check against C's `explicit_casts`/
        # `pointers` ambiguity. Extended to allow pointer asterisks
        # (O(1) alternation per the same fix already applied in C).
        "explicit_casts": re.compile(
            r"\b(?:static_cast|dynamic_cast|reinterpret_cast|const_cast|bit_cast)\b|"
            # #11123: a template call is a cast only when its name says so (`narrow_cast<int>(x)`, `Object::cast_to<T>(p)`);
            # `make_unique<T>(` and `GetVector<float>(` construct or fetch.
            r"(?<!["
            + ID_CONTINUE
            + r"])(?=["
            + ID_CONTINUE
            + r"]{0,60}?[Cc]ast)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*<[^<>()\n]{0,80}(?:<[^<>()\n]{0,60}>[^<>()\n]{0,20})?>\s*\(|"
            # #11123: a functional cast to a built-in type (`int(x)`, `uint64_t(i)`), not a type written `std::function<int(int)>`,
            # a `new int(5)` or an `operator int()`
            r"(?<![" + ID_CONTINUE + r":.<>~])(?<!new )(?<!operator )"
            r"(?:std::)?(?:bool|char|int|long|short|float|double|unsigned|u?int(?:8|16|32|64)_t|size_t)\("
            r"(?![ \t]*(?:[*&)]|(?:const|int|char|float|double|bool|void|unsigned|long)\b))|"
            # #9470: the `(` may not follow an identifier or `]` (`void f(int) const;`, `[x](int) mutable {}` are
            # declarators, not casts), except after the keywords that take an expression (C's #9433 guard).
            r"(?:(?<![\w\]])(?<![\w\]][ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t])|(?<=\bcase[ \t]))"
            r"\(\s*(?:" + _CPP_FNPTR_TYPE + r"|"
            # an elaborated type (`(enum Color)x`)
            r"(?:struct|union|enum)[ \t\n]+(?:::)?+(?:" + _CPP_QUALIFIER + r")*+" + _CPP_ID + r"[ \t\n]*|"
            # multi-word types (`unsigned char`), standard typedefs (`size_t`, `std::uint8_t`)
            r"(?:(?:const|volatile)[ \t\n]+)?"
            r"(?:(?:int|float|double|char|bool|long|short|unsigned|signed|void)(?:[ \t\n]+(?:int|double|char|long|short))*"
            r"|(?:std::)?(?:size|ssize|ptrdiff|intptr|uintptr|intmax|uintmax|wchar|u?int(?:8|16|32|64))_t)"
            r"[ \t\n]*(?:\*[ \t\n]*)*"
            # #10807 / #11123: a C-style cast to any named pointer type (`(ClassFactoryInfo*)p->Key`, `(const Ref<T> *)&v`)
            r"|(?:(?:const|volatile|struct|union|enum|class|typename)[ \t\n]+)*(?:::)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*"
            r"(?:::[" + ID_START + r"][" + ID_CONTINUE + r"]*)*(?:[ \t]*<[^<>()\n]{0,80}>)?"
            r"[ \t\n]*(?:\*[ \t\n]*)+(?:(?:const|volatile)[ \t\n]*(?:\*[ \t\n]*)*)?"
            # #11123: a `_t` typedef (`(my_size_t)n`); a built-in keyword plus `_t` (`(int_t)x`) stays uncounted, as the decoys pin
            r"|(?:const[ \t\n]+)?(?!(?:int|float|double|char|bool|long|short|unsigned|signed|void)_t\b)"
            r"[" + ID_START + r"][" + ID_CONTINUE + r"]*_t[ \t\n]*"
            r")\)\s*"
            # the operand: not a declarator qualifier; a unary `&` / `*` only right before what it applies to
            r"(?!(?:const|volatile|noexcept|override|final|throw|requires)\b)"
            # a conversion call as the operand is left for its own match (`(int)std::stoi(s)` is two)
            r"(?:(?="
            + _CPP_CONVERSIONS
            + r"[ \t]*\()|[(0-9\"'~"
            + ID_START
            + r"]|!(?!=)|-(?![-=>])|[&*](?=[ \t]*[(*"
            + ID_START
            + r"]))|"
            # #11123: a cast to a qualified name (`(Variant::Type)x`, `(Node::Mode)(v + 1)`). No `-`, `*` or `&` operand
            # (`(Grid::kSize) - 1`), and a `(` only after a capitalised last name (`(std::max)(a, b)` is a call)
            # (the leading `(?=\()` keeps the lookbehinds off every other position)
            r"(?=\()(?:(?<![\w\]])(?<![\w\]][ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t])|(?<=\bcase[ \t]))"
            r"\([ \t]*+(?:const[ \t]++)?+(?:::)?+(?:" + _CPP_QUALIFIER + r")++"
            r"(?:[" + CAPITAL + r"][" + ID_CONTINUE + r"]*+[ \t]*+\)(?=[ \t]*+\()|" + _CPP_ID + r"[ \t]*+\)"
            r"(?=[ \t]*+" + _CPP_NOT_OPERAND + r"(?:[0-9\"'~" + ID_START + r"]|!(?!=))))|"
            # #11123: a conversion call is a cast too: C's (`std::atoi`, `strtol`) and `std::stoi` / `to_string` / `from_chars`.
            # `Parser::atoi(s)` is that class's own.
            r"(?=[:abcmsw])" + _C_CONVERSION_GUARD + r"(?<!\w::)" + _CPP_CONVERSIONS + r"[ \t]*\("
            # #12203: a string built from one value
            r"|"
            + _CPP_STRING_CONSTRUCTION
            +
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|"
            + _C_ENCODING_CALLS
            + r"|(?:\.|->)to(?:Utf8|Latin1|Local8Bit)[ \t]*\([ \t]*\)|\bQString::from(?:Utf8|Latin1|Local8Bit|Utf16)[ \t]*\("
            r"|(?:\.|->)(?:to|from)_bytes[ \t]*\([ \t]*[^\s)]"
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #9335: process-exit names count in call form (`exit(1)`, `std::abort()`), never as a bare identifier or a
        # member call (godot's `bool exit = false;`, `while (!exit)`, `span.exit()`); `exit` takes no space before `(` so prose in a
        # string (`"leaked at exit (run with"`) is not a call; `throw` and `std::terminate` stay keywords.
        "panics_and_aborts": re.compile(
            r"\bthrow\b|\bstd::terminate\b|(?<![.>\w])(?:(?:abort|_Exit|quick_exit|longjmp)[ \t]*\(|exit\()"
            # #12185: C's fatal calls, the standard library's rethrows, and the test frameworks' unconditional failures
            # (GoogleTest `FAIL()` / `GTEST_FAIL()`, Catch2 `FAIL("..")`, `BOOST_FAIL(..)`). `std::unreachable()` is the
            # C arm. Open: `rethrow_if_nested` (conditional), `assert(false)`, Win32 `ExitProcess`.
            r"|(?<![.>\w])(?:rethrow_exception|throw_with_nested)[ \t]*\("
            r"|(?<![.>\w])(?<!define )(?:(?:GTEST_)?FAIL[ \t]*\([ \t]*[)\"]|BOOST_FAIL[ \t]*\()"
            r"|" + _C_FATAL_CALLS
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # Admission of race conditions or lazy polling.
        # #9335: call form, so `"--frame-delay"` and a `delay` variable are not sleeps; `Sleep` / `SleepEx` (Win32) and
        # `thrd_sleep` are the same call under another spelling.
        # #12170: the timed waits and locks (C's and the standard library's `*_for` / `*_until`) and the Boost.Asio and Qt timers.
        "thread_sleeps": re.compile(
            r"(?<![.>\w])(?:sleep|usleep|nanosleep|clock_nanosleep|msleep|Sleep|SleepEx|thrd_sleep|delay)[ \t]*\("
            r"|\bsleep_(?:for|until)[ \t]*\("
            r"|(?:\.|->)(?:wait|try_lock|try_acquire)_(?:for|until)[ \t]*\(|(?:\.|->)expires_(?:after|from_now)[ \t]*\([ \t]*[^ \t)]"
            r"|\bQTimer::singleShot[ \t]*\("
            r"|(?<![.>\w])(?<!int )(?<!void )(?<!long )(?:pthread_(?:cond_timedwait|mutex_timedlock|rwlock_timed(?:rd|wr)lock|timedjoin_np)|cnd_timedwait|mtx_timedlock"
            r"|sem_timedwait|sigtimedwait|mq_timed(?:send|receive)|timer_settime|timerfd_settime|setitimer|u?alarm|uv_timer_start"
            r")[ \t]*\("
            r"|(?<![.>\w])(?<!int )(?<!void )(?<!long )WaitFor(?:Single|Multiple)Objects?(?:Ex)?[ \t]*\((?![^;\n]{0,120}\bINFINITE\b)"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # Low-level byte manipulation. A bare `<<` / `>>` is a stream insertion or a template close far more often than a
        # shift, so (#9335) a shift counts only beside a numeric or ALL_CAPS operand with no string literal against the
        # operator; `&` / `|` count against a numeric mask or an ALL_CAPS flag, and (#12200) spaced between any names in a
        # value: after `=` or `return`, with no `<`, `[`, quote or call paren between (`const T & x` is a reference). A
        # chain counts once on that arm, and `| views::f` or `| f(x)` is a range pipe. `~` is a complement only after an
        # operator, never a destructor name. `^` and the compound assignments are unambiguous.
        "bitwise_ops": re.compile(
            r"\^"
            r"|(?:(?<!operator)(?<![=!<>+\-*/&|^%])=(?!=)|\breturn\b)[ \t]{0,8}\(?[ \t]{0,8}"
            r"(?:[\w.: \t*+/\-]|->|\(\)|\[\w{1,40}\]){0,80}?(?:\w|\(\)|\[\w{1,40}\])[ \t]{1,8}"
            r"(?:&(?![&=])|\|(?![|=])(?![ \t]{0,8}(?:\w{1,40}::){0,4}(?:(?:views?|ranges)\b|\w{1,40}[ \t]{0,4}\()))"
            r"(?=[ \t]{1,8}[\w(~!])"
            r"|(?:(?<![-:])[=(,&|^+*/%<>?!]|\breturn\b)[ \t]*~"
            r"|(?<=[\w)\]] [&|] )~"  # #12200: `a & ~b`, where the arm above took the `&`
            r"|<<=|>>=|&=|\|="
            r"|\b\d[\w']{0,20}[ \t]*<<(?![=<])"
            r"|<<(?![=<])[ \t]*(?:\d|[A-Z][A-Z0-9_]{2,}\b)"
            r"|>>(?![=>])[ \t]*(?:\d|[A-Z][A-Z0-9_]{2,}\b)"
            r"|[\w)\]][ \t]*&(?![&=])[ \t]*(?:\d|[A-Z][A-Z0-9_]{2,}\b)"
            r"|\b[A-Z][A-Z0-9_]{2,}[ \t]*&(?![&=])[ \t]*[\w(]"
            r"|\b(?:0[xX][0-9A-Fa-f]+|\d+)[ \t]*&(?![&=])"
            r"|\b[A-Z][A-Z0-9_]{2,}[ \t]*(?<!\|)\|(?![|=])"
            r"|(?<![|])\|(?![|=])[ \t]*(?:\w{1,40}::){0,3}[A-Z][A-Z0-9_]{2,}\b"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: a guard object being made, a lock / unlock / wait / notify call, an atomic operation. A mutex member, a guard or mutex TYPE and
            # a mutex being created are not sites (owner ruling 2026-12-26). `weak.lock()` returns a pointer, so `.lock()` counts as a statement only;
            # `.release()` is also unique_ptr's, so it needs a semaphore's name.
            r"\bstd::lock[ \t]*\(|\bLOCK[ \t]*\(|(?<!class )(?<!struct )\b(?:lock_guard|scoped_lock|unique_lock|shared_lock)\b(?:[ \t]*<(?:[^<>;]|<[^<>;]{0,80}>){0,160}>)?[ \t]*\w*[ \t]*[({]"
            + r"|(?<!class )(?<!struct )\b(?:mutex_lock|tf_shared_lock|\w{0,40}(?:MutexLock|LockGuard|MutexGuard|LockHolder|Locker)|\w{0,40}Lock)\b(?:[ \t]*<[^<>;]{0,80}>)?[ \t]+\w+[ \t]*[({]"
            + r"|(?:^|(?<=[;{})]))[ \t]*[\w.:\[\]]{1,80}(?:->[\w.]{1,80}){0,4}(?:\.|->)[ \t]*lock[ \t]*\([ \t]*\)"
            + r"|(?:\.|->)[ \t]*(?:Lock|Unlock|unlock|try_lock\w*|lock_shared|unlock_shared|try_acquire\w*|notify_one|notify_all|count_down|arrive_and_wait|test_and_set"
            + r"|fetch_(?:add|sub|and|or|xor)|compare_exchange_(?:weak|strong))[ \t]*\("
            + r"|(?:\.|->)[ \t]*(?:load|store|exchange)[ \t]*\((?:[^();]|\([^();]{0,80}\)){0,160}\bmemory_order"
            + r"|(?:\.|->)[ \t]*wait(?:_for|_until)?[ \t]*\([ \t]*\w{0,40}(?:[lL]ock|lk|[gG]uard)\w{0,40}|(?:[lL]atch|[bB]arrier)\w{0,40}(?:\.|->)[ \t]*wait[ \t]*\(|[sS]em(?:aphore)?\w{0,40}(?:\.|->)[ \t]*(?:acquire|release)[ \t]*\("
            + r"|"
            + _C_SYNC_CALLS,
            re.M,
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # #11125: not `final` (class / method), `consteval` (function) or `constinit` (start-up order): no value is locked.
        "immutability_locks": re.compile(r"\b(const|constexpr|readonly|Immutable)\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: `delete p;` / `delete[] p;` need no paren (`= delete` and `operator delete` are declarations); an explicit destructor call,
            # `filesystem::remove`, scope guards, and the C release calls. `std::remove(first, last, v)` is the algorithm, so one argument only.
            r"::operator[ \t]+delete[ \t]*\(|::deallocate[ \t]*\(|(?<!operator )\bdelete\b(?:[ \t]*\[[ \t]*\])?[ \t\n]*(?=[\w:*(&])"
            + r"|(?<!void )\b(?:dispose|reset|std::destroy(?:_at|_n)?)\b\s*\(|(?:->|\.)[ \t]*~\w[\w:]*[ \t]*\("
            + r"|\b(?:filesystem|fs)::remove(?:_all)?[ \t]*\(|\bstd::remove[ \t]*\((?=(?:[^(),;]|\([^()]{0,80}\)){1,200}\))"
            + r"|\b(?:SCOPE_EXIT|BOOST_SCOPE_EXIT|ON_SCOPE_EXIT|SCOPE_GUARD|absl::(?:Make)?Cleanup|gsl::finally|makeGuard|make_scope_exit|qScopeGuard)\b"
            + r"|(?!(?:(?<=std::)|(?<=filesystem::)|(?<=fs::)|(?<=\.)|(?<=->))remove\b)(?!(?<=\w::)\w+[ \t]*\((?:[^();{}]|\([^();{}]{0,80}\)){0,200}\)[^;{}()]{0,40}\{)(?:"
            + _C_RELEASE_CALLS
            + r")",
            re.M,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # BUG FIX (Rule 9): all three alternatives end in `:` (non-word)
        # and the group had NO word-ending sibling at all -- the
        # trailing `\b` could never fire against the realistic form
        # (`private:` always followed by whitespace/newline, never a
        # word character), meaning this rule never matched anything.
        # Removed the trailing `\b`; the literal `:` is already
        # unambiguous.
        # #2766: `internal:` removed -- not a C++ access label.
        # #11125: a `static` at column 0 is at namespace scope, with internal linkage (the C rule's case). An
        # indented `static` is left out: it is mostly a class member or a local, neither of which hides a name.
        "encapsulation": re.compile(r"\b(?:private|protected):|^static\b", re.M),
        # 48. listeners (Event Listeners / Observers)
        # #2899: `on` and `callback` anchored to their call form -- bare, they matched
        # prose in strings and ordinary identifiers.
        "listeners": re.compile(  # #12170: a registration call. A bare `handler` / `callback` / `connect` is a name, and `connect(fd, addr, len)` opens a socket.
            r"(?:\.|->)(?:on|once|addEventListener|[sS]ubscribe|installEventFilter|async_wait)\s{0,20}\(|\bcreate_subscription\s{0,4}<"
            r"|\bconnect\s{0,20}\((?:(?!connect\b)[^;{}]){0,200}?(?:\bSIGNAL\s{0,20}\(|\bSLOT\s{0,20}\(|&\s{0,5}[A-Za-z_]\w{0,60}::)"
            r"|\.connect\s{0,20}\(\s{0,20}(?:\[|&|(?:boost|std)::bind)|" + _C_LISTENER_CALLS
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX (Rule 10): `mock\(`/`fake\(` end in a literal `(` but
        # shared a trailing `\b` with word-ending siblings -- broke on
        # the truly-empty-argument call form (`mock()`), same shape
        # already found and fixed in C (#773).
        "test_skip": re.compile(
            r"\b(?:GTEST_SKIP|test\.skip|it\.skip)\b"
            + _C_TEST_SKIPS
            # GoogleTest's DISABLED_ names, Catch2's SKIP and hidden tags, Boost.Test, doctest, Qt Test
            + r"|\b(?:TYPED_)?TEST(?:_[FP])?[ \t]*\([^()]{0,200}\bDISABLED_\w|\b(?:SKIP|QSKIP)[ \t]*\("
            r"|\bTEST_CASE[ \t]*\([^()\n]{0,200}\"\[\.|\bunit_test::disabled\b|\bdoctest::skip\b"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (C++ Specifics) ---
        # auth_middleware (#3004): c's PAM/POSIX/Win32 vocabulary verbatim plus
        # the jwt-cpp verification calls.
        # #12170: the other POSIX privilege calls, a permission query with `access` (its `F_OK` form only asks whether the file exists), the
        # password-hash verification of libsodium and argon2, Kerberos and GSS-API credential checks, and a GRANT / REVOKE statement run through libpq.
        # A web framework's auth filter registration.
        "auth_middleware": re.compile(
            r"\b(?:pam_authenticate|pam_acct_mgmt|pam_open_session|set(?:e|res)?uid|set(?:e|res)?gid|setgroups|initgroups|geteuid"
            r"|LogonUser[AW]?|CheckTokenMembership|crypto_pwhash(?:_\w{1,40})?_str_verify|krb5_verify_init_creds|gss_accept_sec_context)[ \t]*\("
            r"|\b(?:access|faccessat2?|eaccess|euidaccess)[ \t]*\([^;\n]{0,120}?\b[RWX]_OK\b"
            r"|\bPQexec(?:Params)?[ \t]*\([^,;\n]{1,60},[ \t]*\"[ \t]*(?:GRANT|REVOKE)[ \t]"
            r"|\bjwt::(?:verify|decode)\("
            r"|\b(?:bcrypt|argon2)::(?:verify|validate)[" + ID_CONTINUE + r"]*\(|\bargon2(?:id|i|d)?_verify\("
            r"|\bregisterFilter\([^;\n]{0,80}?Auth"
            r"|\b(?:exec|exec0|execute|query)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: the C libraries, nlohmann/json (`json::parse`, `.dump()`), rapidjson, jsoncpp, yaml-cpp, pugixml, tinyxml2,
        # Boost property_tree and archives, cereal, and the protobuf message methods (library ruling 2026-12-27).
        "serialization_parsing": re.compile(
            _C_SERIALIZATION
            + r"|\b(?:nlohmann::json|rapidjson|boost::archive|cereal::\w{1,30}(?:Input|Output)Archive|ParseFromString|SerializeToString)\b"
            r"|\b(?:ParseFrom(?:Array|Istream|CodedStream)|SerializeTo(?:Array|Ostream)|SerializeAsString)[ \t]*\("
            r"|\bjson::(?:parse|from_\w{1,20}|to_\w{1,20})\b|\.[ \t]*dump[ \t]*\([ \t]*(?:-?\d{1,3})?[ \t]*\)"
            r"|\bJson::(?:Reader|CharReaderBuilder|StreamWriterBuilder|FastWriter|StyledWriter)\b"
            r"|\bYAML::(?:Load|LoadFile|LoadAll|Dump)[ \t]*\("
            r"|\b(?:pugi::xml_document|property_tree::(?:read|write)_(?:json|xml|ini|info))\b"
            r"|\bXMLDocument(?:::|[ \t]*\.)?(?:Parse|LoadFile|SaveFile)\b|\.[ \t]*(?:load_string|load_file)[ \t]*\("
        ),
        "regex_execution": re.compile(
            r"\b(std::regex|std::regex_match|std::regex_search|std::regex_replace)\b"
            # #12170: the wide regex and the iterators, where one is built (`std::sregex_iterator()` is only the end mark),
            # RE2's and Boost's calls, and C's libraries.
            r"|\bstd::(?:wregex|[csw]s?regex_(?:token_)?iterator)[ \t]*(?:\w{1,60}[ \t]*)?[({](?=[ \t\n]*[^\s)}])"
            r"|(?<!bool )(?<!int )\bRE2::(?:FullMatch|PartialMatch|Consume|FindAndConsume|Replace|GlobalReplace|Extract)N?[ \t]*\("
            r"|(?<!class )(?<!struct )\bRE2[ \t]+\w{1,60}[ \t]*[({]"
            r"|\bboost::(?:u32)?regex_(?:match|search|replace|split)\b|\b(?:regcomp|regexec)[ \t]*\(|" + _C_REGEX_CALLS
        ),
        # #12205: the call, not the type name. The C library's time calls (a C++ file uses them too), std::chrono's clock reads,
        # constructors, casts, parsing and zones, the stream manipulators, Boost.Date_Time and Hinnant's date. A bare
        # `time()` / `clock()` is often a member of the class at hand, so it needs std:: / :: or the C argument form.
        "time_date_logic": re.compile(
            r"(?<![.>\w:])(?:std::|::)?(?:clock_gettime|gettimeofday|timespec_get|(?:local|gm)time(?:_r|_s)?|strftime|strptime"
            r"|difftime|mktime|timegm|ctime(?:_r|_s)?|asctime(?:_r|_s)?)[ \t]*\("
            r"|(?<![\w>:])(?:std::|::)(?:time|clock)[ \t]*\("
            r"|(?<![.>\w:])time[ \t]*\([ \t]*(?:NULL|nullptr|0[ \t]*\)|&)"
            r"|(?<=[=(,+\-/])[ \t]*clock[ \t]*\([ \t]*\)"
            r"|\b(?:system_clock|steady_clock|high_resolution_clock|utc_clock|file_clock)::(?:now|from_time_t)[ \t]*\("
            r"|\bchrono::(?:(?:nano|micro|milli)?seconds|minutes|hours|days|weeks|months|years|year_month_day|sys_days"
            r"|sys_seconds|local_days|duration(?:<[^;(){}\n]{0,60}>)?|time_point(?:<[^;(){}\n]{0,60}>)?)[ \t]*[({]"
            r"|\b(?:duration_cast|time_point_cast|clock_cast)[ \t]*<"
            r"|\bchrono::(?:floor|ceil|round)[ \t]*<"
            r"|\bchrono::(?:parse|from_stream|make_zoned)[ \t]*\("
            r"|\b(?:locate_zone|current_zone)[ \t]*\(|\bzoned_time(?:<[^;(){}\n]{0,60}>)?[ \t]*[({]"
            r"|\bstd::(?:get_time|put_time)[ \t]*\("
            r"|\bboost::(?:posix_time|gregorian|local_time)::(?:\w{1,40}::)?\w{1,40}[ \t]*[({]"
            r"|(?<![\w:])date::(?:make_zoned|make_time|parse|format|floor|year_month_day|sys_days|zoned_time)\b(?=[ \t]*[({<])"
            r"|\bformat[ \t]*\([ \t]*\"[^\"\n]{0,60}\{[^}\"\n]{0,10}:%[YmdHMSFTRjbBaAzZ]"
        ),
        # #12170: call form, C's sockets, pipes, queues and shared memory, gRPC's channel, an Asio datagram send, Qt's local sockets and D-Bus, JNI calls.
        "ipc_rpc_bridges": re.compile(
            r"\bboost::interprocess\b|\bgrpc::(?:ServerBuilder\b|Create(?:Custom)?Channel[ \t]*\()"
            r"|(?<![.>\w])(?<!int )(?<!void )(?<!long )(?:fork|vfork|pipe2?|popen|mkfifo|socketpair|sendto|sendmsg|sendmmsg"
            r"|shmget|shmat|shm_open|mmap|msgget|msgsnd|mq_open|mq_(?:timed)?send|CreateNamedPipe[AW]?|CreatePipe)[ \t]*\("
            # `std::bind(f)`, a visitor's `accept(v)` and an actor's `send(m)` are other calls: the socket forms are told by their arguments.
            r"|(?<![.>\w])(?<!\w::)(?:socket|bind|accept4?)[ \t]*\((?:[^,;(){}]{1,80},){2}|(?<![.>\w])(?<!\w::)send[ \t]*\((?:[^,;{}]{1,80},){3}[ \t\n]{0,40}(?:0|MSG_|\w{0,20}[fF]lags)"
            r"|\b(?:dbus_connection_send(?:_with_reply(?:_and_block)?)?|dbus_bus_get(?:_private)?)[ \t]*\("
            r"|\bxpc_connection_(?:create\w{0,20}|send_message\w{0,30})[ \t]*\("
            r"|(?:\.|->)(?:async_)?send_to[ \t]*\(|\bnew[ \t]+Q(?:Local(?:Server|Socket)|Tcp(?:Server|Socket)|UdpSocket)\b|\bQ(?:Local(?:Server|Socket)|Tcp(?:Server|Socket)|UdpSocket)[ \t]+\w{1,60}[ \t]*[;({]"
            r"|\bQDBus(?:Interface[ \t]+\w{1,60}[ \t]*[({]|Connection::(?:session|system)Bus[ \t]*\()|\benv->Call(?:Static|Nonvirtual)?[A-Z][a-z]{2,7}Method[AV]?[ \t]*\("
            # RPC clients, a foreign call or library load, a spawned process, message-library sockets. A `*` or return type before the name is a prototype.
            r"|(?<![.>\w*])(?<!int )(?<!void )(?:clnt_create(?:_timed)?|clnt_call|svc_create|svc_register|ffi_call|dlm?open|dlsym|LoadLibrary(?:Ex)?[AW]?"
            r"|GetProcAddress|posix_spawnp?|zmq_socket|zmq_(?:msg_)?send|nn_socket|nn_send|ConnectNamedPipe)[ \t]*\("
            # Cap'n Proto, gRPC's server start and stub, an Asio or ZeroMQ socket constructed, and C linkage (not a header's `#ifdef __cplusplus` wrapper).
            r"|\bcapnp::EzRpc(?:Client|Server)(?:[ \t]+\w{1,60})?[ \t]*>?[ \t]*[({]|(?:\.|->)BuildAndStart[ \t]*\("
            r"|(?:=|[(,{]|\breturn\b)[ \t]*(?:\w{1,60}::){1,5}NewStub[ \t]*\("
            r"|\b(?:asio::(?:ip::(?:tcp|udp)|local::(?:stream|datagram)_protocol)::(?:socket|acceptor)|zmq::socket_t)[ \t]+\w{1,60}[ \t]*[({]"
            r"|\bextern[ \t]+\"C\"(?![ \t\r\n]{0,10}(?:\{[ \t\r\n]{0,10})?#)"
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation form -- same file-I/O reasoning as c.
        "system_config_mutation": None,
        # #3072: every state_mutation arm requires `=`/`++`/`--` or a
        # swap/container-mutator method name on the match's own line (the
        # `[ \t]*\(` narrowing above is what makes the method arms
        # newline-free); sweep only those lines. See c.py's entry for the
        # safety contract.
        "_line_gates": ("state_mutation",),
    },
}
