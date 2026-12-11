# Fix history vs call graph: the four fresh C repositories at pinned commits (#8958)

Research only: it changes no engine output and no score. These are associations, never a risk claim.

**What ran.** `tests/tools/fix_ripple_study.py` with `--drop-noise` on libuv, libgit2, git and haproxy, full clones at the commits
pinned in [`fix_ripple_manifest.json`](fix_ripple_manifest.json), fixes since 2021-01-01, definition B unless a row says otherwise.
Two engines:

| column | engine | results file |
|---|---|---|
| study engine | `981e9ec`, the commit the study used | [`fix_ripple_fresh_results_981e9ec.json`](fix_ripple_fresh_results_981e9ec.json) |
| current engine | `43893d4a` | [`fix_ripple_fresh_results.json`](fix_ripple_fresh_results.json) |

On each engine a second run gave a byte-identical results file.

**Standing.** The study's numbers are **not** reproduced to the printed precision, on either engine. The H1 to H4 verdicts are the
same as recorded. H5, read for these four repositories only, differs: 3 of 4 reach 1.5x here, against 2 of 4 by the shares #8955
recorded.

## Results beside the recorded ones

Lifts are observed over size-model predicted touches, with a 95% bootstrap interval. "Recorded" is #8958 (H1 to H4) and #8955 (H5).

| H1 orchestrators | recorded | study engine | current engine |
|---|---|---|---|
| pooled | 1.23 (1.14-1.32) | 1.23 (1.14-1.33) | 1.22 (1.13-1.31) |
| libuv | 0.85 (0.62-1.22) | 0.78 (0.54-1.09) | 0.82 (0.57-1.19) |
| libgit2 | 1.02 (0.66-1.43) | 1.03 (0.67-1.39) | 1.02 (0.69-1.36) |
| git | 1.20 (1.08-1.32) | 1.38 (1.27-1.52) | 1.36 (1.23-1.49) |
| haproxy | 1.24 (1.14-1.36) | 1.21 (1.11-1.31) | 1.21 (1.10-1.31) |
| pooled clause / per-repo majority clause | pass / fail (2 of 4) | pass / fail (2 of 4) | pass / fail (2 of 4) |

| H2 lifecycle-named, fan-in >= 8 (withdrawn after wave 1) | recorded | study engine | current engine |
|---|---|---|---|
| pooled | 1.26 (0.72-1.91) | 1.34 (0.70-2.19) | 1.38 (0.66-2.20) |
| libuv | subset too small | 0.00, 4 functions | 0.00, 4 functions |
| libgit2 | subset too small | 0.00, 42 functions | 0.00, 42 functions |
| git | subset too small | 0.54 (0.00-1.78), 34 functions | 0.56 (0.00-1.75), 34 functions |
| haproxy | 1.31 (0.72-2.02) | 1.47 (0.72-2.37) | 1.50 (0.72-2.40) |
| verdict | fail | fail | fail |

| H3 fan-out partial Spearman | recorded | study engine | current engine |
|---|---|---|---|
| libuv / libgit2 / git / haproxy | +0.12 / +0.05 / +0.07 / +0.19 | +0.12 / +0.05 / +0.10 / +0.19 | +0.10 / +0.03 / +0.10 / +0.20 |
| verdict | pass (4 of 4 positive) | pass (4 of 4) | pass (4 of 4) |

| H4, pooled | recorded | study engine | current engine |
|---|---|---|---|
| consumer-ish | 1.14 (1.08-1.21) | 1.10 (1.04-1.17) | 1.11 (1.05-1.17) |
| producer-ish | 0.73 (0.62-0.84) | 0.70 (0.62-0.77) | 0.68 (0.62-0.75) |
| repositories with consumer above producer | 4 of 4 | 4 of 4 | 4 of 4 |
| verdict | pass | pass | pass |

H5: share of co-changed fix pairs within two call hops, observed against the directory-matched null.

| H5 | recorded | study engine | current engine |
|---|---|---|---|
| libuv | 54% vs 27% (2.0x) | 50.8% vs 26.5% (1.92x), 313 pairs | 53.0% vs 28.2% (1.88x), 313 pairs |
| libgit2 | 67% vs 46% (about 1.46x) | 62.7% vs 39.5% (1.59x), 241 pairs | 66.8% vs 42.7% (1.57x), 241 pairs |
| git | 62% vs 43% (about 1.44x) | 55.4% vs 37.9% (1.46x), 1796 pairs | 59.2% vs 39.9% (1.49x), 1796 pairs |
| haproxy | 66% vs 34% (about 1.94x) | 64.5% vs 33.8% (1.91x), 6721 pairs | 65.6% vs 34.8% (1.89x), 6721 pairs |
| repositories at 1.5x or more | 2 of 4 | 3 of 4 | 3 of 4 |
| verdict on this set | fail | pass | pass |

* No H5 verdict was recorded for the fresh set alone. "2 of 4, fail" is read off the per-repository shares in #8955. The
  pre-registered wave-2 result ("C: pass, 5 of 6") is a different set of repositories and was not rerun.
* The size-matched null (secondary, not pre-registered) gives 2 of 4 on both engines, so **fail**: 1.92 / 1.40 / 1.46 / 1.72 on the
  study engine and 1.86 / 1.39 / 1.49 / 1.71 on the current one (libuv / libgit2 / git / haproxy).

| any-commit control (def D), pooled | recorded | study engine | current engine |
|---|---|---|---|
| orchestrators | 1.29 | 1.35 (1.28-1.41) | 1.35 (1.29-1.41) |
| lifecycle | 1.64 | 1.88 (1.39-2.43) | 1.91 (1.45-2.44) |

The control still gives lifts at least as large as definition B, so the recorded reading (general change-proneness, not
bug-proneness) holds.

## What differs, and what is known about why

* **Engine.** Between the two engines no verdict changes. The largest move is libgit2's producer-ish lift: 0.45 (0.19-0.84) on the
  study engine, 0.83 (0.44-1.39) on the current one, so its interval now includes 1.
* **Not the engine.** The study engine run also misses the recorded figures (git's orchestrator lift, 1.38 against 1.20, most of
  all). The cause is **not isolated**. Candidates: the study's repository commits are lost; its scripts are lost, so the tool's
  pair, graph and null rules are rebuilt from a description; the list of removed directories may differ.
* **Clone depth.** A first pass on shallow clones (`--shallow-since=2020-12-01`) differed on git by a few commits: 3 definition-B
  touches and 3 H5 pairs, no verdict. A shallow boundary commit looks parentless, so the tool now refuses a shallow clone.
* **Tool fixes made before the first run on these repositories:** functions are sorted (scan row order fed the seeded
  bootstrap), verdicts are decided on unrounded values, H4 also passes on non-overlapping intervals as pre-registered, the scan
  runs this checkout's engine, and the noise-free copy keeps symbolic links as links. None of the verdicts above turns on the
  rounding or on H4's second clause.

## Limits

* The commits are reconstructed: each default branch's last first-parent commit at or before 981e9ec's date.
* Directories removed before the scan (union over the four): `contrib`, `deps`, `doc`, `docs`, `examples`, `test`, `tests`. Test
  or documentation trees under other names stayed in the scan, for example git's `t/` and `Documentation/`, haproxy's
  `reg-tests/` and libgit2's `fuzzers/`.
* Keyword fix detection, HEAD-only call graph, hunk-header attribution (renamed functions are dropped). Effects of 10-25% are small.
* The [Eagle Eye replication](eagle-eye-replication-2026-11-29.md) ran this tool on eight repositories at unpinned commits. Its
  pooled figures are over a different set and are not comparable with these. It predates the sort fix above.
* Not done: the temporal-crucible cross-check, an any-commit control for H5, and a committed expected-verdicts file for `check`.

## Rerun

Clone the four repositories (full history) outside this repository, check out the pinned commits, then:

```bash
python tests/tools/fix_ripple_study.py run --manifest docs/research/fix_ripple_manifest.json --corpora <clones> --drop-noise \
  --only libuv --only libgit2 --only git --only haproxy --out <file>
```

For the study engine, copy the tool into a checkout of `981e9ec` and run it there.
