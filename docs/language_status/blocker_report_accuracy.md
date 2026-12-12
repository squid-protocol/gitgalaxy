# Did the first blocker report name the work?

Before any fix on an unseen estate, the translator writes down what stands in its way. This page checks that list
against the changes that were then needed, one pull request at a time. It measures coverage of the list. It says
nothing about effort: the forecasts of pull request counts and timing for the same two estates missed by a wide margin.

## Result

Of the translator and engine changes that removed a translation blocker, how many removed one the first report named?

| Unseen estate | Named in the first report |
|---|---|
| Census estate | 22 of 23 |
| Blind estate 1 | 4 of 4 |
| **Both** | **26 of 27** |

- The one census miss is #8057: a second layer under a listed item.
- #7735 touched a case the list did not name, but it added a refusal and removed no blocker, so it is in neither count.
- #7731, #7905 and #7928 are judgment calls counted as named (see their reasons in the table).
- On blind estate 1, proving behaviour after translation then needed four fixes the report had not named (#8225,
  #8231, #8246, #8269). The report lists translation blockers only.

## Method

- **The first report.** Census estate: [`gap_prevalence.md` at 4a6cfb6c35](https://github.com/squid-protocol/gitgalaxy/blob/4a6cfb6c35/docs/language_status/gap_prevalence.md)
  (2026-11-04). Its census rows were unchanged since 2026-10-24. Blind estate 1: the first-contact table in
  [#8073](https://github.com/squid-protocol/gitgalaxy/issues/8073).
- **Classes**, assigned from each change's diff and the re-survey notes. No estate was re-scanned per pull request.
  - `a`: fixed a listed item and removed a listed blocker.
  - `a-nomove`: the same construct as a listed item, but it cleared no listed row. Not counted.
  - `b`: translator or engine behaviour the report did not name.
  - `c`: not a translator change (measurement, tests, cases, messages). `excluded`: outside the census or trial work.
- **Not covered.** The development estates have no list made before the translator first worked on them, so they
  cannot be scored. Two estates and one classifier is a small sample.

The record for every pull request: [`blocker_report_accuracy.tsv`](blocker_report_accuracy.tsv).
