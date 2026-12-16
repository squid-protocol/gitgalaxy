---
description: "Empirical evaluation and six-control audit of GitGalaxy BLAST-for-Code: high-precision 61-signal L1 true-twin/patch retrieval, extreme-tail defensive co-clustering, outlier-triage audits, and explicit falsifications of binary-lattice and general-forecasting claims."
---
# Claim 14 — BLAST-for-Code: True-Twin Patch Radar, Outlier Triage, and Empirical Controls

[Claim 12](03-12-seed-extend-and-keyword-lattices.md) established two-layer structural homology across repositories. **BLAST-for-Code** extends that foundation to corpus-scale comparison across `927` repositories (`11.66M` raw functions; `990,624` rich non-test functions across `699` repos in 5 modern languages, plus `148,323` rich non-test functions across `37` held-out languages).

Following the validation standard of [`temporal-crucible`](https://github.com/squid-protocol/temporal-crucible) (`docs/blast_ubc_controls_exploratory.md`, 2026-12-16), we subjected every Claim 14 hypothesis to **six language-, length-, and outcome-unconditioned controls (Controls A–F)**. Those controls sharply separate **what holds at massive scale** from **what was a statistical artifact**.

---

## 1. Two Validated Operating Regimes

### Regime A: Shared-Lineage Twin & Patch-Drift Radar (`61-signal log1p L1`)

Embedding **1,000 verified cross-repo true twins** (same non-generic function name `len >= 10`, distinct repositories, same language, `LOC` within `1.5×`) into a **250,000-function** cross-repo reference pool (strictly excluding the query's own repo; **Controls F & F2**):

* **`61-signal log1p L1` distance** outperforms Z-scored cosine and IDF cosine, achieving **`84.5%` Recall@1** (`87.9%` R@10, MRR `0.8564`, median rank `1`) overall—rising to **`89.9%` R@1** at `nz = 8..11` active signals and **`100.0%` R@1** at `nz >= 12`.
* Splitting the 1,000 twins by structural divergence proves this is not limited to byte-identical copies:

| Divergence Tier (`N = 1,000` in 250k pool) | Share | R@1 | R@10 | R@100 | Median Rank | MRR |
|---|---:|---:|---:|---:|---:|---:|
| **Exact clones** (`raw L1 == 0`) | 69.5% | **100.0%** | **100.0%** | 100.0% | **1** | 1.0000 |
| **Near-clones / 1–2 patch diffs** (`0 < log1p L1 <= 1.0`) | 11.6% | **76.7%** | **94.0%** | 99.1% | **1** | 0.8301 |
| **Moderate forks** (`1.0 < log1p L1 <= 3.0`) | 8.7% | 29.9% | 49.4% | 73.6% | 12 | 0.3747 |
| **Heavy forks** (`log1p L1 > 3.0`) | 10.2% | 2.9% | 7.8% | 12.7% | 6,983 | 0.0417 |

Even after a surgical security patch, lock fix, or leak cure modifies a vendored copy (`0 < log1p L1 <= 1.0`), `61-signal log1p L1` places the patched cross-repo twin at **rank #1 `76.7%` of the time** and in the **top 10 `94.0%` of the time** out of 250,000 functions.

### Regime B: Cross-Language Alignment & Extreme-Outlier Audit Triage

For unrelated codebases without shared lineage, GitGalaxy's 35-signal Universal Basal Configuration (UBC) acts as a **human-in-the-loop outlier-triage flashlight** rather than an automated statistical forecaster:

1. **Cross-Language Rosetta Alignment:** Learned linear Rosetta transforms ($W_{A\to B}$) boost name-blind cross-language retrieval **3.5×–5.0× MRR** (`4×–6× R@10`) on verified same-repo ports.
2. **Extreme-Tail Defensive Co-Clustering (Control A):** Against a `(Language × 20 LOC quantile)` column-shuffled independent null model on all `990,624` functions, real code shows **`0.87 bits` (`1.83×`)** of genuine 35-bit coupling overall and strong positive co-clustering in the upper tail: **`1.51×` more `k=7`** (`17,456` vs `11,577`), **`2.22×` more `k=8`** (`5,106` vs `2,299`), and **`5.60×` more `k=9`** (`1,395` vs `249`) functions than length and marginal rates predict.
3. **Domain-Specific Neighborhood Lift (Control C2):** Even when controlling for `(Language + LOC)`, same-language cure-masked neighbors improve blind recovery of rarer domain-specific defenses: **`def_cleanup`** (`31.6%` vs `20.7%`, `+10.9 pp`), **`def_telemetry`** (`19.7%` vs `11.5%`, `+8.2 pp`), and **`def_sync_locks`** (`7.1%` vs `0.0%`, `+7.1 pp`).
4. **Applied Audit Results:** Surfacing extreme high-complexity, zero-defense outliers alongside hardened peer blueprints yielded 4 source-verified IMS/Db2/MQ defects in AWS CardDemo COBOL/CICS in 18 seconds (`aws-samples/aws-mainframe-modernization-carddemo#156`) and 4 architectural hardening issues in GitGalaxy's own codebase (`#11143`–`#11146`).

---

## 2. Explicit Falsifications & Boundaries (`temporal-crucible` Controls A–E)

Earlier exploratory drafts of Claim 14 reported four broader claims that **did not survive proper controls** and are explicitly retired here:

| Retired Claim (v1) | Control Applied | Observed Null / Control Result | Why It Failed |
|---|---|---|---|
| **12-bit Top-200 (`96.7%`) proves universal lattice saturation** | **Control A:** `(Lang × LOC)` column-shuffled independent null (`990k` funcs) | Real Top-200 = `96.7%` (`H=5.10b`); **Null Top-200 = `96.7%`** (`H=5.30b`; coupling = `0.20b` / `1.15×`) | Skewed marginal signal frequencies + length already place `96.7%` of random functions into the same 200 masks (`1,631 / 4,096` is `39.8%` of the 12-bit hypercube). |
| **Monotonic `rung k -> median LOC` proves complexity climb** | **Control A:** Null `rung k -> median LOC` (`k=1..9`) | Real `39 -> 123` LOC vs. **Null `35 -> 112` LOC** | Coupon-collector effect: longer functions mechanically trigger more distinct signals even when signals are independent. |
| **"`79.2%` upward directional ratchet" in git history** | **Control B:** Unconditioned random sample (`N = 147` multi-commit funcs in `gitgalaxy/`, no `k_final >= 6` filter) | **`85.0%` (`125/147`) completely flat** (`mean k: 3.01 -> 3.05`); steps `18 up / 13 down` (`58.1%`, `p = 0.47`) | Outcome-conditioning / survivorship bias from filtering for functions that ended at `k >= 6`. Typical functions grow in LOC (`60 -> 96`) inside their birth pocket. |
| **"`cos >= 0.90` = `97.6%` have a cross-repo homolog"** | **Control E:** Real vs. `(Lang × LOC)`-shuffled null best-1 cosine (`100k` pool) | 26-signal skeleton: Real `98.3%` (`med 0.9983`) vs. **Null `98.5%` (`med 0.9975`)** | High-density sphere packing in 26D–35D Z-scored space causes scrambled vectors to hit `cos >= 0.98`; `cos >= 0.90` alone is not a low-FP homolog threshold. |
| **"Sprocket Map forecasts missing defenses (`54.7%` vs `45.4%`)"** | **Controls C & C2:** Exact **`(Language + LOC)`** marginal rate (`N = 1,200` blind evolved pairs) | **`(Lang + LOC)` gets `57.9%` Top-1 (`MRR 0.7494`)**, beating cross-lang (`54.7%`) and all same-lang neighbor models (`53.1%–55.8%`) overall | The `45.4%` global baseline pooled across languages, masking large per-language differences in `def_safety` and `state_bailout_hits`. |

---

## 3. Summary Standing

* **Use `61-signal log1p L1` (`L1 <= 1.0`, `nz >= 8`)** for automated, low-false-positive detection of vendored copies, forks, and 1–2 patch port-drift diffs (`94.0%` R@10 in `250k`).
* **Use Cure-Masked UBC comparison** as an **extreme-outlier triage flashlight** for human or agent code review (especially on `def_cleanup`, `def_telemetry`, `def_sync_locks`, and zero-defense high-complexity I/O/API functions), **not** as an automated next-bug oracle or an evolutionary progression model.
* Full control tables and methodology are archived in [`temporal-crucible`](https://github.com/squid-protocol/temporal-crucible) (`docs/blast_ubc_controls_exploratory.md` and `docs/journal/2026-12-16-blast-ubc-controls.md`).
