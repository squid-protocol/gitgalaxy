# Java call-edge precision audit (#11157, first language)

Question: when the engine draws a **confident** cross-file call edge in Java (`fcall_data`, steps `class`, `qualified`,
`typed`, `file`, `import`, `unique`, `proximate`), does it point at the function that is really called? Recall is out
of scope. One language per PR; this is Java.

## Method, and what it can and cannot claim

* Corpora (outside every burned set), shallow clones scanned with `galaxyscope --db-only` and
  `GITGALAXY_DISABLE_GIT_HISTORY=1`:
  `apache/commons-lang` @ `93e7a572b404`, `jhy/jsoup` @ `d90d57521d93`.
* Population: `fcall_data` rows with both ends resolved, `dst_file != src_file`, confident step. commons-lang 10,303
  rows, jsoup 12,314. (`proximate` has no Java rows.)
* Sample: 150 rows, seeded (11157), round-robin over resolution step. Two strata: **common** (callee name is also a
  JDK / framework method name: `get add remove close clone valueOf toString apply ...`; 70 rows) and **general** (80).
  The strata are oversampled, so the table is **not** a population rate.
* Labels: the reader opened each call site (the caller's body) and decided: *target* (the engine's callee), *external*
  (JDK or a dependency), *other-repo* (a different repo function), *undecidable*.
* **Limits.** One reader, not blind: the engine's target was visible (needed to judge it), the step was not read
  first. No second reader, so no agreement figure. Both repositories are library code with large test trees (about
  60% of sampled callers are tests). The issue's two-reader blind protocol is **not** met; read this as a measured
  lead. Intervals are Wilson 95%.
* Sheet: `java_call_precision_audit_sheet.csv` (all 150 rows with call site, engine target, label).

## Result

| slice | rows | correct | precision | 95% interval | external | other repo |
|---|---|---|---|---|---|---|
| all (1 undecidable dropped) | 149 | 132 | 89% | 82-93% | 12 | 5 |
| step `class` | 35 | 35 | 100% | 90-100% | 0 | 0 |
| step `qualified` | 34 | 34 | 100% | 90-100% | 0 | 0 |
| step `typed` | 33 | 33 | 100% | 90-100% | 0 | 0 |
| step `unique` | 16 | 16 | 100% | 81-100% | 0 | 0 |
| step `import` | 31 | 14 | 45% | 29-62% | 12 | 5 |
| common names, all steps | 70 | 55 | 79% | 68-87% | 10 | 5 |
| general names, all steps | 79 | 77 | 97% | 91-99% | 2 | 0 |
| common names, step `import` | 16 | 1 | 6% | 1-28% | 10 | 5 |
| general names, step `import` | 15 | 13 | 87% | 62-96% | 2 | 0 |
| commons-lang | 74 | 63 | 85% | 75-91% | 10 | 1 |
| jsoup | 75 | 69 | 92% | 84-96% | 2 | 4 |

(All rows are call kind `call`: the Java `fcall_data` has no other kind in these repos, so a kind split is empty. The
issue's static/object/chained/inherited split needs the classifier of #11136.)

**Every one of the 17 false edges is an `import`-step edge** (12 external, 5 another repo function). The other four
steps had no false edge in 118 rows (upper bound about 3% at 95%). 71% of false edges go to an external target.
In the common-name stratum, `import` is nearly always wrong (15 of 16).

## False-edge mechanisms (each is a catalog `gap` case, "false edge today")

| case | mechanism | rows in the sample | issue |
|---|---|---|---|
| `CALL-JV-022` | a JDK static named through its class (`BigDecimal.valueOf`, `LocalTime.of`, `Modifier.isPublic`, `Objects.requireNonNull(..).clone()`) links to a same-named method of a package/class the file imports | 36, 43, 94, 100, 118, 137 | #10712 |
| `CALL-JV-023` | an enum's implicit `valueOf` (`Enum.valueOf`, `EscapeMode.valueOf`) links to a repo `valueOf` | 45, 71 | #10711 |
| `CALL-JV-024` | a method on the result of a JDK call (`TimeZone.clone()`, `channel().close()`, `BinaryOperator.apply`) links to a repo method | 48, 66, 72, 89, 104 | #10711 |
| `CALL-JV-025` | a method inherited from a JDK collection (`this.iterator()` in a class extending `ArrayList`) links to a repo method | 139, 147 | #10711 |
| `CALL-JV-027` | a method declared on a repo interface (`f.apply(x)`) links to a same-named static method of an imported class | 30 | #10711 |
| not a catalog case | `tagEntry.getValue().clone()` links to `Parser.clone`, where `Tag.clone` exists (receiver is a map value) | 55 | #10711 (needs generics-typed receivers) |

`CALL-JV-026` is the control: a method on a JDK-typed *variable* (`Closeable c; c.close()`) draws no edge today, so the
`typed` step already blocks the shape that the rows above defeat.

## Not done here (Remaining slices)

* The second, blind reader and the agreement figure; a larger sample per step (`proximate` and `unique` had few rows).
* Python, TypeScript, C#, Rust and PHP (one PR each), and the call-kind split once #11136 lands.
* The note on temporal-crucible PR #195: Java confident edges are 89% (82-93%) precise on this sample, and the loss
  is concentrated in `import`-step edges to common names. Filing it needs the owner's go-ahead (outward-facing).
