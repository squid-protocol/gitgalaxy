# SOP-004: Planted-Construct Test for One Language and One Keyword Family (#8863)

**Protocol ID:** `SOP-004` (version `SOP-004-v1`)
**Skill:** `.claude/skills/family-planted-test/SKILL.md`
**Predecessors:** `SOP-001` (`docs/agents/decoy-testing-protocol.md`), `SOP-002` (`docs/agents/decoy-spec-protocol.md`)
**Status:** draft. Nothing is implemented in the engine, baseline or chart; this page tells an LLM how to build and score one test.

---

## 1. What problem this solves

GitGalaxy measures keyword families (`branch`, `io`, `concurrency`, ...) in 73 languages. We have to be able to show that we detect the
families we claim to detect, in each language we claim them for.

- A parser can score a family, but only a few families in a few languages have a parser oracle. The parser gives recall and precision.
- Decoy tests (SOP-001, SOP-002) only ask "does a keyword in a comment or a string cause a false hit?". They never ask "does the family
  find the real construct?". So they cannot produce a score, and their cells are grey.

SOP-004 gives a score where there is no parser. For **one language and one family** (one *cell*), the LLM builds a small test set of real
code in which a known number of the family's constructs are **planted** in several different forms, mixed with **fake-outs** that look
like the construct but are not. We run the real pipeline over each case and score it the way a parser cell is scored: **recall**,
**precision**, and **score = the lower of the two** (`cell_score` in `tests/tools/family_validity_chart.py`).

Because the planted count is known, the expected answer is exact. No labeller and no oracle is needed to say what is right.

## 2. What a test is

One test = one `(language, family)` cell = one **case set** of at least 10 cases:

- **At least 5 plants**: cases whose expected count is `k >= 1`. Each is a *different form* of the construct (section 4).
- **At least 5 fake-outs**: cases whose expected count is `k = 0`, each a different adversarial class (section 5).
- **At least 3 mixed cases**: one realistic function (15 or more lines) holding both planted constructs and fake-outs near each other,
  with the exact expected count `k` stated.

Every case is a snippet of real, valid code in the language, shaped like code a developer wrote: a function or method with a name and a
body. It declares `expected = k`. It is run through the real pipeline:
`Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams()` then `StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice()`,
reading `equations[family]` for the function. Never `rule.search()` alone.

### Scoring

For each case let `found` be the family's count and `k` the expected count.

`found` is `equations[family]`, with one exception: **`args` is scored from the function-level arity**, the sum of `functions[].args` over the snippet's functions. `equations['args']` counts one hit per declared parameter *list* (an empty `f()` reads 1, zero-parameter signatures count), but the contract says args counts "the parameters a callable declares", and the parser oracle counts parameters through the same function-level arity. The runner reads that surface (`FAMILY_COUNTERS` in `tests/tools/family_planted_runner.py`; owner ruling 2026-12-01); the engine's `args` rule is not changed. Anonymous function literals and lambdas have no `functions[]` entry, so their parameters are not counted yet (#9890).

- `hits = min(found, k)` (planted constructs found), `extra = max(found - k, 0)` (false hits).
- **recall = sum(hits) / sum(k)** over all cases.
- **precision = sum(hits) / (sum(hits) + sum(extra))**; if nothing fired at all, precision is undefined and the cell scores 0.
- **score = min(recall, precision)** and **side = R or P** (the weaker side), exactly the parser cell's rules.

A fake-out case that fires counts fully against precision. A planted construct that is missed counts against recall. Counting `found`
beyond `k` as false hits also checks counts, not only presence.

Publish with the score: `n_plants`, `n_fakeouts`, the per-class pass table, and the Wilson 95% interval for each side. With 5 plants a
perfect recall has a lower bound of only 57%, so **the printed score is a floor on diligence, not an estimate of real-code recall**.

## 3. How the LLM builds the test (the workflow)

1. **Read the contract, not the rule.** Read the family's sentences in `gitgalaxy/standards/signal_contracts.py` (what it counts and what it
   does not) and the language specification. Do **not** read the family's regex in
   `gitgalaxy/standards/language_standards/languages/<lang>.py` until step 4. Cases written from the regex test only what the regex already does.
2. **List the constructs.** Write down every form of the construct the language has (every keyword, operator, call and idiom the contract
   counts), then every near-miss the contract says does not count.
3. **Write the case set** to `tests/planted/test_planted_<lang>.py` (one parametrised test per family). Each snippet must be valid code: it must
   parse with the language's own parser or compiler where one is installed (`ast.parse`, tree-sitter, `javac`, ...); say in the docstring
   which. A plant that does not parse is not a plant. Commit this version first. Its hash is the "blind" case set.
4. **Run it.** Only now read the rule. Every failing case is one of: an engine bug (a real miss or false hit), a bad case, or a contract
   ambiguity.
   - **Engine bug**: keep the case, mark it `@pytest.mark.xfail(strict=True, reason="https://github.com/squid-protocol/gitgalaxy/issues/<N>")`,
     and file one issue per root cause (check for duplicates first). Never delete a failing case, never pick a gentler keyword to make it pass.
   - **Bad case** (not valid code, or the contract does not count it): fix it and list the change in the PR. Say why in one sentence.
   - **Contract ambiguity**: stop and ask the owner; do not rule on it.
5. **Cases added after seeing results** are allowed, but each is labelled `added_after_run` and counted in a separate column. The blind case
   set's score is the headline.
6. **Independent review.** A second LLM reads only the contract and the case set (not the rule, not the results) and tries to name one fake-out
   class and one plant form the set misses. Add what it finds as `added_after_run`.
7. **Score; main records.** `python tests/tools/family_planted_runner.py --cases <file>` prints the row (counts, scores, intervals,
   per-class table, case-set hash, `"protocol": "SOP-004-v1"`): quote it in the PR body, but do not commit it. The `planted` section of
   `tests/family_validity_baseline.json` is regenerated on main from every committed case set by `family-validity-refresh.yml`
   (`tests/tools/family_validity_refresh.py`); a PR that commits the rows conflicts with its neighbours. The PR gate
   (`tests/tools/test_family_validity_refresh.py`) fails only when a committed row gets worse.

## 4. Plant forms: at least 5 distinct, chosen from the contract

Pick forms that differ in kind, not just in spelling of the same token:

| Form | What it checks |
|---|---|
| P1 minimal | the bare construct in the smallest valid function |
| P2 idiomatic | the way the language is normally written, in a 15 line function with other code around it |
| P3 alternate spelling | a different keyword, operator or call the contract counts (the rarest documented one, not just the first) |
| P4 layout | one-liner, multi-line split, deeply nested, after another construct, inside a lambda, closure or comprehension |
| P5 repeated | `k >= 2` in one function, including two on one line |
| P6 qualified or aliased | the construct reached through an import alias, a module prefix or a method call, where the language allows it |

## 5. Fake-out classes: at least 5 distinct, each a different adversarial move

| Class | Example shape (use the language's real syntax) |
|---|---|
| F1 line comment | `// <construct>` and `x = 1  // <construct>` |
| F2 block comment | multi-line, plus nested if the language nests |
| F3 string | the construct inside a string, including a string holding comment markers or an escaped quote, then a real comment |
| F4 identifier | the keyword as part of a longer name: `my_<kw>_val`, `<kw>s`, `do_<fn>(`, `Other.<fn>` |
| F5 near miss | a construct the contract says does not count (for `branch`: `end if`, `catch`, `assert`) |
| F6 other family | a construct that belongs to a neighbouring family (a sleep for `time_date_logic`; a plain `print` for `telemetry`) |
| F7 non-code text | doc comment, docstring, heredoc, raw or template string, markdown in a string |
| F8 shadowing | a user-defined function or variable with the construct's name |
| F9 line splice | a comment or string continued across a line by a backslash, a macro, or a continuation |

Use the language's **own** comment and string syntax. Never swap in a foreign comment style to make a case pass or fail.

## 6. Integrity rules (non-negotiable)

1. The headline score is the blind case set (step 3). Added cases are reported separately.
2. A case is never removed or weakened to raise a score; fix a bad case, with a reason in the PR.
3. Never claim a result without every plant case running through the full pipeline.
4. Measurement PRs and engine-fix PRs are separate. This protocol writes tests, baseline rows and issues; it does not edit rules.
5. Plants and fake-outs are written by an LLM from the contract. The score therefore measures what the authors thought of. It is not the same
   thing as a parser's corpus recall and must not be compared with one without the calibration in section 8.

## 7. Where the score goes

The rigor ladder on the README chart, lowest to highest: **grey** = a SOP-002 decoy test (no score); **light green** = a SOP-004 planted-construct
test (more rigorous: known constructs among fake-outs, scored like a parser); **blue** = a parser score. A cell with a baseline `planted` row is
drawn light green with its score and weaker side printed (hover: recall, precision, `n_plants`, `n_fakeouts`), ranked ahead of the grey cells.
Where a parser score also exists for the cell, the parser owns the colour and the cell stays blue, with the planted score shown beside it: the
parser number on top, and the planted number, starred, in a light-green strip along the bottom (the matrix shows a green corner and the hover). Planted cells do not tint further toward blue; whether
they ever should is a separate owner decision after the calibration below.

## 8. Calibration (optional, cheap, later)

Run SOP-004 on cells that already have a parser score and compare the two numbers. If planted scores track the parser scores, the grey
cells can be given a grade. This is the only claim SOP-004 makes about its own validity, and it is not made until it is measured.

## 9. Batching and PR checklist

Work 1 to 3 languages per PR, one family per case set; a first PR can be one language across several families.

- [ ] Protocol referenced: `SOP-004-v1` (`docs/agents/planted-test-protocol.md`)
- [ ] Case set committed before the rule was read (hash in the baseline row); at least 5 plant forms, 5 fake-out classes, 3 mixed cases
- [ ] Every snippet parses with the language's own parser or compiler, named in the docstring
- [ ] Every engine miss or false hit has a filed issue and `xfail(strict=True, reason=...)`
- [ ] Score, interval, per-class table and `added_after_run` count quoted in the PR body (main records the `planted` row after merge)
- [ ] Independent review by a second LLM recorded
- [ ] `pytest tests/planted/test_planted_<lang>.py` passes (xfails strict)
- [ ] Engine-fix PRs: section 10 followed (construct named, complete vocabulary, neighbours swept or listed open, every case edit listed with its ruling)
- [ ] `ruff_audit.py --ci`, `mypy_audit.py --ci`, `dead_key_audit.py --ci`, `doc_refs_audit.py --ci` pass with 0 new findings

## 10. Fixing what the planted test finds

Evidence: the Java, Go and JavaScript holdouts (`docs/agents/planted-holdout-java.md`, `-go.md`, `-javascript.md`, 2026-12-02). The first sets
scored 0.959, 0.982 and 0.965 after the fixes; fresh blind holdouts scored 0.914, 0.907 and 0.887. Families fixed by construct-level rules held
at 1.000; the losses were families fixed by token lists naming the first set's spellings (Go: `.Go(` added but not `wg.Wait`; `close`/`clear` but not
`os.Remove`; `Test` funcs but not `t.Errorf`; package atomics but not typed atomics). These rules apply to every engine-fix PR that closes a planted gap.

1. **Fix the construct the contract names, not the failing spelling.** Before editing a rule, write down which construct the contract sentence
   names and what makes its form (declaration shape, call-site shape, receiver type or import-bound name, annotation form). A fix that only
   appends the failing token to a list is incomplete. *Why: the spelling is one sample of the construct; the next author writes another.*
   What worked: a call counts when the receiver is declared as the right type in the file; "a call is `name(`, not a spelling".
2. **Where a vocabulary is unavoidable (a stdlib or framework API), make it the complete vocabulary of that API for the family**, name the API,
   and say so in the PR. *Why: half an API is the same bug as one spelling.*
3. **Sweep the neighbours before closing a gap.** List the sibling forms the same rule would still miss (`wg.Wait` beside `.Go(`, `os.Remove`
   beside `close()`, typed atomics beside `atomic.AddInt64`) and either cover them or name them as open in the PR. This extends the class
   sweep (`.claude/agents/gitgalaxy-pr-worker.md`, "Class sweep"); do not duplicate it.
4. **Holdouts.** Keep one blind holdout set per language. A holdout is **spent** the moment a fixer reads its cases: it becomes a regression
   set. Fixers never read the holdout they will be scored on unless they declare it spent. Report the holdout mean next to the planted mean and treat
   the gap as the honest accuracy. The next honest measurement is a freshly written blind set by an author who has not seen the fixes.
   *Why: a set read by the fixer measures the fixer.*
5. **Case edits are open and ruled.** Never delete or reword a plant, a fake-out or an expected count to raise a score. An edit is allowed only
   under a recorded owner ruling, or to correct a documented author count error; the PR body lists every edit with the ruling or the note. An
   owner-question xfail is released only by a ruling.
6. **Read the whole contract**: the contract text, the per-family rule-contract doc (`docs/branch_rule_contract.md`,
   `docs/short_circuit_rule_contract.md`, ...) and earlier rulings. Never filter contract lines by keyword (a worker that dropped lines containing
   "javascript" missed the `??` ruling and wrote 3 bad cases). When a ruling goes against a contract sentence, update the sentence in the same PR,
   in every place it is quoted (grep for it). *Why: a ruling the contract still contradicts gets re-asked and re-broken.*
7. **Reporting.** Planted scores on the set a rule was tuned against are optimistic; the blind-holdout mean is the honest figure. Say so wherever a
   planted score is described.
