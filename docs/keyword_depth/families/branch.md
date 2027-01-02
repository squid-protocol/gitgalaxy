<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `branch`

Child issue #12183 (epic #12170). Contract status `stated`; doc `docs/branch_rule_contract.md`.

> A keyword or operator that opens a runtime choice between control-flow paths: the choosing construct or one of its alternative arms

Owner rulings:

- 2026-12-29 (#12170): JCL COND= decides whether a step runs and is a site, beside safety or safety_bypasses.
- 2026-12-29 (#12170): a loop jump (break, continue, next, last, ITERATE) chooses no path itself and is not a site; the condition that guards it is.
- 2026-12-31 (#12183): safe navigation (?.), compile-time selection (#if, if constexpr, _Generic) and unconditional loops (for (;;), loop {) are not sites; a loop with a written condition, including while (true), is.

Group taxonomy: fixed 2026-12-27 by churn worker for #12183.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 96/96 (100%) | - | 12310 |
| 2026-12-27 | hidden | gemini-4-neon-high | 95/95 (100%) | 95/95 (100%) | 12320 |
| 2026-12-29 | hidden | claude-opus | 14/19 (73%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 259/277 (93%) | 241/277 (87%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 3 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 7/7 | 1/4 | 11 | 11 | 14 | 8 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| clist | 2 | V4~ | 5/5 | 1/3 | 9 | 8 | 10 | 7 | 2 |
| cobol | 2 | V4~ | 7/7 | 0/4 | 25 | 25 | 34 | 16 | 1 |
| cpp | 1 | V4 | 8/8 | 0/4 | 11 | 12 | 15 | 8 | 1 |
| crystal | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| csharp | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| css | 3 | V3~ | - | - | 7 | 4 | 3 | 8 | 0 |
| dart | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| db2_sql | 2 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| dockerfile | 3 | V4~ | 4/6 | 0/3 | 9 | 9 | 11 | 7 | 3 |
| easytrieve | 2 | V4~ | 3/3 | 1/3 | 8 | 6 | 7 | 7 | 2 |
| elixir | 3 | V4~ | 7/8 | 0/4 | 11 | 12 | 15 | 8 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 3/5 | 0/3 | 10 | 8 | 11 | 7 | 4 |
| fortran | 3 | V4~ | 8/8 | 0/4 | 11 | 12 | 15 | 8 | 0 |
| fsharp | 3 | V4~ | 7/7 | 1/4 | 9 | 11 | 12 | 8 | 1 |
| go | 1 | V4 | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| groovy | 3 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| haskell | 3 | V4~ | 4/5 | 0/4 | 9 | 9 | 10 | 8 | 2 |
| hcl | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| hlasm | 2 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| html | 3 | V4~ | 6/7 | 0/4 | 13 | 11 | 16 | 8 | 2 |
| java | 1 | V4 | 8/8 | 0/4 | 11 | 12 | 15 | 8 | 0 |
| javascript | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| jcl | 2 | V4~ | 3/3 | 0/3 | 20 | 19 | 24 | 15 | 1 |
| julia | 3 | V4~ | 4/5 | 0/4 | 8 | 9 | 9 | 8 | 1 |
| kotlin | 1 | V4 | 7/7 | 0/4 | 10 | 11 | 13 | 8 | 0 |
| livecode | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| lua | 3 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 5 |
| matlab | 3 | V4~ | 4/4 | 0/4 | 9 | 8 | 9 | 8 | 0 |
| nim | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| objective-c | 3 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| ocaml | 3 | V4~ | 6/6 | 0/4 | 9 | 10 | 11 | 8 | 0 |
| perl | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| php | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| pli | 2 | V4~ | 5/5 | 0/4 | 10 | 9 | 11 | 8 | 0 |
| postgresql | 3 | V4~ | 3/3 | 0/4 | 10 | 7 | 9 | 8 | 0 |
| powershell | 3 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| python | 1 | V4 | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| r | 3 | V4~ | 6/7 | 0/4 | 9 | 11 | 12 | 8 | 1 |
| rexx | 2 | V4~ | 6/6 | 0/3 | 10 | 9 | 12 | 7 | 0 |
| ruby | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| rust | 1 | V4 | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| scala | 3 | V4~ | 7/7 | 0/4 | 10 | 11 | 13 | 8 | 0 |
| scheme | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| shell | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 4 |
| solidity | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| sqlite | 3 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| swift | 1 | V4 | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| tcl | 3 | V4~ | 6/7 | 0/4 | 11 | 11 | 14 | 8 | 2 |
| typescript | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 6/8 | 0/3 | 11 | 11 | 15 | 7 | 2 |
| zig | 3 | V4~ | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| boolean | 1 | 1 | . | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 |
| coalesce | . | . | . | . | . | . | 1 | 2 | . | . | . | 1 |
| comprehension | . | . | . | . | . | . | . | . | 2 | . | . | . |
| conditional | 5 | 5 | 3 | 5 | 3 | 3 | 4 | 4 | 3 | 9 | 7 | 6 |
| exception | . | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 |
| guard | . | . | . | . | . | . | . | . | . | . | . | 1 |
| literal | 1 | . | . | 1 | . | . | . | . | 1 | . | 1 | . |
| loop | 6 | 9 | 9 | 7 | 9 | 11 | 6 | 7 | 7 | 7 | 7 | 6 |
| match | . | . | . | . | . | . | . | 1 | 1 | 1 | 1 | . |
| multiway | 2 | 1 | 2 | 3 | 1 | 1 | 1 | 2 | 1 | 2 | 1 | 1 |
| optional | . | . | 1 | . | . | 1 | 1 | 1 | . | 1 | . | 1 |
| propagation | . | . | . | . | . | . | . | . | . | . | 2 | . |
| select | . | . | . | 1 | . | . | . | . | . | . | . | . |
| stdlib | 1 | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 2 | 1 |
| switch | 1 | 1 | 2 | 2 | 2 | 1 | 2 | 1 | . | 1 | . | 1 |
| ternary | 2 | 2 | 2 | . | 3 | 2 | . | 2 | 3 | 2 | . | 2 |
| transfer | 1 | . | . | 1 | . | . | . | . | . | . | . | . |
| type | . | . | 1 | . | 1 | . | . | 1 | . | . | . | . |
| value_selection | . | 1 | 4 | . | 1 | 4 | 3 | 5 | 1 | 2 | 1 | 3 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-branch-first-01` | first | conditional | if statement | counted |
| `c-branch-first-02` | first | multiway | switch statement | counted |
| `c-branch-first-03` | first | loop | while loop | counted |
| `c-branch-first-04` | first | loop | do-while loop | counted |
| `c-branch-first-05` | first | loop | for loop | counted |
| `c-branch-first-06` | first | ternary | ternary conditional operator | counted |
| `c-branch-first-07` | first | conditional | preprocessor conditional | left alone |
| `c-branch-first-08` | first | conditional | logical and operator | left alone |
| `c-branch-first-09` | first | multiway | compile-time _Generic selection | left alone |
| `c-branch-first-10` | first | conditional | unconditional goto jump | left alone |
| `c-branch-holdout-01` | holdout | conditional | if statement | counted |
| `c-branch-holdout-02` | holdout | loop | while loop | counted |
| `c-branch-holdout-03` | holdout | loop | do-while loop | counted |
| `c-branch-holdout-04` | holdout | loop | for loop | counted |
| `c-branch-holdout-05` | holdout | ternary | ternary conditional operator | counted |
| `c-branch-holdout-06` | holdout | switch | switch statement | counted |
| `c-branch-holdout-07` | holdout | boolean | logical AND and OR operators | left alone |
| `c-branch-holdout-08` | holdout | transfer | goto jump statement | left alone |
| `c-branch-holdout-09` | holdout | stdlib | bsearch library call | left alone |
| `c-branch-holdout-10` | holdout | literal | branch keywords in string and identifier | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-branch-first-01` | first | conditional | if statement | counted |
| `cpp-branch-first-02` | first | multiway | switch statement | counted |
| `cpp-branch-first-03` | first | loop | while loop | counted |
| `cpp-branch-first-04` | first | loop | do-while loop | counted |
| `cpp-branch-first-05` | first | loop | for loop | counted |
| `cpp-branch-first-06` | first | loop | range-based for loop | counted |
| `cpp-branch-first-07` | first | ternary | ternary conditional operator | counted |
| `cpp-branch-first-08` | first | conditional | constexpr if statement | false hit |
| `cpp-branch-first-09` | first | conditional | try-catch block | left alone |
| `cpp-branch-first-10` | first | value_selection | optional value_or call | left alone |
| `cpp-branch-first-11` | first | loop | std::for_each algorithm | left alone |
| `cpp-branch-holdout-01` | holdout | conditional | if statement | counted |
| `cpp-branch-holdout-02` | holdout | conditional | if statement with initializer | counted |
| `cpp-branch-holdout-03` | holdout | loop | while loop | counted |
| `cpp-branch-holdout-04` | holdout | loop | do-while loop | counted |
| `cpp-branch-holdout-05` | holdout | loop | for loop | counted |
| `cpp-branch-holdout-06` | holdout | loop | range-based for loop | counted |
| `cpp-branch-holdout-07` | holdout | ternary | ternary conditional operator | counted |
| `cpp-branch-holdout-08` | holdout | switch | switch statement | counted |
| `cpp-branch-holdout-09` | holdout | exception | try-catch exception block | left alone |
| `cpp-branch-holdout-10` | holdout | stdlib | optional value_or call | left alone |
| `cpp-branch-holdout-11` | holdout | stdlib | std::for_each library loop | left alone |
| `cpp-branch-holdout-12` | holdout | boolean | alternative logical operator keywords | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-branch-first-01` | first | conditional | if statement | counted |
| `csharp-branch-first-02` | first | multiway | switch statement | counted |
| `csharp-branch-first-03` | first | multiway | switch expression | counted |
| `csharp-branch-first-04` | first | loop | for loop | counted |
| `csharp-branch-first-05` | first | loop | foreach loop | counted |
| `csharp-branch-first-06` | first | loop | while loop | counted |
| `csharp-branch-first-07` | first | loop | do while loop | counted |
| `csharp-branch-first-08` | first | ternary | ternary conditional operator | counted |
| `csharp-branch-first-09` | first | value_selection | null-coalescing operator | counted |
| `csharp-branch-first-10` | first | value_selection | null-coalescing assignment | counted |
| `csharp-branch-first-11` | first | value_selection | null-conditional navigation | left alone |
| `csharp-branch-first-12` | first | value_selection | nullable value type | left alone |
| `csharp-branch-first-13` | first | conditional | preprocessor conditional directive | false hit |
| `csharp-branch-first-14` | first | loop | linq where filter call | left alone |
| `csharp-branch-holdout-01` | holdout | conditional | if statement | counted |
| `csharp-branch-holdout-02` | holdout | ternary | ternary conditional operator | counted |
| `csharp-branch-holdout-03` | holdout | switch | switch statement | counted |
| `csharp-branch-holdout-04` | holdout | switch | switch expression | counted |
| `csharp-branch-holdout-05` | holdout | loop | classic for loop | counted |
| `csharp-branch-holdout-06` | holdout | loop | foreach loop | counted |
| `csharp-branch-holdout-07` | holdout | loop | while loop | counted |
| `csharp-branch-holdout-08` | holdout | loop | do-while loop | counted |
| `csharp-branch-holdout-09` | holdout | type | nullable value type | left alone |
| `csharp-branch-holdout-10` | holdout | optional | null-conditional operator | left alone |
| `csharp-branch-holdout-11` | holdout | exception | try-catch handler | left alone |
| `csharp-branch-holdout-12` | holdout | stdlib | list ForEach call | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-branch-first-01` | first | conditional | if statement | counted |
| `go-branch-first-02` | first | multiway | expression switch statement | counted |
| `go-branch-first-03` | first | multiway | type switch statement | counted |
| `go-branch-first-04` | first | multiway | select channel statement | counted |
| `go-branch-first-05` | first | loop | three-clause for loop | counted |
| `go-branch-first-06` | first | loop | condition-only for loop | counted |
| `go-branch-first-07` | first | loop | for range loop | counted |
| `go-branch-first-08` | first | loop | unconditional infinite for loop | left alone |
| `go-branch-first-09` | first | conditional | boolean and with negation | left alone |
| `go-branch-first-10` | first | conditional | unconditional return statement | left alone |
| `go-branch-first-11` | first | conditional | branch keywords in string literal | left alone |
| `go-branch-holdout-01` | holdout | conditional | if statement | counted |
| `go-branch-holdout-02` | holdout | loop | three-clause for loop | counted |
| `go-branch-holdout-03` | holdout | loop | condition-only for loop | counted |
| `go-branch-holdout-04` | holdout | loop | for-range loop | counted |
| `go-branch-holdout-05` | holdout | switch | expression switch statement | counted |
| `go-branch-holdout-06` | holdout | switch | type switch statement | counted |
| `go-branch-holdout-07` | holdout | select | channel select statement | counted |
| `go-branch-holdout-08` | holdout | boolean | logical boolean operators | left alone |
| `go-branch-holdout-09` | holdout | transfer | unconditional goto statement | left alone |
| `go-branch-holdout-10` | holdout | literal | keywords in string literal | left alone |
| `go-branch-holdout-11` | holdout | stdlib | stdlib bytes.Map call | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-branch-first-01` | first | conditional | if statement | counted |
| `java-branch-first-02` | first | multiway | switch statement | counted |
| `java-branch-first-03` | first | loop | classic for loop | counted |
| `java-branch-first-04` | first | loop | enhanced for loop | counted |
| `java-branch-first-05` | first | loop | while loop | counted |
| `java-branch-first-06` | first | loop | do while loop | counted |
| `java-branch-first-07` | first | ternary | ternary conditional operator | counted |
| `java-branch-first-08` | first | ternary | generic wildcard type | left alone |
| `java-branch-first-09` | first | value_selection | optional orElse call | left alone |
| `java-branch-first-10` | first | loop | iterable forEach method | left alone |
| `java-branch-first-11` | first | conditional | try catch block | left alone |
| `java-branch-holdout-01` | holdout | conditional | if statement | counted |
| `java-branch-holdout-02` | holdout | ternary | ternary conditional operator | counted |
| `java-branch-holdout-03` | holdout | switch | switch statement | counted |
| `java-branch-holdout-04` | holdout | switch | switch expression | counted |
| `java-branch-holdout-05` | holdout | loop | classic for loop | counted |
| `java-branch-holdout-06` | holdout | loop | enhanced for-each loop | counted |
| `java-branch-holdout-07` | holdout | loop | while loop | counted |
| `java-branch-holdout-08` | holdout | loop | do-while loop | counted |
| `java-branch-holdout-09` | holdout | type | wildcard generic type | left alone |
| `java-branch-holdout-10` | holdout | exception | try-catch handler | left alone |
| `java-branch-holdout-11` | holdout | boolean | logical boolean operators | left alone |
| `java-branch-holdout-12` | holdout | stdlib | collection forEach call | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-branch-first-01` | first | conditional | if statement | counted |
| `javascript-branch-first-02` | first | multiway | switch statement | counted |
| `javascript-branch-first-03` | first | loop | classic for loop | counted |
| `javascript-branch-first-04` | first | loop | for of loop | counted |
| `javascript-branch-first-05` | first | loop | for in loop | counted |
| `javascript-branch-first-06` | first | loop | while loop | counted |
| `javascript-branch-first-07` | first | loop | do while loop | counted |
| `javascript-branch-first-08` | first | ternary | ternary conditional operator | counted |
| `javascript-branch-first-09` | first | value_selection | nullish coalescing operator | counted |
| `javascript-branch-first-10` | first | value_selection | nullish coalescing assignment | counted |
| `javascript-branch-first-11` | first | value_selection | optional chaining operator | left alone |
| `javascript-branch-first-12` | first | value_selection | logical or assignment | left alone |
| `javascript-branch-first-13` | first | loop | array filter method | left alone |
| `javascript-branch-first-14` | first | conditional | try catch block | left alone |
| `javascript-branch-holdout-01` | holdout | conditional | if statement | counted |
| `javascript-branch-holdout-02` | holdout | ternary | ternary conditional operator | counted |
| `javascript-branch-holdout-03` | holdout | switch | switch statement | counted |
| `javascript-branch-holdout-04` | holdout | loop | C-style for loop | counted |
| `javascript-branch-holdout-05` | holdout | loop | for-of loop | counted |
| `javascript-branch-holdout-06` | holdout | loop | for-in loop | counted |
| `javascript-branch-holdout-07` | holdout | loop | while loop | counted |
| `javascript-branch-holdout-08` | holdout | loop | do-while loop | counted |
| `javascript-branch-holdout-09` | holdout | optional | optional chaining operator | left alone |
| `javascript-branch-holdout-10` | holdout | boolean | logical boolean operators | left alone |
| `javascript-branch-holdout-11` | holdout | exception | try-catch handler | left alone |
| `javascript-branch-holdout-12` | holdout | stdlib | array filter and map | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-branch-first-01` | first | conditional | if statement | counted |
| `kotlin-branch-first-02` | first | multiway | when statement | counted |
| `kotlin-branch-first-03` | first | loop | for loop | counted |
| `kotlin-branch-first-04` | first | loop | while loop | counted |
| `kotlin-branch-first-05` | first | loop | do-while loop | counted |
| `kotlin-branch-first-06` | first | value_selection | elvis operator | counted |
| `kotlin-branch-first-07` | first | value_selection | safe call operator | left alone |
| `kotlin-branch-first-08` | first | value_selection | nullable type annotation | left alone |
| `kotlin-branch-first-09` | first | conditional | collection filter call | left alone |
| `kotlin-branch-first-10` | first | conditional | logical or operator | left alone |
| `kotlin-branch-holdout-01` | holdout | conditional | if statement | counted |
| `kotlin-branch-holdout-02` | holdout | switch | when statement with subject | counted |
| `kotlin-branch-holdout-03` | holdout | switch | subjectless when statement | counted |
| `kotlin-branch-holdout-04` | holdout | loop | while loop | counted |
| `kotlin-branch-holdout-05` | holdout | loop | do-while loop | counted |
| `kotlin-branch-holdout-06` | holdout | loop | for-in loop | counted |
| `kotlin-branch-holdout-07` | holdout | coalesce | Elvis operator | counted |
| `kotlin-branch-holdout-08` | holdout | optional | safe call operator and nullable type | left alone |
| `kotlin-branch-holdout-09` | holdout | exception | try-catch exception block | left alone |
| `kotlin-branch-holdout-10` | holdout | stdlib | stdlib filter and forEach calls | left alone |
| `kotlin-branch-holdout-11` | holdout | boolean | logical operators in return | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-branch-first-01` | first | conditional | if statement | counted |
| `php-branch-first-02` | first | multiway | switch statement | counted |
| `php-branch-first-03` | first | multiway | match expression | counted |
| `php-branch-first-04` | first | loop | while loop | counted |
| `php-branch-first-05` | first | loop | for loop | counted |
| `php-branch-first-06` | first | loop | foreach loop | counted |
| `php-branch-first-07` | first | ternary | ternary conditional operator | counted |
| `php-branch-first-08` | first | value_selection | elvis operator | counted |
| `php-branch-first-09` | first | value_selection | null coalescing operator | counted |
| `php-branch-first-10` | first | value_selection | null coalescing assignment | counted |
| `php-branch-first-11` | first | value_selection | nullsafe property access | left alone |
| `php-branch-first-12` | first | value_selection | nullable type hint | left alone |
| `php-branch-first-13` | first | conditional | array_filter function call | left alone |
| `php-branch-first-14` | first | conditional | keywords inside string literal | left alone |
| `php-branch-holdout-01` | holdout | conditional | if statement | counted |
| `php-branch-holdout-02` | holdout | loop | while loop | counted |
| `php-branch-holdout-03` | holdout | loop | do-while loop | counted |
| `php-branch-holdout-04` | holdout | loop | for loop | counted |
| `php-branch-holdout-05` | holdout | loop | foreach loop | counted |
| `php-branch-holdout-06` | holdout | switch | switch statement | counted |
| `php-branch-holdout-07` | holdout | match | match expression | counted |
| `php-branch-holdout-08` | holdout | ternary | ternary conditional operator | counted |
| `php-branch-holdout-09` | holdout | coalesce | null-coalescing operator | counted |
| `php-branch-holdout-10` | holdout | coalesce | null-coalescing assignment operator | counted |
| `php-branch-holdout-11` | holdout | optional | nullsafe operator | left alone |
| `php-branch-holdout-12` | holdout | exception | try-catch exception block | left alone |
| `php-branch-holdout-13` | holdout | stdlib | array_filter library call | left alone |
| `php-branch-holdout-14` | holdout | type | nullable parameter type | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-branch-first-01` | first | conditional | if statement | counted |
| `python-branch-first-02` | first | multiway | match case statement | counted |
| `python-branch-first-03` | first | loop | for loop | counted |
| `python-branch-first-04` | first | loop | async for loop | counted |
| `python-branch-first-05` | first | loop | while loop | counted |
| `python-branch-first-06` | first | loop | list comprehension for | counted |
| `python-branch-first-07` | first | ternary | conditional expression | counted |
| `python-branch-first-08` | first | value_selection | boolean or fallback | left alone |
| `python-branch-first-09` | first | conditional | try except block | left alone |
| `python-branch-first-10` | first | loop | filter builtin call | left alone |
| `python-branch-first-11` | first | ternary | keywords inside string literal | left alone |
| `python-branch-holdout-01` | holdout | conditional | if statement | counted |
| `python-branch-holdout-02` | holdout | ternary | conditional expression | counted |
| `python-branch-holdout-03` | holdout | loop | for-in loop | counted |
| `python-branch-holdout-04` | holdout | loop | while loop | counted |
| `python-branch-holdout-05` | holdout | match | match-case statement | counted |
| `python-branch-holdout-06` | holdout | comprehension | list comprehension | counted |
| `python-branch-holdout-07` | holdout | comprehension | generator expression | counted |
| `python-branch-holdout-08` | holdout | boolean | boolean operators | left alone |
| `python-branch-holdout-09` | holdout | exception | try-except handler | left alone |
| `python-branch-holdout-10` | holdout | stdlib | stdlib filter call | left alone |
| `python-branch-holdout-11` | holdout | literal | keywords in string literal | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-branch-first-01` | first | conditional | if statement | counted |
| `ruby-branch-first-02` | first | conditional | postfix if modifier | counted |
| `ruby-branch-first-03` | first | conditional | unless statement | counted |
| `ruby-branch-first-04` | first | conditional | postfix unless modifier | counted |
| `ruby-branch-first-05` | first | multiway | case-when statement | counted |
| `ruby-branch-first-06` | first | multiway | pattern-matching case-in | counted |
| `ruby-branch-first-07` | first | loop | while loop | counted |
| `ruby-branch-first-08` | first | loop | until loop | counted |
| `ruby-branch-first-09` | first | loop | for-in loop | counted |
| `ruby-branch-first-10` | first | ternary | ternary conditional operator | counted |
| `ruby-branch-first-11` | first | value_selection | safe navigation operator | left alone |
| `ruby-branch-first-12` | first | value_selection | logical or-assignment | left alone |
| `ruby-branch-first-13` | first | conditional | begin-rescue block | left alone |
| `ruby-branch-first-14` | first | loop | unconditional loop call | left alone |
| `ruby-branch-holdout-01` | holdout | conditional | if statement | counted |
| `ruby-branch-holdout-02` | holdout | conditional | modifier if statement | counted |
| `ruby-branch-holdout-03` | holdout | conditional | unless statement | counted |
| `ruby-branch-holdout-04` | holdout | conditional | modifier unless statement | counted |
| `ruby-branch-holdout-05` | holdout | ternary | ternary conditional operator | counted |
| `ruby-branch-holdout-06` | holdout | loop | while loop | counted |
| `ruby-branch-holdout-07` | holdout | loop | until loop | counted |
| `ruby-branch-holdout-08` | holdout | loop | for-in loop | counted |
| `ruby-branch-holdout-09` | holdout | switch | case-when statement | counted |
| `ruby-branch-holdout-10` | holdout | match | case-in pattern matching | counted |
| `ruby-branch-holdout-11` | holdout | optional | safe navigation operator | left alone |
| `ruby-branch-holdout-12` | holdout | exception | begin-rescue exception block | left alone |
| `ruby-branch-holdout-13` | holdout | stdlib | Enumerable select call | left alone |
| `ruby-branch-holdout-14` | holdout | boolean | logical operators and predicate method | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-branch-first-01` | first | conditional | if expression | counted |
| `rust-branch-first-02` | first | conditional | if let pattern conditional | counted |
| `rust-branch-first-03` | first | conditional | let else diverging binding | counted |
| `rust-branch-first-04` | first | multiway | match expression | counted |
| `rust-branch-first-05` | first | loop | for in loop | counted |
| `rust-branch-first-06` | first | loop | while loop | counted |
| `rust-branch-first-07` | first | loop | while let loop | counted |
| `rust-branch-first-08` | first | propagation | try question-mark operator | counted |
| `rust-branch-first-09` | first | loop | unconditional loop keyword | left alone |
| `rust-branch-first-10` | first | value_selection | option unwrap_or call | left alone |
| `rust-branch-first-11` | first | propagation | unsized trait bound | left alone |
| `rust-branch-first-12` | first | conditional | compile-time cfg attribute | left alone |
| `rust-branch-holdout-01` | holdout | conditional | if statement | counted |
| `rust-branch-holdout-02` | holdout | conditional | if-let pattern conditional | counted |
| `rust-branch-holdout-03` | holdout | conditional | let-else diverging binding | counted |
| `rust-branch-holdout-04` | holdout | match | match expression | counted |
| `rust-branch-holdout-05` | holdout | loop | for-in loop | counted |
| `rust-branch-holdout-06` | holdout | loop | while loop | counted |
| `rust-branch-holdout-07` | holdout | loop | while-let pattern loop | counted |
| `rust-branch-holdout-08` | holdout | boolean | logical boolean operators | left alone |
| `rust-branch-holdout-09` | holdout | stdlib | iterator filter method | left alone |
| `rust-branch-holdout-10` | holdout | stdlib | Option unwrap_or call | left alone |
| `rust-branch-holdout-11` | holdout | literal | keywords in string literal | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-branch-first-01` | first | conditional | if statement | counted |
| `swift-branch-first-02` | first | conditional | guard statement | counted |
| `swift-branch-first-03` | first | multiway | switch statement | counted |
| `swift-branch-first-04` | first | loop | for-in loop | counted |
| `swift-branch-first-05` | first | loop | while loop | counted |
| `swift-branch-first-06` | first | loop | repeat-while loop | counted |
| `swift-branch-first-07` | first | ternary | ternary conditional operator | counted |
| `swift-branch-first-08` | first | value_selection | nil-coalescing operator | counted |
| `swift-branch-first-09` | first | value_selection | optional chaining operator | left alone |
| `swift-branch-first-10` | first | value_selection | optional type annotation | left alone |
| `swift-branch-first-11` | first | conditional | conditional compilation directive | left alone |
| `swift-branch-first-12` | first | conditional | sequence filter call | left alone |
| `swift-branch-holdout-01` | holdout | conditional | if statement | counted |
| `swift-branch-holdout-02` | holdout | conditional | if-let optional binding | counted |
| `swift-branch-holdout-03` | holdout | guard | guard statement | counted |
| `swift-branch-holdout-04` | holdout | switch | switch statement | counted |
| `swift-branch-holdout-05` | holdout | loop | while loop | counted |
| `swift-branch-holdout-06` | holdout | loop | repeat-while loop | counted |
| `swift-branch-holdout-07` | holdout | loop | for-in loop | counted |
| `swift-branch-holdout-08` | holdout | ternary | ternary conditional operator | counted |
| `swift-branch-holdout-09` | holdout | coalesce | nil-coalescing operator | counted |
| `swift-branch-holdout-10` | holdout | optional | optional chaining and optional type | left alone |
| `swift-branch-holdout-11` | holdout | exception | do-try-catch error handling | left alone |
| `swift-branch-holdout-12` | holdout | stdlib | Sequence filter and map calls | left alone |
| `swift-branch-holdout-13` | holdout | boolean | logical operators in return | left alone |


961 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/branch.json`.
