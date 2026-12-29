---
description: "Keyword depth (#12170): the blind-case method for measuring how many common forms of a construct each language's rule finds, the results of round 1, and the mistakes it caught."
---
# Keyword depth: method and results (#12170)

**Skill:** `.claude/skills/keyword-depth/SKILL.md` (the steps). **Tool:** `tests/tools/keyword_depth.py`.
**Cases:** `tests/extraction/keyword_depth/cases.json`, run by `tests/extraction/test_keyword_depth.py`.
**Tracking:** the cell ledger and matrix, `docs/keyword_depth/matrix.md` (plan: `docs/keyword_depth/plan.md`). After a round, record it in the family's ledger file and run `python tests/tools/keyword_depth.py ledger render`; CI fails on a stale page.

## The question

A family's contract says what counts, in one sentence. A rule can satisfy it for the obvious form and miss the rest: before
#12175, Ruby `cleanup` did not count `file.close`, and C counted `pthread_mutex_lock` but not `pthread_mutex_unlock`. The
validity grid (#8863) asks whether what a rule counts is right. This asks how much of the construct it finds.

A **cell** is one family in one language.

## The method

1. **Pick the cells.** Two or three families that share a border, in the same languages. Read each contract and its rulings first.
2. **Settle the borders.** List what neighbouring families own. An overlap the contracts do not decide goes to the owner, with a
   recommendation, before any rule is written.
3. **Get a first set, blind.** Another model writes the cases from the contract sentence and the rulings only. It never sees a
   regex. Ask for plants (the site is there) and fake-outs (it looks like one and is not).
4. **Score today's rules** on it. Print which family already counts each miss: some misses belong to someone else.
5. **Write the rules** from the contract, the language's own API and the first set.
6. **Read real code.** Compare old and new rules on the crucible and read the lines gained and lost. This step finds the mistakes
   the cases cannot, because the cases are short and clean.
7. **Freeze.** Commit the rules. The commit is the proof of what was known when the hidden set was opened.
8. **Open the hidden set**, written by the same blind author from a brief that includes the new rulings. Score it once. **That first
   look is the number to report**, beside the old rules on the same cases.
9. **Fix the leftovers**, then commit every case. A known gap is a strict `xfail`; a case another family owns gets a `ruling` and
   `expected: 0`.
10. **Ship** through the usual gates, with the golden movement explained by language.

## What a number means

- The first set was seen while the rules were written. Its score afterwards proves nothing.
- The hidden set's first look is the honest score. After step 9 the committed test passes more than that; do not quote it.
- Cases are common forms in short snippets. They do not measure accuracy on real code, or rare forms.
- The author is one model. A form it does not think of is not measured.

## Round 1 (2026-12-26)

Python, JavaScript, Java, Go, Rust, C#, C++, C, Ruby, PHP, Kotlin and Swift. Cases by `gemini-4-neon-high`. Hidden set, first look:

| Family | Old rules | New rules |
|---|---|---|
| `cleanup` | 54/143 (38%) | 124/143 (87%) |
| `sync_locks` | 48/134 (36%) | 122/134 (91%) |
| `high_risk_execution` | 54/115 (47%) | 97/115 (84%) |
| `reflection_metaprogramming` | 43/110 (39%) | 98/110 (89%) |
| all four | 199/502 (40%) | 441/502 (88%) |

Of the 48 cells measured, 46 find more than before and none finds less. On both sets together, 30 of the 48 found under half of the
plants before, and none does now. The rule work changed 68 cells in 18 languages, because Dart, Scala, Groovy, Objective-C,
TypeScript and embedded Python were brought into line without cases of their own. The engine has 2,907 cells with a rule, so most
are still unmeasured by this method.

`cleanup` and `sync_locks` landed in #12175. The other two families follow in their own pull request; #12170 has the state.

## Round 2 (2026-12-26)

The same twelve languages and the same author. Hidden set, first look, rules frozen at `7b1d7cc04f`:

| Family | Old rules | New rules |
|---|---|---|
| `listeners` | 40/99 (40%) | 95/99 (96%) |
| `concurrency` | 66/116 (57%) | 104/116 (90%) |
| `test_skip` | 27/65 (42%) | 63/65 (97%) |
| all three | 133/280 (48%) | 262/280 (94%) |

Lookalikes counted: 9 of 132 before (all `concurrency`), none after. Of the 36 cells, 18 found under half before and none does now.
Three of the 18 misses are timed waits, which `thread_sleeps` owns.

## Predicted ratings: which cells to work first

`tests/extraction/keyword_depth/ledger/predictions.json` rates 358 unscored cells by the chance that their rule is bad.
`python tests/tools/keyword_depth.py ledger predictions` lists them, worst first. The file says how the ratings were made and tested.

- A rating is a triage order. It is not yet counted as evidence (see the review below), and it never changes a cell's V level.
- Work the "likely bad" cells first. Also score some "likely good" cells, or nobody learns whether that rating can be trusted.
- When a rated cell gets its first blind score, add `"family/lang": {"date", "found", "total"}` under `outcomes`, using the
  score of the rules **before** you changed them. Then run `ledger render`. Never edit a rating to match its result.
- For a cell marked "high count", read real matches. That flag looks for rules that match the wrong thing, which blind sets mostly miss.

**Review, from 2027-01-05.** Compare the ratings with the outcomes. With at least 20 likely bad and 15 likely good cells scored,
they pass if at least 65% of the likely bad cells were bad and at most 25% of the likely good ones were. If they pass, propose to
the owner an SOP, and a soft x or check mark on the chart for the likely bad and likely good cells only, as the lowest rung of
evidence. With fewer cells scored, wait. If they fail, drop the ratings.

## Mistakes the method caught

| Mistake | Caught by |
|---|---|
| C++ `list.remove(x)` read as cleanup; C prototypes read as calls | an independent reviewer, on real code |
| C# compiler API (`Assembly.GetSpecialTypeMember`) read as reflection | real-code comparison |
| Kotlin `context` and `inline`, C `#define` and `goto` counted as reflection: hits the fake-outs never tried | real-code comparison |
| Python bare `check_output(...)` added against an earlier decision | an existing test |
| `embedded_python` left behind when `python` changed | checking the twin |
| An unbounded `\w*` that made a rule quadratic | hostile inputs |
| `tracemalloc.start()` read as starting a thread; `suite.skip = fn` read as a skip | real-code comparison |
| C# `t.Join()` and `t.Wait()` lost when the type name stopped counting | an existing test |

## Traps

- **Twins.** `python` / `embedded_python`, `javascript` / `typescript`, `c` / `cpp`, `java` / `kotlin` / `groovy` / `scala`. Share a
  constant or change both.
- **The wrapper around a snippet can be a hit.** Round 2 first ran Kotlin and Swift cases inside a `suspend` / `async` function, so
  every `concurrency` case "passed" and every fake-out "failed". `test_the_wrapper_is_no_site` now guards this. A family where every
  plant passes and every fake-out fails in one language is a sign of it.
- **An old test that fails is a question.** It is either overturned by a ruling (say which) or a decision you did not know about
  (keep it).
- **`GITGALAXY_DISABLE_GIT_HISTORY=1` is for blessing goldens only.** Left set, three tests in
  `tests/core_engine/test_chronometer.py` fail.
- **`pr_gates.py --fast` does not run every test, and CI runs plain `pytest`.** Before pushing, run the changed test files and
  `tests/test_source_reads.py` with `PYTHONPATH` unset: a test that imports `tests.tools` needs the repository root on `sys.path`.
- **Removing hits moves archetypes.** Read the archetype changes in the golden diff before opening the pull request.

## Skills this uses

| Skill | For |
|---|---|
| `keyword-depth` | the round itself |
| `rule-contract-audit` | a family whose contract is too loose to write fair cases from (`safety`, today) |
| `family-validity-fix` | a rule that counts the wrong thing, found on the way |
| `family-planted-test` | exact counts for one cell, when found / not found is too coarse |
| `box-capacity` | before heavy runs on a shared box |
| `ci-push-checklist`, `ship-pr` | goldens, gates and the pull request |

The person or model doing it needs to read regexes and know the standard library of each language well enough to reject a bad case.
