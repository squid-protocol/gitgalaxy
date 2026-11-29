# SOP-003 pilot: expected verdicts for the 7 flagged cells (written BEFORE labelling) — DRAFT

Protocol section 7 requires each flagged parser cell (strict score under 0.90) to be classified by root cause, and the expected verdict of a
contract-faithful labeller written down, **before** any labelling. Classes are the checklist's (`docs/agents/family-validity-checklist.md`, "What
a red cell usually is"): (a) the oracle reads the contract too broadly, (b) the rule counts a different construct, (c) the oracle misses a
form, (d) a real missing keyword, (e) a contract question.

**Evidence level: code reading only (2026-11-29).** No engine run, no scan, and no mismatching function was inspected: the baseline holds counts
but no missed-token lists or mismatch samples. Every cause below is inferred from the rule regex, the oracle clause and the contract. These are
hypotheses to be confirmed or refuted by the labelling, not findings. `family_oracle_readings.md` notes that the non-Python branch cells predate
the #9256 realignment and have not been rescanned, so the shell figures may move.

| Cell | Weak side | Gap (functions) | Likely class | Expected labeller verdict | Confidence |
|---|---|---|---|---|---|
| python `short_circuit` 87.3 | P (R 1.0) | 71 engine-only of 561 | (b) | flags the engine: bare `and`/`or` in string literals | medium |
| python `bitwise_ops` 84.0 | R (P 91.3) | 12 missed of 75; 6 engine-only of 69 | mixed (c)/(a) | split: engine misses continuation-line `\|`; oracle over-reads type unions such as `\| None` | low |
| python `io` 79.7 | P (R 87.5) | 16 engine-only of 79; 9 missed of 72 | (c) on P, (a) on R | mostly "the oracle is wrong" on P (network, `os.*`, std streams are in the contract); agrees with the parser on R, where `rmtree`/`unlink` belong to `cleanup` | medium-low |
| python `panics_and_aborts` 89.9 | P (R 1.0) | 32 engine-only of 318 | (b) | flags the engine: bare `raise`/`exit`/`abort`/`quit` outside statement or call form | medium-low |
| typescript `regex_execution` 82.5 | P (R 97.1) | 7 engine-only of 40; 1 missed of 34 | (b) on P | flags the engine on string-argument `.replace`/`.split`/`.search`; the one missed function is undetermined | medium |
| shell `branch` 83.3 | P (R 1.0) | 50 engine-only of 299 | (b) | flags the engine: keywords in strings and usage text (no literal shielding for shell) | medium |
| shell `thread_sleeps` 82.8 | P (R 1.0) | 5 engine-only of 29 | (c) and/or (b), unresolved | "the oracle is wrong" if the gap is `read -t`; "engine false positive" for a stray `sleep` word | low |

## How the pilot uses this

- **Where the engine is expected to be flagged** (python `short_circuit`, python `panics_and_aborts`, shell `branch`, typescript
  `regex_execution`): SOP-003 should score these below the parser's cell or equal to it. A labeller that says the engine is fine here is the
  surprise to investigate.
- **Where the parser is expected to be wrong or too narrow** (python `io`; shell `thread_sleeps` if the gap is `read -t`): a perfect SOP-003 would
  score these **higher** than the parser, so they are the cells where "agrees with the parser" is the wrong target. The blind disagreement audit
  (pilot 3.3) decides who is right.
- **Mixed or undetermined** (python `bitwise_ops`, the typescript missed function, shell `thread_sleeps`): no expectation is registered. The
  outcome is reported as found, not scored against a prediction.
- **Cheap first checks for P1** (no model cost): grep the 5 shell `thread_sleeps` gap functions for `read -t`; rescan the shell cells at the
  pinned engine commit so the figures are current.

The expectations above are written once. They are not edited after labelling; a wrong guess is recorded as wrong in the pilot report.
