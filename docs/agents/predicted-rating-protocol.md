# SOP-007: Predicted Rating of Unmeasured Keyword Cells (#12170)

**Protocol ID:** `SOP-007` (version `SOP-007-v1`, 2026-12-29)
**Purpose:** decide which keyword cells to check first
**Status:** provisional. The marks are on the charts on the owner's decision of 2026-12-29, ahead of the first review (section 5).
**Data:** `tests/extraction/keyword_depth/ledger/predictions.json`
**Rank:** the lowest rung of evidence, below a decoy test (`SOP-002`). It is never counted as tested.

A cell is one keyword family in one language. About half of the cells measured so far were bad on their first blind score. This
protocol estimates which of the unmeasured ones are likely to be bad, so that work starts there.

**It works well for that.** In the back-test, picking cells at random found a bad one 48% of the time. Picking cells marked x found one
76% of the time, about 1.6 times as many for the same effort. Cells marked with a check were bad 21% of the time, so they can wait.
The caveats in section 3 are about reading one mark as a test result, not about using the marks to order the work.

## 1. What a mark means

| Mark | Rating | Cells | Bad in the back-test |
|---|---|---:|---:|
| thin x | likely bad: 65% or more predicted chance | 153 | 211 of 278 (76%) |
| none | unsure | 83 | not drawn |
| thin check | likely good: 35% or less predicted chance | 122 | 63 of 301 (21%) |

"Bad" means the rule finds under half of a cell's blind planted forms.

A mark is drawn on the keyword-family charts and on the keyword-depth matrix. It has no fill, because a fill on those charts means a
test was run. It is not drawn where a parser, a blind set (`SOP-003`), a planted test (`SOP-004`) or a model-judged audit (`SOP-005`) has a result, or once
the cell has been scored. It never changes a cell's V level.

## 2. How the estimate is made

A logistic regression on three kinds of input:

1. **The family's record:** how much its rules missed in the languages already scored. This carries most of the signal.
2. **The size of the rule:** how many words it lists.
3. **Outliers:** how unusual the cell's hits per 1,000 lines are for its family and language in a corpus scan.

It was trained on 824 cells with a sealed blind score, using the rules from before the 2026-12-29 fixes. Each language was then
predicted by a model that had not seen that language:

| Inputs | AUC (0.50 = coin flip) |
|---|---:|
| Unusually low hit density alone | 0.58 |
| The family's record alone | 0.77 |
| All three | 0.80 |

The fitting scripts are in the owner's scratch folder (`kd-triage-2026-12-29`, local only), not in this repository.

## 3. Caveats

- **No test of the cell was run.** The estimate comes from other cells and from counts. It cannot say what is wrong.
- **About one check mark in five is wrong,** and about one x in four. That is good enough to order work, and not enough to say a given rule is right or wrong.
- **Mostly a statement about the family.** Where one language differs from the others, the estimate misses it.
- **It predicts missed forms, not false alarms.** In the same back-test these inputs barely predicted which rules fire on lookalikes.
  The 14 cells under `high_count` need their real matches read instead. That list is not drawn on the charts.
- **Small samples.** Most training cells had a handful of planted forms, so their own scores are rough.
- **Blind sets written by models** are the yardstick. A mark inherits any blind spot they have.
- **It ages.** A rating describes the rule as it was on the prediction date. If the rule has changed since, ignore the mark.

## 4. Using it

- `python tests/tools/keyword_depth.py ledger predictions` lists the cells, worst first.
- Work the likely bad cells first. Score some likely good ones too, or nobody learns whether a check mark can be trusted.
- When a rated cell gets its first blind score, add it under `outcomes` with the score of the rules **before** any fix, then run
  `ledger render`. The mark leaves the charts by itself.

## 5. Review and updates

The first review is due from 2027-01-05, once at least 20 likely bad and 15 likely good cells are scored. With fewer, wait.

- **Holds up:** at least 65% of the likely bad cells were bad, and at most 25% of the likely good ones. Keep the marks.
- **Does not:** take the marks off the charts and say so here.

These pass marks were proposed by the session that built the ratings, and the owner may change them.

New data may also be used to refit. Record how the old ratings did **first**, then publish the refit as a new version with its own
date. Never edit a single rating to match its result.

| Version | Date | Rated | Scored since | Result |
|---|---|---:|---:|---|
| `SOP-007-v1` | 2026-12-29 | 358 | 0 | not reviewed yet |
