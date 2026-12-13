---
description: "A living list of claims a skeptical reviewer would want that GitGalaxy doesn't have the"
---
# README Evidence Staging Roadmap

A living list of claims a skeptical reviewer would want that GitGalaxy doesn't have the
evidence for yet, plus two claims that don't need new data and should just be built. Nothing
in the "Gated" table goes into `README.md` until its activation trigger is literally true and
checkable in this repo — not "the script is half-written" or "we're pretty confident."
That's the same discipline `README.md`'s own "How we validated it" section (formerly "Accuracy, measured" and "Proof, Not Just Claims") already holds
itself to; this doc applies it to what hasn't been built yet.

Originated 2026-08-06 from an external review (paraphrased): the README's boldest claims
(planetary scale, AST replacement, universal logic extraction) aren't paired with the
benchmark/methodology/reproducibility/limitations a skeptical engineer needs before trusting
them — see `docs/how_to_maintain_the_readme.md` for the tone rules this roadmap exists to
enforce.

Update this doc whenever a gated item's trigger is met (move the row to "Shipped" and add the
claim to the README in the same PR) or whenever a new claim gets proposed for the README
before its evidence exists (add a row here instead of writing it into README.md early).

## Do now — no new data required

| Candidate addition | Why it's ready | Where it lands |
|---|---|---|

*(Empty as of this update — both rows previously here have shipped; see below.)*

## Gated — waiting on evidence

| Candidate addition | Status today | Activation trigger | Where it lands |
|---|---|---|---|
| Full-coverage manifest for the raw-output corpus | `gitgalaxy-raw-output`'s `corpus/v1/manifest.json` pins 323 repos, but the `v2.4.6/` batch actually archived there has output for 718 — the reproducibility claim currently covers less than half the real batch. Stated plainly in that repo's README rather than glossed over; see [gitgalaxy-raw-output#1](https://github.com/squid-protocol/gitgalaxy-raw-output/issues/1). | A `v2` manifest (or corrected `v1`) covering all 718 repos in `v2.4.6/`, with commit pins for each. | `gitgalaxy-raw-output/README.md`'s "Known gap" note gets deleted, not reworded |
| Head-to-head speed benchmark vs. a named scanner | Only a self-benchmark exists (643 repos in the README's speed chart as of the 2026-11-06 batch, no comparison baseline) | A runnable comparison script + committed results in a `benchmarks/` directory (can reuse the `language-crucible` corpus as the fixed input) | README.md "Every size, in seconds" → new "vs. Other Scanners" paragraph |
| Documented false-positive / false-negative rate | No labeled ground truth exists | A hand-labeled subset of `language-crucible` (or a dedicated labeled corpus) has measured precision/recall written up | README.md "Accuracy, measured" → new subsection |
| Independent / outside validation | No external contributors or citations yet | First externally-authored PR merges, or the project is cited/reviewed somewhere GitGalaxy didn't publish itself | New "Independent Validation" section — stays absent, not stubbed, until then |
| Written case studies (e.g. "we scanned Kubernetes") | Raw material is now substantially stronger than "partial" — `gitgalaxy-raw-output` has unedited scan artifacts (audit JSON, SQLite, LLM briefs) for hundreds of real repos, not just the earlier 170-Go-module Kubernetes SBOM claim and the OpenCV demo video. Still no *written* methodology+findings doc for any single repo. | A doc under `docs/case-studies/` (or similar) exists per repo, with real methodology and findings, drawing on the now-linked raw-output artifacts as its source data | New "Case Studies" section, one link per write-up |
| First-try proof rate for COBOL-to-Java ports ("N% of programs proven on the first attempt") | Only development data so far (CardDemo, the CICS crucible: public, and the porting rules were built on them); `docs/language_status/fresh_estate_trials.md` reads "no trial yet" | A fresh-estate trial closes under `tests/tools/trial.py` (estate never seen, system frozen at `trial start`, eligibility declared up front), ideally a private estate | README.md, "CICS to Java: ported, then proven", as one line with the trial's n and its estate kind |
| Conference talk / third-party blog coverage | None yet | It happens — don't manufacture a "Press" section to fill with nothing | Footer, one line, only once real |

## Shipped

| Candidate addition | Shipped | Where |
|---|---|---|
| Front-page rebuild after a seven-reviewer pass: Quickstart second with the free-tier key shown, a "What it has found" table (each study with its number and its stated limit), validation numbers refreshed against their sources (call links in 11 languages, imports in 43, the tri-comparison ledger at 210 of 267 ruled, keyword rungs from the chart), the speed headline changed from "< 1 s for most repositories" (44% on the 2026-11-06 batch) to the batch average, and detail kept on the page in collapsible sections. Every README now links up to its parent and down to its children | 2026-12-06 | README.md; `docs/how_to_maintain_the_readme.md`; `tests/tools/test_readme_network.py` |
| COBOL-to-Java with proof: each proven CardDemo port with its runs, COBOL branch coverage and mutation score, the CICS crucible's 17/17, and the limits (GnuCOBOL oracle, development data, no fresh-estate trial yet) | 2026-10-01 | README.md, "COBOL to Java: ported, then proven"; `gitgalaxy/tools/cobol_to_java/README.md` rewritten |
| Graph coverage disclosure: which languages' import and call graphs are measured, with n, and every unmeasured language named. Import graph measured in 20 of 59 languages, callee names in 11, call resolution in 3 (Python vs pyan3 and TypeScript vs the TypeScript checker, about 99.8% precision and about half recall; Java vs scip-java since #3783, 92.7% precision and 41.0% recall once #3835 chose overloads by argument count). Shipped as **in progress**, limitations-first. The chart is `docs/self_scan/graph_coverage_chart.svg`, from `tests/tools/graph_coverage_chart.py`, regenerated by `graph-comparison-history.yml` after every ledger refresh ([#3796](https://github.com/squid-protocol/gitgalaxy/issues/3796), [#3800](https://github.com/squid-protocol/gitgalaxy/issues/3800)) | 2026-09-26 | README.md "Accuracy, measured" (new "Graph validation: imports and calls (in progress)" subsection, under the tri-comparison chart) |
| Feature comparison table vs. Semgrep / CodeQL / Snyk / Dependabot | 2026-08-06, PR #1103-stack | README.md, "How This Compares, Architecturally" (after Weakness Classes) |
| Badge cleanup — drop unlinked superlative badges | 2026-08-06, PR #1103-stack | README.md header |
| `gitgalaxy-raw-output` linked as a third proof pillar (real-world-scale raw scan output, complementary to the curated golden-master corpus) | 2026-08-06 | README.md "Proof, Not Just Claims" (item 3) and "Benchmarks" |
| `language-crucible`'s README rewritten to lead with why it exists and explicitly name the CI mechanism as a "true golden diff," linking back to `README.md`'s Proof section | 2026-08-06 | `language-crucible/README.md` (separate repo) |
| Stale test-count fixed repo-wide: README.md and tests/README.md both cited 2,491/2,536 per-signature tests; actual collected count is 3,649 | 2026-08-06 | README.md, tests/README.md, `.claude/skills/readme-maintenance/SKILL.md` |
| "What Pain Point Does This Solve?" section, addressing external feedback that a first-time visitor couldn't tell within a minute whether GitGalaxy competes with CodeQL/Semgrep/SonarQube or does something else — explicit "this is not X" disambiguation linking to the comparison table, plus a real cited example (Kubernetes, 1.39M LOC, 50.83s scan) instead of an abstract claim | 2026-08-06 | README.md, right after the proof strip; also retitled "Whole-Repository Intelligence with a Security Layer" to lead with the "one graph, three consumers" framing instead of security-first branding |
| Restore the "0 dependencies" claim (stat line + badge) | 2026-08-06, [#1104](https://github.com/squid-protocol/gitgalaxy/issues/1104) — `PyYAML` moved from `pyproject.toml`'s `dependencies` into an optional `gitgalaxy[yaml]` extra; the 3 lazy-import call sites now raise/warn with an actionable install message instead of a silent no-op or bare `ImportError` | README.md stat line + badge |
| Fitted two-regime scan-speed model, replacing the "a handful of 20M+ LOC outliers take a few minutes" hand-wave: flat ~0.11s below ~4,258 LOC (fixed overhead), `time(s) ≈ 3.36e-05 × LOC^0.969` above it (R²=0.88, 599 repos) — both the knee and the exponent are derived from `gitgalaxy-raw-output`'s own batch data (`tools/generate_speed_telemetry.py`'s `compute_rate_model()`), not eyeballed. LOC-vs-time chart embedded from that repo's self-updating `speed_charts/latest/loc_vs_time.png`, so it never goes stale here | 2026-08-06 | README.md "What Pain Point Does This Solve?" (speed bullet) and "Proof, Not Just Claims" (item 3, plus the embedded chart) |
| Cross-language measurement-consistency claim, backed by a planted control corpus: [keyword-rosetta](https://github.com/squid-protocol/keyword-rosetta) plants the same 12-probe program in all 46 supported languages with exact known signal counts, so every cross-language divergence is measured bias, not opinion. Shipped limitations-first: the README states that only 3 of 33 metrics currently pass the strict cross-language gate (avg. 75% of languages within ±25% of median), names the weakest metrics, and links the validated deviation ledger + the findings-by-language index of filed GitGalaxy issues. Chart embedded from that repo's raw main-branch URL (same self-updating pattern as the speed chart) | 2026-08-31 | README.md "Accuracy, measured" (Keyword Rosetta subsection) + "Evidence, not just claims" bullet; full treatment in `docs/validation.md` |
| Measured structural-extraction accuracy cross-checked against Tree-sitter AND ctags (not just one, and with no reader treated as privileged ground truth): 24 of 45 languages get all three tools compared, 16 more get two, and the remaining 5 gg-only languages (`abap`, `dockerfile`, `jcl`, `livecode`, `yaml`) get a hand-reviewed manual-verification record instead of cross-tool agreement. Every disagreement is logged to a reviewed ledger (`docs/self_scan/tri_comparison_ledger.json`) and investigated by hand — not asserted. Backed by `tests/tools/tri_comparison_chart.py`, re-measured and re-charted automatically on every push touching the parsing engine — the same "always current, embedded from the repo" pattern as the speed chart above, not a one-time number. Superseded the earlier bi-comparison-only (Tree-sitter alone) version of this item; `python.md` under `docs/language_status/` already has its own §10 tri-comparison section built the same way, `javascript.md` still only has the earlier bi-comparison §9 | 2026-08-12, updated 2026-08-21 when the bi-comparison chart was retired in favor of this tri-comparison one | README.md "Proof, Not Just Claims" (item 4, embedding `docs/self_scan/tri_comparison_chart.svg`), and "One Graph, Not Five Separate Tools" (the "why not Tree-sitter" paragraph, which links to this measurement instead of asserting the tradeoff unbacked) |
