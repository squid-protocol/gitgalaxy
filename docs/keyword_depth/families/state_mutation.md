<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `state_mutation`

Child issue #12191 (epic #12170). Contract status `stated`; doc `docs/state_mutation_rule_contract.md`.

> A statement that writes a new value into state that already exists

Owner rulings:

- 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS ALTER.
- 2026-12-29 (#12170): SQL SELECT INTO, DELETE and TRUNCATE write state and are sites, as INSERT and UPDATE are.

Group taxonomy: fixed 2026-12-28 by churn worker for #12191.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 102/120 (85%) | - | 12348 |
| 2026-12-29 | hidden | claude-opus | 5/14 (35%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 268/338 (79%) | 217/338 (64%) | 12484 |
| 2027-01-02 | first | gemini-4-neon-high | 41/59 (69%) | - | - |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 3 |
| acs | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 4 |
| ada | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| agc_assembly | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| apex | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 2 |
| assembly | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 7 |
| c | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 4 |
| clist | 2 | V4~ | 3/3 | 0/4 | 11 | 7 | 10 | 8 | 1 |
| cobol | 2 | V4~ | 7/8 | 0/4 | 28 | 20 | 33 | 15 | 3 |
| cpp | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 2 |
| crystal | 3 | V4~ | 8/10 | 0/3 | 14 | 13 | 20 | 7 | 3 |
| csharp | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 2 |
| dart | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| db2_sql | 2 | V4~ | 4/7 | 0/2 | 14 | 9 | 17 | 6 | 0 |
| dockerfile | 3 | V4~ | 0/1 | 0/3 | 5 | 4 | 2 | 7 | 2 |
| easytrieve | 2 | V4~ | 4/6 | 0/4 | 14 | 10 | 16 | 8 | 5 |
| elixir | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| embedded_python | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| erlang | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| fortran | 3 | V4~ | 5/8 | 1/4 | 13 | 12 | 17 | 8 | 9 |
| fsharp | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| go | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 2 |
| groovy | 3 | V4 | 8/10 | 0/3 | 14 | 13 | 20 | 7 | 2 |
| haskell | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| hcl | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| hlasm | 2 | V4~ | 3/10 | 0/3 | 14 | 13 | 20 | 7 | 14 |
| java | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 3 |
| javascript | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| jcl | 2 | V4~ | 2/8 | 0/4 | 24 | 25 | 33 | 16 | 25 |
| julia | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| kotlin | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| livecode | 3 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 1 |
| lua | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 3 |
| m4 | 3 | V3 | - | - | 13 | 0 | 9 | 4 | 4 |
| makefile | 3 | V4~ | 2/5 | 0/3 | 10 | 8 | 11 | 7 | 5 |
| matlab | 3 | V4~ | 6/7 | 1/3 | 13 | 10 | 16 | 7 | 2 |
| nim | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| objective-c | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| ocaml | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| perl | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| php | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| pli | 2 | V4~ | 6/8 | 0/3 | 14 | 11 | 18 | 7 | 5 |
| postgresql | 3 | V4~ | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| powershell | 3 | V4~ | 8/10 | 2/4 | 14 | 14 | 20 | 8 | 6 |
| python | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 2 |
| r | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| rexx | 2 | V4~ | 4/8 | 0/4 | 14 | 12 | 18 | 8 | 8 |
| ruby | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| rust | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| scala | 3 | V4 | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 1 |
| scheme | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| shell | 3 | V4~ | 8/9 | 0/4 | 11 | 13 | 16 | 8 | 1 |
| solidity | 3 | V4~ | 8/9 | 0/3 | 13 | 12 | 18 | 7 | 2 |
| sqlite | 3 | V4~ | 6/8 | 1/3 | 10 | 11 | 14 | 7 | 3 |
| swift | 1 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| tcl | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| typescript | 3 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| yacc | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| yaml | 3 | V3~ | - | - | 5 | 4 | 1 | 8 | 2 |
| zig | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| append | . | . | . | . | . | . | . | 1 | . | 1 | . | . |
| array | . | . | 1 | . | 1 | 1 | . | . | . | . | . | . |
| assignment | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | . | . | 1 | 1 |
| atomic | 1 | 1 | 1 | 1 | 1 | . | . | . | . | . | 1 | . |
| attribute | . | . | . | . | . | . | . | . | 1 | 1 | . | . |
| augmented | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| buffer | . | . | . | 1 | . | . | . | . | . | . | . | . |
| builder | . | . | 1 | . | 1 | . | . | . | . | . | . | . |
| clear | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| collection | . | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| compound | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| constant | 1 | . | 1 | 1 | 1 | . | . | . | . | . | . | . |
| declaration | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | . | . | 1 | 1 |
| default | . | . | . | . | . | 1 | . | . | 1 | . | . | . |
| deref | . | . | . | . | . | . | . | . | . | . | 1 | . |
| dict | . | . | . | . | . | . | . | . | 1 | . | . | . |
| expression | . | . | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | . |
| field | 1 | 1 | . | 1 | 1 | . | . | . | . | . | 1 | . |
| global | . | . | . | . | . | . | . | . | 1 | . | . | . |
| heap | . | . | . | . | . | . | . | . | 1 | . | . | . |
| import | . | . | . | . | . | . | . | . | 1 | . | 1 | . |
| increment | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | . | . | . |
| index | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | . | 1 | 1 | 1 |
| ivar | . | . | . | . | . | . | . | . | . | 1 | . | . |
| list | . | . | 1 | . | 1 | . | . | . | 1 | . | . | . |
| loop | . | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| map | . | . | . | 1 | 1 | 1 | . | . | . | . | 1 | . |
| memory | 1 | . | . | . | . | . | . | . | . | . | 1 | . |
| merge | . | . | . | . | . | . | . | . | . | 1 | . | . |
| object | . | . | . | . | . | 1 | . | . | . | . | . | . |
| pointer | 1 | 1 | . | 1 | . | . | . | . | . | . | . | . |
| property | . | . | 1 | . | . | 1 | 1 | 1 | . | . | . | 1 |
| queue | . | . | 1 | . | . | . | . | . | . | . | . | . |
| reflection | . | . | . | . | . | 1 | . | . | 1 | . | . | . |
| removal | . | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| return | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| set | . | . | . | . | . | 1 | . | . | 1 | . | . | 1 |
| slice | . | . | . | 1 | . | . | . | . | 1 | . | . | . |
| sort | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| splice | . | . | . | . | . | . | . | 1 | . | . | . | . |
| static | . | . | . | . | . | . | . | 1 | . | . | . | . |
| string | 1 | . | . | . | . | . | 1 | . | . | 1 | 1 | . |
| subscript | . | . | . | . | . | . | . | . | 1 | . | . | . |
| toggle | . | . | . | . | . | . | . | . | . | . | . | 1 |
| utility | . | . | . | . | 1 | . | . | . | . | . | . | . |
| vec | . | . | . | . | . | . | . | . | . | . | 1 | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `c-state_mutation-first-02` | first | compound | compound addition assignment | counted |
| `c-state_mutation-first-03` | first | increment | postfix increment operator | counted |
| `c-state_mutation-first-04` | first | pointer | pointer dereference assignment | counted |
| `c-state_mutation-first-05` | first | field | struct member write via pointer | counted |
| `c-state_mutation-first-06` | first | index | array element assignment | counted |
| `c-state_mutation-first-07` | first | memory | memcpy buffer write | missed |
| `c-state_mutation-first-08` | first | string | snprintf buffer write | missed |
| `c-state_mutation-first-09` | first | sort | in-place qsort | missed |
| `c-state_mutation-first-10` | first | atomic | atomic_store write | missed |
| `c-state_mutation-first-11` | first | declaration | new variable initialization | left alone |
| `c-state_mutation-first-12` | first | constant | new const local initialization | left alone |
| `c-state_mutation-first-13` | first | comparison | equality comparison | left alone |
| `c-state_mutation-first-14` | first | return | pure expression return | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `cpp-state_mutation-first-02` | first | compound | compound addition assignment | counted |
| `cpp-state_mutation-first-03` | first | increment | prefix increment operator | counted |
| `cpp-state_mutation-first-04` | first | field | object member assignment | counted |
| `cpp-state_mutation-first-05` | first | index | subscript element assignment | counted |
| `cpp-state_mutation-first-06` | first | pointer | pointer dereference assignment | counted |
| `cpp-state_mutation-first-07` | first | collection | vector push_back | counted |
| `cpp-state_mutation-first-08` | first | removal | map erase | counted |
| `cpp-state_mutation-first-09` | first | sort | in-place std::sort | missed |
| `cpp-state_mutation-first-10` | first | atomic | atomic store | missed |
| `cpp-state_mutation-first-11` | first | declaration | new variable initialization | left alone |
| `cpp-state_mutation-first-12` | first | loop | range-based for loop header | left alone |
| `cpp-state_mutation-first-13` | first | comparison | equality comparison | left alone |
| `cpp-state_mutation-first-14` | first | return | building and returning new string | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `csharp-state_mutation-first-02` | first | augmented | compound assignment | counted |
| `csharp-state_mutation-first-03` | first | increment | postfix increment | counted |
| `csharp-state_mutation-first-04` | first | property | property assignment | counted |
| `csharp-state_mutation-first-05` | first | index | indexer assignment | counted |
| `csharp-state_mutation-first-06` | first | list | List Add method | counted |
| `csharp-state_mutation-first-07` | first | queue | Queue Enqueue method | counted |
| `csharp-state_mutation-first-08` | first | builder | StringBuilder AppendLine method | missed |
| `csharp-state_mutation-first-09` | first | atomic | Interlocked.Increment mutation | counted |
| `csharp-state_mutation-first-10` | first | array | Array.Fill mutation | missed |
| `csharp-state_mutation-first-11` | first | declaration | new var declaration | left alone |
| `csharp-state_mutation-first-12` | first | constant | new const declaration | left alone |
| `csharp-state_mutation-first-13` | first | expression | non-mutating LINQ projection return | left alone |
| `csharp-state_mutation-first-14` | first | comparison | equality comparison | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `go-state_mutation-first-02` | first | augmented | compound assignment | counted |
| `go-state_mutation-first-03` | first | increment | increment statement | counted |
| `go-state_mutation-first-04` | first | field | struct field assignment | counted |
| `go-state_mutation-first-05` | first | map | map entry assignment | counted |
| `go-state_mutation-first-06` | first | index | slice element assignment | counted |
| `go-state_mutation-first-07` | first | pointer | pointer dereference assignment | counted |
| `go-state_mutation-first-08` | first | slice | builtin copy into slice | missed |
| `go-state_mutation-first-09` | first | atomic | atomic.AddInt64 mutation | counted |
| `go-state_mutation-first-10` | first | buffer | buffer WriteString method | missed |
| `go-state_mutation-first-11` | first | declaration | short variable declaration | left alone |
| `go-state_mutation-first-12` | first | constant | new const declaration | left alone |
| `go-state_mutation-first-13` | first | expression | non-mutating string trim return | left alone |
| `go-state_mutation-first-14` | first | comparison | equality comparison | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `java-state_mutation-first-02` | first | augmented | compound assignment | counted |
| `java-state_mutation-first-03` | first | increment | postfix increment | counted |
| `java-state_mutation-first-04` | first | field | field assignment | counted |
| `java-state_mutation-first-05` | first | array | array element assignment | counted |
| `java-state_mutation-first-06` | first | list | List add method | counted |
| `java-state_mutation-first-07` | first | map | Map put method | counted |
| `java-state_mutation-first-08` | first | builder | StringBuilder append method | missed |
| `java-state_mutation-first-09` | first | atomic | AtomicInteger incrementAndGet | counted |
| `java-state_mutation-first-10` | first | utility | Arrays.fill mutation | missed |
| `java-state_mutation-first-11` | first | declaration | new local variable declaration | left alone |
| `java-state_mutation-first-12` | first | constant | new final constant declaration | left alone |
| `java-state_mutation-first-13` | first | expression | non-mutating String replace return | false hit |
| `java-state_mutation-first-14` | first | comparison | equality comparison | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `javascript-state_mutation-first-02` | first | augmented | compound assignment | counted |
| `javascript-state_mutation-first-03` | first | increment | postfix increment | counted |
| `javascript-state_mutation-first-04` | first | property | property assignment | counted |
| `javascript-state_mutation-first-05` | first | index | computed index assignment | counted |
| `javascript-state_mutation-first-06` | first | array | Array push method | counted |
| `javascript-state_mutation-first-07` | first | object | Object.assign mutation | missed |
| `javascript-state_mutation-first-08` | first | map | Map set method | counted |
| `javascript-state_mutation-first-09` | first | set | Set add method | counted |
| `javascript-state_mutation-first-10` | first | reflection | Reflect.set mutation | counted |
| `javascript-state_mutation-first-11` | first | declaration | new const declaration | left alone |
| `javascript-state_mutation-first-12` | first | expression | object spread returning new value | left alone |
| `javascript-state_mutation-first-13` | first | comparison | strict equality comparison | left alone |
| `javascript-state_mutation-first-14` | first | default | parameter default value | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `kotlin-state_mutation-first-02` | first | property | property setter assignment | counted |
| `kotlin-state_mutation-first-03` | first | compound | compound addition assignment | counted |
| `kotlin-state_mutation-first-04` | first | increment | postfix increment operator | counted |
| `kotlin-state_mutation-first-05` | first | index | indexed element assignment | counted |
| `kotlin-state_mutation-first-06` | first | collection | MutableList add | counted |
| `kotlin-state_mutation-first-07` | first | removal | MutableMap remove | counted |
| `kotlin-state_mutation-first-08` | first | sort | in-place MutableList sort | counted |
| `kotlin-state_mutation-first-09` | first | clear | MutableCollection clear | counted |
| `kotlin-state_mutation-first-10` | first | string | StringBuilder append | missed |
| `kotlin-state_mutation-first-11` | first | declaration | new val declaration | left alone |
| `kotlin-state_mutation-first-12` | first | comparison | equality comparison | left alone |
| `kotlin-state_mutation-first-13` | first | return | building and returning mapped list | left alone |
| `kotlin-state_mutation-first-14` | first | loop | for loop header | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-state_mutation-first-01` | first | property | object property assignment | counted |
| `php-state_mutation-first-02` | first | static | static property assignment | counted |
| `php-state_mutation-first-03` | first | compound | compound addition assignment | counted |
| `php-state_mutation-first-04` | first | increment | postfix increment operator | counted |
| `php-state_mutation-first-05` | first | index | array element assignment | counted |
| `php-state_mutation-first-06` | first | append | array append operator | counted |
| `php-state_mutation-first-07` | first | removal | unset array element | counted |
| `php-state_mutation-first-08` | first | collection | array_push append | counted |
| `php-state_mutation-first-09` | first | sort | in-place sort | counted |
| `php-state_mutation-first-10` | first | splice | in-place array_splice | counted |
| `php-state_mutation-first-11` | first | comparison | strict equality comparison | left alone |
| `php-state_mutation-first-12` | first | return | building and returning mapped array | left alone |
| `php-state_mutation-first-13` | first | loop | foreach loop header | left alone |
| `php-state_mutation-first-14` | first | expression | pure arithmetic return | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-state_mutation-first-01` | first | augmented | augmented assignment | counted |
| `python-state_mutation-first-02` | first | attribute | attribute assignment | counted |
| `python-state_mutation-first-03` | first | subscript | subscript assignment | counted |
| `python-state_mutation-first-04` | first | slice | slice assignment | counted |
| `python-state_mutation-first-05` | first | global | global variable reassignment | counted |
| `python-state_mutation-first-06` | first | reflection | setattr builtin | missed |
| `python-state_mutation-first-07` | first | list | list append method | counted |
| `python-state_mutation-first-08` | first | dict | dict update method | counted |
| `python-state_mutation-first-09` | first | set | set add method | counted |
| `python-state_mutation-first-10` | first | heap | heapq heappush | missed |
| `python-state_mutation-first-11` | first | comparison | equality comparison | left alone |
| `python-state_mutation-first-12` | first | expression | non-mutating sorted return | left alone |
| `python-state_mutation-first-13` | first | import | module import | left alone |
| `python-state_mutation-first-14` | first | default | parameter default value | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-state_mutation-first-01` | first | ivar | instance variable assignment | counted |
| `ruby-state_mutation-first-02` | first | attribute | attribute writer assignment | counted |
| `ruby-state_mutation-first-03` | first | compound | compound addition assignment | counted |
| `ruby-state_mutation-first-04` | first | index | hash element assignment | counted |
| `ruby-state_mutation-first-05` | first | append | array shovel append | counted |
| `ruby-state_mutation-first-06` | first | removal | hash delete | counted |
| `ruby-state_mutation-first-07` | first | string | in-place string strip! | counted |
| `ruby-state_mutation-first-08` | first | sort | in-place array sort! | counted |
| `ruby-state_mutation-first-09` | first | merge | in-place hash merge! | counted |
| `ruby-state_mutation-first-10` | first | clear | collection clear | counted |
| `ruby-state_mutation-first-11` | first | comparison | equality comparison | left alone |
| `ruby-state_mutation-first-12` | first | return | building and returning mapped array | left alone |
| `ruby-state_mutation-first-13` | first | expression | non-mutating string strip | left alone |
| `ruby-state_mutation-first-14` | first | loop | each iteration without mutation | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `rust-state_mutation-first-02` | first | augmented | compound assignment | counted |
| `rust-state_mutation-first-03` | first | field | struct field assignment | counted |
| `rust-state_mutation-first-04` | first | index | index element assignment | counted |
| `rust-state_mutation-first-05` | first | deref | dereference assignment | counted |
| `rust-state_mutation-first-06` | first | vec | Vec push method | counted |
| `rust-state_mutation-first-07` | first | map | HashMap insert method | counted |
| `rust-state_mutation-first-08` | first | string | String push_str method | counted |
| `rust-state_mutation-first-09` | first | memory | std::mem::replace mutation | counted |
| `rust-state_mutation-first-10` | first | atomic | Atomic fetch_add mutation | counted |
| `rust-state_mutation-first-11` | first | declaration | new let binding declaration | left alone |
| `rust-state_mutation-first-12` | first | expression | non-mutating string transform return | left alone |
| `rust-state_mutation-first-13` | first | comparison | equality comparison | left alone |
| `rust-state_mutation-first-14` | first | import | use import declaration | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-state_mutation-first-01` | first | assignment | variable reassignment | counted |
| `swift-state_mutation-first-02` | first | property | property assignment | counted |
| `swift-state_mutation-first-03` | first | compound | compound addition assignment | counted |
| `swift-state_mutation-first-04` | first | index | subscript element assignment | counted |
| `swift-state_mutation-first-05` | first | collection | Array append | counted |
| `swift-state_mutation-first-06` | first | removal | Dictionary removeValue | missed |
| `swift-state_mutation-first-07` | first | sort | in-place Array sort | counted |
| `swift-state_mutation-first-08` | first | toggle | in-place Bool toggle | counted |
| `swift-state_mutation-first-09` | first | clear | Collection removeAll | counted |
| `swift-state_mutation-first-10` | first | set | Set insert | counted |
| `swift-state_mutation-first-11` | first | declaration | new let declaration | left alone |
| `swift-state_mutation-first-12` | first | comparison | equality comparison | left alone |
| `swift-state_mutation-first-13` | first | return | building and returning sorted array | left alone |
| `swift-state_mutation-first-14` | first | loop | for-in loop header | left alone |


1,162 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/state_mutation.json`.
