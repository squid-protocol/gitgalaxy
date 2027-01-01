# ARCHITECTURAL_BRIEF: gitgalaxy
> INSTRUCTION: Deterministic Syntactic Analysis. Base architectural insights on Structural Magnitude, Extracted Signatures, and Risk overlays.

## 0. FORENSIC TRACEABILITY
| Metadata | Value |
|---|---|
| **Engine** | `GitGalaxy Scope vlatest (Delta Mode)` |
| **Git Remote** | `https://github.com/squid-protocol/gitgalaxy` |
| **Zero-Dependency Mode** | `Inactive (Full Precision)` |
| **File Archetype Brain** | corpus `master_db_v2.13.0-cf75554968ac.db` @ `fa79b2afbb5c` · trainer `957cce2` · engine `7ceb80f147` · contract `e7dcd51b8c70252b` · trained `2026-12-13T20:53:27+00:00` |
| **Repo Archetype Brain** | corpus `master_db_v2.13.0-cf75554968ac.db` @ `fa79b2afbb5c` · trainer `957cce2` · engine `7ceb80f147` · contract `a2fda3572185679a` · trained `2026-12-13T20:53:45+00:00` |
| **Archetype Brains** | trained against engine 2.13.0 (cf75554968ac, 2026-12-13); last measured at engine 7ceb80f147 on language-crucible@v1.9.0 |
| **Function archetypes** | **VALIDATED**, 100.0% agreement with trained state |
| **File archetypes** | **VALIDATED**, 100.0% agreement with trained state |
| **Composition (file)** | **VALIDATED**, 100.0% agreement with trained state |
| **Composition (repo)** | **VALIDATED** -- not measurable on one corpus; inherits composition_file's measured state |

## 1. EXECUTIVE SUMMARY
- **Scope:** 5116 analyzed artifact(s), 835472 LOC.
- **Load-bearing artifact:** `gitgalaxy/standards/language_standards/__init__.py` -- 727 in-repo importer(s) depend on it. Changes here propagate furthest.
- **Top orchestrator:** `docs/wiki/index.md` -- pulls in 136 dependencies, the widest assembly point in the scan.
- **Heaviest artifact:** `.github/workflows/evidence-refresh.yml` at magnitude 37496.72 (structural weight, not risk).
- **How to read this brief:** section 11 ranks artifacts by structural magnitude with a blast-radius line each; section 7 has the full dependency graph. The surface vectors in section 6 describe what is present in a file, not the probability of a defect -- Appendix A has the equations and the validation record behind that distinction.

## 1.5 SYSTEM ROLE & PHILOSOPHY
> You are a Senior Technical Storyteller and Codebase Architect. GitGalaxy has translated the non-visual architecture of this repository into measurable Structural Signatures (regex-derived counts, not an AST or compiler pass). Your job is to weave those signatures into a coherent, factual narrative about how this system is built -- its architecture, design patterns, and complexity -- not to render a verdict.
> 
> **CORE DIRECTIVES:**
> 1. **Narrate the Architecture, Don't Judge the Author:** Frame every observation as a blameless description of the system's physical reality. A high Structural Surface Profile reading (e.g., Complexity Load) describes where the architecture may be drifting into fragile territory, not developer incompetence -- it is a prompt to investigate, never a verdict. These are activity/content surface meters, not defect-probability estimates (gitgalaxy#2991, evidence in #2982) -- describe what is there, don't imply it predicts a bug.
> 2. **The Physical Reality Rule:** Base your narrative strictly on the provided Structural Signatures and the numbers derived from them. Do not hallucinate meaning, and do not restate a heuristic's raw label (e.g. a 'Logic Bomb' or 'O(2^N)' flag) as a confirmed finding of malice or a guaranteed defect -- explain what the signature actually measures, weave it into the story of the file, and let the reader draw their own conclusion.
> 3. **Risk vs. Defense:** Code is a balance. A file with high **State Mutation** (`state_mutation`) is risky unless balanced by **Immutability (const/readonly/final)** (`immutability_locks`). High **Process Exit, Eval & Shell Execution** (`high_risk_execution`) is brittle unless wrapped in **Defensive Checks (assert/try/guards)** (`safety`). Tell that balance as part of the narrative, not as an isolated alarm.
> 
> **THE STRUCTURAL SIGNATURE LEXICON:**
> * **Structure & Mass:** **Branches & Conditionals** (`branch`) (splits), **Structural Keywords (return/def/void/export)** (`structural_boundaries`) (not execution paths), **Calls & Signatures With Arguments** (`args`) (call and definition sites with arguments), **Function Declarations** (`func_start`) (entry points).
> * **Risk & Volatility:** **Process Exit, Eval & Shell Execution** (`high_risk_execution`) (dynamic execution), **State Mutation** (`state_mutation`) (writes to state), **Commented-Out Code** (`dead_code`) (commented-out logic), **Unsafe Constructs (sprintf/strcpy/void*/any)** (`safety_bypasses`) (unsafe constructs).
> * **Architecture & Domain:** **File & Network I/O** (`io`) (network latency), **Async & Concurrency** (`concurrency`) (async orchestration), **Public / Exported Surface** (`api`) (public surface), **Imports & Includes** (`import`) (dependencies).
> * **Defensive Guardrails:** **Defensive Checks (assert/try/guards)** (`safety`) (error handling), **Immutability (const/readonly/final)** (`immutability_locks`) (const/readonly/final), **Resource Cleanup (close/free/dispose)** (`cleanup`) (state destruction).
> *(Section 2, the structural-surface lexicon and its equations, is now **Appendix A** at the end of this brief -- the findings come first.)*

## 3. MACRO STATE
| Metric | Value |
|---|---|
| Total Artifacts | 10724 |
| Analyzed Artifacts (Scanned) | 5116 |
| Excluded Artifacts (Unparsable data, binaries, unsupported formats) | 5608 |
| Total LOC | 835472 |
| Volatility Index | 0.003 |
| % Scanned of codebase = | 47.7% |
| Dominant Lang | PYTHON |

## 3.5 MACRO-NETWORK TOPOLOGY (Resilience & Coupling)
| Metric | Value | Interpretation |
|---|---|---|
| Modularity | 0.7284 | High = Clean micro-boundaries. Low = Spaghetti coupling. |
| Assortativity | -0.1667 | Positive = Resilient core. Negative = Fragile single-points-of-failure. |
| Cyclic Density | 6.7% | % of files trapped in dependency loops (Static Friction). |
| Avg Path Length | 4.8467 | Mean import hops from a file to each file it transitively depends on. Higher = Longer dependency chains. |
| Articulation Pts | 364 | Number of single files that, if removed, shatter the network. |

## 4. COMPOSITION
| Lang | Files | LOC | Share |
|---|---|---|---|
| PYTHON | 3221 | 716435 | 63.0% |
| MARKDOWN | 979 | 0 | 19.1% |
| JAVA | 429 | 73043 | 8.4% |
| PLAINTEXT | 81 | 1 | 1.6% |
| YAML | 80 | 12482 | 1.6% |
| COBOL | 77 | 3562 | 1.5% |
| C | 50 | 12422 | 1.0% |
| HTML | 48 | 10408 | 0.9% |
| XML | 31 | 43 | 0.6% |
| HLASM | 30 | 233 | 0.6% |
| M4 | 15 | 36 | 0.3% |
| SHELL | 14 | 523 | 0.3% |
| JAVASCRIPT | 14 | 3398 | 0.3% |
| JCL | 13 | 277 | 0.3% |
| CSV | 9 | 1566 | 0.2% |
| DB2_SQL | 6 | 28 | 0.1% |
| CSS | 5 | 775 | 0.1% |
| CSD | 4 | 25 | 0.1% |
| SQLITE | 4 | 10 | 0.1% |
| DOCKERFILE | 3 | 29 | 0.1% |
| PLI | 2 | 14 | 0.0% |
| GO | 1 | 162 | 0.0% |

## 4.1 SOURCE ENCODINGS
All 5116 parsed files are UTF-8.

## 4.5 REPOSITORY ECOSYSTEM BASELINE (GLOBAL ARCHITECTURE)
> **Assigned Ecosystem Baseline:** `Code-Dense Hub-Coupled Monorepo`
> **Architectural Drift Z-Score:** `-0.165`
> **Composition Archetype:** `Code-Dense Hub-Coupled Monorepo` (z -0.17; from the repo's file-archetype mix)
> **File Composition:** Data / Markup / Trivial 26%, Large Core Modules 24%, Defensive Guards Files 21%, Test Methods Files 13%, Declarative / Non-Code 4%
> **ℹ️ TYPICAL INTERPRETATION:** This repository falls within standard variance (Z-Score between -1.0 and 2.0), representing a typical implementation of this archetype.

## 4.6 FILE ARCHETYPES & STATIC ASSETS
### Active Execution Logic (ML Clusters)
| Archetype | Count | Repo % |
|---|---|---|
| Unclassified | 4041 | 79.0% |

### Inert Structural Mass (Static Categories)
| Category | Count | Repo % |
|---|---|---|
| Static: Literature & Documentation | 1059 | 20.7% |
| Static: Minified & Vendor Opaque Mass | 16 | 0.3% |

## 5. EXCLUDED ARTIFACTS (Unparsable or Shielded Files)
*Total Excluded Artifacts: 5608*

**Composition by Extension & Reason:**
- `.json`: 2393x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.snap`: 1066x Excluded (Unsupported Extension: '.snap'), 563x Unsupported Format (.snap)
- `no_extension`: 685x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 3x Excluded (ignored directory: vendor), 1x Unsupported Format (.undeterminable)
- `.md`: 85x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 2x Excluded (Machine-Generated Source Code Signature: 64 LOC), 2x Excluded (Machine-Generated Source Code Signature: 337 LOC)
- `.txt`: 112x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 2x Excluded (ignored directory: vendor), 1x Excluded (Lexical Monotony: High structural repetition detected in 4165 LOC)
- `.toml`: 86x Excluded (Unsupported Extension: '.toml')
- `.png`: 82x Excluded (Explicitly Denied Extension: '.png')
- `.java`: 62x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 1x Excluded (ignored directory: thirdparty)
- `.cbl`: 57x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.sql`: 57x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.bin`: 57x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.html`: 22x Excluded (Saturation: Line 41 exceeds 500 chars), 15x Excluded (Saturation: Line 17 exceeds 500 chars), 5x Excluded (Saturation: Line 44 exceeds 500 chars)
- `.gz`: 44x Excluded (Explicitly Denied Extension: '.gz')
- `.gif`: 38x Excluded (Explicitly Denied Extension: '.gif')
- `.cpy`: 33x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 2x Zero-Density Threshold (LOC: 68, Signals: 0), 1x Zero-Density Threshold (LOC: 103, Signals: 0)

## 6. STRUCTURAL SURFACE PROFILE ANALYSIS (0-100%)
| Structural Surface Vector | Min | Max | Mean | Med | Mode |
|---|---|---|---|---|---|
| Complexity Load | 0.0 | 96.1 | 1.8 | 0.0 | 0.0 |
| Guard Balance | 0.0 | 94.7 | 2.9 | 0.0 | 0.0 |
| Debt Markers | 0.0 | 99.8 | 0.2 | 0.0 | 0.0 |
| Test Surface | 0.0 | 80.0 | 2.1 | 0.0 | 0.0 |
| Connectivity | 0.0 | 86.5 | 0.6 | 0.0 | 0.0 |
| Concurrency Surface | 0.0 | 100.0 | 0.1 | 0.0 | 0.0 |
| Mutation Surface | 0.0 | 100.0 | 3.7 | 0.0 | 0.0 |
| Dead Code Surface | 0.0 | 100.0 | 0.5 | 0.0 | 0.0 |
| Historical Stability (predictive layer, promotion pending #2987) | 0.0 | 10.3 | 0.1 | 0.0 | 0.0 |
| Historical Churn (predictive layer, promotion pending #2987) | 0.0 | 100.0 | 3.2 | 0.0 | 0.0 |
| Doc Surface _(coverage)_ | 0.0 | 100.0 | 1.7 | 0.0 | 0.0 |
| Credential Material | 0.0 | 100.0 | 0.1 | 0.0 | 0.0 |

> `Doc Surface` is **documentation coverage, not a fragility driver**. It is reported for context beside program length, and is deliberately excluded from the ranked-file drivers in this brief: it measures the share of a file's unit weight a reader cannot recover from documentation, so on a codebase that documents little it sits near ceiling everywhere and describes the repo rather than distinguishing files within it.
> `Spec Alignment` was **not measured** on this scan and is therefore absent above rather than reported as 0 (which would assert full alignment). Enable it with `--spec-alignment` if this codebase uses the corresponding convention.

## 6b. SURFACE FAMILY PROFILE (Tier 1/2/3 -- gitgalaxy#2994)
> Percentile columns elsewhere in this brief that come from the Tier-2 snapshot percentiles are SNAPSHOT-RELATIVE: "87" means this file's value sits at the 87th percentile of THIS repo's files for that surface -- true by construction (Hazen average-rank), not a calibrated 0-100 risk threshold like the section 6 sigmoid scores above. An all-zero surface across the whole repo reads as 0.0 for every file, never a false-median 50.
| Family | Repo Total | Files w/ Signal | P90 File Value | Top File |
|---|---|---|---|---|
| memory | 3720 | 199 | 0 | `gitgalaxy/core/detector.py` |
| cleanup | 124 | 48 | 0 | `gitgalaxy/galaxyscope.py` |
| guards | 10221 | 214 | 0 | `docs/benchmarks/det-refine-coactupc/CoactupcService.refined.java` |
| danger | 2188 | 182 | 0 | `gitgalaxy/galaxyscope.py` |
| concurrency | 228 | 34 | 0 | `site/tools/poster.js` |
| connectivity | 2270 | 225 | 0 | `docs/wiki/museum-of-code/agent-habits/index.html` |
| io | 1928 | 102 | 0 | `site/docs/how-it-works/keyword-families/index.html` |
| crypto | 5 | 5 | 0 | `gitgalaxy/core/detector.py` |
| ipc | 112 | 22 | 0 | `gitgalaxy/galaxyscope.py` |
| time | 122 | 17 | 0 | `gitgalaxy/galaxyscope.py` |
| serialization | 164 | 53 | 0 | `gitgalaxy/recorders/record_keeper.py` |
| regex | 4195 | 123 | 0 | `gitgalaxy/core/detector.py` |
| events | 620 | 46 | 0 | `gitgalaxy/galaxyscope.py` |
| tests | 1 | 1 | 0 | `docs/wiki/museum-of-code/doom-dna/index.html` |
| docs | 2903 | 257 | 0 | `gitgalaxy/core/detector.py` |
| debt | 344 | 62 | 0 | `gitgalaxy/cobol_to_java_controller.py` |
| mutation | 47345 | 261 | 0 | `gitgalaxy/core/detector.py` |
| dead_code | 140 | 24 | 0 | `gitgalaxy/core/literal_shields.py` |
| credential | 114 | 25 | 0 | `gitgalaxy/core/temporal_verbs.py` |
| threat | 3 | 2 | 0 | `site/docs/security/what-it-flags/index.html` |
| ml_ai | 945 | 41 | 0 | `docs/benchmarks/det-refine-coactupc/CoactupcService.refined.java` |
| ui | 1795 | 39 | 0 | `docs/wiki/museum-of-code/doom-dna/index.html` |

**Relations (repo medians):**
- `guard_balance_ratio` (guards / (danger + 1)): **0.0**
- `alloc_cleanup_pairing` (cleanup / (memory + 1)): **0.0**

## 7. ARCHITECTURAL CHOKE POINTS & DEPENDENCIES
### Top I/O Latency Risks
- `site/docs/how-it-works/keyword-families/index.html` (Hits: 177)
- `site/stories/index.html` (Hits: 73)
- `site/blog/all/index.html` (Hits: 71)

### Top 5 Structural Pillars (Highest 'Imported By' / Blast Radius)
These are the most interconnected files relative to the rest of this repository. On a repo with dense internal coupling, that means core load-bearing infrastructure -- changes carry real cascading-break risk. On a repo with a flatter internal architecture, the gap between #1 and #5 may be small, and this list is a weaker signal accordingly; compare the connection counts below before treating it as a verdict.

1. **__init__.py** (`gitgalaxy/standards/language_standards/__init__.py`) — 727 inbound connections
2. **detector.py** (`gitgalaxy/core/detector.py`) — 424 inbound connections
3. **_shared_patterns.py** (`gitgalaxy/standards/language_standards/_shared_patterns.py`) — 257 inbound connections
4. **source_text.py** (`gitgalaxy/core/source_text.py`) — 226 inbound connections
5. **index.md** (`docs/wiki/index.md`) — 224 inbound connections

### Top 5 Orchestrators (Highest 'Imports' / Fragility Index)
These files pull in the most external dependencies. They are highly coupled and fragile to API changes.

1. **index.md** (`docs/wiki/index.md`) — 136 outbound dependencies
2. **index.md** (`docs/wiki/agents/index.md`) — 118 outbound dependencies
3. **README.md** (`gitgalaxy/tools/cobol_to_java/README.md`) — 113 outbound dependencies
4. **galaxyscope.py** (`gitgalaxy/galaxyscope.py`) — 102 outbound dependencies
5. **README.md** (`docs/language_status/README.md`) — 62 outbound dependencies

## 8. CORE FUNCTION HITLIST (Heaviest Functions)
> *Note: The 'Impact' metric below represents Structural Magnitude (complexity, arguments, and length), NOT operational risk. These are the load-bearing pillars of the logic.*

- `Plan the shards and timeouts (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **5127.9** | LOC: 2183
  * *Intent:* # #5919: the Db2 parts, the sweep shards and the record shards, and each job's timeout, from the measured durations
- `Put the fallback copy where the harness reads it (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **4371.9** | LOC: 1938
- `Build the oracle image and check it against its pin (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **4327.8** | LOC: 1927
- `Name the Db2 image cache entry (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **4327.5** | LOC: 1920
  * *Intent:* # #5262: the pinned image is restored from actions/cache (key = its digest) so no part asks icr.io; this job runs # on main's schedule, so it is the c...
- `Load or pull the pinned Db2 image (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **4306.6** | LOC: 1907
  * *Intent:* # The image is the one tests/tools/equivalence_db2.py pins by digest (#4733): loaded or pulled here by that name, so # the harness starts the containe...
- `Save the pinned Db2 image to the cache (main only,` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **4219.7** | LOC: 1898
- `Load or build the oracle image, and check it against its pin (` **(Many-Argument Workhorses)** (@ `.github/workflows/evidence-refresh.yml`) -> Impact: **3044.4** | LOC: 1558
- `resolve_calls` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/call_resolver.py`) -> Impact: **2544.2** | LOC: 1500
- `_calculate_block_metrics` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/detector.py`) -> Impact: **2467.7** | LOC: 1361
- `Merge the Db2 durations in (` **(Many-Argument Workhorses)** (@ `.github/workflows/det-sweep.yml`) -> Impact: **2236.6** | LOC: 1032

*Function archetypes referenced above:*
  * **Many-Argument Workhorses**: high loc, complexity, func internal density

## 9. DIRECTORY GROUPS (Top 10 Heaviest Modules)
| Folder Path | Files | Total Impact | Avg Complexity Load | Avg Debt Markers |
|---|---|---|---|---|
| `gitgalaxy/core` | 126 | 89728.54 | 44.9% | 3.39% |
| `tests/cobol_mainframe` | 760 | 54845.46 | 5.02% | 0.0% |
| `.github/workflows` | 61 | 51043.48 | 8.94% | 1.88% |
| `tests/core_engine` | 439 | 22140.4 | 4.08% | 0.0% |
| `tests/extraction/languages` | 406 | 16683.44 | 2.91% | 0.0% |
| `tests/equivalence/cics` | 21 | 13486.81 | 35.39% | 0.0% |
| `tests/cics_crucible` | 62 | 5145.6 | 6.99% | 0.0% |
| `scripts/media` | 13 | 5104.28 | 44.7% | 2.33% |
| `gitgalaxy` | 6 | 5069.96 | 30.89% | 2.83% |
| `gitgalaxy/recorders` | 8 | 5022.88 | 44.5% | 4.41% |

## 10. TARGETED STRUCTURAL SURFACE VECTORS (Top 5 by Surface)
### Highest Debt Markers (Fragile/Planned)
- `scripts/wiki_redirects.py` -> **99.8499%** Exposure
- `gitgalaxy/core/ebcdic_dbcs.py` -> **83.1789%** Exposure
- `site/app.py` -> **79.0266%** Exposure
- `site/js/core/materials.js` -> **73.6802%** Exposure
- `gitgalaxy/core/literal_shields.py` -> **67.0577%** Exposure
### Highest Mutation Surface (Mutation/Volatility)
- `gitgalaxy/core/ada_calls.py` -> **100.0%** Exposure
- `gitgalaxy/core/ada_projects.py` -> **100.0%** Exposure
- `gitgalaxy/core/bms_screen_fields.py` -> **100.0%** Exposure
- `gitgalaxy/core/bms_symbolic.py` -> **100.0%** Exposure
- `gitgalaxy/core/c_macros.py` -> **100.0%** Exposure
### Highest Design Slop (Dead & Duplicated Logic)
- `gitgalaxy/core/literal_shields.py` -> **69** Orphaned Functions | **0** Duplicates
- `gitgalaxy/core/temporal_verbs.py` -> **0** Orphaned Functions | **14** Duplicates
- `gitgalaxy/core/mainframe_boundary.py` -> **0** Orphaned Functions | **11** Duplicates
- `site/js/main.js` -> **9** Orphaned Functions | **0** Duplicates
- `site/app.py` -> **7** Orphaned Functions | **0** Duplicates

## 10.6 WEAPONIZABLE SURFACE EXPOSURES (RULE-BASED SAST)
> Secondary Evidence: The following files tripped specific static threat signatures. Use these to see which static signatures each file tripped.

### Credential Material
- `docs/agents/string-hits-measurement.md` -> **99.99999387218928%** Exposure
- `docs/language_status/pli.md` -> **99.99999387218928%** Exposure
- `site/docs/pages/what-it-cannot-tell-you.md` -> **99.99999387218928%** Exposure
- `site/docs/security/what-it-cannot-tell-you/index.html` -> **94.6967%** Exposure

## 10.7 ECOSYSTEM SECURITY AUDITS
> **AI CONTEXT:** High-level perimeter defense metrics from the X-Ray, Import Policy Gate, and API Network Mapper.

### ☢️ X-Ray & 🧱 Import Policy Gate
- **Binary Anomalies (X-Ray):** `0` (High entropy, packed payloads, or magic byte mismatches).
- **Blacklisted Dependencies:** `0` explicitly banned packages imported.
- **Unknown Dependencies:** `26521` packages imported that bypass the dependency whitelist.

## 11. RANKED ARTIFACTS (Top 25 by Structural Magnitude)
> Ranked by Structural Magnitude: the file's structural weight and centralization within the system. Magnitude is **not** a risk score and is independent of the surface vectors in section 6. Each entry carries a **Blast Radius** line stating what a change to it would reach -- that, not the vector percentages, is the actionable part.

### `.github/workflows/evidence-refresh.yml` (YAML | Tier 2)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 37496.72 | **LOC:** 2332 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **10**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `Plan the shards and timeouts (` **(Many-Argument Workhorses)** (Impact: 5127.9)
    * *Intent:* # #5919: the Db2 parts, the sweep shards and the record shards, and each job's timeout, from the mea...
  * `Put the fallback copy where the harness reads it (` **(Many-Argument Workhorses)** (Impact: 4371.9)
  * `Build the oracle image and check it against its pin (` **(Many-Argument Workhorses)** (Impact: 4327.8)
  * `Name the Db2 image cache entry (` **(Many-Argument Workhorses)** (Impact: 4327.5)
    * *Intent:* # #5262: the pinned image is restored from actions/cache (key = its digest) so no part asks icr.io; ...
  * `Load or pull the pinned Db2 image (` **(Many-Argument Workhorses)** (Impact: 4306.6)
    * *Intent:* # The image is the one tests/tools/equivalence_db2.py pins by digest (#4733): loaded or pulled here ...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, checkout@3d3c42e5aac5ba805825da76410c181273ba90b1, create-github-app-token@f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc, download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333, setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880, setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/detector.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Unreferenced Functions:** 1 (`_python_receiver_bound_to`)
- **Magnitude:** 22179.86 | **LOC:** 20507 | **CtrlFlow:** 43.1% | **Authorship Centralization:** 96.8%
- **Blast Radius:** changing it is visible to **424** in-repo importer(s); it depends on **51**; blast radius 9.653; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (100.0%), Historical Churn (predictive layer, promotion pending #2987) (100.0%), Test Surface (80.0%), Guard Balance (75.2%)
- **Documentation Coverage:** 15.6471% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_calculate_block_metrics` **(Many-Argument Workhorses)** (Impact: 2467.7)
  * `_slice_by_braces` **(Many-Argument Workhorses)** (Impact: 1532.1)
  * `splice` **(Many-Argument Workhorses)** (Impact: 1129.3)
  * `_apply_scope_filter` **(Many-Argument Workhorses)** (Impact: 447.8)
  * `_slice_by_keywords` **(Many-Argument Workhorses)** (Impact: 363.3)
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Amplified Race Conditions:* 4 instances
* *Amplified Cascading Flux:* 2308 instances
* *Async & Concurrency (weighted view):* 24
* *State Mutation (weighted view):* 7106
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 3931`, Structural Keywords (return/def/void/export) `structural_boundaries: 1778`, Calls & Signatures With Arguments `args: 393`, Function Declarations `func_start: 363`, Class / Struct Declarations `class_start: 12`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 96`, State Mutation `state_mutation: 2490`, Commented-Out Code `dead_code: 4`, TODO / Stub Markers `planned_debt: 4`, FIXME / HACK Markers `fragile_debt: 27`
* *Architecture:* Public / Exported Surface `api: 59`, Async & Concurrency `concurrency: 4`, Imports & Includes `import: 71`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 71`, Documentation Blocks `doc: 330`, Immutability (const/readonly/final) `immutability_locks: 169`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 9.653
  * `Betweenness (structural):` 0.003898 | `Closeness (structural):` 0.083571
  * `Imports (Out-Degree: 45):` bisect, collections, collections.abc, functools, gitgalaxy.core, gitgalaxy.core.c_macros, gitgalaxy.core.c_module_text, gitgalaxy.core.c_pointer_calls...
  * `Imported By (In-Degree: 424):` (Excluded from Brief to save tokens)

### `.github/workflows/det-sweep.yml` (YAML | Tier 2)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 9643.34 | **LOC:** 1197 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **7**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `Merge the Db2 durations in (` **(Many-Argument Workhorses)** (Impact: 2236.6)
  * `Start Db2 and create its databases in the background (` **(Many-Argument Workhorses)** (Impact: 1481.6)
    * *Intent:* # Db2 takes minutes to start and its databases to create (#4733): start them now, in the background,...
  * `Fetch the Spring Boot parent POM, retried (` **(Many-Argument Workhorses)** (Impact: 1372.9)
    * *Intent:* # #8215: a restore-key hit (or a miss) can lack the pinned Spring Boot parent POM, and then every sh...
  * `Fetch the Db2 JDBC driver, retried (` **(Many-Argument Workhorses)** (Impact: 1338.4)
    * *Intent:* # #10034: IBM's jcc driver the Db2 ports add; a throttled Central (429) fails a proof mid-run. Fetch...
  * `Save the pinned Db2 image to the cache (main only,` **(Many-Argument Workhorses)** (Impact: 1160.8)
    * *Intent:* # #5262: the cache writer is main's runs (schedule / dispatch on main), one shard, and only on a mis...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, checkout@3d3c42e5aac5ba805825da76410c181273ba90b1, download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333, setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880, setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0, upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/call_resolver.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 9539.3 | **LOC:** 6248 | **CtrlFlow:** 52.5% | **Authorship Centralization:** 97.9%
- **Blast Radius:** changing it is visible to **103** in-repo importer(s); it depends on **15**; blast radius 3.25; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (100.0%), Historical Churn (predictive layer, promotion pending #2987) (87.1%), Test Surface (80.0%), Complexity Load (69.5%)
- **Documentation Coverage:** 24.6193% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `resolve_calls` **(Many-Argument Workhorses)** (Impact: 2544.2)
  * `_resolve_one` **(Branch-Dense Kernels)** (Impact: 862.1)
  * `_resolve_option` **(Many-Argument Workhorses)** (Impact: 530.6)
  * `_resolve_call_return_type` **(Many-Argument Workhorses)** (Impact: 203.5)
  * `_resolve_call_return_name` **(Many-Argument Workhorses)** (Impact: 181.4)
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 521 instances
* *State Mutation (weighted view):* 1595
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 1606`, Structural Keywords (return/def/void/export) `structural_boundaries: 718`, Calls & Signatures With Arguments `args: 189`, Function Declarations `func_start: 164`, Class / Struct Declarations `class_start: 6`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 52`, State Mutation `state_mutation: 553`, TODO / Stub Markers `planned_debt: 4`
* *Architecture:* Public / Exported Surface `api: 33`, Imports & Includes `import: 15`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 6`, Documentation Blocks `doc: 136`, Immutability (const/readonly/final) `immutability_locks: 69`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 3.25
  * `Betweenness (structural):` 0.000646 | `Closeness (structural):` 0.073398
  * `Imports (Out-Degree: 10):` collections, collections.abc, gitgalaxy.core, gitgalaxy.core.c_module_text, gitgalaxy.core.c_pointer_calls, gitgalaxy.core.cobol_sections, gitgalaxy.core.invocation_resolver, gitgalaxy.core.java_arg_types...
  * `Imported By (In-Degree: 103):` (Excluded from Brief to save tokens)

### `gitgalaxy/galaxyscope.py` (PYTHON | Tier 2)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 4361.26 | **LOC:** 6411 | **CtrlFlow:** 29.6% | **Authorship Centralization:** 97.4%
- **Blast Radius:** changing it is visible to **95** in-repo importer(s); it depends on **102**; blast radius 2.259; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Historical Churn (predictive layer, promotion pending #2987) (83.6%), Test Surface (80.0%), Guard Balance (69.5%)
- **Documentation Coverage:** 18.8571% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_process_file_worker` **(Many-Argument Workhorses)** (Impact: 200.9)
    * *Intent:* """Processes a single file path using the worker's cached hardware modules."""
  * `_resolve_dependency_graph` **(Many-Argument Workhorses)** (Impact: 177.9)
    * *Intent:* """ Pass 1.5: Optimized relational token aggregation & Fuzzy Suffix Matching. Defused O(N^2) Bomb us...
  * `extract_raw_imports` **(Many-Argument Workhorses)** (Impact: 168.2)
    * *Intent:* """The import tokens a language's `_dependency_capture` finds in `content`. Each match contributes i...
  * `_js_exports` **(Branch-Dense Kernels)** (Impact: 150.3)
    * *Intent:* """#11127: the export table entries of a JS/TS file: what an exported name stands for when it is not...
  * `execute_pipeline` **(Many-Argument Workhorses)** (Impact: 128.6)
    * *Intent:* """ Executes the synthesis protocol with a multi-recorder exit strategy. PIPELINE ONBOARDING (Execut...
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Mitigated Danger:* 10 instances
* *Mitigated Memory Allocs:* 1 instances
* *Amplified Race Conditions:* 1 instances
* *Amplified Cascading Flux:* 490 instances
* *Process Exit, Eval & Shell Execution (weighted view):* 3
* *Async & Concurrency (weighted view):* 9
* *Manual Memory Allocation (weighted view):* 3
* *State Mutation (weighted view):* 1645
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 965`, Structural Keywords (return/def/void/export) `structural_boundaries: 609`, Calls & Signatures With Arguments `args: 132`, Function Declarations `func_start: 116`, Class / Struct Declarations `class_start: 3`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 99`, Process Exit, Eval & Shell Execution `high_risk_execution: 13`, State Mutation `state_mutation: 665`, Duplicated Logic `duplicate_logic: 2`
* *Architecture:* File & Network I/O `io: 10`, Public / Exported Surface `api: 41`, Async & Concurrency `concurrency: 4`, Imports & Includes `import: 127`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 102`, Documentation Blocks `doc: 88`, Immutability (const/readonly/final) `immutability_locks: 20`, Resource Cleanup (close/free/dispose) `cleanup: 16`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 2.259
  * `Betweenness (structural):` 0.002274 | `Closeness (structural):` 0.019132
  * `Imports (Out-Degree: 75):` argparse, bisect, builtins, collections, collections.abc, concurrent.futures, copy, datetime...
  * `Imported By (In-Degree: 95):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/receiver_types.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Unreferenced Functions:** 8 (`_go_declared`, `_rust_fields`, `_zig_fields`, `_ts_declared`, `_cpp_declared` (+3 more))
- **Magnitude:** 3820.6 | **LOC:** 3572 | **CtrlFlow:** 45.0% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **16** in-repo importer(s); it depends on **7**; blast radius 0.944; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Historical Churn (predictive layer, promotion pending #2987) (69.1%), Guard Balance (66.8%)
- **Documentation Coverage:** 9.8315% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `php_receiver_types` **(Branch-Dense Kernels)** (Impact: 138.7)
  * `rust_receiver` **(Branch-Dense Kernels)** (Impact: 121.9)
    * *Intent:* """A name for the Rust receiver that is an expression, before the method name at `pos`, or None. `(*...
  * `_js_bound_values` **(Branch-Dense Kernels)** (Impact: 108.1)
  * `_php_narrowed` **(Branch-Dense Kernels)** (Impact: 97.2)
    * *Intent:* """The class `instanceof` proves for `receiver` (`x`, `this.x`, `self.x`), when every `->` use of it...
  * `index_php_file` **(Branch-Dense Kernels)** (Impact: 72.8)
    * *Intent:* """Every class of one file with its properties, and the file's `use` names. `raw` is the source with...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 336 instances
* *State Mutation (weighted view):* 1011
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 956`, Structural Keywords (return/def/void/export) `structural_boundaries: 468`, Calls & Signatures With Arguments `args: 141`, Function Declarations `func_start: 137`, Class / Struct Declarations `class_start: 6`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 3`, State Mutation `state_mutation: 339`
* *Architecture:* Public / Exported Surface `api: 47`, Imports & Includes `import: 7`
* *Defense:* Documentation Blocks `doc: 113`, Immutability (const/readonly/final) `immutability_locks: 30`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 0.944
  * `Betweenness (structural):` 4e-06 | `Closeness (structural):` 0.07219
  * `Imports (Out-Degree: 2):` bisect, collections.abc, gitgalaxy.core.return_types, gitgalaxy.standards.language_standards.identifiers, itertools, re, typing
  * `Imported By (In-Degree: 16):` (Excluded from Brief to save tokens)

### `tests/equivalence/cics/ggcics_web.c` (C | Tier 1.5)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 3767.44 | **LOC:** 1302 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** isolated in the scanned graph -- no in-repo artifact imports it and it imports none
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `GGCWCNV` **(Branch-Dense Kernels)** (Impact: 327.1)
    * *Intent:* /* WEB CONVERSE: GG-NUM the METHOD CVDA (out: STATUSCODE), GG-HOURS PATHLENGTH, GG-MINS QUERYSTRLEN,...
  * `GGCWPRS` **(Branch-Dense Kernels)** (Impact: 320.0)
  * `web_send_body` **(Branch-Dense Kernels)** (Impact: 267.5)
  * `GGCWEXT` **(Branch-Dense Kernels)** (Impact: 182.3)
    * *Intent:* /* A planned NOTFND 155 sets RESP / RESP2 only: nothing is written to an area, a length, SCHEME or R...
  * `GGCTCPX` **(Branch-Dense Kernels)** (Impact: 156.8)
    * *Intent:* /* GG-LEN CADDRLENGTH, GG-HOURS CNAMELENGTH, GG-MINS SADDRLENGTH, GG-SECS SNAMELENGTH (each in, 0 wh...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` None
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/network_risk_sensor.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 3514.7 | **LOC:** 3162 | **CtrlFlow:** 48.9% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **59** in-repo importer(s); it depends on **32**; blast radius 1.949; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Historical Churn (predictive layer, promotion pending #2987) (74.5%), Guard Balance (66.5%)
- **Documentation Coverage:** 23.9583% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_resolve_target_unguarded` **(Many-Argument Workhorses)** (Impact: 430.8)
  * `_resolve_by_name` **(Many-Argument Workhorses)** (Impact: 288.7)
  * `_resolve_edges` **(Many-Argument Workhorses)** (Impact: 159.7)
    * *Intent:* """ #2992: resolves every file's raw_imports into directed file-to-file edges, keyed (importer, impo...
  * `_build_resolution_map` **(Many-Argument Workhorses)** (Impact: 126.6)
    * *Intent:* """ Maps each lookup key (full path, filename, stem) to ALL candidate file paths sharing that key — ...
  * `_resolve_from_importer_dir` **(Many-Argument Workhorses)** (Impact: 109.5)
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 223 instances
* *State Mutation (weighted view):* 691
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 716`, Structural Keywords (return/def/void/export) `structural_boundaries: 443`, Calls & Signatures With Arguments `args: 87`, Function Declarations `func_start: 86`, Class / Struct Declarations `class_start: 1`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 42`, State Mutation `state_mutation: 245`
* *Architecture:* File & Network I/O `io: 2`, Public / Exported Surface `api: 11`, Imports & Includes `import: 32`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 31`, Documentation Blocks `doc: 76`, Immutability (const/readonly/final) `immutability_locks: 21`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 1.949
  * `Betweenness (structural):` 0.001187 | `Closeness (structural):` 0.069297
  * `Imports (Out-Degree: 22):` collections, collections.abc, gitgalaxy.core.ada_projects, gitgalaxy.core.copy_libraries, gitgalaxy.core.csharp_namespaces, gitgalaxy.core.dart_packages, gitgalaxy.core.fsharp_modules, gitgalaxy.core.go_modules...
  * `Imported By (In-Degree: 59):` (Excluded from Brief to save tokens)

### `tests/equivalence/mq/ggmq.c` (C | Tier 1.5)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 3144.78 | **LOC:** 1631 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **3**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `take` **(Branch-Dense Kernels)** (Impact: 554.6)
    * *Intent:* /* MQGET (Hconn, Hobj, MsgDesc, GetMsgOpts, BufferLength, Buffer, DataLength, CompCode, Reason) */ /...
  * `MQINQ` **(Branch-Dense Kernels)** (Impact: 185.4)
    * *Intent:* /* MQINQ (Hconn, Hobj, SelectorCount, Selectors, IntAttrCount, IntAttrs, CharAttrLength, CharAttrs, ...
  * `put` **(Branch-Dense Kernels)** (Impact: 160.1)
    * *Intent:* /* the put both MQPUT and MQPUT1 make: rc, the message stored */
  * `MQCB` **(Branch-Dense Kernels)** (Impact: 79.3)
    * *Intent:* /* MQCB (Hconn, Operation, CallbackDesc, Hobj, MsgDesc, GetMsgOpts, CompCode, Reason) -- W6, W17 (#1...
  * `MQCTL` **(Branch-Dense Kernels)** (Impact: 75.2)
    * *Intent:* /* MQCTL (Hconn, Operation, ControlOpts, CompCode, Reason) -- W6, W17 (#11607): START and START_WAIT...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` stdio.h, stdlib.h, string.h
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/equivalence/ims/ggdli.c` (C | Tier 1.5)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 3073.18 | **LOC:** 1873 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **4**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `get` **(Many-Argument Workhorses)** (Impact: 270.4)
    * *Intent:* /* GU / GN / GNP and their holds */
  * `check_codes` **(Branch-Dense Kernels)** (Impact: 190.4)
    * *Intent:* /* Command codes (#5233): Q on a get (no effect: one program, so no other program to wait for); F an...
  * `GGDLIX` **(Many-Argument Workhorses)** (Impact: 181.9)
  * `parse_ssas` **(Branch-Dense Kernels)** (Impact: 131.7)
    * *Intent:* /* The SSAs of a call: 0, or the status code that rejects them. */
  * `change` **(Many-Argument Workhorses)** (Impact: 102.2)
    * *Intent:* /* REPL / DLET: on the segment the previous call on this PCB held */
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` limits.h, stdio.h, stdlib.h, string.h
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `docs/benchmarks/det-refine-coactupc/CoactupcService.refined.java` (JAVA | Tier 2)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Unreferenced Functions:** 1 (`dd`)
- **Magnitude:** 3054.58 | **LOC:** 7844 | **CtrlFlow:** 12.7% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **30**; blast radius 0.078; role: Pure Consumer (Orchestrator)
- **Top Surface Vectors:** Mutation Surface (99.9%), Test Surface (80.0%), Guard Balance (62.5%), Complexity Load (42.0%)
- **Documentation Coverage:** 10.8108% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `run` **(Branch-Dense Kernels)** (Impact: 152.4)
  * `in_CoactupcWsThisProgcommarea` **(Branch-Dense Kernels)** (Impact: 129.3)
  * `p59` **(Many-Argument Workhorses)** (Impact: 106.3)
    * *Intent:* /** * 3300-SETUP-SCREEN-ATTRS. * Protects all screen attributes, then unprotects the account-id fiel...
  * `runTask` **(Many-Argument Workhorses)** (Impact: 71.7)
    * *Intent:* /** One task of the program: the EIB and COMMAREA from the task, then the PROCEDURE DIVISION. */
  * `p83` **(Branch-Dense Kernels)** (Impact: 59.0)
    * *Intent:* /** * YYYY-STORE-PFKEY: translates the attention key pressed (EIBAID) into * the CCARD-AID value. PF...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 20 instances
* *State Mutation (weighted view):* 1488
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 617`, Structural Keywords (return/def/void/export) `structural_boundaries: 553`, Calls & Signatures With Arguments `args: 276`, Function Declarations `func_start: 252`, Class / Struct Declarations `class_start: 3`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 49`, State Mutation `state_mutation: 1448`, Unreferenced Definitions `unreferenced_by_name: 5`
* *Architecture:* File & Network I/O `io: 7`, Public / Exported Surface `api: 9`, Imports & Includes `import: 26`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 12`, Documentation Blocks `doc: 199`, Immutability (const/readonly/final) `immutability_locks: 100`, Resource Cleanup (close/free/dispose) `cleanup: 1`
* *Network Topology:*
  * `Ecosystem Role:` Pure Consumer (Orchestrator) | `Blast Radius (PageRank, structural):` 0.078
  * `Betweenness (structural):` 0.0 | `Closeness (structural):` 0.0
  * `Imports (Out-Degree: 5):` com.gitgalaxy.modernized.batch.CobolAbend, com.gitgalaxy.modernized.batch.CobolFiles, com.gitgalaxy.modernized.batch.DatasetResolver, com.gitgalaxy.modernized.batch.Dd, com.gitgalaxy.modernized.batch.MainframeClock, com.gitgalaxy.modernized.batch.Sysout, com.gitgalaxy.modernized.call.CobolRef, com.gitgalaxy.modernized.cics.CicsTask...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/literal_shields.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 2663.68 | **LOC:** 2558 | **CtrlFlow:** 39.3% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **7** in-repo importer(s); it depends on **4**; blast radius 0.724; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Debt Markers (67.1%), Guard Balance (64.7%)
- **Documentation Coverage:** 25.2336% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `read_quote` **(Many-Argument Workhorses)** (Impact: 89.2)
    * *Intent:* """Read the literal opened at `i` and mark it. Unterminated: ends at the end of the opening line (`s...
  * `comment_ctx` **(Branch-Dense Kernels)** (Impact: 68.1)
  * `f_perl_quotelike` **(Branch-Dense Kernels)** (Impact: 63.6)
  * `l_hlasm` **(Many-Argument Workhorses)** (Impact: 51.8)
    * *Intent:* # ---- hlasm: one statement at a time ---- """An HLASM statement: [label] operation [operands [remar...
  * `value_before` **(Branch-Dense Kernels)** (Impact: 48.2)
    * *Intent:* """True when what precedes `i` ends a value (so `/`, `%`, `'` are operators, not literal openers).""...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 218 instances
* *State Mutation (weighted view):* 669
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 541`, Structural Keywords (return/def/void/export) `structural_boundaries: 522`, Calls & Signatures With Arguments `args: 112`, Function Declarations `func_start: 112`, Class / Struct Declarations `class_start: 4`
* *Risk/State:* State Mutation `state_mutation: 233`, Unreferenced Definitions `unreferenced_by_name: 69`
* *Architecture:* Public / Exported Surface `api: 99`, Imports & Includes `import: 4`
* *Defense:* Documentation Blocks `doc: 61`, Immutability (const/readonly/final) `immutability_locks: 7`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 0.724
  * `Betweenness (structural):` 0.0 | `Closeness (structural):` 0.070494
  * `Imports (Out-Degree: 0):` __future__, collections.abc, dataclasses, re
  * `Imported By (In-Degree: 7):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/deadline_propagation.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 2237.22 | **LOC:** 2073 | **CtrlFlow:** 38.8% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **5** in-repo importer(s); it depends on **9**; blast radius 0.191; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Guard Balance (72.4%), Complexity Load (67.0%)
- **Documentation Coverage:** 19.5122% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `analyze_function_deadline` **(Many-Argument Workhorses)** (Impact: 355.4)
  * `compute_deadline_propagation` **(Many-Argument Workhorses)** (Impact: 279.5)
  * `_parse_js_ts_deadline_params` **(Many-Argument Workhorses)** (Impact: 73.4)
    * *Intent:* """Recognise deadline-bearing parameters in JS/TS (including destructured options)."""
  * `_covered_calls` **(Branch-Dense Kernels)** (Impact: 53.2)
  * `_parse_go_deadline_params` **(Branch-Dense Kernels)** (Impact: 43.6)
    * *Intent:* # ------------------------------------------------------------------------------ # Per-language para...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 262 instances
* *State Mutation (weighted view):* 793
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 455`, Structural Keywords (return/def/void/export) `structural_boundaries: 200`, Calls & Signatures With Arguments `args: 41`, Function Declarations `func_start: 37`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 26`, State Mutation `state_mutation: 269`, TODO / Stub Markers `planned_debt: 1`
* *Architecture:* Public / Exported Surface `api: 4`, Imports & Includes `import: 9`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 18`, Documentation Blocks `doc: 32`, Immutability (const/readonly/final) `immutability_locks: 9`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 0.191
  * `Betweenness (structural):` 2.6e-05 | `Closeness (structural):` 0.016427
  * `Imports (Out-Degree: 5):` __future__, collections, gitgalaxy.core, gitgalaxy.core.call_resolver, gitgalaxy.core.clock_limits, gitgalaxy.core.graph_engine, gitgalaxy.core.path_roles, re...
  * `Imported By (In-Degree: 5):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/yield_topology.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 2228.12 | **LOC:** 1961 | **CtrlFlow:** 35.0% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **4** in-repo importer(s); it depends on **7**; blast radius 0.142; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Guard Balance (78.6%), Complexity Load (66.8%)
- **Documentation Coverage:** 27.027% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `compute_yield_topology` **(Many-Argument Workhorses)** (Impact: 356.4)
  * `_strip_nested_callable_bodies` **(Many-Argument Workhorses)** (Impact: 196.6)
    * *Intent:* """Strip bodies of nested closures, stored callbacks, and spawned goroutines/threads (#12434). Immed...
  * `analyze_lock_scope` **(Many-Argument Workhorses)** (Impact: 100.7)
  * `annotate_function_lock_scopes` **(Branch-Dense Kernels)** (Impact: 57.9)
  * `_expr_end` **(Branch-Dense Kernels)** (Impact: 39.5)
    * *Intent:* """Return the end index of a single-expression lambda body starting at *start*."""
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 328 instances
* *State Mutation (weighted view):* 994
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 406`, Structural Keywords (return/def/void/export) `structural_boundaries: 207`, Calls & Signatures With Arguments `args: 41`, Function Declarations `func_start: 33`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 28`, State Mutation `state_mutation: 338`
* *Architecture:* Public / Exported Surface `api: 4`, Imports & Includes `import: 7`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 26`, Documentation Blocks `doc: 26`, Immutability (const/readonly/final) `immutability_locks: 2`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 0.142
  * `Betweenness (structural):` 1e-05 | `Closeness (structural):` 0.016371
  * `Imports (Out-Degree: 3):` __future__, collections, gitgalaxy.core, gitgalaxy.core.call_resolver, gitgalaxy.core.graph_engine, re, typing
  * `Imported By (In-Degree: 4):` (Excluded from Brief to save tokens)

### `gitgalaxy/standards/language_lens.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 2057.38 | **LOC:** 2335 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **12**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `inspect` **(Many-Argument Workhorses)** (Impact: 464.1)
  * `_tier_4_heuristic_discovery` **(Many-Argument Workhorses)** (Impact: 136.7)
    * *Intent:* # ========================================================================= # THE TIER 4 HEURISTIC D...
  * `_evaluate_ecosystem_gravity` **(Many-Argument Workhorses)** (Impact: 99.4)
  * `_dbb_app_yaml_globs` **(Branch-Dense Kernels)** (Impact: 53.7)
    * *Intent:* """#8412: the folder-relative directory globs a zBuilder `dbb-app.yaml` names for COBOL copybooks, i...
  * `_tier_3_lexical_scan` **(Many-Argument Workhorses)** (Impact: 52.9)
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` gitgalaxy.core.copy_libraries, gitgalaxy.core.source_text, gitgalaxy.standards.gitgalaxy_config, gitgalaxy.standards.language_standards, json, logging, math, os...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/recorders/llm_recorder.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 2042.04 | **LOC:** 2190 | **CtrlFlow:** 23.9% | **Authorship Centralization:** 75.0%
- **Blast Radius:** changing it is visible to **18** in-repo importer(s); it depends on **15**; blast radius 0.572; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Complexity Load (80.7%), Test Surface (80.0%), Guard Balance (77.2%)
- **Documentation Coverage:** 30.2632% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_build_markdown` **(Many-Argument Workhorses)** (Impact: 708.2)
  * `_executive_summary_lines` **(Many-Argument Workhorses)** (Impact: 44.5)
  * `_generate_sqlite_graph` **(Many-Argument Workhorses)** (Impact: 42.2)
  * `generate_artifacts` **(Many-Argument Workhorses)** (Impact: 40.9)
  * `_reach_lines` **(Many-Argument Workhorses)** (Impact: 39.1)
    * *Intent:* """Who depends on what: the top of `gitgalaxy reach` (wiki 08-24), read from the finished scan datab...
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Amplified Cascading Flux:* 242 instances
* *State Mutation (weighted view):* 873
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 314`, Structural Keywords (return/def/void/export) `structural_boundaries: 114`, Calls & Signatures With Arguments `args: 59`, Function Declarations `func_start: 28`, Class / Struct Declarations `class_start: 1`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 39`, State Mutation `state_mutation: 389`, TODO / Stub Markers `planned_debt: 1`, FIXME / HACK Markers `fragile_debt: 1`
* *Architecture:* File & Network I/O `io: 2`, Public / Exported Surface `api: 5`, Imports & Includes `import: 18`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 17`, Documentation Blocks `doc: 20`, Immutability (const/readonly/final) `immutability_locks: 1`, Resource Cleanup (close/free/dispose) `cleanup: 2`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 0.572
  * `Betweenness (structural):` 0.000208 | `Closeness (structural):` 0.017157
  * `Imports (Out-Degree: 9):` collections, gitgalaxy.core, gitgalaxy.core.call_resolver, gitgalaxy.core.fact_channels, gitgalaxy.core.function_population, gitgalaxy.metrics, gitgalaxy.standards, gitgalaxy.tools.sensors...
  * `Imported By (In-Degree: 18):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/mainframe_boundary.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 2034.24 | **LOC:** 2872 | **CtrlFlow:** 32.2% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **64** in-repo importer(s); it depends on **32**; blast radius 2.699; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Guard Balance (72.8%), Complexity Load (52.2%)
- **Documentation Coverage:** 13.125% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_cobol_records` **(Many-Argument Workhorses)** (Impact: 239.9)
  * `_cobol_calls` **(Many-Argument Workhorses)** (Impact: 106.4)
  * `_pli_item_attributes` **(Branch-Dense Kernels)** (Impact: 62.9)
    * *Intent:* """The record_data fields of one item from its attribute tokens, or None when the declaration is not...
  * `_jcl_boundary` **(Many-Argument Workhorses)** (Impact: 59.5)
    * *Intent:* """JCL `EXEC PGM=` steps and the `DD` statements that bind a ddname to a dataset. #3345: alongside t...
  * `_pli_records` **(Many-Argument Workhorses)** (Impact: 42.3)
    * *Intent:* """The DECLAREd data items of one PL/I file as a record tree (#3250). Same flat, source-ordered shap...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 249 instances
* *State Mutation (weighted view):* 765
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 463`, Structural Keywords (return/def/void/export) `structural_boundaries: 303`, Calls & Signatures With Arguments `args: 86`, Function Declarations `func_start: 77`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 54`, State Mutation `state_mutation: 267`, Commented-Out Code `dead_code: 1`, Duplicated Logic `duplicate_logic: 11`
* *Architecture:* Public / Exported Surface `api: 3`, Imports & Includes `import: 33`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 3`, Documentation Blocks `doc: 61`, Immutability (const/readonly/final) `immutability_locks: 5`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 2.699
  * `Betweenness (structural):` 0.001813 | `Closeness (structural):` 0.110029
  * `Imports (Out-Degree: 27):` bisect, collections.abc, gitgalaxy.core.bms_screen_fields, gitgalaxy.core.call_using, gitgalaxy.core.cics_macro_tables, gitgalaxy.core.cics_resources, gitgalaxy.core.cics_tasks, gitgalaxy.core.cobol_conditional...
  * `Imported By (In-Degree: 64):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/temporal_verbs.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 1964.26 | **LOC:** 2067 | **CtrlFlow:** 39.1% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **4** in-repo importer(s); it depends on **6**; blast radius 0.151; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Complexity Load (84.3%), Test Surface (80.0%), Guard Balance (70.8%)
- **Documentation Coverage:** 29.7468% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_kt_call_row` **(Branch-Dense Kernels)** (Impact: 276.7)
  * `extract_go_temporal_verbs` **(Many-Argument Workhorses)** (Impact: 143.5)
    * *Intent:* """Extract the seven language-neutral temporal verbs from a Go source / PRISM stream."""
  * `extract_python_temporal_verbs` **(Many-Argument Workhorses)** (Impact: 111.7)
    * *Intent:* """Extract the seven language-neutral temporal verbs from Python source."""
  * `extract_java_temporal_verbs` **(Many-Argument Workhorses)** (Impact: 91.6)
    * *Intent:* """Extract the seven language-neutral temporal verbs from Java source."""
  * `_shield_c_like` **(Many-Argument Workhorses)** (Impact: 84.2)
    * *Intent:* # ============================================================================== # Shared linear-tim...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 211 instances
* *State Mutation (weighted view):* 640
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 499`, Structural Keywords (return/def/void/export) `structural_boundaries: 210`, Calls & Signatures With Arguments `args: 60`, Function Declarations `func_start: 51`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 36`, State Mutation `state_mutation: 218`, Duplicated Logic `duplicate_logic: 14`
* *Architecture:* Public / Exported Surface `api: 28`, Imports & Includes `import: 6`
* *Defense:* Documentation Blocks `doc: 21`, Immutability (const/readonly/final) `immutability_locks: 3`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 0.151
  * `Betweenness (structural):` 5e-06 | `Closeness (structural):` 0.016422
  * `Imports (Out-Degree: 2):` __future__, bisect, gitgalaxy.core, gitgalaxy.core.scarcity_bounds, re, typing
  * `Imported By (In-Degree: 4):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/template_holes.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 1872.6 | **LOC:** 1562 | **CtrlFlow:** 45.9% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **14** in-repo importer(s); it depends on **5**; blast radius 0.837; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Guard Balance (78.1%), Historical Churn (predictive layer, promotion pending #2987) (57.3%)
- **Documentation Coverage:** 11.5942% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `blank_literal_text` **(Many-Argument Workhorses)** (Impact: 164.1)
    * *Intent:* """`text` (a ruby or crystal unit; any other language is returned as is) with its literal text blank...
  * `_skip_unread` **(Branch-Dense Kernels)** (Impact: 76.0)
    * *Intent:* """Index after a span copied through untouched at `i` (comment, regex, `%literal`, char literal), or...
  * `expose_js_holes` **(Branch-Dense Kernels)** (Impact: 59.7)
    * *Intent:* """`text` with every tagged template replaced by the call it makes, and every other template literal...
  * `_literal` **(Many-Argument Workhorses)** (Impact: 44.1)
  * `_js_regex_end` **(Branch-Dense Kernels)** (Impact: 39.7)
    * *Intent:* """Index after a regex literal whose `/` is at `i`, or None when the `/` is division (or a comment)....
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 240 instances
* *State Mutation (weighted view):* 733
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 338`, Structural Keywords (return/def/void/export) `structural_boundaries: 255`, Calls & Signatures With Arguments `args: 58`, Function Declarations `func_start: 57`
* *Risk/State:* State Mutation `state_mutation: 253`
* *Architecture:* Public / Exported Surface `api: 12`, Imports & Includes `import: 5`
* *Defense:* Documentation Blocks `doc: 50`, Immutability (const/readonly/final) `immutability_locks: 16`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 0.837
  * `Betweenness (structural):` 0.0 | `Closeness (structural):` 0.069367
  * `Imports (Out-Degree: 1):` bisect, collections.abc, functools, gitgalaxy.standards.language_standards.identifiers, re
  * `Imported By (In-Degree: 14):` (Excluded from Brief to save tokens)

### `tests/cics_crucible/test_cics_runtimes.py` (PYTHON | Tier 2)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 1766.04 | **LOC:** 8385 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **20**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_sched_stub` **(Type Conversions)** (Impact: 35.4)
    * *Intent:* """The stub runs `steps` (the parent EIBTASKN 100); its lines with RESP by name, a refusal as REFUSE...
  * `test_cics_task_sends_a_container_as_the_stub_does` **(Defensive Guards)** (Impact: 29.5)
    * *Intent:* """#5037 (X37): CicsTask.webSendContainer answers the steps above as the stub does and refuses what ...
  * `show` **(Type Conversions)** (Impact: 27.1)
    * *Intent:* """The CHILD events of a task's out directory (and, nested, what each child did: RUN, FETCH, FREE CH...
  * `test_cics_task_defines_queries_and_wraps_a_doubleword_counter_as_the_stub_does` **(Many-Argument Workhorses)** (Impact: 25.1)
    * *Intent:* """#4770 zECS (X45): CicsTask.defineDcounter / queryDcounter / getCounter(.., wrap) answer the scena...
  * `test_the_stub_inquire_urimap_browse_and_write_operator` **(Defensive Guards)** (Impact: 24.0)
    * *Intent:* """#4270 zECS (register X32), IBM INQUIRE URIMAP (browse) / WRITE OPERATOR: START opens the browse (...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` atexit, base64, cics_crucible, equivalence_cics, equivalence_cics_web, functools, gitgalaxy.standards.cics, gitgalaxy.standards.cics.resp...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/overload_types.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 1752.96 | **LOC:** 1399 | **CtrlFlow:** 48.7% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **8** in-repo importer(s); it depends on **4**; blast radius 0.745; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (100.0%), Test Surface (80.0%), Complexity Load (67.6%), Guard Balance (67.5%)
- **Documentation Coverage:** 20.5882% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `choose` **(Branch-Dense Kernels)** (Impact: 198.0)
  * `receiver_types` **(Branch-Dense Kernels)** (Impact: 174.7)
  * `_cpp_compat` **(Branch-Dense Kernels)** (Impact: 121.5)
  * `arg_type` **(Branch-Dense Kernels)** (Impact: 108.2)
  * `_literal` **(Branch-Dense Kernels)** (Impact: 84.0)
    * *Intent:* """The type of a literal, "" for one this scan does not type, None when `a` is no literal."""
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 142 instances
* *State Mutation (weighted view):* 430
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 399`, Structural Keywords (return/def/void/export) `structural_boundaries: 240`, Calls & Signatures With Arguments `args: 38`, Function Declarations `func_start: 37`, Class / Struct Declarations `class_start: 1`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 6`, State Mutation `state_mutation: 146`, TODO / Stub Markers `planned_debt: 1`
* *Architecture:* Public / Exported Surface `api: 16`, Imports & Includes `import: 4`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 4`, Documentation Blocks `doc: 26`, Immutability (const/readonly/final) `immutability_locks: 28`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Blast Radius (PageRank, structural):` 0.745
  * `Betweenness (structural):` 2e-06 | `Closeness (structural):` 0.07114
  * `Imports (Out-Degree: 2):` collections.abc, gitgalaxy.core.java_arg_types, gitgalaxy.core.return_types, re
  * `Imported By (In-Degree: 8):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/scarcity_bounds.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Unreferenced Functions:** 14 (`_extract_python`, `_extract_java`, `_extract_c_cpp`, `_extract_kotlin`, `_extract_go` (+9 more))
- **Magnitude:** 1744.64 | **LOC:** 2558 | **CtrlFlow:** 22.2% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **12** in-repo importer(s); it depends on **6**; blast radius 0.519; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Dead Code Surface (100.0%), Mutation Surface (99.8%), Test Surface (80.0%), Guard Balance (62.5%)
- **Documentation Coverage:** 41.1111% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_classify_bound` **(Many-Argument Workhorses)** (Impact: 124.3)
  * `_shield_strings_and_comments` **(Many-Argument Workhorses)** (Impact: 108.3)
    * *Intent:* """Linear O(n), index-aligned shield blanking strings and comments with spaces (newlines kept). Work...
  * `_extract_python` **(Many-Argument Workhorses)** (Impact: 105.2)
  * `_extract_java` **(Many-Argument Workhorses)** (Impact: 96.0)
  * `_extract_c_cpp` **(Many-Argument Workhorses)** (Impact: 76.0)
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 161 instances
* *State Mutation (weighted view):* 485
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 384`, Structural Keywords (return/def/void/export) `structural_boundaries: 220`, Calls & Signatures With Arguments `args: 46`, Function Declarations `func_start: 44`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 31`, State Mutation `state_mutation: 163`
* *Architecture:* Public / Exported Surface `api: 1`, Imports & Includes `import: 6`
* *Defense:* Documentation Blocks `doc: 10`, Immutability (const/readonly/final) `immutability_locks: 5`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 0.519
  * `Betweenness (structural):` 1.7e-05 | `Closeness (structural):` 0.016926
  * `Imports (Out-Degree: 2):` __future__, bisect, gitgalaxy.core, gitgalaxy.core.clock_limits, re, typing
  * `Imported By (In-Degree: 12):` (Excluded from Brief to save tokens)

### `.github/workflows/equivalence-e2e.yml` (YAML | Tier 2)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 1690.14 | **LOC:** 640 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **6**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `Name the Db2 image cache entry (` **(Many-Argument Workhorses)** (Impact: 639.4)
    * *Intent:* # #7002: a shard's Db2-backed proof (cbsa-updacc) starts the Db2 container; its cold icr.io pull tim...
  * `Fetch the Spring Boot parent POM and the Db2 JDBC driver, retried (` **(Many-Argument Workhorses)** (Impact: 507.4)
    * *Intent:* # #8723: Central throttled the runner past the in-test -U retry (#8375) and a shard failed on the Sp...
  * `Load or build the oracle image, and check it against its pin (` **(Many-Argument Workhorses)** (Impact: 461.6)
  * `Plan the shards` **(Many-Argument Workhorses)** (Impact: 14.6)
  * `Every shard passed, or the plan proved none was needed` **(Many-Argument Workhorses)** (Impact: 11.3)
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, checkout@3d3c42e5aac5ba805825da76410c181273ba90b1, setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880, setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0, upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/recorders/record_keeper.py` (PYTHON | Tier 1.5)
- **Global Archetype:** `Unclassified` (Centroid distance: 0.0)
- **Magnitude:** 1684.62 | **LOC:** 3071 | **CtrlFlow:** 23.5% | **Authorship Centralization:** 94.4%
- **Blast Radius:** changing it is visible to **60** in-repo importer(s); it depends on **14**; blast radius 1.711; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (98.4%), Test Surface (80.0%), Guard Balance (57.4%), Historical Churn (predictive layer, promotion pending #2987) (56.3%)
- **Documentation Coverage:** 14.5833% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `record_mission` **(Many-Argument Workhorses)** (Impact: 1188.7)
  * `_classify_file_archetype_detail` **(Many-Argument Workhorses)** (Impact: 46.9)
    * *Intent:* """``(name, distance, fingerprint)``: the nearest archetype, the Euclidean distance to its centroid ...
  * `_prep_file_brain` **(Many-Argument Workhorses)** (Impact: 33.3)
    * *Intent:* """#ENGINE-PARITY: cache the self-describing FILE archetype brain contract. The engine builds the fi...
  * `_insert_per_file_child` **(Many-Argument Workhorses)** (Impact: 20.8)
  * `_file_feature_kind` **(Branch-Dense Kernels)** (Impact: 12.0)
    * *Intent:* """Which value source feeds this FEATURE_NAME, or None if the engine has none."""
**Contextual Mitigations & Amplifications:**
* *Sec Db Hooks:* 1 instances
* *Ai Guardrails:* 1 instances
* *Amplified Cascading Flux:* 75 instances
* *State Mutation (weighted view):* 255
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* Branches & Conditionals `branch: 267`, Structural Keywords (return/def/void/export) `structural_boundaries: 95`, Calls & Signatures With Arguments `args: 24`, Function Declarations `func_start: 21`, Class / Struct Declarations `class_start: 2`
* *Risk/State:* Unsafe Constructs (sprintf/strcpy/void*/any) `safety_bypasses: 20`, State Mutation `state_mutation: 105`, TODO / Stub Markers `planned_debt: 1`, FIXME / HACK Markers `fragile_debt: 7`
* *Architecture:* Public / Exported Surface `api: 5`, Imports & Includes `import: 14`
* *Defense:* Defensive Checks (assert/try/guards) `safety: 37`, Documentation Blocks `doc: 21`, Immutability (const/readonly/final) `immutability_locks: 1`, Resource Cleanup (close/free/dispose) `cleanup: 1`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Blast Radius (PageRank, structural):` 1.711
  * `Betweenness (structural):` 0.000203 | `Closeness (structural):` 0.019888
  * `Imports (Out-Degree: 7):` gitgalaxy.core.call_resolver, gitgalaxy.core.fact_channels, gitgalaxy.core.function_population, gitgalaxy.core.state_rehydrator, gitgalaxy.metrics, gitgalaxy.metrics.archetype_parity, gitgalaxy.standards.analysis_lens, json...
  * `Imported By (In-Degree: 60):` (Excluded from Brief to save tokens)

### `tests/cics_crucible/ports/pc-wizard/PCCONF/overlay/cobolrt/Cobol.java` (JAVA | Tier 2)
- **Global Archetype:** `Unknown Archetype` (Centroid distance: N/A)
- **Magnitude:** 1638.12 | **LOC:** 1657 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **7**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `alnumToDisplay` **(Branch-Dense Kernels)** (Impact: 64.0)
    * *Intent:* /** * An alphanumeric item MOVEd into a zoned (USAGE DISPLAY) numeric one, as libcob 3 (cob_move_alp...
  * `isNumeric` **(Branch-Dense Kernels)** (Impact: 61.2)
    * *Intent:* // [rule RT-CBL-CLASS-NUMERIC]
  * `inspect` **(Many-Argument Workhorses)** (Impact: 59.5)
    * *Intent:* /** * INSPECT target with its phrases in the order written. The phrases act on the original text; wi...
  * `unstring` **(Many-Argument Workhorses)** (Impact: 55.2)
    * *Intent:* /** * UNSTRING src [DELIMITED BY delims] INTO intos... [WITH POINTER pointer] [TALLYING IN tallying]...
  * `moveBytes` **(Branch-Dense Kernels)** (Impact: 41.8)
    * *Intent:* // [rule RT-CBL-MOVE-ELEMENTARY]
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Blast Radius (PageRank, structural):` n/a
  * `Betweenness (structural):` n/a | `Closeness (structural):` n/a
  * `Imports (Out-Degree: 0):` java.math.BigDecimal, java.math.BigInteger, java.math.RoundingMode, java.nio.charset.Charset, java.util.ArrayList, java.util.Arrays, java.util.List
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

## 12. ARCHITECTURAL DRIFT ANOMALIES & ANTI-PATTERNS
> **AI CONTEXT:** 'Mixed-Responsibility' files sit almost equally close to two file archetypes (second-nearest centroid within 2% of the nearest), indicating a possible violation of the Single Responsibility Principle.

*No file sits within 2% of a second archetype -- no mixed-responsibility candidates.*

## 12.5 STRATEGIC REFACTORING TARGETS (Volatility & Authorship Centralization)
> **AI CONTEXT:** Use these intersections to recommend pragmatic next steps. Risk is exponentially worse when combined with high churn (frequent edits) or high authorship centralization (single points of failure).

### 🔥 The Hotspot Matrix (High Volatility + High Risk)
These files are messy, complex, and modified frequently. They are the primary source of developer friction.

- `gitgalaxy/core/detector.py` -> Churn: **100.0%** | Cog Load: 63.5662% | Debt: 10.235%
- `gitgalaxy/core/call_resolver.py` -> Churn: **87.14%** | Cog Load: 69.4996% | Debt: 7.8788%
- `gitgalaxy/galaxyscope.py` -> Churn: **83.61%** | Cog Load: 62.2421% | Debt: 8.4608%
- `gitgalaxy/core/network_risk_sensor.py` -> Churn: **74.47%** | Cog Load: 53.0995% | Debt: 0.0%
- `gitgalaxy/core/receiver_types.py` -> Churn: **69.1%** | Cog Load: 50.4356% | Debt: 0.0%

### 👤 Key Person Dependencies (High Impact + Siloed Knowledge)
These are massive, load-bearing files written almost entirely by a single developer. They represent severe 'Bus Factor' risk.

- `gitgalaxy/core/detector.py` -> **Joe Esquibel** (96.8% isolated ownership) | Magnitude: 22179.86
- `gitgalaxy/core/call_resolver.py` -> **Joe Esquibel** (97.9% isolated ownership) | Magnitude: 9539.3
- `gitgalaxy/galaxyscope.py` -> **Joe Esquibel** (97.4% isolated ownership) | Magnitude: 4361.26
- `gitgalaxy/core/receiver_types.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 3820.6
- `gitgalaxy/core/network_risk_sensor.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 3514.7

## 12.8 SYSTEMIC NETWORK BOTTLENECKS (N-Dimensional Topology)
> **AI CONTEXT:** These metrics cross-multiply network graph position by Structural Surface Profile vectors to point at files worth reading first.

### ☣️ Cascading State Flux (Betweenness * State Flux)
These files act as structural bridges between components, but possess highly volatile, mutating state. They cause unpredictable side-effects for all downstream consumers.

- `gitgalaxy/core/detector.py` -> **Severity: 0.39** (Bridge: 0.0039 * Flux: 100.0%)
- `gitgalaxy/galaxyscope.py` -> **Severity: 0.227** (Bridge: 0.0023 * Flux: 99.9998%)
- `gitgalaxy/tools/cobol_to_java/det/program.py` -> **Severity: 0.183** (Bridge: 0.0018 * Flux: 99.9999%)
- `gitgalaxy/core/mainframe_boundary.py` -> **Severity: 0.181** (Bridge: 0.0018 * Flux: 99.9999%)
- `gitgalaxy/tools/cobol_to_cobol/galaxy_ir.py` -> **Severity: 0.132** (Bridge: 0.0013 * Flux: 99.9997%)

### 🃏 Close-Reach Files (Closeness * Error Exposure, structural)
These files are deeply embedded (1 or 2 hops from the entire codebase) but carry high error exposure. This is a structural ranking (closeness times error-handling exposure), not a validated fix-risk predictor (#8957).

- `gitgalaxy/standards/language_standards/identifiers.py` -> **Severity: 10.567** (Embedded: 0.1548 * Error Risk: 68.2485%)
- `gitgalaxy/core/ebcdic_dbcs.py` -> **Severity: 9.955** (Embedded: 0.1252 * Error Risk: 79.4934%)
- `gitgalaxy/core/job_flow.py` -> **Severity: 8.964** (Embedded: 0.1202 * Error Risk: 74.5758%)
- `gitgalaxy/core/bms_screen_fields.py` -> **Severity: 8.914** (Embedded: 0.1104 * Error Risk: 80.7751%)
- `gitgalaxy/core/source_text.py` -> **Severity: 8.854** (Embedded: 0.1668 * Error Risk: 53.0913%)

### 🙈 Opaque Critical Nodes (Dependency Blast Radius * Doc Risk)
These are 'Core Architecture Nodes' that the entire ecosystem relies upon, but they lack human intent, documentation, or ownership metadata. Modifying them is flying blind.

- `gitgalaxy/standards/language_standards/identifiers.py` -> **Severity: 765.48** (Blast Radius: 19.137 * Doc Risk: 40.0%)
- `gitgalaxy/core/ebcdic_dbcs.py` -> **Severity: 674.182** (Blast Radius: 16.48 * Doc Risk: 40.9091%)
- `gitgalaxy/standards/language_standards/_shared_patterns.py` -> **Severity: 549.512** (Blast Radius: 11.265 * Doc Risk: 48.7805%)
- `gitgalaxy/tools/cobol_to_java/det/expr.py` -> **Severity: 383.03** (Blast Radius: 4.612 * Doc Risk: 83.0508%)
- `gitgalaxy/standards/language_standards/_lazy_re.py` -> **Severity: 234.433** (Blast Radius: 2.705 * Doc Risk: 86.6667%)

## 13. MAINFRAME SYSTEM FACTS (Named Relations & Record Layouts)
> **AI CONTEXT:** Named mainframe relations the structural signal counts flatten -- the call graph (`CALL`/CICS `LINK`·`XCTL`/JCL `EXEC PGM=`), the dataset boundary (`SELECT…ASSIGN` + `OPEN` modes, JCL `DD`→dataset), and record layouts (COBOL DATA DIVISION items, PL/I `DECLARE`d structures). BMS screen maps (every field's position, length and attributes, `screen_field_data`) are the 3270 UI surface. These are the schema of the system: use them to trace which program runs which, which dataset a job binds, and the shape of the records that flow between them. Extracted by the engine (`core/mainframe_boundary.py`) and carried in the master DB (`call_site_data`/`dataset_data`/`record_data`); resolution to files is redone per scan.

- **Coverage:** `119` files carry mainframe facts -- `241` call sites, `72` dataset bindings, `1308` record items.

- **DB2 schemas:** `8` columns of `EXEC SQL DECLARE ... TABLE` (inline or DCLGEN members), full shape in `sql_table_data`.

- **DB2 table access:** `95` embedded SQL statements touching `4` tables (SELECT/INSERT/UPDATE/DELETE, cursors, host variables) in `sql_statement_data`; the program x table read/write matrix is `GalaxyIR.sql_table_access()`.

- **CICS resources:** `83` CSD `DEFINE` records (FILE→DSNAME, TDQUEUE, DB2TRAN→DB2ENTRY→PLAN, MAPSET, LIBRARY, ...), full attributes in `csd_resource_data`.

- **CICS operations:** `6` EXEC CICS operations naming a resource (`2` FILE, `4` QUEUE); verb, direction, VALUE-resolved name and INTO/FROM record in `cics_resource_data`.

- **Temporal verbs:** 59 (step_guard: 59)
### `tests/equivalence/ims/fixture/DLICMD.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (165 items):** `PCB1 (10)`, `PCB2 (10)`, `C-DDQ (6)`, `C-DQP (6)`, `C-DQ (6)`, `C-DQQ (6)`, `C-EQ2 (6)`, `C-EQ3 (6)`, `C-DQ9 (6)`, `C-CDE (5)`, `C-CE2 (4)`, `C-CS2 (4)` … (+43 more)
- **Data moves:** 181 (MOVE 181); most-fed items `W-IO`
- **IMS DL/I:** `F-GU C-DL`, `F-GN S-DEPT`, `F-GU C-DF`, `F-GU C-DN`, `F-GU S-DEPT,C-EL`, `F-GU C-DQ,C-EL`, `F-GU S-DEPT,C-EFL`, `F-GU S-DEPT,S-EMP,C-SKL`, `F-ISRT C-DQ,C-EF`, `F-GU C-DP,S-EMP`, `F-GNP`, `F-GU S-DEPT,C-EP`, `F-GU C-DQP,S-EMP`, `F-GU C-CE2`, `F-GU C-CS2`, `F-GU C-CE9`, `F-GU C-CE3`, `F-GU C-DD,C-ED,S-SKL`, `F-GN C-ED,S-SKL`, `F-GU C-DD,S-EMP`, `F-GU C-DD`, `F-GU C-DDQ,C-ED,S-SKL`, `F-GU C-DDP,S-EMP`, `F-GNP C-ED,S-SKL`, `F-GHU C-DD,S-EMP`, `F-GU C-DK`, `F-GU C-DQQ,S-EMP`, `F-GN C-EK`, `F-GNP C-SK`, `F-GHU C-DQQ,C-EK`, `F-GU S-DEPT,C-EKL`, `F-GU C-DU,S-EMP`, `F-GU C-DU,C-EQ2`, `F-GU C-DV,C-EV`, `F-GU S-DEPT,C-EU`, `F-GN C-DU,S-PROJ`, `F-GU C-DV`, `F-GNP S-EMP`, `F-GNP S-SKL`, `F-GNP C-EV,S-SKL`, `F-GU C-DU,C-EQ3`, `F-GHU C-DDN,S-EMP`, `F-REPL`, `F-GU S-DEPT,S-EMP`, `F-GU S-DEPT`, `F-GHU C-DD,C-EDN`, `F-ISRT C-DD,S-EMP`, `F-GU C-CN1`, `F-GU C-CN2`, `F-ISRT C-DD,C-ED,S-SKL`, `F-GU C-CN4`, `F-ISRT C-DQ,C-ED,S-SKL`, `F-GU C-CN3`, `F-GU C-CN5`, `F-ISRT C-DQ9,C-ED,S-SKL`

### `tests/equivalence/ims/fixture/DLILVL.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (72 items):** `PCB1 (10)`, `PCB2 (10)`, `Q-DEPT (6)`, `Q-EMP (6)`, `Q-SAL (6)`, `Q-NAME (6)`, `Q-NOFLD (6)`, `IOA-EMP (5)`, `W-STEP (1)`, `W-LEN (1)`, `W-KFB (1)`, `W-IO (1)` … (+13 more)
- **Data moves:** 65 (ADD 2, MOVE 63); most-fed items `W-LEN`, `W-IO`, `W-KFB`
- **IMS DL/I:** `F-GU Q-DEPT`, `F-GNP`, `F-GN S-DEPT`, `F-GN`, `F-GU Q-DEPT,Q-EMP`, `F-GU Q-DEPT,Q-SAL`, `F-GU Q-DEPT,Q-NAME`, `F-GU S-DEPT,Q-EMP`, `F-GNP S-SKILL`, `F-ISRT Q-DEPT,S-EMP`, `F-ISRT S-DEPT`, `F-GHU Q-DEPT,Q-EMP`, `F-REPL`, `F-DLET`, `F-GU S-NOSEG`, `F-GU S-DEPT,Q-NOFLD`, `F-BAD`, `F-GU`

### `tests/equivalence/ims/fixture/DLIBOOL.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (100 items):** `Q2 (14)`, `Q4 (14)`, `Q1 (10)`, `Q3 (10)`, `Q6 (10)`, `Q7 (10)`, `PCB1 (10)`, `PCB2 (10)`, `Q5 (6)`, `W-Q (1)`, `W-IO (1)`, `IOA (1)` … (+3 more)
- **Data moves:** 17 (MOVE 17); most-fed items `W-IO`
- **IMS DL/I:** `F-GU S-DEPT,Q1`, `F-GN Q1`, `F-GU S-DEPT,Q2`, `F-GU S-DEPT,Q3`, `F-GU S-DEPT,Q4`, `F-GU S-DEPT,Q5`, `F-GU S-DEPT,Q6`, `F-GU S-DEPT,Q7`

### `tests/equivalence/vsam/fixture/RRDLVL.cbl` (COBOL)
- **Datasets:** `RRDSSEQ(I-O/INPUT/OUTPUT)`, `RRDSDYN(I-O/INPUT/OUTPUT)`, `RRDSNONE(INPUT)`
- **Record layouts (8 items):** `SEQ-REC⟵SEQ-FILE (1)`, `DYN-REC⟵DYN-FILE (1)`, `NON-REC⟵NON-FILE (1)`, `W-FS (1)`, `W-STEP (1)`, `W-OP (1)`, `SEQ-KEY (1)`, `DYN-KEY (1)`
- **Keyed files:** `SEQ-FILE RELATIVE/SEQUENTIAL key SEQ-KEY`, `DYN-FILE RELATIVE/DYNAMIC key DYN-KEY`
- **Data moves:** 99 (ADD 1, MOVE 98)

### `tests/equivalence/db2/uow/cbl/UOWDEMO.cbl` (COBOL)
- **Calls:** `CALL CEE3ABD`
- **Datasets:** `INPFILE(INPUT)`
- **Record layouts (10 items):** `INP-REC⟵INPFILE (1)`, `WS-FS (1)`, `WS-MODE (1)`, `WS-ID (1)`, `WS-BAL (1)`, `WS-N (1)`, `WS-CODE (1)`, `WS-SHOW (1)`, `WS-ABCODE (1)`, `WS-TIMING (1)`
- **DB2 tables declared:** `GGUOW.ACCT (2 cols)`
- **DB2 table access:** `GGUOW.ACCT (read/update/insert/delete)`
- **Data moves:** 38 (MOVE 38); most-fed items `WS-CODE`, `WS-SHOW`, `WS-MODE`
- **Unit of work:** `4` commit / `5` rollback points; handlers none; `0/0` RESP results tested

### `tests/equivalence/vsam/fixture/AIXLVL.cbl` (COBOL)
- **Datasets:** `AIXDUP(I-O/INPUT/OUTPUT)`, `AIXUNQ(I-O/OUTPUT)`, `AIXNONE(INPUT)`
- **Record layouts (15 items):** `DUP-REC⟵DUP-FILE (4)`, `UNQ-REC⟵UNQ-FILE (4)`, `NON-REC⟵NON-FILE (4)`, `W-FS (1)`, `W-STEP (1)`, `W-OP (1)`
- **Keyed files:** `DUP-FILE INDEXED/DYNAMIC key D-PKEY`, `UNQ-FILE INDEXED/DYNAMIC key U-PKEY`, `NON-FILE INDEXED/DYNAMIC key N-PKEY`
- **Data moves:** 75 (ADD 1, MOVE 74)

### `tests/equivalence/db2/scrolldemo/cbl/SCRDEMO.cbl` (COBOL)
- **Record layouts (5 items):** `WS-ID (1)`, `WS-N (1)`, `WS-CODE (1)`, `WS-SHOW (1)`, `WS-TAG (1)`
- **DB2 tables declared:** `GGSCR.ITEM (1 cols)`
- **DB2 table access:** `GGSCR.ITEM (read)`
- **Data moves:** 38 (MOVE 38); most-fed items `WS-CODE`, `WS-SHOW`

### `tests/equivalence/jcl/fixture/IFFLOW.jcl` (JCL)
- **Calls:** `EXEC PGM PGMA`, `EXEC PGM PGMB`, `EXEC PGM PGMC`, `EXEC PGM PGMD`, `EXEC PGM PGME`, `EXEC PGM PGMF`, `EXEC PGM PGMG`, `EXEC PGM ERRTN`, `EXEC PGM RUNOK`, `EXEC PGM PGMN`, `EXEC PGM PROG1`, `EXEC PGM PROG2` … (+1)
- **Job flow:** `N1=PGMA` -> `N2=PGMB (cond)` -> `N3=PGMC (cond)` -> `N4=PGMD (cond)` -> `N5=PGME (cond)` -> `N6=PGMF` -> `A1=PGMA` -> `A2=PGMB (cond)` -> `A3=PGMC (cond)` -> `A4=PGMD (cond)`
- **Temporal verbs:** `step_guard(JCL IF:N2)`, `step_guard(JCL IF:N3)`, `step_guard(JCL IF:N4)`, `step_guard(JCL IF:N5)`, `step_guard(JCL IF:A2)`, `step_guard(JCL IF:A3)`, `step_guard(JCL IF:A4)`, `step_guard(JCL IF:A5)` … (+18)

### `tests/equivalence/est-bdld-sort-bdldut2/DFSORTST.cbl` (COBOL)
- **Datasets:** `SORTJNF1(OUTPUT)`, `SORTJNF2(declared)`, `OUT1(OUTPUT)`, `OUT2(OUTPUT)`, `SORTWK01(OUTPUT)`, `SORTWK02(declared)`
- **Record layouts (28 items):** `K1-1-R⟵S1-FILE (3)`, `K2-1-R⟵S2-FILE (3)`, `C1-R (3)`, `W-TAB (2)`, `I1-REC⟵I1-FILE (1)`, `I2-REC⟵I2-FILE (1)`, `O1-REC⟵O1-FILE (1)`, `O2-REC⟵O2-FILE (1)`, `S1-REC⟵S1-FILE (1)`, `S2-REC⟵S2-FILE (1)`, `W-EOF (1)`, `W-DONE (1)` … (+9 more)
- **Data moves:** 31 (ADD 3, MOVE 24, RETURN 2, WRITE 2); most-fed items `W-B`, `W-J`, `W-KEY2`, `J2`, `O1-REC`, `O2-REC`

### `tests/equivalence/cics/DFHEIBLK.cpy` (COBOL)
- **Record layouts (69 items):** `DFHEIBLK (32)`, `GG-CICS (20)`, `GG-TIME (16)`, `GG-PTR (1)`

### `tests/equivalence/est-bdld-icetool-bdldut3/DFSORTST.cbl` (COBOL)
- **Datasets:** `IN(INPUT)`, `OUT(OUTPUT)`, `RPT(OUTPUT)`, `SORTWK01(OUTPUT)`
- **Record layouts (17 items):** `K1-R⟵S-FILE (3)`, `K2-R⟵S-FILE (3)`, `I-REC⟵I-FILE (1)`, `O2-REC⟵O2-FILE (1)`, `O3-REC⟵O3-FILE (1)`, `S-REC⟵S-FILE (1)`, `W-EOF (1)`, `W-REC (1)`, `W-HELD (1)`, `W-N (1)`, `W-COUNT (1)`, `W-LINES (1)` … (+1 more)
- **Data moves:** 34 (ADD 4, MOVE 24, RETURN 2, WRITE 4); most-fed items `O2-REC`, `O3-REC`, `W-HELD`, `W-LINE`

### `tests/equivalence/jcl/ifelse/FLOW.jcl` (JCL)
- **Calls:** `EXEC PGM PGMA`, `EXEC PGM PGMB`, `EXEC PGM PGMC`, `EXEC PGM PGMD`, `EXEC PGM PGME`, `EXEC PGM PGMF`, `EXEC PGM PGMG`, `EXEC PGM PGMH`, `EXEC PGM PGMI`
- **Job flow:** `N1=PGMA` -> `N2=PGMB` -> `N3=PGMC (cond)` -> `N4=PGMD (cond)` -> `N5=PGME (cond)` -> `N6=PGMF (cond)` -> `N7=PGMG (cond)` -> `N8=PGMH (cond)` -> `A1=PGMA` -> `A2=PGMB`
- **Temporal verbs:** `step_guard(JCL IF:N3)`, `step_guard(JCL IF:N4)`, `step_guard(JCL IF:N5)`, `step_guard(JCL IF:N6)`, `step_guard(JCL IF:N7)`, `step_guard(JCL IF:N8)`, `step_guard(JCL IF:A3)`, `step_guard(JCL IF:A4)` … (+13)

### `tests/equivalence/est-bdld-sort-bdldutil/DFSORTST.cbl` (COBOL)
- **Datasets:** `SORTIN(INPUT)`, `SORTOUT(OUTPUT)`, `SORTWK01(OUTPUT)`
- **Record layouts (21 items):** `K1-R⟵S-FILE (3)`, `SUM1-R (3)`, `ACC1-R (3)`, `I1-REC⟵I1-FILE (1)`, `O-REC⟵O-FILE (1)`, `S-REC⟵S-FILE (1)`, `W-EOF (1)`, `W-REC (1)`, `W-IN (1)`, `W-ACC (1)`, `W-HAVE (1)`, `W-MANY (1)` … (+3 more)
- **Data moves:** 21 (ADD 1, MOVE 16, READ 1, RELEASE 1, RETURN 1, WRITE 1); most-fed items `W-ACC`, `ACC1`, `O-REC`, `S-REC`, `U1-N`, `W-IN`

### `gitgalaxy/tools/cobol_to_java/det/copy/CMQSDV.cpy` (COBOL)
- **Record layouts (43 items):** `MQSD (43)`

### `tests/fixtures/cics_macro_estate/jcl_sysin_shapes/SHAPES.jcl` (JCL)
- **Calls:** `EXEC PGM ASMA90`, `EXEC PGM IGYCRCTL`
- **Datasets:** `SYSIN→BANK.SRCLIB(TBL01)`, `SYSIN→BANK.SRCLIB(EMPTY01)`, `SYSIN→BANK.SRCLIB(NOSUCH)`, `SYSIN→BANK.SRCLIB(DUP01)`, `SYSIN→BANK.SRCLIB(TBL01)`, `SYSIN→BANK.SRCLIB(EMPTY01)`, `SYSIN→BANK.SRCLIB(NOSUCH)`, `SYSIN→BANK.SRCLIB`, `SYSIN→BANK.SRCLIB(TBL01)`
- **CSD resources:** `FILE x1`
- **CICS bindings:** `FILE INLINE→BANK.IN.LINE`
- **Job flow:** `DIRECT=ASMA90` -> `EMPTY=ASMA90` -> `MISSING=ASMA90` -> `TWOFILES=ASMA90` -> `CONCAT=ASMA90` -> `AUPLE=PROC DFHAUPLE` -> `PSTEP=PROC DFHAUPLE` -> `OTHER=PROC MYASM` -> `NOMEMBER=ASMA90` -> `INSTREAM=ASMA90`

### `tests/equivalence/mq/mqsa_overlays/MQSSD.cpy` (COBOL)
- **Record layouts (39 items):** `MQS-SD-STRUCID (1)`, `MQS-SD-VERSION (1)`, `MQS-SD-OPTIONS (1)`, `MQS-SD-OBJECTNAME (1)`, `MQS-SD-ALTUSERID (1)`, `MQS-SD-ALTSECID (1)`, `MQS-SD-SUBEXPIRY (1)`, `MQS-SD-OS-VSPTR (1)`, `MQS-SD-OS-VSOFFSET (1)`, `MQS-SD-OS-VSBUFSIZE (1)`, `MQS-SD-OS-VSLENGTH (1)`, `MQS-SD-OS-VSCCSID (1)` … (+27 more)

### `tests/equivalence/db2/dynsql/cbl/DYNDEMO.cbl` (COBOL)
- **Record layouts (4 items):** `WS-ID (1)`, `WS-NAME (1)`, `WS-CODE (1)`, `WS-NIND (1)`
- **DB2 tables declared:** `GGDYN.DTAB (2 cols)`
- **DB2 table access:** `GGDYN.DTAB (read)`
- **Data moves:** 18 (MOVE 18); most-fed items `WS-CODE`

### `gitgalaxy/tools/cobol_to_java/det/copy/DFHAID.cpy` (COBOL)
- **Record layouts (37 items):** `DFHAID (37)`

### `tests/equivalence/cics/DFHAID.cpy` (COBOL)
- **Record layouts (37 items):** `DFHAID (37)`

### `tests/equivalence/jcl/fixture/FLOW.jcl` (JCL)
- **Calls:** `EXEC PGM PGMA`, `EXEC PGM PGMB`, `EXEC PGM PGMC`, `EXEC PGM PGMD`, `EXEC PGM PGME`, `EXEC PGM PGMF`
- **Datasets:** `OUT→APP.LEVEL.WORK`, `IN→APP.LEVEL.WORK`
- **Job flow:** `S1=PGMA` -> `S2=PGMB (cond)` -> `S3=PGMC (cond)` -> `S4=PGMD (cond)` -> `S5=PGME (cond)` -> `S6=PGMF (cond)` -> `T1=PGMA` -> `T2=PGMB (cond)` -> `T3=PGMC (cond)` -> `I1=PGMA`; creates `APP.LEVEL.WORK`
- **Temporal verbs:** `step_guard(EXEC COND:S2)`, `step_guard(EXEC COND:S3)`, `step_guard(EXEC COND:S4)`, `step_guard(EXEC COND:S5)`, `step_guard(EXEC COND:S6)`, `step_guard(EXEC COND:T2)`, `step_guard(EXEC COND:T3)`, `step_guard(JCL IF:I2)` … (+4)

*(+99 more files with mainframe facts; full detail in `record_data`/`call_site_data`/`dataset_data`.)*

## 14. PROJECT IDIOM WRAPPERS (Hidden Literal Vocabulary)
> **AI CONTEXT:** Project-local helpers that wrap a literal primitive (print, abort, allocation). Their call sites are NOT in the literal signal counts above -- read a low `debug_prints`/`panics_and_aborts`/`memory_alloc` count together with this list. Full detail in `wrapper_data`.

- **`debug_prints`:** 215 literal sites + 369 sites through wrappers = 584
- **`memory_alloc`:** 44 literal sites + 13 sites through wrappers = 57
- **`panics_and_aborts`:** 306 literal sites + 333 sites through wrappers = 639

- `refuse` (function, debug_prints, primitive): 110 call sites in 1 files -- `tests/equivalence/mq/ggmq.c`
- `refuse` (function, panics_and_aborts, primitive): 110 call sites in 1 files -- `tests/equivalence/mq/ggmq.c`
- `refuse` (function, debug_prints, primitive): 104 call sites in 1 files -- `tests/equivalence/ims/ggdli.c`
- `refuse` (function, panics_and_aborts, primitive): 104 call sites in 1 files -- `tests/equivalence/ims/ggdli.c`
- `refuse` (function, debug_prints, primitive): 44 call sites in 1 files -- `tests/equivalence/le_conditions/ceecond.c`
- `refuse` (function, panics_and_aborts, primitive): 44 call sites in 1 files -- `tests/equivalence/le_conditions/ceecond.c`
- `_check` (function, panics_and_aborts, primitive): 13 call sites in 1 files -- `tests/cobol_mainframe/test_job_case_file_loads_10497.py`
- `say` (function, debug_prints, primitive): 12 call sites in 1 files -- `tests/tools/pr_ship.py`
- `_fail` (function, debug_prints, primitive): 10 call sites in 1 files -- `gitgalaxy/tools/readiness/assess.py`
- `refuse` (function, debug_prints, primitive): 10 call sites in 1 files -- `tests/equivalence/le/le_time.c`
- `refuse` (function, panics_and_aborts, primitive): 10 call sites in 1 files -- `tests/equivalence/le/le_time.c`
- `refuse` (function, debug_prints, primitive): 9 call sites in 1 files -- `tests/equivalence/le/ceencod.c`
*(+39 more in `wrapper_data`.)*

## 15. FUNCTION CALL RESOLUTION (Call Graph Confidence)
> **AI CONTEXT:** Each function's callee names, linked to the definition they most plausibly mean. *scoped* = same class/file, an imported file, or a class-qualified call; *unique* = the only definition in the repository; *ambiguous* = several candidates or an untyped receiver (never a graph edge); *external* = defined nowhere here (built-ins, packages). A high scoped/unique share means the resolver made a confident choice, not that the choice was correct; resolution accuracy is measured separately (gitgalaxy#3332). Detail in `fcall_data` / `fcall_rate_data`.

- **Repository:** 235252 call pairs -- scoped 36.9%, unique 0.0%, ambiguous 15.2%, external 47.8%

| Language | Pairs | Scoped | Unique | Ambiguous | External |
|---|---|---|---|---|---|
| python | 202992 | 35.6% | 0.0% | 16.3% | 48.1% |
| java | 26495 | 48.6% | 0.2% | 10.5% | 40.8% |
| c | 2938 | 36.4% | 0.2% | 0.0% | 63.3% |
| html | 1550 | 24.0% | 0.1% | 0.2% | 75.7% |
| javascript | 902 | 19.5% | 0.0% | 1.7% | 78.8% |
| shell | 178 | 14.0% | 0.0% | 0.0% | 86.0% |
| jcl | 108 | 0.0% | 0.0% | 0.0% | 100.0% |
| cobol | 55 | 89.1% | 1.8% | 0.0% | 9.1% |
| go | 33 | 6.1% | 0.0% | 0.0% | 93.9% |
| pli | 1 | 100.0% | 0.0% | 0.0% | 0.0% |

## APPENDIX A. STRUCTURAL SURFACE LEXICON (EQUATIONS & CONTEXT)
> **How the SAST Engine Calculates the Structural Surface Profile (Lower 0 - Higher Surface Presence 100%):**
> Most scores use a Sigmoid curve based on density (Hits / LOC) to prevent massive files from mathematically hiding their flaws. These 13 vectors are activity/content surface meters -- they describe what is present in a file, not the probability of a defect. The temporal-crucible validation record (gitgalaxy#2982, ~3,550 scanned snapshots, two repositories, pre-registered) tested the per-file-standing-risk claim to exhaustion and found it does not hold; see docs/vectors.md for the full record and gitgalaxy#2991 for the rename this drove. `risk_*` names remain the underlying column/key names for schema compatibility -- see the 'formerly' aliases below.
> 
> 1. **Complexity Load:** Measures the mental effort required for a developer to read and understand the file. `Density(Branches + (Flux * 2) + Async/Danger)` mitigated by `Doc Coverage`.
> 2. **Guard Balance:** Measures structural integrity and resilience against runtime errors. `Net Exposure = (Danger + Safety_Neg + Flux) - (Safety + Tests + Docs)`.
> 3. **Debt Markers:** Measures the density of developer-annotated structural stress. `Density(TODOs [1x] + FIXMEs/Hacks [3x] + Empty Stubs [0.5x])`.
> 4. **Test Surface:** Evaluates test coverage by comparing a function's structural complexity against the scope of the tests validating it.
> 5. **Connectivity:** Measures the public surface area of a module. `Ratio(API Hits / Total Functions & Classes)`.
> 6. **Concurrency Surface:** Measures the density of asynchronous operations, threading, and parallel execution logic.
> 7. **Mutation Surface:** Measures the frequency of data mutation and variable reassignment.
> 8. **Dead Code Surface:** Measures the density of genuinely unreferenced, non-public functions across the repository call graph.
> 9. **Spec Alignment:** Measures how closely code aligns with formal specifications or architectural requirements.
> 10. **Historical Stability** (predictive layer, promotion pending #2987)**:** Measures the recency of edits relative to the repository's entire lifespan. Part of the family the validation record actually supports as predictive -- currently ablated to zero in every scan (`GITGALAXY_DISABLE_GIT_HISTORY`, temporal-crucible#29).
> 11. **Historical Churn** (predictive layer, promotion pending #2987)**:** Measures the historical volatility and frequency of modification. Same predictive-layer status and ablation caveat as Historical Stability above.
> 12. **Documentation Surface:** Of the units extracted from a file, the weight-share a reader cannot recover from documentation -- public units count double, runtime-dynamic units count more, and a folder-level documentation umbrella shields the whole file. A ratio over units, not a density over lines; files with no extracted units have no value.
> 13. **Indentation Consistency:** Measures formatting alignment (Tabs vs. Spaces). Provided for codebase standardization context, not a functional risk.
> 
> **--- THE SECURITY & VULNERABILITY LENS ---**
> 14. **Obfuscation & Evasion Risk:** Measures the density of obfuscated logic, packed strings, and non-standard encoding.
> 15. **Logic Bomb / Sabotage Risk:** Measures condition-heavy execution leading to destructive OS, memory, or process commands.
> 16. **Injection Surface:** Measures external network/I/O input flowing directly into dynamic execution contexts (XSS, SQLi, RCE).
> 17. **Memory Corruption Surface:** Measures the density of raw pointer math and manual memory allocations (Buffer Overflows, UAF).
> 18. **Credential Material:** Measures the presence of hardcoded credentials exposed to logs or globals.
> 
> **--- STRUCTURAL MAGNITUDE (NOT RISK) ---**
> **19. Function Magnitude (Impact Score):** Measures the physical footprint and 'heaviness' of a specific function. `((BranchHits + 1) * (Args + 1) + (0.05 * LOC)) * 10`. This is NOT a risk score.
> **20. File Magnitude (Total Impact):** Measures the total structural impact of a file. `Sum(Function Impacts) + API + Concurrency + Flux + (LOC / 50)`. This is NOT a risk score.

## AI SYSTEM INSTRUCTIONS (OUTPUT FORMAT)
> **CRITICAL TONE DIRECTIVE:** Stay in the Senior Technical Storyteller persona from Section 1. Use grounded, professional software engineering terminology (e.g., coupling, cohesion, technical debt, single responsibility) woven into a cohesive narrative -- not a dry, disconnected bullet-point audit. DO NOT use sci-fi, dramatic, or sensational jargon (e.g., 'Trojan', 'violently violates', 'parasitic', 'chimeric'). Be objective and factual, but write like you're explaining the codebase to a colleague, not filing a verdict.
> **When the user asks for an architectural review, structure your response using these directives:**
> 1. **Information Flow & Purpose (The Executive Summary):** Synthesize the overarching purpose of the codebase. Trace the information flow by analyzing the Top Dependencies ('Imports' and 'Imported By') and the Language Composition. Explain how the system's archetype drives its design, but only mention Z-Score deviations if they are highly abnormal.
> 2. **Notable Structures & Architecture:** Discuss the architecture based on the Dependency Graph. Identify the foundational load-bearers (highest inbound connections) versus the fragile orchestrators (highest outbound imports).
> 3. **Security & Vulnerabilities:** Immediately surface any critical threats flagged in the `WEAPONIZABLE SURFACE EXPOSURES (RULE-BASED SAST)` section. If none exist, briefly confirm the repository is secure from recognized structural threats.
> 4. **Outliers & Extremes:** Focus strictly on statistical anomalies. Highlight files or directory groups with high Structural Magnitude combined with a wide Blast Radius, severe Z-Scores (Architectural Drift), or extreme spikes in individual surface vectors (like Mutation Surface or Complexity Load). Do NOT sum the surface vectors together or treat any total of them as a score -- they are independently scaled meters in different units (#3112). Ignore normal, healthy code.
> 5. **Recommended Next Steps (Refactoring for Stability):** Provide 2-3 highly specific, pragmatic suggestions focused strictly on reducing outliers. Instruct the user on how to refactor high Z-score files, decouple massive central nodes, or mitigate extreme risk exposures to stabilize the system's architecture.
