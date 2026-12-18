# TypeScript call-edge precision audit (#11157, third language)

Question: when the engine draws a **confident** cross-file call edge in TypeScript (`fcall_data`, steps `class`,
`qualified`, `typed`, `file`, `import`, `unique`, `proximate`), does it point at the function that is really called?
Recall is out of scope. One language per PR; earlier ones are Java ([java_call_precision_audit.md](java_call_precision_audit.md))
and Python ([python_call_precision_audit.md](python_call_precision_audit.md)), same method.

## Method, and what it can and cannot claim

* Corpora (outside every burned set), shallow clones scanned with `galaxyscope --db-only` and
  `GITGALAXY_DISABLE_GIT_HISTORY=1`: `nestjs/nest` @ `5c944ceeb8ed`, `sindresorhus/got` @ `4167819633e1`,
  `colinhacks/zod` @ `e3309646b916`.
* Population: `fcall_data` rows with both ends resolved, `dst_file != src_file`, confident step. nest 4,889 rows
  (`import` 3,376, `typed` 999, `class` 274, `qualified` 237, `unique` 3), got 268 (`import` 245, `typed` 23), zod 3,225
  (`import` 3,002, `typed` 213, `qualified` 9, `unique` 1). **No `file` or `proximate` row exists** in these repos, and
  `unique` has 4 sampled rows, so those steps are unmeasured or thin. `receiver`, `unseen` and `nearest` are
  *ambiguous* by `RESOLUTION_OF_STEP` and out of scope.
* Sample: 145 rows (150 asked; the `unique` and `class` pools ran out), seeded (11157), round-robin over resolution
  step. Two strata: **common** (callee name is also a Node / framework method name: `get set write once on emit
  parse close create ...`; 65 rows) and **general** (80). Strata are oversampled, so the table is **not** a population rate.
* Labels: the reader opened each call site and, where the receiver was not obvious, the caller's body, and decided
  *target* (the engine's callee), *external* (Node core or a dependency) or *other* (a different in-repo function, or the
  "call" is not a call). No row was left undecidable.
* **Limits.** One reader, not blind: the engine's target was visible, the step was not read first. No second reader, so
  no agreement figure. The issue's two-reader blind protocol is **not** met; read this as a measured lead. Three
  repos is few: **got alone gives 19 of the 23 external edges** (its tests build Node servers and streams), so the
  per-repo spread is wide (zod 100%, got 46%). "target" for `receiver.method()` means the method exists on the engine's
  class and the receiver is of that class or a subclass; I did not run the code. Decorator rows (7, 45, 60, 111) were
  judged by the decorator's name, as the decorator line was not in the caller's body. Intervals are Wilson 95%.
* Sheet: `typescript_call_precision_audit_sheet.csv` (all 145 rows with call site, engine target, label).

## Result

| slice | rows | correct | precision | 95% interval | external | other |
|---|---|---|---|---|---|---|
| all | 145 | 117 | 81% | 74-86% | 23 | 5 |
| step `class` | 14 | 12 | 86% | 60-96% | 1 | 1 |
| step `qualified` | 18 | 18 | 100% | 82-100% | 0 | 0 |
| step `typed` | 47 | 46 | 98% | 89-100% | 1 | 0 |
| step `import` | 62 | 40 | 65% | 52-75% | 21 | 1 |
| step `unique` | 4 | 1 | 25% | 5-70% | 0 | 3 |
| common names, all steps | 65 | 44 | 68% | 56-78% | 19 | 2 |
| general names, all steps | 80 | 73 | 91% | 83-96% | 4 | 3 |
| common names, step `import` | 33 | 15 | 45% | 30-62% | 17 | 1 |
| general names, step `import` | 29 | 25 | 86% | 69-95% | 4 | 0 |
| nest | 55 | 46 | 84% | 72-91% | 4 | 5 |
| got | 35 | 16 | 46% | 30-62% | 19 | 0 |
| zod | 55 | 55 | 100% | 93-100% | 0 | 0 |

(Call kind is not split: the classifier of #11136 is not in yet.)

Of the 28 false edges, **23 go to an external target** (82%) and 21 of those are `import`-step edges to a common name,
mostly an `EventEmitter` / stream method (`once` 14 rows, `write`, `pipe`, `on`) linked to got's or nest's own
`once`/`write`/`pipe`/`on`. The `import` step is again where the loss is (62 rows, 22 wrong); `qualified` and `typed`
had one false edge in 65 rows. The 5 "other" rows are: two local arrow functions (`const visit = ...; visit(child)`)
linked to another file's `visit` by the `unique` step (rows 9, 12), a method *definition* whose body calls a library
method of the same name (rows 135, 136, not reproduced, see below), and `context.client.close()` linked to
`ClientGrpc.close` where the receiver is the `ClientProxy` base (row 109).

## False-edge mechanisms (each is a catalog `gap` case, "false edge today")

| case | mechanism | rows | issue |
|---|---|---|---|
| `CALL-TS-133` | a method on a Node stream or socket built in the function (`new PassThrough()`, `net`, `http.get(..).once`) links to a same-named method of a repo class the file imports | 5, 15, 18, 23, 62, 72, 73, 84, 89, 91, 104, 106, 110, 119, 142 | #10711 |
| `CALL-TS-134` | a method on the response parameter of a Node `http` callback (`response.write`, `.once`, `.json`) links to a same-named repo method | 2, 22, 44, 125, 126 | #10711 |
| `CALL-TS-135` | a Promise executor's `resolve(...)` inside a class that extends a repo class with a `resolve` method links to that method | 34 | #10709 |
| `CALL-TS-136` | a recursive local arrow function called from its own callback (`visit(child)`) links to a same-named function of another file | 9, 12 | #10709 |

## Rows that did not reproduce (no catalog case)

* Rows 135 and 136: `this.client.createChannel(...)` and `namespace.adapter.close()` inside a method of the same name,
  linked to a same-named method elsewhere. Two scratch fixtures (a field typed by `node:net` `Socket`, by an imported
  library class) drew no edge, so the shape that triggers it is not found.
* Row 109 (`context.client.close()`, receiver typed `ClientProxy`, edge to a subclass's `close`): not tried.
* Row 76 (`socket.io` client `.once`) and 96 (`request.flushHeaders` cast to an inline type) are the same external-receiver
  family as `CALL-TS-133`; not separate fixtures.

## Not done here (Remaining slices)

* The blind second reader and the agreement figure; a sample with `file` and `proximate` rows and application code
  rather than frameworks and a test-heavy HTTP client.
* C#, Rust and PHP (one PR each), and the call-kind split once #11136 lands.
* The TypeScript rows go to temporal-crucible's note with the Java and Python ones: TypeScript confident edges are 81%
  (74-86%) precise on this sample, all loss in `import` x common name. Filing it needs the owner's go-ahead (outward-facing).
