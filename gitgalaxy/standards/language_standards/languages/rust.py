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
    CALLS_OUT_RUST,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS, SETID_BITS, SETID_OCTAL

# a `::<T>` turbofish, one level of nesting
_RUST_TURBOFISH = r"::<[^<>()\n]{0,80}(?:<[^<>()\n]{0,60}>[^<>()\n]{0,20})?>"

# #6454: the pattern a `let` / `for` binds (`let (A(a), b) = ..`, `if let Foo { x: B(y) } = ..`, `for Foo(a) in ..`) names
# constructors, it calls nothing. CALLS_OUT_RUST cannot tell `A(a)` before a `,` / `)` / `in` / `:` from a call, so the
# pattern span is blanked (same length) before it scans; the initialiser and the iterator expression keep their calls.
# Every step is a disjoint alternative, bounded (one `{}` level), so nothing backtracks catastrophically.
_BINDING_SPAN = r"(?P<pat>(?:[^=;{}]|\{[^{}]{0,100}\}){1,300}?)"
_LET_BINDING = re.compile(r"\blet\b" + _BINDING_SPAN + r"(?==(?![=>]))")
_FOR_BINDING = re.compile(r"\bfor\b" + _BINDING_SPAN + r"(?=\sin\b)")


def _blank_pattern_span(m: "re.Match[str]") -> str:
    text = m.group(0)
    lo, hi = m.start("pat") - m.start(), m.end("pat") - m.start()
    return text[:lo] + re.sub(r"[^\n]", " ", text[lo:hi]) + text[hi:]


# #6454: a match arm's pattern (`Bar(B(b), c) =>`, `(A(a), B(b)) | C(c) if guard =>`) and a closure's parameter patterns
# (`|Foo(a): Foo, (A(b), c)|`) bind names the same way. The arm pattern starts after an arm boundary (`{` `,` `}`) and must
# be paren-balanced, so a `,` inside a call's arguments (`g(a, Foo(1)), Bar(b) =>`) cannot open a span that would blank
# the call; it holds no top-level `,` `:` (a struct literal's fields, `x: if ..`), `.` (a method call) or `<` `>` (a turbofish) beyond `..` / `::`; it stops at `=>` or at the guard's `if`, whose calls stay. A closure's `|` follows `=` `(` `,` `{` `;` `:` or
# `move`/`return`, never an operand, so `a | b` and `a || b` are not read as one. Same bounds discipline as above.
# The `(?!\s)` pins the leading run: `pat` can start with a space too, and handing them over one at a time was
# quadratic on blanked text (a 500-line file hit the scan's 60 s fuse).
_ARM_PATTERN = re.compile(
    r"(?<=[{,}])(?!\s*(?:if|else)\b)\s*(?!\s)(?P<pat>(?:[^()\[\]=;{}.<>,:]|::|\.\.=?|\[[^\[\]]{0,100}\]|\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]{0,30}\)){0,30}\)){0,40}\)){0,60}\)|\{(?:[^{};]|\{[^{};]{0,60}\}){0,100}\}){1,200}?)(?=\s*=>|\s+if\b)"
)
# #6454: a `select!` arm (`Foo { v: Bar(b) } = fut =>`, `(A(a), B(b)) = fut,`) and a destructuring assignment bind the same
# way but end at `=`. The pattern must start like a constructor, tuple or reference (`[A-Z(&]`), so `*f(x) = 1` and
# `x.y = g(1)` keep their calls; the body is `_ARM_PATTERN`'s, bounded the same way.
_SELECT_ARM_PATTERN = re.compile(
    r"(?<=[{,}])\s*(?P<pat>(?=[A-Z(&])(?:[^()\[\]=;{}.<>,:]|::|\.\.=?|\[[^\[\]]{0,100}\]|\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]{0,30}\)){0,30}\)){0,40}\)){0,60}\)|\{(?:[^{};]|\{[^{};]{0,60}\}){0,100}\}){1,200}?)(?=\s*=(?![=>]))"
)
# #6454: a fn's parameter patterns (`fn f(Foo(a): Foo, (A(b), c): (A, i32))`) bind names too, and Rust has no default
# arguments, so the whole balanced parameter list holds no call; its `Fn(A)` bound types are not calls either.
# Type-position macro invocations (`Token![,]`, `syn::Token![+]`) inside parameters ARE macro calls (C3) and are kept.
_FN_PARAMS = re.compile(
    # `\s*(?:<...>\s*)?\(`: the blanks before `(` read once, not by two `\s*` (#3641)
    r"\bfn\s+[^\W\d]\w*\s*(?:<(?:[^<>(){}]|<(?:[^<>]|<[^<>]{0,40}>){0,60}>){0,200}>\s*)?"
    r"\((?P<pat>(?:[^()]|\((?:[^()]|\([^()]{0,60}\)){0,60}\)){0,600})\)"
)
_PARAM_MACRO_KEEP = re.compile(r"(?:\b[^\W\d]\w*::){0,4}\b[^\W\d]\w*![ \t]{0,8}[(\[{]")
# Tuple-struct declarations inside a function body (`struct Foo(A);`) are declarations (C5), not calls.
_STRUCT_DECL = re.compile(r"\bstruct\s+(?P<pat>[^\W\d]\w*)")
_CLOSURE_PARAMS = re.compile(r"(?:(?<=[=(,{;:])|\b(?:move|return))[ \t\n]*\|(?P<pat>[^|;{}]{0,200})\|(?!\|)")


def _blank_fn_params(m: "re.Match[str]") -> str:
    text = m.group(0)
    lo, hi = m.start("pat") - m.start(), m.end("pat") - m.start()
    pat = text[lo:hi]
    if "!" not in pat:
        return text[:lo] + re.sub(r"[^\n]", " ", pat) + text[hi:]
    blanked = list(re.sub(r"[^\n]", " ", pat))
    for mm in _PARAM_MACRO_KEEP.finditer(pat):
        blanked[mm.start() : mm.end()] = pat[mm.start() : mm.end()]
    return text[:lo] + "".join(blanked) + text[hi:]


# #6454: an attribute (`#[cfg(unix)]`, `#![allow(x)]`) names a path and its arguments, it calls nothing. The shield no longer
# reads `#` as a comment, so the span is blanked here (same length): one `[]` level inside, bounded.
_ATTRIBUTE = re.compile(r"#!?\[(?:[^\[\]]|\[[^\[\]]{0,100}\]){0,3000}\]")


# #6454: a `quote!` interpolation (`#path()`, `#type_path { .. }`) names a variable of the macro's caller, never a callee.
_INTERPOLATION = re.compile(r"#[^\W\d]\w*")


def _blank_interpolation(m: "re.Match[str]") -> str:
    return "#" + " " * (len(m.group(0)) - 1)


def _blank_attribute(m: "re.Match[str]") -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


# #6454: the regex mask for a `matches!` pattern operand is depth- and length-bounded, so an operand nested deeper than its
# bound (`matches!(x.f(g(h(i(j(1))))), Bar(_))`) leaks its constructor as a call. This scan has no depth bound: from each
# `[debug_][assert_]matches!(` it walks the balanced argument list (at most `_MATCHES_SPAN` chars; the first call that does
# not close inside that stops the scan, so unclosed input stays linear) and blanks the pattern (the second top-level argument,
# up to a depth-0 `if` guard) at the same length. The first operand, the guard and later arguments keep their calls.
_MATCHES_OPEN = re.compile(r"\b(?:debug_)?(?:assert_)?matches!\s*\(")
_MATCHES_SPAN = 4000
_WORD = re.compile(r"\w")


def _skip_literal(text: str, i: int) -> int:
    """Index just past the string or char literal starting at `text[i]`; `i + 1` for a lifetime."""
    n = len(text)
    if text[i] == '"':
        j = i + 1
        while j < n and text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        return j + 1
    if i + 2 < n and text[i + 1] != "\\" and text[i + 2] == "'":
        return i + 3
    if i + 3 < n and text[i + 1] == "\\":
        j = text.find("'", i + 3, i + 12)
        return j + 1 if j != -1 else i + 1
    return i + 1


def _skip_turbofish(text: str, i: int) -> int:
    """Index just past the `::<...>` generic group whose `<` is `text[i]` (`i + 1` when it never closes)."""
    depth = 0
    for k in range(i, min(len(text), i + _MATCHES_SPAN)):
        if text[k] == "<":
            depth += 1
        elif text[k] == ">" and text[k - 1] != "-":
            depth -= 1
            if depth == 0:
                return k + 1
        elif text[k] in ";{}":
            break
    return i + 1


def _pattern_end(text: str, start: int, end: int) -> int:
    """End of the pattern in `text[start:end]`: the first depth-0 `if` keyword, else `end`."""
    depth = 0
    for k in range(start, end):
        c = text[k]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and c == "i" and text.startswith("if", k):
            before = text[k - 1] if k > start else " "
            after = text[k + 2] if k + 2 < end else " "
            if not _WORD.match(before) and not _WORD.match(after):
                return k
    return end


def _blank_matches_patterns(text: str) -> str:
    """`text` with the pattern operand of every `matches!` / `assert_matches!` call blanked, however deep its first operand nests."""
    out: list[str] | None = None
    pos = 0
    while (m := _MATCHES_OPEN.search(text, pos)) is not None:
        pos = m.end()
        depth, i, start, end = 1, m.end(), -1, -1
        limit = min(len(text), i + _MATCHES_SPAN)
        while i < limit and depth:
            c = text[i]
            if c in "\"'":
                i = _skip_literal(text, i)
                continue
            if c == "<" and text.startswith("::<", i - 2):
                i = _skip_turbofish(text, i)  # its commas separate generics, not macro arguments
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if depth == 0 and start != -1 and end == -1:
                    end = i
            elif c == "," and depth == 1:
                if start == -1:
                    start = i + 1
                elif end == -1:
                    end = i
            i += 1
        if depth:
            break  # does not close within the span: every later call would rescan the same tail
        if start == -1 or end == -1:
            continue
        end = _pattern_end(text, start, end)
        if out is None:
            out = list(text)
        for k in range(start, end):
            if out[k] != "\n":
                out[k] = " "
    return text if out is None else "".join(out)


# #10128 (C5): a variant of an enum declared inside a unit body (`enum E { Tagged(u32) }`) declares, it constructs
# nothing. The scan walks the balanced braces (at most `_ENUM_SPAN` chars; the first enum that does not close inside
# that stops the scan, so unclosed input stays linear) and blanks each depth-1 name that follows `{` or `,` and is
# followed by `(`. A discriminant's call (`D = f(),`) and a const call inside a payload type keep their names.
# #11127: the body of a `quote!` is the code the macro WRITES, not code this function runs: `quote! { helper(); }` calls
# nothing here. A `quote_spanned!` runs the expression in front of its `=>`.
_QUOTE_OPEN = re.compile(r"\b(?:parse_)?quote(?P<spanned>_spanned)?!\s{0,8}[(\[{]")
_QUOTE_SPAN = 20000


def _quote_end(text: str, opener: int) -> tuple[int, int]:
    """(index of the closer matching `text[opener]`, index past the first top-level `=>`); -1 for either not found."""
    depth = 0
    arrow = -1
    k = opener
    while k < min(len(text), opener + _QUOTE_SPAN):
        c = text[k]
        if c in "\"'":
            k = _skip_literal(text, k)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if not depth:
                return k, arrow
        elif depth == 1 and arrow < 0 and text.startswith("=>", k):
            arrow = k + 2
        k += 1
    return -1, arrow


def _blank_quote_bodies(text: str) -> str:
    """`text` with the tokens inside every `quote!` / `parse_quote!` (and `_spanned`) blanked, newlines kept."""
    if "quote" not in text:
        return text
    chars = list(text)
    done = 0
    for m in _QUOTE_OPEN.finditer(text):
        if m.start() < done:
            continue
        end, arrow = _quote_end(text, m.end() - 1)
        if end < 0:
            break  # unterminated: leave the rest as written, and never rescan it
        start = arrow if m.group("spanned") and arrow >= 0 else m.end()
        chars[start:end] = [c if c == "\n" else " " for c in chars[start:end]]
        done = end + 1
    return "".join(chars)


_ENUM_OPEN = re.compile(r"\benum\s+[^\W\d]\w*[^{};=()]{0,300}\{")
_ENUM_SPAN = 20000
_VARIANT_PAREN = re.compile(r"(?P<pat>[^\W\d]\w*+)\s{0,40}\(")  # `.match` only; `*+` is exact (#3641)


def _blank_enum_variants(text: str) -> str:
    """`text` with the name of every tuple variant of every `enum` declaration blanked."""
    out: list[str] | None = None
    pos = 0
    while (m := _ENUM_OPEN.search(text, pos)) is not None:
        depth, i, last = 1, m.end(), "{"
        limit = min(len(text), i + _ENUM_SPAN)
        while i < limit and depth:
            c = text[i]
            if c in "\"'":
                i, last = _skip_literal(text, i), c
                continue
            if depth == 1 and last in "{," and (v := _VARIANT_PAREN.match(text, i)) is not None:
                if out is None:
                    out = list(text)
                out[i : v.end("pat")] = " " * (v.end("pat") - i)
                i, last = v.end("pat"), "a"
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            if not c.isspace():
                last = c
            i += 1
        if depth:
            break
        pos = i
    return text if out is None else "".join(out)


def _blank_binding_patterns(text: str) -> str:
    """`text` with every `quote!` body, attribute, tuple-struct header, enum tuple-variant name, and the pattern of every `let` / `for` binding, match arm, fn parameter list and closure parameter list blanked."""
    text = _blank_quote_bodies(text)
    text = _INTERPOLATION.sub(_blank_interpolation, _ATTRIBUTE.sub(_blank_attribute, text))
    text = _blank_enum_variants(_STRUCT_DECL.sub(_blank_pattern_span, text))
    text = _FOR_BINDING.sub(_blank_pattern_span, _LET_BINDING.sub(_blank_pattern_span, text))
    text = _FN_PARAMS.sub(_blank_fn_params, text)
    text = _SELECT_ARM_PATTERN.sub(_blank_pattern_span, text)
    text = _blank_matches_patterns(text)
    return _CLOSURE_PARAMS.sub(_blank_pattern_span, _ARM_PATTERN.sub(_blank_pattern_span, text))


# #11125: a write target: a path with tuple fields and indexes, or (`_CALL_TARGET`) one that holds at least one call or
# parenthesised group (`(*p).x`, `x.get_mut(i).0`), nested at most two deep.
_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"]*"
_FIELD_OR_INDEX = r"(?:\.(?:" + _NAME + r"|[0-9]{1,3})|\[[^\]\n]{0,80}\])"
_TARGET = r"\**" + _NAME + _FIELD_OR_INDEX + r"*"
_GROUP = r"\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)"
_CALL_TARGET = (
    # the lookahead changes no match: it makes `=`, not `(`, the literal the line gate derives
    r"(?=[^=\n]{0,300}=)"
    r"\**(?:"
    + _NAME
    + _FIELD_OR_INDEX
    + r"*(?:::<[^()\n]{0,80}>)?)?"
    + _GROUP
    + r"(?:"
    + _FIELD_OR_INDEX
    + r"|(?:::<[^()\n]{0,80}>)?"
    + _GROUP
    + r")*"
)

# scientific (#12195): the float methods that are power, root, exponential, logarithm, trigonometric or hyperbolic functions.
_RUST_FLOAT_MATH = (
    r"sqrt|cbrt|powi|powf|exp|exp2|exp_m1|ln|ln_1p|log2|log10|sin|cos|tan|asin|acos|atan|atan2|sin_cos|sinh|cosh|tanh"
    r"|asinh|acosh|atanh|hypot|gamma|ln_gamma"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Rust 1.93.1 / Edition 2024 / Modern Async & Macro Stacks",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, libraries, and metadata formats.
    "extensions": [".rs", ".rlib", ".rmeta"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": ["build.rs"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".rs",
        "Cargo.toml",
        "Cargo.lock",
        "rust-toolchain",
        "rust-toolchain.toml",
        "rustfmt.toml",
        "clippy.toml",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["rustc", "cargo", "rust-script", "cargo-script", "evcxr"],
    # UPGRADED: Maps to Family 2 (Nested C)
    # Rationale: Rust explicitly allows nested block comments (/* /* */ */),
    # unlike standard C/C++. Standard C parsing would prematurely terminate here.
    "lexical_family": "recursive_block",
    "scarcity_bounds_dialect": "rust",
    "temporal_verbs_dialect": "rust",
    # #3554: a body-less `mod name;` names name.rs or name/mod.rs in its OWNER's module
    # directory -- the file's own directory for mod.rs/lib.rs/main.rs, else <dir>/<stem>/.
    # network_risk_sensor.py resolves a `./name` module token by that tree only.
    "imports_follow_module_tree": True,
    # `_dependency_capture` group 2 is that `mod name;` declaration: galaxyscope records
    # it as `./name`, a LOCAL token, so the import policy gate and the typosquat radar
    # never read a module file name as an external crate.
    "local_module_capture_group": 2,
    # #4544: group 3 is a `#[path = "..."] mod name;` file, recorded as `./<path>` (or the
    # `../` path as written): relative to the declaring file's directory, never a crate.
    "module_path_capture_group": 3,
    # #4544: a `self::`/`super::` path inside an inline `mod name { ... }` (`mod tests { use
    # super::*; }`) is relative to that module; the extractor rewrites it relative to the file.
    "inline_module_scopes": True,
    # `crate::` / `self::` / `super::` paths name this crate by keyword: never an external
    # package, so the typosquat radar never tallies them (#3595).
    "local_import_prefixes": ("crate::", "self::", "super::"),
    # #10717: a `use` / `mod` / `extern crate` inside a string literal is text. Raw strings (`r#"..."#`, bounded so an
    # unclosed one rescans at most that far) and char literals (`'"'` opens no string) are read; escapes are read.
    # #10715: `open` consumes an unclosed quote, so it is read once, not once from every later quote. It hides
    # nothing (galaxyscope._literal_text_test).
    "import_skip_literal_spans": (
        r"(?<![\w])b?r(#*+)\"[\s\S]{0,200000}?\"\1"
        r"|\"(?:[^\"\\]|\\[\s\S])*+\""
        r"|'(?:\\(?:u\{[0-9a-fA-F_]{1,6}\}|x[0-9a-fA-F]{2}|[^\n])|[^'\\\n])'"
        r"|(?P<open>\"(?:[^\"\\]|\\[\s\S])*+)"
    ),
    # #8161 (X3): receiver types for the call resolver's `typed` step: parameters, locals, constructions and
    # struct/class fields name `x`'s class in `x.m()` (core/receiver_types.py).
    "calls_out_receiver_types": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_RUST,  # #3643: macros, turbofish; patterns are not calls
        # #6454: the pattern operand of `matches!(expr, PATTERN [if guard])` (and the assert forms) names
        # variants, it calls nothing; the macro, the first operand and a guard keep their calls.
        # The first operand is a bounded run of non-delimiter chars and balanced (), [], {} groups ((): four deep, [] {}: two), so
        # `matches!(w.get(e).map(|_| {}), Err(X(e)) if ..)` masks too; its own calls stay calls.
        # A `::<A, B>` turbofish group (commas, one nested `<>`, `()` tuples) is part of the operand.
        "_calls_out_masked_blocks": re.compile(
            r"\b(?:debug_)?(?:assert_)?matches!\s*\(\s*"
            # A `::<A, B>` turbofish group comes first so its commas do not end the operand (#6454).
            r"(?:::<(?:[^<>(){}]|<[^<>]{0,40}>|\([^()]{0,40}\)){0,80}>"
            r"|[^(),;{}\[\]]|\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]{0,40}\)){0,40}\)){0,40}\)){0,40}\)"
            r"|\[(?:[^\[\]]|\[[^\[\]]{0,60}\]){0,60}\]"
            r"|\{(?:[^{}]|\{[^{}]{0,60}\}){0,60}\}){1,300},\s*"
            r"(?P<mask>(?:(?!\bif\b)(?:[^()]|\((?:[^()]|\([^()]{0,100}\)){0,100}\))){1,300})"
        ),
        "_calls_out_rewrite": _blank_binding_patterns,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "pub",
                "let",
                "fn",
                "match",
                "mut",
                "in",
                "ref",
                "move",
                "unsafe",
                "dyn",
                "as",
                "else",
                "impl",
                "where",
                # #3643: closure-trait bounds (`F: Fn(&T) -> R`, `impl FnOnce(u8)`) are types
                "Fn",
                "FnMut",
                "FnOnce",
                # #10128: a keyword left before `(`: `struct (` once `_STRUCT_DECL` blanks the name,
                # `break (x)`, a `*const (A, B)` pointer and a `&'static (dyn T)` reference
                "struct",
                "break",
                "const",
                "static",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. EXCLUDES panic!/throw (Error Exits).
        "branch": re.compile(r"(?<!r#)(?<!')\b(if|else|match|for|while)\b|(?<=[a-zA-Z0-9_)\]}])\?(?!Sized\b)"),
        # #8868: `||` after `(`, `,`, `=` or `move` is a no-argument closure and `&&T` / `|&&x|` are reference forms, not
        # booleans: an operator counts when an operand ends right before it.
        "short_circuit": re.compile(r"(?:\b(?!move\b)\w+|[)\]?\"'])\s*(?:&&|\|\|)"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks of functions and closures. Bounded to prevent ReDoS on complex types.
        "args": re.compile(
            # =====================================================================
            # [ THE VERTICAL NESTING SHIELD (RUST) ]
            # Rust closures `impl FnOnce(i32)` introduce nested parentheses inside the
            # parameter block, instantly breaking `[^)]*`.
            # FIX: Replaced `[^)]*` with `(?:[^)(]|\([^)]*\))*` to swallow 1-level deep
            # closures and strictly removed the `+` to mathematically prevent ReDoS
            # on deeply nested Bevy ECS queries.
            # RULE 11 FIX (epic #813/#819): the generic step-over was still the flat
            # `<[^>]*>`, unlike func_start's own two-level-nesting idiom below (fixed earlier)
            # -- broke on any nested trait bound (`fn foo<T: Into<String>>(x: T) {`), a
            # realistic, common Rust pattern. Widened to match func_start's already-proven
            # two-level idiom.
            # =====================================================================
            # #1209: parameter-list span wrapped in its own capture group
            # in all three alternatives (was only reachable via group(0),
            # the whole match including the "fn"/"move"/name prefix) so
            # detector.py's counter isolates just the real parameter text
            # -- the whole-match fallback overcounted every zero/one-arg
            # signature by +1 the same way Python's did (#1199), including
            # a genuinely empty closure `|| ...`. Name group added to the
            # first alternative too, purely so existing extraction tests
            # keep passing.
            r"\bfn[ \t\n]+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]*<(?:[^<>-]|-(?!>)|->|<(?:[^<>-]|-(?!>)|->|<(?:[^<>-]|-(?!>)|->){0,100}>){0,100}>){0,100}>)?[ \t\n]*(\((?:[^)(]|\([^)]*\))*\))|\bmove[ \t\n]*\|([^|]*)\||(?:^|[=(,\[{<>;:])[ \t\n]*\|([^|]*)\|",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (pub) and Immutability (const/static).
        "structural_boundaries": re.compile(
            r"(?<!r#)(?<!')\b(let|struct|enum|union|trait|impl|use|mod|type|yield|await|where|mut|ref|move|return|break|continue)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES structs/traits to prevent False Positives.
        # BUG FIX (Rule 11, nested-delimiter coverage): the flat `[^>]*`
        # generic step-over broke on nested angle brackets in a trait
        # bound (`fn foo<T: Into<String>>` -- one level -- and
        # `fn foo<T: Clone + Into<Vec<u8>>>` -- two levels), both common
        # realistic Rust patterns -- func_start silently failed to match
        # the WHOLE function. Widened to tolerate two levels of
        # self-nesting (still non-overlapping alternatives, no new ReDoS
        # risk per the doc's own Rule 11 example).
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL MACRO & GENERICS SHIELD ]
            # Rust functions can be preceded by multiple attribute macros (#[inline])
            # and have decoupled generics `<T>`.
            # FIX: Injected the Macro Shield `(?:#\[[^\]]*\][ \t\n]*){0,5}`, upgraded
            # modifier spaces to `[ \t\n]+`, and detached the generic stepper `(?:[ \t\n]*<[^>]*>)?`
            # so the parser can trace the name through massive vertical formatting.
            # =====================================================================
            r"^[ \t]*(?:#\[[^\]]*\][ \t\n]*){0,5}"
            r"(?:pub(?:\([^)]*\))?[ \t\n]+){0,3}"
            r"(?:(?:const|async|unsafe|extern(?:[ \t\n]+\"[^\"]*\")?)[ \t\n]+){0,3}"
            r"fn[ \t\n]+(?:r#)?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]*<(?:[^<>-]|-(?!>)|->|<(?:[^<>-]|-(?!>)|->|<(?:[^<>-]|-(?!>)|->){0,100}>){0,100}>){0,100}>)?[ \t\n]*(?=\()",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": re.compile(
            r"^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+){0,3}(?:unsafe[ \t]+)?(?:auto[ \t]+)?(?:struct|enum|union|trait)\s+(?:r#)?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # #11123: let-else is `let PAT = expr else {`, never the words `let else`.
        # Owner ruling 2026-12-28 (#12170, C1 in every language, overturning #11123): the built-in runtime assertion
        # macros `assert!` / `assert_eq!` / `assert_ne!` are this family's, and their `debug_assert*!` twins with them.
        # C1: type names/constructors invisible; fallback family + handled None arm are the forms. C3: bare match is branch's; Mutex/Arc concurrency-adjacent. (if let keeps its pre-existing branch dual — doc-noted.)
        "safety": re.compile(
            r"\b(if\s+let|while\s+let)\b|\blet\b(?=[^;=]{1,120}=(?!=)[^;{}]{1,200}?\belse[ \t\n]{0,40}\{)|\b(?:catch_unwind|set_hook)\b|\b(?:unwrap_or|unwrap_or_else|unwrap_or_default|ok_or|ok_or_else|map_or|map_or_else)\b|None\s*=>"
            r"|\b(?:debug_)?assert(?:_eq|_ne)?!"
            # #12186: the handled `Err(..) =>` arm (the `None =>` twin), `inspect_err`, overflow-checked and clamped
            # arithmetic, fallible conversions and the non-finite checks. A declaration (`fn try_from`) has no `.` / `::`.
            r"|\bErr[ \t]{0,4}\([^\n=;]{0,80}\)[ \t)]{0,8}(?:if\b[^\n{}]{0,120}?)?=>"
            r"|\.[ \t]*inspect_err[ \t]*\("
            r"|(?:\.|::)(?:checked|saturating)_[a-z0-9_]{1,30}[ \t]*\("
            r"|(?:\.|::)(?:try_from|try_into)(?=[ \t]*(?:\(|::<|[),]))"
            r"|(?:\.|\bf(?:32|64)::)is_(?:finite|nan|infinite)(?=[ \t]*[(),])"
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Actively bypasses type safety (unwraps and forced expectations).
        # #12190: also a discarded `.ok();` statement, `let _ =` of a call or macro (not one that propagates with `?` or
        # unwraps), an `allow` attribute, and `unsafe fn` / `unsafe extern` (never the function-pointer type).
        "safety_bypasses": re.compile(
            r"(?<![^\n{;])[ \t]{0,80}(?![ \t]|(?:let|return|break)\b)(?:(?!\.unwrap|\.expect)[^=;\n{}]){0,160}?\.ok\(\)[ \t]*;"
            r"|\blet[ \t]+_[ \t]*(?::[^=;\n]{1,60})?=(?![^;\n]{0,200}(?:\?;|\.(?:unwrap|expect)\())(?=[^;{}\n]{0,160}?[\w>]!?[(\[])"
            r"|#!?\[\s{0,40}(?:cfg_attr\s*\([^\[\]]{0,120}?,\s{0,40})?allow\s*\("
            r"|\bunsafe\b(?=[ \t\n]*(?:fn[ \t]+\w|extern\b(?![ \t]*(?:\"[^\"\n]{0,20}\"[ \t]*)?fn[ \t]*\()))"
            r"|\b(unwrap|expect|unwrap_err|unwrap_unchecked)\b"
            r"|\bunsafe\b(?=[ \t\n]*(?:\{|impl\b))|\btransmute(?:_copy)?\b(?=[ \t]*(?:::<|\())|\bfrom_raw_parts(?:_mut)?[ \t]*\(|\b(?:unreachable_unchecked|from_utf8_unchecked|get_unchecked(?:_mut)?|assume_init)[ \t]*\(",
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process-killing commands. EXCLUDES TODO (debt) and println! (print_hits).
        # BUG FIX: `panic!`/`todo!`/`unimplemented!` shared a trailing `\b`
        # with word-ending siblings, but all three end in `!` -- Rust
        # macro-invocation syntax is always immediately followed by `(` or
        # whitespace, both non-word, so `\b` could never fire. None of
        # these three -- among the most common constructs in any real Rust
        # file -- ever matched. Pulled out of the shared boundary group.
        # #2878 contract C1: unreachable! aborts like panic!; Command::new spawns (C1b).
        "high_risk_execution": re.compile(
            # #12189: the call, not the name: a function pointer to `process::exit` ends nothing (C2)
            r"panic!|todo!|unimplemented!|unreachable!|\b(?:process::(?:exit|abort)|intrinsics::abort|Command::new)[ \t]*\("
            # #12189: a bare `abort(` only. `handle.abort()` and `JoinHandle::abort(&h)` stop a task, `fn abort` declares
            r"|(?<![.\w:])(?<!fn )abort(?:::<[^<>()\n]{0,60}>)?[ \t]*\("
            r"|\b(?:libc|nix::unistd|unistd)::(?:set(?:e|re|res)?[ug]id|setgroups|chroot|execv\w{0,3})[ \t]*\(|\bcmd!\("
            r"|\b(?:from_mode|set_mode)[ \t]*\([ \t]*0o[0-7]{0,3}[2367]\b"
            r"|\blibc::(?:kill|raise|_?exit|abort|fork|exec[lv][pe]{0,2}|system|dlopen|syscall|ptrace)[ \t]*\(|\b(?:mprotect|mmap)[ \t]*\([^;{}]{0,200}?PROT_EXEC|\bCommandExt::exec\b|\.exec\(\)"
            r"|\b(?:libloading::)?Library::(?:new|open)[ \t]*\(|\b(?:signal|nix::sys::signal)::(?:kill|raise)[ \t]*\(|(?:[cC]hild|[pP]roc(?:ess)?)\w{0,20}\.(?:start_)?kill[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<!fn )(?<!\w)remove_dir_all[ \t]*\("
            r"|\b(?:from_mode|set_mode|chmod|fchmod|fchmodat)[ \t]*\("
            + ARGS
            + r"(?:"
            + SETID_OCTAL
            + r"|"
            + SETID_BITS
            + r"|(?<!!)\bMode::S_IS[UG]ID\b)"
        ),
        # 9. io (I/O & Network Boundaries)
        "io": re.compile(
            # #8868: named-type opens and the bare io::stdin/stdout/stderr handles
            # #9340: `std::io::Error` / `ErrorKind` / `Result` / `IoSlice` and the address types (`std::net::SocketAddr`, `IpAddr`, `Shutdown`) name a
            # value that crosses no boundary: they are not an operation that moves data.
            # #12184: a `use` line is the import's (C2), and an `io::Cursor` is a buffer in memory.
            r"(?<!\buse )(?<!\buse ::)(?<!\buse std::)\b(std::fs|File::|std::net(?!::(?:SocketAddr|IpAddr|Ipv[46]Addr|AddrParseError|Shutdown)\b)|tokio::net"
            r"|tokio::fs|reqwest|std::io(?!::(?:Error|ErrorKind|Result|IoSlice|IoSliceMut|Cursor)\b)|hyper::|sqlx::|diesel::|sea_orm::"
            r"|OpenOptions::|TcpListener::|TcpStream::|UdpSocket::|UnixStream::|UnixListener::|UnixDatagram::|io::(?:stdin|stdout|stderr)"
            # `use std::fs;` then `fs::read(..)`: the std::fs token only matches the full path
            r"|(?<![\w:])fs::(?:read|write|read_to_string|read_dir|create_dir(?:_all)?|remove_(?:file|dir|dir_all)|copy|rename|metadata"
            r"|canonicalize|exists|hard_link|read_link|set_permissions|soft_link|symlink_metadata))\b"
            # #12184: datagram names no other type carries; a bare `.read(` / `.write_all(` / `.recv(` may be a buffer's or a channel's.
            r"|\.(?:send_to|recv_from|peek_from)[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
        # Code exposed to the outside world.
        "api": re.compile(r"\bpub(?:\([^)]*\))?\b"),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const (Immutability).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `mut` marks a binding or borrow as writable and `Cell::`/`RefCell::`/`Atomic*`
            # name mutable state (corollaries 1 and 2); the write is `x = v`, `*p = v`,
            # `x += 1`, a container mutator, or a mutable borrow being taken.
            # #11125: a target may be a tuple field or hold a call (`*x.get_mut(i) = v`, `b.0 += 1`), and a match arm
            # (`=> last = e,`) starts a statement whose trailing comma ends the arm, not a list.
            r"(?:^|[;{}])[ \t]*" + _TARGET + r"[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            r"|=>[ \t]*" + _TARGET + r"[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=>])"
            r"|(?:^|[;{}])[ \t]*" + _CALL_TARGET + r"[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            r"|\.(?:push|push_str|push_back|push_front|pop|pop_back|pop_front|insert|remove|clear|extend|truncate|retain|drain|append|swap|sort|sort_by|sort_unstable|reverse|resize|fill)(?:::<[^()\n]{0,80}>)?\s*\("
            r"|\.borrow_mut\(\)|\bstd::mem::(?:swap|replace|take)\s*\(|\.(?:store|swap|fetch_add|fetch_sub|compare_exchange)\s*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # BUG FIX (Engine Rule 12, Comment-Style Completeness): rust is
        # `recursive_block` (both `//` and nested `/* */` are real
        # comment styles), but this only ever checked `//` -- a block-
        # commented-out function/struct (`/* fn foo() {} */`) was
        # invisible.
        "dead_code": re.compile(
            commented_keyword_statement("fn|let|struct|impl|mod|use|match|for|while|loop|if|return")
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        "doc": re.compile(r"///|//!|#!?\[doc\b[^\]]*\]"),
        # 14. test (Testing & Assertions)
        # Triggers indicating internal verification. Anchors standard testing macros and prevents prose collisions for BDD frameworks (rstest/spec).
        # Owner ruling 2026-12-28 (#12170): `assert!` / `assert_eq!` / `assert_ne!` (and `debug_assert*!`) are std's runtime
        # assertion, safety's (C1); a test crate's own assertion (`assert_matches!`, proptest's `prop_assert*!`) stays here.
        "test": re.compile(
            r"#\[(?:tokio::)?test\]|#\[cfg\(test\)\]|\b(?:describe|it|test)\s*\("
            # #11121: the whole attribute vocabulary (`#[tokio::test(flavor = ...)]`, `#[should_panic]`, `#[bench]`, rstest, test_case, wasm),
            # the test-support crates named (`tokio_test`, `serde_test`), `proptest!` and `assert_matches!`
            # #12198: rstest's `#[fixture]` and a `#[case(..)]` row (not the bare `#[case]` on each parameter), proptest and
            # rstest named (a path `rstest::rstest` is one site, C2) and `prop_assert*!`
            r"|#\[(?:\w{1,40}::){1,2}test[\](]|#\[(?:test|should_panic|bench|rstest|test_case|wasm_bindgen_test|fixture)(?:\]|[ \t]{0,20}\()|#\[case(?:::\w{1,60})?[ \t]{0,20}\("
            r"|\b(?:tokio_test|serde_test|proptest|rstest)(?!\w)(?:::\w{1,60}){0,6}|\bassert_matches!|\bprop_assert(?:_eq|_ne)?!"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: starting, scheduling or awaiting work. `Send`, `Sync`, `Future` and `Stream` are bounds and types, and
            # `Command::spawn()` (no argument) starts a program, not a task.
            r"\basync\b|\.await\b|\bspawn(?:_blocking|_local|_scoped)?[ \t]*\((?!\s{0,40}\))|\bblock_on[ \t]*\(|\bthread::scope[ \t]*\("
            r"|\b(?:join|try_join|select)![ \t]*[({]|\brayon::(?:join|scope)[ \t]*\(|\.(?:into_)?par_\w{1,30}[ \t]*\("
            r"|\btime::(?:interval|interval_at)[ \t]*\(|\.join[ \t]*\([ \t]*\)"
        ),
        # 16. ui_framework (UI / View Components)
        # BUG FIX: `html!`/`rsx!`/`view!` shared a trailing `\b` with
        # word-ending siblings, but all three end in `!` -- these macro
        # invocations are always followed by `{`/`(`, never a word char,
        # so none of them -- Yew's/Dioxus's/Leptos's canonical templating
        # macros -- ever matched.
        "ui_framework": re.compile(
            r"\b(?:yew::|dioxus::|iced::|slint|leptos::|tauri::)\b|html!|rsx!|view!"
            # #12170: egui's containers and its `ui.` widget and layout calls, and the hooks yew, dioxus and leptos share.
            r"|\begui::(?:Window|CentralPanel|SidePanel|TopBottomPanel|Area|Grid|ScrollArea|ComboBox|CollapsingHeader|Button"
            r"|Label|TextEdit|Slider|Checkbox|DragValue|Image|ProgressBar)::\w{1,30}[ \t]*\("
            r"|\bui\.(?:button|small_button|label|heading|monospace|strong|checkbox|radio|radio_value|selectable_label"
            r"|selectable_value|text_edit_singleline|text_edit_multiline|hyperlink|hyperlink_to|image|separator|spinner|add"
            r"|add_enabled|add_sized|add_space|horizontal|horizontal_wrapped|vertical|vertical_centered|columns|group|indent"
            r"|menu_button|collapsing|scope)[ \t]*\("
            r"|(?<!fn )\buse_(?:state|state_eq|effect|effect_with|effect_with_deps|reducer|context|ref|mut_ref|node_ref|memo"
            r"|callback|signal|future|resource)[ \t]*(?:::<[^()\n]{1,60}>)?\("
            # #12170: the document tree through web-sys. Its node calls borrow a node (`append_child(&item)`,
            # `insert_before(&item, None)`); other trees and ratatui's `insert_before(height, |buf| ..)` do not.
            r"|\.(?:get_element_by_id|get_elements_by_\w{1,20}|query_selector(?:_all)?|create_element(?:_ns)?|create_text_node"
            r"|insert_adjacent_html|set_inner_html|set_outer_html|set_inner_text|set_text_content)[ \t]*\("
            r"|\.(?:append_child|remove_child|replace_child|insert_before)[ \t]*\(\s{0,40}&"
            # #12170: gtk-rs widgets, and iced's named widget functions.
            r"|\b(?:gtk4?|adw)::[A-Z]\w{1,40}::(?:new|builder|with_\w{1,30}|from_\w{1,30})[ \t]*\("
            r"|\.set_child\([ \t]*(?:Some\(|None\b|&)|(?<![\w.:])(?<!fn )(?:text_input|pick_list)[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8868: also `|x| x + 1` and `move |x| ..`. A closure opens where an expression starts (after `(`, `,`, `=`, `:`, `{`, `;`,
        # `=>`, `move`, `return`), so a bit-or between operands (`a | b | c`) is not one.
        "closures": re.compile(
            r"(?:(?<=[(,=:{;>])|\b(?<=move)|\b(?<=return))[ \t\n]*(?:\|[^|\n]{0,160}\||\|\|)(?=[ \t]*[{\w(\[&*!-])"
        ),
        # 18. globals (Global / Shared State)
        # BUG FIX: `lazy_static!` shared a trailing `\b` with word-ending
        # siblings, but ends in `!` -- always followed by whitespace/`{`
        # in real usage (`lazy_static! { ... }`), never a word char.
        "globals": re.compile(
            # #2858 contract corollary 1: a `static`/`const` item is a binding with
            # program lifetime whatever its mutability (constness is
            # immutability_locks' axis, #2772); `'static` is a lifetime, not an item
            # (both old crucible hits were `&'static mut A`).
            r"(?<!')\bstatic\s+mut\b"
            r"|^[ \t]*(?:pub(?:\([^)\n]{0,50}\))?[ \t]+)?(?:static|const)[ \t]+(?:mut[ \t]+)?(?!_\b)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*:"
            r"|lazy_static!|\b(?:OnceCell|OnceLock|LazyLock)\b|\b(?:std::)?env::(?:var|vars|var_os|set_var|remove_var|args|args_os|current_dir)\b",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        "decorators": re.compile(r"^[ \t]*#!?\[[^\]]*\]", re.M),
        # 20. generics (Generics / Type Parameters)
        # #11123: the contract names a BRACKETED parameter list: a bare lifetime (`&'a str`) and an `impl Trait` with no
        # `<..>` are none, and `< 'z'` compares a char. `where` stays (#8010, intended overlap).
        "generics": re.compile(
            r"<\s*(?:[A-Z]|'[A-Za-z_]\w*+(?!'))[^>]{0,500}+>|\bwhere\b"
            # #11123: a list opening on a primitive, `_`, a reference, tuple, slice or lower-case path (`Option<usize>`,
            # `::<_>`, `io::Result<()>`), glued to its name or `::`
            r"|(?<=[\w:])<(?=[^<>;\n]{0,80}>)"
            r"(?:(?:u8|u16|u32|u64|u128|usize|i8|i16|i32|i64|i128|isize|f32|f64|bool|char|str|_)\b|dyn\b|fn\b|[&(\[]|[a-z_]\w*+::)"
            # #11123: an array type holds a `;` (`::<[u8; 8]>`), and a const argument is a number (`::<2>`)
            r"|(?<=[\w:])<(?=\[[^<>\[\]\n]{1,60};[^<>\[\]\n]{1,40}\])|(?<=::)<(?=\d+[ \t]*[,>])"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:map|filter|fold|collect|flat_map|any|all|reduce|for_each|find|zip)\s*\("
            # #12170: a type argument on the call (`collect::<Vec<_>>()`), the aggregates (ruling 2026-12-28) and the
            # fallible and combined forms
            r"|\.collect::<|\.(?:sum|product)(?:::<[^()\n]{1,60}>)?\(\)"
            r"|\.(?:filter_map|try_for_each|try_fold|find_map|map_while|take_while|skip_while|partition(?=\s*\(\s*(?:move[ \t]+)?\|))\s*\("
            # #12207: keyed extremes, the fallible forms, the argument-less aggregates (`a.max(b)` is not one), and
            # names that are a transform only with a closure (`cursor.position()`, `scanner.scan(text)`)
            r"|\.(?:max_by|max_by_key|min_by|min_by_key|rfold|try_reduce|try_find|try_collect|collect_into|map_windows)\s*\("
            r"|\.(?:count|max|min)\(\)|\.(?:position|rposition|inspect)\s*\(\s*(?:move[ \t]+)?\|"
            r"|\.scan\s*\([^|;\n]{0,60}\|"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): the primitive type names `f32` / `f64` are not sites; the float methods are
        # (power, root, exponential, logarithm, trigonometric, hyperbolic: `x.sqrt()`, `dy.hypot(dx)`, `f64::atan2(y, x)`;
        # not the utilities abs, floor, ceil, round, trunc, min, max), as are `f64::consts`, `std::simd` and the ndarray /
        # nalgebra / num / rand crates (`crate::util::rand::` and `core::num::` are not them). `.log(` is the `log` crate's
        # `Log::log` too, so only `ln`, `log2` and `log10` count.
        "scientific": re.compile(
            r"(?<![\w:])(?:ndarray|nalgebra|num|rand)::|\bstd::simd\b|\bSimd::"
            r"|\bf(?:32|64)::(?:consts\b|(?:" + _RUST_FLOAT_MATH + r")\b)"
            r"|\.(?:" + _RUST_FLOAT_MATH + r"|pow|gen_range|random_range|gen_bool|random_bool)[ \t]*\("
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Metaprogramming and memory transmutation. `PhantomData` is a type marker, not a site (#8862).
        # BUG FIX: `macro_rules!` shared a trailing `\b` with word-ending
        # siblings, but ends in `!` -- always followed by whitespace/`{`
        # in real usage (`macro_rules! foo { ... }`), never a word char.
        # #12170: `transmute` moved to `safety_bypasses` (owner ruling 2026-12-26); `Pin` and `UnsafeCell` are types.
        "reflection_metaprogramming": re.compile(
            r"macro_rules!|\b(?:quote|quote_spanned|parse_quote|parse_macro_input|format_ident|stringify|module_path)!|#\[proc_macro(?:_derive|_attribute)?\b"
            r"|\bTypeId::of\b|\btype_name(?:_of_val)?[ \t]*(?:::<|\()|\.type_id\(\)"
        ),
        # 24. import (Dependency Inclusions)
        # `use\s[^;]+;`: `\s+[^;]+` read the same blanks twice (`\s` is in `[^;]`), quadratic (#3641)
        # #10807: a body-less `mod name;` (the module's source is another file), `extern crate name;` (`self` names
        # this crate: no external unit) and `include!(` bind a unit too. `mod name { ... }` names no file.
        "import": re.compile(
            r"\b(?:pub[ \t]+)?use\s[^;]+;"
            r"|\bmod[ \t]+(?:r#)?[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}[ \t]*;"
            r"|\bextern[ \t]+crate[ \t]+(?!self\b)(?:r#)?[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}"
            r"(?:[ \t]+as[ \t]+[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})?[ \t]*;"
            r"|\binclude![ \t]*[(\[{]",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (RUST) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, this regex was anchored to the start of the
            # line `^[ \t]*`. While Rust doesn't evaluate dependencies dynamically at
            # runtime like scripting languages, it heavily utilizes locally scoped imports
            # inside functions or trait implementations (e.g., `fn do_work() { use std::fs; }`).
            # The anchored regex completely missed these localized dependencies.
            #
            # THE FIX: The `^` anchor has been stripped. We now rely on the `\b` word
            # boundary to locate the `use` keyword anywhere in the file.
            #
            # [ THE COMMA-SEPARATED DESTRUCTURING SHIELD ]
            # Previously, `_dependency_capture` stopped at the first non-word character,
            # which meant for `use std::collections::{HashMap, HashSet};` it only captured
            # `std::collections`. The expanded capture group `([a-zA-Z0-9_:{},\s]+)` now
            # explicitly swallows the entire comma-separated bracket block up to the semicolon.
            # NOTE: The downstream parser MUST flatten and split this string on commas and
            # brackets to accurately register the individual nodes.
            # GLOB IMPORT FIX (epic #813/#819): the character class was missing `*`, so a glob
            # import (`use std::io::*;`, extremely common Rust for re-exporting a module's
            # entire public surface) didn't match at all -- the whole `use` statement was
            # invisible to the dependency graph.
            # =====================================================================
            #
            # #3554: `mod name;` (no body) declares a module whose SOURCE is another
            # file -- name.rs / name/mod.rs, found by the module tree (see the
            # `imports_follow_module_tree` flag above). It is the edge that makes a
            # split crate's module files reachable; without it every one of them was
            # an orphan in the import graph. A `mod name { ... }` has a body and names
            # no file, so the `;` is required. The import COUNT is unchanged: that is
            # the `import` rule's, and it counts `use` (docs/import_rule_contract.md).
            # blanks after `use` taken possessively; one is left to the capture only when `;` follows them (what the
            # backtracking `\s+` did), linear (#3641)
            # #11127: a name may be raw (`r#match`) or non-ASCII (Reference, "Identifiers"). `#` is read only in `r#`
            # (`quote!`'s `use #path::X;` names nothing), and `r#` is not part of a module's file name, so the `mod` /
            # `extern crate` groups start after it
            r"\b(?:pub[ \t]+)?use\s(?:\s*+(?!;)|\s*(?=\s;))"
            r"([" + ID_CONTINUE + r":{},*\s]+(?:(?<=\br)#[" + ID_CONTINUE + r":{},*\s]+)*);"
            r"|\b(?:pub(?:\([a-z:]{1,40}\))?[ \t]+)?mod[ \t]+(?:r#)?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,127})[ \t]*;"
            # #4544: `#[path = "x/y.rs"] mod name;` -- group 3, the file, relative to the
            # declaring file's directory (`module_path_capture_group`); other attributes may
            # sit between. `extern crate name;` -- group 4, the crate (`as` alias dropped).
            r"|#\[[ \t]*path[ \t]*=[ \t]*\"([^\"\n]{1,512})\"[ \t]*\](?:[ \t\n]*#\[[^\]\n]{0,200}\])*[ \t\n]*"
            r"(?:pub(?:\([a-z:]{1,40}\))?[ \t]+)?mod[ \t]+(?:r#)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,127}[ \t]*;"
            r"|\bextern[ \t]+crate[ \t]+(?:r#)?([" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})"
            r"(?:[ \t]+as[ \t]+[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})?[ \t]*;",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out; `//!` inner doc lines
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
        # embedded_python, css, tcl, matlab, scheme, and typescript
        # earlier in this epic. Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: the render calls: Tera's `one_off` and engine, Rocket's `Template::render`, a loaded MiniJinja template, a framework's
        # `render_to_string`, a named template file. `use tera::Tera;` imports and renders nothing.
        "ssr_boundaries": re.compile(
            r"\bHttpResponse::\w{1,40}[ \t]*\(|(?<!struct )\bHtml[ \t]*\(|(?<!use )\b(?:askama|tera)::"
            r"|\bTera::one_off[ \t]*\(|\bTemplate::render[ \t]*\(|(?<![.\w])(?<!fn )render_to_string(?:::<[^>\n]{1,40}>)?[ \t]*\("
            r"|\.get_template[ \t]*\([^\n;]{0,120}?\.render[ \t]*\("
            r"|\.render[ \t]*\([ \t]*\"[^\"\n]{1,120}\.(?:html?|xhtml|jinja2?|j2|tera|hbs|mustache|ftlh?|kte|jte|stencil|leaf|tmpl|tpl)\""
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #12196: the channel constructions, publish calls, broker clients and readiness waits, beside the older type and
        # module names (first arm). A plain `tx.send(..)` / `recv()` is not a site (#12170).
        "events": re.compile(
            r"\b(tokio::sync::broadcast|std::sync::mpsc|crossbeam_channel|Sender|Receiver)\b"
            r"|\b(?:broadcast|watch|mpsc)::(?:channel|sync_channel|unbounded_channel)(?:[ \t]{0,8}::<[^;\n]{0,80}>)?[ \t]{0,8}\("
            r"|\b(?:crossbeam_channel|crossbeam::channel)::(?:bounded|unbounded)(?:[ \t]{0,8}::<[^;\n]{0,80}>)?[ \t]{0,8}\("
            r"|\.(?:publish|emit|emit_all|dispatch|basic_publish)[ \t]*\("
            r"|\b(?:async_nats|nats)::connect[ \t]*\(|\blapin::Connection::connect[ \t]*\("
            # waiting or registering for descriptor readiness (mio, libc)
            r"|\bpoll\.poll[ \t]*\(|\.registry\(\)[ \t]{0,8}\.(?:re|de)?register[ \t]*\("
            r"|\blibc::(?:epoll_ctl|epoll_wait|epoll_pwait|poll|ppoll|select|pselect|kevent)[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            r"\b(axum::extract::State|actix_web::web::Data|Extension|Provider|shaku::)\b"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        # BUG FIX: same `macro_rules!` trailing-`\b`-after-`!` defect as
        # reflection_metaprogramming's copy above.
        "macros": re.compile(r"macro_rules!|\b(?:proc_macro|proc_macro_derive|proc_macro_attribute)\b"),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Raw memory addressing. Shielded from standard multiplication by explicitly mapping to native Rust unsafe pointer primitives and dereferencing.
        "pointers": re.compile(
            r"\*const\b|\*mut\b|\bNonNull\b|\bstd::ptr\b(?!::null)"
            # #12170: a raw address taken (`as_ptr()`, `into_raw`, `addr_of!`, `&raw const`), and a dereference of a name that
            # says it is a pointer (`*x` alone usually follows a safe reference)
            r"|\.as_(?:mut_)?ptr(?:_range)?\(\)|\b(?:Box|Rc|Arc|CString|Weak)::(?:into|from)_raw\b"
            r"|\baddr_of(?:_mut)?!|&raw[ \t]+(?:const|mut)\b|(?<!std::)(?<!core::)\bptr::(?!null)[a-z_]{2,30}[ \t]*(?:::<[^()\n]{1,60}>)?\("
            r"|\bcore::ptr\b(?!::null)|(?<![\w)\]*])(?<![\w)\]] )\*{1,3}(?:self\.)?(?:\w{0,60}_)?ptr\b(?!\.get\(&)"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170: Rust is not garbage-collected, so `Box::new` and friends count. Capacity requests of any collection
        # (`with_capacity`, `reserve`, `resize`), `vec![x; n]`, and the allocator calls. `dealloc` is a free (`cleanup`'s).
        "memory_alloc": re.compile(
            # #12208: the owning wrappers' whole constructor set (`pin`, `new_uninit`, `try_new`, `new_in`), turbofish
            # spellings, the `_in` / `_and_hasher` capacity forms, and libc's requests over FFI.
            r"\b(?:Box|Rc|Arc)::(?:<[^()\n]{1,60}>::)?(?:(?:try_)?new(?:_uninit|_zeroed)?(?:_slice)?(?:_in)?|new_cyclic|pin(?:_in)?)\b"
            r"|\b\w{1,60}::(?:<[^()\n]{1,60}>::)?(?:try_)?with_capacity(?:_and_hasher)?(?:_in)?\b"
            r"|\blibc::(?:malloc|calloc|realloc|reallocarray|aligned_alloc|posix_memalign|memalign|mmap|strdup|strndup)[ \t]*\("
            r"|\b(?:GlobalAlloc|(?:std::|core::)?alloc::(?:alloc|alloc_zeroed|realloc))\b"
            r"|\bvec![ \t]*\[[^\];\n]{1,60};[ \t]*[^\]\n]{1,60}\]"
            r"|\.[ \t]*(?:reserve|reserve_exact|try_reserve|try_reserve_exact|resize|resize_with)[ \t]*\([ \t]*[^)\s]"
        ),
        # 37. inline_asm (The Bare Metal)
        # BUG FIX: all four alternatives end in `!` (Rust macro-invocation
        # syntax), but shared a trailing `\b` -- `asm!(...)` is always
        # followed by `(`, never a word char, so none of these -- the
        # ONLY way to write inline assembly in Rust -- ever matched.
        # `naked_asm!` (naked functions) and `llvm_asm!` (the pre-`asm!` form) open machine code the same way.
        "inline_asm": re.compile(
            r"\bcore::arch::(?:asm|global_asm|naked_asm)!|\bstd::arch::(?:asm|global_asm|naked_asm)!"
            r"|\b(?:asm|global_asm|naked_asm|llvm_asm)!"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # BUG FIX: `info!`/`warn!`/`error!`/`debug!`/`trace!`/`span!` all
        # end in `!` but shared a trailing `\b` with `instrument` -- Rust
        # macro-invocation syntax is always followed by `(`, never a word
        # char, so none of the tracing/log macros ever matched.
        # #12194: `metrics` macros and tracing's span macros, plus OpenTelemetry's spans. Ruling 2026-12-27: `describe_*!`,
        # `global::meter` and a bare `counter!("x")` only make an instrument; the site is the call that records to it (a
        # chained method, the old macros' value argument, or a method on a held instrument). `#[instrument]` records a span.
        "telemetry": re.compile(
            r"\b(?:log::|tracing::)?(?:info|warn|error|debug|trace|span)!|\binstrument\b"
            r"|\b(?:metrics::)?(?:counter|gauge|histogram)![ \t]*(?:"
            r"\((?:[^()]|\((?:[^()]|\([^()\n]{0,60}\)){0,100}\)){0,200}\)"
            r"\s{0,40}\.[ \t]*(?:increment|decrement|set|record|absolute)[ \t]*\("
            r"|\(\s{0,40}[^,()\n]{1,80},\s{0,40}(?![&\"\s])(?:[^,()=\n\"]|\([^()\n]{0,60}\)|=(?!>)){1,80}[,)])"
            r"|\b(?:metrics::)?(?:increment_counter|absolute_counter|increment_gauge|decrement_gauge)!"
            r"|\b\w{0,30}(?:counter|gauge|histogram)\.(?:increment|decrement|record|add|set)[ \t]*\("
            r"|\b(?:info|warn|error|debug|trace)_span!|\.[ \t]*in_span[ \t]*\("
            r"|\bglobal::tracer[ \t]*\([^()\n]{0,80}\)\s{0,40}\.[ \t]*start[ \t]*\("
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # BUG FIX: all five alternatives end in `!` but shared a trailing
        # `\b` -- `println!("...")` is always followed by `(`, never a
        # word char, so none of these -- arguably the single most common
        # construct in any real Rust codebase -- ever matched.
        "debug_prints": re.compile(
            r"\b(?:println|print|eprintln|eprint|dbg)!"
            # #12170 (ruling 2026-12-27): a write addressed to the console handle itself
            r"|\bstd(?:out|err)\(\)(?:\.lock\(\))?\s{0,40}\.write(?:_all|_fmt)?[ \t]*\("
            r"|\bwrite(?:ln)?!\([ \t\n]{0,40}(?:&mut[ \t]+)?(?:(?:std::)?io::)?std(?:out|err)\(\)"
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # Forceful type coercion bypassing the safety engine. Enforces strict mapping to the `as` keyword followed by standard primitive types.
        # #9471: `as *const T` / `as *mut T` is a raw-pointer cast (never a `use ... as` rename, which takes an identifier).
        "explicit_casts": re.compile(
            r"\bas\s+(?:(?:i8|i16|i32|i64|i128|isize|u8|u16|u32|u64|u128|usize|f32|f64|bool|char)\b|\*(?:const|mut)\b)"
            # #11123: a conversion call is a cast too. `.into()` / `.parse()` take no argument (`x.parse(input)` is a type's own);
            # `.into_iter()` is not read. #12203 (ruling 2026-12-28): value-to-text and borrowed-to-owned calls
            # (`.to_string()`, `.to_owned()`, `.to_vec()`) and the pointer `.cast()` / `.cast_mut()` / `.cast_const()`.
            r"|\.[ \t]*(?:into|try_into|parse|to_string|to_string_lossy|to_str|to_owned|to_vec|to_path_buf|into_string|into_vec"
            r"|into_boxed_(?:slice|str)|cast|cast_mut|cast_const)(?:" + _RUST_TURBOFISH + r")?[ \t]*\([ \t]*\)"
            # #12203: `transmute` (a `safety_bypasses` site too) and the `Any` / `Box` downcasts
            r"|\btransmute(?:_copy)?\b(?<!fn transmute)(?<!fn transmute_copy)(?=[ \t]*(?:::<|\())"
            r"|(?:\.[ \t]*|::)downcast(?:_\w{1,30})?(?:" + _RUST_TURBOFISH + r"(?=[ \t]*[(),])|(?=[ \t]*\())"
            # #12203: a conversion passed as a function (`.map(String::from)`), or called by its trait path
            r"|(?<=[\w>\]])::(?:to_string|to_owned|to_vec|into|try_into|from|try_from|from_str)(?=[ \t]*\))"
            r"|(?:\b(?:ToString|ToOwned|String|str)|\])>?::(?:to_string|to_owned|to_vec)[ \t]*\("
            r"|::(?:from|try_from|from_str_radix|from_str|from_utf8(?:_lossy)?(?:_unchecked)?(?:_mut)?|from_utf16(?:_lossy)?"
            r"|from_u32(?:_unchecked)?|from_digit|from_(?:be|le|ne)_bytes|from_bits)(?:"
            + _RUST_TURBOFISH
            + r")?[ \t]*\("
            r"|\.[ \t]*(?:to_digit|to_bits|to_(?:be|le|ne)_bytes)[ \t]*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\.[ \t]*(?:as_bytes(?:_mut)?|into_bytes|encode_utf8|encode_utf16)[ \t]*\(|(?<![\w:.])(?<!fn )from_utf8(?:_lossy|_unchecked)?[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: panic!/abort/process::exit/fatalError)
        # BUG FIX: same `panic!` trailing-`\b`-after-`!` defect as
        # high_risk_execution's copy above.
        # #8868: the contract names an unreachable marker.
        # #8868: `use std::process::exit;` makes a bare exit(1) a process-exit call (not a method, not a definition).
        "panics_and_aborts": re.compile(
            r"(?:panic|unreachable|unimplemented)!|\b(?:abort|process::exit|fatalError)\b|(?<![.\w])(?<!fn )exit[ \t]*\("
            # #12185: `todo!` panics; the std calls that raise a payload or mark a path unreachable. Call form, so a `use`
            # or a definition is not a site. Open: `assert!(false)`.
            r"|\btodo!|(?<![.\w])(?<!fn )(?:panic_any|resume_unwind|unreachable_unchecked)(?=[ \t]*(?:::<|\())"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #8868: time::sleep (tokio/async_std) and a bare sleep( after `use std::thread::sleep;`.
        # #12170: the timed parks and waits, a timed receive, and tokio's interval and timeout. `Duration::from(x)` converts, it does not wait.
        "thread_sleeps": re.compile(
            r"\b(?:std::)?thread::sleep\b|\btime::sleep(?:_until)?\b|(?<![.\w])(?<!fn )sleep[ \t]*\("
            r"|(?<![.\w])(?<!fn )park_timeout[ \t]*\(|\.(?:wait_timeout(?:_while)?|recv_timeout|recv_deadline)[ \t]*\("
            r"|\btime::(?:interval|timeout)(?:_at)?[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9340: binary `&` and `|` count in operator position only (the contract), as does `&=` / `|=`. An operand is a
        # non-keyword word, `)` or `]`; a keyword before `&` (`return &x`, `in &v`, `mut`, `as`) is a reference, never an
        # operand. rustfmt writes a closure's closing pipe with no space before it (`|x| x`) and a binary `|` with spaces,
        # so a space before the `|` keeps closure parameters out; a `>>` right after `)` or `]` closes a generic (`Poll<Result<()>>`), a shift has a space before it; a `|` with a `=>` later on the line is an or-pattern.
        # #12200: `!` is a complement only where the operand is visibly an integer: a literal, an integer `MAX` / `MIN`, or
        # an `as` cast. `!flag` stays a logical not.
        "bitwise_ops": re.compile(
            r"<<|(?:(?<=\s)>>|(?<=\w)>>(?=\w))|\^|&=|\|="
            r"|\b(?!(?:return|in|match|if|else|while|mut|move|let|for|as|dyn|impl|where|await|break|ref)\b)\w+[ \t]*&(?![&=])"
            r"|[)\]][ \t]*&(?![&=])[ \t]"
            r"|(?<![\w!)\]])!(?=\d|(?:[iu](?:8|16|32|64|128|size))::(?:MAX|MIN)\b(?!\.)"
            r"|\([^()<>=!&|\n]{0,60}?\bas[ \t]{1,8}[iu](?:8|16|32|64|128|size)\))"
            r"|(?:\b(?!(?:return|in|match|if|else|while|mut|move|let|for|as|dyn|impl|where|await|break|ref)\b)\w+|[)\]])"
            r"[ \t]+\|(?![|=])[ \t](?![^\n]*=>)"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: the lock, wait, notify and atomic calls; a `Mutex<T>` type, a `use` line and `Mutex::new(x)` are not sites (owner ruling
            # 2026-12-26). `.read()` / `.write()` with no argument are RwLock's (io's take a buffer), and load / store / swap need an Ordering.
            r"\bunlock_fair[ \t]*\(|[sS]emaphore\w{0,40}\.release[ \t]*\(|(?<![pP]ool)\.[ \t\n]*(?:lock|try_lock|blocking_lock|lock_owned|unlock|try_read|try_write|try_acquire\w*|acquire\w*|wait_while|wait_timeout\w*"
            r"|notify_one|notify_all|notify_waiters|call_once|fetch_(?:add|sub|and|or|xor|nand|max|min|update)|compare_exchange(?:_weak)?)[ \t]*\("
            r"|(?<!ptr)(?<!cast\(\))(?<!ptr\(\))\.[ \t\n]*(?:read|write)[ \t]*\([ \t]*\)(?![ \t]*\?)|(?:[cC]ond(?:var)?|[cC]var|[cC]v|CVAR|CONDVAR|[bB]arrier)\w{0,40}\.[ \t\n]*wait[ \t]*\("
            r"|\.[ \t\n]*(?:load|store|swap)[ \t\n]*\((?:[^();]|\([^();]{0,80}\)){0,160}\b(?:Relaxed|Acquire|Release|AcqRel|SeqCst)\b|\b(?<!fn )(?:compiler_)?fence[ \t]*\("
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"(?<!\*)(?<![<,])(?<![<,] )(?<!\braw )\bconst\b"
            r'(?![ \t]*(?:\{|(?:(?:async|unsafe|extern(?:[ \t]*"[^"\n]{0,20}")?)[ \t]+){0,3}fn\b))'
            r"|(?<!')\bstatic\b(?![ \t]*(?:\]|\)|,|>|mut\b))"
        ),  # #2772/#11125: not a lock: `&'static`, `*const` / `&raw const` pointers, `const fn` (function behaviour), a const
        # generic parameter, an inline `const { }` block, `static mut`. `const` / `static` items stay (contract C1).
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: file removal, raw deallocation and the scope guards. `fn drop(&mut self)` declares the Drop impl; drop(x) invokes it (#2888 C1).
            r"\b(?<!fn )(drop|free|delete|close|shutdown|dealloc|drop_in_place|assume_init_drop|remove_file|remove_dir|remove_dir_all)\b\s*\(|\bdefer(?:_on_unwind)?!|\bscopeguard::guard\b"
            # #12188: the FFI release calls (`libc::munmap`, Win32, sqlite / OpenSSL / curl), allocator and secret teardown
            r"|\b(?:libc|ffi|sys)::\w{0,40}?(?:free|destroy|unlink|rmdir|close|cleanup|finalize|unmap|umount)\w{0,20}[ \t]*\("
            r"|\b(?<!fn )(?:CloseHandle|FreeLibrary|LocalFree|VirtualFree|CoTaskMemFree|RegCloseKey|closesocket|DeleteObject"
            r"|sqlite3_(?:free|finalize|close)|curl_easy_cleanup|EVP_\w{1,40}_free|SSL_(?:free|shutdown)|pthread_\w{1,30}_destroy)[ \t]*\("
            r"|\.deallocate[ \t]*\(|\.zeroize[ \t]*\([ \t]*\)"
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Visibility variant tracking.
        # #2766: bare `pub` marks the PUBLIC surface (api's side) -- counting it here
        # was backward. Rust's genuine non-public markers are the restricted-pub forms.
        # #9471: `pub(in path)` is the fourth restricted form (Rust reference, Visibility and privacy).
        "encapsulation": re.compile(r"\bpub\((?:crate|super|self|in[ \t]+[\w:]+)\)"),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(
            r"\.subscribe\(|\.on\(|addEventListener"
            + r"|\bpanic::set_hook[ \t]*\(|\bsignal::(?:unix::signal|ctrl_c)[ \t]*\(|\bctrlc::set_handler[ \t]*\(|\bSignals::new[ \t]*\("
            r"|\bflag::register[ \t]*\(|\.psubscribe[ \t]*\(|\.basic_consume[ \t]*\(|\.watch[ \t]*\([^;{}\n]{0,200}\bRecursiveMode::"
            r"|\badd_event_listener\w{0,60}[ \t]*\("
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # #11121: `#[ignore = "reason"]` is the same attribute with its reason
        "test_skip": re.compile(
            r"#\[ignore(?:\]|[ \t]{0,20}=)|test\.skip\(" + r"|#\[cfg_attr\([^\[\]\n]{0,200},[ \t]*ignore\b"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Rust Specifics) ---
        # auth_middleware (#3004): the credential-verification crates (bcrypt,
        # argon2), JWT decoding (signature validation), actix's extractor
        # registration, and the nix identity switches. Path-anchored.
        "auth_middleware": re.compile(
            r"\b(?:bcrypt|argon2)::verify[" + ID_CONTINUE + r"]*\("
            r"|\bjsonwebtoken::decode(?:::<[^>\n]{1,80}>)?\("
            r"|\bHttpAuthentication::[" + ID_CONTINUE + r"]+\("
            r"|\bnix::unistd::sete?[ug]id\("
            # #12170: the password-hash trait's verification, `decode` with a DecodingKey, actix-identity and axum-login sessions, a casbin policy
            # query, tower-http's auth layers, an OAuth2 code exchange, libc's privilege calls, and a GRANT / REVOKE statement run from code.
            r"|\.verify_password\(|(?<!:)\bdecode::<[^>\n]{1,80}>\([^;]{0,160}?\bDecodingKey\b"
            r"|\bIdentity::login\(|\b(?:identity|auth_session|auth)\.(?:login|logout|authenticate)\(|\b\w{0,30}[eE]nforcer\.enforce\("
            r"|\bValidateRequestHeaderLayer::(?:bearer|basic|custom)\(|\bAsyncRequireAuthorizationLayer::new\(|\.exchange_code\("
            r"|\blibc::(?:sete?[ug]id|setres[ug]id|setgroups|geteuid)\("
            r"|\b(?:query|execute|batch_execute|sql_query)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: calls that read or write a structured format, at the invocation (`(` required: a `use` line, a derive
        # or a type name is not a call). Out (owner ruling): base64 / hex / URL encoding, fixed binary packing, and
        # building a parser or writer without calling it.
        "serialization_parsing": re.compile(
            # serde-family crate paths: `serde_json::from_reader(`, `quick_xml::de::from_str::<T>(`
            r"\b(?:(?:serde_json|serde_yaml|serde_yml|serde_cbor|serde_xml_rs|simd_json|sonic_rs|json5|toml|toml_edit"
            r"|quick_xml|ron|bincode|postcard|rmp_serde|ciborium|csv)"
            r"(?:::(?:de|se|ser|serde|encode|decode))?"
            r"::(?:(?:from|to)_(?:str|string|string_pretty|slice|vec|vec_pretty|reader|writer|writer_pretty|value"
            r"|bytes|allocvec|stdvec)|(?:de)?serialize(?:_from|_into)?|into_writer|(?:en|de)code_(?:to_vec|from_slice"
            r"|into_std_write|from_std_read))"
            # protobuf through the prost trait, and HTML parsers
            r"|Message::(?:encode|decode)(?:_length_delimited)?(?:_to_vec)?"
            r"|Html::parse_(?:document|fragment)|kuchiki::parse_html|Dom::parse)"
            r"(?:::<[^\n(]{0,80}>)?\("
            # serde and CSV methods, XML events, protobuf to bytes: `.deserialize::<Row>()`, `.write_record(`
            # `::` only after a type (`T::`, `u64::`, `<X as Y>::`): a lowercase module's `deserialize` can be a code generator
            r"|(?:\.|(?:>|\b(?:[A-Z][A-Za-z0-9_]{0,60}|[ui](?:8|16|32|64|128|size)|f32|f64|bool|char|str))::)"
            r"(?:de)?serialize(?:::<[^\n(]{0,80}>)?\("
            r"|\.(?:(?:read|write)_(?:byte_)?record|read_event(?:_into(?:_async)?)?|write_event"
            r"|encode_(?:length_delimited_)?to_vec)\("
            # a CSV reader's record iterator, on a receiver named like one
            r"|\b(?:rdr|reader|csv)[A-Za-z0-9_]{0,20}\.(?:byte_)?records\(\)"
            # an HTTP body decoded or encoded as JSON (reqwest)
            r"|\.json(?:::<[^\n(]{0,80}>\(|\(&|\(\)[ \t]{0,4}\.await\b)"
        ),
        "regex_execution": re.compile(
            r"\b(Regex::new)\b"
            # #12170: the builder and the set, the calls only a regex has, and those other types share (`str::split`,
            # `find`, `GlobSet::is_match`) on a receiver named like a regex.
            r"|\bRegexBuilder::new\b|\bRegexSet(?:Builder)?::new\b|\.captures_iter[ \t]*\("
            r"|\b(?:\w{0,60}_)?(?:re|rx|regex|regexp|RE|RX|REGEX|REGEXP)(?:_\w{1,30}|\d)?(?:\(\))?[ \t]*\.(?:is_match(?:_at)?|find(?:_at|_iter)?"
            r"|captures(?:_at)?|captures_len|replace(?:n|_all)?|splitn?|matches|shortest_match)[ \t]*\("
            r"|\.captures[ \t]*\([ \t]*&?[a-z]"
        ),
        # #12205: the call, not the type name or `use` line. Constructors and clock reads on the std / chrono / time types,
        # then the methods that only a time or duration value has: elapsed, differences, unit conversion, format and zone.
        "time_date_logic": re.compile(
            r"\b(?:Duration|Instant|SystemTime|TimeDelta|NaiveDate|NaiveDateTime|NaiveTime|DateTime|Utc|Local|FixedOffset"
            r"|OffsetDateTime|PrimitiveDateTime|UtcOffset|Date|Time)(?:::<[^;()\n]{0,60}>)?::[a-z_][a-z0-9_]{0,60}\b"
            r"|\.(?:elapsed|as_secs(?:_f32|_f64)?|as_millis(?:_f32|_f64)?|as_micros|as_nanos|subsec_(?:millis|micros|nanos)"
            r"|num_(?:weeks|days|hours|minutes|seconds|milliseconds|microseconds|nanoseconds)"
            r"|whole_(?:weeks|days|hours|minutes|seconds|milliseconds|microseconds|nanoseconds)|naive_utc|naive_local)[ \t]*\(\)"
            r"|\.(?:(?:checked_|saturating_|signed_)?duration_since|checked_(?:add|sub)_(?:signed|days|months|offset)"
            r"|to_rfc3339(?:_opts)?|to_rfc2822|with_timezone|with_ymd_and_hms|from_utc_datetime|from_local_datetime"
            r"|timestamp_opt|timestamp_millis_opt|and_hms(?:_milli|_micro|_nano)?(?:_opt)?)[ \t]*\("
            r"|\.parse::<[ \t]*(?:chrono::)?(?:DateTime|NaiveDate|NaiveDateTime|NaiveTime)\b"
            r"|\.format[ \t]*\([ \t]*\"[^\"\n]{0,60}%[-_0]?[YmdHMSjbBaAFTRzZ]"
        ),
        # #12170: processes, pipes, Unix, UDP and TCP sockets, IPC channels, QUIC and gRPC, a `libc::` call and a loaded library. `mpsc::channel` links threads
        # of one process and crosses nothing (the #2898 reading in docs/domain_sensor_contracts.md); events counts it.
        "ipc_rpc_bridges": re.compile(
            r"\bUnix(?:Stream::(?:connect|pair)|Listener::bind|Datagram::(?:bind|unbound|pair|connect))[ \t]*\("
            r"|\b(?:UdpSocket::bind|TcpListener::bind|TcpStream::connect(?:_timeout)?)[ \t]*\(|\.send_to[ \t]*\("
            r"|\b(?:Channel::from_(?:static|shared)|Endpoint::from_(?:static|shared))[ \t]*\("
            r"|\bextern[ \t]+(?:\"[^\"\n]{0,20}\"[ \t]*)?\{"  # ruling 2026-12-29: a foreign-function declaration
            r"|\blibc::[a-z]\w{0,60}[ \t]*\(|\blibloading::Library::new[ \t]*\("
            r"|\bunsafe[ \t]*\{[ \t\n]{0,40}(?:libloading::)?Library::new[ \t]*\("
            # A process started, at the call (not the `use` line). clap's builder shares the name: it is told apart by its
            # path or by the argument-parser methods in the same statement.
            r"|(?<!clap::)\bCommand::new[ \t]*\((?![^;]{0,300}?(?:\.(?:about|long_about|version|author|subcommand)\b|\bArg::|\barg!))"
            r"|\bTcpSocket::new_v[46][ \t]*\(|\bUnixSocket::new_\w{1,20}[ \t]*\("
            r"|(?<![.\w])(?<!fn )(?:connect_async|accept_async)(?:_\w{1,30})?[ \t]*\(|\.socket[ \t]*\([ \t]*zmq::"
            # named and anonymous pipes, a child's stdin, local sockets and IPC channels
            r"|\bnamed_pipe::(?:Server|Client)Options::new\b|\.(?:create|open)[ \t]*\([ \t]*r?\"\\{2,4}\.\\{1,2}pipe\\"
            r"|\b(?:os_pipe::pipe|nix::unistd::pipe2?)[ \t]*\(|\.stdin\.(?:take|as_mut)[ \t]*\([ \t]*\)"
            r"|\b(?:LocalSocketStream::connect|LocalSocketListener::bind|IpcSender::connect)[ \t]*\("
            r"|\bipc::channel[ \t]*(?:::<[^;()\n]{0,60}>[ \t]*)?\(|\bIpcOneShotServer(?:::<[^;()\n]{0,60}>)?::new[ \t]*\("
            # QUIC, gRPC channel, generated client and server
            r"|\bEndpoint::(?:client|server)[ \t]*\(|\bChannel::builder[ \t]*\("
            r"|\b[A-Z]\w{0,60}Client::connect[ \t]*\([ \t]*\"(?:https?|grpc)://"
            r"|\b[A-Z]\w{0,60}Client::(?:new|with_interceptor)[ \t]*\([ \t]*channel\b"
            r"|\bServer::builder[ \t]*\([ \t]*\)(?=[^;]{0,300}?\.add_service\b)"
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation primitive -- config writes are ordinary file I/O
        # (io's).
        "system_config_mutation": None,
    },
}
