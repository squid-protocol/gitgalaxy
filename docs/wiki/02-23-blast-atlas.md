---
description: "Offline .npz sidecar atlas builder, 61-signal L1 twin/patch-drift radar, and extreme-outlier audit triage via gitgalaxy similar."
---
# BLAST Atlas & Twin Radar (`gitgalaxy similar`)

`gitgalaxy similar` turns any GitGalaxy SQLite scan database into a compact, pickle-free `.npz` sidecar atlas and runs two empirically validated structural-fingerprint queries—**100% locally, read-only, with zero source code uploaded and zero required install dependencies** (automatically accelerating with `numpy` when present).

For the six-control empirical audit behind these two modes, see [Claim 14](03-14-blast-for-code-ubc-lattice-evolution.md) and [`temporal-crucible`](https://github.com/squid-protocol/temporal-crucible) (`docs/blast_ubc_controls_exploratory.md`).

---

## 1. Building a Curated Sidecar Atlas (`gitgalaxy similar build`)

```bash
# Build a curated outlier-triage atlas (excludes tests/vendor/generated, deduplicates clones, caps repos @3,000)
gitgalaxy similar build corpus.db --out outliers_atlas.npz --preset outliers

# Build a vendored-code & patch-drift twin radar atlas (keeps vendor paths, enforces nz >= 8, loc >= 20)
gitgalaxy similar build corpus.db --out twins_atlas.npz --preset twins
```

### Built-In Curation Presets

Because shared-lineage twin hunting and cross-repo outlier triage have opposite dataset requirements, `gitgalaxy similar build` enforces two separate presets:

| Gate | `--preset twins` (Patch-Drift Radar) | `--preset outliers` (Audit Triage) |
|---|---|---|
| **Size & richness floor** | `loc >= 20`, `nz >= 8`, `sum >= 12` | `loc >= 25`, `nz >= 5`, `sum >= 12` |
| **Test & generated paths** | Excluded | Excluded |
| **Vendor paths** (`/vendor/`, `/third_party/`, `/deps/`) | **Kept** (primary target) | **Excluded** (prevents copy bias) |
| **Exact-clone deduplication** `(lang, norm_name, 61-vec)` | Off | **On** (caps identical copies to 1) |
| **Per-repo cap** (`--max-per-repo`) | Unlimited (`0`) | **`3,000`** (prevents giant monorepo dominance) |
| **Per-language cap** (`--max-per-lang`) | Optional (`0` = unlimited) | Optional (`0` = unlimited) |

---

## 2. Mode A — Shared-Lineage Twin & Patch-Drift Radar (`gitgalaxy similar twins`)

Finds vendored libraries, forks, and 1–2 patch port-drift differences using **`61-signal log1p L1`** distance (`L1 <= 1.0`, `nz >= 8`):

```bash
# Find all shared-lineage twins within L1 <= 1.0
gitgalaxy similar twins target_scan.db --atlas twins_atlas.npz --max-l1 1.0

# Filter for specific multi-axis mutation operators
gitgalaxy similar twins target_scan.db --atlas twins_atlas.npz --op lock-gain --json
```

Supported `--op` mutation-operator filters:
* `any` — all twins within `--max-l1`
* `defense-gain` — atlas twin adds a missing core defense (`0 -> >0`)
* `lock-gain` — atlas twin adds `def_sync_locks` or `arch_concurrency`
* `leak-cure` — atlas twin adds `def_cleanup` with identical `struct_branch`
* `branch-bitwise` — inverse branch-vs-bitwise swap (`d_branch * d_bitwise < 0`)
* `warning-fossil` — `FIXME`/`BUG`/`HACK` comment divergence (`d_state_fragile_debt != 0`)

---

## 3. Mode B — Extreme-Outlier Audit Triage (`gitgalaxy similar outliers`)

Spotlights high-complexity, zero-defense functions (`loc >= 50`, `branches >= 8`) against curated same-language peers at matched LOC (`<= 1.5×`), explicitly reporting the **`(Language + LOC)` background baseline**, structural lift, and a concrete hardened peer blueprint for human or agent inspection:

```bash
gitgalaxy similar outliers target_scan.db --atlas outliers_atlas.npz --min-loc 50 --min-branches 8
```

> **Scope note:** `outliers` is a human-in-the-loop triage flashlight for reviewing extreme zero-defense routines—not an automated defect oracle. Always compare `peers %` against the reported `(lang + LOC)` baseline and inspect the linked blueprint.

---

**[⬅️ Back to Master Index](index.md)**
