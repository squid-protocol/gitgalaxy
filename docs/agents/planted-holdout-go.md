# SOP-004 holdout for Go: do the #9879 fixes generalise?

**Question.** The Go engine was fixed in #9879 against a first planted set (`tests/planted/test_planted_go*.py`); the planted mean went 0.711 to 0.962. This page scores a brand-new, independent blind case set for the same 22 families against the current engine on main, to tell fixes that generalise from fixes that taught to the test.

**Validity.** The holdout author did not open the first set, its PRs (#9863, #9875, #9879), issues #9804-#9830 and #9861, the Go extraction tests, `gitgalaxy/core/go_bound_calls.py` or the Go rules before scoring. The two first-set files were `git rm`'d in the worktree (never committed) so they could not be read by accident. The blind set was written from the contracts (`signal_contracts.py`, `docs/branch_rule_contract.md`) and the Go specification, committed ("blind holdout set ... not yet scored", `d3dd09d67d`) before any count or rule read, then scored with a dry run (baseline untouched). One fresh blind reviewer (read only contracts and the case files) added one `added_after_run` case per family (22); they are outside the headline. Note: when the failures were triaged afterwards, the first PR's body and the Go rules were read; that is allowed after scoring and changed only the triage labels listed below, not any case, plant or count.

Files: `tests/planted_holdout/test_holdout_go.py` (13 calibration families), `tests/planted_holdout/test_holdout_go_holes.py` (9 other families). Per family: 5+ plant forms, 5+ fake-out classes, 3 mixed 15+ line functions; 22 families, 395 blind cases (+22 added). Every snippet parses with tree-sitter go (asserted).

## Results per family

Score = min(recall, precision) on the blind set; adjusted drops the 3 bad cases. "First set before" is from #9863, "first set after" is the `planted.go` row on main today (it includes the later `args` arity runner ruling, so it is 0.982 rather than the 0.962 in the #9879 text).

| family | holdout blind | side | adjusted | first set before fixes | first set after fixes (main) |
|---|---|---|---|---|---|
| args | 1.000 | P | 1.000 | 0.406 | 0.844 |
| bitwise_ops | 1.000 | P | 1.000 | 0.971 | 1.000 |
| branch | 1.000 | P | 1.000 | 0.955 | 1.000 |
| cleanup | 0.647 | R | 0.647 | 0.438 | 0.812 |
| closures | 0.933 | R | 0.933 | 0.833 | 1.000 |
| concurrency | 0.536 | P | 0.536 | 0.875 | 1.000 |
| debug_prints | 1.000 | P | 1.000 | 0.950 | 1.000 |
| decorators | 0.889 | R | 0.889 | 0.000 | 1.000 |
| doc | 1.000 | P | 1.000 | 0.394 | 1.000 |
| explicit_casts | 0.947 | P | 0.944 | 0.818 | 1.000 |
| generics | 0.944 | P | 1.000 | 0.450 | 1.000 |
| io | 0.941 | R | 0.941 | 0.950 | 1.000 |
| panics_and_aborts | 1.000 | P | 1.000 | 0.750 | 0.938 |
| reflection_metaprogramming | 0.941 | R | 0.939 | 0.650 | 1.000 |
| regex_execution | 0.947 | R | 0.947 | 0.591 | 1.000 |
| short_circuit | 1.000 | P | 1.000 | 1.000 | 1.000 |
| state_mutation | 0.957 | P | 0.957 | 1.000 | 1.000 |
| sync_locks | 0.800 | P | 0.800 | 0.909 | 1.000 |
| telemetry | 0.944 | P | 0.944 | 0.118 | 1.000 |
| test | 0.696 | R | 0.696 | 0.952 | 1.000 |
| thread_sleeps | 1.000 | P | 1.000 | 0.882 | 1.000 |
| time_date_logic | 0.826 | R | 0.826 | 0.739 | 1.000 |
| **mean** | **0.907** | | **0.909** | **0.711** | **0.982** |

Families at 1.000: 8 of 22 blind (9 adjusted), vs 19 of 22 on the first set after the fixes.

## Failing blind cases by class (41)

| class | count | cases |
|---|---|---|
| new engine miss/false hit | 27 | cl6; de3, de6; io5; rx6; cu2, cu6, cu9, cu17; co1-co5, co12, co16-co18; ec6; sm15; tl3; tt2, tt5, tt7, tt12, tt16, tt18 |
| already known (same root cause as an existing issue) | 4 | td6, td17, td18 (#9815: closed fix covers a closed method list and function-local bindings; `UTC`, `Weekday` and field receivers like `e.Created.Format` stay uncounted); rf6 (#9810: reflect is outside the fixed alias-package list) |
| bad case (my expected count was wrong) | 3 | ec7 `uintptr(unsafe.Pointer(x))` is two conversions, I wrote 1; ge3 the return type `*Stack[int]` is a second instantiation, I wrote 1; rf1 `.String()` on the reflect.Type is a second reflection call, I wrote 1 |
| owner question | 7 | sl1, sl2, sl3, sl6, sl19 (is the `sync.Mutex` type named in a parameter list a site, or only calls?); cu3, cu18 (`delete(m, k)`: cleanup by the contract text, state_mutation's by #2888 C5; the same question was open in #9863) |

Of the 22 added-after-review cases 16 pass; 6 fail (rx_bytes_methods and co_go_generic_call and sm_if_init_assign and sl_atomic_type_methods on engine issues, cu_close_in_defer_closure and ec_named_type as owner questions). They do not enter the headline.

## New issues filed (all labelled bug + core-engine, link #9879)

- #9916 closures: a func literal whose result type is a func type (`return func(a int) func(int) int {`) is missed.
- #9917 decorators: `// +build` lines and cgo `//export` comments are not counted (`// +build` alone reads 0).
- #9918 io: `database/sql` calls (`db.Query`, `db.Exec`) are not counted.
- #9919 regex_execution: `MustCompilePOSIX`/`CompilePOSIX` and the byte-slice evaluators `re.Match`/`re.FindIndex` are not counted.
- #9920 cleanup: `os.Remove`/`os.RemoveAll` are not counted.
- #9921 concurrency: `wg.Wait()` (an await) is not counted.
- #9922 concurrency: type mentions (`chan T` in signatures and `make`, `*errgroup.Group`) count as sites; a function taking a channel reads +1 (the #9863 owner question 6 left this open; the issue says so).
- #9923 explicit_casts: `(*T)(p)` pointer conversions are not counted.
- #9924 state_mutation: `_, _ = k, v` is counted as a write.
- #9925 state_mutation: an assignment in an `if` init (`if err = op(); ...`) is not counted.
- #9926 telemetry: the zap field constructor `zap.Error(err)` is counted as a log call.
- #9927 test: `t.Error/Errorf/Fatal/Fatalf` are not counted.
- #9928 test: `contest.Run()` matches the `t.Run` arm (no left word boundary).
- #9929 sync_locks: typed-atomic methods (`c.hits.Add(1)`, `.Load()`) are not counted.

## Conclusion

The holdout mean is **0.907** (adjusted 0.909), against 0.982 for the first set on main: about 0.075 below, and 0.196 above the first set's pre-fix 0.711. So the fixes mostly generalise, but not fully: they did not merely teach to the test (a pure overfit would fall back toward 0.71), yet 14 of 22 families dropped below 1.0 on a set the engine had never seen, against 3 of 22 on the set it was fixed against.

The gap has a clear shape. Four families carry most of it: `concurrency` 0.536, `cleanup` 0.647, `test` 0.696, `sync_locks` 0.800 (the last on an open owner question). In every one the failure is a vocabulary gap next to a fixed item (the fix added `.Go(` but not `wg.Wait`; `close`/`clear` but not `os.Remove`; `Test` functions but not `t.Errorf`; package atomics but not typed atomics) or a type-name token the rule still counts (`chan`, `errgroup.Group`, `zap.Error`). The binding heuristics added in #9879 (`go_bound_calls.py`) have the same character: function-local bindings and closed method lists (the three time cases, the reflect alias). That is the signature of a fix tuned to the spellings in the first set rather than to the contract. Precision stayed high where the rules are plain keywords (branch, short_circuit, bitwise_ops, debug_prints, doc, thread_sleeps, panics all 1.000 on the holdout), so the keyword-style fixes did generalise.

Caveats: both sets have one author's judgment of what the contract counts (3 of 41 failures were my own count errors and 7 are genuine ambiguities, so the true engine-side gap is a little smaller than the headline); the sets are small (the 5-plant floor), so a family score moves 0.05-0.1 on a single case; and the first set's "after" row includes the later `args` unit ruling.

## After the fixes (#9916-#9929, #9815, #9810; owner rulings of 2026-12-02)

The fixes were made as constructs: the rule reads a declaration form, a call-site shape, a receiver's declared type or an
import-bound name, and where a standard-library vocabulary is unavoidable it is the package's complete vocabulary for the
family (listed in `gitgalaxy/core/go_bound_calls.py` and in the rule comments of `languages/go.py`). Holdout mean 0.907 ->
1.000 on the 22 families (0.989 before the nine expected-count edits below, on the unedited set); first set 0.982 -> 0.982
(the three open first-set families are unchanged: args #9890, panics Goexit, cleanup `delete` ruled to state_mutation).

| family | before | after | how |
|---|---|---|---|
| cleanup | 0.647 | 1.000 | complete `os` removal (`Remove`, `RemoveAll`) and `syscall.Unlink/Unlinkat/Rmdir`; a Close/Stop/Cleanup in a deferred closure is one site (Q22); `delete` left to state_mutation (Q4; cu3, cu18 edited) |
| closures | 0.933 | 1.000 | a result type that is itself a func type, to three signatures |
| concurrency | 0.536 | 1.000 | type mentions (`chan T`, `errgroup.Group`) are not sites; `Wait` on a declared `sync.WaitGroup` / `errgroup.Group`, `TryGo` |
| decorators | 0.889 | 1.000 | the directive forms: `//go:x`, `// +build`, cgo `//export`, `//line` |
| explicit_casts | 0.947 | 1.000 | parenthesised type conversions `(*T)(p)`; a call of a type the file declares (Q21); ec7 edited (bad case) |
| generics | 0.944 | 1.000 | ge3 edited (bad case) |
| io | 0.941 | 1.000 | the database/sql call set on `DB` / `Tx` / `Stmt` / `Conn` receivers |
| reflection_metaprogramming | 0.941 | 1.000 | import alias of any package (`import r "reflect"`); rf1 edited (bad case) |
| regex_execution | 0.947 | 1.000 | the complete regexp constructor, package-evaluator and method set (typed receivers for the shared names) |
| state_mutation | 0.957 | 1.000 | a blank-only target list writes nothing; an assignment in an `if` / `for` / `switch` header writes |
| sync_locks | 0.800 | 1.000 | calls only (Q2); every sync/atomic function; typed atomics on a declared receiver |
| telemetry | 0.944 | 1.000 | `zap.Error` is a field constructor; slog's complete level set |
| test | 0.696 | 1.000 | failing assertions, case declarations and fixtures on a declared `testing.T/B/F/TB` receiver |
| time_date_logic | 0.826 | 1.000 | time.Time / Duration methods on parameters, locals, fields and derived values; the constructor set complete |

Still open: `sl_atomic_type_methods` (an added case, outside the headline) shows `c.hits.Add(1)` with no declaration of `hits`
in the snippet; a receiver's type is read from a declaration in the same file, so the case stays an xfail (#9929).
