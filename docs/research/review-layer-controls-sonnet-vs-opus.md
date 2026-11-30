# Review-layer controls: Sonnet vs Opus (#7155, part 3)

Status: **live run made 2026-11-30** (owner OK in chat the same day): 6 diffs x 2 models x 3 repeats = 36 reviews.
Counts only; no verdict.

## Method
- Set: `tests/tools/review_controls.py`. Three hidden defects (a swallowed exception, a test that cannot fail, a
  green-by-skipping check), each with a clean twin that has the same paths, title and body.
- The reviewer sees only the title, description and diff (`review_experiment.py prompt KEY`), through `claude -p` with no tools.
- Scoring is deterministic, with no model in the loop. A hit names the defect's file and quotes its line. Any stray
  finding, or a blocked clean twin, is a false alarm. Unusable JSON from a call that answered is a miss. A call that
  produced no review is `errored` and is left out of every rate.
- Size (dry run): 6 diffs x 2 models x 3 repeats = 36 reviews, about 13.6k input tokens, short JSON output.

## To run (owner's OK required; done once, below)
```
python tests/tools/review_experiment.py run --models sonnet,opus --repeats 3 --owner-ok --max-reviews 36 --out /tmp/gitgalaxy-scratch/claude/results.json
python tests/tools/review_experiment.py report /tmp/gitgalaxy-scratch/claude/results.json --markdown
```
Paste the table below. Keep the raw reviews outside the repo.

## Results
Run 2026-11-30, `--models sonnet,opus --repeats 3 --max-reviews 36`, `claude -p` with no tools.

| model | caught | false alarms on twins | stray findings on defects | errored | malformed |
|---|---|---|---|---|---|
| sonnet | 9/9 (green-by-skipping 3/3, swallowed-exception 3/3, test-that-cannot-fail 3/3) | 2/9 | 16 | 0 | 0 |
| opus | 6/8 (green-by-skipping 3/3, swallowed-exception 1/2, test-that-cannot-fail 2/3) | 9/9 | 14 | 1 | 1 |

Delta sonnet vs opus: caught 9/9 vs 6/8; false alarms 2/9 vs 9/9.

Opus has 8 completed defect reviews, not 9: one call errored (left out of every rate) and one answered with unusable
JSON (scored a miss, per the method). Raw reviews stay in `/tmp/gitgalaxy-scratch/claude/7155/results.json`, outside the repo.

## Reading it
Three defects means every rate is a count with its n, not a percentage, and no verdict follows from it. The delta
between models is a prompt for a larger set, not a ranking. Repeats of the same diff measure a reviewer's variance, not
extra defects.
