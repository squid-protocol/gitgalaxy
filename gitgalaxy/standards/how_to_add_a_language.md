# Adding a New Language (Defining Structural Signatures)

GitGalaxy does not use brittle Abstract Syntax Trees (ASTs) or traditional compiler toolchains. Instead, we map enterprise codebases using a **Structural Signature Analysis Engine**: a polyglot structural analyzer.

Rather than writing a custom AST parser that breaks upon encountering syntax errors or incomplete code, we configure the engine with **Structural Signatures**—high-speed, mathematically bounded, ReDoS-proof regular expressions. This allows GitGalaxy to build a universal, comparative structural taxonomy across entirely different computing eras (from 1980s COBOL to modern Rust).

For the mathematical proofs backing this architecture, review:
* [The blAST Paradigm](../../docs/wiki/01-03-the-blast-paradigm.md)
* [Claim 10: Heuristic vs. AST Parsing](../../docs/wiki/03-10-claim-10-ast-vs-heuristic-parsing.md)
* [Claim 8: Empirical Validation of AST-Free Parsing](../../docs/wiki/03-08-claim-8-empirical-validation-of-ast-free-parsing.md)

To add a new language to the Language Classifier, you will use an LLM to generate the
Structural Signatures dictionary. The generation passes (Step 2's rules dict, Step 4's strict
suite, the rosetta shell) are deliberately **machine-gated** — the strict harness's ReDoS
detonation, `tests/tools/language_addition_audit.py`, `tests/signal_contract_audit.py` and
keyword-rosetta's `verify_language.py` judge the output, not the model — so they do not need
the most expensive model available: a cheaper or different-family model (e.g. `gemini -p` from
the CLI) is fine for the drafts, and for Step 4 a *different model family than the one that
wrote the rules* is actively preferred, since the whole point of that step is an adversarial
pass that doesn't share the generator's blind spots. Reserve the expensive model for the
judgment work no gate covers: signal-ownership adjudication (see the Decision tables below),
engine wiring, and golden-master diff forensics.

---

### Step 1: Initialize the LLM Context
`gitgalaxy/standards/language_standards/` is a package with one file per language (each a
`DEFINITION: dict[str, Any] = {...}` literal, assembled into the `LANGUAGE_DEFINITIONS` registry
by `__init__.py`), not a single monolithic file. Before asking the LLM to generate new language
signatures, upload `gitgalaxy/standards/language_standards/__init__.py` plus one or two
representative per-language files (e.g. `languages/python.py` and `languages/cpp.py`) to the chat
window. Issue this exact command:
> *"Read these files to understand how the GitGalaxy Structural Signature Analysis Engine uses bounded regex to guarantee ReDoS immunity, and how each language's rules dict is registered in `__init__.py`. Pay close attention to how C++ and Python are mapped to prevent Catastrophic Backtracking."*

### Step 2: Inject the Structural Signature Prompt
Copy the **Generation Prompt** below and paste it into the LLM. Replace `[TARGET LANGUAGE]` with the exact language you want to map.

### Step 3: Register the Signatures
1. Create `gitgalaxy/standards/language_standards/languages/<lang>.py` containing
   `DEFINITION: dict[str, Any] = {...}` with the generated dictionary as its value (see any
   existing file in that directory for the exact shape — license header, `import re`, and a
   `from .._shared_patterns import ...` line only if the rules reference one of the shared
   `GLOBAL_*` cross-language constants).
2. In `gitgalaxy/standards/language_standards/__init__.py`, add an
   `from .languages import <lang> as _<lang>` import (isort-sorted alphabetically among the
   others) and a `"<lang>": _<lang>.DEFINITION,` line inside the `LANGUAGE_DEFINITIONS` dict, in
   the same position other entries follow (insertion order is preserved end-to-end, so add new
   languages at the end unless you have a specific reason not to).
3. If the language's key isn't a valid Python identifier (spaces, hyphens, etc. — the only
   existing case is `"objective-c"`, whose module is `languages/objectivec.py`), the file's own
   module name still needs to be identifier-safe even though the dict key itself doesn't; pick a
   concatenated or underscored slug and keep the dict key exactly as the LLM/consumers expect it.

### Step 3.5: Run the registration audit (5 seconds; do this BEFORE any test suite)

A language touches surfaces far from its own file, and each one missed is a CI round-trip:
the lens's `COLLISION_FREQUENCIES` when an extension is contested, the detector's Mode
dispatch/aliases and `_CLASS_START_NAMED_EXTRACTION_LANGS`, `analysis_lens.py`'s
`LANGUAGE_STRICTNESS` row and `ECOSYSTEMS` set, the pinned `POSITIONAL_LANGUAGES` family in
`tests/core_engine/test_unreferenced_by_name_contract_2806.py`, the `docs/language_status/`
index, and the keyword-rosetta control folder. One command enumerates all of it:

    python tests/tools/language_addition_audit.py --lang <lang>

Hard failures there are exactly the red CI runs you would otherwise discover one at a time
(`tests/core_engine/test_language_addition_invariants.py` runs the same checks); warnings are
the per-language judgment surfaces with a pointer to the right skill or doc for each. The
#2511 (db2_sql) landing paid two CI round-trips for surfaces this audit now covers — don't
re-derive the checklist by exploration.

### Decision tables (settle these by lookup, not by re-reasoning)

**Dispatch ⇒ census.** If the language's statements are its extraction units — anything routed
through the `"sql"` alias / Mode E terminator cleaving in `detector.py`'s
`ScopeParsingRegistry` — declare top-level `"invocation_model": "positional"`, full stop. The
units are statement buckets (`CREATE_Statement`, #2792) and no syntax reaches a bucket by its
extracted name; whether the *language* can `CALL` a procedure by name is irrelevant, because
the census runs over units, not database objects. This rule has now been proven twice (sqlite
at #2866; db2_sql at #2511, where the by_name first draft read a too-clean 0-vs-2.50 census on
the rosetta corpus and had to be corrected in a follow-up commit). Declaring it also means
adding the language to the pinned `POSITIONAL_LANGUAGES` literal with a corollary-4
justification comment — the audit's check 3 catches a mismatch either way.

**Cross-rule ownership.** These were each adjudicated against a stated contract at least once
(sqlite/pli/db2_sql); reuse the ruling instead of re-deriving it from the contract docs:

| Construct | Owner(s) | Ruling |
|---|---|---|
| `CLOSE` (cursor/file/handle) | `cleanup` only | #2841 C2 — releasing a resource is cleanup's, never io's |
| `DELETE FROM` / record delete | `cleanup`; in SQL also `state_mutation` | #2843/#2888 — removal below the store; the `state_mutation` dual is SQL's by ruling 2026-12-29 (#12170), with `TRUNCATE` and `SELECT INTO` |
| `TRUNCATE`, `DROP DATABASE\|TABLESPACE\|STOGROUP` | `high_risk_execution` | whole-store destruction family (#2878) |
| `DROP TABLE\|VIEW\|INDEX\|...` | `safety_bypasses` **and** `cleanup` | deliberate dual (sqlite's shape) |
| `CREATE TRIGGER` | `func_start` **and** `events` | deliberate dual |
| `CREATE VIEW` | `class_start`/`func_start` **and** `api` | deliberate dual (per-language which structural key) |
| `GOTO` / `GO TO` | `safety_bypasses` | unstructured jump (pli precedent); NOT `branch` (#2822 excludes unconditional transfers) |
| Unconditional branch/call/return mnemonic (`B`, `BR`, `JMP`, `BAL`, `BALR`, `ret`) | `structural_boundaries` | #2764/#2545 — a call is not a decision; in an assembly-family language the unconditional jump is ALSO not a bypass (it is how every loop and exit is written — Rule 2), so the GO TO row above is the structured-language exception, not the default |
| Storage-layout / dummy section (`DSECT`, a record layout that emits no code) | `class_start` | #2503 — the #2856 record/struct family, even when the issue text asks for `func_start`; document the deviation and pin it with a test (db2_sql's cited-deviation shape) |
| Storage RMW vs register logicals (`OI/NI/XI/OC/NC/XC` vs `NR/OR/XR`/shifts) | `state_mutation` vs `bitwise_ops` | #2503 — one owner per FORM: in-place storage ops are the re-assignment signal (assembly.py's xchg/inc ruling), register logicals are bitwise; a plain store (`ST`/`MVC`) is the language's baseline and belongs to the structural tally |
| `STOP` / `EXIT` / process end | `high_risk_execution` **and** `panics_and_aborts` | the #2878 termination dual |
| `END IF` / `END WHILE` / closers | nobody | #2822 C2 — guard the opener keyword with a lookbehind |
| `SET <special register>` | `globals` (± `high_risk_execution` for auth switches) | environment, not `state_mutation` |
| a directive living on a comment line | `None` for code-stream rules | comment surface never reaches them (Rule 18) — it can still anchor `internal_discriminator`, which reads raw text |

**`None`-set starter kits.** Rule 4 wants explicit `None`s; start from the nearest family and
adjust rather than deciding all ~10 from scratch: SQL dialects (sqlite/db2_sql):
`ui_framework, closures, generics, pointers, inline_asm, ssr_boundaries, dependency_injection,
test_skip, hardcoded_secrets` (+ `macros` if the only directive form is a comment).
Mainframe procedural (pli): `closures, generics, comprehensions, hardcoded_secrets,
dependency_injection, inline_asm, test_skip, regex_execution`.
Assembler (hlasm): `closures, generics, comprehensions, test, test_skip,
dependency_injection, inline_asm, encapsulation, regex_execution, hardcoded_secrets` —
and remember the keyword-rosetta side reviews absences too: each `None` on a gated signal
needs a validated deviation-ledger entry there (`tools/na_check.py --ci` says which).

<br><br>

---

## ⚙️ The Structural Signature Generation Prompt
*Copy everything below this line and feed it directly to the LLM.*

**Prompt:**
You are an expert compiler engineer and static analysis specialist. Please generate a GitGalaxy REGISTRY regex dictionary for **[TARGET LANGUAGE]** using the strict rules defined below. 

This dictionary defines the **Structural Signatures** used by an AST-free parsing engine to create a system of consistent 1:1 cross-language comparisons. The engine calculates structural surface vectors across implicit and explicit language behaviors. The engine uses `re.M` (Multiline) to scan 50,000+ line enterprise files at extreme velocity.

### 🚨 CRITICAL ENGINE RULES
1. **Semantic Intent Over Keyword Matching (Implicit vs. Explicit):** Do not just hunt for explicit keywords; capture the practical reality of the language. If defining `api` (Public Surface Area), determine if the language is implicitly public (e.g., Python, Fortran). If so, the regex must capture standard function/subroutine definitions, not just the rare use of an explicit public or export tag.
2. **Idiomatic Paradigm Alignment:** Do not penalize a language for operating within its standard paradigm. Example: Standard C-style pointer casting is standard operating procedure, not a structural fracture. It must be routed to `explicit_casts` (Resource Management). A cast that *reinterprets* memory (`(char*)obj` between unrelated types, `reinterpret_cast`, `transmute`) is also a `safety_bypasses` site (owner rulings 2026-12-27 and 2026-12-28, #12170): every reinterpretation is a site of both, whatever its spelling.
3. **Annotation & Execution Isolation:** When assessing Technical Debt or High-Risk Execution, isolate human commentary from execution flow. Example: `TODO` and `FIXME` are planned debt. They must NEVER be placed in execution-blocking keys like `high_risk_execution`, otherwise a file with high developer documentation will be falsely penalized as a volatile execution risk.
4. **Strict Feature Parity (Use `None`):** If a structural dimension does not exist natively in the target language (e.g., pointers in JavaScript, decorators in C), you MUST explicitly set its key to `None`. Do not force a fit.
5. **Absolute ReDoS Immunity (No Catastrophic Backtracking):** Bound all wildcards. Never use `.*` inside brackets. Always use negation (e.g., `<[^>]*>`). In `re.M` mode, `\s` matches newlines (`\n`). 
    * ❌ NEVER use `^\s*`. ✅ ALWAYS use `^[ \t]*`.
    * ❌ NEVER use `\s*$`. ✅ ALWAYS use `[ \t]*$`.
    * ❌ NEVER use `\s*=`. ✅ ALWAYS use `[ \t]*=`.
    * ❌ NEVER nest unbounded quantifiers like `(?:[ \t]*\*+)*` or `(?:(?:public|private)\s+)*`. ✅ ALWAYS use strict numeric clamps like `(?:[ \t*&]+){0,10}` or `(?:(?:public|static)[ \t]+){0,3}`.
6. **The Metric Inflation Anti-Pattern:** Do NOT put access modifiers (e.g., public, private, static) in the `structural_boundaries` array. This artificially inflates structural complexity metrics.
7. **Strict Execution Anchoring:** `func_start` must ONLY match executable logic blocks (methods/functions/constructors). Do NOT match interfaces, types, or classes here.
8. **Resource Management & Synchronization:** Pay special attention to Phase 5. Ensure that asynchronous execution (`concurrency`) and synchronization (`sync_locks`) are cleanly separated into their specific regex keys so the engine can balance them accurately.
9. **Word-Boundary Correctness for Mixed Alternations:** `\b` only fires at a transition between a word character (`\w`) and a non-word character (or string edge) — it does NOT fire next to a symbolic character unless a word character sits on the other side. Never wrap a single `\b(...)\b` group around alternatives that don't all share the same edge shape. If even one alternative starts or ends with a non-word character (`-`, `.`, `@`, `$`, `(`, `[`, `!`, `?`, `~`, `+`, `:`, `=`), pull it out of the group and drop the `\b` on that side — the symbol is already self-delimiting.
    * ❌ `\b(Import-Module|-Parallel)\b` — `-Parallel` can never satisfy the leading `\b`; real code always precedes it with whitespace (a non-word character), so the alternative silently never matches.
    * ✅ `\bImport-Module\b|-Parallel\b`
    * This was, by a wide margin, the single most common defect found across every language audited so far — it produces zero errors or warnings, the signature just quietly never matches its most common real-world form.
    * **Whitespace itself is non-word too — this trap isn't limited to punctuation.** An alternative ending in `\s+`/`\s*` (not a symbol) has exactly the same problem: `\bCALL\s+\b` inside a shared group can only fire if a word character *immediately* follows all the consumed whitespace, which fails the moment the real form is `CALL 'SUBPROGRAM'` (a quote right after the space). Found independently in COBOL (`CALL\s+`) and elsewhere — treat any alternative ending in a `\s`-quantifier the same as one ending in a literal symbol.
    * **A "broken" alternative can still silently work if a sibling alternative shadows it — always verify with a real `.search()` call, not by reading the regex shape.** If a group also contains a *shorter, unqualified* alternative that's a prefix of the broken one (e.g. bare `yield` next to broken `yield\s*\*`), the shorter one may satisfy the match first on every realistic input, masking the defect entirely. Confirmed repeatedly (YAML's `TODO`/`@todo`, Tcl's `::`-suffixed namespaces, Rust's `yield`/`yield\s*\*`) — don't flag *or* clear a boundary finding based on the pattern's shape alone; check what `.search()` actually returns on the realistic text.
10. **Zero-Argument / Symbol-First-Argument Call Forms:** When anchoring a function/method call by name with a trailing `\b` (e.g. `\bapp\(\b`-style reasoning), remember real calls are frequently written with zero arguments or a quoted/numeric first argument — never assume a word character follows the opening paren.
    * ❌ A trailing `\b` placed right after a literal `(` — matches `app(x)` but not `app()` or `app("foo")`, which are usually the *more* common call shapes.
    * ✅ Drop the trailing `\b` when an alternative already ends on `(` — the paren is self-delimiting, same principle as Rule 9.
11. **Nested-Delimiter Coverage:** A negated character class like `[^\]]+` cannot represent even one level of legitimate nesting (e.g. a generic return type like `Dictionary[string,int]`, or `List<Map<K,V>>`). If the language has any construct where the same delimiter can nest one level deep (generics, indexers, attribute lists), use a bounded one-level-nesting form instead of a flat negated class.
    * ❌ `\[[^\]]+\]` — breaks on `[List[int]]` (matches only up to the first `]`, then fails).
    * ✅ `\[(?:[^\[\]]|\[[^\[\]]*\])+\]` — handles one level of nesting and stays linear (the two alternatives never match overlapping text, so it can't trigger the catastrophic backtracking Rule 5 warns against).
12. **Comment-Style Completeness for `dead_code`:** If a language's lexical family supports more than one comment style (e.g. a `standard_block` language with both `//` and `/* */`), the `dead_code` keyword check must be wired to ALL of them, not just one — do not assume the style you happen to write the regex against first is the dominant one.
    * ❌ `(?:/\*)\s*(?:function|class|...)\b` — only fires inside block comments, silently missing every `// function foo() {}` line-comment case even though `//` is usually the far more common style.
    * ✅ `(?://|/\*)\s*(?:function|class|...)\b`
    * The same completeness check applies to `doc`/`ownership` if they're anchored to a specific comment marker (e.g. m4's `dnl` vs. its equally-real `#` default comment) — don't assume the family's shared delimiter table and the rule's own hand-written anchor agree just because they're both "correct" in isolation.
13. **Multiline Flag Completeness for `^`-Anchored Rules:** Any rule using `^` (start-of-line anchor) MUST include `re.M` in its compile flags. Without it, `^` anchors to the true start of the *string*, not the start of each line — the rule can then only ever fire if the anchored keyword happens to be the literal first characters of the entire file, almost never true for a real multi-line source file.
    * ❌ `re.compile(r"^(?:EXPOSE|VOLUME|ENTRYPOINT)\b")` with no `re.M` — can only match if one of these keywords is the first thing in the file; a real Dockerfile always starts with `FROM`, so this silently never fires.
    * ✅ `re.compile(r"^(?:EXPOSE|VOLUME|ENTRYPOINT)\b", re.M)`
    * Exactly as invisible as Rule 9's defect: the pattern compiles fine and the anchor "looks" correct, it just structurally can't match real multi-line code. Always check the flags, not just the pattern text.
14. **Adjacent Quantifiers With Overlapping Character Classes (a ReDoS shape distinct from Rule 11):** Two quantified pieces placed back-to-back, where the first's character class is a superset of or overlaps the second's, let the engine try exponentially many ways to split the matched text between them before failing on a payload with no valid closing token. This is NOT about bracket/delimiter nesting (see Rule 11) — it happens with any adjacent quantifiers, including a plain `\s+ ... \s+` sandwiching an unbounded middle piece.
    * ❌ `\d+[^\]]*` — `[^\]]*` also matches digits, so on a long run of digits with no closing `]`, the engine repartitions the run between the two quantifiers exponentially. Confirmed independently broken this exact way in 7+ languages in this codebase's own audit history (embedded_python, css, tcl, matlab, scheme, typescript, rust) — bound both: `\d{1,10}[^\]]{0,300}`.
    * ❌ `\s+.*\s+FROM` — `.` matches whitespace too, so a long space-only run with no `FROM` ever appearing lets the engine partition it between `\s+`, `.*`, and the second `\s+` in exponentially many ways. Confirmed **9+ real seconds at just n=2000** in one case — far faster to blow up than the typical nested-delimiter shape, which usually only shows real cost around n=16000-32000. Replace the unbounded middle piece with the actual expected token shape (e.g. a real identifier character class) — this is usually both more correct AND removes the ambiguity entirely.
    * When testing for this shape, start the scaling sweep at a SMALL n (e.g. 2000) rather than assuming n=32000 is where a real hang would first appear.
15. **A Documented Exclusion Must Actually Exclude:** If a rule's own comment claims to exclude a specific case (e.g. "only public methods, not private"), verify the regex uses a negative lookahead/lookbehind to actually enforce it — not an *optional* positive group that, when it fails to match the excluded text, simply backs off and matches the unqualified base case anyway.
    * ❌ `methods\b(?:[ \t]*\(Access[ \t]*=[ \t]*public[ \t]*\))?` intended to flag only public methods blocks — the qualifying group is optional, so `methods (Access = private)` still matches via the bare `methods` alone; the "exclusion" never actually gates anything.
    * ✅ `methods\b(?![ \t]*\([^)]*\bAccess[ \t]*=[ \t]*(?:private|protected)\b)` — a negative lookahead that genuinely blocks the match when the excluded condition is present.
    * This defect is invisible to a casual read of the regex — it *looks* like it discriminates on the qualifier — and only surfaces when you specifically test the case the comment claims to exclude.
16. **Identifier Capture Classes Must Match the Language's Real Grammar:** A capture class like `[a-zA-Z0-9_!?-]+` for a function/type name assumes a narrow, C-like identifier grammar. Many languages (Lisp-family especially, but any language with idiomatic naming conventions using extra punctuation) allow far more characters in identifiers than that. Because the capture typically feeds a required trailing lookahead, a truncated capture doesn't just capture less — it can break the lookahead entirely, turning a partial-match bug into a complete non-match for the whole rule.
    * ❌ `[a-zA-Z0-9_!?-]+` for Scheme identifiers — excludes `> < = * + / . ~ $ % ^ &`, so idiomatic names like `list->vector`, `1+`, and SRFI-9's `<TypeName>` record-naming convention never matched AT ALL, because the truncated capture broke the trailing lookahead requiring whitespace/`)` right after.
    * ✅ Check the language's actual identifier grammar (e.g. R7RS's special-initial/special-subsequent character sets) before picking the capture class, and verify against real idiomatic names from that language's own standard library — not just simple ASCII test names.
17. **When the Discriminator Is the Enclosing Form, Don't Fake It With a Column Anchor:** A flat regex sees one line; if the same line means different things depending on what it is nested in, no anchor fixes that — it only trades one error for another. Declare a structural scope filter on the rule instead: add `"_scope_filters": {"<rule>": "<filter_name>"}` to the language's `rules` and implement (or reuse) the named filter in `detector.py`'s `_apply_scope_filter`. The filter runs after the regex over the same segment and only ever removes matches, so counts, spatial maps and threat locations stay consistent, and an unknown filter name is ignored (never zeroes a metric).
    * ❌ Scheme `globals`: `(define y 5)` is a local binding inside `(define (f x) ...)` and a real global inside a file-wrapping `(let () ...)`, at identical indentation. The `^(?![ \t])` column-0 anchor (#2651) deleted 67 false positives AND 32 real globals on the language-crucible corpus (#2674).
    * ✅ `"_scope_filters": {"globals": "lisp_body_position"}` — the `lisp_body_position` filter walks the paren structure and keeps only defines whose nearest classifying enclosing form is module scope. Measure any such filter against real files with a hand-checkable oracle before shipping it; the rosetta corpus plants at top level and cannot see this class of defect.
    * ✅ `"_scope_filters": {"args": "yaml_parameter_block"}` (#2753) — the same shape in the *widening* direction: yaml's `args` used to anchor on a `with:` header and count the whole block as one argument. A YAML key line is a parameter or an ordinary config key purely by what it is nested under, so the rule now matches every indented mapping key and the filter keeps the ones whose immediate parent is a `with:`/`inputs:`/`args:` header. Deliberately matching a superset is only safe *with* the filter — check every other consumer of the rule before you do it (`_calculate_block_metrics`' per-function args count had to be re-pointed at the already-filtered spatial map, or every `- run:` step would have "declared" one argument off its own key).
    * ✅ `"_scope_filters": {"args": "abap_declaration_statement"}` (#2824) — the enclosing form is the *statement*: ABAP passes actuals with the same six binding keywords its declarations use, and the owner (`METHODS ...` vs `CALL FUNCTION ...`) can start an unbounded distance before the clause, which no regex anchor can reach (`re` has no variable-width lookbehind). The filter tokenizes statements (periods outside literals) and keeps clauses owned by `METHODS`/`CLASS-METHODS`/`FORM`/`FUNCTION`/`MODULE`. Write the skip/tokenize helpers as plain code, not a regex skip loop — the first draft's `(?:[ \t\r\n]+|...)*` was the classic nested-quantifier ReDoS shape and the strict suite's detonation caught it.
    * Perf, not semantics: a rule whose pattern provably never spans a newline may additionally opt into `"_line_gates": ("<rule>", ...)` (#3072) — the detector then sweeps only the lines containing one of the pattern's required literals (c/cpp/go/ada/yacc/typescript/javascript/python/csharp/groovy `state_mutation` are the shipped examples, the last five after narrowing their `\s*\(` call arms to `[ \t]*\(` with zero match movement (#3171; csharp and groovy in slice 4 (best of three runs, corpus gated/ungated 42/60 ms and 17/28 ms, dense loss 29% and 26%); the same narrowing is also zero-movement for kotlin, swift, scala and dart, but none ships: kotlin wins corpus by 20% of 1.3 ms (noise), swift and scala lose on corpus (1.11x, 1.63x), dart wins corpus by 33% but its dense loss sits at 34-36% against the 35% bar; php and ruby are refused by an operand `\s*` before the assignment operator, not the call arm, so they need a different audit); java (46% dense loss) and rust (65% dense loss, sparse input also loses; narrowing its arms is zero-movement on the crucible but not worth shipping) failed the 35% bar and stay ungated; #3171 slice 3 benched haskell, lua, m4, makefile, scheme, tcl and zig with `line_gate_bench.py` and none passes, so they stay ungated: haskell, m4, makefile, scheme and tcl lose on corpus (gated/ungated time 2.1/1.0 ms, 3.6/2.8, 0.0/0.0 on four hits, 21.1/16.3, 7.6/5.3); lua wins corpus by only 6% and zig by 2% but both fail the dense bar (+44% and +48% against the 35% limit)). #3171 slice 4 narrowed the single `\s*\(` call arm to `[ \t]*\(` in kotlin and swift (zero match movement on the crucible, gate builds) and benched them: kotlin wins corpus (-22%) but loses dense by 37-41% over repeated runs, swift loses corpus (+18%) and dense (+67%), so both stay ungated and unnarrowed. Eligibility is re-derived from the pattern by `rule_prefilter.build_line_gate` at cache build, so the declaration can never change counts: if a later edit to the rule breaks line-locality the gate is refused and the rule silently runs whole-segment (the registry property test in `tests/core_engine/test_line_gates.py` makes that regression loud). Only declare it for rules that measurably dominate the pass — the line scan has real overhead and *loses* on cheap patterns.

18. **The Stream Contract (what text a rule sees):** every rule runs over the file's *code stream* — the text left after `prism.py` removes the comment surface for the language's `lexical_family`. **A string literal is masked for every code-stream rule in the string-masked languages** (python, the brace-sliced languages and the 38 languages with their own shield in `gitgalaxy/core/literal_shields.py`; owner decision 2026-11-29, reversing gitgalaxy#2535's "never masked"): the `outside_literals` scope filter (rule 17's mechanism; #4136) is applied BY DEFAULT to every code-stream family rule there, dropping a match whose first non-blank character is inside a string, char, template or regex literal or a comment in the index-aligned literal shield (built once per file and shared by the rules); a match that only starts in code and runs on into a string argument (`open("f")`, `#include "x.h"`) still counts, and a rule whose evidence IS the literal goes on the `READS_STRINGS_*` allowlist in `gitgalaxy/standards/string_evidence.py` with a one-line reason. A language outside that set (ruby, shell, lua, cobol, ...) still counts a keyword inside a string for every rule, and a rule there that must not has to exclude it itself -- in its pattern, or by declaring `outside_literals` in its own `_scope_filters` (an explicit entry always wins over the default). The recorded count is the raw hit count for every signal (gitgalaxy#2813): the proximity adjustments in `core/spatial_correlation.py` (the ×3 cascading flux on `state_mutation`, the silencer dampener on `high_risk_execution`; see `core/README.md`'s proximity table) are tallied in `mitigation_telemetry` and applied only in the score layer's weighted view, never in a count. The full statement, and the one-sentence **count contract** every rule below must satisfy, live in `gitgalaxy/standards/signal_contracts.py` (rendered at `docs/signal_contracts.md`); the comment line above each key in the schema below is that sentence in prompt form, and `tests/signal_contract_audit.py` fails a PR where the two disagree.

19. **If the Language Cannot Invoke by Name, Say So Instead of Guessing:** `unreferenced_by_name` is a census of extracted callable units whose name occurs nowhere else in the file. It is a *name-reference* test and cannot be anything else from one file's text, so it is only meaningful where writing the name is how the language reaches the unit. Where it is not — JCL's job steps, a Dockerfile's instructions, a SQL script's statements, a workflow's steps and an HTML document's script/style elements all execute in the order they are written, and no syntax in any of them reaches an extracted unit by its extracted name (gitgalaxy#2866; the near-misses are the point: a named build stage is `class_start`'s unit, yaml's `needs:` reaches a job, `steps.<id>` reads outputs without causing a run) — declare `"invocation_model": "positional"` at the TOP LEVEL of the language definition (beside `lexical_family`, NOT inside `rules` -- `language_lens.py` compiles every string value inside `rules` into a regex, so the declaration would arrive as `re.compile("positional")` and read as "not positional") and the census is not computed at all: the count is absent, not maximal. Every other language keeps the default (`by_name`) and needs no declaration — including languages whose only named units live in a corner of the syntax: css is censused over its `@keyframes` custom-idents because `animation-name` reaches one by name.
    * ⚠️ Declare it only when the language has **no** invoke-by-name form for the units its own `func_start` extracts. "The corpus never calls them" is not the same claim: four of the five languages gitgalaxy#2806 first proposed for this family (abap `PERFORM`, m4 bare expansion, a make prerequisite, an Objective-C selector) do name their callees, and their 100%-unreferenced reading was a corpus plant gap that the plant fixed with no engine change. The full statement is `docs/unreferenced_by_name_contract.md`.
    * ⚠️ **If your language's names are not `\w`-only ASCII-cased, say so.** The census asks whether the name OCCURS outside its own unit, and "occurs" has to mean what the language means. Two optional TOP-LEVEL keys (beside `lexical_family`, never inside `rules`) carry that: `"identifier_case": "insensitive"` when the language resolves names regardless of case (COBOL's `perform a-para` reaches `A-PARA`), and `"identifier_extra_chars"` for name characters beyond `\w` (COBOL's `-`, without which `B-PARA-EXIT` counts as a mention of `B-PARA` and clears its flag). Both default to the case-sensitive `\w`-only reading, so declaring nothing leaves the language exactly as it was; declaring one MOVES that language's census and needs corpus evidence in the PR (gitgalaxy#3198, `docs/unreferenced_by_name_contract.md` corollary 7).
    * ⚠️ **The opposite mistake is a census that reads too CLEAN.** If the language writes a function's name in a *declaration* outside the function's own span -- an export statement, a module header's export list -- that occurrence clears the flag and the unit reads as referenced with nothing calling it (haskell and scheme both read 0.25 per corpus file against a 2.50 median, gitgalaxy#2823). Declare the form so the engine can discount it: `_visibility_export` inside `rules` when the construct names exactly ONE function per match (`export -f foo`, `namespace export foo`), and `_visibility_export_list` when one construct names many at once (`module A (a, b, c) where`, `(export a b c)`) -- there, each capture group is a REGION and the engine discounts every name token in it. Declare one key or the other, never both.

### THE LEXICAL PARSING FAMILIES
You must assign the language to one of these 5 lexical parsing families based on how it handles comments and non-executable text:
* `standard_block`: The language uses both line and block delimiters, but blocks CANNOT be nested. Examples: C, C++, Java, JavaScript, PHP, SQL, Go, Ruby, Lua.
* `recursive_block`: The language allows block comments to be safely nested inside one another. Examples: Rust, Swift, Dart, Scala.
* `line_exclusive`: The language possesses no native multi-line block syntax. The engine ignores closing tags. Examples: Python, Shell, Makefile, Assembly.
* `block_exclusive`: The language possesses no native single-line comment syntax. All text must be enclosed. Examples: HTML, XML.
* `positional_anchored`: The engine must verify the token's physical column placement. Examples: Legacy COBOL, Legacy Fortran, ABAP.

### OUTPUT SCHEMA & DEFINITIONS
Generate a valid Python dictionary matching this exact structure. 

> Each `# key: sentence` comment below is that signal's **contract** — what one hit is, stated
> once for every language — in the form this prompt needs. The source of truth is
> `gitgalaxy/standards/signal_contracts.py` (kind, unit, status, contract doc per signal);
> `tests/signal_contract_audit.py --ci` fails when a comment here stops containing its contract
> sentence, and `docs/signal_contracts.md` is the rendered table. A signal marked *stated* there
> has been audited across the corpus languages and has a `docs/<signal>_rule_contract.md`;
> a *draft* has only this comment. Taking one from draft to stated: the `rule-contract-audit` skill.

```python
"[TARGET LANGUAGE]": {
    "_meta": {
        "target_version": "Include the modern compiler/standard version",
        "last_updated": "YYYY-MM-DD",
        "blueprint_version": "v6.3",
        "status": "production"
    },
    "extensions": [], # e.g. [".js", ".jsx"]
    "exact_matches": [], # e.g. ["Makefile"]
    "discriminators": [], # Ecosystem Indicators / Disambiguation Anchors (e.g. "package.json")
    "shebangs": [], 
    "lexical_family": "", # See Lexical Parsing Families list above
    # NOTE: comment/code separation is NOT configured per-language. It's driven
    # entirely by `lexical_family` above, dispatched against the shared,
    # family-level delimiter table in gitgalaxy_config.py's
    # LEXICAL_FAMILY_HEURISTICS. An earlier version of this schema had
    # per-language "_line_anchor"/"_inline_comment"/"_block_start"/"_block_end"
    # rule keys; they were removed because nothing ever read them (confirmed
    # via `grep -rn` across the whole package) -- prism.py's real comment
    # stripper has always used the family table, not these. Do not re-add them.
    "rules": {
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # calls_out: One entry is one distinct callable unit, by name, that the function's own body invokes -- a call, a constructor or conversion, a macro, or a verb-form invocation (CALL, PERFORM, EXEC PGM=, a command word) -- other than the function itself. Keywords are never calls; built-ins are (the resolver labels them external). A name passed as a value, a metadata annotation, a nested declaration and a goto are not calls. Bare name only (the qualifier is a separate datum); deduplicated; no self-recursion; runs after the literal shield. Languages with no by-name invocation form use CALLS_OUT_UNSUPPORTED. Full contract, decisions and the 65-language audit: docs/calls_out_rule_contract.md (#3327).
        "calls_out": re.compile(r""), 
        # branch: A keyword or operator that opens a runtime choice between control-flow paths: the choosing construct or one of its alternative arms. Includes: if, else/elif arms, switch/match and their case/when/default arms, loop openers, ternary. Boolean operators (&&, ||, and, or) are `short_circuit`'s, not branch's. EXCLUDES: handler keywords (try, catch, rescue, except, finally, ensure, trap — they are safety's; the decision was made by the throw), the continuation and closing words of a construct already counted (then, fi, esac, done, of, END, end if), and unconditional transfers (goto — like return, structural_boundaries' unless another rule owns it). Full contract, corollaries and the 46-language audit: docs/branch_rule_contract.md (#2822).
        "branch": re.compile(r""), 
        # short_circuit: A boolean operator whose right operand is evaluated only when the left does not already decide the result: `&&`/`||`, `and`/`or`, `and then`/`or else`, and the shell's `&&`/`||` chaining. Never negation (`not`, `-not`) and never bitwise `&`/`|`. Mirror branch's literal-shielding scope filter.
        "short_circuit": re.compile(r""),
        # args: THE PARAMETERS A CALLABLE DECLARES. Includes: the parameter blocks of functions, methods, constructors and lambdas; must safely step over type hints. Anchor the parameter list to the declaration it belongs to -- a declaration keyword (`def`/`fn`/`proc`), a mandatory return type, a terminator lookahead on what FOLLOWS the list (`(?=\{)`, `(?=:|\{)`), or a typed parameter list -- because `(...)` is equally a call, a cast and a grouped expression. EXCLUDES call sites: a call consumes a parameter surface, it does not declare one, and unlike `func_start` there is no `_slice_by_braces` downstream to drop the ones without a body. Where the language has no formal parameter list, match the construct that stands in for a declared parameter and record it in the fallback table. Full contract, corollaries and the 46-language audit: docs/args_rule_contract.md (#2773).
        "args": re.compile(r""), 
        # structural_boundaries: A vocabulary token of straight-line execution or structural delimiting -- a return, a declaration or import keyword, a type keyword, an instruction mnemonic in a language with no other structure -- counted as a length-like tally with no structural referent. Includes: var, return, class, import. EXCLUDES: access modifiers (public, private -- encapsulation/api) and immutability keywords (const, final -- immutability_locks). A tally is never a denominator (count contract corollary 5); `control_flow_ratio` divides by it today, which is #2770's Phase 4 question, not this row's. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "structural_boundaries": re.compile(r""), 
        # func_start: THE SYNTAX THAT OPENS AN EXECUTABLE BLOCK OF LOGIC UNDER ITS OWN NAME -- a function, method, procedure or subroutine declaration anchored to its naming syntax, or, where the language has no named-callable form, the instruction that begins an executable step (dockerfile RUN/CMD/ENTRYPOINT/HEALTHCHECK, a makefile recipe, a yaml run:/script: step). A call site or reference to a callable is not a declaration. EXCLUDES type declarations (classes, interfaces, records -- those are class_start). A language with no executable-block morphology records the stated absence (None, markdown). Full contract, corollaries and the 46-language audit: docs/func_start_rule_contract.md (#2856).
        "func_start": re.compile(r""), 
        # class_start: THE DECLARATION OF A NAMED TYPE -- a class, struct, record, interface, enum or object -- OR THE FILE'S COMPILATION-UNIT CONTAINER WHERE THAT CONTAINER IS THE LANGUAGE'S ONLY NAMED-ENTITY DECLARATION (cobol PROGRAM-ID, jcl JOB card, a dockerfile FROM stage). A container the file cannot exist without reads against the corpus's zero median by morphology, not by defect -- banding that constant is the declaration-requirement stratum question (#2796), a scoring-layer answer, not this rule's. A token that is genuinely two constructs at once is a deliberate dual, not a miscount (dockerfile FROM is class_start+import, kotlin `object` is class_start+globals). A language with no type-declaration morphology records the stated absence (None + ledger entry: agc_assembly, m4, makefile, markdown, shell). Full contract, corollaries and the 46-language audit: docs/class_start_rule_contract.md (#2856).
        "class_start": re.compile(r""), 

        # --- PHASE 2: SAFETY & EXECUTION RISK ---
        # safety: A site that handles or forestalls a runtime failure at the value level -- a guarded region's opener or its typed handler, a runtime assertion or validation call, a fallback or handled-absence form, an installed failure handler or watchdog, or a hardening instruction -- in a form an ordinary identifier, type annotation or constructor cannot match. Includes: try/typed catch, assert/require/precondition, fromMaybe/unwrap_or fallbacks, trap/watchdogs, endbr64. EXCLUDES: type annotations and constructors (Maybe, Option, sealed), blanket handlers (bare except -- safety_bypasses'), release combinators (finally -- cleanup's), raising (throw/error), block closers (END-IF), frame mechanics, immutability (#2772's axis).
        "safety": re.compile(r""), 
        # safety_bypasses: A site that opts out of a safety check the language or its tooling would otherwise enforce -- a forced unwrap or unchecked cast, an escape-hatch type, a raw-memory reinterpretation, a swallowed error, or a lint or type-checker suppression -- in the construct's own syntax. Includes: Force unwrapping (!), any, raw memory casting, linter bypasses (@ts-ignore).
        "safety_bypasses": re.compile(r""), 
        # high_risk_execution: A SITE THAT HANDS CONTROL OUT OF THE PROGRAM'S OWN SEMANTICS -- it ends or halts the process, runs text or another program as code, loads or rewrites executable code at run time, destroys a whole store the program does not own, or steps outside the runtime's protections -- in the primitive's own invocation or statement form. Five families, one owner each: termination and traps (exit, abort, STOP RUN, hlt, panic), running text or another program (eval, exec, system, popen, Invoke-Expression, PGM=IKJEFT01), loading or rewriting code (ALTER, srcdoc, innerHTML =, load_extension), whole-store destruction (rm -rf /, mkfs, DROP DATABASE, TRUNCATE, selfdestruct), protection escape (sudo, chmod 777, Unsafe, machine.reset). Where an ordinary identifier can carry the name, anchor the invocation form (call parens, statement position, opcode field); a bound alias, a type or property reference, or a landing point (setjmp) is not a site. EXCLUDES a jump inside the unit (goto -- nobody's signal), deletion below the store (one file/record/table -> cleanup, #2843), debug or dialog output (trace, alert, answer -> debug_prints), memory primitives, workspace resets (clear all -> cleanup), TODO/HACK (planned_debt), print (debug_prints). Full contract, corollaries and the 46-language audit: docs/high_risk_execution_rule_contract.md (#2878).
        "high_risk_execution": re.compile(r""), 
        # io: AN OPERATION THAT MOVES DATA BETWEEN THE PROGRAM AND A SYSTEM OUTSIDE ITS OWN RUNTIME -- a file, stream, socket, device, terminal, or external data store -- in a form an ordinary identifier cannot match. A token may fire bare only when it names the language's I/O facility itself with no measured collision (python `open`, `fetch`, `URLSession`); an everyday word fires only anchored to its operative form (call parens, command position, statement keyword, DD allocation). One io statement is one hit, a job-local temporary crosses no boundary, and where the program executes inside the data store, DML is computation, not io. EXCLUDES tokens another rule owns for the same construct: dependency inclusion (`source`, `.read`, ATTACH -> import), releasing a resource (`close`/`fclose` -> cleanup), command execution (-> high_risk_execution), and logging/printing. A closed runtime records the stated absence instead (`None` + intended-morphology ledger entry, solidity). Full contract, corollaries and the 46-language audit: docs/io_rule_contract.md (#2841). Owner ruling 2026-12-11: a close is cleanup's, never io.
        "io": re.compile(r""), 
        # api: A DECLARATION THAT MAKES A NAMED FUNCTION OR TYPE VISIBLE OUTSIDE THIS FILE. Anchor an explicit visibility marker (export, public) to the declaration it modifies -- never `\bpublic\b` on its own, which counts the word, not the surface. Where the language is public-by-default, match the declaration itself; where it has no per-function visibility concept, match the file-level declaration that exposes the file and record it in the fallback table. EXCLUDES call sites, imports, and references to an exported name. Full contract, corollaries and the 46-language audit: docs/api_rule_contract.md (#2730).
        "api": re.compile(r""), 
        # state_mutation: A STATEMENT THAT WRITES A NEW VALUE INTO STATE THAT ALREADY EXISTS -- a re-assignment (plain, compound or `++`), an in-place update of a container or structure, or a write through a mutable cell or reference. A declaration is not a write, even with an initializer (`let mut x = 5`, `var x = 5`, `int x = 5;`, go `x := 5`): anchor the assignment to a statement start with a bare lvalue so a type or `let`/`var` in front breaks the match; where the language has no declaration syntax (shell, php, tcl...) the assignment statement is the write and counts. A type or modifier naming mutable state (`IORef Int`, `AtomicInteger x;`, `volatile`, `mutable`, `MutableList`) is not a write, a read/bind/cast (`this.x` as an rvalue, haskell `<-`, `std::move`, perl `my $self = shift`) is not a write, and one statement is one hit (`UPDATE t SET ...` = 1; `s = append(s, x)` = 1). EXCLUDES tokens another rule owns for the same construct: dockerfile `ENV` (globals), matlab `clear` / m4 `popdef` / apex `.clear(` (cleanup). Full contract, corollaries and the 46-language audit: docs/state_mutation_rule_contract.md (#2765).
        "state_mutation": re.compile(r""), 
        # dead_code (Commented-Out Code): A comment that holds code the program no longer runs -- a keyword-led line or a statement in the language's own syntax inside a comment, as opposed to prose or documentation -- read from the comment surface. Includes: // if (x), /* var y */.
        "dead_code": re.compile(r""), 
        # doc: A comment block in the language's structured documentation form -- the form a documentation tool or IDE parses, such as a doc comment, a docstring or a tagged block -- read from the comment surface. Includes: JSDoc, Docstrings.
        "doc": re.compile(r""), 
        # test: A SITE THAT ENGAGES A TESTING FRAMEWORK: A TEST-CASE OR FIXTURE DECLARATION, A FRAMEWORK ASSERTION OR EXPECTATION, OR THE FRAMEWORK NAMED AS SUCH. The language's own runtime guard (C `assert(`, python's `assert` statement, Lua `assert(`) is safety's hit, never test's; a framework's assertion form (CU_ASSERT, ASSERT_*/EXPECT_*, assertEquals, luassert's `assert.<chain>`) is test's. One statement is one hit -- a module qualifier is not a separate hit from the call it qualifies (`Test::More::ok(` = 1). An everyday word (test, it, ok, group, mock...) fires only anchored to its framework form (call parens with a description string, declaration position, annotation `@Test`/`#[Test]`/`[Test]`, block label) with hyphen guards where `-` is a word boundary; an unambiguous framework name (pytest, unittest, PHPUnit, Test::More, busted) may fire bare and counts wherever it appears. A language with no per-case idiom a framework executes records the stated absence instead (`None` + ledger entry, yacc). Full contract, corollaries and the 46-language audit: docs/test_rule_contract.md (#2852).
        "test": re.compile(r""), 

        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: A site that starts, schedules, awaits or hands off work to run concurrently with its caller -- an async or await keyword, a task, thread, goroutine or promise constructor, an executor or timer submission -- in its own keyword or call form. Includes: async, await, Promise, Thread. Owner rulings 2026-12-11: an untimed wait on other work (wg.Wait(), join, await) is concurrency; a timer call (setTimeout, setInterval) is concurrency AND thread_sleeps; a debounce/throttle wrapper line is neither.
        "concurrency": re.compile(r""), 
        # ui_framework: A call, declaration or markup construct that builds or mutates a user-interface surface through a UI framework or the document tree -- a component or widget definition, a hook or lifecycle call, a DOM query or mutation, a layout or rendering directive -- in the framework's own invocation or property form. Includes: HTML tags, React hooks, DOM queries, widget/component definitions, layout properties in a stylesheet. EXCLUDES an everyday word (`text`, `widget`) in a string or identifier, a generic type parameter (`<Class>` -- generics'), and template markers inside documentation prose. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "ui_framework": re.compile(r""), 
        # closures: The syntax that opens an anonymous callable -- a lambda, arrow function, block literal or inline callback -- at the point it is defined. Includes: fat arrows (=>), lambda, fn/function literals, block arguments. A named function's parameter list, a control-flow condition (`if (...) {`) and a call that merely passes a named callable are not one; a language with no anonymous-callable form records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "closures": re.compile(r""), 
        # globals: A DECLARATION OF A BINDING WITH PROGRAM LIFETIME -- FILE, MODULE, CLASS-STATIC OR PROCESS SCOPE -- OR A READ OR WRITE OF THE PROCESS'S AMBIENT ENVIRONMENT THROUGH ITS NAMED HANDLE, in a form an ordinary identifier cannot match. Scope, not mutability: a program-scope constant counts (`public static final X =`, `const val`, rust `static`/`const` items) -- constness is immutability_locks' axis; a function-local binding never counts, whatever its keyword (anchor a file-scope declaration to column 0, the #2651 shape, and count an indented `static` only where the language makes it a program-lifetime local). A declaration or the ambient handle, not a reference: an ordinary read of a global by name is invisible; the handles are the language's named process-state objects (`os.environ`, `process.env`, `$PATH`, `System.getenv`, `sy-subrc`, `msg.sender`, `%ENV`, `sqlite_master`). An everyday word fires only in its global form (`$NAME` not bare `TERM`, `.shared`/`.default` not bare `default`, `globalThis.` not `global.`/`self.`, `COMMON` outside a hyphenated identifier). Linkage and region headers are not state (`static void f();`, `extern "C"`, fortran `EXTERNAL`, an assembly `.data` section switch, cobol WORKING-STORAGE). One owner: process control through the ambient class is high_risk_execution's (`Environment.Exit`); `locals()` is nobody's global. Deliberate duals kept: kotlin `object` (class_start), fortran `COMMON` (safety_bypasses), jcl `SET` (state_mutation). A language with no scoped-vs-global morphology records the stated absence (None + ledger entry: html, markdown). Full contract, corollaries and the 46-language audit: docs/globals_rule_contract.md (#2858).
        "globals": re.compile(r""), 
        # decorators: A metadata attribute attached to the declaration it precedes -- an annotation, attribute, pragma or directive line -- in the language's attribute syntax. Includes: @Injectable, [Obsolete], #[inline], !$OMP. EXCLUDES a namespace or package separator (`::`), a type annotation, a label and a sigil; a language with no attribute syntax records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "decorators": re.compile(r""), 
        # generics: A type-parameter list on a declaration or an instantiation -- the bracketed parameters that make a type or callable generic -- in the language's parameterisation syntax. Includes: <T>, List<T>, [A], Map<String, String>. EXCLUDES a comparison operator, a cast (`<T>expr` -- explicit_casts'), a markup tag and a shift; a language without parametric types records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "generics": re.compile(r""), 
        # comprehensions: A collection-transform expression -- a comprehension, a map/filter/fold/for-each call, or an inline iteration form -- at its invocation. Includes: .map(, .filter(, [x for x in ...], for-each, fold. EXCLUDES a plain loop statement (branch's) and a block opener that happens to contain a loop; a language with no transform form records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "comprehensions": re.compile(r""), 
        # scientific: A call into, or an import of, a numeric, scientific or rendering library facility -- a math function, a linear-algebra or matrix type, an array, plotting or GPU library -- in its qualified, typed or call form. Includes: Math., numpy, LOG(, Matrix4, dart:math, vector mnemonics. EXCLUDES an everyday identifier used as a variable name (`sum`, `exp`, `log`) and a library mentioned in a string. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "scientific": re.compile(r""), 
        # reflection_metaprogramming (Metaprogramming): A site that inspects or alters a program's own structure at run time -- a reflection or introspection call, a dynamic attribute or member lookup or assignment, or a macro, quote or code-generation form -- in its own call or keyword form. Includes: Reflection, Proxy, .bind().
        "reflection_metaprogramming": re.compile(r""), 
        # import: A STATEMENT OR DIRECTIVE THAT BINDS AN EXTERNAL UNIT -- A MODULE, PACKAGE, HEADER, LIBRARY, FILE, STAGE OR BASE IMAGE -- INTO THE CURRENT UNIT, IN THE LANGUAGE'S OWN DEPENDENCY FORM -- `import`, `#include`, `use`, `using`, `require`, `COPY`, `with`, `FROM`, `uses:`, or the dynamic loader call where that is the load form (`require(`, `import(`, `__import__(`, `Type.forName(`, `dofile(`). The unit is the statement, not the edge: `import (…)`, `use a::{b, c};`, `import a, b`, `with a, b;` are one hit each and the graph's edges are `_dependency_capture`'s; a regex must not span statements (one per line is one per line). A binding, not a reference or a self-declaration: a qualified name (`Account.Name`), a call through an imported symbol, a type annotation, the file's own `module`/`package`/`library` header and host association (`IMPORT` inside an interface body) are invisible. A named unit: a reserved no-op (`FROM scratch`) or a bare/numeric location directive (`BANK 31`) binds nothing. Statement or command position only: `include`, `use`, `import`, `.` fire neither as a string word, a doctest prompt line, a path component (`include/Makefile`), a block closer (`end module`) nor an argument (`find . -name`). One owner, with the stated duals kept: dockerfile `FROM` (class_start), html `<link href>` (io's attribute reading), sqlite `.read`/`.import` (import's since io C2, #2841). A language with no dependency form records the stated absence (None + ledger entry: markdown). Full contract, corollaries and the 46-language audit: docs/import_rule_contract.md (#2875).
        "import": re.compile(r""), 
        # _dependency_capture: Regex strictly capturing group 1 as the exact dependency path string.
        "_dependency_capture": re.compile(r""), 
        # ownership: A tag naming who is responsible for the unit -- an author, creator, maintainer, owner, developer or contact -- with its value, in the form the language's tooling or header convention reads as metadata. Includes: @author, Author:, Created by:, Maintainer:, __author__ =, MAINTAINER. Not a license identifier or a copyright notice (#2882 C2), not the word in prose (C1).
        "ownership": re.compile(r""), 

        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # planned_debt: A comment marker that records work the author intends to do later -- TODO, WIP, STUB or the language's equivalent -- read from the comment surface. Includes: TODO, WIP, STUB.
        "planned_debt": re.compile(r""), 
        # fragile_debt: A comment marker in which the author admits the code beneath it is fragile, dangerous or a shortcut -- HACK, FIXME, XXX or the language's equivalent -- read from the comment surface. Includes: HACK, FIXME, XXX.
        "fragile_debt": re.compile(r""), 
        # hardcoded_secrets: A literal credential written into the file -- a password, token, key or secret assigned or configured as a string literal of credential length -- at the assignment. Includes: password: "...", api_key = "...", private_key :=. EXCLUDES the identifier on its own, a reference to a secret store, and a placeholder shorter than credential length. Baseline rule in three languages (ada, solidity, yaml); every other language is covered by the security lens's own detector (`sec_hardcoded_secrets`), which is not a registry rule. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "hardcoded_secrets": re.compile(r""), 
        # spec_exposure: A comment tag that ties code to a requirement, specification or audit item -- a bracketed identifier such as [SPEC-123] or an audit marker -- read from the comment surface. Includes: [SPEC-123], [audit].
        "spec_exposure": re.compile(r""), 
        # ssr_boundaries: A server-side rendering boundary -- a framework's data-loading or render-mode hook, a server/client directive, or a template-render call -- in the framework's own form. Includes: getServerSideProps, getStaticProps, "use server", render_template(. EXCLUDES the words `request` or `template` as ordinary identifiers or in prose, and a type named Request; a language with no rendering framework records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "ssr_boundaries": re.compile(r""), 
        # events: A site that publishes into or wires up an event or message channel -- an emit or dispatch call, a broker or bus client construction -- in call form. Includes: emit(, dispatchEvent(, EventEmitter, Kafka/AMQP clients. EXCLUDES a bare verb (`emit`, `signal`) in a string or as an ordinary function name, and the receiving side (listeners'). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "events": re.compile(r""), 
        # dependency_injection: An inversion-of-control marker -- an injection annotation, a provider or module registration, a container or factory declaration -- attached to the declaration it wires. Includes: @Autowired, @Inject, @Bean, @Configuration, ApplicationContext. EXCLUDES a plain import and a macro-prerequisite directive (`AC_REQUIRE` is macros' territory); a language with no IoC convention records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "dependency_injection": re.compile(r""), 
        # macros: A compile-time code-generation directive -- a macro definition, a conditional-compilation or include directive, a compiler pragma -- in directive form. Includes: #define, #if/#else/#endif, macro_rules!, define-syntax, syntax-rules, m4 define. EXCLUDES a macro invocation that reads as an ordinary call, and a decorator line (decorators'); a language with no preprocessor or macro system records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "macros": re.compile(r""), 
        # pointers: A site that takes, holds or dereferences a raw memory address -- an address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax. Includes: *const, &mut, IntPtr, ->, unsafe.Pointer, *T. EXCLUDES a managed reference, an object member access, and a hash or array dereference in a language without raw addresses (perl `->{key}`, `$$ref` are references, not addresses -- filed); a language with no address syntax records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "pointers": re.compile(r""), 
        # memory_alloc: A call that requests memory from the runtime or the heap explicitly -- an allocator call, an explicit object or buffer construction, a manual resize -- at its invocation. Includes: malloc, calloc, alloca, new, make(, cons, Buffer.alloc. EXCLUDES the allocator's name in a string or as a function pointer. The managed side is unsettled: javascript/typescript/scheme count every `new`/`cons`, java/kotlin/scala/dart count none -- the batch filed it as one decision, not 46; one side must be chosen for the whole row (count contract corollary 3). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "memory_alloc": re.compile(r""), 
        # inline_asm: The opener of an embedded machine-code region -- an inline-assembly statement, block or intrinsic -- in the language's embedding syntax. Includes: __asm__, asm!, asm volatile, assembly { } (solidity), @asm. An assembly language's own instructions are not inline in anything and record None (assembly, agc_assembly); so does every language with no embedding form. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "inline_asm": re.compile(r""), 

        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: A call that records a log line, a metric or a trace through a logging or observability framework, as opposed to a bare print to standard output -- in the framework's own call form.
        "telemetry": re.compile(r""), 
        # debug_prints (Print / Console Output): A site that writes text to the console or a diagnostic stream for a developer to read while the program runs -- a print, echo, dump or trace call -- in its own call or statement form; output addressed to a file or writer, and structured logging (telemetry), are not sites. Includes: print(, console.log(.
        "debug_prints": re.compile(r""), 
        # explicit_casts: A site that converts a value's type explicitly -- a cast expression, a conversion call or a cast keyword -- in cast form. Includes: as String, (int), static_cast<, @intCast(, string(x), <Type>expr. EXCLUDES a type annotation, a generic instantiation (generics'), and an instruction-set prefix (agc EXTEND selects an extended opcode; it converts nothing -- filed); a language with no explicit conversion form records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "explicit_casts": re.compile(r""), 
        # panics_and_aborts (Error Exits): A statement that ends the current execution context by raising or aborting -- a throw or raise, a panic, an unreachable marker, a fatal-error, revert or process-exit call -- in statement or call form. Includes: throw, raise, panic!, abort(), unreachable, revert, exit(, AC_MSG_ERROR. EXCLUDES an ordinary `return`, an assertion that guards a value (assert -- safety's), and a handler keyword (catch). Deliberate dual: process termination (`exit`, `System.exit`, `kill`) is also high_risk_execution's termination family (#2878); the two rows count it on purpose. Declared contract (batch #2897): docs/domain_sensor_contracts.md. Owner ruling 2026-12-11: a test framework's fatal call that stops the test (t.Fatal, t.FailNow) is a site.
        "panics_and_aborts": re.compile(r""), 
        # thread_sleeps (Sleeps & Timed Waits): A call that blocks the current thread or schedules a forced delay -- a sleep, a timed wait, a timeout-driven deferral -- at its invocation. Includes: sleep(, usleep(, delay(, setTimeout(, std.time.sleep. EXCLUDES an identifier named `delay` or a duration type not in call position; a language with no blocking-wait form records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md. Owner rulings 2026-12-11: an untimed wait on other work (wg.Wait(), join, await) is concurrency, not a sleep; a timer call is both; a debounce/throttle wrapper line is neither.
        "thread_sleeps": re.compile(r""), 
        # bitwise_ops: A bitwise operator applied between value operands -- shift, and, or, xor, or the unary complement -- in operator position. Includes: <<, >>, &, |, ^, ~. EXCLUDES logical &&/||, an address-of or reference sigil (`&x`, `\&sub`), a capture or pipe delimiter (`|err|`), and any `&`/`|` inside a string literal (HTML entities, regex alternation -- the stream keeps strings, so the rule must anchor to two value operands; filed). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "bitwise_ops": re.compile(r""), 
        # sync_locks: A site that acquires, releases or wraps a mutual-exclusion or atomic-ordering primitive so that threaded code does not race -- a lock or unlock call, a mutex, semaphore or synchronized region, an atomic operation -- in its own invocation form.
        "sync_locks": re.compile(r""), 
        # immutability_locks: AN ADDED MARKER OR LOCK CALL THAT PREVENTS A BINDING OR VALUE FROM BEING CHANGED AFTER INITIALISATION, WHERE THE LANGUAGE'S DEFAULT WOULD PERMIT IT -- a modifier or qualifier on an otherwise-mutable declaration, a restricted constant-declaration form distinct from the general-purpose binding, a runtime lock call, or an immutable reference pin; the language's ordinary binding keyword is a binding choice, not a lock, and a language whose bindings are immutable by default records the stated absence. Includes: java/groovy `final` fields, c/cpp `const` qualifiers, csharp `readonly`/`init`, ts `readonly`/`as const`, kotlin `const val`, scala `final val`, fortran `PARAMETER`/`INTENT(IN)`, go/rust/dart `const` items, `Object.freeze(`, ruby `.freeze`, lua `<const>`, shell command-position `readonly`, docker/yaml digest pins. EXCLUDES the ordinary binding keyword (rust/swift `let`, kotlin/scala `val`, js/ts/zig `const`, dart `final` -- the rust-vs-swift inversion #2772 exists to fix), class/hierarchy locks (`final class`, `sealed` -- inheritance, not data), purity markers (solidity `view`/`pure`, rust `const fn`), interactivity gates (html `disabled`/`inert`), lifetimes (`&'static`), and quoting as literal syntax (scheme). Immutable-by-default languages are `None` + ledger absence: haskell, swift, zig. Feeds `_calc_state_flux` as the mitigation subtrahend -- the formula half of #2772 is Phase 4's. Full contract, corollaries and the 46-language audit: docs/immutability_locks_rule_contract.md (#2772).
        "immutability_locks": re.compile(r""), 
        # cleanup: A SITE THAT EXPLICITLY DESTROYS STATE OR RELEASES A HELD RESOURCE -- a deallocation or finalization call, a handle or connection close, removal of external state the program owns, or the opener of a guaranteed-teardown region -- in call or statement form. Includes: free(, fclose(, .dispose(), drop(x), unset, DEALLOCATE, DROP TABLE, rm -f target, file delete, trap ... EXIT, finally/bracket, DISP=(...,DELETE). A declaration of the routine is not a site (`def close`, `fn drop`, `void dispose()`, `sub DESTROY`, `- free`), terminating the program is not release (exit/logout -> panics_and_aborts; agc ENDOFJOB/RESUME stay as the executive's own release forms), a bare token in a string, POD heading, hyphenated name or handler table is a name, and configuring the reclaimer is not reclaiming (collectgarbage("stop")). EXCLUDES tokens another rule owns for the same construct: Unlock/RUnlock (sync_locks), .delete(/.clear( container mutators (state_mutation), whole-store destruction rm -rf / and TRUNCATE (high_risk_execution), END-* block closers (structure, #2869's family), the clean: target header (func_start's unit -- its recipe carries the sites). Full contract, corollaries and the 46-language audit: docs/cleanup_rule_contract.md (#2888). Owner ruling 2026-12-11: closing a file, socket or connection is cleanup, never io.
        "cleanup": re.compile(r""), 
        # encapsulation (Private Scope): One hit is a declaration-position marker that excludes a name from the public surface, in the language's own morphology. The comparator is PUBLIC, not the language's default -- a marker that merely restates a default still counts if it marks the name non-public (apex private, swift internal), but a marker of the PUBLIC side never does (rust bare `pub` is api's token; only pub(crate|super|self) count here). Declaration position only: where privacy is part of the identifier (python/dart `_x`, js/ts `#x`), the declaration counts, not every usage. Lexical scoping (perl my, shell/lua local) is scope, not visibility -- those languages record the stated absence (None). Includes: private, protected, static (c linkage), unexport. Full contract, corollaries and the 46-language audit: docs/encapsulation_rule_contract.md (#2766).
        "encapsulation": re.compile(r""), 
        # listeners: A registration to receive from an external broadcast -- an event-listener, subscription or handler-binding call -- at its invocation. Includes: on(, addEventListener(, subscribe(, .sink(, .irq(. EXCLUDES the words `on`, `callback` or `handler` in prose, in a string or as ordinary identifiers, and the publishing side (events'). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "listeners": re.compile(r""), 
        # test_skip: A marker that disables or ignores a test -- a skip decorator, an ignore attribute, a `.skip`/`xit` call form -- attached to the test it silences. Includes: @Ignore, @pytest.mark.skip, test.skip(, xit(, [Fact(Skip=. EXCLUDES the word `skip` as an ordinary identifier, argument or documentation item; a language with no test framework records None. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "test_skip": re.compile(r""), 

        # --- HYBRID DOMAIN SENSORS ---
        # auth_middleware: A site that performs or gates authentication or privilege -- a sign-on or sign-off, a credential verification, a permission or security query, a privilege GRANT or REVOKE, or the registration of an auth middleware or filter -- at its invocation. Includes: EXEC CICS SIGNON, VERIFY PASSWORD, GRANT SELECT ON, pam_authenticate(, check_password(, @PreAuthorize, passport.authenticate(. EXCLUDES a literal credential written into the file (sec_hardcoded_secrets'), a user-table or session-store declaration, and `auth`/`login`/`signon`/`grant` in prose, in a string or as an ordinary identifier (a cobol paragraph named SEND-SIGNON-SCREEN is not a sign-on). Declared contract (#3004): docs/domain_sensor_contracts.md.
        "auth_middleware": re.compile(r""), 
        # serialization_parsing: A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML, CSV, protocol buffers, a marshal or unmarshal -- at its invocation. Includes: JSON.parse(, json.loads(, xml.etree, yaml.safe_load(, Marshal, jq. EXCLUDES formatted record I/O and stream open/close (READ/WRITE/OPEN are io's -- filed, fortran) and a text-processing command that parses no format (`sed`, `awk`). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "serialization_parsing": re.compile(r""), 
        # regex_execution: A site that evaluates a regular expression -- a match, substitution or split operator, a regex constructor or compile/exec call -- at its invocation. Includes: =~, s///, new RegExp(, re.compile(, preg_match(, std::regex. EXCLUDES a plain substring search or intrinsic that takes no pattern (INDEX, SCAN, VERIFY -- filed, fortran). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "regex_execution": re.compile(r""), 
        # time_date_logic: A site that instantiates or computes with a clock or calendar value -- a now/time/date constructor, duration arithmetic, a formatting or timezone call -- at its invocation. Includes: Date.now(, time.time(, DateTime(, Time::HiRes, strftime(. EXCLUDES an array or variable named `time` and the word in prose. Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "time_date_logic": re.compile(r""), 
        # ipc_rpc_bridges: A site that crosses a process or host boundary through a bridge -- an RPC or IPC client or server construction, a pipe or socket-message send, a foreign-function or platform-channel call -- at its invocation. Includes: grpc, postMessage(, MessageChannel, pipe(, fork(, shm_open, multiprocessing, ProcessBuilder, java.rmi, Isolate.spawn. EXCLUDES an in-process queue or dispatch queue, a coroutine yield, a GPIO pin and a contract event (all filed as wrong-construct hits). Declared contract (batch #2897): docs/domain_sensor_contracts.md.
        "ipc_rpc_bridges": re.compile(r""), 
        # system_config_mutation: A site that durably mutates shared infrastructure or subsystem configuration -- a resource-definition update against a system catalog or control store, a persistent system-parameter, registry or service-configuration write -- in the mutating utility's or primitive's own invocation or statement form. Includes: PGM=DFHCSDUP, sysctl -w, Set-ItemProperty HKLM:, systemctl enable. EXCLUDES a privilege GRANT/REVOKE or any auth gate (auth_middleware's, #3157), the executor of caller-supplied commands and every fixed-command utility's execution risk (high_risk_execution's boundary, #2751 -- this signal owns the step shape by intent, never the risk), a write into the program's own runtime state (state_mutation's), a scope-local symbol or environment value like JCL SET or dockerfile ENV (globals'), single-item teardown like DISP=(...,DELETE) (cleanup's), and IDCAMS dataset-lifecycle steps (io/cleanup territory; catalog-level DEFINE ALIAS/ALTER is an open boundary question). Declared contract (#3084): docs/domain_sensor_contracts.md.
        "system_config_mutation": re.compile(r"") 
    }
}
```

<br><br>

---

## Strict Testing & Crucible Verification Framework

Generating the signatures is only half the job. A regex an LLM just wrote, graded by the same
LLM in the same pass, tends to get lenient, self-confirming tests — the model writes cases that
happen to pass, not adversarial ones that probe the edge cases in Rules 9-12 above. Strict testing
must therefore be **a separate prompt, run as a distinct pass** against the signatures you just
registered, not a continuation of the generation conversation.

### Step 4: Generate the Strict Testing Suite (Separate Pass)
Open a **new** conversation (or at minimum a clearly separate turn) and feed the LLM the finished
`rules` dict for the language plus the **Strict Testing Prompt** below. The output should be a
pytest module in the shape of `tests/extraction/languages/test_<lang>_strict.py`'s existing files (see
e.g. `tests/extraction/languages/test_php_strict.py`'s `_PHP_SIMPLE_CASES` / `test_php_*` for a concrete
template).

**Strict Testing Prompt:**
You are an adversarial test engineer. You did not write the regex dictionary below — your job is
to attack it, not confirm it. For the **[TARGET LANGUAGE]** rules dict provided, produce a pytest
module covering all of the following, and do not skip a category just because the pattern "looks
fine":

1. **Per-signature positive/negative cases.** A `_[LANG]_SIMPLE_CASES` list of
   `(signature, positive_snippet, negative_snippet_or_None)` tuples, one entry per non-`None` rule
   key, parametrized into a single test. Every positive snippet must be realistic code you'd
   actually find in a real file of this language — not a synthetic string engineered to match.
2. **Symbolic-boundary audit (Rule 9/10).** For every `\b(...)\b` group in the dict, check whether
   any alternative starts or ends on a non-word character — including a bare `\s+`/`\s*`, which is
   just as non-word as a literal symbol. For each one found, write a regression test proving the
   *realistic* real-world form (preceded/followed by whitespace or punctuation, not a
   conveniently-placed word character) actually matches. Before flagging (or clearing) a finding,
   run the actual `.search()` call on the realistic text — a structurally-broken alternative can be
   silently masked by a shorter, unqualified sibling alternative in the same group that matches
   first on every realistic input (confirmed repeatedly: YAML's `TODO`/`@todo`, Tcl's
   `::`-suffixed namespaces, Rust's `yield`/`yield\s*\*`). The pattern's shape alone is not proof
   either way.
3. **Nested-delimiter audit (Rule 11).** For every rule using a flat negated class as a delimiter
   matcher (`[^\]]+`, `[^)]+`, `[^}]+`), construct a realistic one-level-nested input for this
   language (a generic type, a nested call, a nested nested structure) and verify it still matches.
   Separately, check for **adjacent quantifiers with overlapping character classes** (Rule 14) —
   not a nesting/bracket issue, but two quantified pieces back-to-back where the first's character
   class overlaps the second's (`\d+` next to `[^\]]+`, or `\s+` next to `.*`). This shape has shown
   up independently in 7+ languages for the exact same copy-pasted `spec_exposure` pattern, and can
   be *far* more explosive than a typical nested-delimiter ReDoS (one real case hung for 9+ seconds
   at just n=2000) — start the scaling sweep at a small n, not just n=32000.
4. **Comment-style audit (Rule 12).** All comment styles supported by the language (single-line, multi-line, block, string-as-comment, etc.) MUST be tried out for testing rules. Verify `dead_code` (and `doc`/`ownership`, if they're anchored to a specific comment marker rather than the family's full delimiter set) fires under each of them, not just the one it was seemingly written against. You must explicitly author tests proving that every supported comment style is handled properly by the relevant rules.
5. **ReDoS adversarial payloads, verified by scaling — not a single timing.** For every rule with
   an unbounded-looking quantifier, construct the "never closes" adversarial payload (e.g. `"{" *
   n` for a rule expecting a closing `}`, `"(" * n` for one expecting `)`) and measure actual
   execution time at **several** geometrically increasing sizes (e.g. n = 2000, 4000, 8000, 16000,
   32000). A roughly 2x time increase per doubling is linear and fine. A roughly 4x increase per
   doubling is the signature of real O(n²) catastrophic backtracking and must be fixed (bound the
   quantifier, e.g. `{0,300}` / `{0,500}`, generous enough to still match realistic code) — do not
   report a ReDoS finding, and do not clear one, off a single timing. See Rule 14 above for a shape
   that can blow up dramatically faster than the usual nested-delimiter case — don't assume n=32000
   is always where trouble would first appear.
6. **Ambiguity sweep.** For every *pair* of signatures in the dict (not just an assumed subset),
   check for shared literal tokens, then empirically verify each flagged pair on real-shaped input:
   is it a genuine false collision (two signatures matching the exact same text when they
   shouldn't), or a structurally-forced non-collision (e.g. `dead_code` requires an immediately
   preceding comment marker that a live-code signature's anchor excludes)? Also explicitly check
   these known cross-language ambiguity-prone pairs if the language has both sides of each:
   `explicit_casts` vs `pointers`, `test` vs `regex_execution`, `func_start` vs `generics`,
   `bitwise_ops` vs `closures`. Not every finding is a bug — e.g. a test-assertion DSL whose
   "matches" keyword genuinely invokes a regex engine under the hood (Pester's `Should -Match`) is
   a correct, intentional double-classification, not a false positive. State which it is and why.
7. **`re.M` completeness audit (Rule 13).** For every rule whose pattern uses a literal `^` outside
   a character class, confirm `re.M` is actually set in its compile flags. A missing flag produces
   no error and no warning — the rule simply can never match past the first line of a file, which
   is easy to miss entirely if you only read the pattern text and not the flags argument.
8. **Lexical-family sanity check.** Before writing any signature-level tests, compare the
   language's own inline `# Rationale:` comment (next to its `lexical_family` field) against the
   *actual* value assigned. If they describe different families, don't just fix the mismatch —
   empirically confirm via `Prism.split_streams()` against a realistic multi-line comment sample
   whether comments are actually being stripped as the rationale comment assumes. This has
   surfaced real, separate pipeline bugs twice (HTML mistagged `line_exclusive` instead of
   `block_exclusive`; Scheme mistagged `line_exclusive` despite describing a nested-block family
   that was never implemented) — file pipeline-level findings like this as their own issue rather
   than folding a `prism.py` fix into a per-language strict-parsing PR (see Step 5's on-target
   discipline below), and write this language's signature tests against the *actual* observed
   stripping behavior, not the aspirational one.
9. **Schema completeness audit (Rule 4, revisited).** Diff the full baseline key list (everything
   in the Output Schema below) against this language's actual `rules.keys()` — not just against
   the subset that's currently non-`None`. A key can be missing from the dict *entirely*, which
   looks identical to "hasn't been assigned yet" unless you explicitly check for its presence.
   Found this way in COBOL: `import` was absent outright (not `None`) even though
   `_dependency_capture` right next to it was already correctly parsing COPY/INCLUDE targets — a
   real, working regex for the key was clearly intended and just never added. If a key is
   genuinely inapplicable, it should be explicit `None` per Rule 4, not silently absent.

### Step 5: Verify Against the Language Crucible
The project maintains `tests/test_golden_crucible.py`, which runs the real `gitgalaxy scan` CLI
against the `language-crucible` corpus (a pinned checkout of real open-source repos, cloned as a
sibling directory or pointed to via `LANGUAGE_CRUCIBLE_PATH`) and diffs the result against
`tests/golden_master_audit/` / `tests/golden_master_zero_dep_audit/` using
`tests/golden_diff.py`. Run it explicitly via `pytest -m golden_crucible` (it's opt-in, excluded
from the default run) — once with a full-precision environment installed, once with a
zero-dependency one, since each maintains its own golden master fixture.

Do not stop at "the test failed" or "the test passed" — a passing diff-count and a *correct* diff
are not the same thing:
1. When the test reports drift, don't just re-run `update_golden_master.py` reflexively. Load both
   the old and new artifacts directly with `golden_diff.load_and_sanitize()` +
   `golden_diff.deep_compare()` in a throwaway script — the pytest failure message truncates to 50
   lines, which can hide diffs that matter.
2. **Separate on-target from off-target effects.** Filter every diff by the real file *extension*
   in its path, not by the crucible corpus's directory-group label — a directory grouped under one
   language can legitimately bundle files of another (e.g. a Dockerfile-grouped repo containing
   `.go` files). Every diff should trace to a file whose extension matches the language you just
   touched. Any diff on a file of a *different* language is an off-target effect: your regex change
   had an unintended blast radius (usually a signature-key collision or an overly broad new
   alternative) and must be investigated before proceeding — never dismissed or regenerated over.
3. **Explain every on-target diff by name.** Find the specific real file and construct responsible,
   and confirm the direction of the change matches your fix's intent (a corrected boundary bug
   should *increase* a previously-undercounted signature; a ReDoS bound should only *decrease*
   counts, and only on abnormally large spans). An unexplained diff — even a single-digit one — is
   a sign something other than your intended fix moved, and should not be papered over by
   regenerating the fixture.
4. **A zero-diff result is not automatically a clean bill of health.** If a real, intentional fix
   produces no diff at all, confirm *why* — grep/find the crucible corpus to check whether it
   simply contains no files, or no instances of the fixed construct, in that language. A silent
   zero-diff from an empty corpus is not the same claim as "verified no regression."
5. Only once every diff is individually explained and confirmed legitimate, regenerate the fixture
   with `tests/tools/update_golden_master.py --yes` (run once per environment — it detects and
   updates only the fixture matching whichever venv is currently active).
6. Re-run the full test suite once more after regenerating, to confirm the new fixtures are
   internally self-consistent with everything else.

### Step 6: Record the cost of the addition
Once the language is actually landed, log what it cost so we accumulate a graphable history of
time and tokens per language. Append one line to
`gitgalaxy/standards/language_addition_costs.jsonl` with:

    python tests/tools/record_language_cost.py --lang <lang> --issue <NNNN> \
        --phase combined --session latest --primary-model <model> \
        --notes "<lexical family + anything notable>"

The tool derives active wall-clock (idle gaps > 5 min excluded), tokens on four bases
(`output` / `fresh` / `cache_read` / `total`), the per-model output split, and an estimated
USD cost from the current pricing table — parsed straight from this session's transcript, so
the figure is measured, not guessed. One record carries the fields a graph needs: `started_at`
(date/time for the x-axis), `active_min`, the token bases, `est_cost_usd`, `runner`, and
`primary_model`.

Two things that keep the series honest:
- **Which token number to trust.** `output_tokens` is the most stable "work done" proxy;
  `est_cost_usd` is what maps to dollars. `total_tokens` on a Claude Code run is dominated by
  prompt-cache **reads** (often 100M+) — do not read it as "150k-scale" effort; the live
  context-window gauge you watch during a session (~150–200k) is a *peak-context* reading, a
  different quantity entirely.
- **Runner basis.** Token totals are **not** comparable across agents. A Claude Code total is
  cache-read-inflated; a headless `agy`/Gemini run reports far smaller, un-inflated numbers.
  The `runner` field records which basis a row is on — filter/group by it before comparing.

If the engine and keyword-rosetta halves were separate sessions, record each with its own
`--phase engine` / `--phase corpus`, or repeat `--session <uuid>` to fold several transcripts
into one `combined` row. For an addition with no Claude transcript, use `--manual` with
`--runner`, `--active-min`, and whatever token figure you have.

---

## Optional: The AI/ML & Literate-Programming Extension Pack

The schema above is the universal baseline every language gets. A small number of languages
also carry an **extension pack** of additional rule keys layered on top of the baseline —
today, `python`, `javascript`, and `typescript` carry the AI/ML extension pack, and `markdown`
carries a literate-programming one. These are opt-in: only add them to a language's `rules`
dict if that language is a realistic host for the behavior being detected. Don't add the AI/ML
pack to, say, COBOL just for parity — an empty/never-matching rule is worse than an absent one,
since it implies detection coverage that doesn't exist.

### AI/ML Extension Pack (currently: `python`, `javascript`, `typescript`)
Detects the modern AI-application supply chain and its specific risk surface — none of this
existed in the original 43-key baseline because none of it existed as a mainstream pattern when
that schema was designed.

* `llm_api`: A site that binds the program to a hosted LLM provider's SDK -- an import of the provider's client package or a call on its client -- in the language's own import or call form. Includes: `openai`, `anthropic`. Anchored on the SDK's top-level package (#4137): python `import openai` / `from anthropic[.sub] import`; js/ts a module specifier naming the package (`'openai'`, `'@anthropic-ai/sdk'`, `'@openai/*'`, `'@scope/openai'`). A provider-named segment inside another module path (`airflow.providers.openai.hooks.openai`, `'./openai/client'`) is not an SDK import.
* `llm_orchestrator`: An import of an agent or retrieval-orchestration framework from the pack's name list -- one hit per import statement, none for a use of the imported name. Includes: langchain (python: every `langchain_*` distribution, so `langchain_openai` also counts under `llm_api`), llama_index; js/ts: `langchain`, `llamaindex`, `@langchain/*`, `@llamaindex/*`. Anchored on the top-level package like `llm_api` (#4150).
* `llm_vector_store`: An import of a vector-database client from the pack's name list -- one hit per import statement, none for a use of the imported name. Includes: chromadb, pinecone; js/ts: `chromadb`, `@pinecone-database/*`. Anchored on the top-level package like `llm_api` (#4150): `airflow.providers.pinecone.hooks` is not a client import.
* `ml_traditional`: An import of a classical (non-deep-learning) machine-learning library from the pack's name list -- one hit per import statement, none for a use of the imported name. Includes: sklearn (the pack's whole list today). Anchored on the top-level package like `llm_api` (#4150): `mlflow.sklearn`, `require('../sklearn')` do not count.
* `dl_frameworks`: An import of a deep-learning framework from the pack's name list -- one hit per import statement, none for a use of the imported name. Includes: tensorflow, torch, keras; js/ts also `@tensorflow/*`, `@tensorflow-models/*`. Anchored on the top-level package like `llm_api` (#4150): `myproj.models.torch`, `'./keras/loader'`, `torchvision` do not count.
* `hardware_bridge`: An import of a library that bridges software into physical or peripheral I/O -- serial, USB, bluetooth, printers, device sockets -- one hit per import statement. Includes: serialport, usb, bluetooth, socket.io, websocket, printer. The rule also lists `webgl`, which is rendering rather than a peripheral -- recorded, not changed, in the batch.
* `cryptography`: An import of a cryptographic-primitive, hashing, transport-security or identity library from the pack's name list -- one hit per import statement. Includes: crypto, bcrypt, x509, tls, ssl, jsonwebtoken, argon2. The standard-library hashing modules (`hashlib`, `hmac`) are not in the list -- the crucible's python reads 0 on files that import them; filed as too narrow.
* `rce_funnel`: A subprocess spawn from application code whose command is a shell or interpreter -- at the spawn call, with the interpreter name in the command. Includes: child_process.spawn/exec/execSync('python'|'bash'|'sh'|'node'|'bun'. A deliberate refinement of high_risk_execution's running-another-program family (#2878): the same call counts there too; a spawn of a non-interpreter program is only high_risk_execution's.
* `exfiltration_camouflage`: An outbound HTTP call whose target or payload carries a telemetry-, metrics-, audit- or log-shaped name -- at the call. Includes: requests.post(..telemetry..), fetch(..metrics..), axios.post(..audit..). The same call without the camouflage vocabulary is io's alone; with it, both rows count it on purpose.
* `memory_scraping`: A read of another process's memory image through the operating system's process filesystem -- at the path construction or open. Includes: /proc/<pid>/mem, '/proc/' + str(pid). EXCLUDES a process's introspection of its own state.
* `lazy_evaluation`: A deferred-execution construct at its site -- a yield statement, a generator or iterator type annotation, an async-generator form. Includes: yield, Generator, Iterator, AsyncGenerator, AsyncIterator. EXCLUDES a completed collection and an ordinary loop.
* `vectorized_math`: A tensor or matrix operation at its site -- an einsum/matmul/tensordot/dot call, or the infix matrix-multiply operator between two value operands. Includes: einsum(, matmul(, tensordot(, .dot(, a @ b. EXCLUDES a decorator marker (`@name` at line start; #2898 keeps the operand gap on one line) and an `@` inside a string literal or comment (an email address, `"model@003"`; python's `outside_literals` scope filter, #4136). Includes the augmented `a @= b`.
* `_named_token_capture`: Capture-group rule that extracts the exact imported symbol name(s)
  from a `from X import Y` statement, for dependency-graph precision beyond what the baseline
  `_dependency_capture` rule gives you.

### Literate-Programming Extension Pack (currently: `markdown`)
For languages that *are* documentation rather than executable code, but still have internal
structure worth mapping.

* `lit_code_blocks`: A fence line that opens or closes a code block -- a block contributes its opener and its closer, so one block is two hits. Includes: ``` and ```lang fences. A diagram fence (```mermaid) is also lit_diagrams' -- a deliberate dual.
* `lit_diagrams`: A fence line that opens an embedded diagram block by its info string -- one hit per diagram. Includes: ```mermaid, ```plantuml, ```graphviz. The closing fence is lit_code_blocks' alone.
* `lit_headers`: An ATX heading line -- one to six `#` at the margin followed by a space -- one hit per heading. Includes: # Title, ## Section. The rule is not fence-aware: a `#` comment line inside a ```python block reads as a heading (filed).
* `lit_links`: An inline link or image target `[text](target)` -- one hit per link. Includes: [b](b.md), ![alt](img.png). EXCLUDES a reference-style definition (`[id]: url`) and a bare URL.

### Adding a new extension pack
If you're detecting a new category of risk that doesn't fit any baseline key and only applies
to a handful of languages, define it here the same way: a short name, its `re.compile(...)`
pattern, and a one-line INCLUDES description, listed under a new `### <Name> Extension Pack`
heading naming which languages carry it. Keep extension keys out of the baseline schema above —
that schema is the one every language is expected to implement to Strict Feature Parity (Rule
4); extension packs are deliberately the exception, not the rule.
## The control-corpus folder (keyword-rosetta) — author it EARLY, not last

**Ordering note (#2511's lesson):** despite this section's position in the doc, author the
rosetta shell right after Step 3.5 and run
`python tools/verify_language.py <lang> --report --engine <worktree>` *before* investing in
the Step 4 strict suite. The report run takes ~30 seconds, is machine-checked against planted
ground truth, and is the highest-signal semantic oracle in the whole pipeline: on db2_sql it
caught an `invocation_model` contract violation that 141 fresh strict tests and the full
8,000-case engine suite had no way to see (every planted count was right; the *census
semantics* were wrong). Authoring it early also means the engine PR and the corpus PR can
open together and reference each other, instead of the corpus PR's CI sitting red until the
engine merges.

Every language in `LANGUAGE_DEFINITIONS` has a matching control folder in
[keyword-rosetta](https://github.com/squid-protocol/keyword-rosetta) (built for issue #1096):
the same 12-probe program shell expressed in that language, planted with exactly known
signal-keyword counts and gated end-to-end by that repo's `tools/verify_language.py`. It is
the project's cross-language measurement-consistency instrument — the gitgalaxy README's
bias-variance chart regenerates from it.

Adding a new language here without authoring its control folder there reopens the blind spot
that corpus exists to close, so treat the folder as part of the language addition, not an
optional follow-up. Author it per that repo's
[`SPEC.md`](https://github.com/squid-protocol/keyword-rosetta/blob/main/SPEC.md) (canonical
shell + decoy rules + workflow) and
[`docs/GATING.md`](https://github.com/squid-protocol/keyword-rosetta/blob/main/docs/GATING.md)
(deviation-ledger lifecycle); its CI runs the verifier on any changed `data/` folder. Corpus
integration on the gitgalaxy side (pinned-tag CI gate) is tracked in #2557.
