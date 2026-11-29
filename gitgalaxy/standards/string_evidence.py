"""Which keyword-family rules read string literals, and which never do (the stream default).

Owner decision 2026-11-29: a keyword inside a string literal is not a code-structure hit.
`detector.StructuralExtractor` therefore applies the `outside_literals` scope filter (#4136,
`docs/branch_rule_contract.md`) to every code-stream family rule by default, for the languages in
`STRING_MASKED_LANGS`. This module is the ONE place that says where that default does not apply.

Three layers, strongest first:

1. A language's own `_scope_filters` entry for a rule always wins (an explicit filter, including
   perl's `perl_literals`, replaces the default).
2. `READS_STRINGS_RULES` -- one `(language, rule)` whose count is read FROM a string literal.
3. `READS_STRINGS_FAMILIES` -- a family whose evidence lives in a string in every language.

Every entry carries a one-line reason naming the string evidence; `tests/test_string_mask_default.py`
fails an entry with no reason and an entry naming a family or rule that does not exist.
"""

from __future__ import annotations

# Families whose rules never see a code stream keyword equation: they read the comment surface
# (doc, ownership, spec_exposure), a security string
# (hardcoded_secrets), a unit boundary rather than a count (calls_out, args, func_start,
# class_start, structural_boundaries) or markdown prose (lit_*). Mirrors NON_DECOY_FAMILIES in
# tests/tools/family_decoy_runner.py, which the test pins as a superset of this set. `dead_code`,
# `planned_debt` and `fragile_debt` are NOT here (#9640): they are comment-stream families, but
# `coding_analysis` also runs their rules over the code stream, where a marker inside a string literal
# (`"TODO"`, `#if defined` in an embedded C template) is not a comment. `doc`, `ownership` and
# `spec_exposure` stay exempt until measured (their comment surface also carries python docstrings).
STRING_MASK_EXEMPT_FAMILIES: frozenset[str] = frozenset(
    {
        "doc",
        "ownership",
        "spec_exposure",
        "calls_out",
        "args",
        "func_start",
        "class_start",
        "structural_boundaries",
        "hardcoded_secrets",
        "lit_code_blocks",
        "lit_diagrams",
        "lit_headers",
        "lit_links",
    }
)

# Security-lens keys (`sec_hardcoded_secrets`, `sec_*`): the secret IS the string literal, so the lens
# reads the unmasked stream (the base-schema `hardcoded_secrets` family is exempt above for the same reason).
STRING_MASK_EXEMPT_PREFIXES: tuple[str, ...] = ("sec_",)

# Languages with their OWN verified literal spec in `core/literal_shields.py` (batch 1, 2026-11-29): each one
# passed the bar in `docs/agents/literal-shield-validation.md` (shield traps from the language's own spec,
# >= 99.5% byte agreement with tree-sitter on the pinned corpus, no cascade, blank-nothing mutant, decoy G6a
# flip, one build per file segment). A language is added here only with that evidence.
LITERAL_SHIELD_LANGS: frozenset[str] = frozenset(
    {
        "crystal", "elixir", "erlang", "fsharp", "haskell", "julia", "lua", "matlab", "nim", "ocaml",
        "perl", "powershell", "r", "ruby", "scheme", "shell",
    }
)  # fmt: skip
# Not in the set: tcl (a braced word is code or data and a lexer can not tell which; docs/agents/literal-shield-validation.md)

# The languages whose literal shield is verified for a family-wide default: the brace-sliced
# languages (`_build_brace_safe_stream` knows their string, char, raw and template syntax), python
# (`_build_indentation_safe_stream` is python-shaped) and `LITERAL_SHIELD_LANGS`. Any other language keeps
# its own `_scope_filters` (or none): the python-shaped shield reads a lisp `'x`, a lua `#t`, an Ada
# `'Length` or a shell `#` as a literal, so it cannot be a default there.
_BRACE_AND_PYTHON_LANGS: frozenset[str] = frozenset(
    {
        "python",
        "apex", "c", "cpp", "csharp", "dart", "go", "groovy", "java", "javascript", "kotlin",
        "objective-c", "php", "rust", "scala", "solidity", "swift", "typescript", "zig",
    }
)  # fmt: skip
STRING_MASKED_LANGS: frozenset[str] = _BRACE_AND_PYTHON_LANGS | LITERAL_SHIELD_LANGS

# family -> reason (the string evidence the count needs). Empty on purpose: the filter drops a match
# only when its FIRST non-blank character is inside a literal, so a rule that reads a string
# ARGUMENT (`require('crypto')`, `from 'openai'`, `import "fmt"`, `#include "x.h"`, `open("f")`,
# `@Deprecated("x")`, `d["k"] = v`) starts in code and is kept without an entry. Checked, no entry
# needed: java/c/js/ts/go/python `import`, js/ts `cryptography`, `llm_api`, `llm_orchestrator`,
# `llm_vector_store`, `dl_frameworks`, `hardware_bridge`, `rce_funnel`, python/js `api` routes,
# `dependency_injection` tokens, `telemetry` calls (each starts at its call or keyword).
READS_STRINGS_FAMILIES: dict[str, str] = {}

# (language, rule) -> reason: rules with an arm that BEGINS at a string, char or regex literal, so the
# literal itself is the evidence and the shield would blank the match's first character.
READS_STRINGS_RULES: dict[tuple[str, str], str] = {
    ("go", "decorators"): 'a struct tag is a raw-string literal (`json:"id"`); the match begins at its backtick',
    (
        "groovy",
        "high_risk_execution",
    ): 'the arm `"cmd".execute(` begins at the closing quote of the string being executed',
    ("javascript", "ui_framework"): "the `'use client'` / `'use server'` directive is a string literal",
    ("python", "memory_scraping"): "the `'/proc/' + pid + '/mem'` arm is built from the path string literals",
    (
        "scala",
        "macros",
    ): "a splice `${...}` is written inside an interpolated string and a quote `'{` opens at a quote char",
    (
        "scala",
        "regex_execution",
    ): 'a `"..."\\.r` regex is a string literal followed by `.r`; the match begins at the quote',
    ("typescript", "ui_framework"): "the `'use client'` / `'use server'` directive is a string literal",
    (
        "crystal",
        "high_risk_execution",
    ): "a backtick command literal `cmd` and `%x[...]` ARE the process execution; the match begins at the literal",
    (
        "crystal",
        "ipc_rpc_bridges",
    ): "the `%x{...}` command literal is the process call; the match begins at the literal",
    ("elixir", "regex_execution"): "the `~r/.../` sigil is the regex literal; the match begins at the `~r`",
    (
        "julia",
        "high_risk_execution",
    ): "a backtick command literal `cmd` IS the process execution; the match begins at the backtick",
    (
        "perl",
        "high_risk_execution",
    ): "`qx(...)` and a backtick command literal ARE the process execution; the match begins at the literal",
    (
        "perl",
        "ipc_rpc_bridges",
    ): "`qx(...)` and a backtick command literal are the process call; the match begins at the literal",
    (
        "perl",
        "regex_execution",
    ): "`qr//`, `m//`, `s///`, `tr///` are regex literals; the match begins at the operator word",
    (
        "ruby",
        "high_risk_execution",
    ): "a backtick command literal `cmd` and `%x[...]` ARE the process execution; the match begins at the literal",
    ("ruby", "ipc_rpc_bridges"): "the `%x{...}` command literal is the process call; the match begins at the literal",
    ("ruby", "regex_execution"): "a `%r(...)` regex literal is the evidence; the match begins at the `%r`",
}


def allowlist_problems(
    families: dict[str, str],
    rules: dict[tuple[str, str], str],
    known_families: set[str],
    known_rules: dict[str, set[str]],
) -> list[str]:
    """What is wrong with an allowlist: an entry with no reason, a family that does not exist, a
    (language, rule) that does not exist, or an entry for a language or family the default never reaches."""
    problems: list[str] = []
    for fam, reason in families.items():
        if not reason.strip():
            problems.append(f"family {fam!r} has no reason")
        if fam not in known_families:
            problems.append(f"family {fam!r} is not a signal family")
        if fam in STRING_MASK_EXEMPT_FAMILIES:
            problems.append(f"family {fam!r} is already exempt from the default")
    for (lang, rule), reason in rules.items():
        if not reason.strip():
            problems.append(f"rule {lang}::{rule} has no reason")
        if rule not in known_rules.get(lang, set()):
            problems.append(f"rule {lang}::{rule} does not exist")
        if lang not in STRING_MASKED_LANGS:
            problems.append(f"rule {lang}::{rule}: {lang} is not a string-masked language")
    return problems


def default_scope_filter(lang: str, rule_name: str, family: str) -> str | None:
    """The scope filter a rule gets when its language declares none: `outside_literals`, or None."""
    if lang not in STRING_MASKED_LANGS or family in STRING_MASK_EXEMPT_FAMILIES:
        return None
    if family.startswith(STRING_MASK_EXEMPT_PREFIXES):
        return None
    if family in READS_STRINGS_FAMILIES or (lang, rule_name) in READS_STRINGS_RULES:
        return None
    return "outside_literals"
