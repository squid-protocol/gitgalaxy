# SOP-004 holdout for javascript: do the #9884 fixes generalise?

Protocol: `SOP-004-v1` (`docs/agents/planted-test-protocol.md`). Case files: `tests/planted_holdout/test_holdout_javascript.py` and `tests/planted_holdout/test_holdout_javascript_holes.py`.
Scored against main at `061d1a2a32` with the CI tree-sitter pack (1.24.0), dry run (no `--write`; the baseline is untouched).

## Isolation

The author of the blind set did not open the first javascript planted files (they were `git rm`-ed in the worktree and never committed away), the #9865/#9875/#9884 text, issues #9831-#9864, the javascript extraction tests or `languages/javascript.py` before the set was committed (commit message "blind holdout") and scored. Read before writing: the protocol, the skill, `signal_contracts.py`, the family contract docs, the runner and the baseline key names only. One slip to disclose: while reading the contract docs I filtered out every line containing the word "javascript", which also hid the `??` ruling that lives on such lines (see sc_p5 below); that cost three bad cases, not isolation. After scoring, everything was read for triage.

## Result

20 families, 144 plants, 141 fake-outs, 60 mixed cases (345 blind cases) plus 20 reviewer additions (`added_after_run`, counted apart). "Adjusted" removes the 5 bad cases only; the blind column is the headline.

| family | blind score | weaker side | adjusted | first set before #9884 | first set after (main baseline now) |
|---|---|---|---|---|---|
| args | 1.000 | P (R 1.000 / P 1.000) | 1.000 | 0.595 | 0.881 |
| bitwise_ops | 0.971 | R | 1.000 | 0.976 | 1.000 |
| branch | 0.900 | P | 0.900 | 0.851 | 0.976 |
| cleanup | 0.944 | R | 0.944 | 0.526 | 1.000 |
| closures | 0.900 | R | 0.900 | 0.926 | 0.926 |
| debug_prints | 0.895 | P (R 0.895 / P 0.895) | 0.895 | 0.864 | 1.000 |
| doc | 1.000 | P (R 1.000 / P 1.000) | 1.000 | 0.576 | 0.905 |
| events | 0.778 | P | 0.778 | 0.762 | 0.833 |
| io | 0.692 | P | 0.708 | 0.950 | 1.000 |
| listeners | 0.857 | P | 0.857 | 0.850 | 1.000 |
| panics_and_aborts | 1.000 | P (R 1.000 / P 1.000) | 1.000 | 0.857 | 1.000 |
| reflection_metaprogramming | 0.765 | R | 0.765 | 0.737 | 1.000 |
| regex_execution | 0.692 | P | 0.692 | 0.821 | 1.000 |
| safety | 0.840 | P | 0.840 | 0.682 | 0.786 |
| safety_bypasses | 0.947 | P (R 0.947 / P 0.947) | 0.947 | 0.000 | 1.000 |
| short_circuit | 0.857 | R | 1.000 | 1.000 | 1.000 |
| state_mutation | 1.000 | P (R 1.000 / P 1.000) | 1.000 | 0.969 | 1.000 |
| test | 1.000 | P (R 1.000 / P 1.000) | 1.000 | 0.931 | 1.000 |
| thread_sleeps | 0.933 | P | 0.933 | 0.789 | 1.000 |
| time_date_logic | 0.765 | R | 0.765 | 0.682 | 1.000 |
| **mean** | **0.887** | | **0.896** | **0.767** | **0.965** |

The first-set "before" is the baseline at the commit before #9884; "after" is the baseline on main today (0.965; it was 0.951 when #9884 merged, then #9889/#9892 re-swept and re-scored args).

## Failing cases by class (blind set, 45 of 345)

| class | cases | meaning |
|---|---|---|
| new engine | 16 | engine miss or false hit not in an existing issue; 5 new issues |
| already known | 4 | cl_p6, cl_m2 (#9835); sf_m1, sf_m3 (#9859) |
| bad case | 5 | my case is wrong; kept, not fixed |
| owner question | 20 | the contract is ambiguous; not ruled |

Reviewer additions that fail (10 of 20): 6 new engine (5 on the issues below plus 1), 1 known (#9859), 3 owner questions.

### New issues filed (labels bug, core-engine; all link #9884)

- #9930 a bare name counts as a site wherever it appears: `const l = console.log`, a parameter or property named `sleep`/`on`/`try`/`EventEmitter`, an object key `{ on: x }` (cases ts_p5, dp_m3, ev_p3, ev_m2, li_f5, li_m3, sf_f3; added rv_dp_1, rv_io_1, rv_pa_1)
- #9931 branch counts the optional chain `a?.b` (the rule counts every `?`) (br_f6, br_f8)
- #9932 safety reads the ternary `x ?.5 : 1` as optional chaining (sf_f5)
- #9933 regex_execution counts `.replace/.replaceAll/.split` with a string-literal pattern (re_f3, re_m1, re_m2)
- #9934 events misses `store.dispatch(...)`, `bus.publish(...)` and `new MessageChannel()` (ev_p7, ev_p8, ev_m1; added rv_ev_1)
- #9935 state_mutation counts `const { depth = 1 } = o` (added rv_sm_1); #9936 test misses `describe.skip` / `test.each` (added rv_te_1)

### Bad cases (mine, listed not fixed)

- bit_m2: expected 4 is wrong; only `<<`, `&`, `^=` are bitwise (3), the `>>>` is inside a comment.
- io_p4: the parameter named `axios` is itself a documented bare facility token (io contract C1); the snippet should import it.
- sc_p5, sc_m1, sc_m2: expect `??` in short_circuit, but `docs/short_circuit_rule_contract.md` corollary 3 and the branch contract give `??` to branch. The reviewer caught this.

### Owner questions (not ruled; strict xfail)

- print via `process.stdout.write` / `stderr.write` (dp_p4, dp_m2; contract excludes writers)
- `path.join`/`resolve` as io (io_f5, io_m2); `require('http')` and bare `fs` as io (io_f6)
- calendar getters `getFullYear`/`getMonth`/`getTime` as time_date_logic (td_p6, td_m1, td_m2)
- DOM `removeChild` as cleanup or state_mutation (cu_p8)
- `eval` / `new Function` as reflection or only high_risk_execution (rf_p5, rf_p7, rf_m3)
- node `assert.ok` as safety or test (sf_p3); `Object.freeze` as safety or only immutability_locks (sf_p6, sf_m2)
- listener registration `emitter.on` also an events site (ev_f4)
- a regex literal assigned to a variable plus its later `.exec` as 1 or 2 sites (re_p4, re_m3; the parser oracle treats a literal as a site)
- loose equality `==` as a bypass (sb_p7); `rejectUnauthorized: false` as a bypass (sb_p8)
- added: `setImmediate` as a delay, `process.hrtime` as a clock, `Object.assign` as reflection

Not covered on purpose: `switch` (does the `switch` keyword count beside its `case` arms?) was left out as ambiguous.

## Conclusion

The blind mean is 0.887 (0.896 without the five bad cases), against 0.965 for the first set on main today and 0.767 for the first set before the fixes. So the fixes generalise: the holdout lands 0.08 below the first set's after-score, but well above the 0.767 the engine had before the fixes, i.e. about 60% of the gain (0.12 of 0.20) carried over to unseen cases. The gap is real, not noise: 16 new engine cases (and 6 more from the reviewer) came from five root causes the first set did not name, and the 144/141/60 sizes put the per-family intervals wide (five plants floor at 0.57).

What the gap says: the first-set fixes were exact for the shapes the first set named (declarations, property names of `default`/`case`, pragmas, `finally`), but the same disease reappears in neighbouring shapes: rules still anchor on a bare name rather than its call or keyword position (#9930 touches five families), the `?`-based rules over-reach (#9931, #9932), and several families miss one spelling of a documented form (dispatch/publish, `describe.skip`). The families with the lowest holdout scores (io, regex_execution, reflection, time_date_logic, events) are also where most owner questions sit, so about a third of the shortfall is definition work, not engine work: 20 of the 45 failures await a ruling. Perfect blind scores (args, doc, panics_and_aborts, state_mutation, test) show the strongly anchored rules do generalise.

## After the fix PR (issues #9930-#9936, #9835, #9859 and the owner rulings of 2026-12-02)

Each failure was read as the CONSTRUCT its family contract names, not as the token that failed. Same runner, same CI tree-sitter
pack (1.24.0); the holdout column is a dry run, the first-set column is written to the baseline.

| family | holdout before | holdout, engine only (original expected counts) | holdout after (rulings and bad cases applied) | first set before | first set after |
|---|---|---|---|---|---|
| args | 1.000 | 1.000 | 1.000 | 0.881 | 0.881 |
| bitwise_ops | 0.971 | 0.971 | 1.000 | 1.000 | 1.000 |
| branch | 0.900 | 0.947 | 1.000 | 0.976 | 0.976 |
| cleanup | 0.944 | 0.944 | 1.000 | 1.000 | 1.000 |
| closures | 0.900 | 1.000 | 1.000 | 0.926 | 1.000 |
| debug_prints | 0.895 | 1.000 | 1.000 | 1.000 | 1.000 |
| doc | 1.000 | 1.000 | 1.000 | 0.905 | 0.905 |
| events | 0.778 | 1.000 | 1.000 | 0.833 | 1.000 |
| io | 0.692 | 0.857 | 1.000 | 1.000 | 1.000 |
| listeners | 0.857 | 1.000 | 1.000 | 1.000 | 1.000 |
| panics_and_aborts | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| reflection_metaprogramming | 0.765 | 0.765 | 1.000 | 1.000 | 1.000 |
| regex_execution | 0.692 | 0.900 | 1.000 | 1.000 | 1.000 |
| safety | 0.840 | 0.875 | 1.000 | 0.786 | 1.000 |
| safety_bypasses | 0.947 | 0.947 | 1.000 | 1.000 | 1.000 |
| short_circuit | 0.857 | 0.857 | 1.000 | 1.000 | 1.000 |
| state_mutation | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| test | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| thread_sleeps | 0.933 | 1.000 | 1.000 | 1.000 | 1.000 |
| time_date_logic | 0.765 | 0.765 | 1.000 | 1.000 | 1.000 |
| **mean** | **0.887** | **0.941** | **1.000** | **0.965** | **0.988** |

Read the third column as the honest engine result: 0.941 with every case at the author's expected count. The fourth column also
applies the owner's rulings and the corrected bad cases, so the jump from 0.941 to 1.000 is definition work (the cases now say
what the owner ruled), not engine work. The first-set cells that stay below 1.000 are the open xfails: args (#9890), branch p8 and
doc f2 (owner questions not in the 2026-12-02 batch).

### What was construct-level and what is a vocabulary

Construct-level (the rule recognises a syntactic form): a call is `name(`, not the spelling `name` (debug_prints, thread_sleeps,
events, listeners, safety `try` / `catch`, panics_and_aborts `throw`, io's property guard); `?.` is optional chaining unless a digit
follows (branch, safety); a string-literal first argument means no regex (regex_execution); a `{` that opens a destructuring pattern
is not a block (state_mutation); a function expression is a closure wherever it is bound, with the unit's own header dropped from
that unit's count only (closures); a type or equality test is not a guard (safety).

Complete vocabularies (an API's whole surface, not the one method that failed): the Console API's output set (debug_prints), the
four DOM Node child-list mutators (state_mutation), the runners' declaration modifiers `only skip todo each concurrent sequential
shuffle failing fails runIf skipIf todoIf` (test), the `Number.is*` validators (safety), the Node/DOM/Web publishing forms `emit
dispatch dispatchEvent publish postMessage` and the channel constructors (events), the Node/DOM registration calls (listeners).

### Expected counts edited, and why

Bad cases (the author's, listed in the table above): bit_m2 4 -> 3; sc_p5 1 -> 0; sc_m1 5 -> 4; sc_m2 3 -> 2 (`??` is branch's,
short_circuit corollary 3); io_p4 reworded (the parameter named `axios` removed; a bare `axios` import would itself count under C1).
Two more of the same slip, found when `?.` stopped counting: br_f6 0 -> 1 and br_f8 0 -> 1 (each also contains a `??`, which is one
branch by docs/branch_rule_contract.md, value selection). rv_io_1 2 -> 3: `fs.constants.R_OK` names the bare facility `fs`, which io
contract C1 counts (the case's other two fakeouts, `new URL(...)` and `o.fetch = null`, stay 0).

Owner rulings of 2026-12-02 (the ruling goes against the author's guess): re_p4 1 -> 2 and re_m3 4 -> 5 (Q3: a regex literal counts at
build and at run); td_p6 2 -> 0, td_m1 3 -> 2, td_m2 3 -> 2 (Q5: calendar getters); cu_p8 1 -> 0 (Q4: `removeChild` is
state_mutation's, so cleanup reads 0); rf_p5 1 -> 0, rf_p7 1 -> 0, rf_m3 2 -> 0 (Q6: `eval` / `new Function` are
high_risk_execution only); sf_p3 1 -> 0 (Q14: `assert.ok` is the framework's), sf_p6 1 -> 0 and sf_m2 5 -> 4 (Q9: `Object.freeze`);
sb_p8 1 -> 0 (Q20). Rulings that agree with the author's guess needed no edit, only the xfail removed: dp_p4, dp_m2 (Q7), io_f5,
io_m2 (Q8), rv_td_1 (Q11), rv_ts_1 (Q12), rv_rf_1 (Q13), ev_f4 (Q18), sb_p7 (Q19). io_f6 (Q17) was reworded so that its two bare `fs`
identifiers (`const fs = require('fs')` and `[fs, http]`) read `files`: C1 counts a bare `fs`.
