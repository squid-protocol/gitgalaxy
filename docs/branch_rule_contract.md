---
description: "> **One hit is a keyword or operator that opens a runtime choice between"
---
# The `branch` rule contract (#2822)

> **One hit is a keyword or operator that opens a runtime choice between
> control-flow paths: the choosing construct or one of its alternative arms.**

Stated 2026-09-06 by the #2822 audit (roadmap Phase 3, epic #2812). Precedents:
`docs/api_rule_contract.md` (#2730), `docs/args_rule_contract.md` (#2773),
`docs/state_mutation_rule_contract.md` (#2765). The machine-readable row is
`gitgalaxy/standards/signal_contracts.py`; the cross-language pins are
`tests/extraction/languages/test_branch_contract_2822.py`.

`branch` is a **site**-kind signal: it feeds decision-density metrics only
(`_calc_cog_load`, `control_flow_ratio`, `risk_cognitive_load`, per-function
complexity) plus the score-layer proximity views (`spatial_correlation.py`'s
cascading-flux and silencer pairs read branch *positions*). Before this contract
it was the corpus's largest open-defect metric: 11 of 45 comparable cells
(24%) were out of band, every one an instance of the three shapes below.

## Corollaries

**0 · Boolean operators are `short_circuit`'s (#8862).** `&&`/`||`, `and`/`or`,
`-and`/`-or` skip their right operand but open no construct with arms; they moved
to the `short_circuit` family (`docs/short_circuit_rule_contract.md`), and the
cyclomatic-style total is the computed composite `decision_points = branch +
short_circuit`. Negation (`not`, `-not`) is neither.

**1 · A handler is not a decision.** `catch`/`rescue`/`except`/`finally`/
`ensure`/`trap`, the guarded-region opener (`try`, `@try`, ABAP `TRY.`, ruby
`begin`, swift's do-catch `do`) and the raiser (`throw`) mark where control
*leaves* or *arrives*; the decision was made by the throw. They are `safety`'s
constructs (count contract corollary 4), and 27 of 46 rules counted some of
them while 38 corpus languages proved they shouldn't: a planted try/catch read
branch +1 in cpp (`catch`), ruby (`rescue`), tcl/powershell (`trap`), livecode
(`throw`) and nowhere else. Retired from every rule; where no other rule owned
the token it moved to `structural_boundaries` (kotlin, scala, solidity, swift,
ruby `begin`/`retry`, powershell `throw`).

**2 · One conditional is one hit per arm-opener.** The words that *continue* or
*close* a construct already counted do not count again: `then`/`of` (haskell,
lua, livecode, scala 3), `fi`/`esac`/`done`/loop-body `do` (shell, dockerfile,
yaml), `THEN`/`END` (sqlite), `ENDIF` (jcl, makefile), the shell test brackets
(`[`, `]`, `[[`, `]]` — the conditional's syntax, not a second decision), the
closer's re-match of the opening keyword (ada `end if`, livecode `end repeat`,
fortran `END IF`/`END DO`, cobol `END-IF`/`END-EVALUATE` — all now guarded with
lookbehinds), and a syntax word an already-counted construct mandates (a swift
guard's own `else`; swift's `else` now anchors on `}\s*else`, which is every
real else arm). Arm-openers still count: `else`, `elsif`/`elif`/`elseif`,
`case`/`when`/`WHEN`/`default`/`otherwise`, sqlite's `CASE` and its `ELSE`.
These words moved to `structural_boundaries` (they are boundary vocabulary —
lua and matlab already kept `end` there) except in yaml, whose branch rule
reads embedded shell and whose crucible incidence is zero.

**3 · An unconditional transfer is not a decision.** Decided for `return`
(#2545/#2634) and for assembly's `jmp`/`call`/`ret` (#2764/#2779); `goto` is
the same shape. Removed from c (owned by `reflection_metaprogramming`), csharp
and fortran (owned by `high_risk_execution`), and relocated to
`structural_boundaries` in cpp, go, lua, objective-c, perl, php. ABAP's
`RETURN` — the #2545 shape that rule had kept — went to `structural_boundaries`
the same way. **COBOL's bare `PERFORM <paragraph>` / `PERFORM A THRU B` is the
language's call form, not a branch** (10% of its 21,549 crucible hits); the
loop forms still count, anchored on their condition words
(`UNTIL`/`VARYING`/`TIMES`/`DEPENDING ON`), and `PERFORM` itself moved to
`structural_boundaries` beside COBOL's other straight-line verbs.

**Mirror (safety side).** typescript's `safety` counted `unknown`/`never`/
`void` — compile-time type keywords are not runtime guards (the same
corollary-4 question from the other side). They moved to
`structural_boundaries` beside `type`/`interface`/`declare`.

## Literals

**4 · A token inside a literal is not a decision.** The code stream keeps
string literals (the stream contract), so every C-family rule counted them: a
JDBC `"INSERT ... values (?, ?, ?, ?, ?)"` read as five ternaries, `"if"` in a
message as an if, a Java text block as whatever it held. IBM's published WCA4Z
translation of GenApp's LGACDB01 (`Lgacdb01.insertCustomer`, one if/else)
scored complexity 21, 19 of it the `?` placeholders in its two INSERT strings.
The 18 brace-family languages (apex, c, cpp, csharp, dart, go, groovy, java,
javascript, kotlin, objective-c, php, rust, scala, solidity, swift, typescript,
zig) opted `branch` into the `outside_literals` scope filter first; since
2026-11-29 that filter is the default for every code-stream family rule of those
languages and python (`gitgalaxy/standards/string_evidence.py`). It drops a match
whose first non-blank character is inside a literal, so a rule whose match only
starts in code and runs on into a string argument (`open("f")`) still counts. For them it
shields with the brace slicer's own literal syntax (char literals, raw and
verbatim strings, text blocks, template literals; a rust lifetime is not a
literal). The pins are `tests/extraction/languages/test_branch_literals.py`,
through the real extractor, since a bare regex never sees the filter. A
JS/TS template literal's `${a ? b : c}` (and a kotlin/scala/dart/groovy `${...}`, a
python f-string `{...}`) is code: the filter keeps the hole's text, so its `?` counts.

**Perl (#8908).** Perl is not one of the 18, but its `branch`, `decorators` and `bitwise_ops` opt into the
`perl_literals` scope filter (`detector._build_perl_safe_stream`): a string, or a `m//`, `s///`, `qr//`, `tr`, `q`/`qq`
or bare `/.../` regex literal, is not code, so `(?:a|b)` and `"dbi:mysql:host"` count nothing. A ternary counts once, at
its `?`; a `:` is never a decision. Pins: `tests/extraction/languages/test_perl_branch_literals_8908.py`.

**Python's ternary (#9624).** `a if c else b` is one decision, counted at its `if`; `else` counts only as an arm opener (`else` then `:`: if, for, while, try), never as the ternary's else. Pins: `tests/extraction/languages/test_python_strict.py` (`_BRANCH_COUNT_CASES`), python and embedded_python.

**Rust's `?` (#8868).** The try operator is a conditional early return (Ok continues, Err leaves; it desugars to a `match`), so it is a decision and counts; corollary 3 excludes only unconditional transfers. A `?Sized` bound and a `?` in a literal do not count. The Rust oracle reads `try_expression` as a branch.

**Java's `:` and `?`.** A ternary is one decision, counted at its `?` (the
"value-selection" dual below; java also counted its `:`, so every ternary read
2). A `:` is never a decision in java: the ternary's own, a `case`/`default`
label's (corollary 2: the keyword counts the arm), a statement label, the
enhanced-for and `assert` separators. A generic wildcard (`<?>`,
`<? extends T>`, `<? super T>`, `Map<?, V>`) is a type, not a ternary.
Likewise `??` is one value-selection decision: typescript, javascript, dart,
swift and apex listed `\?` before `\?\?`, so the single `?` arm won and `a ?? b`
read 2.
Dart's bare `?` is anchored on a ternary position (whitespace before it, not `?.`, `?[`, `?..`): a nullable type `T?` and null-aware access are not decisions (#8906); an unspaced `a?b:c` is a known undercount.

**Erlang's clause arrow (#8923).** A function's own head-to-body `->` is not a decision (`inc(X) -> X + 1.` is 0). A
`case`/`if`/`receive`/`try` is one hit, each arm (an indented `->` line outside a `fun`) is one hit, and `of` is not
counted. A clause head after a `;` line is an arm-opener by pattern, so the second and later clauses of a multi-clause
function count (a three-clause function is 2). A `fun(X) -> ...` arrow is not an arm. Limit: a multi-line clause head
whose guard `->` sits on an indented line counts once. A `-spec` / `-type` attribute directly above a function is that
function's `decorators` hit.

**Swift's `?`, `for`, `case` and `default` (#8895).** Swift counts the ternary `?`
only where it has whitespace on both sides: an optional type (`Int?`), a chain
(`x?.y`), `try?` and `as?` are not decisions. `for` is a loop, not an argument
label (`func f(for item:)`, `f(for: x)`). `case` is a switch arm only when a
depth-0 `:` ends its pattern (an enum `case a, b(x: Int)` is a declaration), and
`default` only before a `:`.

## C# and PHP: safe navigation and nullable types are not decisions (#12183)

As in JavaScript (below), a `?` that only says "may be absent" opens no paths: C# `a?.b` and `a?[i]`, PHP `$a?->b`,
and a PHP nullable type on a parameter or property (`?Type $x`, `&$x`, `...$x`), a return (`): ?Type`) or a typed
constant (`const ?Type X`). The ternary, `?:`, `??` and `??=` still count. Limits: a PHP type written apart from its
`?` (`? string $x`) or two or more blanks after the return `:` still counts. Pins: `ABSENCE_COUNTS` in
`tests/extraction/languages/test_branch_contract_2822.py`.

## Safe navigation, compile-time selection and unconditional loops are not decisions (#12183)

Owner ruling, 2026-12-31. None of the three is a site. Safe navigation (`a?.b`) is null propagation inside one
expression; compile-time selection (`#if`, `if constexpr`, `_Generic`) is settled before the program runs; an
unconditional loop (`for (;;)`, `loop {}`) asks nothing. A loop with a written condition still counts, `while (true)`
included, and so does the `if` inside an unconditional loop.

| Language | Not counted | Still counted (open) |
|---|---|---|
| C | `#if` / `#else` (up to four blanks after `#`), `_Generic` `default:` after a comma, `for` with no condition | a `_Generic` `default:` alone on its line |
| C++ | nothing yet | `#if`, `if constexpr`, `if consteval`, `_Generic`, `for (;;)` |
| Go | `for {`, `for ; ; {`, `for i := 0; ; i++ {` | nothing known |
| Rust | `loop {` | `#[cfg]` was never counted; no open form known |
| TypeScript, Apex, C#, PHP | `?.` | TypeScript `x?:` / `m?()` and conditional types |

Also open: C# `#if` and `for (;;)`, Objective-C `#if` and `for (;;)`, Swift `#if`, and `for (;;)` in the other
languages that spell it (Java, JavaScript, PHP, TypeScript).

## Deliberate duals and deferred residue

- **Value-selection operators stay dual.** `?:`/`??`/`orelse`/kotlin `?:` are
  runtime decisions *and* defensive idioms; they count `branch` and may count
  `safety` (typescript `??`, zig `orelse`). This is a stated exception to
  corollary 4, recorded here.
- **The break/continue family moved to `structural_boundaries` (#2832).** The
  single-token unconditional transfers (`break`, `continue`, ruby `next`/`redo`,
  go `fallthrough`) were relocated out of `branch` into `structural_boundaries`,
  beside `return`, in the 12 languages whose rule listed them (c, go, java,
  javascript, kotlin, lua, objectivec, ruby, shell, solidity, typescript, zig) —
  matching corollary 3. Python already carried `break`/`continue` in its
  boundaries, so it needed no move. **Still deferred:** the two-keyword loop
  headers (C-family `do…while` counts 2; ada `while … loop` counts 2), which the
  regex slicer cannot collapse with the condition sitting between the keywords. Java and JavaScript are the exceptions: by owner ruling a `do … while` counts ONCE, at its `do`,
  because its closing `} while (…)` tail is recognisable by the `}` before it (#9795/#9796 planted run; JavaScript #9832). JavaScript also does not count a property named like a keyword (`config.default`, `obj.case`, `Symbol.for`, #9833) or a class method named like one (`if(cond) {` directly in a class body, #9834: the `outside_literals_js_class_member` scope filter).
- **Two DOOM-study disagreements closed (#6097).** Scheme counts each `case` clause head (`[(1 2) ...]`, a bracketed
  datum list: a lone symbol, or literals first) as one arm, as C counts each `case X:` (a `cond` clause is still not
  counted, nor a paren-style `((1 2) ...)` clause: Scheme `cond`/`case` clause arms are an open sibling gap). Dart's
  `break`/`continue` moved to `structural_boundaries` like the 12 languages above and, by the owner's ruling of 2026-12-29 (#12170), so did those
  of apex, cpp, csharp, perl, php, powershell, rust, swift, abap (`EXIT`, `CONTINUE`), ada (`exit`) and livecode (`next repeat`, `exit repeat`).
- **Non-decision token bleed fixed (#2833):** ruby's bare `?` now excludes
  predicate-method names via `(?<!\w)\?` and drops the `=>` hash-rocket; java's
  bare `:` excludes `::` method references via `(?<!:):(?!:)`; python's `with`
  (a resource scope, not a decision) moved to `structural_boundaries`.
- go's `range` rides the `for` it continues (removed, boundaries); fortran's
  `WHILE` only ever follows `DO` (removed, boundaries).

## The 46-language audit

`tests/tools/rule_probe.py branch all` before/after (crucible = incidence on
the language-crucible corpus v1.2.0; rosetta = the planted-cell total across
the four control files, target 3 + 0 + 0 + 0). "—" = no crucible presence.

| language | crucible | rosetta | what changed |
|---|---|---|---|
| abap | 318 → 259 | 3 | TRY/CATCH/CLEANUP (safety's), RETURN (#2545 shape) |
| ada | — | 4 → 3 | `end if`/`end case`/`end loop` re-matches guarded |
| agc_assembly | 398 | 3 | clean since #2779 |
| apex | 23 → 12 | 3 | try/catch/finally |
| assembly | 1213 | 3 | clean since #2779 |
| c | 10093 → 9310 | 3 | goto (reflection owns it); break/continue → boundaries (#2832) |
| cobol | 21549 → 10087 | 3 | END-IF/END-EVALUATE re-matches; bare PERFORM |
| cpp | 8346 → 8256 | 4 → 3 | catch; goto relocated |
| css | 774 | 3 | clean |
| csharp | 3941 → 3849 | 4 → 3 | try/catch/finally; goto (high_risk owns it) |
| dart | 6809 → 6729 | 3 | try/catch/finally |
| dockerfile | 91 → 88 | 3 | fi/esac/done/do; re-plant added the else arm |
| embedded_python | 772 → 588 | 3 | try/finally; with → boundaries (#2833) |
| fortran | 5457 → 4177 | 4 → 3 | END-rematches guarded; GOTO (high_risk); WHILE rides DO |
| go | 3552 → 3271 | 3 | goto, range relocated; break/continue/fallthrough → boundaries (#2832) |
| groovy | 552 → 533 | 3 | try/catch/finally |
| haskell | 252 → 174 | 3 | then/of; re-plant added a case |
| html | 11 | 3 | clean |
| java | 487 → 351 | 3 | try/catch/finally; break/continue → boundaries, `::` method-refs excluded (#2832/#2833); #8867: `catch` stays out (corollary 1), `&&`/`||` now count |
| javascript | 5235 → 4957 | 3 | try/catch/finally; break/continue → boundaries (#2832) |
| jcl | 81 → 52 | 3 | ENDIF; re-plant added a second IF |
| kotlin | 45 → 43 | 3 | try/catch/finally relocated; break/continue → boundaries (#2832) |
| livecode | 8329 → 4407 | 5 → 3 | then/while/until/times, throw, end-rematches; re-plant added a repeat |
| lua | 6090 → 3973 | 3 | then/do/until/in/goto; re-plant added a while; break → boundaries (#2832) |
| m4 | 50 | 3 | clean |
| makefile | — | 4 → 3 | endif; recipe-prefix run bounded (ReDoS) |
| matlab | 1078 → 1014 | 3 | try/catch |
| objective-c | 311 → 309 | 3 | @try/@catch/@finally; goto relocated; break/continue → boundaries (#2832) |
| perl | 8808 → 8771 | 3 | try/catch/finally/defer; goto relocated |
| php | 6365 → 6240 | 3 | try/catch/finally; goto relocated |
| powershell | 6400 → 5761 | 5 → 3 | try/catch/finally/trap/throw; trap plant body |
| python | 8371 → 7757 | 3 | try/finally; with → boundaries (#2833) |
| ruby | 207 → 132 | 4 → 3 | rescue/ensure; begin/retry relocated; break/next/redo → boundaries, bare `?` & `=>` fixed (#2832/#2833) |
| rust | 2749 | 3 | already contract-clean |
| scala | 2064 → 1850 | 3 | try/catch/finally/throw/then relocated |
| scheme | 4105 | 3 | clean |
| shell | 9737 → 3411 | 5 → 3 | then/fi/esac/done/do, test brackets; re-plant added else + while; break/continue → boundaries (#2832) |
| solidity | 69 | 3 | try/catch relocated; break/continue → boundaries, no corpus incidence (#2832) |
| sqlite | 161 → 45 | 5 → 3 | THEN/END relocated; one CASE = CASE + its arms |
| swift | 871 → 759 | 4 → 3 | catch/try/throws/defer/do; else anchored on `}`; C3 `.default` accessor dropped (#2859); #8895: optional `?`, `for` labels, enum `case` out |
| tcl | 2330 → 2124 | 4 → 3 | catch/try/trap/finally |
| typescript | 14879 → 14137 | 3 | try/catch/finally (+ safety mirror); break/continue → boundaries (#2832) |
| yacc | 93 | 3 | clean (`\|` is yacc's real alternation decision) |
| yaml | 0 | 3 | fi/esac/do/done; re-plant added the elif arm |
| zig | 25311 → 14157 | 3 | try/catch (zig safety owns both); break/continue → boundaries (#2832) |

Every rosetta cell above lands on its plant with no residue; the corpus
re-bless (keyword-rosetta, branch `rebless/gitgalaxy-2822-branch`) carries the
manifest moves, the re-plants, the retirement of
`branch-counts-non-decision-keywords`, `typescript-type-keywords-count-as-safety`,
`ada-end-if-branch-inflation` and `shell-test-brackets-in-branch`, and the
edits to `fortran-goto-dual-branch-highrisk` and `batch4-dual-keyword-overlaps`.

## JavaScript: optional chaining is not a decision (holdout, 2026-12-02)

`a?.b`, `a?.[i]` and `f?.()` choose no path and have no arms, so they are not a branch; `a ?? b` and the ternary are
(value selection, above). ECMAScript's optional-chaining punctuator is `?.` NOT followed by a digit, so `x ?.5 : 1` is a
ternary whose true arm is `.5` and counts once (#9931, #9932).
