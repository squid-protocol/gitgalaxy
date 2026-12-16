---
description: "BLAST-style Structural Fingerprint Search (SFS) with variation: finding unpatched vendored and copy-pasted code across multi-million-function corpora with zero build."
---
# Structural Fingerprint Search (Finding Unpatched Vendored Code)

> **File References:** [gitgalaxy/galaxyscope.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/galaxyscope.py) (`--include-vendor`), [gitgalaxy/core/aperture.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/core/aperture.py), [gitgalaxy/standards/gitgalaxy_config.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/gitgalaxy_config.py)

## Engineering Summary
Manifest-based security scanners (Dependabot, Snyk, Trivy, SBOM generators) read dependency manifests such as `package.json`, `pyproject.toml`, and `Cargo.toml`. When a project copies a library into `vendor/`, `third_party/`, `deps/`, or `src/`, or renames/modifies an upstream function in place, manifest scanners lose visibility.

GitGalaxy addresses this blind spot with **Structural Fingerprint Search (SFS) with variation** — a zero-build, BLAST-style alignment workflow over the SQLite knowledge graph produced by `galaxyscope --db-only --include-vendor`. Rather than predicting defects from a single function's metrics in isolation, SFS retrieves **homologous functions** across repositories within a bounded structural deviation (`1–3` bit-flips on the 61-signal presence mask, small `L1` distance, and a guard/branch delta) so engineers can inspect *why* two structural twins diverged.

> **Non-Disclosure Policy:** This page documents only methodology, benchmark measurements, and operational guardrails. Specific repositories, function names, and vulnerability details from active coordinated disclosures are intentionally omitted.

---

## Purpose
Enable zero-build detection of stale vendored libraries, unported upstream security fixes, and missing safety guards across large multi-repository corpora — without requiring compilation, package manifests, or identical function names.

## Problem Being Solved
1. **The Vendoring Blind Spot:** Vendored and copy-pasted C, C++, Python, and Go libraries rarely appear in package manifests, so automated dependency alerts never fire when upstream ships a security fix.
2. **Structure Alone Does Not Predict Bugs:** Empirical testing in [Temporal Crucible](https://github.com/squid-protocol/temporal-crucible) showed that standing per-file structural vectors do not predict vulnerabilities in isolation (AUC `0.479`). Comparative homology — aligning a function against its structural twins across a corpus and inspecting the diff — turns those same structural fingerprints into a high-precision retrieval index.

---

## Design

### 1. Indexing Vendored Code with `--include-vendor`
By default, GitGalaxy's Aperture Filter excludes `vendor/`, `third_party/`, `thirdparty/`, `3rdparty/`, and directories flagged by `VendorDirectoryDetector` so third-party code does not skew first-party health metrics.

Passing `--include-vendor` unlocks those vendored source directories for security auditing while continuing to exclude build outputs, VCS metadata, virtualenvs, and package-manager install trees (`.git`, `node_modules`, `venv`, `build`, `dist`):

```bash
galaxyscope path/to/repo --db-only --include-vendor
```

Across a 766-repository baseline corpus, enabling `--include-vendor` increased indexed vendored-path files by **116×** (`452` → `52,714` files, adding `+1.72M` functions).

### 2. Two Operating Modes

| Mode | Starting Input | Query Mechanism | Best Used For |
|---|---|---|---|
| **Mode A (Patch-First Alignment)** | Known upstream security fix (anchor function or patch pattern) | Indexed lookup + 61-signal vector similarity within bounded variation (`L1`, `1–2` bit-flips) | Fast, targeted sweeps for known high-severity CVEs across vendored/renamed copies |
| **Mode B (Blind Corpus-Wide Alignment)** | None (zero CVE list) | All-pairs SFS with bounded variation (`1–2` bit-flips, `1 ≤ L1 ≤ 6`) and non-zero guard/branch delta | Discovering unported security guards and forgotten forks across unrelated codebases |

### 3. Minimal SQLite Query Recipe
After scanning repositories with `--db-only --include-vendor` and merging into a corpus SQLite database, index `function_data(func_name)` for sub-second exact-name sweeps or load the 61 signal columns for name-blind vector search:

```sql
-- One-time index for sub-second Mode A lookups
CREATE INDEX IF NOT EXISTS idx_fn_name ON function_data(func_name);

-- Inspect candidate structural fingerprints for a target function family
SELECT f.repo_name, f.file_path, fn.func_name, fn.start_line, fn.loc,
       fn.struct_branch, fn.def_safety, fn.state_bailout_hits, fn.def_cleanup
FROM function_data fn
JOIN file_data f ON fn.file_id = f.id
WHERE fn.func_name = ?
  AND fn.loc >= 15;
```

For **name-blind (pure structural)** queries, compare the 61-signal presence bitmask (Hamming distance `≤ 2`) and `L1` distance across same-language functions with `loc >= 65` and non-zero signal count `nz >= 9`.

---

## Pipeline Integration

```mermaid
flowchart LR
    A["Target Repositories"] --> B["galaxyscope --db-only --include-vendor"]
    B --> C["SQLite Knowledge Graph (61-Signal Vectors)"]
    C --> D["Mode A (Patch-First) or Mode B (Blind All-Pairs)"]
    D --> E["Bounded Variation Filter (Bit-Flips + L1 + Guard Delta)"]
    E --> F["4-Step Triage Gate (Diff, Live HEAD, Reachability, Policy)"]
```

---

## Empirical Precision & Operational Guardrails

To measure where structural homology holds and where it breaks down, we audited **100 unique repository pairs** across five strata against raw source code on disk:

| Stratum | Sampled Pairs | True Lineage (`sim >= 0.55`) | False Collisions (`< 0.35`) | Lineage Precision |
|---|---:|---:|---:|---:|
| **Same-name near-twins** (`nz >= 9`, `L1 = 1..4`) | 25 | 24 | **0** | **96.0%** |
| **Mid-richness same-name near-twins** (`nz = 6..8`, `L1 = 1..3`) | 25 | 25 | **0** | **100.0%** |
| **Unpaired (different-name) exact** (`nz = 6..7`, `L1 = 0`) | 16 | 14 | **0** | **87.5%** |
| **Unpaired (different-name) near-twins** (`nz >= 8`, `L1 = 1..3`) | 17 | 8 | **8** | **47.1%** |
| **Cross-language** (`nz >= 6`, `L1 <= 2`) | 17 | 7 | **10** | **41.2%** |

Three practical guardrails follow directly from these measurements:
1. **Respect the size floor for name-blind search:** Relaxing both function-name matching and exact vector equality produces false collisions below ~60 LOC. Require `loc >= 65` and `nz >= 9` (or exact vector match `L1 == 0`) when searching without names.
2. **Stay within the same language or close dialect:** `C <-> C++` and `JS <-> TS` align cleanly; cross-family comparisons (`C <-> Python`, `Go <-> TS`) are noisy.
3. **Never report from a fingerprint match alone:** Structural alignment finds the homologous pair; source diffing and reachability verification determine whether a divergence is an actual unpatched security issue or a benign refactor.

---

## Mandatory 4-Step Triage Gate (Responsible Disclosure)

Every candidate surfaced by Mode A or Mode B must pass four gates before any maintainer is contacted:

1. **Lineage & Diff Verification:** Confirm genuine code lineage (`sim >= 0.70`) and a surgical security or bounds-guard diff against upstream.
2. **Live `HEAD` & Duplicate Check:** Verify the file is still unpatched on the target's live default branch and confirm no open issue or PR already tracks the fix.
3. **Build & Caller Reachability Proof:** Confirm the vendored file is actively compiled/imported in production builds and that callers can reach the vulnerable code path (filtering out dead code, test-only copies, and hardcoded safe inputs).
4. **Security Policy & Private Coordination:** Follow the project's `SECURITY.md` or private vulnerability reporting channel; do not publish identifying details while coordinated disclosures are underway.

---

## Performance Notes

Measured on a unified **927-repository `--include-vendor` corpus** (`1,874,534` files, **`11,663,346` functions**, `54,640` vendored-path files):
- **28-CVE Mode A sweep (indexed):** **0.35 seconds** total (`0.13s` SQL query across 11.66M functions + `0.22s` on-disk patch verification).
- **Name-blind single-CVE Mode A query:** **5.0 seconds** across 405,044 C/C++ functions.
- **Blind corpus-wide Mode B all-pairs sweep:** **21–53 seconds** across 766+ repositories.

## Limitations
* SFS operates on heuristic structural counts rather than compiler-resolved semantic IR; it identifies homologous candidates rapidly, while human or automated diff review confirms exploitability.
* `--include-vendor` intentionally keeps package-manager install trees (`node_modules`, `venv`, `Pods`) excluded so scans remain bounded to source-level vendoring.
