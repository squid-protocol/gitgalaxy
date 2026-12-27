# SOP-004 holdout for Java: do the #9877 fixes generalise?

Protocol: `docs/agents/planted-test-protocol.md` (SOP-004-v1). Case sets: `tests/planted_holdout/test_holdout_java.py` (the 13 families with a parser cell) and `tests/planted_holdout/test_holdout_java_holes.py` (the other 10). Scored dry (no `--write`) against main at `061d1a2a32`; the baseline file is untouched.

## What was done

The mega PR #9877 fixed the engine against the first Java planted set (planted mean 0.684 -> 0.945). To ask whether those fixes generalise or only teach to the test, a new, independent blind set was written for the same 23 families: 213 plants, 194 fake-outs, 69 mixed functions (476 cases, at least 5 plant forms, 5 fake-out classes and 3 mixed functions of 15+ lines per family). It was written from the family contracts, `STREAM_CONTRACT` and the Java specification only, parsed with tree-sitter java (`test_snippets_parse_with_tree_sitter_java`), and committed (message "blind holdout") before any count was run and before the Java rules, the first set, the issues or the PR text were read.

Isolation: the two first-set files were deleted from the worktree (never committed as deleted) and were not opened, nor were `tests/planted/test_planted_*.py`, #9803/#9875/#9877, #9762-#9802, `tests/extraction/languages/test_java*.py`, `docs/agents/java*` or `java.py`, until after the blind score existed. Two disclosed exposures, both inside permitted files: the contract doc `docs/branch_rule_contract.md` contains a Java sentence about the ternary `?`, enhanced-for and `assert` separators and generic wildcards, and `docs/short_circuit_rule_contract.md` was grep-filtered. The headline is valid.

One independent blind reviewer (a fresh agent that read only the contracts and the case files) added one case per family, kept as `added_after_run` (ADDED, never in the headline). 3 of its 23 cases fail.

## Results per family

Blind = the headline (score, weaker side R/P). Adjusted drops the one bad case. "Excl. owner-q" also drops cases that wait on an owner ruling. First set before = #9877's "before" figures; first set after = the Java `planted` rows on main now (the args row was re-scored by #9892, so the mean is 0.959, not the 0.945 of the PR text).

| family | blind | side | adjusted | adj. excl. owner-q | with added cases | first set before | first set after |
|---|---|---|---|---|---|---|---|
| args | 0.943 | R | 0.943 | 0.943 | 0.947 | 0.627 | 0.961 |
| bitwise_ops | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.939 | 1.000 |
| branch | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.917 | 1.000 |
| cleanup | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.304 | 1.000 |
| closures | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.720 | 0.920 |
| concurrency | 0.737 | R | 0.737 | 0.778 | 0.750 | 0.577 | 0.882 |
| debug_prints | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.962 | 1.000 |
| decorators | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.860 | 0.977 |
| doc | 0.826 | P | 0.826 | 0.826 | 0.833 | 0.781 | 0.833 |
| events | 0.647 | R | 0.647 | 0.714 | 0.611 | 0.375 | 0.938 |
| explicit_casts | 0.700 | R | 0.700 | 1.000 | 0.714 | 0.556 | 0.889 |
| generics | 0.947 | P | 0.947 | 1.000 | 0.950 | 0.950 | 0.950 |
| io | 0.895 | R | 0.895 | 0.895 | 0.905 | 1.000 | 1.000 |
| listeners | 0.833 | R | 0.833 | 0.833 | 0.842 | 0.250 | 1.000 |
| panics_and_aborts | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.900 | 1.000 |
| reflection_metaprogramming | 0.958 | R | 0.958 | 0.958 | 0.962 | 0.185 | 1.000 |
| regex_execution | 0.882 | R | 0.882 | 1.000 | 0.882 | 0.421 | 0.947 |
| safety | 0.850 | R | 0.850 | 0.850 | 0.810 | 0.652 | 1.000 |
| short_circuit | 1.000 | P | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| state_mutation | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.833 | 0.967 |
| sync_locks | 1.000 | P | 1.000 | 1.000 | 1.000 | 0.520 | 0.950 |
| thread_sleeps | 0.941 | R | 0.941 | 0.941 | 0.842 | 0.588 | 0.941 |
| time_date_logic | 0.864 | P | 0.905 | 0.905 | 0.870 | 0.810 | 0.905 |
| **mean (23)** | **0.914** | | **0.916** | **0.941** | **0.910** | **0.684** | **0.959** |

10 of 23 families score 1.000 on the blind set; of the 13 below 1.0, 10 are limited by recall (R side) and 3 by precision.

## Failing cases (38 of 476) by class

| class | cases | what |
|---|---|---|
| new engine miss or false hit | 25 | 13 root causes, issues below |
| owner question (already open in the first set) | 11 | 6 conversion-call casts (parseInt / valueOf), 2 `Matcher.find`, 2 `producer.send(new ProducerRecord(...))`, 1 `future.join()` |
| owner question (new) | 1 | generics m1: `<K, V> K f(Map<K, V> m)`, one site or two |
| bad case | 1 | time_date_logic f8 (see below) |
| already known (an existing engine issue) | 0 | every miss is a form no #9762-#9802 issue covered |

All 38 are strict xfails in the files (issue URL, `owner-question: ...` or `bad-case: ...`); no plant, fake-out or count was edited to raise the score. Bad case: `time_date_logic f8` expects 0 for `TimeUnit.SECONDS.toMillis(2)` plus a bare `TimeUnit.SECONDS`; the unit conversion is arguably duration arithmetic the contract counts, so k=0 is wrong for that half (the constant half is issue 9944). Adjusted time_date_logic therefore reads 0.905.

## New issues filed (label bug + core-engine, linked to #9877)

| # | one line |
|---|---|
| 9938 | args: a return type with two generic arguments (`Map<String, Integer> f(int a, int b)`) reads 0 parameters |
| 9939 | doc: `/** */` or `@param` inside a string literal or text block counts |
| 9940 | doc: `/**` inside a plain `/* */` comment counts |
| 9941 | io: `HttpClient.send(...)` not counted |
| 9942 | thread_sleeps: timed `await(n, unit)` on a latch or condition, and `TimeUnit.timedJoin/timedWait`, not counted |
| 9943 | time_date_logic: arithmetic on a value (`d.plusDays(3)`) not counted |
| 9944 | time_date_logic: a bare `TimeUnit` constant counts |
| 9945 | concurrency: `t.start()` and `new Thread(r)` alone read 0 |
| 9946 | events: `firePropertyChange(...)` not counted |
| 9947 | events: `new EventBus("x")` and package-qualified broker client construction not counted |
| 9948 | listeners: `addObserver` and `setOn<Event>Listener` registrations not counted |
| 9949 | reflection: `getInterfaces()` / `getSuperclass()` not counted |
| 9950 | safety: `Map.getOrDefault`, `Objects.requireNonNullElse`, `Objects.checkIndex` not counted |

## Conclusion

The holdout mean is 0.914 (0.916 adjusted) against 0.959 for the first set on main (0.945 when #9877 merged), and against 0.684 before the fixes. So the fixes largely generalise: the gap to the first set is about 0.045, nowhere near the 0.27 the fixes bought, and 10 families (branch, bitwise_ops, cleanup, closures, debug_prints, decorators, panics_and_aborts, short_circuit, state_mutation, sync_locks) hold a perfect 1.000 on code the fixers never saw. These were the families fixed by structural changes (operand shapes, arm openers, method-call forms).

The gap is concentrated, and it has one cause. 20 of the 25 engine failures are recall misses on a form the first-set author did not think of (the other 5 are false hits: 4 in doc, 1 in time_date_logic), concentrated in the families fixed by token lists: events 0.647, concurrency 0.737, listeners 0.833, safety 0.850, doc 0.826. The new rules name tokens and receivers (`*bus.post`, `.send("topic",`, `add*Listener`, `Objects.requireNonNull`, `orElse`, `f/field.set`), so the engine now knows the first set's spelling of each construct, not the construct. Events fell from 0.938 to 0.647, listeners from 1.000 to 0.833, safety from 1.000 to 0.850. The fixes did not overfit on precision: 0 false hits in all but doc (string/text block, 9939/9940), time_date_logic (a bare constant, 9944) and one generics owner question. Treat the first set's 0.945-0.959 as a ceiling that is about 0.04 optimistic, and the token-list families as the place a third set would find more. Closing the 13 issues above and then re-running a fresh holdout (not this one) is the honest next measurement.

Reproduce: `PYTHONPATH=/tmp/ts124:<worktree> python tests/tools/family_planted_runner.py --cases tests/planted_holdout/test_holdout_java.py tests/planted_holdout/test_holdout_java_holes.py` (dry run). Two limits: 38 failures on 476 cases is a floor on what a holdout of this size can show, and the per-family intervals are wide (5 plant forms give a recall lower bound of only 57%).


## Update 2026-12-02: the 13 issues and the owner rulings, fixed as constructs

Fixed in one PR (#9938-#9950, plus the owner's rulings of 2026-12-02 on Q1, Q3, Q10, Q15 and Q16), each by the construct the family contract names, not by the failing case's spelling. The holdout is now burnt for Java: its cases were read while fixing, so the "after" holdout column is a regression score, not a blind one. A third, fresh set is the honest next measurement.

What changed in the engine:

- args (#9938): the return type of a method is read as a type (qualified name, array brackets, type arguments with blanks and commas, three levels deep), so `Map<String, Integer> f(int a, int b)` declares 2.
- doc (#9939, #9940): the Java file and function doc counts come from a raw-text scan (`doc_block_scan`, as Go's) that steps over strings, text blocks, char literals, `//` lines and every plain `/* */` comment, and yields one hit per `/** */` block. Comments do not nest and a literal is not a comment.
- io (#9941), concurrency (#9945), events (#9946, #9947 and Q10): a call whose meaning is the receiver's type (`client.send(req, h)`, `t.start()`, `producer.send(rec)`) counts on a receiver the file declares as that type (a new `typed_receiver` scope filter, `_typed_receivers` per rule in `java.py`; a class that extends or implements the type in the same file counts too). `socket.send(b)` and `task.start()` stay out.
- Complete API vocabularies (a list is the construct here): java.util.concurrent timed waits (`await(n, unit)`, `awaitNanos`, `awaitUntil`, `awaitTermination`, `TimeUnit.timedJoin` / `timedWait`, timed `poll` / `offer` / `waitFor` / `exchange` / `tryTransfer`); java.time arithmetic (`plus` / `minus` and every unit form, `until`, `truncatedTo`, `multipliedBy`, `dividedBy`); the JavaBeans / Swing `fire<Event>(..)` convention; the `java.lang.Class` introspection calls; `java.util.Objects` validation and fallback (`requireNonNullElse(Get)`, `checkIndex`, `checkFromToIndex`, `checkFromIndexSize`) and `Map.getOrDefault`; the listener registration shapes (`add*Listener`, `set*Listener`, `setOn<Event>`, `addObserver`); the matcher run calls (`find()`, `lookingAt()`, `results()`, `Pattern.split` / `splitAsStream` / `asPredicate` / `asMatchPredicate`); the conversion calls of java.lang and java.time (`valueOf`, wrapper `parse*` / `decode` / `toString` family, `Character` conversions, java.time `parse` / `of*` / `from`).
- time_date_logic (#9944): a unit constant (`TimeUnit.SECONDS`, `ChronoUnit.DAYS`) alone computes nothing; it counts as the receiver of a call (`TimeUnit.SECONDS.toMillis(2)`).

Owner rulings applied (the case keeps its xfail only where a question is still open):

- Q1 conversion calls are casts: explicit_casts a5, a6, a10, m1, m2, m3 are plain passing cases, expected counts unchanged.
- Q3 a regex counts where it is built and where it is run: regex_execution a7 and m1 pass with their expected counts unchanged (a7 `m.find()` = 1; m1 compile + find + split = 3); the first set's regex p8_oq (k=2) passes.
- Q10 `producer.send(new ProducerRecord(..))` counts once: events a4, m2 pass unchanged; the first set's events p8_oq (k=1) passes.
- Q15 `<K, V> K f(Map<K, V> m)` counts two sites: generics m1 expected 3 -> 4 (the author's guess went against the ruling).
- Q16 `future.join()` / `future.get()` is not a concurrency site: concurrency a7 expected 1 -> 0; the first set's concurrency p9_oq (`future.get()`) expected 1 -> 0 for the same ruling.
- Later ruling, 2026-12-26 (#12132): the diamond `new ArrayList<>()` is not a generics site. The holdout cases a3, a9, m1, m2 and m3 already expected that; the first set's generics p8_oq expected 1 -> 0.

Scores (the planted runner, dry for the holdout, `--write` for the first set):

| family | holdout before | holdout after | first set before | first set after |
|---|---|---|---|---|
| args | 0.943 | 1.000 | 0.961 | 0.961 |
| bitwise_ops | 1.000 | 1.000 | 1.000 | 1.000 |
| branch | 1.000 | 1.000 | 1.000 | 1.000 |
| closures | 1.000 | 1.000 | 0.920 | 0.920 |
| debug_prints | 1.000 | 1.000 | 1.000 | 1.000 |
| decorators | 1.000 | 1.000 | 0.977 | 0.977 |
| doc | 0.826 | 1.000 | 0.833 | 1.000 |
| io | 0.895 | 1.000 | 1.000 | 1.000 |
| panics_and_aborts | 1.000 | 1.000 | 1.000 | 1.000 |
| regex_execution | 0.882 | 1.000 | 0.947 | 1.000 |
| short_circuit | 1.000 | 1.000 | 1.000 | 1.000 |
| thread_sleeps | 0.941 | 1.000 | 0.941 | 0.941 |
| time_date_logic | 0.864 | 0.955 | 0.905 | 0.952 |
| cleanup | 1.000 | 1.000 | 1.000 | 1.000 |
| concurrency | 0.737 | 1.000 | 0.882 | 0.941 |
| events | 0.647 | 1.000 | 0.938 | 1.000 |
| explicit_casts | 0.700 | 1.000 | 0.889 | 0.947 |
| generics | 0.947 | 1.000 | 0.950 | 0.950 |
| listeners | 0.833 | 1.000 | 1.000 | 1.000 |
| reflection_metaprogramming | 0.958 | 1.000 | 1.000 | 1.000 |
| safety | 0.850 | 1.000 | 1.000 | 1.000 |
| state_mutation | 1.000 | 1.000 | 0.967 | 0.967 |
| sync_locks | 1.000 | 1.000 | 0.950 | 0.950 |
| **mean (23)** | **0.914** | **0.998** | **0.959** | **0.979** |

Still open: time_date_logic f8 (bad case, the author's k=0 for `TimeUnit.SECONDS.toMillis(2)`; the engine counts it, the bare constant half is right); first-set time_date_logic p8_oq (`.format(f)` on a chain: the contract names a formatting call, the engine does not read one on a receiver of unknown type); first-set thread_sleeps p8_oq (`Future.get(timeout, unit)`); `new Thread(r).start()` is read as one hand-off (an open owner question, no xfail needed since the engine and the case agree).
