# How long each variable loop takes (estimates, one estate)

The CICS-to-Java workflow film shows four loops whose length depends on the estate. These are the estimates on it, for
CardDemo as a whole. **They are judgments drawn from pull request timestamps, not measured effort.** CardDemo is also
the estate the translator was built on, so a new estate may differ.

| Loop | Pull requests | Summed PR days | Days with a PR in progress | Elapsed days | Estimate | Confidence |
|---|---|---|---|---|---|---|
| Blocker report: 15 of 44 programs blocked, down to 2 | 17 | 1.5 | 1.4 | 20 | about 3 days | medium-low |
| Translator fixes for what the harness found | 26 | 3.7 | 3.6 | 22 | about 4 days | low |
| Model rewrite of the estate | not run | | | | about 1 day | low |
| Mutation testing | 103 so far | 9.1 | 7.4 | 67 | about 3 weeks | low |

- **Summed PR days** add each pull request from first commit to merge. Parallel work counts twice and work before the
  first commit is missed. **Days with a PR in progress** merge those intervals. CI, review queue and other waiting are
  inside both. The elapsed days shared the queue with unrelated work.
- **Blockers:** the estimate is above the 1.4 days to allow for work before the first commit. On unseen estates, the
  census estate took 3.3 days of this work, and blind estate 1 reached 25 of 29 programs in under half a day.
- **Rewrite:** only single programs were run (about 5 to 11 minutes each, experiment #10920). Scaling by size gives 4
  to 15 agent-hours. No large CICS program was tried.
- **Mutation:** 6 of 42 programs were done at the time of writing. The figure is the 7.4 days so far plus about 11 to
  finish. A faster runner (#10928) was not merged when this was written and is not counted on. Verdicts can lapse when
  the translator changes and then have to be redone.
- The pull requests in loops 1 and 2 were picked by hand. Record: [`loop_time_estimates.tsv`](loop_time_estimates.tsv).

Written 2026-12-12.
