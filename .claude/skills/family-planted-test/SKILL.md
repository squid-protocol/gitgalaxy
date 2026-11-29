---
name: family-planted-test
description: Build and score a SOP-004 planted-construct test for one language and one keyword family (epic #8863) -- real-code plants in several forms plus adversarial fake-outs, run through the real Prism and StructuralExtractor, scored recall/precision/min like a parser cell, for cells with no parser.
---

# Planted-Construct Test (SOP-004)

Follow `docs/agents/planted-test-protocol.md`. In short:

1. Read the family contract (`gitgalaxy/standards/signal_contracts.py`) and the language spec. **Do not read the rule's regex yet.**
2. Write `tests/planted/test_planted_<lang>.py`: at least 5 plant forms (expected count `k >= 1`), 5 fake-out classes (`k = 0`), 3 mixed
   realistic functions with an exact `k`. Every snippet is valid code that parses with the language's own parser or compiler. Commit it
   before running.
3. Run through `Prism(...).split_streams()` then `StructuralExtractor(...).splice()`. Score: `recall = hits/k`, `precision = hits/(hits+extra)`,
   `score = min`, side = weaker one.
4. Every engine miss or false hit: one GitHub issue per root cause, case kept as `xfail(strict=True, reason=<issue url>)`. Never delete or
   soften a failing case, never swap in a foreign comment syntax, never edit a rule in the same PR.
5. A second LLM reviews the case set blind and names missing plant forms or fake-out classes; additions are labelled `added_after_run`.
6. Record the result in the baseline's `planted` section; the cell stays grey and prints its score.
